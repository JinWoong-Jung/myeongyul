"""Poses of the robot for the static cases and the scripted motions (inverse kinematics on the MuJoCo model).

A pose is a set of joint angles plus the free-base position that puts the supporting foot exactly where it stands in
the CAD pose: sole flat on the ground, at its zero-pose place. The leg angles are built from a few pose parameters:

  knee      knee bend (rad, positive folds the shank backward)
  hip_pitch hip pitch of the supporting leg(s) (flexion negative); the ankle pitch is -(hip_pitch + knee), so the
            foot stays parallel to the pelvis in pitch
  lean      lateral lean of both legs in the world (rad about +Y); positive moves the pelvis toward +X over the foot
  tilt      roll of the pelvis (rad about +Y); hip roll and ankle roll take it up so the feet stay flat
  bend      extra flexion of the swing leg that lifts its foot, in one of two ways (swing_mode):
              knee and hip  hip -bend, knee +2 bend, ankle -bend (the foot stays under the hip); tried first
              hip only      hip -bend, knee unchanged, ankle +bend (the bent leg swings forward and up); used when the
                            swing knee has no range left, in deep one-foot crouches

Both legs get the same lean, so they stay parallel (swing_plumb=True keeps the swing leg vertical in roll instead: the
definition of the earlier hand numbers, a reference pose in which the swing sole overlaps the stance foot). The
solver (scipy least_squares on MuJoCo forward kinematics) finds the unknown parameters that put the whole-robot
centre of mass at the target over the supporting foot (and the swing sole at the lift height). Every solved pose is
checked against the joint ranges; a pose that cannot be built raises PoseUnreachable naming the failed constraint.
"""
from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import mujoco
import numpy as np
from scipy.optimize import least_squares

from cad import params as p
from sim import joints as jt

LOG = logging.getLogger(__name__)

SIDES = ("l", "r")
M_PER_MM = 1e-3
FOOT = p.MEASURED_FOOT
FOOT_CENTRE_X_M = sum(FOOT.x) / 2.0 * M_PER_MM          # left foot; the right foot is mirrored
FOOT_CENTRE_Y_M = sum(FOOT.y) / 2.0 * M_PER_MM          # the mid-foot
TOE_Y_M = FOOT.y[0] * M_PER_MM                          # -Y is the front
HEEL_Y_M = FOOT.y[1] * M_PER_MM
SWING_LIFT_M = 0.015
SOLVE_TOLERANCE_M = 1e-5
SOLVER_TOLERANCE = 1e-12
LEAN_GUESS_RAD = 0.3
LEAN_BOUND_RAD = 0.8
BEND_BOUNDS_RAD = (0.0, 1.0)
HIP_ONLY_BEND_MAX_RAD = 1.2
BEND_GUESS_RAD = 0.3                    # the lift has no slope at zero bend (the leg shortens as 1 - cos)
RANGE_MARGIN_RAD = 1e-9
FREE_QPOS = 7
KNEE_AND_HIP, HIP_ONLY = "knee and hip", "hip only"
SWING_KNEE_GAIN: Mapping[str, float] = MappingProxyType({KNEE_AND_HIP: 2.0, HIP_ONLY: 0.0})
COM_X, COM_Y, LIFT, JOINT_RANGE, KNEE_RANGE = "com x", "com y", "swing lift", "joint range", "swing knee range"
CONSTRAINTS = (COM_X, COM_Y, LIFT, JOINT_RANGE, KNEE_RANGE)

Point3 = tuple[float, float, float]


class PoseUnreachable(RuntimeError):
    """A pose that cannot be built; `constraint` names what failed (one of CONSTRAINTS)."""

    def __init__(self, message: str, constraint: str) -> None:
        if constraint not in CONSTRAINTS:
            raise ValueError(f"unknown pose constraint {constraint!r}")
        super().__init__(message)
        self.constraint = constraint


@dataclass(frozen=True)
class Pose:
    """A solved pose: joint angles (rad), full qpos (free base first), the feet on the ground, the whole-robot
    centre of mass (m) and, on one foot, the height of the lowest point of the swing sole (m) and how it was lifted."""
    name: str
    qpos: tuple[float, ...]
    angles: Mapping[str, float]
    stance: tuple[str, ...]
    com_m: Point3
    swing_clearance_m: float | None = None
    swing_mode: str | None = None


