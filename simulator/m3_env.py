"""M3 vector environment with independent episodes and the published native servo."""

from __future__ import annotations

import importlib
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

DT = 0.02
ACTOR_SIZE = 53
CRITIC_SIZE = 95
ACTION_SIZE = 13

# Sensor channels are expressed in the IMU frame (forward, left, up).
ACTOR_SCALE = np.array(
    [2] * 3
    + [1] * 3
    + [0.4, 0.4, 1]
    + [0.5] * 13
    + [5] * 13
    + [1] * 13
    + [0.4, 0.4, 1, 1, 0.15],
    dtype=np.float32,
)
CRITIC_SCALE = np.r_[
    ACTOR_SCALE,
    [1] * 3,
    [3] * 3,
    0.3,
    [0.5, 3.0, 0.2],
    [2] * 13,
    [1] * 13,
    [1] * 2,
    [1] * 2,
    [0.1] * 2,
].astype(np.float32)
JOINT_ORDER = np.r_[0, 7:13, 1:7]
JOINT_SIGN = np.r_[-1.0, np.ones(12)]
MIRROR_ORDER = np.r_[
    np.arange(9), 9 + JOINT_ORDER, 22 + JOINT_ORDER, 35 + JOINT_ORDER, np.arange(48, 53)
]
MIRROR_SIGN = np.r_[
    [-1, 1, -1, 1, -1, 1, 1, -1, -1], np.tile(JOINT_SIGN, 3), [1, -1, -1, 1, -1]
].astype(np.float32)


def import_plant(target, threads):
    os.environ["P4_THREADS"] = str(threads)
    sys.path.insert(0, str(Path(target) / "Source"))
    return importlib.import_module("experiment")


