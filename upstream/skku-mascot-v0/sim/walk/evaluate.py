"""Evaluate a trained walking policy the way the PhoneBot paper does (its item 26): nominal deterministic simulation
(no randomisation, noise, delay, backlash or push), a fixed command per run, 20 s, gait clock at 1.5 Hz, the first
second left out of the averages. The policy acts with its mean action. Every command is run twice, once with each
foot starting the gait, and the two runs are merged: stayed up only if both did, the earlier fall, the mean of the
averages, the larger of the peaks and of the balance figures, the smaller sole gap. A run that fell within the first
second is averaged over its time before the fall.

Usage (from the project root):
    python -m sim.walk.evaluate pi5 out/walk/pi5/checkpoint.pt
writes out/report/walk_policy_<config>.md and .json, and next to the checkpoint's folder
walk_policy_<config>_runs.npz (joint and base positions of every run at 50 Hz, for filming). The XC430 torque scale
the policy was trained with is read from the checkpoint.

A run counts as fallen from the first step in which the torso tilts more than FALL_TILT_DEG or the pelvis is
FALL_DROP_M below its home height (the limits of the scripted motions in sim/motions.py; the training environment
itself ends an episode only at 90 deg).

What is measured per command: whether the robot stayed up (and when it fell), mean velocity against the command,
peak and RMS motor torque per joint group and the share of time a joint sat at 99 % or more of its limit, the highest
sole lift, the smallest gap between the soles, whether the left foot stayed left of the right foot, and two
left-right balance figures of this project's own definition (the paper's formulas are not in its text): torque
imbalance |L - R| / (L + R) with L, R the mean absolute torque of each leg, and the mean absolute difference of the
legs' time-averaged joint angles.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sim import motions
from sim.walk import env as we, model as wm, ppo, train

LOG = logging.getLogger(__name__)
SECONDS = 20.0
SKIP_S = 1.0
AT_LIMIT = 0.99
FALL_TILT_DEG = motions.FALL_TILT_DEG
FALL_DROP_M = motions.FALL_DROP_M
COMMANDS: tuple[tuple[str, tuple[float, float, float]], ...] = (
    ("stand", (0.0, 0.0, 0.0)), ("forward 0.1 m/s", (0.1, 0.0, 0.0)), ("forward 0.2 m/s", (0.2, 0.0, 0.0)),
    ("forward 0.3 m/s", (0.3, 0.0, 0.0)), ("forward 0.5 m/s", (0.5, 0.0, 0.0)), ("backward 0.2 m/s", (-0.2, 0.0, 0.0)),
    ("left 0.2 m/s", (0.0, 0.2, 0.0)), ("turn left 0.5 rad/s", (0.0, 0.0, 0.5)))
REPORT_DIR = Path(__file__).resolve().parents[2] / "out" / "report"
LEG = 6
GROUPS = ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle_pitch", "ankle_roll")


@dataclass(frozen=True)
class Run:
    """One command's run (averages over the time after SKIP_S and before a fall)."""
    name: str
    command: tuple[float, float, float]
    fell_at_s: float | None
    mean_velocity: tuple[float, float, float]
    peak_torque_nm: dict[str, float]
    rms_torque_nm: dict[str, float]
    time_at_limit: dict[str, float]
    highest_sole_lift_m: float
    smallest_sole_gap_m: float
    feet_kept_their_sides: bool
    torque_imbalance: float
    angle_asymmetry_rad: float

    @property
    def stayed_up(self) -> bool:
        return self.fell_at_s is None


@dataclass(frozen=True)
class Trace:
    """Everything recorded in the runs: arrays of shape (steps, robots, ...)."""
    qpos: np.ndarray
    velocity: np.ndarray           # vx, vy (IMU frame) and yaw rate
    torque: np.ndarray
    torque_use: np.ndarray
    joint_pos: np.ndarray
    sole_height: np.ndarray        # (steps, robots, 2)
    sole_gap: np.ndarray
    lateral_signed: np.ndarray     # left minus right sole centre, sideways in the heading frame
    alive: np.ndarray              # (steps, robots) bool: before the first fall


def _signed_lateral(reading: object) -> np.ndarray:
    delta = reading.foot_pos[:, 0, :2] - reading.foot_pos[:, 1, :2]
    return np.cos(reading.yaw) * delta[:, 1] - np.sin(reading.yaw) * delta[:, 0]


