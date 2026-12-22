"""Tests of sim/walk/ppo.py and sim/walk/train.py: the pieces of PPO against hand numbers, the mirror tables, and a
short end-to-end training run."""
from __future__ import annotations

import csv
import dataclasses
import math
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from sim.walk import env as we, mirror, ppo, sense, train  # noqa: E402

SMALL = ppo.PPOConfig(hidden=(32, 32), unroll=5, minibatches=2, epochs=2)


def _tensor(values: object) -> "torch.Tensor":
    return torch.as_tensor(np.array(values, dtype=np.float32))


def test_gae_matches_a_hand_calculation_with_a_fall_and_a_time_limit() -> None:
    # Arrange: one robot, three steps; discount 0.5, lambda 0.5; values 1, 2, 3 and 4 after the batch
    reward, values = _tensor([[1.0], [1.0], [1.0]]), _tensor([[1.0], [2.0], [3.0], [4.0]])
    none = torch.zeros(3, 1)
    # Act
    targets, advantages = ppo.gae(reward, values, none, none, 0.5, 0.5)
    fell = ppo.gae(reward, values, _tensor([[0.0], [1.0], [0.0]]), none, 0.5, 0.5)
    timed = ppo.gae(reward, values, none, _tensor([[0.0], [1.0], [0.0]]), 0.5, 0.5)
    # Assert: delta = (1, 0.5, 0); carried backward with 0.25
    assert targets[:, 0].tolist() == pytest.approx([1.0 + 1.0 + 0.25 * 0.5, 2.0 + 0.5, 3.0])
    assert advantages[:, 0].tolist() == pytest.approx([1.0 + 0.5 * 2.5 - 1.0, 1.0 + 0.5 * 3.0 - 2.0, 0.0])
    assert fell[0][1, 0].item() == pytest.approx(2.0 - 1.0)                 # a fall ends the return: target r = 1
    assert fell[1][1, 0].item() == pytest.approx(1.0 - 2.0)
    assert timed[1][1, 0].item() == 0.0                                      # a time limit is left out
    assert timed[0][0, 0].item() == pytest.approx(1.0 + 1.0)                 # and nothing is carried across it


def test_log_prob_is_the_density_of_the_tanh_squashed_normal() -> None:
    generator = torch.Generator().manual_seed(0)
    loc, raw = torch.randn(6, 13, generator=generator), torch.randn(6, 13, generator=generator)
    std = torch.rand(6, 13, generator=generator) + 0.1
    base = torch.distributions.Normal(loc, std)
    expected = (base.log_prob(raw) - torch.log(1.0 - torch.tanh(raw) ** 2)).sum(-1)
    assert torch.allclose(ppo.log_prob(loc, std, raw), expected, atol=1e-4)


def test_entropy_is_the_normal_entropy_plus_the_squash_term() -> None:
    loc, std = torch.zeros(1, 13), torch.full((1, 13), 0.2)
    value = ppo.entropy(loc, std, torch.zeros(1, 13))                        # sample at the mean: slope of tanh 1
    assert value.item() == pytest.approx(13 * (0.5 + 0.5 * math.log(2.0 * math.pi) + math.log(0.2)), abs=1e-4)


def test_normaliser_tracks_mean_and_standard_deviation() -> None:
    rng = np.random.default_rng(0)
    data = rng.normal(3.0, 2.0, (4000, 5)).astype(np.float32)
    normaliser = ppo.Normalizer(5)
    normaliser.update(_tensor(data[:1000]))
    normaliser.update(_tensor(data[1000:]).reshape(30, 100, 5))
    scaled = normaliser(_tensor(data)).numpy()
    assert scaled.mean(axis=0) == pytest.approx(np.zeros(5), abs=1e-3)
    assert scaled.std(axis=0) == pytest.approx(np.ones(5), abs=1e-3)


def test_actor_starts_near_the_home_pose_with_the_configured_spread_and_keeps_the_floor() -> None:
    torch.manual_seed(0)
    actor = ppo.Actor(ppo.PPOConfig())
    loc, std = actor(torch.randn(50, sense.ACTOR_SIZE))
    far_loc, far_std = actor(torch.full((1, sense.ACTOR_SIZE), -1e4))
    assert loc.abs().max().item() < 0.05
    assert std.mean().item() == pytest.approx(ppo.PPOConfig.initial_std, abs=0.01)
    assert far_std.min().item() >= ppo.PPOConfig.min_std and torch.isfinite(far_loc).all()


