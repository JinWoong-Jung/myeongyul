# I12 · 배선 길이의 판본 차이가 무릎 전압에 미치는 영향

## I6-R2 · 혼용 해소와 현재 길이

| H2 | 형상 ID | 중심선 좌 / 우 mm | 절단 좌 / 우 mm | 판단 |
|---|---|---|---|---|
| R0 표 v3 | #e5232d5071 | 809.3 / 904.1 | 현행 사용 제외 | v4 추출 형상과 혼용 |
| R1 v4 | #9339179f62 | 791.8 / 914.8 | 826.83 / 949.80 | 원본 비교용 |
| R2 v5 | **#eb004e32be** | **796.2 / 918.9** | **831.15 / 953.91** | 현행 검토 후보 |

[구 경로표](../06_Research_Index/Evidence/B1_R2/Checkpoints/R1_final_snapshot/Handoff/Route_Consistency.csv)와 [현행 경로표](../06_Research_Index/Evidence/B1_R2/Handoff/Route_Consistency.csv)를 비교했다. R0→R1 차이 −17.5/+10.7 mm는 R2 값과 구별한다. v5 오른쪽의 경로 합 918.9와 반올림 좌표 추출 918.8 mm는 0.1 mm 차이가 난다. 중심선 표시는 0.1 mm 단위다. 절단 길이는 별도 열에서 읽는다. 무릎 직결선의 35 mm 서비스량과 L5/R5의 자유 길이 121 mm 제안은 다른 구간이다.

H0 C #9247d9dc31, H1 v3 #bee0152360은 유지했다. 케이블 일정, 링크 질량·관성, 케이블 배분, 동적 간격, 관절 제한의 데이터행을 두 시점에서 대조했다. [v4](../06_Research_Index/Evidence/B1_R2/Verification/Inventor/routes_H2_v4.json)와 [v5](../06_Research_Index/Evidence/B1_R2/Verification/Inventor/routes_H2.json)의 신규 경로 17개 중 KL/KR_H2_JM34만 변경됐고 양 끝점은 같다. 변경 로그에서 좌우 최대 변위는 3.44/3.13 mm, 길이 증가는 4.33/4.11 mm다. 중심선을 검토하고 KL_H2_1feed의 6개 스윕 합은 절단 치수로 사용하지 않는다.

전압은 6-C 500 Hz 적용 토크와 dq를 사용한다. 동적 검사는 6-A N2_W 궤적과 6-C dq 적분 선회, 합성 조건을 구분한다. M3 보행과 실물 시험은 이 범위 밖이다. [전압 대조](B1_R2_Voltage_Check.csv) · [JM34 분류별 결과](../07_CAD_Implementation_Handoff/R2_JM34_By_Class.csv)

---

## 이전 검토 기록 · I6-R1

아래는 초기 통합 검토 당시의 자료다. 5-B.1의 현재 판정은 위의 I6-R2 갱신분을 따른다.

**HAR-H2의 복합 조건을 통과로 확정할 근거가 부족하다.** 5-B.1 전기 장부와 Inventor용 좌표 추출본은 일부 경로 길이가 다르다. 같은 여유 길이를 유지하고 좌표 쪽 차이만 반영하면 정상 종료 직진 기록에서 M11의 계산 여유가 2.06 mV에서 약 0.41 mV로 줄어든다. 실제 부품과 배선의 오차 범위는 확인하지 못했다. 이 계산은 I6-R1의 조건부 비교로 제한한다.

## 1. 어느 부분이 다른가

[인계 경로표](../06_Research_Index/Evidence/B1/Handoff/Cable_Route_Schedule.csv)의 centreline_mm와 [H1 추출본](../06_Research_Index/Evidence/B1/Verification/Inventor/routes_H1.json)·[H2 추출본](../06_Research_Index/Evidence/B1/Verification/Inventor/routes_H2.json)의 new 항목 length_mm를 비교했다. [33개 경로](Route_Checks/Route_Revision.csv)의 링크명과 양끝 좌표를 짝지었다. 경로표는 좌표가 0.1 mm 단위이므로 미세한 끝점 차이가 발생한다. [구간 합](Route_Checks/Length_Bridge.csv)의 부호는 추출본에서 인계표를 뺀 값이다. 구간별 절단량은 겹쳐 적힌 값을 한 번만 쓴다.

|구간|인계표 합 mm|추출본 합 mm|차이 mm|전기 모델의 여유 mm|기존 전기 장부 절단 mm|
|---|---:|---:|---:|---:|---:|
|H1 좌측 무릎|829.9|829.9|0.0|110|939.91|
|H1 우측 무릎|984.5|984.5|0.0|110|1094.52|
|H2 좌측 무릎|809.3|791.9|−17.4|35|844.33|
|H2 우측 무릎|904.1|914.7|+10.6|35|939.19|
|H2 허리 W2|303.2|303.5|+0.3|20|323.26|

KL_H2_1feed와 JM02의 공통 끝점은 두 자료에서 약 7.11 mm, KR_H2_0lead와 1feed 사이는 약 1.08 mm 다르다. 좌우의 차이를 상쇄해 한쪽 길이에 적용하지 않는다. W2의 0.3 mm도 재확인한다. H1의 길이 합 일치만으로 중간 형상·위험 자세가 동일하다고 판단할 수 없다. JSON이 실제 IAM에 모두 적용됐는지는 미확인이다.

