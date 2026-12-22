"""Measure world heading in the 18-second stand, turn and planned-stop cases."""
from experiment import *
def one(c):
    R,st,err,m=run(c);n=len(R["q"]);start=min(500,n//2);t=(n-1-start)*dt
    yaw=np.unwrap(R["rpy"][:,2].astype(float));angle=yaw[-1]-yaw[start]
    dp=R["com"][-1,:2]-R["com"][start,:2];goal=c.get("direction",[c["cmd"],0,0])
    r=dict(case_id=cid(c),model="V1_policy_aligned",policy="pi5_xc430",seed=c["seed"],pack=c["pack"],condition=c["condition"],
           lead=c["lead"],command_forward_m_s=goal[0],command_yaw_rad_s=goal[2],actual_yaw_rad_s=angle/max(t,dt),
           heading_change_deg=np.degrees(angle),net_xy_travel_m=np.linalg.norm(dp),survival_s=n*dt,outcome=st)
    return r
def main():
    cases=[config(**i["case"]) for i in json.loads((OUT/"evidence/case_plan.json").read_text()) if i["case"]["seconds"]==18]
    with ProcessPoolExecutor(max_workers=5) as p:rows=list(p.map(one,cases))
    writecsv(OUT/"data/maneuver_heading.csv",rows)
    print(len(rows),"maneuver headings",flush=True)
if __name__=="__main__":main()

