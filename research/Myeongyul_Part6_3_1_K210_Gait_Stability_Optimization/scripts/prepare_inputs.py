"""Create a verified subset of the Part 6.3 delivery for the new K210 study."""
import csv
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT.parent / "Myeongyul_Part6_3_PPO_Finetuning_and_Motor_Validation"
for name in ("evidence","evidence/prior","models","configs","checkpoints","traces","figures","videos","training_logs","data","handoff/Part6_4_Input"):
    (ROOT/name).mkdir(parents=True,exist_ok=True)
scratch=ROOT.parent/"p631scratch"
scratch.mkdir(exist_ok=True)
def sha(p):
    with p.open("rb") as src:
        return hashlib.file_digest(src,"sha256").hexdigest()
def read(p):
    with p.open(encoding="utf-8-sig") as src:return list(csv.DictReader(src))
def main():
    copied={}
    archived={r["relative_path"]:r["sha256"] for r in read(OLD/"File_Manifest_SHA256.csv")}
    def copy(f, dest=None):
        to=dest or f
        if f in copied:return
        src=OLD/f;out=ROOT/to;out.parent.mkdir(parents=True,exist_ok=True)
        if not out.is_file():shutil.copyfile(src,out)
        h=sha(src)
        if sha(out)!=h or h!=archived[f]:raise ValueError(f)
        copied[f]=dict(previous_path=f,local_path=to,sha256=h)
    for folder in ("scripts/team","models/p62_inputs/scripts","models/p62_inputs/evidence/mass_input","models/p62_inputs/models/collision_meshes","evidence/cad_inputs"):
        for path in (OLD/folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:copy(path.relative_to(OLD).as_posix())
    for f in ("evidence/runtime.json","evidence/legacy_check_4_motor_mass_location.csv","evidence/nt_XL.csv","evidence/nt_XC.csv","evidence/nt_M210.csv","models/V1_policy_aligned.xml","models/policy/pi5_xc430.jit","data/motor_specifications.csv"):
        copy("models/p62_inputs/"+f)
    for mass in ("min","rep","max"):copy(f"models/K210_{mass}.xml")
    for name in ("COMMON_0000000.pt","K210_C_0250000.pt","K210_C_1000000.pt"):copy("checkpoints/"+name)
    for name in ("15a_Gait_Evaluation_Standard.md","15_Gait_Quality_Metrics.csv","70cm_training_runs.csv","full_mass_inertia.csv","active_motor_map.csv","CAD_matched_feet.csv","frozen_policy_comparison.csv"):
        copy("evidence/"+name,"evidence/prior/"+name)
    for name in ("Candidate_Comparison.csv","Checkpoint_Evaluation.csv","Training_Run_Manifest.csv","Verification_Matrix.csv","12_Part6_4_Handoff.md"):
        copy(name,"evidence/prior/"+name+(".txt" if name=="12_Part6_4_Handoff.md" else ""))
    for f in ("configs/protocol.json","configs/commands_K210_0.json","configs/commands_K210_250000.json","training_logs/K210_C.csv","data/same_speed_policy_effects.csv","handoff/governing_records.csv"):
        copy(f,"evidence/prior/"+Path(f).name)
    for name in ("study.py","metrics.py","trace_review.py","cad_check.py","check_runtime.py","calibrated_tables.py"):
        if name in ("study.py","metrics.py","trace_review.py","cad_check.py"):copy("scripts/"+name)
    with (ROOT/"evidence/input_provenance.csv").open("w",encoding="utf-8-sig",newline="") as out:
        w=csv.DictWriter(out,fieldnames=["previous_path","local_path","sha256"]);w.writeheader();w.writerows(copied.values())
    print("Verified",len(copied),"source payloads")
if __name__=="__main__":main()
