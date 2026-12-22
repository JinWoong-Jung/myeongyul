"""MJCF text of the robot: free-floating (or welded) pelvis, the 13-joint tree, inertials, sole boxes and actuators.

Where the numbers come from:
  * bodies (mass, centre, inertia): sim/links.py, from the cad/checks.py mass model.
  * joints (axes, anchors, ranges, actuator type) and the servo model: sim/joints.py (cad/params.py measurements,
    PhoneBot paper Tables II and IV and its actuator model).
  * sole: the foot plate of cad/params.py MEASURED_FOOT (60 x 110 mm, x 22.5..82.5, y -89.6..20.4 on the left
    foot) as a box from the ground (z 0) to the plate top (MEASURED_FOOT_PLATE_TOP, 8 mm).
  * ground: a plane with MuJoCo's default friction (sliding 1.0, torsional 0.005, rolling 0.0001; ASSUMED ordinary).

Every body frame sits on the anchor of the joint that moves it, with design-frame axes, so the zero joint
configuration is the straight standing CAD pose and the free joint's zero position stands both soles on the
ground. Only the soles and the ground collide in this stage. The servo's torque-speed curve and braking torque are
not in the MJCF (a position actuator has a fixed force range): sim/joints.py torque_limit_at_speed() gives the
curve for a controller-side clamp.

Found with this model (tests/test_sim_model.py): with the paper's kp 4.0 N m/rad and every target at the standing
pose the straight-legged robot does not stand; hip pitch, knee and ankle pitch in series are softer than gravity in
the whole-body backward lean and it falls backward after about 1 s. With kp 8.0 (a study value) it settles.
That finding holds for the plain MJCF actuator only: it has no backdrive ratio. With the paper's rho = 3.0
(kp_eff = 3 kp while backdriven, applied per step in sim/motions.py) the kp 4.0 servo holds the CAD stand
(tests/test_sim_review_fixes.py).
"""
from __future__ import annotations

import logging
import math
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

import mujoco
import numpy as np

from cad import params as p
from sim import joints as jt, links

LOG = logging.getLogger(__name__)

FLOOR = "floor"
ROOT_JOINT = "root"
TIMESTEP_S = 0.002
INTEGRATOR = "implicitfast"
GRAVITY = (0.0, 0.0, -9.81)
FLOOR_HALF_SIZE_M = (2.0, 2.0, 0.1)
GROUND_FRICTION = (1.0, 0.005, 0.0001)
SOLE_COLLIDES, GROUND_COLLIDES = 1, 1
VARIANT_PREFIX = "variant_"
VARIANT_INERTIA_KGM2 = 1e-9            # a point mass needs some inertia in MuJoCo
M_PER_MM = 1e-3
FOOT = p.MEASURED_FOOT
SOLE_HALF_M = ((FOOT.x[1] - FOOT.x[0]) / 2 * M_PER_MM, (FOOT.y[1] - FOOT.y[0]) / 2 * M_PER_MM,
               p.MEASURED_FOOT_PLATE_TOP / 2 * M_PER_MM)
LEFT_SOLE_CENTRE_M = (sum(FOOT.x) / 2 * M_PER_MM, sum(FOOT.y) / 2 * M_PER_MM, SOLE_HALF_M[2])
SIDE_SIGN = jt.SIDE_SIGN
NUMBER_FORMAT = "{:.10g}"

Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class MassVariant:
    """Extra mass (kg) at a point (m, design frame, standing pose) carried by a named body."""
    body: str
    mass_kg: float
    pos_m: Point3

    def __post_init__(self) -> None:
        if not (math.isfinite(self.mass_kg) and self.mass_kg > 0.0):
            raise ValueError(f"mass variant on {self.body}: mass must be positive, got {self.mass_kg}")
        if len(self.pos_m) != 3 or not all(math.isfinite(value) for value in self.pos_m):
            raise ValueError(f"mass variant on {self.body}: bad position {self.pos_m}")


def _no_variants() -> Mapping[str, MassVariant]:
    return MappingProxyType({})


@dataclass(frozen=True)
class ModelOptions:
    """What a caller can switch: configuration, fixed base (pelvis welded, for inverse statics), torque limits,
    extra masses by name, and the servo model (the paper values by default; another one for gain studies)."""
    config: str = "pi5"
    fixed_base: bool = False
    torque_limits: bool = True
    mass_variants: Mapping[str, MassVariant] = field(default_factory=_no_variants)
    timestep_s: float = TIMESTEP_S
    servo: jt.ServoModel = jt.SERVO


def _text(values: tuple[float, ...] | list[float] | np.ndarray) -> str:
    return " ".join(NUMBER_FORMAT.format(float(value)) for value in values)


def _origins() -> dict[str, np.ndarray]:
    """Body frame origin (m) of every body: the anchor of the joint that moves it; the pelvis at the design origin."""
    origins = {links.PELVIS: np.zeros(3)}
    origins.update({joint.child: np.array(joint.anchor_m) for joint in jt.JOINTS})
    return origins


