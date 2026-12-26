"""Closed-loop check that a deployment bundle reproduces the simulated controller.

For each case the simulator runs twice from the same seed:
  A) reference: env observations -> torch actor (the path every evaluation used)
  B) bundle:    raw sensor packets -> deploy/m3_runtime.py (numpy policy, own estimator,
                own command shaper, boot-calibration offset, fault recovery/hold) -> env
Reported per case: max |action| difference while the trajectories agree, first time the joint
poses differ by > 1 mm-rad, estimator state equality at the first steps, and both outcomes.

Usage:
  python -B tools/check_deploy.py --work <prepared run> --config <cfg> --checkpoint <ckpt.pt> \
      --bundle <bundle dir> [--cases cycle:drop,cycle:grass,cycle:nominal,std:nominal] [--seeds 3]
"""
import argparse, json, sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))


def run(env_factory, mode, profile, seed, controller, speed=0.35):
    env = env_factory(seed)
    env.set_stage(dict(speeds=[speed], profiles=[profile], cycle_probability=float(mode == "cycle")))
    raw = {}
    orig = env.calibrated

    def capture(packet, rows):
        raw["p"] = packet
        return orig(packet, rows)

    env.calibrated = capture
    env.reset()
    seconds = 36 if mode == "cycle" else 20
    poses, actions, states = [], [], []
    controller.begin(env, raw)
    for k in range(seconds * 50):
        action = controller.action(env, raw, k, mode, speed)
        actions.append(action[0].copy())
        _, _, term, timeout, _, info = env.step(action, auto_reset=False)
        poses.append(info["pose"][0].copy())
        states.append(env.state["pos"][0].copy())
        if term[0]:
            break
    return np.array(poses), np.array(actions), len(poses) == seconds * 50 and not term[0]


class Reference:
    def __init__(self, actor):
        self.actor = actor

    def begin(self, env, raw):
        pass

    def action(self, env, raw, k, mode, speed):
        obs, _ = env.observations()
        with torch.inference_mode():
            return self.actor(torch.as_tensor(obs)).numpy().astype(float)


class Bundle:
    def __init__(self, bundle):
        sys.path.insert(0, str(bundle))
        from m3_runtime import M3Runtime

        self.rt = M3Runtime(bundle)
        self.max_state_diff = 0.0
        self.max_cmd_diff = 0.0

    def begin(self, env, raw):
        self.rt.reset()
        self.rt.set_gyro_offset(env.gyro_offset[0])  # stands in for the 2 s boot calibration
        self.rt.update_estimator(raw["p"])  # reset packet (env does the same at reset)
        self.rt.good_packets = 0  # the env starts counting good packets after the reset packet

    def action(self, env, raw, k, mode, speed):
        if k > 0:
            self.rt.update_estimator(raw["p"])
        local = k * 0.02 % 10 if mode == "cycle" else k * 0.02
        if k == 0 or (mode == "cycle" and abs(local) < 1e-9):
            self.rt.start(speed)
        if mode == "cycle" and abs(local - 6.0) < 1e-9:
            self.rt.stop()
        self.max_state_diff = max(self.max_state_diff, float(np.abs(self.rt.state["pos"] - env.state["pos"]).max()))
        command = self.rt.command()
        self.max_cmd_diff = max(self.max_cmd_diff, abs(command - float(env.command()[0])))
        action, _ = self.rt.act(command)
        rt = self.rt
        if rt.mode != "idle":
            rt.phase_t += 0.02
            if rt.mode == "start" and rt.phase_t >= 0.96:
                rt.mode = "walk"
            if rt.mode == "stop" and rt.phase_t >= 1.35:
                rt.mode = "idle"
        return action


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--checkpoint", type=Path, required=True)
    a.add_argument("--bundle", type=Path, required=True)
    a.add_argument("--cases", default="cycle:drop,cycle:grass,cycle:nominal,std:nominal")
    a.add_argument("--seeds", type=int, default=3)
    a.add_argument("--torch-policy", action="store_true",
                   help="run the bundle runtime with the torch actor (checks the runtime logic bit for bit)")
    args = a.parse_args()
    from m3_e2e import prepare, read_config
    from simulator.m3_env import M3Env
    from rl.m3_ppo import Actor

    c = read_config(args.config)
    target = prepare(args.work.resolve())
    actor = Actor(c.get("min_action_std", 0.05), c.get("max_action_std", 0.7))
    actor.load_state_dict(torch.load(args.checkpoint, map_location="cpu", weights_only=False)["actor"])
    actor.eval()
    torch.set_num_threads(1)

    def factory(seed):
        cc = dict(c, environments=1, threads=1, evaluation_profiles=[p for _, p in cases])
        return M3Env(target, cc, seed, evaluation=True)

    cases = [tuple(x.split(":")) for x in args.cases.split(",")]
    rows = []
    for mode, profile in cases:
        for s in range(args.seeds):
            seed = 81001 + s
            pa, aa, ca = run(factory, mode, profile, seed, Reference(actor))
            b = Bundle(args.bundle.resolve())
            if args.torch_policy:
                def torch_policy(obs, actor=actor):
                    with torch.inference_mode():
                        return actor(torch.as_tensor(obs)).numpy()
                b.rt.policy = torch_policy
            pb, ab, cb = run(factory, mode, profile, seed, b)
            n = min(len(pa), len(pb))
            diverge = np.flatnonzero(np.abs(pa[:n] - pb[:n]).max(1) > 1e-3)
            first = int(diverge[0]) if len(diverge) else None
            m = first if first is not None else n
            rows.append(dict(case=f"{mode}:{profile}", seed=seed, ref_complete=ca, bundle_complete=cb,
                             action_diff_before_divergence=float(np.abs(aa[:m] - ab[:m]).max()) if m else 0.0,
                             diverge_s=None if first is None else round(first * 0.02, 2),
                             estimator_state_diff=b.max_state_diff, command_diff=b.max_cmd_diff))
            print(json.dumps(rows[-1]), flush=True)
    same = sum(r["ref_complete"] == r["bundle_complete"] for r in rows)
    print(f"outcome agreement {same}/{len(rows)}; max action diff "
          f"{max(r['action_diff_before_divergence'] for r in rows):.2e}; "
          f"max estimator diff {max(r['estimator_state_diff'] for r in rows):.2e}; "
          f"max command diff {max(r['command_diff'] for r in rows):.2e}")


if __name__ == "__main__":
    main()
