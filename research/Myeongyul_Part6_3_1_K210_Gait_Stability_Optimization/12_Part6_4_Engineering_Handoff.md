# Part 6.4 구조 하중 인수인계

선정 정책 계측 정상 F 최대 39.18 N, 이상 F 최대 61.70 N. 기존 이상 극값 92.96 N·3.486 N·m와 12.33 N·m 요구·534 ms 포화는 각 원 시행과 시각으로 별도 보존했다.

| 누적 극값 | 재계산 | 관절 | 시각 s | 별도 시행 |
| --- | --- | --- | --- | --- |
| peak_joint_force_N | 92.958 | r_ankle_roll | 17.846 | final_K210_C_0_straight_20_rep_delay_41391_0 |
| peak_section_moment_Nm | 3.486 | r_ankle_roll | 4.106 | final_K210_C_0_large_20_rep_nominal_41391_1 |
| peak_Nm | 12.326 | l_hip_pitch | 1.298 | final_K210_C_0_straight_20_rep_caps_41391_1 |
| longest_sat_ms | 534.000 | l_hip_roll | 0.426 | final_K210_C_0_straight_20_rep_compound_68207_1 |

월드 +Z 위, −Y 초기 전진. 힘은 부모에서 자식으로, 모멘트는 지정 힌지 앵커 기준이다. 내부 기준에서 앵커로 이동할 때 (기준점−앵커)×F를 더했다. 부품 로컬 좌표는 해당 시각의 자식 링크 회전 Rᵀ을 적용했다. 각 행은 하나의 시각, 각 사건은 같은 시각 13축으로 묶인다. 단면 모멘트에 모터토크를 다시 더하지 않는다. 베어링 분담에는 별도 자유물체도와 지지간 거리가 필요하다. [동시각 벡터](handoff/Part6_4_Input/Concurrent_Design_Load_Vectors.csv) · [이전 극값 증거](evidence/previous_extremes_verified.csv) · [하중 인계 폴더](handoff/Part6_4_Input/)

## 8개 시각의 실제 STEP 대조

| 선별 자세 | 시각 s | 충돌 모델 mm | 신발 포함 STEP mm | 최근접 실제 부품 | 타 부위 추가 겹침 |
| --- | --- | --- | --- | --- | --- |
| deceleration | 6.132 | ≥11.00 | 21.77 | print_6 / shoe_toe_right | 0 |
| landing | 0.798 | ≥11.00 | 29.98 | print_0 / print_6 | 0 |
| max_hip_pitch | 0.768 | ≥11.00 | 26.52 | shoe_heel_right / shoe_toe_left | 0 |
| max_hip_roll | 1.776 | ≥11.00 | 26.73 | print_6 / shoe_toe_right | 0 |
| max_knee | 0.636 | ≥11.00 | 39.16 | shoe_toe_left / shoe_toe_right | 0 |
| minimum_gap | 4.878 | -0.92 | 0.00 | print_6 / shoe_toe_right | 0 |
| recovery | 4.636 | ≥11.00 | 19.34 | print_0 / shoe_toe_left | 0 |
| turn | 7.814 | ≥11.00 | 23.46 | print_0 / print_6 | 0 |

기존 충돌 추적값의 ≥11 mm는 기록 상한이므로 더 큰 간극의 실제 크기는 STEP 열에서 확인한다. 각 시각에 좌·우 출력물/뒤꿈치/발끝 9개 쌍의 B-rep 거리 또는 보수적 경계상자 하한을 사용했다. 발 간극 최솟값은 정확 거리 쌍에서 구했으며 이미 그보다 먼 쌍만 하한으로 제외했다. 무릎·정강이·모터 케이스는 영역별 근접 후보를 삼각화로 좁혀 실제 형상으로 대조했다. 중립 조립 겹침과 비교했으며 모든 부품쌍 연속시간 증명은 아니다. [자세·부품·교차 체적](evidence/STEP_interference.csv)

## 명목 30회에서 고른 질량별 최소 간극 자세

| 질량 | 원 시행 | 시각 s | 충돌 모델 mm | 실제 STEP mm | 최대 겹침 mm³ |
| --- | --- | --- | --- | --- | --- |
| max | holdout_nominal_pathB_5000k_straight_max_631439_0_nominal_none_std_20_20 | 10.376 | 11.483 | 11.477 | 0.000 |
| min | holdout_nominal_pathB_5000k_straight_min_631433_0_nominal_none_std_20_20 | 2.374 | 10.294 | 10.289 | 0.000 |
| rep | holdout_nominal_pathB_5000k_straight_rep_631409_0_nominal_none_std_20_20 | 14.374 | 10.765 | 10.762 | 0.000 |

각 질량 10회의 전체 500 Hz 발 간극을 훑은 뒤 해당 최저 시점을 원래 추론 묶음으로 재생했다. 출력물·뒤꿈치·발끝의 좌우 조합 9개를 각 자세에서 실제 B-rep으로 대조했다. 별도의 큰 사선 외란 낙상에서 발생한 겹침과 정상 보행의 발 간극을 구분한다. [27개 실제 거리](evidence/STEP_nominal_minima.csv) · [재생 자세 및 하중](evidence/STEP_nominal_frames/)

## 계측 시행 전체에서 확인한 분류별 극값

| 분류 | 지배 기준 | 재생 확인값 | 관절 | 시각 s |
| --- | --- | --- | --- | --- |
| routine | section_M_Nm | 1.924 | l_ankle_roll | 1.800 |
| routine | section_F_N | 39.181 | r_ankle_roll | 0.782 |
| routine | request_Nm | 4.346 | l_hip_pitch | 0.940 |
| routine | longest_saturation_ms | 188.000 | l_hip_pitch | 0.840 |
| abnormal | section_F_N | 61.695 | l_ankle_roll | 4.748 |
| abnormal | section_M_Nm | 3.040 | l_ankle_roll | 4.478 |
| abnormal | request_Nm | 12.310 | l_ankle_pitch | 4.776 |
| abnormal | longest_saturation_ms | 428.000 | r_hip_roll | 5.032 |
| small_disturbance | request_Nm | 4.320 | l_hip_pitch | 0.940 |
| small_disturbance | longest_saturation_ms | 188.000 | l_hip_pitch | 0.840 |
| small_disturbance | section_F_N | 48.588 | l_ankle_roll | 4.118 |
| small_disturbance | section_M_Nm | 2.194 | l_knee | 4.118 |

명목·서보/접촉·외란·대표 계측 시행에서 분류별로 고른 원 시점이다. 원래 시행의 추론 묶음과 초기 상태를 그대로 재생해 각 극값을 다시 확인했다. 12개 사건마다 같은 시각의 13축 힘·모멘트·자세·요구 및 전달 토크와 앞뒤 100 ms 이내의 500 Hz 원자료를 남겼다. [지배 사건과 원시험 ID](handoff/Part6_4_Input/Governing_Load_Cases.csv) · [동시각 156개 단면 벡터](handoff/Part6_4_Input/Governing_Simultaneous_Vectors.csv) · [원시 시간 창](handoff/Part6_4_Input/case_windows/)
