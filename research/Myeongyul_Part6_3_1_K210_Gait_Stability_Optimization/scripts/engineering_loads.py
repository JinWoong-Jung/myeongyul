"""Simultaneous section, servo and circuit inputs. Keep failure and nominal load cases distinct."""
from common631 import *
from engine import names,model,mj
from metrics import runs,events,longest
from model62 import motors,SPEC
H=ROOT/"handoff/Part6_4_Input";H.mkdir(parents=True,exist_ok=True)
def vector(z,c,k,tag,region,source):
    w=z["joint_wrench_anchor_axis"][k].reshape(13,12);q=z["q"][k];raw=z["raw"][k];tau=z["applied"][k]
    m=model(dict(pack="K210",mass=c["mass"]));d=mj.MjData(m);d.qpos[:]=z["qpos"][k];mj.mj_kinematics(m,d)
    out=[]
    for j,name in enumerate(names):
        force,moment,pt,ax=np.split(w[j],4);jid=m.joint(name).id;body=m.jnt_bodyid[jid];R=d.xmat[body].reshape(3,3)
        # Recorded xanchor/xaxis originate from the instrumented transition. Use the trace as authoritative.
        lf=R.T@force;lm=R.T@moment;origin=R.T@(pt-d.xpos[body]);la=R.T@ax
        rr=dict(source=source,case_id=c["case_id"],event=tag,load_class=region,sample_500Hz=k,t_s=k*.002,joint=name,child_body=m.body(body).name,angle_rad=q[j],raw_Nm=raw[j],transmitted_Nm=tau[j],omega_rad_s=z["dq"][k,j],
            F_N=np.linalg.norm(force),M_Nm=np.linalg.norm(moment),axial_force_N=force@ax,radial_force_N=np.linalg.norm(force-(force@ax)*ax),hinge_moment_Nm=moment@ax,bending_moment_Nm=np.linalg.norm(moment-(moment@ax)*ax),
            transform_roundtrip_error=max(np.linalg.norm(R@lf-force),np.linalg.norm(R@lm-moment)),qpos_json=json.dumps(d.qpos.tolist()))
        for prefix,a in (("F_world_N",force),("M_world_Nm",moment),("anchor_world_m",pt),("axis_world",ax),("F_child_N",lf),("M_child_Nm",lm),("anchor_child_m",origin),("axis_child",la)):
            for v,val in zip("xyz",a):rr[prefix+"_"+v]=val
        out.append(rr)
    return out
def existing():
    table=[r for r in rows(ROOT/"evidence/prior/governing_records.csv") if r["pack"]=="K210" and r["criterion"] in ("peak_joint_force_N","peak_section_moment_Nm","peak_Nm","longest_sat_ms")]
    reg=[];loads=[]
    for r in table:
        path=PREVIOUS/"handoff"/r["source"]
        with np.load(path) as arc:
            z={k:arc[k] for k in ("info","qpos","q","dq","raw","applied","joint_wrench_anchor_axis")}
            c=json.loads(str(z["info"]));c["case_id"]=r["case_id"];w=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
            kind=r["criterion"];start=1500 if len(w)>2000 else 0
            if kind=="longest_sat_ms":
                seg=[]
                for j in range(13):
                    a,b=runs(abs(z["raw"][start:,j]-z["applied"][start:,j])>1e-5)
                    seg.extend((int(v-u),int(u+start),int(v+start),j) for u,v in zip(a,b))
                num,k,end,j=max(seg);value=num*2
            else:
                if kind=="peak_Nm":x=abs(z["raw"][start:]);off=start
                else:x=np.linalg.norm(w[:,:,:3] if kind=="peak_joint_force_N" else w[:,:,3:6],axis=2);off=0
                pos,j=np.unravel_index(np.argmax(x),x.shape);k=pos+off;end=k+1;value=x[pos,j]
            if abs(float(r["value"])-float(value))>.001:raise ValueError((r["criterion"],r["value"],value))
            reg.append(dict(criterion=kind,published=r["value"],recomputed=value,joint=names[j],t_s=k*.002,t_end_exclusive_s=end*.002,case_id=c["case_id"],legacy_source=r["source"],legacy_source_sha256=digest(path)))
            loads+=vector(z,c,k,kind,"previous_abnormal_envelope",path.name)
    write(ROOT/"evidence/previous_extremes_verified.csv",reg);write(H/"Previous_Abnormal_Simultaneous_Vectors.csv",loads)
