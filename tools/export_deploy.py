"""Export a trained M3 policy as a self-contained deployment bundle for the real robot.

Bundle contents (no torch / MuJoCo needed on the robot):
  policy.npz        actor MLP weights + observation scale (numpy forward in m3_runtime.py)
  deploy.json       home pose, action scale, estimator setting, safety options, layout notes
  M3.json           body / kinematics spec for the state estimator
  estimator/        state estimator sources (numpy + scipy)
  m3_runtime.py     runtime loop (see its docstring)

Usage:
  python -B tools/export_deploy.py --work myeongyul_runs/<prepared run> \
      --config configs/m3_e2e_v13e_terrain_hold_ft.json \
      --checkpoint myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt \
      --out myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle
"""
import argparse, json, shutil, sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
ESTIMATOR_FILES = ["state_estimator.py", "kinematics.py", "contact_estimation.py",
                   "confidence_monitor.py", "sensor_interface.py"]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--work", type=Path, required=True)
    a.add_argument("--config", type=Path, required=True)
    a.add_argument("--checkpoint", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    args = a.parse_args()
    from m3_e2e import prepare, read_config
    from simulator.m3_env import M3Env, ACTOR_SIZE

    c = read_config(args.config)
    target = prepare(args.work.resolve())
    env = M3Env(target, dict(c, environments=1, threads=1), 0, evaluation=True)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    actor = torch.load(args.checkpoint, map_location="cpu", weights_only=False)["actor"]
    weights = {"scale": actor["scale"].numpy()}
    for i, k in enumerate((0, 2, 4, 6)):
        weights[f"W{i}"] = actor[f"net.{k}.weight"].float().numpy()
        weights[f"b{i}"] = actor[f"net.{k}.bias"].float().numpy()
    np.savez(out / "policy.npz", **weights)
    deploy = dict(
        source_checkpoint=str(args.checkpoint.resolve()),
        source_config=str(args.config.resolve()),
        home_rad=np.asarray(env.e.home, dtype=float).reshape(-1)[:13].tolist(),
        action_scale_rad=np.broadcast_to(np.asarray(c["action_scale_rad"], float), (13,)).tolist(),
        estimator_predict=float(env.settings["base"]["predict"]),
        fault_recovery_steps=int(c.get("fault_recovery_steps", 0)),
        fault_hold_action=bool(c.get("fault_hold_action", False)),
        missing_extrapolate=bool(c.get("missing_extrapolate", False)),
        contact_filter=int(c.get("contact_filter", 0)),
        gyro_boot_calibration=bool(c.get("gyro_boot_calibration", False)),
        policy_hz=50,
        actor_observations=ACTOR_SIZE,
        joint_order=["torso_yaw", "l_hip_yaw", "l_hip_roll", "l_hip_pitch", "l_knee", "l_ankle_pitch",
                     "l_ankle_roll", "r_hip_yaw", "r_hip_roll", "r_hip_pitch", "r_knee",
                     "r_ankle_pitch", "r_ankle_roll"],
        notes="targets = home_rad + offset; gyro in sensor frame; packet layout = estimator/sensor_interface.Packet (n = 1).",
    )
    (out / "deploy.json").write_text(json.dumps(deploy, indent=2))
    shutil.copy2(Path(target) / "Configs/M3.json", out / "M3.json")
    (out / "estimator").mkdir()
    for f in ESTIMATOR_FILES:
        shutil.copy2(Path(target) / "Source" / f, out / "estimator" / f)
    shutil.copy2(ROOT / "deploy/m3_runtime.py", out / "m3_runtime.py")
    if deploy["contact_filter"]:
        # The runtime imports the same support-decision filter the simulation used.
        shutil.copy2(ROOT / "simulator/contact_filter.py", out / "estimator" / "contact_filter.py")
    print(out)


if __name__ == "__main__":
    main()
