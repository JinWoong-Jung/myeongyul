"""Tests of the fixes after the three reviews of sim/: CoP sweeps, deep one-foot crouches, the backdrive ratio,
the command-aware clamp, the fall phase, the report summary and the command-line error path.

Reference numbers marked "hand statics" come from the reviewers' independent script (no sim/ or MuJoCo import,
scratch hand_statics.py / extra_cases.py); they are a check of the model, not a value it is tuned to.
"""
from __future__ import annotations

import ast
import copy
import dataclasses
import logging
import math
from pathlib import Path
from types import MappingProxyType

import mujoco
import numpy as np
import pytest

from sim import joints, mjcf, motions, poses, report, run, static_cases as sc, statics

SERVO = joints.SERVO
ROOT = Path(__file__).resolve().parents[1]
MAX_LINE = 120
HAND_TOLERANCE_NM = 2e-3
COM_TOLERANCE_M = 1e-4
LIFT_TOLERANCE_M = 1e-4
KNEES_DEG = (0.0, 30.0, 80.0)
TILTS_DEG = (0.0,)
HAND_ANKLE_ROLL_OUTER_NM = 0.722          # hand statics, pi5, left foot, CoM over the outer sole edge, 1.0 x
HAND_KNEE_HEEL_30_NM = 0.865              # hand statics, pi5, left foot, knee 30, CoM over the heel edge, 1.0 x
HAND_PLUMB_HIP_ROLL_NM = (1.2496, 1.2831)  # hand statics, swing leg plumb, left / right foot
AUDIT_INNER_HIP_ROLL_NM = 0.374           # model audit, both feet, CoPs on the inner edges, l_hip_roll
# The four values above were recomputed on 2026-11-22 with the XC430 ankle-pitch mass rows (+7.8 g per ankle link).
DEEP_KNEE_DEG = 80.0
HOLD_S = 3.0
SLOW_SPEED = 0.1


@pytest.fixture(scope="module")
def free_model() -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions("pi5"))


@pytest.fixture(scope="module")
def static_run() -> sc.StaticRun:
    return sc.run_static_cases("pi5", knees_deg=KNEES_DEG, tilts_deg=TILTS_DEG, variants=(sc.NOMINAL,),
                               loads=(1.0,))


def _one(cases: tuple[sc.StaticCase, ...], **fields: object) -> sc.StaticCase:
    found = [case for case in cases if all(getattr(case, key) == value for key, value in fields.items())]
    assert len(found) == 1, (fields, [case.name for case in found])
    return found[0]


# --- poses ---------------------------------------------------------------------------------------------------------

def test_single_support_puts_the_centre_of_mass_over_a_lateral_target(free_model: mujoco.MjModel) -> None:
    # Arrange
    outer_x = poses.FOOT.x[1] * poses.M_PER_MM
    # Act
    pose = poses.single_support(free_model, "l", 0.0, target_x_m=outer_x)
    # Assert
    assert pose.com_m[0] == pytest.approx(outer_x, abs=COM_TOLERANCE_M)
    assert pose.com_m[1] == pytest.approx(poses.FOOT_CENTRE_Y_M, abs=COM_TOLERANCE_M)


def test_deep_one_foot_crouch_lifts_the_swing_foot_with_the_hip_when_the_knee_has_no_range_left(
        free_model: mujoco.MjModel) -> None:
    # Arrange
    knee = math.radians(DEEP_KNEE_DEG)
    # Act
    pose = poses.single_support(free_model, "l", knee)
    # Assert
    assert pose.swing_clearance_m >= poses.SWING_LIFT_M - LIFT_TOLERANCE_M
    assert pose.swing_mode == poses.HIP_ONLY
    assert pose.angles["l_knee"] == pytest.approx(knee)


def test_shallow_one_foot_pose_keeps_the_knee_and_hip_lift(free_model: mujoco.MjModel) -> None:
    # Arrange / Act
    pose = poses.single_support(free_model, "l", 0.0)
    # Assert
    assert pose.swing_mode == poses.KNEE_AND_HIP


def test_unreachable_pose_raises_pose_unreachable_naming_the_constraint(free_model: mujoco.MjModel) -> None:
    # Arrange
    far_x = 0.3                     # 300 mm out: no lean puts the centre of mass there
    # Act
    with pytest.raises(poses.PoseUnreachable) as caught:
        poses.single_support(free_model, "l", 0.0, target_x_m=far_x)
    # Assert
    assert isinstance(caught.value, RuntimeError)
    assert caught.value.constraint in poses.CONSTRAINTS


