"""Screen actual Rev1 printed solids and installed motor main casings at recorded compound poses. No CAD is modified."""
from functools import lru_cache
from itertools import combinations
import argparse
from engine import *
from model62 import readcsv,writecsv,motors
import cadquery as cq
from OCP.gp import gp_Trsf
from scipy.spatial import cKDTree
from sim import geometry as sg
REV=ROOT/"evidence/cad_inputs"
if not REV.is_dir():REV=WS/"p4work/PhoneBot_Final_CAD_Review"
def location(R,t):
    tr=gp_Trsf();tr.SetValues(*np.column_stack((R,t)).ravel());return cq.Location(tr)
def solids(pack,assembly=None):
    asm=assembly if assembly is not None else cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))),"STEP")
    occ={n.split("/")[-1]:(shape,loc) for shape,n,loc,_ in asm}
    vend=max(cq.importers.importStep(str(REV/"00_vendor_cad/XM430_idler.stp")).val().Solids(),key=lambda x:x.Volume())
    parts=[]
    shape,loc=occ["phonebot_printed_rev1"]
    for i,solid in enumerate(shape.Solids()):
        s=solid.located(loc);info=sg._info("printed",s)
        body=sg.body_name(info.side,sg.link_of_main(info.as_left())) if info.side else "pelvis"
        parts.append((f"print_{i}",body,s))
    src={r["axis"]:r["sim_mix_body"][1:] for r in readcsv(P62/"evidence/legacy_check_4_motor_mass_location.csv")}
    for n,code in zip(names,motors(pack)):
        if n[2:] not in src:continue
        shape,loc=next(v for k,v in occ.items() if k.endswith("_"+n));s=vend if code=="M210" else max(shape.Solids(),key=lambda a:a.Volume())
        parts.append((n+"_"+code,n[0]+src[n[2:]],s.located(loc)))
    return parts
def group(a,b):
    if a==b:return None
    if a=="pelvis" or b=="pelvis":return "Hip_Roll" if (a if b=="pelvis" else b).split("_",1)[-1] in ("hip_yaw","hip_roll","thigh") else None
    x,y=a.split("_",1),b.split("_",1)
    if x[0]!=y[0]:
        return "opposing_knee_shin" if {x[1],y[1]}&{"shank","thigh"} else "opposing_legs"
    return {frozenset(("hip_roll","thigh")):"Hip_Pitch",frozenset(("hip_yaw","hip_roll")):"Hip_Roll",frozenset(("shank","ankle")):"Ankle_Pitch",frozenset(("thigh","shank")):"Knee",frozenset(("ankle","foot")):"Ankle_Roll"}.get(frozenset((x[1],y[1])))
def run(pack):
    m=model(dict(pack=pack));d=mj.MjData(m);mj.mj_forward(m,d)
    pos0=d.xpos.copy()*1000;rot0=d.xmat.copy().reshape(-1,3,3)
    parts=solids(pack);ids=[m.body(b).id for _,b,_ in parts];cloud=[]
    for _,_,solid in parts:
        vec=solid.tessellate(.5,.24)[0];cloud.append(np.array([v.toTuple() for v in vec]))
    pairs=[(i,j,group(parts[i][1],parts[j][1])) for i,j in combinations(range(len(parts)),2) if group(parts[i][1],parts[j][1])]
    @lru_cache(None)
    def neutral(i,j):
        key=(parts[i][0],parts[j][0])
        if key in neutral_saved:return neutral_saved[key]
        x,y=parts[i][2],parts[j][2]
        gap=x.distance(y);return gap, x.intersect(y).Volume() if gap<.015 else 0.
    file=next((ROOT/"handoff/wrench_500Hz").glob(f"final_{pack}_*_straight_20_rep_nominal_41391_0.npz"),None)
    if not file:return
    with np.load(file) as h:
        q=h["q"];hgap=h["gap"];qpos=h["qpos"];qfr=h["raw"];frames=set([0,int(np.argmin(hgap)),int(np.argmax(q[:,2]+q[:,8])),int(np.argmin(q[:,3])),int(np.argmax(q[:,5])),int(np.argmin(q[:,5])),int(np.argmax(abs(qfr[:,4])))])
    result=ROOT/"evidence"/f"CAD_compound_{pack}.csv"
    rows=readcsv(result) if result.is_file() else []
    if any(r['case']!=file.stem or r['pack']!=pack for r in rows):raise ValueError('CAD trace has changed')
    done={round(float(r['time_s'])/.002) for r in rows}
    neutral_saved={(r['part_A'],r['part_B']):(float(r['neutral_gap_mm']),float(r['neutral_overlap_mm3'])) for r in rows}
    mapping=[dict(solid=nm,attached_body=b,volume_mm3=s.Volume()) for nm,b,s in parts]
    writecsv(ROOT/"evidence"/f"CAD_link_mapping_{pack}.csv",mapping)
    for k in sorted(frames-done):
        d.qpos[:]=qpos[k];mj.mj_kinematics(m,d);rot=d.xmat.reshape(-1,3,3)@rot0.transpose(0,2,1);tr=d.xpos*1000-np.einsum("bij,bj->bi",rot,pos0)
        pts=[cw@rot[b].T+tr[b] for cw,b in zip(cloud,ids)];trees=[cKDTree(x) for x in pts];bins={}
        for i,j,g in pairs:
            x,y=pts[i],pts[j];separation=np.maximum(0,np.maximum(x.min(0)-y.max(0),y.min(0)-x.max(0)))
            if np.linalg.norm(separation)>12:continue
            dist=trees[j].query(x[::max(1,len(x)//450)],k=1)[0].min()
            bins.setdefault(g,[]).append((dist,i,j))
        for g,vals in bins.items():
            for _,i,j in sorted(vals)[:2]:
                shapes=[parts[h][2].moved(location(rot[ids[h]],tr[ids[h]])) for h in (i,j)]
                gap=shapes[0].distance(shapes[1]);vol=shapes[0].intersect(shapes[1]).Volume() if gap<.015 else 0.
                g0,v0=neutral(i,j)
                rows.append(dict(pack=pack,case=file.stem,time_s=k*.002,region=g,part_A=parts[i][0],part_B=parts[j][0],body_A=parts[i][1],body_B=parts[j][1],gap_mm=gap,overlap_mm3=vol,neutral_gap_mm=g0,neutral_overlap_mm3=v0,added_overlap_mm3=vol-v0,flag=int(vol-v0>.5),sampling="selected pose and two close pairs per region"))
        pending=result.with_suffix(".pending")
        writecsv(pending,rows);pending.replace(result)
        print(pack,"pose",k,"saved",flush=True)
    print(pack,len(frames),len(rows),sum(int(r["flag"]) for r in rows),flush=True)
if __name__=="__main__":
    import sys
    for p in sys.argv[1:] or SCALE:run(p)

