"""500 Hz episode metrics. Short/fallen episodes are retained; missing cyclic quantities are NaN."""
from engine import *
from model62 import motors,SPEC
def runs(mask):
    edges=np.diff(np.r_[False,mask,False].astype(int))
    return np.flatnonzero(edges==1),np.flatnonzero(edges==-1)
def events(mask):
    a,b=runs(mask);out=[]
    for s,e in zip(a,b):
        if e-s<20:continue
        if out and s-out[-1][1]<20:out[-1]=(out[-1][0],e)
        else:out.append((s,e))
    return out
def quant(x,p):
    return np.percentile(x,p) if len(x) else np.nan
def avg(x):return np.mean(x) if len(x) else np.nan
def rms(x):return np.sqrt(np.mean(np.square(x),axis=0))
def longest(x):
    a,b=runs(x);return max(b-a,default=0)*2
def sensors(e,h,name):return h["sensor"][:,e.layout.sensor[name]]
def metrics(e,h,case,mode,detect,survives):
    m=e.models[e.select[0]] if len(e.models)==1 else None
    mass=case["kg"];bw=mass*9.81;n=len(h["q"]);end=n*.002
    rot=h["rot"].reshape(-1,3,3);roll=np.degrees(np.arctan2(rot[:,2,1],rot[:,2,2]));pitch=np.degrees(np.arcsin(np.clip(-rot[:,2,0],-1,1)))
    yaw=np.unwrap(np.arctan2(rot[:,1,0],rot[:,0,0]));tilt=np.degrees(np.arccos(np.clip(rot[:,2,2],-1,1)))
    contact=h["grf"]>=bw*.05;firm=h["grf"]>=bw*.20
    q,dq,raw,tau,lo,hi=(h[k] for k in ("q","dq","raw","applied","lower","upper"));sat=abs(raw-tau)>THRESHOLD
    com=h["com"];qpos=h["qpos"];window=1500 if n>2000 else 0;sl=slice(window,None)
    def forward(s,a=-1):
        i=int(s/.002);j=n-1 if a==-1 else min(n-1,int(a/.002))
        return float(-(com[j,1]-com[i,1])/((j-i)*.002)) if j>i else np.nan
    speed=forward(3.) if n>1501 else np.nan;types=motors(case["pack"])
    row=dict(**case,complete=int(survives),duration_s=end,window_start_s=window*.002,speed_m_s=speed,first_s_excluded_m_s=forward(1.),
              last3_m_s=forward(max(0,end-3)),target_error=abs(speed-case["goal"]),last_heading_deg=np.degrees(yaw[-1]-yaw[0]),
              roll_rms_deg=rms(roll[sl]),pitch_rms_deg=rms(pitch[sl]),yaw_peak_deg=np.max(abs(np.degrees(yaw-yaw[0]))),
              pelvis_lat_range_mm=float(np.ptp(qpos[sl,0])*1000),pelvis_height_mean_mm=qpos[sl,2].mean()*1000,pelvis_height_range_mm=np.ptp(qpos[sl,2])*1000,
              min_foot_gap_mm=h["gap"].min()*1000,max_foot_contact_N=h["hit"].max(),
              rom_excess_deg=np.degrees(np.maximum(np.maximum(e.lim[:,0]-q,q-e.lim[:,1]),0).max()),
              transmitted_error_Nm=h["transmission_error"].max(),both_support_pct=100*contact[sl].all(1).mean(),
              flight_any_pct=100*(h["grf"][sl]<=0).all(1).mean(),no_loaded_foot_pct=100*(~contact[sl]).all(1).mean(),
              force_weighted_slip_p95_mm_s=1000*quant(h["slip"][sl][firm[sl]],95),detect_s=detect,stop_s=np.nan,stop_success=0,
              small_recovered=0,small_recovery_s=np.nan,stop_load_peak_Nm=np.nan,stop_last_speed=np.nan,stop_both_fraction=np.nan)
    row["safe_geometry"]=int(row["min_foot_gap_mm"]>=-0.05 and row["max_foot_contact_N"]<=.1 and row["rom_excess_deg"]<=2)
    row["achieve_020"]=int(survives and case["goal"]==.2 and case["scene"]=="straight" and .18<=speed<=.22)
    feet=np.stack([sensors(e,h,s+"_pos") for s in "lr"],axis=1)
    ev=[[(a,b) for a,b in events(contact[:,i]) if a>=window and a>0] for i in range(2)]
    phase=[];a0=[a for a,b in ev[0]];a1=np.asarray([a for a,b in ev[1]],int)
    for a,b in zip(a0,a0[1:]):
        rr=a1[(a1>=a)&(a1<b)]
        if len(rr):phase.append(360*(rr[0]-a)/(b-a))
    peaks=[];impact=[];impulse=[];extension=[];ext_tau=[];landing=[];stance=[];vault=[];lift=[];strides=[];step_pos=[]
    for s in range(2):
        j=[4,10][s];base=avg(feet[sl,s,2][firm[sl,s]])
        for ix,(a,b) in enumerate(ev[s]):
            if ix+1<len(ev[s]):
                a2=ev[s][ix+1][0];mid1=(a+b)//2;mid2=(a2+ev[s][ix+1][1])//2
                strides.append(1000*(feet[mid1,s,1]-feet[mid2,s,1]))
                if a2>b:lift.append(1000*(feet[b:a2,s,2].max()-base))
            foot=h["grf"][a:b,s];peaks.append(foot.max()/bw);impact.append(foot[:15].max()/bw);impulse.append(foot[:30].sum()*.002)
            w=slice(a,min(b,a+60));ext=np.flatnonzero(dq[w,j]<0)
            extension.append(np.degrees(np.maximum(0,-dq[w,j]).max()))
            if len(ext):ext_tau.append(abs(raw[w,j][ext]).max())
            landing.append(np.degrees(q[a,j]));stance.append(np.degrees(q[a:b,j]).max())
            mid=(a+b)//2;step_pos.append((mid,s,-feet[mid,s,1]))
            if not contact[mid,1-s]:vault.append(1000*(com[mid,2]-com[a,2]))
    step_pos.sort();steps=[1000*(q2[2]-q1[2]) for q1,q2 in zip(step_pos,step_pos[1:]) if q1[1]!=q2[1]]
    row.update(phase_deg=avg(phase),step_hz=sum(map(len,ev))/max(.002,end-window*.002),step_length_mm=avg(steps),stride_mm=avg(strides),
               foot_lift_mm=avg(lift),impact_30ms_p95_BW=quant(impact,95),impact_30ms_peak_BW=max(impact,default=np.nan),
               stance_peak_p95_BW=quant(peaks,95),stance_peak_max_BW=max(peaks,default=np.nan),landing_impulse60_p95_Ns=quant(impulse,95),
               vault_mm=avg(vault),landing_knee_deg=avg(landing),stance_knee_max_deg=avg(stance),reextension_p95_deg_s=quant(extension,95),
               reextension_torque_p95_Nm=quant(ext_tau,95),landings=sum(map(len,ev)))
    if case["scene"] in ("stop","large","watch"):
        ts=6. if case["scene"]=="stop" else detect
        if np.isfinite(ts):
            begin=min(n,int(round(ts/.002)));t0=begin
            if n>t0:row["stop_load_peak_Nm"]=abs(raw[t0:]).max()
            if n>500:
                ds=contact.all(1);s=np.arange(max(0,begin),n-500,50,dtype=int)
                def stop_ok(a,b):
                    ds_share=ds[a:b].mean();v=np.linalg.norm(com[b-1,:2]-com[a,:2])/((b-1-a)*.002)
                    return ds_share>=.8 and v<.025 and np.percentile(tilt[a:b],95)<7,v,ds_share
                final_ok,v,d=stop_ok(n-500,n);row["stop_last_speed"]=v;row["stop_both_fraction"]=d
                for a in s:
                    if stop_ok(a,a+500)[0]:
                        row["stop_s"]=(a+500)*.002-ts;break
                row["stop_success"]=int(survives and final_ok and np.isfinite(row["stop_s"]) and (case["scene"]!="large" or ts>=4.))
    if case["scene"]=="small" and survives:
        row["small_recovered"]=int(.18<=row["last3_m_s"]<=.22)
        if row["small_recovered"]:
            for a in np.arange(4.08,end-1.,.10):
                if .18<=forward(a,a+1.)<=.22:row["small_recovery_s"]=a+1.-4.08;break
    section=h["joint_wrench_anchor_axis"].reshape(-1,13,12)
    stats=[];loads=[];elect=[]
    types=motors(case["pack"]);imax=np.array([SPEC[s][2] for s in types]);stall=np.array([SPEC[s][1] for s in types])
    I=abs(tau)*imax/stall;powr=tau*dq
    for j,name in enumerate(names):
        r=raw[sl,j];a=tau[sl,j];w=dq[sl,j];clip=sat[sl,j];power=a*w
        avail=np.where(r>=0,hi[sl,j],-lo[sl,j]);use=abs(r)>.05
        ex=np.argmax(abs(r));pos=np.argmax(r);neg=np.argmin(r)
        stats.append(dict(joint=name,sku=types[j],q_min_deg=np.degrees(q[:,j].min()),q_max_deg=np.degrees(q[:,j].max()),rms_Nm=rms(r),p95_Nm=quant(abs(r),95),
                    p99_Nm=quant(abs(r),99),peak_Nm=abs(r[ex]),omega_at_peak_rad_s=w[ex],positive_Nm=r[pos],positive_rad_s=w[pos],negative_Nm=r[neg],negative_rad_s=w[neg],
                    applied_rms_Nm=rms(a),applied_peak_Nm=abs(a).max(),rad_s_p99=quant(abs(w),99),rad_s_max=abs(w).max(),sat_pct=100*clip.mean(),
                    longest_sat_ms=longest(clip),drive_sat_pct=100*(clip&(r*w>=0)).mean(),brake_sat_pct=100*(clip&(r*w<0)).mean(),
                    dynamic_margin_p05_Nm=quant((avail-abs(r))[use],5),deficit_p99_Nm=quant(abs(r-a),99),positive_work_J=np.maximum(powr[:,j],0).sum()*.002,brake_work_J=-np.minimum(powr[:,j],0).sum()*.002,
                    tracking_rms_deg=rms(np.degrees(h["target"][:,j]-q[:,j])),equivalent_rms_A=rms(I[sl,j]),equivalent_peak_A=I[:,j].max()))
        wr=section[:,j];force=np.linalg.norm(wr[:,:3],axis=1);moment=np.linalg.norm(wr[:,3:6],axis=1)
        for kind,ix in [("max_force",np.argmax(force)),("max_moment",np.argmax(moment)),("max_drive",np.argmax(abs(raw[:,j]))),
                        ("landing_max_force",max((a+np.argmax(force[a:min(b,a+30)]) for ee in ev for a,b in ee),key=lambda k:force[k],default=np.argmax(force)))]:
            loads.append(dict(joint=name,loadcase=kind,t_s=ix*.002,force_N=force[ix],moment_Nm=moment[ix],
                              **dict(zip(("Fx_N","Fy_N","Fz_N","Mx_Nm","My_Nm","Mz_Nm","px_m","py_m","pz_m","ax","ay","az"),wr[ix])),
                              request_Nm=raw[ix,j],transmitted_Nm=tau[ix,j],omega_rad_s=dq[ix,j],F_rms_N=rms(force),M_rms_Nm=rms(moment),
                              F_p99_N=quant(force,99),M_p99_Nm=quant(moment,99)))
    for group,js in (("knee",[4,10]),("hip_roll",[2,8]),("hip_pitch",[3,9]),("ankle_pitch",[5,11]),("ankle_roll",[6,12])):
        row[group+"_sat_pct"]=max(stats[j]["sat_pct"] for j in js)
    row["worst_sat_pct"]=max(x["sat_pct"] for x in stats);row["worst_joint"]=max(stats,key=lambda x:x["sat_pct"])["joint"]
    row["peak_joint_force_N"]=max(z["force_N"] for z in loads);row["peak_section_moment_Nm"]=max(z["moment_Nm"] for z in loads)
    idle=np.array([{"XL":.15,"XC":.06,"M210":.08}[s] for s in types]);vrail=case["voltage"]
    for label,eff,gross in (("low_est",1.,0.),("high_est",.65,1.)):
        bus=(np.maximum(powr,0)/eff+I**2*11.1/imax+vrail*gross*idle)/vrail
        for branch,amps in (("L",bus[:,1:7].sum(1)),("R",bus[:,7:].sum(1)),("lower13",bus.sum(1))):
            elect.append(dict(scenario=label,branch=branch,peak_A=amps.max(),mean_A=amps.mean(),rms_A=rms(amps),p99_A=quant(amps,99),
                              above_2p5_pct=(amps>2.5).mean()*100,longest_above_ms=longest(amps>2.5),peak_s=np.argmax(amps)*.002,
                              positive_work_J=np.maximum(powr,0).sum()*.002,negative_abs_work_J=-np.minimum(powr,0).sum()*.002))
    return row,stats,loads,elect

