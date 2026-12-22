"""The model the walking policy is trained on: the torque-study robot (sim/mjcf.py) with torque motors, an IMU site
and foot sensors.

What changes against sim/mjcf.py, and nothing else (tests/test_walk_model.py compares masses, inertias and joints):
  * actuators: one torque motor per joint (gear 1, no limit). The servo model of the PhoneBot paper (position gain,
    backdrive ratio, speed-dependent clamp) is computed outside MuJoCo for all robots at once (sim/walk/servo.py) and
    the motor gets the resulting torque. sim/motions.py does the same per robot through a position actuator.
  * IMU site on the torso at the BNO085 of this design (docs/design.md 6: X -48.6, Y 0, Z 359 mm), with the body
    axes of cad/params.py DESIGN_TO_BODY (x forward, y left, z up). PhoneBot's IMU is the phone on the torso; here it
    is the board inside the torso tub.
  * a second torso site, TRUNK_SITE, at the same height on the centre plane (X 0). The linear velocity the reward
    tracks is taken there: at the IMU, 48.6 mm to the right, a turn adds 0.049 m/s per rad/s to the forward speed with
    opposite signs for left and right turns, which the left-right mirror of the training cannot represent.
  * foot sites: the sole centre and the four sole corners on the bottom face of each sole box.
  * the two sole boxes collide with each other (in sim/mjcf.py only sole and ground collide), so one foot cannot
    pass through the other. Nothing else of the legs collides: evaluation reports how close the feet came.
  * MuJoCo's automatic reset of a diverged simulation is off: a broken state stays visible (not finite) and the
    environment ends that episode itself.
  * sensors: gyro and accelerometer at the IMU, the velocimeter at the trunk site, the IMU's orientation and world
    velocities, the pelvis position, per foot the centre position, velocity, up axis, corner positions and the
    number of contacts between that sole and the ground (a contact with the other sole does not count) with the
    net force of those contacts, and the gap between the two sole boxes (up to SOLE_GAP_CUTOFF_M).

Home pose: both feet flat with the knees bent HOME_KNEE_DEG and the centre of mass over the mid-foot
(sim/poses.py double_support). ASSUMED: the paper gives its home pose only as a standing height of its own robot;
30 deg keeps every joint far from its range and costs 0.17 N m at each knee (out/report/sim_torque_pi5.json).
"""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache

import mujoco
import numpy as np

from cad import params as p
from sim import joints as jt, mjcf, poses

HOME_KNEE_DEG = 30.0
IMU_SITE = "imu"
TRUNK_SITE = "trunk"
IMU_X_MM = -48.6                              # docs/design.md 6; tests compare it with the CAD part
IMU_POS_MM = (IMU_X_MM, p.IMU_CENTER[0], p.IMU_CENTER[1])
PELVIS = jt.PELVIS
SIDES = poses.SIDES
CORNERS = 4
SOLE_GAP = "sole_gap"
SOLE_GAP_CUTOFF_M = 0.1
M_PER_MM = 1e-3
SITE_SIZE_M = 0.004
FREE_QPOS, FREE_QVEL = 7, 6

# Sensors in the order they are written; (name, MJCF tag, width). Per-foot names take the side as prefix.
IMU_SENSORS = (("gyro", "gyro", 3), ("accelerometer", "accelerometer", 3), ("imu_quat", "framequat", 4),
               ("global_linvel", "framelinvel", 3), ("global_angvel", "frameangvel", 3))
LOCAL_LINVEL = "local_linvel"
FOOT_SENSORS = (("pos", "framepos", 3), ("linvel", "framelinvel", 3), ("up", "framezaxis", 3))


def foot_site(side: str) -> str:
    return f"{side}_sole_centre"


def corner_site(side: str, corner: int) -> str:
    return f"{side}_sole_corner_{corner}"


def floor_contact(side: str) -> str:
    return f"{side}_floor_contacts"


def floor_force(side: str) -> str:
    return f"{side}_floor_force"


def _body_quat() -> str:
    """Quaternion of a site whose axes are the body axes (x forward, y left, z up) inside a design-frame body."""
    rotation = np.array(p.DESIGN_TO_BODY, dtype=float).T            # columns: the body axes in design coordinates
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, rotation.flatten())
    return mjcf._text(quat)


def _corner_points(side: str) -> list[np.ndarray]:
    """Bottom corners of one sole (m, design frame, standing pose): toe-inner, toe-outer, heel-inner, heel-outer."""
    sign = jt.SIDE_SIGN[side]
    return [np.array([sign * x * M_PER_MM, y * M_PER_MM, 0.0]) for y in mjcf.FOOT.y for x in mjcf.FOOT.x]