def test_learner_mirrors_like_the_numpy_tables() -> None:
    learner = ppo.Learner(SMALL)
    rng = np.random.default_rng(0)
    observation, action = rng.normal(size=(3, sense.ACTOR_SIZE)), rng.normal(size=(3, 13))
    assert learner.mirror_observation(learner.tensor(observation)).numpy() == \
        pytest.approx(mirror.observation(observation), abs=1e-6)
    assert learner.mirror_action(learner.tensor(action)).numpy() == pytest.approx(mirror.action(action), abs=1e-6)


def _toy_batch(learner: ppo.Learner, rng: np.random.Generator, robots: int = 64) -> ppo.Batch:
    """A batch from a one-step problem: the reward is highest when the first joint's action is 0.5."""
    rows: dict[str, list] = {name: [] for name in ("actor", "raw", "log_prob", "reward")}
    for _ in range(learner.config.unroll):
        observation = rng.normal(size=(robots, sense.ACTOR_SIZE))
        action, raw, log_prob = learner.act(observation)
        rows["actor"].append(learner.tensor(observation))
        rows["raw"].append(raw)
        rows["log_prob"].append(log_prob)
        rows["reward"].append(learner.tensor(-(action[:, 0] - 0.5) ** 2))
    stacked = {name: torch.stack(values) for name, values in rows.items()}
    steps = learner.config.unroll
    return ppo.Batch(stacked["actor"], torch.zeros(steps + 1, robots, sense.CRITIC_SIZE), stacked["raw"],
                     stacked["log_prob"], stacked["reward"], torch.ones(steps, robots), torch.zeros(steps, robots))


def test_updates_move_the_policy_toward_the_rewarded_action() -> None:
    # Arrange: no mirror, because the toy reward is not left-right symmetric
    learner = ppo.Learner(dataclasses.replace(SMALL, mirror=False, learning_rate=3e-3), seed=1)
    rng = np.random.default_rng(1)
    probe = rng.normal(size=(200, sense.ACTOR_SIZE))
    before = learner.act_mean(probe)[:, 0].mean()
    # Act
    for _ in range(40):
        losses = learner.update(_toy_batch(learner, rng))
    after = learner.act_mean(probe)[:, 0].mean()
    # Assert
    assert abs(before) < 0.05 and after > 0.25
    assert losses["skipped"] == 0.0 and all(math.isfinite(value) for value in losses.values())
    assert losses["kl"] < 0.1


def test_mirror_copy_keeps_the_policy_left_right_symmetric() -> None:
    """With the mirror copy the action for a mirrored observation stays the mirrored action."""
    def asymmetry(use_mirror: bool) -> float:
        learner = ppo.Learner(dataclasses.replace(SMALL, mirror=use_mirror, learning_rate=3e-3), seed=2)
        rng = np.random.default_rng(2)
        for _ in range(30):
            learner.update(_toy_batch(learner, rng))
        probe = rng.normal(size=(200, sense.ACTOR_SIZE))
        twin = learner.act_mean(mirror.observation(probe))
        return float(np.abs(twin - mirror.action(learner.act_mean(probe))).mean())
    assert asymmetry(True) < 0.5 * asymmetry(False)


def test_a_batch_with_a_broken_reward_is_skipped_and_leaves_the_networks_alone() -> None:
    learner = ppo.Learner(SMALL, seed=3)
    batch = _toy_batch(learner, np.random.default_rng(3))
    broken = dataclasses.replace(batch, reward=torch.full_like(batch.reward, float("nan")))
    before = [parameter.clone() for parameter in learner.actor.parameters()]
    losses = learner.update(broken)
    assert losses["skipped"] == SMALL.epochs * SMALL.minibatches
    assert set(losses) == {*ppo.LOSS_PARTS, "skipped", "learning_rate"}
    assert all(math.isnan(losses[name]) for name in ppo.LOSS_PARTS)
    assert all(torch.equal(old, new) for old, new in zip(before, learner.actor.parameters()))


