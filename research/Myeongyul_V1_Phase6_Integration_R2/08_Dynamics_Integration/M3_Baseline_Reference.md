# M3를 재현하는 기준

**연구용 비교점은 DYN-M3 2,903.233 g이다.** N2 Balanced, F, 고관절 HIP-H1, Knee A, 기존 Roll, E-X와 기존 배선 귀속을 사용한다. 후방 지지, 5-B.1 신규 배선, 6-D 출력 권고, 수정 체결품은 미반영이다. 물성 실측이나 가동 승인은 없다.

## 입력을 잠그는 방법

[M3/Models/M3.xml](../06_Research_Index/Evidence/M3/Models/M3.xml) · [M3/Configs/M3.json](../06_Research_Index/Evidence/M3/Configs/M3.json) · [M3/Inputs/pathB_5000k_actor.pt](../06_Research_Index/Evidence/M3/Inputs/pathB_5000k_actor.pt) · [M3/Checks/Actor_Contract.json](../06_Research_Index/Evidence/M3/Checks/Actor_Contract.json) · [M3/Checks/Actor_Tensors.csv](../06_Research_Index/Evidence/M3/Checks/Actor_Tensors.csv) · [A9/Joint_Motor_Map_5A9.csv](../06_Research_Index/Evidence/A9/Joint_Motor_Map_5A9.csv)

- 좌표는 중립 조립계 +X 좌측, −Y 전방, +Z 위다. COM은 [0.704, −9.102, 281.399] mm다. 원점과 링크 로컬은 [M3/COM_Reconciliation.csv](../06_Research_Index/Evidence/M3/COM_Reconciliation.csv)에서 구분한다. 5-A.9 기계 장부만으로 전신을 재구성하지 않는다.
- [M3/Part_To_Link_Mapping.csv](../06_Research_Index/Evidence/M3/Part_To_Link_Mapping.csv) · [M3/Mass_Reconciliation.csv](../06_Research_Index/Evidence/M3/Mass_Reconciliation.csv) · [M3/Inertia_Reconciliation.csv](../06_Research_Index/Evidence/M3/Inertia_Reconciliation.csv) · [M3/Checks/M3_Contributions.csv](../06_Research_Index/Evidence/M3/Checks/M3_Contributions.csv)로 624행 중 477개 양의 질량을 링크 17개에 합친다. 나머지 147개는 참조 형상이다. 모터 57분할은 15대로 귀속한다. 전장 416 g과 팩 232 g, 케이블 254.683 g이 이미 포함돼 있다.
- 6-0은 6-A W 대조군의 F3 76건에서 기록 18개 배열 차이 0을 보고했다. 142자세 독립 FK, 11개 정책·정규화 텐서 비교는 기존 검증이다. 이번에는 그 표와 해시를 대조했다. [M3/Checks/Phase6A_Reproduction.csv](../06_Research_Index/Evidence/M3/Checks/Phase6A_Reproduction.csv) · [M3/Checks/FK_Independent.csv](../06_Research_Index/Evidence/M3/Checks/FK_Independent.csv) · [M3/Checks/Batch_Parity.csv](../06_Research_Index/Evidence/M3/Checks/Batch_Parity.csv)

## 직진과 반복을 따로 읽기

| 추론 | 구간 | 목표 m/s | 종합 | 완주 | 완주 평균 m/s | 최악 횡이탈 mm |
|---|---|---|---|---|---|---|
| 배치 | cycle | 0.35 | 16/16 | 16 | 0.34768 | 97.96 |
| 배치 | std | 0.35 | 15/16 | 16 | 0.34686 | 102.61 |
| 배치 | cycle | 0.4 | 9/16 | 16 | 0.3926 | 133.0 |
| 배치 | std | 0.4 | 12/16 | 16 | 0.38985 | 106.29 |
| 배치 | cycle | 0.2 | 6/6 | 6 | 0.20121 | 39.08 |
| 배치 | std | 0.2 | 6/6 | 6 | 0.20064 | 29.62 |
| 단건 | cycle | 0.4 | 10/16 | 16 | 0.39273 | 133.0 |
| 단건 | cycle | 0.35 | 15/16 | 16 | 0.34765 | 101.41 |
| 단건 | std | 0.4 | 13/16 | 16 | 0.39008 | 108.74 |
| 단건 | std | 0.35 | 15/16 | 16 | 0.34686 | 102.61 |

명목 F3의 std는 20초 직진, cycle은 세 차례 정지·재출발을 포함한 36초다. 배치와 단건의 시드가 겹친다. 각 16건은 8개 시드와 두 시작 위상이다. 명령 0.20은 6건씩이다. 즉시 중단과 종료 후 판정을 구분한다. 직진은 3초 이후, 반복은 각 출발 후 3.00~5.98초를 사용한다. 속도 오차 ±0.02 m/s, 방향 5°, 최악 축 포화율 20%, 최대 횡이탈 100 mm가 주요 경계다. 자세·착지·충돌을 포함한 전체 규칙은 [M3/Dynamic_Model_Report.md](../06_Research_Index/Evidence/M3/Dynamic_Model_Report.md)에 있다.

0.40 반복은 배치 16건 완주, 48회 재출발 국소 구간 통과와 전역 기준 7건 탈락이 공존한다. [원인표](Cycle40_Audit.csv)의 first_over_s 범위는 24.138~35.518초다. 사용자에게 보일 때 9/16을 종합 성공으로 쓴다. 단건 대조 64건은 추가 표본으로 누적하지 않는다. 질량 분포와 영점에 민감하다. 0.35 반복 영점 σ=0.5° 조건은 4/6, 최대 183.50 mm다. [M3/Checks/Stress.csv](../06_Research_Index/Evidence/M3/Checks/Stress.csv) · [M3/Mass_Sensitivity.csv](../06_Research_Index/Evidence/M3/Mass_Sensitivity.csv) · [M3/Checks/Single/Comparison.csv](../06_Research_Index/Evidence/M3/Checks/Single/Comparison.csv) · [M3/Checks/Restart_Windows.csv](../06_Research_Index/Evidence/M3/Checks/Restart_Windows.csv)

## 이번에 확인한 범위

폴더 구조를 유지한 채 Python 3.12, NumPy와 MuJoCo 3.14.0이 있는 환경에서 이 폴더의 `python -B verify_model.py`를 실행한다. [코드](verify_model.py)와 [실행 기록](Model_Check.txt)에 XML·Actor 해시, 15축, 중립 mj_forward 유한값, 링크 및 전신 질량·COM·관성 재집계, 주시험 600건 중 M3 여섯 집계, 하중 한 건·영상 두 건 해시를 남겼다. 모델의 품질을 새로 시험하거나 PPO를 실행하지 않았다.

[M3/Experiment_Register.csv](../06_Research_Index/Evidence/M3/Experiment_Register.csv) · [M3/Walking_Comparison.csv](../06_Research_Index/Evidence/M3/Walking_Comparison.csv) · [M3/Load_Handoff/README.md](../06_Research_Index/Evidence/M3/Load_Handoff/README.md) · [M3/Checks/External_Traces.csv](../06_Research_Index/Evidence/M3/Checks/External_Traces.csv) · [D6/Checks/direct.csv](../06_Research_Index/Evidence/D6/Checks/direct.csv) · 6-D 소유 6D_ 실행은 주시험과 합치지 않는다. 500 Hz 전달 8건 전체는 원본에서, 대표 18,000틱은 이 패키지에서 확인한다. 접촉 없는 틱은 접촉표 행이 없으므로 시간 기준으로 왼쪽 조인한다.
