"""Compact review tables derived from shared case IDs and non-overlapping budget boundaries."""
from candidates import *
def main():
    df=csvd("joint_load_summary");ep=csvd("episode_summary").set_index("case_id");rows=[]
    calibration=readcsv(OUT/"data/speed_calibration.csv")
    base=ep[(ep.pack=="KA")&(ep.pose=="stock")&(ep.condition=="nominal")&(ep.seconds==20)&ep.cmd.isin([.35,.39,.42,.45])]
    pairs=[(float(v),float(g.vx_m_s.mean())) for v,g in base.groupby("cmd")]
    calibration=[r for r in calibration if r["pack"]!="KA"]
    calibration.append(dict(pack="KA",pose="stock",command=.414,speeds=json.dumps(pairs),method="additional fit-qualified pair; confirmation command .414 from .39/.42 neighborhood"))
    writecsv(OUT/"data/speed_calibration.csv",calibration)
    group=loc(df,pack="S0",motor="legacy",seconds=20,pose="stock",condition="nominal",mass="rep",factor="both")
    group=group[(group.cmd.isin([.2,.45])) & group.case_id.str.endswith("both_neutral_continue")]
    for r in group.to_dict("records"):
        x=ep.loc[r["case_id"]];r.update(actual_speed_m_s=x.vx_m_s,actual_speed_class="target" if r["cmd"]==.45 else "slow");rows.append(r)
    writecsv(OUT/"data/reference_speed_classes.csv",rows)
    for n in ("knee","hip_roll"):
        a=csvd("phase_peak_events");a=a[a.joint.str.endswith("_"+n)].to_dict("records")
        writecsv(OUT/f"data/{n}_load_diagnostics.csv",a)
    n=csvd("joint_torque_speed_margin");lookup=df.set_index(["case_id","joint"]);out=[]
    for r in n.to_dict("records"):
        j=lookup.loc[(r["case_id"],r["joint"])];s=r["code"]
        r.pop("p95_signed_cap_over_demand_lower_tail",None)
        r.update(stall_at11p1_over_demand_p99=SPEC[s][1]/max(.0001,j.p99_Nm),free_at11p1_over_p99_speed=SPEC[s][3]/max(.0001,j.rpm_p99),
            p05_signed_capacity_over_demand=j.available_over_demand_p05,clip_pct=j.clip_pct,max_clip_ms=j.longest_clip_ms)
        out.append(r)
    writecsv(OUT/"data/joint_torque_speed_margin.csv",out)
    options=[
        ("existing","existing i7C, PT2200, five protected branches",0,0,0,0,"existing slots and cable routes","baseline for comparison; measure leg peaks, fuse I²t, conversion/regen transients"),
        ("distributed","split left/right high-load feeds; dedicated return and overcurrent protection per feed",15,80,20000,85000,"allow distribution board/return routes; verify occupied layout","conditional planning allowance in published budgets"),
        ("higher_capacity","alternate matched converter and distribution, coordinated fusing plus regen handling",40,160,75000,230000,"converter/harness volume and cooling must be measured","sensitivity outside base budgets; 70 cm 20/30/40 A numbers not inherited"),
        ("battery","keep PT2200 through analysis; revisit internal resistance and cooling using loaded tests","","","","","cell space/CoM unknown for a replacement","no priced pack change until transient and runtime data exist"),
    ]
    writecsv(OUT/"data/power_architecture_options.csv",[dict(zip(["option","configuration","delta_mass_low_g","delta_mass_high_g","delta_cost_low_KRW","delta_cost_high_KRW","space","basis"],r)) for r in options])
    left=csvd("episode_summary")
    left=left[(left.outcome!="complete")].copy()
    left[["case_id","pack","motor","pose","cmd","mass","condition","seed","lead","duration_s","outcome","min_gap_mm","contact_ms","peak_roll_deg","peak_pitch_deg"]].to_csv(OUT/"evidence/failed_episodes.csv",index=False,encoding="utf-8-sig")
    inputs=csvd("simulation_case_registry");moving=csvd("episode_summary")
    rr=moving[(moving.seconds==18)&moving["pack"].isin(["KA","KR","KRP","K210"])].copy()
    rr.to_csv(OUT/"data/maneuver_screen.csv",index=False,encoding="utf-8-sig")
    rows=[("baseline lower","Rev1 installed 13 motors",1,"see package table","nine XL incl waist plus four XC for S0"),
          ("lower standard","idler HN11-I101",4,8470,"prior procurement L05; verify compatible idler if XM replaces joint"),
          ("lower standard","hip roll case screws",16,400,"L06"),("lower standard","ankle pitch axial screws",16,250,"L07"),
          ("lower standard","yaw bearing and washers",1,14250,"L09; provisional"),("lower standard","lower printed structures",1,"20000..65000","engineering allowance, no vendor quote"),
          ("lower standard","remaining fasteners and inserts",1,"10000..35000","engineering allowance"),
          ("lower standard","sole material / wear pieces",1,"5000..18000","engineering allowance"),
          ("new mounting","fittings per changed servo",1,"3500..7500","small fixtures/fasteners; extra local modified print up to 8000/affected hip or ankle roll"),
          ("power","optional split feed and protection",1,"20000..85000","extra beyond common upper harness budget; converter excluded"),
          ("upper","existing upper consumed / zero-stock purchase",1,"1257672 / 1304729","includes 2x XC330, common harness, i7C and PT2200; excludes waist XL")]
    writecsv(OUT/"data/budget_boundaries.csv",[dict(zip(["boundary","item","quantity_basis","unit_KRW","basis"],r)) for r in rows])
if __name__=="__main__":main()