def _inertial(parent: ET.Element, body: links.Body, origin: np.ndarray) -> None:
    inertia = body.inertia_kgm2
    full = (inertia[0][0], inertia[1][1], inertia[2][2], inertia[0][1], inertia[0][2], inertia[1][2])
    ET.SubElement(parent, "inertial", pos=_text(np.array(body.com_m) - origin), mass=_text([body.mass_kg]),
                  fullinertia=_text(full))


def _joint(parent: ET.Element, joint: jt.Joint, servo: jt.ServoModel) -> None:
    ET.SubElement(parent, "joint", name=joint.name, type="hinge", pos="0 0 0", axis=_text(joint.axis),
                  range=_text(joint.range_rad), damping=_text([servo.passive_damping]),
                  armature=_text([servo.armature]), frictionloss=_text([servo.friction_loss]))


def _sole(parent: ET.Element, side: str, origin: np.ndarray) -> None:
    centre = np.array(LEFT_SOLE_CENTRE_M) * np.array([SIDE_SIGN[side], 1.0, 1.0])
    ET.SubElement(parent, "geom", name=f"{side}_sole", type="box", size=_text(SOLE_HALF_M), pos=_text(centre - origin),
                  contype=str(SOLE_COLLIDES), conaffinity="0", friction=_text(GROUND_FRICTION))


def _variants(parent: ET.Element, name: str, origin: np.ndarray, variants: Mapping[str, MassVariant]) -> None:
    for key, variant in sorted(variants.items()):
        if variant.body != name:
            continue
        child = ET.SubElement(parent, "body", name=VARIANT_PREFIX + key, pos=_text(np.array(variant.pos_m) - origin))
        ET.SubElement(child, "inertial", pos="0 0 0", mass=_text([variant.mass_kg]),
                      diaginertia=_text([VARIANT_INERTIA_KGM2] * 3))


def _body(parent: ET.Element, name: str, options: ModelOptions, bodies: links.Bodies,
          origins: Mapping[str, np.ndarray], joint: jt.Joint | None) -> None:
    """One body with its joint, inertial, sole, variants and child bodies (recursively)."""
    parent_origin = origins[joint.parent] if joint else np.zeros(3)
    element = ET.SubElement(parent, "body", name=name, pos=_text(origins[name] - parent_origin))
    if joint:
        _joint(element, joint, options.servo)
    elif not options.fixed_base:
        ET.SubElement(element, "freejoint", name=ROOT_JOINT)
    _inertial(element, bodies[name], origins[name])
    if name.endswith("_foot"):
        _sole(element, name.split("_")[0], origins[name])
    _variants(element, name, origins[name], options.mass_variants)
    for child in (item for item in jt.JOINTS if item.parent == name):
        _body(element, child.child, options, bodies, origins, child)


def _actuators(root: ET.Element, options: ModelOptions, servo: jt.ServoModel) -> None:
    actuators = ET.SubElement(root, "actuator")
    for joint in jt.JOINTS:
        ET.SubElement(actuators, "position", name=joint.name, joint=joint.name, kp=_text([servo.kp]),
                      kv=_text([servo.powered_damping]), ctrlrange=_text(joint.range_rad),
                      forcerange=_text([-servo.torque_limit, servo.torque_limit]),
                      forcelimited="true" if options.torque_limits else "false")


def _check_variants(options: ModelOptions) -> None:
    known = set(links.body_names())
    wrong = {key: variant.body for key, variant in options.mass_variants.items() if variant.body not in known}
    if wrong:
        raise ValueError(f"mass variants on unknown bodies: {wrong}; bodies are {sorted(known)}")


def build_mjcf(options: ModelOptions = ModelOptions()) -> str:
    """The MJCF document of the robot for the given options."""
    _check_variants(options)
    bodies = links.robot_bodies(options.config)
    root = ET.Element("mujoco", model=f"yuljeon_v0_{options.config}")
    ET.SubElement(root, "compiler", angle="radian", autolimits="true", inertiafromgeom="false")
    ET.SubElement(root, "option", timestep=_text([options.timestep_s]), integrator=INTEGRATOR, gravity=_text(GRAVITY))
    world = ET.SubElement(root, "worldbody")
    ET.SubElement(world, "geom", name=FLOOR, type="plane", size=_text(FLOOR_HALF_SIZE_M), contype="0",
                  conaffinity=str(GROUND_COLLIDES), friction=_text(GROUND_FRICTION))
    _body(world, links.PELVIS, options, bodies, _origins(), None)
    _actuators(root, options, options.servo)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode")


def build_model(options: ModelOptions = ModelOptions()) -> mujoco.MjModel:
    """Compile the MJCF of the given options."""
    text = build_mjcf(options)
    try:
        model = mujoco.MjModel.from_xml_string(text)
    except ValueError as error:
        LOG.error("MJCF did not compile: %s", error)
        raise
    LOG.info("model %s: nq %d, nu %d, mass %.4f kg", options.config, model.nq, model.nu,
             mujoco.mj_getTotalmass(model))
    return model
