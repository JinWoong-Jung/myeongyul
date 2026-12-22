"""Timing of physical response, implementable detection and commanded braking; preserve failures."""
from tabulate631 import *
from metrics import events
def main():
    registry=read(ROOT/"data/disturbance_test_registry.csv");out=[]
    for r in registry.to_dict("records"):
        path=ROOT/"traces/events"/(r["case_id"]+".npz")
        with np.load(path) as z:
            gr=z["grf"];gyro=np.linalg.norm(z["gyro_xy"],axis=1);cm=z["com"];v=np.gradient(cm,.02,axis=0);sat=z["sat_fraction"];mode=z["mode"];tilt=z["tilt"];n=len(cm)
        t=np.arange(n)*.02;ton=r.get("onset_s",4.);ton=ton if np.isfinite(ton) else 4.;s=min(n-1,int(round(ton/.02)));md=slice(s,min(n,s+20));gr0=min(len(gr)-1,s*10)
        bw=r["kg"]*9.81;sup=gr[gr0]>=.05*bw;stance=int(np.argmax(gr[gr0]));op=1-stance
        opp=[a*.002 for a,b in events(gr[:,op]>=.05*bw) if a*.002>=ton]
        start=np.flatnonzero((mode==1)|(mode==2));stand=np.flatnonzero(mode==2)
        pre=slice(max(0,s-25),s or 1);base=max(1.,np.percentile(gyro[pre],95));idx=np.flatnonzero((t>=ton)&(gyro>=base+.6))
        def valat(k):return t[k[0]] if len(k) else np.nan
        reached=s>=n-1 and t[-1]<ton-.021
        out.append(dict(case_id=r["case_id"],scene=r["scene"],mass=r["mass"],variant=r.get("variant"),push_N=r["strength_N"],push_onset_s=ton,reached_onset=int(not reached),left_force_at_onset_N=gr[gr0,0],right_force_at_onset_N=gr[gr0,1],support_at_onset="both" if sup.all() else "flight" if not sup.any() else "LR"[stance],opposite_foot_next_loaded_s=opp[0] if opp else np.nan,pre_gyro_p95_rad_s=base,first_gyro_change_s=valat(idx),detected_s=r["detect_s"],delay_s=r["reaction_delay_s"],deceleration_start_s=valat(start),stand_cmd_start_s=valat(stand),
                    initial_momentum_x_kg_m_s=r["kg"]*v[s,0],initial_momentum_y_kg_m_s=r["kg"]*v[s,1],lateral_momentum_change_400ms_kg_m_s=r["kg"]*(v[min(n-1,s+20),0]-v[s,0]),gyro_peak_first400_rad_s=gyro[md].max(),tilt_peak_after_deg=tilt[s:].max(),hiproll_sat_first400_pct=100*sat[md][:,[2,8]].mean(0).max(),knee_sat_first400_pct=100*sat[md][:,[4,10]].mean(0).max(),last_time_s=r["duration_s"],fall=int(not r["complete"]),complete=int(r["complete"]),safe_stop=r["stop_success"],recovered=r["small_recovered"],recovery_steps=r["recovery_steps"],distance_after_detect_m=r["stop_distance_m"],source=path.relative_to(ROOT).as_posix()))
        if reached:
            for fld in ("initial_momentum_x_kg_m_s","initial_momentum_y_kg_m_s","lateral_momentum_change_400ms_kg_m_s","gyro_peak_first400_rad_s","tilt_peak_after_deg","hiproll_sat_first400_pct","knee_sat_first400_pct"):out[-1][fld]=np.nan
    write(ROOT/"data/disturbance_response_timeline.csv",out)
    windows=[];trials=read(ROOT/"data/long_duration_evaluation.csv")
    for r in trials.itertuples():
        path=ROOT/"data/long_windows"/(r.case_id+".csv")
        if not path.exists():continue
        a=read(path)
        for i,x in a.iterrows():
            t=x.t_start_s
            if r.scene=="repeat_stop":target=0. if t%12>=8 else .20 if 1<=t%12<6 else np.nan
            elif r.scene=="speeds":target=[.05,.1,.2,.15][int(t/5)%4] if t%5>=1 else np.nan
            elif r.scene=="straight":target=.20 if t>=3 else np.nan
            else:target=np.nan
            windows.append(dict(case_id=r.case_id,scene=r.scene,lead=r.lead,window_start_s=t,physical_target_m_s=target,world_forward_m_s=x.forward_m_s,window_in_band=int(abs(x.forward_m_s-target)<=.1*target) if target>0 else np.nan,stand_window_low_speed=int(abs(x.forward_m_s)<.025) if target==0 else np.nan,commanded_yaw=x.command_yaw,actual_heading_delta_deg=x.heading_change_deg,total_heading_deg=x.pelvis_heading_deg))
    write(ROOT/"data/endurance_segment_results.csv",windows)
if __name__=="__main__":main()