def record(learner: ppo.Learner, config: str, commands: np.ndarray, seconds: float = SECONDS, lead: int = 0,
           xc430_torque_scale: float = 1.0) -> Trace:
    """Run one robot per command with the mean action and record it; `lead` is the foot that starts the gait."""
    steps = int(round(seconds / we.CTRL_DT_S))
    nominal = we.nominal_config(config, robots=len(commands), lead=lead, xc430_torque_scale=xc430_torque_scale)
    settings = dataclasses.replace(nominal, episode_steps=steps + 1)
    rows: dict[str, list[np.ndarray]] = {field.name: [] for field in dataclasses.fields(Trace)}
    alive = np.ones(len(commands), dtype=bool)
    lowest = wm.home_pose(config).qpos[2] - FALL_DROP_M
    with we.WalkEnv(settings) as env:
        env.set_command(commands)
        actor, _ = env._observe()
        for _ in range(steps):
            result = env.step(learner.act_mean(actor))
            reading, state = env.reading(), env.state
            upright = -reading.gravity[:, 2] >= np.cos(np.radians(FALL_TILT_DEG))
            alive = alive & ~result.terminated & upright & (reading.base_height >= lowest)
            for name, value in (
                    ("qpos", state[:, 1:1 + env.layout.nq]), ("torque", env.torque), ("torque_use", env.torque_use),
                    ("velocity", np.column_stack((reading.linvel[:, :2], reading.gyro[:, 2]))),
                    ("joint_pos", reading.joint_pos), ("sole_height", reading.foot_pos[..., 2]),
                    ("sole_gap", reading.sole_gap), ("lateral_signed", _signed_lateral(reading)), ("alive", alive)):
                rows[name].append(np.array(value))
            actor = result.actor
    return Trace(**{name: np.array(values) for name, values in rows.items()})


def _by_group(values: np.ndarray) -> dict[str, float]:
    """Largest of the left and right joint of each leg group, and the torso yaw."""
    left, right = values[1:1 + LEG], values[1 + LEG:1 + 2 * LEG]
    return {"torso_yaw": float(values[0]), **{name: float(max(left[i], right[i])) for i, name in enumerate(GROUPS)}}


def summarise(name: str, command: tuple[float, float, float], trace: Trace, robot: int) -> Run:
    """The figures of one run (module text)."""
    alive = trace.alive[:, robot]
    fell = None if alive.all() else float((int(np.argmin(alive)) + 1) * we.CTRL_DT_S)
    keep = alive & (np.arange(len(alive)) * we.CTRL_DT_S >= SKIP_S)
    if not keep.any():
        keep = alive.copy()
    if not keep.any():
        keep[0] = True                                   # fell in the very first step: that step only
    torque, angles = trace.torque[keep, robot], trace.joint_pos[keep, robot]
    left, right = np.abs(torque[:, 1:1 + LEG]).mean(), np.abs(torque[:, 1 + LEG:]).mean()
    imbalance = abs(left - right) / (left + right) if left + right > 0.0 else 0.0
    asymmetry = np.abs(angles[:, 1:1 + LEG].mean(axis=0) - angles[:, 1 + LEG:].mean(axis=0)).mean()
    return Run(
        name, tuple(float(value) for value in command), fell,
        tuple(float(value) for value in trace.velocity[keep, robot].mean(axis=0)),
        _by_group(np.abs(torque).max(axis=0)), _by_group(np.sqrt((torque ** 2).mean(axis=0))),
        _by_group((trace.torque_use[keep, robot] >= AT_LIMIT).mean(axis=0)),
        float(trace.sole_height[keep, robot].max()), float(trace.sole_gap[keep, robot].min()),
        bool(trace.lateral_signed[keep, robot].min() > 0.0), float(imbalance), float(asymmetry))


def merge(first: Run, second: Run) -> Run:
    """The two runs of one command (left and right foot leading) as one row (module text)."""
    falls = [run.fell_at_s for run in (first, second) if run.fell_at_s is not None]
    mean = lambda a, b: {name: (a[name] + b[name]) / 2.0 for name in a}  # noqa: E731
    worst = lambda a, b: {name: max(a[name], b[name]) for name in a}  # noqa: E731
    return Run(
        first.name, first.command, min(falls) if falls else None,
        tuple((a + b) / 2.0 for a, b in zip(first.mean_velocity, second.mean_velocity)),
        worst(first.peak_torque_nm, second.peak_torque_nm), mean(first.rms_torque_nm, second.rms_torque_nm),
        mean(first.time_at_limit, second.time_at_limit),
        max(first.highest_sole_lift_m, second.highest_sole_lift_m),
        min(first.smallest_sole_gap_m, second.smallest_sole_gap_m),
        first.feet_kept_their_sides and second.feet_kept_their_sides,
        max(first.torque_imbalance, second.torque_imbalance),
        max(first.angle_asymmetry_rad, second.angle_asymmetry_rad))


