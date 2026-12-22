"""Pose-indexed STEP queries; lower bounds are explicitly distinguished from exact B-rep distances."""
import itertools
from scipy.spatial import cKDTree
from common631 import *
from cad_check import cq,location,solids,group,REV,mj,model
def acquire_extrema():
    import time
    from independent import execute
    from rollout import case
    pol=json.loads((ROOT/"configs/final_freeze.json").read_text())["selected"]
    root=ROOT/"data/holdout"
    targets=[root/(s+"_"+pol+".csv") for s in ("nominal","servo_contact","push_small","push_large")]
    until=time.monotonic()+1800
    while not all(f.exists() for f in targets):
        if time.monotonic()>until:raise RuntimeError("Independent cases required for CAD pose selection")
        time.sleep(4)
    table=[r for f in targets for r in rows(f)]
    selected=[min(table,key=lambda r:float(r["min_foot_gap_mm"])),max(table,key=lambda r:float(r["max_foot_contact_N"])),min((r for r in table if r["scene"]=="large"),key=lambda r:float(r["duration_s"]))]
    for fld in ("peak_joint_force_N","peak_section_moment_Nm","worst_sat_pct"):
        measured=[r for r in table if r.get(fld) and np.isfinite(float(r[fld]))]
        if measured:selected.append(max(measured,key=lambda r:float(r[fld])))
    selected=list({r["case_id"]:r for r in selected}.values());cs=[]
    for i,r in enumerate(selected):
        c=case(scene=r["scene"],mass=r["mass"],goal=float(r["goal"]),cond=r["cond"],lead=int(r["lead"]),seed=int(r["seed"]),controller=r["controller"],trace=True,variant="global"+str(i),source_trial=r["case_id"])
        for k in ("push_s","onset_s","height_offset_m","strength_N","angle_deg"):
            if r.get(k):c[k]=float(r[k])
        cs.append(c)
    execute(pol,"extrema",cs,True,batch=1)
def select():
    cases=[]
    for file in sorted([*(ROOT/"traces").glob("holdout_instrumented*.npz"),*(ROOT/"traces").glob("holdout_extrema*.npz")]):
        with np.load(file) as h:
            c=json.loads(str(h["info"]));q=h["q"];n=len(q);t=np.arange(n)*.002
            if "source_trial" in c:
                value=-h["gap"][:,0];k=int(np.argmax(value));cases.append(("minimum_gap",float(value[k]),file,k))
            if c["scene"]=="straight":
                cases.extend([(key,float(v[k]),file,k) for key,v in [("minimum_gap",-h["gap"][:,0]),("max_hip_roll",abs(q[:,[2,8]]).max(1)),("max_knee",q[:,[4,10]].max(1)),("max_hip_pitch",abs(q[:,[3,9]]).max(1)),("landing",h["grf"].max(1)/(c["kg"]*9.81))] for k in [int(np.argmax(v))]])
            elif c["scene"].startswith("turn"):
                v=abs(q[:,[1,7]]).max(1);k=int(np.argmax(v));cases.append(("turn",v[k],file,k))
            elif c["scene"]=="small":
                v=abs(q[:,[2,8]]).max(1);ix=np.flatnonzero((t>=4)&(t<=5.2));k=ix[np.argmax(v[ix])];cases.append(("recovery",v[k],file,k))
            elif c["scene"]=="stop":
                v=h["grf"].max(1);ix=np.flatnonzero((t>=6)&(t<=7.5));k=ix[np.argmax(v[ix])];cases.append(("deceleration",v[k],file,k))
    return {reason:max((x for x in cases if x[0]==reason),key=lambda v:v[1]) for reason in dict.fromkeys(x[0] for x in cases)}

