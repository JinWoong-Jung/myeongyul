"""Hip guard: bed fit, fit on the pelvis, clearance to the legs, the turning torso, the arms and the cloth, mass.

Each requirement is its own constant here, so the tests do not only read back the code under test.
"""
from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

import cadquery as cq
import numpy as np
import pytest
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location

from cad import assembly, checks, model as m, params as p
from cad.solid import GeometryError, box, rod
from concept import costume
from cad import hip_guard as hg

MAX_PRINT_HEIGHT_MM = 50.0
NO_VOLUME_MM3 = 0.01
FLAT_DOWN = -0.999
LEG_MARGIN_MM = 4.0                    # every leg sweep, including the mechanical hip-yaw and hip-roll limits
EXACT_TOLERANCE_MM = 0.1               # sampled leg distance against the exact OCC distance
WORST_BRACKET_GAP_MM = 4.373           # independent review, exact OCC at the worst hip yaw
TOUCHING_MM = 0.6                      # an exact distance under this counts as touching
KNEE_FORWARD_KICKS = ((0.0, 0.0, 60.0, -90.0), (0.0, 0.0, 90.0, -60.0), (0.0, 0.0, 123.0, -30.0))
TORSO_YAW_STEPS = tuple(range(-90, 91, 15))
ARM_SWINGS = (-135, -90, -45, 0, 45, 90, 150)
TORSO_YAWS_FOR_ARMS = (-90, -45, 0, 45, 90)
TURNING_PART_MAX_Z = 340.0             # turning parts that start above this are far over the guard
BATTERY_EXIT_X = -200.0
ARM_MARGIN_MM = 5.0
BATTERY_MARGIN_MM = 5.0
DRIVER_D = 5.0                         # screwdriver shaft
DRIVER_REACH_MM = 120.0
GUARD_HEIGHTS = (289.0, 291.0, 293.0, 295.0, 297.0)
WAIST_HEIGHTS = (297.5, 298.5, 305.0)  # over the hoop top: no cloth may lie inside the hoop here
REPO = Path(__file__).resolve().parents[1]
SOURCE_FOLDERS = ("cad", "concept", "figure")    # where a leftover PROPOSED_* name would still act
JACKET_SKIN_WALL_MM = 3.0             # the jacket as a thin skin (concept.costume.shirt_shell)
MIN_SHOE_ENGAGEMENT_MM = 3.5
MASS_BUDGET_G = 19.0
ADDED_SCREWS = 5                       # four tab screws and the rear lock screw (the front two are replaced)
HAND_ESTIMATE_TOLERANCE = 0.03         # relative; holes are left out of the hand estimate
LW_PLA_G_PER_MM3 = 0.60e-3             # foamed LW-PLA, printed solid in the 2.4 mm hoop walls
PLA_G_PER_MM3 = 1.24e-3
PLA_FILL = 0.8
FRONT_SCREW_D = 2.5
PIN_D = 1.9                            # thinner than an M2.5 tapping pilot (2.1)
TAB_SCREW_LENGTH_MM = 6.0              # M2.5 x 6 from below: the tip ends 6 mm over the tab bottom
THREAD_D = 2.3                         # what an M2.5 tapping screw cuts into
ORIGIN, UP = cq.Vector(0, 0, 0), cq.Vector(0, 0, 1)


def _turned(shape: cq.Shape, axis: str, angle: float) -> cq.Shape:
    vector = {"x": cq.Vector(1, 0, 0), "y": cq.Vector(0, 1, 0), "z": cq.Vector(0, 0, 1)}[axis]
    return shape.rotate(cq.Vector(0, 0, 0), vector, angle)


def _flat_overhangs(shape: cq.Shape) -> list[float]:
    """Heights above the bed of flat faces that look straight down."""
    bed = shape.BoundingBox().zmin
    return [face.BoundingBox().zmin - bed for face in shape.Faces()
            if face.geomType() == "PLANE" and face.normalAt().z < FLAT_DOWN
            and face.BoundingBox().zmin - bed > 0.01]


def _compound(shapes: Sequence[cq.Shape]) -> cq.Shape:
    return cq.Compound.makeCompound(list(shapes))


# --- printing ---------------------------------------------------------------------------------------------------
def test_every_piece_is_one_valid_solid(guard: dict[str, m.Part]) -> None:
    # Arrange / Act
    counts = {name: (len(part.shape.Solids()), part.shape.isValid()) for name, part in guard.items()}
    # Assert
    assert counts == {name: (1, True) for name in hg.PIECES}


@pytest.mark.parametrize("name", list(hg.PIECES))
def test_piece_fits_the_200_mm_safe_bed_zone_in_its_print_orientation(guard: dict[str, m.Part], name: str) -> None:
    # Arrange
    piece = hg.PIECES[name]
    axis, angle = piece.print_turn
    # Act
    outline = _turned(_turned(guard[name].shape, axis, angle), "z", piece.bed_turn_deg).BoundingBox()
    # Assert
    assert outline.xlen <= p.PRINT_BED_SAFE_MM and outline.ylen <= p.PRINT_BED_SAFE_MM
    assert outline.zlen <= MAX_PRINT_HEIGHT_MM


