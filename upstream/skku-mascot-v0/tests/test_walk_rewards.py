"""Tests of sim/walk/rewards.py: the weights are the paper's table and each term reads what its name says."""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from sim import joints
from sim.walk import rewards

NAMES = tuple(joint.name for joint in joints.JOINTS)
PAPER_WEIGHTS = {
    "tracking_lin_vel": 4.0, "tracking_ang_vel": 4.0, "alive": 0.5, "lin_vel_z": -0.2, "ang_vel_xy": -0.1,
    "orientation": -10.0, "torque_l1": -0.1, "torque_l2": -1.0, "torque_use": -2.0, "action_rate": -0.2,
    "joint_acc": -2e-6, "joint_vel": -0.002, "joint_limit": -1.0, "pose": -1.5, "hip_roll_deviation": -1.0,
    "knee_deviation": -0.005, "stand_still": -0.1, "feet_air_time": 10.0, "feet_phase": 1.2, "corner_phase": 1.5,
    "feet_clearance": -5.0, "feet_height": -5.0, "corner_clearance": -10.0, "feet_parallel": -5.0,
    "feet_slip": -10.0, "feet_spacing": -1.0, "feet_collision": -1.0}
HOME = np.linspace(-0.3, 0.3, 13)
SETUP = rewards.setup(NAMES, HOME, np.full(13, -1.0), np.full(13, 1.0))


def standing(robots: int = 1) -> rewards.Signals:
    """A robot standing still in its home pose with a zero command."""
    zeros3, joints13 = np.zeros((robots, 3)), np.zeros((robots, 13))
    up = np.tile([0.0, 0.0, 1.0], (robots, 2, 1))
    return rewards.Signals(
        command=zeros3, linvel=zeros3, gyro=zeros3, gravity=np.tile([0.0, 0.0, -1.0], (robots, 1)),
        joint_pos=np.tile(HOME, (robots, 1)), joint_vel=joints13, joint_acc=joints13, torque=joints13,
        torque_use=joints13, action=joints13, last_action=joints13, foot_pos=np.zeros((robots, 2, 3)),
        foot_vel=np.zeros((robots, 2, 3)), foot_up=up, corner_z=np.zeros((robots, 2, 4)),
        contact=np.ones((robots, 2), dtype=bool), first_contact=np.zeros((robots, 2), dtype=bool),
        air_time=np.zeros((robots, 2)), swing_peak=np.zeros((robots, 2)), phase=np.full((robots, 2), math.pi),
        foot_load=np.full((robots, 2), 0.5), feet_lateral=np.full(robots, 0.105),
        feet_touching=np.zeros(robots, dtype=bool))


def change(**fields: np.ndarray) -> dict[str, np.ndarray]:
    return rewards.terms(dataclasses.replace(standing(), **fields), SETUP)


def test_weights_are_the_table_of_the_paper() -> None:
    assert dict(rewards.WEIGHTS) == PAPER_WEIGHTS
    assert set(rewards.TERMS) == set(PAPER_WEIGHTS)


def test_standing_still_at_home_earns_only_the_positive_terms() -> None:
    # Act
    values = rewards.terms(standing(), SETUP)
    # Assert
    positive = {"tracking_lin_vel", "tracking_ang_vel", "alive", "feet_phase", "corner_phase"}
    assert all(values[name][0] == pytest.approx(1.0) for name in positive)
    assert all(values[name][0] == pytest.approx(0.0, abs=1e-12) for name in set(values) - positive)
    assert set(values) == {*PAPER_WEIGHTS, *rewards.SHAPING}
    assert rewards.total(values, 0.02)[0] == pytest.approx(0.02 * (4.0 + 4.0 + 0.5 + 1.2 + 1.5))


def test_tracking_terms_fall_with_the_squared_error_over_sigma() -> None:
    values = change(command=np.array([[0.3, 0.0, 0.5]]), linvel=np.array([[0.1, 0.1, 0.0]]),
                    gyro=np.array([[0.0, 0.0, 0.2]]))
    assert values["tracking_lin_vel"][0] == pytest.approx(math.exp(-(0.04 + 0.01) / 0.1))
    assert values["tracking_ang_vel"][0] == pytest.approx(math.exp(-0.09 / 0.1))


