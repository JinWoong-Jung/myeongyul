"""Recompile final MJCF, reload selected actors, check frame-level evidence, publish and rehash inventory."""
import re
import subprocess
import sys
from collections import Counter
from urllib.parse import unquote
from tabulate631 import *
from render_videos import ffmpeg
def main():
    from engine import initial,observation,Engine
    from common631 import read_calibration
    for path in (ROOT/"configs/calibration").glob("*.json"):
        calibration = read_calibration(path)
        assert len(calibration["mapping"]) == len(calibration["goals"]) == len(calibration["method"])
        entry = json.loads(path.read_text(encoding="utf-8"))
        if "values_from" in entry:
            assert (path.parent / entry["fit_trials"]).is_file()
    from metrics import THRESHOLD
    import importlib.metadata as metadata
    import platform
    prior=rows(PREVIOUS/"File_Manifest_SHA256.csv");bad=[r["relative_path"] for r in prior if not (PREVIOUS/r["relative_path"]).is_file() or digest(PREVIOUS/r["relative_path"])!=r["sha256"]]
    if bad:raise ValueError(("Part 6.3 source",bad))
    inp=rows(ROOT/"evidence/input_provenance.csv");assert all(digest(ROOT/r["local_path"])==r["sha256"] for r in inp)
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());p=opt["selected"]
    mass=pd.read_csv(ROOT/"evidence/prior/full_mass_inertia.csv");mass=mass[mass.pack=="K210"].set_index("mass")
    physics=[];models=[]
    for key in ("min","rep","max"):
        m=mj.MjModel.from_xml_path(str(ROOT/"models"/("K210_"+key+".xml")));d=initial(m);mj.mj_forward(m,d)
        expected=float(mass.at[key,"kg"]);measured=m.body_mass.sum()
        if abs(expected-measured)>1e-6:raise ValueError(("mass",key,expected,measured))
        models.append(m);physics.append(dict(mass=key,total_kg=measured,prior_kg=expected,nq=m.nq,nv=m.nv,nu=m.nu,physics_dt=m.opt.timestep,home_pose=d.qpos.tolist(),compile="OK"))
        mj.mj_step(m,d)
        if not np.isfinite(d.qpos).all():raise ValueError("Nonfinite initial integration")
    reg=rows(ROOT/"evidence/policy_registry.csv");x=np.random.default_rng(638800).normal(0,.35,(64,52)).astype(np.float32);log=[]
    for row in reg:
        path=ROOT/row["path"];assert digest(path)==row["sha256"]
        if row["kind"]=="deployed_research_actor":
            jit=torch.jit.load(str(path)).eval()
            with torch.inference_mode():y=jit(torch.from_numpy(x)).numpy()
            err=float(np.max(abs(y-actor(p)(x))));assert err<=2e-6
        else:
            st=torch.load(path,map_location="cpu",weights_only=False);l=ppo.Learner(ppo.PPOConfig(**st["ppo"]));l.load_state(st);y=l.act_mean(x);err=0.
        assert y.shape==(64,13) and np.isfinite(y).all();log.append(dict(policy=row["policy"],path=row["path"],test_inputs=64,output_axes=13,actor_reload="OK",export_max_error=err))
    eng=Engine("K210",models,[1],1);r=eng.read();obs,c=observation(eng,r,np.array([[.422,0.,0.]]),np.zeros((1,13)),np.array([[0.,-np.pi]]),np.zeros((1,2)))
    assert obs.shape==(1,52) and c.shape==(1,120)
    data=eng.unpack(eng.advance(actor(p)(obs),True)[0]);assert data["q"].shape==(10,13) and data["transmission_error"].max()<=.00005
    write(ROOT/"evidence/checkpoint_reload.csv",log)
    versions={}
    for distribution in ("scipy","cadquery","cadquery-ocp","pandas","matplotlib","Pillow"):
        try:versions[distribution]=metadata.version(distribution)
        except metadata.PackageNotFoundError:versions[distribution]="not exposed by Python package metadata"
    savejson(ROOT/"evidence/numerical_environment.json",dict(packages=versions,native_dll_sha256=digest(TMP/"physics631.dll"),physics_source_sha256=digest(ROOT/"scripts/physics.cpp"),compile="MSVC /O2 /std:c++17 /openmp /LD",torch_threads=torch.get_num_threads(),python_executable_name=Path(sys.executable).name))
    savejson(ROOT/"evidence/runtime_and_models.json",dict(platform=platform.platform(),python=platform.python_version(),mujoco=mj.__version__,torch=torch.__version__,numpy=np.__version__,loop="native C++/OpenMP, 10 x 2 ms for one action",models=physics,actor_obs_shape=obs.shape,critic_obs_shape=c.shape,prior_files_hash_verified=len(prior),prior_manifest_sha256=digest(PREVIOUS/"File_Manifest_SHA256.csv"),source_files_hash_verified=len(inp)))
    links=[]
    for file in ROOT.rglob("*.md"):
        for ref in re.findall(r'\[[^\]]*\]\(([^)]+)\)',file.read_text(encoding="utf-8-sig")):
            if ref.startswith(("https://","http://","#","mailto:")):continue
            target=(file.parent/unquote(ref.split("#")[0]).strip("<>")).resolve()
            reserved=(target in (ROOT/"File_Manifest_SHA256.csv",ROOT/"Verification_Matrix.csv"))
            links.append(dict(document=file.relative_to(ROOT).as_posix(),link=ref,exists=int((reserved or target.exists()) and (target==ROOT or ROOT in target.parents))))
    if any(not r["exists"] for r in links):raise ValueError(("broken links",[r for r in links if not r["exists"]]))
    write(ROOT/"evidence/link_verification.csv",links)
    media=[];video_dir=ROOT/"videos"
    for path in sorted(video_dir.glob("*.mp4")):
        subprocess.run([ffmpeg(),"-nostdin","-v","error","-i",str(path),"-map","0:v:0","-f","null","-"],check=True)
        frames=read(video_dir/(path.stem+"_frames.csv"));maxerr=0;modeerr=0;timeerr=0
        for source,group in frames.groupby("source"):
            with np.load(ROOT/"traces"/source) as z:
                idx=group.physics_index.to_numpy(int);gf=z["grf"][idx];maxerr=max(maxerr,float(np.max(abs(gf-group[["L_N","R_N"]].to_numpy()))))
                modeerr+=int(np.sum(z["mode"][idx]!=group["mode"]));timeerr=max(timeerr,float(max(abs(group.physics_t-idx*.002))))
        if maxerr>.0002 or modeerr or timeerr>.00001:raise ValueError(path.name)
        media.append(dict(video=path.name,decoded="all frames",fps=20,frames=frames.frame.nunique(),source_panels=frames.panel.nunique(),maximum_force_overlay_error_N=maxerr,mode_disagreements=modeerr,maximum_time_error_s=timeerr))
    if len(media)!=8:raise ValueError(("expected 8 videos",len(media)))
    write(ROOT/"evidence/video_frame_verification.csv",media)
    from PIL import Image
    for path in (ROOT/"figures").glob("*.png"):
        with Image.open(path) as im:im.verify()
    hold=pd.concat([read(f) for f in (ROOT/"data/holdout").glob("*.csv")],ignore_index=True);assert not hold.case_id.duplicated().any()
    nom=hold[hold.split.eq("holdout_nominal")]
    assert set(nom.policy)==set(opt["policies"])
    assert (nom.groupby(["policy","mass"]).size()==10).all() and set(nom.mass)=={"min","rep","max"}
    for scene,N in (("small",4.),("mid",8.),("large",12.)):
        push=hold[(hold.split=="holdout_push_"+scene)&(hold.mass=="rep")]
        assert len(push)==20 and push.strength_N.eq(N).all() and np.allclose(push.push_s,.08)
        assert set(push.variant)=={"std","oblique"} and push.groupby("variant").size().eq(10).all()
    assert len(hold[hold.split=="holdout_false_stops"])==20 and len(hold[hold.split=="holdout_transitions"])==6
    proto=PROTO;ids=set(proto["holdout_seeds"]);assert set(hold.seed).issubset(ids)
    assert ids.isdisjoint(proto["training"]+proto["validation_seeds"]+[proto["screen_seed"],proto["command_fit_seed"],proto["control_development_seed"],631127])
    val=read(ROOT/"data/final_policy_comparison.csv").set_index("policy").loc[p];cad=read(ROOT/"evidence/STEP_interference.csv");landing=read(H/"Concurrent_Design_Load_Vectors.csv")
    assert len(cad.pose.unique())==8 and max(abs(landing.transform_roundtrip_error))<1e-6 and (landing.groupby(["case_id","event"]).joint.nunique()==13).all()
    nominal_step=read(ROOT/"evidence/STEP_nominal_minima.csv")
    assert nominal_step.groupby("mass").size().eq(9).all() and len(nominal_step)==27 and nominal_step.sim_replay_abs_difference_mm.max()<.015
    governing=read(H/"Governing_Load_Cases.csv");vectors=read(H/"Governing_Simultaneous_Vectors.csv")
    assert len(governing)==12 and len(vectors)==156 and governing.abs_difference.max()<=.001
    refs = dict(zip(zip(governing.case_id, "envelope_" + governing.criterion), governing.window_path))
    assert all(refs[(r.case_id, r.event)] == r.source for r in vectors.itertuples())
    for r in governing.itertuples():
        with np.load(H/r.window_path) as z:assert r.sample in z["physics_index"] and z["joint_wrench_anchor_axis"].shape[1:]==(13,12)
    long=read(ROOT/"data/long_duration_evaluation.csv");s=read(ROOT/"data/recovery_and_stop_summary.csv");s=s[s.mass=="rep"].set_index("scene")
    matrix=[]
    def check(topic,status,result,src):matrix.append(dict(check=topic,status=status,observed=result,evidence=src))
    check("원본 보존","PASS",str(len(prior))+"개 SHA-256 일치","evidence/runtime_and_models.json");check("모델 재컴파일 및 추론","PASS","질량 3개, actor 52→13, critic 120","evidence/checkpoint_reload.csv")
    for k,target,fn in [("both_support_pct",8,lambda x,y:x>=y),("impact_30ms_p95_BW",1.8,lambda x,y:x<=y),("knee_sat_pct",5,lambda x,y:x<=y),("hip_roll_sat_pct",10,lambda x,y:x<=y),("ankle_pitch_sat_pct",5,lambda x,y:x<=y),("flight_any_pct",0,lambda x,y:x<=y),("phase_deg",180,lambda x,y:abs(x-y)<=20),("foot_lift_mm",22.5,lambda x,y:15<=x<=30)]:check(k,"MET" if fn(val[k],target) else "NOT_MET",f"{val[k]:.4f}","data/final_policy_comparison.csv")
    check("3질량 목표·기하","MET" if val.safe_target_n==val.normal_n else "NOT_MET",f"{int(val.safe_target_n)}/{int(val.normal_n)}","data/mass_robustness_summary.csv")
    check("대표 8 STEP 자세","DETECTED" if cad.added_flag.any() else "SAMPLED_PASS",str(int(cad.added_flag.sum()))+" additional overlap flags","evidence/STEP_interference.csv")
    check("명목 최소 자세 STEP","SAMPLED_PASS" if nominal_step.STEP_overlap_mm3.max()<=.5 else "DETECTED",f"3 poses, 27 exact pairs, min {nominal_step.STEP_gap_mm.min():.3f} mm","evidence/STEP_nominal_minima.csv")
    registry = read(ROOT/"data/disturbance_test_registry.csv")
    lateral = registry[(registry.mass == "rep") & (registry.scene == "large") & (registry.variant == "std")]
    check("기존 순측방 12 N 안전 정지", "MET" if lateral.stop_success.all() else "NOT_MET", f"{int(lateral.stop_success.sum())}/{len(lateral)}", "data/disturbance_test_registry.csv")
    quality = read(ROOT/"data/gait_quality_summary.csv")
    gait = quality[(quality.policy == p) & (quality.split == "holdout_instrumented") & (quality.scene == "straight") & (quality.mass == "rep") & (quality.cond == "nominal")]
    assert len(gait) == 2
    check("단단한 접지 중 미끄럼/스트라이드", "MET" if gait.slip_over_stride_pct.max() <= 5 else "NOT_MET", f"{gait.slip_over_stride_pct.min():.2f}–{gait.slip_over_stride_pct.max():.2f}%, 목표 5%", "data/gait_quality_summary.csv")
    check("기타 반복 구동 부하", "OPEN", f"{val.worst_other_joint} 포화 {val.worst_other_sat_pct:.2f}%", "data/final_policy_comparison.csv")
    for sc in ("small","large"):
        v=s.loc[sc];check(sc+"_disturbance","MET" if v.success==v.n else "NOT_MET",f"{int(v.success)}/{int(v.n)}","data/recovery_and_stop_summary.csv")
    check("60·120초 연속 시험","MEASURED",str(int(long[long.scene=="straight"].complete.sum()))+"/4","data/long_duration_evaluation.csv")
    check("동시 하중과 기준 극값","PASS",str(len(landing))+"개 동시축 벡터 · 과거 극값 4종","handoff/Part6_4_Input/Concurrent_Design_Load_Vectors.csv")
    check("정책·영상·링크","PASS",f"{len(log)} reloads, {len(media)} decoded videos, {len(links)} local links","evidence/video_frame_verification.csv")
    check("열·실기 안전·설계 승인","OPEN","동력계·퓨즈·회생·온도·피로·안전 정지 실물 미검증","13_Remaining_Risks_and_Physical_Test_Plan.md")
    write(ROOT/"Verification_Matrix.csv",matrix)
    manifest=ROOT/"File_Manifest_SHA256.csv";items=[]
    for file in sorted(ROOT.rglob("*")):
        if not file.is_file() or file==manifest:continue
        rel=file.relative_to(ROOT)
        if {"__pycache__",".git",".venv","node_modules"}&set(rel.parts) or file.suffix.lower() in (".pyc",".pending",".tmp",".dll",".key",".pem"):raise ValueError(("unwanted",rel))
        items.append(dict(relative_path=rel.as_posix(),file_size_bytes=file.stat().st_size,sha256=digest(file),file_type=file.suffix.lower().lstrip(".")))
    write(manifest,items);byhash=Counter(r["sha256"] for r in items);dups=[[q["relative_path"] for q in items if q["sha256"]==v] for v,n in byhash.items() if n>1]
    if dups:
        raise ValueError(("Duplicate distribution payloads", dups))
    for rr in rows(manifest):
        path=ROOT/rr["relative_path"]
        if path.stat().st_size!=int(rr["file_size_bytes"]) or digest(path)!=rr["sha256"]:raise ValueError(rr["relative_path"])
    paths_now={f.relative_to(ROOT).as_posix() for f in ROOT.rglob("*") if f.is_file() and f!=manifest}
    assert paths_now=={r["relative_path"] for r in items}
    result=dict(total_files=len(items)+1,manifest_payloads=len(items),total_bytes=sum(x["file_size_bytes"] for x in items)+manifest.stat().st_size,manifest_sha256=digest(manifest),duplicates=dups,holdout_records=len(hold),checked_links=len(links),videos=len(media),original_hashes=len(prior))
    for item in links:
        if not ((ROOT/item["document"]).parent/unquote(item["link"].split("#")[0]).strip("<>")).exists():raise ValueError(item)
    savejson(TMP/"delivery_verification.json",result);print(json.dumps(result),flush=True)
if __name__=="__main__":main()

