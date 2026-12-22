"""Hip guard inside the robot: part list of both builds, mass table, the fixed pelvis link of the simulation.

Each requirement is its own constant here, so the tests do not only read back the code under test.
"""
from __future__ import annotations

import cadquery as cq
import pytest

from cad import assembly, checks, hip_guard as hg, model as m, params as p
from cad.solid import box, rod

GUARD_PIECES = ("hip_guard_front_mount", "hip_guard_rear_mount", "hip_guard_ring_left", "hip_guard_ring_right")
PELVIS_LINK = "pelvis_hip_guard"
MASS_ROUNDING_G = 0.05 * (len(GUARD_PIECES) + 1)   # mass rows are rounded to 0.1 g each
CENTRED_MM = 0.5                                   # the guard is mirror-symmetric about x = 0
GUARD_Z = (269.0, 298.0)                           # lowest and highest guard material
KG_PER_G = 1e-3
KGM2_PER_GMM2 = 1e-9


def _guard_rows(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["name"].startswith("hip_guard_")]


def test_both_builds_carry_the_four_guard_pieces(build: tuple[str, list[m.Part]]) -> None:
    # Arrange
    compute, built = build
    # Act
    found = sorted(part.name for part in built if part.name.startswith("hip_guard_"))
    # Assert
    assert found == sorted(GUARD_PIECES), compute


def test_guard_counts_as_fixed_lower_body() -> None:
    # Arrange
    names = [*GUARD_PIECES, "hip_guard_screws"]
    # Act
    turning = [name for name in names if assembly.turns_with_torso(name)]
    # Assert
    assert "hip_guard_" in assembly.LOWER_BODY_PREFIXES
    assert turning == []


def test_mass_table_adds_the_guard_and_its_screws_as_not_turning(parts: list[m.Part]) -> None:
    # Arrange
    rows = checks.mass_rows(parts)
    # Act
    guard_rows = _guard_rows(rows)
    added = sum(row["mass_g"] for row in guard_rows)
    # Assert: printed pieces plus every screw the guard adds, none of it above the yaw joint
    assert added == pytest.approx(hg.total_mass(), abs=MASS_ROUNDING_G)
    assert all(not row["turns_with_torso"] for row in guard_rows)
    assert added <= p.HIP_GUARD_MASS_BUDGET


def test_sim_pelvis_link_carries_the_guard_mass_and_screws(parts: list[m.Part]) -> None:
    # Arrange
    by_name = {part.name: part for part in parts}
    ring_g = by_name["hip_guard_ring_left"].mass_g + by_name["hip_guard_ring_right"].mass_g
    r_in, r_out = p.HIP_GUARD_RING_R
    # Act
    link = checks.sim_links(parts)[PELVIS_LINK]
    # Assert: mass, a centre on the centre line inside the guard's height, and a yaw inertia that the rings
    # alone bound from below (all their mass at r_in or more) and the whole guard bounds from above (at r_out)
    assert link["mass_kg"] == pytest.approx(hg.total_mass() * KG_PER_G, abs=1e-4)
    x, y, z = (1000.0 * c for c in link["com_m"])
    assert abs(x) < CENTRED_MM and GUARD_Z[0] < z < GUARD_Z[1]
    izz = link["inertia_kgm2"][2][2]
    assert ring_g * r_in ** 2 * KGM2_PER_GMM2 <= izz <= hg.total_mass() * r_out ** 2 * KGM2_PER_GMM2


def test_sim_torso_link_does_not_carry_the_guard(parts: list[m.Part]) -> None:
    # Arrange
    summary = checks.summarize(checks.mass_rows(parts))
    # Act
    links = checks.sim_links(parts)
    # Assert
    carried_g = 1000.0 * sum(links[name]["mass_kg"] for name in ("torso_above_yaw", "arm_left", "arm_right"))
    assert carried_g == pytest.approx(summary["mass_above_yaw_joint_g"], abs=1.0)
    assert summary["total_g"] - summary["mass_above_yaw_joint_g"] > 1000.0 * links[PELVIS_LINK]["mass_kg"]


# --- rear mount lock screw -------------------------------------------------------------------------------------
LOCK_Z = 286.0                          # lock screw axis: between the boss underside (282.45) and the hoop (289)
LOCK_HEAD_Y = 29.0                      # flush with the rear face of the riser
LOCK_LENGTH_MM = 10.0                   # M2.5 x 10 countersunk tapping screw
SCREW_D = 2.5                           # major diameter: must pass the mount freely
THREAD_D = 2.3                          # what the tapping screw cuts: solid boss material all along
ROOM_BEYOND_TIP_MM = 2.0                # solid boss material still ahead of the tip
DRIVER_D = 5.0
HEAD_D = 4.7                            # M2.5 countersunk head
HEAD_ROOM_MM = 10.0
MIN_PAD_WALL_MM = 1.0                   # print round the clearance hole in the pad
DRIVER_REACH_MM = 120.0
TORSO_YAWS = (-90, -45, 0, 45, 90)
NO_VOLUME_MM3 = 0.01
SAME_SOLID_MM = 1e-3                    # two copies of one STEP solid share their centre
FULL = 1e-3                             # relative: a probe counts as solid when this much of it is missing at most


def _rod_y(y_from: float, y_to: float, diameter: float, x: float = 0.0) -> cq.Shape:
    return rod("Y", (x, y_from, LOCK_Z), y_to - y_from, diameter).val()


