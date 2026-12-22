"""Controller and standard endpoints adapted from K210 Phase 3.5 model35.py. Direct, independent trajectory metrics."""
from native import *
from integrate import group,install,state,add
def events(mask):
 ab=np.diff(np.r_[0,mask,0]);out=[]
 for s,e in zip(np.flatnonzero(ab==1),np.flatnonzero(ab==-1)):
    if e-s<20:continue
    if out and s-out[-1][1]<20:out[-1]=(out[-1][0],e)
    else:out.append((s,e))
 return out
def course(c):
 if len(c)<110:return 180.
 x,y=(c[-50:,:2].astype(float).mean(0)-c[:50,:2].astype(float).mean(0))
 return np.degrees(np.arctan2(x,-y))
def param(label):
 return np.array(list(PH[label].values()),float)
def plant(tag,case):
 a=model(tag)
 if case in ('slippery','mix','slick'):
    for g in ['floor','l_sole','r_sole']:a.geom(g).friction[0]=.45 if case=='slick' else .65
 if case in ('head','fabric','upper','battery','asym','left30','right30'):
    d=state(a)
    def extra(name,parts):
        i=a.body(name).id
        install(a,d,i,add([group(a,d,i)]+[(w,np.array(p),np.zeros((3,3))) for w,p in parts]))
    if case=='head':extra('head',[(.05,d.xipos[a.body('head').id])])
    if case in ('left30','right30'):extra('head',[(.03,[.105 if case=='left30' else -.105,-.01,.54])])
    if case=='upper':extra('torso',[(.10,[0,0,.369])])
    if case=='asym':extra('torso',[(.03,[.105,0,.34])])
    if case=='fabric':
        extra('head',[(.015,[0,-.095,.55])]);extra('torso',[(.025,[0,0,.24])])
        for side,v in zip('LR',[1,-1]):extra('arm_'+side,[(.005,[v*.13,0,.25])])
    if case=='battery':extra('torso',[(-.100,[0,.035,.335]),(.100,[0,.055,.335])])
    mj.mj_setConst(a,mj.MjData(a))
 return a
