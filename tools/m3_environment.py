"""Episode collection through the published M3 closed-loop simulator."""
import sys

import numpy as np
import torch


def connect(target, team):
    sys.path[:0] = [str(target / "Source"), str(team)]
    import study
    from sim.walk import ppo

    return study, ppo


def choose_trial(config, update):
    stage = next(stage for stage in reversed(config["curriculum"]) if stage["from_update"] <= update)
    rng = np.random.default_rng(np.random.SeedSequence([config["seed"], update]))
    count = config["environments"]
    seeds = rng.choice(2**30, count, replace=False)
    return float(rng.choice(stage["speeds"])), str(rng.choice(stage["profiles"])), seeds


def collect(study, learner, config, update):
    speed, profile, seeds = choose_trial(config, update)
    config_reward = config["reward"]
    count, ticks = config["environments"], config["episode_steps"]
    cases = [("M3", int(seed), i % 2, "std") for i, seed in enumerate(seeds)]
    pool = study.settings["profiles"]
    # Additional training-only motor profiles retain the approved M3 mass and FK.
    overrides = {"low_voltage": {"voltage_scale": 10.5 / 11.024},
                 "weak_drive": {"torque_scale": .90, "speed_scale": .95}}
    options = overrides.get(profile) if profile in overrides else pool[profile]

    class Rollout(study.Study):
        def __init__(self):
            super().__init__("ppo", "nominal", [config["method"]] * count, cases, ticks / 50)
            self.stress = profile
            for option in self.options:
                option.update(options)
            self.cmd[:] = self.opt["command_ms"]
            self.receiver = study.VirtualSensors(self.options, cases, ticks + 1)
            self.observations, self.critic, self.actions, self.logprobs = [], [], [], []
            self.rewards, self.ends, self.valid = [], [], []
            self.parts = {}
            self.prev_action = np.zeros((count, 13))
            self.steps = 0

        def start(self, engine, actual_cases, parameters):
            super().start(engine, actual_cases, parameters)
            self.last_com = engine.f[:, 82:85].copy()
            self.policy = self.predict

        def sample(self, step, phase, ramp):
            packet = self.receiver.read(step, self.e, self.last)
            return self.st.update(packet, phase, ramp)

        def record(self, step, cmd, obs, last, action):
            pass

        def track(self, *unused):
            pass

        def predict(self, observation):
            engine = self.e
            qvel = engine.states[:, 1 + engine.m.nq:]
            reading = engine.read()
            bw = np.asarray([engine.models[i].body_mass.sum() * 9.81 for i in engine.select])
            forces = np.zeros((count, 2)) if self.last is None else self.last["grf"].mean(1) / bw[:, None]
            extras = np.column_stack((
                qvel[:, :6], reading.base_height, engine.f[:, 82:85] - self.startcom,
                reading.joint_pos - engine.home, reading.joint_vel,
                engine.f[:, 52:65], engine.f[:, 13:26], forces,
                np.linalg.norm(reading.foot_vel[:, :, :2], axis=2),
                np.full(count, speed), np.full(count, self.steps / ticks),
            ))
            critic = np.column_stack((observation, extras))
            if critic.shape != (count, 120) or not np.isfinite(critic).all():
                raise RuntimeError("Invalid M3 critic vector")
            action, raw, logprob = learner.act(observation)
            self.observations.append(observation.copy())
            self.critic.append(critic)
            self.actions.append(raw)
            self.logprobs.append(logprob)
            self.action = action
            return action

        def evaluate(self, step, alive, fail, reading, phase, masses):
            fail |= self.safe == 5
            com = self.e.f[:, 82:85]
            vx, vy = ((com - self.last_com) / .02)[:, :2].T
            self.last_com = com.copy()
            bw = masses * 9.81
            measured = self.last
            force = measured["grf"].max(axis=(1, 2)) / bw
            features = {
                "tracking": np.exp(-((-vy - speed * self.ramp) / config_reward["tracking_sigma_m_s"]) ** 2),
                "upright": np.clip(-reading.gravity[:, 2], 0, 1),
                "lateral": -abs(vx),
                "action_rate": -np.square(self.action - self.prev_action).mean(1),
                "saturation": -self.e.f[:, 13:26].mean(1),
                "mechanical_work": -self.e.f[:, 26:39].sum(1),
                "high_grf": -np.maximum(force - config_reward["grf_threshold_bw"], 0),
                "collision": -(measured["hit"].reshape(count, -1).max(1) > .1).astype(float),
                "termination": -fail.astype(float),
            }
            values = {k: a * config_reward[k] * (.02 if k != "termination" else 1.)
                      for k, a in features.items()}
            reward = sum(values.values())
            if not np.isfinite(reward[alive]).all():
                raise RuntimeError("Nonfinite M3 reward")
            self.rewards.append(np.where(alive, reward, 0))
            self.ends.append(fail & alive)
            self.valid.append(alive.copy())
            self.prev_action = self.action.copy()
            self.steps = step + 1
            for k, val in values.items():
                self.parts[k] = self.parts.get(k, 0.) + float(val[alive].sum())

    trial = Rollout()
    control = study.opt["p"] if speed == .4 else study.params(speed)
    study.sim("B", [control] * count, cases, ticks / 50, None, True,
              targets=[speed] * count, driver=trial)
    valid = np.asarray(trial.valid)
    samples = int(valid.sum())
    batch = {
        "obs": learner.tensor(np.asarray(trial.observations)),
        "critic": learner.tensor(np.asarray(trial.critic)),
        "raw": torch.stack(trial.actions),
        "logp": torch.stack(trial.logprobs),
        "reward": learner.tensor(np.asarray(trial.rewards)),
        "end": torch.from_numpy(np.asarray(trial.ends)),
        "valid": torch.from_numpy(valid),
    }
    stats = {"profile": profile, "speed_m_s": speed, "transitions": samples,
             "terminated": int(np.asarray(trial.ends).sum()),
             "reward_per_transition": float(batch["reward"].sum()) / samples,
             **{f"reward_{k}": v / samples for k, v in trial.parts.items()}}
    return batch, stats


def evaluation_driver(study, actor):
    class LearnedStudy(study.Study):
        def start(self, engine, cases, parameters):
            super().start(engine, cases, parameters)
            self.policy = actor

    return LearnedStudy