def evaluate(learner: ppo.Learner, config: str, seconds: float = SECONDS,
             xc430_torque_scale: float = 1.0) -> tuple[list[Run], Trace]:
    """Run every command of COMMANDS with either foot leading; the merged rows and the left-lead recording."""
    commands = np.array([command for _, command in COMMANDS])
    traces = [record(learner, config, commands, seconds, lead, xc430_torque_scale) for lead in (0, 1)]
    runs = [merge(*(summarise(name, command, trace, robot) for trace in traces))
            for robot, (name, command) in enumerate(COMMANDS)]
    return runs, traces[0]


def markdown(runs: list[Run], config: str, steps: int, seconds: float = SECONDS,
             xc430_torque_scale: float = 1.0) -> str:
    """The report text."""
    lines = [f"# Walking policy in the nominal simulation ({config})", "",
             f"Policy after {steps:,} training steps; torque values of the XC430 joints (hip roll, ankle pitch) at "
             f"{xc430_torque_scale:.3f} times those of the XL430. Each row merges two {seconds:g} s runs with a fixed "
             f"command (left foot leading, right foot leading), mean action, gait clock {we.EVAL_GAIT_HZ} Hz; averages "
             f"leave out the first {SKIP_S:g} s. Velocities are on the torso's centre plane at IMU height, in the IMU "
             "axes (x forward, y left).", "",
             "| command | stayed up | mean vx, vy (m/s), yaw rate (rad/s) | peak torque hip roll / knee / ankle pitch "
             "(N m) | time at limit hip roll / ankle pitch | highest sole lift (mm) | smallest sole gap (mm) | "
             "feet kept sides | torque imbalance | angle asymmetry (rad) |", "|" + "---|" * 10]
    for run in runs:
        up = "yes" if run.stayed_up else f"fell at {run.fell_at_s:.2f} s"
        peak, limit = run.peak_torque_nm, run.time_at_limit
        lines.append(
            f"| {run.name} | {up} | {run.mean_velocity[0]:+.3f}, {run.mean_velocity[1]:+.3f}, "
            f"{run.mean_velocity[2]:+.3f} | {peak['hip_roll']:.2f} / {peak['knee']:.2f} / {peak['ankle_pitch']:.2f} | "
            f"{100 * limit['hip_roll']:.0f} % / {100 * limit['ankle_pitch']:.0f} % | "
            f"{1000 * run.highest_sole_lift_m:.1f} | {1000 * run.smallest_sole_gap_m:.1f} | "
            f"{'yes' if run.feet_kept_their_sides else 'no'} | {run.torque_imbalance:.3f} | "
            f"{run.angle_asymmetry_rad:.3f} |")
    return "\n".join(lines) + "\n"


def write(runs: list[Run], trace: Trace, config: str, steps: int, report_dir: Path = REPORT_DIR,
          runs_file: Path | None = None, seconds: float = SECONDS, xc430_torque_scale: float = 1.0,
          name: str | None = None) -> Path:
    """Write the report (.md, .json; file name walk_policy_<config> unless `name` is given) and, when a path is
    given, the recorded motions (.npz, left foot leading)."""
    report_dir.mkdir(parents=True, exist_ok=True)
    path = report_dir / f"{name or 'walk_policy_' + config}.md"
    path.write_text(markdown(runs, config, steps, seconds, xc430_torque_scale), encoding="utf-8")
    data = {"config": config, "training_steps": steps, "seconds": seconds, "xc430_torque_scale": xc430_torque_scale,
            "runs": [{**dataclasses.asdict(run), "stayed_up": run.stayed_up} for run in runs]}
    path.with_suffix(".json").write_text(json.dumps(data, indent=1, allow_nan=False), encoding="utf-8")
    if runs_file is not None:
        runs_file.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(runs_file, qpos=trace.qpos, alive=trace.alive, names=np.array([run.name for run in runs]))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("config", choices=("pi5", "jetson"))
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    parser.add_argument("--name", help="file name of the report and the recording (default walk_policy_<config>)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    saved = train.load(args.checkpoint)
    if saved.robot != args.config:
        raise SystemExit(f"{args.checkpoint} was trained for {saved.robot}, not for {args.config}")
    runs, trace = evaluate(saved.learner, args.config, SECONDS, saved.xc430_torque_scale)
    name = args.name or f"walk_policy_{args.config}"
    runs_file = args.checkpoint.resolve().parent.parent / f"{name}_runs.npz"
    path = write(runs, trace, args.config, saved.steps, args.report_dir, runs_file, SECONDS,
                 saved.xc430_torque_scale, name)
    for run in runs:
        LOG.info("%-22s %s  v %+.3f %+.3f %+.3f", run.name, "up  " if run.stayed_up else "fell", *run.mean_velocity)
    LOG.info("wrote %s and %s", path, runs_file)


if __name__ == "__main__":
    main()