def test_base_terms_read_vertical_speed_roll_pitch_rate_and_tilt() -> None:
    values = change(linvel=np.array([[0.0, 0.0, 0.2]]), gyro=np.array([[0.3, 0.4, 9.0]]),
                    gravity=np.array([[0.6, 0.0, -0.8]]))
    assert values["lin_vel_z"][0] == pytest.approx(0.04)
    assert values["ang_vel_xy"][0] == pytest.approx(0.25)
    assert values["orientation"][0] == pytest.approx(0.36)


def test_torque_terms_and_torque_use_above_80_percent() -> None:
    torque = np.zeros((1, 13))
    torque[0, :2] = (0.5, -0.9)
    use = np.zeros((1, 13))
    use[0, :3] = (0.5, 0.9, 1.0)
    values = change(torque=torque, torque_use=use)
    assert values["torque_l1"][0] == pytest.approx(1.4)
    assert values["torque_l2"][0] == pytest.approx(0.25 + 0.81)
    assert values["torque_use"][0] == pytest.approx(0.1 + 0.2)


def test_joint_terms() -> None:
    position = HOME.copy()[None, :]
    position[0, NAMES.index("l_knee")] += 0.2
    position[0, NAMES.index("r_hip_roll")] -= 0.1
    position[0, NAMES.index("torso_yaw")] = 0.98                      # soft limit is 0.95
    values = change(joint_pos=position, joint_vel=np.full((1, 13), 2.0), joint_acc=np.full((1, 13), 10.0),
                    action=np.full((1, 13), 0.3), last_action=np.full((1, 13), 0.1))
    yaw_off = 0.98 - HOME[0]
    assert values["knee_deviation"][0] == pytest.approx(0.2)
    assert values["hip_roll_deviation"][0] == pytest.approx(0.1)
    assert values["pose"][0] == pytest.approx(0.5 * 0.04 + 1.0 * 0.01 + yaw_off ** 2)
    assert values["joint_limit"][0] == pytest.approx(0.03)
    assert values["joint_vel"][0] == pytest.approx(13 * 4.0)
    assert values["joint_acc"][0] == pytest.approx(13 * 100.0)
    assert values["action_rate"][0] == pytest.approx(13 * 0.04)
    assert values["stand_still"][0] == pytest.approx(0.2 + 0.1 + yaw_off)


def test_hip_roll_deviation_is_off_while_a_sideways_command_is_given() -> None:
    position = HOME.copy()[None, :]
    position[0, NAMES.index("l_hip_roll")] += 0.2
    assert change(joint_pos=position, command=np.array([[0.0, 0.3, 0.0]]))["hip_roll_deviation"][0] == 0.0
    assert change(joint_pos=position, command=np.array([[0.3, 0.05, 0.0]]))["hip_roll_deviation"][0] == \
        pytest.approx(0.2)


def test_stand_still_is_off_while_moving() -> None:
    position = HOME.copy()[None, :] + 0.1
    assert change(joint_pos=position, command=np.array([[0.2, 0.0, 0.0]]))["stand_still"][0] == 0.0


def test_air_time_pays_the_time_over_0_2_s_when_a_foot_lands_while_moving() -> None:
    landing = dict(first_contact=np.array([[True, False]]), air_time=np.array([[0.30, 0.40]]))
    moving = np.array([[0.2, 0.0, 0.0]])
    assert change(command=moving, **landing)["feet_air_time"][0] == pytest.approx(0.10)
    assert change(**landing)["feet_air_time"][0] == 0.0                # zero command
    short = change(command=moving, first_contact=np.array([[True, True]]), air_time=np.array([[0.1, 0.9]]))
    assert short["feet_air_time"][0] == pytest.approx(-0.1 + 0.3)       # a short hop costs, a long one is capped


def test_phase_terms_peak_when_the_feet_follow_the_gait_curve() -> None:
    # Arrange: left foot at mid swing (phase 0 asks for 0.03 m), right foot on the ground (phase -pi)
    phase = np.array([[0.0, -math.pi]])
    lifted = np.zeros((1, 2, 3))
    lifted[0, 0, 2] = rewards.SWING_PEAK_M
    corners = np.zeros((1, 2, 4))
    corners[0, 0] = rewards.SWING_PEAK_M
    # Act
    follows = change(phase=phase, foot_pos=lifted, corner_z=corners)
    stays = change(phase=phase)
    # Assert
    assert follows["feet_phase"][0] == pytest.approx(1.0) and follows["corner_phase"][0] == pytest.approx(1.0)
    assert stays["feet_phase"][0] == pytest.approx(math.exp(-0.03 ** 2 / rewards.PHASE_WIDTH))
    assert stays["corner_phase"][0] == pytest.approx(stays["feet_phase"][0])
    assert stays["feet_phase"][0] < 0.3                                 # a foot left on the ground loses the term


