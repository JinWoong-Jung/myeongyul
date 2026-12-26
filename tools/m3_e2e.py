"""Standalone M3 from-scratch PPO, checkpoint/resume, evaluation and CPU benchmark."""

from __future__ import annotations
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import uuid

try:
    import resource
except ImportError:
    resource = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from simulator.m3_env import M3Env, ACTOR_SIZE, CRITIC_SIZE, MIRROR_ORDER, MIRROR_SIGN
from rl.m3_ppo import PPO
from rl.evaluation import evaluate, criteria_rank, video
from run import build

SCHEMA = "m3-e2e-1"
SOURCE = ROOT / "research/Phase6_0_Dynamic_Model_Reconciliation"
RUNTIME_FILES = (
    "Models/M3.xml",
    "Configs/M3.json",
    "Configs/experiment.json",
    "Inputs/plant.npz",
    "Inputs/control.json",
    "Inputs/H1.json",
    "Inputs/Selected.json",
    "Source/common.py",
    "Source/experiment.py",
    "Source/sensor_interface.py",
    "Source/state_estimator.py",
    "Source/kinematics.py",
    "Source/contact_estimation.py",
    "Source/confidence_monitor.py",
    "Source/locomotion_controller.py",
    "Source/video_base.py",
    "Source/videos.py",
    "Source/build_sensor.cmd",
    "Source/legacy/runtime.py",
    "Source/legacy/native.py",
    "Source/legacy/integrate.py",
    "Source/legacy/simulate.py",
    "Source/legacy/timing.py",
    "Source/legacy/walk324.py",
    "Source/legacy/sensor_plant.cpp",
)
PROFILES = {
    "nominal",
    "delay",
    "bias",
    "mount",
    "friction",
    "backlash",
    "drop",
    "low_voltage",
    "weak_drive",
    "impact",
    "wood",
    "marble",
    "grass",
    "grass_rough",
    "slippery",
    "arms",
    "arm_gestures",
}


def prepare(work):
    work = work.resolve()
    if work == ROOT or (
        ROOT in work.parents and not work.is_relative_to(ROOT / "myeongyul_runs")
    ):
        raise ValueError(
            "Use a dedicated work directory under myeongyul_runs or outside the repository"
        )
    marker = work / ".m3-e2e-work"
    target = work / ("plant" if (work / "plant").exists() else ".plant")
    if not marker.exists():
        if work.exists() and any(work.iterdir()):
            raise ValueError("Use a new, empty work directory")
        work.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(ROOT))
    elif marker.read_text() != str(ROOT):
        raise ValueError("Work directory belongs to a different project")
    if not target.exists():
        temp = work / (".copying-" + uuid.uuid4().hex[:8])
        temp.mkdir()
        try:
            for rel in RUNTIME_FILES:
                path = temp / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(SOURCE / rel, path)
            shutil.copytree(SOURCE / "Models/meshes", temp / "Models/meshes")
            temp.rename(target)
        finally:
            if temp.exists():
                shutil.rmtree(temp)
    env = dict(
        os.environ,
        PYTHONDONTWRITEBYTECODE="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
    )
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    env["CONDA_PREFIX"] = str(Path(sys.executable).parent.parent)
    build(target, "m3", env, False)
    os.environ.update(env)
    return target


def fingerprint(target):
    files = [target / p for p in RUNTIME_FILES] + sorted(
        (target / "Models/meshes").rglob("*")
    )
    files += [
        ROOT / "tools/m3_e2e.py",
        ROOT / "tools/native_build.py",
        ROOT / "tools/native/CMakeLists.txt",
        *sorted((ROOT / "rl").glob("*.py")),
        *sorted((ROOT / "simulator").glob("*.py")),
    ]
    rows = [
        (p.name, hashlib.sha256(p.read_bytes()).hexdigest())
        for p in files
        if p.is_file()
    ]
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def read_config(path):
    c = validate_config(json.loads(path.read_text()))
    validate_phases(c)
    return c


PHASE_KEYS = ("transitions", "restart", "run", "init_mix")


def phase_starts(c):
    """Indices of the stages that open a run phase: 0 and every stage with "restart"."""
    return [0] + [i for i, s in enumerate(c["curriculum"]) if i and s.get("restart")]


def run_config(c, stage):
    """Effective configuration of the run phase that contains `stage`.

    Single-run lineage configs (stage keys "restart"/"run"): a stage with "restart" starts a
    new phase exactly like a fresh `train --init <previous weights> --stage <it>` run of a
    config whose top level is the base config updated by the stage's "run" overrides and whose
    curriculum is the phase's stages. Without any "restart" stage this returns c itself, so
    every existing configuration runs unchanged.
    """
    starts = phase_starts(c)
    if len(starts) == 1:
        return c
    first = max(i for i in starts if i <= stage)
    later = [i for i in starts if i > first]
    end = later[0] if later else len(c["curriculum"])
    run = dict(c["curriculum"][first].get("run", {})) if first else {}
    return {**c, **run, "curriculum": c["curriculum"][first:end]}


def validate_phases(c):
    stages = c["curriculum"]
    step = c["environments"] * c["rollout_steps"]
    names = [s["name"] for s in stages]
    if len(set(names)) != len(names):
        raise ValueError("Stage names must be unique")
    seen = set()
    for i, s in enumerate(stages):
        if "transitions" in s and (type(s["transitions"]) is not int or s["transitions"] <= 0 or s["transitions"] % step):
            raise ValueError(f"{s['name']}: transitions must be a positive multiple of {step}")
        if ("run" in s or "init_mix" in s) and not s.get("restart"):
            raise ValueError(f"{s['name']}: run / init_mix need restart")
        if s.get("restart") and i == 0:
            raise ValueError("The first stage cannot restart")
        if "run" in s and (not isinstance(s["run"], dict) or "curriculum" in s["run"]):
            raise ValueError(f"{s['name']}: run must be a dict of top-level overrides")
        for ref, w in s.get("init_mix", []):
            if ref not in seen or not (isinstance(w, (int, float)) and w > 0):
                raise ValueError(f"{s['name']}: init_mix entries are [earlier stage, weight > 0]")
        seen |= {s["name"], s["name"] + "@start"}
    for ref, w in c.get("final_mix", []):
        if ref not in seen or not (isinstance(w, (int, float)) and w > 0):
            raise ValueError("final_mix entries are [stage or stage@start, weight > 0]")
    if len(phase_starts(c)) > 1:
        for i in phase_starts(c):
            validate_config(run_config(c, i))


