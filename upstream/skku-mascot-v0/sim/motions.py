"""Scripted motions in the dynamic simulation: free base, soles on the ground, position servos with the PhoneBot
actuator model including its speed-dependent torque limit.

Actuator (PhoneBot paper, docs/research/paper_phonebot_rl_facts.md): tau = kp_eff (target - q) - kd_min v, with
kp_eff = rho kp while the motor is backdriven, written in the paper as qacc (target - q) < 0, and kp otherwise
(rho = 3.0, the passive-active ratio for the gearbox). Before every step the gain of each actuator is set from the
previous step's joint acceleration (the acceleration test exactly as the facts file writes it).

Torque clamp (paper eq. 5 and Table IV): before every step each actuator's force range is set from its joint speed v
and the torque it is about to command. In the accelerating direction (torque along v) the limit is 0.93 N m up to
2.0 rad/s, falling linearly to 0.08 N m at the no-load speed 5.97 rad/s; past the no-load speed an accelerating
command is turned into full braking (a braking command keeps its own value). In the braking direction (torque against
v) the limit is 1.4 N m. Below SPEED_DEADBAND_RAD_S both directions get 0.93 N m: a servo cannot tell the direction
of a creeping joint, so quasi-static holding is not credited the 1.4 N m braking torque (ASSUMED: one velocity unit of
the XL430, 0.229 rev/min, as the deadband; not in the paper). Gains and force ranges are changed on a private copy of
the model, never on the caller's model.

Motions (open-loop joint targets from sim/poses.py, no balance feedback):
  hold    every target at the CAD stand
  squat   both feet, CoM over the mid-foot, knee bend 0 -> SQUAT_KNEE_DEG -> 0 as (1 - cos) / 2 over one period
  step    step in place: shift the CoM over one foot, lift the other sole STEP_LIFT_M, put it down, back to the
          middle, the same on the other side; cosine blends between these keyframes, each segment one tempo step
A run counts as fallen when the pelvis drops FALL_DROP_M below its start height or tilts more than FALL_TILT_DEG;
the run stops there and its statistics cover the time up to the fall.
"""
from __future__ import annotations

import copy
import logging
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType

import mujoco
import numpy as np

from sim import joints as jt, poses

LOG = logging.getLogger(__name__)

STEP_LIFT_M = 0.015
STEP_CROUCH_DEG = 20.0
SQUAT_KNEE_DEG = 60.0
SQUAT_PERIODS_S: Mapping[str, float] = MappingProxyType({"slow": 4.0, "medium": 2.0, "fast": 1.0})
STEP_SEGMENTS_S: Mapping[str, float] = MappingProxyType({"slow": 1.0, "fast": 0.5})
CYCLES = 2
HOLD_BEFORE_S = 0.5
HOLD_AFTER_S = 1.0
TRACK_SAMPLE_S = 0.02
IK_KNEE_STEP_DEG = 5.0
FALL_DROP_M = 0.08
FALL_TILT_DEG = 30.0
AT_LIMIT_NM = 1e-6
SIDES = poses.SIDES
RPM_TO_RAD_S = 2.0 * math.pi / 60.0
XL430_VELOCITY_UNIT_RPM = 0.229
SPEED_DEADBAND_RAD_S = XL430_VELOCITY_UNIT_RPM * RPM_TO_RAD_S
ZZ = 8                                   # index of R_zz in MuJoCo's flat 3 x 3 rotation matrix
HOLD, HOLD_AFTER = "hold", "hold after"


def torque_bounds(speed_rad_s: float, servo: jt.ServoModel = jt.SERVO,
                  command_nm: float = 0.0) -> tuple[float, float]:
    """(lowest, highest) actuator torque (N m) allowed at a joint speed for a commanded torque (module text)."""
    if abs(speed_rad_s) < SPEED_DEADBAND_RAD_S:
        return -servo.torque_limit, servo.torque_limit
    speed = abs(speed_rad_s)
    direction = 1.0 if speed_rad_s > 0.0 else -1.0
    if speed > servo.no_load_speed and command_nm * direction > 0.0:
        return (-servo.braking_torque, -servo.braking_torque) if direction > 0.0 else \
            (servo.braking_torque, servo.braking_torque)
    accelerating = jt.torque_limit_at_speed(speed, servo)
    if direction > 0.0:
        return -servo.braking_torque, accelerating
    return -accelerating, servo.braking_torque


def effective_kp(qacc: np.ndarray, error: np.ndarray, servo: jt.ServoModel = jt.SERVO) -> np.ndarray:
    """Position gain per joint: rho kp where the motor is backdriven (qacc (target - q) < 0), kp elsewhere."""
    backdriven = np.asarray(qacc) * np.asarray(error) < 0.0
    return np.where(backdriven, servo.backdrive_ratio * servo.kp, servo.kp)


