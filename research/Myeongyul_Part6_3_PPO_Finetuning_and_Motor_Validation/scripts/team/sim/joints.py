"""The 13 actuated joints of the robot and the servo model of the PhoneBot paper.

Where the numbers come from:
  * axes and anchors: cad/params.py MEASURED_* (measured in the PhoneBot STEP, straight-leg pose): hip yaw about Z at
    x +-52.5, y -6; hip roll about Y at z 228; hip pitch, knee and ankle pitch about X at y -22.8 and z 204, 126.5,
    56; ankle roll about Y at z 32; torso yaw about Z at x 0, y 0 (anchor on the bearing top, z 300.9). Where a
    measured axis leaves a coordinate free, the anchor takes the crossing with the neighbouring axis
    (hip yaw and hip roll meet at (52.5, -6, 228)) or the leg's centre plane x 52.5.
  * ankle-roll axis x: ASSUMED 52.5 (not in params.py), the same layout as the hip roll one leg-length lower: the
    ankle-roll servo case and the foot plate are both centred on x 52.5.
  * ranges: PhoneBot paper Table II (docs/research/paper_phonebot_hw_facts.md), mechanical limits: +-90 deg for
    every joint, hip pitch J3 -90..123 / J9 -123..90. The 123 deg side is hip flexion (knee forward), as
    cad/hip_guard.py reads it; in the sign convention here flexion is negative on both legs, so both hip pitch
    ranges are -123..90 deg. Which way the paper counts the other joints is not stated: the symmetric +-90 deg
    ranges do not depend on it.
  * actuator per joint: cad/actuators.py (XC430-W240-T at hip roll and ankle pitch, XL430-W250-T
    elsewhere).
  * servo model: PhoneBot paper (docs/research/paper_phonebot_rl_facts.md): position control kp 4.0 N m/rad, kd 0,
    extra damping 0.162 N m s/rad when powered, passive damping 0.0013 N m s/rad, armature 0.0083 kg m^2, friction
    loss 0.069 N m, torque limit 0.93 N m up to 2.0 rad/s falling linearly to 0.08 N m at the no-load speed
    5.97 rad/s, braking torque 1.4 N m. Until the XC430 curve is measured every joint uses the 0.93 N m limit.

Sign convention: a joint angle is a right-handed rotation about the joint axis given in the design frame
(+Z up, X lateral with the left leg at +X, -Y the robot's front), zero in the straight standing CAD pose.
Left-leg axes: hip yaw +Z, hip roll +Y, hip pitch / knee / ankle pitch +X, ankle roll +Y. The right leg uses the
mirrored axes (yaw -Z, roll -Y, pitch +X), so equal angles give mirror-image poses. A small positive angle:
  torso_yaw    the torso front turns toward +X (to the robot's left)
  hip_yaw      the toe turns outward (toe-out)
  hip_roll     the foot swings toward the midline (adduction)
  hip_pitch    the leg swings backward (extension; flexion is negative)
  knee         the shank folds backward (flexion)
  ankle_pitch  the toe goes down (plantar flexion)
  ankle_roll   the outer edge of the foot goes down
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from types import MappingProxyType

from cad import actuators as act, params as p

Point3 = tuple[float, float, float]
M_PER_MM = 1e-3
PAPER_RANGE_DEG = 90.0
PAPER_HIP_FLEXION_DEG = 123.0
RANGE_SOURCE = "PhoneBot paper Table II (mechanical limits)"
HIP_PITCH_SOURCE = RANGE_SOURCE + "; the 123 deg side taken as flexion, as cad/hip_guard.py does (assumed)"
ANKLE_ROLL_X_ASSUMED = p.MEASURED_HIP_HALF_SPACING
TORSO_PROBE_MM = (0.0, -100.0, 380.0)          # a point on the torso front


@dataclass(frozen=True)
class ServoModel:
    """Servo model of the PhoneBot paper (SI units)."""
    kp: float = 4.0                         # N m/rad
    powered_damping: float = 0.162          # N m s/rad, actuator velocity feedback when powered
    passive_damping: float = 0.0013         # N m s/rad, joint damping
    armature: float = 0.0083                # kg m^2
    friction_loss: float = 0.069            # N m
    torque_limit: float = act.XL430_SIM_ACCEL_TORQUE   # N m, every joint until the XC430 curve is measured
    knee_speed: float = 2.0                 # rad/s, full torque up to here
    no_load_speed: float = 5.97             # rad/s
    no_load_torque: float = 0.08            # N m at the no-load speed
    braking_torque: float = 1.4             # N m (not in the MJCF: needs a controller-side model)
    backdrive_ratio: float = 3.0            # passive-active ratio rho: kp_eff = rho kp while backdriven (not in MJCF)


SERVO = ServoModel()


def torque_limit_at_speed(speed_rad_s: float, servo: ServoModel = SERVO) -> float:
    """Torque limit (N m) at a joint speed: flat to the knee speed, then linear to the no-load torque at the
    no-load speed; held there beyond it (ASSUMED: the paper gives no value past the no-load speed)."""
    speed = abs(speed_rad_s)
    if speed <= servo.knee_speed:
        return servo.torque_limit
    if speed >= servo.no_load_speed:
        return servo.no_load_torque
    share = (speed - servo.knee_speed) / (servo.no_load_speed - servo.knee_speed)
    return servo.torque_limit + share * (servo.no_load_torque - servo.torque_limit)


@dataclass(frozen=True)
class Joint:
    """One hinge: bodies it joins, axis (unit, design frame), anchor (m, standing pose), range (rad), actuator, and a
    probe point on the child (m) with the direction it moves for a small positive angle."""
    name: str
    parent: str
    child: str
    axis: Point3
    anchor_m: Point3
    range_rad: tuple[float, float]
    range_source: str
    actuator: str
    effect: str
    probe_m: Point3
    probe_motion: Point3


@dataclass(frozen=True)
class _LegJoint:
    """Left-leg template of a joint (mm)."""
    name: str
    child: str
    axis: Point3
    anchor: Point3
    probe: Point3
    motion: Point3
    effect: str
    low_deg: float = -PAPER_RANGE_DEG
    high_deg: float = PAPER_RANGE_DEG
    source: str = RANGE_SOURCE


X_LEG = p.MEASURED_HIP_HALF_SPACING
PITCH_Y = p.MEASURED_LEG_PITCH_AXIS_Y
HIP_CENTRE = (X_LEG, p.MEASURED_HIP_YAW_AXIS_Y, p.MEASURED_HIP_ROLL_Z)      # hip yaw and hip roll axes cross here
TOE_Y, OUTER_X = p.MEASURED_FOOT.y[0], p.MEASURED_FOOT.x[1]
LEFT_LEG = (
    _LegJoint("hip_yaw", "hip_yaw", (0.0, 0.0, 1.0), HIP_CENTRE, (X_LEG, TOE_Y, 0.0), (1.0, 0.0, 0.0), "toe-out"),
    _LegJoint("hip_roll", "hip_roll", (0.0, 1.0, 0.0), HIP_CENTRE, (X_LEG, HIP_CENTRE[1], 0.0), (-1.0, 0.0, 0.0),
              "foot toward the midline (adduction)"),
    _LegJoint("hip_pitch", "thigh", (1.0, 0.0, 0.0), (X_LEG, PITCH_Y, p.MEASURED_HIP_PITCH_Z), (X_LEG, PITCH_Y, 0.0),
              (0.0, 1.0, 0.0), "leg swings backward (extension)", -PAPER_HIP_FLEXION_DEG, PAPER_RANGE_DEG,
              HIP_PITCH_SOURCE),
    _LegJoint("knee", "shank", (1.0, 0.0, 0.0), (X_LEG, PITCH_Y, p.MEASURED_KNEE_Z),
              (X_LEG, PITCH_Y, p.MEASURED_ANKLE_PITCH_Z), (0.0, 1.0, 0.0), "shank folds backward (flexion)"),
    _LegJoint("ankle_pitch", "ankle", (1.0, 0.0, 0.0), (X_LEG, PITCH_Y, p.MEASURED_ANKLE_PITCH_Z),
              (X_LEG, TOE_Y, p.MEASURED_ANKLE_PITCH_Z), (0.0, 0.0, -1.0), "toe goes down (plantar flexion)"),
    _LegJoint("ankle_roll", "foot", (0.0, 1.0, 0.0), (ANKLE_ROLL_X_ASSUMED, PITCH_Y, p.MEASURED_ANKLE_ROLL_Z),
              (OUTER_X, PITCH_Y, p.MEASURED_ANKLE_ROLL_Z), (0.0, 0.0, -1.0), "outer edge of the foot goes down"),
)
SIDE_SIGN = MappingProxyType({"l": 1.0, "r": -1.0})


def _mirror_point(point: Point3, sign: float) -> Point3:
    return sign * point[0], point[1], point[2]


def _mirror_axis(axis: Point3, sign: float) -> Point3:
    """Axial vector under x -> -x: the x part keeps its sign, the others flip (for sign -1)."""
    return axis[0], sign * axis[1] + 0.0, sign * axis[2] + 0.0          # + 0.0: no negative zeros


def _m(point: Point3) -> Point3:
    return point[0] * M_PER_MM, point[1] * M_PER_MM, point[2] * M_PER_MM


def _leg_joint(side: str, item: _LegJoint, parent: str) -> Joint:
    sign = SIDE_SIGN[side]
    name = f"{side}_{item.name}"
    actuator = act.XC430 if name in act.XC430_JOINTS else act.XL430
    return Joint(name, parent, f"{side}_{item.child}", _mirror_axis(item.axis, sign),
                 _m(_mirror_point(item.anchor, sign)), (math.radians(item.low_deg), math.radians(item.high_deg)),
                 item.source, actuator, item.effect, _m(_mirror_point(item.probe, sign)),
                 _mirror_point(item.motion, sign))


def _leg(side: str, pelvis: str) -> tuple[Joint, ...]:
    parents = (pelvis, *(f"{side}_{item.child}" for item in LEFT_LEG[:-1]))
    return tuple(_leg_joint(side, item, parent) for item, parent in zip(LEFT_LEG, parents))


PELVIS, TORSO = "pelvis", "torso"
TORSO_YAW = Joint("torso_yaw", PELVIS, TORSO, (0.0, 0.0, 1.0), _m((0.0, 0.0, p.MEASURED_YAW_BEARING_TOP_Z)),
                  (-math.radians(PAPER_RANGE_DEG), math.radians(PAPER_RANGE_DEG)), RANGE_SOURCE, act.XL430,
                  "torso front turns toward +X (the robot's left)", _m(TORSO_PROBE_MM), (1.0, 0.0, 0.0))
JOINTS: tuple[Joint, ...] = (TORSO_YAW, *_leg("l", PELVIS), *_leg("r", PELVIS))


def measured_axis_points() -> dict[str, Point3]:
    """A point on each measured axis, straight from cad/params.py (m), to check the anchors against."""
    left = {"hip_yaw": (X_LEG, p.MEASURED_HIP_YAW_AXIS_Y, 0.0), "hip_roll": (X_LEG, 0.0, p.MEASURED_HIP_ROLL_Z),
            "hip_pitch": (0.0, PITCH_Y, p.MEASURED_HIP_PITCH_Z), "knee": (0.0, PITCH_Y, p.MEASURED_KNEE_Z),
            "ankle_pitch": (0.0, PITCH_Y, p.MEASURED_ANKLE_PITCH_Z),
            "ankle_roll": (ANKLE_ROLL_X_ASSUMED, 0.0, p.MEASURED_ANKLE_ROLL_Z)}
    points = {"torso_yaw": (0.0, 0.0, 0.0)}
    for side, sign in SIDE_SIGN.items():
        points.update({f"{side}_{name}": _m(_mirror_point(point, sign)) for name, point in left.items()})
    return points
