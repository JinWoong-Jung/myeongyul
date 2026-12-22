"""Second round of mechanical fixes, checked against the built CAD model.

Every limit below is a requirement from the review, written as its own constant
so that the tests do not simply read back the dimensions of the code under test.
"""
from __future__ import annotations

import math

import cadquery as cq
import numpy as np
import pytest
from probes import BBOX_TOLERANCE_MM, NO_VOLUME_MM3, PIN_D, common, flat_overhangs, is_solid_there, parts_hit

from cad import assembly, checks, frame, head, limbs, model as m, params as p, vitamins as v
from cad.solid import GeometryError, box, prism_x, rod, turned

MIN_FLANGE_WALL_MM = 2.0            # between a front neck-bolt hole and the flange flat
MIN_BATTERY_REST_GAP_MM = 0.3
MAX_BATTERY_REST_GAP_MM = 1.0       # close enough that the pack cannot build up speed
BATTERY_SWEEP_MM = 15.0
MIN_STOP_BITE_MM3 = 500.0           # overlap that counts as "the pack hits the stop"
TRAY_HOLE_GAUGE_D = 4.6             # passes through an empty 4.8 mm tray hole
M3_SHANK_D = 3.0
STOP_EXIT_MM = 16                   # sideways travel that takes the stop off the tray
MIN_HAND_ROOM_MM = 10.0             # between the stop on its way out and the hanging right arm
M25_SHANK_D = 2.5
CONVERTER_AIR_GAP_MM = 3.0
CONVERTER_WALL_GAP_MM = 1.0
CONVERTER_LID_GAP_MM = 1.0          # free travel behind the board before it would meet the lid
MIN_INSERT_WALL_MM = 2.0            # print left around a heat-set insert bore
DRIVER_SHAFT_D = 4.5
DRIVER_LENGTH_MM = 60.0
ARM_RAISED_DEG = 90.0
STOP_SCREW_TOOL = (6.0, 19.0)       # M3 cap-screw head plus the short arm of a 2.5 mm hex key (diameter, height)
MAX_FLAT_OVERHANG_MM2 = 130.0       # what is left on the tub: window and slot lintels (short bridges)
TOGGLE_RIB_CLEARANCE_MM = 9.0
PAD_SCREW_GAUGE_MM = 3.0            # the pad screws are left this far proud
PAD_SCREW_HEAD_D = 5.6
MIN_FORK_ENTRY_MM = 0.3
CARTRIDGE_SLIDE_MM = 12
MIN_HUB_KEY_WALL_MM = 2.5
TAPPING_PILOT_GAUGE_D = 2.4         # passes through a 2.5 mm pilot
JETSON_WEB_MM = 6.0
MAX_ROOF_BRIDGE_MM = 46.0
JETSON_PORT_ROW = (46.0, 1.6, 16.6)  # stand-in: half width, and its depth range behind the board's mounting plane
USB_PLUG_MM = (12.0, 8.0, 12.0)     # width, height, depth of a right-angle plug body
PI5_HOLE_EDGE_MM = 3.5              # Raspberry Pi 5 drawing: holes 3.5 mm from the SD-card end and the long edges
PI5_HOLE_PITCH_MM = 58.0
STANDOFF_RING_D = (3.2, 5.6)        # ring that lies inside a 6 mm standoff around its pilot


def _outside_the_lid(z: tuple[float, float]) -> cq.Workplane:
    """Everything around the lid rectangle between two heights, as one probe solid."""
    far = 200.0
    lid = box((-p.TUB_HALF_WIDTH, p.TUB_HALF_WIDTH), p.TUB_Y, (z[0] - 1.0, z[1] + 1.0))
    return box((-far, far), (-far, far), z).cut(lid)


def _part(built: list[m.Part], name: str) -> m.Part:
    return next(part for part in built if part.name == name)


# --- G1: neck flange and lid bosses inside the lid ---------------------------------------

