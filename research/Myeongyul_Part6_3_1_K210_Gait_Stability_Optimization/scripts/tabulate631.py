"""Join holdout, training and engineering records while retaining units, splits and missing evidence."""
import math
import shutil
from collections import Counter
import pandas as pd
from common631 import *
from engine import names,P62,mj
from engineering_loads import H
from selection import numbers
def read(p):return pd.read_csv(p,encoding="utf-8-sig")
def dump(df,file):
    f=ROOT/file;f.parent.mkdir(exist_ok=True,parents=True);df.to_csv(f,index=False,encoding="utf-8-sig",float_format="%.9g")
def ci(k,n):
    if not n:return np.nan,np.nan
    p=k/n;z=1.95996398;den=1+z*z/n;c=(p+z*z/(2*n))/den;h=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0.,c-h),min(1.,c+h)
def getstat(df,col,fn="mean"):
    if df.empty or col not in df:return np.nan
    return getattr(df[col],fn)()
def export_actor(label):
    import torch
    from engine import ppo
    if label=="old0":return P62/"models/policy/pi5_xc430.jit"
    src=path_for(label);state=torch.load(src,map_location="cpu",weights_only=False);learner=ppo.Learner(ppo.PPOConfig(**state["ppo"]));learner.load_state(state)
    class MeanActor(torch.nn.Module):
        def __init__(self):
            super().__init__();self.norm=learner.actor_norm;self.net=learner.actor
        def forward(self,x):
            mean,_=self.net(self.norm(x));return torch.tanh(mean)
    dest=ROOT/"checkpoints"/(label+"_actor.jit")
    torch.jit.trace(MeanActor().eval(),torch.zeros(2,52)).save(str(dest));return dest
