# 5-B.1 배선 판본 대조와 M3 반영 조건

## I6-R2 · 질량과 전압의 인용 기준

| 하네스 | 추정 질량 g | H0 대비 g | 다리 가동부 차이 g | low V | 복합 V | 복합에 실패 포함 V |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| H0 기존 C | 254.7 | 0 | 0 | 9.528 | 8.918 | 8.747 |
| H1 v3 | 310.9 | +56.28 | +11.16 | 10.151 | 9.918 | 9.842 |
| H2 v5 | **283.4** | **+28.74** | **−0.14** | 10.201 | **9.99977** | **9.97749** |

low와 복합의 앞 두 열은 0.40 m/s 재출발 실패 기록 cycle_align 제외다. 달리 적지 않은 수치는 모델 추정이다. [비교표](../06_Research_Index/Evidence/B1_R2/Handoff/Harness_Variant_Comparison.csv)와 [질량 원장](../06_Research_Index/Evidence/B1_R2/Verification/Mass/mass_summary.json)의 H0 대비 값은 표시용 총질량의 차로 다시 계산하지 않는다.

**전압 판정은 FAIL이다.** [전기표](../06_Research_Index/Evidence/B1_R2/Handoff/Electrical_Recalculation.csv)의 H2 combined case_summary에 10.0 V와 PASS가 함께 남아 있다. [기록별 표](../06_Research_Index/Evidence/B1_R2/Verification/Electrical/voltage_by_case.csv)와 [민감도 표](../06_Research_Index/Evidence/B1_R2/Verification/Electrical/combined_case_sensitivity.csv)는 같은 조건에 FAIL을 적었다. [정밀값](../06_Research_Index/Evidence/B1_R2/Verification/R2/knee_precise_v5.json)에서 7개 기록 중 std_align의 9.99977232037704 V가 가장 낮다. 10.0 V 하한 대비 −0.22768 mV, 10.1 V 목표 대비 약 −100.23 mV다. 여덟 번째 실패 기록까지 포함하면 9.977488767729271 V다. [4행 검산표](B1_R2_Voltage_Check.csv)는 비교 전에 반올림하지 않는다. 자료의 R1-16 본문에 남은 9.978 V는 v4 수준이다. 아랫자리 정밀도는 계산 판정의 추적용이며 실측 정밀도를 보장하지 않는다.

**배선 분배 오차는 해소됐다.** [이전 과다분](B1_Checks/Mass_Closure.csv)은 H0/H1/H2에서 각각 +1.0405/+1.47982/+1.70357 g이었다. 사다리꼴 가중치를 절단 질량에 맞춘 [52구간](../06_Research_Index/Evidence/B1_R2/Verification/Mass/segment_closure_R1.csv) 모두 잔차 0 g이다. [단자표](../06_Research_Index/Evidence/B1_R2/Verification/Mass/terminal_attribution_R1.csv)의 H1/H2 좌우 무릎 부하 단자 각 2 g은 전기 순서상 5l4 끝인 thigh에 있다. AUX-D의 중심은 (41, 62, 363) mm로 정정했다. 파일명의 R1은 계산 방법을 가리키기도 한다. H2 과거 수치는 [v4 스냅숏](../06_Research_Index/Evidence/B1_R2/Checkpoints/R1_final_snapshot/Handoff/Cable_Mass_Delta_By_Link.csv)에서 읽는다.

**M3에 더할 값은 미산정이다.** [17경로 대응표](B1_Checks/H0_M3_Overlap.csv)의 M3 합계 121.576 g은 기존 장부에 포함된다. 표의 과거 H0 배분값과 R1-25의 약 153.6 g은 수정 전 수치다. 수정한 H0 DXL군은 152.52 g이다. 하네스 총량 283.4 g, 차분 28.74 g, 중복 후보 121.576 g 모두 M3에 일괄 가감하지 않는다. [링크별 반영 규칙](Link_Inertia_Update_Requirements.md)을 따른다.

---

## 이전 검토 기록 · I6-R1

아래는 초기 통합 검토 당시의 자료다. 5-B.1의 현재 판정은 위의 I6-R2 갱신분을 따른다.

