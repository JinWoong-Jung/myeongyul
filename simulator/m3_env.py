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


# Ground-surface profiles for the campus test floors (no stairs). Friction is set on the
# floor and both soles like the plant's "friction" profile; floor_solref softens the floor
# contact (floor geom gets contact priority); terrain_mm adds a smooth random height field
# with that peak amplitude. Values are first estimates to calibrate on the real robot.
SURFACES = {
    "wood": {"mu": 0.55},
    "marble": {"mu": 0.40},
    "grass": {"mu": 0.60, "floor_solref": [0.03, 1.0], "terrain_mm": 5.0},
    # Harder variants for robustness margins (rough lawn, wet/polished stone).
    "grass_rough": {"mu": 0.60, "floor_solref": [0.03, 1.0], "terrain_mm": 8.0},
    "slippery": {"mu": 0.30},
}
# Arm gesture profile: an arm controller separate from the walking policy raises and lowers
# each arm (gesture_L/R pitch, 0 = hanging, up to 1.6 rad) through extra joint torque on top
# of the plant's weak hold. The policy never sees the arms; it must walk unaffected.
ARM_PROFILES = {"arms": {"arm_motion": True}}
ARM_DOF, ARM_QPOS = (7, 8), (8, 9)
ARM_MASS, ARM_COM = 0.024, 0.0445


def surface_key(options):
    return (
        float(options["mu"]),
        tuple(float(x) for x in options.get("floor_solref", ())),
        float(options.get("terrain_mm", 0.0)),
    )