@dataclass(frozen=True)
class Track:
    """Joint targets at keyframe times; cosine blends between keyframes (smooth) or straight lines."""
    times: tuple[float, ...]
    targets: tuple[tuple[float, ...], ...]
    smooth: bool = True

    def __post_init__(self) -> None:
        if len(self.times) != len(self.targets) or not self.times:
            raise ValueError("a track needs one target row per time")
        if any(later <= earlier for earlier, later in zip(self.times, self.times[1:])):
            raise ValueError("track times must increase")

    def at(self, time_s: float) -> np.ndarray:
        """Targets at a time (held at the first and last rows outside the track)."""
        if time_s <= self.times[0]:
            return np.array(self.targets[0])
        if time_s >= self.times[-1]:
            return np.array(self.targets[-1])
        index = int(np.searchsorted(self.times, time_s, side="right")) - 1
        share = (time_s - self.times[index]) / (self.times[index + 1] - self.times[index])
        if self.smooth:
            share = (1.0 - math.cos(math.pi * share)) / 2.0
        start, end = np.array(self.targets[index]), np.array(self.targets[index + 1])
        return start + share * (end - start)


@dataclass(frozen=True)
class MotionSpec:
    """A scripted motion: actuator order, target track, keyframe poses (the first one is the start state) and the
    time the motion itself starts and the run ends; phases: (start time s, name) of each part of the motion."""
    name: str
    actuator_names: tuple[str, ...]
    track: Track
    keyframes: tuple[poses.Pose, ...]
    start_s: float
    duration_s: float
    phases: tuple[tuple[float, str], ...] = ((0.0, HOLD),)


def phase_at(spec: MotionSpec, time_s: float) -> str:
    """Name of the part of the motion going on at a time."""
    current = spec.phases[0][1]
    for start, name in spec.phases:
        if start <= time_s:
            current = name
    return current


def _names(model: mujoco.MjModel) -> tuple[str, ...]:
    return tuple(model.actuator(index).name for index in range(model.nu))


def _row(pose: poses.Pose, names: Sequence[str]) -> tuple[float, ...]:
    return tuple(float(pose.angles.get(name, 0.0)) for name in names)


def hold_spec(model: mujoco.MjModel, duration_s: float) -> MotionSpec:
    """Every target held at the CAD stand."""
    stand = poses.cad_stand(model)
    names = _names(model)
    track = Track((0.0,), (_row(stand, names),))
    return MotionSpec(f"hold {duration_s:g} s", names, track, (stand,), 0.0, duration_s)


def _squat_knee(time_s: float, start_s: float, period_s: float, cycles: int, knee_rad: float) -> float:
    phase = time_s - start_s
    if phase <= 0.0 or phase >= cycles * period_s:
        return 0.0
    return knee_rad * (1.0 - math.cos(2.0 * math.pi * phase / period_s)) / 2.0


def squat_spec(model: mujoco.MjModel, period_s: float, knee_deg: float = SQUAT_KNEE_DEG, cycles: int = CYCLES,
               name: str = "squat") -> MotionSpec:
    """Squat down to knee_deg and up again, cycles times, the targets interpolated in a table of solved crouches."""
    names = _names(model)
    grid = sorted({*np.arange(0.0, knee_deg, IK_KNEE_STEP_DEG).tolist(), knee_deg})
    table = [poses.double_support(model, math.radians(knee), name=f"crouch {knee:g}") for knee in grid]
    rows = np.array([_row(pose, names) for pose in table])
    knees = np.radians(grid)
    duration = HOLD_BEFORE_S + cycles * period_s + HOLD_AFTER_S
    times = np.arange(0.0, duration + TRACK_SAMPLE_S / 2.0, TRACK_SAMPLE_S)
    targets = []
    for time_s in times:
        knee = _squat_knee(float(time_s), HOLD_BEFORE_S, period_s, cycles, math.radians(knee_deg))
        targets.append(tuple(float(np.interp(knee, knees, rows[:, column])) for column in range(len(names))))
    track = Track(tuple(float(t) for t in times), tuple(targets), smooth=False)
    phases = [(0.0, HOLD)]
    for cycle in range(cycles):
        start = HOLD_BEFORE_S + cycle * period_s
        phases += [(start, f"cycle {cycle + 1}: down"), (start + period_s / 2.0, f"cycle {cycle + 1}: up")]
    phases.append((HOLD_BEFORE_S + cycles * period_s, HOLD_AFTER))
    return MotionSpec(f"{name} knee {knee_deg:g} deg period {period_s:g} s", names, track, (table[0], table[-1]),
                      HOLD_BEFORE_S, duration, tuple(phases))


