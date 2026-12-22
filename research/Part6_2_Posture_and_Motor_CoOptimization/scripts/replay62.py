"""Named 13-axis inference and 500 Hz torque/contact recording on a free-base model."""
from model62 import *
import torch
torch.set_num_threads(1)
COMMANDS={"stand":(0,0,0),"f10":(.1,0,0),"f20":(.2,0,0),"f25":(.25,0,0),"f30":(.3,0,0),"f40":(.4,0,0),"f45":(.45,0,0),"f46":(.46,0,0),"f50":(.5,0,0),"back":(-.2,0,0),"left":(0,.2,0),"turn":(0,0,.5),"right_turn":(0,0,-.5),"stop":(.2,0,0)}
@lru_cache(None)
def actor(name):
    return torch.jit.load(str(WORK/(name+".jit"))).eval()

def bench(m, policy, condition):
    xc=np.array([n.endswith(("hip_roll","ankle_pitch")) for n in names])
    scale=np.where(xc,audit["policies"][policy]["xc_scale"],1.)
    if condition=="force_9xl4xc":scale=np.where(xc,1.7/1.4,1.)
    if condition=="force_xl_curve":scale=np.ones(13)
    speed=1.
    brake=1.
    if condition in ("mild","harsh","torque70","speed85","rail"):
        t,s,br={"mild":(.85,.90,1),"harsh":(.75,.85,.80),"torque70":(.7,1,1),"speed85":(1,.85,1),"rail":(11.024/11.1,11.024/11.1,1)}[condition]
        scale*=t; speed=s; brake=br
    if condition.startswith("boost_"):
        scale*=np.where([n.endswith(condition[6:]) for n in names],1.2,1)
    return .93*scale,1.4*brake*scale,.08*scale,2.*speed,5.97*speed