def test_neck_flange_and_lid_bosses_stay_inside_the_lid_outline(by_name: dict[str, m.Part]) -> None:
    flange_z = (p.FRAME_TOP_Z, p.FRAME_TOP_Z + head.NECK_FLANGE_THICKNESS)
    lid_z = (p.TUB_TOP_Z - frame.NECK_BOSS[1] - 1.0, p.FRAME_TOP_Z)

    flange_outside = common(by_name["neck_post"].shape, _outside_the_lid(flange_z))
    lid_outside = common(by_name["top_deck"].shape, _outside_the_lid(lid_z))

    assert flange_outside == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert lid_outside == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_flange_flat_leaves_wall_in_front_of_the_front_bolt_holes(by_name: dict[str, m.Part]) -> None:
    neck = by_name["neck_post"].shape
    flat_y = neck.BoundingBox().ymin
    z = (p.FRAME_TOP_Z + 0.5, p.FRAME_TOP_Z + head.NECK_FLANGE_THICKNESS - 0.5)
    front = [(x, y) for x, y in p.neck_bolt_points() if y < p.HEAD_CENTER_Y]

    walls = [y - p.M3_CLEARANCE / 2 - flat_y for _, y in front]
    solid = [is_solid_there(neck, box((x - 1.0, x + 1.0), (flat_y + 0.05, flat_y + MIN_FLANGE_WALL_MM), z))
             for x, _ in front]

    assert flat_y == pytest.approx(p.TUB_Y[0], abs=BBOX_TOLERANCE_MM)
    assert len(front) == 2 and min(walls) >= MIN_FLANGE_WALL_MM
    assert all(solid)


def test_neck_bolts_run_through_the_flange_holes_into_the_lid_inserts(by_name: dict[str, m.Part]) -> None:
    neck, lid = by_name["neck_post"].shape, by_name["top_deck"].shape
    bottom = p.TUB_TOP_Z - frame.NECK_BOSS[1] + frame.NECK_BOSS_FLOOR + 0.2
    length = p.FRAME_TOP_Z + head.NECK_FLANGE_THICKNESS + 1.0 - bottom

    blocked = [(x, y) for x, y in p.neck_bolt_points()
               if common(neck, rod("Z", (x, y, bottom), length, PIN_D))
               + common(lid, rod("Z", (x, y, bottom), length, PIN_D)) > NO_VOLUME_MM3]

    assert len(p.neck_bolt_points()) == 4
    assert all(math.hypot(x, y - p.HEAD_CENTER_Y) == pytest.approx(p.NECK_BOLT_CIRCLE / 2)
               for x, y in p.neck_bolt_points())
    assert blocked == []


def test_lid_relief_for_the_converter_leaves_wall_around_the_front_neck_inserts(by_name: dict[str, m.Part]) -> None:
    lid = by_name["top_deck"].shape
    bore_r = p.M3_INSERT_BORE / 2
    z = (p.TUB_TOP_Z - frame.NECK_BOSS[1] + frame.NECK_BOSS_FLOOR + 0.1, p.FRAME_TOP_Z - 0.1)
    front = [(x, y) for x, y in p.neck_bolt_points() if y < p.HEAD_CENTER_Y]

    sleeves = [rod("Z", (x, y, z[0]), z[1] - z[0], 2 * (bore_r + MIN_INSERT_WALL_MM)).cut(
        rod("Z", (x, y, z[0] - 1.0), z[1] - z[0] + 2.0, 2 * bore_r + 0.1)).intersect(
        box((x - 10.0, x + 10.0), (p.TUB_Y[0], y + 10.0), (z[0] - 1.0, z[1] + 1.0))) for x, y in front]

    assert len(sleeves) == 2
    assert all(is_solid_there(lid, sleeve) for sleeve in sleeves)


# --- G2: battery stop ---------------------------------------------------------------------

