"""Independent paired trajectories, pre-registered checkpoint selection and 500 Hz evidence."""
import argparse,csv,functools,json,time,hashlib,dataclasses, warnings
from engine import *
from metrics import metrics
from model62 import writecsv
warnings.filterwarnings("ignore",message="Mean of empty slice")
PROTO=json.loads((ROOT/"evidence/prior/protocol.json").read_text())
CACHE=TMP/"evaluation";CACHE.mkdir(exist_ok=True)
@functools.lru_cache(80)
def physical(pack,mass,cond,seed):
    model_cond={"compound":"harsh","inertial":"mild","friction":"low_mu"}.get(cond,"nominal")
    return model(dict(pack=pack,mass=mass,condition=model_cond,seed=seed,pose="sole_soft" if cond=="sole" else "stock"))
def scenario(split):
    if split=="validation":
        grid=[("straight",.2,"rep","nominal"),("straight",.2,"max","nominal"),("straight",.10,"rep","nominal"),("stop",.2,"rep","nominal"),("stand",0.,"rep","nominal")]
    elif split=="ablation":
        grid=[("straight",.2,"rep","nominal"),("stop",.2,"rep","nominal")]
    elif split=="before":
        grid=[("straight",.2,"rep","nominal"),("stop",.2,"rep","nominal"),("small",.2,"rep","nominal"),("large",.2,"rep","nominal")]
    else:
        grid=[("straight" if g else "stand",g,m,"nominal") for m in ("min","rep","max") for g in (0.,.05,.10,.15,.2)]
        grid += [(s,.2,"rep","nominal") for s in ("stop","small","large","watch")]+[("turn_left",.1,"rep","nominal"),("turn_right",.1,"rep","nominal")]
        grid += [("straight",.2,"rep",k) for k in ("inertial","friction","sag","caps","delay","legacy","sole","compound")]
        grid += [("large",.2,"max","compound"),("small",.2,"min","nominal")]
    return [dict(scene=s,goal=g,mass=m,cond=c,lead=l,seed=seed) for s,g,m,c in grid for seed in (PROTO["selection_seeds"] if split in ("validation","ablation") else PROTO["final_seeds"]) for l in (0,1)]
def identity(c):
    k="_".join(map(str,[c["split"],c["pack"],c["method"],c["step"],c["scene"],int(round(c["goal"]*100)),c["mass"],c["cond"],c["seed"],c["lead"]]))
    return k+("_cmd"+format(c["internal_override"],".5f") if "internal_override" in c else "")
def valid_record(k):return (CACHE/(k+".json")).is_file()
def freeze_trace(c):
    return c["split"] in ("before","final") and c["seed"]==PROTO["final_seeds"][0] and (
        (c["goal"]==.2 and c["cond"]=="nominal" and c["scene"] in ("straight","small","large","stop")) or
        (c["lead"]==0 and c["cond"]=="compound" and c["scene"] in ("straight","large")))