def test_swing_plumb_pose_keeps_the_swing_leg_vertical_in_roll(free_model: mujoco.MjModel) -> None:
    # Arrange / Act
    pose = poses.single_support(free_model, "l", 0.0, swing_plumb=True)
    # Assert
    assert pose.angles["r_hip_roll"] == 0.0 and pose.angles["r_ankle_roll"] == 0.0
    assert pose.com_m[0] == pytest.approx(poses.foot_centre_x("l"), abs=COM_TOLERANCE_M)


# --- statics -------------------------------------------------------------------------------------------------------

def test_sole_margin_is_the_distance_to_the_nearest_sole_edge() -> None:
    # Arrange
    centre = (poses.foot_centre_x("r"), poses.FOOT_CENTRE_Y_M)
    toe = (poses.foot_centre_x("l"), poses.TOE_Y_M)
    outside = (poses.foot_centre_x("l"), poses.TOE_Y_M - 0.005)
    # Act / Assert
    assert statics.sole_margin("r", centre) == pytest.approx(0.030)
    assert statics.sole_margin("l", toe) == pytest.approx(0.0, abs=1e-12)
    assert statics.sole_margin("l", outside) == pytest.approx(-0.005)


def test_feet_at_moves_both_centres_of_pressure_outward() -> None:
    # Arrange / Act
    left, right = statics.feet_at(poses.FOOT_CENTRE_Y_M, outward_m=0.01)
    # Assert
    assert left.cop_xy_m[0] == pytest.approx(poses.FOOT_CENTRE_X_M + 0.01)
    assert right.cop_xy_m[0] == pytest.approx(-poses.FOOT_CENTRE_X_M - 0.01)


def test_walking_load_equals_a_model_whose_gravity_is_raised_by_the_load_factor(free_model: mujoco.MjModel) -> None:
    # Arrange
    heavier = copy.copy(free_model)
    heavier.opt.gravity[:] = sc.WALKING_LOAD * np.asarray(free_model.opt.gravity)
    pose = poses.single_support(free_model, "l", math.radians(30.0))
    support = (statics.Support("l"),)
    # Act
    scaled = statics.static_torques(free_model, pose.qpos, support, sc.WALKING_LOAD).torques
    direct = statics.static_torques(heavier, pose.qpos, support).torques
    # Assert
    for joint, value in direct.items():
        assert scaled[joint] == pytest.approx(value, abs=1e-9), joint


# --- static cases --------------------------------------------------------------------------------------------------

def test_centre_of_pressure_on_the_outer_edge_loads_the_ankle_roll_as_the_hand_statics(
        static_run: sc.StaticRun) -> None:
    # Arrange
    edge_mm = (poses.FOOT.x[1] - poses.FOOT.x[0]) / 2.0
    # Act
    case = _one(static_run.cases, series="D left foot outward", cop_offset_mm=edge_mm)
    # Assert
    assert abs(case.torques["l_ankle_roll"]) == pytest.approx(HAND_ANKLE_ROLL_OUTER_NM, abs=HAND_TOLERANCE_NM)


def test_crouch_with_the_centre_of_pressure_on_the_heel_loads_the_knee_as_the_hand_statics(
        static_run: sc.StaticRun) -> None:
    # Arrange / Act
    case = _one(static_run.cases, series="D left foot heel", knee_deg=30.0)
    # Assert
    assert abs(case.torques["l_knee"]) == pytest.approx(HAND_KNEE_HEEL_30_NM, abs=HAND_TOLERANCE_NM)
    assert case.cops_m["l"][1] == pytest.approx(poses.HEEL_Y_M, abs=COM_TOLERANCE_M)


def test_deep_one_foot_crouch_is_now_a_case_not_an_unreachable_posture(static_run: sc.StaticRun) -> None:
    # Arrange / Act
    case = _one(static_run.cases, series="B left foot", knee_deg=DEEP_KNEE_DEG)
    # Assert
    assert case.swing_clearance_m >= poses.SWING_LIFT_M - LIFT_TOLERANCE_M


def test_swing_plumb_reference_cases_reproduce_the_hand_hip_roll_and_are_reference_only(
        static_run: sc.StaticRun) -> None:
    # Arrange / Act
    left = _one(static_run.cases, series="H left foot swing plumb", torso_yaw_deg=0.0)
    right = _one(static_run.cases, series="H right foot swing plumb", torso_yaw_deg=0.0)
    # Assert
    assert abs(left.torques["l_hip_roll"]) == pytest.approx(HAND_PLUMB_HIP_ROLL_NM[0], abs=HAND_TOLERANCE_NM)
    assert abs(right.torques["r_hip_roll"]) == pytest.approx(HAND_PLUMB_HIP_ROLL_NM[1], abs=HAND_TOLERANCE_NM)
    assert left.reference_only and right.reference_only