def validate_config(c):
    for k in (
        "seed",
        "environments",
        "threads",
        "episode_steps",
        "rollout_steps",
        "epochs",
        "minibatches",
        "evaluation_interval",
        "checkpoint_interval",
        "curriculum_patience",
    ):
        if type(c[k]) is not int or c[k] < 1:
            raise ValueError(f"Invalid {k}")
    if (
        c["minibatches"] > c["environments"] * c["rollout_steps"]
        or c["rollout_steps"] > c["episode_steps"]
    ):
        raise ValueError("Invalid rollout/minibatch sizes")
    for k in (
        "learning_rate",
        "min_lr",
        "max_lr",
        "target_kl",
        "max_grad_norm",
    ):
        if not np.isfinite(c[k]) or c[k] <= 0:
            raise ValueError(f"Invalid {k}")
    # Only reward_version 10 remains (v1-v9 were removed on 2026-12-23; the code is in
    # myeongyul_runs/code_snapshot_before_reward_cleanup/).
    if c.get("reward_version") != 10:
        raise ValueError(
            "Only reward_version 10 is supported; older versions need "
            "myeongyul_runs/code_snapshot_before_reward_cleanup"
        )
    action_scale = np.asarray(c["action_scale_rad"], dtype=float)
    if (
        action_scale.shape not in ((), (13,))
        or not np.isfinite(action_scale).all()
        or np.any(action_scale <= 0)
    ):
        raise ValueError(
            "action_scale_rad must be a positive scalar or 13-element vector"
        )
    if (
        action_scale.shape != (13,)
        or not np.allclose(action_scale[1:7], action_scale[7:13])
    ):
        raise ValueError("action_scale_rad must be a symmetric 13-axis vector")
    if (
        not c["min_lr"] <= c["learning_rate"] <= c["max_lr"]
        or not 0 < c["curriculum_pass_rate"] <= 1
        or not 0 < c["discount"] <= 1
        or not 0 <= c["gae_lambda"] <= 1
    ):
        raise ValueError("Invalid PPO or curriculum settings")
    for k in ("mirror_weight", "entropy_cost", "value_cost", "clip"):
        if not np.isfinite(c[k]) or c[k] < 0:
            raise ValueError(f"Invalid {k}")
    if "min_action_std" in c and not (
        isinstance(c["min_action_std"], (int, float))
        and 0.005 <= c["min_action_std"] <= 0.2
    ):
        raise ValueError("min_action_std must be between 0.005 and 0.2")
    if "max_action_std" in c and not (
        isinstance(c["max_action_std"], (int, float))
        and c.get("min_action_std", 0.05) < c["max_action_std"] <= 0.7
    ):
        raise ValueError("max_action_std must be above min_action_std and at most 0.7")
    if c.get("lead_cue", False):
        raise ValueError("lead_cue was removed (no effect in v10g)")
    if not isinstance(c.get("gate_all_speeds", False), bool):
        raise ValueError("gate_all_speeds must be a boolean")
    # gait_cadence_hz is no longer read (older configs may still carry it).
    points = c.get("gait_cadence_points")
    if (
        not isinstance(points, list)
        or len(points) < 2
        or any(len(p) != 2 or not 0 <= p[0] <= 0.4 or not 1 <= p[1] <= 8 for p in points)
        or any(a[0] >= b[0] for a, b in zip(points, points[1:]))
    ):
        raise ValueError("gait_cadence_points must be [[speed, hz], ...] with increasing speeds")
    # Optional per-stage overrides: a curriculum stage may carry "reward" (weights) and
    # "reward_options" that replace the base values while that stage trains (evaluation
    # never uses them). A scratch run needs light hardware costs until it walks.
    option_sets = [c.get("reward_options", {})] + [
        dict(c.get("reward_options", {}), **s.get("reward_options", {}))
        for s in c["curriculum"]
    ]
    for options in option_sets:
        if (
            not isinstance(options, dict)
            or not set(options)
            <= {
                "speed_judge",
                "overshoot_after_ramp",
                "stand_home_weight",
                "stand_home_cap",
                "step_symmetry",
                "toe_cap",
                "stand_home_yaw",
                "tracking_width",
                "roll_weight",
                "wide_threshold",
                "roll_steady",
                "step_time_symmetry",
                "saturation_joint_weights",
                "saturation_barrier",
            }
            or not (
                isinstance(options.get("toe_cap", 1.0), (int, float))
                and 1 <= options.get("toe_cap", 1.0) <= 10
            )
            or options.get("step_symmetry", False) not in (False, True, "linear")
            or not isinstance(options.get("roll_steady", False), bool)
            or not isinstance(options.get("step_time_symmetry", False), bool)
            or not (
                options.get("saturation_barrier") is None
                or (isinstance(options["saturation_barrier"], (int, float)) and 0.05 <= options["saturation_barrier"] <= 0.3)
            )
            or not (
                options.get("saturation_joint_weights") is None
                or (
                    isinstance(options["saturation_joint_weights"], list)
                    and len(options["saturation_joint_weights"]) == 13
                    and all(isinstance(x, (int, float)) and 0 <= x <= 10 for x in options["saturation_joint_weights"])
                )
            )
            or not (
                options.get("wide_threshold") is None
                or (isinstance(options["wide_threshold"], (int, float)) and 0.09 <= options["wide_threshold"] <= 0.15)
            )
            or not (
                isinstance(options.get("roll_weight", 0.0), (int, float))
                and 0 <= options.get("roll_weight", 0.0) <= 10
            )
            or not (
                isinstance(options.get("tracking_width", 0.05), (int, float))
                and 0.01 <= options.get("tracking_width", 0.05) <= 0.1
            )
            or not (
                isinstance(options.get("stand_home_yaw", 1.0), (int, float))
                and 1 <= options.get("stand_home_yaw", 1.0) <= 10
            )
            # Legacy keys: only the behaviour that remains is accepted.
            or options.get("speed_judge", "smoothed") != "smoothed"
            or options.get("overshoot_after_ramp", True) is not True
            or not (
                isinstance(options.get("stand_home_weight", 0.0), (int, float))
                and 0 <= options.get("stand_home_weight", 0.0) <= 10
            )
            or not (
                isinstance(options.get("stand_home_cap", 1.0), (int, float))
                and 1 <= options.get("stand_home_cap", 1.0) <= 10
            )
        ):
            raise ValueError("Invalid reward_options")
    if any(
        "patience" in st and (type(st["patience"]) is not int or st["patience"] < 1)
        for st in c["curriculum"]
    ):
        raise ValueError("Stage patience must be a positive integer")
    if type(c.get("terrain_variants", 1)) is not int or not 1 <= c.get("terrain_variants", 1) <= 16:
        raise ValueError("terrain_variants must be an integer 1..16")
    pool = c.get("evaluation_terrain_variants")
    if pool is not None and (not isinstance(pool, list) or not pool or any(type(v) is not int or not 0 <= v <= 63 for v in pool)):
        raise ValueError("evaluation_terrain_variants must be a non-empty list of integers 0..63")
    if type(c.get("evaluation_terrain_variant", 0)) is not int or not 0 <= c.get("evaluation_terrain_variant", 0) <= 63:
        raise ValueError("evaluation_terrain_variant must be an integer 0..63")
    if type(c.get("critic_warmup_updates", 0)) is not int or not 0 <= c.get("critic_warmup_updates", 0) <= 200:
        raise ValueError("critic_warmup_updates must be an integer 0..200")
    if not isinstance(c.get("boot_calibration_own_rng", False), bool):
        raise ValueError("boot_calibration_own_rng must be a boolean")
    if not 0 <= c.get("low_noise_env_fraction", 0.0) <= 0.9 or not 0 <= c.get("low_noise_scale", 0.3) <= 1:
        raise ValueError("low_noise_env_fraction must be 0..0.9 and low_noise_scale 0..1")
    if c.get("arm_model") not in (None, "f_arm", "f_arm_cad"):
        raise ValueError('arm_model must be "f_arm", "f_arm_cad" or absent')
    arm_cases = ("A", "B", "low", "high")
    if c.get("arm_case", "B") not in arm_cases:
        raise ValueError(f"arm_case must be one of {arm_cases}")
    if "arm_cases" in c and not (
        isinstance(c["arm_cases"], list) and c["arm_cases"] and all(x in arm_cases for x in c["arm_cases"])
    ):
        raise ValueError(f"arm_cases must be a non-empty list of {arm_cases}")
    if ("arm_case" in c or "arm_cases" in c) and c.get("arm_model") != "f_arm_cad":
        raise ValueError('arm_case / arm_cases need arm_model "f_arm_cad"')
    if "arm_mass_kg" in c and not (isinstance(c["arm_mass_kg"], (int, float)) and 0.01 <= c["arm_mass_kg"] <= 0.3):
        raise ValueError("arm_mass_kg must be 0.01..0.3")
    if not isinstance(c.get("fault_hold_action", False), bool):
        raise ValueError("fault_hold_action must be a boolean")
    if not isinstance(c.get("missing_extrapolate", False), bool):
        raise ValueError("missing_extrapolate must be a boolean")
    if c.get("terrain_variant_draw", "uneven") not in ("uneven", "all"):
        raise ValueError('terrain_variant_draw must be "uneven" or "all"')
    cf = c.get("contact_filter", 0)
    if not isinstance(cf, int) or isinstance(cf, bool) or not (cf == 0 or (cf >= 3 and cf % 2)):
        raise ValueError("contact_filter must be 0 (off) or an odd window >= 3")
    if not isinstance(c.get("gyro_boot_calibration", False), bool):
        raise ValueError("gyro_boot_calibration must be a boolean")
    if type(c.get("fault_recovery_steps", 0)) is not int or not 0 <= c.get("fault_recovery_steps", 0) <= 50:
        raise ValueError("fault_recovery_steps must be an integer 0..50 (0 = off)")
    if not isinstance(c.get("save_evaluation_checkpoints", False), bool):
        raise ValueError("save_evaluation_checkpoints must be a boolean")
    if not isinstance(c.get("stop_after_curriculum", False), bool):
        raise ValueError("stop_after_curriculum must be a boolean")
    if type(c.get("parallel_evaluation", 0)) is not int or not 0 <= c.get("parallel_evaluation", 0) <= 16:
        raise ValueError("parallel_evaluation must be an integer worker count (0 = sequential)")
    if not c["curriculum"] or not c["evaluation_seeds"]:
        raise ValueError("Missing curriculum/evaluation seeds")
    # Stages after the first restart belong to later run phases: validate_phases checks their
    # profiles against that phase's own run config (which may add "extra_profiles").
    later = phase_starts(c)[1:]
    first_phase_end = later[0] if later else len(c["curriculum"])
    for i, s in enumerate(c["curriculum"]):
        known = PROFILES | set(c.get("extra_profiles", {})) if i < first_phase_end else None
        if not isinstance(s.get("gyro_boot_calibration", False), bool):
            raise ValueError(f"gyro_boot_calibration in {s['name']} must be a boolean")
        # Optional gate_speeds: the walking speeds whose std evaluation decides the stage
        # under gate_all_speeds (default: every non-zero trained speed). Other trained
        # speeds are still evaluated and recorded, only not required to pass.
        if "gate_speeds" in s and (
            not s["gate_speeds"]
            or not set(s["gate_speeds"]) <= set(s["speeds"]) - {0.0}
            or (s["gate_mode"] == "std" and s["gate_speed"] not in s["gate_speeds"])
        ):
            raise ValueError(f"Invalid gate_speeds in {s['name']}")
        if (
            not s["speeds"]
            or not all(0 <= v <= 0.4 for v in s["speeds"])
            or not s["profiles"]
            or (known is not None and not set(s["profiles"]) <= known)
            or not 0 <= s["cycle_probability"] <= 1
            or s["gate_mode"] not in ("std", "cycle")
            or not 0 < s["gate_speed"] <= 0.4
        ):
            raise ValueError(f"Invalid curriculum {s}")
    keys = {
        "tracking",
        "progress",
        "lateral",
        "path",
        "heading",
        "upright",
        "clearance",
        "slip",
        "action_rate",
        "energy",
        "saturation",
        "impact",
        "collision",
        "termination",
    }
    keys |= {
        "stall",
        "balance",
        "single_support",
        "alternating_step",
        "flight",
        "cadence",
        "symmetry",
        "stance",
    }
    if set(c["reward"]) != keys or any(
        not np.isfinite(x) or x < 0 for x in c["reward"].values()
    ):
        raise ValueError("Invalid reward weights")
    for stage in c["curriculum"]:
        override = stage.get("reward", {})
        if not set(override) <= keys or any(
            not np.isfinite(x) or x < 0 for x in override.values()
        ):
            raise ValueError(f"Invalid reward override in {stage['name']}")
    return c


