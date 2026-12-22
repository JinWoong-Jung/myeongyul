"""Tests of sim/statics.py: static joint torques from gravity and vertical support forces at given centres of pressure.

The method is checked on cases with a known answer: a point mass on one hinged link (torque m g L) and, on the
robot, the moment of the gravity of every body beyond each joint about that joint's axis.
"""
from __future__ import annotations

import math

import mujoco
import numpy as np
import pytest

from sim import mjcf, poses, statics

G = 9.81
POINT_MASS_KG = 0.5
LINK_LENGTH_M = 0.2
TORQUE_TOLERANCE_NM = 1e-9
ROBOT_TORQUE_TOLERANCE_NM = 1e-6
WALKING_LOAD = 1.3

PENDULUM_MJCF = f"""
<mujoco>
  <option gravity="0 0 -{G}"/>
  <worldbody>
    <body name="link">
      <joint name="hinge" type="hinge" axis="1 0 0"/>
      <inertial pos="0 {LINK_LENGTH_M} 0" mass="{POINT_MASS_KG}" diaginertia="1e-9 1e-9 1e-9"/>
    </body>
  </worldbody>
</mujoco>
"""


@pytest.fixture(scope="module")
def model() -> mujoco.MjModel:
    return mjcf.build_model(mjcf.ModelOptions("pi5"))


@pytest.fixture(scope="module")
def pendulum() -> mujoco.MjModel:
    return mujoco.MjModel.from_xml_string(PENDULUM_MJCF)


def test_point_mass_on_a_horizontal_link_needs_m_g_l(pendulum: mujoco.MjModel) -> None:
    # Arrange
    expected = POINT_MASS_KG * G * LINK_LENGTH_M
    # Act
    result = statics.static_torques(pendulum, (0.0,))
    # Assert
    assert result.torques["hinge"] == pytest.approx(expected, abs=TORQUE_TOLERANCE_NM)


def test_point_mass_hanging_straight_down_needs_no_torque(pendulum: mujoco.MjModel) -> None:
    # Arrange
    down = -math.pi / 2.0                 # the link turns about +X from +Y to -Z
    # Act
    result = statics.static_torques(pendulum, (down,))
    # Assert
    assert result.torques["hinge"] == pytest.approx(0.0, abs=TORQUE_TOLERANCE_NM)


def test_point_mass_at_30_degrees_needs_m_g_l_cos_30(pendulum: mujoco.MjModel) -> None:
    # Arrange
    angle = math.radians(30.0)
    expected = POINT_MASS_KG * G * LINK_LENGTH_M * math.cos(angle)
    # Act
    result = statics.static_torques(pendulum, (angle,))
    # Assert
    assert result.torques["hinge"] == pytest.approx(expected, abs=TORQUE_TOLERANCE_NM)


def test_load_factor_scales_every_torque(pendulum: mujoco.MjModel) -> None:
    # Arrange
    nominal = statics.static_torques(pendulum, (0.0,))
    # Act
    walking = statics.static_torques(pendulum, (0.0,), gravity_scale=WALKING_LOAD)
    # Assert
    assert walking.torques["hinge"] == pytest.approx(WALKING_LOAD * nominal.torques["hinge"])


def test_supports_need_a_free_base(pendulum: mujoco.MjModel) -> None:
    # Arrange / Act / Assert
    with pytest.raises(ValueError):
        statics.static_torques(pendulum, (0.0,), (statics.Support("l"),))


def _subtree(model: mujoco.MjModel, root: int) -> set[int]:
    return {body for body in range(1, model.nbody) if _ancestor(model, body, root)}


def _ancestor(model: mujoco.MjModel, body: int, root: int) -> bool:
    while body > 0:
        if body == root:
            return True
        body = int(model.body_parentid[body])
    return False


