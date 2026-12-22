# 명륜이·율전이 Part 6.3.1

K210 집중 PPO 및 보행 안정성 연구. **Level B**, 독립 평가에 고정한 정책 **pathB_5000k**. 대표 질량의 시뮬레이션 순변위 기준 평균 0.1997 m/s, 범위 0.1983–0.2004 m/s. 명목 20초 목표·기하 동시 통과 30/30.

[Executive Summary](00_Executive_Summary.md) · [비교 데이터](data/final_policy_comparison.csv) · [대표 영상](videos/01_original_250k_final_actual020.mp4) · [그림](figures/) · [Part 6.4 인수인계](12_Part6_4_Engineering_Handoff.md) · [검증표](Verification_Matrix.csv) · [파일별 SHA-256](File_Manifest_SHA256.csv)

## 연구 문서

- [재현 환경과 대조군](01_Previous_Research_and_Baseline_Reproduction.md)
- [보상 함수 감사](02_Reward_Function_Audit.md)
- [자세와 하중 전달](03_K210_Posture_and_Load_Diagnostics.md)
- [Hip Roll 반복 부하](04_Hip_Roll_Bottleneck_Study.md)
- [보상과 커리큘럼 실험](05_Reward_and_Curriculum_Experiments.md)
- [PPO 학습과 고정된 선정](06_PPO_Training_and_Checkpoint_Selection.md)
- [속도와 보행 품질](07_Gait_Quality_and_Landing_Improvement.md)
- [불확실성·세 질량·지속 보행](08_Domain_Randomization_and_Robustness.md)
- [외란 회복과 안전 정지](09_Disturbance_Recovery_and_Safe_Stop.md)
- [13축 구동 성능과 전원](10_Motor_Load_and_Electrical_Analysis.md)
- [정책 선정과 K210 타당성](11_Final_Policy_and_K210_Feasibility.md)
- [Part 6.4 구조 하중 인수인계](12_Part6_4_Engineering_Handoff.md)
- [남은 위험과 실물 시험](13_Remaining_Risks_and_Physical_Test_Plan.md)

## 재현

Windows x64, 기존 p4env 및 MuJoCo·Torch·CadQuery/OCP·SciPy·NumPy·Pandas·Matplotlib·Pillow·FFmpeg를 사용했다. 패키지의 모델 XML·보정·핵심 체크포인트·500 Hz 계측 파일이 재생 입력이다. 새 결과를 만드는 스크립트를 실행할 때는 결과 폴더를 복제하고 별도 작업본에서 진행한다. MuJoCo Python 패키지 경로를 MUJOCO_PY_PACKAGE로 지정한 뒤 scripts/build_native.cmd로 병렬 해석기를 빌드할 수 있다. 재현 시험 reproduce.py, 단계별 PPO study_driver.py, 보정 및 개발 검증 selection.py, 독립 시험 independent.py, STEP 검토 step_review.py, 하중 engineering_loads.py, 요약 tabulate631.py가 실제 사용 코드다. prepare_inputs.py와 과거 원자료 교차대조는 같은 상위 경로의 Part 6.3 보관본을 사용한다. 캐시·중간 학습 환경은 업로드 폴더 밖에 둔다.

원본 연구 노출량·예측 모델·보정 및 최종 독립 시드를 분리했다. 결과는 로컬 시뮬레이션과 지정 자세의 STEP 대조이며, 다음 기구 연구의 승인은 연구 책임자에게 있다.
