"""Run independent matched cases and commit per-case metrics after a completed simulation."""
from replay62 import run
from model62 import *
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import re
BASECASE=dict(pack="S0",pose="stock",motor="NT",cmd=.45,hz=1.5,lead=0,seed=11,condition="nominal",
              mass="rep",seconds=8,arms="neutral",factor="both",response="continue")
def config(**kw):return {**BASECASE,**kw}
def cid(c):
    return "_".join(str(c[k]) for k in ("motor","pack","pose","hz","cmd","seconds","lead","mass","condition","seed","factor","arms","response"))+("_"+str(c["direction"]) if "direction" in c else "")
def longest(a):
    ix=np.diff(np.r_[False,a,False].astype(int))
    return float(max(np.flatnonzero(ix==-1)-np.flatnonzero(ix==1),default=0)*dt)
def p(a,q):return float(np.percentile(a,q))
def rms(a):return float(np.sqrt(np.mean(np.square(a))))
def metrics(R,st,err,m,c):
    n=len(R["q"]);beg=500 if n>1000 else 0;sel=slice(beg,None); dur=n*dt
    yaw=R["rpy"][:-1,2]; dp=np.diff(R["com"][:,:2],axis=0)
    fwd=(dp[:,0]*np.cos(yaw)+dp[:,1]*np.sin(yaw))/dt
    side=(-dp[:,0]*np.sin(yaw)+dp[:,1]*np.cos(yaw))/dt
    v=float(fwd[beg:].mean());force=R["grf_z"];bw=m.body_mass.sum()*9.81
    on=force>bw*.05;both=on.all(axis=1)
    feet=R["foot"].reshape(n,2,3);vel=np.linalg.norm(np.diff(feet[:,:,:2],axis=0),axis=2)/dt
    events=np.diff(on.astype(int),axis=0)>0
    # Timestamp each onset only after >= 60 ms off-ground (contact chatter excluded).
    strikes=[np.array([i+1 for i in np.flatnonzero(events[:,s]) if i>=30 and not on[i-29:i+1,s].any()],int) for s in (0,1)]
    strides=[np.diff(R["com"][ix,0:2],axis=0) for ix in strikes if len(ix)>1]
    steady_ix=[ix[ix>=beg] for ix in strikes]
    steps=sum(len(ix) for ix in steady_ix)
    raw=R["raw"];ap=R["applied"];dq=R["dq"]
    clip=abs(raw-ap)>.0001
    direct=raw*dq>=0
    qv=R["rpy"][sel]
    episode=dict(**c,case_id=cid(c),policy="pi5_xc430",model="V1_policy_aligned",outcome=st,duration_s=dur,
        window_start_s=beg*dt,mass_kg=float(m.body_mass.sum()),vx_m_s=v,side_m_s=float(side[beg:].mean()),
        distance_world_m=float(np.linalg.norm(R["com"][-1,:2]-R["com"][0,:2])),
        world_dx_m=float(dp[:,0].sum()),world_dy_m=float(dp[:,1].sum()),
        strict_target=bool(st=="complete" and v>=.20 and c["seconds"]>=20),
        target_band=bool(st=="complete" and abs(v-.2)<=.02 and c["seconds"]>=20),
        contact_ms=float((R["contact"][:,2]>1e-5).sum()*2),min_gap_mm=float(R["contact"][:,0].min()),
        peak_contact_N=float(R["contact"][:,2].max()),guard_pct=float(100*np.mean(R["guard"]>0)),
        peak_roll_deg=float(np.max(abs(np.degrees(qv[:,0])))),peak_pitch_deg=float(np.max(abs(np.degrees(qv[:,1])))),
        pelvis_height_mm=float((R["hip_xyz"][sel,2].mean())*1000),pelvis_excursion_mm=float(1000*np.ptp(R["hip_xyz"][sel,2])),
        torso_roll_rms_deg=rms(np.degrees(qv[:,0])),head_accel_p99_m_s2=p(np.linalg.norm(R["head_a"][sel],axis=1),99),
        grf_peak_bw=float(force[sel].sum(1).max()/bw),double_support_pct=float(both[sel].mean()*100),
        contact_L_pct=float(on[sel,0].mean()*100),contact_R_pct=float(on[sel,1].mean()*100),
        cadence_steps_s=steps/((n-beg)*dt),step_length_m=v/((steps or 1)/((n-beg)*dt)) if steps else None,
        slip_speed_p95_m_s=p(vel[beg:][on[beg:-1]&on[beg+1:]],95) if np.any(on[beg:-1]&on[beg+1:]) else None,
        foot_clearance_mm=float(np.max(np.min(R["corner_z"].reshape(n,2,4),axis=2))*1000),
        peak_demand_Nm=float(abs(raw[sel]).max()),torque_check_Nm=err)
    joints=[]; react=[]; currents=[]
    prod=motors(c["pack"] if c["factor"]!="mass" else "S0")
    for j,(name,sku) in enumerate(zip(names,prod)):
        t=raw[sel,j];a=ap[sel,j];w=dq[sel,j]
        lim=np.maximum(1e-6,np.where(t>=0,R["upper"][sel,j],-R["lower"][sel,j]))
        ratio=abs(t)/lim; positive=direct[sel,j]; peak_i=int(abs(t).argmax()); hi=int(t.argmax());lo=int(t.argmin())
        rows=dict(joint=name,sku=sku,rms_Nm=rms(t),p95_Nm=p(abs(t),95),p99_Nm=p(abs(t),99),peak_Nm=float(abs(t[peak_i])),
            peak_time_s=float((peak_i+beg)*dt),peak_q_deg=float(np.degrees(R["q"][beg+peak_i,j])),
            rpm_at_peak=float(w[peak_i]*30/np.pi),positive_peak_Nm=float(t[hi]),rpm_at_pos_peak=float(w[hi]*30/np.pi),
            negative_peak_Nm=float(t[lo]),rpm_at_neg_peak=float(w[lo]*30/np.pi),
            applied_rms_Nm=rms(a),applied_peak_Nm=float(abs(a).max()),rpm_p99=p(abs(w)*30/np.pi,99),
            tracking_rms_deg=rms(np.degrees(R["target"][sel,j]-R["q"][sel,j])),
            clip_pct=float(100*clip[sel,j].mean()),longest_clip_ms=1000*longest(clip[sel,j]),
            drive_over_pct=float((clip[sel,j]&positive).mean()*100),brake_over_pct=float((clip[sel,j]&~positive).mean()*100),
            deficit_p99_Nm=p(abs(t-a),99),available_over_demand_p05=p(lim/np.maximum(abs(t),.001),5),
            mech_positive_W=float(np.maximum(a*w,0).mean()),mech_negative_W=float(np.minimum(a*w,0).mean()))
        joints.append(rows)
        fr=R["axial_radial"][sel,2*j:2*j+2];sec=R["section"][sel,6*j:6*j+6]
        react.append(dict(joint=name,axial_abs_peak_N=float(abs(fr[:,0]).max()),radial_peak_N=float(fr[:,1].max()),
            radial_p99_N=p(fr[:,1],99),section_moment_max_Nm=float(np.linalg.norm(sec[:,3:],axis=1).max()),
            peak_Fx_abs_N=float(abs(sec[:,0]).max()),peak_Fy_abs_N=float(abs(sec[:,1]).max()),peak_Fz_abs_N=float(abs(sec[:,2]).max())))
        _,stall,amps,_=SPEC[sku];idle={"XL":.15,"XC":.06,"M350":.07,"M210":.08,"H150":.06,"H270":.04}[sku]
        currents.append(idle+(amps-idle)*abs(ap[:,j])/stall)
    I=np.stack(currents,axis=1);armsI=.05+(.8-.05)*abs(R["arm"])/.92
    cur={}; branches={"left":I[:,1:7].sum(1),"right":I[:,7:].sum(1),"waist":I[:,0],"arms":armsI.sum(1)}
    branches["servo_total"]=sum(branches.values())
    for k,i in branches.items():
        cur[k+"_over2p5A_pct"]=float(100*np.mean(i>2.5))
        cur[k+"_over2p5A_long_ms"]=float(1000*longest(i>2.5))
        for key,val in (("mean_A",i.mean()),("rms_A",rms(i)),("p99_A",p(i,99)),("peak_A",i.max()),
                        ("over4A_pct",100*np.mean(i>4)),("over4A_long_ms",1000*longest(i>4))):
            cur[k+"_"+key]=float(val)
    power=ap*dq
    cur["positive_mech_mean_W"]=float(np.maximum(power,0).sum(1).mean())
    cur["negative_mech_peak_W"]=float(-np.minimum(power,0).sum(1).min())
    cur["copper_proxy_A2"]=float(np.square(I).sum(1).mean())
    cur["servo_proxy_peak_W"]=cur["servo_total_peak_A"]*11.024
    stop={}
    if c["condition"].startswith("push") or c["response"]!="continue" or c["condition"]=="command_stop":
        mode=R["mode"][:,0]; trigger=np.flatnonzero(mode>0)
        smooth=np.convolve(np.linalg.norm(dp,axis=1)/dt,np.ones(100)/100,mode="valid") if n>100 else []
        good=np.zeros(n,bool)
        # Require one continuous second, double support in >=95% of samples, no instantaneous tilt >10 degrees.
        if n>600:
            low=(np.r_[np.zeros(99),smooth,0]<.02)&(np.max(abs(R["rpy"][:,:2]),axis=1)<np.radians(10))
            viable=np.convolve(low.astype(float),np.ones(500),"valid")>=499.9
            ds=np.convolve(both.astype(float),np.ones(500),"valid")>=475
            good[:n-499]=viable&ds
        event=6.0 if c["condition"]=="command_stop" else 4.0
        ids=np.flatnonzero(good&(np.arange(n)*dt>=event+.08));ii=int(ids[0]) if len(ids) else None
        push=c["condition"].startswith("push")
        stop=dict(push_applied=push and dur>4.,push_N={"push_small":4,"push_large":12,"push_front":10}.get(c["condition"],0),
            first_detection_s=float(trigger[0]*dt) if len(trigger) else None,
            premature=bool(len(trigger) and trigger[0]*dt<4),safe_stop=bool(ii is not None and st=="complete"),
            stop_after_push_s=ii*dt-event if ii is not None else None,stop_distance_m=float(np.linalg.norm(R["com"][ii,:2]-R["com"][round(event/dt),:2])) if ii is not None else None,
            terminal_ds_pct=float(100*both[-500:].mean()),terminal_speed_m_s=float(np.linalg.norm(dp[-500:].sum(0))/(min(500,len(dp))*dt)),pre_push_fall=(dur<=4) if push else None)
    return dict(episode=episode,joints=joints,reactions=react,current=cur,stop=stop)
