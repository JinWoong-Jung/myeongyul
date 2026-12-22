"""Where and why joints saturate (monitoring tool, not in the fingerprint).

Usage: python -B tools/saturation_regimes.py <work dir> "label|actor.jit|config.json|speed" [...]
Columns: share of saturated substeps in stance vs swing; regime: static hold / drive (torque-speed curve) / brake;
demand/cap = median PD demand over available torque when saturated; |tau|rms/hold; |dq|p95 and the torque cap there
relative to hold. Saturation = PD demand (raw) exceeding the native envelope (sensor_plant.cpp).
"""
import sys, json, numpy as np, torch
from pathlib import Path
sys.path.insert(0, "/Users/jinwoong/myeongyul"); sys.path.insert(0, "/Users/jinwoong/myeongyul/tools")
import m3_e2e, simulator.m3_env as M
target = m3_e2e.prepare(Path(sys.argv[1]))
names = ["torso_yaw","L_hip_yaw","L_hip_roll","L_hip_pitch","L_knee","L_ank_pitch","L_ank_roll","R_hip_yaw","R_hip_roll","R_hip_pitch","R_knee","R_ank_pitch","R_ank_roll"]
side = [None] + [0]*6 + [1]*6
for label, actor_path, cfg_path, speed in [a.split("|") for a in sys.argv[2:]]:
    speed = float(speed); actor = torch.jit.load(actor_path).eval(); c = json.load(open(cfg_path))
    env = M.M3Env(target, dict(c, environments=2, episode_steps=1000), 61003, evaluation=True)
    env.set_stage(dict(speeds=[speed], profiles=["nominal"], cycle_probability=0.0)); env.reset()
    T = {k: [] for k in ("raw", "applied", "lower", "upper", "dq", "grf")}
    for step in range(650):
        obs, _ = env.observations()
        with torch.inference_mode(): env.step(actor(torch.as_tensor(obs)).numpy())
        if step >= 150:
            for k in T: T[k].append(np.array(env.last_trace[k], dtype=float))
    T = {k: np.concatenate(v, 0).reshape(-1, v[0].shape[-1]) if k != "grf" else np.concatenate(v, 0).reshape(-1, 2) for k, v in T.items()}
    sat = np.abs(T["raw"] - T["applied"]) > 1e-5
    load = T["grf"] / (env.mass * 9.81) > 0.05
    hold = np.array([np.abs(T["upper"][np.abs(T["dq"][:, i]) < 0.02, i]).max() if (np.abs(T["dq"][:, i]) < 0.02).any() else np.nan for i in range(13)])
    print(f"\n== {label} @ {speed} m/s  (hold torque estimated from low-speed bound)")
    print(f"{'joint':12s} {'sat%':>5s} {'stance':>6s} {'swing':>6s} | {'hold':>6s} {'drive':>6s} {'brake':>6s} | {'demand/cap':>10s} {'|tau|rms/hold':>13s} {'|dq|p95':>7s} {'cap@p95/hold':>12s}")
    for i in range(13):
        s = sat[:, i]
        if s.mean() < 0.05: continue
        v, raw = T["dq"][:, i], T["raw"][:, i]
        st = load[:, side[i]] if side[i] is not None else np.ones(len(v), bool)
        static = np.abs(v) < 0.024; brake = (~static) & (raw * v < 0); drive = (~static) & ~brake
        cap = np.where(raw > 0, T["upper"][:, i], -T["lower"][:, i])
        p95 = np.percentile(np.abs(v), 95); near = np.abs(np.abs(v) - p95) < 0.1 * p95 + 1e-3
        print(f"{names[i]:12s} {100*s.mean():5.1f} {100*(s&st).sum()/s.sum():5.0f}% {100*(s&~st).sum()/s.sum():5.0f}% | "
              f"{100*(s&static).sum()/s.sum():5.0f}% {100*(s&drive).sum()/s.sum():5.0f}% {100*(s&brake).sum()/s.sum():5.0f}% | "
              f"{np.median(np.abs(raw[s]) / np.maximum(cap[s], 1e-6)):10.2f} {np.sqrt(np.mean(T['applied'][:, i]**2))/hold[i]:13.2f} {p95:7.2f} {np.median(np.abs(T['upper'][near, i] if True else 0))/hold[i]:12.2f}")