def run(case):
    kind,policy,guard="v1","pi5_xc430","both"
    mass,cond,lead,seed,secs,arms,pose,pkg=[case[k] for k in ("mass","condition","lead","seed","seconds","arms","pose","pack")]
    cmd=case["cmd"]; freq=case["hz"]
    m=model(case)
    d=initial(m)
    q,v,act,limits=addresses(m)
    rng=np.random.default_rng(seed)
    jitter={"mild":2,"harsh":3,"initial_error":2}.get(cond,0)
    delta=offsets(pose)
    if pose=="init":
        d.qpos[q]+=delta
        mj.mj_kinematics(m,d)
        d.qpos[2]-=min(d.site_xpos[m.site(f"{s}_sole_corner_{i}").id,2] for s,i in product("lr",range(4)))
    obs_home=home[7:]+(delta if pose=="obs" else 0)
    out_home=home[7:]+(delta if pose not in ("init","obs","extend") else 0)
    d.qpos[q]+=np.radians(rng.uniform(-jitter,jitter,13))
    mj.mj_forward(m,d)
    aidx=np.array([m.actuator(n).id for n in ("gesture_L","gesture_R")]) if kind=="v1" else np.array([],int)
    armj=m.actuator_trnid[aidx,0]
    aq,av=m.jnt_qposadr[armj],m.jnt_dofadr[armj]
    tor,brake,tail,knee,noload=bench(m,policy,cond)
    if cond in ("catalog11","catalog_rail","catalog_sag"):
        xc=np.array([n.endswith(("hip_roll","ankle_pitch")) for n in names])
        voltage={"catalog11":11.1,"catalog_rail":11.024,"catalog_sag":10.5}[cond]
        tor=np.where(xc,1.7,1.4)*voltage/11.1
        noload=np.where(xc,65.,57.)*np.pi/30*voltage/11.1
        brake=tor.copy()
        knee,tail=0.,np.zeros(13)
    use_curve=case["motor"]=="NT"
    perf_pkg=pkg if case.get("factor","both") in ("both","performance") else "S0"
    grid,hold,free=envelope(perf_pkg,{"rail_sag":10.5,"graph12":12.}.get(cond,11.024))
    trq_factor={"mild":.85,"harsh":.75,"torque70":.70,"caps85":.85}.get(cond,1)
    spd_factor={"mild":.90,"harsh":.85,"speed85":.85}.get(cond,1)
    if use_curve:
        noload=free*spd_factor;tor=hold*trq_factor
        brake=tor*({"harsh":.8,"brake70":.7}.get(cond,1))
        if cond=="brake_legacy":
            brake=np.maximum(brake,bench(m,policy,"nominal")[1])
    gain={"gain90":.9,"gain110":1.1}.get(pose,1)
    damping={"damp85":.85,"damp115":1.15}.get(pose,1)
    imu=m.site("imu").id
    torso=m.body("torso").id
    rootbody=m.body_rootid[torso]
    head=m.body("head").id if kind=="v1" else torso
    feet=[m.site(f"{s}_sole_centre").id for s in "lr"]
    def sensor(n):
        i=m.sensor(n).id
        return slice(m.sensor_adr[i],m.sensor_adr[i]+m.sensor_dim[i])
    gyro=sensor("gyro"); quat=sensor("imu_quat"); speed=sensor("local_linvel")
    footZ=[sensor(s+"_floor_force").start+2 for s in "lr"]
    cad=kind in ("v1","rev1")
    gap_indices=np.array([sensor(f"cad_gap_{i}").start for i in range(25)]) if cad else []
    hit_indices=np.array([sensor(f"cad_hit_{i}").start for i in range(25)]) if cad else []
    parts=("heel","toe","print","motor_mount","idler_mount")
    pairs=[(m.geom("cad_l_"+i).id,m.geom("cad_r_"+j).id) for i,j in product(parts,parts)] if cad else []
    probe=mj.MjData(m)
    def gap_at(qpos):
        probe.qpos[:]=qpos
        mj.mj_kinematics(m,probe)
        return min(mj.mj_geomDistance(m,probe,a,b,.011,None) for a,b in pairs)
    steps=int(secs/dt)
    sizes=dict(q=13,dq=13,raw=13,applied=13,lower=13,upper=13,target=13,commanded=13,action=13,
               qpos=m.nq,com=3,rpy=3,trunk_v=3,gyro=3,grf_z=2,foot=6,hub=6,acc=6,
               arm=2,arm_speed=2,cmd=3,contact=5,head_w=3,head_alpha=3,guard=1)
    jids=np.array([m.joint(n).id for n in names]); jb=m.jnt_bodyid[jids]
    idx=np.arange(13)
    corners=np.array([m.site(f"{s}_sole_corner_{i}").id for s in "lr" for i in range(4)])
    sizes.update(section=78,axial_radial=26,corner_z=8,mode=1,head_a=3,grf=6,knee_xyz=6,hip_xyz=6)
    if case.get("contact_detail"):
        sizes["contact_detail"]=10
        floor_id=m.geom("floor").id
        sole_ids=[m.geom(s+"_sole").id for s in "lr"]
        contact_wrench=np.zeros(6)
        contact_jac=np.zeros((3,m.nv))
    R={k:np.empty((steps,s),np.float32) for k,s in sizes.items()}
    prev=home[7:].copy(); acc=np.zeros(13); last=np.zeros(13); tau=last.copy()
    phase=(np.array([lead,lead+1])*np.pi+np.pi)%(2*np.pi)-np.pi
    previous_obs=None
    delay={"mild":3,"harsh":5,"delay":4}.get(cond,0)
    play=np.radians({"mild":1,"harsh":2,"backlash":1.5}.get(cond,0))
    action=last.copy()
    forces=np.zeros(6)
    status="complete"
    discrepancy=0.
    net_direction=np.asarray(case.get("direction",[cmd,0,0]),float)
    mode=0; detected=-1.; prev_gyro=np.zeros(3); last_target=home[7:].copy()
    force_amp={"push_small":4.,"push_large":12.,"push_front":10.}.get(cond,0.)
    response=case.get("response","continue")
    angle=(np.pi*.5 if cond=="push_front" else 0.)+(.15*(seed%3-1))
    force_dir=np.array([np.cos(angle),np.sin(angle)])
    if lead: force_dir[0]*=-1
    previous_down=np.array([0.,0.,-1.]); latest_grf=np.zeros(2)
    with torch.inference_mode():
        for k in range(steps):
            t=k*dt
            if k%10==0:
                command=net_direction.copy()
                if cond=="command_stop" and t>=6.:
                    command*=max(0.,1-(t-6.)/.60);mode=2 if t>=6.60 else 1
                if response!="continue":
                    mat0=d.site_xmat[imu].reshape(3,3)
                    tilt=np.degrees(np.arccos(np.clip(mat0[2,2],-1,1)))
                    gyro_now=d.sensordata[gyro]
                    # Monitoring after the 0.9 s startup ramp, independent of scheduled push time.
                    if t>=1. and mode==0 and (tilt>14 or np.linalg.norm(gyro_now[:2])>4.6):
                        mode=1;detected=t
                    if mode:
                        if response=="abrupt": command*=0;mode=2
                        elif response=="slow":command*=1-.55*np.clip((t-detected)/.45,0,1)
                        else:
                            u=np.clip((t-detected)/.6,0,1)
                            command*=1-u
                            if u>=1:mode=2
                    prev_gyro=gyro_now.copy()
                if guard in ("ramp","both"):
                    u=min(1,t/.90); command*=u*u*(3-2*u)
                ph=phase if np.linalg.norm(command)>=.05 else np.full(2,np.pi)
                w,x,y,z=d.sensordata[quat]
                down=-np.array([2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)])
                obs=np.r_[d.sensordata[gyro],down,command,d.qpos[q]+.5*play*np.tanh(tau/.1)-obs_home,d.qvel[v],last,np.cos(ph),np.sin(ph)]
                obs=np.clip(obs,-100,100).astype(np.float32)
                used=previous_obs if cond in ("harsh","obs_delay") and previous_obs is not None else obs
                previous_obs=obs
                action=actor(policy)(torch.from_numpy(used[None,:])).numpy()[0].astype(float)
                raw_target=np.clip(out_home+action,limits[:,0],limits[:,1])
                target=raw_target.copy()
                if cad and guard in ("predict","both"):
                    predicted=d.qpos.copy()
                    mj.mj_integratePos(m,predicted,d.qvel,.042)
                    near=min(np.min(d.sensordata[gap_indices]),gap_at(predicted))
                    if near<.010:
                        for j in range(1,5):
                            target=raw_target.copy()
                            target[[2,8]]-=np.radians(1.5*j)
                            target[[1,7]]*=1-.15*j
                            candidate=predicted.copy()
                            candidate[q]+=.45*(target-d.qpos[q])
                            if gap_at(candidate)>=.010: break
                        target=np.clip(target,limits[:,0],limits[:,1])
                if pose in ("extend","combined"):
                    # Limit commanded re-extension per policy tick; flexion and other joints remain free.
                    for ax in (4,10):target[ax]=max(target[ax],last_target[ax]-.14)
                if pose=="shift":
                    target[[2,8]]+=np.radians(2)*np.sin(phase)
                    target=np.clip(target,limits[:,0],limits[:,1])
                if response=="support_stop" and mode==2:
                    # Diagnostic foot-contact feedback: pressure instrumentation is not established on V1.
                    if np.min(abs(d.sensordata[footZ]))>m.body_mass.sum()*9.81*.12:
                        target=.8*target+.2*home[7:]
                last_target=target.copy()
                phase=(phase+2*np.pi*.02*freq+np.pi)%(2*np.pi)-np.pi
            if k==int(3/dt) and cond in ("mild","harsh","push"):
                angle=rng.uniform(0,2*np.pi)
                d.qvel[:2]+={"mild":.08,"harsh":.14,"push":.14}[cond]*np.array([np.cos(angle),np.sin(angle)])
            if force_amp:
                d.xfrc_applied[torso,:2]=force_dir*force_amp if 4.0<=t<4.08 else 0.
            pos=d.qpos[q]; vel=d.qvel[v]
            effective=prev if k%10<delay else target
            error=effective-pos
            effective=pos+np.sign(error)*np.maximum(np.abs(error)-play/2,0)
            error=effective-pos
            raw=gain*np.where(acc*error<0,12.,4.)*error-.162*damping*vel
            if use_curve:
                u=np.minimum(abs(vel)/spd_factor*100,1199.)
                j=u.astype(int)
                acc_cap=trq_factor*(grid[idx,j]+(u-j)*(grid[idx,j+1]-grid[idx,j]))
            else:
                acc_cap=tor+np.clip((abs(vel)-knee)/(noload-knee),0,1)*(tail-tor)
            lo=np.where(vel>0,-brake,-acc_cap); hi=np.where(vel>0,acc_cap,brake)
            slow=abs(vel)<.229*np.pi/30
            lo=np.where(slow,-tor,lo);hi=np.where(slow,tor,hi)
            runaway=(abs(vel)>noload)&(raw*vel>0)
            if cond=="freewheel":
                lo=np.where(runaway&(vel<0),0,lo);hi=np.where(runaway&(vel>0),0,hi)
            else:
                lo=np.where(runaway,-np.sign(vel)*brake,lo);hi=np.where(runaway,lo,hi)
            tau=np.clip(raw,lo,hi)
            d.ctrl[act]=tau
            if len(aidx):
                arm_target=np.zeros(2)
                if arms=="wave": arm_target[0]=np.radians(30)*(1-np.cos(2*np.pi*.7*t))
                if arms=="both": arm_target[:]=np.radians(30)*(1-np.cos(2*np.pi*.7*t))
                d.ctrl[aidx]=np.clip(.15*(arm_target-d.qpos[aq])-.022*d.qvel[av],-.025,.025)
            R["qpos"][k]=d.qpos;R["q"][k]=pos;R["dq"][k]=vel
            # The team's one-step rollout starts each call with zero acceleration warmstart.
            d.qacc_warmstart[:]=0
            mj.mj_step(m,d)
            mj.mj_rnePostConstraint(m,d)
            applied=d.qfrc_actuator[v]
            discrepancy=max(discrepancy,float(abs(tau-applied).max()))
            mat=d.site_xmat[imu].reshape(3,3)
            rpy=(np.arctan2(mat[2,1],mat[2,2]),np.arcsin(np.clip(-mat[2,0],-1,1)),np.arctan2(mat[1,0],mat[0,0]))
            contact=[np.nan,-1,0,0,0]
            if cad:
                gs=d.sensordata[gap_indices]; hits=d.sensordata[hit_indices[:,None]+np.arange(1,4)]
                contact=[gs.min()*1000,gs.argmin(),np.linalg.norm(hits,axis=1).sum(),(np.linalg.norm(hits,axis=1)>1e-5).sum(),0]
            for c in d.contact:
                if c.efc_address>=0 and any(m.geom(i).name in ("V1_trunk_proxy","V1_head_proxy","arm_L_proxy","arm_R_proxy") for i in c.geom):
                    contact[4]+=1
            if case.get("contact_detail"):
                sums=np.zeros((2,5))
                for ci,c in enumerate(d.contact):
                    if c.efc_address<0 or floor_id not in c.geom:continue
                    other=c.geom[1] if c.geom[0]==floor_id else c.geom[0]
                    if other not in sole_ids:continue
                    side=sole_ids.index(other)
                    mj.mj_contactForce(m,d,ci,contact_wrench)
                    rot=c.frame.reshape(3,3).T
                    sign=1 if c.geom[0]==floor_id else -1
                    f=sign*(rot@contact_wrench[:3]);moment=np.cross(c.pos,f)+sign*(rot@contact_wrench[3:])
                    mj.mj_jac(m,d,contact_jac,None,c.pos,m.geom_bodyid[other])
                    slip=np.linalg.norm((contact_jac@d.qvel)[:2])
                    sums[side]+=[f[2],-moment[1],moment[0],abs(f[2])*slip,1]
                R["contact_detail"][k]=sums.ravel()
            wrench=d.cfrc_int[torso]
            moment=wrench[:3]+np.cross(d.subtree_com[rootbody]-d.xpos[torso],wrench[3:])
            accs=[]
            for b in (torso,head):
                mj.mj_objectAcceleration(m,d,mj.mjtObj.mjOBJ_BODY,b,forces,0)
                accs.extend(forces[3:]+m.opt.gravity)
            wr=d.cfrc_int[jb]
            F=wr[:,3:]
            arm=d.subtree_com[rootbody]-d.xanchor[jids]
            M=wr[:,:3]+np.cross(arm,F)
            axial=(d.xaxis[jids]*F).sum(axis=1)
            radial=np.sqrt(np.maximum(0,(F*F).sum(axis=1)-axial**2))
            for key,val in dict(section=np.c_[F,M].ravel(),axial_radial=np.c_[axial,radial].ravel(),corner_z=d.site_xpos[corners,2],
                    mode=mode,head_a=accs[3:],grf=np.r_[d.sensordata[footZ[0]-2:footZ[0]+1],d.sensordata[footZ[1]-2:footZ[1]+1]],
                    knee_xyz=d.xanchor[jids[[4,10]]].ravel(),hip_xyz=d.xanchor[jids[[2,8]]].ravel(),raw=raw,applied=applied,lower=lo,upper=hi,target=effective,commanded=target,action=action,com=d.subtree_com[0],rpy=rpy,trunk_v=d.sensordata[speed],gyro=d.sensordata[gyro],grf_z=abs(d.sensordata[footZ]),foot=d.site_xpos[feet].flatten(),hub=np.r_[wrench[3:],moment],acc=accs,arm=d.qfrc_actuator[av] if len(av) else 0,arm_speed=d.qvel[av] if len(av) else 0,cmd=command,contact=contact,head_w=d.cvel[head,:3],head_alpha=forces[:3],guard=max(abs(target-raw_target))).items():
                R[key][k]=val
            acc=(d.qvel[v]-vel)/dt
            if k%10==9: prev=target;last=action
            if k%10==9 and (mat[2,2]<np.cos(np.pi/6) or d.qpos[2]<home[2]-.08 or not np.isfinite(d.qvel).all() or max(abs(d.qvel))>=100):
                status="tilt" if mat[2,2]<np.cos(np.pi/6) else "drop_or_divergence"
                break
    return {key:arr[:k+1] for key,arr in R.items()},status,discrepancy,m