def test_learning_rate_shrinks_after_a_large_policy_change_and_grows_after_a_small_one() -> None:
    learner = ppo.Learner(SMALL, seed=5)
    start = learner.learning_rate
    learner._adapt_learning_rate(0.05)
    smaller = learner.learning_rate
    learner._adapt_learning_rate(0.001)
    learner._adapt_learning_rate(0.001)
    larger = learner.learning_rate
    learner._adapt_learning_rate(0.01)
    for _ in range(40):
        learner._adapt_learning_rate(1.0)
    assert smaller == pytest.approx(start / 1.5) and larger == pytest.approx(start * 1.5)
    assert learner.learning_rate == ppo.LEARNING_RATE_RANGE[0]


def test_act_returns_actions_inside_the_unit_range_and_the_mean_action_is_repeatable() -> None:
    learner = ppo.Learner(SMALL, seed=4)
    observation = np.random.default_rng(4).normal(size=(7, sense.ACTOR_SIZE))
    action, raw, log_prob = learner.act(observation)
    assert action.shape == (7, 13) and np.all(np.abs(action) < 1.0)
    assert raw.shape == (7, 13) and log_prob.shape == (7,)
    assert np.array_equal(learner.act_mean(observation), learner.act_mean(observation))


# --- training loop ------------------------------------------------------------------------------------------------

def _tiny(out: Path, steps: int) -> train.TrainConfig:
    return train.TrainConfig(we.EnvConfig(robots=4, threads=1, seed=0), SMALL, steps, out, "cpu")


def test_collect_returns_one_row_per_step_and_the_observation_after_the_batch() -> None:
    environment = we.WalkEnv(we.EnvConfig(robots=4, threads=1, seed=0))
    learner, tracker = ppo.Learner(SMALL), train.Tracker(4)
    batch, following = train.collect(environment, learner, environment.reset(), SMALL.unroll, tracker)
    environment.close()
    assert batch.actor_obs.shape == (5, 4, sense.ACTOR_SIZE) and batch.critic_obs.shape == (6, 4, sense.CRITIC_SIZE)
    assert batch.raw_action.shape == (5, 4, 13) and batch.reward.shape == (5, 4)
    assert torch.equal(batch.critic_obs[-1], learner.tensor(following[1]))
    assert tracker.steps == 20 and math.isfinite(tracker.row()["reward_per_step"])


def test_training_writes_progress_and_checkpoints_and_can_be_resumed(tmp_path: Path) -> None:
    # Act: 12 updates of 20 steps, then continue to 16 updates
    first = train.train(_tiny(tmp_path, 240))
    second = train.train(_tiny(tmp_path, 320), resume=True)
    learner, steps, robot, scale, *_ = train.load(tmp_path / train.CHECKPOINT)
    with (tmp_path / train.PROGRESS).open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    # Assert
    assert (first, second, steps, robot, scale) == (240, 320, 320, "pi5", 1.0)
    assert len(rows) == 1 and None not in rows[0] and all(value != "" for value in rows[0].values())
    assert (tmp_path / train.CONFIG).exists() and (tmp_path / "policy_0000M.pt").exists()
    assert rows and float(rows[0]["steps"]) == 200.0 and "term_tracking_lin_vel" in rows[0]
    assert learner.config == SMALL
    assert learner.act_mean(np.zeros((1, sense.ACTOR_SIZE))).shape == (1, 13)


def test_resuming_a_checkpoint_of_another_robot_is_refused(tmp_path: Path) -> None:
    train.train(_tiny(tmp_path, 20))
    other = dataclasses.replace(_tiny(tmp_path, 40), env=we.EnvConfig("jetson", robots=4, threads=1))
    with pytest.raises(ValueError, match="trained for"):
        train.train(other, resume=True)
    stronger = dataclasses.replace(_tiny(tmp_path, 40), env=we.EnvConfig(robots=4, threads=1, xc430_torque_scale=1.2))
    with pytest.raises(ValueError, match="trained for"):
        train.train(stronger, resume=True)