@pytest.mark.parametrize("name", list(hg.PIECES))
def test_piece_prints_without_supports(guard: dict[str, m.Part], name: str) -> None:
    # Arrange
    axis, angle = hg.PIECES[name].print_turn
    # Act
    overhangs = _flat_overhangs(_turned(guard[name].shape, axis, angle))
    # Assert
    assert overhangs == []


# --- fit on the pelvis ------------------------------------------------------------------------------------------
def test_guard_overlaps_no_phonebot_part_and_no_other_guard_piece(guard: dict[str, m.Part],
                                                                  robot: list[m.Part]) -> None:
    # Arrange
    lower_body = [part for part in robot if part.kind == m.BASE]
    # Act
    report = checks.interferences([*lower_body, *guard.values()])
    # Assert
    hits = [row for row in report["overlaps"] if "hip_guard_" in row["a"] + row["b"]]
    assert hits == [] and report["failed_pairs"] == []


def test_every_guard_solid_lies_inside_the_clearance_primitives(guard: dict[str, m.Part]) -> None:
    # Arrange
    first, *others = hg.clearance_solids()
    envelope = first.fuse(*others).clean()
    # Act
    outside = {name: part.shape.Volume() - hg.common_volume(part.shape, envelope) for name, part in guard.items()}
    # Assert
    assert all(volume < NO_VOLUME_MM3 for volume in outside.values()), outside


def test_front_jaw_lies_on_the_pelvis_nose_top(guard: dict[str, m.Part], pelvis_top: cq.Shape) -> None:
    # Arrange
    under_jaw = box((-3.0, 3.0), (-38.0, -36.0), (p.MEASURED_PELVIS_NOSE_TOP_Z - 0.2, p.MEASURED_PELVIS_NOSE_TOP_Z))
    jaw_footprint = box(p.HIP_GUARD_JAW.x, (p.MEASURED_PELVIS_NOSE_FRONT_Y, p.HIP_GUARD_JAW.y[1]),
                        (280.0, 300.0)).val()
    # Act
    jaw_bottom = guard["hip_guard_front_mount"].shape.intersect(jaw_footprint).BoundingBox().zmin
    support = hg.common_volume(pelvis_top, under_jaw.val())
    # Assert
    assert jaw_bottom == pytest.approx(p.MEASURED_PELVIS_NOSE_TOP_Z, abs=1e-6)
    assert support == pytest.approx(under_jaw.val().Volume(), rel=1e-3)


@pytest.mark.parametrize("x, y", p.MEASURED_TORSO_YAW_FRONT_SCREWS)
def test_front_mount_holes_line_up_with_the_torso_yaw_servo_screws(
        guard: dict[str, m.Part], pelvis_top: cq.Shape, phonebot_solids: list, x: float, y: float) -> None:
    # Arrange
    pin = rod("Z", (x, y, 292.6), 297.75 + 1.0 - 292.6, FRONT_SCREW_D - 0.1).val()
    screws = [solid for group, solid, outline in phonebot_solids if group == "fastener"
              and math.hypot(solid.Center().x - x, solid.Center().y - y) < 0.2
              and outline.zmax == pytest.approx(p.MEASURED_TORSO_YAW_SCREW_HEAD_Z, abs=0.05)]
    # Act
    in_mount = hg.common_volume(guard["hip_guard_front_mount"].shape, pin)
    in_pelvis = hg.common_volume(pelvis_top, pin)
    # Assert
    assert len(screws) == 1
    assert in_mount < NO_VOLUME_MM3 and in_pelvis < NO_VOLUME_MM3


def test_rear_mount_sits_in_the_pocket_behind_the_torso_yaw_servo(
        guard: dict[str, m.Part], pelvis_top: cq.Shape, pelvis_bottom: cq.Shape) -> None:
    # Arrange
    under = box((-3.0, 3.0), (12.0, 15.0), (p.MEASURED_PELVIS_BOTTOM_REAR_TOP_Z - 0.2,
                                            p.MEASURED_PELVIS_BOTTOM_REAR_TOP_Z)).val()
    over = box((-3.0, 3.0), (16.0, 21.0), (p.MEASURED_PELVIS_BOSS_UNDERSIDE_Z,
                                           p.MEASURED_PELVIS_BOSS_UNDERSIDE_Z + 0.2)).val()
    mount = guard["hip_guard_rear_mount"].shape
    # Act
    distances = {"pelvis_bottom": mount.distance(pelvis_bottom), "pelvis_top": mount.distance(pelvis_top)}
    # Assert
    assert hg.common_volume(pelvis_bottom, under) == pytest.approx(under.Volume(), rel=1e-3)
    assert hg.common_volume(pelvis_top, over) == pytest.approx(over.Volume(), rel=1e-3)
    assert all(0.15 <= gap <= 0.25 for gap in distances.values()), distances


