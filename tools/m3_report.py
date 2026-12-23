"""Full evaluation report for one M3 policy (monitoring tool, not in the fingerprint).

Runs the complete check list in parallel subprocesses through `tools/m3_e2e.py eval`
(deterministic, 4 seeds x 2 trials each) and writes <output>/report.md:
  - std walking at 0.20 / 0.25 / 0.30 / 0.35 / 0.40 m/s (nominal)
  - stop / restart cycle at 0.35 m/s (nominal)
  - disturbance profiles (cycle 0.35): delay, bias, mount, friction, backlash, drop,
    low_voltage, weak_drive, impact
  - ground surfaces (std 0.35 and cycle 0.35): wood, marble, grass
  - arm gestures (std 0.35 and cycle 0.35): arms
  - gait-quality flags (tools/gait_quality.py) for every std walk

Usage:
  python -B tools/m3_report.py --work myeongyul_runs/<run> --config configs/<cfg>.json \
      --actor myeongyul_runs/<run>/M3_E2E/checkpoints/curriculum/best_<stage>_actor.jit \
      [--output myeongyul_runs/<run>/report_<name>] [--jobs 4]
"""
import argparse, json, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ["delay", "bias", "mount", "friction", "backlash", "drop", "low_voltage", "weak_drive", "impact"]
SURFACES = ["wood", "marble", "grass"]


def checks():
    yield from ((f"std_{round(v * 100):03d}", v, "std", "nominal") for v in (0.2, 0.25, 0.3, 0.35, 0.4))
    yield ("cycle_035", 0.35, "cycle", "nominal")
    yield from ((f"cycle_{p}", 0.35, "cycle", p) for p in PROFILES)
    for s in SURFACES + ["arms"]:
        yield (f"std_{s}", 0.35, "std", s)
        yield (f"cycle_{s}", 0.35, "cycle", s)


def run(args, out, item):
    label, speed, mode, profile = item
    cmd = [sys.executable, "-B", str(ROOT / "tools/m3_e2e.py"), "--work", str(args.work), "--config", str(args.config),
           "eval", "--actor", str(args.actor), "--speed", str(speed), "--mode", mode, "--profiles", profile,
           "--output", str(out / label)]
    t = time.time()
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        return label, None, p.stderr[-800:]
    summary = json.loads((out / label / "summary.json").read_text())
    rows = summary["rows"]
    return label, dict(speed=speed, mode=mode, profile=profile, passed=summary["passed"], trials=len(rows),
                       complete=sum(bool(r["complete"]) for r in rows), seconds=round(time.time() - t)), None


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--actor", type=Path, required=True)
    a.add_argument("--output", type=Path)
    a.add_argument("--jobs", type=int, default=4)
    args = a.parse_args()
    args.work, args.config, args.actor = args.work.resolve(), args.config.resolve(), args.actor.resolve()
    out = (args.output or args.work / f"report_{uuid.uuid4().hex[:6]}").resolve()
    out.mkdir(parents=True, exist_ok=False)
    results, errors = {}, {}
    with ThreadPoolExecutor(args.jobs) as pool:
        for label, res, err in pool.map(lambda it: run(args, out, it), list(checks())):
            print(label, res if res else f"ERROR {err}", flush=True)
            if res: results[label] = res
            else: errors[label] = err
    std = [l for l in results if results[l]["mode"] == "std"]
    plant = args.work / ("plant" if (args.work / "plant").exists() else ".plant")
    gq = subprocess.run([sys.executable, "-I", str(ROOT / "tools/gait_quality.py"), str(plant) + "/",
                         *[str(out / l) for l in std]], capture_output=True, text=True).stdout
    lines = [f"# M3 policy report", "", f"- actor: `{args.actor}`", f"- config: `{args.config}`", "",
             "| check | mode | speed | profile | passed | completed |", "|---|---|---|---|---|---|"]
    for label, r in results.items():
        lines.append(f"| {label} | {r['mode']} | {r['speed']:.2f} | {r['profile']} | {r['passed']}/{r['trials']} | {r['complete']}/{r['trials']} |")
    total = sum(r["passed"] for r in results.values()); trials = sum(r["trials"] for r in results.values())
    lines += ["", f"Total passed: {total}/{trials}", "", "## Gait quality (std walks)", "", "```", gq.rstrip(), "```"]
    if errors:
        lines += ["", "## Errors", ""] + [f"- {k}: {v}" for k, v in errors.items()]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    (out / "report.json").write_text(json.dumps(dict(results=results, errors=errors), indent=2) + "\n")
    print(f"Report: {out / 'report.md'}")


if __name__ == "__main__":
    main()
