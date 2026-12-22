"""The servo model of the PhoneBot paper for many robots at once (arrays of shape robots x joints).

The same model as sim/motions.py (its module text explains every rule): tau = kp_eff (target - q) - kd_min v with
kp_eff = rho kp while the motor is backdriven (qacc (target - q) < 0), clamped to the speed-dependent accelerating
limit and the braking limit, full braking for an accelerating command past the no-load speed, and the accelerating
limit in both directions below the speed deadband. tests/test_walk_servo.py checks this file against the scalar
functions of sim/motions.py value by value.

Randomisation per episode (paper, docs/research/paper_phonebot_rl_facts.md item 14): multipliers on kp in
[0.7, 1.3]; on the accelerating, braking and no-load torques in [0.75, 1.1]; on the two speed breakpoints and the
powered damping in [0.9, 1.1]; on the backdrive ratio in [0.5, 1.5]. ASSUMED: one multiplier per joint and
quantity, drawn independently (the paper does not say whether joints share them).

XC430 joints (hip roll and ankle pitch, cad/actuators.py): the torque study keeps every joint at the XL430 limits
until the XC430 curve is measured on the bench (docs/design.md 11), and that is the default here (scale 1). A study
variant multiplies the three torque values of the XC430 joints by a scale; XC430_STALL_RATIO, the ratio of the two
stall torques at 11.1 V (1.7 / 1.4), is the ASSUMED scale of that variant. Speeds stay those of the XL430.
"""
from __future__ import annotations

from dataclasses import dataclass, fields

import numpy as np

from cad import actuators as act
from sim import joints as jt, motions

KP_RANGE = (0.7, 1.3)
TORQUE_RANGE = (0.75, 1.1)
SPEED_RANGE = (0.9, 1.1)
BACKDRIVE_RANGE = (0.5, 1.5)
MULTIPLIERS = {"kp": KP_RANGE, "torque_limit": TORQUE_RANGE, "braking_torque": TORQUE_RANGE,
               "no_load_torque": TORQUE_RANGE, "knee_speed": SPEED_RANGE, "no_load_speed": SPEED_RANGE,
               "powered_damping": SPEED_RANGE, "backdrive_ratio": BACKDRIVE_RANGE}
XC430_STALL_RATIO = act.XC430_STALL_TORQUE_11V1 / act.XL430_STALL_TORQUE
TORQUE_FIELDS = ("torque_limit", "braking_torque", "no_load_torque")


@dataclass(frozen=True)
class ServoBatch:
    """Servo parameters per robot and joint (SI units, arrays of one shape)."""
    kp: np.ndarray
    powered_damping: np.ndarray
    torque_limit: np.ndarray
    braking_torque: np.ndarray
    no_load_torque: np.ndarray
    knee_speed: np.ndarray
    no_load_speed: np.ndarray
    backdrive_ratio: np.ndarray

    def replace_rows(self, rows: np.ndarray, other: "ServoBatch") -> "ServoBatch":
        """A copy with the given robots taken from another batch (of len(rows) robots)."""
        values = {}
        for field in fields(self):
            array = getattr(self, field.name).copy()
            array[rows] = getattr(other, field.name)
            values[field.name] = array
        return ServoBatch(**values)


def torque_scale(joint_names: tuple[str, ...], xc430_scale: float) -> np.ndarray:
    """Per-joint multiplier of the torque values: xc430_scale on the XC430 joints, 1 elsewhere."""
    return np.array([xc430_scale if name in act.XC430_JOINTS else 1.0 for name in joint_names])


def nominal(robots: int, joints: int, servo: jt.ServoModel = jt.SERVO,
            scale: np.ndarray | None = None) -> ServoBatch:
    """Every robot and joint with the paper's values; `scale` (per joint) multiplies the three torque values."""
    values = {field.name: np.full((robots, joints), float(getattr(servo, field.name)))
              for field in fields(ServoBatch)}
    if scale is not None:
        values.update({name: values[name] * scale for name in TORQUE_FIELDS})
    return ServoBatch(**values)


def randomized(robots: int, joints: int, rng: np.random.Generator, servo: jt.ServoModel = jt.SERVO,
               scale: np.ndarray | None = None) -> ServoBatch:
    """Every robot and joint with its own multipliers (module text)."""
    base = nominal(robots, joints, servo, scale)
    return ServoBatch(**{name: getattr(base, name) * rng.uniform(low, high, (robots, joints))
                         for name, (low, high) in MULTIPLIERS.items()})


def accelerating_limit(speed: np.ndarray, servo: ServoBatch) -> np.ndarray:
    """Torque limit in the accelerating direction at |speed| (flat, then linear down to the no-load torque)."""
    share = np.clip((speed - servo.knee_speed) / (servo.no_load_speed - servo.knee_speed), 0.0, 1.0)
    return servo.torque_limit + share * (servo.no_load_torque - servo.torque_limit)


def bounds(velocity: np.ndarray, command: np.ndarray, servo: ServoBatch) -> tuple[np.ndarray, np.ndarray]:
    """(lowest, highest) torque allowed at a joint velocity for a commanded torque."""
    speed = np.abs(velocity)
    forward = velocity > 0.0
    accelerating = accelerating_limit(speed, servo)
    low = np.where(forward, -servo.braking_torque, -accelerating)
    high = np.where(forward, accelerating, servo.braking_torque)
    direction = np.where(forward, 1.0, -1.0)
    runaway = (speed > servo.no_load_speed) & (command * direction > 0.0)
    brake = -direction * servo.braking_torque
    low, high = np.where(runaway, brake, low), np.where(runaway, brake, high)
    slow = speed < motions.SPEED_DEADBAND_RAD_S
    return np.where(slow, -servo.torque_limit, low), np.where(slow, servo.torque_limit, high)


def torque(target: np.ndarray, position: np.ndarray, velocity: np.ndarray, acceleration: np.ndarray,
           servo: ServoBatch) -> np.ndarray:
    """Motor torque (N m) of every joint for its position target (module text)."""
    error = target - position
    gain = np.where(acceleration * error < 0.0, servo.backdrive_ratio * servo.kp, servo.kp)
    command = gain * error - servo.powered_damping * velocity
    low, high = bounds(velocity, command, servo)
    return np.clip(command, low, high)


def utilisation(torque_nm: np.ndarray, velocity: np.ndarray, servo: ServoBatch) -> np.ndarray:
    """|torque| over the servo's limit in the direction of that torque (accelerating limit along the motion, braking
    limit against it)."""
    low, high = bounds(velocity, torque_nm, servo)
    limit = np.where(torque_nm >= 0.0, np.abs(high), np.abs(low))
    return np.abs(torque_nm) / limit
