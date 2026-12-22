"""Findings of the fit, build and code reviews that followed the circuit-parts round, as tests.

The limits are requirements, written as their own constants.
"""
from __future__ import annotations

from types import MappingProxyType

import cadquery as cq
import probes
import pytest
from probes import NO_VOLUME_MM3, common, flat_overhangs, is_solid_there, parts_hit, pin_through

from cad import assembly, checks, frame, model as m, params as p, render, vitamins as v
from cad.solid import box, rod

# Everything that comes off with the lid: the head (neck post, wheel, head form and its fasteners, the
# dressed envelope) and the snap studs, which sit under the lid screws.
HEAD_FORM_PARTS = (*(f"head_form_rib_{angle:03d}" for angle in p.HEAD_FORM_RIB_ANGLES), "head_form_hoop_minus_x",
                   "head_form_hoop_plus_x", "head_form_crown_ring", "head_form_chin_ring", "head_form_crown_arc_a",
                   "head_form_crown_arc_b", "head_form_fasteners")
LID_OFF = ("top_deck", "neck_post", "head_wheel", "head_shell", "shoulder_snaps", *HEAD_FORM_PARTS)
ARM_SIDES = ("left", "right")
ARM_LIMIT_MARGIN_DEG = 5.0          # the first contact has to lie at least this far beyond the swing limit
LEAD_D = 3.5                        # one 16 AWG lead of a fuse holder with its insulation
MIN_LEAD_STRAIGHT_MM = 5.0          # straight run a lead needs before it can turn (the holders that can be
#   wired today have 5.1 to 5.7 mm; a 16 AWG lead wants 8 to 10 mm, so this is a floor, not a comfort value)
FUSES_WITH_LEAD_ROOM = ("fuse_f1_main", "fuse_f3_motor", "fuse_f6_5v")   # F2, F4, F5 are PPTCs in the harness
STACK_TOP_FUSE = "fuse_f3_motor"    # the upper holder of the front-left stack; F1 is under it
PI_HEADER_X = (-5.5, 45.5)          # 40-pin header of the Pi 5 as placed in the cartridge (stand-in block)
PI_HEADER_Z = (374.0, 379.0)
PI_HEADER_PIN_MM = 8.5              # pin tips above the board
PI_HEADER_PLUG_MM = 18.0            # behind the pin tips: a 14 mm crimp housing plus the first wire bend
LOCK_HEAD_D = 5.5                   # M3 socket head cap screw (ISO 4762): head 5.5 mm across, 3 mm high
LOCK_HEAD_LENGTH = 3.0
LOCK_SCREW_LENGTH = 15.0            # M3 x 12 with its head: what has to slide into the lug from the front
LOCK_SHANK_MM = 12.0                # M3 x 12: shank length from under the head (the head sits on the lug seat)
LOCK_SHANK_D = 3.0
MIN_SCREW_TIP_ROOM_MM = 0.5         # free bore beyond the tip: length tolerance and lug or seat compression
HEX_KEY_ACROSS_CORNERS = 2.89       # 2.5 mm hex key
MIN_LOCK_SKIN_MM = 1.0              # chest side wall left outside the lock-screw head bore
OLD_DRIVER_PROBE_HALF = 2.5         # front wall round the old x 48.5 driver axis must be closed again
MIN_SHARED_MM3 = 1.0                # a keep-out counts as entered above this (as in the interference check)
TRAY_LIFT_STEPS_MM = (0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 10.0, 15.0, 20.0, 25.0, 30.0, 40.0)
TRAY_GROUP = ("wiring_tray", "terminal_j0_a", "terminal_j0_b", "terminal_j1", "terminal_j2")
TIE_BAND_MM = 1.0                   # thickness of a cable tie band round the stack
TIE_BEHIND_GAP_MM = 0.05            # the band behind the stack starts this far behind the slot's front edge,
#   past the right shoulder servo's end (as the behind-the-stack probe of test_tie_paths_are_open_on_both_sides)
SPEAKER_PLUG_D = 7.8                # the lead's plug, just under the 8 mm grommet hole
SPEAKER_PLUG_INSIDE_MM = 12.0       # straight depth the plug needs inside the plate before it can turn
SPEAKER_PLUG_OUTSIDE_MM = 3.0
MIN_STOP_SLOT_WALL_MM = 1.5         # print left between the stop's screw hole and its tie slot
MAX_STOP_SCREW_LOAD_RATIO = 1.0     # screw tension per unit of pack force when the pack hits the stop
BATTERY_LIFT_MM = 6.0               # the pack can rise this far under the tub deck
BATTERY_SWEEP_MM = 15.0
MIN_STOP_BITE_MM3 = 100.0
# Regression floors just under the measured 0.61 / 0.18 m/s2. NOT a requirement that is met: 0.18 m/s2 is
# about 0.02 g, so on the Jetson build any yaw acceleration is carried by the horn screws, not by the bearing.
# The mass-model update (robe bodice at y -16 instead of a costume at y -8, head cover +10 g and cap +5 g on the
# forward head) took the Jetson value from 0.18 to 0.16 m/s2; its floor moved 0.17 -> 0.15 (owner waiver).
MIN_YAW_OVERTURN_MS2 = MappingProxyType({"pi5": 0.60, "jetson": 0.15})
MAX_TRAY_OVERHANG_MM2 = 1300.0      # wiring tray as modelled, cradle on the bed (measured about 1250)
PRINT_BED_MM = 220.0
FIXED_TOP_TOLERANCE_MM = 0.1