def surface_model(plant, target, key):
    """Plain surfaces reuse the plant model (bit-identical to earlier runs); soft or uneven
    floors are rebuilt through MjSpec with the floor plane replaced by a height field."""
    import mujoco as mj

    mu, solref, terrain_mm = key
    if not solref and not terrain_mm:
        m = plant.model("M3")
    else:
        spec = mj.MjSpec.from_file(str(Path(target) / "Models/M3.xml"))
        floor = spec.geom("floor")
        floor.priority = 1
        if solref:
            floor.solref = list(solref)
        if terrain_mm:
            # 2 cm cells over x +-1 m (lateral) and y +-12 m (walking direction -y),
            # Gaussian-smoothed noise (sigma 6 cm), flat within 0.2 m of the start point.
            rng = np.random.default_rng(20261222)
            nx, ny, cell = 101, 1201, 0.02
            noise = rng.normal(size=(ny, nx))
            k = np.exp(-0.5 * (np.arange(-9, 10) * cell / 0.06) ** 2)
            k /= k.sum()
            for axis in (0, 1):
                noise = np.apply_along_axis(np.convolve, axis, noise, k, mode="same")
            noise /= np.abs(noise).max()
            y, x = np.meshgrid(
                (np.arange(ny) - ny // 2) * cell, (np.arange(nx) - nx // 2) * cell,
                indexing="ij",
            )
            noise *= np.clip((np.hypot(x, y) - 0.2) / 0.2, 0, 1)
            # MuJoCo rescales height-field data to [0, 1]; place the floor so that the
            # flat start area (noise 0) sits exactly at z = 0.
            amp = terrain_mm / 1000
            low, high = noise.min(), noise.max()
            spec.add_hfield(
                name="terrain",
                nrow=ny,
                ncol=nx,
                size=[(nx - 1) * cell / 2, (ny - 1) * cell / 2, (high - low) * amp, 0.05],
                userdata=((noise - low) / (high - low)).ravel().tolist(),
            )
            floor.type = mj.mjtGeom.mjGEOM_HFIELD
            floor.hfieldname = "terrain"
            floor.pos = [0, 0, low * amp]
        m = spec.compile()
        mj.mj_setConst(m, mj.MjData(m))
    for name in ("floor", "l_sole", "r_sole"):
        m.geom(name).friction[0] = mu
    return m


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
            **SURFACES,
            **ARM_PROFILES,
        }
        # One compiled model per distinct ground surface used by any configured profile.
        used = {"nominal", "friction"}
        for stage in config.get("curriculum", []):
            used |= set(stage.get("profiles", []))
        used |= set(config.get("evaluation_profiles", []))
        self.surfaces = sorted(
            {surface_key(dict(self.settings["base"], **self.profiles[p])) for p in used if p in self.profiles}
        )
        self.models = [surface_model(self.plant, target, k) for k in self.surfaces]
        base = surface_key(self.settings["base"])
        self.e = self.plant.SensorEngine(
            "B", self.models, np.full(self.n, self.surfaces.index(base))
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
        # Optional (reward_options.step_symmetry): per-side steady step length EMA (m).
        self.step_length_ema = np.zeros((self.n, 2))
        self.step_time_ema = np.zeros((self.n, 2))
        self.since_landing_prev = np.zeros(self.n)
        # Optional lead-leg cue (config "lead_cue"): +1 left foot first, -1 right foot
        # first. Shown from a stop until the first step after a (re)start has landed,
        # then flipped so consecutive restarts alternate the leading foot.
        self.lead_cue = bool(self.config.get("lead_cue", False))
        self.lead = np.ones(self.n)
        self.lead_pending = np.ones(self.n, bool)
        self.first_swing = np.full(self.n, -1, dtype=int)
        self.arm_active = np.zeros(self.n, bool)
        # Optional fault-recovery supervisor (config "fault_recovery_steps", 0 = off): the
        # plant's confidence monitor latches FAULT after two consecutive missing packets.
        # With recovery on, FAULT is cleared once packets arrive for that many control
        # steps in a row; the episode ends only if the fault lasts longer than that.
        self.fault_recovery = int(self.config.get("fault_recovery_steps", 0))
        self.good_packets = np.zeros(self.n, int)
        self.fault_steps = np.zeros(self.n, int)
        # Optional boot gyro calibration (config "gyro_boot_calibration"): before the policy
        # starts, the still robot averages 2 s of 500 Hz gyro samples; that estimate (true
        # bias + averaging noise) is subtracted from every later reading. Calibrating during
        # walking stops instead feeds back (the policy turns in place to fix heading).
        self.gyro_boot_cal = bool(self.config.get("gyro_boot_calibration", False))
        self.gyro_offset = np.zeros((self.n, 3))
        self.arm_goal = np.zeros((self.n, 2))
        self.arm_target = np.zeros((self.n, 2))
        self.arm_timer = np.zeros((self.n, 2))
        self.last_trace = None
        self.tick = 0
        self.stage = None

    def set_stage(self, stage):
        self.stage = stage
        # Stage reward overrides (training only; evaluation stages carry none).
        self.reward_weights = dict(self.config["reward"], **stage.get("reward", {}))
        self.reward_options = dict(
            self.config.get("reward_options", {}), **stage.get("reward_options", {})
        )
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
        selection = [self.surfaces.index(surface_key(o)) for o in opts]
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
        if self.gyro_boot_cal:
            std = np.deg2rad(np.array([o["gyro_std_dps"] for o in opts]))[:, None]
            self.gyro_offset[rows] = self.sensor.bias[rows] + self.rng.normal(size=(n, 3)) * std / np.sqrt(1000)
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
        self.step_length_ema[rows] = 0
        self.step_time_ema[rows] = 0
        self.since_landing_prev[rows] = 0
        if self.lead_cue:
            self.lead[rows] = self.rng.choice([-1.0, 1.0], n)
        self.lead_pending[rows] = True
        self.first_swing[rows] = -1
        self.arm_active[rows] = [bool(o.get("arm_motion", False)) for o in opts]
        self.good_packets[rows] = 0
        self.fault_steps[rows] = 0
        self.arm_goal[rows] = 0
        self.arm_target[rows] = 0
        self.arm_timer[rows] = 0
        packet = self.calibrated(self.sensor.packet(0, self.e, rows), rows)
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

    def calibrated(self, packet, rows):
        if not self.gyro_boot_cal:
            return packet
        import dataclasses

        return dataclasses.replace(packet, gyro=packet.gyro - self.gyro_offset[rows, None, :])

    def drive_arms(self):
        """New random arm goal (0-1.6 rad, held 0.5-2.5 s) per arm; the target moves toward it
        at up to 2 rad/s; a 50 Hz PD with gravity feed-forward applies the torque."""
        rows = np.flatnonzero(self.arm_active)
        self.arm_timer[rows] -= DT
        due = (self.arm_timer[rows] <= 0)
        n_due = int(due.sum())
        if n_due:
            r, k = np.nonzero(due)
            self.arm_goal[rows[r], k] = self.rng.choice([0.0, 1.0], n_due) * self.rng.uniform(0.3, 1.6, n_due)
            self.arm_timer[rows[r], k] = self.rng.uniform(0.5, 2.5, n_due)
        step = np.clip(self.arm_goal[rows] - self.arm_target[rows], -2 * DT, 2 * DT)
        self.arm_target[rows] += step
        for i, target in zip(rows, self.arm_target[rows]):
            d = self.e.datas[i]
            q, dq = d.qpos[list(ARM_QPOS)], d.qvel[list(ARM_DOF)]
            hold = np.clip(-0.15 * q - 0.022 * dq, -0.025, 0.025)  # plant's own hold torque
            gravity = ARM_MASS * 9.81 * ARM_COM * np.sin(target)
            d.qfrc_applied[list(ARM_DOF)] = 0.04 * (target - q) - 0.002 * dq + gravity - hold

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
        if self.arm_active.any():
            self.drive_arms()
        self.last_trace = self.e.unpack(
            self.e.advance(np.column_stack((applied, s["pos"], s["vel"])), trace=True)
        )
        self.previous = action.copy()
        self.age += 1
        self.tick += 1
        packet = self.calibrated(
            self.sensor.packet(self.tick, self.e, self.rows, self.last_trace), self.rows
        )
        self.state = self.est.update(packet, np.zeros((self.n, 2)), np.zeros(self.n))
        fault_ended = self.state["status"] == 5
        if self.fault_recovery:
            self.good_packets = np.where(packet.missing, 0, self.good_packets + 1)
            clear = (self.state["status"] == 5) & (self.good_packets >= self.fault_recovery)
            if clear.any():
                self.est.monitor.fault[clear] = False
                self.est.monitor.streak[clear] = 0
                self.state["status"][clear] = 0
            self.fault_steps = np.where(self.state["status"] == 5, self.fault_steps + 1, 0)
            fault_ended = self.fault_steps > 2 * self.fault_recovery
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
            | fault_ended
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
                    "step_length_ema",
                    "step_time_ema",
                    "since_landing_prev",
                    "arm_active",
                    "arm_goal",
                    "arm_target",
                    "arm_timer",
                    "good_packets",
                    "fault_steps",
                    "gyro_offset",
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