def main():
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());sel=opt["selected"];path_choice=json.loads((ROOT/"configs/path_choice.json").read_text())
    hold=pd.concat([read(f) for f in sorted((ROOT/"data/holdout").glob("*.csv"))],ignore_index=True)
    if hold.case_id.duplicated().any():raise ValueError("A unique trial was overwritten")
    hold["target_pass"]=(hold.complete.eq(1)&hold.safe_geometry.eq(1)&(abs(hold.speed_m_s-hold.goal)<=.1*hold.goal+.0000001)).astype(int)
    hold["model_version"]="K210-Rev1-NT-11.024V or stated sensitivity";hold["policy_id"]=hold.policy
    docs=[json.loads(f.read_text()) for f in sorted((TMP/"records").glob("holdout_*.json"))]
    def operating_class(r):
        if not r["complete"] or r["cond"]!="nominal" or r["scene"] in ("large","mid"):return "abnormal"
        return "small_disturbance" if r["scene"]=="small" else "routine"
    def part(key):return pd.DataFrame([dict(case_id=x["episode"]["case_id"],policy=x["episode"]["policy"],scene=x["episode"]["scene"],mass=x["episode"]["mass"],cond=x["episode"]["cond"],lead=x["episode"]["lead"],load_class=operating_class(x["episode"]),**r) for x in docs for r in x[key]])
    j=part("joints");w=part("loads");e=part("power");bus=read(ROOT/"data/electrical_bus_estimates.csv")
    dump(j,"data/joint_load_summary.csv");dump(w,"handoff/Part6_4_Input/Joint_Reaction_Loads.csv")
    dump(j[["case_id","policy","joint","sku","peak_Nm","omega_at_peak_rad_s","positive_Nm","positive_rad_s","negative_Nm","negative_rad_s","dynamic_margin_p05_Nm","deficit_p99_Nm","available_exceeded_pct","rad_s_p99","rad_s_max"]],"data/torque_speed_margin.csv")
    dump(j[["case_id","joint","sat_pct","saturation_events","longest_sat_ms","drive_sat_pct","brake_sat_pct"]],"data/saturation_duration_summary.csv")
    full=pd.DataFrame([r["episode"] for r in docs]);dump(full,"data/gait_quality_summary.csv")
    dump(hold[["case_id","policy_id","model_version","seed","mass","scene","cond","goal","lead","complete","safe_geometry","duration_s","speed_m_s","target_pass","rom_excess_deg","min_foot_gap_mm","max_foot_contact_N"]],"data/collision_summary.csv")
    nf=hold[hold.split.eq("holdout_nominal")];rep=nf[nf.mass.eq("rep")]
    push=hold[hold.split.str.startswith("holdout_push_")];dump(push,"data/disturbance_test_registry.csv")
    groups=[]
    for (sc,m),v in push.groupby(["scene","mass"]):
        ok=int((v.small_recovered if sc=="small" else v.stop_success).sum());k=len(v);lo,hi=ci(ok,k)
        groups.append(dict(scene=sc,mass=m,n=k,success=ok,low95=lo,high95=hi,survivors=v.complete.sum(),falls=k-v.complete.sum(),detect=v.detect_s.notna().sum(),median_delay_s=v.reaction_delay_s.median(),false_stops=v.false_stop.sum(),settle_s=v.stop_s.median(),distance_m=v.stop_distance_m.median(),last3_m_s=v.last3_m_s.mean()))
    dump(pd.DataFrame(groups),"data/recovery_and_stop_summary.csv")
    masses=nf.groupby(["policy","mass"],as_index=False).agg(trials=("case_id","size"),survived=("complete","sum"),target_safe=("target_pass","sum"),v_min_m_s=("speed_m_s","min"),v_mean_m_s=("speed_m_s","mean"),v_max_m_s=("speed_m_s","max"),min_collision_gap_mm=("min_foot_gap_mm","min"))
    dump(masses,"data/mass_robustness_summary.csv")
    servo=hold[hold.split.eq("holdout_servo_contact")].groupby(["policy","cond"],as_index=False).agg(trials=("case_id","size"),survived=("complete","sum"),target_safe=("target_pass","sum"),speed_m_s=("speed_m_s","mean"),hip_roll_sat_pct=("hip_roll_sat_pct","mean"),impact_BW=("impact_30ms_p95_BW","mean"),min_gap_mm=("min_foot_gap_mm","min"));dump(servo,"data/motor_model_sensitivity.csv")
    long=hold[hold.split.isin(["holdout_long","holdout_long120","holdout_transitions"])];dump(long,"data/long_duration_evaluation.csv")
    def inherited(label):
        if label in ("old0","old250","old1m"):return {"old0":0,"old250":250000,"old1m":1000000}[label]
        source=label.split("_")[0]
        parent="old250" if source=="pathB" or (source.startswith("seed") and path_choice["path"]=="B") else "old0"
        if source=="stopFT":parent=json.loads((ROOT/"configs/recovery_decision.json").read_text())["parent"]
        return inherited(parent)+int(label.split("_")[-1][:-1])*1000
    runs=[]
    for f in sorted((ROOT/"training_logs").glob("*.csv")):
        raw=read(f);r=raw.iloc[-1]
        assert np.array_equal(raw.transitions.to_numpy(),np.arange(1,len(raw)+1)*2500) and len(raw)*2500==int(r.transitions)
        runs.append(dict(run=r.run_id,recipe=r.recipe,starting_policy=r.start,seed=r.seed,new_transitions=r.transitions,updates=r["update"],per_env_steps=r.transitions//100,physics_substeps=10*r.transitions,pure_training_s=r.elapsed_s,throughput=r.transitions/r.elapsed_s,start_sha256=r.start_sha256,historical_at_start=40058880+inherited(r.start)))
    dump(pd.DataFrame(runs),"data/training_run_manifest.csv")
    chart=[]
    for f in sorted((ROOT/"data/development").glob("validation_*.csv")):chart.append(numbers(f.stem[len("validation_"):],"validation"))
    curve=pd.DataFrame(chart);curve["new_k"]=curve.policy.str.extract(r'_(\d+)k$').astype(float).fillna(0);dump(curve,"data/checkpoint_evaluation.csv")
    logs=pd.concat([read(f) for f in sorted((ROOT/"training_logs").glob("*.csv"))],ignore_index=True)
    logs["block"]=(logs.transitions-1)//250000;stats=[k for k in ("reward","speed","progress","team","landing","saturation","dual_load","energy","forward_m_s","speed_error_abs","sat_share","kl","learning_rate") if k in logs]
    lc=logs.groupby(["run_id","stage","block"],as_index=False)[stats].mean();dump(lc,"data/learning_curve_summary.csv")
    screen=read(ROOT/"data/development/screen_decision.csv")
    descriptions={"old0":"historical reference","R0":"previous mixed reward","R1":"actual-speed tracking and bounded progress","R2":"R1 with loaded transfer, landing and foot drag","R3":"R1 with joint deficits and lateral arm","R4":"combined R2 and R3"}
    screen["recipe"]=[l.split("_")[1] if "_" in l else l for l in screen.policy];screen["terms"]=screen.recipe.map(descriptions)
    screen["new_training_transitions"]=np.where(screen.recipe.eq("old0"),0,250000);screen["screen_seed"]=PROTO["screen_seed"];screen["new_training_seed"]=np.where(screen.recipe.eq("old0"),np.nan,PROTO["training"][0])
    dump(screen,"data/reward_experiment_registry.csv")
    cal=[]
    for f in sorted((ROOT/"configs/calibration").glob("*.json")):
        value=read_calibration(f);cal.extend(dict(policy=f.stem,fit_seed=value["fit_seed"],actual_target_m_s=g,command=u,method=k) for g,u,k in zip(value["goals"],value["mapping"],value["method"]))
    dump(pd.DataFrame(cal),"data/command_speed_calibration.csv")
    rows_out=[];comparators=opt["policies"]
    for p in comparators:
        n=nf[nf.policy.eq(p)];r=rep[rep.policy.eq(p)]
        instrumentation="holdout_instrumented" if p==sel else "holdout_joint_compare"
        inst=full[(full.policy==p)&(full.split==instrumentation)&(full.scene=="straight")&(full.mass=="rep")&(full.cond=="nominal")]
        if len(inst)!=2:raise ValueError(("Expected both leads for equal instrumentation",p,len(inst)))
        jl=j[j.case_id.isin(inst.case_id)];bt=bus[bus.case_id.isin(inst.case_id)&bus.branch.isin(["leg_L","leg_R"])&bus.model.eq("higher_loss")];controls=hold[hold.split.eq("holdout_controls")&hold.policy.eq(p)];fix=hold[hold.split.eq("holdout_fixed")&hold.policy.eq(p)]
        jr=jl.groupby("joint").sat_pct.mean().dropna();other=jr[[k for k in jr.index if not any(v in k for v in ("knee","hip_roll","ankle_pitch"))]]
        src=p.split("_")[0];dose=int(p.split("_")[-1][:-1])*1000 if "_" in p else 0
        h0=(250000 if p=="old250" or src=="pathB" or (src.startswith("seed") and path_choice["path"]=="B") else (1000000 if p=="old1m" else 0))
        res=dict(policy=p,selected=int(p==sel),new_transitions=dose,previous_K210_transitions=h0,calibrated_command=getstat(r,"internal_command"),fixed_0422_speed=getstat(fix,"speed_m_s"),safe_target_n=int(n.target_pass.sum()),normal_n=len(n),rep_speed_m_s=getstat(r,"speed_m_s"),rep_speed_min=getstat(r,"speed_m_s","min"),rep_speed_max=getstat(r,"speed_m_s","max"),survive_n=int(n.complete.sum()),safe_geometry_n=int(n.safe_geometry.sum()),normal_min_sim_gap_mm=n.min_foot_gap_mm.min(),small_recovered=int(controls.small_recovered.sum()),small_n=len(controls[controls.scene=="small"]),large_stopped=int(controls.loc[controls.scene=="large","stop_success"].sum()),large_n=len(controls[controls.scene=="large"]),ordinary_stop=int(controls.loc[controls.scene=="stop","stop_success"].sum()),worst_other_joint=other.idxmax() if len(other) else "",worst_other_sat_pct=other.max(),max_sat_ms=jl.longest_sat_ms.max(),branch_peak_A=bt.peak_A.max(),branch_rms_A=bt.rms_A.max())
        for key in ("both_support_pct","flight_any_pct","knee_sat_pct","hip_roll_sat_pct","ankle_pitch_sat_pct","hip_pitch_sat_pct","ankle_roll_sat_pct","impact_30ms_p95_BW","phase_deg","tilt_rms_deg"):res[key]=getstat(r,key)
        for key in ("reextension_torque_p95_Nm","reextension_p95_deg_s","force_weighted_slip_p95_mm_s","foot_lift_mm","roll_rms_deg","pitch_rms_deg","last_heading_deg"):res[key]=getstat(inst,key)
        res.update(long_max_completed_s=getstat(long[(long.policy==p)&long.scene.eq("straight")&long.complete.eq(1)],"duration_s","max"),STEP_min_mm=np.nan)
        res["total_K210_ancestry_transitions"]=inherited(p)
        rows_out.append(res)
    out=pd.DataFrame(rows_out);cad=ROOT/"evidence/STEP_interference.csv"
    if cad.is_file():
        cd=read(cad);out.loc[out.policy==sel,"STEP_all_sampled_min_mm"]=cd[(cd.region=="feet")&(cd.method=="exact_STEP")].gap_or_lower_mm.min()
        out.loc[out.policy==sel,"STEP_max_additional_overlap_mm3"]=cd.added_overlap_mm3.max()
        nominal_cad=ROOT/"evidence/STEP_nominal_minima.csv"
        if nominal_cad.is_file():out.loc[out.policy==sel,"STEP_min_mm"]=read(nominal_cad).STEP_gap_mm.min()
    validated={r["policy"]:r for r in opt["comparison"]}
    out["physical_hardware_status"]="not tested"
    out["STEP_test_scope"]=np.where(out.policy.eq(sel),"3 worst nominal foot poses by mass + 8 characteristic poses including large-pulse failure","no new STEP query for this policy")
    def disposition(label):
        v=validated[label]
        if label==sel:return "pre-holdout selected K210 research controller"
        if label==opt.get("long_quality_comparator"):return "extended gait-quality comparator; retained to show quality and robustness independently"
        if label=="stopFT_500k":return "limited push/stop challenger; pre-holdout adoption gate not passed"
        if label in ("old0","old250","old1m"):return "historical control; fixed command and measured-speed comparator"
        if v["safe"]<v["n"] or v["speed_pass"]<v["speed_n"]:return "some development geometry/survival or target-speed cases not met"
        if v["stop"]<4:return "ordinary stopping regressed in development"
        return "paired comparator; elected policy ranked higher on pre-holdout hierarchy"
    out["decision_basis"]=[disposition(label) for label in out.policy]
    dump(out,"data/final_policy_comparison.csv");dump(out[out.policy.isin(opt["training_replicates"])],"data/training_seed_comparison.csv")
    jf=j[(j.policy==sel)];env=jf.groupby(["load_class","joint"],as_index=False).agg(q_min_deg=("q_min_deg","min"),q_max_deg=("q_max_deg","max"),max_demand_Nm=("full_episode_peak_request_Nm","max"),max_transmitted_Nm=("full_episode_peak_applied_Nm","max"),max_request_rms_Nm=("rms_Nm","max"),max_request_p99_Nm=("p99_Nm","max"),max_transmitted_p99_Nm=("applied_p99_Nm","max"),max_omega_rad_s=("rad_s_max","max"),max_continuous_sat_ms=("full_episode_longest_sat_ms","max"));dump(env,"handoff/Part6_4_Input/Joint_Load_Envelopes.csv")
    rom=env[["load_class","joint","q_min_deg","q_max_deg","max_omega_rad_s"]].copy();m=mj.MjModel.from_xml_path(str(ROOT/"models/K210_rep.xml"))
    for i,k in enumerate(("model_lower_deg","model_upper_deg")):rom[k]=[np.degrees(m.jnt_range[m.joint(s).id,i]) for s in rom.joint]
    dump(rom,"handoff/Part6_4_Input/Joint_ROM_Requirements.csv")
    needed=list(dict.fromkeys(opt["policies"]+[json.loads((ROOT/"configs/screen_choice.json").read_text())["candidate"]]))
    cp=[]
    for p in needed:
        s=path_for(p);target=ROOT/"checkpoints"/s.name
        if s.resolve()!=target.resolve():shutil.copy2(s,target)
        cp.append(dict(policy=p,kind="training_checkpoint",path=target.relative_to(ROOT).as_posix(),sha256=digest(target)))
    act=export_actor(sel);cp.append(dict(policy=sel,kind="deployed_research_actor",path=act.relative_to(ROOT).as_posix(),sha256=digest(act)))
    write(ROOT/"evidence/policy_registry.csv",cp)
    timing=[json.loads(f.read_text()) for f in (TMP/"eval_timing").glob("*.json")]
    if timing:dump(pd.DataFrame(timing).groupby("split",as_index=False).agg(cases=("cases","sum"),evaluation_process_seconds=("wall_s","sum"),batches=("split","size")),"evidence/evaluation_timing.csv")
    def union(intervals):
        if not intervals:return 0.
        ordered=sorted(intervals);left,right=ordered[0];total=0.
        for a,b in ordered[1:]:
            if a>right:total+=right-left;left,right=a,b
            else:right=max(right,b)
        return total+right-left
    eval_intervals=[]
    for pp in sorted((TMP/"eval_timing").glob("*.json")):
        secs=json.loads(pp.read_text())["wall_s"];finish=int(pp.stem)/1.e9
        eval_intervals.append((finish-secs,finish))
    repro=ROOT/"evidence/reproduction_timing.json";duration=json.loads(repro.read_text())["seconds"];finish=repro.stat().st_mtime
    eval_intervals.append((finish-duration,finish));train_intervals=[]
    for run_record in runs:
        prior_s=0.;run=run_record["run"]
        checkpoints=sorted((TMP/"archive").glob(run+"_*.pt"),key=lambda path:int(path.stem.split("_")[-1][:-1]))
        for cp_path in checkpoints:
            cp=torch.load(cp_path,map_location="cpu",weights_only=False);elapsed=float(cp["elapsed_s"]);finish=cp_path.stat().st_mtime
            train_intervals.append((finish-(elapsed-prior_s),finish));prior_s=elapsed
    savejson(ROOT/"evidence/time_accounting.json",dict(training_run_seconds=sum(v["pure_training_s"] for v in runs),training_overlap_adjusted_approx_s=union(train_intervals),evaluation_run_seconds=sum(b-a for a,b in eval_intervals),evaluation_overlap_adjusted_approx_s=union(eval_intervals),basis="Training union approximated from checkpoint write timestamps and actual pure intervals. Evaluation union uses per-batch end timestamp and elapsed time. CAD, rendering and reports excluded."))
    print("nominal",len(nf),"holdout rows",len(hold),"records",len(docs),"13-axis rows",len(j),flush=True)
if __name__=="__main__":main()