def test_rear_shoe_rests_on_the_pelvis_bottom_tab_over_its_whole_engagement(
        guard: dict[str, m.Part], pelvis_bottom: cq.Shape) -> None:
    # Arrange: the shoe slides out backward; it is held up only while its bottom plate is over the tab
    shoe_front = guard["hip_guard_rear_mount"].shape.BoundingBox().ymin
    tab_end = pelvis_bottom.BoundingBox().ymax
    # Act
    engagement = hg.rear_shoe_engagement()
    # Assert: the travel the lock screw guards (without it the shoe would drop after this much backward slide)
    assert engagement == pytest.approx(tab_end - shoe_front, abs=0.01)
    assert engagement >= MIN_SHOE_ENGAGEMENT_MM


@pytest.mark.parametrize("side, end", [(1, "front"), (1, "rear"), (-1, "front"), (-1, "rear")])
def test_ring_tab_holes_line_up_with_the_mount_pilots(guard: dict[str, m.Part], side: int, end: str) -> None:
    # Arrange
    x = side * p.HIP_GUARD_PAD_HOLE_X[end]
    y = (-1 if end == "front" else 1) * p.HIP_GUARD_PAD_HOLE_ABS_Y
    ring = guard["hip_guard_ring_left" if side == 1 else "hip_guard_ring_right"].shape
    mount = guard[f"hip_guard_{end}_mount"].shape
    pin = rod("Z", (x, y, p.HIP_GUARD_TAB_Z[0] - 1.0), TAB_SCREW_LENGTH_MM + 1.0, PIN_D).val()
    thread = rod("Z", (x, y, 291.5), 3.0, THREAD_D).val()
    # Act / Assert
    assert hg.common_volume(ring, pin) < NO_VOLUME_MM3
    assert hg.common_volume(mount, pin) < NO_VOLUME_MM3
    assert hg.common_volume(mount, thread) > NO_VOLUME_MM3          # the pilot leaves material for the thread


# --- legs -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", list(hg.SWEEPS))
def test_swept_leg_clears_the_guard(name: str) -> None:
    # Arrange
    sweep = hg.SWEEPS[name]
    # Act
    gap, pose = hg.leg_clearance(sweep)
    # Assert
    assert gap >= LEG_MARGIN_MM, f"{name}: {gap:.2f} mm at yaw/roll/flex/knee {pose}"


def test_exact_bracket_distance_at_the_worst_hip_yaw_matches_the_sweep(guard: dict[str, m.Part]) -> None:
    # Arrange
    gap, pose = hg.leg_clearance(hg.SWEEPS["hip_yaw_full"])
    # Act
    exact = hg.posed_link_shape("yaw", pose).distance(_compound([part.shape for part in guard.values()]))
    # Assert
    assert exact == pytest.approx(gap, abs=EXACT_TOLERANCE_MM)
    assert exact == pytest.approx(WORST_BRACKET_GAP_MM, abs=EXACT_TOLERANCE_MM)
    assert exact >= LEG_MARGIN_MM


def test_every_pose_that_reaches_the_guard_has_the_shank_above_horizontal() -> None:
    # Arrange: mechanical hip pitch and knee (both ways), no shank rule
    sweep = hg.SHANK_RULE_SWEEP
    # Act
    contacts = hg.guard_contacts(sweep)
    # Assert: such poses exist inside the joint limits, and the shank rule excludes all of them
    assert contacts, "expected knee-folded-forward poses that reach the hoop front"
    assert all(hg.shank_above_horizontal(pose) for _, pose in contacts), [c for c in contacts
                                                                         if not hg.shank_above_horizontal(c[1])]


@pytest.mark.parametrize("pose", KNEE_FORWARD_KICKS)
def test_knee_forward_poses_inside_the_mechanical_limits_touch_the_guard(guard: dict[str, m.Part],
                                                                        pose: hg.Pose) -> None:
    # Arrange
    shield = _compound([part.shape for part in guard.values()])
    # Act
    exact = hg.posed_link_shape("shank", pose).distance(shield)
    # Assert: the guard is NOT clear of the legs at every mechanical pose; the shank rule is a constraint
    assert exact < TOUCHING_MM
    assert hg.shank_above_horizontal(pose)


def test_hip_brackets_stay_inside_the_hoop_at_any_hip_yaw() -> None:
    # Arrange
    band = (285.0, 297.0)
    # Act
    reach = hg.swept_radius_by_band(hg.SWEEPS["hip_yaw_full"], [band])[band]
    # Assert
    assert reach <= p.HIP_GUARD_RING_R[0] - LEG_MARGIN_MM