def _add_sites(bodies: dict[str, ET.Element], origins: dict[str, np.ndarray]) -> None:
    quat = _body_quat()
    size = mjcf._text([SITE_SIZE_M])
    torso = bodies[jt.TORSO]
    ET.SubElement(torso, "site", name=IMU_SITE, pos=mjcf._text(np.array(IMU_POS_MM) * M_PER_MM - origins[jt.TORSO]),
                  quat=quat, size=size)
    trunk = np.array(IMU_POS_MM) * np.array([0.0, 1.0, 1.0]) * M_PER_MM
    ET.SubElement(torso, "site", name=TRUNK_SITE, pos=mjcf._text(trunk - origins[jt.TORSO]), quat=quat, size=size)
    for side in SIDES:
        foot, origin = bodies[f"{side}_foot"], origins[f"{side}_foot"]
        centre = np.array(mjcf.LEFT_SOLE_CENTRE_M) * np.array([jt.SIDE_SIGN[side], 1.0, 0.0])
        ET.SubElement(foot, "site", name=foot_site(side), pos=mjcf._text(centre - origin), quat=quat, size=size)
        for number, corner in enumerate(_corner_points(side)):
            ET.SubElement(foot, "site", name=corner_site(side, number), pos=mjcf._text(corner - origin), size=size)


def _add_sensors(root: ET.Element) -> None:
    sensors = ET.SubElement(root, "sensor")
    for name, tag, _ in IMU_SENSORS:
        if tag.startswith("frame"):
            ET.SubElement(sensors, tag, name=name, objtype="site", objname=IMU_SITE)
        else:
            ET.SubElement(sensors, tag, name=name, site=IMU_SITE)
    ET.SubElement(sensors, "velocimeter", name=LOCAL_LINVEL, site=TRUNK_SITE)
    ET.SubElement(sensors, "framepos", name="pelvis_pos", objtype="body", objname=PELVIS)
    for side in SIDES:
        for name, tag, _ in FOOT_SENSORS:
            ET.SubElement(sensors, tag, name=f"{side}_{name}", objtype="site", objname=foot_site(side))
        for corner in range(CORNERS):
            ET.SubElement(sensors, "framepos", name=f"{side}_corner_{corner}", objtype="site",
                          objname=corner_site(side, corner))
        ET.SubElement(sensors, "contact", name=floor_contact(side), geom1=mjcf.FLOOR, geom2=f"{side}_sole",
                      data="found")
        ET.SubElement(sensors, "contact", name=floor_force(side), geom1=mjcf.FLOOR, geom2=f"{side}_sole",
                      data="force", reduce="netforce")
    ET.SubElement(sensors, "distance", name=SOLE_GAP, geom1="l_sole", geom2="r_sole",
                  cutoff=mjcf._text([SOLE_GAP_CUTOFF_M]))


def build_mjcf(config: str = "pi5") -> str:
    """The MJCF of the walking model (module text)."""
    root = ET.fromstring(mjcf.build_mjcf(mjcf.ModelOptions(config)))
    ET.SubElement(root.find("option"), "flag", autoreset="disable")
    actuators = root.find("actuator")
    for position in list(actuators):
        actuators.remove(position)
        ET.SubElement(actuators, "motor", name=position.get("name"), joint=position.get("joint"), gear="1")
    bodies = {body.get("name"): body for body in root.iter("body")}
    for side in SIDES:
        bodies[f"{side}_foot"].find(f"geom[@name='{side}_sole']").set("conaffinity", str(mjcf.SOLE_COLLIDES))
    _add_sites(bodies, mjcf._origins())
    _add_sensors(root)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode")


@dataclass(frozen=True)
class Layout:
    """Where things sit in the state and sensor vectors of the walking model."""
    joint_names: tuple[str, ...]
    qpos: np.ndarray                 # qpos index of every actuated joint, in actuator order
    dofs: np.ndarray                 # qvel index of every actuated joint
    joint_low: np.ndarray
    joint_high: np.ndarray
    sensor: dict[str, slice]         # sensor name -> slice of sensordata
    nstate: int                      # size of the full physics state (time, qpos, qvel)
    nq: int
    nv: int


def layout(model: mujoco.MjModel) -> Layout:
    """Index tables of a compiled walking model."""
    joints = model.actuator_trnid[:, 0]
    sensor = {model.sensor(i).name: slice(int(model.sensor_adr[i]), int(model.sensor_adr[i] + model.sensor_dim[i]))
              for i in range(model.nsensor)}
    return Layout(tuple(model.actuator(i).name for i in range(model.nu)), model.jnt_qposadr[joints].copy(),
                  model.jnt_dofadr[joints].copy(), model.jnt_range[joints, 0].copy(), model.jnt_range[joints, 1].copy(),
                  sensor, mujoco.mj_stateSize(model, mujoco.mjtState.mjSTATE_FULLPHYSICS), model.nq, model.nv)


@lru_cache(maxsize=None)
def build_model(config: str = "pi5") -> mujoco.MjModel:
    """Compile the walking model (cached: callers that change it take a copy)."""
    return mujoco.MjModel.from_xml_string(build_mjcf(config))


@lru_cache(maxsize=None)
def home_pose(config: str = "pi5") -> poses.Pose:
    """The home pose (module text) solved on the walking model."""
    return poses.double_support(build_model(config), math.radians(HOME_KNEE_DEG), name="home")