def _lead_end_probe(shape: cq.Shape, pull: tuple[int, int, int]) -> cq.Workplane:
    """One lead leaving the end opposite the fuse, on the holder's long axis."""
    outline = shape.BoundingBox()
    axis = next(index for index, sign in enumerate(pull) if sign)
    start = [outline.center.x, outline.center.y, outline.center.z]
    low = (outline.xmin, outline.ymin, outline.zmin)[axis]
    high = (outline.xmax, outline.ymax, outline.zmax)[axis]
    start[axis] = low - MIN_LEAD_STRAIGHT_MM if pull[axis] > 0 else high
    return rod("XYZ"[axis], (start[0], start[1], start[2]), MIN_LEAD_STRAIGHT_MM, LEAD_D)


def _entered(probe: cq.Workplane, built: list[m.Part], ignore: tuple[str, ...]) -> list[str]:
    return sorted(part.name for part in built
                  if part.name not in ignore and common(part.shape, probe) > MIN_SHARED_MM3)


# --- arm sweep ---------------------------------------------------------------------------------

@pytest.mark.parametrize("side", ARM_SIDES)
def test_arm_swings_freely_up_to_its_limit_and_meets_only_the_head_shell_beyond(parts: list[m.Part],
                                                                                 side: str) -> None:
    forward, backward = p.ARM_SWING_LIMIT_FORWARD_DEG, p.ARM_SWING_LIMIT_DEG     # forward: negative angles

    hits = checks.arm_sweep(parts, side)

    inside = {angle: names for angle, names in hits.items() if checks.within_arm_swing(int(angle))}
    beyond = {angle: names for angle, names in hits.items() if not checks.within_arm_swing(int(angle))}
    assert inside == {}
    assert beyond, "the sweep found no contact at all: it cannot be trusted"
    assert all(names == ["head_shell"] for names in beyond.values())
    assert max(int(angle) for angle in beyond if int(angle) < 0) <= -forward - ARM_LIMIT_MARGIN_DEG
    assert min(int(angle) for angle in beyond if int(angle) > 0) >= backward + ARM_LIMIT_MARGIN_DEG


def test_arm_sweep_angles_cover_the_full_turn_once() -> None:
    angles = checks.ARM_ANGLES

    assert len({angle % 360 for angle in angles}) == len(angles) == 360 // checks.ARM_ANGLE_STEP
    assert {0, 90, -90, 180} <= set(angles)


def test_arm_sweep_rejects_an_unknown_side(parts: list[m.Part]) -> None:
    with pytest.raises(ValueError, match="arm side"):
        checks.arm_sweep(parts, "middle")


