"""Paired physical rollouts. Commands and detector inputs are separated from evaluator-only state."""
import functools
import json
import time
from common631 import *
from engine import Engine, observation, names, THRESHOLD
from reference_evaluate import physical
from study import fallen
from metrics import metrics, events, runs, longest

def case(scene="straight",goal=.2,mass="rep",seed=631151,lead=0,cond="nominal",seconds=20.,controller="none",**kw):
    kw.setdefault("variant","std")
    return dict(pack="K210",scene=scene,goal=goal,mass=mass,seed=seed,lead=lead,cond=cond,seconds=seconds,controller=controller,**kw)

@functools.lru_cache(72)
def plant(mass,cond,seed):
    dynamic=seed if cond in ("compound","inertial") else 0
    m=physical("K210",mass,cond,dynamic)
    if cond=="inertial":
        nominal=physical("K210",mass,"nominal",0)
        m.geom_friction[:]=nominal.geom_friction
    if cond in ("damping","motor_friction","floor_mu","sole_damped"):
        from engine import mj
        m=mj.MjModel.from_xml_path(str(ROOT/"models"/("K210_"+mass+".xml")))
        ids=[m.joint(x).dofadr[0] for x in names]
        if cond=="motor_friction":m.dof_frictionloss[ids]=np.maximum(m.dof_frictionloss[ids]*1.30,.012)
        elif cond=="damping":m.dof_damping[ids]*=1.25
        elif cond=="sole_damped":
            for side in "lr":
                gid=m.geom(side+"_sole").id;m.geom_solref[gid,1]*=1.25;m.geom_priority[gid]=1
        else:
            floor=m.geom("floor").id
            m.geom_friction[floor,0]=.35
            m.geom_priority[floor]=1
        mj.mj_setConst(m,mj.MjData(m))
    return m

def response(mapping,g):
    return np.interp(g,[0,.05,.1,.15,.2],mapping)

def cfg(c):
    p=np.array([1.,1.,1.,1.,1.,0.,0.,0.,1.,0.,0.,0.])
    cond=c["cond"]
    if cond in ("sag","compound"):p[8]=10.5/11.024
    if cond=="caps":p[2:5]=[.85,.9,.85]
    if cond=="brake":p[4]=.75
    if cond=="kp":p[:2]=[.88,1.12]
    if cond=="backlash":p[5]=np.radians(2)
    if cond=="compound":p[:7]=[.91,1.08,.75,.85,.8,np.radians(2),5]
    if cond=="delay":p[6]=4
    if cond=="legacy":p[7]=1
    p[11]=c.get("height_offset_m",0.)
    return p