def _check_side(side: str) -> None:
    if side not in SIDES:
        raise ValueError(f"unknown side {side!r}: use one of {SIDES}")


def other_side(side: str) -> str:
    _check_side(side)
    return SIDES[1 - SIDES.index(side)]


def foot_centre_x(side: str) -> float:
    """x (m) of the sole centre of one foot."""
    _check_side(side)
    return jt.SIDE_SIGN[side] * FOOT_CENTRE_X_M


def leg_angles(side: str, hip_pitch: float, knee: float, lean: float, tilt: float,
               bend: float = 0.0, knee_gain: float = SWING_KNEE_GAIN[KNEE_AND_HIP]) -> dict[str, float]:
    """Joint angles (rad) of one leg from the pose parameters (see the module text)."""
    _check_side(side)
    pitch = hip_pitch - bend
    bent = knee + knee_gain * bend
    roll = (lean - tilt, -lean) if side == "l" else (tilt - lean, lean)
    return {f"{side}_hip_yaw": 0.0, f"{side}_hip_roll": roll[0], f"{side}_hip_pitch": pitch, f"{side}_knee": bent,
            f"{side}_ankle_pitch": -(pitch + bent), f"{side}_ankle_roll": roll[1]}


def _data(model: mujoco.MjModel, qpos: Sequence[float]) -> mujoco.MjData:
    data = mujoco.MjData(model)
    data.qpos[:] = qpos
    mujoco.mj_kinematics(model, data)
    mujoco.mj_comPos(model, data)
    return data


def _with_angles(model: mujoco.MjModel, angles: Mapping[str, float]) -> np.ndarray:
    qpos = model.qpos0.copy()
    for name, value in angles.items():
        qpos[model.joint(name).qposadr[0]] = value
    return qpos


def _check_free_base(model: mujoco.MjModel) -> None:
    if model.njnt == 0 or model.jnt_type[0] != mujoco.mjtJoint.mjJNT_FREE:
        raise ValueError("poses need the free-base model (ModelOptions(fixed_base=False))")


def place_on_foot(model: mujoco.MjModel, angles: Mapping[str, float], side: str) -> np.ndarray:
    """qpos with the given joint angles and the free base placed so the foot of `side` is at its CAD pose."""
    _check_side(side)
    _check_free_base(model)
    foot = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, f"{side}_foot")
    home = _data(model, model.qpos0).xpos[foot].copy()
    qpos = _with_angles(model, angles)
    data = _data(model, qpos)
    rotation = data.xmat[foot].reshape(3, 3).T
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, rotation.flatten())
    qpos[:3] = home - rotation @ data.xpos[foot]
    qpos[3:FREE_QPOS] = quat
    return qpos


def com_of(model: mujoco.MjModel, qpos: Sequence[float]) -> np.ndarray:
    """Whole-robot centre of mass (m)."""
    return _data(model, qpos).subtree_com[0].copy()


def sole_bottom_z(model: mujoco.MjModel, qpos: Sequence[float], side: str) -> float:
    """Height (m) of the lowest corner of the sole box of one foot."""
    _check_side(side)
    data = _data(model, qpos)
    geom = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{side}_sole")
    rotation = data.geom_xmat[geom].reshape(3, 3)
    return float(data.geom_xpos[geom][2] - np.abs(rotation[2]) @ model.geom_size[geom])


def _check_ranges(model: mujoco.MjModel, angles: Mapping[str, float], name: str) -> None:
    for joint, value in angles.items():
        low, high = model.jnt_range[model.joint(joint).id]
        if not low - RANGE_MARGIN_RAD <= value <= high + RANGE_MARGIN_RAD:
            raise PoseUnreachable(f"pose {name}: {joint} {math.degrees(value):.1f} deg is outside its range",
                                  JOINT_RANGE)


