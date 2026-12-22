"""Calibration, screened recipe and checkpoint decisions are based exclusively on development splits."""
import argparse
import itertools
import math
from common631 import *
from rollout import case,runs_one

CAL=ROOT/"configs"/"calibration";DEV=ROOT/"data"/"development"
def getmap(label):
    with local_lock("cal_"+label):return _getmap(label)
def _getmap(label):
    file=CAL/(label+".json")
    if file.exists():return read_calibration(file)["mapping"]
    grid=[.045,.09,.14,.19,.24,.29,.34,.39,.435,.48,.53]
    seed=PROTO["command_fit_seed"]
    cs=[case(seed=seed,lead=l,internal=g,variant=str(i)) for i,g in enumerate(grid) for l in (0,1)]
    arr=runs_one(label,cs,[0,.1,.2,.3,.42],"command_fit")
    write(DEV/("cal_"+label+".csv"),arr)
    pts=[(0,0.)]+[(g,float(np.mean([x["speed_m_s"] for x in arr[2*i:2*i+2]]))) for i,g in enumerate(grid) if all(x["complete"] and x["safe_geometry"] for x in arr[2*i:2*i+2])]
    mapping=[];method=[]
    for goal in [0,.05,.1,.15,.2]:
        ans=next(((u+(goal-v)*(u2-u)/(v2-v),"bracket") for (u,v),(u2,v2) in zip(pts,pts[1:]) if v<=goal<=v2 and v2>v+.0001),None)
        if ans is None:ans=(min(pts,key=lambda uv:abs(uv[1]-goal))[0],"nearest_complete_point")
        mapping.append(float(ans[0]));method.append(ans[1])
    savejson(file,dict(mapping=mapping,method=method,goals=[0,.05,.1,.15,.2],fit_seed=seed));return mapping

def evaluate(label,split):
    with local_lock("val_"+split+"_"+label):return _evaluate(label,split)
def _evaluate(label,split):
    out=DEV/(split+"_"+label+".csv")
    if out.exists():return rows(out)
    m=getmap(label);ss=[PROTO["screen_seed"]] if split=="screen" else PROTO["validation_seeds"]
    grid=[("straight",.2,mass) for mass in ("min","rep","max")]+[("straight",.1,"rep"),("stop",.2,"rep"),("small",.2,"rep"),("stand",0.,"rep")]
    cs=[case(scene=s,goal=g,mass=mass,seed=seed,lead=l) for s,g,mass in grid for seed in ss for l in (0,1)]
    arr=[]
    for i in range(0,len(cs),16):arr+=runs_one(label,cs[i:i+16],m,split)
    write(out,arr);return arr

def numbers(label,split):
    a=evaluate(label,split)
    normal=[x for x in a if x["scene"]=="straight" and float(x["goal"])==.2]
    rep=[x for x in normal if x["mass"]=="rep"]
    integer=lambda x,k:int(float(x[k]))
    mean=lambda key:float(np.nanmean([float(r[key]) for r in rep]))
    safe=lambda x:integer(x,"complete") and integer(x,"safe_geometry")
    result=dict(policy=label,split=split,safe=sum(bool(safe(x)) for x in a),n=len(a),speed_pass=sum(bool(safe(x) and abs(float(x["speed_m_s"])-.2)<=.0200001) for x in normal),speed_n=len(normal),
                low_speed_pass=sum(bool(safe(x) and .09<=float(x["speed_m_s"])<=.11) for x in a if x["scene"]=="straight" and float(x["goal"])==.1),
                small=sum(integer(x,"small_recovered") for x in a),stop=sum(integer(x,"stop_success") for x in a if x["scene"]=="stop"))
    for k in ("speed_m_s","both_support_pct","impact_30ms_p95_BW","knee_sat_pct","hip_roll_sat_pct","ankle_pitch_sat_pct","phase_deg","tilt_rms_deg","positive_braking_abs_work_proxy_J"):result[k]=mean(k)
    return result

