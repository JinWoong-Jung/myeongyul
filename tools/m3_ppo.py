"""Train or evaluate M3 PPO using the archived phase 6-0 plant and controller."""
import argparse
import dataclasses
import hashlib
import json
import math
from pathlib import Path
import sys
import time
try:
    import resource
except ImportError:  # Windows execution uses the original worker path.
    resource = None

import numpy as np
import torch

from m3_environment import collect, connect, evaluation_driver

SCHEMA = "myeongyul-m3-ppo-1"
REWARD_KEYS = {"tracking", "upright", "lateral", "action_rate", "saturation", "mechanical_work",
               "high_grf", "collision", "termination", "tracking_sigma_m_s", "grf_threshold_bw"}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def isolated_fingerprint(target, team):
    roots = [target / "Source", target / "Inputs", target / "Configs", target / "Models",
             team / "sim/walk"]
    suffixes = {".py", ".cpp", ".h", ".cmd", ".json", ".csv", ".xml", ".npz", ".pt", ".obj", ".stl"}
    files = [p for root in roots for p in root.rglob("*") if p.is_file() and p.suffix.lower() in suffixes]
    files += [Path(__file__), Path(__file__).with_name("m3_environment.py")]
    data = sorted((str(p.relative_to(target)) if p.is_relative_to(target) else p.name, digest(p))
                  for p in files)
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def validate_config(config, study):
    for key in ("seed", "episode_steps", "environments", "threads", "epochs", "minibatches"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    if config["method"] not in ("D2", "F3") or type(config["adapt_actor_normalization"]) is not bool:
        raise ValueError("Use D2/F3 and a boolean normalization setting.")
    if config["episode_steps"] < 200 or config["episode_steps"] % 50:
        raise ValueError("episode_steps must be >=200 and divisible by 50.")
    reward = config["reward"]
    if (set(reward) != REWARD_KEYS or any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
                                       for v in reward.values()) or not reward["tracking_sigma_m_s"] > 0):
        raise ValueError("Reward values must be finite and nonnegative; tracking sigma must be positive.")
    if not 0 < config["learning_rate"] <= .001:
        raise ValueError("learning_rate must be in (0, 0.001].")
    stages = config["curriculum"]
    bounds = [stage["from_update"] for stage in stages]
    profiles = set(study.settings["profiles"]) - {"asym"} | {"low_voltage", "weak_drive"}
    if (not bounds or bounds[0] != 0 or sorted(set(bounds)) != bounds or
            any(type(item) is not int for item in bounds)):
        raise ValueError("Curriculum must start at update 0 and be strictly increasing.")
    for stage in stages:
        if (not stage["speeds"] or not set(stage["speeds"]) <= {.2, .35, .4}
                or not stage["profiles"] or not set(stage["profiles"]) <= profiles):
            raise ValueError("Curriculum includes an unsupported speed or profile.")


def ppo_update(ppo, learner, batch, config, update_actor_norm):
    """PPO on valid timesteps only, with an explicit finite episode horizon."""
    obs, critic = batch["obs"], batch["critic"]
    valid, ended, reward = batch["valid"], batch["end"], batch["reward"]
    cfg = learner.config
    with torch.no_grad():
        values = learner.critic(learner.critic_norm(critic)).squeeze(-1)
        gae = torch.zeros_like(reward)
        carried = torch.zeros_like(reward[0])
        for tick in reversed(range(len(reward))):
            if tick + 1 == len(reward):
                next_value = torch.zeros_like(carried)
                continuing = torch.zeros_like(ended[tick])
            else:
                continuing = valid[tick + 1] & ~ended[tick]
                next_value = values[tick + 1]
            delta = reward[tick] + cfg.discount * continuing * next_value - values[tick]
            carried = torch.where(valid[tick], delta + cfg.discount * cfg.gae_lambda * continuing * carried, 0.)
            gae[tick] = carried
        targets = (gae + values)[valid]
        advantage = gae[valid]
        advantage = (advantage - advantage.mean()) / (advantage.std(unbiased=False) + 1.e-8)
        actor_obs, critic_obs = obs[valid], critic[valid]
        raw, old = batch["raw"][valid], batch["logp"][valid]
    losses = []
    for _ in range(config["epochs"]):
        order = torch.randperm(len(targets), generator=learner._generator)
        for rows in order.tensor_split(min(len(order), config["minibatches"])):
            gain, lp, loc, std = learner._surrogate(actor_obs[rows], raw[rows], old[rows], advantage[rows])
            value = learner.critic(learner.critic_norm(critic_obs[rows])).squeeze(-1)
            spread = ppo.entropy(loc, std, learner._noise(loc)).mean()
            policy_loss = -gain.mean()
            value_loss = .5 * torch.square(value - targets[rows]).mean()
            loss = policy_loss + cfg.value_cost * value_loss - cfg.entropy_cost * spread
            if not torch.isfinite(loss):
                raise RuntimeError("Nonfinite PPO loss")
            learner.optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([*learner.actor.parameters(), *learner.critic.parameters()],
                                           cfg.max_grad_norm, error_if_nonfinite=True)
            learner.optimizer.step()
            losses.append([float(item.detach()) for item in (loss, policy_loss, value_loss, spread,
                           (old[rows] - lp).mean())])
    # Hold normalization fixed across collection and all epochs of the same update.
    learner.critic_norm.update(critic_obs)
    if update_actor_norm:
        learner.actor_norm.update(actor_obs)
    return dict(zip(("loss", "policy_loss", "value_loss", "entropy", "approx_kl"),
                    map(float, np.mean(losses, axis=0))))


