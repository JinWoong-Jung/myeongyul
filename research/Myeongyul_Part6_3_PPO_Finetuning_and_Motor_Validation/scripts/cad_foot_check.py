"""Measure the complete prints and toe/heel CAD at matched-speed gap and contact extrema."""
import json

from cad_check import REV, ROOT, SCALE, cq, location, mj, model, np, solids
from model62 import writecsv


def main():
    assembly = cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))), "STEP")
    feet = [part for part in solids("S0",assembly) if part[0].startswith("print_") and part[1] in ("l_foot", "r_foot")]
    for shape,name,loc,_ in assembly:
        leaf=name.split("/")[-1]
        if leaf in ("shoe_heel_left","shoe_heel_right","shoe_toe_left","shoe_toe_right"):
            body="l_foot" if leaf.endswith("_left") else "r_foot"
            feet.append((leaf,body,shape.located(loc)))
    left = [part for part in feet if part[1]=="l_foot"]
    right = [part for part in feet if part[1]=="r_foot"]
    if len(left)!=3 or len(right)!=3:
        raise ValueError("Expected a print, a toe and a heel on each side")
    records, detail = [], []
    for pack in SCALE:
        with (ROOT/"configs"/f"selection_{pack}.json").open() as config:
            selected = json.load(config)["selected"]
        name = f"calibrated_{pack}_C_{selected}_straight_20_rep_nominal_81031_0_cmd*.npz"
        file = next((ROOT/"handoff/matched_speed_500Hz").glob(name))
        m = model(dict(pack=pack))
        d = mj.MjData(m)
        mj.mj_forward(m,d)
        neutral_pos = d.xpos.copy() * 1000
        neutral_rot = d.xmat.copy().reshape(-1,3,3)
        with np.load(file) as trace:
            qpos, gap, hit = trace["qpos"], trace["gap"], trace["hit"]
            selections={"minimum simulated gap":int(np.argmin(gap))}
            if hit.max() > .1:
                selections["peak simulated foot contact"] = int(np.argmax(hit))
            for reason,k in selections.items():
                d.qpos[:] = qpos[k]
                mj.mj_kinematics(m,d)
                rot = d.xmat.reshape(-1,3,3) @ neutral_rot.transpose(0,2,1)
                tr = d.xpos*1000 - np.einsum("bij,bj->bi",rot,neutral_pos)
                current = {}
                for part,body,solid in feet:
                    j=m.body(body).id
                    current[part]=solid.moved(location(rot[j],tr[j]))
                group=[]
                meta=dict(pack=pack,case_id=file.stem,reason=reason,t_s=k*.002,
                          simulated_signed_gap_mm=np.asarray(gap[k]).item()*1000,simulated_foot_force_N=np.asarray(hit[k]).item())
                for a,_,_ in left:
                    for b,_,_ in right:
                        x,y=current[a],current[b]
                        distance=x.distance(y)
                        overlap=x.intersect(y).Volume() if distance < .015 else 0.
                        group.append(dict(**meta,part_L=a,part_R=b,STEP_gap_mm=distance,STEP_overlap_mm3=overlap))
                detail.extend(group)
                bare=next(r for r in group if r["part_L"].startswith("print_") and r["part_R"].startswith("print_"))
                worst=min(group,key=lambda r:(r["STEP_gap_mm"],-r["STEP_overlap_mm3"]))
                parts=("heel","toe","print","motor_mount","idler_mount")
                mj.mj_forward(m,d)
                near=min((mj.mj_geomDistance(m,d,m.geom("cad_l_"+a).id,m.geom("cad_r_"+b).id,.08,None)*1000,a,b) for a in parts for b in parts)
                records.append(dict(**meta,printed_left=bare["part_L"],printed_right=bare["part_R"],
                    STEP_gap_mm=bare["STEP_gap_mm"],STEP_overlap_mm3=bare["STEP_overlap_mm3"],
                    shoe_inclusive_STEP_gap_mm=worst["STEP_gap_mm"],shoe_inclusive_max_overlap_mm3=max(r["STEP_overlap_mm3"] for r in group),
                    nearest_STEP_L=worst["part_L"],nearest_STEP_R=worst["part_R"],nearest_sim_L=near[1],nearest_sim_R=near[2],replayed_sim_gap_mm=near[0]))
    writecsv(ROOT/"evidence/CAD_matched_foot_parts.csv",detail)
    writecsv(ROOT/"evidence/CAD_matched_feet.csv",records)
    for r in records:
        print(r["pack"],r["reason"],r["t_s"],r["STEP_gap_mm"],r["STEP_overlap_mm3"])


if __name__=="__main__":
    main()
