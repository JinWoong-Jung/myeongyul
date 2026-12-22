"""Join the finished STEP evidence to the candidate ledger without changing the episode-level tests."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def main():
    ledger = ROOT/"Candidate_Comparison.csv"
    candidates = read(ledger)
    feet = read(ROOT/"evidence/CAD_matched_feet.csv")
    for record in candidates:
        pack = record["pack"]
        checks = read(ROOT/"evidence"/f"CAD_compound_{pack}.csv")
        foot = [r for r in feet if r["pack"] == pack]
        poses = {r["time_s"] for r in checks}
        if len(poses)!=7 or not foot:
            raise ValueError(f"Incomplete CAD evidence for {pack}")
        record.update(STEP_compound_poses=len(poses),STEP_selected_pairs=len(checks),
                      STEP_added_overlap_flags=sum(int(r["flag"]) for r in checks),
                      STEP_matched_foot_print_only_min_mm=min(float(r["STEP_gap_mm"]) for r in foot),
                      STEP_matched_foot_min_mm=min(float(r["shoe_inclusive_STEP_gap_mm"]) for r in foot),
                      STEP_matched_foot_max_overlap_mm3=max(float(r["shoe_inclusive_max_overlap_mm3"]) for r in foot))
    pending = ledger.with_suffix(".pending")
    with pending.open("w",encoding="utf-8-sig",newline="") as target:
        writer=csv.DictWriter(target,fieldnames=candidates[0].keys())
        writer.writeheader()
        writer.writerows(candidates)
    pending.replace(ledger)


if __name__=="__main__":
    main()
