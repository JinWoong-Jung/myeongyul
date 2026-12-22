"""Freeze candidates/detector without holdouts, then acquire paired, contact-resolved trials."""
import argparse
import itertools
from selection import *
from common631 import *
from rollout import case,runs_one
def freeze():
    src=json.loads((ROOT/"configs/path_choice.json").read_text())
    seeds=[src["candidate"]]+["seed"+str(i)+"_"+str(src["repeat_budget"]//1000)+"k" for i in (1,2)]
    path_labels=sorted(f.stem for f in (TMP/"archive").glob("path"+src["path"]+"_*.pt"))
    step=lambda label:int(label.split("_")[-1][:-1])*1000
    end=max(path_labels,key=step)
    extended=[q for q in path_labels if step(q)>2000000] or [end]
    ext=[numbers(q,"validation") for q in extended]
    # A long-duration research comparator is retained even when its ordinary stops fail.
    quality=max(ext,key=lambda x:(x["safe"],x["speed_pass"],int(x["impact_30ms_p95_BW"]<=1.8)+int(x["both_support_pct"]>=8),-x["impact_30ms_p95_BW"],x["both_support_pct"]))["policy"]
    labels=list(dict.fromkeys(["old0","old250","old1m",src["path_A"],src["path_B"],quality,end]+seeds))
    for f in sorted((TMP/"archive").glob("seed*.pt")):numbers(f.stem,"validation")
    val=[numbers(s,"validation") for s in labels];write(DEV/"preholdout_ranking.csv",val)
    from development_gait import check
    gait=[check(label) for label in labels]
    eligible={r["policy"] for r in gait if r["clear"]}
    winning=max([r for r in val if r["policy"] in eligible] or val,key=rank)["policy"]
    write(DEV/"anti_shuffle_validation.csv",gait)
    # Test the three implementable controls only on the dedicated development seed.
    m=getmap(winning);controls=[]
    for ctl in ("legacy","fast","phase"):
        cs=[case(scene=s,seed=PROTO["control_development_seed"],lead=l,controller=ctl,onset_s=t,variant=v) for s in ("watch","small","mid","large") for l in (0,1) for t,v in [(4.,"a"),(4.18,"b")]]
        controls+=runs_one(winning,cs,m,"stop_development")
    write(DEV/"detector_comparison.csv",controls)
    def control_rank(ctl):
        a=[r for r in controls if r["controller"]==ctl]
        return (-sum(r["false_stop"] for r in a if r["scene"]=="watch"),sum(r["small_recovered"] for r in a),sum(r["stop_success"] for r in a if r["scene"]=="large"),sum(r["stop_success"] for r in a if r["scene"]=="mid"),sum(r["complete"] for r in a))
    ctl=max(("legacy","fast","phase"),key=control_rank)
    initial=winning;initial_ctl=ctl
    initial_rank=control_rank(ctl);previous=next(r for r in val if r["policy"]==winning)
    if initial_rank[2]<2:
        from train_focus import run
        run("stopFT",src["recipe"],winning,631127,500000,8,recovery=True)
        alt="stopFT_500k";labels.append(alt)
        for altfile in sorted((TMP/"archive").glob("stopFT*.pt")):numbers(altfile.stem,"validation")
        av=numbers(alt,"validation");val.append(av);m=getmap(alt);altrows=[]
        for controller in ("legacy","fast","phase"):
            cs=[case(scene=sc,seed=PROTO["control_development_seed"],lead=l,controller=controller,onset_s=t,variant=v) for sc in ("watch","small","mid","large") for l in (0,1) for t,v in [(4.,"a"),(4.18,"b")]]
            altrows+=runs_one(alt,cs,m,"stop_development")
        before=controls;controls=altrows;actl=max(("legacy","fast","phase"),key=control_rank);arank=control_rank(actl)
        safe=(av["safe"]>=previous["safe"] and av["speed_pass"]>=previous["speed_pass"] and av["stop"]>=previous["stop"] and av["small"]>=previous["small"])
        quality_check=check(alt);gait.append(quality_check);write(DEV/"anti_shuffle_validation.csv",gait)
        accepted=bool(safe and quality_check["clear"] and arank[0]>=initial_rank[0] and arank[1]>=initial_rank[1] and arank[2]>initial_rank[2])
        if accepted:winning,ctl=alt,actl
        savejson(ROOT/"configs/recovery_decision.json",dict(parent=initial,challenger=alt,seed=631127,new_transitions=500000,threshold="improve large stops and preserve safe/speed/normal stop/small and watch",original_rank=initial_rank,challenger_rank=arank,nominal_gate=safe,accepted=accepted))
        write(DEV/"detector_comparison.csv",before+altrows);write(DEV/"preholdout_ranking.csv",val)
    savejson(ROOT/"configs/final_freeze.json",dict(selected=winning,policies=labels,training_replicates=seeds,controller=ctl,initial_walk_candidate=initial,initial_controller=initial_ctl,long_quality_comparator=quality,long_endpoint=end,criteria=PROTO["selection"],source="validation and stop_development only",comparison=val))
    print("frozen",winning,ctl,flush=True)
def execute(label,title,cs,full=False,batch=None):
    out=ROOT/"data"/"holdout"/(title+"_"+label+".csv")
    if out.is_file():return
    mapping=getmap(label);batch=batch or (2 if full else 16);arr=[]
    for j in range(0,len(cs),batch):arr+=runs_one(label,cs[j:j+batch],mapping,"holdout_"+title,full)
    write(out,arr);print(title,label,len(arr),flush=True)
def final(stage):
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());pol=opt["selected"];ctl=opt["controller"];ss=PROTO["holdout_seeds"];s=ss[0]
    if stage=="traces":
        cs=[case(scene=k,goal=g,mass=m,lead=l,seed=s,controller=c,trace=True) for k,g,m,l,c in [
            ("straight",.2,"rep",0,"none"),("straight",.2,"rep",1,"none"),("straight",.2,"min",0,"none"),("straight",.2,"max",1,"none"),
            ("turn_left",.1,"rep",0,"none"),("turn_right",.1,"rep",1,"none"),("small",.2,"rep",0,ctl),("large",.2,"rep",0,ctl),
            ("large",.2,"rep",1,ctl),("stop",.2,"rep",0,"none"),("straight",.2,"rep",0,"none")]]
        cs[-1].update(cond="compound")
        execute(pol,"instrumented",cs,True,batch=2);return
    if stage=="paired":
        for label in opt["policies"]:
            cs=[case(seed=sd,lead=l,mass=m) for m in ("min","rep","max") for sd in ss for l in (0,1)]
            execute(label,"nominal",cs,full=label==pol,batch=4 if label==pol else 16)
            execute(label,"fixed",[case(seed=sd,lead=l,internal=.422) for sd in ss[:2] for l in (0,1)])
            execute(label,"controls",[case(scene=sc,seed=sd,lead=l,controller=ctl if sc in ("watch","large","small") else "none") for sd in ss[:2] for l in (0,1) for sc in ("small","large","stop","watch")])
            if label!=pol:execute(label,"joint_compare",[case(seed=s,lead=l,trace=True) for l in (0,1)],True)
        return
    if stage=="robust":
        execute(pol,"transfer",[case(scene="stand" if not g else "straight",mass=m,goal=g,seed=s,lead=l) for m in ("min","rep","max") for g in (0,.05,.1,.15) for l in (0,1)])
        execute(pol,"servo_contact",[case(cond=k,seed=sd,lead=l) for k in ("legacy","caps","brake","kp","motor_friction","sag","backlash","delay","noise","inertial","floor_mu","sole","sole_damped","damping","compound") for sd in ss[:2] for l in (0,1)],True,4)
        execute(pol,"long",[case(seconds=T,seed=s,lead=l) for l in (0,1) for T in (60.,)],False,2)
        execute(pol,"long120",[case(seconds=120.,seed=s,lead=l) for l in (0,1)],False,2)
        execute(pol,"transitions",[case(scene=sc,seconds=60.,seed=s,lead=l) for sc in ("repeat_stop","speeds","turns") for l in (0,1)],False,4)
        return
    if stage=="disturbance":
        for sc,strength in [("small",4),("mid",8),("large",12)]:
            cs=[]
            for seed,l in itertools.product(ss,(0,1)):
                cs.append(case(scene=sc,strength_N=strength,seed=seed,lead=l,controller=ctl))
                cs.append(case(scene=sc,strength_N=strength,seed=seed,lead=l,controller=ctl,onset_s=4.18,angle_deg=35+180*l,height_offset_m=.04,variant="oblique"))
            for m in ("min","max"):
                for l in (0,1):
                    cs.append(case(scene=sc,strength_N=strength,seed=s,lead=l,controller=ctl,mass=m,onset_s=4.32,angle_deg=90+180*l,push_s=.10,height_offset_m=-.025,goal=.15,variant="foreaft"))
            execute(pol,"push_"+sc,cs,True,4)
        execute(pol,"false_stops",[case(scene="watch",seed=sd,lead=l,mass=m,controller=ctl) for sd in ss for l in (0,1) for m in ("rep","max")])
        return
if __name__=="__main__":
    import sys
    for stage in sys.argv[1:]:
        if stage=="freeze":freeze()
        else:final(stage)

