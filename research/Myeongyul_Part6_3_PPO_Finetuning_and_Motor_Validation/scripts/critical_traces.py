"""Retain original validation-independent batch context when archiving additional governing full-load records."""
import pandas as pd
from evaluate import *
def main():
    ep=pd.read_csv(ROOT/"data/episodes.csv");j=pd.read_csv(ROOT/"data/joint_loads.csv");pwr=pd.read_csv(ROOT/"data/branch_and_bus_estimates.csv");rows=[]
    for pack in SCALE:
        cases=ep[(ep.split=="final")&(ep.pack==pack)];step=int(cases.step.iloc[0]);full=[dict(**c,split="final",pack=pack,step=step,method="C") for c in scenario("final")]
        loads=j[j.case_id.isin(cases.case_id)];current=pwr[pwr.case_id.isin(cases.case_id)&pwr.branch.isin(["L","R"])]
        criteria=[(cases,k) for k in ("peak_joint_force_N","peak_section_moment_Nm","impact_30ms_peak_BW","reextension_torque_p95_Nm")]+[(loads,k) for k in ("peak_Nm","rms_Nm","longest_sat_ms")]+[(current,"peak_A")]
        wants=set();pred=policy(pack,step)
        for frame,col in criteria:
            r=frame.loc[frame[col].idxmax()];wants.add(r.case_id);rows.append(dict(pack=pack,criterion=col,value=r[col],case_id=r.case_id,source=f"wrench_500Hz/{r.case_id}.npz"))
        needs={k for k in wants if not (ROOT/"handoff/wrench_500Hz"/(k+".npz")).exists()}
        for i in range(0,len(full),8):
            chunk=full[i:i+8]
            if any(identity(c) in needs for c in chunk):batch(chunk,pred,needs)
    writecsv(ROOT/"handoff/governing_records.csv",rows)
if __name__=="__main__":main()

