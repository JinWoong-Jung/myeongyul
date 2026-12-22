"""Design rules of the V0 skeleton, checked against the built CAD model."""
from __future__ import annotations

import math
from types import MappingProxyType

import cadquery as cq
import pytest
from probes import BBOX_TOLERANCE_MM, NO_VOLUME_MM3, PIN_D, common as _common, pin_through as _pin_through

from cad import assembly, base, checks, frame, head, limbs, model as m, params as p, vitamins as v
from cad.checks import interferences, mass_rows, sim_links, summarize, yaw_clearance
from cad.render import Projection
from cad.solid import GeometryError, box, fuse_all, prism_y, rod

# The walking requirement is checks.HIP_ROLL_INDEX_TARGET (about 2.08 kg in total).
# V0 does not meet it: docs/design.md 7.2 leaves that decision to the simulation.
# Until then these are waiver ceilings, set at the last checked state so that the
# design cannot get heavier unnoticed. The Jetson build is a Phase 2 option.
# The second round of mechanical fixes moved the mass ceilings from 2350 / 2452 g to
# 2356 / 2458 g (measured 2352.9 / 2454.5 g, plus about 3 g). It added the battery stop
# (3.6 g), the PETG cartridge with converter ribs and foot seats (1.6 g; Jetson 1.8 g), the
# IMU spacers (1.2 g) and bumper ribs that start on the print bed (0.7 g); the D-shaped
# neck flange took 1.3 g out. The torque-index waivers did not have to move.
# The circuit-parts round moved the ceilings again, to measured + about 3 g: 2480.4 / 2564.0 g and
# x1.37 / x1.42. Reason: parts that the circuit always needed are now counted instead of sitting in the
# 40 g wiring guess. Six fuse holders at the catalogue 18 g each (was one at an assumed 8 g) are +100 g,
# four lever connectors +16 g, the wiring tray +6 g, its standoffs +3 g, the indicator +3 g (F6 only in
# the Pi 5 build). The holder mass is a rounded catalogue value with leads; weigh one and correct it.
# The head-form merge brought them down to measured + about 3 g: 2443.8 / 2527.4 g and x1.35 / x1.40
# (was 2481.1 / 2564.7 g). The 150 g head-shell target became 35.1 g of printed rib lantern + 1.2 g of
# fasteners + a 75 g fabric-cover allowance; the smaller wheel is 2.2 g lighter; the snap studs (3.6 g)
# came in.
# The mass-model update set them to measured + about 3 g again: 2417.4 / 2504.6 g and x1.34 / x1.39 (was
# 2447.0 / 2530.5 g and x1.36 / x1.40). Before it the hip guard came in as parts, three fuse holders became a
# 3 g PPTC set and the Jetson build got its 3.5 g boost board (2410.6 / 2497.8 g). The update itself: the 100 g
# costume at Z 360 became a 48.5 g robe bodice at Z 354 and a 43.3 g skirt at Z 171 (-8.2 g), the head cover
# allowance 75 -> 85 g and the cap 30 -> 35 g (+15 g).
# The owner-approved XC430-W240-T at the two hip-roll joints set them to measured + about 3 g again: 2433.9 /
# 2521.6 g and x1.35 / x1.40 (was 2420.5 / 2508.0 g and x1.34 / x1.39). Two XC430 at 65.0 g in place of XL430 at
# 57.2 g add 15.6 g, the 16 washers under their case screws 0.96 g (cad/actuators.py).
# The owner decisions of 2026-11-16 set them to measured + about 3 g again: 2443.0 / 2527.0 g, index waivers
# unchanged at x1.35 / x1.40 (measured 2440.2 / 2524.9 g, was 2433.9 / 2521.6 g). F1 moved to an HHM holder with
# 12 AWG leads (22.3 g instead of 18 g, +4.3 g), the 16 washers went (M2.5 x 4 case screws, -0.96 g), the Pi 5
# header socket came in (3 g, Pi 5 only), the boost board's polyimide tape (0.1 g, Jetson only), and the Jetson
# cartridge lost its four adapter-plate insert bosses and counts 0.8 g of assumed carrier standoffs.
# The owner decision of 2026-11-22 (XC430-W240-T at the two ankle-pitch joints too, from the posture torque study)
# set them to measured + about 3 g again: 2459.0 / 2543.5 g and x1.36 / x1.41 (measured 2455.8 / 2540.5 g, was
# 2440.2 / 2524.9 g and x1.35 / x1.40). Two more XC430 at 65.0 g in place of XL430 at 57.2 g add 15.6 g at the
# ankle-pitch cases; their M2.5 x 12 case screws stay as modelled (cad/actuators.py).
MASS_WAIVER_G = MappingProxyType({"pi5": 2459.0, "jetson": 2543.5})
HIP_ROLL_INDEX_WAIVER = MappingProxyType({"pi5": 1.36, "jetson": 1.41})      # multiple of the simulated torque limit
MIN_TIP_BACKWARD_DEG = 8.0
MIN_YAW_GAP_MM = 5.0
MIN_FOOT_GAP_MM = 45.0
MAX_SHOE_MASS_PER_FOOT_G = 15.0
PRINT_BED_MM = 220.0
SCREW_HEAD_M3_D = 5.6          # pan head; the driver shaft is thinner
DRIVER_REACH_MM = 40.0
NUT_WRENCH_GAP_MM = 0.4        # free room around the toggle nut's wrench circle
MIN_SEAT_WALL_MM = 2.0
FOOT_WALL_PROBE_MM = 3.0       # free depth behind the front foot wall, before the ankle servo


