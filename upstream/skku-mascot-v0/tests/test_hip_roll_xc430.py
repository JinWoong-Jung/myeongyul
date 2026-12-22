"""DYNAMIXEL XC430-W240-T at the two hip-roll joints (owner-approved): mass, load report, fastening, parts list.

The two ankle-pitch XC430 (owner decision 2026-11-22) are checked in tests/test_ankle_pitch_xc430.py."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cad import actuators as a, assembly, checks, export, model as m, params as p

ROOT = Path(__file__).resolve().parents[1]
WIRING = ROOT / "electrical" / "wiring.json"
HIP_ROLL_IDS = ("l_hip_roll", "r_hip_roll")
ANKLE_PITCH_IDS = ("l_ankle_pitch", "r_ankle_pitch")
CASE_CENTRE_Y, CASE_CENTRE_Z = 12.6, 216.0
SEARCHED_SUFFIXES = (".py", ".toml", ".json", ".cfg", ".ini")
SKIPPED_DIRS = ("out", "cache", "vendor", "__pycache__", ".pytest_cache")


def _rows_by_name(parts: list[m.Part]) -> dict[str, dict]:
    return {row["name"]: row for row in checks.mass_rows(parts)}


def test_lower_body_servo_group_counts_nine_xl430_and_four_xc430() -> None:
    # Arrange
    expected = 9 * 57.2 + 4 * 65.0 + a.SERVO_CABLE_MASS_G
    # Act
    total = assembly.SERVO_GROUP_MASS
    # Assert
    assert (a.XL430_COUNT, a.XC430_COUNT) == (9, 4)
    assert (a.XL430_MASS_G, a.XC430_MASS_G) == (57.2, 65.0)
    assert total == pytest.approx(expected)


def test_xc430_extra_mass_sits_at_each_hip_roll_case_and_stays_with_the_pelvis(parts: list[m.Part]) -> None:
    # Arrange
    rows = _rows_by_name(parts)
    servos = rows["phonebot_servos"]
    # Act
    extras = [rows[f"hip_roll_xc430_extra_{tag}"] for tag in ("left", "right")]
    ankle = [rows[f"ankle_pitch_xc430_extra_{tag}"] for tag in ("left", "right")]
    # Assert
    for extra, side in zip(extras, (1, -1)):
        assert extra["mass_g"] == pytest.approx(7.8)
        assert extra["center"] == pytest.approx([side * p.MEASURED_HIP_HALF_SPACING, CASE_CENTRE_Y, CASE_CENTRE_Z])
        assert not extra["turns_with_torso"]
    assert servos["mass_g"] + sum(extra["mass_g"] for extra in (*extras, *ankle)) == pytest.approx(
        assembly.SERVO_GROUP_MASS, abs=0.1)


def test_hip_roll_point_masses_do_not_turn_when_the_torso_yaws(parts: list[m.Part]) -> None:
    # Arrange
    rows = [row for row in checks.mass_rows(parts) if row["name"].startswith("hip_roll_")]
    # Act
    turned = checks.torso_yawed(rows, checks.TORSO_YAW_LIMIT_DEG)
    # Assert
    assert len(rows) == 4
    assert [row["center"] for row in turned] == [row["center"] for row in rows]


def test_screw_entry_from_the_step_constants_is_2_45_mm_with_m2_5_x_4_screws() -> None:
    # Arrange: the tip (41.7) and the medial case face (38.25) are constants read once from the STEP for the
    # modelled M2.5 x 5; this test does not read the STEP again, it checks the arithmetic and the limits
    medial_face = p.MEASURED_HIP_HALF_SPACING - 28.5 / 2
    # Act
    modelled = a.hip_roll_screw_entry_mm(a.MODELLED_CASE_SCREW_LENGTH)
    fitted = a.hip_roll_screw_entry_mm()
    # Assert: 41.7 - 38.25 = 3.45 mm with the modelled M2.5 x 5, 1.0 mm less with an M2.5 x 4
    assert a.HIP_ROLL_CASE_FACE_X == pytest.approx(medial_face)
    assert modelled == pytest.approx(3.45)
    assert fitted == pytest.approx(2.45)
    assert fitted <= a.XC430_SIDE_HOLE_DEPTH_MAX < modelled <= a.XL430_SIDE_HOLE_DEPTH_MAX


def test_case_screw_note_quotes_the_computed_entry_the_limit_and_the_margin() -> None:
    # Arrange
    entry = a.hip_roll_screw_entry_mm()
    margin = a.XC430_SIDE_HOLE_DEPTH_MAX - entry
    # Act
    note = a.HIP_ROLL_CASE_SCREW_NOTE
    # Assert
    assert f"{entry:.2f} mm" in note and f"{a.hip_roll_screw_entry_mm(a.MODELLED_CASE_SCREW_LENGTH):.2f} mm" in note
    assert f"{a.XC430_SIDE_HOLE_DEPTH_MAX} mm" in note and f"{margin:.2f} mm" in note
    assert "M2.5 x 4" in note and "washer" not in note


def test_wiring_hip_roll_note_quotes_the_computed_screw_entry() -> None:
    # Arrange
    components = {item["id"]: item for item in json.loads(WIRING.read_text(encoding="utf-8"))["components"]}
    # Act / Assert
    for key in HIP_ROLL_IDS:
        assert f"케이스 진입 {a.hip_roll_screw_entry_mm():.2f} mm" in components[key]["note"]
        assert f"한계 {a.XC430_SIDE_HOLE_DEPTH_MAX} mm" in components[key]["note"]


def test_actuator_torques_live_in_the_actuator_module_and_the_sim_note_is_named() -> None:
    # Act
    actuators = checks.sim_actuators()
    # Assert
    assert checks.XL430_SIM_ACCEL_TORQUE == a.XL430_SIM_ACCEL_TORQUE == 0.93
    assert checks.XL430_STALL_TORQUE == a.XL430_STALL_TORQUE == 1.4
    assert actuators["note"] == checks.XC430_CURVE_NOTE and checks.XC430_CURVE_NOTE in checks.REPORT_NOTES


def test_xl430_ratio_note_says_it_is_the_hip_roll_lever_and_no_xl430_joint_load() -> None:
    # Act
    note = next(text for text in checks.REPORT_NOTES if text.startswith("hip_roll_index_vs_sim_limit"))
    # Assert
    assert "hip-roll" in note and "continuity" in note
    assert "load on the eleven XL430 joints" not in note


def test_sixteen_case_screws_are_on_the_parts_list_and_add_no_mass(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                                    parts: list[m.Part]) -> None:
    # Arrange
    monkeypatch.setattr(export, "OUT", tmp_path)
    rows = _rows_by_name(parts)
    # Act
    bom = json.loads(export.export_bom(parts[:1], "pi5", a.MASS_ITEMS).read_text(encoding="utf-8"))
    # Assert: their mass is in phonebot_fasteners, which models the M2.5 x 5 they replace
    screws = [rows[f"hip_roll_case_screws_{tag}"] for tag in ("left", "right")]
    assert a.HIP_ROLL_CASE_SCREW_COUNT == 16 and a.HIP_ROLL_CASE_SCREWS_PER_SERVO == 8
    assert sum(row["mass_g"] for row in screws) == 0.0
    assert all(not row["turns_with_torso"] for row in screws)
    loose = {row["name"]: row for row in bom[1:]}
    bought = {name: row for name, row in loose.items() if name.startswith("hip_roll_case_screws")}
    assert sum(row["count"] for row in bought.values()) == 16
    assert all(row["kind"] == a.LOOSE_PURCHASE for row in bought.values())
    assert {row["kind"] for name, row in loose.items() if name not in bought} == {a.MASS_CORRECTION}


def test_bom_names_both_servo_types_and_keeps_the_shoulder_servos(by_name: dict[str, m.Part]) -> None:
    # Act
    note = by_name["phonebot_servos"].note
    # Assert
    assert "9 x DYNAMIXEL XL430-W250-T" in note and "4 x DYNAMIXEL XC430-W240-T" in note
    assert "M2.5 x 4" in note and "washer" not in note
    assert "XC330-T288-T" in by_name["shoulder_servo_left"].note
    assert "XC330-T288-T" in by_name["shoulder_servo_right"].note


def test_summary_gives_the_hip_roll_index_against_both_actuators(parts: list[m.Part]) -> None:
    # Act
    summary = checks.summarize(checks.mass_rows(parts))
    # Assert
    index = summary["hip_roll_torque_index_nm"]
    scaled = 0.93 * 1.7 / 1.4
    assert summary["hip_roll_index_vs_sim_limit"] == pytest.approx(index / 0.93, abs=0.006)
    assert summary["hip_roll_index_vs_xc430_stall"] == pytest.approx(index / 1.7, abs=0.006)
    assert summary["xc430_sim_limit_assumed_nm"] == pytest.approx(scaled, abs=0.001)
    assert summary["hip_roll_index_vs_xc430_sim_limit_assumed"] == pytest.approx(index / scaled, abs=0.006)


def test_report_notes_say_which_joint_uses_which_actuator_and_what_is_assumed() -> None:
    # Act
    actuators = checks.sim_actuators()
    notes = " ".join(checks.REPORT_NOTES)
    # Assert
    assert set(actuators["joints"]["XC430-W240-T"]) == {*HIP_ROLL_IDS, *ANKLE_PITCH_IDS}
    assert len(actuators["joints"]["XL430-W250-T"]) == 9
    assert not set(actuators["joints"]["XL430-W250-T"]) & {*HIP_ROLL_IDS, *ANKLE_PITCH_IDS}
    assert "torque-speed curve" in notes and "measured" in notes
    assert "assumption" in notes


def test_wiring_marks_the_four_xc430_servos_and_their_voltage_range() -> None:
    # Arrange
    components = {item["id"]: item for item in json.loads(WIRING.read_text(encoding="utf-8"))["components"]}
    # Act
    servos = {key: item for key, item in components.items() if item.get("group") == "motor" and "ID " in
              item["label"]}
    # Assert
    assert sorted(key for key, item in servos.items() if "XC430" in item["label"]) == sorted(
        HIP_ROLL_IDS + ANKLE_PITCH_IDS)
    assert sum("XL430" in item["label"] for item in servos.values()) == 9
    for key in HIP_ROLL_IDS + ANKLE_PITCH_IDS:
        assert "6.5~14.8 V" in servos[key]["note"] and "12.0 V" in servos[key]["note"]


def test_no_code_or_config_refers_to_the_staging_copy_of_the_hip_guard() -> None:
    # Arrange
    files = [path for path in ROOT.rglob("*") if path.suffix in SEARCHED_SUFFIXES and path.is_file()
             and not set(path.relative_to(ROOT).parts) & set(SKIPPED_DIRS) and path.name != Path(__file__).name]
    # Act
    users = [str(path.relative_to(ROOT)) for path in files if "staging_guard" in path.read_text(encoding="utf-8")]
    # Assert
    assert users == []
    assert not (ROOT / "staging_guard").exists()