def clock(phase):return np.concatenate((np.cos(phase),np.sin(phase)),axis=-1)
def sim(code,pars,conditions,seconds,save=None,trace=False,challenge=None,targets=None,driver=None):
    scenario=[k[3] for k in conditions]
    conditions=[k[:3] for k in conditions]
    n=len(pars);p=np.array(pars);tags=[m for m,s,l in conditions]
    keys=[(tag,sc if sc in ('slippery','mix','slick','head','fabric','upper','battery','asym','left30','right30') else 'std') for tag,sc in zip(tags,scenario)]
    models=list(dict.fromkeys(keys));sel=[models.index(k) for k in keys]
    onboard=hasattr(driver,'onboard')
    e=driver.engine(code,models,sel) if onboard else Engine(code,[plant(*k) for k in models],sel)
    sc=np.array(scenario);cycles=sc=='cycle';restarts=cycles.any()
    turn=np.select([sc=='left',sc=='right'],[1.,-1.],0.)
    mu=np.select([np.isin(sc,['slippery','mix']),sc=='slick'],[1,2],0)
    voltage=np.where(np.isin(sc,['lowV','mix']),10.5,11.024);delay=np.where(sc=='lag',4,1);lag=(sc=='lag')
    push=np.where(sc=='push',4.,0.)
    e.par[:,2:4]=np.where(np.isin(sc,['weak','mix']),.90,1.)[:,None]
    loc=None if onboard else ['slow']*n
    targets=np.full(n,.4) if targets is None else np.array(targets)
    assert (not restarts or cycles.all()) and (not save or trace)
    lead=np.array([l for m,s,l in conditions])
    jitter=np.deg2rad([np.random.default_rng(s).uniform(-.65,.65,13) for m,s,l in conditions])
    e.reset(np.arange(n),sel,jitter)
    e.par[:,6]=delay;e.par[:,8]=voltage/11.024
    e.par[:,0:2]=p[:,3:5]
    kg=np.array([e.models[i].body_mass.sum() for i in sel])
    pred=actor()
    if driver:
        assert trace
        driver.start(e,conditions,pars)
        voltage=e.par[:,8].copy()*11.024
        if driver.policy is not None:pred=driver.policy
    steps=int(seconds*50)
    hist=np.zeros((steps,n,113),np.float32)
    pose=np.zeros((steps,n,11),np.float32)
    start_x=e.f[:,82].copy()
    xy=np.zeros(n);prev=None
    if loc is not None:
        loc=np.array(loc)
        remembered=start_x.copy();delivered=remembered.copy()
        noise=np.array([np.random.default_rng(700000+s).normal(0,.010,steps//5+1) for m,s,l in conditions])
    if save:movie=[]
    series=np.empty((steps,n,13),np.float32)
    if trace:dyn=[]
    if trace:
        accum=np.zeros((n,13,6));bounds=np.zeros(n);amps=np.zeros((n,4));torque_err=np.zeros(n)
        packs=cfg['packages'][code]
        imax=np.array([cfg["spec"][k][2] for k in packs])
        stall=np.array([cfg["spec"][k][1] for k in packs])
        idle=np.array([{'XL':.15,'XC':.06,'M210':.08,'M350':.08}[k] for k in packs])
    last=np.zeros((n,13))
    phase=(np.stack([lead,lead+1],1)*np.pi+np.pi)%(2*np.pi)-np.pi
    air=np.zeros((n,2))
    initial=e.read()
    ref=initial.yaw.copy()
    smooth=np.zeros(n)
    length=np.full(n,steps)
    alive=np.ones(n,bool)
    r=initial
    correction=np.zeros(n)
    for step in range(steps):
        u=np.minimum(1.,step*.02/getattr(driver,'start_s',.9))
        ramp=u*u*(3-2*u)
        if cycles.any():
            v=(step%500)*.02
            q=np.clip((v-6)/1.35,0,1)+np.zeros(n)
            if step>=500:q+=1-np.clip(v/getattr(driver,"restart_s",.9),0,1)
            if step%500==0:
                phase=(np.stack([lead,lead+1],1)*np.pi+np.pi)%(2*np.pi)-np.pi
                if step>0 and restarts:phase[:]=[0,-np.pi]
            ramp=np.where(cycles,ramp*(1-q*q*(3-2*q)),ramp)
        else:ramp=np.full(n,ramp)
        e.par[:,9]=push*np.where(lead==0,1,-1) if 225<=step<230 else 0.
        if onboard:
            diff,gyro,gravity,pos,vel,xx=driver.onboard(step,phase,ramp)
            xy=.92*xy+.08*xx
        else:
            sense=[r.yaw.copy(),r.gyro.copy(),r.gravity.copy(),r.joint_pos.copy(),r.joint_vel.copy(),e.f[:,82].copy()]
            if prev is None:prev=sense
            yaw,gyro,gravity,pos,vel,xx=[np.where(lag.reshape(n,*([1]*(u.ndim-1))),z,u) for z,u in zip(prev,sense)]
            if driver:yaw,gyro,gravity,pos,vel,xx=driver.measure(step,sense)
            prev=sense
            if loc is not None:
                if step%5==0:
                    delivered=remembered
                    remembered=xx.copy()+noise[:,step//5]
                    if driver:delivered=driver.location(delivered,remembered)
                xx=np.where(loc=='slow',delivered,np.where(loc=='off',start_x,xx))
            xy=.92*xy+.08*(xx-start_x)
            diff=yaw-ref-turn*np.radians(30)*np.clip((.02*step-3)/3,0,1)
        xy*=turn==0
        smooth=.9*smooth+.1*np.arctan2(np.sin(diff),np.cos(diff))
        target=p[:,0]*ramp
        if driver and hasattr(driver,'speed_profile'):target=driver.speed_profile(step,target)
        if challenge is not None:
            assert not onboard
            if step>=150 and step%25==0:
                observed=(hist[step-26,:,83]-hist[step-1,:,83])/.5
                correction=np.clip(correction+1.15*(challenge-observed),-.17,.43)
            target+=correction
        if p.shape[1]>29:
            ts=v if p.shape[1]>33 and cycles.any() else np.where(cycles & (step>=500),step*.02-10,step*.02)
            a=np.clip((ts-1.1)/1.3,0,1)
            target*=1-p[:,29]*(1-a*a*(3-2*a))
        cmd=np.stack([target,np.zeros(n),np.clip(-p[:,2]*smooth-p[:,22]*xy,-.32,.32)*np.where(cycles,ramp,1)],1)
        obs=np.concatenate([gyro,gravity,cmd,pos-e.home,vel,last,clock(np.where((np.linalg.norm(cmd,axis=1)>=.05)[:,None],phase,np.pi))],axis=1)
        previous=last
        last=pred(np.nan_to_num(obs).clip(-100,100))
        cs=np.cos(phase);sn=np.sin(phase)
        action=last.copy()
        for j,k in [(2,5),(3,8),(4,11),(5,14)]:
            idx=[j,j+6]
            adj=p[:,k,None]+p[:,k+1,None]*cs+p[:,k+2,None]*sn
            if j==2:adj+=p[:,21,None]*gyro[:,0,None]*np.array([1,-1])
            if j==3:adj+=-p[:,19,None]*vel[:,idx]+p[:,27,None]*np.cos(2*phase)+p[:,28,None]*np.sin(2*phase)
            if j==4:adj+=p[:,17,None]*np.cos(2*phase)+p[:,25,None]*np.sin(2*phase)
            if j==5:adj+=p[:,18,None]*np.sin(2*phase)-p[:,20,None]*vel[:,idx]+p[:,26,None]*np.cos(2*phase)
            action[:,idx]+=ramp[:,None]*adj
            if j in (3,5):
                action[:,idx]-=ramp[:,None]*p[:,23 if j==3 else 24,None]*(action[:,idx]+e.home[idx]-pos[:,idx])
        action[:,[1,7]]+=ramp[:,None]*(p[:,30,None]+p[:,31,None]*cs+p[:,32,None]*sn)
        action[:,[2,8]]+=ramp[:,None]*(p[:,33,None]*np.cos(2*phase)-p[:,35,None]*pos[:,[2,8]])
        action[:,[6,12]]+=ramp[:,None]*p[:,34,None]
        if driver and hasattr(driver,'blend'):
            action=last+(action-last)*driver.blend[:,None]
        if driver:driver.command(step,action)
        if onboard:
            driver.record(step,cmd,obs,last,action)
            h=e.advance(np.column_stack((action,pos,vel)),trace)
        else:
            if driver and hasattr(driver,'capture'):driver.capture(step,yaw,gyro,gravity,pos,vel,xx,phase,previous,ramp,cmd,obs,last,action,start_x,ref)
            h=e.advance(action,trace)
        if trace:
            t=e.unpack(h)
            if driver:driver.last=t
            if save:
                idx=list(save)
                dyn.append({k:t[k][idx].copy() for k in ('qpos','com','grf','gap','hit','rot','applied','raw','lower','upper','dq','q','target','slip','joint_wrench_anchor_axis')})
            raw=t['raw'];a=t['applied'];dv=t['dq']
            torque_err=np.maximum(torque_err,t['transmission_error'].max((1,2)))
            bounds=np.maximum(bounds,np.degrees(np.maximum(e.lim[:,0]-t['q'],t['q']-e.lim[:,1]).max((1,2))))
            if step>=150:
                for ii,item in enumerate([raw**2,a**2,dv**2,(t['target']-t['q'])**2,abs(raw-a)>1e-5,abs(raw-a)]):
                    accum[:,:,ii]+=item.mean(1)
            rail=(np.maximum(a*dv,0)/.65+(a*imax/stall)**2*11.1/imax)/voltage[:,None,None]+idle
            amps[:,0]+=rail.sum(2).mean(1)
            amps[:,1]=np.maximum(amps[:,1],rail.sum(2).max(1))
            amps[:,2]=np.maximum(amps[:,2],np.maximum(rail[:,:,1:7].sum(2),rail[:,:,7:].sum(2)).max(1))
            amps[:,3]+=((a*imax/stall)**2).sum(2).mean(1)
        r=e.read()
        series[step]=r.joint_pos
        hist[step]=e.f
        pose[step,:,10]=r.yaw-ref
        pose[step,:,0]=np.degrees(np.arccos(np.clip(-r.gravity[:,2],-1,1)))
        pose[step,:,1]=np.degrees(np.maximum(np.maximum(e.lim[:,0]-r.joint_pos,r.joint_pos-e.lim[:,1]),0).max(1))
        pose[step,:,2:4]=r.foot_vel[:,:,2]
        pose[step,:,4:6]=r.foot_pos[:,:,0]
        pose[step,:,6:8]=phase
        pose[step,:,8:10]=r.foot_pos[:,:,1]
        fail=(-r.gravity[:,2]<np.cos(np.pi/6))|(r.base_height<db['start'][2]-.08)|(abs(e.states[:,1+e.m.nq:]).max(1)>=100)|(~np.isfinite(e.states).all(1))
        if driver and driver.hook:driver.hook(step,alive,fail,r,phase,kg)
        length[alive&fail]=step+1
        alive&=~fail
        if not alive.any():break
        if fail.any():e.reset(np.flatnonzero(fail),e.select[fail])
        phase=(phase+2*np.pi*.02*p[:,1,None]+np.pi)%(2*np.pi)-np.pi
        
    output=[]
    if hasattr(driver,'track'):driver.track(hist,pose,kg,start_x,length)
    for i,(mass,seed,lead) in enumerate(conditions):
        ns=length[i]
        f=hist[:ns,i];k=pose[:ns,i]
        start=150 if ns>155 else 0
        com=f[:,82:85]
        gr=f[:,93:113].reshape(-1,2)/(kg[i]*9.81)
        contact=gr>=.05
        initial_imp=[];all_imp=[];impacts=[];down=[];stride=[]
        for side in [0,1]:
            ev=[(a,b) for a,b in events(contact[:,side]) if a>0]
            for a,b in ev:
                peak=gr[a:min(a+15,b),side].max()
                all_imp.append(peak)
                if a<1500:initial_imp.append(peak);continue
                if cycles[i] and not (a<3000 or a>=6500):continue
                impacts.append(peak)
                down.append(-k[max(0,a//10-2),2+side])
            stride.extend([k[(a+b)//20,8+side]-k[(c+d)//20,8+side] for (a,b),(c,d) in zip(ev,ev[1:])])
        impact=np.percentile(impacts,95) if impacts else np.nan
        speed=-(com[-1,1]-com[start,1])/max(.02,.02*(ns-start-1))
        if cycles[i] and ns>655:speed=-(com[299,1]-com[150,1]+com[-1,1]-com[650,1])/(.02*(149+ns-651))
        sat=100*f[start:,13:26].mean(0)
        gap=f[:,80].min()*1000
        hit=f[:,81].max()
        rom=k[:,1].max()
        tilt=np.sqrt(np.mean(k[start:,0]**2))
        lateral=abs(com[-1,0]-com[0,0])
        row=dict(code=code,model=mass,seed=seed,lead=lead,duration=ns*.02,
            complete=int(alive[i]),speed=float(speed) if ns>155 else np.nan,impact=impact,landings=len(impacts),
            gap_mm=gap,hit_N=hit,rom_deg=rom,tilt_deg=tilt,lat_m=lateral,hp=max(sat[3],sat[9]),knee=max(sat[4],sat[10]),
            ap=max(sat[5],sat[11]),hr=max(sat[2],sat[8]),max_sat=max(sat),down_ms=np.mean(down) if down else np.nan,
            stride_m=np.median(stride) if stride else np.nan,com_z_mm=1000*np.ptp(com[start:,2]),
            com_x_mm=1000*np.std(com[start:,0]-np.linspace(com[start,0],com[-1,0],ns-start)),
            work_W=f[:,26:39].sum()/(ns*.02),kg=kg[i])
        row.update(scenario=scenario[i],V=voltage[i],mu=[1,.65,.45][int(mu[i])],delay_ms=int(2*delay[i]+lag[i]*20),
            start_peak=max(initial_imp,default=np.nan),whole_p95=np.percentile(all_imp,95) if all_imp else np.nan,
            peak=max(all_imp,default=np.nan),lat_max=np.max(abs(com[:,0]-start_x[i])),tilt_max=k[:,0].max(),
            stop_drift=np.nan,stop_speed=np.nan,restart_speed=np.nan,slowest_3s=np.nan)
        if cycles[i] and ns>655:
            row.update(stop_drift=np.linalg.norm(com[499,:2]-com[400,:2]),stop_speed=np.linalg.norm(com[499,:2]-com[450,:2])/.98,restart_speed=-(com[-1,1]-com[650,1])/((ns-651)*.02))
        if ns>=301:row['slowest_3s']=np.min((com[150:-150,1]-com[300:,1])/3)
        if trace:
            row['rom_deg']=bounds[i] if alive[i] else max(rom,bounds[i])
            if alive[i]:
                z=accum[i]/(steps-150)
                row.update(amps=amps[i,0]/steps,peak_A=amps[i,1],leg_A=amps[i,2],heat=amps[i,3]/steps,power=amps[i,0]/steps*voltage[i],
                    rms_deg=np.degrees(np.sqrt(z[:,3])).mean(),transmission=torque_err[i])
                for name,idx in [('hip',3),('ankle',5)]:
                    v=z[[idx,idx+6]]
                    row[name+'_rms_deg']=np.degrees(np.sqrt(v[:,3])).mean()
                    row[name+'_req_Nm']=np.sqrt(v[:,0]).mean()
                    row[name+'_out_Nm']=np.sqrt(v[:,1]).mean()
                    row[name+'_short_Nm']=v[:,5].mean()
        # pelvis transverse coordinates from joint axes (outward positive, mm)
        a=series[start:ns,i]
        yaw=a[:,[1,7]];roll=a[:,[2,8]];pitch=a[:,[3,9]];bend=a[:,[4,10]]
        def transverse(z,y):return 52.5+np.cos(yaw)*np.sin(roll)*z-np.sin(yaw)*y
        kx=transverse(-24-77.5*np.cos(pitch),-16.8+77.5*np.sin(pitch))
        ax=transverse(-24-77.5*np.cos(pitch)-70.5*np.cos(pitch+bend),-16.8+77.5*np.sin(pitch)+70.5*np.sin(pitch+bend))
        medial=52.5+(ax-52.5)*.58-kx
        row.update(knee_p05=np.percentile(kx.sum(1),5),knee_mean=kx.sum(1).mean(),inward95=np.percentile(medial,95),
            roll_rms=np.sqrt(np.mean(np.degrees(roll)**2)),yaw_rms=np.sqrt(np.mean(np.degrees(yaw)**2)),
            flex=np.degrees(bend).mean(),acc=np.sqrt(np.mean(np.diff(a,n=2,axis=0)**2))*2500 if len(a)>2 else np.nan,
            osc_mm=1000*np.std(com[start:,0]-np.linspace(com[start,0],com[-1,0],ns-start)))
        if save and i in save:
            j=list(save).index(i)
            np.savez_compressed(T/(save[i]+'.npz'),**{k:np.concatenate([v[k][j] for v in dyn[:ns]]) for k in dyn[0]},
                pose50=k,com50=com,params=p[i],tag=mass,seed=seed,lead=lead,trial=save[i],scenario=scenario[i])
        row['geom']=int(gap>=-.05 and hit<=.1 and row['rom_deg']<=2)
        row['safety']=int(alive[i] and row['geom'] and impact<=1.8 and row['whole_p95']<=1.8 and len(impacts)>=seconds)
        row['route']=int(row['safety'] and row['lat_max']<=.10 and tilt<=12 and row['tilt_max']<=20)
        row['reserve']=int(row['max_sat']<=20)
        row['goal']=int(row['route'] and row['reserve'] and .39<=speed<=.41)
        if restarts:
            for j,ofs in enumerate([0,500,1000,1500]):
                row['v'+str(j)]=(com[ofs+150,1]-com[ofs+299,1])/2.98 if ns>=ofs+300 else np.nan
                row['sat'+str(j)]=100*f[ofs+150:ofs+300,13:26].mean(0).max() if ns>=ofs+300 else np.nan
                if j<3:row['stop'+str(j)]=np.linalg.norm(com[ofs+499,:2]-com[ofs+400,:2]) if ns>=ofs+500 else np.nan
            row['stop_ok']=int(row['complete'] and row['geom'] and row['whole_p95']<=1.8 and row['lat_max']<=.1 and row['tilt_max']<=20 and tilt<=12 and all(row['stop'+str(j)]<=.03 for j in range(3)))
            row['strict']=int(row['stop_ok'] and all(.39<=row['v'+str(j)]<=.41 and row['sat'+str(j)]<=20 for j in range(4)))
        cr=course(com[150:])
        endyaw=np.degrees(np.angle(np.exp(1j*k[-50:,10]).mean()))
        target=targets[i]
        row.update(course=cr,yaw_end=endyaw,requested=target,ctrl_cmd=p[i,0],Hz=p[i,1],ds_pct=100*f[start:,85].mean(),
                   air_pct=100*f[start:,91].mean(),guard_pct=100*np.mean(f[:,92]>0),err=speed-target if alive[i] else np.nan,
                   actual=speed if alive[i] else np.nan,passed=int(row['route'] and row['reserve'] and abs(cr)<=5 and abs(speed-target)<=.02),
                   strict_band=int(row['route'] and row['reserve'] and abs(cr)<=5 and abs(speed-target)<=.01))
        if restarts:
            for j,ofs in enumerate([0,500,1000,1500]):row['dir'+str(j)]=course(com[ofs+150:ofs+300]) if ns>=ofs+300 else np.nan
            row['actual']=np.mean([row['v'+str(j)]for j in range(4)])
            row['err']=row['actual']-target
            for col,tol in [('passed',.02),('strict_band',.01)]:
                row[col]=int(row['stop_ok'] and all(abs(row['v'+str(j)]-target)<=tol and row['sat'+str(j)]<=20 and abs(row['dir'+str(j)])<=5 for j in range(4)))
        if turn[i]:
            row['passed']=int(alive[i] and abs(endyaw-30*turn[i])<=10)
            row['strict_band']=row['actual']=row['err']=np.nan
        row['goal_legacy']=row.pop('goal')
        if driver:row['delay_ms']=float(driver.cmd[i])
        output.append(row)
    return output