def worker(group_index,groups_count):
    assembly=cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))),"STEP")
    parts=solids("K210",assembly)
    for sh,name,loc,_ in assembly:
        k=name.split("/")[-1]
        if k in ("shoe_heel_left","shoe_heel_right","shoe_toe_left","shoe_toe_right"):
            parts.append((k,"l_foot" if k.endswith("left") else "r_foot",sh.located(loc)))
    groups=[(i,j,group(a[1],b[1])) for i,a in enumerate(parts) for j,b in enumerate(parts[i+1:],i+1) if group(a[1],b[1])]
    sel=select();assert len(sel)==8
    clouds=[np.array([v.toTuple() for v in p[2].tessellate(.5,.24)[0]]) for p in parts]
    m=model(dict(pack="K210"));d=mj.MjData(m);mj.mj_forward(m,d);r0=d.xmat.reshape(-1,3,3).copy();p0=d.xpos.copy()*1000;ids=[m.body(p[1]).id for p in parts]
    all_rows=[];neutral={}
    prior=PREVIOUS/"evidence/CAD_compound_K210.csv"
    if prior.is_file():
        for r in rows(prior):neutral[tuple(sorted((r["part_A"],r["part_B"])))]=(float(r["neutral_gap_mm"]),float(r["neutral_overlap_mm3"]))
    for index,(rs,(_,score,file,k)) in enumerate(sel.items()):
        if index%groups_count!=group_index:continue
        out=TMP/"STEP_poses"/(rs+".csv")
        if out.exists():all_rows+=rows(out);continue
        with np.load(file) as h:d.qpos[:]=h["qpos"][k];sim=float(h["gap"][k,0])*1000
        mj.mj_kinematics(m,d);rt=d.xmat.reshape(-1,3,3)@r0.transpose(0,2,1);tt=d.xpos*1000-np.einsum("bij,bj->bi",rt,p0)
        pts=[p@rt[i].T+tt[i] for p,i in zip(clouds,ids)];trees=[cKDTree(p) for p in pts]
        shapes=[a[2].moved(location(rt[i],tt[i])) for a,i in zip(parts,ids)]
        boxes=[s.BoundingBox() for s in shapes];low=np.array([[v.xmin,v.ymin,v.zmin] for v in boxes]);high=np.array([[v.xmax,v.ymax,v.zmax] for v in boxes])
        aabb=lambda i,j:float(np.linalg.norm(np.maximum(0,np.maximum(low[i]-high[j],low[j]-high[i]))))
        foot=[t for t,p in enumerate(parts) if p[1] in ("l_foot","r_foot") and (p[0].startswith("shoe_") or p[0].startswith("print_"))]
        footpairs=[(i,j) for i,j in itertools.combinations(foot,2) if parts[i][1]!=parts[j][1]];assert len(footpairs)==9
        records=[]
        def measure(i,j,reg,exact=True):
            A,B=shapes[i],shapes[j];a,b=parts[i][0],parts[j][0];key=tuple(sorted((a,b)))
            gap=A.distance(B) if exact else aabb(i,j);vol=A.intersect(B).Volume() if exact and gap<.015 else 0
            g0,v0=0.,0.
            if vol>.02 and reg!="feet":
                if key not in neutral:
                    d0=parts[i][2].distance(parts[j][2]);vbase=parts[i][2].intersect(parts[j][2]).Volume() if d0<.015 else 0.
                    neutral[key]=(d0,vbase)
                g0,v0=neutral[key]
            return dict(pose=rs,case_id=file.stem,t_s=k*.002,region=reg,part_A=a,part_B=b,body_A=parts[i][1],body_B=parts[j][1],method="exact_STEP" if exact else "certified_AABB_lower_bound",gap_or_lower_mm=gap,overlap_mm3=vol,neutral_overlap_mm3=v0,added_overlap_mm3=max(0.,vol-v0),added_flag=int(vol-v0>.5),sim_gap_mm=sim)
        winner=np.inf
        for i,j in sorted(footpairs,key=lambda z:aabb(*z)):
            exact=aabb(i,j)<=winner+.01;r=measure(i,j,"feet",exact);records.append(r)
            if exact:winner=min(winner,r["gap_or_lower_mm"])
        for reg in sorted({g for i,j,g in groups}):
            ranked=[]
            for i,j,g in groups:
                if g!=reg or (i,j) in footpairs:continue
                if aabb(i,j)>15:continue
                near=trees[j].query(pts[i][::max(1,len(pts[i])//450)])[0].min()
                ranked.append((near,i,j))
            if not ranked:
                candidates=[(aabb(i,j),i,j) for i,j,g in groups if g==reg and (i,j) not in footpairs]
                if candidates:
                    _,i,j=min(candidates);records.append(measure(i,j,reg,False))
            else:
                _,i,j=min(ranked);records.append(measure(i,j,reg))
        write(out,records);all_rows+=records;print("STEP",rs,k,len(records),winner,flush=True)
def main():
    import subprocess
    import sys
    if len(sys.argv)>1:
        worker(int(sys.argv[1]),int(sys.argv[2]));return
    acquire_extrema()
    jobs=[subprocess.Popen([sys.executable,"-B","-u",str(Path(__file__).resolve()),str(i),"3"]) for i in range(3)]
    codes=[j.wait() for j in jobs]
    if any(codes):raise RuntimeError(("STEP pose workers",codes))
    all_rows=[r for f in sorted((TMP/"STEP_poses").glob("*.csv")) for r in rows(f)]
    if len(set(r["pose"] for r in all_rows))!=8:raise RuntimeError("Missing STEP pose")
    write(ROOT/"evidence/STEP_interference.csv",all_rows)
if __name__=="__main__":main()

