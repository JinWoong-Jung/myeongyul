"""Gait-quality metrics from M3 evaluation traces (50 Hz, not a pass criterion).

Usage: python3 tools/gait_metrics.py <evaluation dir with traces/> [...]
e.g. myeongyul_runs/m3_e2e_v4/M3_E2E/evaluations/transitions_004000000/reference_035
step_L = step length / leg length (0.22 m). stepCV = step-time variation. LRasym = left/right step-time asymmetry.
"""
import sys, glob, numpy as np
from pathlib import Path
MASS, L, DT = 2.903233, 0.22, 0.02
def analyze(path):
    z = np.load(path); s = 150
    grf = z["grf"].mean(1) / (MASS * 9.81)            # (T,2) per-foot load in BW
    c = grf >= 0.05
    td = []                                            # touchdowns (step index, side)
    for side in range(2):
        on = np.flatnonzero(np.diff(c[:, side].astype(int)) == 1) + 1
        for a in on:
            if a >= s and not c[max(0, a - 3):a, side].any():   # >=60 ms swing before touchdown
                td.append((a, side))
    td.sort()
    t = np.array([a for a, _ in td]) * DT; sides = np.array([b for _, b in td])
    step_t = np.diff(t); alt = np.mean(sides[1:] != sides[:-1])
    com = z["com"]; dur = (len(com) - 1 - s) * DT
    v = -(com[-1, 1] - com[s, 1]) / dur
    cad = len(td) / dur
    lat = com[s:, 0]
    # per-stride lateral sway: peak-to-peak between same-foot touchdowns
    left = t[sides == 0] / DT
    sway = [np.ptp(com[int(a):int(b), 0]) for a, b in zip(left[:-1], left[1:])]
    sp = z["speed"][s:]
    lr = [step_t[(sides[1:] == k)].mean() for k in (0, 1)]
    return dict(v=v, cadence=cad, step_len_cm=100 * v / cad, step_L=v / cad / L,
                step_cv=100 * step_t.std() / step_t.mean(), lr_asym=100 * abs(lr[0] - lr[1]) / np.mean(lr),
                alt=100 * alt, sway_cm=100 * np.mean(sway), tilt_rms=np.sqrt(np.mean(z["tilt"][s:] ** 2)),
                speed_cv=100 * sp.std() / max(abs(sp.mean()), 1e-6), ds=100 * np.mean(c[s:].all(1)),
                flight=100 * np.mean(~c[s:].any(1)))
for d in sys.argv[1:]:
    rows = [analyze(p) for p in sorted(glob.glob(d + "/traces/*.npz"))]
    m = {k: np.mean([r[k] for r in rows]) for k in rows[0]}
    label = "/".join(Path(d).resolve().parts[-2:])
    print(f"{label:40s} v={m['v']:.3f} cad={m['cadence']:.2f}/s step={m['step_len_cm']:.1f}cm ({m['step_L']:.2f}L) "
          f"stepCV={m['step_cv']:.1f}% LRasym={m['lr_asym']:.1f}% alt={m['alt']:.0f}% sway={m['sway_cm']:.1f}cm tiltRMS={m['tilt_rms']:.1f}° speedCV={m['speed_cv']:.0f}% DS={m['ds']:.0f}% flight={m['flight']:.1f}%")