def _step_keyframes(model: mujoco.MjModel, crouch_rad: float) -> list[poses.Pose]:
    middle = poses.double_support(model, crouch_rad, name="middle")
    frames = [middle]
    for side in SIDES:
        shifted = poses.single_support(model, side, crouch_rad, lift_m=0.0, name=f"over {side}")
        lifted = poses.single_support(model, side, crouch_rad, lift_m=STEP_LIFT_M, name=f"over {side}, lift")
        frames += [shifted, lifted, shifted, middle]
    return frames


def step_spec(model: mujoco.MjModel, segment_s: float, cycles: int = CYCLES,
              crouch_deg: float = STEP_CROUCH_DEG) -> MotionSpec:
    """Step in place (see the module text): each keyframe-to-keyframe segment lasts segment_s."""
    names = _names(model)
    cycle = _step_keyframes(model, math.radians(crouch_deg))
    frames = [cycle[0], *(cycle[1:] * cycles)]
    times = [0.0, *(HOLD_BEFORE_S + segment_s * index for index in range(len(frames)))]
    rows = [_row(frames[0], names), *(_row(frame, names) for frame in frames)]
    duration = times[-1] + HOLD_AFTER_S
    track = Track(tuple(times), tuple(rows))
    words = [word for side in SIDES for word in (f"shift over {side}", f"lift {poses.other_side(side)}",
                                                  f"lower {poses.other_side(side)}", "back to middle")]
    phases = [(0.0, HOLD), *((HOLD_BEFORE_S + segment_s * index, f"cycle {index // len(words) + 1}: "
                                                                 f"{words[index % len(words)]}")
                             for index in range(len(frames) - 1)), (times[-1], HOLD_AFTER)]
    return MotionSpec(f"step in place crouch {crouch_deg:g} deg segment {segment_s:g} s", names, track,
                      tuple(cycle), HOLD_BEFORE_S, duration, tuple(phases))


@dataclass(frozen=True)
class JointStats:
    """Per joint over a run: peak and RMS actuator torque (N m), peak speed (rad/s), share of steps at the clamp,
    largest |target - position| (rad), share of steps with the backdrive gain rho kp."""
    peak_torque_nm: float
    rms_torque_nm: float
    peak_speed_rad_s: float
    time_at_limit: float
    max_position_error_rad: float
    time_backdriven: float


@dataclass(frozen=True)
class MotionResult:
    """Outcome of one run (fell_in: the phase of the motion in which it fell)."""
    name: str
    kp: float
    fell: bool
    fell_at_s: float | None
    duration_s: float
    joints: Mapping[str, JointStats]
    max_sole_height_m: Mapping[str, float]
    trace: Mapping[str, tuple[np.ndarray, ...]] | None = field(default=None, repr=False)
    fell_in: str | None = None
    backdrive_ratio: float = 1.0

    def as_dict(self) -> dict:
        """Plain numbers for the JSON report (no trace)."""
        return {"name": self.name, "kp": self.kp, "backdrive_ratio": self.backdrive_ratio, "fell": self.fell,
                "fell_at_s": self.fell_at_s, "fell_in": self.fell_in, "duration_s": self.duration_s,
                "max_sole_height_m": dict(self.max_sole_height_m),
                "joints": {name: {key: float(value) for key, value in vars(stats).items()}
                           for name, stats in self.joints.items()}}


def _servo_copy(model: mujoco.MjModel, servo: jt.ServoModel) -> mujoco.MjModel:
    """A private copy of the model with the servo's gains (MuJoCo position actuator: gain kp, bias -kp q - kv v)."""
    if not np.all(model.actuator_forcelimited):
        raise ValueError("motions need the torque limits on (ModelOptions(torque_limits=True))")
    local = copy.copy(model)
    _set_gains(local, np.full(local.nu, servo.kp))
    local.actuator_biasprm[:, 2] = -servo.powered_damping
    return local


def _set_gains(model: mujoco.MjModel, gains: np.ndarray) -> None:
    """Position gain per actuator, on the private copy only."""
    model.actuator_gainprm[:, 0] = gains
    model.actuator_biasprm[:, 1] = -gains


def _sole_height(model: mujoco.MjModel, data: mujoco.MjData, geom: int) -> float:
    rotation = data.geom_xmat[geom].reshape(3, 3)
    return float(data.geom_xpos[geom][2] - np.abs(rotation[2]) @ model.geom_size[geom])


