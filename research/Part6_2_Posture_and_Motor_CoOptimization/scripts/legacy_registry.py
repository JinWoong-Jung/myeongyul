"""Transfer the 70 cm findings by issue and state what the current measurement can establish."""
from model62 import *
def main():
    refs={r["title"]:r["readonly_url"] for r in readcsv(OUT/"evidence/legacy_sources.csv")}
    data=[
    ("REPORT.md","VALUE-B 3.734 kg","이식 PPO","원본 PPO의 중량 모델 이식 실패","CoM 약 344 mm, 발목 위치강성만으로 직립 실패","게인·한계 분리, IK와 지지측 피드백","보강·게인 조합에서 실속도 약 0.018 m/s","원본 재현과 신규 정책평가 분리","동일 13축·52관측 대조군을 20초 양 선행으로 재현","V01","재현","실기 이식"),
    ("REPORT.md","VALUE-B","scripted","골반 높이 고정","고정 높이가 극단적인 관절각을 유도","지지발·CoM 기준 IK","한발지지와 저속 스크립트 보행","동일 발 위치에서 높이의 가능 범위","6개 높이 오프셋, 실패 보존","V02","정적 계산","동적 목표 높이"),
    ("REPORT.md","VALUE-B","scripted","지지발 위로 체중이 충분히 이동하지 않음","준정적 Hip Roll 토크가 큼","같은 편으로 기울이고 전방 피치 적용","20도와 6도는 당시 조합의 조건","머리·센서 기울기도 제약","현재 단하지지 좌우 각도 및 CoM 반력","V03","정적/동적 계측","실제 외피 흔들림"),
    ("00_Report.md","CX 및 Functional CAD V1","A_G0/G1","착지 과굴곡 및 재신전","주파수와 보상 변화에 따라 동적 여유 변화","무릎·착지 보상 분리","0.20에서 Hip Pitch 동적비 1.01→1.46","현재에도 같은 원인인지 확인","지면 수직력으로 위상 분할, 동시각 요구/적용토크","V04","신규 동적 계측","실기 감속 곡선"),
    ("00_Report.md","CX/V1","A_G1_s15","빠른 주파수에서 속도와 미끄럼 상충","2 Hz 미끄럼 P95 280~310 mm/s","주파수별 속도와 미끄럼 함께 기록","CX와 V1의 목표속도 판정 차이","정책 명령과 실속도 분리","1.25~2.00 Hz와 이동·GRF 분석","V05","신규 스크리닝","실제 밑창 물성"),
    ("A_B_PLUS_FINAL.md","V2 70 cm","ft03/m_hp210_kl","강화 후 병목 전이","A+ 무릎 H150, B+ W350에서 무릎·Hip Pitch 여유가 다름","동일 정책·동일 전압 비교","당시 m_hp210_kl 생존 87.1%, B+ 무릎 stall/P99 1.36","70 cm 가격·배치 직접 적용은 부적합","X430 위주 60 cm 맞춤 조합과 비용 비교","V06","교차 재시험","외란 하드웨어"),
    ("RL_FT02_FT03.md","V2","ft02/ft03","좌우 Roll 부호 및 Pitch/Roll 축 혼동","거울 대칭 축/센서 이름 정정","축 벡터와 실측 방향 확인","6축 CAD-관절 매핑 재평가","반대편 축이 반대 부호","명명 인덱스·기준축 회귀","V07","수치 검산","조립 영점"),
    ("MODEL_VALIDATION.md","70 cm V2","정합 정책","기존 IMU와 신규 IMU 차이","센서 위치와 좌표 회전은 다른 입력","시각·물리 및 센서 방향 분리","기존 정책 관측 정의 재사용","60 cm PCB 관측축 90도 정합","동위치 두 site, 수평축 회전 검산","V08","수치/재현","실물 자이로 축"),
    ("00_Report.md","CX/V1","A_G0/G1","기준 자세 캐시와 실제 홈 혼용","관측 영점과 행동 기준각을 동시 변경하면 원인 불명","대조 정책 동결","정책별·자세별 결과 분리","같은 52 입력 유지","init/obs/out을 개별 변경","V09","요인 실험","재학습 시 목표 자세"),
    ("00_Report.md","CX/V1","A_G0/G1","반대쪽 잠김·과신전","최대 굴곡만으로 양쪽 지지 상태를 알 수 없음","양쪽 무릎각과 착지 동시 계측","자세 보상으로 일부 완화","60 cm의 과굴곡 여부를 독립 확인","양발 동시각, 0/3/60도 진단 경계","V10","신규 계측","역치 임상·실물 기준 아님"),
    ("MODEL_VALIDATION.md","Rev1 CAD","collision guard","발바닥 상자만으로 간섭 누락","실제 발·브래킷 외곽과 불일치","Rev1 실제 메시 대응","CAD 외곽 정합 후 위험 재평가","발·부츠와 장착부 형상 포함","좌우 5×5 거리·접촉 센서와 10개 메시","V11","수치/신규 계측","비강체 변형"),
    ("RL_FT02_FT03.md","V2","ft03","Hip Yaw 없는 내전 제한","yaw에 따라 두 발 최단 간격 변화","yaw 포함 CAD 가드","급회전·교차 시 간섭 감소","60 cm는 6.1 재구성 가드 사용","42 ms 예측과 양 선행 운용","V12","신규 계측","실기 보정량"),
    ("00_Report.md","CX","A_G1","밑창과 바닥 동시 변경","유효 접촉 강성 해석 불가","바닥 고정, 밑창 값만 변경","완충에서 Hip Pitch 여유 소폭 증가","현 V1에도 영향 분리","솔 우선순위·solref만 변화","V13","요인 실험","TPU 물성"),
    ("REPORT.md","VALUE-B","scripted/PPO","토크 상한과 P 게인 혼동","강화 동시 적용 시 개선 원인 불명","게인과 상한을 별도 시험","강화만으로 실패한 조합 존재","게인·감속 한계·유격·지연 분리","gain90/110, caps85, speed85, brake70","V14","요인 실험","실제 서보 내부 루프"),
    ("MODEL_VALIDATION.md","Rev1 및 V2","motor fit","교체 질량 작용점 오류","Hip Pitch 22, Knee 11.7, Ankle Roll 36.5 mm 차이","기구 기준과 질량 중심 좌표 대조","수정 위치 필요성이 보고됨","60 cm 배치는 STEP 질량 중심 사용","모터 단품 위치·링크 관성, 성능/질량 대조","V15","수치 검산","피팅·로터 관성"),
    ("00_Report.md","CX/V1","A_G1","속도 명령·완주와 실이동 혼용","모델 변경 후 보폭 감소","월드 속도·미끄럼 별도 측정","V1에서 같은 정책이 0.20 추종 미달","정지 후 생존도 가능","CoM 적분·고정 전방·양 선행 비교","V16","신규 계측","장시간 방향 표류"),
    ("POWER_MARGIN_TABLES.md","A+/B+","m_hp210_kl","포화된 출력으로 마진 과대평가","실제 적용은 이미 상한에서 잘림","요구·적용 분리, 곡선상 동시 운용점","강화 뒤 다른 축·속도 구간이 제한","60 cm 11.024 V 별도 평가","구동/제동 및 외삽 구간 분리","V17","수치/신규 계측","단자 공급전류·연속 토크"),
    ("00_Report.md","V1","wrench_export","관절 단면력을 모터축 하중과 동일시","힘·모멘트 기준점과 하중 분담이 다름","동일 시각 반력/모멘트와 원점 저장","하중 케이스 인수인계","모터·아이들러 분담 미정","세계→힌지, 양측 지지 시나리오","V18","신규 계측","실제 반경/축력 분담"),
    ("MODEL_VALIDATION.md","V2","render replay","표시 화면으로 충돌 판단","시각 메시와 물리 geom 마스크가 독립","물리 배열·접촉센서 대조","시각 추가 후 물리 차이 0으로 보고","영상은 보행 예시, 데이터로 간섭 확인","해석 MJCF와 계측 후처리 렌더 분리","V19","수치 검산","케이블·천 접촉"),
    ]
    columns="source_document source_model source_policy observed_problem root_cause_evidence previous_fix previous_result current_V1_relevance transfer_method regression_test verification_status remaining_uncertainty".split()
    rows=[]
    for i,r in enumerate(data):
        row=dict(zip(columns,r));row.update(legacy_issue_id=f"L{i+1:02}",source_url=refs.get(r[0],""));rows.append(row)
    writecsv(OUT/"data/legacy_lessons_registry.csv",rows)
    writecsv(OUT/"data/regression_test_matrix.csv",[dict(id=r["regression_test"],legacy_issue=r["legacy_issue_id"],test=r["transfer_method"],status=r["verification_status"],open=r["remaining_uncertainty"]) for r in rows])
if __name__=="__main__":main()

