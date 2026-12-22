"""Classify each side from the measured vertical force and keep the signed, simultaneous load vectors."""
from model62 import *
from scipy.ndimage import binary_closing,binary_opening
def events(a):
    # Same 40 ms anti-chatter intent as the legacy gait-quality study.
    a=binary_opening(a,structure=np.ones(20));a=binary_closing(a,structure=np.ones(20))
    d=np.diff(np.r_[False,a,False].astype(int))
    return a,list(zip(np.flatnonzero(d==1),np.flatnonzero(d==-1)))
def abs99(a):return float(np.percentile(abs(a),99))
def main():
    phases=[];landing=[];peak=[];step=[];ground=[];worst=[]
    for path in sorted((OUT/"traces").glob("*.npz")):
        if path.stem.endswith("_ground"):continue
        key=path.stem;result=json.loads((TEMP/"cases"/(key+".json")).read_text());e=result["episode"]
        base=dict(case_id=key,model=e["model"],policy=e["policy"],seed=e["seed"],condition=e["condition"])
        with np.load(path) as z:
            q=np.degrees(z["q"]);dq=z["dq"];raw=z["raw"];ap=z["applied"];F=z["grf_z"];n=len(F);t=np.arange(n)*dt
            bw=e["mass_kg"]*9.81;fb=np.sum(F,axis=1);feet=z["foot"].reshape(n,2,3)
            com=z["com"];rpy=z["rpy"];yaw=rpy[:,2]
            head=z["head_a"];corner=z["corner_z"].reshape(n,2,4);section=z["section"].reshape(n,13,6)
            hip=z["hip_xyz"].reshape(n,2,3)
            target=np.degrees(z["target"]);gapp=z["contact"][:,0]
            for side,s in enumerate("lr"):
                k,r=4+6*side,2+6*side
                on,ev=events(F[:,side]>.05*bw);op,_=events(F[:,1-side]>.05*bw)
                labels=np.full(n,"swing",dtype="U24");labels[~on&~op]="flight"
                for start,end in ev:
                    labels[start:end]="mid_stance"
                    labels[start:min(end,start+30)]="loading_0_60ms"
                    if end-start>30:
                        labels[max(start+30,end-30):end]="push_off"
                        stop=min(end-30,start+70)
                        if stop>start+30:labels[start+30:stop]="early_stance"
                    if start<500:continue
                    sub=slice(start,min(n,start+60));ext=np.minimum(dq[sub,k],0);prev=raw[sub,k]
                    landing.append(dict(**base,side=s,touchdown_s=t[start],stance_s=(end-start)*dt,
                           knee_at_contact_deg=q[start,k],knee_max_120ms_deg=q[sub,k].max(),extension_fastest_120ms_rad_s=-ext.min(),
                           extension_peak_demand_Nm=max(abs(prev[ext<-.1]),default=0),force_peak_BW=F[sub,side].max()/bw,
                           impulse_first60_Ns=F[start:min(n,start+30),side].sum()*dt,hip_z_contact_mm=hip[start,side,2]*1000))
                arm=(com[:,:2]-feet[:,side,:2])
                lat=(-np.sin(yaw)*arm[:,0]+np.cos(yaw)*arm[:,1])*(1 if s=="l" else -1)
                share=F[:,side]/np.maximum(fb,1e-6)
                for ph in ("swing","flight","loading_0_60ms","early_stance","mid_stance","push_off","single_support","double_support","loaded_extension","loaded_flexion"):
                    mask={"single_support":on&~op,"double_support":on&op,"loaded_extension":on&(dq[:,k]<-.25),
                          "loaded_flexion":on&(dq[:,k]>.25)}.get(ph,labels==ph)&(t>=1)
                    if mask.sum()<3:continue
                    a=raw[mask];d=dq[mask]
                    phases.append(dict(**base,side=s,phase=ph,samples=mask.sum(),duration_s=mask.sum()*dt,knee_p99_Nm=abs99(a[:,k]),
                         knee_rms_Nm=np.sqrt(np.mean(a[:,k]**2)),knee_abs_peak_Nm=max(abs(a[:,k])),knee_clip_pct=np.mean(abs(a[:,k]-ap[mask,k])>.0001)*100,
                         knee_q_min_deg=min(q[mask,k]),knee_q_max_deg=max(q[mask,k]),knee_rpm_p99=abs99(d[:,k])*30/np.pi,
                         hip_roll_p99_Nm=abs99(a[:,r]),hip_pitch_p99_Nm=abs99(a[:,r+1]),ankle_pitch_p99_Nm=abs99(a[:,k+1]),ankle_roll_p99_Nm=abs99(a[:,k+2]),
                         support_share_mean=share[mask].mean(),lat_com_from_stance_mm=lat[mask].mean()*1000,tail_clear_mm=corner[mask,side].min(1).max()*1000,
                         pitch_rms_deg=np.sqrt(np.mean(np.degrees(rpy[mask,1])**2)),hip_z_mm=hip[mask,side,2].mean()*1000))
                if n<=500:continue
                for j in (k,r,r+1,k+1,k+2):
                    for sense in ("positive","negative"):
                        i=500+(np.argmax(raw[500:,j]) if sense=="positive" else np.argmin(raw[500:,j]))
                        row=dict(**base,side=s,joint=names[j],peak_sign=sense,time_s=t[i],phase=labels[i],other_contact=bool(op[i]),
                                q_deg=q[i,j],target_deg=target[i,j],rpm=dq[i,j]*30/np.pi,demand_Nm=raw[i,j],applied_Nm=ap[i,j],
                                knee_deg=q[i,k],extension_rad_s=max(0,-dq[i,k]),roll_deg=np.degrees(rpy[i,0]),support_share=share[i],
                                lateral_lever_mm=1000*lat[i],ground_BW=F[i,side]/bw,hip_height_mm=hip[i,side,2]*1000,gap_mm=gapp[i])
                        row.update(zip(("Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm"),section[i,j]))
                        peak.append(row)
                steady=t>=1
                step.append(dict(**base,side=s,knee_min_deg=q[steady,k].min(),knee_max_deg=q[steady,k].max(),over60_pct=100*np.mean(q[steady,k]>60),
                          hyperextension_below0_pct=100*np.mean(q[steady,k]<0),near_straight_below3_pct=100*np.mean(q[steady,k]<3),
                          other_lock_when_loaded_bent_pct=100*np.mean(on[steady]&(q[steady,k]>45)&(q[steady,10-6*side]<3)),
                          sign_corr_roll_lever=np.corrcoef(lat[steady],raw[steady,r])[0,1],
                          abs_corr_roll_load=np.corrcoef(F[steady,side],abs(raw[steady,r]))[0,1],
                          abs_corr_knee_error=np.corrcoef(abs(target[steady,k]-q[steady,k]),abs(raw[steady,k]))[0,1]))
            for j,jn in enumerate(names):
                i=int(np.linalg.norm(section[:,j,:3],axis=1).argmax());worst.append(dict(**base,joint=jn,t_s=t[i],demand_Nm=raw[i,j],applied_Nm=ap[i,j],rpm=dq[i,j]*30/np.pi,
                    **dict(zip(("Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm"),section[i,j]))))
        gp=path.with_name(key+"_ground.npz")
        if gp.exists():
            with np.load(gp) as z:
                w=z["contact_detail"].reshape(-1,2,5);fz=w[:,:,0];valid=(fz>.05*bw)&(t[:,None]>=1)
                tang=w[:,:,3]/np.maximum(fz,1e-7);tot=fz.sum(1);ok=(tot>.1*bw)&(t>=1)
                cop=w[:,:,1:3].sum(1)/np.maximum(tot[:,None],1e-8)
                ground.append(dict(**base,ground_force_abs_error_avg_BW=np.mean(abs(fz-F))/bw,
                    actual_contact_point_slip_p95_mm_s=np.percentile(tang[valid],95)*1000,
                    cop_minus_com_distance_p95_mm=np.percentile(np.linalg.norm(cop[ok]-com[ok,:2],axis=1),95)*1000,
                    fixed_heading_forward_m_s=-(com[-1,1]-com[500,1])/((n-501)*dt),heading_end_deg=np.degrees(yaw[-1]-yaw[500]),
                    lateral_drift_m=com[-1,0]-com[500,0]))
    for filename,rows in (("gait_phase_diagnostics",phases),("landing_and_extension_metrics",landing),("phase_peak_events",peak),("posture_observations",step),
                          ("joint_section_simultaneous",worst),("contact_point_quality",ground)):
        writecsv(OUT/f"data/{filename}.csv",rows)
if __name__=="__main__":main()