def weights(learner):
    """Detached CPU copies of the actor and critic weights."""
    return dict(
        actor={k: v.detach().cpu().clone() for k, v in learner.actor.state_dict().items()},
        critic={k: v.detach().cpu().clone() for k, v in learner.critic.state_dict().items()},
    )


def mix(named, entries):
    """Actor average of named weights with normalized weights, critic of the first entry
    (tools/average_policies.py arithmetic)."""
    total = sum(w for _, w in entries)
    parts = [(named[ref], w / total) for ref, w in entries]
    first = parts[0][0]
    return dict(
        actor={k: sum(p["actor"][k].float() * w for p, w in parts) for k in first["actor"]},
        critic={k: v.clone() for k, v in first["critic"].items()},
    )


def save(path, payload):
    temp = path.with_suffix(".tmp")
    torch.save(payload, temp)
    temp.replace(path)


def export(actor, path):
    actor.eval()
    example = torch.zeros(2, ACTOR_SIZE, device=next(actor.parameters()).device)
    with torch.no_grad():
        traced = torch.jit.trace(actor, example)
        torch.testing.assert_close(traced(example), actor(example))
    temp = path.with_suffix(".tmp")
    traced.save(str(temp))
    temp.replace(path)


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def video_arm(c):
    """Arm drawn in videos: v14 CAD arm case name, legacy f_arm mass, or the plant proxy."""
    if c.get("arm_model") == "f_arm_cad":
        return c.get("arm_case", "B")
    if c.get("arm_model") == "f_arm":
        return float(c.get("arm_mass_kg", 0.045))
    return None