def test_battery_cannot_slide_out_past_the_stop(by_name: dict[str, m.Part]) -> None:
    battery, stop = by_name["battery_3s"].shape, by_name["battery_stop"].shape

    rest_gap = battery.BoundingBox().xmin - stop.BoundingBox().xmax
    bite = common(stop, battery.translate((-BATTERY_SWEEP_MM, 0, 0)))

    assert MIN_BATTERY_REST_GAP_MM <= rest_gap <= MAX_BATTERY_REST_GAP_MM
    assert common(stop, battery) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert bite > MIN_STOP_BITE_MM3


def test_battery_stop_uses_tray_holes_that_exist_and_are_empty(parts: list[m.Part], by_name: dict[str, m.Part]) -> None:
    tray, stop = by_name["torso_base"].shape, by_name["battery_stop"].shape
    floor_low, floor_top = p.MEASURED_TB_TRAY_FLOOR_Z
    pin_hole, screw_hole, _ = p.MEASURED_TB_TRAY_SPARE_HOLES
    through_floor = floor_top - floor_low + 1.0

    gauges = [rod("Z", (x, y, floor_low - 0.5), through_floor, TRAY_HOLE_GAUGE_D) for x, y in (pin_hole, screw_hole)]
    occupied = [parts_hit(gauge, parts, ignore=("battery_stop",)) for gauge in gauges]
    pin_core = rod("Z", (*pin_hole, floor_top - 2.5), 2.4, TRAY_HOLE_GAUGE_D - 0.6)
    screw = rod("Z", (*screw_hole, floor_low), stop.BoundingBox().zmax - floor_low + 1.0, M3_SHANK_D)

    tool_d, tool_height = STOP_SCREW_TOOL
    tool = rod("Z", (*screw_hole, stop.BoundingBox().zmax + 0.05), tool_height, tool_d)

    assert occupied == [[], []]                                   # the two holes are there and nothing else is in them
    assert parts_hit(tool, parts) == []                           # room for the screw head and a hex key under the tub
    assert is_solid_there(stop, pin_core)                         # the locating pin sits in the first hole
    assert common(stop, screw) + common(tray, screw) == pytest.approx(0.0, abs=NO_VOLUME_MM3)   # screw path is open
    assert common(stop, tray) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert stop.BoundingBox().zmin >= floor_low + 0.5             # the pin ends inside the tray floor


def test_battery_stop_lifts_and_slides_out_past_the_hanging_arm(parts: list[m.Part],
                                                                by_name: dict[str, m.Part]) -> None:
    stop = by_name["battery_stop"].shape
    lift = frame.BATTERY_STOP_PIN[1] + 0.2
    poses = [(0.0, 0.0, 1.0), (0.0, 0.0, 2.0), (0.0, 0.0, lift)]
    poses += [(-float(travel), 0.0, lift) for travel in range(2, STOP_EXIT_MM + 1, 2)]

    blocked = {pose: parts_hit(stop.translate(pose), parts, ignore=("battery_stop",)) for pose in poses}
    out = stop.translate(poses[-1])

    assert {pose: hits for pose, hits in blocked.items() if hits} == {}
    assert out.BoundingBox().xmax < by_name["torso_base"].shape.BoundingBox().xmin      # off the tray, free in the hand
    assert out.distance(by_name["arm_right"].shape) >= MIN_HAND_ROOM_MM


# The battery stop under the turning tray: the owner accepted the guard front mount's written 3.0 mm yaw-gap
# waiver (checks.YAW_GAP_WAIVERS). Its tests are in test_owner_decisions.py: the stop is sheltered by the tray,
# only the waived front mount comes nearer than 5 mm under it (4.1 mm), and every other piece keeps 5 mm.