def _solve(residual: Callable[[np.ndarray], np.ndarray], x0: Sequence[float],
           bounds: tuple[Sequence[float], Sequence[float]], name: str, labels: Sequence[str]) -> np.ndarray:
    """Least squares; labels name the residual components, for the error of a pose that cannot be built."""
    result = least_squares(residual, np.array(x0, dtype=float), bounds=bounds, xtol=SOLVER_TOLERANCE,
                           ftol=SOLVER_TOLERANCE, gtol=SOLVER_TOLERANCE)
    misses = np.abs(result.fun)
    worst = int(np.argmax(misses))
    if misses[worst] > SOLVE_TOLERANCE_M:
        at_bound = [i for i, value in enumerate(result.x) if np.isclose(value, bounds[0][i])
                    or np.isclose(value, bounds[1][i])]
        raise PoseUnreachable(f"pose {name}: no solution, {labels[worst]} misses by {misses[worst] * 1000:.2f} mm "
                              f"(unknowns at a bound: {at_bound})", labels[worst])
    return result.x


def _pose(model: mujoco.MjModel, name: str, angles: Mapping[str, float], stance: tuple[str, ...],
          swing: str | None = None, swing_mode: str | None = None) -> Pose:
    _check_ranges(model, angles, name)
    qpos = place_on_foot(model, angles, stance[0])
    clearance = sole_bottom_z(model, qpos, swing) if swing else None
    com = com_of(model, qpos)
    return Pose(name, tuple(float(v) for v in qpos), MappingProxyType(dict(angles)), stance,
                (float(com[0]), float(com[1]), float(com[2])), clearance, swing_mode)


def _pitch_bounds(model: mujoco.MjModel) -> tuple[float, float]:
    low, high = model.jnt_range[model.joint("l_hip_pitch").id]
    return float(low), float(high)


def double_support(model: mujoco.MjModel, knee_rad: float, target_y_m: float = FOOT_CENTRE_Y_M,
                   name: str = "double support") -> Pose:
    """Both feet flat, pelvis level, torso upright: the hip pitch that puts the centre of mass at target y."""
    def angles(hip: float) -> dict[str, float]:
        return {**leg_angles("l", hip, knee_rad, 0.0, 0.0), **leg_angles("r", hip, knee_rad, 0.0, 0.0)}

    def residual(x: np.ndarray) -> np.ndarray:
        return np.array([com_of(model, place_on_foot(model, angles(x[0]), "l"))[1] - target_y_m])

    low, high = _pitch_bounds(model)
    hip = _solve(residual, (-knee_rad / 2.0,), ([low], [high]), name, (COM_Y,))[0]
    return _pose(model, name, angles(hip), ("l", "r"))


@dataclass(frozen=True)
class OneFoot:
    """What a one-foot pose must do: stance side, knee bend and pelvis roll (rad, roll signed for the side), the
    centre-of-mass target (m), the swing lift (m) and whether the swing leg stays plumb in roll."""
    side: str
    knee: float
    tilt: float
    target_x_m: float
    target_y_m: float
    lift_m: float
    swing_plumb: bool = False


def _one_foot_angles(spec: OneFoot, x: Sequence[float], mode: str = KNEE_AND_HIP) -> dict[str, float]:
    lean, hip, bend = x
    swing_lean = 0.0 if spec.swing_plumb else lean
    swing_tilt = 0.0 if spec.swing_plumb else spec.tilt
    return {**leg_angles(spec.side, hip, spec.knee, lean, spec.tilt),
            **leg_angles(other_side(spec.side), hip, spec.knee, swing_lean, swing_tilt, bend, SWING_KNEE_GAIN[mode])}


def _com_error(model: mujoco.MjModel, spec: OneFoot, x: Sequence[float], mode: str) -> list[float]:
    com = com_of(model, place_on_foot(model, _one_foot_angles(spec, x, mode), spec.side))
    return [com[0] - spec.target_x_m, com[1] - spec.target_y_m]


def _bend_max(model: mujoco.MjModel, spec: OneFoot, mode: str, name: str) -> float:
    if mode == HIP_ONLY:
        return HIP_ONLY_BEND_MAX_RAD
    knee_high = float(model.jnt_range[model.joint(f"{other_side(spec.side)}_knee").id][1])
    bend_max = min(BEND_BOUNDS_RAD[1], (knee_high - spec.knee) / SWING_KNEE_GAIN[mode])
    if bend_max <= BEND_BOUNDS_RAD[0]:
        raise PoseUnreachable(f"pose {name}: the swing knee has no range left to lift the foot", KNEE_RANGE)
    return bend_max