def runs_one(label,cs,mapping,split,full=False):
    if not cs:return []
    start=time.perf_counter();pred=actor(label);n=len(cs);models=[];sel=[]
    for c in cs:
        mo=plant(c["mass"],c["cond"],c["seed"])
        if mo not in models:models.append(mo)
        sel.append(models.index(mo))
    e=Engine("K210",models,sel,threads=min(n,6))
    steps=int(round(cs[0]["seconds"]/.02));assert all(c["seconds"]==cs[0]["seconds"] for c in cs)
    e.par[:]=[cfg(c) for c in cs]
    seeds=[np.random.default_rng(c["seed"]) for c in cs]
    jitter=PROTO["holdout_jitter_deg"] if split.startswith(("holdout","replay_frozen_holdout")) else PROTO["home_jitter_validation_deg"]
    e.reset(np.arange(n),sel,np.deg2rad([rng.uniform(-jitter,jitter,13) for rng in seeds]))
    data=np.empty((n,steps,10,e.width),np.float32) if full else None
    hist=np.zeros((n,steps,113),np.float32);kin=np.zeros((n,steps,29),np.float32)
    support=np.zeros((n,steps,2,3),np.float32);modes=np.zeros((n,steps),np.int8);commands=np.zeros((n,steps,3),np.float32);yaw_hist=np.zeros((n,steps),np.float32)
    detect=np.full(n,np.nan);count=np.zeros(n,int);alive=np.ones(n,bool);previous=np.zeros((n,52));air=np.zeros((n,2));last=np.zeros((n,13))
    leads=np.array([c["lead"] for c in cs]);phase=(np.stack([leads,leads+1],1)*np.pi+np.pi)%(2*np.pi)-np.pi
    scene=np.array([c["scene"] for c in cs]);ctl=np.array([c["controller"] for c in cs]);goals=np.array([c["goal"] for c in cs])
    base=np.array([c.get("internal",response(mapping,c["goal"])) for c in cs]);turn=np.select([scene=="turn_left",scene=="turn_right"],[.32,-.32],0.)
    amp=np.array([c.get("strength_N",{"small":4.,"mid":8.,"large":12.}.get(c["scene"],0.)) for c in cs])
    onset=np.array([c.get("onset_s",4.) for c in cs]);duration=np.array([c.get("push_s",.08) for c in cs])
    angle=np.array([c.get("angle_deg",0. if c["lead"]==0 else 180.) for c in cs])
    vector=np.stack([np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))],1)
    delay=np.array([c["cond"] in ("delay","compound") for c in cs]);noise=np.array([c["cond"]=="noise" for c in cs])
    gyro_phase=np.zeros((n,16,2));visits=np.zeros((n,16));streak=np.zeros(n,int);indices=np.arange(n)
    phase_wait=np.zeros(n);trigger=(ctl!="none")
    for tick in range(steps):
        t=tick*.02;r=e.read();tilt=np.rad2deg(np.arccos(np.clip(-r.gravity[:,2],-1,1)))
        b=((phase[:,0]+np.pi)/(2*np.pi)*16).astype(int)%16
        gy=r.gyro[:,:2];norm=np.linalg.norm(gy,axis=1);err=np.linalg.norm(gy-gyro_phase[indices,b],axis=1)
        unusual=(err>1.75)&(norm>1.75)&(visits[indices,b]>=4)
        streak=np.where(unusual,streak+1,0)
        fast=(streak>=2)|(tilt>12)|(norm>4.2)
        alert=np.where(ctl=="legacy",(tilt>14)|(norm>4.6),fast)
        new=trigger&alive&~np.isfinite(detect)&alert&(t>=1.)
        detect[new]=t
        phase_wait[new]=np.clip((np.pi/2-phase[new,0])%(np.pi)/(2*np.pi*1.5),.08,.28)
        learn=(~np.isfinite(detect))&(t>=.4)
        lr=1/np.minimum(visits[indices,b]+1,8)
        gyro_phase[indices[learn],b[learn]]+=lr[learn,None]*(gy[learn]-gyro_phase[indices[learn],b[learn]])
        visits[indices[learn],b[learn]]+=1
        ts=np.where(scene=="stop",6.,np.where(np.isfinite(detect),detect,1e6))
        ts=ts+np.where(ctl=="phase",phase_wait,0.)
        ramp=np.where(ctl=="fast",.28,np.where(ctl=="phase",.40,.60))
        frac=min(1.,t/.9);scale=frac*frac*(3-2*frac)*(1-np.clip((t-ts)/ramp,0,1))
        f=base.copy();w=turn.copy()
        if np.any(scene=="repeat_stop"):
            z=t%12.;f[scene=="repeat_stop"]*=np.clip(z/.9,0,1)*np.clip((7.6-z)/.6,0,1)
        if np.any(scene=="speeds"):
            f[scene=="speeds"]=response(mapping,[.05,.10,.20,.15][int(t/5)%4])
        if np.any(scene=="turns"):
            w[scene=="turns"]=[.32,0.,-.32,0.][int(t/3)%4]
        cmd=np.stack([f*scale,np.zeros(n),w*scale],1)
        modes[:,tick]=np.select([t>=ts+ramp,t>=ts,np.isfinite(detect)],[2,1,3],0)
        commands[:,tick]=cmd
        obs,_=observation(e,r,cmd,last,np.where((np.linalg.norm(cmd,axis=1)>=.05)[:,None],phase,np.pi),air)
        old=previous;previous=obs.copy()
        if tick:obs[delay]=old[delay]
        for i in np.where(noise)[0]:obs[i,:6]+=seeds[i].normal(0,.009,6)
        last=pred(obs);e.par[:,9:11]=amp[:,None]*vector*((t+1e-8>=onset)&(t+1e-8<onset+duration))[:,None]
        d=e.advance(last,full)
        if full:data[:,tick]=d
        after=e.read();hist[:,tick]=e.f
        kin[:,tick,:13]=after.joint_pos;kin[:,tick,13:26]=after.joint_vel
        kin[:,tick,26]=np.rad2deg(np.arccos(np.clip(-after.gravity[:,2],-1,1)))
        kin[:,tick,27:29]=after.gyro[:,:2]
        support[:,tick]=after.foot_pos
        qw,qx,qy,qz=e.states[:,4:8].T
        yaw_hist[:,tick]=np.arctan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz))
        count[alive]+=1;fail=fallen(e,after);alive&=~fail
        if not np.any(alive):break
        if np.any(fail):e.reset(np.flatnonzero(fail),e.select[fail])
        phase=(phase+2*np.pi*.02*1.5+np.pi)%(2*np.pi)-np.pi;air=(air+.02)*~after.contact
    result=[]
    for i,c0 in enumerate(cs):
        c=dict(c0,policy=label,split=split,kg=float(models[sel[i]].body_mass.sum()),voltage=e.par[i,8]*11.024)
        ns=count[i];f=hist[i,:ns];q=kin[i,:ns,:13];tilt=kin[i,:ns,26];cm=f[:,82:85];gr=f[:,93:113].reshape(-1,2)
        key="_".join(map(str,[split,label,c["scene"],c["mass"],c["seed"],c["lead"],c["cond"],c["controller"],c.get("variant","std"),round(c["goal"]*100),int(c["seconds"])]))
        c["case_id"]=key
        if amp[i]:
            c.update(strength_N=float(amp[i]),push_s=float(duration[i]),onset_s=float(onset[i]),angle_deg=float(angle[i]),height_offset_m=float(e.par[i,11]))
        window=150 if ns>200 else 0;ss=slice(window,None);bw=c["kg"]*9.81;contact=gr>=bw*.05
        ev=[[(a,b) for a,b in events(contact[:,k]) if a>=10*window and a>0] for k in range(2)]
        imp=[gr[a:min(b,a+15),k].max()/bw for k in range(2) for a,b in ev[k]]
        phase_deg=[];right=np.array([a for a,b in ev[1]],int)
        for a,a2 in zip([a for a,b in ev[0]],[a for a,b in ev[0]][1:]):
            opp=right[(right>=a)&(right<a2)]
            if len(opp):phase_deg.append(360*(opp[0]-a)/(a2-a))
        def speed(a,b):
            return -(cm[b-1,1]-cm[a,1])/((b-a-1)*.02) if b>a+1 else np.nan
        sp=speed(150,ns);last_speed=speed(max(0,ns-150),ns)
        geometry=float(np.rad2deg(np.maximum(np.maximum(e.lim[:,0]-q,q-e.lim[:,1]),0).max()))
        sat=100*f[ss,13:26].mean(0);hit=f[:,81].max();gap=f[:,80].min()*1000
        times=np.arange(ns)*.02;dt=detect[i];push=onset[i];stop_at=6. if scene[i]=="stop" else dt
        settle=np.nan;stop_dist=np.nan
        def stationary(k):
            u=k+50;return (u<=ns and contact[10*k:10*u].all(1).mean()>=.8 and np.linalg.norm(cm[u-1,:2]-cm[k,:2])/.98<.025 and np.percentile(tilt[k:u],95)<7)
        if np.isfinite(stop_at):
            ix=min(ns-1,max(0,int(round(stop_at/.02))))
            for a in range(ix,max(ix,ns-49),5):
                if stationary(a):
                    settle=(a+50)*.02-stop_at;stop_dist=np.linalg.norm(cm[a+49,:2]-cm[ix,:2]);break
        success=int(alive[i] and ns>=50 and np.isfinite(settle) and stationary(ns-50) and (scene[i] not in ("large","mid") or dt>=push-1e-8))
        small=int(scene[i]=="small" and alive[i] and not np.isfinite(dt) and abs(last_speed-c["goal"])<=max(.005,.1*c["goal"]))
        rec=np.nan
        if small:
            for a in range(int((push+duration[i])/.02),ns-50,5):
                if abs(speed(a,a+50)-c["goal"])<=.1*c["goal"]:rec=(a+50)*.02-push-duration[i];break
        reaction_end=(push+duration[i]+rec if scene[i]=="small" and np.isfinite(rec) else stop_at+settle if np.isfinite(settle) else ns*.02)
        row=dict(**c,internal_command=base[i],duration_s=ns*.02,complete=int(alive[i]),speed_m_s=sp,last3_m_s=last_speed,
                 safe_geometry=int(gap>=-.05 and hit<=.1 and geometry<=2),min_foot_gap_mm=gap,max_foot_contact_N=hit,rom_excess_deg=geometry,
                 both_support_pct=100*contact[10*window:].all(1).mean(),flight_any_pct=100*(gr[10*window:]<=0).all(1).mean(),
                 impact_30ms_p95_BW=np.percentile(imp,95) if imp else np.nan,phase_deg=np.mean(phase_deg) if phase_deg else np.nan,
                 knee_sat_pct=max(sat[4],sat[10]),hip_roll_sat_pct=max(sat[2],sat[8]),ankle_pitch_sat_pct=max(sat[5],sat[11]),
                 hip_pitch_sat_pct=max(sat[3],sat[9]),ankle_roll_sat_pct=max(sat[6],sat[12]),tilt_rms_deg=np.sqrt(np.mean(tilt[ss]**2)),
                 tilt_peak_deg=tilt.max(),detect_s=dt,stop_s=settle,stop_success=success,stop_distance_m=stop_dist,
                 reaction_delay_s=dt-push if amp[i]>0 else np.nan,false_stop=int(np.isfinite(dt) and (amp[i]==0 or dt<push-.00001)),
                 recovery_steps=sum(push-1.e-8<=a*.002<=reaction_end for v in ev for a,b in v) if amp[i] else 0,recovery_steps_window_end_s=reaction_end if amp[i] else np.nan,
                 small_recovered=small,small_recovery_s=rec,forward_displacement_m=-(cm[-1,1]-cm[0,1]),lateral_displacement_m=cm[-1,0]-cm[0,0],
                 planar_path_length_m=np.linalg.norm(np.diff(cm[:,:2],axis=0),axis=1).sum(),positive_braking_abs_work_proxy_J=f[:,26:39].sum())
        from model62 import motors,SPEC
        types=motors("K210");imax=np.array([SPEC[k][2] for k in types]);stall=np.array([SPEC[k][1] for k in types])
        applied=f[:,52:65];rpm=f[:,65:78];current=np.abs(applied)*imax/stall;power=applied*rpm
        idle=np.array([{"XL":.15,"XC":.06,"M210":.08}[k] for k in types])
        rail=(np.maximum(power,0)/.65+current**2*11.1/imax+c["voltage"]*idle)/c["voltage"]
        row.update(winding_I2t_A2s_50Hz=float((current**2).sum()*.02),leg_peak_A_50Hz=float(np.maximum(rail[:,1:7].sum(1),rail[:,7:].sum(1)).max()),
                   legs_asymmetry_sat_pp=float(np.mean(sat[1:7]-sat[7:])),step_count_L=len(ev[0]),step_count_R=len(ev[1]))
        yaw_degrees=np.rad2deg(np.unwrap(yaw_hist[i,:ns]))
        row["pelvis_heading_change_deg"]=float(yaw_degrees[-1]-yaw_degrees[0]);row["pelvis_heading_excursion_deg"]=float(np.ptp(yaw_degrees))
        if c["seconds"]>=60:
            segments=[]
            for j in range(0,ns-49,50):
                segments.append(dict(t_start_s=j*.02,forward_m_s=speed(j,j+50),mean_tilt_deg=np.mean(tilt[j:j+50]),work_J=f[j:j+50,26:39].sum(),I2t_13_A2s=np.square(current[j:j+50]).sum()*.02,ds_pct=100*contact[j*10:(j+50)*10].all(1).mean(),command_forward=commands[i,j:j+50,0].mean(),command_yaw=commands[i,j:j+50,2].mean()))
            for k,segment in enumerate(segments):
                j=k*50;segment["pelvis_heading_deg"]=yaw_degrees[j+49]-yaw_degrees[0];segment["heading_change_deg"]=yaw_degrees[j+49]-yaw_degrees[j]
            write(ROOT/"data"/"long_windows"/(key+".csv"),segments)
        if full:
            h=e.unpack(data[i,:ns].reshape(-1,e.width));legacy,jon,loads,power=metrics(e,h,c,modes[i],dt,alive[i])
            for k,v in legacy.items():
                if k not in row or k in ("rom_excess_deg","safe_geometry"):row[k]=v
            row["speed_500Hz_m_s"]=legacy["speed_m_s"]
            lift=[];slips=[];strides=[]
            for side,letter in enumerate("lr"):
                ft=h["sensor"][:,e.layout.sensor[letter+"_pos"]];firm=h["grf"][:,side]>=.2*bw
                s_events=[(a,b) for a,b in events(h["grf"][:,side]>=.05*bw) if a>=10*window]
                heights=[];lengths=[]
                if firm[10*window:].any():
                    floor=np.median(ft[10*window:,2][firm[10*window:]])
                    for (a,b),(d,end) in zip(s_events,s_events[1:]):
                        if d>b:heights.append(1000*(ft[b:d,2].max()-floor))
                        lengths.append(1000*(ft[(a+b)//2,1]-ft[(d+end)//2,1]))
                lift.append(np.median(heights) if heights else np.nan);strides.append(np.median(lengths) if lengths else np.nan)
                for a,b in zip(*runs(firm[10*window:])):
                    if b-a>=10:slips.append(1000*np.linalg.norm(ft[10*window+b-1,:2]-ft[10*window+a,:2]))
            row["min_side_swing_lift_mm"]=min(lift)
            stride=np.mean(strides);row["slip_over_stride_pct"]=100*np.median(slips)/stride if slips and stride>.1 else np.nan
            for j,x in enumerate(jon):
                raw=h["raw"][10*window:,j];ta=h["applied"][10*window:,j];dq=h["dq"][10*window:,j]
                allsat=abs(h["raw"][:,j]-h["applied"][:,j])>THRESHOLD
                x.update(full_episode_peak_request_Nm=abs(h["raw"][:,j]).max(),full_episode_peak_applied_Nm=abs(h["applied"][:,j]).max(),
                         full_episode_longest_sat_ms=longest(allsat),full_episode_sat_events=len(runs(allsat)[0]),
                         applied_p95_Nm=np.percentile(abs(ta),95),applied_p99_Nm=np.percentile(abs(ta),99),
                         saturation_events=len(runs(abs(raw-ta)>THRESHOLD)[0]),available_exceeded_pct=100*np.mean((raw>h["upper"][10*window:,j]+THRESHOLD)|(raw<h["lower"][10*window:,j]-THRESHOLD)),
                         peak_drive_W=np.maximum(ta*dq,0).max(),peak_braking_W=np.maximum(-ta*dq,0).max())
            if c.get("nominal_minimum_pose"):
                addresses=[int(e.m.sensor_adr[e.m.sensor("cad_gap_"+str(j)).id]) for j in range(25)]
                gaps=h["sensor"][:,addresses];kmin,pair=np.unravel_index(np.argmin(gaps),gaps.shape)
                dest=TMP/"nominal_extrema_frames";dest.mkdir(exist_ok=True)
                np.savez_compressed(dest/(c["nominal_minimum_pose"]+".npz"),qpos=h["qpos"][kmin],q=h["q"][kmin],grf=h["grf"][kmin],sample=kmin,sim_gap_mm=float(gaps[kmin,pair])*1000,capped_episode_min_mm=float(h["gap"][:,0].min())*1000,closest_sensor=int(pair),source_trial=c["nominal_minimum_pose"],mass=c["mass"])
            if c.get("governing_request"):
                from exact_envelope import capture
                capture(c,h)
            record={"episode":row,"joints":jon,"loads":loads,"power":power}
            savejson(TMP/"records"/(key+".json"),record)
            if c.get("trace",False):
                td=ROOT/"traces";td.mkdir(exist_ok=True);d=dict(h);s=d.pop("sensor")
                for fld in ("gyro","l_pos","r_pos","l_linvel","r_linvel","l_floor_force","r_floor_force"):d[fld]=s[:,e.layout.sensor[fld]]
                d.update(mode=np.repeat(modes[i,:ns],10),cmd=commands[i,:ns],info=json.dumps(c))
                np.savez_compressed(td/(key+".npz"),**d)
        if split.startswith("holdout") and (scene[i] in ("small","mid","large") or ns*.02>=60):
            d=ROOT/"traces"/"events";d.mkdir(parents=True,exist_ok=True)
            np.savez_compressed(d/(key+".npz"),com=cm,grf=gr,tilt=tilt,gyro_xy=kin[i,:ns,27:29],sat_fraction=f[:,13:26],mode=modes[i,:ns],cmd=commands[i,:ns],foot=support[i,:ns],gap_m=f[:,80])
        result.append(row)
    stamp=str(time.time_ns());savejson(TMP/"eval_timing"/(stamp+".json"),dict(policy=label,split=split,cases=n,wall_s=time.perf_counter()-start,full=full))
    return result