def test_lock_screw_cuts_its_thread_in_solid_pelvis_boss_with_room_beyond_the_tip(pelvis_top: cq.Shape) -> None:
    # Arrange
    tip = LOCK_HEAD_Y - LOCK_LENGTH_MM
    thread = _rod_y(tip, p.MEASURED_PELVIS_BOSS_RADIUS - 0.1, THREAD_D)
    beyond = _rod_y(tip - ROOM_BEYOND_TIP_MM, tip, THREAD_D)
    # Act
    in_boss = {name: hg.common_volume(pelvis_top, probe) / probe.Volume()
               for name, probe in (("thread", thread), ("beyond", beyond))}
    # Assert
    assert all(share >= 1.0 - FULL for share in in_boss.values()), in_boss
    assert p.HIP_GUARD_LOCK_Z == LOCK_Z and p.HIP_GUARD_LOCK_SCREW_LENGTH == LOCK_LENGTH_MM


def test_lock_screw_touches_no_other_phonebot_part(phonebot_solids: list, pelvis_top: cq.Shape) -> None:
    # Arrange
    screw = _rod_y(LOCK_HEAD_Y - LOCK_LENGTH_MM, LOCK_HEAD_Y, SCREW_D)
    boss_centre = pelvis_top.Center()
    # Act
    hits = [(group, round(hg.common_volume(solid, screw), 3)) for group, solid, _ in phonebot_solids
            if (solid.Center() - boss_centre).Length > SAME_SOLID_MM and hg.common_volume(solid, screw) > NO_VOLUME_MM3]
    # Assert
    assert hits == []


def test_lock_screw_passes_the_rear_mount_freely_and_spans_riser_and_pad(guard: dict[str, m.Part]) -> None:
    # Arrange
    mount = guard["hip_guard_rear_mount"].shape
    pin = _rod_y(p.MEASURED_PELVIS_BOSS_RADIUS, LOCK_HEAD_Y + 1.0, SCREW_D)
    head_room = _rod_y(LOCK_HEAD_Y, LOCK_HEAD_Y + HEAD_ROOM_MM, HEAD_D)
    beside = _rod_y(p.HIP_GUARD_LOCK_PAD_Y[0] + 0.1, LOCK_HEAD_Y - 0.1, SCREW_D, x=p.HIP_GUARD_REAR_HALF_WIDTH - 1.5)
    # Act
    in_mount = hg.common_volume(mount, pin) + hg.common_volume(mount, head_room)
    material_beside = hg.common_volume(mount, beside) / beside.Volume()
    # Assert: a free hole through pad and riser, open behind the head, and solid print beside it
    assert in_mount < NO_VOLUME_MM3
    assert material_beside >= 1.0 - FULL


def test_lock_pad_stands_one_fit_gap_off_the_boss(guard: dict[str, m.Part], pelvis_top: cq.Shape) -> None:
    # Arrange
    mount = guard["hip_guard_rear_mount"].shape
    half = p.HIP_GUARD_REAR_HALF_WIDTH
    in_front = (p.MEASURED_PELVIS_BOSS_RADIUS, p.HIP_GUARD_RISER_Y[0])          # between boss and riser
    around_axis = (LOCK_Z - p.M25_CLEARANCE / 2 - MIN_PAD_WALL_MM, LOCK_Z + p.M25_CLEARANCE / 2 + MIN_PAD_WALL_MM)
    pad_y = (in_front[0] + p.HIP_GUARD_FIT_GAP + 0.05, in_front[1] - 0.05)
    hole_edge = p.M25_CLEARANCE / 2 + 0.05
    walls = [box((hole_edge, half - 0.1), pad_y, around_axis).val(),                       # beside the hole
             box((-half + 0.1, half - 0.1), pad_y, (LOCK_Z + hole_edge, around_axis[1])).val(),   # above it
             box((-half + 0.1, half - 0.1), pad_y, (around_axis[0], LOCK_Z - hole_edge)).val()]   # under it
    # Act: only what the rear mount has in front of the riser, round the screw axis
    pad = mount.intersect(box((-half - 1.0, half + 1.0), in_front, around_axis).val())
    # Assert: that material is there, solid round the hole, and one fit gap off the boss (the screw draws it
    #   onto the boss across 0.2 mm, not across the 1 mm riser gap)
    assert pad.Volume() > 0.0
    assert [hg.common_volume(mount, wall) / wall.Volume() >= 1.0 - FULL for wall in walls] == [True] * 3
    assert pad.distance(pelvis_top) == pytest.approx(p.HIP_GUARD_FIT_GAP, abs=0.01)


def test_lock_screw_is_reached_from_behind_with_the_robot_assembled(robot: list[m.Part],
                                                                    guard: dict[str, m.Part]) -> None:
    # Arrange
    line = _rod_y(LOCK_HEAD_Y, LOCK_HEAD_Y + DRIVER_REACH_MM, DRIVER_D)
    fixed = [part.shape for part in [*robot, *guard.values()] if not assembly.turns_with_torso(part.name)]
    turning = [part.shape for part in robot if assembly.turns_with_torso(part.name) and part.kind != m.REFERENCE]
    # Act
    blocked_fixed = [index for index, shape in enumerate(fixed) if hg.common_volume(shape, line) > NO_VOLUME_MM3]
    blocked_turning = [yaw for yaw in TORSO_YAWS for shape in turning
                       if hg.common_volume(shape.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), yaw), line)
                       > NO_VOLUME_MM3]
    # Assert
    assert blocked_fixed == [] and blocked_turning == []


def test_lock_screw_is_counted_on_the_pelvis_link() -> None:
    # Arrange
    names = [name for name, _, _ in hg.screw_masses()]
    # Act
    lock = [centre for name, _, centre in hg.screw_masses() if name == "rear_lock"]
    # Assert
    assert len(names) == 5 and lock == [(0.0, LOCK_HEAD_Y - LOCK_LENGTH_MM / 2, LOCK_Z)]
    assert "rear_lock" in " ".join(names) and any("lock" in step for step in hg.HIP_GUARD_ASSEMBLY)
