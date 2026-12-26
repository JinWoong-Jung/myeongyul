"""Large-sample reliability evaluation of one M3 policy (analysis tool, not in the fingerprint).

The regular report (tools/m3_report.py) runs 8 trials per check: "0 falls in 8" only bounds
the fall rate below ~31 %. This tool runs many deterministic trials per check (2 trials per
seed, the same evaluation as `tools/m3_e2e.py eval`), split into seed shards that run in
parallel, and reports per check:
  - completed / fall / estimator-fault / other early ends, and gate passes
  - one-sided 95 % Clopper-Pearson upper bounds of the fall and early-end rates
  - which gate criteria the non-passing trials missed

Usage:
  python -B tools/m3_reliability.py --work myeongyul_runs/<run> --config configs/<cfg>.json \
      --actor <actor.jit or checkpoint .pt> --output myeongyul_runs/<run>/reliability_<name> \
      [--trials 200] [--jobs 8] [--checks std_035,cycle_035,std_wood,...] [--keep-traces] \
      [--terrain-variant 12]   # unseen grass height field (training used variants 0..terrain_variants-1)

Traces of trials that passed are deleted unless --keep-traces (failures are kept).
"""
import argparse, json, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import beta

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CHECKS = "std_035,cycle_035,std_wood,cycle_wood,std_marble,cycle_marble,std_grass,cycle_grass"
# "report": the 23 checks of tools/m3_report.py (all speeds, stop/restart, 9 disturbances,
# surfaces and arm gestures), for screening every situation with more trials.
REPORT_CHECKS = ",".join(
    ["std_020", "std_025", "std_030", "std_035", "std_040", "cycle_035"]
    + [f"cycle_{p}" for p in ("delay", "bias", "mount", "friction", "backlash", "drop", "low_voltage", "weak_drive", "impact")]
    + [f"{m}_{s}" for s in ("wood", "marble", "grass", "arms") for m in ("std", "cycle")]
)
SEED_BASE = 70001  # disjoint from the training-time evaluation seeds (61003...)
SEEDS_PER_SHARD = 5


def parse_check(label):
    mode, cond = label.split("_", 1)
    if cond.isdigit():
        return label, int(cond) / 100, mode, "nominal"
    return label, 0.35, mode, cond


def upper(k, n, conf=0.95):
    """One-sided Clopper-Pearson upper bound."""
    return 1.0 if k >= n else float(beta.ppf(conf, k + 1, n - k))


def classify_end(trace_path):
    t = np.load(trace_path)
    if float(t["tilt"].max()) >= 30:
        return "fall"
    if int(t["status"][-1]) == 5:
        return "estimator_fault"
    return "other_end"


def missed(row, speed, mode):
    m = []
    if not row["complete"]:
        m.append("not_completed")
    if not row["geometry_ok"]:
        m.append("geometry")
    if row["whole_impact_p95_bw"] is None or row["whole_impact_p95_bw"] > 1.8 or (
        mode == "std" and (row["impact_p95_bw"] is None or row["impact_p95_bw"] > 1.8)
    ):
        m.append("impact")
    if row["max_lateral_m"] > 0.1:
        m.append("lateral")
    if row["max_tilt_deg"] > 20 or row["rms_tilt_deg"] > 12:
        m.append("tilt")
    if mode == "std":
        if row["max_saturation_pct"] > 20:
            m.append("saturation")
        if abs(row["course_deg"]) > 5:
            m.append("course")
        if abs(row["actual_m_s"] - speed) > 0.02:
            m.append("speed")
    else:
        if row["stop_max_m"] is not None and row["stop_max_m"] > 0.03:
            m.append("stop_drift")
        if any(abs(v - speed) > 0.02 for v in row["segment_speeds"]):
            m.append("speed")
    return m or ["other(segment course/saturation)"]