def init_learner(ppo, config, target, source):
    report = {"mode": "scratch", "actor": "new", "critic": "new", "actor_norm": "new",
              "critic_norm": "new", "optimizer": "new", "environment": "M3 reset"}
    settings = ppo.PPOConfig(mirror=False, learning_rate=config["learning_rate"], entropy_cost=.001)
    if source is None:
        return ppo.Learner(settings, seed=config["seed"]), report
    expected = json.loads((target / "Inputs/control.json").read_text(encoding="utf-8"))["checkpoint"]
    if digest(source) != expected:
        raise ValueError("Only the published pathB_5000k checkpoint is verified for K210 transfer.")
    previous = torch.load(source, map_location="cpu", weights_only=False)
    settings = dataclasses.replace(ppo.PPOConfig(**previous["ppo"]), mirror=False,
                                   learning_rate=config["learning_rate"])
    learner = ppo.Learner(settings, seed=config["seed"])
    learner.actor.load_state_dict(previous["actor"], strict=True)
    learner.actor_norm.load_state_dict(previous["actor_norm"], strict=True)
    frozen = torch.jit.load(str(target / "Inputs/pathB_5000k_actor.pt"), map_location="cpu").eval()
    obs = torch.tensor(previous["obs"][0], dtype=torch.float32)
    if obs.shape != (100, 52):
        raise ValueError("Unexpected source actor observation contract")
    with torch.inference_mode():
        expected_action = frozen(obs)
        actual = learner.act_mean(obs.numpy())
        error = float(np.max(np.abs(expected_action.numpy() - actual)))
    if tuple(expected_action.shape) != (100, 13) or not np.isfinite(error) or error > 1.e-6:
        raise ValueError("Transferred Actor/normalizer differs from the M3 deployment actor")
    report.update(mode="k210_transfer", actor="copied", actor_norm="copied", source_sha256=digest(source),
                  jit_parity_max_abs=error, source_optimizer_entries=len(previous["optimizer"]["state"]),
                  actor_norm_samples=int(learner.actor_norm.count))
    return learner, report


def save_checkpoint(path, payload):
    temporary = path.with_suffix(".tmp")
    torch.save(payload, temporary)
    temporary.replace(path)