def test_a_continued_run_keeps_the_easing_schedule_of_its_checkpoint(tmp_path: Path) -> None:
    # Arrange: an eased run stopped after 40 steps
    eased = dataclasses.replace(_tiny(tmp_path, 40), ease_from=0.2, ease_steps=400)
    train.train(eased)
    # Act: continued without easing settings on the command line, to 240 steps
    train.train(_tiny(tmp_path, 240), resume=True)
    saved = train.load(tmp_path / train.CHECKPOINT)
    with (tmp_path / train.PROGRESS).open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    # Assert: the logged factor is the one of the stored schedule at the start of the last update (220 steps)
    assert (saved.ease_from, saved.ease_steps, saved.steps) == (0.2, 400, 240)
    assert float(rows[-1]["ease"]) == pytest.approx(0.2 + 0.8 * 220 / 400)
    assert float(rows[-1]["shaping"]) == pytest.approx(1.0 - 220 / 400)


def test_progress_rows_gain_new_columns_without_losing_old_rows(tmp_path: Path) -> None:
    path = tmp_path / "progress.csv"
    train._append(path, {"steps": 1.0, "std": 0.1})
    train._append(path, {"std": 0.2, "steps": 2.0, "extra": 9.0})
    train._append(path, {"steps": 3.0})
    assert path.read_text(encoding="utf-8").splitlines() == ["steps,std,extra", "1.0,0.1,nan", "2.0,0.2,9.0",
                                                             "3.0,nan,nan"]


def test_command_line_sets_the_robot_the_steps_and_the_comparison_switches(tmp_path: Path) -> None:
    config, resume = train.parse(["jetson", "--out", str(tmp_path), "--steps", "5000", "--robots", "8", "--threads",
                                  "2", "--seed", "3", "--no-mirror", "--min-std", "0.1", "--initial-std", "0.2",
                                  "--xc430-torque-scale", "1.214", "--ease-from", "0.1", "--ease-steps", "3000"])
    default, _ = train.parse(["pi5", "--out", str(tmp_path), "--resume"])
    assert (config.env.config, config.env.robots, config.env.threads, config.env.seed) == ("jetson", 8, 2, 3)
    assert (config.steps, config.out, resume) == (5000, tmp_path, False)
    assert (config.ppo.mirror, config.ppo.min_std, config.ppo.initial_std) == (False, 0.1, 0.2)
    assert config.env.xc430_torque_scale == 1.214 and (config.ease_from, config.ease_steps) == (0.1, 3000)
    assert (default.ease_from, default.ease_steps) == (1.0, 0)
    assert default.ppo == ppo.PPOConfig() and default.env == we.EnvConfig() and default.steps == 100_000_000


def test_ease_factor_rises_linearly_to_one_and_reaches_the_environment(tmp_path: Path) -> None:
    config = dataclasses.replace(_tiny(tmp_path, 100), ease_from=0.2, ease_steps=1000)
    assert train.ease_at(0, config) == pytest.approx(0.2) and train.ease_at(500, config) == pytest.approx(0.6)
    assert train.ease_at(1000, config) == 1.0 and train.ease_at(5000, config) == 1.0
    assert train.ease_at(0, _tiny(tmp_path, 100)) == 1.0
    assert train.shaping_at(0, config) == 1.0 and train.shaping_at(500, config) == pytest.approx(0.5)
    assert train.shaping_at(1000, config) == 0.0 and train.shaping_at(0, _tiny(tmp_path, 100)) == 0.0
    train.train(dataclasses.replace(config, steps=220))
    with (tmp_path / train.PROGRESS).open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert float(rows[0]["ease"]) == pytest.approx(0.2 + 0.8 * 180 / 1000) and "term_swing_load" in rows[0]


def test_tracker_reports_episode_length_and_falls() -> None:
    tracker = train.Tracker(2)
    step = we.StepResult(np.zeros((2, 52)), np.zeros((2, 120)), np.array([0.1, 0.2]), np.array([False, False]),
                         np.array([False, False]), {"alive": np.ones(2)})
    tracker.add(step)
    tracker.add(dataclasses.replace(step, terminated=np.array([True, False])))
    row = tracker.row()
    assert row["episode_length"] == 2.0 and row["episode_return"] == pytest.approx(0.2)
    assert row["falls_per_1000_steps"] == pytest.approx(250.0) and row["term_alive"] == pytest.approx(0.5)
