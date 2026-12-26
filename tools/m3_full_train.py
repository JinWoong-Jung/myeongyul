#!/usr/bin/env python3
"""Run a whole policy lineage (scratch training, fine-tunes, weight averages) with one command.

The recommended policy was built by hand: one scratch run, seven robust fine-tunes and two actor
weight averages, with the snapshot point and averaging weight picked after each step. A plan file
(e.g. configs/m3_full_train_v13e.json) fixes those choices; this tool runs the phases in order,
each in its own work directory under --root, and checks every phase that names a stored
checkpoint ("verify") bit for bit (max |difference| of actor and critic tensors).

Plan phases:
  {"name", "config", "transitions", ["init": <earlier phase>, "stage": <curriculum stage>]}
      tools/m3_e2e.py train; the phase result is checkpoints/latest.pt (weights at "transitions").
  {"name", "average": [[<phase>, weight], ...]}
      tools/average_policies.py (actor average, critic and metadata from the first input).
  Optional "verify": checkpoint path to compare with.

Rerunning skips finished phases (result present) and resumes an interrupted training phase
(the code fingerprint must be unchanged, as for --resume). Not part of the training fingerprint.

Usage:
  python -B tools/m3_full_train.py --plan configs/m3_full_train_v13e.json --root myeongyul_runs/m3_full_v13e
      [--until <phase>] [--dry-run]
Result: <root>/final.pt and final_actor.jit (last phase), <root>/pipeline.json and pipeline.md.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def rel(p):
    p = Path(p).resolve()
    return str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p)


def result_path(root, phase):
    if "average" in phase:
        return root / "averages" / f"{phase['name']}.pt"
    return root / phase["name"] / "M3_E2E" / "checkpoints" / "latest.pt"


def finished(root, phase):
    out = result_path(root, phase)
    if "average" in phase:
        return out.exists()
    summary = root / phase["name"] / "M3_E2E" / "summary.json"
    if not (out.exists() and summary.exists()):
        return False
    s = json.loads(summary.read_text())
    return s.get("status") == "completed" and s.get("transitions") == phase["transitions"]


def command(root, phase, results):
    if "average" in phase:
        inputs = [f"{results[name]}:{w}" for name, w in phase["average"]]
        return [PY, "-B", str(ROOT / "tools/average_policies.py"), "--out", str(result_path(root, phase)), *inputs]
    work = root / phase["name"]
    cmd = [PY, "-B", str(ROOT / "tools/m3_e2e.py"), "--work", str(work), "--config", str(ROOT / phase["config"]),
           "train", "--transitions", str(phase["transitions"]), "--no-video"]
    if (work / "M3_E2E" / "checkpoints" / "latest.pt").exists():
        cmd.append("--resume")
    else:
        if "init" in phase:
            cmd += ["--init", str(results[phase["init"]])]
        if "stage" in phase:
            cmd += ["--stage", phase["stage"]]
    return cmd


def compare(a, b):
    import torch

    A = torch.load(a, map_location="cpu", weights_only=False)
    B = torch.load(b, map_location="cpu", weights_only=False)
    diff = 0.0
    for part in ("actor", "critic"):
        if set(A[part]) != set(B[part]):
            return float("inf")
        for k in A[part]:
            diff = max(diff, float((A[part][k].float() - B[part][k].float()).abs().max()))
    return diff


def write_report(root, plan, records):
    (root / "pipeline.json").write_text(json.dumps(dict(plan=plan["name"], phases=records), indent=2))
    lines = [f"# {plan['name']}", "", "| phase | kind | transitions | minutes | verify max diff | result |", "|---|---|---|---|---|---|"]
    for r in records:
        v = "-" if r.get("verify_diff") is None else ("0 (identical)" if r["verify_diff"] == 0 else f"{r['verify_diff']:.3g}")
        lines.append(f"| {r['name']} | {r['kind']} | {r.get('transitions', '-')} | {r.get('minutes', '-')} | {v} | `{r['result']}` |")
    (root / "pipeline.md").write_text("\n".join(lines) + "\n")


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--plan", type=Path, required=True)
    a.add_argument("--root", type=Path, required=True)
    a.add_argument("--until", help="stop after this phase")
    a.add_argument("--dry-run", action="store_true")
    args = a.parse_args()
    plan = json.loads(args.plan.read_text())
    root = args.root.resolve()
    names = [p["name"] for p in plan["phases"]]
    if len(set(names)) != len(names):
        raise ValueError("phase names must be unique")
    for i, p in enumerate(plan["phases"]):
        deps = [n for n, _ in p["average"]] if "average" in p else ([p["init"]] if "init" in p else [])
        if any(d not in names[:i] for d in deps):
            raise ValueError(f"{p['name']}: depends on a phase that does not come earlier")
    if args.until and args.until not in names:
        raise ValueError(f"--until must be one of {names}")
    root.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        shutil.copy2(args.plan, root / "plan.json")
    results, records = {}, []
    for p in plan["phases"]:
        out = result_path(root, p)
        kind = "average" if "average" in p else "train"
        rec = dict(name=p["name"], kind=kind, about=p.get("about", ""), result=rel(out))
        if kind == "train":
            rec["transitions"] = p["transitions"]
            rec["config"] = p["config"]
        if finished(root, p):
            print(f"[{p['name']}] done already", flush=True)
        else:
            cmd = command(root, p, results)
            print(f"[{p['name']}] {' '.join(rel(x) if x.startswith('/') else x for x in cmd)}", flush=True)
            if args.dry_run:
                results[p["name"]] = out
                records.append(rec)
                if p["name"] == args.until:
                    break
                continue
            log = (root / "logs"); log.mkdir(exist_ok=True)
            t0 = time.time()
            with open(log / f"{p['name']}.log", "a") as f:
                code = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=ROOT).returncode
            rec["minutes"] = round((time.time() - t0) / 60, 1)
            if code or not finished(root, p):
                rec["error"] = f"exit {code}, see logs/{p['name']}.log"
                records.append(rec)
                write_report(root, plan, records)
                raise SystemExit(f"[{p['name']}] failed: {rec['error']}")
        results[p["name"]] = out
        if p.get("verify") and not args.dry_run:
            rec["verify"] = p["verify"]
            rec["verify_diff"] = compare(out, ROOT / p["verify"])
            print(f"[{p['name']}] verify vs {p['verify']}: max diff {rec['verify_diff']:.3g}", flush=True)
        records.append(rec)
        if not args.dry_run:
            write_report(root, plan, records)
        if p["name"] == args.until:
            break
    if args.dry_run or args.until and args.until != names[-1]:
        return
    final = results[names[-1]]
    shutil.copy2(final, root / "final.pt")
    jit = final.with_name(final.stem + "_actor.jit")
    if not jit.exists():  # a training phase: export its actor like average_policies does
        subprocess.run([PY, "-B", str(ROOT / "tools/average_policies.py"), "--out", str(root / "final.pt"), f"{final}:1"],
                       check=True, stdout=subprocess.DEVNULL, cwd=ROOT)
    else:
        shutil.copy2(jit, root / "final_actor.jit")
    print(f"final: {rel(root / 'final.pt')}", flush=True)


if __name__ == "__main__":
    main()
