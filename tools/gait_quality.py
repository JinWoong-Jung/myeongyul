"""Gait-quality checklist from evaluation traces (monitoring tool, not in the fingerprint).

Usage: python -I tools/gait_quality.py <run>/.plant/ <evaluation dir with traces/> [...]
e.g.   python -I tools/gait_quality.py myeongyul_runs/m3_e2e_v10i/.plant/ \
           myeongyul_runs/m3_e2e_v10i/M3_E2E/evaluations/transitions_004000000/command_040

Uses the steady part of each trial (3 s to the end, or the walking segments of a cycle trial)
and flags the abnormal gaits the project must avoid. Thresholds (leg length L = 0.22 m):
  shuffle   mean step length (speed / cadence) < 0.30 L (6.6 cm) at >= 0.30 m/s, or cadence > 5.5/s
  drag      a foot's median swing clearance < 0.8 cm, or left/right clearance ratio < 0.6
  narrow    stance width < 8.5 cm (home 10.5 cm)
  toe       toe-in or toe-out beyond 10 deg on either foot
  sway      detrended lateral COM RMS > 1.5 cm, or trunk roll oscillation (std) > 4 deg
            (the table also shows the mean roll lean, which is not a sway)
  asym      left/right step time difference > 8 %, or step length difference > 15 %
            (step length = forward distance between consecutive loaded-stance foot placements)
  drift     |course| > 3 deg, or max lateral deviation > 8 cm
"""
import sys, glob, json, csv, numpy as np, mujoco

MASS, L, DT = 2.903233, 0.22, 0.02
P = sys.argv[1]
m = mujoco.MjModel.from_xml_path(P + "Models/M3.xml"); d = mujoco.MjData(m)
names = json.load(open(P + "Inputs/control.json"))["names"]

def toe(side):
    R = d.xmat[m.body(f"{side}_foot").id].reshape(3, 3); f = R @ np.array([0, -1, 0])
    a = np.degrees(np.arctan2(f[0], -f[1]))
    return a if side == "l" else -a   # + = toe out for both feet

def yaw_of(q):
    return np.arctan2(2 * (q[3] * q[6] + q[4] * q[5]), 1 - 2 * (q[5] ** 2 + q[6] ** 2))

def trial(path, row):
    z = np.load(path); pose = z["pose"]; com = z["com"]; cmd = z["command"]
    grf = z["grf"].mean(1) / (MASS * 9.81); contact = grf >= 0.05
    walking = (cmd >= 0.9 * cmd.max()) & (np.arange(len(cmd)) >= 150)
    idx = np.flatnonzero(walking)
    if len(idx) < 100:
        return None
    feet, width, tl, tr, roll = [], [], [], [], []
    for k, q in enumerate(pose):
        d.qpos[:] = q; mujoco.mj_kinematics(m, d)
        l, r = d.geom_xpos[m.geom("l_sole").id].copy(), d.geom_xpos[m.geom("r_sole").id].copy()
        feet.append((l, r))
        if walking[k]:
            yaw = yaw_of(q); left = np.array([np.cos(yaw), np.sin(yaw), 0.0])
            width.append(100 * (l - r) @ left)
            d.qpos[:3] = 0; d.qpos[3:7] = [1, 0, 0, 0]; mujoco.mj_kinematics(m, d)
            tl.append(toe("l")); tr.append(toe("r"))
            d.qpos[:] = q; mujoco.mj_kinematics(m, d)
            up = d.xmat[m.body("pelvis").id].reshape(3, 3)[:, 2]
            roll.append(np.degrees(np.arcsin(np.clip(up @ left, -1, 1))))
    feet = np.array(feet)  # (T, 2 feet, 3)
    # Touchdowns after >= 60 ms of swing, inside the walking window.
    td = []
    for s in range(2):
        for a in np.flatnonzero(np.diff(contact[:, s].astype(int)) == 1) + 1:
            if walking[a] and not contact[max(0, a - 3):a, s].any():
                td.append((a, s))
    td.sort()
    seconds = walking.sum() * DT
    # Foot placement = mean sole position while that foot carries > 30 % BW in the stance
    # that starts at the touchdown (robust to the light first contact and early slide).
    def placement(a, s):
        b = a
        while b < len(contact) and contact[b, s]:
            b += 1
        loaded = np.arange(a, b)[grf[a:b, s] > 0.3]
        return feet[loaded if len(loaded) else np.arange(a, max(a + 1, b)), s].mean(0)
    times = {0: [], 1: []}; lengths = {0: [], 1: []}
    for (a0, s0), (a1, s1) in zip(td, td[1:]):
        if s1 != s0 and walking[a0:a1 + 1].all():
            times[s1].append((a1 - a0) * DT)
            yaw = yaw_of(pose[a1]); fwd = np.array([np.sin(yaw), -np.cos(yaw), 0.0])
            lengths[s1].append(100 * (placement(a1, s1) - placement(a0, s0)) @ fwd)
    clearance = {0: [], 1: []}
    for s in range(2):
        sw = (~contact[:, s]) & walking; edges = np.diff(np.r_[0, sw.astype(int), 0])
        for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if b - a >= 3:
                clearance[s].append(100 * (feet[a:b, s, 2].max() - feet[idx, s, 2].min()))
    lat = com[idx, 0] - np.polyval(np.polyfit(idx, com[idx, 0], 1), idx)
    med = lambda v: float(np.median(v)) if len(v) else float("nan")
    mean = lambda v: float(np.mean(v)) if len(v) else float("nan")
    # means, not medians: step times are quantized to the 20 ms trace step
    pair = lambda v: abs(mean(v[0]) - mean(v[1])) / max(1e-9, (mean(v[0]) + mean(v[1])) / 2) * 100
    return dict(
        speed=float(row["actual_m_s"]), course=float(row["course_deg"]),
        lateral=100 * float(row["max_lateral_m"]),
        cadence=len([t for t in td if walking[t[0]]]) / seconds,
        step_l=med(lengths[0]), step_r=med(lengths[1]),
        clear_l=med(clearance[0]), clear_r=med(clearance[1]),
        width=float(np.mean(width)), toe_l=float(np.mean(tl)), toe_r=float(np.mean(tr)),
        sway=float(np.sqrt(np.mean(lat ** 2)) * 100), roll=float(np.std(roll)), lean=float(np.mean(roll)),
        time_asym=pair(times), length_asym=pair(lengths),
    )

