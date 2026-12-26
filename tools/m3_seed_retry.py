#!/usr/bin/env python3
"""Train from scratch and move to the next seed when walking is not discovered early.

Some seeds never discover walking (e.g. seed 73521 with configs/m3_e2e_v13.json, PROGRESS
2026-12-23/24). Every logged scratch run shows it at 1M transitions already: runs that later
walked had 200+ alternating landings per update window at the 0.20 m/s goal, failed runs had 0
(v13h seed 2/3/4: 228/231/211, v12: 208; v13g/v13h/v13s seed 73521: 0).

For each seed in turn this wrapper writes a copy of the config with that seed next to the work
directory, runs `tools/m3_e2e.py train` in a new process group, and at --check-at transitions
averages `goal_020_alternating_landings` over the last 100k transitions of
`M3_E2E/logs/training.jsonl`. Below --min-alternating the run is stopped, its work directory is
renamed to `<work>_failed_nowalk`, and the next seed starts. A passing run trains to the end.

Usage:
  python -B tools/m3_seed_retry.py --work myeongyul_runs/m3_e2e_vX_e2e \\
      --config configs/m3_e2e_v13.json --seeds 73521,20261223,31415,27182 \\
      -- --transitions 20000000 --no-video

Not part of the training fingerprint (does not change tools/m3_e2e.py, rl/, simulator/).
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def alternating(log, check_at, window=100_000):
    """Mean goal_020 alternating landings in (check_at - window, check_at], or None."""
    if not log.exists():
        return None
    rows = []
    reached = False
    for line in log.read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue  # line being written
        t = r.get("total_transitions", 0)
        if t >= check_at:
            reached = True
        if check_at - window < t <= check_at:
            rows.append(r.get("goal_020_alternating_landings") or 0)
    if not reached or not rows:
        return None
    return sum(rows) / len(rows)


def stop(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=60)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--work", type=Path, required=True, help="work dir base; seed suffix added")
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--seeds", required=True, help="comma list, tried in order")
    a.add_argument("--check-at", type=int, default=1_000_000)
    a.add_argument("--min-alternating", type=float, default=50.0)
    a.add_argument("--poll", type=float, default=30.0, help="seconds between log checks")
    a.add_argument("--python", default=sys.executable)
    a.add_argument("train_args", nargs=argparse.REMAINDER, help="after --: passed to train")
    args = a.parse_args()
    extra = [x for x in args.train_args if x != "--"]
    base = json.loads(args.config.read_text())
    for seed in [int(s) for s in args.seeds.split(",")]:
        work = args.work.resolve().with_name(f"{args.work.name}_seed{seed}")
        if work.exists():
            sys.exit(f"{work} already exists; remove it or choose another --work")
        cfg_path = work.with_name(work.name + ".config.json")
        cfg_path.write_text(json.dumps({**base, "seed": seed}, indent=2, ensure_ascii=False))
        cmd = [args.python, "-B", str(ROOT / "tools/m3_e2e.py"), "--work", str(work),
               "--config", str(cfg_path), "train", *extra]
        print(f"[seed {seed}] {' '.join(cmd)}", flush=True)
        proc = subprocess.Popen(cmd, cwd=ROOT, start_new_session=True)

        def forward(signum, frame, proc=proc):
            # The training runs in its own process group: stop it with the wrapper.
            stop(proc)
            sys.exit(128 + signum)

        signal.signal(signal.SIGTERM, forward)
        signal.signal(signal.SIGINT, forward)
        log = work / "M3_E2E/logs/training.jsonl"
        verdict = None
        while proc.poll() is None:
            time.sleep(args.poll)
            if verdict is None:
                value = alternating(log, args.check_at)
                if value is not None:
                    verdict = value >= args.min_alternating
                    print(f"[seed {seed}] alternating landings at {args.check_at:,}: "
                          f"{value:.0f} -> {'continue' if verdict else 'no walking, next seed'}",
                          flush=True)
                    if not verdict:
                        stop(proc)
                        failed = work.with_name(work.name + "_failed_nowalk")
                        work.rename(failed)
                        print(f"[seed {seed}] moved to {failed}", flush=True)
        if verdict is False:
            continue
        print(f"[seed {seed}] training ended with code {proc.returncode}", flush=True)
        sys.exit(proc.returncode)
    sys.exit("no seed discovered walking")


if __name__ == "__main__":
    main()
