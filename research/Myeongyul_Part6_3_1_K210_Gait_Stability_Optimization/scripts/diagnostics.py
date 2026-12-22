"""Phase-conditioned physical and reward diagnostics, original and candidate on their actual trajectories."""
from collections import defaultdict
from common631 import *
from engine import mj, model, names
from metrics import runs,events,longest
from trace_review import analyze
from focus_env import FocusEnv
def qtile(v,p=95):return np.percentile(v,p) if len(v) else np.nan
def reward_audit():
    from engine import SCALE
    from inspect import getsource
    from sim.walk import rewards
    arr=[];definition=[]
    for label in ("old0","old250","old1m"):
        who=actor(label);env=FocusEnv("R0",label,631151,n=2,threads=2);env.capture_terms=True
        env.target[:]=.2;env.turn[:]=0.;env.push[:]=0.;env.switch[:]=10000;env.phase[:]=[[0,-np.pi],[-np.pi,0]]
        original=SCALE["K210"];cal_path=ROOT/"configs/calibration"/(label+".json")
        matched=read_calibration(cal_path)["mapping"][-1] if cal_path.is_file() else {"old0":.41275,"old250":.40147,"old1m":.422}[label]
        SCALE["K210"]=matched/.2;records=defaultdict(list)
        try:
            for tick in range(460):
                a,_=env.obs();reward,bad,done,_=env.step(who(a))
                for i in range(2):
                    phase=("flight","left","right","double")[env.last_support[i]]
                    for k,v in {**env.last_components,**{"team_raw_"+k:v for k,v in env.last_team_components.items()},"total_clipped":reward}.items():
                        for phase_name in ("episode",phase):
                            records[(phase_name,k)].append(v[i])
                if np.any(bad|done):break
        finally:SCALE["K210"]=original
        for (ph,k),v in records.items():
            arr.append(dict(policy=label,internal_command=matched,phase=ph,term=k,ticks=len(v),mean_per_tick=np.mean(v),sum_over_both_leads=sum(v),min_tick=np.min(v),max_tick=np.max(v)))
    write(ROOT/"data/reward_component_audit.csv",arr)
    import inspect
    for k,v in rewards.ALL_WEIGHTS.items():
        definition.append(dict(term=k,weight=v,step_s=.02,outer_team_weight=.22,definition_source="scripts/team/sim/walk/rewards.py",meaning="weighted raw team term before outer multiplier; tracking_lin_vel removed in R1–R4"))
    write(ROOT/"data/team_reward_weights.csv",definition)
