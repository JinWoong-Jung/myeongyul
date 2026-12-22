"""Replay published reference trials before starting reward sweeps."""
import time, json
from common631 import *
import reference_evaluate as ev
from study import run as prior_run
def main():
    targets=[]
    for key,cp in [("old0",0),("old250",250000),("old1m",1000000)]:
        matched=cp!=1000000
        scene_list=["straight","small","large"] if cp==0 else ["straight"]
        for scene in scene_list:
            for seed in (PROTO["previous_reproduction"] if matched else [23011,23029]):
                for lead in [0,1]:
                    c=dict(scene=scene,goal=.2,mass="rep",cond="nominal",lead=lead,seed=seed,split="repro",pack="K210",step=cp,method="C")
                    if matched:c["internal_override"]=json.loads((ROOT/"evidence/prior"/f"commands_K210_{cp}.json").read_text())["0.2"]
                    targets.append((key,c))
    prior=rows(PREVIOUS/"data/calibrated_trials.csv")+rows(PREVIOUS/"data/checkpoint_trials.csv")
    compare=[];tic=time.perf_counter()
    for label in BASES:
        cases=[c for k,c in targets if k==label]
        if label=="old0":
            # Preserve the original TorchScript batch sizes (1+7 straight, 2+6 pushes).
            # GEMV/GEMM rounding can produce different trajectories over 10,000 physical ticks.
            commands=json.loads((ROOT/"evidence/prior/commands_K210_0.json").read_text())
            companions=[dict(c,goal=.15,internal_override=commands["0.15"]) for c in cases if c["scene"]=="straight"]
            groups=[companions+[c for c in cases if c["scene"]=="straight"],[c for c in cases if c["scene"]!="straight"]]
        else:groups=[cases[i:i+4] for i in range(0,len(cases),4)]
        for batch in groups:
            wants={ev.identity(c) for c in batch if c["goal"]==.2 and c["lead"]==0 and c["seed"] in (81031,23011)}
            for want in (True,False):
                sub=[c for c in batch if (ev.identity(c) in wants)==want]
                if sub:ev.batch(sub,actor(label),force_save=want)
        for c in cases:
            ident=ev.identity(c);z=json.loads((ev.CACHE/(ident+".json")).read_text())["episode"]
            refs=[r for r in prior if r["pack"]=="K210" and int(r["step"])==c["step"] and r["mass"]=="rep" and r["cond"]=="nominal" and r["scene"]==c["scene"] and int(r["seed"])==c["seed"] and int(r["lead"])==c["lead"] and float(r["goal"])==.2]
            if not refs:raise ValueError(ident)
            ref=refs[0]; item=dict(policy_id=label,case_id=ident,seed=c["seed"],lead=c["lead"],scene=c["scene"],model=model_version(),measured_kg=z["kg"])
            for k in ("duration_s","speed_m_s","hip_roll_sat_pct","knee_sat_pct","ankle_pitch_sat_pct","impact_30ms_p95_BW","both_support_pct","min_foot_gap_mm","roll_rms_deg","pitch_rms_deg","small_recovered","stop_success","detect_s"):
                item[k]=z[k];item["prior_"+k]=ref[k]
            compare.append(item)
            file=ROOT/"data/baseline_500Hz"/(ident+".npz")
            if file.exists():file.replace(ROOT/"traces"/(ident+".npz"))
    write(ROOT/"data/baseline_reproduction.csv",compare)
    exact=all(abs(float(r["duration_s"])-float(r["prior_duration_s"]))<.0201 and (not r["prior_speed_m_s"] or abs(r["speed_m_s"]-float(r["prior_speed_m_s"]))<.0005) for r in compare)
    savejson(ROOT/"evidence/reproduction_timing.json",dict(cases=len(compare),seconds=time.perf_counter()-tic,matched=exact))
    if not exact:raise ValueError("Resolve baseline mismatch before training")
    bench=prior_run("K210","C",2500,threads=8,benchmark=True)
    write(ROOT/"evidence/throughput_benchmark.csv",[bench])
    print("baseline",len(compare),"reproduced; throughput",bench["transitions_s"],flush=True)
if __name__=="__main__":main()
