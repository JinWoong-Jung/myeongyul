"""Per-episode changes of a robot's model: ground friction, link masses, torso load, joint friction and armature.

The PhoneBot paper says its training randomises the domain but gives ranges only for the servo (sim/walk/servo.py).
The quantities and ranges here follow the MuJoCo Playground humanoid environments
(docs/research/playground_joystick_facts.md): sliding friction of ground and soles U(0.4, 1.0) (Berkeley, G1), every
link mass times U(0.9, 1.1) with its inertia, joint friction loss times U(0.9, 1.1), armature times U(1.0, 1.05).
The torso load is this design's own uncertainty instead of Playground's +-1 kg: U(-0.05, +0.20) kg, the span between
the light and the heavy costume of docs/design.md 10 (2,407 g to 2,634 g around 2,456 g).
"""
from __future__ import annotations

from dataclasses import dataclass

import mujoco
import numpy as np

from sim import joints as jt, mjcf

FRICTION = (0.4, 1.0)
MASS = (0.9, 1.1)
TORSO_LOAD_KG = (-0.05, 0.20)
FRICTION_LOSS = (0.9, 1.1)
ARMATURE = (1.0, 1.05)
FREE_DOFS = 6


@dataclass(frozen=True)
class Nominal:
    """The values of the unchanged model that every draw starts from, and where they sit."""
    body_mass: np.ndarray
    body_inertia: np.ndarray
    dof_frictionloss: np.ndarray
    dof_armature: np.ndarray
    contact_geoms: np.ndarray        # ground and soles
    torso: int


def nominal(model: mujoco.MjModel) -> Nominal:
    """Copies of the nominal values of a model."""
    geoms = [model.geom(name).id for name in (mjcf.FLOOR, "l_sole", "r_sole")]
    return Nominal(model.body_mass.copy(), model.body_inertia.copy(), model.dof_frictionloss.copy(),
                   model.dof_armature.copy(), np.array(geoms), model.body(jt.TORSO).id)


def apply(model: mujoco.MjModel, base: Nominal, rng: np.random.Generator, scratch: mujoco.MjData) -> None:
    """Draw new values into a private copy of the model (changes `model` in place; never pass the shared one)."""
    scale = rng.uniform(*MASS, len(base.body_mass))
    model.body_mass[:] = base.body_mass * scale
    model.body_inertia[:] = base.body_inertia * scale[:, None]
    model.body_mass[base.torso] += rng.uniform(*TORSO_LOAD_KG)
    joints = slice(FREE_DOFS, None)
    model.dof_frictionloss[joints] = base.dof_frictionloss[joints] * rng.uniform(*FRICTION_LOSS, model.nv - FREE_DOFS)
    model.dof_armature[joints] = base.dof_armature[joints] * rng.uniform(*ARMATURE, model.nv - FREE_DOFS)
    model.geom_friction[base.contact_geoms, 0] = rng.uniform(*FRICTION)
    mujoco.mj_setConst(model, scratch)
