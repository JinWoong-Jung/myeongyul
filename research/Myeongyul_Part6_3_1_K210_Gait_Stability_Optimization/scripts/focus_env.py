"""K210 PPO reward/command adaptations; the original Part 6.3 study.py is retained verbatim."""
import json
import numpy as np
import study
from study import Experiment, SCALE, observation, rewards, fallen, home, HORIZON
from common631 import ROOT, read_calibration

class FocusEnv(Experiment):
    def __init__(self, recipe, start, seed, n=100, threads=8, recovery=False):
        self.recipe=recipe;self.start=start;self.recovery=recovery;self.capture_terms=False
        self.old_load=np.zeros((n,2));self.goal_grid=np.array([0,.05,.10,.15,.20])
        prior="0" if start=="old0" else "250000"
        cmd=json.loads((ROOT/"evidence/prior"/f"commands_K210_{prior}.json").read_text())
        self.internal_grid=np.array([0]+[cmd[str(v)] for v in [.05,.1,.15,.2]])
        if recovery:
            fitted=ROOT/"configs/calibration"/(start+".json")
            if fitted.is_file():self.internal_grid=np.array(read_calibration(fitted)["mapping"])
        study.SEED=seed
        super().__init__("K210",n,threads)
    @property
    def stage(self):
        return 0 if self.done<250000 else 1 if self.done<750000 else 2
    def reset(self,rows):
        super().reset(rows)
        if len(rows):
            self.old_load[rows]=.5
            if self.recovery:
                self.push[rows]=self.rng.choice([-1.,1.],len(rows))*self.rng.uniform(2.,min(12.,5.+self.done/60000),len(rows))
                stop=self.rng.random(len(rows))<.50
                self.switch[rows]=np.where(stop,self.push_at[rows]+self.rng.integers(4,14,len(rows)),self.switch[rows])
    def obs(self):
        u=np.clip(self.counter/45,0,1);up=u*u*(3-2*u)
        down=1-np.clip((self.counter-self.switch)/30,0,1)
        self.target_now=self.target*up*down
        self.cmd[:,0]=self.target_now*SCALE[self.pack] if self.recipe=='R0' else np.interp(self.target_now,self.goal_grid,self.internal_grid);self.cmd[:,2]=self.turn*up*down
        ph=np.where((np.linalg.norm(self.cmd,axis=1)>=.05)[:,None],self.phase,np.pi)
        self.ph=ph
        a,c=observation(self.e,self.e.read(),self.cmd,self.last,ph,self.air,None)
        if self.stage:
            noise=self.rng.uniform(-1,1,a.shape);noise[:,6:9]=0;noise[:,35:]=0
            a+=noise*np.r_[[.035]*3,[.009]*3,[0]*3,[.005]*13,[.16]*13,[0]*17]*self.stage/2
        use=self.lag&(self.counter>0);old=self.prev_obs.copy();self.prev_obs=a.copy();a[use]=old[use];c[:,:52]=a
        return a,c
    def step(self,action):
        e=self.e;pushing=(self.counter>=self.push_at)&(self.counter<self.push_at+4);e.par[:,9]=self.push*pushing
        before=e.read(); pre_v=before.foot_vel[:,:,2].copy(); pre_z=before.foot_pos[:,:,2].copy()
        e.advance(action)
        r=e.read();first=(self.air>0)&(r.contact|self.contact);self.air+=.02;self.peak=np.maximum(self.peak,r.foot_pos[...,2]);f=e.f
        load=r.foot_force/np.maximum(r.foot_force.sum(1,keepdims=True),1.e-9)
        util=np.minimum(1,np.abs(f[:,52:65])/np.maximum(.05,e.hold))
        sig=rewards.Signals(self.cmd,r.linvel,r.gyro,r.gravity,r.joint_pos,r.joint_vel,e.mem[:,13:26],f[:,52:65],util,
                            action,self.last,r.foot_pos,r.foot_vel,r.foot_up,r.corner_z,r.contact,first,self.air,self.peak,self.ph,load,r.feet_lateral,r.sole_gap<.01)
        base=rewards.terms(sig,self.k);classic=rewards.total(base,.02)
        actual=(self.old_y-f[:,83])/.02;self.smoothed=.92*self.smoothed+.08*actual
        self.old_y=f[:,83].copy();self.since+=.02;self.since[r.contact&~self.contact]=0.
        contacts=r.foot_force>.05*self.bw[e.select,None];sat=f[:,13:26]
        err=self.smoothed-self.target_now;bad=fallen(e,r)
        terms={"team":.22*classic,"speed":.02*3.5*np.exp(-(err/.065)**2),
               "progress":.02*.8*np.clip(self.smoothed/.2,-1,1)*(self.target_now>.025),
               "upright":.02*.6*(-r.gravity[:,2]),"balance":-.02*(2*(r.gravity[:,:2]**2).sum(1)+1.5*np.maximum(0,home[2]-.025-r.base_height)),
               "landing":-.02*.28*np.maximum(0,f[:,78:80].max(1)/self.bw[e.select]-1.8),
               "knee_extension":-.02*.075*(np.clip(-r.joint_vel[:,[4,10]],0,12)*(self.since<.12)*contacts).sum(1),
               "saturation":-.02*.42*sat[:,[2,3,4,5,6,8,9,10,11,12]].mean(1),
               "cad":-.02*.45*np.clip((.010-f[:,80])/.010,0,2),
               "flight":-.02*.20*~contacts.any(1),"energy":-.014*f[:,26:39].sum(1),
               "fall":-.85*bad}
        if self.recipe!='R0':
            old_track=base["tracking_lin_vel"]*rewards.ALL_WEIGHTS["tracking_lin_vel"]*.02
            terms["team"]=.22*(classic-old_track)
            terms["speed"]=.02*5.0*np.exp(-(err/.052)**2)
            terms["progress"]=.02*.35*np.clip(np.minimum(self.smoothed,self.target_now)/.2,-1,1)*(self.target_now>.025)
            moving=self.target_now>.035
            near=np.clip(1-np.abs(err)/.10,0,1)*moving
            BW=self.bw[e.select]
            if self.recipe in ("R2","R4"):
                # Reward real substep load on both feet near exchange, only during progressing gait.
                exchange=.25+.75*np.exp(-(np.sin(self.ph[:,0])/.50)**2)
                terms["dual_load"]=.02*5.0*near*exchange*(.55*f[:,85]+.45*f[:,86]/.25)
                terms["landing"]=(-.02*1.55*np.maximum(0,np.max(f[:,78:80],axis=1)/BW-1.65))*moving
                descending=np.maximum(-pre_v-.09,0)*((pre_z<.030)&(~self.contact))
                terms["approach"]=-.02*2.1*descending.sum(1)*moving
                terms["transfer_rate"]=-.02*.30*np.maximum(0,(np.abs(load-self.old_load)).max(1)-.38)*moving
                terms["foot_drag"]=-.02*.40*near*np.sum((np.linalg.norm(r.foot_vel[:,:,:2],axis=2)*contacts),axis=1)
            if self.recipe in ("R3","R4"):
                terms["hip_demand"]=-.02*(1.10*np.max(f[:,87:89],axis=1)+.65*np.max(sat[:,[2,8]],axis=1))
                terms["knee_ankle"]=-.02*(.45*np.max(f[:,89:91],axis=1)+.50*np.max(sat[:,[4,5,10,11]],axis=1))
                stance_x=(load*r.foot_pos[:,:,0]).sum(1)
                terms["lateral_arm"]=-.02*.30*np.clip(np.abs(f[:,82]-stance_x)/.06,0,2)*moving*contacts.any(1)
                terms["hip_slew"]=-.02*.18*((action[:,[2,8]]-self.last[:,[2,8]])**2).mean(1)
            self.old_load[:]=load
        reward=sum(terms.values())
        if self.capture_terms:
            self.last_components={k:v.copy() for k,v in terms.items()}
            self.last_support=(contacts[:,0].astype(int)+2*contacts[:,1]).copy()
            self.last_team_components={k:(v*rewards.ALL_WEIGHTS.get(k,0.)*.02) for k,v in base.items()}
        self.contact=r.contact.copy();self.air*=~r.contact;self.peak*=~r.contact
        self.last=action.copy();self.phase=(self.phase+2*np.pi*.02*self.freq[:,None]+np.pi)%(2*np.pi)-np.pi;self.counter+=1
        trunc=(self.counter>=HORIZON)&~bad;done=bad|trunc
        stats={**{k:float(v.mean()) for k,v in terms.items()},"old_reward":float(classic.mean()),"reward":float(reward.mean()),
               "forward_m_s":float(actual.mean()),"speed_error_abs":float(np.abs(err).mean()),"falls":int(bad.sum()),
               "episodes":int(done.sum()),"finished_length_sum":int(self.counter[done].sum()),
               "cad_min_mm":float(f[:,80].min()*1000),"sat_share":float(sat.mean())}
        if self.method=="B":stats.update({"original_"+k:float(np.mean(v)*rewards.ALL_WEIGHTS[k]*.02) for k,v in base.items()})
        self.reset(np.flatnonzero(done))
        return np.nan_to_num(reward).clip(-10,10),bad,trunc,stats