def _lifted(model: mujoco.MjModel, spec: OneFoot, flat: Sequence[float], mode: str, name: str) -> np.ndarray:
    """(lean, hip pitch, bend) with the swing sole at the lift height, lifting the foot in the given mode."""
    swing = other_side(spec.side)
    low, high = _pitch_bounds(model)

    def residual(x: np.ndarray) -> np.ndarray:
        qpos = place_on_foot(model, _one_foot_angles(spec, x, mode), spec.side)
        return np.array([*_com_error(model, spec, x, mode), sole_bottom_z(model, qpos, swing) - spec.lift_m])

    bend_max = _bend_max(model, spec, mode, name)
    guess = (flat[0], flat[1], min(BEND_GUESS_RAD, bend_max / 2.0))
    x = _solve(residual, guess, ([-LEAN_BOUND_RAD, low, BEND_BOUNDS_RAD[0]], [LEAN_BOUND_RAD, high, bend_max]),
               name, (COM_X, COM_Y, LIFT))
    _check_ranges(model, _one_foot_angles(spec, x, mode), name)
    return x


def _one_foot_solve(model: mujoco.MjModel, spec: OneFoot, name: str) -> tuple[np.ndarray, str]:
    """(lean, hip pitch, swing bend) and the lift mode: first without bend; the bend is solved only if the swing foot
    is too low, first with knee and hip, then with the hip only."""
    sign = jt.SIDE_SIGN[spec.side]
    low, high = _pitch_bounds(model)
    flat = _solve(lambda x: np.array(_com_error(model, spec, (x[0], x[1], 0.0), KNEE_AND_HIP)),
                  (sign * LEAN_GUESS_RAD, -spec.knee / 2.0), ([-LEAN_BOUND_RAD, low], [LEAN_BOUND_RAD, high]), name,
                  (COM_X, COM_Y))
    unbent = np.array((flat[0], flat[1], 0.0))
    qpos = place_on_foot(model, _one_foot_angles(spec, unbent), spec.side)
    if sole_bottom_z(model, qpos, other_side(spec.side)) >= spec.lift_m:
        return unbent, KNEE_AND_HIP
    try:
        return _lifted(model, spec, flat, KNEE_AND_HIP, name), KNEE_AND_HIP
    except PoseUnreachable as error:
        LOG.debug("%s; lifting the swing foot with the hip only", error)
    return _lifted(model, spec, flat, HIP_ONLY, name), HIP_ONLY


def single_support(model: mujoco.MjModel, side: str, knee_rad: float, tilt_rad: float = 0.0,
                   torso_yaw_rad: float = 0.0, lift_m: float = SWING_LIFT_M, target_y_m: float = FOOT_CENTRE_Y_M,
                   name: str = "single support", target_x_m: float | None = None, swing_plumb: bool = False) -> Pose:
    """One foot flat, the centre of mass at (target x, target y) (default: over the sole centre line), the pelvis
    rolled by tilt_rad toward the supporting leg, the other foot lifted to at least lift_m. The torso yaw is applied
    after the solve (the legs keep the unturned pose, so the centre of pressure follows the turned torso)."""
    _check_side(side)
    target_x = foot_centre_x(side) if target_x_m is None else target_x_m
    spec = OneFoot(side, knee_rad, jt.SIDE_SIGN[side] * tilt_rad, target_x, target_y_m, lift_m, swing_plumb)
    x, mode = _one_foot_solve(model, spec, name)
    angles = {**_one_foot_angles(spec, x, mode), "torso_yaw": torso_yaw_rad}
    return _pose(model, name, angles, (side,), other_side(side), mode)


def cad_stand(model: mujoco.MjModel) -> Pose:
    """The straight CAD pose (every joint at zero) on both soles."""
    angles = {model.joint(index).name: 0.0 for index in range(1, model.njnt)}
    return _pose(model, "CAD stand", angles, ("l", "r"))