def rank(x):
    imp=x["impact_30ms_p95_BW"];ds=x["both_support_pct"];phase=x["phase_deg"]
    good=lambda v,default:float(v) if np.isfinite(v) else default
    # Priority sequence, with measurement bands for contact and posture. No reward-based decision.
    return (x["safe"],x["speed_pass"],x["stop"]+x["small"],x["low_speed_pass"],int(160<=phase<=200),
            int(imp<=1.8)+int(ds>=8),-round(good(imp,20)/.15),round(good(ds,0)/1.0),
            -round(good(x["hip_roll_sat_pct"],100)/2),-round(good(x["knee_sat_pct"],100)/2),-round(good(x["ankle_pitch_sat_pct"],100)/2),-good(x["positive_braking_abs_work_proxy_J"],1e6))
def choose(stage):
    if stage=="screen":
        labels=["old0"]+["screen_R"+str(i)+"_250k" for i in range(5)]
        table=[numbers(l,"screen") for l in labels];winner=max(table[1:],key=rank)
        write(DEV/"screen_decision.csv",table)
        savejson(ROOT/"configs/screen_choice.json",dict(recipe=winner["policy"].split("_")[1],candidate=winner["policy"],split="screen",ranking=list(rank(winner))))
        print("screen selected",winner,flush=True);return
    ref=[numbers(x,"validation") for x in ("old0","old250","old1m")]
    labels=sorted(p.stem for p in (TMP/"archive").glob("path*.pt"))
    table=[numbers(x,"validation") for x in labels]
    write(DEV/"path_validation.csv",ref+table)
    if stage=="paths":
        best={p:max([x for x in table if x["policy"].startswith("path"+p+"_")],key=rank) for p in "AB"}
        w=max(best.values(),key=rank);p=w["policy"][4];recipe=json.loads((ROOT/"configs/screen_choice.json").read_text())["recipe"]
        gate=extension(ref[0],w)
        savejson(ROOT/"configs/path_choice.json",dict(path=p,recipe=recipe,candidate=w["policy"],path_A=best["A"]["policy"],path_B=best["B"]["policy"],extend=bool(gate),repeat_budget=2000000,comparison="old0 plus all 250k–2M checkpoints, both paths",ranking=list(rank(w))))
        print("path selected",p,w["policy"],gate,flush=True);return
    old=json.loads((ROOT/"configs/path_choice.json").read_text());p=old["path"]
    from development_gait import check as check_gait
    ordering=sorted((x for x in table if x["policy"].startswith("path"+p+"_")),key=rank,reverse=True)
    audits=[];w=ordering[0]
    for entry in ordering:
        specific=check_gait(entry["policy"]);audits.append(specific)
        if specific["clear"]:w=entry;break
    write(DEV/"extension_gait_check.csv",audits)
    steps=lambda x:int(x["policy"].split("_")[-1][:-1])*1000
    total=max(steps(x) for x in table if x["policy"].startswith("path"+p+"_"))
    previous=max((x for x in table if x["policy"].startswith("path"+p+"_") and steps(x)<=total-2000000),key=rank,default=None)
    gate=bool(audits[-1]["clear"] and previous is not None and steps(w)>total-2000000 and extension(previous,w) and total<8000000)
    old.update(candidate=w["policy"],repeat_budget=steps(w),main_path_total=total,extend=gate)
    savejson(ROOT/"configs/path_choice.json",old);print("extension decision",total,w["policy"],gate,flush=True)
def extension(old,w):
    return w["safe"]>=old["safe"] and w["speed_pass"]>=old["speed_pass"] and (w["impact_30ms_p95_BW"]<old["impact_30ms_p95_BW"]-.10 or w["hip_roll_sat_pct"]<old["hip_roll_sat_pct"]-2 or w["knee_sat_pct"]<old["knee_sat_pct"]-2) and (w["both_support_pct"]>=old["both_support_pct"]*.7 or w["impact_30ms_p95_BW"]<old["impact_30ms_p95_BW"]-.1)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("stage",choices=["screen","paths","extension","one"]);p.add_argument("--label");a=p.parse_args()
    if a.stage=="one":print(numbers(a.label,"validation"),flush=True)
    else:choose(a.stage)