def run_shard(args, out, check, shard, seeds):
    label, speed, mode, profile = check
    cfg = json.loads(args.config.read_text())
    cfg["evaluation_seeds"] = seeds
    cfg["threads"] = 1
    if args.terrain_variant is not None:
        variants = [int(v) for v in str(args.terrain_variant).split(",")]
        cfg["evaluation_terrain_variant"] = variants[0]
        if len(variants) > 1:
            cfg["evaluation_terrain_variants"] = variants  # field = variants[seed % len]
    cfg_path = out / "_configs" / f"{label}_{shard:03d}.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    d = out / label / f"shard_{shard:03d}"
    cmd = [sys.executable, "-B", str(ROOT / "tools/m3_e2e.py"), "--work", str(args.work), "--config", str(cfg_path),
           "eval", "--actor", str(args.actor), "--speed", str(speed), "--mode", mode, "--profiles", profile,
           "--output", str(d)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        return label, None, p.stderr[-600:]
    rows = json.loads((d / "summary.json").read_text())["rows"]
    for r in rows:
        r["end"] = None if r["complete"] else classify_end(d / "traces" / f"{r['id']}.npz")
        r["missed"] = [] if r["passed"] else missed(r, speed, mode)
        if r["passed"] and not args.keep_traces:
            (d / "traces" / f"{r['id']}.npz").unlink()
    return label, rows, None


def actor_jit(path, config, out):
    """Accept an exported actor (.jit) or a training checkpoint (.pt, e.g. snapshots/
    transitions_*.pt); a checkpoint's actor is exported to <out>/actor.jit."""
    if path.suffix != ".pt":
        return path
    import torch
    sys.path.insert(0, str(ROOT))
    from rl.m3_ppo import Actor
    from simulator.m3_env import ACTOR_SIZE

    cfg = json.loads(config.read_text())
    actor = Actor(cfg.get("min_action_std", 0.05), cfg.get("max_action_std", 0.7))
    actor.load_state_dict(torch.load(path, map_location="cpu", weights_only=False)["actor"])
    actor.eval()
    with torch.no_grad():
        traced = torch.jit.trace(actor, torch.zeros(2, ACTOR_SIZE))
    jit = out / "actor.jit"
    traced.save(str(jit))
    return jit


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--actor", type=Path, required=True)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--trials", type=int, default=200, help="trials per check (2 per seed)")
    a.add_argument("--jobs", type=int, default=8)
    a.add_argument("--checks", default=DEFAULT_CHECKS, help='comma list, or "report" for all 23 report checks')
    a.add_argument("--keep-traces", action="store_true")
    a.add_argument("--terrain-variant", help="comma list allowed (field = list[seed %% len]); ""height field of uneven surfaces (0 = original; "
                   "use one >= the training terrain_variants for an unseen field)")
    args = a.parse_args()
    args.work, args.config, args.actor = args.work.resolve(), args.config.resolve(), args.actor.resolve()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "_configs").mkdir()
    source = args.actor
    args.actor = actor_jit(args.actor, args.config, out)
    names = REPORT_CHECKS if args.checks == "report" else args.checks
    checks = [parse_check(c) for c in names.split(",")]
    seeds = list(range(SEED_BASE, SEED_BASE + (args.trials + 1) // 2))
    jobs = []
    for check in checks:
        (out / check[0]).mkdir()
        for shard, i in enumerate(range(0, len(seeds), SEEDS_PER_SHARD)):
            jobs.append((check, shard, seeds[i : i + SEEDS_PER_SHARD]))
    start = time.time()
    rows = {c[0]: [] for c in checks}
    errors = []
    with ThreadPoolExecutor(args.jobs) as pool:
        futures = [pool.submit(run_shard, args, out, *j) for j in jobs]
        for done, f in enumerate(futures, 1):
            label, res, err = f.result()
            if err:
                errors.append(f"{label}: {err}")
            else:
                rows[label] += res
            if done % 10 == 0 or done == len(futures):
                print(f"{done}/{len(futures)} shards, {time.time() - start:.0f}s", flush=True)
    summary = {}
    for label, speed, mode, profile in checks:
        rs = rows[label]
        n = len(rs)
        ends = {k: sum(r["end"] == k for r in rs) for k in ("fall", "estimator_fault", "other_end")}
        early = sum(ends.values())
        reasons = {}
        for r in rs:
            for m in r["missed"]:
                reasons[m] = reasons.get(m, 0) + 1
        summary[label] = dict(
            speed=speed, mode=mode, profile=profile, trials=n,
            completed=n - early, passed=sum(r["passed"] for r in rs), **ends,
            fall_rate_upper95=upper(ends["fall"], n) if n else None,
            early_end_rate_upper95=upper(early, n) if n else None,
            gate_missed=dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
            failures=[dict(id=r["id"], end=r["end"], missed=r["missed"], duration=r["duration"],
                           max_tilt_deg=round(r["max_tilt_deg"], 1)) for r in rs if not r["passed"]],
        )
    all_n = sum(s["trials"] for s in summary.values())
    all_falls = sum(s["fall"] for s in summary.values())
    all_early = sum(s["fall"] + s["estimator_fault"] + s["other_end"] for s in summary.values())
    total = dict(trials=all_n, falls=all_falls, early_ends=all_early,
                 fall_rate_upper95=upper(all_falls, all_n) if all_n else None,
                 early_end_rate_upper95=upper(all_early, all_n) if all_n else None,
                 seconds=round(time.time() - start))
    (out / "reliability.json").write_text(json.dumps(dict(
        actor=str(args.actor), config=str(args.config), seeds=[seeds[0], seeds[-1]],
        total=total, checks=summary, errors=errors), indent=1))
    lines = ["# M3 reliability evaluation", "", f"- actor: `{source}`", f"- config: `{args.config}`",
             f"- seeds {seeds[0]}..{seeds[-1]} x 2 trials per check (deterministic policy)",
             f"- uneven-surface height field variant: {args.terrain_variant if args.terrain_variant is not None else json.loads(args.config.read_text()).get('evaluation_terrain_variant', 0)}", "",
             "| check | trials | completed | falls | estimator fault | other end | gate pass | fall rate 95% upper | gate misses |",
             "|---|---|---|---|---|---|---|---|---|"]
    for label, s in summary.items():
        miss = ", ".join(f"{k} {v}" for k, v in s["gate_missed"].items()) or "-"
        lines.append(f"| {label} | {s['trials']} | {s['completed']} | {s['fall']} | {s['estimator_fault']} | "
                     f"{s['other_end']} | {s['passed']}/{s['trials']} | {'-' if s['fall_rate_upper95'] is None else f"{100 * s['fall_rate_upper95']:.1f}%"} | {miss} |")
    lines += ["", f"Total: {all_n} trials, falls {all_falls}, early ends {all_early}; "
              f"fall rate 95% upper bound {'-' if total['fall_rate_upper95'] is None else format(100 * total['fall_rate_upper95'], '.2f')}% per trial "
              f"(std trial 20 s, cycle trial 36 s with 3 restarts)."]
    if errors:
        lines += ["", "## Errors", ""] + [f"- {e}" for e in errors]
    (out / "reliability.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
