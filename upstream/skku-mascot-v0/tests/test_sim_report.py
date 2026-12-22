"""Tests of sim/report.py and sim/run.py: verdicts, the JSON and Markdown outputs and the command line."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sim import report, run

LIMIT = 0.93
MASS_REPORT = Path(__file__).resolve().parents[1] / "out" / "report" / "checks_pi5.json"
MASS_BEFORE_ANKLE_G = 2440.2                       # the Pi 5 model the hand numbers were worked out on


def _mass_summary() -> dict:
    return json.loads(MASS_REPORT.read_text(encoding="utf-8"))["summary"]


@pytest.mark.parametrize(("torque", "stall", "expected"), (
    (0.5, 1.4, report.WITHIN),
    (-0.93, 1.4, report.WITHIN),
    (1.2, 1.4, report.OVER_LIMIT),
    (1.5, 1.4, report.OVER_STALL),
    (1.6, 1.7, report.OVER_LIMIT),
))
def test_verdict_sorts_a_torque_against_the_limit_and_the_stall_torque(torque: float, stall: float,
                                                                       expected: str) -> None:
    # Arrange / Act
    result = report.verdict(torque, stall, LIMIT)
    # Assert
    assert result == expected


def test_hip_roll_joints_use_the_xc430_stall_torque_and_the_rest_the_xl430() -> None:
    # Arrange / Act / Assert
    assert report.stall_torque("l_hip_roll") == 1.7
    assert report.stall_torque("r_knee") == 1.4
    assert report.stall_torque("torso_yaw") == 1.4


def test_ankle_pitch_joints_use_the_xc430_stall_torque_and_knee_and_ankle_roll_the_xl430() -> None:
    # Arrange
    sides = ("l", "r")
    # Act
    ankle_pitch = {report.stall_torque(f"{side}_ankle_pitch") for side in sides}
    xl430 = {report.stall_torque(f"{side}_{name}") for side in sides for name in ("knee", "ankle_roll")}
    rows = report.joint_rows({"l_ankle_pitch": 1.5, "r_ankle_roll": 0.5, "l_knee": 0.5})
    # Assert
    assert ankle_pitch == {1.7}
    assert xl430 == {1.4}
    assert rows["l_ankle_pitch"]["servo"] == "XC430-W240-T"
    assert rows["l_ankle_pitch"]["ratio_to_stall"] == pytest.approx(1.5 / 1.7)
    assert rows["r_ankle_roll"]["servo"] == rows["l_knee"]["servo"] == "XL430-W250-T"
    assert report.verdict(1.5, report.stall_torque("l_ankle_pitch")) == report.OVER_LIMIT


def test_every_joint_belongs_to_one_summary_group() -> None:
    # Arrange
    names = ("torso_yaw", "l_hip_yaw", "r_hip_roll", "l_hip_pitch", "r_knee", "l_ankle_pitch", "r_ankle_roll")
    # Act
    groups = [report.joint_group(name) for name in names]
    # Assert
    assert groups == ["torso yaw", "hip yaw", "hip roll", "hip pitch", "knee", "ankle pitch", "ankle roll"]


def test_joint_rows_carry_both_ratios() -> None:
    # Arrange
    torques = {"l_hip_roll": -1.36, "l_knee": 0.465}
    # Act
    rows = report.joint_rows(torques)
    # Assert
    assert rows["l_hip_roll"]["ratio_to_sim_limit"] == pytest.approx(1.36 / 0.93)
    assert rows["l_hip_roll"]["ratio_to_stall"] == pytest.approx(1.36 / 1.7)
    assert rows["l_knee"]["ratio_to_stall"] == pytest.approx(0.465 / 1.4)


@pytest.fixture(scope="module")
def quick_outputs(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict, str]:
    out_dir = tmp_path_factory.mktemp("sim_report")
    code = run.main(["pi5", "--quick", "--out-dir", str(out_dir)])
    assert code == 0
    data = json.loads((out_dir / "sim_torque_pi5.json").read_text(encoding="utf-8"))
    text = (out_dir / "sim_torque_pi5.md").read_text(encoding="utf-8")
    return data, text


def test_quick_run_writes_every_section_of_the_json(quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    data, _ = quick_outputs
    # Act
    keys = set(data)
    # Assert
    assert {"config", "model", "method", "static_cases", "crossings", "motions", "summary", "hand_comparison"} <= keys
    case = data["static_cases"][0]
    assert set(case["joints"]["l_knee"]) >= {"torque_nm", "ratio_to_sim_limit", "ratio_to_stall"}
    assert data["model"]["total_mass_kg"] == pytest.approx(_mass_summary()["total_g"] / 1000.0, abs=1e-4)


def test_quick_run_markdown_has_a_row_per_joint_group(quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    _, text = quick_outputs
    # Act
    lines = [line for line in text.splitlines() if line.startswith("| ")]
    # Assert
    for group in report.GROUPS:
        assert any(line.startswith(f"| {group} |") for line in lines), group


def test_quick_run_markdown_names_the_xc430_at_hip_roll_and_ankle_pitch(quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    _, text = quick_outputs
    # Act
    model_line = next(line for line in text.splitlines() if line.startswith("Model:"))
    # Assert
    assert "1.7 N m (XC430 hip roll and ankle pitch)" in model_line


def test_quick_run_hand_comparison_carries_the_design_index_of_the_mass_report(
        quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    data, _ = quick_outputs
    # Act
    indices = {row["design_index_nm"] for row in data["hand_comparison"] if "design_index_nm" in row}
    # Assert
    assert indices == {_mass_summary()["hip_roll_torque_index_nm"]}


def test_quick_run_summary_gives_a_verdict_per_group(quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    data, _ = quick_outputs
    # Act
    verdicts = {row["group"]: row["verdict"] for row in data["summary"]}
    # Assert
    assert set(verdicts) == set(report.GROUPS)
    assert set(verdicts.values()) <= {report.WITHIN, report.OVER_LIMIT, report.OVER_STALL}


def test_unknown_configuration_exits_with_an_error(tmp_path: Path) -> None:
    # Arrange / Act / Assert
    with pytest.raises(SystemExit):
        run.main(["phone", "--out-dir", str(tmp_path)])


def test_knee_crossing_that_is_never_reached_is_reported_with_the_sweep_maximum() -> None:
    # Arrange
    crossings = [{"series": "B left foot", "variant": "nominal", "load": 1.3, "joint": "l_knee", "knee_deg": None,
                  "half_angle_deg": None, "max_abs_torque_nm": 0.9, "swept_to_knee_deg": 65.0},
                 {"series": "B left foot", "variant": "nominal", "load": 1.3, "joint": "r_knee", "knee_deg": 10.0,
                  "half_angle_deg": 5.0, "max_abs_torque_nm": 1.0, "swept_to_knee_deg": 65.0}]
    # Act
    rows = [row for row in report.hand_comparison([], crossings, 1.265) if row["item"].startswith("knee")]
    # Assert
    assert len(rows) == 1                                   # the swing knee of a one-foot sweep is left out
    assert rows[0]["sim"] is None
    assert "not reached up to knee 65 deg (max 0.900 N m)" == rows[0]["note"]


def test_hand_comparison_needs_the_design_index_of_the_mass_report() -> None:
    # Arrange / Act / Assert: a missing index would write null into the report
    with pytest.raises(TypeError):
        report.hand_comparison([], [])  # type: ignore[call-arg]


def test_quick_run_hand_rows_name_the_mass_the_hand_numbers_belong_to(quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    data, text = quick_outputs
    # Act
    newton_rows = [row for row in data["hand_comparison"] if row["unit"] == "N m"]
    # Assert
    assert newton_rows and all(f"{MASS_BEFORE_ANKLE_G} g" in row["hand_basis"] for row in newton_rows)
    assert report.HAND_BASIS in text


def test_quick_run_method_says_xc430_motion_ratios_are_capped_by_the_braking_clamp(
        quick_outputs: tuple[dict, str]) -> None:
    # Arrange
    _, text = quick_outputs
    # Act / Assert
    assert "XC430 joints" in text and "1.4 / 1.7 = 0.82 x stall" in text