**HAR-H2의 추가 검토는 유효하다. 구매·구동 및 M3 반영은 보류한다.** [Drive 폴더](https://drive.google.com/drive/folders/1aFTSVfWpSx0ow7CVeRMgPCzMw6vyAkNr)의 [진행 기록](../06_Research_Index/Evidence/B1/PROGRESS.md), Handoff 6개 표, Verification과 Automation을 대조했다. [목록](../06_Research_Index/Drive_5B1_Inventory.csv)에 파일 ID·시각·크기와 수록 여부를 기록했다. [초기 요약](Harness_Provisional.csv)은 당시 가정 추적에만 사용한다.

## 회로와 무릎 전압

HAR-H0는 5-A.9 C안의 T 분기, HAR-H1은 별도 AUX-D, 무릎 전원쌍과 키드 어댑터를 사용한다. HAR-H2는 J403/J404에서 3선으로 무릎을 각각 직결하고 허리 M01을 M15 말단으로 이동한다. H2에는 AUX-D가 없다. J403/404 정격·귀로·포트별 보호, 고장 시 팔과 허리의 영향 및 ID 혼동 가능성을 먼저 확인한다.

|가설|초기 low / 복합 V|원자료 low / 복합 V, 실패 제외|모든 기록 최저 low / 복합 V|초기 → 질량표 g|다리 가동부 초기 → 질량표 g|
|---|---|---|---|---|---|
|H0|9.528 / 미기재|9.528 / 8.918|9.421 / 8.747|254.7 → 254.7|0 → 0|
|H1|10.158 / 9.926|10.151 / 9.918|10.097 / 9.842|310.4 → 311.4|+11.9 → +11.33|
|H2|10.200 / 9.998|10.203 / 10.002|10.180 / 9.980|285.7 → 284.0|+1.2 → −0.14|

- [재집계](B1_Checks/Knee_V.csv)는 네트워크별 조건별 8개 기록에서 M05/M11 중 더 낮은 값을 썼다. 제외 대상 cycle_align은 12.04초에 끝난 실패 기록이다. H0 low 9.528은 turn_left이고 std_align만 쓰면 9.529다. H1·H2 low와 복합의 실패 제외 최소는 std_align에서 나왔다. low는 레일 −4%와 0.1 V 추가 강하, 복합은 22 AWG·접점 20 mΩ·0.222 V 과도 조건을 포함한다. H2의 +2 mV는 불확실성에 비해 작고 내부 목표 10.1 V에도 못 미친다. [XM430-W210 제조사](https://emanual.robotis.com/docs/en/dxl/x/xm430-w210/)의 입력 하한은 10.0 V다.
- 6-C D는 별도 비교망이다. 기존 표의 기준값 10개는 원본 재현표에서 모두 PASS다. 5-B.1 Handoff 주석은 6-A 토크를 가리키지만 e1 코드는 Drive_Phase6C/Configs의 applied와 dq를 읽는다. 동적 경로 d1에는 6-A N2_W 입력과 일부 선회 dq 재구성이 섞인다. M3 궤적으로 표시하지 않는다.
- [B1/Handoff/Electrical_Recalculation.csv](../06_Research_Index/Evidence/B1/Handoff/Electrical_Recalculation.csv) · [B1/Verification/Electrical/voltage_by_case.csv](../06_Research_Index/Evidence/B1/Verification/Electrical/voltage_by_case.csv) · [B1/Verification/Electrical/validation_vs_6C.csv](../06_Research_Index/Evidence/B1/Verification/Electrical/validation_vs_6C.csv) · [B1/Automation/e1_power_model.py](../06_Research_Index/Evidence/B1/Automation/e1_power_model.py) · [B1/Automation/e2_variants.py](../06_Research_Index/Evidence/B1/Automation/e2_variants.py) · [B1/Automation/d1_traj.py](../06_Research_Index/Evidence/B1/Automation/d1_traj.py) · [B1/References/SOURCES.md](../06_Research_Index/Evidence/B1/References/SOURCES.md)

## 장부 차이를 재현하는 순서

1. [겹치는 17개 경로](B1_Checks/H0_M3_Overlap.csv)는 LO_01~15, UP_01, X6다. 같은 경로명으로 M3에서 잡히는 46분할은 **121.576 g**이고 5-B.1 H0 DXL 분배는 153.560 g이다. 나머지 M3 21분할을 자동 철거하지 않는다. 전체 배선 기준 254.683 g과 전달 H0의 254.7 g이 비슷해도 DXL 영역·링크 귀속이 다르다. 같은 이름의 모든 질량을 동등한 실물로 간주하지 않는다.
2. H1은 L4/R4 전력 구간을 데이터선으로 바꾸고 독립 전원선·어댑터·AUX-D·클립을 더한다. H2 질량표는 arms·waist_trunk·L3/4/5·R3/4/5의 구간 대체를 기재한다. 형상에서 없애는 이름은 LO_05/12/15이고 기존 LO_04/06은 L35, LO_11/13은 R35에 묶인다. 우회 구간을 포함한 동일 electrical_segment의 절단량을 반복 합산하지 않는다. H2 무릎 절단 가정은 좌 844.33, 우 939.19 mm다.
3. H2는 5-A.8 기준 torso +14.599, pelvis +14.896, 좌우 hip_roll +7.039/+7.037, thigh −7.072/−7.091, ankle 각각 −0.025 g이다. 가동부 순합이 작아도 회전반경과 관성이 바뀐다. [링크별 비교](B1_Checks/Link_Bridge.csv)와 [기존 중심 관성](../06_Research_Index/Evidence/B1/Handoff/Link_COM_Inertia_Delta.csv)은 M3 링크 중심 변화로 직접 가져오지 않는다.
4. **분배 오차** · networks.json에서 각 구간 선밀도×절단 mm/1000 + 고정 질량은 H0/H1/H2 순서로 152.520/189.197/176.813 g이다. 케이블 분배표 합은 153.560/190.677/178.517 g이다. 초과분은 1.041/1.480/1.704 g이다. m1_mass.py는 등간격 n점에서 np.gradient(s)의 양 끝도 전부 더하므로 직선 하나의 누적 가중치는 n/(n−1)이다. 예컨대 H2 knee_L은 25.953 대 26.312 g이다. 이 차이는 끝점 적분 가중치와 일치하는 방향이다. 각 경로의 양 끝에 반 간격을 부여하고 선재 합을 절단 질량으로 정규화한 뒤 단자를 한 번만 더해 재계산한다. 코드 재실행과 링크 배분 확정은 남아 있다.
5. 신규 부속 19.6/4.4 g만 더한 절단 기준 차는 H1 +56.278, H2 +28.694 g이다. 보고된 +56.72/+29.36 g과 구분하는 검산값이다. 다리 −0.14 g보다 잔차가 커 가동부 증감의 부호도 확정하지 않는다. 형상·단자·클립 실측과 별도 장부가 필요하다.

[합산 대조](B1_Checks/Mass_Closure.csv) · [구간별 차이](B1_Checks/Segment_Closure.csv) · [B1/Verification/Electrical/networks.json](../06_Research_Index/Evidence/B1/Verification/Electrical/networks.json) · [B1/Verification/Mass/new_parts.csv](../06_Research_Index/Evidence/B1/Verification/Mass/new_parts.csv) · [B1/Verification/Mass/mass_summary.json](../06_Research_Index/Evidence/B1/Verification/Mass/mass_summary.json) · [B1/Verification/Mass/cable_mass_by_segment_link.csv](../06_Research_Index/Evidence/B1/Verification/Mass/cable_mass_by_segment_link.csv) · [B1/Handoff/Cable_Mass_Delta_By_Link.csv](../06_Research_Index/Evidence/B1/Handoff/Cable_Mass_Delta_By_Link.csv) · [B1/Handoff/Cable_Route_Schedule.csv](../06_Research_Index/Evidence/B1/Handoff/Cable_Route_Schedule.csv) · [B1/Automation/d1_routes.py](../06_Research_Index/Evidence/B1/Automation/d1_routes.py) · [B1/Automation/m1_mass.py](../06_Research_Index/Evidence/B1/Automation/m1_mass.py)

## 동적·네이티브 기록 판독

Handoff의 Dynamic_Clearance와 Joint_ROM은 H1/H2 모두 미검사로 끝난다. 하위 검증 폴더에 H1 요약과 ROM 원자료가 생긴 상태다. H0 899행, H1 1,305행에서 set별 프레임을 한 번만 세면 각각 15,205프레임이다. 합성·정지·회전·실패·재구성도 포함한다. H0 G40에서 LO_05 −0.23 mm, C40 LO_12 −2.30 mm다. H1 G40에서 KL_H1_5l4 −2.79, T35L1에서 −2.81 mm로 Roll 케이스 간섭 후보가 남는다. 경로 근사치다. H2 동적 하위 폴더는 조회 시 비어 있었고 H2_full.log는 0바이트였다. H0 위험 프레임 7개 목록이 존재한다. 실제 위험 자세 전수 판정과 H1/H2의 동일판 증빙은 확보하지 못했다.

[경로별 최악](B1_Checks/Dynamic_Worst.csv) · [B1/Handoff/Dynamic_Clearance.csv](../06_Research_Index/Evidence/B1/Handoff/Dynamic_Clearance.csv) · [B1/Verification/Dynamic/H1/summary_by_route.csv](../06_Research_Index/Evidence/B1/Verification/Dynamic/H1/summary_by_route.csv) · [B1/Verification/Dynamic/H1/rom_first_contact.csv](../06_Research_Index/Evidence/B1/Verification/Dynamic/H1/rom_first_contact.csv) · [B1/Verification/Inventor/riskframes_H0.json](../06_Research_Index/Evidence/B1/Verification/Inventor/riskframes_H0.json) · [동시 기하 검토](../07_CAD_Implementation_Handoff/Harness_CAD_Addendum.md)

[오프라인 재집계 코드](harness_audit.py)는 Python 표준 라이브러리만 사용한다. 개발 사본에서 실행하면 B1_Checks 표를 다시 쓴다. 입력은 수록된 CSV·JSON이다. 별도 [H2 경로·단자 검산](Route_Revision_Audit.md)에서 6-C의 500 Hz 기록으로 무릎 최저전압과 길이 민감도를 확인했다. 신규 동적 배선 시뮬레이션은 수행하지 않았다.
