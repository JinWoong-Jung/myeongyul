"""Train the walking policy: collect 20 steps from every robot, update, repeat; write progress and checkpoints.

Usage (from the project root):
    python -m sim.walk.train pi5 --steps 100000000 --out out/walk/pi5
    python -m sim.walk.train pi5 --steps 200000000 --out out/walk/pi5 --resume     (continue from the checkpoint)
Files in the output folder: config.json (settings), progress.csv (one row per LOG_EVERY updates: steps, speed,
reward per step, episode length and return, falls, losses, and every reward term times its full weight; the easing
and shaping factors that were applied to the eased terms and to swing_load are in the columns ease and shaping),
checkpoint.pt (latest) and policy_<steps>.pt (every SAVE_EVERY_STEPS environment steps). A continued run keeps the
easing schedule stored in its checkpoint. torch is needed (GPU when there is one).
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import logging
import time
from dataclasses import dataclass
from typing import NamedTuple
from pathlib import Path

import numpy as np
import torch

from sim.walk import env as we, ppo, rewards

LOG = logging.getLogger(__name__)
LOG_EVERY = 10
SAVE_EVERY_STEPS = 10_000_000
CHECKPOINT, PROGRESS, CONFIG = "checkpoint.pt", "progress.csv", "config.json"


@dataclass(frozen=True)
class TrainConfig:
    env: we.EnvConfig
    ppo: ppo.PPOConfig
    steps: int
    out: Path
    device: str
    ease_from: float = 1.0           # factor on the eased reward terms at step 0 (sim/walk/rewards.py)
    ease_steps: int = 0              # environment steps over which the factor rises linearly to 1


class Tracker:
    """Episode returns and lengths of the robots, and sums for the progress rows."""

    def __init__(self, robots: int) -> None:
        self._return, self._length = np.zeros(robots), np.zeros(robots, dtype=int)
        self.clear()

    def clear(self) -> None:
        self.returns: list[float] = []
        self.lengths: list[int] = []
        self.falls, self.steps, self.reward = 0, 0, 0.0
        self.terms: dict[str, float] = {name: 0.0 for name in rewards.ALL_WEIGHTS}

    def add(self, result: we.StepResult) -> None:
        self._return += result.reward
        self._length += 1
        done = result.terminated | result.truncated
        self.returns += self._return[done].tolist()
        self.lengths += self._length[done].tolist()
        self._return[done], self._length[done] = 0.0, 0
        self.falls += int(result.terminated.sum())
        self.steps += len(result.reward)
        self.reward += float(result.reward.sum())
        for name, value in result.terms.items():
            self.terms[name] += rewards.ALL_WEIGHTS[name] * float(np.nan_to_num(value).sum())

    def row(self) -> dict[str, float]:
        steps = max(self.steps, 1)
        row = {"reward_per_step": self.reward / steps, "falls_per_1000_steps": 1000.0 * self.falls / steps,
               "episode_return": float(np.mean(self.returns)) if self.returns else float("nan"),
               "episode_length": float(np.mean(self.lengths)) if self.lengths else float("nan")}
        row.update({f"term_{name}": value / steps for name, value in self.terms.items()})
        return row


def collect(env: we.WalkEnv, learner: ppo.Learner, observation: tuple[np.ndarray, np.ndarray], unroll: int,
            tracker: Tracker) -> tuple[ppo.Batch, tuple[np.ndarray, np.ndarray]]:
    """Run every robot for `unroll` steps with the sampling policy; the batch and the observation after it."""
    actor_obs, critic_obs = observation
    rows: dict[str, list[torch.Tensor]] = {name: [] for name in ("actor", "critic", "raw", "log_prob", "reward",
                                                                 "terminated", "truncated")}
    for _ in range(unroll):
        action, raw, log_prob = learner.act(actor_obs)
        result = env.step(action)
        tracker.add(result)
        for name, value in (("actor", actor_obs), ("critic", critic_obs), ("reward", result.reward),
                            ("terminated", result.terminated), ("truncated", result.truncated)):
            rows[name].append(learner.tensor(value))
        rows["raw"].append(raw)
        rows["log_prob"].append(log_prob)
        actor_obs, critic_obs = result.actor, result.critic
    rows["critic"].append(learner.tensor(critic_obs))
    stacked = {name: torch.stack(values) for name, values in rows.items()}
    batch = ppo.Batch(stacked["actor"], stacked["critic"], stacked["raw"], stacked["log_prob"], stacked["reward"],
                      stacked["terminated"], stacked["truncated"])
    return batch, (actor_obs, critic_obs)


class Saved(NamedTuple):
    """A checkpoint: the learner, the environment steps done, the robot and XC430 torque scale it was trained on,
    and its easing schedule (checkpoints written before these were stored read as scale 1 and no easing)."""
    learner: ppo.Learner
    steps: int
    robot: str
    xc430_torque_scale: float
    ease_from: float = 1.0
    ease_steps: int = 0


def save(path: Path, learner: ppo.Learner, steps: int, env: we.EnvConfig, ease_from: float = 1.0,
         ease_steps: int = 0) -> None:
    """Write a checkpoint (through a temporary file, so a stop while writing leaves the old one whole)."""
    temporary = path.with_suffix(".tmp")
    torch.save({"steps": steps, "robot": env.config, "xc430_torque_scale": env.xc430_torque_scale,
                "ease_from": ease_from, "ease_steps": ease_steps, "ppo": dataclasses.asdict(learner.config),
                **learner.state()}, temporary)
    temporary.replace(path)


def load(path: Path, device: str = "cpu", seed_offset: int = 0) -> Saved:
    """A checkpoint file. The random stream of the learner is seeded with seed_offset + the steps done, so a
    continued run does not repeat the stream of its start."""
    state = torch.load(path, map_location=device, weights_only=True)
    settings = {**state["ppo"], "hidden": tuple(state["ppo"]["hidden"])}
    steps = int(state["steps"])
    learner = ppo.Learner(ppo.PPOConfig(**settings), device, seed_offset + steps)
    learner.load_state(state)
    return Saved(learner, steps, str(state["robot"]), float(state.get("xc430_torque_scale", 1.0)),
                 float(state.get("ease_from", 1.0)), int(state.get("ease_steps", 0)))


def _append(path: Path, row: dict[str, float]) -> None:
    """Add a row to the progress file. Columns the file does not have yet are added (older rows read nan there)."""
    rows: list[dict[str, str]] = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
    header = list(rows[0]) if rows else []
    added = [name for name in row if name not in header]
    with path.open("w" if added else "a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=header + added, restval="nan")
        if added:
            writer.writeheader()
            writer.writerows(rows)
        writer.writerow(row)


def ease_at(done: int, config: TrainConfig) -> float:
    """Factor on the eased reward terms after `done` environment steps."""
    if config.ease_steps <= 0 or done >= config.ease_steps:
        return 1.0
    return config.ease_from + (1.0 - config.ease_from) * done / config.ease_steps


def shaping_at(done: int, config: TrainConfig) -> float:
    """Factor on the shaping term: 1 at the start of an eased run, 0 once the easing factor is 1 (and without
    easing)."""
    if config.ease_steps <= 0 or config.ease_from >= 1.0:
        return 0.0
    return (1.0 - ease_at(done, config)) / (1.0 - config.ease_from)


def _start(config: TrainConfig, resume: bool) -> tuple[ppo.Learner, int, TrainConfig]:
    """The learner, the steps already done and the settings to train with: from the checkpoint when resuming (its
    easing schedule replaces the one given now), new otherwise."""
    checkpoint = config.out / CHECKPOINT
    if resume and checkpoint.exists():
        saved = load(checkpoint, config.device, config.env.seed)
        trained_on = (saved.robot, saved.xc430_torque_scale)
        if trained_on != (config.env.config, config.env.xc430_torque_scale):
            raise ValueError(f"{checkpoint} was trained for {trained_on}, not for "
                             f"{(config.env.config, config.env.xc430_torque_scale)}")
        if saved.learner.config != config.ppo:
            LOG.warning("continuing with the PPO settings of the checkpoint, not those given now")
        if (saved.ease_from, saved.ease_steps) != (config.ease_from, config.ease_steps):
            LOG.warning("continuing with the easing schedule of the checkpoint: from %g over %d steps",
                        saved.ease_from, saved.ease_steps)
        kept = dataclasses.replace(config, ease_from=saved.ease_from, ease_steps=saved.ease_steps)
        return saved.learner, saved.steps, kept
    settings = {"env": dataclasses.asdict(config.env), "ppo": dataclasses.asdict(config.ppo),
                "ease_from": config.ease_from, "ease_steps": config.ease_steps}
    (config.out / CONFIG).write_text(json.dumps(settings, indent=1), encoding="utf-8")
    return ppo.Learner(config.ppo, config.device, config.env.seed), 0, config


def train(config: TrainConfig, resume: bool = False) -> int:
    """Train until config.steps environment steps are done; returns the steps done."""
    config.out.mkdir(parents=True, exist_ok=True)
    checkpoint = config.out / CHECKPOINT
    learner, done, config = _start(config, resume)
    tracker = Tracker(config.env.robots)
    unroll = learner.config.unroll
    per_update = config.env.robots * unroll
    with we.WalkEnv(dataclasses.replace(config.env, seed=config.env.seed + done)) as env:
        observation, update, next_save, started = env.reset(), 0, done + SAVE_EVERY_STEPS, time.perf_counter()
        while done < config.steps:
            env.ease, env.shaping = ease_at(done, config), shaping_at(done, config)
            batch, observation = collect(env, learner, observation, unroll, tracker)
            losses = learner.update(batch)
            done, update = done + per_update, update + 1
            if update % LOG_EVERY == 0:
                speed = LOG_EVERY * per_update / (time.perf_counter() - started)
                row = {"steps": done, "steps_per_s": speed, "ease": env.ease, "shaping": env.shaping,
                       **tracker.row(), **losses}
                _append(config.out / PROGRESS, row)
                LOG.info("%11d steps  %6.0f/s  reward %.4f  length %6.1f  falls %.2f  std %.3f", done, speed,
                         row["reward_per_step"], row["episode_length"], row["falls_per_1000_steps"], row["std"])
                tracker.clear()
                started = time.perf_counter()
            if done >= next_save or done >= config.steps:
                for path in (checkpoint, config.out / f"policy_{done // 1_000_000:04d}M.pt"):
                    save(path, learner, done, config.env, config.ease_from, config.ease_steps)
                next_save = done + SAVE_EVERY_STEPS
    return done


def parse(arguments: list[str] | None = None) -> tuple[TrainConfig, bool]:
    """(training settings, resume) from the command line."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("config", choices=("pi5", "jetson"))
    parser.add_argument("--steps", type=int, default=100_000_000)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--robots", type=int, default=we.EnvConfig.robots)
    parser.add_argument("--threads", type=int, default=we.EnvConfig.threads)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--no-mirror", action="store_true", help="train without the mirror copy (comparison)")
    parser.add_argument("--min-std", type=float, default=ppo.PPOConfig.min_std, help="floor of the action spread, rad")
    parser.add_argument("--initial-std", type=float, default=ppo.PPOConfig.initial_std)
    parser.add_argument("--xc430-torque-scale", type=float, default=1.0,
                        help="torque values of the XC430 joints against the XL430 (1.214: the stall torque ratio)")
    parser.add_argument("--ease-from", type=float, default=1.0,
                        help="factor on the eased reward terms at the start (sim/walk/rewards.py)")
    parser.add_argument("--ease-steps", type=int, default=0, help="steps over which that factor rises to 1")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args(arguments)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    settings = ppo.PPOConfig(mirror=not args.no_mirror, min_std=args.min_std, initial_std=args.initial_std)
    env = we.EnvConfig(args.config, args.robots, args.threads, args.seed, xc430_torque_scale=args.xc430_torque_scale)
    return TrainConfig(env, settings, args.steps, args.out, device, args.ease_from, args.ease_steps), args.resume


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    config, resume = parse()
    LOG.info("training on %s: %d robots, %d steps, output %s", config.device, config.env.robots, config.steps,
             config.out)
    train(config, resume)


if __name__ == "__main__":
    main()
