"""Tabulate the independent calibrated transfer without changing the primary checkpoint selection."""
from tables import *
from trace_review import analyze
from metrics import runs
def main():
    docs=[json.loads(f.read_text()) for f in sorted((TMP/"calibrated").glob("*.json"))]
    e=pd.DataFrame([d["episode"] for d in docs]);save(e,"data/calibrated_trials.csv")
    j=pd.DataFrame([dict(case_id=d["episode"]["case_id"],**v) for d in docs for v in d["joints"]]);save(j,"data/calibrated_joint_loads.csv")
    pwr=pd.DataFrame([dict(case_id=d["episode"]["case_id"],**v) for d in docs for v in d["power"]]);save(pwr,"data/calibrated_power.csv")
    s=pd.read_csv(ROOT/"Candidate_Comparison.csv")
    selected=e.merge(s[["pack","selected"]],on="pack").query("step==selected").copy()
    reps=subrep(selected);ref=subrep(e);extra=[];pairs=[]
    for p in SCALE:
        r=reps[reps.pack==p];a=selected[selected.pack==p];all20=a[(a.scene=="straight")&(a.goal==.2)];low=a[(a.scene=="straight")&(a.goal<.2)]
        safe=lambda x:(x.complete.eq(1)&x.safe_geometry.eq(1)&((x.speed_m_s/x.goal-1).abs()<=.10))
        leg=pwr[pwr.case_id.isin(r.case_id)&pwr.branch.isin(["L","R"])&(pwr.scenario=="high_est")]
        one=dict(pack=p,cal_command=r.internal_override.iloc[0],cal_rep_min=r.speed_m_s.min(),cal_rep_max=r.speed_m_s.max(),cal_rep020=int(r.achieve_020.sum()),cal_rep_geom_safe=int(r.safe_geometry.sum()),
                 cal_range_target=int(all20.achieve_020.sum()),cal_range_safe_target=int(safe(all20).sum()),cal_low_safe_target=int(safe(low).sum()),
                 cal_peak_foot_N=r.max_foot_contact_N.max(),cal_min_gap_mm=r.min_foot_gap_mm.min(),cal_max_impact_BW=r.impact_30ms_p95_BW.max(),cal_ds_pct=r.both_support_pct.mean(),
                 cal_knee_sat_pct=r.knee_sat_pct.mean(),cal_hiproll_sat_pct=r.hip_roll_sat_pct.mean(),cal_ankle_pitch_sat_pct=r.ankle_pitch_sat_pct.mean(),
                 cal_hippitch_sat_pct=r.hip_pitch_sat_pct.mean(),cal_brake_knee_p95_Nm=r.reextension_torque_p95_Nm.mean(),cal_leg_supply_peak_A=leg.peak_A.max(),
                 cal_small_ok=int(a[a.scene=="small"].small_recovered.sum()),cal_big_ok=int(a[a.scene=="large"].stop_success.sum()),cal_planned_stop=int(a[a.scene=="stop"].stop_success.sum()))
        extra.append(one)
    for a,b in combinations(SCALE,2):
        aa=reps[reps.pack==a];bb=reps[reps.pack==b];g=aa.merge(bb,on=["lead","seed","goal","mass","scene","cond"],suffixes=("_a","_b"))
        for _,r in g.iterrows():
            match=bool(r.complete_a and r.complete_b and abs(r.speed_m_s_a-r.speed_m_s_b)<=.005)
            pairs.append(dict(A=a,B=b,seed=r.seed,lead=r.lead,v_A=r.speed_m_s_a,v_B=r.speed_m_s_b,matched=match,geometry_ok_A=r.safe_geometry_a,geometry_ok_B=r.safe_geometry_b,
                          **{k+"_delta_B_minus_A":r[k+"_b"]-r[k+"_a"] if match else np.nan for k in ("knee_sat_pct","hip_roll_sat_pct","ankle_pitch_sat_pct","hip_pitch_sat_pct","reextension_p95_deg_s","reextension_torque_p95_Nm","impact_30ms_p95_BW","both_support_pct")}))
    save(pd.DataFrame(pairs),"data/calibrated_same_speed_pairs.csv");extra=pd.DataFrame(extra)
    save(s.drop(columns=[k for k in extra if k!="pack" and k in s]).merge(extra,on="pack"),"Candidate_Comparison.csv")
    rows=[];qrows=[];details=[]
    m=model(dict(pack="S0"));aj=[m.jnt_qposadr[m.joint("gesture_"+i).id] for i in "LR"]
    for folder in (ROOT/"handoff/matched_speed_500Hz",ROOT/"handoff/wrench_500Hz"):
        for file in folder.glob("*.npz"):
            with np.load(file) as z:
                c=json.loads(str(z["info"]));tau=z["applied"];w=z["dq"];qpos=z["qpos"];h=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
                codes=motors(c["pack"]);imax=np.array([SPEC[s][2] for s in codes]);stall=np.array([SPEC[s][1] for s in codes])
                I=abs(tau)*imax/stall;power=tau*w;v=c["voltage"];idle=np.array([{"XL":.15,"XC":.06,"M210":.08}[s] for s in codes])
                raw=z["raw"];aq=qpos[:,aj].astype(float)
                av=np.vstack((np.zeros(2),np.diff(aq,axis=0)/.002));arm=np.clip(-.15*aq-.022*av,-.025,.025)
                armW=(np.maximum(arm*av,0)+(abs(arm)*.8/.92)**2*11.1/.8).sum(1)
                for mode,eff,gross in [("lower",1.,0.),("higher",.65,1.)]:
                    amp=(np.maximum(power,0)/eff+I**2*11.1/imax+v*gross*idle)/v
                    for branch,wave in (("left6",amp[:,1:7].sum(1)),("right6",amp[:,7:].sum(1)),("whole15",amp.sum(1)+armW/v+gross*.1)):
                        rows.append(dict(case_id=c["case_id"],loss=mode,branch=branch,rail_V=v,mean_A=wave.mean(),rms_A=rms(wave),peak_A=wave.max(),p99_A=quant(wave,99),
                            above_2p5_ms=longest(wave>2.5),mean_W=wave.mean()*v,battery_motor_mean_A_14p8V_90pct=wave.mean()*v/(.9*14.8),shoulder_power_peak_W=armW.max()))
                if c["split"]=="calibrated":qrows.append(analyze(file))
                for k,name in enumerate(names):
                    wr=h[:,k];force=wr[:,:3];moment=wr[:,3:6];axis=wr[:,9:12];ax=np.sum(force*axis,axis=1)
                    rad=np.sqrt(np.maximum(0,np.sum(force*force,axis=1)-ax*ax));mt=np.sum(moment*axis,axis=1);bend=np.sqrt(np.maximum(0,np.sum(moment*moment,axis=1)-mt*mt))
                    for what,g in (("radial",rad),("axial",abs(ax)),("bending",bend)):
                        ix=g.argmax();details.append(dict(case_id=c["case_id"],joint=name,criterion=what,t_s=ix*.002,F_axial_N=ax[ix],F_radial_N=rad[ix],M_bending_Nm=bend[ix],M_hinge_Nm=mt[ix],transmitted_Nm=tau[ix,k],required_Nm=raw[ix,k],radial_rms_N=rms(rad),axial_rms_N=rms(ax),bend_rms_Nm=rms(bend),reference_file=folder.name+"/"+file.name))
    save(pd.DataFrame(rows),"data/full15_rail_scenarios.csv");save(pd.DataFrame(qrows),"data/calibrated_quality_15a.csv");save(pd.DataFrame(details),"handoff/hinge_frame_loads.csv")
if __name__=="__main__":main()

