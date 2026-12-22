"""Same trials and 6A control. Use unpadded one-row TorchScript inference as a deployment diagnostic."""
import experiment
from study import *
from results import qualified,summary as aggregate,group
from common import sha
OUT=R/'Checks'/'Single'
class Single(Study):
    def start(self,*args):
        super().start(*args)
        infer=actor()
        self.policy=lambda obs:np.vstack([infer(obs[j:j+1]) for j in range(len(obs))])
def run():
    OUT.mkdir(exist_ok=True)
    (OUT/'traces').mkdir(exist_ok=True)
    original=experiment.L
    mains={ (x['scenario'],x['requested'],x['seed'],x['lead']):x for x in read(R/'Experiment_Register.csv') if x['cohort']=='main' and x['model']=='M3' }
    allrows=[];pairs=[]
    try:
        experiment.L=OUT
        for scene in ['cycle','std']:
            for v in [.40,.35]:
                path=OUT/('single_%s_%d.csv'%(scene,round(100*v)))
                if not path.exists():
                    rr=batch('single',['M3'],scene,v,[61003,61031,61057,62011,62027,62039,62057,62071],driver=Single)
                    for row in rr:
                        row['trace']=(OUT/'traces'/(row['id']+'.npz')).relative_to(R).as_posix()
                        row['cohort']='single_inference_only'
                        row['actor_batch']=1
                    write(path,rr)
                for r in read(path):
                    r['failure']=qualified(r);allrows.append(r)
                    b=mains[r['scenario'],r['requested'],r['seed'],r['lead']]
                    pairs.append(dict(id=r['id'],ref=b['id'],main_pass=b['passed'],single_pass=r['passed'],primary_actor_batch=b['batch'],single_actor_batch=1,sha256=sha(R/r['trace']),main_lat_mm=float(b['lat_max'])*1000,single_lat_mm=float(r['lat_max'])*1000,reason=r['failure']))
    finally:experiment.L=original
    write(OUT/'Diagnostic_Register.csv',allrows)
    write(OUT/'Pairs.csv',pairs)
    stats=[]
    for (scene,v),rs in group(allrows,['scenario','requested']).items():
        s=aggregate(rs)
        associated=[p for p in pairs if p['id'] in [r['id'] for r in rs]]
        s.update(lost=sum(p['main_pass']=='1' and p['single_pass']=='0' for p in associated),gained=sum(p['main_pass']=='0' and p['single_pass']=='1' for p in associated))
        stats.append(dict(scenario=scene,requested=v,**s))
        print(scene,v,s['passed'],s['complete'],s['lost'],s['gained'],s['failures'],flush=True)
    write(OUT/'Comparison.csv',stats)
if __name__=='__main__':run()
