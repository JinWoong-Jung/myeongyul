import os
from engine import *
os.environ["MPLCONFIGDIR"]=str(TMP/"mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from metrics import events
from videos import pick
packs=list(SCALE);colors=dict(zip(packs,["#247479","#bc5933","#555d94"]))
plt.rcParams.update({"font.family":"DejaVu Sans","axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.alpha":.18,"font.size":9,"axes.labelsize":9,"figure.facecolor":"white"})
def read(k):return pd.read_csv(ROOT/k)
def finish(fig,no,name,title):
    fig.suptitle(title,x=.08,ha="left",fontsize=14,fontweight="bold")
    fig.tight_layout(rect=(0,0,1,.945));fig.savefig(ROOT/"figures"/f"{no:02d}_{name}.png",dpi=155,bbox_inches="tight");plt.close(fig)
def attrs(ax,x,y):ax.set_xlabel(x);ax.set_ylabel(y)
def main():
    e=read("data/episodes.csv");s=read("Candidate_Comparison.csv").set_index("pack");v=read("Checkpoint_Evaluation.csv");j=read("data/joint_loads.csv")
    def path(p,scene="straight",which="selected"):
        best=int(s.loc[p,"selected"]);learned=int(s.loc[p,"best_trained"])
        if which=="old":return pick(p,0,scene,split="before")
        if which=="trained" and learned!=best:return pick(p,learned,scene,split="before")
        return pick(p,best,scene)
    def fetch(p,scene="straight",which="selected"):
        f=path(p,scene,which)
        with np.load(f) as z:return {k:z[k] for k in ("q","dq","raw","applied","qpos","com","rot","grf","mode","l_pos","r_pos","joint_wrench_anchor_axis","gap","hit")}
    fig,axes=plt.subplots(3,1,figsize=(8.4,6.3),sharex=True)
    for p in packs:
        t=read("training_logs/"+p+"_C.csv");x=t.transitions/1e3
        for ax,y in zip(axes,[t.reward,t.falls/2.5,t.speed_error_abs]):ax.plot(x,y.rolling(10,min_periods=1).mean(),color=colors[p],label=p)
    for ax,lab in zip(axes,["Reward / transition","Falls / 1,000 transitions","Velocity MAE (m/s)"]):ax.set_ylabel(lab)
    axes[0].legend(ncol=3);axes[-1].set_xlabel("New transitions (thousands), 10-update trailing mean")
    finish(fig,1,"learning","PPO learning on the three motor packages")
    fig,ax=plt.subplots(figsize=(7.5,3.6));ax.axhspan(.18,.22,color="#ddebdc")
    for p in packs:
        g=v[v.pack==p];ax.plot(g.step/1000,g.speed020_mean_survivors,"o-",color=colors[p],label=p)
        ax.fill_between(g.step/1000,g.speed020_min_survivors,g.speed020_max_survivors,color=colors[p],alpha=.09)
    attrs(ax,"New transitions (thousands)","Fixed-heading CoM displacement (m/s)");ax.legend(ncol=3);finish(fig,2,"checkpoint_speed","0.20 m/s validation trials: speed among survivors")
    fig,axes=plt.subplots(1,2,figsize=(9,3.5))
    for p in packs:
        g=v[v.pack==p]
        for ax,k in zip(axes,["survival_pct","falls"]):ax.plot(g.step/1000,g[k],"o-",color=colors[p],label=p)
    attrs(axes[0],"New transitions (thousands)","20 s survival (%)");attrs(axes[1],"New transitions (thousands)","Falls / 20 trials");axes[0].legend()
    finish(fig,3,"checkpoint_falls","Survival and falls at each checkpoint")
    fig,axes=plt.subplots(3,2,figsize=(8,7.5),sharex=True,sharey=True)
    for r,p in enumerate(packs):
        for col,what in enumerate(["old","trained"]):
            z=fetch(p,which=what);a=axes[r,col];w=z["joint_wrench_anchor_axis"].reshape(-1,13,12)
            for t,alpha in [(0.38,.28),(.54,.55),(.72,1.)]:
                ix=min(len(w)-1,int(t/.002));cy=z["com"][ix,1]
                for side,jj in enumerate(([3,4,5],[9,10,11])):
                    foot=z[["l_pos","r_pos"][side]][ix];xy=np.vstack([w[ix,jj,6:9],foot])
                    a.plot(-(xy[:,1]-cy)*1000,xy[:,2]*1000,"o-",color=["#096773","#d47d3d"][side],alpha=alpha,ms=2)
            a.set_aspect("equal");a.set_title(p+" | "+("original" if col==0 else f"trained {int(s.loc[p,'best_trained'])//1000}k"));attrs(a,"Forward rel. CoM (mm)","Height (mm)")
    finish(fig,4,"posture","Sagittal posture at 0.38, 0.54 and 0.72 s")
    fig,axes=plt.subplots(1,2,figsize=(9,3.7));fig6,axes6=plt.subplots(1,3,figsize=(11,3.5),sharey=True)
    for n,p in enumerate(packs):
        z=fetch(p);E=[a for a,b in events(z["grf"][:,0]>=.05*s.loc[p,"mass_kg"]*9.81) if a>=1500];phase=np.linspace(0,100,101)
        for ax,k in zip(axes,["q","dq"]):
            cycles=[np.interp(phase,np.linspace(0,100,b-a),np.degrees(z[k][a:b,4])) for a,b in zip(E,E[1:]) if b-a>20]
            if cycles:ax.plot(phase,np.median(cycles,axis=0),label=p,color=colors[p])
        for what,style in [("old","--"),("trained","-")]:
            zz=fetch(p,which=what);ev=[a for a,b in events(zz["grf"][:,0]>=.05*s.loc[p,"mass_kg"]*9.81) if a>=1500 and a+60<=len(zz["q"])]
            if ev:axes6[n].plot(np.arange(60)*2,np.median([zz["raw"][a:a+60,4] for a in ev],axis=0),style,label=what,color=colors[p],alpha=.65 if what=="old" else 1)
        axes6[n].set_title(p);axes6[n].set_xlabel("After touchdown (ms)");axes6[n].legend()
    attrs(axes[0],"Left stride (%)","Knee angle (deg)");attrs(axes[1],"Left stride (%)","Knee velocity (deg/s)");axes[0].legend();axes6[0].set_ylabel("Left knee demand (Nm)")
    finish(fig,5,"knee_phase","Selected policy: left-knee angle and velocity across a stride");finish(fig6,6,"landing_extension","Landing and re-extension: median signed knee demand")
    nom=e[(e.split=="final")&(e.goal==.2)&(e.scene=="straight")&(e.mass=="rep")&(e.cond=="nominal")&(e.complete==1)]
    joint=j.merge(nom[["case_id","pack"]],on="case_id")
    def heat(ax,key,fmt=".2f",limit=None,cmap="YlGnBu"):
        t=joint.pivot_table(index="pack",columns="joint",values=key).reindex(index=packs,columns=names)
        im=ax.imshow(t,aspect="auto",cmap=cmap,vmin=0,vmax=limit);ax.set_xticks(range(13),names,rotation=45,ha="right",fontsize=7);ax.set_yticks(range(3),packs)
        for i in range(3):
            for k in range(13):
                val=t.iloc[i,k]
                if np.isfinite(val):ax.text(k,i,format(val,fmt),ha="center",va="center",fontsize=6,color="white" if val>im.get_clim()[1]*.58 else "#152f3b")
        ax.grid(False);return im
    fig,axes=plt.subplots(2,1,figsize=(10,5.2));mx=joint.p99_Nm.max()
    for ax,k,title in zip(axes,["rms_Nm","p99_Nm"],["RMS (Nm)","P99 absolute demand (Nm)"]):heat(ax,k,limit=mx);ax.set_title(title,loc="left")
    finish(fig,7,"joint_load","Joint torque demand: representative mass, completed 0.20 m/s target trials")
    fig,ax=plt.subplots(figsize=(10,2.8));heat(ax,"sat_pct",".1f",cmap="YlOrRd");finish(fig,8,"joint_saturation","Demand outside speed-dependent torque bounds (% of samples)")
    fig,axes=plt.subplots(3,3,figsize=(10,7))
    for i,p in enumerate(packs):
        z=fetch(p);grid,hold,free=envelope(p)
        for a,jj in zip(axes[i],[4,5,2]):
            a.scatter(z["dq"][::15,jj],z["raw"][::15,jj],s=2,color="#b58672",alpha=.38,label="demand");a.scatter(z["dq"][::15,jj],z["applied"][::15,jj],s=1.8,color=colors[p],alpha=.55,label="applied")
            sp=np.linspace(0,free[jj],240);cap=np.interp(sp,np.arange(1201)/100,grid[jj]);a.plot(sp,cap,color="#252c32",lw=1);a.plot(-sp,-cap,color="#252c32",lw=1)
            a.plot(sp,-np.full_like(sp,hold[jj]),":",color="#252c32");a.plot(-sp,np.full_like(sp,hold[jj]),":",color="#252c32");a.set_title(p+" / "+names[jj]);attrs(a,"rad/s","Nm")
    axes[0,0].legend(fontsize=6);finish(fig,9,"torque_speed","Motoring and braking limits at 11.024 V")
    fig,axes=plt.subplots(3,1,figsize=(8.6,5.5),sharex=True)
    for ax,p in zip(axes,packs):
        z=fetch(p);t=np.arange(len(z["grf"]))* .002;mask=(t>=3)&(t<=5)
        for k,col in [(0,"#0a7079"),(1,"#bd643b")]:ax.plot(t[mask],z["grf"][mask,k]/(s.loc[p,"mass_kg"]*9.81),color=col,label=["left","right"][k])
        ax.axhline(.05,ls=":",color="k");ax.set_ylabel(p+" | BW")
    axes[0].legend(ncol=2);axes[-1].set_xlabel("Time (s)");finish(fig,10,"contacts","Right and left sole normal force")
    fig,axes=plt.subplots(1,2,figsize=(8,3.5))
    for ax,k,lab in zip(axes,["impact_30ms_p95_BW","force_weighted_slip_p95_mm_s"],["30 ms strike peak P95 (BW)","Loaded contact-point slip P95 (mm/s)"]):
        g=nom.groupby("pack")[k].mean().reindex(packs);ax.bar(packs,g,color=[colors[p] for p in packs]);ax.set_ylabel(lab)
    axes[0].axhline(1.8,ls="--",color="k");finish(fig,11,"landing_slip","Landing impact and force-weighted contact slip")
    fig,axes=plt.subplots(3,1,figsize=(8.5,5.7),sharex=True)
    for p in packs:
        z=fetch(p);r=z["rot"].reshape(-1,3,3);t=np.arange(len(r))*.002;mask=(t>=3)&(t<5)
        for ax,y in zip(axes,[np.degrees(np.arctan2(r[:,2,1],r[:,2,2])),np.degrees(np.arcsin(np.clip(-r[:,2,0],-1,1))),z["qpos"][:,2]*1000]):ax.plot(t[mask],y[mask],color=colors[p],label=p,lw=1)
    for ax,lab in zip(axes,["Torso roll (deg)","Torso pitch (deg)","Pelvis origin z (mm)"]):ax.set_ylabel(lab)
    axes[0].legend(ncol=3);axes[2].set_xlabel("Time (s)");finish(fig,12,"trunk_pelvis","Torso motion and pelvis height")
    fig,axes=plt.subplots(1,3,figsize=(10,3),sharey=True)
    nn=e[(e.split=="final")&(e.cond=="nominal")&(e.scene=="straight")].copy();nn["pass"]=(nn.complete==1)&((nn.speed_m_s/nn.goal-1).abs()<=.1)
    for ax,p in zip(axes,packs):
        t=nn[nn.pack==p].pivot_table(index="mass",columns="goal",values="pass",aggfunc="sum").reindex(["min","rep","max"])
        ax.imshow(t,vmin=0,vmax=4,cmap="YlGnBu",aspect="auto");ax.set_xticks(range(4),[".05",".10",".15",".20"]);ax.set_yticks(range(3),["1.394","1.497","1.606"]);ax.set_title(p);ax.grid(False);ax.set_xlabel("Target (m/s)")
        for i in range(3):
            for k in range(4):ax.text(k,i,f"{int(t.iloc[i,k])}/4",ha="center",va="center",color="white" if t.iloc[i,k]>=3 else "black")
    axes[0].set_ylabel("Upper mass (kg)");finish(fig,13,"mass","20 s completion and speed within ±10%, both leads and two seeds")
    fig,axes=plt.subplots(2,2,figsize=(9,5.3),sharex=True)
    for i,sc in enumerate(("small","large")):
        for p in packs:
            z=fetch(p,sc);t=np.arange(len(z["q"]))* .002;sel=(t>=3)&(t<=8);r=z["rot"].reshape(-1,3,3);tilt=np.degrees(np.arccos(np.clip(r[:,2,2],-1,1)))
            axes[0,i].plot(t[sel],tilt[sel],color=colors[p],label=p);vel=np.full(len(t),np.nan)
            if len(t)>250:vel[250:]=-(z["com"][250:,1]-z["com"][:-250,1])/.5
            axes[1,i].plot(t[sel],vel[sel],color=colors[p])
        for ax in axes[:,i]:ax.axvspan(4,4.08,color="#bdbdbd")
        axes[0,i].set_title("4 N | continue" if i==0 else "12 N | controlled stop")
        axes[1,i].set_xlabel("Time (s), lines end at episode termination")
    axes[0,0].set_ylabel("Tilt (deg)");axes[1,0].set_ylabel("0.5 s forward speed (m/s)");axes[0,0].legend();finish(fig,14,"push","Torso impulse response and attempted recovery")
    fig,ax=plt.subplots(figsize=(7.4,3.5))
    for p in packs:
        x=s.loc[p];ax.scatter(x.lower13_KRW/1e6,100*x.nominal_range_pass/x.nominal_range_attempts,s=90,c=colors[p]);ax.annotate(p,(x.lower13_KRW/1e6,100*x.nominal_range_pass/x.nominal_range_attempts),xytext=(4,7),textcoords="offset points")
    ax.set_ylim(-8,118);attrs(ax,"Installed 13-axis motor cost, one robot (million KRW)","Mass-range target successes (%)");finish(fig,15,"cost","Motor cost and successful 0.20 m/s target trials")
    fig,ax=plt.subplots(figsize=(8,3.6));keys=["knee_sat_pct","hiproll_sat_pct","hippitch_sat_pct","ankle_pitch_sat_pct"]
    for i,p in enumerate(packs):ax.bar(np.arange(4)+(i-1)*.23,s.loc[p,keys].astype(float),.22,label=p,color=colors[p])
    ax.set_xticks(range(4),["Knee","Hip roll","Hip pitch","Ankle pitch"]);ax.set_ylabel("Higher-side saturation (%)");ax.legend(ncol=3);finish(fig,16,"bottlenecks","Where repeated torque saturation moves")
if __name__=="__main__":main()

