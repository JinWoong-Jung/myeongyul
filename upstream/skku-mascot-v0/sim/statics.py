"""Static joint torques of a pose: gravity balanced by vertical support forces at given centres of pressure.

Method (generalized-force balance on the free-base MuJoCo model, no simulation):
  1. With zero velocity and acceleration the equation of motion is  qfrc_actuator + sum_i J_i^T f_i = qfrc_bias,
     where qfrc_bias is then the gravity term (MuJoCo mj_forward) and J_i is the translational Jacobian
     (mj_jac) of the point of foot i at its centre of pressure on the ground.
  2. Each support force is vertical, f_i = (0, 0, F_i) (gravity is vertical, so a static support needs no friction).
  3. The six free-base rows have no actuator: they give the support forces, F = lstsq(J_free^T, bias_free). On one
     foot the centre of pressure is the ground projection of the centre of mass; on two feet each foot's centre of
     pressure is given and the forces follow. The remaining error of those six rows is the `residual` (N and N m):
     it is zero when the given centres of pressure fit the pose's centre of mass.
  4. The joint rows then give the actuator torque each joint must hold: tau = bias_joint - sum_i F_i J_i,joint.
A load factor (1.3 x for the walking upper bound) scales gravity and with it every force and torque.

Passive joint friction (0.069 N m friction loss) and damping are left out: the torques are what the servo holds.
Proof cases with known answers: tests/test_sim_statics.py (a point mass on a hinged link, m g L cos(angle), and on
the robot the moment of the gravity of the bodies beyond each joint about the joint axis).
"""
from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

import mujoco
import numpy as np

from sim import joints as jt, poses

LOG = logging.getLogger(__name__)

FREE_DOFS = 6
INSIDE_TOLERANCE_M = poses.SOLVE_TOLERANCE_M       # a solved CoM lies within this of its target
Z_ROW = 2

XY = tuple[float, float]


@dataclass(frozen=True)
class Support:
    """A supporting foot and its centre of pressure on the ground (m); None on one foot: under the CoM."""
    side: str
    cop_xy_m: XY | None = None


@dataclass(frozen=True)
class StaticResult:
    """Actuator torque per joint (N m), support force per foot (N), centres of pressure (m), whether each lies on
    its sole, the free-base balance residual and the total weight (N), all at the load factor."""
    torques: Mapping[str, float]
    forces_n: Mapping[str, float]
    cops_m: Mapping[str, XY]
    cop_inside: Mapping[str, bool]
    residual: float
    weight_n: float


def feet_at(cop_y_m: float, outward_m: float = 0.0) -> tuple[Support, Support]:
    """Both feet with their centres of pressure at the given y, on the sole centre lines moved outward_m outward
    (away from the midline; negative: inward). On two flat feet the lateral split is statically indeterminate: the
    roll torques (hip roll, ankle roll) follow from this choice, the pitch torques barely change."""
    return tuple(Support(side, (poses.foot_centre_x(side) + jt.SIDE_SIGN[side] * outward_m, cop_y_m))
                 for side in poses.SIDES)


SOLE_HALF_X_M = (poses.FOOT.x[1] - poses.FOOT.x[0]) / 2.0 * poses.M_PER_MM


def sole_margin(side: str, cop_xy_m: XY) -> float:
    """Distance (m) from a ground point to the nearest edge of one sole; negative outside the sole."""
    lateral = SOLE_HALF_X_M - abs(cop_xy_m[0] - poses.foot_centre_x(side))
    return float(min(lateral, cop_xy_m[1] - poses.TOE_Y_M, poses.HEEL_Y_M - cop_xy_m[1]))


def inside_sole(side: str, cop_xy_m: XY) -> bool:
    """Whether a ground point lies on the sole (the foot in its CAD place) of one foot."""
    return sole_margin(side, cop_xy_m) >= -INSIDE_TOLERANCE_M


def _check_supports(model: mujoco.MjModel, supports: Sequence[Support]) -> None:
    sides = [support.side for support in supports]
    for side in sides:
        if side not in poses.SIDES:
            raise ValueError(f"unknown support side {side!r}")
    if len(set(sides)) != len(sides):
        raise ValueError(f"a foot is listed twice: {sides}")
    free = model.njnt > 0 and model.jnt_type[0] == mujoco.mjtJoint.mjJNT_FREE
    if supports and not free:
        raise ValueError("supports need the free-base model")
    if len(supports) > 1 and any(support.cop_xy_m is None for support in supports):
        raise ValueError("on two feet every centre of pressure must be given")


def _support_rows(model: mujoco.MjModel, data: mujoco.MjData, supports: Sequence[Support]) -> tuple[np.ndarray, dict]:
    """Vertical Jacobian row of each support point (n_supports x nv) and the centre of pressure of each foot."""
    rows, cops = [], {}
    for support in supports:
        cop = support.cop_xy_m if support.cop_xy_m is not None else tuple(float(v) for v in data.subtree_com[0][:2])
        jacp, jacr = np.zeros((3, model.nv)), np.zeros((3, model.nv))
        body = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, f"{support.side}_foot")
        mujoco.mj_jac(model, data, jacp, jacr, np.array([cop[0], cop[1], 0.0]), body)
        rows.append(jacp[Z_ROW].copy())
        cops[support.side] = (float(cop[0]), float(cop[1]))
    return np.array(rows).reshape(len(supports), model.nv), cops


def _joint_torques(model: mujoco.MjModel, generalized: np.ndarray) -> dict[str, float]:
    return {model.joint(index).name: float(generalized[model.jnt_dofadr[index]]) for index in range(model.njnt)
            if model.jnt_type[index] == mujoco.mjtJoint.mjJNT_HINGE}


def static_torques(model: mujoco.MjModel, qpos: Sequence[float], supports: Sequence[Support] = (),
                   gravity_scale: float = 1.0) -> StaticResult:
    """Actuator torques that hold the pose still on the given supports (see the module text for the method)."""
    _check_supports(model, supports)
    data = mujoco.MjData(model)
    data.qpos[:] = qpos
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)
    bias = data.qfrc_bias.copy()
    rows, cops = _support_rows(model, data, supports)
    forces, residual = np.zeros(len(supports)), 0.0
    if supports:
        forces = np.linalg.lstsq(rows[:, :FREE_DOFS].T, bias[:FREE_DOFS], rcond=None)[0]
        residual = float(np.linalg.norm(rows[:, :FREE_DOFS].T @ forces - bias[:FREE_DOFS]))
    actuator = (bias - rows.T @ forces) * gravity_scale
    weight = mujoco.mj_getTotalmass(model) * float(np.linalg.norm(model.opt.gravity)) * gravity_scale
    by_side = {support.side: float(force) * gravity_scale for support, force in zip(supports, forces)}
    if any(force < 0.0 for force in by_side.values()):
        LOG.warning("a support pulls on the ground: %s", by_side)
    return StaticResult(MappingProxyType(_joint_torques(model, actuator)), MappingProxyType(by_side),
                        MappingProxyType(cops), MappingProxyType({side: inside_sole(side, cop)
                                                                  for side, cop in cops.items()}),
                        residual * gravity_scale, weight)
