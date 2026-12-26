"""M3 walking runtime for the real robot (no torch, no MuJoCo).

Runs the trained policy at 50 Hz with the same observation, action and safety logic as the
simulation (`simulator/m3_env.py`), so a policy that passed the simulated evaluations sees the
same inputs on hardware. Dependencies: numpy, scipy (state estimator) and the estimator source
files shipped in the bundle (`estimator/`).

Per control tick (20 ms) the firmware loop calls:

    targets, info = runtime.step(packet)     # packet: sensor_interface.Packet with n = 1
    # send `targets` (13 joint position goals, rad, same joint order as the policy actions:
    # torso yaw, L hip yaw/roll/pitch, knee, ankle pitch/roll, R ...) to the servos

Before walking, with the robot standing still, feed about 2 s of gyro samples:

    runtime.boot_calibrate(gyro_samples)     # (N, 3) rad/s, sensor frame, N ~ 1000 at 500 Hz

Speed commands: `runtime.start(goal)` ramps 0 -> goal over 0.96 s (smoothstep),
`runtime.stop()` ramps to 0 over 1.35 s; `runtime.set_goal(goal)` changes the goal while walking.

Safety behaviour (bundle `deploy.json`):
  - MISSING packet (status 2): previous command is held.
    With missing_extrapolate the held joint angles of the missing packet are predicted one
    tick ahead (q + dq * 0.02) before the estimator update (the firmware must still deliver
    the last good q, dq with missing = True).
  - FAULT (status 5): with fault_hold_action the previous command is held, otherwise home pose;
    with fault_recovery_steps N > 0 the fault is cleared after N consecutive good packets, and
    a fault lasting more than 2N ticks sets info["safe_stop"] (the caller must then stop:
    hold the home pose or torque off according to the safety design).
  - contact_filter N (odd, >= 3; 0 = off): the estimator's support-foot decision is the median
    of the last N decisions (simulator/contact_filter.py, copied into estimator/).
"""

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

DT = 0.02
START_RAMP_S = 0.96
STOP_RAMP_S = 1.35


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


class NumpyPolicy:
    """SiLU MLP 512/256/128 -> 13, tanh output (deterministic mean action)."""

    def __init__(self, path):
        w = np.load(path)
        self.scale = w["scale"].astype(np.float32)
        self.layers = [(w[f"W{i}"].astype(np.float32), w[f"b{i}"].astype(np.float32)) for i in range(4)]

    def __call__(self, obs):
        x = np.clip(obs.astype(np.float32) / self.scale, -10, 10)
        for i, (W, b) in enumerate(self.layers):
            x = x @ W.T + b
            if i < 3:
                x = x / (1 + np.exp(-x))  # SiLU
        return np.tanh(x)


