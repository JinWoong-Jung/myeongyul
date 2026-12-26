"""Average actor weights of M3 checkpoints (analysis tool, not in the fingerprint).

Weight averaging of a fine-tuned snapshot with the current recommended policy was the only
reliable way found to keep the deterministic saturation margins (0.40 m/s, weak drive) while
adding what the fine-tune learned (2026-12-23, docs/PROGRESS.md). The output keeps the first
checkpoint's critic and metadata and records the mix in "averaged_from"; an "_actor.jit" next
to it can be evaluated with tools/m3_reliability.py or tools/m3_report.py.

Usage:
  python -B tools/average_policies.py --out <out.pt> base.pt:0.6 snapshot.pt:0.4 [more.pt:w ...]
"""
import argparse, copy, json, sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("inputs", nargs="+", help="checkpoint.pt:weight (weights are normalized)")
    args = a.parse_args()
    items = []
    for x in args.inputs:
        path, w = x.rsplit(":", 1)
        items.append((Path(path), float(w)))
    total = sum(w for _, w in items)
    ckpts = [(torch.load(p, map_location="cpu", weights_only=False), w / total) for p, w in items]
    base = copy.deepcopy(ckpts[0][0])
    base["actor"] = {k: sum(c["actor"][k].float() * w for c, w in ckpts) for k in base["actor"]}
    base["averaged_from"] = {str(p.resolve()): round(w / total, 6) for p, w in items}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    torch.save(base, args.out)
    from rl.m3_ppo import Actor
    from simulator.m3_env import ACTOR_SIZE

    cfg = base.get("config", {})
    actor = Actor(cfg.get("min_action_std", 0.05), cfg.get("max_action_std", 0.7))
    actor.load_state_dict(base["actor"])
    actor.eval()
    with torch.no_grad():
        traced = torch.jit.trace(actor, torch.zeros(2, ACTOR_SIZE))
    traced.save(str(args.out.with_name(args.out.stem + "_actor.jit")))
    print(json.dumps(base["averaged_from"], indent=1))


if __name__ == "__main__":
    main()