def test_leg_links_are_found_in_the_phonebot_groups() -> None:
    # Arrange / Act
    links = hg.leg_link_points()
    tops = {name: float(points[:, 2].max()) for name, points in links.items()}
    # Assert
    assert tops["yaw"] == pytest.approx(p.MEASURED_HIP_BRACKET_BOX.z[1], abs=0.5)
    assert tops["roll"] < p.MEASURED_HIP_ROLL_Z + 12.0
    assert tops["thigh"] < p.MEASURED_HIP_PITCH_Z + 12.0
    assert tops["shank"] < p.MEASURED_KNEE_Z + 12.0


# --- turning torso, arms, battery, screwdriver ------------------------------------------------------------------
def _turning(robot: list[m.Part]) -> list[m.Part]:
    return [part for part in robot if assembly.turns_with_torso(part.name) and part.kind != m.REFERENCE]


def test_turning_parts_keep_the_project_yaw_gap_to_the_guard(guard: dict[str, m.Part], robot: list[m.Part]) -> None:
    # Arrange: the front mount is the one written exception (owner sign-off), every other piece keeps 5 mm
    low = [part for part in _turning(robot) if part.shape.BoundingBox().zmin < TURNING_PART_MAX_Z]
    front = guard["hip_guard_front_mount"].shape
    others = _compound([part.shape for name, part in guard.items() if name != "hip_guard_front_mount"])
    # Act
    turned = [(part.name, yaw, _turned(part.shape, "z", yaw)) for part in low for yaw in TORSO_YAW_STEPS]
    to_front = {(name, yaw): shape.distance(front) for name, yaw, shape in turned}
    to_others = {(name, yaw): shape.distance(others) for name, yaw, shape in turned}
    # Assert
    worst_front, worst_other = min(to_front, key=to_front.get), min(to_others, key=to_others.get)
    assert to_others[worst_other] >= checks.MIN_YAW_GAP_MM, f"{worst_other}: {to_others[worst_other]:.2f} mm"
    waiver = checks.GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM
    assert to_front[worst_front] >= waiver, f"{worst_front}: {to_front[worst_front]:.2f}"


def test_project_yaw_checks_measure_every_guard_piece_and_pass_on_the_built_robot(
        build: tuple[str, list[m.Part]]) -> None:
    # Arrange: the built robot carries the guard as lower body (it is fixed to the pelvis)
    compute, built = build
    guard_names = [part.name for part in built if part.name.startswith("hip_guard_")]
    # Act
    report = checks.yaw_clearance(built)
    guard_rows = checks.guard_yaw_clearance(built)
    # Assert
    assert sorted(guard_names) == sorted(hg.PIECES), compute
    assert not any(assembly.turns_with_torso(name) for name in guard_names)
    assert report["gap_mm"] >= checks.MIN_YAW_GAP_MM, report
    assert sorted(row["guard_piece"] for row in guard_rows) == sorted(hg.PIECES)
    assert all(row["gap_mm"] >= row["required_mm"] for row in guard_rows), guard_rows
    assert {row["guard_piece"]: row["required_mm"] for row in guard_rows} == {
        name: checks.yaw_gap_required(name) for name in hg.PIECES}
    assert checks.yaw_gap_required("hip_guard_front_mount") == checks.GUARD_FRONT_MOUNT_YAW_GAP_WAIVER_MM


def test_project_guard_yaw_check_catches_a_turning_part_that_passes_too_close(guard: dict[str, m.Part]) -> None:
    # Arrange: a turning probe 1.25 mm over the rear mount's top (z 295.75), well under the 5 mm gap
    probe = m.printed_part("turning_probe", box((-3.0, 3.0), (50.0, 55.0), (297.0, 300.0)))
    built = [probe, *guard.values()]
    # Act
    rows = {row["guard_piece"]: row for row in checks.guard_yaw_clearance(built)}
    report = {"interferences": {"overlaps": [], "failed_pairs": []}, "yaw_clearance": {"gap_mm": 10.0},
              "arm_sweep_collisions": {}, "guard_yaw_clearance": list(rows.values())}
    # Assert
    assert rows["hip_guard_rear_mount"]["nearest_part"] == "turning_probe"
    assert rows["hip_guard_rear_mount"]["gap_mm"] == pytest.approx(297.0 - p.HIP_GUARD_REAR_TOP_Z, abs=0.05)
    assert any("hip_guard_rear_mount" in line and "turning_probe" in line for line in checks.failures(report))


def test_arms_clear_the_guard_over_their_swing_and_the_torso_yaw(guard: dict[str, m.Part], robot: list[m.Part]) -> None:
    # Arrange
    arms = [part.shape for part in robot if part.name in ("arm_left", "arm_right")]
    start, end = cq.Vector(0, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z), cq.Vector(1, p.SHOULDER_AXIS_Y, p.SHOULDER_AXIS_Z)
    shield = _compound([part.shape for part in guard.values()])
    # Act
    gaps = [_turned(arm.rotate(start, end, swing), "z", yaw).distance(shield)
            for arm in arms for swing in ARM_SWINGS for yaw in TORSO_YAWS_FOR_ARMS
            if checks.within_arm_swing(swing)]
    # Assert
    assert min(gaps) >= ARM_MARGIN_MM


