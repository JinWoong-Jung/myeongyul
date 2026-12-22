"""Build and validate the distribution from the completed local study."""
from pathlib import Path
import subprocess
import sys
DIR=Path(__file__).resolve().parent
def share_identical_evidence(root):
    """Keep each fitted map and each exact physical sample window once."""
    from common631 import digest, read_calibration, rows, savejson, write
    import json

    calibrations = sorted((root / "configs/calibration").glob("*.json"),
                          key=lambda path: (not path.stem.startswith("screen_"), path.name))
    originals = {}
    for path in calibrations:
        record = json.loads(path.read_text(encoding="utf-8"))
        if "values_from" in record:
            read_calibration(path)
            continue
        fingerprint = digest(path)
        if fingerprint in originals:
            original = originals[fingerprint]
            if read_calibration(original) != record:
                raise ValueError(path.name)
            savejson(path, {"policy": path.stem, "values_from": original.name,
                            "fit_trials": "../../data/development/cal_" + path.stem + ".csv"})
        else:
            originals[fingerprint] = path

    handoff = root / "handoff/Part6_4_Input"
    cases_file = handoff / "Governing_Load_Cases.csv"
    vectors_file = handoff / "Governing_Simultaneous_Vectors.csv"
    cases = rows(cases_file)
    vectors = rows(vectors_file)
    if len(cases) != 12 or len(vectors) != 13 * len(cases):
        raise ValueError("Incomplete governing cases")
    windows = (handoff / "case_windows").resolve()
    originals.clear()
    aliases = {}
    for path in sorted(windows.glob("*.npz")):
        fingerprint = digest(path)
        relative = "case_windows/" + path.name
        if fingerprint in originals:
            aliases[relative] = originals[fingerprint]
        else:
            originals[fingerprint] = relative
    if not aliases:
        return
    for records, key in ((cases, "window_path"), (vectors, "source")):
        for row in records:
            if row[key] in aliases:
                row[key] = aliases[row[key]]
            target = handoff / row[key]
            if target.resolve().parent != windows or not target.is_file():
                raise ValueError(row[key])
    write(cases_file, cases)
    write(vectors_file, vectors)
    for alias, kept in aliases.items():
        redundant = (handoff / alias).resolve()
        canonical = (handoff / kept).resolve()
        if redundant.parent != windows or canonical.parent != windows or digest(redundant) != digest(canonical):
            raise ValueError(alias)
        redundant.unlink()

def main():
    import csv
    root=DIR.parent
    def recorded(path):
        if not path.is_file():return set()
        with path.open(encoding="utf-8-sig",newline="") as file:return {r["case_id"] for r in csv.DictReader(file)}
    raw={p.stem for p in (root/"traces").glob("*.npz")}
    design={v for v in raw if v.startswith(("holdout_instrumented","holdout_extrema"))}
    covered=raw==recorded(root/"data/electrical_bus_estimates.csv") and design==recorded(root/"data/concurrent_load_index.csv")
    jobs=[] if (root/"handoff/Part6_4_Input/Governing_Load_Cases.csv").exists() else [("exact_envelope",[])]
    if not (root/"evidence/STEP_nominal_minima.csv").exists():jobs.append(("nominal_step",[]))
    if not covered:jobs.append(("engineering_loads",["final"]))
    jobs.extend([("tabulate631",[]),("event_review",[]),("servo_audit631",[]),("reports631",[]),("interpret631",[]),("figures631",[]),("verify_delivery",[])])
    for name,args in jobs:
        if name == "tabulate631":
            share_identical_evidence(root)
        print(name,flush=True);subprocess.run([sys.executable,"-B","-u",str(DIR/(name+".py")),*args],check=True)
if __name__=="__main__":main()