def _gravity_moment(model: mujoco.MjModel, data: mujoco.MjData, bodies: set[int], joint: int) -> float:
    """Moment about the joint axis of the gravity of the given bodies (independent of statics.py)."""
    anchor, axis = data.xanchor[joint], data.xaxis[joint]
    weight = np.array([0.0, 0.0, -G])
    moment = sum((np.cross(data.xipos[body] - anchor, model.body_mass[body] * weight) for body in bodies), np.zeros(3))
    return float(np.dot(moment, axis))


def test_one_foot_torques_equal_the_gravity_moment_of_the_bodies_beyond_each_joint(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.single_support(model, "l", math.radians(30.0), tilt_rad=math.radians(5.0))
    data = mujoco.MjData(model)
    data.qpos[:] = pose.qpos
    mujoco.mj_kinematics(model, data)
    stance_foot = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "l_foot")
    every = set(range(1, model.nbody))
    # Act
    result = statics.static_torques(model, pose.qpos, (statics.Support("l"),))
    # Assert
    for joint in range(1, model.njnt):
        child = int(model.jnt_bodyid[joint])
        below = _subtree(model, child)
        if stance_foot in below:              # support beyond the joint: the parent side hangs on it
            expected = _gravity_moment(model, data, every - below, joint)
        else:                                 # the child side hangs on the joint
            expected = -_gravity_moment(model, data, below, joint)
        assert result.torques[model.joint(joint).name] == pytest.approx(expected, abs=ROBOT_TORQUE_TOLERANCE_NM)


def test_one_foot_carries_the_whole_weight_at_the_centre_of_mass_projection(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.single_support(model, "r", 0.0)
    weight = mujoco.mj_getTotalmass(model) * G
    # Act
    result = statics.static_torques(model, pose.qpos, (statics.Support("r"),))
    # Assert
    assert result.forces_n["r"] == pytest.approx(weight, rel=1e-9)
    assert np.allclose(result.cops_m["r"], pose.com_m[:2], atol=1e-12)
    assert result.residual < 1e-9
    assert result.cop_inside["r"]


def test_symmetric_crouch_splits_the_weight_and_mirrors_the_leg_torques(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.double_support(model, math.radians(40.0))
    supports = statics.feet_at(pose.com_m[1])
    # Act
    result = statics.static_torques(model, pose.qpos, supports)
    # Assert
    lever_rule = result.weight_n * pose.com_m[0] / poses.FOOT_CENTRE_X_M      # the CoM is 0.7 mm off the midline
    assert result.forces_n["l"] + result.forces_n["r"] == pytest.approx(result.weight_n, rel=1e-9)
    assert result.forces_n["l"] - result.forces_n["r"] == pytest.approx(lever_rule, rel=1e-6)
    assert result.residual < 1e-6
    for name in ("hip_pitch", "knee", "ankle_pitch"):
        assert result.torques[f"l_{name}"] == pytest.approx(result.torques[f"r_{name}"], rel=6e-2)


def test_inconsistent_centre_of_pressure_shows_up_in_the_residual(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.double_support(model, 0.0)                     # CoM over the mid-foot
    supports = statics.feet_at(poses.TOE_Y_M)                   # but both CoPs at the toe edge
    # Act
    result = statics.static_torques(model, pose.qpos, supports)
    # Assert
    assert result.residual > 1.0


def test_two_feet_need_given_centres_of_pressure(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.cad_stand(model)
    # Act / Assert
    with pytest.raises(ValueError):
        statics.static_torques(model, pose.qpos, (statics.Support("l"), statics.Support("r")))


def test_unknown_support_side_is_refused(model: mujoco.MjModel) -> None:
    # Arrange
    pose = poses.cad_stand(model)
    # Act / Assert
    with pytest.raises(ValueError):
        statics.static_torques(model, pose.qpos, (statics.Support("middle"),))


def test_centre_of_pressure_outside_the_sole_is_flagged(model: mujoco.MjModel) -> None:
    # Arrange
    outside = (poses.foot_centre_x("l"), poses.TOE_Y_M - 0.01)
    # Act / Assert
    assert not statics.inside_sole("l", outside)
    assert statics.inside_sole("l", (poses.foot_centre_x("l"), poses.TOE_Y_M))