def test_battery_exit_path_clears_the_guard(guard: dict[str, m.Part]) -> None:
    # Arrange
    pack = p.MEASURED_BATTERY
    path = box((BATTERY_EXIT_X, pack.x[1]), pack.y, pack.z).val()
    shield = _compound([part.shape for part in guard.values()])
    # Act
    gaps = [_turned(path, "z", yaw).distance(shield) for yaw in (-90, 0, 90)]
    # Assert
    assert min(gaps) >= BATTERY_MARGIN_MM


def _driver(x: float, y: float, z_from: float, z_to: float) -> cq.Shape:
    return rod("Z", (x, y, z_from), z_to - z_from, DRIVER_D).val()


def _blocked_by(line: cq.Shape, shapes: Sequence[cq.Shape]) -> bool:
    return any(hg.common_volume(shape, line) > NO_VOLUME_MM3 for shape in shapes)


@pytest.mark.parametrize("x, y", p.MEASURED_TORSO_YAW_FRONT_SCREWS)
def test_front_screws_are_reached_only_with_the_upper_body_off(robot: list[m.Part], x: float, y: float) -> None:
    # Arrange
    top = p.HIP_GUARD_JAW.z[1]
    line = _driver(x, y, top, top + DRIVER_REACH_MM)
    turning = [part.shape for part in _turning(robot)]
    fixed = [part.shape for part in robot if not assembly.turns_with_torso(part.name)]
    # Act
    blocked = {yaw: _blocked_by(line, [_turned(shape, "z", yaw) for shape in turning]) for yaw in TORSO_YAWS_FOR_ARMS}
    # Assert: blocked at every torso yaw, free once the upper body is lifted off; the assembly says so
    assert all(blocked.values()), blocked
    assert not _blocked_by(line, fixed)
    assert "upper body" in hg.HIP_GUARD_ASSEMBLY[0]


def test_assembly_steps_name_the_real_screws_and_do_not_call_the_clearance_hole_a_drill_guide() -> None:
    # Arrange
    steps = " ".join(hg.HIP_GUARD_ASSEMBLY)
    # Act
    unfilled = [step for step in hg.HIP_GUARD_ASSEMBLY if "{" in step]
    # Assert
    assert unfilled == []
    assert all(screw in steps for screw in (p.HIP_GUARD_LOCK_SCREW, p.HIP_GUARD_FRONT_SCREW, p.HIP_GUARD_TAB_SCREW))
    assert "is the drill guide" not in steps and "centre-punch" in steps


def test_tab_screws_are_reached_from_below_with_the_robot_assembled(robot: list[m.Part]) -> None:
    # Arrange
    holes = [(side * p.HIP_GUARD_PAD_HOLE_X[end], sign * p.HIP_GUARD_PAD_HOLE_ABS_Y)
             for end, sign in (("front", -1), ("rear", 1)) for side in (1, -1)]
    bottom = p.HIP_GUARD_TAB_Z[0]
    shapes = [part.shape for part in robot]
    # Act
    blocked = [(x, y) for x, y in holes if _blocked_by(_driver(x, y, bottom - DRIVER_REACH_MM, bottom), shapes)]
    # Assert
    assert blocked == []


# --- cloth ------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def drawn_costume() -> dict[str, cq.Shape]:
    """The waist garments as concept/costume.py draws them (the round waist the owner accepted)."""
    return {"skirt": costume.skirt(), "bodice": costume.bodice(), "belt": costume.belt()}


def test_drawn_round_waist_clears_every_guard_piece_at_every_torso_yaw(drawn_costume: dict[str, cq.Shape]) -> None:
    # Arrange
    garments = drawn_costume
    # Act
    found = hg.garment_clearances(garments)
    # Assert: no shared volume and at least CLOTH_MIN_GAP to every guard piece (front mount included)
    touching = {key: value for key, value in found.items() if value[0] >= NO_VOLUME_MM3 or value[1] < p.CLOTH_MIN_GAP}
    assert touching == {}


def test_drawn_jacket_under_the_vest_clears_every_guard_piece_at_every_torso_yaw() -> None:
    # Arrange: the white jacket as a solid (what the poster renders) and as a thin skin
    jacket = {"shirt": costume.shirt(), "shirt_shell": costume.shirt_shell(JACKET_SKIN_WALL_MM)}
    # Act
    found = hg.garment_clearances(jacket)
    # Assert
    touching = {key: value for key, value in found.items() if value[0] >= NO_VOLUME_MM3 or value[1] < p.CLOTH_MIN_GAP}
    assert touching == {}


def test_drawn_round_waist_hangs_outside_the_hoop_and_over_its_top(drawn_costume: dict[str, cq.Shape]) -> None:
    # Arrange
    garments = drawn_costume
    # Act
    side = hg.cloth_clearance(garments["skirt"], GUARD_HEIGHTS)
    over_top = {name: hg.cloth_clearance(cloth, WAIST_HEIGHTS) for name, cloth in garments.items()}
    # Assert: no cloth lies inside the hoop just above it, so none can come in over the bracket tops
    assert side >= p.CLOTH_MIN_GAP
    assert all(gap >= p.CLOTH_MIN_GAP for gap in over_top.values()), over_top