class OnlineSensors:
    """Same quantization, latency, bias and noise equations as Phase 6-0 VirtualSensors.

    Per-environment streams are sampled online so episode resets do not reset other robots.
    """

    def __init__(self, n, base, rng):
        from sensor_interface import Packet
        from kinematics import rotvec

        self.Packet, self.rotvec = Packet, rotvec
        self.rng = rng
        self.options = {k: np.full(n, v, dtype=float) for k, v in base.items()}
        self.bias = np.zeros((n, 3))
        self.ab = self.bias.copy()
        self.zero = np.zeros((n, 15))
        self.rot = np.zeros((n, 3, 3))
        self.old = np.zeros((n, 10, 6))
        self.held_q = np.zeros((n, 15))
        self.held_dq = np.zeros((n, 13))

    def reset(self, rows, options):
        for k, v in self.options.items():
            v[rows] = [o[k] for o in options]
        n = len(rows)

        def draw(k, cols):
            return self.rng.normal(size=(n, cols)) * self.options[k][rows, None]

        self.bias[rows] = np.deg2rad(draw("gyro_bias_dps", 3))
        self.ab[rows] = draw("acc_bias_ms2", 3)
        self.zero[rows] = np.deg2rad(draw("zero_deg", 15))
        self.rot[rows] = self.rotvec(np.deg2rad(draw("mount_deg", 3)))
        self.old[rows] = 0
        self.old[rows, :, 5] = 9.81

    def packet(self, tick, eng, rows, last=None):
        n = len(rows)
        o = {k: v[rows] for k, v in self.options.items()}
        ia = (o["imu_ms"] // 2).astype(int)
        ja = (o["joint_ms"] // 2).astype(int)
        if np.any((ia < 1) | (ia > 5) | (ja < 1) | (ja > 9)):
            raise ValueError("Unsupported sensor latency")
        if last is None:
            q = np.column_stack(
                (eng.states[rows][:, 1 + eng.layout.qpos], eng.states[rows, 9:11])
            )
            dq = np.zeros((n, 13))
            raw = self.old[rows].copy()
        else:
            q = np.column_stack(
                (last["q"][rows, 10 - ja], last["qpos"][rows, 10 - ja, 8:10])
            )
            dq = last["dq"][rows, 10 - ja]
            g = eng.layout.sensor
            a = np.concatenate(
                [last["sensor"][rows][:, :, g[k]] for k in ("gyro", "accelerometer")], 2
            )
            raw = np.concatenate((self.old[rows], a), 1)[
                np.arange(n)[:, None], 10 - ia[:, None] + np.arange(10)
            ]
            self.old[rows] = a
        w = (
            raw[:, :, :3] @ self.rot[rows]
            + self.bias[rows, None]
            + np.deg2rad(
                self.rng.normal(size=(n, 10, 3)) * o["gyro_std_dps"][:, None, None]
            )
        )
        acc = (
            raw[:, :, 3:] @ self.rot[rows]
            + self.ab[rows, None]
            + self.rng.normal(size=(n, 10, 3)) * o["acc_std_ms2"][:, None, None]
        )
        q = (
            q
            + self.zero[rows]
            + np.deg2rad(
                self.rng.normal(size=(n, 15)) * o["encoder_noise_deg"][:, None]
            )
        )
        dq = dq + self.rng.normal(size=(n, 13)) * o["velocity_noise_rad_s"][:, None]
        counts = o["encoder_counts"][:, None]
        unit = o["velocity_rpm"][:, None] * np.pi / 30
        q = np.where(
            counts > 0,
            np.round(q * counts / (2 * np.pi)) * 2 * np.pi / np.maximum(counts, 1),
            q,
        )
        dq = np.where(unit > 0, np.round(dq / np.maximum(unit, 1e-10)) * unit, dq)
        lost = (
            (self.rng.random(n) < o["drop"]) if last is not None else np.zeros(n, bool)
        )
        q[lost] = self.held_q[rows[lost]]
        dq[lost] = self.held_dq[rows[lost]]
        self.held_q[rows] = q
        self.held_dq[rows] = dq
        age = (
            (o["joint_ms"] + o["clock_offset_ms"]) * 0.001
            if last is not None
            else np.zeros(n)
        )
        return self.Packet(
            tick,
            q,
            dq,
            w,
            acc,
            lost,
            self.rng.random(n) < o["contact_flip"],
            age,
            ia * 0.002 if last is not None else np.zeros(n),
        )


EST_FIELDS = ("p", "v", "dead", "vi", "var", "gv", "rot", "ref", "prev", "c0", "z0")
CONTACT_FIELDS = ("prev", "left", "candidates", "h")
MONITOR_FIELDS = ("streak", "bad", "fault")
SENSOR_FIELDS = ("options", "bias", "ab", "zero", "rot", "old", "held_q", "held_dq")


def replace_rows(obj, fresh, names, rows):
    for name in names:
        dst, src = getattr(obj, name), getattr(fresh, name)
        if isinstance(dst, tuple):
            for x, y in zip(dst, src):
                x[rows] = y
        else:
            dst[rows] = src


class M3Env:
    def __init__(self, target, config, seed, *, evaluation=False):
        self.config = config
        self.n = config["environments"]
        self.rng = np.random.default_rng(seed)
        self.evaluation = evaluation
        self.reward_version = config.get("reward_version", 1)
        self.plant = import_plant(target, config["threads"])
        from state_estimator import Estimator, Body

        self.Estimator, self.Body = Estimator, Body
        self.spec = json.loads((Path(target) / "Configs/M3.json").read_text())
        xml_hash = hashlib.sha256(
            (Path(target) / "Models/M3.xml").read_bytes()
        ).hexdigest()
        if xml_hash != self.spec["xml_sha256"]:
            raise ValueError("M3 XML and calibrated FK configuration do not match")
        self.settings = self.plant.settings
        self.profiles = {
            **self.settings["profiles"],
            "low_voltage": {"voltage_scale": 10.5 / 11.024},
            "weak_drive": {"torque_scale": 0.9, "speed_scale": 0.95},
        }
        self.models = []
        self.friction = sorted({float(self.settings["base"]["mu"]), 0.65})
        for mu in self.friction:
            m = self.plant.model("M3")
            for name in ("floor", "l_sole", "r_sole"):
                m.geom(name).friction[0] = mu
            self.models.append(m)
        self.e = self.plant.SensorEngine(
            "B", self.models, np.full(self.n, self.friction.index(1.0))
        )
        self.mass = self.e.m.body_mass.sum()
        self.rows = np.arange(self.n)
        if (self.e.m.nq, self.e.m.nv, self.e.m.nu) != (22, 21, 15) or not np.isclose(
            self.mass, 2.903233, atol=1e-6
        ):
            raise ValueError("Unexpected M3 model contract")
        self.sensor = OnlineSensors(self.n, self.settings["base"], self.rng)
        self.est = Estimator(
            Body(self.spec), ["D2"] * self.n, self.settings["base"]["predict"]
        )
        self.age = np.zeros(self.n, int)
        self.goal = np.zeros(self.n)
        self.cycle = np.zeros(self.n, bool)
        self.profile = np.full(self.n, "nominal", dtype="<U24")
        self.previous = np.zeros((self.n, 13))
        self.start = np.zeros((self.n, 3))
        self.returns = np.zeros(self.n)
        self.last_com = self.start.copy()
        self.start_yaw = np.zeros(self.n)
        self.push_sign = np.ones(self.n)
        # Version 2: fixed command/profile quotas and contact history survive individual resets.
        self.goal_slots = np.zeros(self.n)
        self.profile_slots = np.full(self.n, "nominal", dtype="<U24")
        self.cycle_slots = np.zeros(self.n, bool)
        self.smoothed_forward = np.zeros(self.n)
        self.previous_contact = np.ones((self.n, 2), bool)
        self.air_time = np.zeros((self.n, 2))
        self.last_landing = np.full(self.n, -1, dtype=int)
        self.alternating_landing = np.zeros(self.n)
        self.gait_activity = np.zeros(self.n)
        # Version 6: stride-scale forward speed and time since the previous touchdown.
        self.stride_forward = np.zeros(self.n)
        self.since_landing = np.zeros(self.n)
        self.since_alternate = np.full(self.n, 10.0)
        # Slow (tau 1 s) left-minus-right leg joint angles; mirror signs are +1.
        self.symmetry_ema = np.zeros((self.n, 6))
        # Optional lead-leg cue (config "lead_cue"): +1 left foot first, -1 right foot
        # first. Shown from a stop until the first step after a (re)start has landed,
        # then flipped so consecutive restarts alternate the leading foot.
        self.lead_cue = bool(self.config.get("lead_cue", False))
        self.lead = np.ones(self.n)
        self.lead_pending = np.ones(self.n, bool)
        self.first_swing = np.full(self.n, -1, dtype=int)
        self.last_trace = None
        self.tick = 0
        self.stage = None

    def set_stage(self, stage):
        self.stage = stage
        if self.reward_version >= 2 and not self.evaluation:

            def balanced(values):
                # Repeat the configured list (duplicates specify weights), then randomize rows.
                # A short-lived walking environment must never be replaced by an easy stand task.
                values = np.asarray(values)
                whole, extra = divmod(self.n, len(values))
                slots = np.concatenate(
                    (np.tile(values, whole), self.rng.permutation(values)[:extra])
                )
                return self.rng.permutation(slots)

            self.goal_slots = balanced(stage["speeds"])
            self.profile_slots = balanced(stage["profiles"])
            self.cycle_slots = self.rng.permutation(
                np.arange(self.n) < round(self.n * stage["cycle_probability"])
            )

    def reset(self, rows=None, *, speeds=None, profiles=None, cycles=None):
        rows = self.rows if rows is None else np.asarray(rows, dtype=int)
        if not len(rows):
            return
        n = len(rows)
        stage = self.stage
        if self.reward_version >= 2 and not self.evaluation:
            self.goal[rows] = self.goal_slots[rows] if speeds is None else speeds
            self.profile[rows] = (
                self.profile_slots[rows] if profiles is None else profiles
            )
            self.cycle[rows] = self.cycle_slots[rows] if cycles is None else cycles
        else:
            self.goal[rows] = (
                self.rng.choice(stage["speeds"], n) if speeds is None else speeds
            )
            self.profile[rows] = (
                self.rng.choice(stage["profiles"], n) if profiles is None else profiles
            )
            self.cycle[rows] = (
                self.rng.random(n) < stage["cycle_probability"]
                if cycles is None
                else cycles
            )
        opts = [
            dict(self.settings["base"], **self.profiles[p]) for p in self.profile[rows]
        ]
        selection = [self.friction.index(float(o["mu"])) for o in opts]
        jitter = np.deg2rad(self.rng.uniform(-0.65, 0.65, (n, 13)))
        self.e.reset(rows, selection, jitter)
        # Retain the verified actuator gains, torque envelope and guard. No gait residual.
        servo = json.loads((self.plant.I / "Selected.json").read_text())["p"]
        self.e.par[rows] = [1, 1, 1, 1, 1, 0, 2, 0, 1, 0, 0, 0]
        self.e.par[rows, :2] = servo[3:5]
        for i, o in zip(rows, opts):
            self.e.par[i, 2:4] = o["torque_scale"], o["speed_scale"]
            self.e.par[i, 5:7] = np.deg2rad(o["play_deg"]), o["command_ms"] / 2
            self.e.par[i, 8] = o["voltage_scale"]
        self.sensor.reset(rows, opts)
        self.push_sign[rows] = self.rng.choice([-1.0, 1.0], n)
        self.age[rows] = 0
        self.previous[rows] = 0
        self.returns[rows] = 0
        self.start[rows] = self.e.f[rows, 82:85]
        self.last_com[rows] = self.start[rows]
        self.start_yaw[rows] = self.root_yaw()[rows]
        self.smoothed_forward[rows] = 0
        self.previous_contact[rows] = True
        self.air_time[rows] = 0
        self.last_landing[rows] = -1
        self.alternating_landing[rows] = 0
        self.gait_activity[rows] = 0
        self.stride_forward[rows] = 0
        self.since_landing[rows] = 0
        self.since_alternate[rows] = 10.0
        self.symmetry_ema[rows] = 0
        if self.lead_cue:
            self.lead[rows] = self.rng.choice([-1.0, 1.0], n)
        self.lead_pending[rows] = True
        self.first_swing[rows] = -1
        packet = self.sensor.packet(0, self.e, rows)
        fresh = self.Estimator(
            self.Body(self.spec), ["D2"] * n, self.settings["base"]["predict"]
        )
        state = fresh.update(packet, np.zeros((n, 2)), np.zeros(n))
        if self.est.tick == -1:
            if len(rows) != self.n:
                raise RuntimeError("First reset must cover every environment")
            self.est = fresh
            self.state = state
        else:
            replace_rows(self.est, fresh, EST_FIELDS, rows)
            replace_rows(self.est.contacts, fresh.contacts, CONTACT_FIELDS, rows)
            replace_rows(self.est.monitor, fresh.monitor, MONITOR_FIELDS, rows)
            for k, v in state.items():
                self.state[k][rows] = v

    def root_yaw(self):
        w, x, y, z = self.e.states[:, 4:8].T
        return np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))

    def command(self):
        t = self.age * DT
        local = np.where(self.cycle, t % 10, t)
        ramp = np.clip(local / 0.96, 0, 1)
        ramp = ramp * ramp * (3 - 2 * ramp)
        down = np.clip((local - 6) / 1.35, 0, 1)
        down = down * down * (3 - 2 * down)
        return self.goal * ramp * np.where(self.cycle, 1 - down, 1)

    def observations(self):
        s = self.state
        command = self.command()
        yaw = s["yaw"]
        vel = s["velocity"]
        actor = np.column_stack(
            (
                s["gyro"],
                s["gravity"],
                command,
                0.4 * self.lead * self.lead_pending * self.lead_cue,
                np.zeros(self.n),
                s["pos"] - self.e.home,
                s["vel"],
                self.previous,
                -vel[:, 1],
                vel[:, 0],
                np.sin(yaw),
                np.cos(yaw),
                s["x"],
            )
        )
        r = self.e.read()
        force = self.e.f[:, 93:113].reshape(self.n, 10, 2).mean(1) / (self.mass * 9.81)
        extras = np.column_stack(
            (
                self.e.states[:, 1 + self.e.m.nq :][:, :6],
                r.base_height,
                self.e.f[:, 82:85] - self.start,
                self.e.f[:, 52:65],
                self.e.f[:, 13:26],
                force,
                np.linalg.norm(r.foot_vel[:, :, :2], axis=2),
                r.foot_pos[:, :, 2],
            )
        )
        critic = np.column_stack((actor, extras))
        if (
            actor.shape != (self.n, ACTOR_SIZE)
            or critic.shape != (self.n, CRITIC_SIZE)
            or not np.isfinite(critic).all()
        ):
            raise RuntimeError("Invalid M3 observation")
        return actor.astype(np.float32), critic.astype(np.float32)

    def step(self, action, *, auto_reset=True):
        from simulator.reward import reward_terms

        action = np.asarray(action, float)
        if action.shape != (self.n, 13) or not np.isfinite(action).all():
            raise ValueError("Invalid policy action")
        command = self.command()
        old = self.previous.copy()
        s = self.state
        applied = action * self.config["action_scale_rad"]
        applied = np.where(
            (s["status"] == 2)[:, None], old * self.config["action_scale_rad"], applied
        )
        applied = np.where((s["status"] == 5)[:, None], 0.0, applied)
        self.e.par[:, 9] = (
            self.sensor.options["push_N"]
            * self.push_sign
            * ((self.age >= 225) & (self.age < 230))
        )
        self.last_trace = self.e.unpack(
            self.e.advance(np.column_stack((applied, s["pos"], s["vel"])), trace=True)
        )
        self.previous = action.copy()
        self.age += 1
        self.tick += 1
        packet = self.sensor.packet(self.tick, self.e, self.rows, self.last_trace)
        self.state = self.est.update(packet, np.zeros((self.n, 2)), np.zeros(self.n))
        r = self.e.read()
        com = self.e.f[:, 82:85].copy()
        vel = (com - self.last_com) / DT
        self.last_com = com
        if not np.isfinite(self.e.states).all():
            raise RuntimeError("Nonfinite MuJoCo state")
        tilt = np.degrees(np.arccos(np.clip(-r.gravity[:, 2], -1, 1)))
        terminal = (
            (tilt > 30)
            | (r.base_height < self.plant.db["start"][2] - 0.08)
            | (np.abs(self.e.states[:, 1 + self.e.m.nq :]).max(1) >= 100)
            | (self.state["status"] == 5)
        )
        timeout = self.age >= self.config["episode_steps"]
        terms = reward_terms(self, command, vel, r, action, old, terminal)
        reward = sum(terms.values()).astype(np.float32)
        self.returns += reward
        if not np.isfinite(reward).all():
            raise RuntimeError("Nonfinite reward")
        done = terminal | timeout
        # The final observation remains available for timeout bootstrapping and evaluation.
        final = self.observations()
        info = dict(
            terms=terms,
            age=self.age.copy(),
            returns=self.returns.copy(),
            command=command,
            goal=self.goal.copy(),
            alternating_landing=self.alternating_landing.copy(),
            com=com - self.start,
            tilt=tilt,
            speed=-vel[:, 1],
            pose=self.e.states[:, 1 : 1 + self.e.m.nq].copy(),
            grf=self.last_trace["grf"].copy(),
            saturation=self.e.f[:, 13:26].copy(),
            gap=self.e.f[:, 80].copy(),
            hit=self.e.f[:, 81].copy(),
            rom=np.degrees(
                np.maximum(
                    self.e.lim[:, 0] - self.last_trace["q"],
                    self.last_trace["q"] - self.e.lim[:, 1],
                ).max((1, 2))
            ),
            status=self.state["status"].copy(),
            terminal=terminal.copy(),
        )
        if auto_reset and done.any():
            self.reset(np.flatnonzero(done))
        return (
            self.observations() if auto_reset else final,
            reward,
            terminal,
            timeout,
            final,
            info,
        )

    def snapshot(self):
        import mujoco as mj

        flag = mj.mjtState.mjSTATE_INTEGRATION
        physics = np.empty((self.n, mj.mj_stateSize(self.e.m, flag)))
        for i, d in enumerate(self.e.datas):
            mj.mj_getState(self.models[self.e.select[i]], d, physics[i], flag)

        def fields(obj, names):
            return {k: getattr(obj, k) for k in names}

        return dict(
            physics=physics,
            rng=self.rng.bit_generator.state,
            tick=self.tick,
            stage=self.stage,
            state=self.state,
            env=fields(
                self,
                (
                    "age",
                    "goal",
                    "cycle",
                    "profile",
                    "previous",
                    "start",
                    "returns",
                    "last_com",
                    "start_yaw",
                    "push_sign",
                    "goal_slots",
                    "profile_slots",
                    "cycle_slots",
                    "smoothed_forward",
                    "previous_contact",
                    "air_time",
                    "last_landing",
                    "alternating_landing",
                    "gait_activity",
                    "stride_forward",
                    "since_landing",
                    "since_alternate",
                    "symmetry_ema",
                    "lead",
                    "lead_pending",
                    "first_swing",
                ),
            ),
            engine=fields(self.e, ("select", "par", "mem", "states", "sensor", "f")),
            sensor=fields(self.sensor, SENSOR_FIELDS),
            est=fields(self.est, EST_FIELDS),
            contacts=fields(self.est.contacts, CONTACT_FIELDS),
            monitor=fields(self.est.monitor, MONITOR_FIELDS),
        )

    def restore(self, saved):
        import mujoco as mj

        for k, v in saved["env"].items():
            setattr(self, k, v)
        for k, v in saved["engine"].items():
            setattr(self.e, k, v)
        for i, d in enumerate(self.e.datas):
            m = self.models[self.e.select[i]]
            self.e._ms[i] = m._address
            mj.mj_setState(m, d, saved["physics"][i], mj.mjtState.mjSTATE_INTEGRATION)
            mj.mj_forward(m, d)
        for obj, key in (
            (self.sensor, "sensor"),
            (self.est, "est"),
            (self.est.contacts, "contacts"),
            (self.est.monitor, "monitor"),
        ):
            for k, v in saved[key].items():
                setattr(obj, k, v)
        self.rng.bit_generator.state = saved["rng"]
        self.tick = saved["tick"]
        self.est.tick = self.tick
        self.stage = saved["stage"]
        self.state = saved["state"]
