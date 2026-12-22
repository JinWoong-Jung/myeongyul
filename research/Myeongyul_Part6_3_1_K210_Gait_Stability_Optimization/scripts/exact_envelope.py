"""Replay the original holdout cohorts and preserve simultaneous states at true category maxima."""
from collections import defaultdict
from common631 import *
from engineering_loads import vector,H
from selection import getmap
from rollout import case,runs_one
from engine import names
from metrics import runs

def capture(c,h):
    source=c["source_id"];z=h;w=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
    forces=np.linalg.norm(w[:,:,:3],axis=2);moments=np.linalg.norm(w[:,:,3:6],axis=2);raw=abs(z["raw"]);matches=[];arrays=[]
    for request in c["governing_request"]:
        criterion=request["criterion"];category=request["load_class"]
        if criterion=="longest_saturation_ms":
            intervals=[]
            for j in range(13):
                a,b=runs(abs(z["raw"][:,j]-z["applied"][:,j])>1e-5)
                intervals.extend((int(e-s),s,j) for s,e in zip(a,b))
            length,k,j=max(intervals);v=length*2
        else:
            val={"section_F_N":forces,"section_M_Nm":moments,"request_Nm":raw}[criterion]
            k,j=np.unravel_index(np.argmax(val),val.shape);v=float(val[k,j])
        delta=abs(v-request["record_value"]);tolerance=0 if criterion=="longest_saturation_ms" else .001
        if delta>tolerance:raise ValueError((source,criterion,v,request["record_value"],"original cohort replay diverged"))
        source_case=dict(c,case_id=source);tag="envelope_"+criterion
        arrays+=vector(z,source_case,k,tag,category,"case_windows/"+source+"_"+criterion+".npz")
        ix=slice(max(0,k-50),min(len(raw),k+51));dst=H/"case_windows";dst.mkdir(exist_ok=True)
        np.savez_compressed(dst/(source+"_"+criterion+".npz"),physics_index=np.arange(len(raw))[ix],qpos=z["qpos"][ix],dq=z["dq"][ix],raw=z["raw"][ix],applied=z["applied"][ix],lower=z["lower"][ix],upper=z["upper"][ix],grf=z["grf"][ix],com=z["com"][ix],joint_wrench_anchor_axis=w[ix],governing_index=k,source_id=source,names=np.array(names))
        matches.append(dict(case_id=source,load_class=category,criterion=criterion,joint=names[j],sample=int(k),time_s=k*.002,record_value=request["record_value"],replay_value=v,abs_difference=delta,window_path="case_windows/"+source+"_"+criterion+".npz"))
    write(TMP/"exact_confirm"/(source+".csv"),matches);write(TMP/"exact_vectors"/(source+".csv"),arrays)
def main():
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());label=opt["selected"];candidates={};sources={};index={}
    for title,batch in (("nominal",4),("servo_contact",4),("push_small",4),("push_mid",4),("push_large",4),("instrumented",2)):
        gate=ROOT/"data/holdout"/(title+"_"+label+".csv")
        saved=rows(gate);sources[title]=(saved,batch)
        for i,r in enumerate(saved):
            key=r["case_id"];index[key]=(title,i);d=json.loads((TMP/"records"/(key+".json")).read_text());ep=d["episode"]
            cl="abnormal" if not ep["complete"] or ep["cond"]!="nominal" or ep["scene"] in ("mid","large") else "small_disturbance" if ep["scene"]=="small" else "routine"
            vals={"section_F_N":max(v["force_N"] for v in d["loads"]),"section_M_Nm":max(v["moment_Nm"] for v in d["loads"]),"request_Nm":max(abs(v["request_Nm"]) for v in d["loads"]),"longest_saturation_ms":max(v["full_episode_longest_sat_ms"] for v in d["joints"])}
            for k,v in vals.items():
                if (cl,k) not in candidates or candidates[cl,k][0]<v:candidates[cl,k]=(float(v),key)
    cohorts=defaultdict(dict)
    for (cl,k),(v,key) in candidates.items():
        title,i=index[key];saved,batch=sources[title];g=i//batch
        cohorts[title,g].setdefault(key,[]).append(dict(load_class=cl,criterion=k,record_value=v))
    for (title,g),target in cohorts.items():
        saved,batch=sources[title];cs=[]
        for r in saved[g*batch:(g+1)*batch]:
            inp=case(scene=r["scene"],mass=r["mass"],goal=float(r["goal"]),seed=int(r["seed"]),lead=int(r["lead"]),cond=r["cond"],seconds=float(r["seconds"]),controller=r["controller"],variant=r["variant"])
            for fld in ("strength_N","push_s","onset_s","height_offset_m","angle_deg"):
                if r.get(fld):inp[fld]=float(r[fld])
            if r["case_id"] in target:inp.update(governing_request=target[r["case_id"]],source_id=r["case_id"])
            cs.append(inp)
        runs_one(label,cs,getmap(label),"replay_frozen_holdout",full=True)
    check=[r for f in sorted((TMP/"exact_confirm").glob("*.csv")) for r in rows(f)];vv=[r for f in sorted((TMP/"exact_vectors").glob("*.csv")) for r in rows(f)]
    assert len(check)==len(candidates) and len(vv)==13*len(check)
    write(H/"Governing_Load_Cases.csv",check);write(H/"Governing_Simultaneous_Vectors.csv",vv);print("Certified cohort replays",len(check),"vectors",len(vv),flush=True)
if __name__=="__main__":main()

