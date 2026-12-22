"""Scientific figures from measured traces and controlled comparisons."""
from candidates import *
import os
os.environ["MPLCONFIGDIR"]=str(TEMP/"mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
FIG=OUT/"figures";COL=["#007680","#d26736","#425d91","#845991","#73913b","#3c454c"]
plt.rcParams.update({"figure.dpi":135,"font.size":9,"axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.alpha":.18})
def save(f,name):
    f.tight_layout(pad=1.3);f.savefig(FIG/(name+".png"),bbox_inches="tight");plt.close(f)
def main():
    trace=next(f for f in (OUT/"traces").glob("legacy_S0_stock*0.45_20_0*.npz") if not f.stem.endswith("_ground"))
    with np.load(trace) as z:
        t=z["time_s"];m=(t>=4)&(t<=5.45);q=np.degrees(z["q"]);dq=z["dq"]
        f,ax=plt.subplots(3,2,figsize=(11,7))
        for s,co,lab in ((0,COL[0],"left"),(1,COL[1],"right")):
            k,r=4+6*s,2+6*s
            ax[0,0].plot(t[m],q[m,k],c=co,label=lab)
            ax[1,0].plot(t[m],z["raw"][m,k],c=co);ax[1,0].plot(t[m],z["applied"][m,k],c=co,ls=":",alpha=.8)
            ax[2,0].plot(t[m],z["grf_z"][m,s]/(2.82938*9.81),c=co)
            ax[0,1].scatter(q[500::8,k],z["raw"][500::8,k],s=1,alpha=.25,c=co)
            ax[1,1].scatter(dq[500::8,k]*30/np.pi,z["raw"][500::8,k],s=1,alpha=.25,c=co)
            ax[2,1].scatter(z["grf_z"][500::8,s]/(2.82938*9.81),abs(z["raw"][500::8,r]),s=1,alpha=.25,c=co)
        ax[0,0].legend();ax[0,0].set_ylabel("Knee flexion (deg)");ax[1,0].set_ylabel("Knee demand / applied (N m)");ax[2,0].set(ylabel="Vertical GRF / weight",xlabel="Time (s)")
        for a,xx,yy in zip(ax[:,1],["Knee flexion (deg)","Knee speed (rpm)","Stance force / weight"],["Knee demand (N m)","Knee demand (N m)","|Hip roll demand| (N m)"]):a.set(xlabel=xx,ylabel=yy)
        save(f,"baseline_joint_and_landing")
    stat=csvd("static_posture_map");stat=stat[stat.ok];f,ax=plt.subplots(2,2,figsize=(9.2,6.4))
    for i,(st,lab) in enumerate((("lr","Double"),("l","Left single"),("r","Right single"))):
        g=stat[(stat.stance==st)&(stat.roll==0)&stat.ik.isna()].sort_values("knee")
        ax[0,0].plot(g.hip_height_mm,g.knee_abs_Nm,"o-",c=COL[i],label=lab)
        g=stat[(stat.stance==st)&(stat.knee==30)&stat.ik.isna()]
        ax[0,1].plot(g.roll,g.hip_roll_abs_Nm,"o-",c=COL[i])
        g=stat[(stat.stance==st)&(stat.knee==30)&stat.pitch.notna()&stat.front_mm.isna()].sort_values("pitch")
        ax[1,0].plot(g.pitch,g.knee_abs_Nm,"o-",c=COL[i]);ax[1,1].plot(g.pitch,g.ankle_pitch_abs_Nm,"o-",c=COL[i])
    ax[0,0].legend();ax[0,0].set(xlabel="Hip axis height (mm)",ylabel="|Knee static torque| (N m)")
    ax[0,1].set(xlabel="Lean toward support (deg)",ylabel="|Hip roll static torque| (N m)")
    ax[1,0].set(xlabel="Forward pitch (deg)",ylabel="|Knee torque| (N m)");ax[1,1].set(xlabel="Forward pitch (deg)",ylabel="|Ankle pitch torque| (N m)")
    save(f,"static_posture")
    cross=csvd("posture_motor_cross_comparison");f,ax=plt.subplots(2,2,figsize=(10.4,6.1))
    for pkg,mot,co in (("S0","legacy",COL[0]),("KR","NT",COL[1]),("KRP","NT",COL[2])):
        g=loc(cross,pack=pkg,motor=mot,pose="stock",lead=0,cmd=.45,seconds=8).sort_values("hz")
        ax[0,0].plot(g.hz,g.actual_m_s,"o-",color=co,label=pkg+" "+mot);ax[0,1].plot(g.hz,g.step_length_m*1000,"o-",color=co)
    ax[0,0].legend();ax[0,0].set(xlabel="Commanded gait frequency (Hz)",ylabel="Actual forward speed (m/s)")
    ax[0,1].set(xlabel="Gait frequency (Hz)",ylabel="Forward length / contact event (mm)")
    g=cross[(cross.motor=="legacy")&(cross.cmd==.45)&(cross.lead==0)&(cross.hz==1.5)&(cross.pose.isin(["stock","sole_firm","sole_soft","shallow","shift"]))].copy()
    g=g.sort_values("seconds").drop_duplicates("pose",keep="last");x=np.arange(len(g));ax[1,0].bar(x,g.grf_peak_bw,color=COL[0]);ax[1,1].bar(x,g.foot_centre_slip_p95_m_s*1000,color=COL[2])
    for a in ax[1]:a.set_xticks(x,g.pose,rotation=12)
    ax[1,0].set_ylabel("Peak GRF / weight");ax[1,1].set_ylabel("Foot-centre slip P95 (mm/s)")
    save(f,"cadence_sole_and_posture")
    curves=csvd("motor_torque_speed_curves");f,ax=plt.subplots(2,2,figsize=(10.5,7))
    for i,(s,g) in enumerate(curves.groupby("code")):ax[0,0].plot(g.scenario_11p024_rpm,g.scenario_11p024_Nm,label=s,color=COL[i])
    ax[0,0].legend(ncol=2);ax[0,0].set(xlabel="Speed (rpm)",ylabel="Drive torque (N m)",title="Digitized curve, 11.024 V scenario")
    e=csvd("final_candidate_summary")
    for a,pack,axis in ((ax[0,1],"K210",4),(ax[1,0],"KR",2),(ax[1,1],"KRP",3)):
        row=e[e.candidate_id==pack].iloc[0];k=row.case_ids.split(" | ")[0]
        with np.load(OUT/"traces"/(k+".npz")) as z:
            rpm=z["dq"][500::3,axis]*30/np.pi;tor=z["raw"][500::3,axis];drive=rpm*tor>=0
            a.scatter(abs(rpm[~drive]),abs(tor[~drive]),s=2,alpha=.23,c="#aaaaaa",label="braking")
            a.scatter(abs(rpm[drive]),abs(tor[drive]),s=2,alpha=.28,c=COL[0],label="motoring")
        s=motors(pack)[axis];g=curves[curves.code==s];a.plot(g.scenario_11p024_rpm,g.scenario_11p024_Nm,c=COL[1],label=s+" curve")
        a.set(xlabel="Absolute speed (rpm)",ylabel="Absolute demand (N m)",title=pack+" / "+names[axis]);a.legend(fontsize=7)
    save(f,"curves_and_operating_points")
    g=e[e.candidate_id.isin(["K210","KA","KR","KRP","K350"])];x=np.arange(len(g));f,ax=plt.subplots(2,3,figsize=(13,7))
    for i,j in enumerate(("knee","hip_roll","hip_pitch","ankle_pitch","ankle_roll")):ax[0,0].plot(x,g[j+"_clip_pct"],"o-",label=j,color=COL[i])
    ax[0,0].legend(fontsize=7,ncol=2);ax[0,0].set_ylabel("Clipped samples (%)")
    ax[0,1].vlines(x,g.min_actual_m_s,g.max_actual_m_s,color=COL[0],lw=5);ax[0,1].scatter(x,g.min_actual_m_s,c=COL[1]);ax[0,1].axhline(.2,ls="--",c="#444");ax[0,1].set_ylabel("Actual speed, both leads (m/s)")
    ax[0,2].bar(x,g.whole_kg-2.82938,color=COL[2]);ax[0,2].set_ylabel("Added whole-body mass (kg)")
    ax[1,0].bar(x,g.largest_branch_peak_A,color=COL[1]);ax[1,0].axhline(2.5,ls="--",color="#555");ax[1,0].set_ylabel("Torque-equivalent leg peak (A)")
    for a in list(ax.flat)[:4]:a.set_xticks(x,g.candidate_id)
    for _,row in g.iterrows():
        ax[1,1].scatter(row.lower_13_motor_KRW/1e6,row.hip_roll_clip_pct,s=50);ax[1,1].annotate(row.candidate_id,(row.lower_13_motor_KRW/1e6,row.hip_roll_clip_pct),fontsize=8)
    ax[1,1].set(xlabel="13 motors (million KRW)",ylabel="Hip roll clipping (%)")
    for p,co in (("S0",COL[0]),("K210",COL[1]),("KRP",COL[2])):
        g2=loc(cross,pack=p,motor="NT",cmd=.45,seconds=20,lead=0);g2=g2[g2.pose.isin(["stock","shallow"])].sort_values("pose",ascending=False)
        ax[1,2].plot(g2.pose,g2.actual_m_s,"o-",label=p,color=co)
        failed=g2[g2.outcome!="complete"]
        if len(failed):ax[1,2].scatter(failed.pose,failed.actual_m_s,marker="x",s=64,c="#333",label="startup fall")
    ax[1,2].legend();ax[1,2].set_ylabel("Common-command A/B/C/D speed (m/s)")
    save(f,"packages_and_tradeoffs")
    f,ax=plt.subplots(1,2,figsize=(8.5,3.5))
    ax[0].bar(["70 cm VALUE-B","60 cm V1"],[3.734,2.82938],color=COL[:2]);ax[0].set_ylabel("Whole mass (kg)")
    ax[1].bar(["70 cm VALUE-B","60 cm V1"],[344,279.08],color=COL[:2]);ax[1].set_ylabel("Reference CoM height (mm)")
    save(f,"legacy_mass_reference")
    f,a=plt.subplots(figsize=(9,3.6))
    groups=["S0","K210","KA","KR","KRP"];cols=[0,1,2,3,4,5,6]
    codes=["XL","XC","M210","M350"]
    from matplotlib.colors import ListedColormap
    mat=np.array([[codes.index(motors(pkg)[k]) for k in cols] for pkg in groups])
    a.imshow(mat,cmap=ListedColormap(["#d3e1e7","#92bbc0","#d5a263","#718bad"]),vmin=-.5,vmax=3.5,aspect="auto")
    for i in range(len(groups)):
        for j in range(len(cols)):a.text(j,i,codes[mat[i,j]],ha="center",va="center",color="#172635")
    a.set_yticks(range(len(groups)),groups);a.set_xticks(range(len(cols)),["Waist yaw","Hip yaw","Hip roll","Hip pitch","Knee","Ankle pitch","Ankle roll"])
    a.set_title("Lower and waist motor map  |  L/R legs use the same SKU");a.grid(False)
    save(f,"joint_motor_map")
if __name__=="__main__":main()

