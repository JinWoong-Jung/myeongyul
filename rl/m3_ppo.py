"""Independent PPO actor and critic for M3. No legacy policy imports."""

import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from simulator.m3_env import (
    ACTOR_SCALE,
    CRITIC_SCALE,
    ACTION_SIZE,
    MIRROR_ORDER,
    MIRROR_SIGN,
)


def mlp(inputs, outputs):
    layers = []
    for hidden in (512, 256, 128):
        layers.extend((nn.Linear(inputs, hidden), nn.SiLU()))
        inputs = hidden
    layers.append(nn.Linear(inputs, outputs))
    return nn.Sequential(*layers)


class Actor(nn.Module):
    def __init__(self, min_std=0.05, max_std=0.7):
        super().__init__()
        self.min_log_std = math.log(min_std)
        self.max_log_std = math.log(max_std)
        self.register_buffer("scale", torch.tensor(ACTOR_SCALE))
        self.net = mlp(len(ACTOR_SCALE), ACTION_SIZE)
        self.log_std = nn.Parameter(torch.full((ACTION_SIZE,), math.log(0.20)))
        with torch.no_grad():
            self.net[-1].weight.mul_(0.01)
            self.net[-1].bias.zero_()

    def location(self, obs):
        return self.net((obs / self.scale).clamp(-10, 10))

    def forward(self, obs):
        return torch.tanh(self.location(obs))

    def distribution(self, obs):
        loc = self.location(obs)
        std = self.log_std.clamp(self.min_log_std, self.max_log_std).exp()
        return loc, std.expand_as(loc)


class Critic(nn.Module):
    def __init__(self):
        super().__init__()
        self.register_buffer("scale", torch.tensor(CRITIC_SCALE))
        self.net = mlp(len(CRITIC_SCALE), 1)

    def forward(self, obs):
        return self.net((obs / self.scale).clamp(-10, 10)).squeeze(-1)


def log_prob(loc, std, raw):
    normal = (
        -0.5 * ((raw - loc) / std).square() - std.log() - 0.5 * math.log(2 * math.pi)
    )
    correction = 2 * (math.log(2) - raw - F.softplus(-2 * raw))
    return (normal - correction).sum(-1)