# --- yaw clearance measured from the model -------------------------------------------------------

def test_fixed_top_constant_is_the_top_of_the_printed_lower_body(by_name: dict[str, m.Part]) -> None:
    top = by_name["phonebot_printed"].shape.BoundingBox().zmax

    assert p.MEASURED_FIXED_TOP_Z == pytest.approx(top, abs=FIXED_TOP_TOLERANCE_MM)


def test_yaw_check_measures_the_fixed_parts_under_the_swept_ring(parts: list[m.Part]) -> None:
    riser = m.Part("phonebot_printed_riser", box((85.0, 95.0), (-5.0, 5.0), (290.0, 304.0)).val(), m.BASE,
                   m.COLOR_BASE_PRINT, 1.0)
    hand_low = min(part.shape.BoundingBox().zmin for part in parts if part.name.startswith("arm_"))

    plain = checks.yaw_clearance(parts)
    raised = checks.yaw_clearance([*parts, riser])

    assert plain["gap_mm"] == pytest.approx(hand_low - p.MEASURED_FIXED_TOP_Z, abs=0.1)
    assert raised["highest_fixed_z"] == pytest.approx(304.0, abs=0.05)
    assert raised["gap_mm"] == pytest.approx(hand_low - 304.0, abs=0.1)


def test_yaw_check_ignores_fixed_parts_that_the_rotating_part_never_passes_over(parts: list[m.Part]) -> None:
    on_axis = m.Part("phonebot_printed_post", rod("Z", (0.0, 0.0, 290.0), 14.0, 8.0).val(), m.BASE,
                     m.COLOR_BASE_PRINT, 1.0)

    clearance = checks.yaw_clearance([*parts, on_axis])

    assert clearance["lowest_rotating_part"].startswith("arm_")
    assert clearance["gap_mm"] == pytest.approx(checks.yaw_clearance(parts)["gap_mm"])


# --- wiring tray ---------------------------------------------------------------------------------

def test_wiring_tray_lifts_straight_out_with_its_terminals_while_the_cartridge_and_fuses_stay(
        parts: list[m.Part], by_name: dict[str, m.Part]) -> None:
    """Lid off and the two tray screws out; the chest cartridge and every fuse holder stay where they are."""
    staying = (*TRAY_GROUP, *LID_OFF)
    blocked = {}
    for lift in TRAY_LIFT_STEPS_MM:
        hits = {name for item in TRAY_GROUP
                for name in parts_hit(by_name[item].shape.translate((0.0, 0.0, lift)), parts, ignore=staying)}
        if hits:
            blocked[lift] = sorted(hits)

    assert blocked == {}


def test_tray_note_says_what_comes_off_first_and_how_it_prints(by_name: dict[str, m.Part]) -> None:
    note = by_name["wiring_tray"].note

    assert "no fuse is tied to the tray" in note and "cartridge stays" in note
    assert "F1" in note and "F3" in note and "F2-F5" not in note
    assert "cradle on the bed" in note


def test_wiring_tray_as_modelled_keeps_its_supported_area_under_a_ceiling(by_name: dict[str, m.Part]) -> None:
    overhangs = flat_overhangs(by_name["wiring_tray"].shape)

    assert sum(area for _, area in overhangs) <= MAX_TRAY_OVERHANG_MM2


# --- fuse holders: lead end -----------------------------------------------------------------------

@pytest.mark.parametrize(("compute", "name"), [(compute, name) for compute in assembly.COMPUTE_BOARDS
                                                for name in FUSES_WITH_LEAD_ROOM
                                                if name in p.CIRCUIT_SEATS or compute == "pi5"])
def test_fuse_holder_lead_has_a_straight_run_before_it_must_turn(builds: dict[str, dict[str, m.Part]],
                                                                  compute: str, name: str) -> None:
    built = builds[compute]
    seat = {**p.CIRCUIT_SEATS, **p.PI5_ONLY_SEATS}[name]

    lead = _lead_end_probe(built[name].shape, seat.pull)

    assert parts_hit(lead, list(built.values()), ignore=(name, *LID_OFF)) == []


