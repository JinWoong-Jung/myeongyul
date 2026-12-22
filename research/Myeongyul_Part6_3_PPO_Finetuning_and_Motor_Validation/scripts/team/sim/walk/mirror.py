"""Left-right mirroring of what the actor sees and does (PhoneBot paper, sagittal mirror augmentation, item 23).

Body frame: x forward, y left, z up. Under the mirror y -> -y a polar vector (gravity, velocity) changes the sign of
y, an axial vector (angular rate) the signs of x and z, and the command (vx, vy, wz) the signs of vy and wz.

Joints: this model gives the right leg mirrored axes (sim/joints.py), so equal angles on both legs are mirror
images. The mirror therefore swaps the two legs without a sign change and turns the torso yaw the other way. (The
paper flips every hinge sign because its CAD has every axis on local +z.) The gait clock swaps left and right.
tests/test_walk_gait_mirror.py checks the tables against the physically mirrored robot.

Actor observation (52): gyro 3, gravity 3, command 3, joint positions 13, joint speeds 13, last action 13, clock 4.
"""
from __future__ import annotations

import numpy as np

JOINTS = 13
LEG = 6
ACTOR_SIZE = 52
POLAR = np.array([1.0, -1.0, 1.0])
AXIAL = np.array([-1.0, 1.0, -1.0])
COMMAND = np.array([1.0, -1.0, -1.0])
JOINT_ORDER = np.array([0, *range(1 + LEG, 1 + 2 * LEG), *range(1, 1 + LEG)])
JOINT_SIGN = np.array([-1.0, *([1.0] * (2 * LEG))])
CLOCK_ORDER = np.array([1, 0, 3, 2])
_HEAD = np.concatenate((AXIAL, POLAR, COMMAND))
_JOINT_BLOCKS = 3
OBSERVATION_ORDER = np.concatenate((np.arange(_HEAD.size),
                                    *(_HEAD.size + block * JOINTS + JOINT_ORDER for block in range(_JOINT_BLOCKS)),
                                    _HEAD.size + _JOINT_BLOCKS * JOINTS + CLOCK_ORDER))
OBSERVATION_SIGN = np.concatenate((_HEAD, *([JOINT_SIGN] * _JOINT_BLOCKS), np.ones(CLOCK_ORDER.size)))


def action(values: np.ndarray) -> np.ndarray:
    """Joint-ordered values (..., 13) of the mirrored robot."""
    return values[..., JOINT_ORDER] * JOINT_SIGN


def observation(values: np.ndarray) -> np.ndarray:
    """Actor observations (..., 52) of the mirrored robot."""
    return values[..., OBSERVATION_ORDER] * OBSERVATION_SIGN
