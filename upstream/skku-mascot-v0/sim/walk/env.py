"""The walking environment: many robots stepped together on CPU threads (mujoco.rollout), with the PhoneBot paper's
action, servo model, commands, gait clock, reward and randomisation.

One control step (0.02 s, 50 Hz) is SUBSTEPS physics steps of 2 ms. In each physics step the servo torque of every
robot is computed from its joint target (sim/walk/servo.py) and applied through the torque motors. The joint
acceleration the backdrive test needs is the speed change over the last physics step. Sensor rows come from the
last physics step's forward pass, so they are one physics step (2 ms) older than the joint state.

From the paper (docs/research/paper_phonebot_rl_facts.md): target = clip(home + action + offset, joint range) with
the offset drawn per episode in +-0.05 rad; commands vx, vy in +-0.5 m/s and yaw rate in +-1.0 rad/s, zero with
probability 0.1; below the 0.05 deadzone the clock shows (pi, pi); servo and backlash randomisation.
From MuJoCo Playground T1 (docs/research/playground_joystick_facts.md), where the paper is silent: action scale 1,
episode of 1000 steps, a new command every 500 steps, gait frequency U(1.25, 1.75) Hz, reset with the joints at
home times U(0.5, 1.5), a push every U(5, 10) s as a jump of the base's horizontal velocity, and the end of an
episode when the torso's up axis points below the horizon (tilt over 90 deg). Only the soles collide, so a falling
body sinks through the ground until then; the orientation term of the reward makes those steps expensive.
ASSUMED for this robot:
  * push speed U(0.05, 0.4) m/s (T1: up to 1.0 m/s for a 1.2 m robot) and reset base velocity +-0.2;
  * the foot that leads is drawn at reset (the paper evaluates both orders);
  * delay: the new target reaches the servos 0 to DELAY_MAX_SUBSTEPS physics steps late, drawn per episode (the
    paper names a delay without a size; one control period is the worst case of the Pi 5 control loop);
  * the torque-use term compares the last physics step's torque with the servo limit at the joint speed that torque
    was computed for (the speed before that physics step);
  * safety: a robot whose state is not finite or moves faster than BROKEN_SPEED (a diverged simulation) ends its
    episode with zero reward, and observations are limited to +-OBSERVATION_LIMIT.
The arrays inside the environment are changed in place from step to step; everything handed out is a copy.
"""
from __future__ import annotations

import copy
import math
from dataclasses import dataclass, replace

import mujoco
import numpy as np
from mujoco import rollout

from sim.walk import gait, model as wm, randomize, rewards, sense, servo

CTRL_DT_S = 0.02
ACTION_SCALE = 1.0
OFFSET_RAD = 0.05
BACKLASH_RAD = (0.02, 0.1)
DELAY_MAX_SUBSTEPS = 10
PUSH_INTERVAL_S = (5.0, 10.0)
PUSH_SPEED_M_S = (0.05, 0.4)
RESET_JOINT_SCALE = (0.5, 1.5)
RESET_BASE_VELOCITY = 0.2
FALL_TILT_DEG = 90.0
TOUCHING_M = 0.001
BROKEN_SPEED = 100.0                 # rad/s or m/s; the servo's no-load speed is 6 rad/s
OBSERVATION_LIMIT = 100.0
EVAL_GAIT_HZ = 1.5
QUAT = slice(3, 7)


@dataclass(frozen=True)
class EnvConfig:
    """How many robots and which parts of the training conditions are on."""
    config: str = "pi5"
    robots: int = 1024
    threads: int = 12
    seed: int = 0
    episode_steps: int = 1000
    command_steps: int = 500                         # 0: commands change only through set_command()
    command_low: tuple[float, float, float] = (-0.5, -0.5, -1.0)
    command_high: tuple[float, float, float] = (0.5, 0.5, 1.0)
    zero_command_share: float = 0.1
    gait_hz: tuple[float, float] = (1.25, 1.75)
    randomize: bool = True                           # servo, offsets, backlash, delay, model, reset state
    lead: int | None = None                          # foot that starts the gait at phase 0: 0 left, 1 right, None drawn
    xc430_torque_scale: float = 1.0                  # torque values of the XC430 joints (sim/walk/servo.py)
    noise: bool = True
    push: bool = True


def nominal_config(config: str = "pi5", robots: int = 1, threads: int = 1, seed: int = 0, lead: int = 0,
                   xc430_torque_scale: float = 1.0) -> EnvConfig:
    """The deterministic conditions of the paper's evaluation: no randomisation, noise, delay, backlash or push."""
    return EnvConfig(config, robots, threads, seed, command_steps=0, gait_hz=(EVAL_GAIT_HZ, EVAL_GAIT_HZ),
                     zero_command_share=0.0, randomize=False, noise=False, push=False, lead=lead,
                     xc430_torque_scale=xc430_torque_scale)


