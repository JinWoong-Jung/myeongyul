"""Publication-size figures from registered episodes and exact, archived sensor histories."""
import os
from pathlib import Path
os.environ["MPLCONFIGDIR"]=str(Path(__file__).resolve().parents[2]/"p631scratch"/"mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from tabulate631 import *
D=ROOT/"data";F=ROOT/"figures";C=["#215a84","#cd5d38","#268175","#714185","#a47b14","#69767c","#ba4763","#393f89"]
plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,"figure.dpi":120,"savefig.dpi":170,"axes.grid":True,"axes.axisbelow":True,"grid.alpha":.17})
def panel(rows,cols,size=(12,6.8)):return plt.subplots(rows,cols,figsize=size,constrained_layout=True,squeeze=False)
def end(fig,title,name):fig.suptitle(title,fontsize=15,fontweight="bold",color="#193e52");fig.savefig(F/(name+".png"));plt.close(fig)
def bars(ax,s,title,unit,target=None):
    ax.bar(np.arange(len(s)),s.values,color=[C[i%len(C)] for i in range(len(s))]);ax.set_xticks(np.arange(len(s)),s.index,rotation=26,ha="right",fontsize=8);ax.set_title(title);ax.set_ylabel(unit)
    if target is not None:ax.axhline(target,color="#9d2e34",lw=1,ls="--",label="exploratory target");ax.legend(fontsize=7)
def trace(f):
    with np.load(f) as z:return {k:z[k] for k in z.files}
