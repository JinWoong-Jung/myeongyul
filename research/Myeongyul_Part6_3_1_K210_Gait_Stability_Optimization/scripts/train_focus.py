"""Seeded, resumable 100 x 25 PPO; saved steps count new environment transitions."""
import argparse
import csv
import dataclasses
import time
from common631 import *
from engine import train, ppo
from focus_env import FocusEnv

N,T=100,25
MILESTONES={250000,500000,750000,1000000}
def milestone(n):
    return n in MILESTONES or (n>1000000 and n%500000==0)
def atomic_torch(path,state):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(".pending");torch.save(state,tmp);tmp.replace(path)
def learner(start,seed):
    if start=="old0":
        l=train.load(ORIGINAL,seed_offset=seed).learner
    else:
        state=torch.load(path_for(start),map_location="cpu",weights_only=False)
        l=ppo.Learner(ppo.PPOConfig(**state["ppo"]),seed=seed);l.load_state(state)
    l.config=dataclasses.replace(l.config,unroll=T,epochs=2,minibatches=4,entropy_cost=.001,desired_kl=.004,learning_rate=1.5e-5)
    l.optimizer.state.clear()
    for group in l.optimizer.param_groups:group["lr"]=1.5e-5
    l._generator.manual_seed(seed)
    return l
def run(run_id,recipe,start,seed,budget,threads=8,recovery=False):
    # Only one supervisor may update a run's weights, resume point and training log.
    with local_lock(run_id):return _train(run_id,recipe,start,seed,budget,threads,recovery)
def _train(run_id,recipe,start,seed,budget,threads=8,recovery=False):
    if budget%(N*T):raise ValueError("Budget must be a rollout multiple")
    logs=ROOT/"training_logs"/(run_id+".csv")
    resume=TMP/"resume"/(run_id+".pt")
    env=FocusEnv(recipe,start,seed,N,threads,recovery)
    l=learner(start,seed)
    obs=env.obs();seconds=0.;update=0
    if resume.is_file():
        state=torch.load(resume,map_location="cpu",weights_only=False)
        if (recipe,start,seed)!=(state["recipe"],state["start"],state["seed"]):raise ValueError("Resume configuration mismatch")
        l.load_state(state);l._generator.set_state(state["generator"])
        env.done=state["new_transitions"];env.restore(state["environment"]);obs=state["obs"];seconds=state["elapsed_s"];update=state["updates"]
        if logs.exists():
            all_rows=rows(logs);kept=[r for r in all_rows if int(r["transitions"])<=env.done]
            if len(kept)!=len(all_rows):write(logs,kept)
    start_hash=digest(path_for(start))
    while env.done<budget:
        tic=time.perf_counter();buf=[[] for _ in range(7)];stats=[]
        for _ in range(T):
            a,c=obs;action,raw,lp=l.act(a)
            reward,term,trunc,stat=env.step(action);stats.append(stat)
            for field,x in zip(buf,(l.tensor(a),l.tensor(c),raw,lp,l.tensor(reward),l.tensor(term),l.tensor(trunc))):field.append(x)
            obs=env.obs()
        buf[1].append(l.tensor(obs[1]));loss=l.update(ppo.Batch(*(torch.stack(field) for field in buf)))
        for group in l.optimizer.param_groups:group["lr"]=np.clip(group["lr"],6e-6,2.5e-5)
        update+=1;env.done+=N*T;seconds+=time.perf_counter()-tic
        log=dict(run_id=run_id,recipe=recipe,start=start,start_sha256=start_hash,seed=seed,transitions=env.done,update=update,elapsed_s=seconds,stage=env.stage,**loss)
        for k in stats[0]:
            values=[r[k] for r in stats]
            log[k]=sum(values) if k in ("episodes","falls","finished_length_sum") else np.mean(values)
        with logs.open("a",newline="",encoding="utf-8") as dest:
            w=csv.DictWriter(dest,fieldnames=list(log))
            if dest.tell()==0:w.writeheader()
            w.writerow(log)
        if env.done%100000==0 or milestone(env.done) or env.done==budget:
            state={**l.state(),"recipe":recipe,"start":start,"seed":seed,"new_transitions":env.done,"updates":update,
                   "old_k210_transitions":0 if start=="old0" else 250000 if start=="old250" else None,
                   "run_id":run_id,"ppo":dataclasses.asdict(l.config),"environment":env.snapshot(),"obs":obs,
                   "generator":l._generator.get_state(),"elapsed_s":seconds,"start_sha256":start_hash}
            atomic_torch(resume,state)
            if milestone(env.done) or env.done==budget:
                label=f"{run_id}_{env.done//1000}k"
                atomic_torch(TMP/"archive"/(label+".pt"),state)
                print(label,round(seconds,2),"seconds",flush=True)
    return seconds
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("run_id");p.add_argument("recipe");p.add_argument("start");p.add_argument("seed",type=int);p.add_argument("budget",type=int)
    p.add_argument("--threads",type=int,default=8);p.add_argument("--recovery",action="store_true");a=p.parse_args()
    run(a.run_id,a.recipe,a.start,a.seed,a.budget,a.threads,a.recovery)
