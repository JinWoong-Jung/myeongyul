"""Audit numerical evidence, or seal/verify the portable local release without any PPO update."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]

MANIFEST = "File_Manifest_SHA256.csv"
MATRIX = "Verification_Matrix.csv"


def rows(file):
    with (ROOT / file).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def write(file, records):
    path = ROOT / file
    with path.open("w", newline="", encoding="utf-8-sig") as dest:
        writer = csv.DictWriter(dest, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def content():
    return sorted((p for p in ROOT.rglob("*") if p.is_file() and p != ROOT / MANIFEST),
                  key=lambda p: p.relative_to(ROOT).as_posix())


def verify_hashes():
    entries = rows(MANIFEST)
    paths = content()
    wanted = [p.relative_to(ROOT).as_posix() for p in paths]
    if [r["relative_path"] for r in entries] != wanted:
        raise ValueError("Manifest file set differs from the release")
    for record, path in zip(entries, paths):
        if int(record["size_bytes"]) != path.stat().st_size or digest(path) != record["sha256"]:
            raise ValueError(f"Manifest mismatch for {path}")
    print(f"{len(entries)} files independently re-read, {sum(p.stat().st_size for p in paths)} bytes, excluding the manifest")


def audit(core=False):
    from engine import initial, mj, np, torch
    matrix = []

    def result(section, question, status, evidence, observed):
        matrix.append(dict(category=section, check=question, status=status, evidence=evidence, observed=str(observed)))

    def require(question, condition, evidence, observed):
        if not condition:
            raise ValueError(f"{question}: {observed}")
        result("method", question, "PASS", evidence, observed)

    past = rows("evidence/previous_manifest_check.csv")
    require("Prior studies unchanged", len(past) == 440 and all(r["matches"] == "1" and r["prior"].lower() == r["current"].lower() for r in past),
            "evidence/previous_manifest_check.csv", f"{len(past)} recorded comparison hashes")
    legacy = rows("evidence/15_Gait_Quality_Metrics.csv")
    ref = next(r for r in legacy if r["policy"]=="V2_FT_1M" and r["scen"]=="v20")
    require("Legacy forward-speed definition and standard", len(legacy)==20 and float(ref["speed_cmd_dir_mps"])==.1803
            and float(ref["speed_fv_mps"])==.1972 and (ROOT/"evidence/15a_Gait_Evaluation_Standard.md").stat().st_size>1000,
            "evidence/15_Gait_Quality_Metrics.csv", "70 cm V2 nominal: 0.1803 m/s world forward; old projected 0.1972 m/s")
    runs = rows("Training_Run_Manifest.csv")
    common = digest(ROOT / "checkpoints/COMMON_0000000.pt")
    require("Common original checkpoint", len(runs) == 6 and all(r["sha256"] == common for r in runs),
            "Training_Run_Manifest.csv", common)
    count = 0
    for r in runs:
        pack, method = r["pack"], r["method"]
        log = rows(f"training_logs/{pack}_{method}.csv")
        budget = 1000000 if method == "C" else 25000
        if ([int(x["transitions"]) for x in log] != list(range(2500, budget + 1, 2500))
                or int(r["actual_transitions"]) != budget or int(r["seed"]) != 63117):
            raise ValueError(f"Invalid training counter for {pack}/{method}")
        for step in ((25000,250000,500000,750000,1000000) if method == "C" else (25000,)):
            file = ROOT / "checkpoints" / f"{pack}_{method}_{step:07d}.pt"
            s = torch.load(file, map_location="cpu", weights_only=False)
            keys = {"actor","critic","actor_norm","critic_norm","optimizer","obs","generator","environment"}
            if not (keys <= s.keys() and s["new_transitions"] == step and s["pack"] == pack and s["method"] == method and s["seed"] == 63117):
                raise ValueError(file.name)
            count += 1
    require("Equal new training budgets and resumable checkpoints", count == 18 and len(list((ROOT/"checkpoints").glob("*.pt"))) == 19,
            "Training_Run_Manifest.csv", "3 x 1M C and 3 x 25k B, 18 saved resumable states plus the original")
    pri = json.loads((ROOT/"evidence/runtime.json").read_text())
    restart = json.loads((ROOT/"evidence/restart_test.json").read_text())
    require("Normalization and deterministic restart", pri["original_vs_jit_max_abs_action"] == 0 and all(v == 0 for v in restart.values()),
            "evidence/restart_test.json", "zero differences in action, reward, physics and termination")
    policy_index = rows("handoff/policy_index.csv")
    require("Selected deterministic actors", len(policy_index)==3 and all(digest(ROOT/r["actor"]) == r["sha256"] and float(r["maximum_absolute_error"]) <= 1e-6 for r in policy_index),
            "handoff/policy_index.csv", "3 checkpoint-to-JIT tests on 64 independent observations")
    motor_map = rows("evidence/active_motor_map.csv")
    mass = rows("evidence/full_mass_inertia.csv")
    for row in mass:
        model = mj.MjModel.from_xml_path(str(ROOT/"models"/f"{row['pack']}_{row['mass']}.xml"))
        T = np.array(json.loads(row["I_home_world_at_com_kgm2"]))
        if not (abs(float(model.body_mass.sum()) - float(row["kg"])) < 3e-6 and abs(model.opt.timestep - .002) < 1e-12
                and np.allclose(T, T.T) and np.linalg.eigvalsh(T).min() > 0 and model.nu == 15):
            raise ValueError(f"Model {row['pack']} {row['mass']}")
        data = initial(model)
        weights = model.body_mass[1:]
        center = np.average(data.xipos[1:],axis=0,weights=weights)
        dist = data.xipos[1:] - center
        R = data.ximat[1:].reshape(-1,3,3)
        local = np.einsum("bij,bj,bkj->bik", R,model.body_inertia[1:],R)
        shifts = np.sum(dist*dist,axis=1)[:,None,None]*np.eye(3) - dist[:,:,None]*dist[:,None,:]
        full = (local + weights[:,None,None]*shifts).sum(axis=0)
        if not (np.allclose(full,T,rtol=1e-5,atol=1e-8) and np.allclose(center,json.loads(row["com_home_world_m"]),atol=3e-7)
                and np.allclose(model.site("imu").pos,json.loads(row["imu_local_m"]),atol=1e-7)
                and np.allclose(model.site("imu").quat,json.loads(row["imu_local_quat_wxyz"]),atol=1e-7)):
            raise ValueError(f"Independent CoM, tensor or IMU mismatch: {row['pack']}/{row['mass']}")
        axes = [r for r in motor_map if r["pack"] == row["pack"]]
        for i, axis in enumerate(axes):
            name = axis["joint"]
            jid = model.joint(name).id
            expected = "M210" if (row["pack"] in ("K210","KA") and name.endswith("_knee")) or (row["pack"]=="KA" and name.endswith("_ankle_pitch")) else ("XC" if name.endswith(("_hip_roll","_ankle_pitch")) else "XL")
            if (axis["code"] != expected or axis["transmission_joint"] != name or int(axis["order"]) != i
                    or not np.allclose(model.jnt_axis[jid], json.loads(axis["local_axis"]))):
                raise ValueError(f"Active servo mapping: {name}")
    require("Independent MJCF reopening, inertia and servo identities", len(mass)==9 and len(motor_map)==39,
            "evidence/full_mass_inertia.csv", "9 XMLs, 39 mapped working joints, timestep 2 ms; full CoM, tensors and IMU reconstructed")
    a, b = rows("data/episodes.csv"), rows("data/calibrated_trials.csv")
    sets = Counter(x["split"] for x in a+b)
    ids = {x["case_id"] for x in a+b}
    require("Episode counts, retained failures and split registry", len(ids)==1012 and sets=={"validation":300,"before":80,"ablation":72,"final":372,"calibrated":188}
            and any(x["complete"]=="0" for x in a) and any(x["complete"]=="0" for x in b),
            "data/episodes.csv; data/calibrated_trials.csv", dict(sets))
    by_split = {k:{x["seed"] for x in a+b if x["split"]==k} for k in sets}
    require("Independent validation, final and recalibrated test seeds", by_split["validation"]=={"23011","23029"} and by_split["final"]=={"41391","68207"}
            and by_split["calibrated"]=={"81031","81047"} and all("63117" not in v and "71017" not in v for v in by_split.values()),
            "configs/protocol.json; scripts/matched_speed.py", "63117 train; 23011/23029 validation; 41391/68207 final; 71017 command fitting; 81031/81047 confirmation")
    joint_records = rows("data/joint_loads.csv") + rows("data/calibrated_joint_loads.csv")
    joint_keys = {(r["case_id"], r["joint"]) for r in joint_records}
    joint_names = {r["joint"] for r in motor_map}
    require("All 13 joint records include failed and completed cases", len(joint_records)==len(joint_keys)==13*len(ids)
            and joint_keys=={(case,joint) for case in ids for joint in joint_names},
            "data/joint_loads.csv; data/calibrated_joint_loads.csv", "13,156 unique case/joint records for 1,012 trials")
    pairs = rows("data/calibrated_same_speed_pairs.csv")
    require("Command-independent speed match", len(pairs)==12 and all(x["matched"].lower()=="true" and abs(float(x["v_A"])-float(x["v_B"]))<=.005 for x in pairs),
            "data/calibrated_same_speed_pairs.csv", "12/12 matched within 0.005 m/s")
    require("Requested and transmitted torque remain separate", max(float(x["transmitted_error_Nm"]) for x in a+b)<1e-6,
            "data/calibrated_trials.csv", "servo transmitted torque vs MuJoCo actuator torque, max error zero")
    # Fixed pivot hanging mass. This tests the parent-on-child sign and the shift to the hinge.
    xml = '<mujoco><worldbody><body pos=".1 0 0"><joint type="hinge" axis="0 0 1"/><inertial pos=".02 0 0" mass="1" diaginertia=".002 .002 .002"/><geom type="sphere" size=".01" contype="0" conaffinity="0"/></body></worldbody></mujoco>'
    m=mj.MjModel.from_xml_string(xml); dat=mj.MjData(m); mj.mj_forward(m,dat); mj.mj_rnePostConstraint(m,dat)
    wrench=dat.cfrc_int[1]; F=wrench[3:]; M=wrench[:3]+np.cross(dat.subtree_com[1]-dat.xanchor[0],F)
    require("Wrench sign and moment transport check", np.allclose(F,[0,0,9.81]) and np.allclose(M,[0,-.1962,0]),"scripts/verify_release.py",
            "1 kg eccentric fixed support: +9.81 N world Z and -0.1962 Nm anchor Y")
    gov = rows("handoff/governing_records.csv")
    require("Worst event trace indices", len(gov)==24 and all((ROOT/"handoff"/r["source"]).is_file() for r in gov),
            "handoff/governing_records.csv", f"{len(gov)} identified worst cases across packages")
    trace_counts=[len(list((ROOT/area).glob("*.npz"))) for area in ("data/baseline_500Hz","handoff/wrench_500Hz","handoff/matched_speed_500Hz")]
    require("Raw 500 Hz motion and wrench archives retained",trace_counts==[40,66,20],"handoff; data/baseline_500Hz",
            "40 policy comparisons, 66 final/governing cases, 20 matched-speed cases")
    land = rows("handoff/landing_vectors.csv")
    for file in sorted({r["trace"] for r in land}):
        with np.load(ROOT/"handoff"/file) as z:
            pack=json.loads(str(z["info"]))["pack"]
            order={r["joint"]:int(r["order"]) for r in motor_map if r["pack"]==pack}
            vec=z["joint_wrench_anchor_axis"].reshape(-1,13,12); com=z["com"]
            case=json.loads(str(z["info"]))["case_id"]
            stored=next(x for x in b if x["case_id"]==case)
            if abs((com[1500,1]-com[-1,1])/((len(com)-1-1500)*.002)-float(stored["speed_m_s"]))>.0002:
                raise ValueError("World-axis CoM speed mismatch")
            for r in (r for r in land if r["trace"]==file):
                i=round(float(r["t_s"])/.002)
                val=[float(r[k]) for k in ("Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm","anchor_x_m","anchor_y_m","anchor_z_m","axis_x","axis_y","axis_z")]
                if not np.allclose(vec[i,order[r["joint"]]],val,atol=1e-5) or abs(np.linalg.norm(val[-3:])-1)>1e-5:
                    raise ValueError("Trace-to-landing vector mismatch")
    require("Landing vector, axis, instant and forward speed reconstruction", len(land)==156,
            "handoff/landing_vectors.csv", f"{len(land)} joint vectors (3 x 2 sides x 2 events x 13); world CoM speed reconstructed")
    cands=rows("Candidate_Comparison.csv")
    for r in cands:
        p=r["pack"]
        for item,value,condition,evidence in [
            ("Nominal mass-range speed and foot/ROM test",r["cal_range_safe_target"]+"/12",int(r["cal_range_safe_target"])==12,"data/calibrated_trials.csv"),
            ("Small impulse speed recovery",r["cal_small_ok"]+"/4",int(r["cal_small_ok"])==4,"data/response_by_condition.csv"),
            ("Large impulse controlled stop",r["cal_big_ok"]+"/4",int(r["cal_big_ok"])==4,"data/response_by_condition.csv"),
            ("Loaded double support exploration target",r["cal_ds_pct"]+" percent",float(r["cal_ds_pct"])>=8,"data/matched_gait_quality.csv"),
            ("Landing impact exploration target",r["cal_max_impact_BW"]+" BW",float(r["cal_max_impact_BW"])<=1.8,"data/calibrated_trials.csv")]:
            result("engineering",p+" "+item,"PASS" if condition else "FAIL",evidence,value)
    for k in ("Thermal duty and repeated torque","Harness branch, fuse and regenerative response","Full-subassembly clearance under tolerances","Physical robustness and emergency stop"):
        result("physical",k,"OPEN","11_Remaining_Risks.md","Requires hardware or production assembly verification")
    if core:
        print("Core numerical checks passed",len(matrix))
        return
    for r in cands:
        pack = r["pack"]
        source=next((ROOT/"handoff/wrench_500Hz").glob(f"final_{pack}_*_straight_20_rep_nominal_41391_0.npz"))
        with np.load(source) as z:
            q=z["q"]
            wanted={0,np.argmin(z["gap"]),np.argmax(q[:,2]+q[:,8]),np.argmin(q[:,3]),np.argmax(q[:,5]),np.argmin(q[:,5]),np.argmax(np.abs(z["raw"][:,4]))}
        f=f"evidence/CAD_compound_{pack}.csv"; records=rows(f)
        got={round(float(x["time_s"])/.002) for x in records}
        require(f"{pack} all scheduled compound-pose CAD checks",got==wanted and all(x["case"]==source.stem for x in records),f,
                f"{len(got)} unique poses, {len(records)} pairs, {sum(int(x['flag']) for x in records)} added-overlap flags")
    foot = rows("evidence/CAD_matched_feet.csv")
    foot_pairs = rows("evidence/CAD_matched_foot_parts.csv")
    require("Direct STEP feet at independent matched-speed extrema", {r["pack"] for r in foot} == {"S0","K210","KA"} and len(foot_pairs)==9*len(foot)
            and all(float(r["STEP_gap_mm"])>=0 and float(r["STEP_overlap_mm3"])>=0 for r in foot_pairs)
            and all(abs(float(r["simulated_signed_gap_mm"])-float(r["replayed_sim_gap_mm"]))<.01 for r in foot),
            "evidence/CAD_matched_feet.csv", f"{len(foot)} extrema, {len(foot_pairs)} exact pairs including toe and heel pads; simulated gaps replayed")
    for r in cands:
        matched = [x for x in foot if x["pack"] == r["pack"]]
        require(r["pack"]+" STEP evidence in comparison ledger", int(r["STEP_compound_poses"])==7 and abs(float(r["STEP_matched_foot_min_mm"])-min(float(x["shoe_inclusive_STEP_gap_mm"]) for x in matched))<1e-7,
                "Candidate_Comparison.csv", "nominal fixed-command compound poses and separate matched-speed foot geometry")
        overlap=max(float(x["shoe_inclusive_max_overlap_mm3"]) for x in matched)
        result("engineering",r["pack"]+" STEP shoe and opposing printed foot at selected pose(s)",
               "FAIL" if overlap>.5 else "PASS","evidence/CAD_matched_foot_parts.csv",f"Max intersection {overlap:.3f} mm3; limited to the checked extrema")
    vids=rows("evidence/video_frame_check.csv")
    require("Log-to-video verification", len(vids)==9 and all(x["pass_test"].lower()=="true" for x in vids)
            and {r["file"] for r in vids}=={f.name for f in (ROOT/"videos").glob("*.mp4")},
            "evidence/video_frame_check.csv","All nine videos decoded and indexed to recorded contact forces")
    import ast
    from PIL import Image
    sources=sorted((ROOT/"scripts").rglob("*.py"))+sorted((ROOT/"models/p62_inputs/scripts").glob("*.py"))
    for source in sources:
        ast.parse(source.read_bytes(),filename=str(source))
    require("Portable Python sources parse",len(sources)>40,"scripts",f"{len(sources)} Python sources read without creating caches")
    figures=sorted((ROOT/"figures").glob("[0-9][0-9]_*.png"))
    for figure in figures:
        with Image.open(figure) as raster:
            if min(raster.size)<360:
                raise ValueError(f"Image too small: {figure.name}")
            raster.verify()
    require("Numbered figures decode",len(figures)==17,"figures","17 PNG headers and image data checked")
    docs=sorted(ROOT.glob("[0-9][0-9]_*.md"))
    docs += [ROOT/"README.md", next(f for f in ROOT.glob("*.md") if not f.name.isascii())]
    missing=[]
    for f in docs:
        for raw in re.findall(r"\[[^\]]+\]\(([^)]+)\)",f.read_text(encoding="utf-8-sig")):
            target=unquote(raw.split("#")[0].strip("<>"))
            if target and target not in (MATRIX, MANIFEST) and "://" not in target and not (ROOT/target).exists():
                missing.append((f.name,target))
    require("Documents, figures and links",len(docs)==15 and len(list((ROOT/"figures").glob("[0-9][0-9]_*.png")))==17 and not missing,
            "README.md",f"{len(docs)} root documents, 17 numbered figures, unresolved links {missing}")
    excluded={".pyc",".pyo",".tmp",".pending",".objcache",".dll",".exp",".lib"}
    issues=[p.relative_to(ROOT).as_posix() for p in content() if p.suffix.lower() in excluded or {"__pycache__",".git",".venv","node_modules"}&set(p.parts)]
    require("Upload directory hygiene",not issues,"File_Manifest_SHA256.csv",issues)
    result("decision","Production/procurement release","HOLD","10_Motor_Cost_and_Final_Recommendation.md","K210 is a conditional mechanical study baseline")
    write(MATRIX,matrix)
    files=content()
    write(MANIFEST,[dict(relative_path=p.relative_to(ROOT).as_posix(),size_bytes=p.stat().st_size,sha256=digest(p)) for p in files])
    verify_hashes()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--core",action="store_true",help="check numerical files without writing")
    mode.add_argument("--seal",action="store_true",help="write the matrix, build the manifest and re-read it")
    args=parser.parse_args()
    if args.seal or args.core:
        audit(core=args.core)
    else:
        verify_hashes()