def test_double_support_roll_torques_depend_on_the_lateral_centre_of_pressure(static_run: sc.StaticRun) -> None:
    # Arrange
    edge_mm = (poses.FOOT.x[1] - poses.FOOT.x[0]) / 2.0
    # Act
    inner = _one(static_run.cases, series="D both feet lateral", cop_offset_mm=-edge_mm)
    outer = _one(static_run.cases, series="D both feet lateral", cop_offset_mm=edge_mm)
    # Assert
    assert abs(inner.torques["l_hip_roll"]) == pytest.approx(AUDIT_INNER_HIP_ROLL_NM, abs=HAND_TOLERANCE_NM)
    assert inner.torques["l_hip_roll"] * outer.torques["l_hip_roll"] < 0.0
    assert inner.residual < 1e-6 and outer.residual < 1e-6


def test_one_foot_cases_record_the_roll_lean_of_the_legs(static_run: sc.StaticRun,
                                                         free_model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.single_support(free_model, "l", 0.0, target_y_m=poses.TOE_Y_M)
    # Act
    case = _one(static_run.cases, series="D left foot toe", knee_deg=0.0)
    # Assert
    assert case.lean_deg == pytest.approx(math.degrees(abs(pose.angles["l_ankle_roll"])), abs=1e-9)
    assert case.lean_deg > 0.0


def test_cop_reach_gives_the_margin_to_the_edge_at_the_limit(static_run: sc.StaticRun) -> None:
    # Arrange / Act
    rows = sc.cop_reach(static_run.cases, report.LIMIT_NM, report.stall_torque)
    toe = [row for row in rows if row["series"] == "D left foot toward toe" and row["joint"] == "l_ankle_pitch"]
    # Assert
    assert len(toe) == 1
    row = toe[0]
    assert 0.0 < row["offset_mm_at_limit"] < row["edge_distance_mm"]
    assert row["margin_mm_at_limit"] == pytest.approx(row["edge_distance_mm"] - row["offset_mm_at_limit"])


# --- motions -------------------------------------------------------------------------------------------------------

def test_torque_bounds_inside_the_speed_deadband_are_the_rest_limit() -> None:
    # Arrange
    creep = motions.SPEED_DEADBAND_RAD_S / 2.0
    # Act / Assert
    assert motions.torque_bounds(creep, SERVO) == (-SERVO.torque_limit, SERVO.torque_limit)
    assert motions.torque_bounds(SLOW_SPEED, SERVO) == (-SERVO.braking_torque, SERVO.torque_limit)


def test_torque_bounds_past_the_no_load_speed_turn_only_an_accelerating_command_into_full_braking() -> None:
    # Arrange
    speed = SERVO.no_load_speed + 1.0
    # Act
    accelerating = motions.torque_bounds(speed, SERVO, command_nm=0.2)
    braking = motions.torque_bounds(speed, SERVO, command_nm=-0.2)
    backward = motions.torque_bounds(-speed, SERVO, command_nm=-0.2)
    # Assert
    assert accelerating == (-SERVO.braking_torque, -SERVO.braking_torque)
    assert braking == (-SERVO.braking_torque, SERVO.no_load_torque)
    assert backward == (SERVO.braking_torque, SERVO.braking_torque)


def test_effective_gain_is_raised_by_the_backdrive_ratio_only_when_backdriven() -> None:
    # Arrange
    qacc = np.array([1.0, -1.0, 1.0])
    error = np.array([-0.1, -0.1, 0.1])         # backdriven where the acceleration is against the error
    # Act
    gains = motions.effective_kp(qacc, error, SERVO)
    # Assert
    assert SERVO.backdrive_ratio == 3.0
    assert gains.tolist() == [SERVO.backdrive_ratio * SERVO.kp, SERVO.kp, SERVO.kp]


def test_paper_servo_with_the_backdrive_ratio_holds_the_cad_stand(free_model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(free_model, HOLD_S)
    # Act
    result = motions.run_motion(free_model, spec, SERVO)
    # Assert
    assert not result.fell


def test_paper_servo_without_the_backdrive_ratio_still_falls(free_model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(free_model, HOLD_S)
    plain = dataclasses.replace(SERVO, backdrive_ratio=1.0)
    # Act
    result = motions.run_motion(free_model, spec, plain)
    # Assert
    assert result.fell and result.fell_in == "hold"


def test_step_phases_name_each_segment(free_model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.step_spec(free_model, segment_s=0.5, cycles=1)
    # Act
    names = [motions.phase_at(spec, t) for t in (0.1, 0.6, 1.1, 1.6, 2.1)]
    # Assert
    assert names == ["hold", "cycle 1: shift over l", "cycle 1: lift r", "cycle 1: lower r", "cycle 1: back to middle"]


def test_recorded_trace_cannot_be_changed(free_model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(free_model, 0.01)
    # Act
    result = motions.run_motion(free_model, spec, SERVO, record=True)
    # Assert
    first = result.trace["force"][0]
    with pytest.raises(ValueError):
        first[0] = 1.0
    assert isinstance(result.trace["force"], tuple)


# --- report and run ------------------------------------------------------------------------------------------------

def _case(name: str, torques: dict[str, float], variant: str = sc.NOMINAL, load: float = 1.0,
          cop: tuple[float, float] = (poses.FOOT_CENTRE_X_M, poses.FOOT_CENTRE_Y_M),
          reference_only: bool = False) -> sc.StaticCase:
    return sc.StaticCase(name, "B", "B left foot", variant, load, ("l",), 0.0, 0.0, 0.0, "CoM", (0.0, 0.0, 0.2),
                         MappingProxyType(torques), MappingProxyType({"l": 24.0}), MappingProxyType({"l": cop}),
                         MappingProxyType({"l": True}), 0.0, None, reference_only=reference_only)


def _all_joints(value: float, **overrides: float) -> dict[str, float]:
    torques = {joint.name: value for joint in joints.JOINTS}
    torques.update(overrides)
    return torques


def _motion(name: str, servo: str, fell: bool, peak: float) -> dict:
    stats = {"peak_torque_nm": 0.01, "time_at_limit": 0.0}
    runs = {joint.name: dict(stats) for joint in joints.JOINTS}
    runs["l_knee"] = {"peak_torque_nm": peak, "time_at_limit": 0.0}
    return {"name": name, "servo": servo, "fell": fell, "fell_in": "hold" if fell else None, "joints": runs}


def test_summary_ignores_fallen_runs_and_reference_cases_and_takes_the_larger_of_static_and_motion() -> None:
    # Arrange
    cases = [_case("base", _all_joints(0.1, l_knee=0.5)),
             _case("plumb", _all_joints(0.1, l_knee=1.6), reference_only=True)]
    runs = [_motion("squat a", report.PAPER, True, 1.39), _motion("squat b", report.STUDY, False, 1.0),
            _motion("squat c", report.STUDY, True, 1.3)]
    # Act
    rows = {row["group"]: row for row in report.summary(cases, runs)}
    # Assert
    knee = rows["knee"]
    assert knee["static_worst"]["torque_nm"] == pytest.approx(0.5)
    assert knee["motion_study_servo_standing"]["peak_torque_nm"] == pytest.approx(1.0)
    assert knee["verdict"] == report.OVER_LIMIT                     # 1.0 from the run that stayed up
    assert knee["verdict_nominal_static"] == report.WITHIN


def test_summary_margin_verdict_leaves_out_centres_of_pressure_near_the_edge() -> None:
    # Arrange
    edge = (poses.FOOT_CENTRE_X_M, poses.TOE_Y_M + 0.002)
    cases = [_case("centre", _all_joints(0.1, l_ankle_pitch=0.3)),
             _case("toe", _all_joints(0.1, l_ankle_pitch=1.8), cop=edge)]    # over the XC430 stall 1.7 N m
    # Act
    rows = {row["group"]: row for row in report.summary(cases, [])}
    # Assert
    ankle = rows["ankle pitch"]
    assert ankle["verdict"] == report.OVER_STALL
    assert ankle["static_with_cop_margin"]["torque_nm"] == pytest.approx(0.3)
    assert ankle["verdict_with_cop_margin"] == report.WITHIN


def test_summary_without_cases_raises_a_clear_error() -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError, match="no static case"):
        report.summary([], [])


def test_knee_series_map_is_read_only() -> None:
    # Arrange / Act / Assert
    assert isinstance(report.KNEE_OF_SERIES, MappingProxyType)


def test_run_returns_one_and_logs_the_traceback_when_writing_fails(monkeypatch: pytest.MonkeyPatch,
                                                                   caplog: pytest.LogCaptureFixture,
                                                                   tmp_path: Path) -> None:
    # Arrange
    def refuse(*_: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(run, "run_all", lambda config, quick=False: {"config": config, "runtime_s": 0.0})
    monkeypatch.setattr(report, "write_outputs", refuse)
    # Act
    with caplog.at_level(logging.ERROR):
        code = run.main(["pi5", "--out-dir", str(tmp_path)])
    # Assert
    assert code == 1
    assert any(record.exc_info for record in caplog.records)


def test_sim_sources_keep_the_line_and_function_limits() -> None:
    # Arrange
    sources = sorted((ROOT / "sim").glob("*.py")) + sorted((ROOT / "tests").glob("test_sim_*.py"))
    # Act
    long_lines = [f"{path.name}:{number}" for path in sources
                  for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                  if len(line) > MAX_LINE]
    long_functions = [f"{path.name}:{node.name}" for path in sources if path.parent.name == "sim"
                      for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                      if isinstance(node, ast.FunctionDef) and node.end_lineno - node.lineno + 1 >= 50]
    # Assert
    assert long_lines == []
    assert long_functions == []
