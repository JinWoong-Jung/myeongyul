"""Tests of sim/motions.py: the speed-dependent torque clamp, the scripted targets and the motion runner."""
from __future__ import annotations

import dataclasses
import math

import mujoco
import numpy as np
import pytest

from sim import joints, mjcf, motions, poses

SERVO = joints.SERVO
STUDY_SERVO = dataclasses.replace(SERVO, kp=8.0)
WEAK_SERVO = dataclasses.replace(SERVO, kp=0.5)
HOLD_S = 0.4
FORCE_TOLERANCE_NM = 1e-9


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions("pi5"))


def test_torque_bounds_at_rest_are_the_accelerating_limit() -> None:
    # Arrange / Act
    low, high = motions.torque_bounds(0.0, SERVO)
    # Assert
    assert (low, high) == (-SERVO.torque_limit, SERVO.torque_limit)


@pytest.mark.parametrize("speed", (1.0, 3.0, 5.0))
def test_torque_bounds_brake_at_1_4_and_follow_the_curve_when_accelerating(speed: float) -> None:
    # Arrange
    curve = joints.torque_limit_at_speed(speed, SERVO)
    # Act
    forward = motions.torque_bounds(speed, SERVO)
    backward = motions.torque_bounds(-speed, SERVO)
    # Assert
    assert forward == pytest.approx((-SERVO.braking_torque, curve))
    assert backward == pytest.approx((-curve, SERVO.braking_torque))


def test_torque_bounds_beyond_the_no_load_speed_brake_fully_on_an_accelerating_command() -> None:
    # Arrange
    speed = SERVO.no_load_speed + 1.0
    # Act
    forward = motions.torque_bounds(speed, SERVO, command_nm=0.1)
    backward = motions.torque_bounds(-speed, SERVO, command_nm=-0.1)
    # Assert
    assert forward == (-SERVO.braking_torque, -SERVO.braking_torque)
    assert backward == (SERVO.braking_torque, SERVO.braking_torque)


def test_keyframe_targets_hit_the_keyframes_and_blend_smoothly_between() -> None:
    # Arrange
    track = motions.Track(times=(0.0, 1.0, 2.0), targets=((0.0, 0.0), (1.0, -1.0), (1.0, -1.0)))
    # Act
    start, middle, end, after = (track.at(t) for t in (0.0, 0.5, 1.0, 5.0))
    # Assert
    assert np.allclose(start, (0.0, 0.0))
    assert np.allclose(middle, (0.5, -0.5))
    assert np.allclose(end, (1.0, -1.0))
    assert np.allclose(after, (1.0, -1.0))


def test_track_refuses_unsorted_times() -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError):
        motions.Track(times=(0.0, 2.0, 1.0), targets=((0.0,), (1.0,), (2.0,)))


def test_squat_track_reaches_the_crouch_at_half_period(model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.squat_spec(model, period_s=2.0, knee_deg=60.0, cycles=1)
    knee = spec.actuator_names.index("l_knee")
    # Act
    deepest = spec.track.at(spec.start_s + 1.0)[knee]
    # Assert
    assert deepest == pytest.approx(math.radians(60.0), abs=math.radians(2.0))
    assert spec.track.at(0.0)[knee] == pytest.approx(0.0, abs=1e-9)


def test_step_track_lifts_each_foot_in_turn(model: mujoco.MjModel) -> None:
    # Arrange / Act
    spec = motions.step_spec(model, segment_s=0.5, cycles=1)
    # Assert
    clearances = [pose.swing_clearance_m for pose in spec.keyframes if pose.swing_clearance_m is not None]
    assert any(c == pytest.approx(motions.STEP_LIFT_M, abs=1e-4) for c in clearances)
    stances = [pose.stance for pose in spec.keyframes]
    assert ("l",) in stances and ("r",) in stances


def test_hold_with_the_study_gain_stays_up_and_respects_the_clamp(model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(model, HOLD_S)
    # Act
    result = motions.run_motion(model, spec, STUDY_SERVO, record=True)
    # Assert
    assert not result.fell
    forces, lows, highs = (np.array(result.trace[key]) for key in ("force", "low", "high"))
    assert np.all(forces >= lows - FORCE_TOLERANCE_NM)
    assert np.all(forces <= highs + FORCE_TOLERANCE_NM)
    assert set(result.joints) == set(spec.actuator_names)
    stats = result.joints["l_knee"]
    assert stats.peak_torque_nm >= stats.rms_torque_nm >= 0.0
    assert 0.0 <= stats.time_at_limit <= 1.0


def test_a_weak_servo_falls_and_the_fall_is_detected(model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(model, 3.0)
    # Act
    result = motions.run_motion(model, spec, WEAK_SERVO)
    # Assert
    assert result.fell
    assert result.fell_at_s is not None and result.fell_at_s < 3.0
    assert result.duration_s == pytest.approx(result.fell_at_s, abs=2 * model.opt.timestep)


def test_motion_result_serialises_to_plain_numbers(model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.hold_spec(model, 0.1)
    # Act
    record = motions.run_motion(model, spec, STUDY_SERVO).as_dict()
    # Assert
    assert record["fell"] is False
    assert isinstance(record["joints"]["l_knee"]["peak_torque_nm"], float)


def test_starting_pose_stands_on_the_ground(model: mujoco.MjModel) -> None:
    # Arrange
    spec = motions.squat_spec(model, period_s=1.0, knee_deg=30.0, cycles=1)
    # Act
    first = spec.keyframes[0]
    # Assert
    assert abs(poses.sole_bottom_z(model, first.qpos, "l")) < 1e-6