def publish_video(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp")
    shutil.copy2(source, temporary)
    temporary.replace(destination)


_EVALUATION_POOL = None


def evaluation_pool(workers):
    """Persistent spawn pool for parallel evaluation (config "parallel_evaluation")."""
    global _EVALUATION_POOL
    if _EVALUATION_POOL is None:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor

        _EVALUATION_POOL = ProcessPoolExecutor(
            workers, mp_context=multiprocessing.get_context("spawn")
        )
    return _EVALUATION_POOL


def evaluation_job(target, config, state, speed, mode, profiles, seeds, out):
    """Worker: rebuild the actor from its weights (same ops and one thread as the trainer,
    so results match a sequential evaluation) and run one evaluation."""
    from rl.m3_ppo import Actor

    torch.set_num_threads(1)
    actor = Actor(config.get("min_action_std", 0.05), config.get("max_action_std", 0.7))
    actor.load_state_dict(state)
    actor.eval()
    return evaluate(Path(target), config, actor, speed, mode, profiles, seeds, Path(out))


def train(args, target, c):
    try:
        from tqdm import tqdm
    except ImportError as exc:
        raise RuntimeError(
            "Install tqdm with python -m pip install -r requirements-training.txt"
        ) from exc

    out = args.work / "M3_E2E"
    legacy_layout = (out / "latest.pt").is_file()
    checkpoints = out if legacy_layout else out / "checkpoints"
    stage_checkpoints = checkpoints if legacy_layout else checkpoints / "curriculum"
    logs = out if legacy_layout else out / "logs"
    latest = checkpoints / "latest.pt"
    step_size = c["environments"] * c["rollout_steps"]
    if args.transitions % step_size or args.transitions <= 0:
        raise ValueError(f"--transitions must be a positive multiple of {step_size}")
    identity = fingerprint(target)
    names = [s["name"] for s in c["curriculum"]]
    # Starting stage decides the run phase (single-run lineage configs, see run_config).
    if args.resume and latest.is_file():
        stage = torch.load(latest, map_location="cpu", weights_only=False)["stage_index"]
    elif args.stage is not None and args.stage in names:
        stage = names.index(args.stage)
    else:
        stage = 0
    c_run = run_config(c, stage)
    learner = PPO(c_run, args.device)
    env = M3Env(target, c_run, c_run["seed"] + 2)
    history = []
    stage_start = 0  # transitions when the current stage began (for stage "transitions" budgets)
    named_weights = {}  # stage end / start weights for init_mix and final_mix
    stage = 0
    streak = 0
    best = None
    stage_best = {}
    last_eval = None
    last_gate = None
    rank_policy = criteria_rank
    gate_all = c.get("gate_all_speeds", False)
    if args.init and args.resume:
        raise ValueError("--init starts a new run; it cannot be combined with --resume")
    names = [s["name"] for s in c["curriculum"]]
    if args.stage is not None:
        if args.resume:
            raise ValueError("--stage applies to a new run; --resume keeps the saved stage")
        if args.stage not in names:
            raise ValueError(f"--stage must be one of {names}")
    if args.resume:
        saved = torch.load(
            latest, map_location="cpu", weights_only=False
        )  # internally generated full state, including NumPy RNG
        if (
            saved["schema"] != SCHEMA
            or saved["config"] != c
            or saved["fingerprint"] != identity
        ):
            raise ValueError(
                "Resume requires the identical config and implementation fingerprint"
            )
        learner.actor.load_state_dict(saved["actor"])
        learner.critic.load_state_dict(saved["critic"])
        learner.optimizer.load_state_dict(saved["optimizer"])
        learner.generator.set_state(saved["generator"])
        history = saved["history"]
        stage = saved["stage_index"]
        learner.stage_low_noise = c["curriculum"][stage].get("low_noise_env_fraction")
        streak = saved["stage_streak"]
        best = saved["best"]
        stage_best = saved["stage_best"]
        last_eval = saved["last_eval"]
        last_gate = saved.get("last_gate")
        stage_start = saved.get("stage_start", 0)
        named_weights = saved.get("named_weights", {})
        env.restore(saved["environment"])
    else:
        if out.exists():
            raise ValueError("Run already exists; choose another --work or --resume")
        out.mkdir()
        checkpoints.mkdir(parents=True, exist_ok=True)
        stage_checkpoints.mkdir(parents=True, exist_ok=True)
        logs.mkdir(parents=True, exist_ok=True)
        initialization = "scratch"
        if args.init:
            source = torch.load(
                args.init.resolve(), map_location="cpu", weights_only=False
            )  # internally generated checkpoint of another M3 run
            if source.get("schema") != SCHEMA or list(
                source["config"]["action_scale_rad"]
            ) != list(c["action_scale_rad"]):
                raise ValueError(
                    "--init requires an M3 checkpoint with the same schema and action scale"
                )
            learner.actor.load_state_dict(source["actor"])
            learner.critic.load_state_dict(source["critic"])
            initialization = f"finetune:{args.init.resolve()}"
        if args.stage is not None:
            stage = names.index(args.stage)
        env.set_stage(c["curriculum"][stage])
        learner.stage_low_noise = c["curriculum"][stage].get("low_noise_env_fraction")
        env.reset()
        (out / "config.json").write_text(json.dumps(c, indent=2))
        (out / "contract.json").write_text(
            json.dumps(
                {
                    "model": "M3",
                    "actor_observations": ACTOR_SIZE,
                    "critic_observations": CRITIC_SIZE,
                    "actions": 13,
                    "action_scale_rad": c["action_scale_rad"],
                    "reward_version": c["reward_version"],
                    "initialization": initialization,
                    "start_stage": names[stage],
                    "fingerprint": identity,
                    "physics_hz": 500,
                    "policy_hz": 50,
                    "legacy_actor_required": False,
                },
                indent=2,
            )
        )
    start = len(history)
    if args.transitions <= start * step_size:
        raise ValueError("Target must exceed saved transitions")
    log = logs / "training.jsonl"
    log.write_text("".join(json.dumps(r, allow_nan=False) + "\n" for r in history))
    progress_csv = logs / "progress.csv"

    def progress_row(stats, recent):
        return {
            "update": stats["update"],
            "transitions": stats["total_transitions"],
            "stage": stats["stage"],
            "reward_mean_20": float(
                np.mean([r["reward_per_transition"] for r in recent])
            ),
            "episode_length_s": stats["episode_length_s"],
            "failed_episodes": stats["falls"],
            "completed_episodes": stats["completed_episodes"],
            "transitions_per_second": stats["transitions_per_second"],
        }

    progress_fields = (
        "update",
        "transitions",
        "stage",
        "reward_mean_20",
        "episode_length_s",
        "failed_episodes",
        "completed_episodes",
        "transitions_per_second",
    )
    with progress_csv.open("w", newline="") as f:
        csv_writer = csv.DictWriter(f, fieldnames=progress_fields)
        csv_writer.writeheader()
        for i, stats in enumerate(history):
            csv_writer.writerow(progress_row(stats, history[max(0, i - 19) : i + 1]))
    goal_csv = logs / "goal_metrics.csv"
    goal_fields = (
        "update",
        "total_transitions",
        "stage",
        "goal_m_s",
        "transitions",
        "transition_share",
        "mean_speed_m_s",
        "mean_command_m_s",
        "active_steps",
        "active_speed_m_s",
        "active_error_m_s",
        "mean_reward",
        "failed_episodes",
        "completed_episodes",
        "alternating_landings",
        "mean_max_saturation_pct",
    )

    def write_goal_rows(writer, stats):
        for row in stats.get("goal_stats", []):
            writer.writerow(
                dict(
                    update=stats["update"],
                    total_transitions=stats["total_transitions"],
                    stage=stats["stage"],
                    **row,
                )
            )

    with goal_csv.open("w", newline="") as f:
        goal_writer = csv.DictWriter(f, fieldnames=goal_fields)
        goal_writer.writeheader()
        for stats in history:
            write_goal_rows(goal_writer, stats)
    try:
        from torch.utils.tensorboard import SummaryWriter

        writer = SummaryWriter(
            str(logs / "tensorboard"),
            purge_step=start * step_size + 1 if start else None,
        )
    except ImportError:
        writer = None
        print(
            "TensorBoard unavailable; scalar history is recorded in training.jsonl",
            flush=True,
        )

    def payload():
        return dict(
            schema=SCHEMA,
            config=c,
            fingerprint=identity,
            history=history,
            stage_index=stage,
            stage_streak=streak,
            best=best,
            stage_best=stage_best,
            last_eval=last_eval,
            last_gate=last_gate,
            actor=learner.actor.state_dict(),
            critic=learner.critic.state_dict(),
            optimizer=learner.optimizer.state_dict(),
            generator=learner.generator.get_state(),
            environment=env.snapshot(),
            stage_start=stage_start,
            named_weights=named_weights,
        )

    total_updates = args.transitions // step_size
    interactive = sys.stderr.isatty() and not args.verbose
    reference_result = None
    if last_eval:
        reference_summary = out / last_eval / "reference_035/summary.json"
        if reference_summary.is_file():
            result = json.loads(reference_summary.read_text())
            reference_result = f'{result["passed"]}/{result["trials"]}'

    def update_summary(status, stats):
        write_json(
            out / "summary.json",
            {
                "status": status,
                "transitions": stats["total_transitions"],
                "target_transitions": args.transitions,
                "update": stats["update"],
                "total_updates": total_updates,
                "curriculum": c["curriculum"][stage]["name"],
                "reward_mean_20": float(
                    np.mean([r["reward_per_transition"] for r in history[-20:]])
                ),
                "episode_length_s": stats["episode_length_s"],
                "latest_reference_pass": reference_result,
                "latest_curriculum_gate": last_gate,
                "best_curriculum": stage_best,
                "best_reference": best,
                "latest_evaluation": last_eval,
                "checkpoint": str(latest.relative_to(out)),
                "training_log": str(log.relative_to(out)),
                "progress_csv": str(progress_csv.relative_to(out)),
                "goal_metrics_csv": str(goal_csv.relative_to(out)),
            },
        )

    print(
        f"M3 scratch PPO | {args.transitions:,} transitions | {total_updates:,} updates | "
        f"{c['environments']} envs / {c['threads']} threads\nResults: {out}\n"
        "S: curriculum | R: recent reward | E: episode seconds | F: failures | G: current gate pass",
        flush=True,
    )
    progress = tqdm(
        total=args.transitions,
        initial=start * step_size,
        desc="M3 PPO",
        bar_format="M3 {percentage:3.0f}%|{bar}|{n_fmt}/{total_fmt} [{elapsed}<{remaining},{rate_fmt}]{postfix}",
        unit="tr",
        unit_scale=True,
        dynamic_ncols=True,
        mininterval=0.5,
        disable=not interactive,
    )
    finished = False
    try:
        for i in range(start, total_updates):
            now = time.perf_counter()
            batch, stats = learner.rollout(env)
            sim = time.perf_counter() - now
            tic = time.perf_counter()
            stats.update(learner.update(batch))
            ppo = time.perf_counter() - tic
            update = i + 1
            total = update * step_size
            stats.update(
                update=update,
                total_transitions=total,
                stage=c["curriculum"][stage]["name"],
                simulation_seconds=sim,
                ppo_seconds=ppo,
                transitions_per_second=step_size / (sim + ppo),
            )
            history.append(stats)
            with log.open("a") as f:
                f.write(json.dumps(stats, allow_nan=False) + "\n")
            with goal_csv.open("a", newline="") as f:
                write_goal_rows(csv.DictWriter(f, fieldnames=goal_fields), stats)
            display_row = progress_row(stats, history[-20:])
            with progress_csv.open("a", newline="") as f:
                csv.DictWriter(f, fieldnames=progress_fields).writerow(display_row)
            mean_reward = display_row["reward_mean_20"]
            ended_length = stats["episode_length_s"]
            episode_text = f"{ended_length:.1f}s" if ended_length is not None else "--"
            gate_display = (
                f"{last_gate['passed']}/{last_gate['trials']}"
                if last_gate and last_gate["stage"] == c["curriculum"][stage]["name"]
                else "--"
            )
            progress.set_postfix_str(
                f"S{stage + 1}/{len(c['curriculum'])} R{mean_reward:+.3f} "
                f"E{episode_text} F{stats['falls']} G{gate_display}",
                refresh=False,
            )
            progress.update(step_size)
            if args.verbose:
                print(json.dumps(stats, allow_nan=False), flush=True)
            elif not interactive and (
                update == start + 1
                or update % c["checkpoint_interval"] == 0
                or total == args.transitions
            ):
                print(
                    f"[{total:,}/{args.transitions:,} | {100 * total / args.transitions:5.1f}%] "
                    f"Update {update:,}/{total_updates:,} | {stats['stage']} | R={mean_reward:+.4f} | "
                    f"episode={episode_text} | failures={stats['falls']} | "
                    f"{stats['transitions_per_second']:,.0f} tr/s | gate={gate_display}",
                    flush=True,
                )
            if writer:
                for key, val in stats.items():
                    if isinstance(val, (float, int)):
                        writer.add_scalar("train/" + key, val, total)
            # Save before evaluation so rendering/evaluation failure cannot lose the training state.
            budget = c["curriculum"][stage].get("transitions")
            budget_done = budget is not None and total - stage_start >= budget
            final = total == args.transitions or (
                budget_done and stage + 1 == len(c["curriculum"])
            )
            scheduled = update % c["evaluation_interval"] == 0
            if update % c["checkpoint_interval"] == 0 or scheduled or final:
                save(latest, payload())
                if (scheduled or final) and c.get("save_evaluation_checkpoints", False):
                    # Keep the policy of every evaluation so a checkpoint can be picked on
                    # gait quality as well as the gate rank (best_<stage> keeps the rank only).
                    (out / "snapshots").mkdir(exist_ok=True)
                    shutil.copy2(latest, out / "snapshots" / f"transitions_{total:09d}.pt")
                contract_path = out / "contract.json"
                contract = json.loads(contract_path.read_text())
                if contract["fingerprint"] != identity:
                    contract.setdefault("initial_fingerprint", contract["fingerprint"])
                    contract["fingerprint"] = identity
                    write_json(contract_path, contract)
                update_summary(
                    "evaluating" if scheduled or final else "training", stats
                )
            if scheduled or final:
                if final:
                    progress.close()
                progress.write(
                    f"Evaluating at {total:,} transitions (0.35 m/s"
                    + (" + curriculum gate)" if scheduled else ")")
                )
                eval_root = out / "evaluations" / f"transitions_{total:09d}"
                if eval_root.exists():
                    eval_root = eval_root.with_name(
                        eval_root.name + "_" + uuid.uuid4().hex[:8]
                    )
                # Optional parallel evaluation: submit every evaluation this block will run
                # to worker processes now; run_evaluation() then collects each result in
                # the original order (anything not prefetched runs sequentially as before).
                jobs = {}
                workers = int(c_run.get("parallel_evaluation", 0))
                if workers:
                    s_ = c["curriculum"][stage]
                    prof_ = (
                        s_["profiles"]
                        if stage == len(c["curriculum"]) - 1
                        else ["nominal"]
                    )
                    plain = (
                        s_["gate_speed"] == 0.35
                        and s_["gate_mode"] == "std"
                        and prof_ == ["nominal"]
                    )
                    specs = [(0.35, "std", ["nominal"], eval_root / "reference_035")]
                    if not plain:
                        specs.append(
                            (s_["gate_speed"], s_["gate_mode"], prof_, eval_root / "curriculum_gate")
                        )
                    for sp in sorted(set(s_["speeds"]) - {0.0, 0.35}):
                        if sp == s_["gate_speed"] and s_["gate_mode"] == "std" and prof_ == ["nominal"]:
                            continue
                        specs.append(
                            (sp, "std", ["nominal"], eval_root / f"command_{round(sp*100):03d}")
                        )
                    pool = evaluation_pool(workers)
                    state = {
                        k: v.detach().cpu().clone()
                        for k, v in learner.actor.state_dict().items()
                    }
                    for sp, mode_, pr, d in specs:
                        jobs[str(d)] = pool.submit(
                            evaluation_job, str(target), c_run, state, sp, mode_, pr,
                            c_run["evaluation_seeds"], str(d),
                        )

                def run_evaluation(speed, mode, profiles, directory):
                    job = jobs.pop(str(directory), None)
                    if job is not None:
                        return job.result()
                    return evaluate(
                        target, c_run, learner.actor, speed, mode, profiles,
                        c_run["evaluation_seeds"], directory,
                    )

                main = run_evaluation(0.35, "std", ["nominal"], eval_root / "reference_035")
                score = rank_policy(main)
                last_eval = str(eval_root.relative_to(out))
                improved = best is None or tuple(best["rank"]) < score
                if improved:
                    best = dict(rank=score, transitions=total, evaluation=last_eval)
                    save(checkpoints / "best.pt", payload())
                    export(learner.actor, checkpoints / "best_actor.jit")
                s = c["curriculum"][stage]
                profiles = (
                    s["profiles"]
                    if stage == len(c["curriculum"]) - 1
                    else ["nominal"]
                )
                gate = (
                    main
                    if s["gate_speed"] == 0.35
                    and s["gate_mode"] == "std"
                    and profiles == ["nominal"]
                    else run_evaluation(
                        s["gate_speed"],
                        s["gate_mode"],
                        profiles,
                        eval_root / "curriculum_gate",
                    )
                )
                stage_name = s["name"]
                command_results = []
                gate_dir = eval_root / (
                    "reference_035" if gate is main else "curriculum_gate"
                )
                last_gate = dict(
                    stage=stage_name,
                    speed=s["gate_speed"],
                    mode=s["gate_mode"],
                    passed=gate["passed"],
                    trials=gate["trials"],
                    transitions=total,
                    mean_speed_m_s=float(
                        np.mean([r["actual_m_s"] for r in gate["rows"]])
                    ),
                    mean_duration_s=float(
                        np.mean([r["duration"] for r in gate["rows"]])
                    ),
                    mean_alternating_landings=float(
                        np.mean([r["alternating_landings"] for r in gate["rows"]])
                    ),
                    path=str(gate_dir.relative_to(out)),
                )
                shutil.copy2(
                    gate_dir / "metrics.csv",
                    out / "evaluations/latest_gate_metrics.csv",
                )
                command_rows = []

                def record_command(result, directory, role):
                    rows = result["rows"]
                    command_rows.append(
                        dict(
                            role=role,
                            speed_m_s=result["speed"],
                            mode=result["mode"],
                            passed=result["passed"],
                            trials=result["trials"],
                            complete=sum(r["complete"] for r in rows),
                            mean_speed_m_s=float(
                                np.mean([r["actual_m_s"] for r in rows])
                            ),
                            mean_duration_s=float(
                                np.mean([r["duration"] for r in rows])
                            ),
                            mean_landings=float(
                                np.mean([r["landings"] for r in rows])
                            ),
                            mean_total_landings=float(
                                np.mean([r["total_landings"] for r in rows])
                            ),
                            mean_alternating_landings=float(
                                np.mean(
                                    [r["alternating_landings"] for r in rows]
                                )
                            ),
                            mean_double_support_pct=float(
                                np.mean([r["double_support_pct"] for r in rows])
                            ),
                            evaluation=str(directory.relative_to(out)),
                        )
                    )

                record_command(main, eval_root / "reference_035", "reference")
                if gate is not main:
                    record_command(gate, gate_dir, "curriculum_gate")
                for speed in sorted(set(s["speeds"]) - {0.0, 0.35}):
                    if (
                        speed == s["gate_speed"]
                        and s["gate_mode"] == "std"
                        and profiles == ["nominal"]
                    ):
                        continue
                    directory = eval_root / f"command_{round(speed*100):03d}"
                    result = run_evaluation(speed, "std", ["nominal"], directory)
                    record_command(result, directory, "trained_command")
                    command_results.append(result)
                with (eval_root / "command_summary.csv").open(
                    "w", newline=""
                ) as f:
                    command_writer = csv.DictWriter(
                        f, fieldnames=list(command_rows[0])
                    )
                    command_writer.writeheader()
                    command_writer.writerows(command_rows)
                shutil.copy2(
                    eval_root / "command_summary.csv",
                    out / "evaluations/latest_commands.csv",
                )

                # gate_all_speeds: every walking speed trained in this stage must pass too,
                # so a faster stage cannot silently forget the slower commands.
                gated = [gate]
                if gate_all:
                    required = set(s.get("gate_speeds", set(s["speeds"]) - {0.0}))
                    if gate is not main and 0.35 in required:
                        gated.append(main)
                    gated += [r for r in command_results if r["speed"] in required]
                rate = min(g["passed"] / g["trials"] for g in gated)
                if scheduled:
                    streak = streak + 1 if rate >= c["curriculum_pass_rate"] else 0
                if len(gated) == 1:
                    gate_rank = rank_policy(gate)
                else:
                    ranks = [rank_policy(g) for g in gated]
                    gate_rank = (
                        min(r[0] for r in ranks),
                        *(float(np.mean([r[i] for r in ranks])) for i in range(1, len(ranks[0]))),
                    )
                if gate_all:
                    last_gate["all_speeds"] = {
                        f'{g["speed"]:.2f}': f'{g["passed"]}/{g["trials"]}'
                        for g in sorted(gated, key=lambda g: g["speed"])
                    }
                    last_gate["all_speeds_rate"] = rate
                if (
                    stage_name not in stage_best
                    or tuple(stage_best[stage_name]["rank"]) < gate_rank
                ):
                    stage_best[stage_name] = dict(
                        rank=gate_rank,
                        transitions=total,
                        evaluation=last_eval,
                        gate=last_gate.copy(),
                    )
                    save(stage_checkpoints / f"best_{stage_name}.pt", payload())
                    export(
                        learner.actor,
                        stage_checkpoints / f"best_{stage_name}_actor.jit",
                    )
                if writer:
                    writer.add_scalar(
                        "evaluation/curriculum_pass_rate", rate, total
                    )
                if (
                    c.get("stop_after_curriculum", False)
                    and budget is None
                    and scheduled
                    and streak >= c["curriculum"][stage].get("patience", c["curriculum_patience"])
                    and stage + 1 == len(c["curriculum"])
                ):
                    # The last stage passed: end here (best checkpoints are saved).
                    # Continuing only spends compute and drifted policies in tests.
                    final = True
                    progress.write("Curriculum complete: stopping (stop_after_curriculum)")
                if (
                    scheduled
                    and budget is None
                    and streak >= c["curriculum"][stage].get("patience", c["curriculum_patience"])
                    and stage + 1 < len(c["curriculum"])
                ):
                    named_weights[c["curriculum"][stage]["name"]] = weights(learner)
                    stage += 1
                    streak = 0
                    stage_start = total
                    env.set_stage(c["curriculum"][stage])
                    learner.stage_low_noise = c["curriculum"][stage].get("low_noise_env_fraction")
                    progress.write(
                        f'Curriculum advanced to {c["curriculum"][stage]["name"]}'
                    )
                if writer:
                    writer.add_scalar(
                        "evaluation/reference_pass_rate",
                        main["passed"] / main["trials"],
                        total,
                    )
                export(learner.actor, checkpoints / "latest_actor.jit")
                save(latest, payload())
                write_json(
                    checkpoints / "best.json",
                    dict(reference=best, curriculum=stage_best),
                )
                reference_result = f'{main["passed"]}/{main["trials"]}'
                # Expose two small CSVs next to the detailed evaluation history for quick inspection.
                latest_reference = eval_root / "reference_035/metrics.csv"
                best_reference = out / best["evaluation"] / "reference_035/metrics.csv"
                shutil.copy2(latest_reference, out / "evaluations/latest_metrics.csv")
                shutil.copy2(best_reference, out / "evaluations/best_metrics.csv")
                gate_display = (
                    f"{last_gate['passed']}/{last_gate['trials']}"
                    if last_gate
                    and last_gate["stage"] == c["curriculum"][stage]["name"]
                    else "--"
                )
                progress.set_postfix_str(
                    f"S{stage + 1}/{len(c['curriculum'])} R{mean_reward:+.3f} "
                    f"E{episode_text} F{stats['falls']} G{gate_display}",
                )
                progress.write(
                    f"Evaluation | 0.35 m/s passed {reference_result} | "
                    f"best at {best['transitions']:,} transitions"
                    + (" (new best)" if improved else "")
                )
                progress.write(
                    f"Curriculum gate | {last_gate['speed']:.2f} m/s | {gate['passed']}/{gate['trials']} passed | "
                    f"speed {last_gate['mean_speed_m_s']:.3f} m/s | duration {last_gate['mean_duration_s']:.1f}s | "
                    f"alternate {last_gate['mean_alternating_landings']:.1f} | stage {stage + 1}/{len(c['curriculum'])}"
                    + (
                        " | all speeds "
                        + " ".join(f"{k}:{v}" for k, v in last_gate["all_speeds"].items())
                        if "all_speeds" in last_gate
                        else ""
                    )
                )
                if final and not args.no_video:
                    # Videos of the selected policy only (no latest): every evaluated speed of
                    # the last stage's best checkpoint (best_<speed>.mp4, e.g. best_035.mp4)
                    # plus that stage's gate trials (gate_best.mp4).
                    progress.write("Rendering best policy videos per speed...")
                    if last_gate and last_gate["stage"] in stage_best:
                        chosen = stage_best[last_gate["stage"]]
                        best_eval = out / chosen["evaluation"]
                        sources = [(f"best_{d.name.split('_')[1]}", d) for d in sorted(
                            [*best_eval.glob("command_*/"), best_eval / "reference_035"]
                        ) if (d / "summary.json").exists()]
                        sources.append(("gate_best", out / chosen["gate"]["path"]))
                    else:
                        best_dir = out / best["evaluation"] / "reference_035"
                        sources = [("best_035", best_dir)]
                    for label, directory in sources:
                        if not (directory / "M3_gait.mp4").exists():
                            video(target, directory, video_arm(c))
                        publish_video(
                            directory / "M3_gait.mp4", out / "videos" / f"{label}.mp4"
                        )
                    progress.write(f"Videos: {out / 'videos'}")
                update_summary("completed" if final else "training", stats)
                if final:
                    finished = True
                    break
            if budget_done and not final:
                # Fixed stage budget reached: next stage. A "restart" stage opens a new run phase
                # exactly like `train --init <these weights> --stage <it>` with its run config.
                named_weights[c["curriculum"][stage]["name"]] = weights(learner)
                stage += 1
                streak = 0
                stage_start = total
                nxt = c["curriculum"][stage]
                if nxt.get("restart"):
                    start_weights = (
                        mix(named_weights, nxt["init_mix"])
                        if "init_mix" in nxt
                        else named_weights[c["curriculum"][stage - 1]["name"]]
                    )
                    c_run = run_config(c, stage)
                    learner = PPO(c_run, args.device)
                    env = M3Env(target, c_run, c_run["seed"] + 2)
                    learner.actor.load_state_dict(start_weights["actor"])
                    learner.critic.load_state_dict(start_weights["critic"])
                    named_weights[nxt["name"] + "@start"] = start_weights
                env.set_stage(nxt)
                learner.stage_low_noise = nxt.get("low_noise_env_fraction")
                if nxt.get("restart"):
                    env.reset()
                save(latest, payload())
                progress.write(
                    f'Stage budget reached: {"restarted" if nxt.get("restart") else "advanced"} '
                    f'into {nxt["name"]} at {total:,} transitions'
                )
    finally:
        progress.close()
        if writer:
            writer.close()
    if finished and c.get("final_mix"):
        # Final policy = actor average of named stage weights (critic of the first entry),
        # the same arithmetic as tools/average_policies.py.
        named_weights[c["curriculum"][stage]["name"]] = weights(learner)
        mixed = mix(named_weights, c["final_mix"])
        final_payload = payload()
        final_payload.update(actor=mixed["actor"], critic=mixed["critic"],
                             averaged_from={k: w for k, w in c["final_mix"]})
        save(checkpoints / "final.pt", final_payload)
        learner.actor.load_state_dict(mixed["actor"])
        export(learner.actor, checkpoints / "final_actor.jit")
        print(f"Final policy (final_mix): {checkpoints / 'final.pt'}", flush=True)


def benchmark(args, target, c):
    out = args.work / "benchmark.csv"
    rows = []
    for n, threads in [
        tuple(map(int, x.split(":"))) for x in args.combinations.split(",")
    ]:
        local = dict(
            c,
            environments=n,
            threads=threads,
            minibatches=min(c["minibatches"], n * c["rollout_steps"]),
        )
        env = M3Env(target, local, c["seed"] + 2)
        env.set_stage(local["curriculum"][0])
        env.reset()
        p = PPO(local, args.device)
        p.rollout(env)  # warmup
        for trial in range(args.repeats):
            tic = time.perf_counter()
            cpu = time.process_time()
            batch, _ = p.rollout(env)
            sim = time.perf_counter() - tic
            start = time.perf_counter()
            p.update(batch)
            opt = time.perf_counter() - start
            row = dict(
                environments=n,
                threads=threads,
                trial=trial + 1,
                transitions=n * c["rollout_steps"],
                simulation_s=sim,
                ppo_s=opt,
                transitions_per_s=n * c["rollout_steps"] / (sim + opt),
                cpu_percent=100 * (time.process_time() - cpu) / (sim + opt),
                peak_rss_mb=(
                    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    / (1024 * 1024 if sys.platform == "darwin" else 1024)
                    if resource
                    else None
                ),
            )
            rows.append(row)
            print(json.dumps(row), flush=True)
    with out.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, required=True)
    cli.add_argument("--config", type=Path)
    cli.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    sub = cli.add_subparsers(dest="operation", required=True)
    t = sub.add_parser("train")
    t.add_argument("--transitions", type=int, required=True)
    t.add_argument("--resume", action="store_true")
    t.add_argument("--no-video", action="store_true")
    t.add_argument(
        "--init",
        type=Path,
        help="Start a new run from the actor/critic weights of another M3 checkpoint",
    )
    t.add_argument(
        "--stage",
        help="Curriculum stage name a new run starts in (default: the first stage)",
    )
    t.add_argument(
        "--verbose",
        action="store_true",
        help="Print the full JSON record at every PPO update",
    )
    e = sub.add_parser("eval")
    e.add_argument("--actor", type=Path, required=True)
    e.add_argument(
        "--speed", type=float, choices=(0.1, 0.2, 0.25, 0.3, 0.35, 0.4), default=0.35
    )
    e.add_argument("--mode", choices=("std", "cycle"), default="std")
    e.add_argument("--profiles", default="nominal")
    e.add_argument("--video", action="store_true")
    e.add_argument("--output", type=Path)
    b = sub.add_parser("benchmark")
    b.add_argument("--combinations", default="8:2,16:4,32:4,64:8,100:8")
    b.add_argument("--repeats", type=int, default=3)
    sub.add_parser("inspect")
    args = cli.parse_args()
    args.work = args.work.resolve()
    if args.config is None:
        if args.operation == "eval":
            # Exported actors require their training action scale, including old v1 policies.
            args.config = next(
                (
                    parent / "config.json"
                    for parent in args.actor.resolve().parents[:3]
                    if (parent / "config.json").is_file()
                ),
                None,
            )
            if args.config is None:
                cli.error(
                    "Specify --config with the actor's training configuration for standalone exports"
                )
        else:
            args.config = ROOT / "configs/m3_e2e_v13.json"
    c = read_config(args.config)
    torch.set_num_threads(1)
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA-enabled PyTorch and a compatible NVIDIA GPU are required"
        )
    target = prepare(args.work)
    if args.operation == "train":
        train(args, target, c)
    elif args.operation == "benchmark":
        benchmark(args, target, c)
    elif args.operation == "eval":
        profiles = args.profiles.split(",")
        if not set(profiles) <= PROFILES | set(c.get("extra_profiles", {})):
            raise ValueError("Unsupported profile")
        actor = torch.jit.load(
            str(args.actor.resolve()), map_location=args.device
        ).eval()
        out = args.output or args.work / f"evaluation_{uuid.uuid4().hex[:8]}"
        summary = evaluate(
            target,
            c,
            actor,
            args.speed,
            args.mode,
            profiles,
            c["evaluation_seeds"],
            out,
        )
        print(json.dumps({k: v for k, v in summary.items() if k != "rows"}), flush=True)
        if args.video:
            video(target, out, video_arm(c))
    else:
        env = M3Env(target, c, c["seed"])
        env.set_stage(c["curriculum"][0])
        env.reset()
        actor, critic = env.observations()
        assert np.array_equal(
            MIRROR_ORDER[MIRROR_ORDER], np.arange(ACTOR_SIZE)
        ) and np.all(MIRROR_SIGN[MIRROR_ORDER] * MIRROR_SIGN == 1)
        print(
            json.dumps(
                dict(
                    model="M3",
                    mass_kg=env.mass,
                    nq=env.e.m.nq,
                    nv=env.e.m.nv,
                    nu=env.e.m.nu,
                    actor=list(actor.shape),
                    critic=list(critic.shape),
                    legacy_actor=(target / "Inputs/pathB_5000k_actor.pt").exists(),
                )
            )
        )
        env.step(np.zeros((env.n, 13)))
        print("Native step and independent observations: OK")


if __name__ == "__main__":
    main()
