"""Tabulate matched policies and assemble same-instant landing loads for the Part 6.4 engineer."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from metrics import events
from engine import ROOT,names,SCALE
from tables import save,subrep

def main():
    primary=pd.read_csv(ROOT/"data/episodes.csv")
    tests=pd.read_csv(ROOT/"data/calibrated_trials.csv")
    joints=pd.read_csv(ROOT/"data/calibrated_joint_loads.csv")
    candidate=pd.read_csv(ROOT/"Candidate_Comparison.csv").set_index("pack")
    chosen=tests[tests.apply(lambda r:r.step==candidate.at[r.pack,"selected"],axis=1)].copy()
    nominal=subrep(chosen)
    fields=["speed_m_s","phase_deg","flight_any_pct","both_support_pct","impact_30ms_p95_BW","impact_30ms_peak_BW",
            "foot_lift_mm","step_length_mm","stride_mm","step_hz","landing_knee_deg","stance_knee_max_deg",
            "reextension_p95_deg_s","reextension_torque_p95_Nm","force_weighted_slip_p95_mm_s","roll_rms_deg","pitch_rms_deg","last_heading_deg"]
    out=nominal.groupby("pack")[fields].mean().reindex(SCALE)
    out["trials"]=nominal.groupby("pack").size();save(out.reset_index(),"data/matched_gait_quality.csv")
    pairs=[]
    for p in SCALE:
        old=subrep(tests[(tests.pack==p)&(tests.step==0)])
        new=subrep(tests[(tests.pack==p)&(tests.step==candidate.at[p,"best_trained"])])
        if p=="S0":
            for r in new.itertuples():pairs.append(dict(pack=p,seed=r.seed,lead=r.lead,old_step=0,new_step=r.step,comparable=0,new_speed=r.speed_m_s,reason="Original NT policy fell before steady gait; no matched load comparison."))
            continue
        for a in old.itertuples():
            b=new[(new.seed==a.seed)&(new.lead==a.lead)].iloc[0]
            ok=int(bool(a.complete and b.complete and abs(a.speed_m_s-b.speed_m_s)<=.005))
            rec=dict(pack=p,seed=a.seed,lead=a.lead,old_step=0,new_step=int(b.step),comparable=ok,old_speed=a.speed_m_s,new_speed=b.speed_m_s,
                     old_geometry_ok=a.safe_geometry,new_geometry_ok=b.safe_geometry,reason="same seed/lead; independent command calibration")
            for key in ["knee_sat_pct","hip_roll_sat_pct","ankle_pitch_sat_pct","reextension_p95_deg_s","reextension_torque_p95_Nm","impact_30ms_p95_BW","both_support_pct"]:
                rec["old_"+key]=getattr(a,key);rec["new_"+key]=b[key];rec["delta_"+key]=b[key]-getattr(a,key) if ok else np.nan
            pairs.append(rec)
    save(pd.DataFrame(pairs),"data/same_speed_policy_effects.csv")
    ids=chosen[(chosen.cond=="nominal")&(chosen.scene=="straight")&(chosen.goal==.2)][["case_id","pack"]]
    data=joints.merge(ids,on="case_id",validate="many_to_one")
    env=data.groupby(["pack","joint"],as_index=False).agg(lo_deg=("q_min_deg","min"),hi_deg=("q_max_deg","max"),max_rms_req_Nm=("rms_Nm","max"),
        max_p99_req_Nm=("p99_Nm","max"),peak_req_Nm=("peak_Nm","max"),peak_transmitted_Nm=("applied_peak_Nm","max"),max_rad_s=("rad_s_max","max"),
        max_continuous_sat_ms=("longest_sat_ms","max"),max_sat_pct=("sat_pct","max"),max_equivalent_rms_A=("equivalent_rms_A","max"),min_dynamic_margin_p05_Nm=("dynamic_margin_p05_Nm","min"))
    save(env,"handoff/operating_envelope.csv")
    result=[]
    for p in SCALE:
        idx=candidate.at[p,"selected"]
        pattern=f"calibrated_{p}_C_{idx}_straight_20_rep_nominal_81031_0_cmd*.npz"
        src=next((ROOT/"handoff/matched_speed_500Hz").glob(pattern))
        with np.load(src) as z:
            c=json.loads(str(z["info"]));weight=c["kg"]*9.81;grf=z["grf"];wrench=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
            q=z["q"];vel=z["dq"];req=z["raw"];trans=z["applied"]
            for side in range(2):
                ts=events(grf[:,side]>=weight*.05)
                valid=[(s,s+int(np.argmax(grf[s:min(e,s+15),side]))) for s,e in ts if s>=1500 and s>=20 and np.all(grf[s-20:s,side]<.05*weight)]
                if not valid:continue
                peaks=[grf[t,side] for _,t in valid];rank=np.argsort(peaks)
                for kind,n in [("median",rank[len(rank)//2]),("largest",rank[-1])]:
                    td,t=valid[n]
                    for j,name in enumerate(names):
                        f=wrench[t,j]
                        result.append(dict(pack=p,foot="LR"[side],landing=kind,case_id=c["case_id"],trace="matched_speed_500Hz/"+src.name,touchdown_s=td*.002,t_s=t*.002,
                             sole_vertical_N=grf[t,side],sole_force_BW=grf[t,side]/weight,joint=name,q_deg=np.degrees(q[t,j]),dq_rad_s=vel[t,j],request_Nm=req[t,j],applied_Nm=trans[t,j],
                             **dict(zip(("Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm","anchor_x_m","anchor_y_m","anchor_z_m","axis_x","axis_y","axis_z"),f))))
    save(pd.DataFrame(result),"handoff/landing_vectors.csv")
    rows=[]
    for family,frame in [("fixed command",primary[primary.split=="final"]),("calibrated",chosen)]:
        for (p,scene),g in frame[(frame.mass=="rep")&(frame.cond=="nominal")&frame.scene.isin(["large","small","stop","watch"])].groupby(["pack","scene"]):
            rows.append(dict(test=family,pack=p,scene=scene,n=len(g),survived=int(g.complete.sum()),early_triggers=int(((g.detect_s>=0)&(g.detect_s<4)).sum()),
                    detected_after_onset=int((g.detect_s>=4).sum()),median_detect_s=g.detect_s.median(),min_end_s=g.duration_s.min(),max_end_s=g.duration_s.max(),
                    stop_success=int(g.stop_success.sum()),small_recovered=int(g.small_recovered.sum()),median_stand_time_s=g[g.stop_success==1].stop_s.median(),
                    max_stop_request_Nm=g.stop_load_peak_Nm.max(),max_last_double_support_fraction=g.stop_both_fraction.max()))
    save(pd.DataFrame(rows),"data/response_by_condition.csv")
if __name__=="__main__":main()

