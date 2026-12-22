"""Tests of sim/poses.py: pose construction (inverse kinematics) for the static and scripted cases."""
from __future__ import annotations

import math

import mujoco
import numpy as np
import pytest

from sim import mjcf, poses

POSITION_TOLERANCE_M = 1e-4          # the solver accepts 1e-5 m; the tests allow a margin
ORIENTATION_TOLERANCE = 1e-6
GROUND_TOLERANCE_M = 1e-6
KNEE_SWEEP_DEG = (0.0, 30.0, 60.0, 90.0)
TILT_DEG = 10.0
LIFT_M = 0.015


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions("pi5"))


def _body_frame(model: mujoco.MjModel, qpos: tuple[float, ...], body: str) -> tuple[np.ndarray, np.ndarray]:
    data = mujoco.MjData(model)
    data.qpos[:] = qpos
    mujoco.mj_kinematics(model, data)
    index = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, body)
    return data.xpos[index].copy(), data.xmat[index].reshape(3, 3).copy()


@pytest.mark.parametrize("knee_deg", KNEE_SWEEP_DEG)
def test_double_support_crouch_keeps_the_centre_of_mass_over_the_mid_foot(model: mujoco.MjModel,
                                                                           knee_deg: float) -> None:
    # Arrange
    knee = math.radians(knee_deg)
    # Act
    pose = poses.double_support(model, knee)
    # Assert
    assert abs(pose.com_m[1] - poses.FOOT_CENTRE_Y_M) < POSITION_TOLERANCE_M
    assert abs(pose.com_m[0]) < 2e-3                      # the mass model's CoM is 0.7 mm off the midline
    assert pose.angles["l_knee"] == pytest.approx(knee)
    assert pose.angles["r_knee"] == pytest.approx(knee)


@pytest.mark.parametrize("knee_deg", KNEE_SWEEP_DEG)
def test_double_support_crouch_stands_both_soles_flat_on_the_ground(model: mujoco.MjModel, knee_deg: float) -> None:
    # Arrange
    pose = poses.double_support(model, math.radians(knee_deg))
    # Act
    bottoms = [poses.sole_bottom_z(model, pose.qpos, side) for side in ("l", "r")]
    _, pelvis = _body_frame(model, pose.qpos, "pelvis")
    _, torso = _body_frame(model, pose.qpos, "torso")
    # Assert
    assert all(abs(value) < GROUND_TOLERANCE_M for value in bottoms)
    assert np.allclose(pelvis, np.eye(3), atol=ORIENTATION_TOLERANCE)
    assert np.allclose(torso, np.eye(3), atol=ORIENTATION_TOLERANCE)


def test_crouch_flexes_the_hip_and_keeps_the_foot_parallel_to_the_pelvis(model: mujoco.MjModel) -> None:
    # Arrange
    knee = math.radians(60.0)
    # Act
    pose = poses.double_support(model, knee)
    # Assert
    assert pose.angles["l_hip_pitch"] < 0.0
    total = pose.angles["l_hip_pitch"] + pose.angles["l_knee"] + pose.angles["l_ankle_pitch"]
    assert abs(total) < ORIENTATION_TOLERANCE


@pytest.mark.parametrize("side", ("l", "r"))
def test_single_support_puts_the_centre_of_mass_over_the_supporting_foot(model: mujoco.MjModel, side: str) -> None:
    # Arrange
    knee = math.radians(30.0)
    # Act
    pose = poses.single_support(model, side, knee)
    # Assert
    assert abs(pose.com_m[0] - poses.foot_centre_x(side)) < POSITION_TOLERANCE_M
    assert abs(pose.com_m[1] - poses.FOOT_CENTRE_Y_M) < POSITION_TOLERANCE_M
    assert pose.stance == (side,)


@pytest.mark.parametrize("side", ("l", "r"))
def test_single_support_lifts_the_other_foot_and_keeps_the_pelvis_level(model: mujoco.MjModel, side: str) -> None:
    # Arrange
    other = "r" if side == "l" else "l"
    # Act
    pose = poses.single_support(model, side, 0.0, lift_m=LIFT_M)
    _, pelvis = _body_frame(model, pose.qpos, "pelvis")
    _, foot = _body_frame(model, pose.qpos, f"{other}_foot")
    # Assert
    assert abs(poses.sole_bottom_z(model, pose.qpos, side)) < GROUND_TOLERANCE_M
    assert poses.sole_bottom_z(model, pose.qpos, other) == pytest.approx(LIFT_M, abs=POSITION_TOLERANCE_M)
    assert pose.swing_clearance_m == pytest.approx(LIFT_M, abs=POSITION_TOLERANCE_M)
    assert np.allclose(pelvis, np.eye(3), atol=ORIENTATION_TOLERANCE)
    assert np.allclose(foot, np.eye(3), atol=ORIENTATION_TOLERANCE)


