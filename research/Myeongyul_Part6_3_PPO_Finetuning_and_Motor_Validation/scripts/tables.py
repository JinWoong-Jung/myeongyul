"""Consolidate complete and failed episodes, matched-speed pairs, training budgets and branches."""
import csv,hashlib,json
from itertools import combinations
from engine import *
from evaluate import CACHE,score,PROTO
from metrics import rms,longest,quant
from model62 import motors,SPEC
import pandas as pd
def save(df,path):df.to_csv(ROOT/path,index=False,encoding="utf-8-sig",float_format="%.10g")
def subrep(x):return x[(x.scene=="straight")&(x.goal==.2)&(x.mass=="rep")&(x.cond=="nominal")]
def build():
    records=[json.loads(x.read_text()) for x in sorted(CACHE.glob("*.json"))];episodes=[];joints=[];loads=[];power=[]
    for doc in records:
        r=doc["episode"];episodes.append(r);k=r["case_id"]
        for dst,key in [(joints,"joints"),(loads,"loads"),(power,"power")]:
            dst.extend(dict(case_id=k,**v) for v in doc[key])
    e=pd.DataFrame(episodes);j=pd.DataFrame(joints);w=pd.DataFrame(loads);power=pd.DataFrame(power)
    save(e,"data/episodes.csv");save(j,"data/joint_loads.csv");save(w,"handoff/simultaneous_joint_loadcases.csv");save(power,"data/branch_and_bus_estimates.csv")
    val=e[e.split=="validation"];rows=[]
    for (pack,step),g in val.groupby(["pack","step"]):
        s=g[(g.goal==.2)&(g.scene=="straight")];cost=pd.read_csv(ROOT/"training_logs"/f"{pack}_C.csv");t=cost[cost.transitions==step]
        q=score(g.to_dict("records"));rows.append(dict(pack=pack,step=step,cases=len(g),survived=g.complete.sum(),survival_pct=g.complete.mean()*100,
            falls=len(g)-g.complete.sum(),geometry_alerts=-q[1],target_020_pass=q[2],target_020_attempts=len(s),speed020_mean_survivors=s[s.complete==1].speed_m_s.mean(),
            speed020_min_survivors=s[s.complete==1].speed_m_s.min(),speed020_max_survivors=s[s.complete==1].speed_m_s.max(),max_abs_heading_deg=s.last_heading_deg.abs().max(),
            stand_completions=g[g.scene=="stand"].complete.sum(),stop_verified=q[3],speed_MAE_completed=-q[4],worstjoint_sat_mean_pct=-q[5],mean_roll_rms_deg=g.roll_rms_deg.mean(),mean_pitch_rms_deg=g.pitch_rms_deg.mean(),
            mean_ds_pct=s[s.complete==1].both_support_pct.mean(),mean_impact30P95_BW=s[s.complete==1].impact_30ms_p95_BW.mean(),min_gap_mm=g.min_foot_gap_mm.min(),
            peak_foot_contact_N=g.max_foot_contact_N.max(),last_update_reward=float(t.reward.iloc[0]) if len(t) else np.nan,elapsed_s=float(t.elapsed_s.iloc[0]) if len(t) else 0))
    save(pd.DataFrame(rows),"Checkpoint_Evaluation.csv");save(val,"data/checkpoint_trials.csv");save(j[j.case_id.isin(val.case_id)],"data/checkpoint_joint_loads.csv")
    srows=[];trainrows=[];costs=pd.read_csv(P62/"data/package_cost_and_mass.csv").set_index("pack")
    pair=[];conditions=[]
    for pack in SCALE:
        sel=json.loads((ROOT/"configs"/f"selection_{pack}.json").read_text())
        for method,budget in (("C",1000000),("B",25000)):
            lg=pd.read_csv(ROOT/"training_logs"/f"{pack}_{method}.csv");last=lg.iloc[-1]
            trainrows.append(dict(pack=pack,method=method,seed=SEED,common_checkpoint="checkpoints/COMMON_0000000.pt",sha256=hashlib.file_digest(ORIGINAL.open("rb"),"sha256").hexdigest(),
              target_transitions=budget,actual_transitions=int(last.transitions),updates=int(last.updates),vector_envs=100,unroll=25,steps_per_env=budget//100,physics_ticks=10*int(last.transitions),
              elapsed_s=last.elapsed_s,throughput=last.transitions/last.elapsed_s,final_checkpoint=policy_path(pack,budget,method).relative_to(ROOT).as_posix(),checkpoint_selection=sel["selected"] if method=="C" else 25000))
        v=e[(e.pack==pack)&(e.split=="final")];n=subrep(v);z=n[n.complete==1];rob=v[v.scene=="straight"]
        norm=v[v.cond=="nominal"];mass20=norm[(norm.goal==.2)&(norm.scene=="straight")]
        low=norm[(norm.goal>0)&(norm.goal<.2)&(norm.scene=="straight")]
        low_pass=(low.complete.eq(1)&((low.speed_m_s/low.goal-1).abs()<=.10)).sum()
        zz=power[power.case_id.isin(n.case_id)&(power.scenario=="high_est")&power.branch.isin(["L","R"])]
        cost=costs.loc[pack];vv=v[(v.scene=="small")&(v.mass=="rep")];bb=v[(v.scene=="large")&(v.mass=="rep")];st=norm[norm.scene=="stop"];tt=norm[norm.scene.isin(["turn_left","turn_right"])]
        # Yaw target is +/-0.32 rad/s; check sign and attained 20 s average 50..150% of request after ramp.
        turnrate=np.radians(tt.last_heading_deg)/tt.duration_s*tt.scene.map({"turn_left":1,"turn_right":-1})
        d=dict(pack=pack,selected=sel["selected"],best_trained=sel["best_trained"],nominal_rep_attempts=len(n),rep_survived=int(n.complete.sum()),rep020_pass=int(n.achieve_020.sum()),
               rep_speed_min=z.speed_m_s.min(),rep_speed_max=z.speed_m_s.max(),rep_speed_avg=z.speed_m_s.mean(),nominal_range_pass=int(mass20.achieve_020.sum()),nominal_range_attempts=len(mass20),
               low_pass=int(low_pass),low_attempts=len(low),stand_complete=int(norm[norm.scene=="stand"].complete.sum()),stand_total=len(norm[norm.scene=="stand"]),
               stop_ok=int(st.stop_success.sum()),stop_total=len(st),turn_response=int(((tt.complete==1)&turnrate.between(.16,.48)).sum()),turn_total=len(tt),
               small_recovery=int(vv.small_recovered.sum()),small_total=len(vv),large_stop=int(bb.stop_success.sum()),large_total=len(bb),
               ds_pct=z.both_support_pct.mean(),flight_pct=z.flight_any_pct.mean(),phase_deg=z.phase_deg.mean(),p95_impact_BW=z.impact_30ms_p95_BW.mean(),lift_mm=z.foot_lift_mm.mean(),
               knee_sat_pct=z.knee_sat_pct.mean(),hiproll_sat_pct=z.hip_roll_sat_pct.mean(),ankle_pitch_sat_pct=z.ankle_pitch_sat_pct.mean(),hippitch_sat_pct=z.hip_pitch_sat_pct.mean(),
               extension_p95_Nm=z.reextension_torque_p95_Nm.mean(),extension_deg_s=z.reextension_p95_deg_s.mean(),max_leg_supply_A=zz.peak_A.max(),
               high_loss_max_over2p5_ms=zz.longest_above_ms.max(),mass_kg=n.kg.mean(),lower13_KRW=cost.lower_13_motor_KRW,two_lower13_KRW=2*cost.lower_13_motor_KRW,
               one_build_low_KRW=cost.one_new_low_KRW,one_build_high_KRW=cost.one_new_high_KRW,two_build_low_KRW=cost.two_new_low_KRW,two_build_high_KRW=cost.two_new_high_KRW,
               full_final_survived=int(v.complete.sum()),full_final_total=len(v))
        srows.append(d)
        for keys,g in v.groupby(["scene","mass","cond","goal"]):
            survivors=g[g.complete==1];conditions.append(dict(pack=pack,scene=keys[0],mass=keys[1],condition=keys[2],target_m_s=keys[3],trials=len(g),survived=int(g.complete.sum()),
                all_trials_020_pass=int(g.achieve_020.sum()),stop_success=int(g.stop_success.sum()),small_recovery=int(g.small_recovered.sum()),mean_speed_survivors=survivors.speed_m_s.mean(),
                p10_speed_survivors=survivors.speed_m_s.quantile(.10),min_survival_s=g.duration_s.min(),any_peak_foot_force_N=g.max_foot_contact_N.max(),mean_heading_survivors_deg=survivors.last_heading_deg.mean()))
    save(pd.DataFrame(trainrows),"Training_Run_Manifest.csv");save(pd.DataFrame(srows),"Candidate_Comparison.csv");save(pd.DataFrame(conditions),"data/final_condition_summary.csv")
    keys=["scene","seed","lead","cond","mass","goal"]
    def compare(a,b,label):
        both=a.merge(b,on=keys,suffixes=("_a","_b"))
        for _,r in both.iterrows():
            dif=abs(r.speed_m_s_a-r.speed_m_s_b);eligible=bool((r.complete_a==1) and (r.complete_b==1) and dif<=.005)
            pair.append(dict(comparison=label,case_a=r.case_id_a,case_b=r.case_id_b,velocity_a=r.speed_m_s_a,velocity_b=r.speed_m_s_b,matched=int(eligible),tolerance_m_s=.005,
                             **{s+"_delta_B_minus_A":r[s+"_b"]-r[s+"_a"] if eligible else np.nan for s in ("knee_sat_pct","hip_roll_sat_pct","hip_pitch_sat_pct","ankle_pitch_sat_pct","reextension_torque_p95_Nm","reextension_p95_deg_s","impact_30ms_p95_BW","both_support_pct")}))
    n=subrep(e[e.split=="final"])
    for a,b in combinations(SCALE,2):compare(n[n.pack==a],n[n.pack==b],a+" to "+b)
    for pack in SCALE:
        sels=json.loads((ROOT/"configs"/f"selection_{pack}.json").read_text());base=subrep(e[(e.pack==pack)&(e.split=="before")&(e.step==0)])
        after=n[n.pack==pack] if sels["selected"]==sels["best_trained"] else subrep(e[(e.pack==pack)&(e.split=="before")&(e.step==sels["best_trained"])])
        compare(base,after,pack+" frozen to best trained")
    save(pd.DataFrame(pair),"data/matched_speed_comparison.csv")
    abl=e[e.split=="ablation"];save(abl,"data/ablation_trials.csv")
    save(abl.groupby(["pack","method","step","scene"],as_index=False).agg(trials=("case_id","count"),survival_rate=("complete","mean"),speed_m_s=("speed_m_s","mean"),target_passes=("achieve_020","sum"),stops=("stop_success","sum"),sat_pct=("worst_sat_pct","mean")),"data/reward_ablation.csv")
    return e,j
if __name__=="__main__":build()