def test_no_proposed_waist_names_are_left_in_the_code_or_the_mass_notes() -> None:
    # Arrange
    sources = [path for folder in SOURCE_FOLDERS for path in (REPO / folder).glob("*.py")]
    # Act
    leftovers = [path.name for path in sources if "PROPOSED_" in path.read_text(encoding="utf-8")]
    notes = [extra.name for extra in checks.EXTRAS if "PROPOSED_" in extra.note]
    # Assert
    assert sources and leftovers == [] and notes == []


def test_waist_sections_are_square_symmetric_and_centred_on_the_yaw_axis() -> None:
    # Arrange
    waist_sections = (costume.SKIRT_RINGS[0], *costume.BODICE_SECTIONS[:2])
    # Act
    shapes = [(half_w == half_d, y) for _, half_w, half_d, y, _ in waist_sections]
    # Assert: half width = half depth, centred at y 0. Not round: a 215 mm rounded square (r 107.5 to 110.6)
    #   for the bodice and belt, a superellipse for the skirt; the hoop gap is governed by the smallest radius
    assert shapes == [(True, 0.0)] * len(waist_sections)


# --- mass -------------------------------------------------------------------------------------------------------
def _ring_half_by_hand() -> float:
    """Half-hoop volume from the profile drawn by hand: rectangle less the chamfer and the rounded corners,
    times pi x centroid radius, plus the two tabs less the part inside the band."""
    r_in, r_out = p.HIP_GUARD_RING_R
    z_low, z_top = p.HIP_GUARD_RING_Z
    t, h, c = r_out - r_in, z_top - z_low, p.HIP_GUARD_RING_CHAMFER
    area = t * h - c * c / 2 - (t * t / 2 - math.pi * (t / 2) ** 2 / 2)
    tab_x, tab_y, tab_z = (np.diff(p.HIP_GUARD_TAB_X)[0], p.HIP_GUARD_TAB_ABS_Y[0], np.diff(p.HIP_GUARD_TAB_Z)[0])
    tab = tab_x * (r_in - tab_y) * tab_z
    return math.pi * (r_in + t / 2) * area + 2 * tab


def _boxes_by_hand(boxes: Sequence[p.Box]) -> float:
    """Volume of overlapping boxes: their volumes less every pairwise overlap (holes left out)."""
    def span(a: tuple[float, float], b: tuple[float, float]) -> float:
        return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    volumes = sum(np.prod([b.x[1] - b.x[0], b.y[1] - b.y[0], b.z[1] - b.z[0]]) for b in boxes)
    shared = sum(span(a.x, b.x) * span(a.y, b.y) * span(a.z, b.z)
                 for i, a in enumerate(boxes) for b in boxes[i + 1:])
    return float(volumes - shared)


def test_ring_half_volume_matches_the_hand_estimate(guard: dict[str, m.Part]) -> None:
    # Arrange
    expected = _ring_half_by_hand()
    # Act
    volume = guard["hip_guard_ring_left"].shape.Volume()
    # Assert
    assert volume == pytest.approx(expected, rel=HAND_ESTIMATE_TOLERANCE)


def test_mass_matches_a_hand_estimate_and_stays_within_budget(guard: dict[str, m.Part]) -> None:
    # Arrange
    by_hand = {"hip_guard_ring_left": _ring_half_by_hand() * LW_PLA_G_PER_MM3,
               "hip_guard_ring_right": _ring_half_by_hand() * LW_PLA_G_PER_MM3,
               "hip_guard_front_mount": _boxes_by_hand(hg.front_mount_boxes()) * PLA_G_PER_MM3 * PLA_FILL,
               "hip_guard_rear_mount": _boxes_by_hand(hg.rear_mount_boxes()) * PLA_G_PER_MM3 * PLA_FILL}
    # Act
    masses = {name: guard[name].mass_g for name in hg.PIECES}
    total = hg.total_mass()
    # Assert
    assert masses == pytest.approx(by_hand, rel=HAND_ESTIMATE_TOLERANCE)
    assert total == pytest.approx(sum(masses.values()) + ADDED_SCREWS * p.HIP_GUARD_SCREW_MASS, rel=1e-9)
    assert total <= MASS_BUDGET_G


def test_parts_are_printed_parts_in_the_stated_materials(guard: dict[str, m.Part]) -> None:
    # Arrange / Act
    kinds = {name: (part.kind, part.material) for name, part in guard.items()}
    # Assert
    assert kinds == {name: (m.PRINTED, piece.material) for name, piece in hg.PIECES.items()}