@pytest.fixture(scope="session")
def left_foot_hardware(by_name: dict[str, m.Part]) -> cq.Shape:
    """PhoneBot printed parts and fasteners that reach into the left foot's envelope."""
    foot = p.MEASURED_FOOT
    zone = box(foot.x, foot.y, (foot.z[0], foot.z[1] + 5.0)).val().BoundingBox()
    solids = [solid for name in ("phonebot_printed", "phonebot_fasteners") for solid in by_name[name].shape.Solids()
              if checks._boxes_overlap(zone, solid.BoundingBox())]
    return cq.Compound.makeCompound(solids)


def test_every_new_printed_part_is_one_valid_solid(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    printed = [part for part in built if part.kind == m.PRINTED]

    broken = [part.name for part in printed if len(part.shape.Solids()) != 1 or not part.shape.isValid()]

    assert printed, "no printed parts were built"
    assert broken == []


def test_nothing_overlaps_in_the_assembled_pose(build: tuple[str, list[m.Part]]) -> None:
    _, built = build

    result = interferences(built)

    assert result["overlaps"] == []
    assert result["failed_pairs"] == []


def test_mass_and_torque_index_do_not_grow_past_the_waived_state(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build

    summary = summarize(mass_rows(built))

    assert summary["total_g"] <= MASS_WAIVER_G[compute]
    assert summary["hip_roll_index_vs_sim_limit"] <= HIP_ROLL_INDEX_WAIVER[compute]


def test_report_states_how_far_the_design_is_from_the_hip_roll_target(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    target_torque = checks.HIP_ROLL_INDEX_TARGET * checks.XL430_SIM_ACCEL_TORQUE
    target_g = target_torque / (checks.G * p.MEASURED_HIP_HALF_SPACING) * 1e6

    summary = summarize(mass_rows(built))

    assert summary["hip_roll_index_target_vs_sim_limit"] == checks.HIP_ROLL_INDEX_TARGET
    assert summary["mass_over_hip_roll_target_g"] == pytest.approx(summary["total_g"] - target_g, abs=0.1)
    assert summary["mass_over_hip_roll_target_g"] > 0, "target met: replace the waiver ceilings by the target"


def test_sim_torso_link_weighs_what_the_summary_puts_above_the_yaw_joint(parts: list[m.Part]) -> None:
    summary = summarize(mass_rows(parts))

    links = sim_links(parts)

    carried_g = 1000.0 * sum(links[name]["mass_kg"] for name in ("torso_above_yaw", "arm_left", "arm_right"))
    assert carried_g == pytest.approx(summary["mass_above_yaw_joint_g"], abs=1.0)


def test_point_masses_add_mass_and_parallel_axis_inertia_to_a_link() -> None:
    cube = m.purchased_part("cube", cq.Workplane("XY").box(100, 100, 100), 800.0, m.COLOR_METAL)
    weight = checks.PointMass("weight", 200.0, (100.0, 0.0, 0.0), True)
    cube_inertia = 800.0 * 100.0 ** 2 / 6
    about_z = cube_inertia + 800.0 * 20.0 ** 2 + 200.0 * 80.0 ** 2

    link = checks.link_properties([cube], extras=(weight,))

    assert link["mass_kg"] == pytest.approx(1.0)
    assert link["com_m"] == pytest.approx([0.02, 0.0, 0.0])
    assert link["inertia_kgm2"][0][0] == pytest.approx(cube_inertia * 1e-9, abs=1e-6)
    assert link["inertia_kgm2"][2][2] == pytest.approx(about_z * 1e-9, abs=1e-6)


def test_upper_body_centre_stays_inside_the_yaw_bearing_roller_circle(build: tuple[str, list[m.Part]]) -> None:
    _, built = build

    summary = summarize(mass_rows(built))

    assert summary["upper_com_offset_from_yaw_axis_mm"] < summary["yaw_bearing_roller_radius_mm"]
    assert summary["yaw_overturn_accel_ms2"] > 0


def test_centre_of_mass_keeps_a_backward_tipping_margin(build: tuple[str, list[m.Part]]) -> None:
    _, built = build

    summary = summarize(mass_rows(built))

    assert abs(summary["com_mm"][0]) < 3.0
    assert summary["tip_angle_backward_deg"] >= MIN_TIP_BACKWARD_DEG
    assert summary["tip_angle_forward_deg"] >= summary["tip_angle_backward_deg"]


def test_costume_and_wiring_count_as_mass_above_the_yaw_joint(parts: list[m.Part]) -> None:
    rows = mass_rows(parts)

    upper = {row["name"] for row in rows if row["turns_with_torso"]}

    assert {"robe_upper", "robe_skirt", "head_shell", "torso_base", "battery_3s"} <= upper
    assert not {"hanbok_costume", "phonebot_servos", "shoe_toe_left", "yaw_thrust_bearing"} & upper


def test_robe_is_split_into_a_bodice_and_a_skirt_that_hangs_from_the_belt() -> None:
    extras = {extra.name: extra for extra in checks.EXTRAS}

    upper, skirt = extras["robe_upper"], extras["robe_skirt"]

    assert (upper.mass_g, upper.center) == (48.5, (0.0, -16.0, 354.3))
    assert (skirt.mass_g, skirt.center) == (43.3, (0.0, -3.4, 170.9))
    assert upper.turns_with_torso and skirt.turns_with_torso
    assert "hip-guard hoop carries none" in skirt.note


def test_head_cover_and_cap_allowances_are_the_estimated_masses() -> None:
    extras = {extra.name: extra for extra in checks.EXTRAS}

    cover, cap = extras["head_cover"], extras["hat_yugeon"]

    assert p.HEAD_COVER_MASS_LIMIT == 85.0 and cover.mass_g == 85.0
    assert cap.mass_g == 35.0


def test_robe_mass_range_moves_the_hip_roll_index_both_ways(parts: list[m.Part]) -> None:
    nominal = summarize(mass_rows(parts))

    spread = checks.robe_mass_range(parts)

    assert spread["low"]["robe_g"] == pytest.approx(43.0)
    assert spread["high"]["robe_g"] == pytest.approx(185.6)
    assert spread["low"]["total_g"] < nominal["total_g"] < spread["high"]["total_g"]
    assert (spread["low"]["hip_roll_index_vs_sim_limit"] <= nominal["hip_roll_index_vs_sim_limit"]
            <= spread["high"]["hip_roll_index_vs_sim_limit"])
    assert spread["high"]["mass_over_hip_roll_target_g"] > spread["low"]["mass_over_hip_roll_target_g"] > 0


def test_new_rotating_parts_clear_the_fixed_pelvis(build: tuple[str, list[m.Part]]) -> None:
    _, built = build

    assert yaw_clearance(built)["gap_mm"] >= MIN_YAW_GAP_MM


def test_head_shell_top_is_the_target_height(by_name: dict[str, m.Part]) -> None:
    outline = by_name["head_shell"].shape.BoundingBox()

    assert outline.zmax == pytest.approx(p.TOTAL_HEIGHT, abs=0.1)
    assert outline.zmin >= p.HEAD_BOTTOM_Z


def test_head_wheel_fits_inside_the_shell_and_on_a_print_bed(by_name: dict[str, m.Part]) -> None:
    wheel = by_name["head_wheel"].shape
    outline = wheel.BoundingBox()

    assert wheel.intersect(by_name["head_shell"].shape).Volume() < 1.0
    assert outline.xlen <= PRINT_BED_MM and outline.ylen <= PRINT_BED_MM


@pytest.mark.parametrize("toward_front", [True, False])
def test_shoe_cap_underside_rises_from_the_plate_edge(toward_front: bool) -> None:
    cap = limbs.shoe_cap(1, toward_front).val()
    edge = p.MEASURED_FOOT.y[0] if toward_front else p.MEASURED_FOOT.y[1]
    rise = math.tan(math.radians(p.SHOE_RISE_ANGLE_DEG))

    too_low = []
    for vertex in cap.Vertices():
        beyond = (edge - vertex.Y) if toward_front else (vertex.Y - edge)
        floor = p.SHOE_EDGE_STEP + beyond * rise if beyond > 0 else p.SHOE_COLLAR_BOTTOM
        if vertex.Z < floor - 0.05:
            too_low.append((round(vertex.Y, 1), round(vertex.Z, 2)))

    assert too_low == []


def test_shoe_caps_do_not_narrow_the_gap_between_the_feet(by_name: dict[str, m.Part]) -> None:
    inner_edges = [by_name[f"shoe_{kind}_left"].shape.BoundingBox().xmin for kind in ("toe", "heel")]

    assert 2 * min(inner_edges) >= MIN_FOOT_GAP_MM - BBOX_TOLERANCE_MM


def test_shoe_cap_mass_is_under_the_per_foot_limit(by_name: dict[str, m.Part]) -> None:
    per_foot = by_name["shoe_toe_left"].mass_g + by_name["shoe_heel_left"].mass_g

    assert per_foot <= MAX_SHOE_MASS_PER_FOOT_G


def test_compute_standoffs_line_up_with_the_board_holes(by_name: dict[str, m.Part]) -> None:
    board = by_name["compute_pi5"].shape
    span = (board.BoundingBox().ymin - 1, board.BoundingBox().ymax + 1)

    blocked = [(x, z) for x, z in frame.compute_hole_points("pi5")
               if board.intersect(_pin_through(x, z, span)).Volume() > 0.01]

    assert blocked == []


def test_microphone_spacers_line_up_with_the_board_holes(by_name: dict[str, m.Part]) -> None:
    board = by_name["mic_board"].shape
    span = (board.BoundingBox().ymin - 1, board.BoundingBox().ymax + 1)

    blocked = [(x, z) for x, z in frame.mic_hole_points()
               if board.intersect(_pin_through(x, z, span)).Volume() > 0.01]

    assert blocked == []


def test_compute_and_microphone_holes_are_cut_in_the_chest_wall(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    chest = next(part.shape for part in built if part.name == f"chest_box_{compute}")
    front = frame.chest_front_y(compute)
    pilot = (front + p.CHEST_WALL + 1.0, front + p.CHEST_WALL + p.COMPUTE_STANDOFF - 0.5)
    wall = (front - 1.0, front + p.CHEST_WALL + 1.0)

    pins = [(point, pilot) for point in frame.compute_hole_points(compute)]
    pins += [(point, wall) for point in frame.mic_hole_points()]
    blocked = [(x, z) for (x, z), span in pins if _common(chest, _pin_through(x, z, span)) > NO_VOLUME_MM3]

    assert blocked == []


def test_microphone_header_plug_reaches_through_the_chest_wall(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    chest = next(part.shape for part in built if part.name == f"chest_box_{compute}")
    cx, cy, sx, sy = v.MIC_HEADER
    front = frame.chest_front_y(compute)
    centre_z = p.MIC_BOARD_CENTER_Z + cy

    through_wall = (front - 1.0, front + p.CHEST_WALL + 1.0)
    plug = box((-cx - sx / 2, -cx + sx / 2), through_wall, (centre_z - sy / 2, centre_z + sy / 2))

    assert _common(chest, plug) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_microphone_board_shows_its_bare_side_to_the_front(by_name: dict[str, m.Part]) -> None:
    board = by_name["mic_board"].shape
    front_face = board.BoundingBox().ymin

    height = (p.MIC_BOARD_CENTER_Z - 16, p.MIC_BOARD_CENTER_Z + 16)
    slab = box((-40.0, 40.0), (front_face, front_face + v.PCB_THICKNESS), height)

    assert _common(board, slab) > 0.95 * slab.val().Volume()        # PCB in front, connector block toward the wall


def test_imu_holes_are_cut_and_its_spacers_clear_the_tub(by_name: dict[str, m.Part]) -> None:
    tub, board, spacers = (by_name[name].shape for name in ("torso_tub", "imu_bno085", "imu_spacers"))

    blocked = []
    for y, z in frame.imu_hole_points():
        pin = rod("X", (-p.TUB_HALF_WIDTH - 1.0, y, z), p.SIDE_PLATE_THICKNESS + p.IMU_STANDOFF + 4.0, PIN_D)
        if _common(tub, pin) + _common(board, pin) + _common(spacers, pin) > NO_VOLUME_MM3:
            blocked.append((y, z))

    assert blocked == []
    assert _common(tub, spacers) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


def test_switch_jack_and_lead_holes_are_cut_in_the_rear_plate(by_name: dict[str, m.Part]) -> None:
    tub = by_name["torso_tub"].shape
    through = (p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS - 0.5, p.TUB_Y[1] + 0.5)
    holes = {"switch": p.SWITCH_CENTER, "jack": p.ESTOP_JACK_CENTER, "speaker lead": p.SPEAKER_LEAD_HOLE}

    blocked = [name for name, (x, z) in holes.items() if _common(tub, _pin_through(x, z, through)) > NO_VOLUME_MM3]

    assert blocked == []


def test_toggle_nut_can_be_turned_between_the_clip_foot_and_the_bumper_rib(by_name: dict[str, m.Part]) -> None:
    sw_x, sw_z = p.SWITCH_CENTER
    nut_d, nut_t = v.TOGGLE_NUT

    swing = rod("Y", (sw_x, p.TUB_Y[1] + 0.05, sw_z), nut_t, nut_d + 2 * NUT_WRENCH_GAP_MM)
    in_the_way = [name for name in ("speaker_clip", "torso_tub") if _common(by_name[name].shape, swing) > NO_VOLUME_MM3]

    assert in_the_way == []
    assert by_name["main_switch"].shape.BoundingBox().xlen == pytest.approx(nut_d, abs=BBOX_TOLERANCE_MM)


def test_switch_seat_leaves_solid_wall_to_the_clip_insert_and_the_jack(by_name: dict[str, m.Part]) -> None:
    tub = by_name["torso_tub"].shape
    # the layer of the rear plate that the seat removes, probed just inside its two faces
    layer = (p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS + 0.1, p.TUB_Y[1] - p.SWITCH_PANEL_THICKNESS - 0.1)
    bore_edge = frame.CLIP_FOOT_X + p.M3_INSERT_BORE / 2
    jack_x, jack_z = p.ESTOP_JACK_CENTER
    jack_top = jack_z + p.ESTOP_JACK_D / 2
    beside_bore = (bore_edge + 0.05, bore_edge + MIN_SEAT_WALL_MM)
    probes = {
        "clip insert": box(beside_bore, layer, (p.SPEAKER_CENTER_Z - 2, p.SPEAKER_CENTER_Z + 2)),
        "jack": box((jack_x - 2, jack_x + 2), layer, (jack_top + 0.05, jack_top + MIN_SEAT_WALL_MM)),
    }

    thinned = [name for name, probe in probes.items() if _common(tub, probe) < probe.val().Volume() - NO_VOLUME_MM3]

    assert thinned == []


def test_head_wheel_screws_can_be_fitted_and_driven(by_name: dict[str, m.Part]) -> None:
    wheel, neck = by_name["head_wheel"].shape, by_name["neck_post"].shape
    screw_z = p.HEAD_WHEEL_Z - head.SLEEVE_LENGTH / 2
    bore_start = p.NECK_TUBE_INNER_D / 2 - 0.5
    path = rod("X", (head.SLEEVE_OUTER_D / 2, 0, screw_z), DRIVER_REACH_MM, SCREW_HEAD_M3_D)
    pin = rod("X", (bore_start, 0, screw_z), head.SLEEVE_OUTER_D / 2 - bore_start + 0.5, PIN_D)

    blocked, unthreaded = [], []
    for angle in head.SLEEVE_SCREW_ANGLES:
        turned_path, turned_pin = (item.rotate((0, 0, 0), (0, 0, 1), angle).translate((0, p.HEAD_CENTER_Y, 0))
                                   for item in (path, pin))
        if _common(wheel, turned_path) > NO_VOLUME_MM3:
            blocked.append(angle)
        if _common(wheel, turned_pin) + _common(neck, turned_pin) > NO_VOLUME_MM3:
            unthreaded.append(angle)

    assert blocked == []
    assert unthreaded == []


@pytest.mark.parametrize("kind, wall_y, inward", [
    ("toe", p.MEASURED_FOOT_FRONT_WALL_Y, 1.0), ("heel", p.MEASURED_FOOT_REAR_WALL_Y, -1.0)])
def test_shoe_tab_screws_go_into_foot_wall_holes_that_are_free(
        by_name: dict[str, m.Part], left_foot_hardware: cq.Shape, kind: str, wall_y: float, inward: float) -> None:
    cap = by_name[f"shoe_{kind}_left"].shape
    tab_t = limbs.SHOE_TAB[1]
    behind = tuple(sorted((wall_y, wall_y + inward * FOOT_WALL_PROBE_MM)))
    in_tab = tuple(sorted((wall_y - inward * 0.2, wall_y - inward * (tab_t - 0.2))))

    occupied, untabbed = [], []
    for x, z in p.MEASURED_FOOT_WALL_SPARE_HOLES:
        screw = _pin_through(x, z, behind)
        beside = box((x + 1.6, x + 3.4), in_tab, (z - 1.0, z + 1.0))
        if _common(left_foot_hardware, screw) > NO_VOLUME_MM3:
            occupied.append((x, z))
        hole_is_open = _common(cap, _pin_through(x, z, in_tab)) <= NO_VOLUME_MM3
        if not hole_is_open or _common(cap, beside) < beside.val().Volume() - NO_VOLUME_MM3:
            untabbed.append((x, z))

    assert occupied == []
    assert untabbed == []


def test_horn_window_leaves_wall_next_to_the_servo_case_screws() -> None:
    nearest = min(math.hypot(dz, dy) for dz, dy in frame.servo_screw_offsets())

    wall = nearest - frame.HORN_WINDOW_D / 2 - p.M2_CLEARANCE / 2

    assert wall >= 1.2
    assert limbs.HUB_DISC_D < frame.HORN_WINDOW_D


def test_servo_screw_pattern_matches_the_case_holes() -> None:
    offsets = frame.servo_screw_offsets()
    width, length = v.SERVO_CASE_HOLES

    assert sorted({dz for dz, _ in offsets}) == [-width / 2, width / 2]
    assert max(dy for _, dy in offsets) - min(dy for _, dy in offsets) == pytest.approx(length)
    assert max(dy for _, dy in offsets) < v.SERVO_AXIS_FROM_END


def test_lid_screws_sit_inside_the_tub_outline() -> None:
    for x, y in frame.lid_screw_points():
        assert abs(x) < p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS
        assert p.TUB_Y[0] < y < p.TUB_Y[1]


def test_head_rim_stays_inside_the_shell_section() -> None:
    a, b = head.rim_semi_axes()

    assert a < p.HEAD_WIDTH / 2 - p.HEAD_SHELL_THICKNESS
    assert b < p.HEAD_DEPTH / 2 - p.HEAD_SHELL_THICKNESS


def test_jetson_cartridge_is_deeper_than_the_pi_cartridge() -> None:
    assert frame.chest_front_y("jetson") < frame.chest_front_y("pi5")


def test_unknown_compute_board_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown compute board"):
        assembly.all_parts("laptop")


def test_toggle_rejects_a_panel_too_thick_for_its_nut() -> None:
    with pytest.raises(ValueError, match="no thread"):
        v.toggle(7.0)


def test_link_without_mass_is_rejected() -> None:
    with pytest.raises(ValueError, match="no mass"):
        checks.link_properties([], ("nothing",))


def test_fuse_all_rejects_pieces_that_do_not_touch() -> None:
    apart = [box((0, 1), (0, 1), (0, 1)), box((5, 6), (0, 1), (0, 1))]

    with pytest.raises(GeometryError, match="expected one solid"):
        fuse_all(apart, "two_cubes")


def test_box_and_prism_reject_reversed_ranges() -> None:
    with pytest.raises(GeometryError, match="non-positive"):
        box((1, 0), (0, 1), (0, 1))
    with pytest.raises(GeometryError, match="non-positive"):
        prism_y([(0, 0), (1, 0), (0, 1)], (2, 1))


@pytest.mark.parametrize("path, group", [
    (["PhoneBot_Asm", "Foot"], "printed"),
    (["PhoneBot_Asm", "NONE"], "servo"),
    (["PhoneBot_Asm", "M2.5x12-FlatHead"], "fastener"),
    (["PhoneBot_Asm", "Part 7"], "bearing"),
    (["PhoneBot_Asm", "Body_Asm <1>", "TorsoBase"], "torso_base"),
    (["PhoneBot_Asm", "Body_Asm <1>", "Phone"], "orig_phone"),
    (["PhoneBot_Asm", "Body_Asm <1>", "ROBOTIS_U2D2-1/U2D2.ASM-1/PCB_U2D2.PRT-1-solid1"], "u2d2"),
    (["PhoneBot_Asm", "Body_Asm <1>", "ElectronicsFrame"], "orig_upper"),
])
def test_step_parts_are_sorted_into_the_right_group(path: list[str], group: str) -> None:
    assert base.classify(path) == group


def test_projection_maps_millimetres_to_pixels() -> None:
    import numpy as np

    proj = Projection(np.zeros(3), np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 0.5, (200, 100))

    assert proj.to_px((10.0, 99.0, 20.0)) == (120.0, 10.0)


def test_printed_mass_uses_density_and_fill() -> None:
    cube = cq.Workplane("XY").box(10, 10, 10)

    part = m.printed_part("cube", cube, density=1.0e-3, fill=0.5)

    assert part.mass_g == pytest.approx(0.5)
    assert part.center() == pytest.approx((0.0, 0.0, 0.0), abs=1e-6)