def new():
    busrows=[];vectors=[];land=[];ab=[];catalog=[]
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());selected=opt["selected"]
    for path in sorted((ROOT/"traces").glob("*.npz")):
        with np.load(path) as arc:z={k:arc[k] for k in arc.files}
        c=json.loads(str(z["info"]));key=path.stem;c["case_id"]=key
        n=len(z["q"]);ismain=key.startswith(("holdout_instrumented","holdout_extrema"));policy=c.get("policy",{0:"old0",250000:"old250",1000000:"old1m"}.get(c.get("step"),"prior"))
        types=motors("K210");imax=np.array([SPEC[k][2] for k in types]);stall=np.array([SPEC[k][1] for k in types]);idle=np.array([{"XL":.15,"XC":.06,"M210":.08}[k] for k in types])
        a=z["applied"];w=z["dq"];power=a*w;I=abs(a)*imax/stall;V=c.get("voltage",11.024)
        m=model(dict(pack="K210",mass=c["mass"]));ids=[m.jnt_qposadr[m.joint("gesture_"+s).id] for s in "LR"]
        qa=z["qpos"][:,ids].astype(float);av=np.diff(qa,axis=0,prepend=qa[:1])/.002;arm=np.clip(-.15*qa-.022*av,-.025,.025);ai=abs(arm)*.8/.92
        for label,eff,gross in (("lower_loss",1.,0.),("higher_loss",.65,1.)):
            term=(np.maximum(power,0)/eff+I**2*11.1/imax)/V+gross*idle
            armterm=(np.maximum(arm*av,0)/eff+ai**2*11.1/.8)/V+gross*.05
            for branch,series in (("leg_L",term[:,1:7].sum(1)),("leg_R",term[:,7:].sum(1)),("waist",term[:,0]),("shoulders2",armterm.sum(1)),("bus15",term.sum(1)+armterm.sum(1))):
                hi=series>2.5;duration=n*.002
                busrows.append(dict(policy=policy,case_id=key,scene=c["scene"],mass=c["mass"],cond=c["cond"],model=label,branch=branch,duration_s=duration,mean_A=series.mean(),rms_A=np.sqrt(np.mean(series**2)),p99_A=np.percentile(series,99),peak_A=series.max(),peak_s=np.argmax(series)*.002,time_over_2p5_ms=hi.sum()*2,longest_over_2p5_ms=longest(hi),energy_at_rail_J=V*series.sum()*.002,total_servo_winding_I2t_A2s=(np.square(I).sum()+np.square(ai).sum())*.002,positive_mechanical_J=(np.maximum(power,0).sum()+np.maximum(arm*av,0).sum())*.002,braking_mechanical_J=(-np.minimum(power,0).sum()-np.minimum(arm*av,0).sum())*.002))
        if not ismain:continue
        ww=z["joint_wrench_anchor_axis"].reshape(-1,13,12);gr=z["grf"];bw=c["kg"]*9.81;t=np.arange(n)*.002
        ev=[(a,b,j) for j in range(2) for a,b in events(gr[:,j]>=.05*bw) if a>=1500];phase=(gr>=.05*bw).sum(1)
        candidates={}
        def idx(v,mask=None):
            ix=np.flatnonzero(mask) if mask is not None else np.arange(n)
            return int(ix[np.argmax(v[ix])]) if len(ix) else None
        candidates["maximum_joint_force"]=idx(np.linalg.norm(ww[:,:,:3],axis=2).max(1))
        candidates["maximum_section_moment"]=idx(np.linalg.norm(ww[:,:,3:6],axis=2).max(1))
        candidates["start"]=idx(abs(z["raw"]).max(1),t<=1.)
        if ev:
            peaks=sorted([(gr[a:min(b,a+15),j].max(),a+int(np.argmax(gr[a:min(b,a+15),j])),j) for a,b,j in ev],reverse=True)
            for l,(_,k,side) in enumerate(peaks[:3]):candidates["repeat_landing_"+str(l+1)]=k
        er=np.maximum(-z["dq"][:,[4,10]],0)*abs(z["raw"][:,[4,10]])
        candidates["knee_reextension"]=idx(er.max(1),(t>=3)&(phase>0))
        candidates["single_support"]=idx(np.linalg.norm(ww[:,[2,8],3:6],axis=2).max(1),(t>=3)&(phase==1))
        if c["scene"] in ("small","large"):candidates[c["scene"]+"_response"]=idx(np.linalg.norm(ww[:,:,:3],axis=2).max(1),t>=4)
        if c["scene"]=="stop":candidates["deceleration"]=idx(abs(z["raw"]).max(1),t>=6)
        if c["scene"].startswith("turn"):candidates["turning"]=idx(abs(z["raw"][:,[1,7]]).max(1),t>=3)
        if n*.002<c["seconds"]-.005:candidates["last_before_fall"]=n-1
        for tag,k in candidates.items():
            if k is None:continue
            pri="abnormal" if c["scene"] in ("large","mid") or c["cond"]!="nominal" or n*.002<c["seconds"]-.005 else "small_disturbance" if c["scene"]=="small" else "routine"
            v=vector(z,c,k,tag,pri,"traces/"+path.name);vectors+=v
            if pri=="abnormal":ab+=v
            if tag.startswith("repeat_landing"):land+=v
            catalog.append(dict(policy=selected,case_id=key,event=tag,t_s=k*.002,load_class=pri,largest_F_N=max(r["F_N"] for r in v),largest_M_Nm=max(r["M_Nm"] for r in v),largest_request_Nm=max(abs(r["raw_Nm"]) for r in v)))
    for file,data in [(H/"Concurrent_Design_Load_Vectors.csv",vectors),(H/"Representative_Landing_Loads.csv",land),(H/"Abnormal_and_Failure_Load_Cases.csv",ab),(ROOT/"data/concurrent_load_index.csv",catalog),(ROOT/"data/electrical_bus_estimates.csv",busrows)]:write(file,data)
if __name__=="__main__":
    import sys
    if "prior" in sys.argv:existing()
    if "final" in sys.argv:new()

