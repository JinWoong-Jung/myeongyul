"""What the policy and the critic see: readings taken from the simulation state and sensors of many robots, and the
observation vectors built from them (PhoneBot paper, items 3 and 4 of docs/research/paper_phonebot_rl_facts.md).

Actor (52): gyro 3, gravity 3 (the world's down direction in the IMU frame), command 3, joint positions against the
home pose 13, joint speeds 13, last action 13, gait clock 4. Critic (120): the actor's vector, then linear velocity
with noise 3, gyro 3, accelerometer 3, gravity 3, linear velocity 3, world angular velocity 3, joint positions 13,
joint speeds 13, base height 1, motor torques 13, foot contacts 2, foot velocities 6, foot air times 2 (all without
noise except the first).

Noise: uniform in +-scale per element, with the scales of the MuJoCo Playground T1 environment (the paper gives no
sizes): gyro 0.2 rad/s, gravity 0.05, joint position 0.03 rad, joint speed 1.5 rad/s, linear velocity 0.1 m/s.
Backlash (paper, item 13): the actor's joint positions read q + b/2 tanh(tau / 0.1 N m), b drawn per episode.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sim.walk import gait, model as wm

NOISE = {"gyro": 0.2, "gravity": 0.05, "joint_pos": 0.03, "joint_vel": 1.5, "linvel": 0.1}
BACKLASH_TORQUE_NM = 0.1
ACTOR_SIZE, CRITIC_SIZE = 52, 120
TIME = 1                                       # the state starts with the time


@dataclass(frozen=True)
class Reading:
    """Quantities of every robot at one instant (arrays, robots first)."""
    joint_pos: np.ndarray          # (n, 13)
    joint_vel: np.ndarray
    base_height: np.ndarray        # (n,) world z of the pelvis frame
    gyro: np.ndarray               # (n, 3) IMU frame
    accelerometer: np.ndarray
    linvel: np.ndarray             # (n, 3) at the trunk site on the centre plane, IMU axes
    gravity: np.ndarray            # (n, 3) world down in the IMU frame
    yaw: np.ndarray                # (n,) heading of the IMU x axis
    global_angvel: np.ndarray
    foot_pos: np.ndarray           # (n, 2, 3) world
    foot_vel: np.ndarray
    foot_up: np.ndarray
    corner_z: np.ndarray           # (n, 2, 4)
    contact: np.ndarray            # (n, 2) bool: the sole touches the ground
    foot_force: np.ndarray         # (n, 2) N, vertical force of the ground on each sole
    sole_gap: np.ndarray           # (n,) m

    @property
    def feet_lateral(self) -> np.ndarray:
        """Sideways distance (m) of the two sole centres in the heading frame."""
        delta = self.foot_pos[:, 0, :2] - self.foot_pos[:, 1, :2]
        return np.abs(np.cos(self.yaw) * delta[:, 1] - np.sin(self.yaw) * delta[:, 0])


def _per_foot(layout: wm.Layout, sensordata: np.ndarray, name: str) -> np.ndarray:
    return np.stack([sensordata[:, layout.sensor[f"{side}_{name}"]] for side in wm.SIDES], axis=1)


def read(layout: wm.Layout, state: np.ndarray, sensordata: np.ndarray) -> Reading:
    """Readings from the full physics states (n, nstate) and sensor rows (n, nsensordata)."""
    qpos, qvel = state[:, TIME:TIME + layout.nq], state[:, TIME + layout.nq:TIME + layout.nq + layout.nv]
    w, x, y, z = (sensordata[:, layout.sensor["imu_quat"]][:, i] for i in range(4))
    down = -np.stack((2.0 * (x * z - w * y), 2.0 * (y * z + w * x), 1.0 - 2.0 * (x * x + y * y)), axis=1)
    yaw = np.arctan2(2.0 * (x * y + w * z), 1.0 - 2.0 * (y * y + z * z))
    corners = np.stack([np.stack([sensordata[:, layout.sensor[f"{side}_corner_{i}"]][:, 2]
                                  for i in range(wm.CORNERS)], axis=1) for side in wm.SIDES], axis=1)
    return Reading(
        joint_pos=qpos[:, layout.qpos], joint_vel=qvel[:, layout.dofs], base_height=qpos[:, 2],
        gyro=sensordata[:, layout.sensor["gyro"]], accelerometer=sensordata[:, layout.sensor["accelerometer"]],
        linvel=sensordata[:, layout.sensor["local_linvel"]], gravity=down, yaw=yaw,
        global_angvel=sensordata[:, layout.sensor["global_angvel"]], foot_pos=_per_foot(layout, sensordata, "pos"),
        foot_vel=_per_foot(layout, sensordata, "linvel"), foot_up=_per_foot(layout, sensordata, "up"),
        corner_z=corners, contact=_per_foot(layout, sensordata, "floor_contacts")[:, :, 0] > 0.0,
        foot_force=np.abs(_per_foot(layout, sensordata, "floor_force")[:, :, 2]),
        sole_gap=sensordata[:, layout.sensor[wm.SOLE_GAP]][:, 0])


@dataclass(frozen=True)
class Episode:
    """What the observations need besides the reading (arrays, robots first)."""
    command: np.ndarray            # (n, 3)
    last_action: np.ndarray        # (n, 13)
    phase: np.ndarray              # (n, 2)
    torque: np.ndarray             # (n, 13)
    contact: np.ndarray            # (n, 2) bool
    air_time: np.ndarray           # (n, 2)
    backlash: np.ndarray           # (n,) rad, width b of the episode (zero: none)


def _noise(rng: np.random.Generator | None, name: str, shape: tuple[int, ...]) -> np.ndarray | float:
    return 0.0 if rng is None else rng.uniform(-NOISE[name], NOISE[name], shape)


def actor_observation(reading: Reading, episode: Episode, home: np.ndarray,
                      rng: np.random.Generator | None) -> np.ndarray:
    """The actor's vector (n, 52); rng None gives it without noise."""
    slack = 0.5 * episode.backlash[:, None] * np.tanh(episode.torque / BACKLASH_TORQUE_NM)
    joints = reading.joint_pos + slack - home
    return np.concatenate((
        reading.gyro + _noise(rng, "gyro", reading.gyro.shape),
        reading.gravity + _noise(rng, "gravity", reading.gravity.shape),
        episode.command,
        joints + _noise(rng, "joint_pos", joints.shape),
        reading.joint_vel + _noise(rng, "joint_vel", joints.shape),
        episode.last_action,
        gait.clock(episode.phase)), axis=1)


def critic_observation(actor: np.ndarray, reading: Reading, episode: Episode, home: np.ndarray,
                       rng: np.random.Generator | None) -> np.ndarray:
    """The critic's vector (n, 120): the actor's vector and the privileged quantities."""
    return np.concatenate((
        actor,
        reading.linvel + _noise(rng, "linvel", reading.linvel.shape),
        reading.gyro, reading.accelerometer, reading.gravity, reading.linvel, reading.global_angvel,
        reading.joint_pos - home, reading.joint_vel, reading.base_height[:, None], episode.torque,
        episode.contact.astype(float), reading.foot_vel.reshape(len(actor), -1), episode.air_time), axis=1)
