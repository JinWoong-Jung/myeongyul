"""Export the elected deterministic actor with exactly its observation normalizer."""
import csv
import hashlib

from engine import ROOT, np, ppo, torch, policy, policy_path


class DeterministicActor(torch.nn.Module):
    def __init__(self, learner):
        super().__init__()
        self.norm = learner.actor_norm
        self.actor = learner.actor

    def forward(self, observations):
        mean, _ = self.actor(self.norm(observations))
        return torch.tanh(mean)


def main():
    with (ROOT / "Candidate_Comparison.csv").open(encoding="utf-8-sig") as file:
        candidates = list(csv.DictReader(file))
    test = np.random.default_rng(63004).normal(0, 0.4, (64, 52)).astype(np.float32)
    index = []
    for record in candidates:
        pack, step = record["pack"], int(record["selected"])
        checkpoint = policy_path(pack, step)
        if step:
            state = torch.load(checkpoint, weights_only=False, map_location="cpu")
            learner = ppo.Learner(ppo.PPOConfig(**state["ppo"]))
            learner.load_state(state)
            actor = DeterministicActor(learner).eval()
            artifact = ROOT / "handoff" / f"{pack}_{step}_actor.jit"
            torch.jit.trace(actor, torch.from_numpy(test[:2])).save(str(artifact))
        else:
            artifact = ROOT / "models/p62_inputs/models/policy/pi5_xc430.jit"
        restored = torch.jit.load(str(artifact)).eval()
        with torch.inference_mode():
            error = float(np.max(np.abs(restored(torch.from_numpy(test)).numpy() - policy(pack, step)(test))))
        if error > 1e-6:
            raise ValueError(f"{pack} exported actor discrepancy {error}")
        with artifact.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        index.append(dict(pack=pack, step=step, checkpoint=checkpoint.relative_to(ROOT).as_posix(),
                          actor=artifact.relative_to(ROOT).as_posix(), sha256=digest,
                          observations=52, actions=13, normalized_in_actor=True, maximum_absolute_error=error))
    with (ROOT / "handoff/policy_index.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=index[0])
        writer.writeheader()
        writer.writerows(index)


if __name__ == "__main__":
    main()
