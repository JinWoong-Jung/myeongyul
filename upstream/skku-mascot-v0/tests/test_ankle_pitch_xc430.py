"""DYNAMIXEL XC430-W240-T at the two ankle-pitch joints (owner decision 2026-11-22): split, case, screws, mass."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import cadquery as cq
import pytest

from cad import actuators as a, assembly, checks, export, model as m, params as p
from cad.base import load_group

HIP_ROLL_IDS = ("l_hip_roll", "r_hip_roll")
ANKLE_PITCH_IDS = ("l_ankle_pitch", "r_ankle_pitch")
SIDES = ((1, "left"), (-1, "right"))
CASE_CENTRE_Y, CASE_CENTRE_Z = -22.8, 44.0      # measured in cache/base_servo.brep (see the case test below)
CASE_BODY_DEPTH = 34.0                          # along the horn axis, without the output hub
CASE_VOLUME_MIN_MM3 = 30000.0                   # a servo case solid (41012 mm^3); horns and screws are far smaller
SCREW_LENGTH_MM = 12.0
RING_RADII = (1.6, 1.7)                         # just outside the modelled M2.5 hole: where the case wall is
MM_TOLERANCE = 0.05
# Totals before the change: 2440.2 g (Pi 5), 2524.9 g (Jetson); two more XC430 add 2 x 7.8 g.
EXPECTED_TOTAL_G = {"pi5": 2455.8, "jetson": 2540.5}


@lru_cache(maxsize=None)
def _solids(group: str) -> tuple[cq.Shape, ...]:
    return tuple(load_group(group).Solids())


def _pitch_case(side: int) -> cq.Shape:
    """The servo case whose horn axis is the ankle-pitch axis (along X, through y -22.8, z 56) on one side."""
    found = [solid for solid in _solids("servo") if solid.Volume() > CASE_VOLUME_MIN_MM3
             and solid.BoundingBox().zmax < p.MEASURED_KNEE_Z and side * solid.Center().x > 0
             and abs((solid.BoundingBox().ymin + solid.BoundingBox().ymax) / 2 - p.MEASURED_LEG_PITCH_AXIS_Y) < 0.1]
    assert len(found) == 1
    return found[0]


def _case_screws(case: cq.Shape) -> list[cq.Shape]:
    """Fasteners 12 mm long along X whose axis passes inside the case outline."""
    outline = case.BoundingBox()
    return [solid for solid in _solids("fastener")
            if abs(solid.BoundingBox().xlen - SCREW_LENGTH_MM) < 0.1
            and outline.ymin < solid.Center().y < outline.ymax and outline.zmin < solid.Center().z < outline.zmax
            and outline.xmin - 5.0 < solid.Center().x < outline.xmax + 5.0]


def _wall_range_x(case: cq.Shape, y: float, z: float, x_span: tuple[float, float]) -> tuple[float, float]:
    """Along a screw axis, the X range where the case has material just outside the modelled hole."""
    start, length = x_span[0], x_span[1] - x_span[0]
    ring = cq.Solid.makeCylinder(RING_RADII[1], length, cq.Vector(start, y, z), cq.Vector(1, 0, 0)).cut(
        cq.Solid.makeCylinder(RING_RADII[0], length, cq.Vector(start, y, z), cq.Vector(1, 0, 0)))
    outline = case.intersect(ring).BoundingBox()
    return outline.xmin, outline.xmax


def test_four_xc430_at_hip_roll_and_ankle_pitch_nine_xl430_elsewhere() -> None:
    # Act
    xc430, xl430 = set(a.XC430_JOINTS), set(a.XL430_JOINTS)
    # Assert
    assert xc430 == {*HIP_ROLL_IDS, *ANKLE_PITCH_IDS}
    assert (a.XL430_COUNT, a.XC430_COUNT) == (9, 4) == (len(xl430), len(xc430))
    assert not xc430 & xl430 and len(xc430 | xl430) == 13
    assert {"l_knee", "r_knee", "torso_yaw", "l_ankle_roll", "r_ankle_roll"} <= xl430
    assert a.HIP_ROLL_JOINTS == HIP_ROLL_IDS and a.ANKLE_PITCH_JOINTS == ANKLE_PITCH_IDS


def test_servo_group_mass_counts_nine_xl430_and_four_xc430() -> None:
    # Arrange
    expected = 9 * 57.2 + 4 * 65.0 + a.SERVO_CABLE_MASS_G
    # Act / Assert
    assert assembly.SERVO_GROUP_MASS == pytest.approx(expected)
    assert assembly.SERVO_GROUP_SHAPE_MASS == pytest.approx(13 * 57.2 + a.SERVO_CABLE_MASS_G)


@pytest.mark.parametrize("side", (1, -1))
def test_ankle_pitch_case_centre_is_the_measured_case_body_centre(side: int) -> None:
    # Arrange: the case's horn axis is X; the body is 34 mm deep and the output hub sticks out laterally
    case = _pitch_case(side)
    outline = case.BoundingBox()
    medial = outline.xmin if side > 0 else outline.xmax
    body_x = (medial, medial + side * CASE_BODY_DEPTH)
    # Act
    centre = a.ankle_pitch_case_centre(side)
    # Assert
    assert outline.ylen == pytest.approx(28.5, abs=MM_TOLERANCE) and outline.zlen == pytest.approx(46.5,
                                                                                                    abs=MM_TOLERANCE)
    assert centre == pytest.approx((sum(body_x) / 2, CASE_CENTRE_Y, CASE_CENTRE_Z), abs=MM_TOLERANCE)
    assert centre[0] == pytest.approx(side * p.MEASURED_HIP_HALF_SPACING)
    assert (outline.ymin + outline.ymax) / 2 == pytest.approx(CASE_CENTRE_Y, abs=MM_TOLERANCE)
    assert (outline.zmin + outline.zmax) / 2 == pytest.approx(CASE_CENTRE_Z, abs=MM_TOLERANCE)
    assert p.MEASURED_ANKLE_PITCH_Z - CASE_CENTRE_Z == pytest.approx(p.MEASURED_HIP_ROLL_Z - a.HIP_ROLL_CASE_CENTRE_Z)


@pytest.mark.parametrize("side", (1, -1))
def test_ankle_pitch_case_is_held_by_eight_m2_5_x_12_along_the_horn_axis_not_in_the_side_holes(side: int) -> None:
    # Arrange
    case = _pitch_case(side)
    screws = _case_screws(case)
    centre_x = a.ankle_pitch_case_centre(side)[0]
    # Act: each screw's depth inside the case wall, measured from the end of the wall it enters
    entries = []
    for screw in screws:
        box = screw.BoundingBox()
        wall = _wall_range_x(case, screw.Center().y, screw.Center().z, (box.xmin - 6.0, box.xmax + 6.0))
        from_medial = side * (screw.Center().x - centre_x) < 0
        entry = box.xmax - wall[0] if from_medial == (side > 0) else wall[1] - box.xmin
        entries.append(round(entry, 2))
    # Assert: 4 from each end, all parallel to the joint axis (X), so they use the horn-face and rear-face holes
    assert len(screws) == a.ANKLE_PITCH_CASE_SCREWS_PER_SERVO == 8
    assert sum(side * (s.Center().x - centre_x) < 0 for s in screws) == 4
    assert all(s.BoundingBox().ylen < 5.1 and s.BoundingBox().zlen < 5.1 for s in screws)
    assert sorted(entries) == pytest.approx(sorted(a.ankle_pitch_screw_entries_mm()), abs=MM_TOLERANCE)


def test_ankle_pitch_screw_entries_come_from_the_measured_tips_and_wall_ends() -> None:
    # Act
    entries = a.ankle_pitch_screw_entries_mm()
    # Assert: rear pair 6.70 mm at both ends, front pair 9.15 / 9.08 mm (left leg; the right leg mirrors it)
    assert sorted(entries) == pytest.approx([6.70, 6.70, 6.70, 6.70, 9.08, 9.08, 9.15, 9.15], abs=0.005)
    assert a.ANKLE_PITCH_CASE_SCREW == "M2.5 x 12 countersunk"
    assert a.ANKLE_PITCH_CHANNEL_X == pytest.approx((39.05, 65.95))


@pytest.mark.parametrize(("side", "tag"), SIDES)
def test_ankle_pitch_extra_mass_sits_at_the_case_centre_and_stays_with_the_legs(parts: list[m.Part], side: int,
                                                                                tag: str) -> None:
    # Act
    row = {r["name"]: r for r in checks.mass_rows(parts)}[f"ankle_pitch_xc430_extra_{tag}"]
    # Assert
    assert row["mass_g"] == pytest.approx(7.8)
    assert row["center"] == pytest.approx([side * 52.5, CASE_CENTRE_Y, CASE_CENTRE_Z])
    assert not row["turns_with_torso"]


def test_servo_group_and_the_four_xc430_differences_add_up_to_the_servo_mass(parts: list[m.Part]) -> None:
    # Arrange
    rows = {r["name"]: r for r in checks.mass_rows(parts)}
    # Act
    extras = [rows[f"{joint}_xc430_extra_{tag}"] for joint in ("hip_roll", "ankle_pitch") for _, tag in SIDES]
    # Assert
    assert sum(r["mass_g"] for r in extras) == pytest.approx(4 * 7.8)
    assert rows["phonebot_servos"]["mass_g"] + sum(r["mass_g"] for r in extras) == pytest.approx(
        assembly.SERVO_GROUP_MASS, abs=0.1)


def test_total_mass_grows_by_the_two_ankle_pitch_differences(build: tuple[str, list[m.Part]]) -> None:
    # Arrange
    compute, built = build
    # Act
    summary = checks.summarize(checks.mass_rows(built))
    # Assert
    assert summary["total_g"] == pytest.approx(EXPECTED_TOTAL_G[compute], abs=0.05)


def test_ankle_pitch_items_are_mass_corrections_on_the_parts_list_and_buy_no_new_screws(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parts: list[m.Part]) -> None:
    # Arrange
    monkeypatch.setattr(export, "OUT", tmp_path)
    # Act
    bom = json.loads(export.export_bom(parts[:1], "pi5", checks.loose_items(parts)).read_text(encoding="utf-8"))
    # Assert: the modelled M2.5 x 12 stay; their mass is already in phonebot_fasteners
    rows = {row["name"]: row for row in bom[1:]}
    ankle = {name: row for name, row in rows.items() if name.startswith("ankle_pitch_")}
    assert set(ankle) == {"ankle_pitch_xc430_extra_left", "ankle_pitch_xc430_extra_right"}
    assert all(row["kind"] == a.MASS_CORRECTION and row["mass_g"] == pytest.approx(7.8) for row in ankle.values())
    assert all("M2.5 x 12" in row["note"] for row in ankle.values())
    assert sum(row["count"] for name, row in rows.items() if name.startswith("hip_roll_case_screws")) == 16


def test_notes_name_the_new_split_and_the_ankle_screw_facts(by_name: dict[str, m.Part]) -> None:
    # Act
    servo_note, ankle_note = by_name["phonebot_servos"].note, a.ANKLE_PITCH_EXTRA_NOTE
    # Assert
    assert "9 x DYNAMIXEL XL430-W250-T" in servo_note and "4 x DYNAMIXEL XC430-W240-T" in servo_note
    assert "ankle pitch" in servo_note and "M2.5 x 4" in servo_note and "washer" not in servo_note
    assert "M2.5 x 12" in ankle_note and "side holes" in ankle_note and "open" in ankle_note
    assert f"{max(a.ankle_pitch_screw_entries_mm()):.2f} mm" in ankle_note


def test_sim_actuators_lists_four_xc430_joints_and_their_four_extra_masses() -> None:
    # Act
    actuators = checks.sim_actuators()
    # Assert
    assert set(actuators["joints"][a.XC430]) == {*HIP_ROLL_IDS, *ANKLE_PITCH_IDS}
    assert len(actuators["joints"][a.XL430]) == 9
    assert actuators["sim_torque_limit_nm"] == {a.XL430: 0.93, a.XC430: 0.93}
    added = {item["name"] for item in actuators["add_to_the_link_carrying_each_xc430_case"]}
    assert added >= {f"{joint}_xc430_extra_{tag}" for joint in ("hip_roll", "ankle_pitch") for _, tag in SIDES}
    notes = " ".join(checks.REPORT_NOTES)
    assert "ankle-pitch" in notes and "hip-roll" in notes


def test_servo_group_note_ends_on_a_whole_phrase_that_names_the_ankle_screws() -> None:
    # Act
    note = a.SERVO_GROUP_NOTE
    # Assert
    assert note.endswith(f"{a.ANKLE_PITCH_CASE_SCREW} screws (ankle_pitch_xc430_extra_<side>)")


def test_ankle_note_asks_for_the_hole_type_and_gives_the_entry_tolerance() -> None:
    # Act
    note = a.ANKLE_PITCH_EXTRA_NOTE
    # Assert: the STEP channel is the screw's nominal size, so it shows neither thread nor depth
    assert "tapped" in note and "thread-forming" in note and "through" in note
    assert f"+-{a.ANKLE_PITCH_ENTRY_TOLERANCE_MM} mm" in note and a.ANKLE_PITCH_ENTRY_TOLERANCE_MM == 0.3


def test_hip_roll_screw_constants_are_named_for_the_hip_roll_cases_only() -> None:
    # Act / Assert: XC430 now sits at four joints, the 16 bought 4 mm screws only at the two hip-roll cases
    assert a.HIP_ROLL_CASE_SCREW_COUNT == a.HIP_ROLL_CASE_SCREWS_PER_SERVO * len(a.HIP_ROLL_JOINTS) == 16
    assert not hasattr(a, "CASE_SCREW_COUNT") and not hasattr(a, "CASE_SCREW_NOTE") and not hasattr(a, "EXTRA_NOTE")
    assert "hip roll" in a.HIP_ROLL_EXTRA_NOTE and "hip-roll" in a.HIP_ROLL_CASE_SCREW_NOTE


def test_measured_ankle_constants_point_to_the_measurement_kept_in_the_repository() -> None:
    # Act
    source = (Path(a.__file__)).read_text(encoding="utf-8")
    # Assert
    assert "anklework/" not in source and "tests/test_ankle_pitch_xc430.py" in source