class PPO:
    def __init__(self, config, device):
        self.config = config
        self.device = torch.device(device)
        torch.manual_seed(config["seed"])
        self.actor = Actor(
            config.get("min_action_std", 0.05), config.get("max_action_std", 0.7)
        ).to(self.device)
        self.critic = Critic().to(self.device)
        self.optimizer = torch.optim.Adam(
            [*self.actor.parameters(), *self.critic.parameters()],
            lr=config["learning_rate"],
        )
        self.generator = torch.Generator(device=self.device).manual_seed(
            config["seed"] + 1
        )
        self.order = torch.tensor(MIRROR_ORDER, device=self.device)
        self.sign = torch.tensor(MIRROR_SIGN, device=self.device)
        self.joint_order = self.order[9:22] - 9
        self.joint_sign = self.sign[9:22]

    def tensor(self, x):
        return torch.as_tensor(x, dtype=torch.float32, device=self.device)

    @torch.no_grad()
    def sample(self, obs):
        loc, std = self.actor.distribution(self.tensor(obs))
        noise = torch.randn(loc.shape, device=self.device, generator=self.generator)
        # Optional near-deterministic rollouts (config "low_noise_env_fraction" f and
        # "low_noise_scale" s, default off): the first round(f * n) environments act with the
        # exploration noise scaled by s, so deterministic-like restarts (how the robot is
        # evaluated and deployed) produce returns. Same random stream as without the option.
        fraction = float(self.config.get("low_noise_env_fraction", 0.0))
        # A curriculum stage may override it (stage key "low_noise_env_fraction"): from the
        # first step it stopped scratch runs from discovering stepping (both seeds stood still),
        # so it belongs to the robust stage only.
        if getattr(self, "stage_low_noise", None) is not None:
            fraction = float(self.stage_low_noise)
        if fraction:
            k = int(round(fraction * len(noise)))
            noise[:k] *= float(self.config.get("low_noise_scale", 0.3))
        raw = loc + std * noise
        return torch.tanh(raw).cpu().numpy(), raw, log_prob(loc, std, raw), loc, std

    def rollout(self, env):
        obs, critic = env.observations()
        buf = {
            k: []
            for k in (
                "obs",
                "critic",
                "raw",
                "logp",
                "loc",
                "std",
                "value",
                "next_value",
                "reward",
                "terminal",
                "done",
            )
        }
        returns = []
        lengths = []
        falls = 0
        rewards = {}
        completed = 0
        goal_totals = {}
        for _ in range(self.config["rollout_steps"]):
            action, raw, lp, loc, std = self.sample(obs)
            with torch.no_grad():
                value = self.critic(self.tensor(critic))
            next_obs, reward, terminal, timeout, final, info = env.step(action)
            with torch.no_grad():
                next_value = self.critic(self.tensor(final[1]))
            done = terminal | timeout
            for key, val in zip(
                buf,
                (
                    self.tensor(obs),
                    self.tensor(critic),
                    raw,
                    lp,
                    loc,
                    std,
                    value,
                    next_value,
                    self.tensor(reward),
                    self.tensor(terminal),
                    self.tensor(done),
                ),
            ):
                buf[key].append(val)
            obs, critic = next_obs
            falls += int(terminal.sum())
            completed += int((timeout & ~terminal).sum())
            returns.extend(info["returns"][done].tolist())
            lengths.extend(info["age"][done].tolist())
            for k, v in info["terms"].items():
                rewards[k] = rewards.get(k, 0) + float(v.sum())
            for goal in np.unique(info["goal"]):
                mask = info["goal"] == goal
                moving = mask & (info["command"] > 0.04)
                totals = goal_totals.setdefault(
                    float(goal),
                    dict(
                        transitions=0,
                        speed=0.0,
                        command=0.0,
                        active_steps=0,
                        active_speed=0.0,
                        error=0.0,
                        reward=0.0,
                        failed=0,
                        completed=0,
                        landings=0,
                        saturation=0.0,
                    ),
                )
                totals["transitions"] += int(mask.sum())
                totals["speed"] += float(info["speed"][mask].sum())
                totals["command"] += float(info["command"][mask].sum())
                totals["active_steps"] += int(moving.sum())
                totals["active_speed"] += float(info["speed"][moving].sum())
                totals["error"] += float(
                    np.abs(info["speed"][moving] - info["command"][moving]).sum()
                )
                totals["reward"] += float(reward[mask].sum())
                totals["failed"] += int((terminal & mask).sum())
                totals["completed"] += int((timeout & ~terminal & mask).sum())
                totals["landings"] += int(info["alternating_landing"][mask].sum())
                totals["saturation"] += float(info["saturation"][mask].max(1).sum())
        batch = {k: torch.stack(v) for k, v in buf.items()}
        n = env.n * self.config["rollout_steps"]
        stats = {
            "transitions": n,
            "falls": falls,
            "completed_episodes": completed,
            "episode_return": sum(returns) / len(returns) if returns else None,
            "episode_length_s": 0.02 * sum(lengths) / len(lengths) if lengths else None,
            "reward_per_transition": float(batch["reward"].mean()),
            **{f"reward_{k}": v / n for k, v in rewards.items()},
        }
        goals = []
        for goal, t in sorted(goal_totals.items()):
            count, active = t["transitions"], t["active_steps"]
            row = dict(
                goal_m_s=goal,
                transitions=count,
                transition_share=count / n,
                mean_speed_m_s=t["speed"] / count,
                mean_command_m_s=t["command"] / count,
                active_steps=active,
                active_speed_m_s=t["active_speed"] / active if active else None,
                active_error_m_s=t["error"] / active if active else None,
                mean_reward=t["reward"] / count,
                failed_episodes=t["failed"],
                completed_episodes=t["completed"],
                alternating_landings=t["landings"],
                mean_max_saturation_pct=100 * t["saturation"] / count,
            )
            goals.append(row)
            prefix = f"goal_{round(goal * 100):03d}"
            for k, value in row.items():
                if k != "goal_m_s" and value is not None:
                    stats[f"{prefix}_{k}"] = value
        stats["goal_stats"] = goals
        return batch, stats

    def update(self, batch):
        c = self.config
        # Optional critic warm-up (config "critic_warmup_updates", default 0): the first N
        # updates of a run train only the critic. A fine-tune that starts from an averaged actor
        # or under changed rewards has a critic that does not match, and its first policy
        # gradients pushed every such fine-tune off the 0.40 m/s / weak-drive margins.
        self.update_count = getattr(self, "update_count", 0) + 1
        warmup = self.update_count <= int(c.get("critic_warmup_updates", 0))
        with torch.no_grad():
            adv = torch.zeros_like(batch["reward"])
            carry = torch.zeros_like(adv[0])
            for i in reversed(range(len(adv))):
                delta = (
                    batch["reward"][i]
                    + c["discount"]
                    * (1 - batch["terminal"][i])
                    * batch["next_value"][i]
                    - batch["value"][i]
                )
                carry = (
                    delta
                    + c["discount"] * c["gae_lambda"] * (1 - batch["done"][i]) * carry
                )
                adv[i] = carry
            target = (adv + batch["value"]).flatten()
            adv = adv.flatten()
            adv = (adv - adv.mean()) / (adv.std(unbiased=False) + 1e-8)
            flat = {k: v.flatten(0, 1) for k, v in batch.items()}
        sums = []
        stop = False
        for _ in range(c["epochs"]):
            for idx in torch.randperm(
                len(adv), device=self.device, generator=self.generator
            ).tensor_split(c["minibatches"]):
                obs = flat["obs"][idx]
                loc, std = self.actor.distribution(obs)
                old_loc, old_std = flat["loc"][idx], flat["std"][idx]
                kl = (
                    (
                        torch.log(std / old_std)
                        + (old_std.square() + (old_loc - loc).square())
                        / (2 * std.square())
                        - 0.5
                    )
                    .sum(-1)
                    .mean()
                )
                if kl.detach() > c["target_kl"] * 2 and sums:
                    stop = True
                    break
                raw = flat["raw"][idx]
                lp = log_prob(loc, std, raw)
                ratio = (lp - flat["logp"][idx]).clamp(-5, 5).exp()
                policy = -torch.minimum(
                    ratio * adv[idx],
                    ratio.clamp(1 - c["clip"], 1 + c["clip"]) * adv[idx],
                ).mean()
                value = self.critic(flat["critic"][idx])
                value_loss = 0.5 * F.mse_loss(value, target[idx])
                noise = torch.randn(
                    loc.shape, device=self.device, generator=self.generator
                )
                entropy = -log_prob(loc, std, loc + std * noise).mean()
                # Soft equivariance: mirror the mean action and compare with the policy on mirrored sensors.
                # PPO itself uses samples and likelihoods from the actual M3 environment.
                mirrored = self.actor(obs[:, self.order] * self.sign)
                expected = torch.tanh(loc)[:, self.joint_order] * self.joint_sign
                mirror = F.mse_loss(mirrored, expected)
                loss = (
                    policy
                    + c["value_cost"] * value_loss
                    - c["entropy_cost"] * entropy
                    + c["mirror_weight"] * mirror
                )
                if warmup:
                    loss = c["value_cost"] * value_loss
                if not torch.isfinite(loss):
                    raise RuntimeError("Nonfinite PPO loss")
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(
                    [*self.actor.parameters(), *self.critic.parameters()],
                    c["max_grad_norm"],
                    error_if_nonfinite=True,
                )
                self.optimizer.step()
                sums.append(
                    [
                        float(x.detach())
                        for x in (loss, policy, value_loss, entropy, mirror, kl)
                    ]
                )
            if stop:
                break
        if not sums:
            raise RuntimeError("No optimizer update")
        with torch.no_grad():
            loc, std = self.actor.distribution(flat["obs"])
            old_loc, old_std = flat["loc"], flat["std"]
            final_kl = float(
                (
                    torch.log(std / old_std)
                    + (old_std.square() + (old_loc - loc).square()) / (2 * std.square())
                    - 0.5
                )
                .sum(-1)
                .mean()
            )
        lr = self.optimizer.param_groups[0]["lr"]
        if warmup:
            pass  # the actor did not move; keep the learning rate
        elif final_kl > 2 * c["target_kl"]:
            lr = max(c["min_lr"], lr / 1.5)
        elif final_kl < c["target_kl"] / 2:
            lr = min(c["max_lr"], lr * 1.5)
        for group in self.optimizer.param_groups:
            group["lr"] = lr
        result = dict(
            zip(
                (
                    "loss",
                    "policy_loss",
                    "value_loss",
                    "entropy",
                    "mirror_loss",
                    "kl_minibatch",
                ),
                torch.tensor(sums).mean(0).tolist(),
            )
        )
        return dict(
            result,
            kl=final_kl,
            learning_rate=lr,
            optimizer_steps=len(sums),
            early_stop=stop,
        )
