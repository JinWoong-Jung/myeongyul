"""Reward of the walking policy: the terms and weights of the PhoneBot paper (its Table VI, items 17 to 19 of
docs/research/paper_phonebot_rl_facts.md), reward per step = dt * sum of weight * term.

The paper gives names, weights and a few constants (sigma 0.1, foot height 0.03 m, air time over 0.2 s, hip roll
gate |vy| < 0.1, spacing under 0.05 m, torque use over 80 %). The formulas behind the names are those of the public
MuJoCo Playground joystick environments (docs/research/playground_joystick_facts.md) wherever the paper's name
matches one. The sum is used as the paper writes it (the T1 and Berkeley environments clip it at zero; the paper
does not mention a clip). ASSUMED, because neither source settles it:
  * torque use: sum of max(0, |tau| / limit - 0.8), limit being the servo's limit in the direction of tau (at
    most 0.2 per joint, so that a saturated joint costs about as much here as in the squared-torque term);
  * corner phase and corner clearance: the foot terms taken with the mean over the four sole corners;
  * foot spacing: clip(0.05 m - lateral distance of the sole centres, 0, 0.05 m), the T1 form with the paper's 0.05;
  * foot parallel: squared horizontal part of each sole's up axis;
  * the width of the phase terms: Playground uses exp(-error / 0.01) with a 0.12 m swing; here the swing is 0.03 m
    and the width is scaled by (0.03 / 0.12)^2 so the term keeps its shape;
  * pose weights: 0.5 on hip pitch, knee and ankle pitch (the paper says "ankle"), 1 elsewhere;
  * air time: the upper clip 0.3 s of Playground.
Foot slip follows the paper (squared horizontal speed of a foot in contact), not Playground (which uses the base).

Easing (not in the paper; the cost curriculum of Hwangbo et al., Science Robotics 2019): training can start with the
EASED terms, the costs of effort, smoothness, posture and step shape, multiplied by a factor below 1 that the trainer
raises to 1. With the full weights from the first step a trial run of 20 million steps learned to stand and never
lifted a foot (out/walk/trials/paper_reward_progress.csv): a first low or short step costs more (foot height -5 and
air time at the landing, torque terms for the exploration noise) than the phase terms pay for it. The terms that keep
the robot upright and its feet apart keep their full weight throughout. Evaluation and the final policy use factor 1.

Shaping (not in the paper; after the swing-phase force cost of Siekmann et al., ICRA 2021): one more term, swing_load,
the share of the ground force carried by each foot times how far the gait clock has that foot in swing (0 to 1).
The phase terms of the paper change only once a foot has left the ground, so around standing they give the learner
no direction (two eased trial runs of 9 million steps kept standing); the load on a foot changes as soon as the weight
shifts. The trainer gives this term a factor that falls to 0 while the easing factor rises to 1, so the reward at the
end of training is the paper's.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from sim.walk import gait

SIGMA = 0.1
SWING_PEAK_M = 0.03
PLAYGROUND_SWING_M, PLAYGROUND_PHASE_WIDTH = 0.12, 0.01
PHASE_WIDTH = PLAYGROUND_PHASE_WIDTH * (SWING_PEAK_M / PLAYGROUND_SWING_M) ** 2
AIR_MIN_S, AIR_SPAN_S = 0.2, 0.3
DEADZONE = 0.05
LATERAL_GATE = 0.1
USE_FROM = 0.8
SOFT_LIMIT = 0.95
SPACING_M = 0.05
SHAPING: Mapping[str, float] = MappingProxyType({"swing_load": -3.0})
EASED = frozenset({"torque_l1", "torque_l2", "torque_use", "action_rate", "joint_acc", "joint_vel", "pose",
                   "hip_roll_deviation", "knee_deviation", "stand_still", "feet_clearance", "feet_height",
                   "corner_clearance"})
HALF_WEIGHT_JOINTS = ("hip_pitch", "knee", "ankle_pitch")
WEIGHTS: Mapping[str, float] = MappingProxyType({
    "tracking_lin_vel": 4.0, "tracking_ang_vel": 4.0, "alive": 0.5,
    "lin_vel_z": -0.2, "ang_vel_xy": -0.1, "orientation": -10.0,
    "torque_l1": -0.1, "torque_l2": -1.0, "torque_use": -2.0,
    "action_rate": -0.2, "joint_acc": -2e-6, "joint_vel": -0.002, "joint_limit": -1.0,
    "pose": -1.5, "hip_roll_deviation": -1.0, "knee_deviation": -0.005, "stand_still": -0.1,
    "feet_air_time": 10.0, "feet_phase": 1.2, "corner_phase": 1.5,
    "feet_clearance": -5.0, "feet_height": -5.0, "corner_clearance": -10.0,
    "feet_parallel": -5.0, "feet_slip": -10.0, "feet_spacing": -1.0, "feet_collision": -1.0,
})


@dataclass(frozen=True)
class Signals:
    """What the reward reads, one row per robot (SI units; velocities and gravity at the IMU in its own frame)."""
    command: np.ndarray            # (n, 3) vx, vy, yaw rate
    linvel: np.ndarray             # (n, 3)
    gyro: np.ndarray               # (n, 3)
    gravity: np.ndarray            # (n, 3) the world's down direction, unit
    joint_pos: np.ndarray          # (n, 13)
    joint_vel: np.ndarray
    joint_acc: np.ndarray
    torque: np.ndarray
    torque_use: np.ndarray         # (n, 13) |torque| over the servo's limit in that direction
    action: np.ndarray
    last_action: np.ndarray
    foot_pos: np.ndarray           # (n, 2, 3) sole centres, world
    foot_vel: np.ndarray           # (n, 2, 3) world
    foot_up: np.ndarray            # (n, 2, 3) up axis of each sole, world
    corner_z: np.ndarray           # (n, 2, 4) height of the sole corners
    contact: np.ndarray            # (n, 2) bool
    first_contact: np.ndarray      # (n, 2) bool, the step a foot lands
    air_time: np.ndarray           # (n, 2) s
    swing_peak: np.ndarray         # (n, 2) m, highest sole centre since the last contact
    phase: np.ndarray              # (n, 2)
    foot_load: np.ndarray          # (n, 2) share of the ground force on each foot (0 with both feet in the air)
    feet_lateral: np.ndarray       # (n,) m, sideways distance of the sole centres in the heading frame
    feet_touching: np.ndarray      # (n,) bool


@dataclass(frozen=True)
class Setup:
    """Constants of the robot the terms need (actuator order)."""
    home: np.ndarray
    pose_weight: np.ndarray
    soft_low: np.ndarray
    soft_high: np.ndarray
    hip_roll: np.ndarray           # joint indices
    knee: np.ndarray


def setup(joint_names: tuple[str, ...], home: np.ndarray, low: np.ndarray, high: np.ndarray) -> Setup:
    """Reward constants for the joints in actuator order."""
    weight = np.array([0.5 if name[2:] in HALF_WEIGHT_JOINTS else 1.0 for name in joint_names])
    centre, half = (low + high) / 2.0, (high - low) / 2.0 * SOFT_LIMIT
    pick = lambda suffix: np.array([i for i, name in enumerate(joint_names) if name.endswith(suffix)])  # noqa: E731
    return Setup(np.asarray(home, dtype=float), weight, centre - half, centre + half, pick("hip_roll"), pick("knee"))


def _moving(s: Signals) -> np.ndarray:
    return np.linalg.norm(s.command, axis=1) > DEADZONE


def _foot_speed(s: Signals) -> np.ndarray:
    return np.linalg.norm(s.foot_vel[..., :2], axis=-1)


def _tracking_lin_vel(s: Signals, _: Setup) -> np.ndarray:
    return np.exp(-np.sum((s.command[:, :2] - s.linvel[:, :2]) ** 2, axis=1) / SIGMA)


def _tracking_ang_vel(s: Signals, _: Setup) -> np.ndarray:
    return np.exp(-(s.command[:, 2] - s.gyro[:, 2]) ** 2 / SIGMA)


def _torque_use(s: Signals, _: Setup) -> np.ndarray:
    return np.sum(np.clip(s.torque_use - USE_FROM, 0.0, None), axis=1)


def _joint_limit(s: Signals, k: Setup) -> np.ndarray:
    return np.sum(np.clip(k.soft_low - s.joint_pos, 0.0, None) + np.clip(s.joint_pos - k.soft_high, 0.0, None), axis=1)


def _feet_air_time(s: Signals, _: Setup) -> np.ndarray:
    landed = np.minimum((s.air_time - AIR_MIN_S) * s.first_contact, AIR_SPAN_S)
    return np.sum(landed, axis=1) * _moving(s)


def _feet_phase(s: Signals, _: Setup) -> np.ndarray:
    error = np.sum((s.foot_pos[..., 2] - gait.swing_height(s.phase, SWING_PEAK_M)) ** 2, axis=1)
    return np.exp(-error / PHASE_WIDTH)


def _corner_phase(s: Signals, _: Setup) -> np.ndarray:
    wanted = gait.swing_height(s.phase, SWING_PEAK_M)[..., None]
    return np.exp(-np.sum(np.mean((s.corner_z - wanted) ** 2, axis=2), axis=1) / PHASE_WIDTH)


def _feet_clearance(s: Signals, _: Setup) -> np.ndarray:
    return np.sum(np.abs(s.foot_pos[..., 2] - SWING_PEAK_M) * np.sqrt(_foot_speed(s)), axis=1)


def _corner_clearance(s: Signals, _: Setup) -> np.ndarray:
    return np.sum(np.mean(np.abs(s.corner_z - SWING_PEAK_M), axis=2) * np.sqrt(_foot_speed(s)), axis=1)


def _feet_height(s: Signals, _: Setup) -> np.ndarray:
    return np.sum((s.swing_peak / SWING_PEAK_M - 1.0) ** 2 * s.first_contact, axis=1)


Term = Callable[[Signals, Setup], np.ndarray]
TERMS: Mapping[str, Term] = MappingProxyType({
    "tracking_lin_vel": _tracking_lin_vel,
    "tracking_ang_vel": _tracking_ang_vel,
    "alive": lambda s, k: np.ones(len(s.command)),
    "lin_vel_z": lambda s, k: s.linvel[:, 2] ** 2,
    "ang_vel_xy": lambda s, k: np.sum(s.gyro[:, :2] ** 2, axis=1),
    "orientation": lambda s, k: np.sum(s.gravity[:, :2] ** 2, axis=1),
    "torque_l1": lambda s, k: np.sum(np.abs(s.torque), axis=1),
    "torque_l2": lambda s, k: np.sum(s.torque ** 2, axis=1),
    "torque_use": _torque_use,
    "action_rate": lambda s, k: np.sum((s.action - s.last_action) ** 2, axis=1),
    "joint_acc": lambda s, k: np.sum(s.joint_acc ** 2, axis=1),
    "joint_vel": lambda s, k: np.sum(s.joint_vel ** 2, axis=1),
    "joint_limit": _joint_limit,
    "pose": lambda s, k: np.sum(k.pose_weight * (s.joint_pos - k.home) ** 2, axis=1),
    "hip_roll_deviation": lambda s, k: (np.sum(np.abs(s.joint_pos - k.home)[:, k.hip_roll], axis=1)
                                        * (np.abs(s.command[:, 1]) < LATERAL_GATE)),
    "knee_deviation": lambda s, k: np.sum(np.abs(s.joint_pos - k.home)[:, k.knee], axis=1),
    "stand_still": lambda s, k: np.sum(np.abs(s.joint_pos - k.home), axis=1) * ~_moving(s),
    "feet_air_time": _feet_air_time,
    "feet_phase": _feet_phase,
    "corner_phase": _corner_phase,
    "feet_clearance": _feet_clearance,
    "feet_height": _feet_height,
    "corner_clearance": _corner_clearance,
    "feet_parallel": lambda s, k: np.sum(s.foot_up[..., :2] ** 2, axis=(1, 2)),
    "feet_slip": lambda s, k: np.sum(_foot_speed(s) ** 2 * s.contact, axis=1),
    "feet_spacing": lambda s, k: np.clip(SPACING_M - s.feet_lateral, 0.0, SPACING_M),
    "feet_collision": lambda s, k: s.feet_touching.astype(float),
})


def _swing_load(s: Signals, _: Setup) -> np.ndarray:
    return np.sum(gait.swing_height(s.phase, 1.0) * s.foot_load, axis=1)


SHAPING_TERMS: Mapping[str, Term] = MappingProxyType({"swing_load": _swing_load})
ALL_WEIGHTS: Mapping[str, float] = MappingProxyType({**WEIGHTS, **SHAPING})


def terms(signals: Signals, constants: Setup) -> dict[str, np.ndarray]:
    """Every term before its weight, one value per robot (the paper's terms and the shaping term)."""
    return {name: np.asarray(term(signals, constants), dtype=float)
            for name, term in (*TERMS.items(), *SHAPING_TERMS.items())}


def total(values: Mapping[str, np.ndarray], dt_s: float, ease: float = 1.0, shaping: float = 0.0) -> np.ndarray:
    """Reward of the step: dt * weighted sum of the paper's terms, the EASED ones multiplied by `ease`, plus
    `shaping` times the shaping term (module text). The defaults give the paper's reward."""
    paper = sum(WEIGHTS[name] * values[name] * (ease if name in EASED else 1.0) for name in WEIGHTS)
    extra = sum(SHAPING[name] * values[name] for name in SHAPING)
    return dt_s * (paper + shaping * extra)
