"""Append evidence-driven diagnostic notes to the generated reports, with measured denominators."""
from reports631 import *
def add(name,section,text):
    p=ROOT/name;marker="\n\n## "+section+"\n\n";old=p.read_text(encoding="utf-8");p.write_text(old.split(marker)[0].rstrip()+marker+text.strip()+"\n",encoding="utf-8")
def main():
    opt=json.loads((ROOT/"configs/final_freeze.json").read_text());sel=opt["selected"]
    train=read(D/"training_run_manifest.csv");hist=read(E/"prior/K210_C.csv");hist["block_250k"]=(hist.transitions-1)//250000
    cols=[k for k in ("team","speed","progress","upright","balance","landing","knee_extension","saturation","energy","fall","reward","forward_m_s","speed_error_abs") if k in hist]
    old=hist.groupby("block_250k",as_index=False)[cols].mean();dump(old,"data/previous_reward_history.csv")
    v=read(D/"reward_component_audit.csv");v=v[(v.policy=="old0")&v.term.isin(["team","speed","landing","saturation","energy","fall"])]
    v=v.pivot(index="term",columns="phase",values="mean_per_tick");t=table(["항목","전체 20 ms당","왼발 지지","오른발 지지","양발 지지"],[[idx,*[f(v.at[idx,k],5) if k in v else "표본 없음" for k in ["episode","left","right","double"]]] for idx in v.index])
    p=read(D/"final_policy_comparison.csv").set_index("policy")
    add("02_Reward_Function_Audit.md","원본 정책 재생의 항별 기여",t+f"\n\n정지·낙상 비용은 사건이 발생한 뒤에만 보상을 바꾼다. 무낙상 표본의 fall 기여가 0이어도 학습 시 가중치를 껐다는 뜻은 아니다. 기존 단일 명령 0.422에서 원본 {f(p.at['old0','fixed_0422_speed'],3)}, 기존 1M {f(p.at['old1m','fixed_0422_speed'],3)} m/s였다. 같은 속도 비교에는 각각의 보정 명령을 사용했다. 기존 1M 학습 로그도 250k 구간별로 나눴다. [기존 학습 항별 변화](data/previous_reward_history.csv) · [고정·보정 실제 속도](data/final_policy_comparison.csv)")
    q=read(D/"quality_15a.csv");ov=q[q.trace.str.contains("repro_K210_C_0_straight")].iloc[0];nv=q[q.trace.str.contains("repro_K210_C_250000_straight")].iloc[0]
    h=read(D/"hip_roll_load_diagnostics.csv");s=h[(h.phase=="all")&h.policy.isin(["old0","old250000"])].groupby(["policy","joint"]).mean(numeric_only=True)
    vv=table(["대표 좌측 관절","원본 오차 RMS °","250k 오차 RMS °","원본 요구 P95 N·m","250k 요구 P95 N·m","원본 제동 포화 %","250k 제동 포화 %"],[[j,*[f(s.loc[(pol,j),col]) for col in ("tracking_rms_deg","request_p95_Nm","braking_sat_pct") for pol in ("old0","old250000")]] for j in ("l_hip_roll","l_knee","l_ankle_pitch")])
    add("03_K210_Posture_and_Load_Diagnostics.md","같은 속도의 자세-부하 변화",vv+f"\n\n고관절 중심의 보폭당 측방 이동 폭은 {f(ov.hip_yaw_center_stride_lateral_ptp_mm)} → {f(nv.hip_yaw_center_stride_lateral_ptp_mm)} mm, 골반 roll 폭은 {f(ov.pelvis_roll_stride_ptp_deg)} → {f(nv.pelvis_roll_stride_ptp_deg)}°였다. 모든 값은 같은 명목 속도의 대표 재생 한 쌍이며 재질·감쇠의 실기 인과 추정에는 사용하지 않았다.")
    mass=read(E/"prior/full_mass_inertia.csv");mass=mass[mass.pack=="K210"].set_index("mass");rr=[]
    for k,g in [("min",1393.64),("rep",1497.28),("max",1606.36)]:
        z=mass.loc[k];com=np.asarray(json.loads(z.com_home_world_m))*1000;I=np.asarray(json.loads(z.I_home_world_at_com_kgm2));rr.append([k,f(g,2),f(z.kg,6),", ".join(f(x,2) for x in com),", ".join(f(v,5) for v in np.diag(I))])
    add("01_Previous_Research_and_Baseline_Reproduction.md","고정 물성과 구동기",table(["질량 장부","상체 g","전신 kg","home CoM 월드 x,y,z mm","CoM 기준 관성 Ixx,Iyy,Izz kg·m²"],rr)+"\n\n13축은 XL430-W250-T 7개, XC430-W240-T 4개, XM430-W210-T 무릎 2개다. 상체 어깨는 XC330-T288-T 2개다. 좌우 링크 길이와 관절축·앵커·발 형상은 Rev1 모델에서 가져왔다. [원본 관성 텐서](evidence/prior/full_mass_inertia.csv) · [모터 제원](models/p62_inputs/data/motor_specifications.csv)")
    dev=read(D/"development/detector_comparison.csv");z=[]
    for (pol,ctl),g in dev.groupby(["policy","controller"]):
        l=g[g.scene=="large"];w=g[g.scene=="watch"];sm=g[g.scene=="small"]
        z.append([pol,ctl,f"{int(w.false_stop.sum())}/{len(w)}",f"{int(sm.small_recovered.sum())}/{len(sm)}",f"{int(l.stop_success.sum())}/{len(l)}",f(l.reaction_delay_s.median()),f(l.duration_s.median())])
    timeline=read(D/"disturbance_response_timeline.csv");lc=timeline[(timeline.scene=="large")&(timeline.mass=="rep")];fail=lc[lc.fall==1];ns=len(fail)
    report="기존 4초 펄스 원본의 대표 재생 시각은 "
    prior=read(D/"baseline_reproduction.csv");histL=prior[(prior.policy_id=="old0")&(prior.scene=="large")]
    report+=f"감지 {f(histL.detect_s.min())}–{f(histL.detect_s.max())} s, 종료 {f(histL.duration_s.min())}–{f(histL.duration_s.max())} s였다. "
    report+=f"선정 정책의 대표 12 N 독립 시험 {len(lc)}건 중 낙상 {ns}건. 전체의 감지 지연 중앙 {f(lc.delay_s.median())} s, 외란 후 400 ms Hip Roll 포화 중앙 {f(lc.hiproll_sat_first400_pct.median())}%. "
    if ns:report+=f"낙상 중 감지 전 종료 {int(fail.detected_s.isna().sum())}건, 정지 명령 상태에 들어가기 전 종료 {int(fail.stand_cmd_start_s.isna().sum())}건이었다. "
    report+="감지 후에도 낙상한 시행은 감지만 앞당기면 해결된다는 가설을 지지하지 않는다. 감속 명령·지지발·반대 발의 다음 착지·CoM 운동량과 관절 포화를 시간순서로 비교했다. 모터 한계와 학습 분포의 기여는 실기 식별 전에는 분리할 수 없다."
    add("09_Disturbance_Recovery_and_Safe_Stop.md","감지·명령·낙상 순서",table(["정책","감지기","감시 오정지","4 N 회복","12 N 정지","12 N 지연 s","12 N 종료 s"],z)+"\n\n"+report+" [시행별 시각·지지발·부하](data/disturbance_response_timeline.csv)")
    cp=read(D/"checkpoint_evaluation.csv").set_index("policy");lp=opt["long_quality_comparator"];v=cp.loc[lp];nn=4
    add("06_PPO_Training_and_Checkpoint_Selection.md","접촉 품질이 좋은 장기 정책을 별도 보존",f"{lp}의 개발 검증 착지 {f(v.impact_30ms_p95_BW)} BW, 양발 지지 {f(v.both_support_pct)}%, 세 질량 목표속도 {int(v.speed_pass)}/{int(v.speed_n)}, 일반 정지 {int(v.stop)}/{nn}. 장기 학습의 최종 시점 {opt['long_endpoint']}과 함께 독립 시험에 포함했다. 접촉 지표 개선과 출발·정지 능력은 따로 확인해야 한다.")
    rec=ROOT/"configs/recovery_decision.json"
    if rec.is_file():
        v=json.loads(rec.read_text());add("06_PPO_Training_and_Checkpoint_Selection.md","한정된 외란 추가 학습",f"{v['parent']}에서 500,000 transitions를 추가했다. 무외란 오정지 억제·작은 외란 회복·12 N 정지·8 N 정지·생존 순서로 기록한 개발 벡터는 {v['original_rank']} → {v['challenger_rank']}였다. 일반 보행 합격 유지 판정 {v['nominal_gate']}, 외란용 후보 채택 {v['accepted']}. [채택 기준 및 결과](configs/recovery_decision.json)")
    seg=read(D/"endurance_segment_results.csv");rr=[]
    for sc,s in seg.groupby("scene"):
        forward=s.window_in_band.dropna();stand=s.stand_window_low_speed.dropna();turn=s[np.abs(s.commanded_yaw)>.2]
        agree=np.mean(np.sign(turn.actual_heading_delta_deg)==np.sign(turn.commanded_yaw)) if len(turn) else np.nan
        rr.append([sc,len(s),f"{int(forward.sum())}/{len(forward)}" if len(forward) else "해당 없음",f"{int(stand.sum())}/{len(stand)}" if len(stand) else "해당 없음",f(100*agree,1) if len(turn) else "해당 없음"])
    add("08_Domain_Randomization_and_Robustness.md","지속 및 전환 구간 판정",table(["시나리오","기록 1초 창","명령 속도 ±10%","정지 저속 창","요 명령·실제 회전 부호 일치 %"],rr)+"\n\n각 1초 창은 같은 궤적의 반복 측정이다. 독립 시행 수와 구분한다. 가속·속도 전환 직후는 정상 속도 분모에서 제외했다. 저속 정지 창은 보조 지표이고 정지 안전 판정에는 양발 하중과 기울기를 함께 쓴다. [창별 계측](data/endurance_segment_results.csv)")
    lo=read(D/"holdout"/("transfer_"+sel+".csv"));rr=[];norm=read(D/"long_duration_evaluation.csv");sustain=norm[norm.scene=="straight"]
    lo["pass_at_goal"]=(lo.complete.eq(1)&lo.safe_geometry.eq(1)&np.where(lo.goal.eq(0),(lo.speed_m_s.abs()<.025)&lo.both_support_pct.ge(80)&lo.tilt_rms_deg.lt(7),(lo.speed_m_s-lo.goal).abs().le(.1*lo.goal))).astype(int)
    dump(lo[["case_id","mass","lead","goal","speed_m_s","complete","safe_geometry","both_support_pct","pass_at_goal"]],"data/low_speed_transfer.csv")
    for target,ss in lo.groupby("goal"):
        rr.append([f(target),str(int(ss.pass_at_goal.sum()))+"/"+str(len(ss)),f(ss.speed_m_s.min(),3),f(ss.speed_m_s.max(),3)])
    dt=table(["계획 길이 s","선행발","기록 s","순전진 m","평균속도 m/s","최저 간극 mm","13축 ΣI²t A²s (50 Hz)"],[[int(v.seconds),int(v.lead),f(v.duration_s,1),f(v.forward_displacement_m),f(v.speed_m_s,3),f(v.min_foot_gap_mm),f(v.winding_I2t_A2s_50Hz,1)] for v in sustain.itertuples()])
    add("08_Domain_Randomization_and_Robustness.md","저속 전달과 장시간 순변위",table(["목표 m/s","합격/시행","최저 m/s","최고 m/s"],rr)+"\n\n"+dt+"\n\n0 명령은 평균 순이동 <.025 m/s, 양발 하중 ≥80%, 기울기 RMS <7°로 보조 판정했다. 보행 속도는 초기 명령 방향 순변위, 전류제곱 적분은 발열 비교량이다. [저속 시행별 결과](data/low_speed_transfer.csv)")
    bus=read(D/"electrical_bus_estimates.csv");ids=read(D/"gait_quality_summary.csv");ids=ids[(ids.scene=="straight")&(ids.mass=="rep")&(ids.cond=="nominal")&ids.split.isin(["holdout_instrumented","holdout_joint_compare"])]
    rr=[]
    for name,sub in bus[(bus.case_id.isin(ids.case_id))&(bus.model=="higher_loss")].groupby("policy"):
        leg=sub[sub.branch.isin(["leg_L","leg_R"])];b=sub[sub.branch=="bus15"];rr.append([name,f(leg.peak_A.max()),int(leg.longest_over_2p5_ms.max()),f(b.peak_A.max()),f(b.rms_A.mean()),f(b.braking_mechanical_J.mean()),f(b.total_servo_winding_I2t_A2s.mean())])
    add("10_Motor_Load_and_Electrical_Analysis.md","같은 속도의 동시 공급전류 상측 시나리오",table(["정책","다리 피크 A","최장 >2.5A ms","15축 피크 A","15축 RMS A","음의 기계일 J","ΣI²t A²s"],rr)+"\n\n제조사 그래프의 시험 전압은 그림에 명시되지 않아 12 V 기준으로 11.024 V에 스케일했다. 측정 저속 끝점에서의 유지와 고속 자유속도까지의 테이퍼, 역구동 제동 여유는 모델 가정이다. 실제 연속 정격 및 회생 버스 전압을 이 계산으로 대체할 수 없다.")
    qtab=table(["정책","재신전 P95 N·m","체공 %","발 들어올림 mm","미끄럼 mm/s P95","몸통 roll/pitch RMS °","기타 병목 (%)"],[[k,f(r.reextension_torque_p95_Nm),f(r.flight_any_pct),f(r.foot_lift_mm),f(r.force_weighted_slip_p95_mm_s),f(r.roll_rms_deg)+"/"+f(r.pitch_rms_deg),r.worst_other_joint+" "+f(r.worst_other_sat_pct)] for k,r in p.iterrows()])
    def purpose(k,r):
        if k==sel:return "연구 기준 선정"
        if k==opt["long_quality_comparator"]:return "장기 접촉품질 비교"
        if k in ("old0","old250","old1m"):return "과거 정책 대조군"
        if k=="stopFT_500k":return "외란 추가학습 도전자"
        if k in opt["training_replicates"]:return "훈련 시드 재현 비교"
        return "두 출발점 또는 종료점 비교"
    mdf=read(D/"mass_robustness_summary.csv")
    rtab=table(["정책","min/rep/max 속도+기하 (각 10)","작은 회복 / 큰 정지 (각 4)","일반 정지 (4)","STEP mm","지속 통과 s","분기 피크 A","판단"],[[k,"/".join(str(int(mdf[(mdf.policy==k)&(mdf.mass==m)].target_safe.iloc[0])) for m in ("min","rep","max")),str(int(r.small_recovered))+"/"+str(int(r.large_stopped)),int(r.ordinary_stop),f(r.STEP_min_mm),f(r.long_max_completed_s,0),f(r.branch_peak_A),purpose(k,r)] for k,r in p.iterrows()])
    gait=read(D/"gait_quality_summary.csv");gait=gait[(gait.policy==sel)&(gait.split=="holdout_instrumented")&(gait.scene=="straight")&(gait.mass=="rep")&(gait.cond=="nominal")]
    slip_note=f"대표 양쪽 선행발의 단단한 접지 구간 미끄럼/스트라이드 비율 {f(gait.slip_over_stride_pct.min())}–{f(gait.slip_over_stride_pct.max())}%는 5% 품질 목표를 넘었다. 양측 중 낮은 발 상승은 {f(gait.min_side_swing_lift_mm.min(),1)} mm였다. "
    add("00_Executive_Summary.md","정책별 보행 품질과 검증 범위",slip_note+"\n\n"+qtab+"\n\n"+rtab+"\n\n모든 정책의 실물 검증은 미수행이다. 독립 공통 대조 시험과 선정 정책의 확대 외란 시험은 분모가 다르다. 정책별로 새 STEP 검사 또는 장시간 시험 자료가 없는 칸은 미측정으로 표시했다. [전체 표와 선정 근거](data/final_policy_comparison.csv)")
    cad=read(E/"STEP_interference.csv");poses=[]
    for name,group in cad.groupby("pose",sort=False):
        foot=group[(group.region=="feet")&(group.method=="exact_STEP")]
        close=foot.loc[foot.gap_or_lower_mm.idxmin()];regions=group[group.region!="feet"]
        sensing="≥11.00" if close.sim_gap_mm>=10.99999 else f(close.sim_gap_mm)
        poses.append([name,f(close.t_s,3),sensing,f(close.gap_or_lower_mm),close.part_A+" / "+close.part_B,int(regions.added_flag.sum())])
    add("12_Part6_4_Engineering_Handoff.md","8개 시각의 실제 STEP 대조",table(["선별 자세","시각 s","충돌 모델 mm","신발 포함 STEP mm","최근접 실제 부품","타 부위 추가 겹침"],poses)+"\n\n기존 충돌 추적값의 ≥11 mm는 기록 상한이므로 더 큰 간극의 실제 크기는 STEP 열에서 확인한다. 각 시각에 좌·우 출력물/뒤꿈치/발끝 9개 쌍의 B-rep 거리 또는 보수적 경계상자 하한을 사용했다. 발 간극 최솟값은 정확 거리 쌍에서 구했으며 이미 그보다 먼 쌍만 하한으로 제외했다. 무릎·정강이·모터 케이스는 영역별 근접 후보를 삼각화로 좁혀 실제 형상으로 대조했다. 중립 조립 겹침과 비교했으며 모든 부품쌍 연속시간 증명은 아니다. [자세·부품·교차 체적](evidence/STEP_interference.csv)")
    nstep=read(E/"STEP_nominal_minima.csv")
    nr=[]
    for mass,s in nstep.groupby("mass"):
        r=s.loc[s.STEP_gap_mm.idxmin()];nr.append([mass,r.source_trial,f(r.t_s,3),f(r.sim_min_mm,3),f(r.STEP_gap_mm,3),f(s.STEP_overlap_mm3.max(),3)])
    add("12_Part6_4_Engineering_Handoff.md","명목 30회에서 고른 질량별 최소 간극 자세",table(["질량","원 시행","시각 s","충돌 모델 mm","실제 STEP mm","최대 겹침 mm³"],nr)+"\n\n각 질량 10회의 전체 500 Hz 발 간극을 훑은 뒤 해당 최저 시점을 원래 추론 묶음으로 재생했다. 출력물·뒤꿈치·발끝의 좌우 조합 9개를 각 자세에서 실제 B-rep으로 대조했다. 별도의 큰 사선 외란 낙상에서 발생한 겹침과 정상 보행의 발 간극을 구분한다. [27개 실제 거리](evidence/STEP_nominal_minima.csv) · [재생 자세 및 하중](evidence/STEP_nominal_frames/)")
    governing=read(H/"Governing_Load_Cases.csv")
    add("12_Part6_4_Engineering_Handoff.md","계측 시행 전체에서 확인한 분류별 극값",table(["분류","지배 기준","재생 확인값","관절","시각 s"],[[r.load_class,r.criterion,f(r.replay_value,3),r.joint,f(r.time_s,3)] for r in governing.itertuples()])+"\n\n명목·서보/접촉·외란·대표 계측 시행에서 분류별로 고른 원 시점이다. 원래 시행의 추론 묶음과 초기 상태를 그대로 재생해 각 극값을 다시 확인했다. 12개 사건마다 같은 시각의 13축 힘·모멘트·자세·요구 및 전달 토크와 앞뒤 100 ms 이내의 500 Hz 원자료를 남겼다. [지배 사건과 원시험 ID](handoff/Part6_4_Input/Governing_Load_Cases.csv) · [동시각 156개 단면 벡터](handoff/Part6_4_Input/Governing_Simultaneous_Vectors.csv) · [원시 시간 창](handoff/Part6_4_Input/case_windows/)")
    push=read(D/"disturbance_test_registry.csv");rp=push[push.mass=="rep"].copy();rr=[]
    for (sc,var),s in rp.groupby(["scene","variant"],dropna=False):
        suc=int((s.small_recovered if sc=="small" else s.stop_success).sum())
        rr.append([sc,var,int(s.strength_N.iloc[0]),f(s.push_s.iloc[0],2),f(s.onset_s.iloc[0]),suc,len(s),int(s.complete.sum())])
    add("09_Disturbance_Recovery_and_Safe_Stop.md","기존 기준 외란과 방향 변화 구분",table(["외란","형태","N","길이 s","시각 s","성공","시행","생존"],rr)+"\n\nstd는 좌우 측방 0/180°와 torso 기준 높이, oblique는 35/215°와 +40 mm다. min/max의 100 ms 앞뒤 자극은 위 대표 집계에서 제외했다. 같은 시드·선행발에 대해 방향·높이를 바꾼 짝지은 시험이므로 Wilson 구간은 독립 베르누이 가정의 기술적 참고치다.")
    pareto=[]
    for label,row in p.iterrows():
        dominators=[]
        for rival,b in p.iterrows():
            if label==rival:continue
            var=["safe_target_n","ordinary_stop","small_recovered","large_stopped","both_support_pct","impact_30ms_p95_BW","hip_roll_sat_pct","knee_sat_pct","branch_peak_A"]
            signs=np.array([1,1,1,1,1,-1,-1,-1,-1]);dif=(b[var].to_numpy(float)-row[var].to_numpy(float))*signs
            if np.all(dif>=-1e-6) and np.any(dif>1e-6):dominators.append(rival)
        pareto.append(dict(policy=label,dominated_by=",".join(dominators),nondominated=int(not dominators),basis="9 prespecified directions; descriptive independently evaluated outcome, not reselection"))
    write(D/"pareto_comparison.csv",pareto)
    add("11_Final_Policy_and_K210_Feasibility.md","다목적 비교","목표 속도·정지·외란·양발 지지는 높을수록, 충격·주요 관절 포화·다리 전원 피크는 낮을수록 유리한 방향으로 9개 값을 비교했다. 1개 이상 개선되고 어느 항목도 악화되지 않을 때만 우월로 표시했다. 사전 선정된 정책은 유지했다. [Pareto 비교표](data/pareto_comparison.csv)")
if __name__=="__main__":main()