def test_stack_tie_bands_pass_in_front_of_and_over_the_fuse_stack_at_both_slots(parts: list[m.Part],
                                                                                  by_name: dict[str, m.Part]) -> None:
    # Arrange: the ties hold F1, F3 and the harness PPTCs lying on F3, so the band runs over the PPTC layer
    bottom, top = (by_name[name].shape.BoundingBox() for name in ("fuse_f1_main", STACK_TOP_FUSE))
    pptc = p.PPTC_ENVELOPE
    _, slot_l = frame.TIE_SLOT
    deck_top = p.MEASURED_TB_TOP_Z + p.DECK_THICKNESS
    back = frame.STACK_TIE_Y + TIE_BEHIND_GAP_MM + TIE_BAND_MM     # where the band runs down behind the stack
    # Act
    fronts = [box((x, x + slot_l), (bottom.ymin - TIE_BAND_MM, bottom.ymin), (deck_top, pptc.z[1]))
              for x in frame.STACK_TIE_X]
    overs = [box((x, x + slot_l), (bottom.ymin, back), (pptc.z[1], pptc.z[1] + TIE_BAND_MM))
             for x in frame.STACK_TIE_X]
    layer = box(pptc.x, pptc.y, pptc.z)
    # Assert
    assert bottom.zmin == pytest.approx(deck_top, abs=0.2) and top.zmin >= bottom.zmax     # F3 stands on F1
    assert top.zmax <= pptc.z[0] and checks.PPTC_SET_CENTER[2] == pytest.approx(sum(pptc.z) / 2, abs=1.0)
    assert [parts_hit(band, parts, ignore=LID_OFF) for band in (*fronts, *overs, layer)] == [[]] * 5


# --- compute boards: plugs and tools ----------------------------------------------------------------

def test_pi_header_plug_and_its_wires_have_room_behind_the_pins(parts: list[m.Part],
                                                                 by_name: dict[str, m.Part]) -> None:
    board_top = frame.chest_front_y("pi5") + p.CHEST_WALL + p.COMPUTE_STANDOFF + v.PCB_THICKNESS
    tips = board_top + PI_HEADER_PIN_MM

    header = box(PI_HEADER_X, (board_top + 0.5, tips - 0.5), PI_HEADER_Z)
    plug = box(PI_HEADER_X, (tips, tips + PI_HEADER_PLUG_MM), PI_HEADER_Z)

    assert is_solid_there(by_name["compute_pi5"].shape, header)             # the header is where the probe starts
    assert _entered(plug, parts, ignore=("compute_pi5",)) == []


@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_chest_lock_screws_and_their_hex_key_miss_everything_in_the_cartridge(
        builds: dict[str, dict[str, m.Part]], compute: str) -> None:
    built = list(builds[compute].values())
    front = frame.chest_front_y(compute)
    seat_y = p.TUB_Y[0] - frame.LUG_DEPTH
    ignore = (f"chest_box_{compute}", "torso_tub")

    keys = [rod("Y", (side * p.CHEST_LOCK_X, front - 1.0, frame.CHEST_SCREW_Z), seat_y - front + 1.0, p.LOCK_KEY_BORE)
            for side in (1, -1)]
    heads = [rod("Y", (side * p.CHEST_LOCK_X, seat_y - LOCK_HEAD_LENGTH, frame.CHEST_SCREW_Z), LOCK_HEAD_LENGTH,
                  LOCK_HEAD_D) for side in (1, -1)]

    assert p.LOCK_KEY_BORE > HEX_KEY_ACROSS_CORNERS
    assert [parts_hit(path, built, ignore=ignore) for path in (*keys, *heads)] == [[], [], [], []]


