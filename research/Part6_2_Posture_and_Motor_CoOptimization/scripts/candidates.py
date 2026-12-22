"""Select equal-speed confirmation rows by design, report worst bilateral loads over both leads."""
from model62 import *
from catalogue import SKU
import pandas as pd
TARGET={"K210":.422,"K350":.421,"KA":.414,"KR":.397,"KRP":.384,"KRA":.361}
def csvd(n):return pd.read_csv(OUT/"data"/(n+".csv"))
def loc(frame,**kw):
    for k,v in kw.items():frame=frame[frame[k]==v]
    return frame
def main():
    cross=csvd("posture_motor_cross_comparison");ep=csvd("episode_summary");rob=csvd("robustness_summary");st=csvd("safe_stop_screening")
    prices=csvd("package_cost_and_mass").set_index("pack");marg=csvd("joint_torque_speed_margin");current=csvd("electrical_estimates")
    supply=csvd("supply_power_scenarios");rows=[]
    tiers={"K210":"경제형·우선 시험","K350":"동일 가격 감속비 대조","KA":"균형형·발목 우선","KR":"균형형 대안·고관절 국부 수정 조건","KRP":"성능형·고관절 국부 수정 조건","KRA":"좌우 동일 속도 미달"}
    for pack,cmd in TARGET.items():
        sub=loc(cross,pack=pack,cmd=cmd,pose="stock",seconds=20,factor="both",motor="NT")
        if len(sub)!=2:raise ValueError(str((pack,len(sub))))
        ids=list(sub.case_id);trkey=ids[0];pr=prices.loc[pack];t=loc(st,pack=pack,cmd=cmd,seed=11,condition="push_large",response="staged")
        small=loc(st,pack=pack,cmd=cmd,seed=11,condition="push_small",response="continue")
        rg=loc(rob,pack=pack,cmd=cmd,response="continue",mass="rep",pose="stock",seed=11,arms="neutral",seconds=20)
        actual=ep[ep.case_id.isin(ids)];load=sub[sub.outcome=="complete"]
        if len(load)==0:load=sub
        cal=loc(marg,case_id=trkey);bus=loc(supply,case_id=trkey,branch="servo_total")
        c=current[current.case_id.isin(ids)];sku=motors(pack)
        row=dict(candidate_id=pack,tier=tiers[pack],model="V1_policy_aligned",policy="pi5_xc430",seed=11,command_m_s=cmd,case_ids=" | ".join(ids),
                min_actual_m_s=sub.actual_m_s.min(),max_actual_m_s=sub.actual_m_s.max(),complete_20s=sum(sub.outcome=="complete"),
                strict_speed_passes=int(actual.strict_target.sum()),nominal_n=len(sub),**{n:SKU[s] for n,s in zip(names,sku)},
                arm_pair="2x XC330-T288-T in upper BOM",cost_and_mass=pack)
        row.update(pr.to_dict())
        row["curve_and_supply_trace_id"]=trkey
        for axis in ("knee","hip_roll","hip_pitch","ankle_pitch","ankle_roll"):
            for field in ("rms_Nm","p99_Nm","clip_pct"):row[axis+"_"+field]=load[axis+"_"+field].max()
        for col in ("largest_branch_peak_A","max_joint_clip_ms","grf_peak_bw","foot_centre_slip_p95_m_s"):row[col]=load[col].max()
        row.update(min_gap_mm=sub.gap_mm.min(),min_joint_p05_dynamic_margin=load.min_joint_p05_dynamic_margin.min(),
            min_in_measured_curve=cal.min_curve_margin_in_range.min() if len(cal) else "",mean_servo_supply_W_low=bus.mean_proxy_W.min() if len(bus) else "",
            mean_servo_supply_W_high=bus.mean_proxy_W.max() if len(bus) else "",motor_current_square_A2=c.copper_proxy_A2.max(),
            mild_complete=int((rg[rg.condition=="mild"].outcome=="complete").sum()),mild_n=sum(rg.condition=="mild"),
            harsh_complete=int((rg[rg.condition=="harsh"].outcome=="complete").sum()),harsh_n=sum(rg.condition=="harsh"),
            small_push_complete=int((small.outcome=="complete").sum()),small_push_n=len(small),large_safe_stop_pass=int(t.safe_stop.sum()),large_push_tests=len(t),
            mounting="neutral knee and ankle pitch cleared; screws/idler/harness open" if pack in ("KA","K350","K210") else "as-supplied XM idler interference at hip; localized modification prerequisite",
            fine_tune="yes, safe stop, load transfer and randomized robustness",verification_status="simulation screening only; not approved for procurement")
        rows.append(row)
    # Pareto over common confirmed nominal targets only; lower is better on all axes, no untested robustness scores substituted.
    axes=("lower_13_motor_KRW","whole_kg","knee_clip_pct","hip_roll_clip_pct","hip_pitch_clip_pct","ankle_pitch_clip_pct","largest_branch_peak_A")
    for row in rows:
        dom=[]
        if row["strict_speed_passes"]==2:
            for other in rows:
                if other["strict_speed_passes"]==2 and all(other[k]<=row[k]+1e-8 for k in axes) and any(other[k]<row[k]-1e-8 for k in axes):dom.append(other["candidate_id"])
        row["pareto_eligible"]=row["strict_speed_passes"]==2
        row["nominal_pareto"]=row["pareto_eligible"] and not dom;row["dominated_by"]=",".join(dom)
    writecsv(OUT/"data/final_candidate_summary.csv",rows)
    writecsv(OUT/"data/pareto_candidates.csv",[{k:r[k] for k in ("candidate_id","pareto_eligible","nominal_pareto","dominated_by",*axes)} for r in rows])
if __name__=="__main__":main()

