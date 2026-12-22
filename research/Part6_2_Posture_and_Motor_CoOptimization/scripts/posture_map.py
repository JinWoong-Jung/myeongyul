"""Static corner force equilibrium on both and single soles, with explicit foot pose and IK checks."""
from model62 import *
from static_solver import solve, poses
from scipy.optimize import least_squares
from scipy.spatial import ConvexHull
from scipy.spatial.transform import Rotation

def layouts():
    for k in (10,15,18,20,25,30):
        for stance in ("lr","l","r"):
            for roll in ((0,) if stance=="lr" else (0,5,10,15,20)):
                yield dict(stance=stance,knee=k,roll=roll)
    for stance in ("lr","l","r"):
        for k in (18,30):
            for pitch in (-3,0,3,6,9):yield dict(stance=stance,knee=k,pitch=pitch,roll=10 if stance!="lr" else 0,ik=True)
        for dx,dy in ((-10,0),(10,0),(0,-12),(0,12)):
            yield dict(stance=stance,knee=20,com_x_mm=dx,com_y_mm=dy,ik=True)
    for dw in (-10,10,20): yield dict(stance="lr",knee=20,width_mm=dw,ik=True)
    for toe in (-5,5,10): yield dict(stance="lr",knee=20,toe_deg=toe,ik=True)
    for dz in (-15,-10,-5,5,10,15):yield dict(stance="lr",knee=30,height_mm=dz,ik=True)
    for side in "lr": yield dict(stance=side,knee=25,roll=5,pitch=3,front_mm=15,ik=True)
def support(m,c):
    k=np.radians(c["knee"]);s=c["stance"]
    return np.asarray((poses.double_support(m,k) if s=="lr" else poses.single_support(m,s,k,tilt_rad=np.radians(c.get("roll",0)))).qpos)
def modify(m,x,c):
    s=c["stance"];d=mj.MjData(m);d.qpos[:]=x;mj.mj_forward(m,d)
    js=[m.joint(n).id for n in names[1:]];q=m.jnt_qposadr[js];ids=[m.site(a+"_sole_centre").id for a in "lr"]
    foot=d.site_xpos[ids].copy();rot=d.site_xmat[ids].copy().reshape(2,3,3)
    for j,sgn in enumerate((1,-1)):
        foot[j,0]+=sgn*c.get("width_mm",0)/2000
        if s!="lr" and "lr"[j]!=s:foot[j,1]-=c.get("front_mm",0)/1000
        rot[j]=Rotation.from_rotvec([0,0,sgn*np.radians(c.get("toe_deg",0))]).as_matrix()@rot[j]
    com=d.subtree_com[0,:2].copy()+np.array([c.get("com_x_mm",0),c.get("com_y_mm",0)])/1000
    # Match foot WCS; positive pitch rotates the torso toward design -Y, the robot's forward direction.
    quat=x[[4,5,6,3]];r=Rotation.from_rotvec([np.radians(c.get("pitch",0)),0,0])*Rotation.from_quat(quat)
    quat=r.as_quat();d.qpos[3:7]=quat[[3,0,1,2]]
    y0=np.r_[x[:3],x[q]]; bounds=m.jnt_range[js]
    def fun(y):
        d.qpos[:3]=y[:3];d.qpos[q]=y[3:];mj.mj_forward(m,d)
        angular=Rotation.from_matrix(rot.transpose(0,2,1)@d.site_xmat[ids].reshape(2,3,3)).as_rotvec()
        if "height_mm" in c:target=d.qpos[2]-x[2]-c["height_mm"]/1000
        else:
            knees=d.qpos[q[[3,9]]];which=0 if s=="l" else 1
            target=.08*((knees.mean() if s=="lr" else knees[which])-np.radians(c["knee"]))
        return np.r_[(d.site_xpos[ids]-foot).ravel(),.08*angular.ravel(),d.subtree_com[0,:2]-com,target]
    sol=least_squares(fun,y0,bounds=(np.r_[np.full(3,-1),bounds[:,0]],np.r_[np.full(3,1),bounds[:,1]]),max_nfev=160,
                      xtol=2e-9,ftol=2e-9,gtol=2e-9)
    miss=max(abs(fun(sol.x)))
    if miss>.00035:raise ValueError(f"IK residual {1000*miss:.3f} mm-equivalent")
    return d.qpos.copy(),miss
def main():
    m=model({});ids=[m.joint(n).id for n in names];vs=m.jnt_dofadr[ids];qs=m.jnt_qposadr[ids];rows=[];jt=[]
    for i,c in enumerate(layouts()):
        s=c["stance"];row=dict(case_id=f"STATIC{i:03}",model="V1_policy_aligned",policy="static",seed="deterministic",**c)
        try:
            x=support(m,c);x,miss=modify(m,x,c) if c.get("ik") else (x,0)
            tau,res,F,dz,d=solve(m,x,s)
            pj=[m.site(f"{side}_sole_corner_{j}").id for side in s for j in range(4)]
            hull=ConvexHull(d.site_xpos[pj,:2]);support_margin=min(-(hull.equations[:,:2]@d.subtree_com[0,:2]+hull.equations[:,2]))*1000
            gap=min(d.sensordata[m.sensor(f"cad_gap_{j}").adr[0]] for j in range(25))*1000
            if dz>.0005 or min(d.site_xpos[pj,2])<-.0005 or gap<0 or res>1e-5:raise ValueError(f"contact/equilibrium dz={dz:.5g} gap={gap:.4g} residual={res:.4g}")
            idx=1 if s=="r" else 0
            hip=2+6*idx;knee=4+6*idx
            imu=d.site_xmat[m.site("imu").id].reshape(3,3)
            row.update(ok=True,root_residual_SI=res,corner_height_spread_mm=dz*1000,ik_residual_mm=miss*1000,
                       hip_height_mm=float(d.xanchor[ids[hip],2]*1000),q_knee_deg=np.degrees(x[qs[knee]]),
                       gap_mm=gap,support_margin_mm=support_margin,head_tilt_deg=np.degrees(np.arccos(np.clip(imu[2,2],-1,1))),
                       knee_abs_Nm=abs(tau[vs[knee]]),hip_roll_abs_Nm=abs(tau[vs[hip]]),hip_pitch_abs_Nm=abs(tau[vs[hip+1]]),
                       ankle_pitch_abs_Nm=abs(tau[vs[knee+1]]),ankle_roll_abs_Nm=abs(tau[vs[knee+2]]),corner_normal_N=json.dumps(F.tolist()),
                       com_x_mm=d.subtree_com[0,0]*1000,com_y_mm=d.subtree_com[0,1]*1000,com_z_mm=d.subtree_com[0,2]*1000)
            for j,n in enumerate(names):jt.append(dict(case_id=row["case_id"],joint=n,tau_Nm=tau[vs[j]],q_deg=np.degrees(x[qs[j]])))
        except (ValueError,RuntimeError) as e:row.update(ok=False,reason=str(e))
        rows.append(row)
    (OUT/"data").mkdir(exist_ok=True);writecsv(OUT/"data/static_posture_map.csv",rows);writecsv(OUT/"data/static_joint_loads.csv",jt)
    print("static",len(rows),sum(r["ok"] for r in rows))
if __name__=="__main__":main()