## 2. 전압을 어떻게 다시 계산했는가

[6-C 설정과 500 Hz 입력 8개](../06_Research_Index/Evidence/C6/Configs)에서 design.json, control.json과 각 NPZ의 바이트 수 및 SHA-256 앞 16자리를 [5-B.1 출처표](../06_Research_Index/Evidence/B1/References/SOURCES.md)와 확인했다. 수록본 전체 해시는 [원장](../06_Research_Index/Source_Version_Register.csv)에 있다. 6-C의 기존 applied와 dq를 썼으며 M3·M3D의 보행 기록과 분리한다.

[전류식](../06_Research_Index/Evidence/B1/Automation/e1_power_model.py)과 [망 계산식](../06_Research_Index/Evidence/B1/Automation/e2_variants.py)을 [별도 코드](route_audit.py)로 교차 계산했다. 13개 축의 버스 전류는 유휴전류에 양의 기계출력/0.65와 구리 손실을 더한 전력의 레일 환산분을 더한다. 구리 손실은 (토크 × 정지전류 / 정지토크)² × 11.1 / 정지전류다. 양팔 각각 2 W를 합친 동일 시각 총전류로 공통 강하를 계산한다. H2만 M05와 M11 각각의 전용 루트에 대해 V(t)=설정전압−총전류(t)×공통저항−해당 축 전류(t)×해당 분기저항을 적용했다. [전기 장부](../06_Research_Index/Evidence/B1/Verification/Electrical/networks.json)를 기준으로 각 분기에는 해당 모터만 있다.

- 저전압과 복합, 좌·우, 8개 입력의 [최저전압 32개](Route_Checks/Knee_Length_Sensitivity.csv)가 [기존 계산표](../06_Research_Index/Evidence/B1/Verification/Electrical/voltage_by_case.csv)의 소수 셋째 자리까지 일치했다. 중복 표본을 추가하지 않는다. 8개 입력에는 실패 기록과 선회도 포함된다.
- 분기 길이에만 위 차이를 더했다. 60 °C, 복합 22 AWG 가정에서 왕복 저항 변화는 2 × 16.2 / 304.8 × (1 + 0.00393 × 40) × Δ길이(mm) mΩ다. M11은 +1.304 mΩ이다. 접점, 공급전압, 전류 모델과 나머지 배선은 고정했다. 전류 전 구간에 변화 저항을 적용하고 다시 최솟값을 찾았다.

|복합 조건 M11|기존 재현 V|길이만 변경 V|차이 mV|최솟값 시점 s|
|---|---:|---:|---:|---:|
|std_align 직진|10.002056|10.000412|−1.644|8.024|
|cycle_align 실패 기록 포함 시 최저|9.979740|9.978119|−1.621|11.824|

소수 자릿수는 반올림에 가려지는 차이를 재현하기 위해 남겼다. 하드웨어 정밀도를 나타내지 않는다. 10.1 V 연구 목표에 미달하며 실제 여유 길이, 단자 접촉저항, 온도와 OCP 조건은 별도로 확인해야 한다. 절단량을 유지하는 경우에는 모델상 이 길이 효과가 사라지는 대신 우측의 가동 여유가 줄어든다.

## 3. 질량과 고정점 재검토

선밀도 26 g/m만 적용하면 좌우·허리 변화량은 −0.4524, +0.2756, +0.0078 g이다. 구간마다 차이가 나므로 이 순합으로 링크 장부를 갱신하지 않는다. [장부 검산](Harness_Reconciliation.md)에 기재한 적분 오차와도 분리한다.

[m1_mass.py](../06_Research_Index/Evidence/B1/Automation/m1_mass.py)의 knee 구간 이름 정렬은 마지막 원소가 JM34다. 이 코드가 선택한 끝점에선 H1·H2 각 측의 fixed_g 절반 2 g이 hip_roll에 배열된다. [경로 정의](../06_Research_Index/Evidence/B1/Automation/d4_variants.py)의 무릎 포트 경로 5l4는 thigh에 놓인다. [네 곳의 좌표 대조](Route_Checks/Terminal_Owner.csv)는 코드의 배분 규칙과 후보 위치를 보여준다. 양 링크 모두 가동부이므로 이 이동만으로 가동부 총합은 변하지 않지만 링크별 COM과 관성에 영향을 준다. 실제 단자·클립·연결 방향을 확인하기 전에는 강제로 재귀속하지 않는다.

전장·기계·제어가 함께 IC03에서 단자 ID로 연결 순서와 양 끝을 확인하고, 여유 길이·클립·선재·질량·동적 검사를 같은 판본으로 반환한다. [검토 과제](../04_Project_Management/Pre_Purchase_Task_Register.csv)의 PRE-12와 I09 전압 판정을 함께 갱신한다.

## 재현

이 문서가 있는 폴더에서 Python과 NumPy로 `python -B route_audit.py review_new`를 실행한다. 비어 있는 새 출력 폴더에 CSV 4개를 생성한다. 원본 프로그램을 실행하지 않고 수록된 데이터만 읽는다. 이 검산은 전장 전체 회로, 전원 보호, 발열, 동적 배선, 네이티브 구속 또는 실물 시험까지 포함하지 않는다.
