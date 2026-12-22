"""Actual STEP clearances at each mass's worst nominal pose across its 10 holdout trajectories."""
import itertools
from common631 import *
from selection import getmap
from rollout import runs_one,case
from cad_check import cq,location,solids,REV,mj,model
def main():
    label=json.loads((ROOT/"configs/final_freeze.json").read_text())["selected"]
    ref=rows(ROOT/"data/holdout"/("nominal_"+label+".csv"));record=[]
    assembly=cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))),"STEP")
    parts=[p for p in solids("K210",assembly) if p[0].startswith("print_") and p[1] in ("l_foot","r_foot")]
    for shp,name,loc,_ in assembly:
        leaf=name.split("/")[-1]
        if leaf in ("shoe_heel_left","shoe_heel_right","shoe_toe_left","shoe_toe_right"):parts.append((leaf,"l_foot" if leaf.endswith("left") else "r_foot",shp.located(loc)))
    assert len(parts)==6
    import shutil
    audit=[]
    for start in range(0,len(ref),4):
        batch=ref[start:start+4]
        cs=[case(mass=r["mass"],seed=int(r["seed"]),lead=int(r["lead"]),nominal_minimum_pose=r["case_id"]) for r in batch]
        runs_one(label,cs,getmap(label),"replay_frozen_holdout",True)
        for r in batch:
            path=TMP/"nominal_extrema_frames"/(r["case_id"]+".npz")
            with np.load(path) as z:
                gap=float(z["sim_gap_mm"]);capped=float(z["capped_episode_min_mm"]);k=int(z["sample"]);pair=int(z["closest_sensor"])
            delta=abs(capped-float(r["min_foot_gap_mm"]))
            if delta>.015:raise ValueError(("nominal pose replay",r["case_id"],delta))
            audit.append(dict(source_trial=r["case_id"],mass=r["mass"],lead=r["lead"],seed=r["seed"],uncensored_sim_gap_mm=gap,capped_sim_gap_mm=capped,sim_replay_abs_difference_mm=delta,sample=k,t_s=k*.002,closest_sensor=pair))
    write(ROOT/"evidence/STEP_nominal_pose_selection.csv",audit)
    dest=ROOT/"evidence/STEP_nominal_frames";dest.mkdir(exist_ok=True)
    for mass in ("min","rep","max"):
        r=min((r for r in audit if r["mass"]==mass),key=lambda item:item["uncensored_sim_gap_mm"])
        key=r["source_trial"];k=r["sample"];gap=r["uncensored_sim_gap_mm"];delta=r["sim_replay_abs_difference_mm"]
        path=dest/(mass+".npz");shutil.copyfile(TMP/"nominal_extrema_frames"/(key+".npz"),path)
        with np.load(path) as z:qpos=z["qpos"]
        m=model(dict(pack="K210",mass=mass));d=mj.MjData(m);mj.mj_forward(m,d);r0=d.xmat.reshape(-1,3,3).copy();p0=d.xpos.copy()*1000
        d.qpos[:]=qpos;mj.mj_kinematics(m,d);rt=d.xmat.reshape(-1,3,3)@r0.transpose(0,2,1);tt=d.xpos*1000-np.einsum("bij,bj->bi",rt,p0)
        trans={}
        for nm,b,shape in parts:
            j=m.body(b).id;trans[nm]=shape.moved(location(rt[j],tt[j]))
        for (a,ba,_),(b,bb,_) in itertools.combinations(parts,2):
            if ba==bb:continue
            left,right=trans[a],trans[b];mg=left.distance(right);volume=left.intersect(right).Volume() if mg<.015 else 0.
            record.append(dict(mass=mass,nominal_trials_scanned=10,source_trial=key,sample=k,t_s=k*.002,pair_A=a,pair_B=b,body_A=ba,body_B=bb,sim_min_mm=gap,sim_replay_abs_difference_mm=delta,STEP_gap_mm=mg,STEP_overlap_mm3=volume))
        print("nominal STEP",mass,min(float(x["STEP_gap_mm"]) for x in record if x["mass"]==mass),flush=True)
    write(ROOT/"evidence/STEP_nominal_minima.csv",record)
if __name__=="__main__":main()