def traces():
    ph=[];hip=[];lands=[];sens=[];qual=[]
    files=sorted((ROOT/"traces").glob("repro*straight*.npz"))+sorted((ROOT/"traces").glob("holdout_instrumented*straight*.npz"))
    plants={}
    for file in files:
        with np.load(file) as z:
            c=json.loads(str(z["info"]));m=plants.setdefault(c["mass"],model(dict(pack="K210",mass=c["mass"])));d=mj.MjData(m)
            label=c.get("policy","old"+str(c.get("step",0)));meta=dict(policy=label,case_id=file.stem)
            q=z["q"];dq=z["dq"];tar=z["target"];raw=z["raw"];ta=z["applied"];f=z["grf"];bw=c["kg"]*9.81;cm=z["com"];vel=np.gradient(cm,.002,axis=0);qpos=z["qpos"];R=z["rot"].reshape(-1,3,3);wr=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
            fp=np.stack([z["l_pos"],z["r_pos"]],1);fv=np.stack([z["l_linvel"],z["r_linvel"]],1)
            n=len(q);time=np.arange(n)*.002;win=time>=3;ct=f>=.05*bw;firm=f>=.2*bw;sat=abs(raw-ta)>1e-5
            if not win.any():
                sens.append(dict(**meta,threshold="steady_window_not_reached",samples=0,duration_s=n*.002))
                qual.append({**analyze(file),"trace":file.stem});continue
            total=np.maximum(.0001,f.sum(1));cop=(f[:,:,None]*fp[:,:,:2]).sum(1)/total[:,None];dist=cm[:,0]-cop[:,0]
            qe=np.rad2deg(tar-q);roll=np.rad2deg(np.arctan2(R[:,2,1],R[:,2,2]));qw,qx,qy,qz=qpos[:,3:7].T;pr=np.rad2deg(np.arcsin(np.clip(2*(qx*qz-qw*qy),-1,1)))
            geo=np.zeros_like(ct);toe=np.zeros_like(f);ids=[m.geom(x+"_sole").id for x in "lr"]
            for i in range(n):
                d.qpos[:]=qpos[i];mj.mj_kinematics(m,d)
                for side,g in enumerate(ids):
                    rot=d.geom_xmat[g].reshape(3,3);zmin=d.geom_xpos[g,2]-np.abs(rot[2]).dot(m.geom_size[g])
                    geo[i,side]=zmin<=.0001;toe[i,side]=np.rad2deg(np.arctan2(rot[0,1],rot[1,1]))
            contact_sets=[("geometric_sole_within_0p1mm",geo),("positive_GRF",f>0)]+[(str(th)+"pct_BW",f>=bw*th/100) for th in (1,2.5,5,10,20)]
            for name,mask in contact_sets:
                mm=mask[win];ds=mm.all(1);aa,bb=runs(ds);ss,ee=runs(mm[:,0]);sf,ef=runs(mm[:,1])
                sens.append(dict(**meta,threshold=name,DS_pct=100*ds.mean(),single_pct=100*(mm.sum(1)==1).mean(),neither_pct=100*(mm.sum(1)==0).mean(),DS_events=len(aa),DS_median_ms=qtile((bb-aa)*2,50),DS_max_ms=longest(ds),chatter_events_lt40ms=np.sum(ee-ss<20)+np.sum(ef-sf<20),left_events_40ms=len(events(mm[:,0])),right_events_40ms=len(events(mm[:,1]))))
            for name,mask in [("all",win),("left_single",win&ct[:,0]&~ct[:,1]),("right_single",win&ct[:,1]&~ct[:,0]),("double",win&ct.all(1)),("flight",win&~ct.any(1))]:
                if not mask.any():continue
                base=dict(**meta,phase=name,samples=int(mask.sum()),share_pct=100*mask.sum()/win.sum())
                ph.append(dict(**base,pelvis_height_mm=1000*qpos[mask,2].mean(),pelvis_roll_rms_deg=np.sqrt(np.mean(pr[mask]**2)),torso_roll_rms_deg=np.sqrt(np.mean(roll[mask]**2)),support_width_mm=1000*np.abs(fp[mask,0,0]-fp[mask,1,0]).mean(),COM_lat_accel_rms_m_s2=np.sqrt(np.mean(np.gradient(vel[:,0],.002)[mask]**2)),COM_support_offset_abs_mm=1000*abs(dist[mask]).mean(),effective_toein_peak_deg=np.max(abs(toe[mask])),slip_P95_mm_s=1000*qtile(z["slip"][mask][firm[mask]])))
                for side,j in enumerate((2,8)):
                    wm=wr[:,j];lev=cm[:,0]-fp[:,side,0];ax=wm[:,9:12];rvec=fp[:,side]-wm[:,6:9];gf=np.zeros_like(rvec);gf[:,2]=f[:,side];grfm=np.sum(np.cross(rvec,gf)*ax,1)
                    for joint in [j,j+1,j+2,j+3,j+4]:
                        hip.append(dict(**base,joint=names[joint],side="LR"[side],angle_mean_deg=np.rad2deg(q[mask,joint].mean()),rate_p95_deg_s=np.rad2deg(qtile(abs(dq[mask,joint]))),target_slew_p95_deg_s=np.rad2deg(qtile(abs(np.gradient(tar[:,joint],.002)[mask]))),tracking_rms_deg=np.sqrt(np.mean(qe[mask,joint]**2)),request_p95_Nm=qtile(abs(raw[mask,joint])),applied_p95_Nm=qtile(abs(ta[mask,joint])),deficit_p95_Nm=qtile(abs(raw[mask,joint]-ta[mask,joint])),sat_pct=100*sat[mask,joint].mean(),braking_sat_pct=100*(sat[:,joint]&(raw[:,joint]*dq[:,joint]<0))[mask].mean(),longest_consecutive_sat_ms=longest(sat[:,joint]&mask),COM_minus_foot_abs_mm=1000*abs(lev[mask]).mean(),quasistatic_mg_abs_arm_Nm=bw*abs(lev[mask]).mean(),vertical_GRF_about_HR_axis_abs_Nm=abs(grfm[mask]).mean(),hip_yaw_abs_deg=np.rad2deg(abs(q[mask,j-1]).mean()),HR_axis_reaction_M_p95_Nm=qtile(abs((wm[:,3:6]*ax).sum(1)[mask]))))
            for side,j in enumerate((4,10)):
                for a,b in events(ct[:,side]):
                    if a<1500:continue
                    sl=slice(a,min(a+15,b));pre=slice(max(0,a-10),a);ds=ct[a:b,1-side];iy=a+int(np.argmax(f[sl,side]));ext=slice(a,min(a+60,b));use=dq[ext,j]<0
                    lands.append(dict(**meta,side="LR"[side],t_s=a*.002,stance_ms=(b-a)*2,pre_20ms_foot_vz_m_s=np.mean(fv[pre,side,2]),pre_COM_vz_m_s=vel[pre,2].mean(),peak30ms_BW=f[iy,side]/bw,time_to_peak_ms=(iy-a)*2,impulse60_Ns=f[a:min(a+30,b),side].sum()*.002,knee_at_touch_deg=np.rad2deg(q[a,j]),knee_flex_30ms_deg=np.rad2deg(q[sl,j].max()-q[a,j]),knee_reextension_speed_deg_s=np.rad2deg(np.maximum(0,-dq[ext,j]).max()),knee_reextension_request_Nm=abs(raw[ext,j][use]).max() if use.any() else np.nan,other_foot_loaded_at_touch=int(ct[a,1-side]),stance_double_ms=ds.sum()*2,ankle_tracking_rms_deg=np.sqrt(np.mean(qe[ext,j+1]**2)),GRF_30ms_slope_BW_s=np.max(np.diff(f[max(0,a-1):min(a+15,b),side]))/(.002*bw)))
            qual.append({**analyze(file),"trace":file.stem})
    for name,arr in [("gait_phase_diagnostics",ph),("hip_roll_load_diagnostics",hip),("landing_load_diagnostics",lands),("contact_threshold_sensitivity",sens),("quality_15a",qual)]:write(ROOT/"data"/(name+".csv"),arr)
if __name__=="__main__":
    import sys
    if "reward" in sys.argv:reward_audit()
    traces()