@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_chest_lock_bores_sit_on_the_new_axis_and_the_old_driver_bore_is_gone(
        builds: dict[str, dict[str, m.Part]], compute: str) -> None:
    chest, tub = (builds[compute][name].shape for name in (f"chest_box_{compute}", "torso_tub"))
    front, z = frame.chest_front_y(compute), frame.CHEST_SCREW_Z
    old_x = p.TUB_HALF_WIDTH - p.SIDE_PLATE_THICKNESS - frame.CORNER_BLOCK / 2
    wall = (front + 0.1, front + p.CHEST_WALL - 0.1)
    lug = (p.TUB_Y[0] - frame.LUG_DEPTH + 0.1, p.TUB_Y[0] - 0.1)
    insert = (p.TUB_Y[0] + 0.1, p.TUB_Y[0] + frame.CHEST_INSERT_DEPTH - 0.1)

    open_paths = [pin_through(sx * p.CHEST_LOCK_X, z, y) for sx in (1, -1) for y in (wall, lug)]
    old_wall = box((old_x - OLD_DRIVER_PROBE_HALF, old_x + OLD_DRIVER_PROBE_HALF), wall, (z - 1.0, z + 1.0))   # +X:
    #   on the -X side the microphone cable slot runs through the old axis

    assert all(common(chest, pin) == pytest.approx(0.0, abs=NO_VOLUME_MM3) for pin in open_paths)
    assert all(common(tub, pin_through(sx * p.CHEST_LOCK_X, z, insert)) == pytest.approx(0.0, abs=NO_VOLUME_MM3)
               for sx in (1, -1))
    assert is_solid_there(chest, old_wall)


def _mirrored(sign: int, inner: float, outer: float) -> tuple[float, float]:
    """X range from `inner` to `outer` (both positive) on the side given by `sign`."""
    return (inner, outer) if sign > 0 else (-outer, -inner)


def _lock_skins(compute: str, sign: int) -> tuple[cq.Workplane, cq.Workplane, cq.Workplane]:
    """Tub skin outside the insert bore, chest skin outside the key channel and outside the whole head pocket."""
    front, z, x = frame.chest_front_y(compute), frame.CHEST_SCREW_Z, p.CHEST_LOCK_X
    outer = p.TUB_HALF_WIDTH - 0.05
    pocket_half = frame.LOCK_HEAD_POCKET_D / 2 - 0.05
    tub_skin = box(_mirrored(sign, x + p.M3_INSERT_BORE / 2 + 0.05, outer),
                   (p.TUB_Y[0], p.TUB_Y[0] + frame.CHEST_INSERT_DEPTH), (z - 1.0, z + 1.0))
    key_skin = box(_mirrored(sign, x + p.LOCK_KEY_BORE / 2 + 0.05, outer),
                   (front + 0.05, front + p.CHEST_WALL - 0.05), (z - 1.0, z + 1.0))
    head_skin = box(_mirrored(sign, x + frame.LOCK_HEAD_POCKET_D / 2 + 0.05, outer),
                    (front + p.CHEST_WALL + 0.05, p.TUB_Y[0] - frame.LUG_DEPTH), (z - pocket_half, z + pocket_half))
    return tub_skin, key_skin, head_skin


@pytest.mark.parametrize("sign", (1, -1))
@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_side_walls_keep_a_skin_outside_the_lock_bores(builds: dict[str, dict[str, m.Part]], compute: str,
                                                        sign: int) -> None:
    # Arrange
    chest, tub = (builds[compute][name].shape for name in (f"chest_box_{compute}", "torso_tub"))
    # Act
    tub_skin, key_skin, head_skin = _lock_skins(compute, sign)
    # Assert: on both sides, and over the full height of the head pocket (no port window may run through it)
    assert p.TUB_HALF_WIDTH - p.CHEST_LOCK_X - frame.LOCK_HEAD_POCKET_D / 2 >= MIN_LOCK_SKIN_MM
    assert [is_solid_there(tub, tub_skin), is_solid_there(chest, key_skin), is_solid_there(chest, head_skin)] == \
        [True, True, True]