def test_yaw_check_does_not_shelter_a_part_that_hangs_below_the_tray(parts: list[m.Part]) -> None:
    floor_low = p.MEASURED_TB_TRAY_FLOOR_Z[0]
    probe = m.printed_part("hanging_probe", box((-48.0, -44.0), (-12.0, -8.0), (floor_low - 2.0, floor_low + 6.0)))

    clearance = checks.yaw_clearance([*parts, probe])

    assert "hanging_probe" not in clearance["sheltered_by_torso_base"]
    assert clearance["lowest_rotating_part"] == "hanging_probe"
    assert clearance["gap_mm"] < 0


# --- G3: IMU screwed from outside, axis constant --------------------------------------------

def test_imu_plate_holes_clear_an_m25_screw_driven_from_outside(by_name: dict[str, m.Part]) -> None:
    tub, board = by_name["torso_tub"].shape, by_name["imu_bno085"].shape
    hw, plate = p.TUB_HALF_WIDTH, p.SIDE_PLATE_THICKNESS
    reach = plate + p.IMU_STANDOFF + v.PCB_THICKNESS + 2.0

    tight, off_centre = [], []
    for y, z in frame.imu_hole_points():
        if common(tub, rod("X", (-hw - 1.0, y, z), plate + 2.0, M25_SHANK_D)) > NO_VOLUME_MM3:
            tight.append((y, z))
        if common(board, rod("X", (-hw - 1.0, y, z), reach, PIN_D)) > NO_VOLUME_MM3:
            off_centre.append((y, z))

    assert tight == []
    assert off_centre == []