@dataclass(frozen=True)
class StepResult:
    """Outcome of one control step; observations are those after the reset of finished robots."""
    actor: np.ndarray
    critic: np.ndarray
    reward: np.ndarray
    terminated: np.ndarray
    truncated: np.ndarray
    terms: dict[str, np.ndarray]


class WalkEnv:
    """Many robots, one policy step at a time (module text)."""

    def __init__(self, config: EnvConfig) -> None:
        self.config = config
        self._rng = np.random.default_rng(config.seed)
        base = wm.build_model(config.config)
        self.layout = wm.layout(base)
        self._models = [copy.copy(base) for _ in range(config.robots)] if config.randomize else base
        self._nominal = randomize.nominal(base)
        self._scratch = mujoco.MjData(base)
        self._datas = [mujoco.MjData(base) for _ in range(config.threads)]
        self._substeps = int(round(CTRL_DT_S / base.opt.timestep))
        self._dt = float(base.opt.timestep)
        self._home_qpos = np.array(wm.home_pose(config.config).qpos)
        self.home = self._home_qpos[self.layout.qpos].copy()
        self._constants = rewards.setup(self.layout.joint_names, self.home, self.layout.joint_low,
                                        self.layout.joint_high)
        self._corner_sites = np.array([base.site(wm.corner_site(side, i)).id for side in wm.SIDES
                                       for i in range(wm.CORNERS)])
        self._torque_scale = servo.torque_scale(self.layout.joint_names, config.xc430_torque_scale)
        self.ease = 1.0                                               # factor on rewards.EASED, set by the trainer
        self.shaping = 0.0                                            # factor on rewards.SHAPING, set by the trainer
        self._allocate(config.robots, len(self.layout.joint_names), base.nsensordata)
        self._reset_rows(np.arange(config.robots))
        self._pool = rollout.Rollout(nthread=config.threads)          # last: nothing after it can fail and leak it

    def __enter__(self) -> "WalkEnv":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _allocate(self, robots: int, joints: int, sensors: int) -> None:
        self._states = [np.zeros((robots, 1, self.layout.nstate)) for _ in range(2)]
        self._sensor = np.zeros((robots, 1, sensors))
        self._control = np.zeros((robots, 1, joints))
        self._qacc = np.zeros((robots, joints))
        self._torque = np.zeros((robots, joints))
        self._torque_speed = np.zeros((robots, joints))               # joint speed the last torque was computed for
        self._servo = servo.nominal(robots, joints, scale=self._torque_scale)
        self._offset = np.zeros((robots, joints))
        self._backlash = np.zeros(robots)
        self._delay = np.zeros(robots, dtype=int)
        self._previous_target = np.tile(self.home, (robots, 1))
        self._last_action = np.zeros((robots, joints))
        self._command = np.zeros((robots, 3))
        self._phase = np.zeros((robots, 2))
        self._moving_phase = np.zeros((robots, 2))
        self._gait_hz = np.zeros(robots)
        self._steps = np.zeros(robots, dtype=int)
        self._command_age = np.zeros(robots, dtype=int)
        self._push_every = np.zeros(robots, dtype=int)
        self._air_time = np.zeros((robots, 2))
        self._swing_peak = np.zeros((robots, 2))
        self._last_contact = np.zeros((robots, 2), dtype=bool)

    # --- state handed out ---------------------------------------------------------------------------------------

    @property
    def state(self) -> np.ndarray:
        """Full physics state (time, qpos, qvel) of every robot (a copy)."""
        return self._states[0][:, 0, :].copy()

    @property
    def command(self) -> np.ndarray:
        return self._command.copy()

    @property
    def torque(self) -> np.ndarray:
        """Motor torques (N m) of the last physics step (a copy)."""
        return self._torque.copy()

    @property
    def torque_use(self) -> np.ndarray:
        """|torque| over the servo's limit in that direction, last physics step."""
        return servo.utilisation(self._torque, self._torque_speed, self._servo)

    def reading(self) -> sense.Reading:
        return sense.read(self.layout, self._states[0][:, 0, :], self._sensor[:, 0, :])

    def set_command(self, command: np.ndarray) -> None:
        """Give every robot its command (robots x 3, or one row for all)."""
        self._command[:] = np.asarray(command, dtype=float)
        self._show_phase()

    def close(self) -> None:
        self._pool.close()

    # --- reset --------------------------------------------------------------------------------------------------

    def reset(self) -> tuple[np.ndarray, np.ndarray]:
        """Start every robot again; (actor, critic) observations."""
        self._reset_rows(np.arange(self.config.robots))
        return self._observe()

    def _model_of(self, row: int) -> mujoco.MjModel:
        return self._models[row] if self.config.randomize else self._models

    def _start_state(self, row: int) -> None:
        """Place one robot: home pose (jittered when randomising), lowest sole corner on the ground."""
        model, data, rng = self._model_of(row), self._scratch, self._rng
        qpos, qvel = self._home_qpos.copy(), np.zeros(self.layout.nv)
        if self.config.randomize:
            randomize.apply(model, self._nominal, rng, data)
            qpos[self.layout.qpos] = np.clip(self.home * rng.uniform(*RESET_JOINT_SCALE, len(self.home)),
                                             self.layout.joint_low, self.layout.joint_high)
            yaw = rng.uniform(-math.pi, math.pi)
            qpos[QUAT] = (math.cos(yaw / 2.0), 0.0, 0.0, math.sin(yaw / 2.0))
            qvel[:randomize.FREE_DOFS] = rng.uniform(-RESET_BASE_VELOCITY, RESET_BASE_VELOCITY, randomize.FREE_DOFS)
        data.qpos[:], data.qvel[:], data.ctrl[:], data.time = qpos, qvel, 0.0, 0.0
        mujoco.mj_kinematics(model, data)
        data.qpos[2] -= float(np.min(data.site_xpos[self._corner_sites, 2]))
        mujoco.mj_forward(model, data)
        mujoco.mj_getState(model, data, self._states[0][row, 0], mujoco.mjtState.mjSTATE_FULLPHYSICS)
        self._sensor[row, 0] = data.sensordata

    def _reset_rows(self, rows: np.ndarray) -> None:
        count, joints, rng = len(rows), len(self.home), self._rng
        for row in rows:
            self._start_state(int(row))
        if self.config.randomize:
            self._servo = self._servo.replace_rows(rows, servo.randomized(count, joints, rng,
                                                                         scale=self._torque_scale))
            self._offset[rows] = rng.uniform(-OFFSET_RAD, OFFSET_RAD, (count, joints))
            self._backlash[rows] = rng.uniform(*BACKLASH_RAD, count)
            self._delay[rows] = rng.integers(0, DELAY_MAX_SUBSTEPS + 1, count)
        self._gait_hz[rows] = rng.uniform(*self.config.gait_hz, count)
        lead = rng.integers(0, 2, count) if self.config.lead is None else np.full(count, self.config.lead)
        self._moving_phase[rows] = gait.start_phase(lead * math.pi)
        self._push_every[rows] = np.round(rng.uniform(*PUSH_INTERVAL_S, count) / CTRL_DT_S).astype(int)
        self._previous_target[rows] = self._states[0][rows, 0][:, sense.TIME + self.layout.qpos]
        for array in (self._qacc, self._torque, self._torque_speed, self._last_action, self._air_time,
                      self._swing_peak):
            array[rows] = 0.0
        self._steps[rows], self._command_age[rows], self._last_contact[rows] = 0, 0, False
        if self.config.command_steps:
            self._command[rows] = self._sample_commands(count)
        self._show_phase()

    def _sample_commands(self, count: int) -> np.ndarray:
        commands = self._rng.uniform(self.config.command_low, self.config.command_high, (count, 3))
        still = self._rng.uniform(size=count) < self.config.zero_command_share
        return np.where(still[:, None], 0.0, commands)

    def _show_phase(self) -> None:
        """The phase the clock and the reward use: the running one while commanded to move, (pi, pi) when not."""
        moving = np.linalg.norm(self._command, axis=1) >= rewards.DEADZONE
        self._phase = np.where(moving[:, None], self._moving_phase, gait.standing_phase(len(moving)))

    # --- step ---------------------------------------------------------------------------------------------------

    def step(self, action: np.ndarray) -> StepResult:
        """Apply one action per robot (robots x 13, in [-1, 1]) for one control step."""
        action = np.clip(np.asarray(action, dtype=float), -1.0, 1.0)
        target = np.clip(self.home + ACTION_SCALE * action + self._offset, self.layout.joint_low,
                         self.layout.joint_high)
        self._push()
        self._simulate(target)
        reading = self.reading()
        contact = reading.contact
        first_contact = (self._air_time > 0.0) & (contact | self._last_contact)
        self._air_time += CTRL_DT_S
        self._swing_peak = np.maximum(self._swing_peak, reading.foot_pos[..., 2])
        values = rewards.terms(self._signals(reading, action, contact, first_contact), self._constants)
        broken = self._broken()
        reward = np.where(broken, 0.0, np.nan_to_num(rewards.total(values, CTRL_DT_S, self.ease, self.shaping)))
        terminated = self._fallen(reading) | broken
        self._after_step(action, target, contact)
        truncated = (self._steps >= self.config.episode_steps) & ~terminated
        finished = np.flatnonzero(terminated | truncated)
        if len(finished):
            self._reset_rows(finished)
        actor, critic = self._observe()
        return StepResult(actor, critic, reward, terminated, truncated, values)

    def _broken(self) -> np.ndarray:
        state = self._states[0][:, 0, :]
        speed = np.abs(state[:, sense.TIME + self.layout.nq:])
        with np.errstate(invalid="ignore"):
            return ~np.all(np.isfinite(state), axis=1) | ~(np.max(speed, axis=1) < BROKEN_SPEED)

    def _push(self) -> None:
        if not self.config.push:
            return
        rows = np.flatnonzero((self._steps + 1) % self._push_every == 0)
        if len(rows):
            angle = self._rng.uniform(0.0, 2.0 * math.pi, len(rows))
            speed = self._rng.uniform(*PUSH_SPEED_M_S, len(rows))
            start = sense.TIME + self.layout.nq
            self._states[0][rows, 0, start] += speed * np.cos(angle)
            self._states[0][rows, 0, start + 1] += speed * np.sin(angle)

    def _simulate(self, target: np.ndarray) -> None:
        """SUBSTEPS physics steps with the servo torque recomputed before each one."""
        position_at = sense.TIME + self.layout.qpos
        velocity_at = sense.TIME + self.layout.nq + self.layout.dofs
        for substep in range(self._substeps):
            current, following = self._states
            late = (substep < self._delay)[:, None]
            position, velocity = current[:, 0, position_at], current[:, 0, velocity_at]
            self._torque = servo.torque(np.where(late, self._previous_target, target), position, velocity,
                                        self._qacc, self._servo)
            self._torque_speed = velocity
            self._control[:, 0, :] = self._torque
            self._pool.rollout(self._models, self._datas, current[:, 0, :], self._control, state=following,
                               sensordata=self._sensor)
            self._qacc = (following[:, 0, velocity_at] - velocity) / self._dt
            self._states = [following, current]

    def _signals(self, reading: sense.Reading, action: np.ndarray, contact: np.ndarray,
                 first_contact: np.ndarray) -> rewards.Signals:
        return rewards.Signals(
            command=self._command, linvel=reading.linvel, gyro=reading.gyro, gravity=reading.gravity,
            joint_pos=reading.joint_pos, joint_vel=reading.joint_vel, joint_acc=self._qacc, torque=self._torque,
            torque_use=servo.utilisation(self._torque, self._torque_speed, self._servo), action=action,
            last_action=self._last_action, foot_pos=reading.foot_pos, foot_vel=reading.foot_vel,
            foot_up=reading.foot_up, corner_z=reading.corner_z, contact=contact, first_contact=first_contact,
            air_time=self._air_time, swing_peak=self._swing_peak, phase=self._phase,
            foot_load=reading.foot_force / np.maximum(reading.foot_force.sum(axis=1, keepdims=True), 1e-9),
            feet_lateral=reading.feet_lateral, feet_touching=reading.sole_gap < TOUCHING_M)

    def _fallen(self, reading: sense.Reading) -> np.ndarray:
        return -reading.gravity[:, 2] < math.cos(math.radians(FALL_TILT_DEG))

    def _after_step(self, action: np.ndarray, target: np.ndarray, contact: np.ndarray) -> None:
        """Bookkeeping after the reward: air time, clock, counters and the next command."""
        self._air_time = self._air_time * ~contact
        self._swing_peak = self._swing_peak * ~contact
        self._last_contact = contact
        self._last_action = action
        self._previous_target = target
        self._moving_phase = gait.advance(self._moving_phase, self._gait_hz, CTRL_DT_S)
        self._steps += 1
        self._command_age += 1
        if self.config.command_steps:
            rows = np.flatnonzero(self._command_age > self.config.command_steps)
            self._command[rows] = self._sample_commands(len(rows))
            self._command_age[rows] = 0
        self._show_phase()

    def _observe(self) -> tuple[np.ndarray, np.ndarray]:
        reading = self.reading()
        episode = sense.Episode(self._command, self._last_action, self._phase, self._torque,
                                reading.contact, self._air_time, self._backlash)
        rng = self._rng if self.config.noise else None
        actor = sense.actor_observation(reading, episode, self.home, rng)
        critic = sense.critic_observation(actor, reading, episode, self.home, rng)
        return tuple(np.clip(np.nan_to_num(values), -OBSERVATION_LIMIT, OBSERVATION_LIMIT)
                     for values in (actor, critic))


def with_robots(config: EnvConfig, robots: int, seed: int) -> EnvConfig:
    """The same conditions for another number of robots and another seed."""
    return replace(config, robots=robots, seed=seed)