@pytest.mark.parametrize("sign", (1, -1))
@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_lock_lug_keeps_a_full_wall_round_its_hole_under_the_screw_head(builds: dict[str, dict[str, m.Part]],
                                                                        compute: str, sign: int) -> None:
    # Arrange
    chest = builds[compute][f"chest_box_{compute}"].shape
    seat_y = p.TUB_Y[0] - frame.LUG_DEPTH
    _, oring_depth = frame.ORING_COUNTERBORE
    start, length = seat_y + 0.05, frame.LUG_DEPTH - oring_depth - 0.1
    centre = (sign * p.CHEST_LOCK_X, start, frame.CHEST_SCREW_Z)
    # Act: the ring the M3 head bears on, from the hole edge out to the head's own diameter, through the lug
    ring = rod("Y", centre, length, LOCK_HEAD_D).cut(rod("Y", centre, length, p.M3_CLEARANCE + 0.1))
    # Assert
    assert (LOCK_HEAD_D - p.M3_CLEARANCE) / 2 >= MIN_LOCK_SKIN_MM
    assert is_solid_there(chest, ring)


@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_lock_screw_tip_stops_short_of_the_bottom_of_its_insert_bore(builds: dict[str, dict[str, m.Part]],
                                                                     compute: str) -> None:
    # Arrange
    tub = builds[compute]["torso_tub"].shape
    seat_y = p.TUB_Y[0] - frame.LUG_DEPTH
    tip_y = seat_y + LOCK_SHANK_MM
    # Act: the room beyond the tip of an M3 x 12 at the long end of its tolerance
    room = [rod("Y", (sx * p.CHEST_LOCK_X, tip_y, frame.CHEST_SCREW_Z), MIN_SCREW_TIP_ROOM_MM, LOCK_SHANK_D)
            for sx in (1, -1)]
    # Assert
    assert [common(tub, probe) for probe in room] == pytest.approx([0.0, 0.0], abs=NO_VOLUME_MM3)


@pytest.mark.parametrize("compute", assembly.COMPUTE_BOARDS)
def test_captive_lock_screw_can_be_fitted_from_inside_the_empty_cartridge(
        builds: dict[str, dict[str, m.Part]], compute: str) -> None:
    chest = builds[compute][f"chest_box_{compute}"].shape
    inner_front = frame.chest_front_y(compute) + p.CHEST_WALL
    seat_y = p.TUB_Y[0] - frame.LUG_DEPTH

    paths = [rod("Y", (sx * p.CHEST_LOCK_X, inner_front + 0.05, frame.CHEST_SCREW_Z), seat_y - inner_front - 0.05,
                 LOCK_HEAD_D) for sx in (1, -1)]

    assert seat_y - inner_front >= LOCK_SCREW_LENGTH
    assert [common(chest, path) for path in paths] == pytest.approx([0.0, 0.0], abs=NO_VOLUME_MM3)


# --- rear plate: speaker lead -----------------------------------------------------------------------

def test_speaker_plug_passes_the_rear_plate_and_has_depth_to_turn(parts: list[m.Part]) -> None:
    x, z = p.SPEAKER_LEAD_HOLE
    inside_face = p.TUB_Y[1] - p.SIDE_PLATE_THICKNESS
    length = SPEAKER_PLUG_INSIDE_MM + p.SIDE_PLATE_THICKNESS + SPEAKER_PLUG_OUTSIDE_MM

    plug = rod("Y", (x, inside_face - SPEAKER_PLUG_INSIDE_MM, z), length, SPEAKER_PLUG_D)

    assert parts_hit(plug, parts, ignore=LID_OFF) == []


# --- battery stop -------------------------------------------------------------------------------------

def test_battery_stop_keeps_wall_between_its_screw_hole_and_its_tie_slot(by_name: dict[str, m.Part]) -> None:
    stop = by_name["battery_stop"].shape
    _, (screw_x, screw_y), _ = p.MEASURED_TB_TRAY_SPARE_HOLES
    hole_r = p.M3_CLEARANCE / 2 + 0.05
    slot_z = frame.BATTERY_STOP_TIE_Z

    ring = (cq.Workplane("XY").workplane(offset=slot_z - 0.5).center(screw_x, screw_y)
            .circle(hole_r + MIN_STOP_SLOT_WALL_MM).circle(hole_r).extrude(frame.TIE_SLOT[0] + 1.0))

    assert is_solid_there(stop, ring)


