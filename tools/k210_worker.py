"""Run the original Part 6.3 study with explicit initialization and resume checks."""
import argparse
import dataclasses
import json
from pathlib import Path
import shutil
import sys


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("study", type=Path)
    cli.add_argument("pack")
    cli.add_argument("method")
    cli.add_argument("transitions", type=int)
    cli.add_argument("envs", type=int)
    cli.add_argument("threads", type=int)
    cli.add_argument("--scratch", action="store_true")
    cli.add_argument("--resume", action="store_true")
    cli.add_argument("--resume-from", type=Path)
    args = cli.parse_args()
    sys.path.insert(0, str(args.study / "scripts"))
    import study

    if args.envs < 4 or args.threads < 1 or args.transitions <= 0 or args.transitions % (args.envs * study.T):
        cli.error("Use >=4 environments, >=1 thread and a positive budget divisible by envs × 25.")

    save = study.TMP / f"{args.pack}_{args.method}_resume.pt"
    log = study.ROOT / "training_logs" / f"{args.pack}_{args.method}.csv"
    if (save.exists() or log.exists()) and not args.resume:
        cli.error("This work directory already has this run. Use --resume or a new work directory.")
    if args.resume and not save.is_file():
        cli.error("No saved state to resume.")

    def validate(state):
        if (state.get("pack"), state.get("method")) != (args.pack, args.method):
            cli.error("Checkpoint pack/method differs from the requested study.")
        obs = state.get("obs")
        if obs is None or [tuple(x.shape) for x in obs] != [(args.envs, 52), (args.envs, 120)]:
            cli.error("Use the matching legacy number of environments and a full resume checkpoint.")
        if not all(key in state for key in ("optimizer", "environment", "generator", "actor_norm", "critic_norm")):
            cli.error("Checkpoint is missing full optimizer, normalization or environment state.")
        if args.transitions <= int(state["new_transitions"]):
            cli.error("The requested total must exceed the saved transition count.")
        return state

    initial_steps = 0
    if args.resume or args.resume_from:
        source = save if args.resume else args.resume_from
        state = validate(study.torch.load(source, map_location="cpu", weights_only=False))
        initial_steps = int(state["new_transitions"])
        if args.resume_from:
            shutil.copyfile(source, save)
        # The original loop restores learner state but creates its own PPO config.
        # Construct with the persisted configuration to preserve the resumed settings.
        study.start_learner = lambda: study.ppo.Learner(study.ppo.PPOConfig(**state["ppo"]), seed=study.SEED)
    elif args.scratch:
        study.start_learner = lambda: study.ppo.Learner(dataclasses.replace(
            study.ppo.PPOConfig(), unroll=study.T, learning_rate=2.5e-5, epochs=2,
            entropy_cost=.001, desired_kl=.006), seed=study.SEED)

    study.run(args.pack, args.method, args.transitions, n=args.envs, threads=args.threads)
    result = study.torch.load(save, map_location="cpu", weights_only=False)
    if int(result["new_transitions"]) != args.transitions or not result["optimizer"]["state"]:
        raise RuntimeError("Expected the requested transition count and nonempty Adam state.")
    print(json.dumps({
        "from_transitions": initial_steps,
        "new_transitions": int(result["new_transitions"]),
        "updates": int(result["updates"]),
        "optimizer_entries": len(result["optimizer"]["state"]),
        "actor_normalization_samples": int(result["actor_norm"]["count"]),
        "checkpoint": str(save),
    }))


if __name__ == "__main__":
    main()