def flags(r):
    f = []
    step = r["speed"] / max(r["cadence"], 1e-6) * 100
    if (r["speed"] >= 0.30 and step < 0.30 * L * 100) or r["cadence"] > 5.5: f.append("shuffle")
    if min(r["clear_l"], r["clear_r"]) < 0.8 or min(r["clear_l"], r["clear_r"]) / max(r["clear_l"], r["clear_r"]) < 0.6: f.append("drag")
    if r["width"] < 8.5: f.append("narrow")
    if max(abs(r["toe_l"]), abs(r["toe_r"])) > 10: f.append("toe")
    if r["sway"] > 1.5 or r["roll"] > 4: f.append("sway")
    if r["time_asym"] > 8 or r["length_asym"] > 15: f.append("asym")
    if abs(r["course"]) > 3 or r["lateral"] > 8: f.append("drift")
    return f

print(f"{'evaluation':42s} {'v':>5s} {'cad':>4s} {'stepL/R cm':>11s} {'clearL/R cm':>11s} {'width':>5s} {'toeL/R':>11s} {'sway':>4s} {'roll':>4s} {'lean':>5s} {'asym t/l %':>10s}  flags")
for path in sys.argv[2:]:
    rows = {r["id"]: r for r in csv.DictReader(open(path + "/metrics.csv"))}
    res = [x for x in (trial(f, rows[f.split("/")[-1][:-4]]) for f in sorted(glob.glob(path + "/traces/*.npz"))) if x]
    if not res:
        print(f"{path[-42:]:42s} (no steady walking)"); continue
    a = {k: float(np.nanmean([x[k] for x in res])) for k in res[0]}
    fl = sorted({g for x in res for g in flags(x)})
    print(f"{'/'.join(path.rstrip('/').split('/')[-2:])[-42:]:42s} {a['speed']:5.3f} {a['cadence']:4.2f} {a['step_l']:5.1f}/{a['step_r']:<5.1f} {a['clear_l']:5.2f}/{a['clear_r']:<5.2f} {a['width']:5.1f} {a['toe_l']:+5.1f}/{a['toe_r']:+5.1f} {a['sway']:4.2f} {a['roll']:4.1f} {a['lean']:+5.1f} {a['time_asym']:4.1f}/{a['length_asym']:<4.1f}  {','.join(fl) if fl else 'OK'}")
