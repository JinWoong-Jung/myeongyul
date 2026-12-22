"""Aggregate every attempted case, including failures. Equal-lead and fixed-world velocity are specific metrics."""
from model62 import *
from catalogue import SKU
from collections import Counter
def main():
    runs=[json.loads(p.read_text()) for p in sorted((TEMP/"cases").glob("*.json"))]
    episodes=[];joints=[];reactions=[];current=[];stop=[];cross=[];sense=[];inputs=[];reg=[]
    for x in runs:
        e=x["episode"]; key=e["case_id"]; episodes.append(e)
        prefix={k:e[k] for k in ("case_id","pack","model","policy","motor","pose","lead","seed","condition","mass","cmd","seconds","factor")}
        newrow=dict(**prefix,actual_m_s=e["vx_m_s"],outcome=e["outcome"])
        for j,r in zip(x["joints"],x["reactions"]):
            joints.append({**prefix,**j});reactions.append({**prefix,**r})
        current.append({**prefix,**x["current"]})
        if x["stop"]:
            pushed=e["condition"].startswith("push")
            control=dict(**prefix,response=e["response"],outcome=e["outcome"],survival_s=e["duration_s"],**x["stop"])
            control.update(push_applied=bool(pushed and e["duration_s"]>4),pre_push_fall=e["duration_s"]<=4 if pushed else None,
                           event="external force at 4 s" if pushed else "scheduled stop at 6 s" if e["condition"]=="command_stop" else "unperturbed monitor")
            stop.append(control)
        for axis in ("knee","hip_roll","hip_pitch","ankle_pitch","ankle_roll"):
            group=[j for j in x["joints"] if j["joint"].endswith(axis)]
            for field in ("rms_Nm","p99_Nm","clip_pct","longest_clip_ms","deficit_p99_Nm","rpm_p99"):
                newrow[axis+"_"+field]=max(j[field] for j in group)
        newrow.update(min_joint_p05_dynamic_margin=min(j["available_over_demand_p05"] for j in x["joints"]),
            simultaneous_mean_branch_A=max(x["current"][s+"_mean_A"] for s in ("left","right")),
            largest_branch_peak_A=max(x["current"][s+"_peak_A"] for s in ("left","right")),
            max_joint_clip_ms=max(j["longest_clip_ms"] for j in x["joints"]),
            gap_mm=e["min_gap_mm"],grf_peak_bw=e["grf_peak_bw"],foot_centre_slip_p95_m_s=e["slip_speed_p95_m_s"],
            lateral_m_s=e["side_m_s"],step_rate=e["cadence_steps_s"],step_length_m=e["step_length_m"],support_L_pct=e["contact_L_pct"],
            pelvis_height_mm=e["pelvis_height_mm"],pelvis_excursion_mm=e["pelvis_excursion_mm"],head_accel_p99_m_s2=e["head_accel_p99_m_s2"])
        sense.append(newrow)
        if e["condition"]=="nominal" and e["mass"]=="rep" and e["arms"]=="neutral" and e["response"]=="continue":
            ab="A" if e["pack"]=="S0" and e["pose"]=="stock" else "B" if e["pack"]=="S0" else "C" if e["pose"]=="stock" else "D"
            cross.append({**newrow,"ABCD":ab,"hz":e["hz"],"scope":"legacy bench" if e["motor"]=="legacy" else "NT matched architecture"})
        cfg={k:v for k,v in e.items() if k in ("motor","pack","pose","hz","cmd","seconds","lead","mass","condition","seed","factor","arms","response","direction")}
        # Historical directional cases have direction in their case identifier and in the stored episode configuration.
        reg.append({**cfg,"case_id":key,"model":e["model"],"policy":e["policy"],"outcome":e["outcome"],"trace_archived":(OUT/"traces"/(key+".npz")).exists()})
        inputs.append({"case":cfg,"trace":(OUT/"traces"/(key+".npz")).exists()})
    plan=OUT/"evidence/case_plan.json";plan.write_text(json.dumps(inputs,indent=1),encoding="utf-8")
    collision=[{k:e[k] for k in ("case_id","model","policy","seed","condition","pack","min_gap_mm","contact_ms","peak_contact_N","guard_pct","outcome")} for e in episodes]
    quality=[{k:e[k] for k in ("case_id","model","policy","seed","condition","pack","outcome","vx_m_s","world_dx_m","world_dy_m","side_m_s","cadence_steps_s","step_length_m","slip_speed_p95_m_s","grf_peak_bw","double_support_pct","torso_roll_rms_deg","head_accel_p99_m_s2","foot_clearance_mm")} for e in episodes]
    robust=[{**r,"response":e["response"],"arms":e["arms"],"duration_s":e["duration_s"],
             "disturbance_time_s":3 if e["condition"] in ("mild","harsh") else 4 if e["condition"].startswith("push") else "",
             "before_disturbance":(e["duration_s"]<=3 if e["condition"] in ("mild","harsh") else e["duration_s"]<=4 if e["condition"].startswith("push") else "")}
            for e,r in zip(episodes,sense) if e["mass"]!="rep" or e["condition"]!="nominal" or e["arms"]!="neutral"]
    fs=[r for r in cross if r["pose"]=="stock" and r["cmd"]==.45 and r["seconds"]==8]
    for n,a in (("episode_summary",episodes),("joint_load_summary",joints),("joint_reaction_loads",reactions),("electrical_estimates",current),("safe_stop_screening",stop),
        ("posture_motor_cross_comparison",cross),("simulation_case_registry",reg),("collision_summary",collision),("gait_quality_summary",quality),("robustness_summary",robust),
        ("posture_sensitivity",[r for r in cross if r["pack"]=="S0" or r["pose"]!="stock"]),("gait_frequency_sensitivity",fs),
        ("sole_contact_sensitivity",[r for r in cross if r["pose"] in ("sole_soft","sole_firm") or r in fs])):
        writecsv(OUT/f"data/{n}.csv",a)
    print(len(runs),"cases",len(joints),"joint rows",len(stop),"disturbance/control",flush=True)
if __name__=="__main__":main()