@pytest.mark.parametrize("side", ("l", "r"))
def test_pelvis_tilt_leans_the_pelvis_top_toward_the_supporting_leg(model: mujoco.MjModel, side: str) -> None:
    # Arrange
    tilt = math.radians(TILT_DEG)
    # Act
    pose = poses.single_support(model, side, 0.0, tilt_rad=tilt)
    _, pelvis = _body_frame(model, pose.qpos, "pelvis")
    # Assert
    up = pelvis[:, 2]
    assert math.copysign(1.0, up[0]) == math.copysign(1.0, poses.foot_centre_x(side))
    assert math.degrees(math.acos(up[2])) == pytest.approx(TILT_DEG, abs=1e-6)
    assert abs(pose.com_m[0] - poses.foot_centre_x(side)) < POSITION_TOLERANCE_M


def test_torso_yaw_turns_only_the_torso_and_keeps_the_legs_of_the_unturned_pose(model: mujoco.MjModel) -> None:
    # Arrange
    straight = poses.single_support(model, "l", 0.0)
    # Act
    turned = poses.single_support(model, "l", 0.0, torso_yaw_rad=math.radians(90.0))
    # Assert
    assert turned.angles["torso_yaw"] == pytest.approx(math.radians(90.0))
    legs = [name for name in straight.angles if name != "torso_yaw"]
    assert all(turned.angles[name] == pytest.approx(straight.angles[name]) for name in legs)


@pytest.mark.parametrize("target", (poses.TOE_Y_M, poses.HEEL_Y_M))
def test_centre_of_mass_can_be_moved_over_the_toe_or_heel_edge(model: mujoco.MjModel, target: float) -> None:
    # Arrange / Act
    both = poses.double_support(model, 0.0, target_y_m=target)
    one = poses.single_support(model, "l", 0.0, target_y_m=target)
    # Assert
    assert abs(both.com_m[1] - target) < POSITION_TOLERANCE_M
    assert abs(one.com_m[1] - target) < POSITION_TOLERANCE_M


def test_cad_stand_is_the_zero_pose_on_both_soles(model: mujoco.MjModel) -> None:
    # Arrange / Act
    pose = poses.cad_stand(model)
    # Assert
    assert all(value == 0.0 for value in pose.angles.values())
    assert pose.stance == ("l", "r")
    assert abs(poses.sole_bottom_z(model, pose.qpos, "r")) < GROUND_TOLERANCE_M


def test_place_on_foot_returns_the_stance_foot_to_its_cad_pose(model: mujoco.MjModel) -> None:
    # Arrange
    angles = poses.leg_angles("l", hip_pitch=-0.3, knee=0.5, lean=0.1, tilt=0.05)
    zero_pos, _ = _body_frame(model, tuple(float(v) for v in model.qpos0), "l_foot")
    # Act
    qpos = poses.place_on_foot(model, angles, "l")
    pos, mat = _body_frame(model, tuple(qpos), "l_foot")
    # Assert
    assert np.allclose(pos, zero_pos, atol=1e-9)
    assert np.allclose(mat, np.eye(3), atol=1e-9)


def test_leg_angles_mirror_the_roll_angles_of_the_right_leg() -> None:
    # Arrange / Act
    left = poses.leg_angles("l", hip_pitch=-0.2, knee=0.4, lean=0.1, tilt=0.05)
    right = poses.leg_angles("r", hip_pitch=-0.2, knee=0.4, lean=0.1, tilt=0.05)
    # Assert
    assert left["l_hip_roll"] == pytest.approx(0.05)
    assert left["l_ankle_roll"] == pytest.approx(-0.1)
    assert right["r_hip_roll"] == pytest.approx(-0.05)
    assert right["r_ankle_roll"] == pytest.approx(0.1)
    assert left["l_ankle_pitch"] == pytest.approx(-0.2)


def test_unknown_side_is_refused(model: mujoco.MjModel) -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError):
        poses.single_support(model, "x", 0.0)
    with pytest.raises(ValueError):
        poses.foot_centre_x("middle")


def test_unreachable_centre_of_mass_target_raises(model: mujoco.MjModel) -> None:
    # Arrange
    far_front_m = -0.5
    # Act / Assert
    with pytest.raises(RuntimeError):
        poses.double_support(model, 0.0, target_y_m=far_front_m)