@dataclass(frozen=True)
class _Indices:
    dofs: np.ndarray
    qpos: np.ndarray
    pelvis: int
    soles: Mapping[str, int]


def _indices(model: mujoco.MjModel) -> _Indices:
    joints = model.actuator_trnid[:, 0]
    soles = {side: mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"{side}_sole") for side in SIDES}
    return _Indices(model.jnt_dofadr[joints], model.jnt_qposadr[joints],
                    mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "pelvis"), MappingProxyType(soles))


def _fallen(data: mujoco.MjData, index: _Indices, start_z: float) -> bool:
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, float(data.xmat[index.pelvis][ZZ])))))
    return data.xpos[index.pelvis][2] < start_z - FALL_DROP_M or tilt > FALL_TILT_DEG


def _stats(arrays: Mapping[str, np.ndarray], names: Sequence[str], servo: jt.ServoModel) -> dict[str, JointStats]:
    force, speed, error = arrays["force"], arrays["speed"], arrays["error"]
    at_limit = (np.abs(force - arrays["low"]) < AT_LIMIT_NM) | (np.abs(force - arrays["high"]) < AT_LIMIT_NM)
    backdriven = arrays["kp"] > servo.kp
    return {name: JointStats(float(np.max(np.abs(force[:, i]))), float(np.sqrt(np.mean(force[:, i] ** 2))),
                             float(np.max(np.abs(speed[:, i]))), float(np.mean(at_limit[:, i])),
                             float(np.max(np.abs(error[:, i]))), float(np.mean(backdriven[:, i])))
            for i, name in enumerate(names)}


def _control(local: mujoco.MjModel, data: mujoco.MjData, index: _Indices, servo: jt.ServoModel) -> np.ndarray:
    """Set this step's gains (backdrive ratio) and force ranges (command-aware clamp); return (kp, low, high)."""
    error = data.ctrl - data.qpos[index.qpos]
    speed = data.qvel[index.dofs]
    gains = effective_kp(data.qacc[index.dofs], error, servo)
    _set_gains(local, gains)
    commands = gains * error - servo.powered_damping * speed
    bounds = np.array([torque_bounds(float(v), servo, float(c)) for v, c in zip(speed, commands)])
    local.actuator_forcerange[:] = bounds
    return np.column_stack((gains, bounds))


def _frozen(rows: Mapping[str, list]) -> Mapping[str, tuple[np.ndarray, ...]]:
    for values in rows.values():
        for value in values:
            value.setflags(write=False)
    return MappingProxyType({key: tuple(values) for key, values in rows.items()})


def run_motion(model: mujoco.MjModel, spec: MotionSpec, servo: jt.ServoModel = jt.SERVO,
               record: bool = False) -> MotionResult:
    """Run a scripted motion with the servo model, the backdrive gain and the clamp; stop at a fall."""
    local = _servo_copy(model, servo)
    index = _indices(local)
    data = mujoco.MjData(local)
    data.qpos[:] = spec.keyframes[0].qpos
    data.ctrl[:] = spec.track.at(0.0)
    mujoco.mj_forward(local, data)
    start_z = float(data.xpos[index.pelvis][2])
    rows: dict[str, list] = {key: [] for key in ("force", "kp", "low", "high", "speed", "error")}
    heights = {side: -math.inf for side in SIDES}
    fell_at = None
    for _ in range(int(round(spec.duration_s / local.opt.timestep))):
        data.ctrl[:] = spec.track.at(data.time)
        control = _control(local, data, index, servo)
        mujoco.mj_step(local, data)
        for key, values in (("force", data.actuator_force), ("kp", control[:, 0]), ("low", control[:, 1]),
                            ("high", control[:, 2]), ("speed", data.qvel[index.dofs]),
                            ("error", data.ctrl - data.qpos[index.qpos])):
            rows[key].append(np.array(values))
        heights = {side: max(heights[side], _sole_height(local, data, geom)) for side, geom in index.soles.items()}
        if _fallen(data, index, start_z):
            fell_at = float(data.time)
            break
    stats = _stats({key: np.array(values) for key, values in rows.items()}, spec.actuator_names, servo)
    fell_in = None if fell_at is None else phase_at(spec, fell_at)
    LOG.info("%s kp %.1f: %s after %.2f s", spec.name, servo.kp, f"fell in {fell_in}" if fell_at else "stayed up",
             data.time)
    return MotionResult(spec.name, servo.kp, fell_at is not None, fell_at, float(data.time),
                        MappingProxyType(stats), MappingProxyType(heights), _frozen(rows) if record else None,
                        fell_in, servo.backdrive_ratio)