def batch(cases,predict,force_save=False):
    n=len(cases);pack=cases[0]["pack"];models=[];selection=[]
    for c in cases:
        mo=physical(pack,c["mass"],c["cond"],c["seed"])
        if mo not in models:models.append(mo)
        selection.append(models.index(mo))
    e=Engine(pack,models,selection,threads=min(n,5))
    jitter=[];previous=np.zeros((n,52));air=np.zeros((n,2));last=np.zeros((n,13))
    detect=np.full(n,np.nan);count=np.zeros(n,int);alive=np.ones(n,bool);complete=np.ones(n,bool)
    phase=(np.array([[c["lead"],c["lead"]+1] for c in cases])*np.pi+np.pi)%(2*np.pi)-np.pi
    goal=np.array([c["goal"] for c in cases]);turn=np.array([{"turn_left":.32,"turn_right":-.32}.get(c["scene"],0) for c in cases])
    finite_stop=np.array([c["scene"]=="stop" for c in cases]);monitor=np.array([c["scene"] in ("large","watch") for c in cases])
    amp=np.array([{"small":4.,"large":12.}.get(c["scene"],0) for c in cases])
    direction=[];delayed=[]
    for i,c in enumerate(cases):
        rng=np.random.default_rng(c["seed"]);cond=c["cond"];delta=.05 if cond not in ("compound","inertial") else 1.5
        jitter.append(np.radians(rng.uniform(-delta,delta,13)))
        angle=rng.uniform(-.18,.18);direction.append([np.cos(angle)*(1 if c["lead"]==0 else -1),np.sin(angle)])
        c["kg"]=models[selection[i]].body_mass.sum();c["voltage"]=10.5 if cond in ("sag","compound") else 11.024
        p=e.par[i];p[8]=c["voltage"]/11.024
        if cond=="caps":p[2:5]=[.85,.9,.85]
        if cond=="compound":p[:7]=[.91,1.08,.75,.85,.8,np.radians(2),5]
        if cond=="delay":p[6]=4
        if cond=="legacy":p[7]=1.
        delayed.append(cond in ("delay","compound"))
    e.reset(np.arange(n),selection,np.array(jitter))
    direction=np.asarray(direction);delayed=np.array(delayed)
    # Store the minimal raw arrays during the episode, retaining subsample ordering.
    traces=np.empty((n,10000,e.width),np.float32);modes=np.zeros((n,1000),np.int8)
    for tick in range(1000):
        t=tick*.02;r=e.read()
        if t>=1:
            alert=(np.degrees(np.arccos(np.clip(-r.gravity[:,2],-1,1)))>14)|(np.linalg.norm(r.gyro[:,:2],axis=1)>4.6)
            new=monitor&alert&~np.isfinite(detect)&alive;detect[new]=t
        stop_time=np.where(finite_stop,6.,np.where(np.isfinite(detect),detect,1e5))
        ramp=min(1.,t/.9);amp_cmd=(ramp*ramp*(3-2*ramp))*(1-np.clip((t-stop_time)/.60,0,1))
        fwd=np.array([c.get("internal_override",c["goal"]*SCALE[pack]) for c in cases]);cmd=np.stack([fwd*amp_cmd,np.zeros(n),turn*amp_cmd],1)
        modes[:,tick]=np.where(t>=stop_time+.60,2,np.where(t>=stop_time,1,0))
        obs,_=observation(e,r,cmd,last,np.where((np.linalg.norm(cmd,axis=1)>=.05)[:,None],phase,np.pi),air)
        old=previous;previous=obs.copy()
        if tick:obs[delayed]=old[delayed]
        last=predict(obs);e.par[:,9:11]=amp[:,None]*direction*(4.0<=t<4.08)
        traces[:,tick*10:(tick+1)*10]=e.advance(last,True)
        count[alive]+=10
        after=e.read();fail=fallen_now(e,after)
        complete[alive&fail]=False;alive&=~fail
        if not np.any(alive):break
        if np.any(fail):e.reset(np.flatnonzero(fail),e.select[fail])
        phase=(phase+2*np.pi*.02*1.5+np.pi)%(2*np.pi)-np.pi;air=(air+.02)*~after.contact
    for i,c in enumerate(cases):
        h=e.unpack(traces[i,:count[i]])
        k=identity(c);c["case_id"]=k
        row,stat,loads,elec=metrics(e,h,c,modes[i],detect[i],complete[i])
        record={"episode":row,"joints":stat,"loads":loads,"power":elec}
        wanted=(k in force_save if isinstance(force_save,set) else force_save)
        if freeze_trace(c) or wanted:
            d=h.copy();sensor=d.pop("sensor")
            sensor_fields={s:sensor[:,e.layout.sensor[s]].copy() for s in ["gyro","l_pos","r_pos","l_linvel","r_linvel","l_floor_force","r_floor_force"]}
            d.update(sensor_fields);d["mode"]=np.repeat(modes[i,:count[i]//10],10);d["info"]=json.dumps(c)
            file=(ROOT/"handoff"/"matched_speed_500Hz" if c["split"]=="calibrated" else ROOT/"handoff"/"wrench_500Hz" if c["split"]=="final" else ROOT/"data"/"baseline_500Hz")
            file.mkdir(exist_ok=True)
            np.savez_compressed(file/(k+".npz"),**d)
        if isinstance(force_save,set):
            old=json.loads((CACHE/(k+".json")).read_text())["episode"]
            if int(old["complete"])!=int(row["complete"]) or abs(old["duration_s"]-row["duration_s"])>.0201:raise ValueError("Replay termination mismatch: "+k)
            if np.isfinite(old["speed_m_s"]) and abs(old["speed_m_s"]-row["speed_m_s"])>.0005:raise ValueError("Replay speed mismatch: "+k)
            continue
        out=CACHE/(k+".json");tmp=out.with_suffix(".tmp")
        tmp.write_text(json.dumps(record,default=lambda x:x.item()),encoding="utf-8");tmp.replace(out)
def fallen_now(e,r):
    from study import fallen
    return fallen(e,r)
def run(pack,step,method,split):
    full=[dict(**c,split=split,pack=pack,step=step,method=method) for c in scenario(split)]
    tasks=[c for c in full if not valid_record(identity(c))]
    if tasks:
        p=policy(pack,step,method)
        for i in range(0,len(tasks),8):batch(tasks[i:i+8],p)
    return [json.loads((CACHE/(identity(c)+".json")).read_text())["episode"] for c in full]
def score(rows):
    n=len(rows);straight=[r for r in rows if r["scene"]=="straight"];v20=[r for r in straight if r["goal"]==.2]
    stops=[r for r in rows if r["scene"]=="stop"]
    complete=sum(r["complete"] for r in rows);safe=sum(1-r["safe_geometry"] for r in rows)
    vpass=sum(r["achieve_020"] for r in v20);sp=sum(r["stop_success"] for r in stops)
    errors=[r["target_error"] for r in straight if r["complete"]];err=float(np.mean(errors)) if errors else 1.
    sat=float(np.mean([r["worst_sat_pct"] for r in rows]))
    return (complete,-safe,vpass,sp,-err,-sat)
def choose(pack):
    opts=[]
    for step in [0,250000,500000,750000,1000000]:
        if not policy_path(pack,step).exists():return None
        result=run(pack,step,"C","validation");opts.append((score(result),step))
    return max(opts)[1],max(x for x in opts if x[1]>0)[1]
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--stage",choices=["validation","final","all"],default="all")
    parser.add_argument("--pack",default="all");args=parser.parse_args()
    for pack in SCALE if args.pack=="all" else [args.pack]:
        if args.stage in ("validation","all"):
            for step in [0,250000,500000,750000,1000000]:
                if policy_path(pack,step).exists():run(pack,step,"C","validation")
            run(pack,0,"C","before")
            for step,method in [(0,"C"),(25000,"C"),(25000,"B")]:
                if policy_path(pack,step,method).exists():run(pack,step,method,"ablation")
        if args.stage in ("final","all"):
            pick=choose(pack)
            if pick:
                best,learned=pick
                (ROOT/"configs"/f"selection_{pack}.json").write_text(json.dumps(dict(pack=pack,selected=best,best_trained=learned,criteria=PROTO["validation_ranking"]),indent=2))
                run(pack,best,"C","final")
                if best!=learned:run(pack,learned,"C","before")
                print(pack,"selected",best,"best trained",learned,flush=True)
if __name__=="__main__":main()