# --- helpers ----------------------------------------------------------------------------------------------------
def test_guard_distance_is_zero_inside_and_exact_outside() -> None:
    # Arrange
    points = np.array([[100.0, 0.0, 293.0], [90.0, 0.0, 293.0], [100.0, 0.0, 300.0], [0.0, -60.0, 296.0]])
    # Act
    distances = hg.guard_distance(points)
    # Assert
    assert distances[0] == 0.0
    assert distances[1] == pytest.approx(p.HIP_GUARD_RING_R[0] - 90.0)
    assert distances[2] == pytest.approx(300.0 - p.HIP_GUARD_RING_Z[1])
    assert distances[3] == 0.0                              # inside the front spoke


def test_near_guard_keeps_every_point_closer_than_the_cap() -> None:
    # Arrange
    rng = np.random.default_rng(1)
    points = rng.uniform((-130, -130, 200), (130, 130, 320), size=(20000, 3))
    # Act
    skipped = points[~hg.near_guard(points)]
    # Assert
    assert hg.guard_distance(skipped).min() >= p.LEG_FAR_FROM_GUARD


def test_turn_points_rotates_about_a_line_through_the_centre_and_leaves_the_input() -> None:
    # Arrange
    points = np.array([[1.0, 0.0, 5.0]])
    # Act
    turned = hg.turn_points(points, "z", (0.0, 0.0, 0.0), 90.0)
    tilted = hg.turn_points(points, "y", (1.0, 0.0, 0.0), 90.0)
    # Assert
    assert turned == pytest.approx(np.array([[0.0, 1.0, 5.0]]))
    assert tilted == pytest.approx(np.array([[6.0, 0.0, 0.0]]))
    assert points == pytest.approx(np.array([[1.0, 0.0, 5.0]]))


def test_flexion_swings_the_knee_forward_and_the_knee_folds_the_shank_back() -> None:
    # Arrange
    knee = np.array([[0.0, p.MEASURED_LEG_PITCH_AXIS_Y, p.MEASURED_KNEE_Z]])
    ankle = np.array([[0.0, p.MEASURED_LEG_PITCH_AXIS_Y, p.MEASURED_ANKLE_PITCH_Z]])
    empty = np.empty((0, 3))
    links = {"yaw": empty, "roll": empty, "thigh": knee, "shank": ankle}
    # Act
    flexed = hg.posed_leg(links, 0.0, 0.0, 30.0, 0.0)
    folded = hg.posed_leg(links, 0.0, 0.0, 0.0, 30.0)
    # Assert
    assert flexed[0, 1] < p.MEASURED_LEG_PITCH_AXIS_Y
    assert folded[1, 1] > p.MEASURED_LEG_PITCH_AXIS_Y and folded[0, 1] == pytest.approx(knee[0, 1])


def test_posed_solids_follow_the_posed_samples() -> None:
    # Arrange
    pose = (20.0, -10.0, 40.0, 30.0)
    links = hg.leg_link_points()
    only_shank = {name: (points if name == "shank" else points[:0]) for name, points in links.items()}
    samples = hg.posed_leg(only_shank, *pose)
    picked = samples[np.linspace(0, len(samples) - 1, 5).astype(int)]
    # Act
    solid = hg.posed_link_shape("shank", pose)
    gaps = [solid.distance(cq.Vertex.makeVertex(*point)) for point in picked]
    # Assert: the posed samples lie on the posed solids
    assert max(gaps) < EXACT_TOLERANCE_MM


def test_poses_leave_out_a_shank_above_horizontal() -> None:
    # Arrange
    sweep = hg.Sweep("t", (0, 0, 1), (0, 0, 1), (0, 120, 60), (0, 0, 1), 0.0)
    # Act
    found = list(hg.poses(sweep))
    # Assert
    assert found == [(0, 0, 0, 0), (0, 0, 60, 0)]


def test_guard_contacts_lists_the_poses_under_the_margin() -> None:
    # Arrange: one point inside the hoop on a link that only the knee moves
    sweep = hg.Sweep("t", (0, 0, 1), (0, 0, 1), (0, 0, 1), (0, 90, 90), 1.0, shank_limit_deg=None)
    empty = np.empty((0, 3))
    links = {"yaw": empty, "roll": empty, "thigh": empty,
             "shank": np.array([[0.0, -(p.HIP_GUARD_RING_R[0] + 1.0), 293.0]])}
    # Act
    contacts = hg.guard_contacts(sweep, links)
    # Assert
    assert [pose for _, pose in contacts] == [(0, 0, 0, 0)]


def test_joint_steps_refuse_a_reversed_range() -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError):
        hg.joint_steps(10.0, 0.0, 1.0)


def test_joint_steps_end_on_the_upper_limit() -> None:
    # Arrange / Act
    values = hg.joint_steps(-90.0, 123.0, 10.0)
    # Assert
    assert values[0] == -90.0 and values[-1] == 123.0