def main():
    opts=json.loads((ROOT/"configs/final_freeze.json").read_text());sel=opts["selected"];p=read(D/"final_policy_comparison.csv").set_index("policy");g=read(D/"gait_quality_summary.csv")
    tr=ROOT/"traces";original=trace(next(tr.glob("repro_K210_C_0_straight*.npz")));prev=trace(next(tr.glob("repro_K210_C_250000_straight*.npz")));final=trace(next(tr.glob("holdout_instrumented_*_straight_rep_*_0_nominal*.npz")))
    three=[("Original replay",original),("Previous 250k replay",prev),("Selected ("+sel+")",final)];fig,ax=panel(3,2,(13,9))
    for i,(label,z) in enumerate(three):
        ix=np.arange(1600,min(2201,len(z["q"])));t=ix*.002;m=json.loads(str(z["info"]))["kg"]
        ax[0,0].plot(t,np.rad2deg(z["q"][ix,4]),label=label,color=C[i]);ax[0,1].plot(t,z["raw"][ix,2],label=label,color=C[i])
        ax[1,0].plot(t,1000*(z["com"][ix,0]-z["l_pos"][ix,0]),color=C[i]);ax[1,1].plot(t,z["l_linvel"][ix,2],color=C[i]);ax[2,0].plot(t,np.rad2deg(z["dq"][ix,4]),color=C[i]);ax[2,1].plot(t,z["grf"][ix,0]/(m*9.81),color=C[i])
    for a,t,y in zip(ax.ravel(),["Left knee posture","Left hip roll demand","CoM relative to left foot","Left foot vertical velocity","Left knee extension / flexion rate","Left vertical ground reaction"],["deg","N m","mm","m/s","deg/s","BW"]):a.set(title=t,ylabel=y,xlabel="recorded time (s)")
    ax[0,0].legend(fontsize=8);end(fig,"Matched-speed kinematics and load transfer","01_kinematics_and_landing")
    fig,ax=panel(3,2,(12,9))
    for i,(lbl,z) in enumerate(three):
        m=json.loads(str(z["info"]))["kg"];ix=np.arange(1500,min(2250,len(z["q"])));t=ix*.002;gr=z["grf"][ix]/(m*9.81)
        ax[i,0].plot(t,gr[:,0],color=C[0],label="Left");ax[i,0].plot(t,gr[:,1],color=C[1],label="Right");ax[i,0].fill_between(t,0,.65,where=(gr>=.05).all(1),color=C[2],alpha=.4);ax[i,0].axhline(.05,c="#333",ls=":",lw=.7);ax[i,0].set(title=lbl+" | contact",ylabel="BW",xlabel="time (s)")
        ax[i,1].plot(t,1000*(z["qpos"][ix,2]-z["qpos"][ix,2].mean()),label="pelvis height minus mean");rot=z["rot"][ix].reshape(-1,3,3);right=ax[i,1].twinx();right.plot(t,np.rad2deg(np.arctan2(rot[:,2,1],rot[:,2,2])),color=C[1]);right.set_ylabel("torso lateral tilt (deg)",color=C[1]);ax[i,1].set(title=lbl+" | body motion",xlabel="time (s)",ylabel="height relative to mean (mm)")
    ax[0,0].legend();end(fig,"Ground force, loaded overlap and torso motion","02_contact_and_posture")
    fig,ax=panel(2,2,(12,8));scr=read(D/"reward_experiment_registry.csv").set_index("policy");bars(ax[0,0],scr.impact_30ms_p95_BW,"Reward screens at +250k","landing P95 (BW)",1.8)
    d=read(D/"checkpoint_evaluation.csv")
    for i,run in enumerate(("pathA","pathB")):
        v=d[d.policy.str.startswith(run+"_")].sort_values("new_k")
        for a,col,y in [(ax[0,1],"impact_30ms_p95_BW","landing P95 (BW)"),(ax[1,0],"hip_roll_sat_pct","hip roll saturation (%)")]:
            a.plot(v.new_k/1000,v[col],"-o",color=C[i],label=run);a.set(xlabel="new transitions (million)",ylabel=y,title="Checkpoint validation");a.legend()
    sd=read(D/"training_seed_comparison.csv").set_index("policy");bars(ax[1,1],sd.impact_30ms_p95_BW,"Equal training dose across seeds","landing P95 (BW)",1.8)
    end(fig,"Training dose, reward design and independent seeds","03_training_and_seeds")
    fig,ax=panel(3,2,(13,11));j=read(D/"joint_load_summary.csv");inst=g[(g.scene=="straight")&(g.cond=="nominal")&(g.mass=="rep")&(g.goal==.2)];jj=j[j.case_id.isin(inst.case_id)]
    focus={"old0":"Original","old250":"Previous 250k",sel:"Selected +5M"}
    colors={key:plt.get_cmap("tab20")(index) for index,key in enumerate(p.index)}
    colors.update(dict(zip(focus,C[:3])))
    for pol,label in focus.items():
        by_joint=jj[jj.policy.eq(pol)].groupby("joint").mean(numeric_only=True).reindex(names)
        ax[0,0].plot(range(13),by_joint.sat_pct,marker=".",label=label,color=colors[pol])
        ax[2,0].plot(range(13),by_joint.rms_Nm,marker=".",label=label,color=colors[pol])
    for a,title,unit in ((ax[0,0],"Saturation at matched speed","clipped request (%)"),(ax[2,0],"Torque demand at matched speed","requested RMS torque (N m)")):
        a.set_xticks(range(13),names,rotation=42,ha="right",fontsize=7)
        a.set(title=title,ylabel=unit);a.legend(fontsize=7)
    phases=["left_single","double","right_single"]
    loads=read(D/"hip_roll_load_diagnostics.csv")
    loads=loads[loads.case_id.str.contains("straight_rep|straight_20_rep") & loads.joint.eq("l_hip_roll")]
    for i,(pol,label) in enumerate(focus.items()):
        source="old250000" if pol=="old250" else pol
        v=loads[loads.policy.eq(source)].groupby("phase").request_p95_Nm.mean().reindex(phases)
        ax[2,1].bar(np.arange(3)+(i-1)*.24,v,width=.22,label=label,color=colors[pol])
    ax[2,1].set_xticks(range(3),["Left only","Both loaded","Right only"])
    ax[2,1].set(title="Left hip roll by support phase",ylabel="absolute demand P95 (N m)");ax[2,1].legend(fontsize=7)
    for i,k in enumerate([2,4,5]):ax[0,1].scatter(final["dq"][1500::8,k],final["raw"][1500::8,k],s=3,alpha=.35,label=names[k],color=C[i])
    ax[0,1].set(title="Simultaneous requested operating points",xlabel="shaft rate (rad/s)",ylabel="requested torque (N m)");ax[0,1].legend()
    for i,pol in enumerate(p.index):
        if pol not in focus:continue
        fit=read(D/"development"/("cal_"+pol+".csv")).groupby("internal").speed_m_s.mean();ax[1,0].plot(fit.index,fit,".-",label=focus[pol],color=colors[pol])
    ax[1,0].axhline(.2,color="black",ls=":");ax[1,0].set(title="Independent command calibration",xlabel="internal command",ylabel="measured speed (m/s)");ax[1,0].legend(fontsize=6,ncol=2)
    for key,row in p.iterrows():
        ax[1,1].scatter(row.hip_roll_sat_pct,row.impact_30ms_p95_BW,s=24+3*row.both_support_pct,color=colors[key],label=focus.get(key,key),edgecolor="black" if key==sel else "none")
    ax[1,1].set(title="Load–impact trade-off (area scales with double support)",xlabel="hip roll saturation (%)",ylabel="landing P95 (BW)");ax[1,1].legend(fontsize=6,ncol=2,markerscale=.62)
    end(fig,"Servo demand and gait response in simulation","04_motor_map_and_tradeoffs")
    fig,ax=panel(2,2,(13,8));m=read(D/"mass_robustness_summary.csv");m=m[m.policy==sel].set_index("mass").reindex(["min","rep","max"]);i=np.arange(3)
    ax[0,0].errorbar(i,m.v_mean_m_s,yerr=[m.v_mean_m_s-m.v_min_m_s,m.v_max_m_s-m.v_mean_m_s],fmt="o",color=C[0]);ax[0,0].axhspan(.18,.22,alpha=.13,color=C[2]);ax[0,0].set_xticks(i,m.index);ax[0,0].set(title="Three design masses | min–max, 10 each",ylabel="forward speed (m/s)")
    v=read(D/"motor_model_sensitivity.csv").set_index("cond");bars(ax[0,1],v.target_safe/v.trials,"Servo and contact changes","safe speed fraction");ax[0,1].tick_params(axis="x",labelsize=6)
    for i,f in enumerate(sorted((D/"long_windows").glob("*_straight_*120.csv"))):
        h=read(f);ax[1,0].plot(h.t_start_s,h.forward_m_s,label="lead "+str(i),color=C[i]);ax[1,0].legend()
    ax[1,0].axhspan(.18,.22,color=C[2],alpha=.13);ax[1,0].set(title="120-second command | one-second windows",xlabel="time (s)",ylabel="forward speed (m/s)")
    for i,sc in enumerate(("small","large")):
        f=next(tr.glob("holdout_instrumented_*_"+sc+"_rep_*_0_nominal*.npz"));z=trace(f);rot=z["rot"].reshape(-1,3,3);t=np.arange(len(rot))*.002;ax[1,1].plot(t,np.rad2deg(np.arccos(np.clip(rot[:,2,2],-1,1))),label=sc,color=C[i])
    ax[1,1].axvline(4,c="black",ls=":");ax[1,1].set(xlim=(3,7),title="Lateral pulse and measured torso tilt",xlabel="time (s)",ylabel="tilt (deg)");ax[1,1].legend()
    end(fig,"Independent mass, uncertainty, endurance and push tests","05_robustness_and_disturbance")
    fig,ax=panel(2,2,(12.8,8));bus=read(D/"electrical_bus_estimates.csv");b=bus[bus.case_id.isin(inst.case_id)&bus.model.eq("higher_loss")&bus.branch.isin(["leg_L","leg_R"])].groupby("policy").peak_A.max();bars(ax[0,0],b,"Simultaneous branch demand estimate","peak A",2.5)
    cases=read(H/"Governing_Load_Cases.csv");w=cases[cases.criterion.eq("section_F_N")].set_index("load_class").replay_value.copy();old=read(ROOT/"evidence/previous_extremes_verified.csv");w.loc["legacy abnormal"]=old.loc[old.criterion=="peak_joint_force_N","recomputed"].iloc[0];bars(ax[0,1],w,"Section loads | case-class maxima","force (N)")
    bars(ax[1,0],p.force_weighted_slip_p95_mm_s,"Firm-load slip | 500 Hz","P95 mm/s")
    ratios=p.loc[sel,["knee_sat_pct","hip_roll_sat_pct","ankle_pitch_sat_pct","impact_30ms_p95_BW"]].astype(float).values/np.array([5,10,5,1.8]);bars(ax[1,1],pd.Series(ratios,index=["knee","hip roll","ankle pitch","landing"]),"Selected / exploration ceiling","ratio",1)
    end(fig,"Electrical, structural and gait design margins","06_power_structure_and_targets")
if __name__=="__main__":main()

