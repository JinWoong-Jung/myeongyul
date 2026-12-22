"""Replay only. Keep the two physical simulations, sensor seeds, estimate, and 6A stepping unmodified.
Compare inference with native batch 2 versus the same two rows repeated to a 30-row batch.
Write only Checks/Replay, never pool these repeats with main or load records.
"""
import experiment
from study import *
from pathlib import Path
from common import sha
OUT=R/'Checks/Replay'
class WidthStudy(Study):
    def start(self,*args):
        super().start(*args)
        self.first=None
        self.maxdiff=0.
        self.at0=0.
        self.count=0
        self.inference=actor()
        self.policy=self.forwards
    def forwards(self,obs):
        assert obs.shape==(2,52)
        narrow=self.inference(obs)
        wide=self.inference(np.tile(obs,(15,1)))[:2]
        delta=float(abs(wide-narrow).max())
        if self.count==0:self.at0=delta
        if delta>0 and self.first is None:self.first=self.count
        self.maxdiff=max(self.maxdiff,delta)
        self.count+=1
        return wide if self.section=='width30' else narrow
def run():
    OUT.mkdir(exist_ok=True)
    (OUT/'traces').mkdir(exist_ok=True)
    original=experiment.L
    data=[];results=[]
    try:
        experiment.L=OUT
        for name in ['width2','width30']:
            cases=[('M3',61003,lead,'cycle') for lead in (0,1)]
            ctl=WidthStudy(name,'nominal',['F3']*2,cases,36)
            rr=sim('B',[opt['p']]*2,cases,36,None,True,targets=[.40]*2,driver=ctl)
            for i,row in enumerate(rr):
                ctl.score(i,row,False)
                key=row['id'];src=OUT/'traces'/(key+'.npz')
                row['trace']=src.relative_to(R).as_posix()
                row['cohort']='diagnostic_replay_only'
                results.append(row)
                matched={}
                with np.load(src) as z:
                    for base in ['main0','loads']:
                        other=original/'traces'/(key.replace(name,base,1)+'.npz')
                        with np.load(other) as q:
                            matched[base+'_max_qpos']=float(abs(q['pose']-z['pose']).max())
                            matched[base+'_max_COM_mm']=float(abs(q['com']-z['com']).max())*1000
                            matched[base+'_trace_fields_identical']=sum(np.array_equal(q[k],z[k]) for k in q.files)
                            matched[base+'_trace_fields']=len(q.files)
                data.append(dict(id=key,seed=row['seed'],lead=row['lead'],plant_batch=2,actor_batch=name[5:],
                     passed=row['passed'],max_lateral_mm=row['lat_max']*1000,
                     max_actor_diff_same_obs=ctl.maxdiff,actor_delta_tick0=ctl.at0,first_unequal_tick=ctl.first,
                     sha256=sha(src),**matched))
                print(data[-1],flush=True)
    finally:experiment.L=original
    write(OUT/'Diagnostic_Register.csv',results)
    write(OUT/'Width.csv',data)
if __name__=='__main__':run()
