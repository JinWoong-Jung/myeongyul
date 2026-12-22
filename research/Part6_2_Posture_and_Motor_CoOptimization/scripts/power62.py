"""Digitized I-T sanity check and time-coincident supply estimates. Run digitize only with source images present."""
from model62 import *
from catalogue import SKU
from PIL import Image
from io import BytesIO
import base64,argparse
CAL={"XL":("xl430_w250",102,507,1.2,441,35,2),"XC":("xc430_w240",94,580,1.2,441,35,2),
     "M350":("xm430_w350",103,507,3.5,441,36,3),"M210":("xm430_w210",103,507,2,442,36,3),
     "H270":("xm540_w270",103,507,10,441,36,7),"H150":("xm540_w150",103,507,6,441,35,7)}
def digitize():
    rows=[]
    for s,(key,x0,x1,cap,y0,y1,amp) in CAL.items():
        path=TEMP/"legacy"/(key+".jpg")
        img=Image.open(path) if path.exists() else Image.open(BytesIO(base64.b64decode(path.with_suffix(".jpg.b64").read_bytes())))
        rgb=np.asarray(img.convert("RGB")).astype(float);R,G,B=rgb.transpose(2,0,1)
        pink=(R>G+55)&(R>B+30)&(B>G+10)
        for q in readcsv(OUT/"evidence"/("nt_"+s+".csv")):
            torque=float(q["torque_nm"]);x=round(x0+(x1-x0)*torque/cap)
            ys=np.flatnonzero(pink[y1+2:y0-2,x])+y1+2
            if len(ys):rows.append(dict(code=s,graph_Nm=torque,graph_rpm=float(q["speed_rpm"]),graph_current_A=(y0-np.median(ys))*amp/(y0-y1)))
    writecsv(OUT/"data/motor_graph_current.csv",rows)
