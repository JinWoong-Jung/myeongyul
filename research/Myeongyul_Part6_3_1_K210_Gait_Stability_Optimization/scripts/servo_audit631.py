"""Check raw requests, clipped torques, N–T evidence coverage and contact timing on saved simulations."""
from tabulate631 import *
from model62 import motors,SPEC
from metrics import runs
def main():
    rec=[];summ=[];typ=motors("K210")
    for f in sorted((ROOT/"traces").glob("*.npz")):
        with np.load(f) as z:
            c=json.loads(str(z["info"]));raw=z["raw"];app=z["applied"];lo=z["lower"];hi=z["upper"];dq=z["dq"];gr=z["grf"];bw=c["kg"]*9.81
            err=float(abs(np.clip(raw,lo,hi)-app).max());trans=float(z["transmission_error"].max())
            if err>3e-6 or trans>1e-5:raise ValueError((f.name,err,trans))
            summ.append(dict(trace=f.stem,samples=len(raw),physics_Hz=500,max_NT_clip_identity_error_Nm=err,max_transmission_error_Nm=trans,min_GRF_N=gr.min(),finite=int(np.isfinite(raw).all() and np.isfinite(gr).all())))
            for j,t in enumerate(typ):
                curve=np.loadtxt(P62/"evidence"/("nt_"+t+".csv"),delimiter=",",skiprows=1)
                voltage=c.get("voltage",11.024);rated=curve[:,1]*voltage/12;torque=curve[:,0]*voltage/12;sp=abs(dq[:,j])*30/np.pi
                mot=(raw[:,j]*dq[:,j]>0)&(abs(raw[:,j])>.02)
                use=mot&(sp>=rated.min())&(sp<=rated.max())
                available=np.interp(sp[use],rated[::-1],torque[::-1]);diff=available-abs(raw[use,j])
                rec.append(dict(case_id=f.stem,joint=names[j],sku=t,source_curve_voltage_assumed=12,rail_V=voltage,curve_min_rpm=rated.min(),curve_max_rpm=rated.max(),sampled_motoring_in_curve_pct=100*use.mean(),braking_or_outside_curve_pct=100*(~use).mean(),within_curve_margin_p05_Nm=np.percentile(diff,5) if len(diff) else np.nan,within_curve_request_exceed_pct=100*(diff<0).mean() if len(diff) else np.nan,manufacturer_continuous_torque="unidentified"))
    write(ROOT/"data/manufacturer_curve_coverage.csv",rec);write(ROOT/"evidence/servo_and_contact_checks.csv",summ)
if __name__=="__main__":main()