def test_imu_screws_can_be_driven_from_outside_once_the_right_arm_is_raised(parts: list[m.Part],
                                                                            by_name: dict[str, m.Part]) -> None:
    arm_parts = ("arm_right", "shoulder_hub_right")
    start, end = (0.0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z), (1.0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    raised = [by_name[name].shape.rotate(cq.Vector(*start), cq.Vector(*end), ARM_RAISED_DEG) for name in arm_parts]
    outside = -p.TUB_HALF_WIDTH - DRIVER_LENGTH_MM

    paths = [rod("X", (outside, y, z), DRIVER_LENGTH_MM - 0.05, DRIVER_SHAFT_D) for y, z in frame.imu_hole_points()]
    blocked = [parts_hit(path, parts, ignore=arm_parts) for path in paths]
    behind_arm = [sum(common(shape, path) for shape in raised) for path in paths]

    assert blocked == [[], [], [], []]
    assert max(behind_arm) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_imu_spacers_bridge_plate_and_board_with_an_open_bore(by_name: dict[str, m.Part]) -> None:
    spacers, board = by_name["imu_spacers"].shape, by_name["imu_bno085"].shape
    inner = p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS
    outline = spacers.BoundingBox()

    gauges = {(y, z): rod("X", (-inner - 1.0, y, z), p.IMU_STANDOFF + 2.0, TAPPING_PILOT_GAUGE_D)
              for y, z in frame.imu_hole_points()}
    blocked = [point for point, gauge in gauges.items() if common(spacers, gauge) > NO_VOLUME_MM3]

    assert len(spacers.Solids()) == 4
    assert outline.xmin == pytest.approx(-inner, abs=BBOX_TOLERANCE_MM)
    assert outline.xmax == pytest.approx(board.BoundingBox().xmin, abs=BBOX_TOLERANCE_MM)
    assert outline.xlen == pytest.approx(p.IMU_STANDOFF, abs=BBOX_TOLERANCE_MM)
    assert blocked == []


def test_imu_axis_constant_is_a_proper_rotation_equal_to_the_placement() -> None:
    board_to_body = np.array(p.IMU_BOARD_TO_BODY)
    marker = cq.Workplane("XY").box(1.0, 1.0, 1.0)

    def placed_centre(offset: tuple[float, float, float]) -> np.ndarray:
        centre = assembly.place_imu(marker.translate(offset)).val().Center()
        return np.array([centre.x, centre.y, centre.z])

    origin = placed_centre((0.0, 0.0, 0.0))
    placement = np.array([(placed_centre(tuple(10.0 * axis)) - origin) / 10.0 for axis in np.eye(3)]).T

    assert np.linalg.det(board_to_body) == pytest.approx(1.0)
    assert np.allclose(board_to_body @ board_to_body.T, np.eye(3))
    assert np.allclose(placement, np.array(p.IMU_BOARD_TO_DESIGN), atol=1e-9)
    assert np.allclose(np.array(p.DESIGN_TO_BODY) @ placement, board_to_body, atol=1e-9)


def test_imu_board_shows_its_component_side_to_the_inside_of_the_tub(by_name: dict[str, m.Part]) -> None:
    board = by_name["imu_bno085"].shape
    outline = board.BoundingBox()
    board_z_in_body = np.array(p.IMU_BOARD_TO_BODY) @ np.array([0.0, 0.0, 1.0])

    pcb = box((outline.xmin, outline.xmin + v.PCB_THICKNESS), (outline.ymin + 4.0, outline.ymax - 4.0),
              (outline.zmin + 4.0, outline.zmax - 4.0))

    assert tuple(board_z_in_body) == (0.0, 1.0, 0.0)              # board +Z = body left = design +X, into the tub
    assert is_solid_there(board, pcb)                             # bare PCB against the spacers, parts toward +X
    assert board.Center().x > outline.xmin + v.PCB_THICKNESS / 2


# --- G4: seat of the 5 V converter, cartridge material --------------------------------------

def test_converter_hangs_on_two_ribs_with_air_above_and_a_stop_in_front(parts: list[m.Part],
                                                                        by_name: dict[str, m.Part]) -> None:
    chest, buck = by_name["chest_box_pi5"].shape, by_name["buck_5v5a"].shape
    outline = buck.BoundingBox()
    roof = p.CHEST_Z[1] - p.CHEST_WALL
    front_wall = frame.chest_front_y("pi5") + p.CHEST_WALL
    strip_y = (outline.ymin + 2.0, outline.ymax - 3.0)
    just_above = (outline.zmax, outline.zmax + 0.2)

    edge_contact = [common(chest, box(tuple(sorted((side * 6.0, side * outline.xmax))), strip_y, just_above))
                    for side in (1, -1)]
    air = box((-6.0, 6.0), (outline.ymin, outline.ymax), (outline.zmax + 0.05, roof - 0.05))

    assert roof - outline.zmax == pytest.approx(CONVERTER_AIR_GAP_MM, abs=BBOX_TOLERANCE_MM)
    assert min(edge_contact) > 1.0                                # a rib bears on each edge strip of the board
    assert common(chest, air) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert outline.ymin - front_wall >= CONVERTER_WALL_GAP_MM - BBOX_TOLERANCE_MM
    assert common(chest, buck.translate((0.0, -0.5, 0.0))) > NO_VOLUME_MM3      # the end stop is in the way
    assert common(by_name["top_deck"].shape, buck.translate((0.0, CONVERTER_LID_GAP_MM - 0.05, 0.0))) == pytest.approx(
        0.0, abs=NO_VOLUME_MM3)
    assert parts_hit(buck, parts, ignore=("buck_5v5a",)) == []


def test_chest_cartridge_is_specified_in_petg_with_its_fitting_notes(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build

    chest = _part(built, f"chest_box_{compute}")

    assert chest.material == "PETG"
    assert chest.mass_g == pytest.approx(chest.shape.Volume() * p.DENSITY_PETG * p.PRINT_FILL_FACTOR)
    assert "thread-lock" in chest.note and "3 mm gauge" in chest.note
    assert ("bosses" in chest.note) == (compute == "pi5")         # only the Pi cartridge carries the converter ribs


# --- G5: bumper ribs print without support ---------------------------------------------------

def test_bumper_ribs_stand_on_the_print_bed_and_keep_their_reach(by_name: dict[str, m.Part]) -> None:
    tub = by_name["torso_tub"].shape
    outline = tub.BoundingBox()
    hw, rib = p.TUB_HALF_WIDTH, frame.BUMPER_WIDTH
    behind_plate = (p.TUB_Y[1] + 0.5, p.BUMPER_REACH - 0.05)
    on_the_bed = (outline.zmin + 0.05, outline.zmin + p.DECK_THICKNESS)
    toggle_x = p.SWITCH_CENTER[0]

    feet = [box(tuple(sorted((side * (hw - 0.1), side * (hw - rib + 0.1)))), behind_plate, on_the_bed)
            for side in (1, -1)]
    beside_toggle = box((toggle_x, toggle_x + TOGGLE_RIB_CLEARANCE_MM - 0.05), behind_plate,
                        (outline.zmin, outline.zmax))

    assert all(is_solid_there(tub, foot) for foot in feet)
    assert outline.ymax == pytest.approx(p.BUMPER_REACH, abs=BBOX_TOLERANCE_MM)
    assert common(tub, beside_toggle) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_tub_printed_deck_down_has_only_short_bridges_left(by_name: dict[str, m.Part]) -> None:
    overhangs = flat_overhangs(by_name["torso_tub"].shape)

    assert sum(area for _, area in overhangs) <= MAX_FLAT_OVERHANG_MM2
    assert all(height > p.DECK_THICKNESS + 1.0 for height, _ in overhangs)       # nothing hangs just above the bed


# --- G6: cartridge feet meet the pad-screw heads ---------------------------------------------

def test_chest_feet_rest_on_the_pads_and_rise_to_the_screw_heads(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    chest = _part(built, f"chest_box_{compute}").shape
    pad_top = p.MEASURED_TB_FRONT_BOSS_TOP_Z
    head_under = pad_top + PAD_SCREW_GAUGE_MM
    slot, head_r = p.M3_CLEARANCE / 2, PAD_SCREW_HEAD_D / 2

    loose, proud = [], []
    for x, y in p.MEASURED_TB_FRONT_BOSSES:
        bearing = box((x + slot + 0.1, x + head_r - 0.1), (y - 1.5, y + 1.5), (head_under - 0.3, head_under))
        above = box((x - head_r, x + head_r), (y - head_r, y + head_r), (head_under + 0.01, head_under + 2.0))
        if not is_solid_there(chest, bearing):
            loose.append(x)
        if common(chest, above) > NO_VOLUME_MM3:
            proud.append(x)

    assert chest.BoundingBox().zmin == pytest.approx(pad_top, abs=BBOX_TOLERANCE_MM)
    assert loose == []
    assert proud == []


def test_chest_fork_mouth_lets_the_screw_heads_in_and_the_slide_is_free(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    chest = _part(built, f"chest_box_{compute}").shape
    pad_top = p.MEASURED_TB_FRONT_BOSS_TOP_Z
    head_under = pad_top + PAD_SCREW_GAUGE_MM
    tip = chest.BoundingBox().ymax
    screws = []
    for x, y in p.MEASURED_TB_FRONT_BOSSES:
        shank = rod("Z", (x, y, pad_top), PAD_SCREW_GAUGE_MM + 0.5, M3_SHANK_D)
        screws.append(shank.union(rod("Z", (x, y, head_under), 2.4, PAD_SCREW_HEAD_D)).val())

    mouth = box((-p.TUB_HALF_WIDTH, p.TUB_HALF_WIDTH), (tip - 0.5, tip),
                (head_under - MIN_FORK_ENTRY_MM, head_under + 2.0))
    snagged = [travel for travel in range(CARTRIDGE_SLIDE_MM + 1)
               if any(common(chest.translate((0.0, -float(travel), 0.0)), screw) > NO_VOLUME_MM3 for screw in screws)]

    assert common(chest, mouth) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert snagged == []


# --- G7: shoulder hub key --------------------------------------------------------------------

def test_hub_key_keeps_wall_around_a_pilot_for_a_tapping_screw(by_name: dict[str, m.Part]) -> None:
    hub = by_name["shoulder_hub_left"].shape
    tip = hub.BoundingBox().xmax
    key_x = (tip - limbs.HUB_KEY_LENGTH + 1.0, tip - 0.5)
    y, z = p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z
    pilot_r = p.M3_TAPPING_PILOT / 2

    pilot = rod("X", (key_x[0], y, z), key_x[1] - key_x[0], TAPPING_PILOT_GAUGE_D)
    wall = box(key_x, (y + pilot_r + 0.05, y + pilot_r + MIN_HUB_KEY_WALL_MM), (z - 0.5, z + 0.5))

    assert common(hub, pilot) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert limbs.HUB_KEY / 2 - pilot_r >= MIN_HUB_KEY_WALL_MM
    assert is_solid_there(hub, wall)


# --- G8: Jetson cartridge roof ---------------------------------------------------------------

def test_jetson_roof_has_two_slots_with_a_web_between_them(jetson_by_name: dict[str, m.Part]) -> None:
    chest, board = jetson_by_name["chest_box_jetson"].shape, jetson_by_name["compute_jetson"].shape
    roof_z = (p.CHEST_Z[1] - p.CHEST_WALL + 0.2, p.CHEST_Z[1] - 0.2)
    slot_y = (frame.chest_front_y("jetson") + p.CHEST_WALL + 6.0, p.TUB_Y[0] - 6.0)
    half_web = JETSON_WEB_MM / 2
    outline = board.BoundingBox()
    row_half_width, row_near, row_far = JETSON_PORT_ROW
    above_ports = [box(tuple(sorted((side * (half_web + 0.1), side * row_half_width))),
                       (outline.ymin + row_near, outline.ymin + row_far), (outline.zmax, p.CHEST_Z[1] + 1.0))
                   for side in (1, -1)]

    web = box((-half_web + 0.1, half_web - 0.1), slot_y, roof_z)
    slots = [box(tuple(sorted((side * (half_web + 0.1), side * (half_web + MAX_ROOF_BRIDGE_MM - 1.1)))), slot_y, roof_z)
             for side in (1, -1)]
    beyond = [box(tuple(sorted((side * (half_web + MAX_ROOF_BRIDGE_MM), side * (half_web + MAX_ROOF_BRIDGE_MM + 2.0)))),
                  slot_y, roof_z) for side in (1, -1)]

    assert is_solid_there(chest, web)
    assert all(common(chest, slot) == pytest.approx(0.0, abs=NO_VOLUME_MM3) for slot in slots)
    assert all(is_solid_there(chest, strip) for strip in beyond)            # so each bridge is at most 46 mm
    assert common(chest, board) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
    assert all(common(chest, column) == pytest.approx(0.0, abs=NO_VOLUME_MM3) for column in above_ports)


# --- G9: room for the U2D2 USB plug ----------------------------------------------------------

def test_a_right_angle_usb_plug_fits_in_front_of_the_u2d2(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    u2d2 = _part(built, "u2d2").shape
    receptacle = min(u2d2.Solids(), key=lambda solid: solid.BoundingBox().ymax).BoundingBox()
    width, height, depth = USB_PLUG_MM
    centre_x, centre_z = (receptacle.xmin + receptacle.xmax) / 2, (receptacle.zmin + receptacle.zmax) / 2

    plug = box((centre_x - width / 2, centre_x + width / 2), (receptacle.ymin - depth, receptacle.ymin),
               (centre_z - height / 2, centre_z + height / 2))

    assert receptacle.ymin < u2d2.Center().y - 15.0                # the receptacle is at the front (-Y) end
    assert parts_hit(plug, built, ignore=("u2d2",)) == []


# --- G12: Pi 5 standoffs against the real board ----------------------------------------------

def test_pi5_standoffs_meet_the_board_holes_58_mm_apart_from_the_sd_card_end(by_name: dict[str, m.Part]) -> None:
    chest, board = by_name["chest_box_pi5"].shape, by_name["compute_pi5"].shape
    outline = board.BoundingBox()
    wall_inside = frame.chest_front_y("pi5") + p.CHEST_WALL
    board_face = wall_inside + p.COMPUTE_STANDOFF
    sd_end = outline.xmax                                         # the +X short edge faces the SD-card window
    holes = [(sd_end - PI5_HOLE_EDGE_MM - pitch, z) for pitch in (0.0, PI5_HOLE_PITCH_MM)
             for z in (outline.zmin + PI5_HOLE_EDGE_MM, outline.zmax - PI5_HOLE_EDGE_MM)]
    ring_inner, ring_outer = STANDOFF_RING_D

    card_slot = box((sd_end + 0.5, p.TUB_HALF_WIDTH + 1.0), (board_face - 1.0, board_face + 2.0),
                    (outline.zmin + 24.0, outline.zmax - 24.0))
    blocked, bare = [], []
    for x, z in holes:
        pin = rod("Y", (x, wall_inside + 1.0, z), p.COMPUTE_STANDOFF + v.PCB_THICKNESS, PIN_D)
        ring = rod("Y", (x, wall_inside + 1.0, z), p.COMPUTE_STANDOFF - 1.5, ring_outer).cut(
            rod("Y", (x, wall_inside, z), p.COMPUTE_STANDOFF + 1.0, ring_inner))
        if common(chest, pin) + common(board, pin) > NO_VOLUME_MM3:
            blocked.append((x, z))
        if not is_solid_there(chest, ring):
            bare.append((x, z))

    assert outline.ymin == pytest.approx(board_face, abs=BBOX_TOLERANCE_MM)     # the board sits on the standoffs
    assert common(chest, card_slot) == pytest.approx(0.0, abs=NO_VOLUME_MM3)    # the card can be pulled at that end
    assert blocked == []
    assert bare == []


# --- helpers added with these fixes ----------------------------------------------------------

def test_prism_x_builds_the_profile_between_the_two_planes_and_rejects_a_reversed_range() -> None:
    wedge = prism_x([(0.0, 0.0), (4.0, 0.0), (0.0, 2.0)], (1.0, 6.0)).val()
    outline = wedge.BoundingBox()

    assert wedge.Volume() == pytest.approx(4.0 * 2.0 / 2 * 5.0)
    assert (outline.xmin, outline.xmax) == pytest.approx((1.0, 6.0))
    assert (outline.ymax, outline.zmax) == pytest.approx((4.0, 2.0))
    with pytest.raises(GeometryError, match="non-positive"):
        prism_x([(0.0, 0.0), (1.0, 0.0), (0.0, 1.0)], (2.0, 1.0))


def test_turned_applies_a_rotation_matrix_and_rejects_anything_else() -> None:
    arm = box((0.0, 10.0), (-0.5, 0.5), (-0.5, 0.5))
    quarter_turn_about_z = ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    mirror = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))

    outline = turned(arm, quarter_turn_about_z).val().BoundingBox()

    assert (outline.ymin, outline.ymax) == pytest.approx((0.0, 10.0))       # +X of the part now points along +Y
    assert (outline.xmin, outline.xmax) == pytest.approx((-0.5, 0.5))
    with pytest.raises(GeometryError, match="proper rotation"):
        turned(arm, mirror)
    with pytest.raises(GeometryError, match="proper rotation"):
        turned(arm, ((1.0, 0.0), (0.0, 1.0)))


def test_yaw_check_works_on_parts_without_a_battery_tray() -> None:
    cube = cq.Workplane("XY").box(10.0, 10.0, 10.0).translate((70.0, 0.0, 320.0))

    clearance = checks.yaw_clearance([m.printed_part("bracket", cube)])

    assert clearance["sheltered_by_torso_base"] == []
    assert clearance["lowest_rotating_part"] == "bracket"
    assert clearance["gap_mm"] == pytest.approx(315.0 - p.MEASURED_FIXED_TOP_Z, abs=0.1)