def test_battery_stop_screw_is_not_loaded_beyond_the_pack_force(by_name: dict[str, m.Part]) -> None:
    """The block tips about its outer bottom edge when the pack hits it; the screw holds it down."""
    stop, pack = by_name["battery_stop"].shape.BoundingBox(), by_name["battery_3s"].shape.BoundingBox()
    floor_top = p.MEASURED_TB_TRAY_FLOOR_Z[1]
    _, (screw_x, _), _ = p.MEASURED_TB_TRAY_SPARE_HOLES

    contact_height = (max(pack.zmin, floor_top) + min(pack.zmax, stop.zmax)) / 2 - floor_top
    lever = screw_x - stop.xmin

    assert contact_height / lever <= MAX_STOP_SCREW_LOAD_RATIO


def test_battery_lifted_under_the_deck_still_meets_the_stop(by_name: dict[str, m.Part]) -> None:
    battery, stop = by_name["battery_3s"].shape, by_name["battery_stop"].shape

    bite = common(stop, battery.translate((-BATTERY_SWEEP_MM, 0.0, BATTERY_LIFT_MM)))

    assert bite > MIN_STOP_BITE_MM3


def test_battery_stop_note_names_the_insert_the_tray_hole_takes_and_the_end_pad(by_name: dict[str, m.Part]) -> None:
    note = by_name["battery_stop"].note

    assert "5.6 x 3.8" in note and "5 x 4" not in note
    assert "foam" in note and "+X" in note


# --- margins that had no floor ---------------------------------------------------------------------

def test_yaw_overturn_margin_does_not_fall_below_the_last_measured_state(
        builds: dict[str, dict[str, m.Part]]) -> None:
    margins = {compute: checks.summarize(checks.mass_rows(list(built.values())))["yaw_overturn_accel_ms2"]
               for compute, built in builds.items()}

    assert all(margins[compute] >= floor for compute, floor in MIN_YAW_OVERTURN_MS2.items()), margins


def test_every_printed_part_fits_the_print_bed(build: tuple[str, list[m.Part]]) -> None:
    _, built = build
    sizes = {part.name: part.shape.BoundingBox() for part in built if part.kind == m.PRINTED}

    too_big = [name for name, outline in sizes.items()
               if max(outline.xlen, outline.ylen, outline.zlen) > PRINT_BED_MM]

    assert sizes and too_big == []