class M3Runtime:
    def __init__(self, bundle):
        bundle = Path(bundle)
        d = json.loads((bundle / "deploy.json").read_text())
        self.d = d
        sys.path.insert(0, str(bundle / "estimator"))
        from state_estimator import Estimator, Body

        spec = json.loads((bundle / "M3.json").read_text())
        # Optional support-foot decision filter (deploy.json "contact_filter", odd window >= 3;
        # older bundles lack the key: off). Must match the simulation config the policy was
        # evaluated with; the bundle carries estimator/contact_filter.py when it is on.
        self.contact_filter = int(d.get("contact_filter", 0))
        if self.contact_filter:
            from contact_filter import filtered_estimator

            Estimator = filtered_estimator(Estimator, self.contact_filter)
        self.Estimator, self.Body, self.spec = Estimator, Body, spec
        self.policy = NumpyPolicy(bundle / "policy.npz")
        self.home = np.asarray(d["home_rad"], dtype=float)
        self.scale = np.asarray(d["action_scale_rad"], dtype=float)
        self.recovery = int(d["fault_recovery_steps"])
        self.fault_hold = bool(d["fault_hold_action"]) and self.recovery > 0
        # Bundles exported before this option existed lack the key: off, as before.
        self.missing_extrapolate = bool(d.get("missing_extrapolate", False))
        self.gyro_offset = np.zeros(3)
        self.reset()

    # ----------------------------------------------------------------- setup
    def reset(self):
        """New estimator and command state (call before the first packet of a run)."""
        self.est = self.Estimator(self.Body(self.spec), ["D2"], self.d["estimator_predict"])
        self.state = None
        self.previous = np.zeros((1, 13))
        self.good_packets = 0
        self.fault_steps = 0
        self.goal = 0.0
        self.mode = "idle"  # idle | start | walk | stop
        self.phase_t = 0.0
        self.stop_from = 0.0

    def boot_calibrate(self, gyro_samples):
        """Average of the gyro while the robot stands still before the policy starts."""
        g = np.asarray(gyro_samples, dtype=float).reshape(-1, 3)
        if len(g) < 200:
            raise ValueError("boot calibration needs at least 200 still samples (0.4 s at 500 Hz)")
        self.gyro_offset = g.mean(0)

    def set_gyro_offset(self, offset):
        self.gyro_offset = np.asarray(offset, dtype=float).reshape(3)

    # ---------------------------------------------------------------- command
    def start(self, goal):
        self.goal, self.mode, self.phase_t = float(goal), "start", 0.0

    def set_goal(self, goal):
        self.goal = float(goal)

    def stop(self):
        self.stop_from, self.mode, self.phase_t = self.command(), "stop", 0.0

    def command(self):
        if self.mode == "idle":
            return 0.0
        if self.mode in ("start", "walk"):
            return self.goal * float(smoothstep(self.phase_t / START_RAMP_S))
        return self.stop_from * float(1 - smoothstep(self.phase_t / STOP_RAMP_S))

    # ------------------------------------------------------------------- loop
    def observe(self, command):
        s = self.state
        yaw, vel = s["yaw"], s["velocity"]
        return np.column_stack(
            (
                s["gyro"], s["gravity"], np.full(1, command), np.zeros(1), np.zeros(1),
                s["pos"] - self.home, s["vel"], self.previous, -vel[:, 1], vel[:, 0],
                np.sin(yaw), np.cos(yaw), s["x"],
            )
        ).astype(np.float32)

    def update_estimator(self, packet):
        """Calibrate the gyro, update the estimator and apply fault recovery."""
        packet = replace(packet, gyro=packet.gyro - self.gyro_offset[None, None, :])
        if self.missing_extrapolate and packet.missing[0]:
            # A missing packet carries the held joint angles: predict them one tick ahead.
            q = packet.q.copy()
            q[0, :13] = q[0, :13] + packet.dq[0] * DT
            packet = replace(packet, q=q)
        state = self.est.update(packet, np.zeros((1, 2)), np.zeros(1))
        safe_stop = bool(state["status"][0] == 5)
        if self.recovery:
            self.good_packets = 0 if packet.missing[0] else self.good_packets + 1
            if state["status"][0] == 5 and self.good_packets >= self.recovery:
                self.est.monitor.fault[0] = False
                self.est.monitor.streak[0] = 0
                state["status"][0] = 0
            self.fault_steps = self.fault_steps + 1 if state["status"][0] == 5 else 0
            safe_stop = self.fault_steps > 2 * self.recovery
        self.state = state
        return safe_stop

    def act(self, command):
        """Policy action for the current state, then the status rules of the simulation."""
        action = self.policy(self.observe(command)).astype(float)
        old = self.previous.copy()
        applied = action * self.scale
        status = self.state["status"]
        applied = np.where((status == 2)[:, None], old * self.scale, applied)
        fault_value = old * self.scale if self.fault_hold else 0.0
        applied = np.where((status == 5)[:, None], fault_value, applied)
        self.previous = action.copy()
        return action, applied

    def step(self, packet):
        """One 50 Hz tick: packet -> joint position targets (home + offset, rad)."""
        safe_stop = self.update_estimator(packet)
        command = self.command()
        action, applied = self.act(command)
        if self.mode != "idle":
            self.phase_t += DT
            if self.mode == "start" and self.phase_t >= START_RAMP_S:
                self.mode = "walk"
            if self.mode == "stop" and self.phase_t >= STOP_RAMP_S:
                self.mode = "idle"
        info = dict(status=int(self.state["status"][0]), command=command, safe_stop=safe_stop,
                    action=action[0], offset=applied[0])
        return self.home + applied[0], info