def export(learner, path):
    class Actor(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.norm, self.actor = learner.actor_norm, learner.actor

        def forward(self, observation):
            return torch.tanh(self.actor(self.norm(observation))[0])

    sample = torch.zeros(2, 52)
    actor = torch.jit.trace(Actor().eval(), sample)
    with torch.inference_mode():
        if not np.allclose(actor(sample).numpy(), learner.act_mean(sample.numpy()), atol=1.e-7):
            raise RuntimeError("TorchScript export mismatch")
    temporary = path.with_suffix(".tmp")
    actor.save(str(temporary))
    temporary.replace(path)


def train(args, study, ppo):
    config = json.loads(args.config.read_text(encoding="utf-8"))
    validate_config(config, study)
    study.os.environ["P4_THREADS"] = str(config["threads"])
    identity = isolated_fingerprint(args.target, args.team)
    out = args.target.parent / "M3_PPO"
    path = out / "checkpoint.pt"
    if args.resume:
        saved = torch.load(path, map_location="cpu", weights_only=True)
        if saved.get("schema") != SCHEMA or saved["config"] != config or saved["fingerprint"] != identity:
            raise ValueError("Resume requires the same M3 model, research source and training config.")
        learner = ppo.Learner(ppo.PPOConfig(**saved["ppo"]), seed=config["seed"])
        learner.load_state(saved)
        learner._generator.set_state(saved["generator"])
        history = saved["history"]
        transfer = saved["initialization"]
    else:
        if out.exists():
            raise ValueError("A training run already exists in this work directory.")
        learner, transfer = init_learner(ppo, config, args.target, args.from_k210)
        history = []
        out.mkdir()
    if args.updates <= len(history):
        raise ValueError("--updates is the total target and must exceed completed updates.")
    actor_updates = transfer["mode"] == "scratch" or config["adapt_actor_normalization"]
    for update in range(len(history), args.updates):
        wall_start = time.perf_counter()
        cpu_start = time.process_time()
        simulation_start = time.perf_counter()
        batch, stats = collect(study, learner, config, update)
        simulation_seconds = time.perf_counter() - simulation_start
        ppo_start = time.perf_counter()
        stats.update(ppo_update(ppo, learner, batch, config, actor_updates))
        ppo_update_seconds = time.perf_counter() - ppo_start
        training_seconds = time.perf_counter() - wall_start
        cpu_seconds = time.process_time() - cpu_start
        stats.update(update=update + 1, actor_norm_samples=int(learner.actor_norm.count),
                     critic_norm_samples=int(learner.critic_norm.count),
                     simulation_seconds=simulation_seconds,
                     ppo_update_seconds=ppo_update_seconds,
                     training_seconds=training_seconds,
                     transitions_per_second=stats["transitions"] / max(simulation_seconds, 1e-9),
                     process_cpu_seconds=cpu_seconds,
                     process_cpu_percent=100 * cpu_seconds / max(training_seconds, 1e-9),
                     peak_rss_mb=(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss /
                                  (1024 * 1024 if sys.platform == "darwin" else 1024))
                     if resource is not None else None)
        history.append(stats)
        save_checkpoint(path, {
            "schema": SCHEMA, "config": config, "fingerprint": identity, "initialization": transfer,
            "ppo": dataclasses.asdict(learner.config), "generator": learner._generator.get_state(),
            "history": history, **learner.state(),
        })
        print(json.dumps(stats), flush=True)
    export(learner, out / "actor.jit")
    (out / "training.json").write_text(json.dumps({"initialization": transfer, "history": history}, indent=2),
                                      encoding="utf-8")
    evaluation_dir = out / "evaluations" / f"update_{len(history):06d}"
    evaluation_args = argparse.Namespace(
        target=args.target, checkpoint=out / "actor.jit", speed=0.35, mode="std",
        method=config["method"], video=True,
    )
    evaluate(evaluation_args, study, output_dir=evaluation_dir)
    print(json.dumps({"post_training_evaluation": str(evaluation_dir), "video": "M3_gait.mp4"}), flush=True)


def evaluate(args, study, output_dir=None):
    from m3_worker import walk

    if args.checkpoint.suffix == ".jit":
        actor = torch.jit.load(str(args.checkpoint), map_location="cpu").eval()
    else:
        raise ValueError("Evaluation uses the actor.jit exported alongside checkpoint.pt.")

    @torch.inference_mode()
    def predict(obs):
        action = actor(torch.tensor(obs, dtype=torch.float32)).numpy().astype(float)
        if action.shape != (len(obs), 13) or not np.isfinite(action).all():
            raise RuntimeError("Invalid learned action")
        return action

    driver = evaluation_driver(study, predict)
    walk(args.target, args.speed, args.mode, args.method, args.video,
         driver=driver, output_dir=output_dir or args.output_dir)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("team", type=Path)
    subs = parser.add_subparsers(dest="operation", required=True)
    fit = subs.add_parser("train")
    fit.add_argument("--config", type=Path, required=True)
    fit.add_argument("--updates", type=int, required=True)
    source = fit.add_mutually_exclusive_group()
    source.add_argument("--resume", action="store_true")
    source.add_argument("--from-k210", type=Path)
    ev = subs.add_parser("eval")
    ev.add_argument("--checkpoint", type=Path, required=True)
    ev.add_argument("--speed", type=float, required=True)
    ev.add_argument("--mode", choices=("std", "cycle"), required=True)
    ev.add_argument("--method", choices=("D2", "F3"), required=True)
    ev.add_argument("--video", action="store_true")
    ev.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(1)
    study, ppo = connect(args.target, args.team)
    if args.operation == "train":
        train(args, study, ppo)
    else:
        evaluate(args, study)


if __name__ == "__main__":
    main()
