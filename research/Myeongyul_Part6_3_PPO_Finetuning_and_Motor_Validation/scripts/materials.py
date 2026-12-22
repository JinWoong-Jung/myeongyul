"""Provenance, original hash comparison and exportable model / PPO input snapshot."""
import csv,hashlib,json,shutil,platform
from engine import *
from model62 import motors,writecsv,tensor,change_list,pa,SPEC
import importlib.metadata as md
def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.exists():shutil.copyfile(src,dst)
    if digest(src)!=digest(dst):raise ValueError((src,dst))
def main():
    src=WS/"Part6_2_Posture_and_Motor_CoOptimization"
    team=WS/"p60scratch/orig/skku-mascot-v0";models=ROOT/"models"
    snap=models/"p62_inputs"
    for rel in ["scripts/model62.py","scripts/core_inputs.py","scripts/replay62.py","evidence/runtime.json","evidence/legacy_check_4_motor_mass_location.csv","models/V1_policy_aligned.xml","models/policy/pi5_xc430.jit"]:
        copy(src/rel,snap/rel)
    copy(WS/"p60scratch/pi5.jit",snap/"models/policy/pi5.jit")
    selected_sources = [
        "data/package_cost_and_mass.csv", "data/motor_specifications.csv", "data/supply_power_scenarios.csv", "data/electrical_estimates.csv",
        "data/motor_graph_current.csv", "data/joint_torque_speed_margin.csv", "data/power_architecture_options.csv",
        "evidence/neutral_CAD_intersections.csv", "evidence/mount_datum_sensitivity.csv",
        "evidence/legacy_motor_fit_check.csv", "evidence/legacy_sources.csv", "07_Electrical_and_Power_Compatibility.md",
    ]
    for rel in selected_sources:
        copy(src/rel,snap/rel)
    for rel in ("06_Inventor_Rev1/PhoneBot_Rev1_LowerBody_Base_9XL4XC.stp","00_vendor_cad/XM430_idler.stp"):
        copy(WS/"p4work/PhoneBot_Final_CAD_Review"/rel,ROOT/"evidence/cad_inputs"/rel)
    for pattern in ["evidence/nt_*.csv","evidence/mass_input/data/*.csv","models/collision_meshes/*.obj"]:
        for file in src.glob(pattern):
            copy(file,snap/file.relative_to(src))
    # All exported mass variants reference the same snapshot of the eight mesh payloads.
    for module in list(sys.modules.values()):
        file=getattr(module,"__file__",None)
        if not file:continue
        file=Path(file).resolve()
        if file.suffix==".py" and file.is_relative_to(team):
            copy(file,ROOT/"scripts/team"/file.relative_to(team))
    for rel in ["sim/walk/gait.py","sim/walk/servo.py","sim/walk/train.py","sim/walk/rewards.py","sim/walk/sense.py","sim/walk/ppo.py","sim/walk/env.py"]:
        copy(team/rel,ROOT/"scripts/team"/rel)
    copy(team/"out/walk/pi5_xc430/checkpoint.pt",ROOT/"checkpoints/COMMON_0000000.pt")
    copy(team/"out/walk/pi5_xc430/config.json",ROOT/"configs/original_pi5_xc430.json")
    for pack in SCALE:
        for mass in ("min","rep","max"):
            target=models/f"{pack}_{mass}.xml"
            model(dict(pack=pack,mass=mass),save=target)
            xml=mod.ET.parse(target)
            for mesh in xml.findall(".//asset/mesh"):
                mesh.set("file","p62_inputs/models/collision_meshes/"+Path(mesh.get("file")).name)
            xml.write(target,encoding="utf-8",xml_declaration=True)
    jrows=[];links=[];massrows=[]
    for pack in SCALE:
        for mass in ("min","rep","max"):
            m=model(dict(pack=pack,mass=mass));d=initial(m);mi=d.subtree_com[0].copy();Iworld=np.zeros((3,3))
            for j in range(1,m.nbody):
                R=d.ximat[j].reshape(3,3);I=(R*m.body_inertia[j])@R.T+m.body_mass[j]*pa(d.xipos[j]-mi);Iworld+=I
                links.append(dict(pack=pack,mass=mass,link=m.body(j).name,kg=m.body_mass[j],local_CoM_m=json.dumps(m.body_ipos[j].tolist()),I_com_body_axes_kgm2=json.dumps(tensor(m,j).tolist()),I_world_axes_at_full_CoM=json.dumps(I.tolist())))
            massrows.append(dict(pack=pack,mass=mass,kg=m.body_mass.sum(),com_home_world_m=json.dumps(mi.tolist()),I_home_world_at_com_kgm2=json.dumps(Iworld.tolist()),
                                 imu_body=m.body(m.site_bodyid[m.site("imu").id]).name,imu_local_m=json.dumps(m.site("imu").pos.tolist()),imu_local_quat_wxyz=json.dumps(m.site("imu").quat.tolist()),timestep_s=m.opt.timestep,control_s=.02))
            if mass!="rep":continue
            for i,(n,sku) in enumerate(zip(names,motors(pack))):
                j=m.joint(n).id;act=m.actuator(n).id
                jrows.append(dict(pack=pack,order=i,joint=n,code=sku,case_mass_g=SPEC[sku][0],servo_index=act,transmission_joint=m.joint(m.actuator_trnid[act,0]).name,
                                  local_axis=json.dumps(m.jnt_axis[j].tolist()),local_anchor_m=json.dumps(m.jnt_pos[j].tolist()),mjcf_range_deg=json.dumps(np.degrees(m.jnt_range[j]).tolist()),
                                  home_rad=home[7+i]))
    writecsv(ROOT/"evidence/link_inertias.csv",links);writecsv(ROOT/"evidence/full_mass_inertia.csv",massrows);writecsv(ROOT/"evidence/active_motor_map.csv",jrows)
    # Compare against frozen published ledgers. New research writes only inside its own package or scratch.
    checks=[]
    for name in ["Part5_4_5_Upper_Body_Integration_and_Mass_Properties","Part6_0_1_Simulation_and_Joint_Load_Analysis","Part6_2_Posture_and_Motor_CoOptimization"]:
        folder=WS/name;manifest=next((x for x in folder.glob("*anifest*.csv") if x.is_file()),None)
        if not manifest:continue
        for r in csv.DictReader(manifest.open(encoding="utf-8-sig")):
            path=r.get("relative_path") or r.get("path") or r.get("file");ref=r.get("sha256") or r.get("SHA256")
            if not path or not ref:continue
            f=folder/path;check=digest(f) if f.is_file() else ""
            checks.append(dict(study=name,path=path,prior=ref,current=check,matches=int(check.lower()==ref.lower())))
    writecsv(ROOT/"evidence/previous_manifest_check.csv",checks)
    l=train.load(team/"out/walk/pi5_xc430/checkpoint.pt").learner
    example=np.random.default_rng(313).normal(0,.1,(32,52)).astype(np.float32)
    jit=policy("S0",0);err=abs(jit(example)-l.act_mean(example)).max()
    cp=[]
    for cfg in ("pi5","pi5_xc430"):
        file=team/f"out/walk/{cfg}/checkpoint.pt"
        o=train.load(file)
        cp.append(dict(archive=cfg,sha256=digest(file),old_transitions=o.steps,original_xc_ratio=o.xc430_torque_scale,actor_dim=52,critic_dim=120,action_dim=13))
    writecsv(ROOT/"evidence/checkpoint_compatibility.csv",cp)
    (ROOT/"evidence/runtime.json").write_text(json.dumps(dict(Python=platform.python_version(),platform=platform.platform(),pytorch=torch.__version__,mujoco=mj.__version__,
        numpy=np.__version__,torch_cuda_available=torch.cuda.is_available(),original_vs_jit_max_abs_action=float(err),prior_files_checked=len(checks),prior_mismatches=sum(1-x["matches"] for x in checks),
        archive_normalizer_count=float(l.actor_norm.count),train_seed=SEED),indent=2))
if __name__=="__main__":main()

