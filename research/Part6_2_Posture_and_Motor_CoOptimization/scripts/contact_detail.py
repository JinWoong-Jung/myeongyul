"""Exact same-seed replay for ground CoP and force-weighted contact-point slip; store the extra signals only."""
from experiment import *
def main():
    for pack,cmd,pose,motor in [("S0",.2,"stock","legacy"),("S0",.45,"stock","legacy"),("S0",.432,"shallow","legacy"),("KA",.414,"stock","NT")]+[(r["pack"],float(r["command"]),r["pose"],"NT") for r in readcsv(OUT/"data/speed_calibration.csv") if r["pose"]=="stock" and r["pack"] in ("K210","KR","KRP")]:
        c=config(pack=pack,cmd=cmd,pose=pose,motor=motor,seconds=20);key=cid(c)
        if (OUT/"traces"/(key+"_ground.npz")).exists():continue
        R,st,err,m=run({**c,"contact_detail":True})
        ref=OUT/"traces"/(key+".npz")
        if ref.exists():
            with np.load(ref) as f: assert np.max(abs(f["q"]-R["q"]))<1e-6
        dest=OUT/"traces"/(key+"_ground.npz")
        np.savez_compressed(dest,case_id=key,time_s=np.arange(len(R["q"]))*dt,
                            contact_detail=R["contact_detail"],columns=["Fz_N","minus_My_ground_Nm","Mx_ground_Nm","Fz_times_contact_slip_Nms","n_points"])
        print(key,st,flush=True)
if __name__=="__main__":main()

