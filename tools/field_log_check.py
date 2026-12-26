#!/usr/bin/env python3
"""Check a real-robot sensor log against the deployment requirements (docs/FIELD_TEST.md 6).

The firmware logs, per 50 Hz tick, the Packet it hands to `runtime.step` (n = 1):
  q (T, 15), dq (T, 13), gyro (T, 10, 3), accel (T, 10, 3), missing (T,),
  optional flip (T,), joint_age (T,), imu_age (T,)  [defaults 0, 0.004, 0.002 s]
and optionally
  status (T,)        estimator status the robot computed (compared with the replay)
  gyro_offset (3,)   boot calibration offset the robot used (else --boot-ticks)
saved with numpy.savez as one .npz file.

Report:
  - packet loss: rate, run-length histogram, longest run, runs longer than 2 ticks
    (the simulation falls on runs of 3+ consecutive missing packets: 60 ms, 10/60 trials)
  - replay of the bundle estimator with the bundle's fault rules: status counts
    (0 ok, 1 stale/innovation, 2 missing, 3 inconsistent, 4 slip, 5 fault), safe-stop ticks,
    and agreement with the logged status if present.

Usage:
  python -B tools/field_log_check.py --bundle myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v13f \\
      --log field_logs/run01.npz [--boot-ticks 100] [--out report.md]
Uses only numpy/scipy (runs where the bundle runs).
"""
import argparse
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

STATUS = {0: "ok", 1: "stale/innovation", 2: "missing", 3: "inconsistent", 4: "slip", 5: "fault"}


def runs(mask):
    """Lengths of consecutive True runs."""
    out, n = [], 0
    for m in mask:
        if m:
            n += 1
        elif n:
            out.append(n)
            n = 0
    if n:
        out.append(n)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--bundle", type=Path, required=True)
    a.add_argument("--log", type=Path, required=True)
    a.add_argument("--boot-ticks", type=int, default=0,
                   help="use the gyro of the first N ticks (robot standing still) as boot calibration")
    a.add_argument("--out", type=Path, help="also write the report here (markdown)")
    args = a.parse_args()

    z = np.load(args.log)
    T = len(z["missing"])
    missing = z["missing"].astype(bool)
    get = lambda k, d: z[k] if k in z.files else np.full(T, d)
    flip, jage, iage = get("flip", False).astype(bool), get("joint_age", 0.004), get("imu_age", 0.002)

    sys.path.insert(0, str(args.bundle.resolve()))
    from m3_runtime import M3Runtime

    rt = M3Runtime(args.bundle)
    from sensor_interface import Packet  # on the path once the runtime loaded the estimator
    if "gyro_offset" in z.files:
        rt.set_gyro_offset(z["gyro_offset"])
    elif args.boot_ticks:
        rt.boot_calibrate(z["gyro"][: args.boot_ticks].reshape(-1, 3))

    status = np.zeros(T, int)
    safe = np.zeros(T, bool)
    for k in range(T):
        p = Packet(k, z["q"][k : k + 1].astype(float), z["dq"][k : k + 1].astype(float),
                   z["gyro"][k : k + 1].astype(float), z["accel"][k : k + 1].astype(float),
                   missing[k : k + 1], flip[k : k + 1], np.asarray(jage[k : k + 1], float),
                   np.asarray(iage[k : k + 1], float))
        safe[k] = rt.update_estimator(p)
        status[k] = int(rt.state["status"][0])
        if k == 0:
            rt.good_packets = 0  # like the simulation: counting starts after the first packet

    lost = runs(missing[1:])
    hist = {}
    for n in lost:
        hist[n] = hist.get(n, 0) + 1
    long_runs = [n for n in lost if n > 2]
    lines = [
        f"# Field log check: {args.log.name}",
        "",
        f"- ticks {T} ({T * 0.02:.1f} s at 50 Hz), bundle `{args.bundle}`",
        f"- missing packets {int(missing[1:].sum())} ({100 * missing[1:].mean():.2f} %), runs {len(lost)}, "
        f"longest {max(lost) if lost else 0} ticks",
        f"- run-length histogram (ticks: count): {dict(sorted(hist.items())) or '{}'}",
        f"- **runs longer than 2 ticks (requirement: none): {len(long_runs)}**"
        + (f" -> lengths {sorted(long_runs, reverse=True)[:10]}" if long_runs else ""),
        f"- replayed estimator status: "
        + ", ".join(f"{STATUS[s]} {int((status == s).sum())}" for s in range(6) if (status == s).any()),
        f"- safe-stop ticks (fault longer than 2 x recovery): {int(safe.sum())}"
        + (f", first at tick {int(np.argmax(safe))}" if safe.any() else ""),
    ]
    if "status" in z.files:
        agree = (z["status"].astype(int) == status)
        lines.append(f"- logged vs replayed status agreement: {int(agree.sum())}/{T}"
                     + ("" if agree.all() else f", first difference at tick {int(np.argmin(agree))}"))
    verdict = "PASS" if not long_runs and not safe.any() else "CHECK"
    lines += ["", f"Verdict: **{verdict}** (no loss run over 2 ticks and no safe stop)."]
    text = "\n".join(lines)
    print(text)
    if args.out:
        args.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
