"""Build and run the research programs in a separate, explicitly named work directory."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
STUDIES = {
    "k210": "Myeongyul_Part6_3_PPO_Finetuning_and_Motor_Validation",
    "focus": "Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization",
    "m3": "Phase6_0_Dynamic_Model_Reconciliation",
    "state": "Phase6A_State_Estimation",
}
RUNTIME_INPUTS = {
    "k210": ("scripts", "models", "configs", "checkpoints"),
    "focus": ("scripts", "models", "configs", "checkpoints", "evidence/prior"),
    "m3": ("Source", "Models", "Inputs", "Configs"),
    "state": ("Source", "Models", "Inputs", "Configs", "Logs"),
}


def work_copy(work, study):
    work = work.resolve()
    local_runs = ROOT / "myeongyul_runs"
    if work == ROOT or (ROOT in work.parents and not work.is_relative_to(local_runs)):
        raise ValueError("Choose a work directory outside the repository or under myeongyul_runs/.")
    marker = work / ".myeongyul-ppo-work"
    if not marker.exists():
        if work.exists() and any(work.iterdir()):
            raise ValueError("Use a new, empty work directory.")
        work.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(ROOT), encoding="utf-8")
    if marker.read_text(encoding="utf-8") != str(ROOT):
        raise ValueError("This work directory belongs to another repository copy.")
    name = STUDIES[study]
    target = work / name
    if not target.is_dir():
        # Populate a temporary sibling first so an interrupted copy cannot appear complete.
        temporary = work / (".copying-" + uuid.uuid4().hex[:8])
        temporary.mkdir()
        for relative in RUNTIME_INPUTS[study]:
            source = ROOT / "research" / name / relative
            if not source.is_dir():
                if study == "state" and relative == "Logs":
                    continue
                raise FileNotFoundError(source)
            shutil.copytree(source, temporary / relative,
                            ignore=shutil.ignore_patterns("__pycache__"))
        if study == "state":
            (temporary / "Checks").mkdir()
        temporary.rename(target)
    return target


def build(target, study, env, force):
    import mujoco

    if mujoco.__version__ != "3.14.0":
        raise RuntimeError("The supplied native source requires MuJoCo 3.14.0.")
    if sys.platform not in {"win32", "darwin", "linux"}:
        raise RuntimeError(f"Native stepping is unsupported on {sys.platform}.")
    package = Path(mujoco.__file__).resolve().parent
    header = "mujoco/mujoco.h"
    if not any((p / header).is_file() for p in (package / "include", package / "include/mujoco")):
        raise RuntimeError("Install the MuJoCo 3.14.0 wheel with C headers.")
    env["MUJOCO_PY_PACKAGE"] = str(package)
    if sys.platform != "win32":
        from native_build import build_native, library_suffix, mujoco_library, patch_work_copy

        env["MUJOCO_LIBRARY_PATH"] = str(mujoco_library(package, sys.platform))
        suffix = library_suffix(sys.platform)
        patch_work_copy(target, study, sys.platform)
        if study == "m3":
            source = target / "Source/legacy/sensor_plant.cpp"
            output = target / "Source/legacy" / f"sensor_plant{suffix}"
        elif study == "k210":
            source = target / "scripts/physics.cpp"
            output = target.parent / "p63scratch" / f"physics63{suffix}"
        else:
            source = target / "scripts/physics.cpp"
            output = target.parent / "p631scratch" / f"physics631{suffix}"
        if force or not output.is_file():
            build_native(source, output, package, env)
        return

    if study == "m3":
        dll = target / "Source/legacy/sensor_plant.dll"
        script = target / "Source/build_sensor.cmd"
        arguments = [str(package)]
    else:
        suffix = "631" if study == "focus" else "63"
        dll = target.parent / f"p{suffix}scratch/physics{suffix}.dll"
        script = target / "scripts/build_native.cmd"
        arguments = []
    if force or not dll.is_file():
        # Pass the command as a list. No output path is in the shared study tree.
        subprocess.run([str(script), *arguments], cwd=target, env=env, check=True)
    if not dll.is_file():
        raise RuntimeError(f"Native build did not produce {dll.name}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="Separate local work directory")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild native code in the work copy")
    subs = parser.add_subparsers(dest="command", required=True)

    train = subs.add_parser("k210-train")
    train.add_argument("--pack", choices=("S0", "K210", "KA"), default="K210")
    train.add_argument("--method", choices=("B", "C"), default="C")
    train.add_argument("--transitions", type=int, required=True, help="Total target, including resumed transitions")
    train.add_argument("--envs", type=int, default=100)
    train.add_argument("--threads", type=int, default=4)
    start = train.add_mutually_exclusive_group()
    start.add_argument("--scratch", action="store_true", help="Fresh random Actor/Critic")
    start.add_argument("--resume", action="store_true", help="Resume the work copy's saved state")
    start.add_argument("--resume-from", type=Path, help="Resume a full matching Part 6.3 checkpoint")

    focus = subs.add_parser("focus-train")
    for key in ("run_id", "recipe", "start"):
        focus.add_argument(key)
    focus.add_argument("seed", type=int)
    focus.add_argument("budget", type=int)
    focus.add_argument("--threads", type=int, default=4)
    focus.add_argument("--recovery", action="store_true")
    focus.add_argument("--resume-from", type=Path, help="Full matching Part 6.3.1 checkpoint")
    evaluate = subs.add_parser("focus-eval")
    evaluate.add_argument("--policy", default="pathB_5000k", help="Checkpoint name without the .pt suffix")
    evaluate.add_argument("--output-dir", type=Path, help="Evaluation output directory; includes MP4, traces, metrics, and frame CSV")

    m3 = subs.add_parser("m3")
    m3.add_argument("--speed", choices=("0.20", "0.35", "0.40"), default="0.35")
    m3.add_argument("--mode", choices=("std", "cycle"), default="std")
    m3.add_argument("--method", choices=("D2", "F3"), default="F3")
    m3.add_argument("--video", action="store_true")

    mp = subs.add_parser("m3-train")
    mp.add_argument("--config", type=Path, default=ROOT / "configs/m3_ppo.json")
    mp.add_argument("--updates", type=int, required=True, help="Total update target")
    mp_start = mp.add_mutually_exclusive_group()
    mp_start.add_argument("--from-k210", nargs="?", type=Path, const=ROOT / "research" /
                          STUDIES["focus"] / "checkpoints/pathB_5000k.pt")
    mp_start.add_argument("--resume", action="store_true")
    me = subs.add_parser("m3-ppo-eval")
    me.add_argument("--checkpoint", type=Path, required=True, help="Exported M3 actor.jit")
    me.add_argument("--speed", choices=("0.20", "0.35", "0.40"), default="0.35")
    me.add_argument("--mode", choices=("std", "cycle"), default="std")
    me.add_argument("--method", choices=("D2", "F3"), default="F3")
    me.add_argument("--video", action="store_true")
    me.add_argument("--output-dir", type=Path, help="Evaluation output directory")

    state = subs.add_parser("state-stand")
    state.add_argument("--case", default="stand", help="Stand or bundled sensor sample ID")
    subs.add_parser("inspect")
    args = parser.parse_args()
    key = {"k210-train": "k210", "focus-train": "focus", "focus-eval": "focus", "m3": "m3",
           "state-stand": "state", "inspect": "m3", "m3-train": "m3", "m3-ppo-eval": "m3"}[args.command]
    target = work_copy(args.work, key)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1")
    # The caller's installed packages remain available. Research modules resolve only inside the work copy.
    if args.command in {"k210-train", "focus-train", "focus-eval", "m3", "inspect", "m3-train", "m3-ppo-eval"}:
        build(target, key, env, args.rebuild)
    if args.command == "k210-train":
        extra = ["--scratch"] if args.scratch else ["--resume"] if args.resume else []
        if args.resume_from:
            extra = ["--resume-from", str(args.resume_from.resolve())]
        command = [ROOT / "tools/k210_worker.py", target, args.pack, args.method,
                   str(args.transitions), str(args.envs), str(args.threads), *extra]
    elif args.command == "focus-train":
        if not args.run_id or not all(c.isascii() and (c.isalnum() or c in "_-") for c in args.run_id):
            parser.error("Use only letters, digits, underscores or hyphens in the run ID.")
        if args.resume_from:
            import torch

            source = args.resume_from.resolve()
            saved = torch.load(source, weights_only=False, map_location="cpu")
            fields = ("run_id", "recipe", "start", "seed")
            if tuple(saved.get(key) for key in fields) != tuple(getattr(args, key) for key in fields):
                parser.error("Use the run ID, recipe, initialization and seed stored in the checkpoint.")
            if args.budget <= saved["new_transitions"] or args.budget % 2500:
                parser.error("Use a greater total budget divisible by 2500.")
            if args.recovery != (args.run_id == "stopFT"):
                parser.error("The recovery setting must match the original run.")
            resume = target.parent / "p631scratch/resume" / f"{args.run_id}.pt"
            if resume.exists():
                parser.error("This run already has a work checkpoint. Omit --resume-from or use a new work directory.")
            resume.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as original, resume.open("xb") as output:
                shutil.copyfileobj(original, output)
        command = [target / "scripts/train_focus.py", args.run_id, args.recipe, args.start, str(args.seed),
                   str(args.budget), "--threads", str(args.threads)]
        if args.recovery:
            command.append("--recovery")
    elif args.command == "focus-eval":
        command = [ROOT / "tools/focus_eval.py", target, args.policy]
        if args.output_dir:
            command += ["--output-dir", args.output_dir.resolve()]
    elif args.command == "state-stand":
        if Path(args.case).name != args.case:
            parser.error("Pass a case ID, without a path.")
        command = [target / "Source/dry_run.py", "--case", args.case]
    elif args.command == "inspect":
        command = [ROOT / "tools/m3_worker.py", target, "inspect"]
    elif args.command in {"m3-train", "m3-ppo-eval"}:
        team = ROOT / "research" / STUDIES["focus"] / "scripts/team"
        command = [ROOT / "tools/m3_ppo.py", target, team]
        if args.command == "m3-train":
            command += ["train", "--config", args.config.resolve(), "--updates", str(args.updates)]
            if args.resume:
                command.append("--resume")
            if args.from_k210:
                command += ["--from-k210", args.from_k210.resolve()]
        else:
            command += ["eval", "--checkpoint", args.checkpoint.resolve(), "--speed", args.speed,
                        "--mode", args.mode, "--method", args.method]
            if args.video:
                command.append("--video")
            if args.output_dir is not None:
                command += ["--output-dir", args.output_dir.resolve()]
    else:
        command = [ROOT / "tools/m3_worker.py", target, "walk", args.speed, args.mode, args.method]
        if args.video:
            command.append("--video")
    subprocess.run([sys.executable, "-B", *map(str, command)], cwd=target, env=env, check=True)


if __name__ == "__main__":
    main()