def estimate():
    out=[];margin=[];struct=[];caps=readcsv(OUT/"data/motor_graph_current.csv")
    for file in sorted((OUT/"traces").glob("*.npz")):
        if file.stem.endswith("_ground"):continue
        key=file.stem;e=json.loads((TEMP/"cases"/(key+".json")).read_text())["episode"];pref={k:e[k] for k in ("case_id","pack","policy","model","seed","condition")}
        with np.load(file) as z:
            types=motors(e["pack"] if e["factor"]!="mass" else "S0");a=z["applied"];raw=z["raw"];w=z["dq"];power=a*w
            stall=np.array([SPEC[s][1] for s in types]);imax=np.array([SPEC[s][2] for s in types])
            I=abs(a)*imax/stall
            idle=np.array([{"XL":.15,"XC":.06,"M350":.07,"M210":.08}[s] for s in types])
            armW=(np.maximum(z["arm"]*z["arm_speed"],0)+np.square(abs(z["arm"])*.8/.92)*11.1/.8).sum(1)
            # Positive bus demand scenarios, no energy credit from braking. Includes simultaneous shoulder power.
            for label,eff,gross in (("lower_loss",1.,0.),("higher_loss",.65,1.)):
                terminal=(np.maximum(power,0)/eff+np.square(I)*11.1/imax+11.024*gross*idle)/11.024
                left=terminal[:,1:7].sum(1);right=terminal[:,7:].sum(1);bus=terminal.sum(1)+armW/11.024+gross*.1
                for bn,bi in (("leg_L",left),("leg_R",right),("servo_total",bus)):
                    mask=bi>2.5
                    edges=np.diff(np.r_[False,mask,False].astype(int));long=max(np.flatnonzero(edges==-1)-np.flatnonzero(edges==1),default=0)
                    out.append(dict(**pref,scenario=label,branch=bn,mean_proxy_A=bi.mean(),p99_proxy_A=np.percentile(bi,99),peak_proxy_A=bi.max(),
                        over2p5_pct=100*mask.mean() if bn!="servo_total" else "",longest_over2p5_ms=2*long if bn!="servo_total" else "",
                        mean_proxy_W=11.024*bi.mean(),input_A_at14p8_eff90=11.024*bi.mean()/(14.8*.9) if bn=="servo_total" else "",
                        input_A_low_16p8V_eff95=11.024*bi.mean()/(16.8*.95) if bn=="servo_total" else "",
                        input_A_high_12p8V_eff85=11.024*bi.mean()/(12.8*.85) if bn=="servo_total" else "",
                        braking_energy_upper_J=float(-np.minimum(power,0).sum()*dt) if bn=="servo_total" else ""))
            m=model(e);d=mj.MjData(m)
            for j,s in enumerate(types):
                vals=[r for r in readcsv(OUT/"evidence"/("nt_"+s+".csv"))];rpm=np.abs(w[:,j])*30/np.pi
                speeds=np.array([float(r["speed_rpm"]) for r in vals])*11.024/12
                torq=np.array([float(r["torque_nm"]) for r in vals])*11.024/12
                valid=(rpm>=speeds.min())&(rpm<=speeds.max())&(raw[:,j]*w[:,j]>0)&(abs(raw[:,j])>.02)
                av=np.interp(rpm,speeds[::-1],torq[::-1]);rat=av[valid]/abs(raw[valid,j])
                Irows=[r for r in caps if r["code"]==s];A=np.array([float(r["graph_current_A"]) for r in Irows]);T=np.array([float(r["graph_Nm"]) for r in Irows])
                cm=(abs(a[:,j])>=T.min())&(abs(a[:,j])<=T.max())&valid
                margin.append(dict(**pref,joint=names[j],code=s,measured_rpm_drive_coverage_pct=100*valid.mean(),outside_or_braking_pct=100*(~valid).mean(),
                    min_curve_margin_in_range=rat.min() if len(rat) else "",p05_curve_margin_in_range=np.percentile(rat,5) if len(rat) else "",
                    demand_above_curve_pct_in_range=100*(rat<1).mean() if len(rat) else "",graph_current_coverage_pct=100*cm.mean(),
                    graph_current_P95_A_on_covered_torque=np.percentile(np.interp(abs(a[cm,j]),T,A),95) if cm.any() else "",
                    instantaneous_speed_coverage="both signs of motoring folded; braking outside graph"))
                fr=z["axial_radial"][:,2*j:2*j+2];sec=z["section"][:,6*j:6*j+6]
                i=int(np.argmax(fr[:,1]));d.qpos[:]=z["qpos"][i];mj.mj_forward(m,d)
                jid=m.joint(names[j]).id;axis=d.xaxis[jid];ref=np.array([0,0,1.]) if abs(axis[2])<.9 else np.array([1.,0,0])
                ex=np.cross(ref,axis);ex/=np.linalg.norm(ex);ey=np.cross(axis,ex);rot=np.stack((ex,ey,axis))
                force=rot@sec[i,:3];M=rot@sec[i,3:]
                struct.append(dict(**pref,joint=names[j],time_s=i*dt,criterion="peak radial, same frame",radial_N=fr[i,1],axial_N=fr[i,0],
                    Fx_joint_N=force[0],Fy_joint_N=force[1],Fz_joint_N=force[2],Mx_joint_Nm=M[0],My_joint_Nm=M[1],Mz_joint_Nm=M[2],
                    radial_if_two_equal_N=.5*fr[i,1],radial_if_motor_takes_all_N=fr[i,1],candidate_limit_at_10mm_N=40 if s.startswith("M") else "",
                    applied_Nm=a[i,j],demand_Nm=raw[i,j],operation_rpm=w[i,j]*30/np.pi))
    for n,a in (("supply_power_scenarios",out),("joint_torque_speed_margin",margin),("joint_frame_load_cases",struct)):
        writecsv(OUT/f"data/{n}.csv",a)
if __name__=="__main__":
    if "--digitize" in sys.argv:digitize()
    estimate()

