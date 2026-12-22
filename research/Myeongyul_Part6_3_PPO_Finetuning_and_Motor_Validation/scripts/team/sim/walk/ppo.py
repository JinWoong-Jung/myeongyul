"""The learner: PPO with an actor that sees 52 numbers, a critic that sees 120, and the sagittal mirror copy of every
batch in the actor loss (PhoneBot paper, items 2, 21 to 23 of docs/research/paper_phonebot_rl_facts.md).

The paper gives no PPO settings. They are those the MuJoCo Playground uses for its humanoid joystick environments
with Brax PPO (docs/research/playground_joystick_facts.md): hidden layers 512, 256, 128 with swish for both
networks, a tanh-squashed normal policy whose standard deviation is softplus of a network output plus 0.001,
learning rate 3e-4 (Adam), discount 0.97, GAE lambda 0.95, clip 0.2, entropy cost 0.005, value loss
0.25 * squared error, advantages normalised per minibatch, gradient norm clipped at 1, observations normalised by
running statistics, 20 steps per robot and update, 4 passes over each batch, whole robots' 20-step pieces as
minibatches. A minibatch whose loss is not finite is skipped and counted ("skipped" in the progress file; the
losses of an update are means over the minibatches that were applied). The
generalised advantage estimate and the losses follow Brax's formulas, with a time-limit end masked
out and a fall ending the return.

Mirror (paper): the mirrored observation and action of every sample enter the actor loss with the sample's own
advantage; the value loss uses the real samples only. The mirrored sample also keeps the sample's own old
log-probability (the usual form of this augmentation: a policy that is left-right symmetric gives both the same
probability). A trial run that instead took the old log-probability of the mirrored sample from the current policy
broke down: once the policy was slightly asymmetric the mirrored actions lay many standard deviations out, their
probability ratios reached the overflow guard and the actor loss rose to 1e6.

ASSUMED for this robot:
  * the policy starts with a standard deviation of 0.15 rad and a mean near zero (the home pose). With Brax's start
    (about 0.7) the torque terms of the paper's reward hide every other term at the beginning;
  * the standard deviation never goes below 0.05 rad (Brax: 0.001). The torque terms reward a quiet policy so much
    that without this floor the deviation fell to 0.007 rad within 1.4 million steps of a trial run, exploration
    stopped and the probability ratios of PPO overflowed;
  * the learning rate follows the size of the policy change (Brax's optional schedule, which Playground leaves
    off): after each minibatch it is divided by 1.5 when the divergence between the collecting policy and the
    current one is above twice DESIRED_KL and multiplied by 1.5 when it is below half of it, inside
    LEARNING_RATE_RANGE. With the fixed 3e-4 a trial run changed a third of the action probabilities by more than
    a factor e in one update once the deviation was near 0.06 rad, and the policy fell apart every few updates;
  * the logarithm of the probability ratio is limited to +-LOG_RATIO_LIMIT before the exponential (a guard against
    overflow, far outside the clip range);
  * the number of robots per batch is set by the CPU (1024 instead of 8192); minibatches keep Brax's size.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from sim.walk import mirror, sense

ACTIONS = mirror.JOINTS
LOG_2PI = math.log(2.0 * math.pi)
LOG_2 = math.log(2.0)
LOG_RATIO_LIMIT = 5.0
LEARNING_RATE_RANGE = (1e-5, 1e-3)
LEARNING_RATE_STEP = 1.5
LOSS_PARTS = ("policy_loss", "value_loss", "entropy", "std", "kl")


@dataclass(frozen=True)
class PPOConfig:
    hidden: tuple[int, ...] = (512, 256, 128)
    learning_rate: float = 3e-4                      # the start; see desired_kl
    desired_kl: float = 0.01
    discount: float = 0.97
    gae_lambda: float = 0.95
    clip: float = 0.2
    entropy_cost: float = 0.005
    value_cost: float = 0.25
    max_grad_norm: float = 1.0
    unroll: int = 20
    minibatches: int = 4
    epochs: int = 4
    initial_std: float = 0.15
    min_std: float = 0.05
    final_layer_scale: float = 0.01
    mirror: bool = True


@dataclass(frozen=True)
class Batch:
    """One collected batch (tensors, time first then robots)."""
    actor_obs: torch.Tensor        # (T, N, 52)
    critic_obs: torch.Tensor       # (T + 1, N, 120): the last row is the observation after the batch
    raw_action: torch.Tensor       # (T, N, 13) before tanh
    log_prob: torch.Tensor         # (T, N)
    reward: torch.Tensor
    terminated: torch.Tensor       # (T, N) 1.0 where the robot fell in that step
    truncated: torch.Tensor        # (T, N) 1.0 where the time limit ended the episode


class Normalizer(nn.Module):
    """Running mean and variance of observations."""

    def __init__(self, size: int) -> None:
        super().__init__()
        self.register_buffer("count", torch.zeros((), dtype=torch.float64))
        self.register_buffer("mean", torch.zeros(size, dtype=torch.float64))
        self.register_buffer("square", torch.ones(size, dtype=torch.float64))

    @torch.no_grad()
    def update(self, values: torch.Tensor) -> None:
        flat = values.reshape(-1, values.shape[-1]).double()
        total = self.count + flat.shape[0]
        self.mean.copy_((self.mean * self.count + flat.sum(0)) / total)
        self.square.copy_((self.square * self.count + (flat ** 2).sum(0)) / total)
        self.count.copy_(total)

    def forward(self, values: torch.Tensor) -> torch.Tensor:
        std = torch.sqrt(torch.clamp(self.square - self.mean ** 2, min=1e-8))
        return (values - self.mean.float()) / std.float()


def _mlp(inputs: int, hidden: tuple[int, ...], outputs: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    for size in hidden:
        layers += [nn.Linear(inputs, size), nn.SiLU()]
        inputs = size
    return nn.Sequential(*layers, nn.Linear(inputs, outputs))


class Actor(nn.Module):
    """Normalised observation -> mean and standard deviation of the action before tanh."""

    def __init__(self, config: PPOConfig) -> None:
        super().__init__()
        self.net = _mlp(sense.ACTOR_SIZE, config.hidden, 2 * ACTIONS)
        self.min_std = config.min_std
        last = self.net[-1]
        with torch.no_grad():
            last.weight.mul_(config.final_layer_scale)
            last.bias.zero_()
            last.bias[ACTIONS:] = math.log(math.expm1(config.initial_std - config.min_std))

    def forward(self, observation: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        loc, raw = self.net(observation).split(ACTIONS, dim=-1)
        return loc, F.softplus(raw) + self.min_std


def _squash_correction(raw_action: torch.Tensor) -> torch.Tensor:
    """log |d tanh(u) / du| per element."""
    return 2.0 * (LOG_2 - raw_action - F.softplus(-2.0 * raw_action))


def log_prob(loc: torch.Tensor, std: torch.Tensor, raw_action: torch.Tensor) -> torch.Tensor:
    """Log-density of tanh(raw_action) under the squashed normal, summed over the action."""
    normal = -0.5 * ((raw_action - loc) / std) ** 2 - 0.5 * LOG_2PI - torch.log(std)
    return (normal - _squash_correction(raw_action)).sum(-1)


def entropy(loc: torch.Tensor, std: torch.Tensor, noise: torch.Tensor) -> torch.Tensor:
    """Entropy estimate of the squashed normal with one sample for the tanh term (as Brax does)."""
    return (0.5 + 0.5 * LOG_2PI + torch.log(std) + _squash_correction(loc + std * noise)).sum(-1)


def gae(reward: torch.Tensor, values: torch.Tensor, terminated: torch.Tensor, truncated: torch.Tensor,
        discount: float, lam: float) -> tuple[torch.Tensor, torch.Tensor]:
    """(value targets, advantages), both (T, N), from rewards (T, N) and values (T + 1, N) (Brax's formulas)."""
    alive, counted = 1.0 - terminated, 1.0 - truncated
    delta = (reward + discount * alive * values[1:] - values[:-1]) * counted
    carried = torch.zeros_like(values[0])
    rows = []
    for step in range(reward.shape[0] - 1, -1, -1):
        carried = delta[step] + discount * lam * alive[step] * counted[step] * carried
        rows.append(carried)
    targets = torch.stack(rows[::-1]) + values[:-1]
    following = torch.cat((targets[1:], values[-1:]))
    advantages = (reward + discount * alive * following - values[:-1]) * counted
    return targets, advantages


class Learner:
    """Actor, critic, their normalisers and the optimiser."""

    def __init__(self, config: PPOConfig = PPOConfig(), device: str = "cpu", seed: int = 0) -> None:
        torch.manual_seed(seed)
        self.config, self.device = config, torch.device(device)
        self.actor = Actor(config).to(self.device)
        self.critic = _mlp(sense.CRITIC_SIZE, config.hidden, 1).to(self.device)
        self.actor_norm = Normalizer(sense.ACTOR_SIZE).to(self.device)
        self.critic_norm = Normalizer(sense.CRITIC_SIZE).to(self.device)
        self.optimizer = torch.optim.Adam([*self.actor.parameters(), *self.critic.parameters()],
                                          lr=config.learning_rate)
        self.seed = seed
        self._generator = torch.Generator(device=self.device).manual_seed(seed)
        tensor = lambda values, kind: torch.as_tensor(values, dtype=kind, device=self.device)  # noqa: E731
        self._obs_order, self._obs_sign = (tensor(mirror.OBSERVATION_ORDER, torch.long),
                                           tensor(mirror.OBSERVATION_SIGN, torch.float32))
        self._act_order, self._act_sign = (tensor(mirror.JOINT_ORDER, torch.long),
                                           tensor(mirror.JOINT_SIGN, torch.float32))

    def tensor(self, values: np.ndarray) -> torch.Tensor:
        return torch.as_tensor(values, dtype=torch.float32, device=self.device)

    def _noise(self, like: torch.Tensor) -> torch.Tensor:
        return torch.randn(like.shape, generator=self._generator, device=self.device)

    def mirror_observation(self, observation: torch.Tensor) -> torch.Tensor:
        return observation[..., self._obs_order] * self._obs_sign

    def mirror_action(self, action: torch.Tensor) -> torch.Tensor:
        return action[..., self._act_order] * self._act_sign

    @torch.no_grad()
    def act(self, observation: np.ndarray) -> tuple[np.ndarray, torch.Tensor, torch.Tensor]:
        """Sample: (action for the robots, action before tanh, its log-probability)."""
        loc, std = self.actor(self.actor_norm(self.tensor(observation)))
        raw = loc + std * self._noise(loc)
        return torch.tanh(raw).cpu().numpy().astype(float), raw, log_prob(loc, std, raw)

    @torch.no_grad()
    def act_mean(self, observation: np.ndarray) -> np.ndarray:
        """The action without exploration noise."""
        loc, _ = self.actor(self.actor_norm(self.tensor(observation)))
        return torch.tanh(loc).cpu().numpy().astype(float)

    def update(self, batch: Batch) -> dict[str, float]:
        """One PPO update on a collected batch; mean losses over its minibatches."""
        config = self.config
        mirrored = self.mirror_observation(batch.actor_obs) if config.mirror else None
        self.actor_norm.update(batch.actor_obs if mirrored is None else torch.cat((batch.actor_obs, mirrored)))
        self.critic_norm.update(batch.critic_obs[:-1])
        sums: dict[str, float] = {name: 0.0 for name in LOSS_PARTS}
        applied, skipped = 0, 0
        robots = batch.reward.shape[1]
        for _ in range(config.epochs):
            order = torch.randperm(robots, generator=self._generator, device=self.device)
            for rows in order.tensor_split(config.minibatches):
                loss, parts = self._loss(batch, rows)
                if not torch.isfinite(loss):
                    skipped += 1
                    continue
                applied += 1
                self._adapt_learning_rate(float(parts["kl"]))
                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_([*self.actor.parameters(), *self.critic.parameters()], config.max_grad_norm)
                self.optimizer.step()
                for name, value in parts.items():
                    sums[name] += float(value)
        means = {name: value / applied if applied else float("nan") for name, value in sums.items()}
        return {**means, "skipped": float(skipped), "learning_rate": self.learning_rate}

    @property
    def learning_rate(self) -> float:
        return float(self.optimizer.param_groups[0]["lr"])

    def _adapt_learning_rate(self, divergence: float) -> None:
        """Smaller steps after a large policy change, larger ones after a small change (module text)."""
        rate, wanted = self.learning_rate, self.config.desired_kl
        if divergence > 2.0 * wanted:
            rate = max(LEARNING_RATE_RANGE[0], rate / LEARNING_RATE_STEP)
        elif 0.0 < divergence < 0.5 * wanted:
            rate = min(LEARNING_RATE_RANGE[1], rate * LEARNING_RATE_STEP)
        for group in self.optimizer.param_groups:
            group["lr"] = rate

    def _surrogate(self, observation: torch.Tensor, raw_action: torch.Tensor, old_log_prob: torch.Tensor,
                   advantage: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        loc, std = self.actor(self.actor_norm(observation))
        new_log_prob = log_prob(loc, std, raw_action)
        ratio = torch.exp(torch.clamp(new_log_prob - old_log_prob, -LOG_RATIO_LIMIT, LOG_RATIO_LIMIT))
        clipped = torch.clamp(ratio, 1.0 - self.config.clip, 1.0 + self.config.clip)
        return torch.minimum(ratio * advantage, clipped * advantage), new_log_prob, loc, std

    def _loss(self, batch: Batch, rows: torch.Tensor) -> tuple[torch.Tensor, dict[str, torch.Tensor]]:
        config = self.config
        values = self.critic(self.critic_norm(batch.critic_obs[:, rows])).squeeze(-1)
        with torch.no_grad():
            targets, advantage = gae(batch.reward[:, rows], values, batch.terminated[:, rows],
                                     batch.truncated[:, rows], config.discount, config.gae_lambda)
            advantage = (advantage - advantage.mean()) / (advantage.std() + 1e-8)
        gain, new_log_prob, loc, std = self._surrogate(batch.actor_obs[:, rows], batch.raw_action[:, rows],
                                                       batch.log_prob[:, rows], advantage)
        if config.mirror:
            twin, *_ = self._surrogate(self.mirror_observation(batch.actor_obs[:, rows]),
                                       self.mirror_action(batch.raw_action[:, rows]), batch.log_prob[:, rows],
                                       advantage)
            gain = torch.cat((gain, twin))
        policy_loss = -gain.mean()
        value_loss = config.value_cost * ((targets - values[:-1]) ** 2).mean()
        spread = entropy(loc, std, self._noise(loc)).mean()
        loss = policy_loss + value_loss - config.entropy_cost * spread
        with torch.no_grad():
            parts = {"policy_loss": policy_loss, "value_loss": value_loss, "entropy": spread, "std": std.mean(),
                     "kl": (batch.log_prob[:, rows] - new_log_prob).mean()}
        return loss, parts

    def state(self) -> dict:
        """Everything needed to continue or to run the policy."""
        return {"actor": self.actor.state_dict(), "critic": self.critic.state_dict(),
                "actor_norm": self.actor_norm.state_dict(), "critic_norm": self.critic_norm.state_dict(),
                "optimizer": self.optimizer.state_dict()}

    def load_state(self, state: dict) -> None:
        self.actor.load_state_dict(state["actor"])
        self.critic.load_state_dict(state["critic"])
        self.actor_norm.load_state_dict(state["actor_norm"])
        self.critic_norm.load_state_dict(state["critic_norm"])
        self.optimizer.load_state_dict(state["optimizer"])