def test_surface_samples_lie_on_the_surface_and_cover_it() -> None:
    # Arrange
    cube = box((0.0, 10.0), (0.0, 10.0), (0.0, 10.0)).val()
    # Act
    points = hg.surface_samples(cube, 1.0)
    # Assert
    on_face = np.isclose(points, 0.0) | np.isclose(points, 10.0)
    assert on_face.any(axis=1).all()
    assert len(hg.thin(points, 1.0)) >= 400


def _has_triangulation(shape: cq.Shape) -> bool:
    location = TopLoc_Location()
    return any(BRep_Tool.Triangulation_s(face.wrapped, location) is not None for face in shape.Faces())


def test_surface_samples_leave_no_mesh_on_the_shape_they_sample() -> None:
    # Arrange: a mesh left on a shared cached part changes its later BoundingBox() (it uses the triangulation)
    radius, height = 10.0, 5.0
    cylinder = cq.Workplane("XY").circle(radius).extrude(height).val()
    # Act
    points = hg.surface_samples(cylinder, 1.0)
    # Assert
    assert len(points) > 0
    assert not _has_triangulation(cylinder)
    assert cylinder.BoundingBox().xmax == pytest.approx(radius, abs=1e-6)


def test_surface_samples_refuse_a_zero_spacing() -> None:
    # Arrange
    cube = box((0.0, 1.0), (0.0, 1.0), (0.0, 1.0)).val()
    # Act / Assert
    with pytest.raises(ValueError):
        hg.surface_samples(cube, 0.0)


def test_thin_keeps_an_empty_cloud_empty() -> None:
    # Arrange / Act / Assert
    assert len(hg.thin(np.empty((0, 3)))) == 0


def test_ring_half_refuses_an_unknown_side() -> None:
    # Arrange / Act / Assert
    with pytest.raises(GeometryError):
        hg.ring_half(0)


def test_ring_profile_refuses_radii_that_do_not_close(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(p, "HIP_GUARD_RING_R", (101.0, 100.0))
    # Act / Assert
    with pytest.raises(GeometryError):
        hg.ring_profile()


def test_cut_checked_refuses_a_cutter_that_misses() -> None:
    # Arrange
    body = box((0.0, 1.0), (0.0, 1.0), (0.0, 1.0))
    far = box((5.0, 6.0), (5.0, 6.0), (5.0, 6.0)).val()
    # Act / Assert
    with pytest.raises(GeometryError):
        hg.cut_checked(body, [far], "test")


def test_fuse_checked_keeps_the_volume_of_overlapping_boxes() -> None:
    # Arrange
    pieces = [box((0.0, 2.0), (0.0, 1.0), (0.0, 1.0)), box((1.0, 3.0), (0.0, 1.0), (0.0, 1.0))]
    # Act
    body = hg.fuse_checked(pieces, "test")
    # Assert
    assert body.Volume() == pytest.approx(3.0)


@pytest.mark.parametrize("wrong", [box((0.0, 0.5), (0.0, 0.5), (0.0, 0.5)), box((0.0, 9.0), (0.0, 9.0), (0.0, 9.0)),
                                   box((0.0, 2.0), (0.0, 1.0), (0.0, 1.5))])
def test_fuse_checked_refuses_a_wrong_solid_from_the_kernel(monkeypatch: pytest.MonkeyPatch,
                                                            wrong: cq.Workplane) -> None:
    # Arrange: too small, too large, and right-sized but with the wrong outline
    monkeypatch.setattr(hg, "fuse_all", lambda shapes, name: wrong)
    pieces = [box((0.0, 2.0), (0.0, 1.0), (0.0, 1.0)), box((1.0, 3.0), (0.0, 1.0), (0.0, 1.0))]
    # Act / Assert
    with pytest.raises(GeometryError):
        hg.fuse_checked(pieces, "test")


def test_common_volume_is_zero_apart_and_exact_where_shapes_meet() -> None:
    # Arrange
    a = box((0.0, 2.0), (0.0, 2.0), (0.0, 2.0)).val()
    b = box((1.0, 3.0), (0.0, 2.0), (0.0, 2.0)).val()
    far = box((5.0, 6.0), (5.0, 6.0), (5.0, 6.0)).val()
    # Act / Assert
    assert hg.common_volume(a, far) == 0.0
    assert hg.common_volume(a, b) == pytest.approx(4.0)


def test_cloth_clearance_refuses_a_shape_with_no_cloth_at_the_guard() -> None:
    # Arrange
    far = box((0.0, 1.0), (0.0, 1.0), (0.0, 1.0)).val()
    # Act / Assert
    with pytest.raises(GeometryError):
        hg.cloth_clearance(far, (293.0,))


def test_link_of_main_sorts_solids_by_height() -> None:
    # Arrange
    samples = {"fixed": (255.0, 290.0), "yaw": (217.0, 296.0), "roll": (193.0, 239.0), "thigh": (134.0, 215.0),
               "shank": (45.0, 137.0)}
    # Act
    found = {name: hg.link_of_main(box((40.0, 60.0), (-10.0, 10.0), z).val()) for name, z in samples.items()}
    # Assert
    assert found == {name: name for name in samples}