def test_clearance_terms_weigh_the_height_error_by_the_root_of_the_foot_speed() -> None:
    velocity = np.zeros((1, 2, 3))
    velocity[0, 0, :2] = (0.3, 0.4)                                     # 0.5 m/s
    position = np.zeros((1, 2, 3))
    position[0, 0, 2] = 0.01
    corners = np.zeros((1, 2, 4))
    corners[0, 0] = (0.0, 0.0, 0.02, 0.02)
    values = change(foot_vel=velocity, foot_pos=position, corner_z=corners)
    assert values["feet_clearance"][0] == pytest.approx(0.02 * math.sqrt(0.5))
    assert values["corner_clearance"][0] == pytest.approx(0.02 * math.sqrt(0.5))


def test_foot_height_compares_the_swing_peak_with_3_cm_at_landing() -> None:
    values = change(first_contact=np.array([[True, False]]), swing_peak=np.array([[0.015, 0.0]]))
    assert values["feet_height"][0] == pytest.approx(0.25)


def test_slip_parallel_spacing_and_collision() -> None:
    velocity = np.zeros((1, 2, 3))
    velocity[0, :, 0] = (0.2, 0.3)
    up = np.array([[[0.6, 0.0, 0.8], [0.0, 0.0, 1.0]]])
    values = change(foot_vel=velocity, contact=np.array([[True, False]]), foot_up=up,
                    feet_lateral=np.array([0.02]), feet_touching=np.array([True]))
    assert values["feet_slip"][0] == pytest.approx(0.04)
    assert values["feet_parallel"][0] == pytest.approx(0.36)
    assert values["feet_spacing"][0] == pytest.approx(0.03)
    assert values["feet_collision"][0] == 1.0


def test_total_is_the_weighted_sum_times_the_step_and_can_be_negative() -> None:
    values = change(gravity=np.array([[1.0, 0.0, 0.0]]), linvel=np.array([[3.0, 3.0, 3.0]]))
    expected = 0.02 * sum(weight * values[name][0] for name, weight in rewards.WEIGHTS.items())
    assert rewards.total(values, 0.02)[0] == pytest.approx(expected) and expected < 0.0


def test_easing_scales_the_effort_and_step_shape_costs_and_nothing_else() -> None:
    torque = np.full((1, 13), 0.5)
    values = change(torque=torque, gravity=np.array([[0.6, 0.0, -0.8]]), first_contact=np.array([[True, False]]))
    full, eased = rewards.total(values, 0.02)[0], rewards.total(values, 0.02, ease=0.25)[0]
    eased_sum = sum(rewards.WEIGHTS[name] * values[name][0] for name in rewards.EASED)
    assert eased - full == pytest.approx(-0.75 * 0.02 * eased_sum) and eased > full
    assert rewards.EASED <= set(rewards.WEIGHTS) and all(rewards.WEIGHTS[name] < 0.0 for name in rewards.EASED)
    assert not {"orientation", "feet_slip", "feet_collision", "joint_limit", "lin_vel_z"} & rewards.EASED


def test_swing_load_charges_the_weight_left_on_a_foot_the_clock_has_in_swing() -> None:
    # Arrange: left foot at mid swing (phase 0), right foot in stance (phase -pi)
    phase = np.array([[0.0, -math.pi]])
    shared = change(phase=phase)
    shifted = change(phase=phase, foot_load=np.array([[0.1, 0.9]]))
    # Act / Assert
    assert shared["swing_load"][0] == pytest.approx(0.5) and shifted["swing_load"][0] == pytest.approx(0.1)
    assert rewards.terms(standing(), SETUP)["swing_load"][0] == pytest.approx(0.0, abs=1e-12)   # standing clock
    paper, shaped = rewards.total(shared, 0.02), rewards.total(shared, 0.02, shaping=1.0)
    assert shaped - paper == pytest.approx(0.02 * -3.0 * 0.5)
    assert rewards.total(shared, 0.02, shaping=0.0) == pytest.approx(paper)


def test_terms_keep_one_value_per_robot() -> None:
    values = rewards.terms(standing(5), SETUP)
    assert all(value.shape == (5,) for value in values.values())
