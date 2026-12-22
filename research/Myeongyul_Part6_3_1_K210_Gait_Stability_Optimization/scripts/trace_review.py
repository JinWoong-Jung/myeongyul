"""Supplement the 500 Hz archives using 15a intervals and frame conventions. Reconstruct load-case frame vectors."""
import csv,json
from engine import *
from metrics import events,runs,quant,avg,rms
from model62 import writecsv,SPEC,motors
def analyze(file):
    with np.load(file) as z:
        c=json.loads(str(z["info"]));q=z["q"];w=z["joint_wrench_anchor_axis"].reshape(-1,13,12);ft=np.stack([z["l_pos"],z["r_pos"]],1)
        grf=z["grf"];com=z["com"];rot=z["rot"].reshape(-1,3,3);qpos=z["qpos"];qv=z["dq"];tau=z["applied"];wraw=z["raw"]
        bw=c["kg"]*9.81;n=len(q);start=1500 if n>2000 else 0
        td=[[(a,b) for a,b in events(grf[:,i]>=.05*bw) if a>=max(20,start)] for i in range(2)]
        cls=grf>=.05*bw;firm=grf>=.20*bw;side_steps=[[],[]];stances=[[],[]];lifts=[[],[]];strides=[[],[]];slips=[];vault=[];events_all=[]
        for i in range(2):
            for k,(a,b) in enumerate(td[i]):
                mid=(a+b)//2;events_all.append((mid,i,-ft[mid,i,1]))
                stances[i].append((b-a)*.002)
                single=np.flatnonzero(~cls[a:b,1-i])+a
                if len(single)>10:vault.append(1000*(com[single[len(single)//2],2]-com[a,2]))
                if k+1<len(td[i]):
                    aa,bb=td[i][k+1];mid2=(aa+bb)//2;strides[i].append(1000*(ft[mid,i,1]-ft[mid2,i,1]))
                    if aa>b and firm[start:,i].any():lifts[i].append(1000*(ft[b:aa,i,2].max()-np.median(ft[start:,i,2][firm[start:,i]])))
            for a,b in zip(*runs(firm[start:,i])):
                if b-a>=10:slips.append(1000*np.linalg.norm(ft[start+b-1,i,:2]-ft[start+a,i,:2]))
        events_all.sort()
        for x,y in zip(events_all,events_all[1:]):
            if x[1]!=y[1]:side_steps[y[1]].append((y[2]-x[2])*1000)
        def sym(x):
            a,b=[avg(row) for row in x]
            return 200*abs(a-b)/(abs(a)+abs(b)) if np.isfinite(a+b) and abs(a)+abs(b)>0 else np.nan
        def med(x):return np.median(x) if len(x) else np.nan
        def perstride(x):return avg([np.ptp(x[a:b]) for (a,_),(b,_) in zip(td[0],td[0][1:])])
        # Root orientation is pelvis; IMU lies on torso. Retain the distinction.
        qw,qx,qy,qz=qpos[:,3:7].T
        # The CAD pelvis faces -Y. 15a uses world vertical projected on local lateral +X.
        pelvis_roll=np.degrees(np.arcsin(np.clip(2*(qx*qz-qw*qy),-1,1)))
        stride=avg([med(x) for x in strides])
        knee=w[:,[4,10],6:9];ank=w[:,[5,11],6:9];hip=w[:,[3,9],6:9]
        hip_center=w[:,[1,7],6:9].mean(axis=1)
        joint_gap=np.linalg.norm(knee[:,0]-knee[:,1],axis=1)
        # Conservative shank centreline sampling, not a surface distance.
        u=np.linspace(0,1,9)
        lines=knee[:,:,None,:]*(1-u)[None,None,:,None]+ank[:,:,None,:]*u[None,None,:,None]
        mingap=np.min(np.linalg.norm(lines[:,0,:,None]-lines[:,1,None],axis=-1))
        types=motors(c["pack"]);imax=np.array([SPEC[s][2] for s in types]);stall=np.array([SPEC[s][1] for s in types])
        I=np.abs(tau)*imax/stall
        eql=np.stack([I[:,1:7].sum(1),I[:,7:].sum(1)],1)
        disp=com[-1,:2]-com[start,:2];duration=max(.002,(n-start-1)*.002)
        qang=np.degrees(q);hp=qang[:,[3,9]];ap=qang[:,[5,11]];legacy_oor=(hp< -35)|(hp>5)|(ap< -35)|(ap>20)
        row=dict(**c,quality_window_s=start*.002,vault_median_mm=med(vault),vault_positive_share=avg(np.array(vault)>0),step_length_SI_pct=sym(side_steps),stance_SI_pct=sym(stances),
                 L_step_mm=avg(side_steps[0]),R_step_mm=avg(side_steps[1]),L_lift_mm=med(lifts[0]),R_lift_mm=med(lifts[1]),
                 slip_median_mm=med(slips),slip_over_stride_pct=100*med(slips)/stride if np.isfinite(stride) and stride>0 else np.nan,
                 pelvis_roll_stride_ptp_deg=perstride(pelvis_roll),com_stride_ptp_mm=perstride(com[:,2])*1000,
                 hip_yaw_center_mean_z_mm=hip_center[start:,2].mean()*1000,hip_yaw_center_stride_z_ptp_mm=perstride(hip_center[:,2])*1000,
                 hip_yaw_center_stride_lateral_ptp_mm=perstride(hip_center[:,0])*1000,
                 min_knee_axis_distance_mm=joint_gap.min()*1000,min_shank_axis_sample_mm=mingap*1000,max_hiproll_adduction_sum_deg=np.max(qang[:,2]+qang[:,8]),
                 legacy_V2_hipankle_range_out_pct=100*legacy_oor.any(1).mean(),net_path_m_s=np.linalg.norm(disp)/duration,net_forward_m_s=-disp[1]/duration,lateral_mm=disp[0]*1000,
                 equiv_Lpeak_A=eql[:,0].max(),equiv_Rpeak_A=eql[:,1].max(),equiv_13peak_A=I.sum(1).max(),equiv_13rms_A=rms(I.sum(1)),
                 brake_energy_abs_J=-np.minimum(tau*qv,0).sum()*.002,positive_work_J=np.maximum(tau*qv,0).sum()*.002)
        return row
def main():
    rows=[analyze(f) for folder in [ROOT/"handoff/wrench_500Hz",ROOT/"data/baseline_500Hz"] for f in sorted(folder.glob("*.npz"))]
    writecsv(ROOT/"data/trace_quality_15a.csv",rows)
if __name__=="__main__":main()