def job(item):
    c,keep=item;key=cid(c);out=TEMP/"cases";out.mkdir(exist_ok=True,parents=True)
    path=out/(key+".json"); trace=OUT/"traces"/(key+".npz")
    if path.exists() and (not keep or trace.exists()):return key
    R,st,err,m=run(c);res=metrics(R,st,err,m,c)
    if keep:
        trace.parent.mkdir(exist_ok=True);np.savez_compressed(trace,time_s=np.arange(len(R["q"]),dtype=np.float32)*dt,joint_names=names,**R)
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(res,allow_nan=False),encoding="utf-8");tmp.replace(path)
    return key
def first():
    for lead in (0,1):
        for cmd in (.2,.45):
            yield config(motor="legacy",seconds=20,cmd=cmd,lead=lead),lead==0 or cmd==.45
    for pack in PACK:
        for lead in (0,1):
            yield config(pack=pack,lead=lead),False
    for motor in ("legacy","NT"):
        for pose in ("init","obs","out","shallow","deep","shift","lean","extend","combined","gain90","gain110","damp85","damp115","sole_soft","sole_firm"):
            yield config(motor=motor,pose=pose),False
        for hz in (1.25,1.75,2.):
            yield config(motor=motor,hz=hz),False
    for cond in ("caps85","speed85","brake70","rail_sag"):
        yield config(condition=cond),False
def execute(items,workers):
    jobs={}
    for c,k in items:
        key=cid(c);jobs[key]=(c,jobs.get(key,(None,False))[1] or k)
    jobs=[x for key,x in jobs.items() if not ((TEMP/"cases"/(key+".json")).exists() and (not x[1] or (OUT/"traces"/(key+".npz")).exists()))]
    print("pending",len(jobs),flush=True)
    if not jobs:return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i,key in enumerate(pool.map(job,jobs)):
            if i%10==0:print(i+1,key,flush=True)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("stage",nargs="?",default="first");ap.add_argument("--workers",type=int,default=4)
    ap.add_argument("--case",dest="case_id",help="run one registered case from the archived plan");args=ap.parse_args()
    plan=OUT/"evidence/case_plan.json" if args.stage=="archive" or args.case_id else TEMP/(args.stage+".json")
    items=first() if args.stage=="first" and not args.case_id else [(config(**i["case"]),i.get("trace",False)) for i in json.loads(plan.read_text(encoding="utf-8-sig"))]
    if args.case_id:
        items=[(c,k) for c,k in items if cid(c)==args.case_id]
        if not items:ap.error("unregistered case ID")
    execute(items,args.workers)

