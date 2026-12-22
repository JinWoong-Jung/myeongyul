"""Calibrate the frozen policy's command against actual forward CoM speed, then test without retuning."""
from experiment import *
def main():
    runs=[json.loads(p.read_text())["episode"] for p in (TEMP/"cases").glob("*.json")]
    out=[];cal=[]
    def add(trace=False,**kw):out.append(dict(case=kw,trace=trace))
    packs=("K210","K350","KR","KRP","KRA")
    for pack in packs:
        for pose in ("stock","shallow"):
            group=[r for r in runs if r["pack"]==pack and r["pose"]==pose and r["motor"]=="NT" and r["condition"]=="nominal" and r["seconds"]==20 and r["cmd"] in (.35,.40,.45) and r["outcome"]=="complete"]
            pairs=[(a,np.mean([r["vx_m_s"] for r in group if r["cmd"]==a])) for a in sorted({r["cmd"] for r in group})]
            if len(pairs)<2:continue
            x,y=np.array(pairs).T
            if np.any(np.diff(y)<=0):continue
            command=round(float(np.interp(.202,y,x)),3)
            cal.append(dict(pack=pack,pose=pose,command=command,speeds=json.dumps(pairs),method="piecewise interpolation, mean leads, target .202 m/s"))
            for lead in (0,1):add(lead==0,pack=pack,pose=pose,cmd=command,lead=lead,seconds=20)
            if pose!="stock" or pack=="KRA":continue
            for lead in (0,1):
                for cond in ("initial_error","delay","obs_delay","backlash","speed85","torque70","low_mu","mild","harsh","rail_sag","command_stop","brake70"):
                    add(False,pack=pack,cmd=command,condition=cond,lead=lead,seconds=20)
                for response in ("continue","staged","abrupt"):
                    for cond in ("nominal","push_small","push_large","push_front"):
                        if cond=="nominal" and response=="continue":continue
                        add(lead==0 and response=="staged" and pack in ("KR","KRP") and cond=="push_large",pack=pack,cmd=command,lead=lead,condition=cond,response=response,seconds=14)
            for mass in ["min","max"]+[f"{site}+{g}" for site in ("head","torso","battery","rear","left") for g in (100,200,300)]:
                add(False,pack=pack,cmd=command,mass=mass,seconds=12)
            for arms in ("wave","both"):add(False,pack=pack,cmd=command,arms=arms,seconds=12)
            for seed in (29,53):
                for cond in ("mild","harsh","push_large"):add(False,pack=pack,cmd=command,condition=cond,seed=seed,lead=int(seed==53),seconds=14)
    for lead in (0,1):
        for pose,cmd in (("shallow",.432),("shift",.45)):
            add(lead==0,motor="legacy",pose=pose,cmd=cmd,seconds=20,lead=lead)
        for cond in ("nominal","push_large","push_small"):
            for response in ("continue","staged","abrupt"):
                add(False,motor="legacy",cmd=.45,lead=lead,condition=cond,response=response,seconds=14)
    writecsv(OUT/"data/speed_calibration.csv",cal)
    (TEMP/"third.json").write_text(json.dumps(out),encoding="utf-8")
    print("confirmations",len(out),[(x["pack"],x["command"]) for x in cal if x["pose"]=="stock"],flush=True)
if __name__=="__main__":main()