def test_cartridge_note_gives_the_pad_screw_gauge_its_tolerance(build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    note = next(part.note for part in built if part.name == f"chest_box_{compute}")

    assert "+0.1 / -0.0" in note


# --- microphone header, located through the board's own placement ------------------------------------

def test_microphone_header_plug_meets_no_wall_where_the_placed_board_has_its_header(
        build: tuple[str, list[m.Part]]) -> None:
    compute, built = build
    chest = next(part.shape for part in built if part.name == f"chest_box_{compute}")
    mic = next(part.shape for part in built if part.name == "mic_board").BoundingBox()
    cx, cy, sx, sy = v.MIC_HEADER
    front = frame.chest_front_y(compute)

    on_board = cq.Workplane("XY").box(sx, sy, 1.0, centered=(True, True, False)).translate((cx, cy, 0.0))
    placed = assembly._toward_plus_y(on_board).translate((0.0, mic.ymin, p.MIC_BOARD_CENTER_Z)).val().BoundingBox()
    plug = box((placed.xmin, placed.xmax), (front - 1.0, front + p.CHEST_WALL + 1.0), (placed.zmin, placed.zmax))

    assert mic.xmin - 0.01 <= placed.xmin and placed.xmax <= mic.xmax + 0.01          # the header is on the board
    assert common(chest, plug) == pytest.approx(0.0, abs=NO_VOLUME_MM3)


# --- code rules -------------------------------------------------------------------------------------

def _refuse(a: cq.Shape, b: cq.Shape) -> float:
    raise checks.OverlapError("stand-in kernel failure")


def test_a_probe_the_kernel_cannot_evaluate_raises_instead_of_reading_as_free(
        monkeypatch: pytest.MonkeyPatch) -> None:
    cube = cq.Workplane("XY").box(10.0, 10.0, 10.0).val()
    monkeypatch.setattr(checks, "_overlap_volume", _refuse)

    with pytest.raises(checks.OverlapError):
        probes.common(cube, cube.translate((5.0, 0.0, 0.0)))


def test_shared_tables_cannot_be_changed_at_run_time() -> None:
    tables = (v.SPEC, p.CHEST_INNER_DEPTH, p.COMPUTE_CENTER_Z, p.COMPUTE_OFFSET_X, checks.ARM_SIDES)

    for table in tables:
        with pytest.raises(TypeError):
            table["pi5"] = None          # type: ignore[index]


def test_compute_tables_all_cover_the_same_boards() -> None:
    tables = (p.CHEST_INNER_DEPTH, p.COMPUTE_CENTER_Z, p.COMPUTE_OFFSET_X, frame.ROOF_SLOTS)

    assert all(set(table) == set(assembly.COMPUTE_BOARDS) for table in tables)
    assert set(assembly.COMPUTE_BOARDS) <= set(v.SPEC)


def test_torso_yaw_works_for_any_angle_not_only_quarter_turns() -> None:
    rows = [{"name": "upper", "mass_g": 1.0, "center": [10.0, 0.0, 400.0], "turns_with_torso": True}]

    turned = checks.torso_yawed(rows, 60)

    assert turned[0]["center"] == pytest.approx([5.0, 8.6603, 400.0], abs=1e-3)


def _report(overlaps: list[dict], gap: float, arm_hits: dict[str, list[str]]) -> dict:
    return {"interferences": {"overlaps": overlaps, "failed_pairs": []}, "yaw_clearance": {"gap_mm": gap},
            "arm_sweep_collisions": {"left": arm_hits, "right": {}}}


def test_check_failures_name_overlaps_a_thin_yaw_gap_and_an_arm_hit_inside_its_range() -> None:
    clean = _report([], 6.5, {"170": ["head_shell"]})
    bad = _report([{"a": "x", "b": "y", "overlap_mm3": 2.0}], 3.0, {"90": ["torso_tub"]})

    assert checks.failures(clean) == []
    assert len(checks.failures(bad)) == 3
    # forward (negative) the range ends at ARM_SWING_LIMIT_FORWARD_DEG, backward at ARM_SWING_LIMIT_DEG
    assert checks.failures(_report([], 6.5, {"-140": ["head_shell"], "145": ["head_shell"]})) == [
        "left arm at 145 deg meets head_shell"]
    assert len(checks.failures(_report([], 6.5, {"-135": ["head_shell"]}))) == 1


def test_checks_command_exits_non_zero_when_a_check_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    summary = {"total_g": 1.0}
    slipped = {"total_g": 2.0, "hip_roll_index_vs_sim_limit": 1.0}
    reports = {"pi5": {**_report([], 6.5, {}), "summary": summary, "summary_if_assumptions_slip": slipped},
               "jetson": {**_report([], 1.0, {}), "summary": summary, "summary_if_assumptions_slip": slipped}}
    monkeypatch.setattr(checks, "run", lambda compute: reports[compute])

    assert checks.main([]) == 0
    assert checks.main(["jetson"]) == 1


def test_a_layer_with_its_own_shading_is_drawn_with_its_own_edge_width() -> None:
    cube = cq.Workplane("XY").box(10.0, 10.0, 10.0).val()
    scene, thick = render.Shading(edge_width=1.0), render.Shading(edge_width=3.0)

    plain = render._actors(render.Layer(cube, m.COLOR_METAL), scene)
    own = render._actors(render.Layer(cube, m.COLOR_METAL, shading=thick), scene)

    assert plain[1].GetProperty().GetLineWidth() == pytest.approx(1.0)
    assert own[1].GetProperty().GetLineWidth() == pytest.approx(3.0)
