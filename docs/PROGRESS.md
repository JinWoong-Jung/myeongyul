# M3 E2E 보행 학습 진행 기록 (Codex ↔ Claude 공유)

> 기록 규칙은 [AGENTS.md](../AGENTS.md) 참고. "현재 상태"와 "다음 작업"은 항상 최신으로 덮어쓰고, "작업 로그"는 아래에 추가만 한다.

## 현재 상태 (2026-12-26, Claude)

- **추천 정책 교체(2026-12-26, 사용자 승인)**: `myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt`(번들 `deploy_bundle_v14f/` 12/12 일치, 영상 `videos_recommended_v14f/` 14개 모두 8/8). 계보: `configs/m3_e2e_v15_full_seed2.json` 단일 실행 → 경로 보상 250k → 지연 12·14 ms 500k. 이전 정책 대비 넘어짐 25조건×16 1→0/400, 6조건×200 16→2/1200, 허용 범위 557→283(백래시 1.5°까지 0), 걸음 품질 9/9, 종합 184/184. 하드웨어 허용치는 `docs/HW_ENVELOPE.md` 맨 위 표(새 정책 기준). 이전 정책 `m3_e2e_v13e_avg`. **설정 하나로 처음부터 재현: `configs/m3_e2e_v16_full.json`**(`train --transitions 25000000`, 약 2시간 25분, `checkpoints/final.pt`가 추천 정책과 차이 0.0, 2026-12-26 확인).
- **추천 정책을 학습 한 번으로 재현(2026-12-26)**: `configs/m3_e2e_v15_full.json` 하나로 `train --transitions 17500000`(약 2시간 반 이내)을 돌리면 `checkpoints/final.pt`가 추천 정책(`m3_e2e_v13e_avg` recommended)과 비트 단위로 같음(차이 0.0). 이전 10단계(처음부터 학습 1회 + 미세 조정 7회 + 가중치 평균 2회) 파이프라인을 단계 키 `transitions`·`restart`·`run`·`init_mix`와 최상위 `final_mix`로 한 설정에 담음(`docs/M3_E2E.md` v15 절). 단계별 재현 도구 `tools/m3_full_train.py`(`configs/m3_full_train_v13e.json`)도 각 단계 저장본과 차이 0으로 확인. seed만 바꾼 같은 레시피(`configs/m3_e2e_v15_full_seed2.json`) 확인 중.
- **디딤발 판단 필터 채택(2026-12-25)**: 시스템 옵션 `contact_filter` 3(추정기 디딤발 판단 최근 3틱 중앙값, 기본 꺼짐). 추천 정책 재학습 없이 디딤발 오판 0.5·1·2 % 넘어짐 7·10·22 → 0·1·1/50, 정상 조건 25조건 16회 1/400(같음), 6조건 200회 16/1200(필터 없음 14, cycle_grass 16 vs 12는 유의하지 않음, gate 1184 vs 1183). 새 평가 기준 `configs/m3_e2e_v14f_eval.json`, 새 번들 `myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v14f/`(check_deploy 12/12 비트 일치). 추천 정책 체크포인트는 그대로.
- **하드웨어 허용 범위(2026-12-24)**: `docs/HW_ENVELOPE.md`(전장부·기계팀용). 추천 정책, 정지·재출발 0.35 m/s × 50회. 핵심: 관절 백래시 ≤1°(1.25°에서 30/50 넘어짐), 관절 영점 ≤0.5°(1°에서 7/50), IMU 장착 ≤1°(2°에서 3/50), 지연 ≤10 ms(18 ms 10/50), 손실 무작위 ≤1 %·연속 ≤2개, 12 V 공급(힘 80 %도 넘어짐 0), 옆 밀기 4 N·0.1 s 안전/5 N 10/50. 소프트웨어 약점: 추정기 디딤발 판단이 틱당 0.5 %만 뒤집혀도 7/50 넘어짐.
- **v14s 처음부터 재현 결과(2026-12-24)**: 명령 하나로 8.75M에 전 curriculum 통과(재현 가능한 파이프라인 확인). 그러나 잔디가 크게 약함: 6조건 200회 넘어짐 126/1200(추천 14) — 잔디 정지·재출발 68, 잔디 직진 52, 약한 구동 6, 단차·0.40·인사 동작 0. 25조건 16회(지형 61~63)는 7/400(추천 1). 인사 동작은 학습 없이도 200/200. → 추천 정책 유지. 추천 정책과의 격차는 잔디 지형 변형 미세 조정·가중치 평균 단계에서 생긴 것.
- **v14s 처음부터 재현 학습 준비(2026-12-24)**: `configs/m3_e2e_v14s.json` = `m3_e2e_v14.json`에서 robust 학습 프로필의 `arm_gestures`만 뺌(인사 동작은 평가로만 확인). 목적: 설정 하나·명령 하나로 처음부터 추천 정책 수준(200회 6조건 14/1200)이 나오는지. 사용자 실행, run `myeongyul_runs/m3_e2e_v14s_e2e`.
- **v14 원인 분리(2026-12-24)**: 잔디 정지·재출발 약화는 인사 동작 학습(`arm_gestures`) > CAD 팔 무작위 순. 패킷 누락 예측만 넣은 미세 조정도 6조건 200회에서 31/1200(평균 21, 추천 14)·약한 구동 약화로 탈락 → **추천 정책 유지**.
- **v14 결과(2026-12-24)**: 추천 정책(`m3_e2e_v13e_avg` recommended)은 CAD 팔 B·low·high 모두 25조건 × 16회 넘어짐 0~1/400, 200회 6조건 14/1200 → **추천 정책 유지**. v14 미세 조정 후보(avg50_500k)는 잔디 정지·재출발 48/200로 탈락.
- **v14 시작(2026-12-24)**: 기계팀 CAD 팔(`arm_model: "f_arm_cad"`, 질량 B 29.5 g 기본, 학습은 16.9~38.1 g 무작위)과 지금까지의 개선(패킷 누락 예측을 학습에도, 고장 중 명령 유지, 지형 변형, 학습 외 지형 선택, 설계 인사 동작 학습)을 묶은 구성 `configs/m3_e2e_v14_ft.json`(미세 조정)·`configs/m3_e2e_v14.json`(처음부터)·`configs/m3_e2e_v14_eval.json`(평가 기준). 기존 설정 결과는 비트 단위 동일. 소매-허벅지 접촉 없음(최소 35.8 mm).

- **처음부터 학습 파이프라인 정리(2026-12-24)**: seed 73521 실패 원인 = 첫 단계부터 부팅 자이로 보정. 단계 키 `gyro_boot_calibration`으로 walk_020·025만 끄고(`configs/m3_e2e_v13_stagegyro.json`), robust는 저노이즈 0.3(`configs/m3_e2e_v13_stagegyro_lownoise.json`)으로 seed 73521이 약 7M에 전 curriculum 통과. 결과 정책은 200회×5조건 넘어짐 7(추천 11)이나 gate 886(추천 989) → 추천 정책 유지.

- **패킷 손실 재출발 문제 해결(2026-12-24)**: 원인 = 정지 마지막 걸음 착지 순간의 패킷 1개 손실 → 엇갈린 정지 자세 → 재출발 넘어짐. 시스템 옵션 `missing_extrapolate`(누락 틱 관절각 q + dq·0.02 예측)로 정지·재출발 200회 넘어짐 0.2 % 3→0, 1 % 5→1, 2 % 11→2. 평가 기준 설정은 `configs/m3_e2e_v13f_eval.json`, 실기 번들은 `deploy_bundle_v13f/`. 처음부터 학습 시 seed 자동 교체 `tools/m3_seed_retry.py`.

- **추천 정책은 그대로 `m3_e2e_v13e_avg` recommended**(학습 외 지형 61~63 × 23조건 × 16회 넘어짐 2/368). 2026-12-24 처음부터 학습 줄기(v13t seed2 → v13w robust 3M 추가)는 74~82/368로 대체 불가.

- **새 추천 정책(2026-12-23 저녁): `myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt`**(+`recommended_actor.jit`, 영상 `videos_recommended/`) = 이전 추천 정책(v12k avg30) 0.6 + 잔디 지형 변형 미세 조정 v13c 500k 0.4 actor 가중치 평균. 기준 설정 `configs/m3_e2e_v13e_terrain_hold_ft.json`(= v13c + `fault_hold_action`). 종합 평가 184/184(`report_rec60_hold/report.md`), 23개 조건 × 16회(학습에 없던 잔디 지형 12) 넘어짐 1/368(패킷 손실 1). 조건당 200회 비교(같은 시드, 잔디 지형 12, 두 정책 모두 `fault_hold_action`): cycle_grass 넘어짐 36 → 8, std_grass 7 → 1, std_040 gate 198 → 200, cycle_weak_drive 200 → 200, cycle_drop 2 → 5(차이 유의하지 않음, 재출발 첫걸음 다리 접촉). 남은 약점: 패킷 손실 중 재출발 첫걸음 다리 접촉, 0.20 m/s 걸음 시간 좌우 차이 8.1 %(경계선, 0.20은 판정 제외 속도).
- **새 시스템 옵션 `fault_hold_action`**(기본 꺼짐, `simulator/m3_env.py`): 추정기 FAULT(고장 복구 켬) 동안 기본 자세(행동 0) 대신 직전 명령 유지. 1 % 패킷 손실 넘어짐이 FAULT 0.1 s 동안 기본 자세로 당겨지는 데서 생김 → 이전 추천 정책 7/200 → 2/200, 새 정책 14 → 7(60:40은 5). **실기 펌웨어도 같은 동작이 필요.**

- **end-to-end 파이프라인 완성: `configs/m3_e2e_v12.json` 하나로 처음부터 9.75M transitions에 전 curriculum 통과 후 자동 종료**(`myeongyul_runs/m3_e2e_v12_e2e`). 단계 통과: walk_020 2.25M, walk_025 3.75M, walk_030 4.25M, walk_035 5.25M, walk_0375 5.75M, walk_040 6.25M, stop_restart 8.0M, robust 9.75M(96·92/112). 학습은 결정적(같은 seed·설정이면 평가 결과까지 동일). seed 2(v11h 설정)도 10.0M에 전 단계 통과.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v12.json train --transitions 20000000
  ```
  - 핵심 장치: curriculum 단계별 `reward`/`reward_options` 덮어쓰기(walk_020 포화 3·충격 10·tracking 3.5·balance 0.3 등으로 시작해 단계마다 키움), stop_restart 정지·재출발 비율 60 %·0.40 슬롯 2개, tracking 6·폭 0.03, cadence 3, 좌우 보폭 대칭(선형), 정지 중 기준 자세 비용, robust 단계에서만 roll 각도 비용, `parallel_evaluation` 3, `stop_after_curriculum`.
  - v12 best_robust 종합 168/184(grass cycle 2/8이 약함).
- **추천 정책(실기 시험용): `myeongyul_runs/m3_e2e_v12k_avg/checkpoints/recommended.pt`(+`recommended_actor.jit`)** = v12h 1.5M과 v12j 0.5M actor 가중치 평균(0.7:0.3, `avg_30`). 종합 평가 **170/184**(`myeongyul_runs/m3_e2e_v12k_avg/report_avg30/report.md`): **std 0.20~0.40 전부 8/8**, 정지·재출발, 외란 8종(delay, mount, friction, backlash, low_voltage, weak_drive, impact 포함), wood·marble·arms(std·cycle) 8/8, grass std 8/8·cycle 4/8, drop 6/8(고장 복구 옵션 켜면 8/8), bias 0/8. 영상: `videos_recommended/`.
  - **걸음 판정 9개 전부 OK**: roll 진동 2.7~3.5°, cadence 약 4.2/s, 발 간격 약 10.4 cm.
  - 노면 여유도: μ 0.30 cycle 8/8, μ 0.25 4/8(8/8 완주), 잔디 요철 8 mm 5/8.
  - **시스템 옵션 두 가지(고장 복구 `fault_recovery_steps` 5 + 부팅 자이로 보정 `gyro_boot_calibration`)를 켜면 종합 184/184**(`report_avg30_system/report.md`, config `configs/m3_e2e_v12_eval_system.json`), 걸음 판정 9개 OK.
  - 고장 복구만 켜면 종합 176/184(`report_avg30_recovery/report.md`, config `configs/m3_e2e_v12_eval_recovery.json`): bias 0/8 외 22개 항목 전부 8/8(drop·grass cycle 포함), 걸음 판정 9개 OK. 잔디 정지·재출발 실패 4건은 넘어짐이 아니라 추정기 미끄러짐 감지 오경보(status 4가 4스텝 → 5, 기울기 3~4°)였음.
  - 거친 노면 대안: v12h 1.5M(`m3_e2e_v12h_ft` recommended, 170/184, 0.40 7/8, 여유도 8/8·6/8·7/8). 예비: roll1(175/184, roll 4~5°).
- **고장 복구 옵션 `fault_recovery_steps`**(config, 기본 0 = 꺼짐, `simulator/m3_env.py`): 추정기 FAULT(패킷 2회 연속 손실 시 영구)를 패킷이 지정 스텝 연속 정상 수신되면 해제하고, 그 2배 넘게 지속될 때만 종료. 추천 정책 drop 6/8 → 8/8(5스텝 = 0.1 s), nominal 영향 없음. **실기 적용은 안전 설계 결정이라 사용자 승인 필요.**
- **환경 준비**: 노면 프로필 wood(μ 0.55)·marble(μ 0.40)·grass(μ 0.60, solref 0.03, 요철 ±5 mm), 팔 동작 프로필 arms(정책과 분리된 팔 컨트롤러가 0~1.6 rad로 위아래). 실기 실험 문서 `docs/FIELD_TEST.md`.
- **도구**: `tools/gait_quality.py`(이상 보행 판정), `tools/m3_report.py`(정책 종합 평가, 병렬).
- **잔디 지형 과적합 발견(2026-12-23)**: 기존 잔디는 고정 높이맵 하나(시드 20261222)라 학습·평가가 같은 지형, 같은 재출발 지점(y −2.27/−4.45/−6.65 m)이었음. 학습에 없던 지형(변형 12)에서 추천 정책은 **잔디 정지·재출발 36/200 넘어짐(18 %), 잔디 직진 7/200(3.5 %)**(`myeongyul_runs/m3_e2e_v12k_avg/reliability_v13_grass_unseen12/reliability.md`). 원래 지형에서는 15/200, 1/200. 대응으로 `terrain_variants`(학습 때 에피소드마다 높이맵 변형 선택)와 잔디 비중을 높인 미세 조정 구성 `configs/m3_e2e_v13b_grass_ft.json` 준비(사용자가 실행).
- **대규모 신뢰도 평가(2026-12-23, 0.35 m/s, 조건당 200회, v13 기준 설정, `myeongyul_runs/m3_e2e_v12k_avg/reliability_v13_200/reliability.md`)**: 기본 바닥·나무·대리석의 직진과 정지·재출발 6개 조건 1200회에서 넘어짐 0(조건당 상한 1.5 %, 합산 상한 0.25 %). **잔디 정지·재출발은 200회 중 15회 넘어짐(7.5 %, 95 % 구간 4.3~12.1 %)**. 그중 13회는 재출발 1.1~2.5 s 뒤 첫걸음 구간(재출발 600회 중 13회, 2.2 %)이고, 1회는 감속 중, 1회는 잔디 직진 9.9 s(200회 중 1회). 처음 출발(0~10 s)에서는 넘어진 적이 없음. 넘어질 때 추정기 상태가 미끄러짐 의심(status 4)까지 올라감. 8회 평가(8/8)로는 보이지 않던 약점.
- **reward 코드 정리 완료(2026-12-23)**: `simulator/reward.py`는 `reward_version` 10 하나(+ `reward_options`)만 남김. v1~v9 분기, `lead_cue`, `speed_judge: ema`는 제거. 정리 전후 v10~v13 config에서 보상·관측·학습 로그·평가 결과가 비트 단위로 같음. 기존 run은 fingerprint가 바뀌어 `--resume` 불가(`--init`으로 이어 학습). `reward_version` 1~9 config와 v10g는 정리 전 코드(`myeongyul_runs/code_snapshot_before_reward_cleanup/`)로만 실행됨. `--config`를 생략하면 기본값은 `configs/m3_e2e_v13.json`.
- **알려진 한계**: 자이로 바이어스 heading 드리프트(상태 추정기가 내부적으로 바이어스를 보정하므로 바깥에서 보정하면 이중 보정이 됨 → 추정기 수정 또는 절대 방향 센서 필요). 패킷 손실 시 추정기 fault 종료(복구 옵션 있음). robust 통과 후 계속 학습하면 결정적 재출발이 흔들림(seed 2, patience 3 시험에서 확인 → 자동 종료와 best 체크포인트로 대응). 노면 μ·무르기는 추정값(실기 보정 필요). 이어 학습 계보(v10e~v11g)에서는 비대칭·정지 발끝 안쪽 회전이 누적됐으나 처음부터 학습하면 생기지 않음.

## 확정된 결정 (사용자)

1. "최소 0.35 m/s"는 실기 기준. 시뮬에서는 0.40 nominal 통과와, robust 단계(10개 외란 프로필)에서 0.35 cycle gate 통과를 목표로 함.
2. 0.40에서도 gate 기준을 그대로 적용함(포화 ≤ 20% 등).
3. 통과 판정 속도는 0.25~0.40. 0.20은 학습 비중만 소량 유지하고 판정에서 제외(평가와 기록은 계속함).
4. v6는 버전 번호를 유지한 채 위 내용을 모두 반영하고, scratch로 학습함.
- 참고: 한때 "최고 속도 0.35"로 정하고 walk_040을 제거했으나(2026-12-22), 요구사항이 "최소 0.35"로 확인되어 위 결정으로 대체됨.


## 다음 작업

(2026-12-26 Claude 갱신)
1. (완료 2026-12-26) 추천 정책 v15s2로 교체, 번들·영상·문서 갱신. 전장부·기계팀에 바뀐 허용치(`docs/HW_ENVELOPE.md` 맨 위 표) 전달 필요.
2. (완료 2026-12-26) 새 추천 정책 계보를 단일 설정으로 접기: `configs/m3_e2e_v16_full.json` → final.pt = 추천 정책(차이 0.0).
3. seed 의존성: 같은 레시피에서 seed 2는 출발 시 10 cm 옆으로 밀림(경로 보상으로 해결). 레시피 자체에 경로 3.0·지연 프로필을 넣으면 seed에 덜 민감해지는지 확인 필요.
4. 실기 시험(하드웨어 준비되면, `docs/FIELD_TEST.md`).
5. 잔디 정지·재출발(새 정책은 200회 중 1회로 크게 줄었음), 미세 조정 후 약한 구동 회귀 감시, 하드웨어 민감 항목(지연·디딤발 오판·밀기 6 N 이상), 자이로 방향 드리프트.
6. 미커밋 변경 정리(커밋은 사용자 요청 시).

## Run 요약

| run (`myeongyul_runs/…`) | config | 시작점 | 학습량 | 결과 요약 | 주요 체크포인트 |
|---|---|---|---|---|---|
| `m3_e2e_v2_scratch_1m` | v2 | scratch | 2M | 0.20 완주 8/8, gate 0/8(포화 54%, 충격 2.65 BW, 종종걸음) | – |
| `m3_e2e_v3_ft_from_v2_2m` | v3 | v2 2M `--init` | 2M | 0.20 gate 8/8(1.0M, 1.25M). walk_035에서 명령 추종 실패(0.20 명령에 0.334로 걸음), 0.35 포화 39% | `checkpoints/curriculum/best_walk_020.pt`(1.25M) |
| `m3_e2e_v3_scratch` | v3 | scratch | 2M | 0.20 gate 0/8(속도 0.226만 초과). 걸음 품질은 ft보다 좋음 | – |
| `m3_e2e_v4` | v4(과속 벌점 버그) | scratch | 6M | walk_035 전체 통과(4.75M), walk_040 0.40 0/8(포화). 0.20 속도 초과 | `checkpoints/curriculum/best_walk_035.pt`(4.75M) |
| `m3_e2e_v5` | v5 | v4 4.75M `--init`, `--stage walk_035` | 3M | 속도 정확도 개선, walk_035 전체 통과(500k). 보폭 보상 역효과, 0.40 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(500k, 현재 최선)** |
| `m3_e2e_v6` | v6 | scratch | 8M | 실패: 걷기를 발견하지 못하고 제자리 서기로 수렴(보폭 제곱 착지 보상 때문) | – |
| `m3_e2e_v7` | v7(reward_options 없음) | scratch | 1.5M(시험) | 실패: v6와 동일하게 걷기를 발견하지 못함 | – |
| `m3_e2e_v7_main` | v7 + reward_options | scratch | 8M | 0.20 gate 8/8(7.0M). cadence 3.3/s, 보폭 0.27L, 대칭 회복. 좁은 stance로 geometry 실패가 잦고, walk_035에서 방향 유지 붕괴(8M 0/8) | `checkpoints/curriculum/best_walk_020.pt`(7.0M) |
| `m3_e2e_v8` | v8 | v7_main 7M `--init`, walk_020 | 5M | 0.20 gate 8/8(250k, 500k). walk_035 0/8: 명령 추종 실패, cadence 3.2/s 고정·긴 보폭으로 0.35 포화 30~34%, 충격 2.2~2.5 | `checkpoints/curriculum/best_walk_020.pt`(250k) |
| `m3_e2e_v9` | v9 | v8 250k `--init`, walk_020 | 5M | 0.20 gate 8/8(250k, 500k). walk_035 0/8. 직진·흔들림·다리 간격 해결, 명령 추종이 생기기 시작함. 0.35 hip pitch 포화 34~37% | `checkpoints/latest.pt`(5M), `checkpoints/curriculum/best_walk_020.pt`(250k) |
| `m3_e2e_v9b` | v9b(v9 + cadence 목표 상향) | v9 5M `--init`, walk_035 | 4M | 명령 추종 정확, 0.30 8/8(3.75M, 4M). 0.35 hip pitch 포화 27~31%로 0/8 | `checkpoints/latest.pt`(4M), `checkpoints/curriculum/best_walk_035.pt`(3.75M) |
| `m3_e2e_v9c` | v9c(v9b + saturation 8, 0.35 cadence 5.5, 점진 curriculum) | v9b 4M `--init`, walk_030 | 보류(v9d 성공) | – | – |
| `m3_e2e_v9d` | v9d(saturation 8, 긴 보폭 cadence 3.5/4.0/4.5, 점진 curriculum) | v9 250k `--init`, walk_025 | 5M | **0.25/0.30/0.35 8/8(2.75M, 3.0M)**, walk_040 진급. 0.40은 속도 0.376(하한 미달)과 충격 경계로 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(2.75M, 현재 최선)**, `best_walk_040.pt` |
| `m3_e2e_v10` | v10 | v9d best_walk_035 `--init`, walk_025 | 5M | 자세 해결(무릎 39°, 발끝 ±3°, 간격 10.4 cm). walk_030 통과 후 4.75M에 walk_035 진급. 5M은 충격으로 0/8 | `checkpoints/latest.pt`(5M), `checkpoints/curriculum/best_walk_030.pt` |
| `m3_e2e_v10b` | v10b(v10 + impact 20) | v10 5M `--init`, walk_035 | 4M | **0.25/0.30/0.35 8/8(500k, 750k)** → walk_040. 0.40은 포화 21~28%로 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(500k, 현재 최선)** |
| `m3_e2e_v10c` | v10c(v10b + saturation 15, tracking 4.5, walk_0375) | v10b best_walk_035 `--init`, walk_035 | 5M | **0.25~0.375 8/8(2.0M)** → walk_040. 0.40은 2.25M 2/8, 이후 충격으로 0/8 | **`checkpoints/curriculum/best_walk_0375.pt`(2.0M, 현재 최선)**, `best_walk_040.pt`(2.25M) |
| `m3_e2e_v10d` | v10d(v10c + impact 35) | v10c best_walk_0375 `--init`, walk_040 | 4M | **0.25~0.40 8/8(2.25M, 2.5M) → stop_restart.** stop_restart 0/8(정지 이동 → 재출발 실패) | **`checkpoints/curriculum/best_walk_040.pt`(2.5M, 현재 최선)** |
| `m3_e2e_v12h_ft` | v12h(v12g + step_time_symmetry) | v12g recommended `--init`, robust | 2M | 2.0M 걸음 판정 전부 OK, 종합 161/184(delay·weak_drive 약화) | **`checkpoints/curriculum/recommended.pt`(1.5M, 추천 정책, 170/184, 걸음 판정 전부 OK)**, `snapshots/` |
| `m3_e2e_v12g_ft` | v12g(v12e + grass_rough·slippery, robust 16종) | v12e recommended `--init`, robust | 3M | 1.0M 113/128(거친 잔디 5/8, 미끄러움 8/8), roll 2.6~3.3° | `checkpoints/curriculum/recommended.pt`(1.0M, 대안, 172/184) |
| `m3_e2e_v12e_ft` | v12e(robust: roll 5·roll_steady·wide 0.102) | roll1 best_robust `--init`, robust | 3M | **추천 정책 2.75M**(종합 169/184, roll 2.9~3.5°, 평지 걸음 판정 OK). 1.0M 172/184(0.20 비대칭) | **`checkpoints/curriculum/recommended.pt`**, `snapshots/` |
| `m3_e2e_v12f_ft` | v12e에서 roll 3 | 같음 | 3M | roll 3.7~4.6°로 흔들림·비대칭 판정이 남음 | `snapshots/` |
| `m3_e2e_v12c_ft` / `v12d_ft` | roll 3·wide 0.105 / roll 5·wide 0.102(roll_steady 없음) | v12b_ft latest | 3M | v12d roll 3.3~3.6°이나 잔디 0/8(재출발 시 체중 이동을 막음) | `snapshots/`(1.75M~) |
| `m3_e2e_v12a_ft` / `v12b_ft` | roll 2·3 + wide 0.105 | roll1 best_robust | 0.5M(자동 종료) | roll 4.4~4.5°(0.35) | – |
| `m3_e2e_v12_e2e` | **v12(최종 e2e)** | scratch | 9.75M(자동 종료) | 전 단계 통과(robust 96·92/112). 종합 168/184 | `checkpoints/curriculum/best_robust.pt`(9.5M) |
| `m3_e2e_v12_rollall_failed` | v12 초안(roll 비용 전 단계) | scratch | 3.9M | walk_020에서 서 있기로 수렴(roll 각도 비용이 발견을 막음) | – |
| `m3_e2e_v12_patience3_stopped` | v12 + robust patience 3 | scratch | 10.4M | 9.75M까지 v12와 동일, 이후 robust 67·55로 하락해 중단 | – |
| `m3_e2e_v11k_roll1` | v11h + roll_weight 1 | v11h e2e best_robust(9.5M) `--init`, robust | 2M | **추천 정책**: best 1.0M(103/112), 종합 175/184, roll 4.0~5.0° | **`checkpoints/curriculum/best_robust.pt`(1.0M)** |
| `m3_e2e_v11k_roll3` | v11h + roll_weight 3 | 같음 | 2M | best 0.75M, 종합 175/184, roll 3.6~4.7°이나 0.40 보폭 비대칭 12 % | `best_robust.pt`(0.75M) |
| `m3_e2e_v11h_e2e` | v11h(단계별 reward 덮어쓰기) | scratch | 10.4M | 걷기 6.25M, stop_restart 8.0M, robust 9.75M 통과. 종합 174/184, 걸음 대칭 1.5 % 이내 | `best_robust.pt`(9.5M) |
| `m3_e2e_v11h_e2e_seed2` | v11h, seed 20261223 | scratch | 11.5M | 걷기 5.5M, stop_restart 8.5M, robust 10.0M 통과. 이후 흔들림 | `best_robust.pt`(9.75M) |
| `m3_e2e_v11g` | v11d + tracking 폭 0.03 | v11d 3M `--init`, stop_restart | 3M+ | stop_restart 2.0M, robust 2.5M 통과(이어 학습 계보 첫 전 단계 통과). 종합 163/184 | `best_robust.pt`(2.25M) |
| `m3_e2e_v11a`~`v11d`, `v11i`, `v11j` | v11 계열(보폭 대칭, cadence 3, toe_cap, 노면·팔, stand_home_yaw, balance 2) | 이어 학습 | 1~3M | 대칭 개선과 stop_restart 통과 과정(상세는 작업 로그) | – |
| `m3_e2e_v10j`, `v10k` | v10i + cycle 0.6·0.40×2 / + tracking 6 | v10i `--init` | 2M | 재출발 84~100 %, tracking 6으로 0.40 속도 퇴행 해결 | – |
| `m3_e2e_v10i` | v10i(v10h + home 비용 상한 4) | v10h best_stop_restart(2.5M) `--init`, stop_restart | 3M | 결정적 재출발 성공률 65~91%(1.75M 이후), gate 최고 4/8(2.75M). 완주 후 실패는 충격 1.81~1.83. 정지 무릎 +12°로 개선, 발끝 안쪽 회전은 그대로 | `checkpoints/latest.pt`(3M), `best_stop_restart.pt`(1.5M) |
| `m3_e2e_v10h` | v10h(v10e + 정지 중 home 자세 비용 4.0) | v10e 4M `--init`, stop_restart | 3M | 결정적 cycle gate 첫 통과 trial(2.5M·2.75M 2/8, 재출발 성공률 62~71%), 3.0M 0/8. 정지 자세는 거의 그대로(비용 상한 결함) | `checkpoints/curriculum/best_stop_restart.pt`(2.5M) |
| `m3_e2e_v10g` | v10g(v10e + lead_cue 첫발 신호) | v10e 4M `--init`, stop_restart | 3M | 결정적 재출발 0/8. 첫발 신호를 학습하지 못함(신호 발 일치 우연 수준) | – |
| `m3_e2e_v10f_mirror01` / `_std002` / `_stdmax003` | v10e + mirror 0.1 / std 하한 0.02 / std 상한 0.03 | v10e 4M `--init`, stop_restart | 각 1M | 모두 결정적 재출발 0/8. 노이즈 의존 원인 재진단(위 참고) | – |
| `m3_e2e_v10e` | v10e(v10d + stop_restart cycle 100%) | v10d best_walk_040 `--init`, stop_restart | 4M | stop_restart 0/8. 정지는 해결, 결정적 평가에서 재출발 직후 넘어짐(노이즈 0.5배면 7/8). 0.40 속도 퇴행 | `checkpoints/latest.pt`(4M) |

- 코드 백업: `myeongyul_runs/code_snapshot_before_v{3,4,5,6,7,8,9,10,10f,10g,10h,10i,11}/`, `code_snapshot_before_v7_options/`, e2e run 코드 `code_snapshot_v11h_e2e/`, `code_snapshot_v12_e2e/`(현재 코드도 v12 설정으로 같은 학습을 재현함: 이후 추가된 단계별 patience는 설정에 없으면 동작 동일). 각 버전 구현 직전의 `tools/m3_e2e.py`, `simulator/`, `rl/` 원본임. 코드를 수정할 때마다 fingerprint가 바뀌어 이전 run은 `--resume`할 수 없고, 해당 백업을 복원하면 다시 가능함.

## 분석 도구 (fingerprint 대상 아님, resume에 영향 없음)

| 도구 | 용도 | 사용법 |
|---|---|---|
| `tools/gait_metrics.py` | cadence, 보폭, 보폭/다리길이, 걸음시간 CV, 좌우 비대칭, 흔들림, 양발지지 | `python3 tools/gait_metrics.py <eval dir>` |
| `tools/posture_symmetry.py` | FK 기반 발 위치 치우침(feetΔx), 좌우 발 간격, 골반 yaw, 좌우 관절 평균각 | `python -I tools/posture_symmetry.py <run>/.plant/ <eval dir>` |
| `tools/saturation_regimes.py` | 포화가 지지/swing, hold/drive/brake 중 어디서 생기는지, 요구 토크 대비 허용 토크 | `python -B tools/saturation_regimes.py <work> "label\|actor.jit\|config.json\|speed"` |

- v5부터 평가 `metrics.csv`에 `cadence_hz`, `step_length_cm`, `step_time_cv_pct`, `step_lr_asymmetry_pct`가 자동 기록됨.
- 영상 카메라는 로봇 정면(azimuth 90)이라 화면 오른쪽이 로봇의 왼쪽(+x)임.

## Gate 지표 추이

0.20 m/s std gate, 8 trials 평균. 기준: 포화 ≤ 20%, 충격 ≤ 1.8 BW, 횡이탈 ≤ 10 cm, 속도 0.18~0.22 m/s.

| run | transitions | 통과 | 완주(s) | 속도 | 횡이탈(cm) | 최대기울기(°) | 포화(%) | 충격 p95(BW) | 양발지지(%) |
|---|---|---|---|---|---|---|---|---|---|
| v2 scratch | 250k | 0/8 | 0.9 | 0.107 | 0.1 | 30.8 | 14.9 | – | 99.9 |
| v2 scratch | 500k | 0/8 | 1.0 | 0.218 | 1.0 | 31.7 | 29.7 | – | 46.6 |
| v2 scratch | 750k | 0/8 | 1.8 | 0.253 | 3.3 | 31.3 | 44.0 | – | 34.4 |
| v2 scratch | 1.00M | 0/8 | 20.0 | 0.224 | 28.1 | 6.2 | 32.5 | 1.80 | 25.9 |
| v2 scratch | 1.25M | 0/8 | 20.0 | 0.222 | 46.9 | 6.8 | 39.9 | 1.92 | 21.3 |
| v2 scratch | 1.50M | 0/8 | 20.0 | 0.261 | 27.3 | 6.2 | 40.6 | 1.69 | 6.1 |
| v2 scratch | 1.75M | 0/8 | 20.0 | 0.239 | 3.1 | 6.0 | 46.4 | 2.50 | 0.7 |
| v2 scratch | 2.00M | 0/8 | 20.0 | 0.229 | 2.3 | 6.7 | 54.0 | 2.65 | 1.2 |
| v3 ft (v2 2M에서) | +250k | 0/8 | 20.0 | 0.226 | 1.6 | 4.4 | 28.1 | 1.65 | 9.4 |
| v3 ft | +500k | 0/8 | 20.0 | 0.215 | 19.0 | 4.6 | 20.8 | 1.76 | 13.1 |
| v3 ft | +750k | 0/8 | 20.0 | 0.210 | 15.8 | 4.9 | 16.7 | 1.55 | 19.8 |
| **v3 ft** | **+1.00M** | **8/8** | 20.0 | 0.216 | 5.5 | 5.4 | 14.3 | 1.66 | 17.1 |
| **v3 ft** | **+1.25M** | **8/8** | 20.0 | 0.212 | 5.1 | 5.9 | 14.3 | 1.64 | 18.3 |
| v3 ft (walk_035 진입 후, 0.20 명령 별도 eval) | +2.00M | 0/8 | 20.0 | **0.334** | 6.8(최대) | – | 22.9 | 1.68 | – |
| v3 scratch | 250k | 0/8 | 0.6 | 0.146 | 0.1 | 31.0 | 0.9 | – | 99.9 |
| v3 scratch | 500k | 0/8 | 0.7 | 0.146 | 0.7 | 30.9 | 9.9 | – | 57.9 |
| v3 scratch | 750k | 0/8 | 1.0 | 0.186 | 2.4 | 31.3 | 14.6 | – | 38.4 |
| v3 scratch | 1.00M | 0/8 | 1.6 | 0.217 | 2.8 | 31.3 | 11.3 | – | 44.4 |
| v3 scratch | 1.25M | 0/8 | 15.8 | 0.108 | 21.8 | 18.8 | 8.9 | 1.50 | 64.6 |
| v3 scratch | 1.50M | 0/8 | 20.0 | 0.235 | 15.8 | 6.0 | 13.0 | 1.71 | 33.9 |
| v3 scratch | 1.75M | 0/8 (속도만 실패) | 20.0 | 0.225 | 5.8 | 6.4 | 13.0 | 1.46 | 31.4 |
| v3 scratch | 2.00M | 0/8 (속도만 실패) | 20.0 | 0.226 | 3.5 | 5.6 | 13.3 | 1.44 | 26.2 |
| v4 scratch (2M까지 v3 scratch와 동일) | 2.25M | **8/8** | 20.0 | 0.212 | 4.7 | 5.6 | 11.6 | 1.41 | 26.9 |
| v4 scratch | 2.50M | **8/8** → walk_035 진급 | 20.0 | 0.212 | 2.8 | 5.8 | 10.0 | 1.51 | 26.2 |

v4 walk_035/walk_040 전체 속도 gate(명령 속도별 평균 실제 속도 / 통과):

| transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.35 포화(%) | 0.35 충격(BW) |
|---|---|---|---|---|---|---|
| 2.75M | 0.261 / 0 | 0.266 / 0 | 0.273 / 0 | 0.279 / 0 | 15.7 | 2.00 |
| 3.00M | 0.264 / 0 | 0.279 / 0 | 0.294 / 0 | 0.309 / 0 | 16.2 | 1.89 |
| 3.25M | 0.252 / 0 | 0.278 / 0 | 0.304 / 0 | 0.334 / 0 | 17.6 | 1.87 |
| 3.50M | 0.217 / 3 | 0.255 / 8 | 0.294 / 8 | 0.330 / 2 | 13.3 | 1.58 |
| 3.75M | 0.221 / 1 | 0.266 / 8 | 0.309 / 8 | 0.350 / 8 | 15.9 | 1.51 |
| 4.00M | 0.209 / 5 | 0.255 / 8 | 0.298 / 8 | 0.344 / 8 | 14.3 | 1.57 |

v4 4M 이후(6M까지 resume):

| transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 | 비고 |
|---|---|---|---|---|---|---|
| 4.25M | 0.208 / 3 | 0.260 / 8 | 0.306 / 8 | 0.355 / 8 | – | |
| 4.50M | 0.208 / 8 | 0.257 / 8 | 0.308 / 8 | 0.357 / 8 | – | 전체 통과 1회 |
| **4.75M** | **0.212 / 8** | **0.261 / 8** | **0.308 / 8** | **0.357 / 8** | – | 전체 통과 2회 → walk_040 |
| 5.00M | 0.218 / 8 | 0.262 / 8 | 0.309 / 8 | 0.357 / 8 | 0.404 / 0 (포화 28%) | |
| 5.25M | 0.221 / 0 | 0.265 / 8 | 0.314 / 8 | 0.363 / 5 | 0.409 / 0 (포화 30%) | |
| 5.50M | 0.218 / 0 | 0.266 / 8 | 0.314 / 8 | 0.364 / 0 | 0.408 / 0 (포화 27%) | |
| 5.75M | 0.217 / 0 | 0.262 / 8 | 0.310 / 8 | 0.360 / 0 | 0.406 / 0 (포화 30%) | |
| 6.00M | 0.220 / 1 | 0.263 / 8 | 0.311 / 8 | 0.362 / 0 (포화 24%) | 0.408 / 0 (포화 29%) | |

v5 전체 속도 gate(실제 속도 / 통과, 괄호는 cadence/s와 보폭 cm):

| v5 transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 |
|---|---|---|---|---|---|
| 250k | 0.201 / 8 (5.8, 3.5) | 0.249 / 8 | 0.295 / 8 | 0.344 / 8 (5.3, 6.5) | – |
| **500k** | **0.200 / 8** (6.2, 3.2) | **0.247 / 8** | **0.296 / 8** | **0.349 / 8** (5.5, 6.3) | – → walk_040 진급 |
| 1.00M | 0.199 / 8 | 0.247 / 8 | 0.296 / 8 | 0.348 / 1 (포화 21%) | 0.393 / 0 (포화 29%) |
| 2.00M | 0.196 / 8 | 0.245 / 8 | 0.295 / 0 (포화 21%) | 0.346 / 7 | 0.391 / 0 (포화 27%) |
| 3.00M | 0.199 / 8 (7.2, 2.8) | 0.245 / 0 (포화 21%) | 0.296 / 0 (포화 22%) | 0.347 / 0 (6.4, 5.5, 포화 23%) | 0.393 / 0 (6.1, 6.4, 포화 30%) |

v3 ft의 0.35 m/s std gate(walk_035 단계, 기준 속도 0.33~0.37):

| run | transitions | 통과 | 속도 | 횡이탈(cm) | 포화(%) | 충격 p95(BW) | 양발지지(%) |
|---|---|---|---|---|---|---|---|
| v3 ft | +1.25M (walk_020 종료) | 0/8 | 0.217 | 6.6 | 13.9 | 1.57 | 21.1 |
| v3 ft | +1.50M | 0/8 | 0.278 | 2.8 | 14.2 | 1.58 | 22.1 |
| v3 ft | +1.75M | 0/8 | 0.353 | 10.7 | 30.7 | 1.87 | 23.2 |
| v3 ft | +2.00M | 0/8 | 0.364 | 11.3 | 39.1 | 1.48 | 28.0 |

## 작업 로그

### 2026-12-21 · Codex
- v2 reward로 scratch PPO 1M transitions 학습. 750k~1M 구간에서 20초 완주를 처음 달성(8/8). 횡이탈과 포화가 기준을 초과해 gate는 0/8.
- 다음 단계로 같은 설정에서 2M까지 연장을 권장함.

### 2026-12-21 · Claude
- 2M까지 연장 완료. 명령:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v2_scratch_1m" \
    --config configs/m3_e2e_v2.json train --transitions 2000000 --resume
  ```
- 결과(위 표): 횡이탈은 해결됐지만 포화와 충격이 악화됨. 2M 관절별 포화율: 무릎 L55/R52%, hip pitch L36/R25%, hip roll L26/R37%. 1M 때는 무릎 21/14%.
- v2 reward 진단(`simulator/reward.py`):
  - `alternating_step`(0.5)은 dt를 곱하지 않고 착지마다 지급됨. step_quality가 swing 0.25 s에서 포화하므로, 초당 4회 이상 착지하면 초당 보상이 최대가 되어 종종걸음을 억제하지 못함.
  - `single_support`(1.2)가 양발 지지를 사실상 없앴고, 그 결과 매 착지 충격이 커짐.
  - `saturation`(0.7·dt)은 초당 약 -0.3으로 tracking(초당 최대 3.5)에 비해 무시할 수준. `impact`(0.55·dt, 1.8 BW 초과분)는 착지 보상보다 약 25배 작음.
  - best 선정에 쓰는 `gait_rank`/`rank`는 포화와 충격을 보지 않아서 2M이 best로 선정됨.
- 코드 변경. v1/v2 동작은 유지했고, 변경 전 원본은 `myeongyul_runs/code_snapshot_before_v3/`에 백업:
  - `simulator/reward.py`: `reward_version: 3` 추가. v2 항목은 그대로 두고 tracking 폭 0.075→0.05, step_time 0.25→0.35 s, impact 기준 1.8→1.5 BW, saturation을 0.25·평균 + 0.75·최대 관절로 변경.
  - `simulator/m3_env.py`: v2의 고정 목표 슬롯/접촉 상태를 v3에서도 사용(`>= 2`).
  - `rl/evaluation.py`: `criteria_rank` 추가. trial별로 충족한 gate 기준 비율, 포화 초과, 충격 초과를 반영하며 v3의 best 선정에 사용.
  - `tools/m3_e2e.py`: version 3 허용, `train --init <checkpoint.pt>` 추가(다른 run의 actor/critic 가중치로 새 run 시작, optimizer는 새로 생성, schema와 action scale이 일치해야 함).
  - `configs/m3_e2e_v3.json`: v2 대비 `reward_version` 3, saturation 0.7→3.0, impact 0.55→10.0, single_support 1.2→0.6.
  - 주의: 이 수정으로 fingerprint가 바뀌어 v2 run은 더 이상 `--resume`할 수 없음. 백업을 복원하면 다시 가능.
- v3 fine-tune 시작:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" \
    --config configs/m3_e2e_v3.json train --transitions 1000000 \
    --init "$PWD/myeongyul_runs/m3_e2e_v2_scratch_1m/M3_E2E/checkpoints/latest.pt"
  ```
- gate 지표 표 생성 스크립트(run 디렉터리에서 실행):
  ```bash
  cd myeongyul_runs/<run>/M3_E2E && python3 - <<'EOF'
  import csv,glob,statistics as s
  for d in sorted(glob.glob("evaluations/transitions_*")):
      try: rows=list(csv.DictReader(open(d+"/curriculum_gate/metrics.csv")))
      except FileNotFoundError: continue
      m=lambda k: s.mean(float(r[k]) for r in rows if r[k] not in ("","None")) if any(r[k] not in ("","None") for r in rows) else float("nan")
      print(d[-9:], f"{sum(r['passed']=='True' for r in rows)}/8", *(f"{m(k):.3f}" for k in ("duration","actual_m_s","max_lateral_m","max_tilt_deg","max_saturation_pct","whole_impact_p95_bw","double_support_pct")))
  EOF
  ```
- v3 fine-tune 완료(+1M, 약 3분). 결과는 위 표와 같고, +1M에서 gate 8/8 통과. 0.35 m/s reference는 0/8(20초 완주, 속도 0.222, 포화 16.6%).
  - 해석: 포화 54%→14%, 충격 2.65→1.66 BW, 양발 지지 1%→17%, 착지 수 147→133회/20초. 종종걸음이 완화되면서 모든 기준이 충족됨.
  - 영상: `myeongyul_runs/m3_e2e_v3_ft_from_v2_2m/M3_E2E/videos/gate_latest.mp4`(0.20 m/s), `latest.mp4`(0.35 m/s)

### 2026-12-22 · Claude
- 사용자가 v3 run을 2M까지 resume 실행했고, Claude는 모니터링 후 분석함.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" \
    --config configs/m3_e2e_v3.json train --transitions 2000000 --resume
  ```
- +1.25M에서 0.20 gate 8/8을 재통과해 walk_035로 자동 진입. walk_035에서는 0.35 속도는 맞췄지만 포화가 14→39%로 증가함. 또 정책이 명령을 무시하고 한 속도로 걸음(0.20 명령에 0.334 m/s). 원인 추정: progress가 명령 이상에서 포화, 0.20 비중 25%, gate가 0.35만 평가.
- 0.20 명령 별도 평가 명령(출력은 임시 폴더):
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" eval \
    --actor myeongyul_runs/m3_e2e_v3_ft_from_v2_2m/M3_E2E/checkpoints/latest_actor.jit --speed 0.2 --output <dir>
  ```
- 2M에서 0.35 실패 원인: 8개 trial 모두 포화 초과, 7개는 횡이탈 초과도 겹침. 속도, 방향, 충격은 통과.
- v3 scratch 2M(사용자 실행) 완료 후 분석. 명령:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_scratch" \
    --config configs/m3_e2e_v3.json train --transitions 2000000
  ```
  결과는 위 표 참고. 2M에서 8개 trial 모두 속도(0.223~0.227)만 실패. curriculum은 walk_020에 머묾.
- v4 구현(코드 수정 전 원본은 `myeongyul_runs/code_snapshot_before_v4/`에 백업). 이 수정으로 v3 run들도 fingerprint가 바뀌어 resume 불가.
  - `simulator/reward.py`: `reward_version: 4` = v3 + 과속 벌점. `quality = clip(p,0,1) - clip((p-1)/0.5,0,1)`(p = 평활 전진속도/명령). 명령의 110% 속도면 0.8, 150% 이상이면 0. quality는 tracking, progress, upright, 착지 보상에 곱해지므로 과속하면 보상 전반이 줄어듦.
  - `tools/m3_e2e.py`: config에 `gate_all_speeds: true`가 있으면 해당 단계에서 학습하는 모든 보행 속도(0 제외, std, nominal)를 평가하고, **가장 낮은 통과율**로 curriculum 진급과 단계별 best를 판정. 진행 출력에 `all speeds 0.20:x/8 ...`가 표시되고 `summary.json`의 `latest_curriculum_gate.all_speeds`에도 기록됨. version 3 이상은 best 선정에 `criteria_rank`를 사용. `eval --speed`에 0.25와 0.3 추가.
  - `configs/m3_e2e_v4.json`: reward 가중치는 v3와 동일. curriculum 속도:
    - walk_035 = 0.2×2, 0.25, 0.3, 0.35×2
    - walk_040 = 0.2, 0.25, 0.3, 0.35, 0.4×2
    - stop_restart = 0, 0.2, 0.25, 0.3, 0.35, 0.4
    - robust = 0, 0.1, 0.2, 0.25, 0.3, 0.35, 0.4×2
  - `configs/m3_e2e_v4_smoke.json` 추가. smoke test 통과 항목: 기본 config, 0.35 단계에서 네 속도 gate 경로, resume, eval 0.25.
- v4 scratch 4M(사용자 실행) 완료 후 분석. 결과는 위 표 참고. walk_020 통과(2.25M, 2.5M) 후 walk_035에서 0.25/0.30/0.35는 8/8, 0.20은 5/8.
  - 3.75M에서 0.20의 실패 7건은 모두 속도 0.220~0.223(상한 0.22 초과). 4M에서 실패 3건은 모두 횡이탈 10.1~10.8 cm.
  - v4 과속 벌점 버그 발견: `progress`가 이미 `clip(..., -1, 1)`된 값이라 `clip((progress-1)/0.5,0,1)`이 항상 0임. 그래서 v4 reward는 실질적으로 v3와 같고, 2M까지 수치가 v3 scratch와 완전히 동일함. 명령 추종 회복은 중간 속도 curriculum과 0.20 비중 확대의 효과임. 원인은 Claude가 공식을 따로 계산해 검증했을 뿐 실제 reward 코드 경로로 확인하지 않았기 때문. v5에서 수정함(v4 코드는 재현성을 위해 유지).
- 걸음 품질 분석(v4 4M 정책, `tools/gait_metrics.py` 추가. fingerprint 대상이 아니라 resume에 영향 없음). 다리 길이 L = 0.22 m(엉덩이에서 발바닥까지).

  | 명령 | 실제 | cadence | 보폭 | 보폭/L | 걸음시간 CV | 좌우 비대칭 | 양발지지 | tilt RMS |
  |---|---|---|---|---|---|---|---|---|
  | 0.20 | 0.209 | 5.59/s | 3.7 cm | 0.17 | 5.3% | 5.7% | 27% | 4.2° |
  | 0.25 | 0.255 | 5.48/s | 4.7 cm | 0.21 | 8.5% | 13.5% | 28% | 4.4° |
  | 0.30 | 0.298 | 5.41/s | 5.5 cm | 0.25 | 6.3% | 8.7% | 31% | 4.6° |
  | 0.35 | 0.344 | 5.30/s | 6.5 cm | 0.30 | 6.2% | 10.4% | 31% | 4.9° |
  | (v2 2M, 0.20) | 0.229 | 7.47/s | 3.1 cm | 0.14 | 6.9% | 2.1% | 13% | 3.8° |

  - cadence가 속도와 무관하게 초당 약 5.4걸음으로 고정돼 있고, 속도는 보폭으로만 조절함. Froude 수 기반 동역학 유사성(Alexander)으로 추정한 자연스러운 보행은 0.20에서 보폭 약 0.35L·초당 약 2.6걸음, 0.35에서 약 0.5L·초당 약 3.3걸음. 즉 보폭은 절반, cadence는 약 2배 수준.
  - 원인 추정: 착지 보상이 `착지당 min(swing/0.35s, 1)`이라, 초당 보상은 swing 시간 비율에만 비례하고 cadence와는 무관함. 그래서 긴 보폭을 선호할 유인이 없음. clearance 벌점도 발 높이 2.5 cm 미만만 봄.
  - 외란 강건성(아직 학습하지 않은 robust 프로필, 프로필당 8 trial, 통과/완주):

    | 프로필 | 0.35 | 0.20 |
    |---|---|---|
    | nominal | 8/8, 8/8 | 5/8, 8/8 |
    | impact(2 N, 0.1 s) | 8/8, 8/8 | 4/8, 8/8 |
    | delay | 8/8, 8/8 | 7/8, 8/8 |
    | friction | 8/8, 8/8 | 8/8, 8/8 |
    | backlash | 8/8, 8/8 | 7/8, 8/8 |
    | low_voltage | 8/8, 8/8 | 6/8, 8/8 |
    | mount | 8/8, 8/8 | 3/8, 8/8 |
    | weak_drive | 0/8(포화 22.7%), 8/8 | 7/8, 8/8 |
    | drop | 7/8, 7/8 | 4/8, 7/8 |
    | bias | 3/8, 7/8(횡이탈 최대 37 cm) | 1/8, 8/8 |

    0.20의 실패는 대부분 횡이탈 10~12 cm. 넘어진 경우는 160 trial 중 bias 1회, drop 2회뿐임.
  - 개선 후보(현재 run이 끝난 뒤, v5에서 과속 버그 수정과 함께):
    - 속도에 비례하는 보폭 목표, 또는 cadence 상한 shaping.
    - 착지 보상을 보폭(착지 시 발의 전후 간격)에 비례하도록 변경.
    - 걸음 품질 지표(cadence, 보폭, 걸음시간 CV, 좌우 비대칭)를 평가 CSV에 기록(통과 기준이 아닌 모니터링용).
- v4 6M resume(사용자 실행) 완료 후 분석. 결과는 위 표 참고. walk_035 전체 통과(4.5M, 4.75M) 후 walk_040에서 0.40은 매번 0/8(포화 27~30%), 하위 속도 퇴행.
  - 6M 실패 원인: 0.40은 8건 모두 포화. 0.35도 8건 모두 포화. 0.20은 속도 초과 6건, 횡이탈 1건.
  - 0.35 관절별 포화 비교(4.75M → 6M): 허리 11→19%, 왼쪽 무릎 15→24%, 왼쪽 hip pitch 10→19%, 왼쪽 ankle pitch 11→19%. 0.40 학습이 0.35 걸음도 더 거칠게 만듦.
  - 걸음 지표(`tools/gait_metrics.py`): 0.40에서 초당 5.13걸음, 보폭 8.0 cm(0.36L), 걸음시간 CV 4.3%.
- v5 구현(코드 수정 전 원본은 `myeongyul_runs/code_snapshot_before_v5/`에 백업. 이 수정으로 v4 run도 resume 불가):
  - `simulator/reward.py` `reward_version: 5`:
    - (a) 과속 벌점 수정: `quality -= clip((평활속도 - 명령)/0.10, 0, 1)`. gate 허용오차처럼 절대값 기준이고, 0.02 m/s 빠르면 quality 20% 감소. v4의 no-op 코드는 재현성을 위해 그대로 둠.
    - (b) 착지 보상을 swing 시간 대신 보폭 기준으로: `stride = clip(보폭/목표, 0, 1)^2`, 목표 = max(명령, 0.1)/`gait_cadence_hz`. 보폭은 착지 순간 뒷발에서 착지발까지의 전진 거리(월드 -y, 발바닥 중심 framepos). 제곱 credit이라 같은 속도에서 초당 보상 ≈ v²/(cadence·목표²)가 되어 cadence가 높을수록 손해임.
  - `rl/evaluation.py`: metrics.csv에 `cadence_hz`, `step_length_cm`, `step_time_cv_pct`, `step_lr_asymmetry_pct` 추가(모니터링용, 통과 기준 아님).
  - `tools/m3_e2e.py`: version 5와 `gait_cadence_hz`(1~8) 검증 추가. `train --stage <name>`으로 새 run을 지정한 curriculum 단계부터 시작(`--init`과 함께 사용, `--resume`과는 함께 쓸 수 없음). contract.json에 `start_stage` 기록.
  - `configs/m3_e2e_v5.json` = v4 + `reward_version` 5, `gait_cadence_hz` 3.5, `alternating_step` 0.5→0.8. `configs/m3_e2e_v5_smoke.json` 추가.
  - 검증(v4 4.75M 정책을 v5 환경에서 실제로 걷게 함):
    - 착지 시 보폭은 0.20에서 3.5 cm, 0.35에서 6.4 cm이고 음수는 0%. 좌우 접촉과 발 위치 순서가 일치함. 착지당 보상은 약 0.3.
    - 같은 rollout에서 v4와 v5를 비교하면, 과속 0~0.02일 때 진행 보상이 0.885배, 0.02~0.05일 때 0.779배로 기대값과 일치.
    - smoke test 통과: `--init`/`--stage`, 걸음 지표 열 기록, `--resume`과 `--stage`를 함께 쓰면 거부.
- v5 3M(사용자 실행) 완료 후 분석. 결과는 위 표 참고. 과속 벌점 수정은 성공(모든 속도에서 실제 속도가 명령 이하), 보폭 보상은 역효과(cadence 증가, 보폭 감소), 0.40은 0/8(포화 27~35%). walk_035는 250k와 500k에서 전체 통과해 500k에 진급.
  - 0.35 관절별 포화(v5 500k → 3M): 허리 14→20%, 왼쪽 무릎 18→23%, 오른쪽 hip pitch 13→21%, 오른쪽 ankle pitch 14→21%. 0.40(3M): 무릎 L30%, hip pitch R29%, 허리 26%.
  - `tools/gait_metrics.py`의 라벨 출력 버그(상대경로) 수정. 평가 CSV의 cadence와 보폭은 이 도구 결과와 일치함.
- 결정: 최고 속도 0.35 m/s(사용자). v6 구현(원본은 `myeongyul_runs/code_snapshot_before_v6/`에 백업. 이 수정으로 v5 run도 resume 불가).
  - v5 원인 추정 정정: 검증 rollout에서 0.1 s 평활 속도의 표준편차는 0.004~0.008 m/s에 불과해서, "한 걸음 안의 속도 변동 벌점" 효과는 작음. 대신 v2부터 있던 `gait_activity`(교대 착지 후 매 스텝 4% 감쇠)가 tracking/progress/upright/stall에 곱해져 cadence를 높일수록 이득이었음. v5 정책 기준 평균 0.85였고, 초당 3.5걸음으로 걸으면 약 0.77로 떨어짐.
  - `simulator/reward.py` `reward_version: 6`(v5 위에 추가):
    - tracking, quality, 과속 벌점을 `stride_forward`(전진속도 EMA, τ 0.6 s)로 판정. `min(progress,0)`의 역주행 판정은 기존 0.1 s 평활 속도를 유지.
    - `gait_activity`: 교대 착지 후 1/`gait_cadence_hz` 동안 1로 유지하고, 다음 한 주기 동안 선형으로 0까지 감소.
    - 새 reward 항목 `cadence`: 교대 착지마다 `-clip(1 - 착지간격·gait_cadence_hz, 0, 1)`(dt 미적용, 가중치 0.5). 착지 간격은 이전 착지 이후의 실제 경과 시간.
  - `simulator/m3_env.py`: 상태 `stride_forward`, `since_landing`, `since_alternate` 추가(reset과 snapshot 포함).
  - `tools/m3_e2e.py`: version 6과 reward 키 `cadence` 허용.
  - `configs/m3_e2e_v6.json`: v5 + `reward_version` 6, `cadence` 0.5. walk_040 제거, 모든 속도 상한 0.35. curriculum:
    - walk_020 = 0.2
    - walk_035 = 0.2×2, 0.25, 0.3, 0.35×2
    - stop_restart = 0, 0.2, 0.25, 0.3, 0.35×2
    - robust = 0, 0.1, 0.2, 0.25, 0.3, 0.35×2
  - `configs/m3_e2e_v6_smoke.json` 추가.
  - 검증(v5 500k 정책을 v6 환경에서 같은 rollout으로 비교):
    - `cadence` 항목이 기대값과 오차 0으로 일치(0.20: 초당 6.2걸음일 때 착지당 -0.216, 0.35: 5.6걸음일 때 -0.186). 처음 구현에서 착지 간격을 한 스텝 짧게 계산하는 off-by-one을 발견해 수정함.
    - EMA 속도의 표준편차는 0.001~0.002로 0.1 s 평활(0.004~0.008)보다 작음. `gait_activity`는 v5 평균 0.85에서 v6 1.00으로 바뀜.
    - smoke test 통과: `--init`/`--stage`, walk_035에서 stop_restart로 진급, 36 s cycle gate, `reward_cadence` 로깅, resume.
- 좌우 비대칭 분석(`tools/posture_symmetry.py` 추가. 평가 트레이스의 qpos로 FK 계산):
  - 영상 카메라는 azimuth 90으로 로봇 정면에서 촬영함. 화면 오른쪽 = +x = 로봇의 왼쪽(왼다리 x = +0.052).
  - 미러 규칙 검증: hip roll/yaw와 ankle roll의 mirror sign은 +1이고, FK에서 같은 값을 넣으면 좌우 발이 정확히 거울 대칭으로 움직임. 즉 설정 오류가 아니라 학습된 걸음임.
  - 추이(feetΔx = 두 발 중점 - 골반 x; 대칭이면 L/R off는 각각 5.25 cm):

    | run/eval | feetΔx | L off | R off | hip yaw L/R | hip roll L/R | ankle roll L/R |
    |---|---|---|---|---|---|---|
    | v2 2M | +0.27 | 6.5 | 6.0 | +2.5/+1.3 | -3.5/-2.4 | +2.1/+4.8 |
    | v3 ft 1.25M | +0.06 | 5.7 | 5.6 | +4.0/+4.0 | -0.5/-1.1 | -0.4/+1.9 |
    | v3 scratch 2M | +0.59 | 5.5 | 4.3 | +8.6/+6.5 | -0.5/+2.9 | +0.1/-1.0 |
    | v4 2.5M | +0.65 | 5.3 | 4.0 | +10.2/+8.3 | +0.4/+3.9 | -0.7/-1.1 |
    | v4 4.75M | +1.78 | 6.8 | 3.3 | +13.4/-1.5 | -3.0/+4.8 | +2.0/-2.2 |
    | v4 6M | +2.55 | 7.4 | 2.3 | +12.2/-6.9 | -5.5/+7.4 | +2.3/-4.1 |
    | v5 500k(v6 시작점) | +1.77 | 6.7 | 3.1 | +14.4/+0.1 | -3.3/+4.5 | +2.5/-1.8 |
    | v5 3M | **+4.08** | 8.8 | **0.6** | +20.1/-7.0 | -10.7/+10.2 | +7.9/-6.0 |

  - 골반 yaw도 v5에서 +5~7°(정면 기준으로 로봇 왼쪽을 향함).
  - 원인 추정: reward에 좌우 대칭이나 발 위치 대칭을 직접 보는 항목이 없음. mirror loss(가중치 0.1)는 equivariance만 약하게 유도하고, v5 학습 동안 0.042→0.08로 증가함. 그래서 비대칭 걸음이 하나의 안정 해로 자리잡고 curriculum을 이어갈수록 누적됨.
  - 영향 가능성: 오른발이 골반 중심선 아래로 들어와 지지 기반이 좁아짐. 관절 포화도 좌우가 비대칭(v5 3M 0.40: 왼쪽 무릎 30% vs 오른쪽 11%, 오른쪽 hip pitch 29% vs 왼쪽 21%)이라 0.40 포화의 원인 중 하나일 수 있음.
- v6 업데이트(버전 번호 유지, v6로 학습한 run이 아직 없음):
  - `simulator/reward.py`: 새 reward 항목 `symmetry` = `-mean(min((EMA_1s(q_L - q_R)/0.10 rad)^2, 4))`. 대상은 다리 6쌍(hip yaw/roll/pitch, 무릎, ankle pitch/roll)이고 mirror sign이 모두 +1이라 대칭이면 차이 평균이 0. 가중치 0.5, dt 적용.
  - `simulator/m3_env.py`: 상태 `symmetry_ema`(n×6) 추가(reset과 snapshot 포함). `tools/m3_e2e.py`: v6 reward 키에 `symmetry` 추가.
  - `configs/m3_e2e_v6.json`, `configs/m3_e2e_v6_smoke.json`: `symmetry` 0.5, `mirror_weight` 0.1→0.5.
  - 시작점을 v5 500k에서 scratch로 변경(v5 500k는 이미 feetΔx +1.8 cm이고 종종걸음 습관이 있음).
  - 검증(v6 환경, 0.20 m/s rollout, 1초 EMA 기준 L-R 평균):
    - v5 500k: hip yaw +13.2°, hip roll -6.7°, hip pitch +8.7°, knee +3.5°, ankle pitch -11.5°, ankle roll +4.4°. symmetry 항목 -1.05/s.
    - v3 scratch best_walk_020: +3.0°, -3.6°, -0.4°, +3.4°, -3.5°, +1.3°. symmetry 항목 -0.13/s.
    - FK 자세 분석(`tools/posture_symmetry.py`)과 일치. smoke test 통과(scratch 시작, resume, `reward_symmetry` 로깅).
  - `tools/posture_symmetry.py` 추가(fingerprint 대상 아님).
- 요구사항 변경: 최소 0.35 m/s(사용자 전달, 원문 "최소 35m/s"를 0.35 m/s로 해석). 결정이 필요한 사항:
  1. "최소 0.35"의 조건: 시뮬 nominal인지, 실기인지, 외란 프로필(weak_drive, low_voltage 등) 포함인지.
  2. 0.40 gate 기준: 포화 ≤ 20%를 유지할지(현재 0.40의 병목은 포화 27~35%).
  3. 필요한 속도 범위: 0.20을 gate에 계속 둘지.
  4. v6 진행 방식: walk_040을 다시 넣고 바로 학습할지, 0.35 상한으로 먼저 학습할지. 0.40 실현 가능성 분석(모터 포락선)을 병행할지.
  5. 0.40이 포락선을 넘는다면: 기구 변경 후보(H2/ANK-D), 기준 완화, 목표 하향 중 선택.
- 결정 반영(v6, 버전 번호 유지):
  - `tools/m3_e2e.py`: curriculum 단계에 선택 옵션 `gate_speeds` 추가. `gate_all_speeds`일 때 이 목록의 속도만 통과 판정에 쓰고, 나머지 학습 속도는 평가와 기록만 함. 검증 규칙: 학습 속도의 부분집합이고 0 제외, std 단계는 gate_speed를 포함해야 함.
  - `configs/m3_e2e_v6.json`, `configs/m3_e2e_v6_smoke.json` curriculum(속도 / gate):
    - walk_020: 0.2 / 0.2
    - walk_035: 0.2, 0.25, 0.3, 0.35×3 / 0.25, 0.3, 0.35
    - walk_040: 0.2, 0.25, 0.3, 0.35×2, 0.4×2 / 0.25~0.4
    - stop_restart: 0, 0.2, 0.25, 0.3, 0.35×2, 0.4 / cycle 0.35 + 0.25~0.4
    - robust: 같은 속도, 10개 프로필 / cycle 0.35 + 0.25~0.4
  - smoke test 통과: gate 표시와 판정에서 0.20 제외, 0.20 평가는 command_summary에 기록, walk_035→walk_040 진급, 잘못된 gate_speeds 거부.
  - 참고(네이티브 모터 모델 `sensor_plant.cpp`): "포화"는 PD 요구 토크(raw)가 허용 토크(속도에 따른 토크-속도 곡선, 정지 hold, 역방향 brake)를 넘은 서브스텝의 비율임. 즉 물리적으로 필요한 토크라기보다 정책이 목표 각도를 공격적으로 주는 정도에도 좌우됨.
- 0.40 실현 가능성 1차 분석(`tools/saturation_regimes.py`. 1 seed, 2 env, 10 s rollout이라 대략적인 지표임). 대상: v5 3M(walk_040 학습)의 0.40과 0.35, v5 500k의 0.35.
  - 포화는 대부분 지지 중에 발생(85~100%). 예외는 왼쪽 hip pitch로 swing이 약 70%.
  - 정지 hold 한계에서의 포화는 0~2%뿐임. **정지 토크(체중 지지)는 충분함.**
  - 대부분 토크-속도 곡선 구간(drive)에서 발생. 무릎 |dq| p95가 0.40에서 5.6 rad/s이고, 그 속도에서 허용 토크는 hold의 29%뿐임(0.35/v5 500k: 4.7 rad/s, 43%). 즉 높은 cadence로 지지 중 무릎을 빠르게 굽혔다 펴는 걸음이 토크-속도 한계에 걸림.
  - 오른쪽 hip roll의 demand/cap이 0.40에서 4.4, 0.35에서 3.4로 큼. 좌우 비대칭 자세(오른쪽 hip roll +10°)를 유지하느라 생기는 포화로 보임.
  - ankle pitch 포화는 92~100%가 제동(brake) 구간, 즉 착지 충격 흡수 중.
  - 허리(torso_yaw) 포화 15~27%는 지지 중 drive 구간. 빠른 다리 휘두름으로 생기는 yaw 반작용을 상쇄하는 중으로 보임.
  - |tau| RMS는 hold의 0.5~0.7배로, 평균 토크 사용률이 높은 편임.
  - 결론: 0.40 포화는 걸음 방식(cadence, 무릎 속도, 비대칭, 착지)에서 오는 부분이 커서, 아직 물리적 한계라고 볼 근거는 없음. v6가 겨냥하는 개선 방향과 일치함. 확정 판단은 v6의 walk_040 결과, 필요하면 궤적 최적화로 할 것.
- PROGRESS.md 정리(사용자 요청): "현재 상태"를 최신 스냅샷으로 재작성. "확정된 결정", "Run 요약", "분석 도구" 섹션 추가. 조각난 표를 병합하고, 로그의 "현재 상태 참고" 참조를 자체 설명으로 교체. 정리 전 원본은 세션 임시 폴더에 보관함.
- v6 scratch 8M 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료를 모니터링 중.
- v6 scratch 8M 결과 분석: 실패(제자리 서기). 보상 항목별 초당 값을 v4 scratch와 비교함(update 101 기준):
  - `alternating_step`: v4 +0.34, v6 **0**. tracking: v4 +0.76, v6 +0.03. v6는 이후로도 착지 보상을 전혀 받지 못함.
  - update 301: v6 `stall` -0.34, `upright` +0.10, `saturation` -0.52, `termination` 0(넘어지지 않음), 합계 -0.84/s. 서 있는 것이 국소 최적임.
  - `cadence`/`symmetry` 항목은 |값| < 0.02/s로 원인이 아님.
  - 원인: v5의 보폭 기준 착지 보상. 제곱 credit이라 초반의 짧은 걸음에 보상이 거의 없음. v3/v4는 `min(swing/0.35s, 1)`이라 발을 떼기만 해도 보상을 받아 걷기를 발견했음. v5에서 이 보상은 걷는 정책에서 fine-tune할 때만 써봤고(그때도 보폭은 오히려 줄었음), scratch는 이번이 처음.
  - 수정 후보:
    - (a) 착지 보상을 v3/v4의 swing 시간 기준으로 되돌림. cadence 억제는 v6의 `cadence` 비용과 `gait_activity` 유지가 담당함.
    - (b) 그 상태로 1.5M 정도의 짧은 pilot을 먼저 돌려, 착지 보상이 나타나는지(v4는 update 100 무렵) 확인한 뒤 본 학습.
- v7 구현(원본은 `myeongyul_runs/code_snapshot_before_v7/`에 백업. 이 수정으로 v6 run은 resume 불가):
  - `simulator/reward.py` `reward_version: 7` = v6 + 착지 보상을 swing 시간 기준(`min(air/0.35 s, 1)`)으로 복원. v5/v6의 보폭 제곱 credit은 v7에서 사용하지 않음. cadence 비용, gait_activity 유지, EMA 속도 판정, 과속 벌점, symmetry는 v6 그대로.
  - `configs/m3_e2e_v7.json`, `configs/m3_e2e_v7_smoke.json` = v6 + `reward_version` 7, `alternating_step` 0.8→0.5(v3/v4 값). curriculum, gate_speeds, mirror_weight 0.5, symmetry 0.5, cadence 0.5는 v6와 동일.
  - `tools/m3_e2e.py`: version 7 허용.
  - 검증(v5 500k 정책, 0.35 rollout): 착지당 credit(가중치 제외)이 v4 0.376, v7 0.374, v6 0.512. v7이 v4와 같은 swing 시간 기준으로 계산됨. smoke test 통과(scratch, resume).
  - 버전 번호를 올린 이유: v6로 실제 학습한 run(`m3_e2e_v6`)이 있어서, 같은 이름으로 내용을 바꾸면 재현성이 깨짐.
- v7 시험 학습 1.5M(사용자 실행) 결과: 실패. 착지 보상 `reward_alternating_step`이 300 update 내내 0(v4는 update 67부터 > 0.1/s). 1.5M 평가에서 0.20은 20초 서 있기(속도 0), 0.35는 2.3초 만에 넘어짐.
  - v6 진단 정정: 보폭 제곱 credit을 되돌려도 같은 결과이므로, 그것만이 원인은 아님.
  - 단서: 착지가 나타나기 전부터 tracking이 v4보다 낮음(update 20: v4 +0.11, v7 +0.06; update 50: +0.14 vs +0.02; update 100: +0.73 vs +0.02). v4에서는 넘어지기 직전에 앞으로 몸을 내미는 동작이 progress/tracking을 받아 걷기 발견의 단서가 됐음.
  - 원인 후보(v4 이후 바뀐 것):
    - (1) v5 과속 벌점: 시작 후 약 1초의 명령 ramp 동안 명령이 거의 0이라, 앞으로 내미는 동작이 "과속"이 되어 quality가 0이 됨. v4에서는 이 벌점이 버그로 작동하지 않았음.
    - (2) v6 EMA τ 0.6 s 속도 판정: 0.7초 만에 넘어지는 초반 에피소드에서는 평균 속도가 충분히 오르지 않음.
    - (3) mirror_weight 0.5: 초반 탐색을 제약할 수 있음.
    - cadence와 symmetry는 착지가 없어서 0이므로 원인이 아님.
  - 제안: 500k(100 update) 짧은 ablation으로 원인을 특정(v4는 update 67에 착지 보상 등장). 후보: (A) mirror_weight 0.1(config만 변경), (B) 과속 벌점을 명령 ramp가 끝난 뒤에만 적용, (C) 속도 판정을 0.1 s 평활로 되돌림. (B)와 (C)는 config 옵션화가 필요해 코드 변경이 들어감.
- ablation 준비와 실행(Claude 직접 실행, 사용자 승인):
  - 코드: `reward_options` 추가(원본은 `myeongyul_runs/code_snapshot_before_v7_options/`). `speed_judge`는 `"ema"`(기본) 또는 `"smoothed"`(0.1 s), `overshoot_after_ramp`(기본 false)는 명령 ramp가 목표에 도달한 뒤에만 과속 벌점을 적용함. 옵션을 지정하지 않으면 v7과 동일하게 동작함. v6 이상에서만 허용.
  - rollout 검증(v5 500k 정책, 0.20, 첫 0.96 s ramp 구간 합계): tracking이 기본 0.77, `speed_judge=smoothed` 3.07(4배). 즉 EMA 판정이 초반 보상을 크게 깎음. `overshoot_after_ramp` 단독은 차이 없음(EMA가 늦게 올라와 ramp 중 과속 판정이 나지 않음). 그래서 smoothed와 함께 쓸 때만 의미가 있음.
  - 실험(각 750k, 같은 seed, scratch, work는 세션 임시 폴더): A = mirror_weight 0.1, C = speed_judge smoothed, CB = smoothed + overshoot_after_ramp. 기준선은 v7 pilot(300 update 동안 착지 보상 0)과 v4(update 67에 등장).
- ablation 결과(각 750k, 같은 seed). `reward_alternating_step` > 0.1/s가 처음 나온 update와 update 150의 tracking:

  | 실험 | 착지 보상 등장 | tracking @150 |
  |---|---|---|
  | v4(기준) | 67 | +0.97 |
  | v7 pilot | 없음 | +0.01 |
  | A mirror_weight 0.1 | 없음 | +0.01 |
  | C speed_judge smoothed | 90 | +1.01 |
  | CB smoothed + overshoot_after_ramp | **64** | +0.91 |

  - 결론: EMA τ 0.6 s 판정이 주원인(초반 tracking/quality를 억눌러 앞으로 내미는 동작이 보상을 못 받음). ramp 중 과속 벌점이 부원인(C는 90, CB는 64). mirror loss는 무관.
  - 결정: `configs/m3_e2e_v7.json`과 `configs/m3_e2e_v7_smoke.json`에 `reward_options = {"speed_judge": "smoothed", "overshoot_after_ramp": true}` 반영(CB와 동일한 config). reward_version은 7 유지(코드 변경 없음). `m3_e2e_v7` pilot은 옵션 이전 config로 돌았고, 그 config는 run의 `M3_E2E/config.json`에 보존됨.
  - EMA 판정을 넣었던 이유(한 걸음 안의 속도 변동 벌점)는 v6 검증에서 효과가 작다고 이미 확인됨(0.1 s 평활 표준편차 0.004~0.008 m/s).
- v7 본 학습 시작(사용자 실행, `m3_e2e_v7_main`, 8M). Claude가 update 150에서 걷기 발견 여부를 확인한 뒤 종료까지 모니터링함.
- v7 본 학습 1차 확인(update 150): 착지 보상이 update 64에 등장해 ablation CB와 동일함(150에서 +0.34/s, tracking +0.91). 걷기 발견 단계는 정상 통과. 종료까지 계속 모니터링함.
- v7 본 학습 8M 완료 후 분석:
  - 0.20 gate 통과: 5.0M 5/8, 6.5M 5/8, 6.75M 6/8, 7.0M 8/8 → walk_035 진급. 3~6M의 실패는 대부분 geometry(3M/4M은 8개 trial 모두 geometry 실패이고, 일부는 횡이탈). 다리 사이 최소 간격이 약 0 mm이고 일부 충돌(hit 7~11).
  - 7M 0.20(`tools/gait_metrics.py`): 0.199 m/s, cadence 3.31/s, 보폭 6.0 cm(0.27L), 걸음시간 CV 6.3%, 좌우 비대칭 11.3%, 흔들림 1.1 cm, 양발지지 15%.
  - 대칭(`tools/posture_symmetry.py`): 7M feetΔx +0.17 cm, L/R off 3.6/3.2 cm, hip roll L/R +5.0/+6.0°, ankle roll -5.4/-5.2°. 대칭은 회복했지만 두 다리를 모두 모은 좁은 stance임(v5는 feetΔx +1.55, 6.7/3.6 cm).
  - walk_035(7.25~8M): 0.20/0.25/0.30/0.35 명령에 실제 0.223/0.234/0.245/0.254. 횡이탈 최대 72~97 cm, 진행 방향 평균 -7~-10°, 포화 22%, 충격 2.0~2.2 BW. 8M 0.35의 골반 yaw -8.4°.
- 결정(사용자): B안(v8), walk_020부터 시작. v8 구현(원본은 `myeongyul_runs/code_snapshot_before_v8/`. 이 수정으로 v7 run들은 resume 불가):
  - `simulator/reward.py` `reward_version: 8` = v7 +
    - 새 reward 항목 `stance` = `-(narrow + tight)`. `narrow = clip((0.08 - 좌우 발 간격)/0.03, 0, 1)`이고, 간격은 로봇 좌측축(root yaw) 기준이며 기준 자세는 10.5 cm. `tight = clip((0.004 - f[80])/0.004, 0, 1)`이고, f[80]은 25개 자기충돌 간격 센서의 스텝 내 최솟값(gate 기준 ≥ -0.05 mm). 가중치 1.0, dt 적용.
    - `path`/`heading` 벌점 상한을 3에서 10으로 올림(path 30 cm → 1 m, heading 1.05 rad → 3.5 rad까지 계속 증가). v1 reward 함수는 변경하지 않음.
  - `tools/m3_e2e.py`: version 8과 reward 키 `stance` 허용.
  - `configs/m3_e2e_v8.json`, `configs/m3_e2e_v8_smoke.json` = v7 + `reward_version` 8, `stance` 1.0. reward_options(smoothed, overshoot_after_ramp)는 유지.
  - 검증(0.20 rollout):
    - v7 7M: 발 간격 평균 7.0 cm(최소 6.4), 간격 < 4 mm인 시간 24%, `stance` -0.41/s.
    - v5 500k: 10.8 cm, 0%, 0.
    - v7 8M(0.35, 최대 이탈 72 cm)에서 |x| > 30 cm 구간의 path 항목: v7 -1.05/s(상한), v8 -2.02/s.
    - smoke test 통과(`--init` v7 best_walk_020, walk_020→walk_035 진급, `reward_stance` 로깅).
- v8 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 500k에서 중간 확인 후 종료까지 모니터링함.
- v8 중간 확인(500k): 0.20 gate가 250k와 500k에서 8/8(geometry 8/8, 횡이탈 최대 5 cm, 포화 4~6%, 충격 1.47~1.64, cadence 3.4/s, 보폭 5.9 cm)로 통과해 500k에 walk_035로 진급. 대칭은 feetΔx -0.02 cm로 유지. L/R off는 3.7/3.8 cm로 v7(3.6/3.2)보다 조금 넓어졌지만 기준 자세(5.25)보다는 좁음. 다리 사이 간격 margin 덕분에 geometry 실패는 사라짐. 아직 학습하지 않은 0.35 reference는 0.217 m/s, 충격 2.0~2.16 BW.
- v8 5M 완료 후 분석:
  - walk_035 평가(명령 0.20/0.25/0.30/0.35의 실제 속도 / 0.35 포화 / 0.35 충격):
    - 1.0M: 0.173/0.185/0.193/0.201, 15%, 1.85
    - 2.0M: 0.221/0.231/0.239/0.246, 23%, 1.92
    - 3.0M: 0.261/0.275/0.285/0.293, 25%, 2.13
    - 3.5M: 0.302/0.319/0.333/0.343, 34%, 2.46
    - 4.5M: 0.206/0.236/0.261/0.281, 18%, 1.84
    - 5.0M: 0.273/0.290/0.305/0.319, 30%, 2.11
  - 모든 평가에서 0/8. 횡이탈 최대 6~79 cm, 진행 방향 ±8° 안에서 진동함. cadence는 3.1~3.3/s로 고정되고 보폭만 6→11 cm로 변함. geometry는 거의 8/8.
  - 학습 중 goal별 실제 속도(goal_metrics.csv): update 700에서 0.288/0.300/0.310/0.310, update 1000에서 0.253/0.268/0.282/0.293. 0.20 goal의 평균 보상이 음수(-0.04)까지 떨어져도 한 속도로 걸음.
  - 0.35 포화 원인 비교(v8 5M vs v5 500k, `tools/saturation_regimes.py`):
    - hip pitch 포화: v8 L27/R29%(swing 67~77%, |dq| p95 5.1~5.2), v5 L11/R13%(|dq| p95 3.5~3.8).
    - 무릎: v8 L29%, |dq| p95 6.4에서 허용 토크 14%. v5 L18%, 4.7에서 43%.
- 사용자 관찰(v8 영상): (1) 직진하지 못하고 옆으로 샘, (2) 몸이 많이 흔들림, (3) 다리를 오므리고 걸음. 수치로 확인함(v8 4.5M 0.35 / v8 250k 0.20 / v5 500k 0.35):
  - 횡이탈 최대 29~32 / 4~5 / 4~6 cm, 진행 방향 -1.8~-2.4° / ≈0 / ≈0°.
  - 걸음당 몸의 좌우 흔들림 1.5 / 1.2 / 0.6 cm, tilt RMS 6.9 / 5.9 / 5.0°.
  - L/R off 4.6·4.0 / 3.5·3.6 / 6.7·3.1 cm(기준 자세 5.25). cadence 3.2 / 3.4 / 5.5/s.
  - 원인: (1) heading/path 가중치가 0.3/0.35로 약함. (2) 낮은 cadence로 단일 지지 시간이 길어져 좌우 흔들림 증가, 흔들림 벌점도 약함. (3) v8 stance 기준(발 간격 8 cm)이 기준 자세 10.5 cm보다 관대함.
- 사용자 우려: reward가 조잡해지는 것. 현재 항목 22개(v2 19개 + cadence/symmetry/stance), `simulator/reward.py`에 v2~v9 분기가 누적됨(247줄). v9는 새 항목 없이 기존 항목의 목표값과 가중치만 조정하기로 함. v9 결과를 본 뒤 정리를 제안할 예정.
- v9 구현(원본은 `myeongyul_runs/code_snapshot_before_v9/`. 이 수정으로 v8 run은 resume 불가). **reward 항목 목록은 v8과 동일함.**
  - `cadence`: 목표 cadence를 `gait_cadence_points`([[0.2,3.5],[0.35,5.0],[0.4,5.5]])로 명령 속도에 따라 선형 보간. 목표 주기 ±15% 밖이면 빠른 쪽과 느린 쪽 모두 선형 비용.
  - 착지 보상의 swing 기준 시간: 0.35 s 고정 대신 목표 주기의 60%.
  - `gait_activity` 유지 시간도 명령별 목표 주기를 따름.
  - `stance`: 발 간격 기준 8 cm → 9.5 cm.
  - `balance`: 기존 tilt²와 drop²에 `min((IMU roll 각속도/1.5 rad/s)², 4)`를 더함.
  - config(`configs/m3_e2e_v9.json`, `_smoke`): `lateral` 0.35→1.0, `path` 0.35→1.0, `heading` 0.3→1.0, `gait_cadence_points` 추가. `tools/m3_e2e.py`: version 9와 `gait_cadence_points` 검증.
  - 검증(rollout, v8 대비 v9):
    - IMU gyro[0]과 roll 변화율의 상관 -0.98~-1.00, pitch 변화율과는 0.05~0.34. gyro[0]이 roll 속도임을 확인.
    - cadence 항목이 기대값과 오차 0으로 일치. v8 5M(0.35, 착지 간격 0.31 s, 목표 0.20 s)은 착지당 -0.21, v5 500k(0.35, 0.18 s)는 -0.009, v8 250k(0.20, 0.30 s, 목표 0.286 s)는 0.
    - stance(v8 250k): -0.20 → -0.70/s. balance: -0.09~-0.15 → -0.5~-0.8/s.
    - smoke test 통과(`--init` v8 best_walk_020, walk_020→walk_035 진급).
- v9 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 500k에서 중간 확인 후 종료까지 모니터링함.
- v9 중간 확인(500k): 0.20 gate가 250k와 500k에서 8/8로 통과해 walk_035로 진급. 0.20 기준으로 흔들림 0.6 cm(v8 1.2), tilt RMS 4.3°(v8 5.9), cadence 3.9/s, 보폭 5.2 cm, 충격 1.45 BW, 포화 6%, 횡이탈 최대 7 cm, 진행 방향 +1.2°. 다리 간격은 L/R off 3.7/4.0 cm로 v8(3.5/3.6)보다 약간만 넓어짐(기준 자세 5.25).
- v9 5M 완료 후 분석. walk_035 평가(명령 0.20/0.25/0.30/0.35의 실제 속도, 0.35 포화, 0.35 충격):
  - 1.0M: 0.191/0.201/0.209/0.216, 16%, 1.66
  - 2.0M: 0.232/0.244/0.254/0.263, 24%, 1.72
  - 3.0M: 0.250/0.264/0.277/0.288, 27%, 1.68
  - 3.75M: 0.285/0.306/0.323/0.334, 54%, 1.84
  - 4.5M: 0.238/0.292/0.331/0.360, 40%, 1.91
  - 5.0M: 0.230/0.273/0.315/0.355, 37%, 1.79
  - 2.75M 이후 모든 속도에서 진행 방향 ±0.5°, 횡이탈 3~13 cm. cadence는 4.3~5.0/s로 이전 v7/v8(3.2)보다 높아졌지만 0.35 목표 5.0보다 약간 낮음(4.6~4.7).
  - 5M 관절별 포화: 0.35에서 hip pitch L37/R34, 무릎 L19/R20, hip yaw R13, ankle pitch R11, 허리 11. 0.20에서 무릎 18/20, hip pitch 14/9. 2M 0.35에서는 ankle pitch L24, 무릎 20, hip pitch 19/12였다가, 속도가 오르면서 hip pitch로 집중됨.
  - 걸음(`tools/gait_metrics.py`, 5M): 0.35는 cadence 4.71/s, 보폭 7.5 cm(0.34L), 흔들림 0.5 cm, tilt RMS 4.2°, 양발지지 14%. 0.20은 cadence 5.01/s, 보폭 4.6 cm, 흔들림 0.5 cm, tilt RMS 5.0°.
  - 자세(`tools/posture_symmetry.py`, 5M): 0.35는 feetΔx +0.14 cm, L/R off 5.1/4.9 cm, hip roll L/R +0.3/+0.4°. 0.20은 +0.10, 5.1/5.0 cm.
- 결정(사용자): cadence 목표 상향(config만 변경), v9 5M에서 walk_035부터 시작.
  - 처음 제안한 [[0.2,4.5],[0.35,5.5],[0.4,6.0]]은 ±15% 허용 범위 때문에 0.35 하한이 4.78/s가 됨. v9 5M 정책(0.35에서 4.67/s)이 받는 비용이 착지당 -0.036으로 거의 없음(rollout 측정).
  - 그래서 하한이 약 5.2/s가 되도록 **[[0.2,4.5],[0.35,6.0],[0.4,6.5]]**로 정함. 0.35 허용 범위 5.2~6.9/s는 0.35를 통과한 v5(5.5/s)를 포함하고, 같은 정책의 비용은 착지당 -0.121. 0.20은 하한 3.9/s로, 현재 정책의 5.0/s는 범위 안(비용 -0.008).
  - 새 config `configs/m3_e2e_v9b.json`(+`_smoke`): v9와 `gait_cadence_points`만 다름. reward 코드를 바꾸지 않아 v9 run은 여전히 resume 가능.
  - smoke test 통과(`--init` v9 latest.pt, walk_035에서 시작).
- v9b 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v9b 4M 완료 후 분석:
  - walk_035 평가 추이(명령 0.20/0.25/0.30/0.35의 실제 속도 / 통과, 0.35 포화, 0.35 cadence):
    - 250k: 0.214/7, 0.262/5, 0.311/0, 0.348/0, 27%, 4.9
    - 1.0M: 0.217/1, 0.267/0, 0.313/0, 0.353/0, 33%, 5.4
    - 2.0M: 0.213/0, 0.262/1, 0.311/0, 0.354/0, 29%, 5.8
    - 3.0M: 0.210/0, 0.259/0, 0.305/0, 0.347/0, 27%, 5.9
    - 3.75M: 0.210/0, 0.261/1, 0.309/8, 0.352/0, 28%, 6.1
    - 4.0M: 0.209/0, 0.261/0, 0.308/8, 0.352/0, 30%, 6.1
  - 모든 평가에서 횡이탈 ≤ 7 cm, |course| ≤ 0.2°, 충격 1.41~1.88. 0.20/0.25 포화 20~23%(무릎 20~22, ankle pitch 17).
  - 걸음(4M 0.35): cadence 6.16/s, 보폭 5.7 cm(0.26L), 흔들림 0.2 cm, tilt RMS 4.9°, 좌우 비대칭 3.0%. 자세: feetΔx +0.27 cm, L/R off 5.2/4.6 cm.
  - 포화 원인(`tools/saturation_regimes.py`, 4M 0.35): 왼쪽 hip pitch 29.9%(swing 67%, drive 73% / brake 26%), demand/cap 1.18, |tau| RMS / hold 0.69, |dq| p95 4.13에서 허용 토크 1.00. 무릎 16%(지지 100%, demand/cap 1.9).
- 사용자 피드백(v9b 영상): "여전히 종종걸음이라 흔들림이 크고 불안정해 보임, 보폭을 늘릴 수 없는지". 그리고 "0.20 → 0.35로 바로 가지 말고 0.25 → 0.30 → 0.35로 점진적으로" 제안.
  - 보폭 관련 데이터(0.35, 각 run의 정책): v8 cadence 3.2/s·보폭 11 cm → 포화 30~34%, v9 4.7/s·7.5 cm → 37%, v5 5.5/s·6.3 cm → 18%(통과), v9b 6.1/s·5.7 cm → 27~31%. 0.20에서는 v7/v8이 3.3/s·6 cm로 포화 6~8%였으므로 긴 보폭이 문제없음. 0.35의 긴 보폭은 지금까지 포화 기준을 넘었지만, run마다 reward 차이가 섞여 있어 물리적 불가능이라고 단정할 수 없음. 그래서 포화 가중치를 강하게 둔 상태로 긴 보폭(v9d)을 직접 시험하기로 함.
  - 수치상 흔들림(v9b 0.35): 걸음당 좌우 흔들림 0.2 cm, tilt RMS 4.9°. 좌우 흔들림은 작음. 영상에서 보이는 불안정감은 초당 6걸음의 빠른 상하·기울기 진동일 가능성이 있음(tilt RMS는 v9 4.2°에서 4.9°로 약간 증가).
  - 점진 curriculum: walk_025(0.2, 0.25×2 / gate 0.25), walk_030(0.2, 0.25, 0.3×2 / gate 0.25, 0.3), walk_035(0.2, 0.25, 0.3, 0.35×2 / gate 0.25~0.35)를 추가함. config만 변경했고 코드는 단계 수와 무관하게 동작함. smoke test에서 walk_025 시작, 0.25 gate 평가를 확인.
  - 새 config `configs/m3_e2e_v9c.json`, `configs/m3_e2e_v9d.json`(+`_smoke`). reward 코드는 바꾸지 않아 v9/v9b run도 resume 가능.
- v9d 학습 시작(사용자가 v9d를 먼저 선택, 커맨드는 "다음 작업" 참고). Claude가 종료까지 모니터링함. v9c는 v9d 결과를 본 뒤 결정.
- v9d 5M 완료 후 분석. 평가 추이(명령 0.20/0.25/0.30/0.35의 실제 속도 / 통과, 0.35 포화):
  - 1.0M: 0.210/8, 0.245/8, –, 0.290/0, 12%(walk_025)
  - 1.25M: 0.214/8, 0.265/8, 0.295/8, 0.318/0, 14%(walk_030 진입)
  - 2.0M: 0.204/8, 0.252/8, 0.291/8, 0.328/0, 10%
  - 2.75M: 0.212/8, 0.263/8, 0.303/8, 0.341/8, 15%(walk_035 전체 통과)
  - 3.0M: 0.204/8, 0.254/8, 0.300/8, 0.341/8, 14% → walk_040
  - 5.0M: 0.213/7, 0.260/8, 0.304/8, 0.343/6, 17%. 0.40은 0.376/0(포화 19%, 충격 1.81).
  - 0.35 관절별 포화(2.75M): hip pitch L15/R12, 무릎 10/13, ankle pitch 8/7, 허리 5. 0.40(5M): hip pitch 17/16, 무릎 19/16.
  - 걸음(`tools/gait_metrics.py`): 0.20(2.75M) cadence 4.36/s·보폭 4.9 cm, 0.35(2.75M) 4.14/s·8.2 cm, 0.40(5M) 4.15/s·9.1 cm. 흔들림 0.7 cm, tilt RMS 4.1~5.1°, 걸음시간 CV 2.4~4.3%.
  - best_walk_035 정책 0.35 영상 렌더링: `myeongyul_runs/m3_e2e_v9d/eval_best_walk_035_at_035/`(재평가 8/8).
- 사용자 피드백(v9d 영상): "아직 다리를 어색하게 오므리는 종종걸음이 유지됨. 이것도 해결해야 함." FK로 측정함(`tools/leg_posture.py` 추가, fingerprint 대상 아님). 기준 자세 / v9d 0.35·0.40 / v5 0.35:
  - 평균 무릎 굽힘 30° / **53~54°** / 32°.
  - 발끝 각도(+바깥, -안쪽) 0 / **-8~-12°(안짱)** / L+20·R-6.
  - swing 중 발 높이 – / **1.0~1.7 cm** / 1.5 cm.
  - 발 간격 10.5 / 8.6~9.7 / 10.4 cm.
  - 해석: 무릎을 깊게 굽힌 쪼그린 자세, 안짱 발끝, 낮은 발 들기가 겹쳐 "오므린 종종걸음"으로 보임. reward에 무릎 굽힘과 발끝 방향을 보는 항목이 없었고, clearance는 2.5 cm 기준·가중치 0.15로 약했음.
- v10 구현(원본은 `myeongyul_runs/code_snapshot_before_v10/`. 이 수정으로 v9 계열 run은 resume 불가). **reward 항목 수는 그대로(22개)이고, 기존 `stance`와 `clearance`의 범위만 넓힘.**
  - `stance` = narrow + tight + **toe** + **crouch**. narrow 기준 9.5 → 10 cm. toe = 좌우 평균 `clip((|hip yaw| - 0.07 rad)/0.15, 0, 1)`(hip yaw 0.2 rad ≈ 발끝 11.5°로 FK 확인, mirror sign +1이라 + = 바깥). crouch = 접지한 다리의 `clip((knee - 0.70 rad)/0.35, 0, 1)` 평균(40° 초과부터 벌점, 기준 자세 30°). swing 무릎은 보지 않음.
  - `clearance`: 기준 발 높이 2.5 → 4 cm. config 가중치 0.15 → 0.5.
  - `configs/m3_e2e_v10.json`(+`_smoke`) = v9d + `reward_version` 10, `clearance` 0.5. saturation 8, 긴 보폭 cadence 목표, 점진 curriculum은 v9d와 동일.
  - 검증(rollout): stance 항목(v9 → v10)이 v9d best_walk_035(지지 무릎 51°, hip yaw -9°)는 -0.17 → -1.47/s, v5 500k(지지 무릎 29°, 왼쪽 hip yaw +14°)는 0 → -0.52/s, v3ft best_walk_020(28°, +4°)는 0 → -0.08/s. 접지 중 발바닥 높이는 약 1 mm라 clearance가 지지 발을 벌하지 않음. smoke test 통과(walk_025 시작).
- v10 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v10 5M 완료 후 분석:
  - 평가 추이(명령 속도별 실제 속도 / 통과). 4.75M까지는 walk_030 단계라 0.30이 curriculum_gate이고 0.35는 reference:
    - 1.0M: 0.212/8, 0.252/8, 0.291/0, 0.328/0. 0.30·0.35 충격 1.9~2.1.
    - 2.5M: 0.211/8, 0.255/8, 0.297/3, 0.334/0
    - 3.25M: 0.213/8, 0.255/8, 0.295/8, 0.331/0
    - 4.5M: 0.209/8, 0.254/8, 0.294/7, 0.330/6
    - 4.75M: 0.208/8, 0.256/8, 0.297/6, 0.334/7(walk_030 2회 연속 통과 → walk_035)
    - 5.0M(walk_035): 0.207/0, 0.252/0, 0.294/0, 0.334/0. 모두 충격 실패(1.87, 1.94, 2.03, 2.00 BW).
  - 0.35 포화 13~17%, 횡이탈 ≤ 8 cm로 다른 기준은 여유 있음. 속도 0.330~0.335로 하한(0.33)에 가까움.
- 결정(사용자): B안. `configs/m3_e2e_v10b.json`(+`_smoke`) = v10 + `impact` 10→20. reward 코드는 변경하지 않아 v10 run은 resume 가능. config 검증 통과.
- v10b 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v10b 4M 완료 후 분석:
  - walk_035: 250k에 0.30 4/8, 0.35 0/8(충격 1.86) → 500k 전체 8/8(충격 1.65) → 750k 전체 8/8(충격 1.59~1.61) → walk_040 진급. 충격 가중치 20의 효과가 바로 나타남.
  - walk_040 평가(0.40 gate 속도 / 포화 / 충격): 1.0M 0.372/23%/1.64, 2.0M 0.381/22%/1.69, 3.25M 0.380/22%/1.77, 4.0M 0.383/28%/2.01. 실패: 2M 포화 8·속도 1, 3.25M 포화 8·속도 4, 4M 충격 8·포화 8.
  - 하위 속도는 1~3.25M 동안 대체로 유지(0.25/0.30/0.35 8/8이 많음)되다가 3.75M 이후 충격 증가로 퇴행. 0.20은 0.22~0.23으로 가끔 과속.
  - 자세(`tools/leg_posture.py`): 500k 0.35 간격 10.3 cm, 발끝 -1.4/-1.1°, 무릎 39°, clearance 1.3 cm. 2M 0.40 간격 10.1 cm, 무릎 38.5°.
- 저장소 정리(사용자 요청, Claude):
  - `README.md` 전면 개편: 팀원 개발자용. 현재 상태 요약, 빠른 시작, 저장소 구조, 시스템 구성(관측·행동·PPO·curriculum·gate), reward v10 항목과 버전 이력, run 디렉터리 구조, 체크포인트 공유 방법, 분석 도구, 개발 규칙, 레거시 경로, 무결성 기록. 상단에 "개인 실험용 저장소" 안내 한 줄(사용자 요청).
  - `.gitignore` 재작성: `/myeongyul_runs/`, 131 MB STEP(GitHub 100 MB 한도 초과), Python 캐시, 네이티브 빌드 산출물(.dll/.so/.dylib/.lib/.o, CMake 파일; 메시 `.obj`는 제외하지 않음), TensorBoard, OS/에디터 파일(`.vscode/`는 로컬 절대 경로를 담고 있어 제외). 임시 git으로 시뮬레이션해서 manifest 파일 중 제외되는 것은 STEP 하나뿐임을 확인. 올라갈 용량은 약 338 MB(연구 체크포인트 .pt 41개가 212 MB)이고 10 MB 초과 파일은 없음.
  - 삭제: `__pycache__` 5개(tools, simulator, research/Part6_3_1 scripts), 루트 `.DS_Store`. 모두 manifest에 없고 재생성 가능.
  - 무결성 기록(`MANIFEST_SHA256.csv`, `M3_E2E_SHA256SUMS.txt`)은 과거 시점 기록이라 갱신하지 않음. check_release는 README.md, .gitignore, tools/focus_eval.py, tools/native_build.py, tools/run.py에서 차이가 남(의도된 변경).
  - `myeongyul_runs/` 정리는 사용자 확인 대기(실패 run, 대체된 갈래, 과거 기준 run).
- 0.40 공략 방향(사용자 승인). 근거로 포화 원인을 분류함(`tools/saturation_regimes.py`, v10b best_walk_035의 0.35 vs best_walk_040의 0.40):
  - hip pitch 포화 L11.7/R10.6% → L26.8/R23.4%. |dq| p95 4.1 → 4.9 rad/s이고 그 속도에서도 허용 토크는 hold의 100%(속도 한계 아님), |tau| RMS/hold 0.60 → 0.66. swing 비중 54~65%. 즉 swing 중 **토크 한계**.
  - cadence는 0.35와 0.40 모두 4.4~4.5/s로 같고 보폭만 7.6 → 8.8 cm로 늘었음.
  - torso_yaw 포화가 0.40에서 15.6%로 새로 생김(지지 중 drive, |dq| p95 2.9 rad/s에서 허용 토크 54%로 속도 한계).
  - 가설(단순 진자 모델): 같은 속도에서 swing 최고 각속도는 cadence와 무관하고, 최고 가속도(토크)는 cadence에 비례함. 따라서 cadence를 낮추면 hip pitch 토크가 줄 수 있음. 다만 지금까지 결과는 다른 요인과 섞여 있으므로 비교 실험으로 확인하기로 함.
- 0.40 cadence 비교 실험 결과(Claude 직접 실행, 각 1.5M, v10b best_walk_040에서 walk_040 시작, `gait_cadence_points`의 0.40 값만 다름). 1.5M 기준:

  | 실험 | 0.40 목표(밴드) | 0.40 실제 cadence / 보폭 | 0.40 속도 / 통과 | 0.40 포화 | 0.40 충격 | 0.35 통과 |
  |---|---|---|---|---|---|---|
  | cad36 | 3.6 (3.1~4.1) | 4.4 / 8.9 cm | 0.386 / 0 | 26% | 1.81 | 1/8 |
  | cad45 | 4.5 (3.8~5.2) | 4.4 / 8.7 cm | 0.385 / 0 | 25% | 1.81 | 5/8 |
  | cad55 | 5.5 (4.7~6.3) | 4.5 / 8.6 cm | 0.384 / 0 | 25% | 1.83 | 0/8 |

  - 전 구간(250k~1.5M)에서도 세 실험 모두 0.40 cadence 4.3~4.5/s, 포화 22~28%로 차이 없음. 정책이 cadence 목표에 반응하지 않음.
  - 원인: 현재 cadence 비용이 약함. 예: 목표 3.6에서 4.4/s의 비용은 착지당 약 0.04 × 가중치 0.5, 목표 5.5에서는 약 0.10 × 0.5. 다른 보상이 정하는 선호 cadence(약 4.4/s)를 바꾸기에 부족함.
  - 공통 관찰: 0.40 속도는 0.38~0.386으로 하한(0.38)을 넘는 경우가 많아짐. 실패는 포화 22~28%가 주원인이고, 후반 충격이 1.8 근처까지 상승. 1.5M 동안 하위 속도(특히 0.20 과속, 0.35 충격·포화)가 퇴행하는 경향.
- 2차 비교 실험 A/B/C 시작(사용자 승인). A = saturation 15, B = cadence 가중치 3 + 0.40 목표 3.6, C = cadence 가중치 3 + 0.40 목표 5.5. 나머지는 v10b와 동일.
- 2차 비교 실험 결과(Claude 직접 실행, 각 1.5M, v10b best_walk_040에서 walk_040 시작). 기준선은 1차 cad45(0.40 포화 22~28%, 0/8):

  | 실험 | 변경 | 0.40 실제 cadence / 보폭 | 0.40 포화 | 0.40 통과(최고) | 0.40 속도 |
  |---|---|---|---|---|---|
  | A | saturation 15 | 4.2~4.3 / 8.7~9.1 cm | **16~20%** | **3/8 (1.0M)** | 0.376~0.381 |
  | B | cadence 가중치 3, 0.40 목표 3.6 | **4.1** / 9.1~9.5 cm | 22~26% | 0/8 | 0.380~0.387 |
  | C | cadence 가중치 3, 0.40 목표 5.5 | 4.2~4.5 / 8.5~8.7 cm | 21~25% | 0/8 | 0.379~0.381 |

  - A의 0.40 실패 원인: 0.75M 속도 8, 1.0M 포화 4·속도 2, 1.25M 속도 7, 1.5M 충격 8·속도 6. 포화 최대 15.9~20.7%로 기준선 근처. 속도 0.375~0.382로 하한 0.38 바로 아래. 포화 벌점 때문에 속도를 약간 양보하는 것으로 보임. 1.0M 0.40 관절별 포화: hip pitch L20/R17, ankle pitch R14, 무릎 R14, hip yaw 8~10, 허리 9(1차의 15.6%에서 감소).
  - A의 하위 속도: 0.25 대부분 8/8, 0.30 6~8/8, 0.35 1~8/8(변동), 0.20은 0.22 근처 과속.
  - B: cadence 가중치 3에서 cadence가 4.4 → 4.1/s로 실제로 낮아졌지만 포화는 그대로 → 단순 진자 가설("cadence를 낮추면 swing 토크 감소")은 이 범위에서 지지되지 않음.
  - C: 목표 5.5에도 cadence가 오르지 않음(정책이 높은 cadence를 거부).
- 결정(사용자): v10c 본 학습(tracking 상향 포함). `configs/m3_e2e_v10c.json`(+`_smoke`) = v10b + `saturation` 8→15, `tracking` 3.5→4.5, curriculum에 walk_0375(학습 0.2/0.25/0.3/0.35/0.375×2, gate 0.25/0.3/0.35/0.375) 추가해 총 8단계. reward 코드는 그대로라 v10b run은 resume 가능.
  - smoke test: `--stage walk_0375`로 0.375 gate 평가가 동작함. 진행 출력에는 0.375가 소수 둘째 자리 반올림으로 "0.38"로 표시됨(판정은 0.375 기준). `eval --speed` CLI 선택지에는 0.375가 없음(코드 수정 시 fingerprint가 바뀌므로 보류).
- v10c 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- 동료 피드백 점검(사용자 요청). 피드백 내용: (1) 짧게 돌린 거면 K210에서 넘어온 흔들림일 수 있으니 기존 M3 정책과 같은 seed로 비교, (2) traces에서 tilt RMS와 최댓값 확인, (3) M3 설정에서 좌우 mirror 손실이 꺼져 있는 것 같음.
  - 피드백은 레거시 M3 PPO 경로(`tools/run.py m3-train`, `tools/m3_ppo.py`) 기준으로 정확함. 그 경로는 K210 `pathB_5000k`에서 시작하고 `PPOConfig(mirror=False)`임(`docs/M3_PPO.md`에도 "mirror 손실 비활성화"로 명시).
  - 현행 E2E 경로(`tools/m3_e2e.py`)는 다름: (1) K210 가중치를 쓰지 않음(계보 `m3_e2e_v7_main` scratch → v8 → v9 → v9d → v10 → v10b). (2) `metrics.csv`에 `rms_tilt_deg`와 `max_tilt_deg`가 기록되고 gate 기준(≤ 12°, ≤ 20°)에 포함됨. `tools/gait_metrics.py`는 tilt RMS와 걸음당 흔들림을 출력하고, v9부터 `balance`에 IMU roll 각속도가 들어감. (3) mirror loss는 v2에서 0.1, v6부터 0.5이며, v6부터 좌우 관절각 차이에 `symmetry` 보상도 있음(v10b feetΔx 약 0.1~0.3 cm, 좌우 걸음 비대칭 0.6%).
  - 같은 seed 비교(0.35 m/s, seed 61003, 2 trial). 기존 M3 정책 기록은 `verification/m3_f3_metrics.csv`, `m3_d2_metrics.csv`이고, 기준이 같음(`results.py`: tilt_deg > 12 또는 tilt_max > 20이면 실패):
    - Phase 6-0 F3: RMS tilt 9.94/10.17°, 최대 13.03/13.98°
    - Phase 6-0 D2: 9.92/10.15°, 최대 12.58/13.82°
    - v10b best_walk_035: **3.63/3.60°, 최대 5.65/5.64°**(8 trial 평균 RMS 3.6°, 최대 5.68°)
- v10c 5M 완료 후 분석:
  - 단계: walk_035는 250k·500k 통과(500k 진급). walk_0375는 0.75M 3/8, 1.0M 8/8, 1.25M 4/8, 1.5M 3/8, 1.75M 8/8, 2.0M 8/8(진급). walk_040은 2.25M 2/8(충격 6 실패), 이후 0/8.
  - 0.40 gate(속도 / 포화 / 충격): 2.25M 0.383/19%/1.81, 2.5M 0.383/17%/1.84, 3.25M 0.377/18%/1.85(속도도 8 실패), 4.5M 0.384/17%/1.87, 5.0M 0.386/18%/1.93. 2.5M 이후 실패는 거의 충격만.
  - tracking 4.5의 효과: 0.40 속도가 v10b의 0.372~0.389에서 0.380~0.386으로 안정됨. 포화가 다시 늘지는 않음(16~19%).
  - 자세·걸음(`tools/leg_posture.py`, `tools/gait_metrics.py`): 2.0M 0.375는 간격 10.4 cm, 발끝 -3.6/-2.4°, 무릎 37.9°, clearance 1.1 cm, cadence 4.53/s, 보폭 8.1 cm. 2.25M 0.40은 간격 10.0 cm, 무릎 37.3°, cadence 4.45/s, 보폭 8.6 cm(0.39L).
- 결정(사용자): v10d. `configs/m3_e2e_v10d.json`(+`_smoke`) = v10c + `impact` 20→35. reward 코드는 그대로라 v10c run은 resume 가능. config 검증 통과.
- v10d 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함. README 6절에 영상 4종(latest/best/gate_latest/gate_best)의 의미 표를 추가함.
- v10d 4M 완료 후 분석: 위 "현재 상태" 참고. best_walk_040 정책의 0.40 영상을 렌더링해 재평가함(8/8). 재출발 실패 진단용 스크립트는 세션 임시 폴더(`check_restart.py`)에 있음.
- 문서 갱신(사용자 요청): README 1절(현재 상태: 0.40 통과, stop_restart 진행 중), 2절 커맨드(v10d 기준), 4절 curriculum(walk_0375 포함 8단계), 5절 reward 가중치(tracking 4.5, saturation 15, impact 35)와 버전 표(v10c, v10d), 7절 계보(→ v10c → v10d), 9절 예시. `docs/M3_E2E.md`에 v10b/v10c/v10d 요약 추가. AGENTS.md의 현재 구성은 이미 v10d.
- 결정(사용자): B안. `configs/m3_e2e_v10e.json`(+`_smoke`) = v10d + stop_restart `cycle_probability` 0.5 → 1.0. robust 단계는 0.5 유지. reward 코드는 그대로라 v10d run은 resume 가능. config 검증 통과.
- v10e 4M 완료 후 분석(사용자 실행): 위 "현재 상태" 참고. 학습 로그의 넘어짐 비율과 gate 결과가 다른 점에서 출발해, 학습 수준 행동 노이즈를 넣은 cycle 평가로 노이즈 의존을 확인함(노이즈 0: 0/8, 0.5배: 7/8, 재출발 후 1.0 s까지만 노이즈: 6/8).
- 결정(사용자): 재출발 노이즈 의존 해결 후보 A/B를 1M 시험 학습으로 비교(Claude 실행).
  - 코드: `rl/m3_ppo.py` `Actor(min_std)`와 config 키 `min_action_std`(기본 0.05 = 기존과 동일, 0.005~0.2 검증은 `tools/m3_e2e.py`). 백업 `myeongyul_runs/code_snapshot_before_v10f/`. fingerprint가 바뀌어 v10e 이전 run은 `--resume` 불가.
  - config: `configs/m3_e2e_v10f_mirror01.json`(v10e + `mirror_weight` 0.1), `configs/m3_e2e_v10f_std002.json`(v10e + `min_action_std` 0.02).
  - 실행:
    ```bash
    for n in mirror01 std002; do python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10f_$n" --config configs/m3_e2e_v10f_$n.json train --transitions 1000000 --init "$PWD/myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest.pt" --stage stop_restart --no-video; done
    ```
- v10f 시험 학습 결과: 위 "현재 상태" 참고. 1차 B(하한 0.02)가 실제 노이즈를 줄이지 못해 상한 옵션(`max_action_std`, 기본 0.7 = 기존과 동일)을 추가하고 `configs/m3_e2e_v10f_stdmax003.json`(min 0.01, max 0.03)으로 B′를 실행함:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10f_stdmax003" --config configs/m3_e2e_v10f_stdmax003.json train --transitions 1000000 --init "$PWD/myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest.pt" --stage stop_restart --no-video
  ```
  트레이스 비교로 원인을 "정지 중 완전 정지 + 첫 발을 떼지 못함"으로 수정함.
- 결정(사용자): 첫발 신호 입력으로 진행. 구현(백업 `myeongyul_runs/code_snapshot_before_v10g/`):
  - `simulator/m3_env.py`: config `lead_cue`가 true이면 actor 관측 7번(이전에는 항상 0, mirror 부호 -1이라 좌우 반전 시 신호도 반전됨)에 `0.4 × lead × lead_pending`을 넣음. `lead`는 리셋 때 무작위 ±1(+1 왼발), 정지(standing) 중 `lead_pending`이 다시 켜지고 첫걸음 후 두 발이 모두 닿으면 꺼지며 `lead`가 반전됨. 상태 3개(`lead`, `lead_pending`, `first_swing`)는 snapshot에 포함. `lead_cue`가 없으면 난수 추출과 관측이 기존과 같음.
  - `simulator/reward.py`: 첫걸음(재출발 후 첫 single support부터 두 발 착지까지)의 `single_support` 보상에 신호 발이면 +1, 반대 발이면 -1을 곱함. 항목 수 그대로.
  - `tools/m3_e2e.py`: `lead_cue` 검증(boolean, reward_version ≥ 2). 신호 없는 체크포인트에서 `--init`하면 actor/critic 첫 층의 관측 7번 가중치를 0으로 시작함(입력이 항상 0이라 학습된 적 없는 무작위 초기값이었음).
  - config: `configs/m3_e2e_v10g.json`(+`_smoke`) = v10e + `lead_cue: true`.
  - 검증(v10e 4M 정책 + 학습 노이즈, cycle 0.35, 8 env × 24 s, 스크립트 세션 임시 폴더 `check_lead.py`): 0번 발이 왼발(발 간격 +10.3~10.7 cm), 관측 7번 = `0.4 × lead × pending` 매 스텝 일치, 첫걸음 후 신호 꺼짐과 재출발마다 교대(예: env 1 +1 → -1 → +1), 반대 발 첫걸음에서 `single_support` 음수(47 스텝). smoke 학습(`--init`, stop_restart, 2000 transitions)에서 관측 7번 가중치가 0에서 시작해 학습됨.
- v10g 3M 완료 후 분석(사용자 실행, Claude 모니터링): 위 "현재 상태" 참고. 추가 진단으로 v10e 4M 정책의 액추에이터 프로필 결정적 cycle 평가(56 trial 통과 0)와 정지 자세·처음 출발 자세 비교를 함. 스크립트: 세션 임시 폴더 `cue_follow.py`, `v10g_table.py`.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10e" --config configs/m3_e2e_v10e.json eval --actor myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest_actor.jit --speed 0.35 --mode cycle --profiles delay,bias,backlash,mount,friction,weak_drive,low_voltage --output <출력 폴더>
  ```
- 결정(사용자): 정지 자세를 출발 자세로 맞추는 방향(v10h). 구현(백업 `myeongyul_runs/code_snapshot_before_v10h/`):
  - `simulator/reward.py`(v8+ stance 블록): `reward_options.stand_home_weight`가 0이 아니면 정지 중 `weight × mean_j clip((|q_j - home_j| - 0.05)/0.20, 0, 1)`를 stance 비용에 더함. 기본 0이라 기존 config는 동작이 같음.
  - `tools/m3_e2e.py`: `stand_home_weight` 검증(0~10, reward_version ≥ 8).
  - config: `configs/m3_e2e_v10h.json`(+`_smoke`) = v10e + `stand_home_weight` 4.0. `lead_cue`는 끔.
  - 검증(v10e 4M 결정적 정책, cycle 0.35, seed 61003, 4 env, 스크립트 세션 임시 폴더 `check_home.py`): 추가 비용이 걷기(1~6 s)와 감속(6~7.34 s) 중에는 0, 정지(7.44~10 s) 중에는 스텝당 -0.032(가중치·dt 포함). 기존 정지 중 stance 비용 -0.030의 약 2배가 됨. 정지 1회(약 2.6 s)당 약 -4.1. 정지 자세의 home 편차: hip pitch 15/19°, 무릎 22/22°, hip yaw 6/9°, ankle pitch 7/4°. 가중치 2.0(정지 1회당 약 -2)은 v10g처럼 신호가 약할 수 있어 4.0으로 정함. smoke 학습(`--init`, stop_restart) 통과.
- v10h 3M 완료 후 분석(사용자 실행, Claude 모니터링): 위 "현재 상태" 참고. 정지 자세 측정 스크립트: 세션 임시 폴더 `stand_pose.py`(gate trace의 9.9 s 관절각 - home).
- 결정(사용자): v10i. 구현(백업 `myeongyul_runs/code_snapshot_before_v10i/`): `simulator/reward.py`의 home 비용 상한을 `reward_options.stand_home_cap`(기본 1.0 = v10h, 1~10 검증은 `tools/m3_e2e.py`)으로 바꿈. `configs/m3_e2e_v10i.json`(+`_smoke`) = v10h + `stand_home_cap` 4.0.
  - 검증(v10h best_stop_restart 결정적 정책, cycle 0.35, seed 61003, 4 env, 세션 임시 폴더 `check_home_i.py`): 걷기·감속 중 추가 비용 0, 정지 중 v10e 대비 추가 비용이 스텝당 v10h -0.038 → v10i -0.049(상한을 넘은 무릎·hip pitch가 반영됨). smoke 학습(`--init`, stop_restart) 통과.
- 정지 자세 오므림 점검(사용자 요청): 위 "현재 상태" 참고. FK 스크립트: 세션 임시 폴더 `stand_width.py`.
- 영상 저장 방식 변경(사용자 요청: 속도별 저장, latest 저장 안 함). `tools/m3_e2e.py` 학습 종료 시: 마지막 단계 best 평가의 `command_*`/`reference_035`를 `videos/best_<속도×100>.mp4`로, 그 단계 gate를 `videos/gate_best.mp4`로 저장. latest/best(0.35 기준)/gate_latest 영상은 만들지 않음. smoke 학습(영상 포함)에서 best_020/025/030/035/040, gate_best 6개 생성 확인. README 6절 영상 표 갱신. 변경 전 파일은 `myeongyul_runs/code_snapshot_before_v10i/tools/m3_e2e.py.with_v10i_options`.
- v10i 학습(사용자 실행, Claude 모니터링) 3M 완료 후 분석: 위 "현재 상태" 참고. 사용자 요청으로 분석까지 하고 중단함. 다음 세션은 "다음 작업" 1번부터.
- 문서 갱신(사용자 확인 요청): README 1절(현재 상태: v10i, stop_restart gate 최고 4/8), 2절 커맨드(v10i config), 4절 curriculum(stop_restart 주기 100%), 5절 stance 설명과 버전 표(v10e~v10i), 7절 계보. `docs/M3_E2E.md`에 v10h/v10i 결과와 영상 방식 추가.

### 2026-12-22 · Claude (자율 진행)
- 사용자 지시(/goal): 전권 위임. 목표는 다양한 속도 보행, 정지·재출발, 노면 환경(나무 바닥, 대리석, 잔디, 계단 제외) 준비, 팔 위아래 동작 준비, 학습 최적화와 end-to-end 파이프라인, 이상 보행(종종걸음, 다리 오므림, 다리 끌기, 좌우 쏠림) 금지, 강건성. 중대한 결정이 필요할 때만 알림.
- 계획: (1) stop_restart 마무리 → (2) robust(+노면) → (3) 팔 동작 외란 → (4) 걸음 품질 자동 검사 → (5) 설정 하나로 scratch 재현.
- stop_restart 순위 확인: 단계 rank는 gate 속도들(cycle 0.35 + std 0.25~0.40) 중 최소 통과 수 기준이라, v10i에서 0.40 std 0/8이면 rank 0. 1.5M 선택은 진급 규칙과 일치함(버그 아님). 진급을 막는 핵심은 0.40 속도 퇴행.
- 병렬 비교(모두 v10i 코드, stop_restart, 2M):
  - `m3_e2e_v10j`(`configs/m3_e2e_v10j.json` = v10i + stop_restart cycle 0.6, 속도 슬롯 [0,0.2,0.25,0.3,0.35,0.35,0.4,0.4]), v10i latest(3M) `--init`: 0.25~0.75M cycle 7/8·5/8·5/8, 재출발 성공률 84~95%. 0.40 std 0.374~0.376로 여전히 하한 미달.
  - `m3_e2e_v10j_imp50`(v10j + impact 50): 재출발 0~38%로 악화되어 0.875M에서 중단.
  - v10i `--resume` 5M(기준선) 진행 중.
  - `m3_e2e_v10k`(v10j + tracking 6.0), v10i best_stop_restart `--init`: 진행 중. 속도가 빠를수록 낮게 나오는 경향(0.30 → 0.295, 0.35 → 0.336, 0.40 → 0.375) 대응.
- 노면 프로필 추가(코드, 백업 `myeongyul_runs/code_snapshot_before_v11/`):
  - `simulator/m3_env.py`: `SURFACES` = wood(μ 0.55), marble(μ 0.40), grass(μ 0.60, floor solref 0.03, 높이맵 요철 ±5 mm, 걷는 띠에서는 약 ±3 mm). 평면 노면은 기존 `plant.model`을 그대로 써서 nominal 물리는 이전과 동일. 무른 바닥·요철은 MjSpec으로 floor를 높이맵으로 바꾸고 floor에 contact priority 부여. 모델은 config에서 쓰는 프로필(curriculum, `evaluation_profiles`)의 노면만 만듦.
  - `rl/evaluation.py`: 평가 프로필을 env에 `evaluation_profiles`로 넘김. `tools/m3_e2e.py` PROFILES에 wood/marble/grass 추가.
  - 기준선(v10i 1.5M 정책, std 0.35, 8 trial): wood 8/8, marble 8/8, grass(초기안 μ 0.8, solref 0.04, 요철 8 mm) 0/8로 1~2 s에 넘어짐.
  - 잔디 요소 분리(4 trial): 무른 평면 4/4(충격 1.34), 요철만 8 mm 0/4(완주, 충격 1.93~2.03, 횡이탈 9~12 cm), 요철 거의 0인 높이맵 0/4(완주, 충격 1.83~1.86: 높이맵 충돌의 인공 효과로 평면보다 충격이 약 0.1 BW 큼), 무른(0.04) 높이맵 평면은 2 s에 넘어짐(박스 발바닥이 높이맵에 파고드는 인공 현상). 그래서 무르기 0.03, 요철 5 mm, μ 0.6으로 확정: 미학습 정책으로 2/4 통과, 4/4 완주.
  - 실기 보정 필요: μ와 무르기는 추정값. 실기 발바닥 재질로 마찰 계수를 재야 함.
- 팔: 모델에 `gesture_L/R`(pitch, -15°~100°, 각 24 g, 무게중심이 어깨 아래 4.4 cm)가 있고, 네이티브 C++가 약한 PD(최대 0.025 Nm)로 0°에 고정함. 팔을 100° 들어도 전체 무게중심 이동은 약 1 mm. 네이티브 코드는 `qfrc_applied`를 건드리지 않으므로, Python에서 팔 관절에 토크를 더해 위아래 동작을 만드는 방식으로 준비 예정(보행 정책과 분리된 팔 컨트롤러 가정).
- 결과: v10i `--resume`(기준선) 4.0M cycle 8/8·재출발 100%, 4.5M 6/8, 4.75M 8/8. 0.40 std는 0.372~0.379로 계속 미달. v10j는 1.25M cycle 8/8, 1.5M 5/8, 1.75M 1/8, 0.40 0.371~0.376 → 1.75M에서 중단.
- 0.40 원인 가설 기각: 과속 판정을 걸음 주기 속도로 바꾸는 옵션(`overshoot_judge`)을 만들었으나, v10i 정책 0.40 rollout에서 평활 속도가 0.40을 넘는 스텝이 0%라 과속 벌점은 작동하지 않음 → 옵션 되돌림(reward.py는 v11 이전과 동일).
- **`m3_e2e_v10k`(v10j + tracking 6.0)로 0.40 해결**: 0.5M 0.40 8/8(0.383), 0.75M 7/8(0.382). 재출발 72~83%. 착지 충격 비용(가중치 35 × (p95-1.5))이 tracking 이득보다 커서 느리게 걷던 것으로 추정.
- **걸음 품질 자동 검사 도구 `tools/gait_quality.py` 추가**(fingerprint 대상 아님): 종종걸음(보폭 < 0.30L at ≥ 0.30 m/s, cadence > 5.5), 다리 끌기(swing 높이 < 0.8 cm 또는 좌우 비 < 0.6), 좁은 stance(< 8.5 cm), 발끝(> 10°), 흔들림(횡 COM RMS > 1.5 cm 또는 roll RMS > 4°), 비대칭(걸음 시간 > 8 %, 보폭 > 15 %), 이탈(course > 3°, 횡이탈 > 8 cm). 보폭은 체중 30 % 이상 실린 stance의 발 위치 간 전방 거리.
  ```bash
  python -I tools/gait_quality.py myeongyul_runs/<run>/.plant/ <eval dir> [...]
  ```
- **검사 결과: stop_restart 학습이 걸음을 비대칭·종종걸음으로 만듦.** 0.35 좌/우 보폭: v10d 7.3/6.8 cm(비대칭 7 %, cadence 4.38), v10e 0.25M 6.5/7.1(9 %, 4.46, OK) → v10e 4M 5.1/6.7(27 %, 4.88), v10h 2.5M 5.4/6.3(17 %), v10i 4M 5.3/6.7(23 %, 0.25 m/s에서는 3.3/5.3로 48 %), v10j 1.5M 5.2/6.9(29 %). roll RMS도 3.8° → 4.3~4.6°. 0.40 속도 퇴행도 보폭이 짧아진 영향으로 봄.
- **v11 reward 옵션 `reward_options.step_symmetry`**(코드, `simulator/reward.py`·`m3_env.py`·`tools/m3_e2e.py`): 일정 속도 구간(명령 ≥ 0.9 × 목표)의 교대 착지마다 발별 보폭(착지 순간 뒷발→착지발 전방 거리)을 EMA(α 0.2)로 갱신하고, 좌우 상대 차이에 `min((diff/10 %)², 4)`를 기존 `symmetry` 비용에 더함(항목 수 그대로). 상태 `step_length_ema`는 snapshot에 포함. 검증(0.35 rollout, 4 env): 비대칭 v10i 정책 symmetry 항목 스텝당 -0.0018 → -0.041, 대칭 v10d 정책 -0.0006 → -0.009(약 5배 구분).
- `configs/m3_e2e_v11.json`(+`_smoke`) = v10j + tracking 6.0 + `step_symmetry`. 실행(병렬, 각 3M, stop_restart):
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v11a" --config configs/m3_e2e_v11.json train --transitions 3000000 --init <v10k 0.75M+ 스냅샷> --stage stop_restart
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v11b" --config configs/m3_e2e_v11.json train --transitions 3000000 --init "$PWD/myeongyul_runs/m3_e2e_v10d/M3_E2E/checkpoints/curriculum/best_walk_040.pt" --stage stop_restart
  ```
- 팔 프로필 `arms` 구현(`simulator/m3_env.py`): 팔마다 0.5~2.5 s마다 새 목표(0 또는 0.3~1.6 rad), 목표는 최대 2 rad/s로 이동, 50 Hz PD(0.04 Nm/rad, 0.002) + 중력 보상 - 플랜트 자체 hold 토크를 `qfrc_applied`로 줌. 정책은 팔 상태를 보지 않음. 검증(v10i 정책, 0.35, 4 env × 20 s): 팔 각도 -4~95°, 목표 추종 오차 평균 3°(p95 9.6°), 4/4 넘어지지 않음.
- 학습 시간 측정: 업데이트당 시뮬레이션 0.48 s, PPO 0.24 s(단독 실행 7k tr/s). 250k마다 학습 약 36 s + 평가 약 25 s. 평가 병렬화로 약 30 % 단축 여지(보류).
- **v11a(v11 config, v10k 스냅샷 `--init`): stop_restart를 0.5M·0.75M 연속 통과(cycle 8/8, 0.25~0.40 8/8·7/8) → robust 진급.** robust gate(10 프로필 × 8) 1.0M 52/80, 1.25M 35/80, 이후 0.40 속도 0.37대·충격 2.0 이상으로 퇴행 → 2.0M에서 중단. v11b(v10d best_walk_040 `--init`)는 재출발 0 %로 중단.
- v11a 걸음 품질(0.75M): 0.35 보폭 5.9/6.0 cm(비대칭 2 %, v10i 23 %), 0.40 7.0/6.6(6 %). 남은 문제: cadence 4.76(0.35, 목표 4.0)·0.25 비대칭 23 %·roll RMS 4.2~4.4°, 정지 발끝 -14/-16°.
- `toe_cap` 옵션 추가(`stance`의 발끝 비용 상한, 기본 1). `configs/m3_e2e_v11c.json` = v11 + cadence 가중치 3.0 + `toe_cap` 3 + robust 프로필에 wood·marble·grass·arms 추가(14종).
- **v11c(v11a best_stop_restart 0.5M `--init`): stop_restart 0.25M·0.5M 연속 통과(cycle 8/8, 전 속도 8/8) → robust. robust gate(14 프로필 × 8 = 112) 0.75M 97/112(87 %), 1.0M 73/112.** 0.35 cadence 4.77 → 4.55. 저속 비대칭은 그대로(0.20 56 %, 0.25 32 %), 정지 발끝 -16/-18°로 더 커짐.
- 원인 분석: (1) 보상의 보폭 측정은 정확함(0.20에서 EMA 2.4/4.2 cm). squared 비용이 20 %에서 상한이라 그 이상 비대칭에는 gradient 없음. (2) 정지 중 hip yaw를 0으로 강제하면 v11c 정책이 4/4 넘어짐(7.4 s부터 강제해도 동일): 발끝 안쪽 회전이 정지 균형 전략의 일부라 toe 비용(스텝당 약 0.03)으로는 바뀌지 않음.
- 옵션 추가: `step_symmetry: "linear"`(min(diff/10 %, 6)), `stand_home_yaw`(정지 기준 자세 비용에서 hip yaw 관절 배율, 기본 1). 검증(v11c 정책): 0.20 symmetry 항목 -0.042 → -0.055, 정지 중 stance -0.098 → -0.144.
- `configs/m3_e2e_v11d.json` = v11c + `step_symmetry: linear` + `stand_home_yaw` 4. v11c best_stop_restart(0.5M)에서 `--init`, stop_restart부터 3M 진행 중. v11c는 robust 계속 진행.
- **종합 평가 도구 `tools/m3_report.py` 추가**(fingerprint 대상 아님): 정책 하나로 std 0.20~0.40, cycle 0.35, 외란 9종 cycle, 노면 3종·팔 std/cycle을 병렬 subprocess로 평가하고 걸음 품질 검사와 함께 `report.md`/`report.json`을 만듦.
  ```bash
  python -B tools/m3_report.py --work myeongyul_runs/<run> --config configs/<cfg>.json --actor <actor.jit> --output <dir> --jobs 3
  ```
  v11a best_stop_restart 결과: std 0.20/0.30/0.35/0.40 8/8, cycle 8/8, delay·mount·low_voltage·impact 8/8, friction·backlash 7/8, drop·weak_drive 6/8, **bias 0/8**, wood·marble·arms std/cycle 8/8, grass std 5/8·cycle 6/8.
- `tools/native_build.py`: 패치 결과가 같으면 파일을 다시 쓰지 않게 함(병렬 평가가 같은 작업 폴더를 준비할 때 생기던 경쟁 조건 수정).
- v11c robust 결과(2.0M에서 중단): gate 0.75M 97/112(87 %), 1.0M 73, 1.25M 80, 1.5M 85, 1.75M 44, 2.0M 54. robust 단계 슬롯에 0.40이 하나라 0.40 std가 0.372~0.377로 퇴행, cycle 충격 1.9~2.0.
- v11d 결과(3M): 걸음 대칭 크게 개선(1.0M 0.20/0.25/0.35/0.40 보폭 비대칭 14/9/1/1 %, v11c 56/32/8/2 %), 걸을 때 발끝 -3°, 정지 자세 무릎 +10~13°·hip pitch -5/-6°(hip yaw -12/-14°는 남음). 그러나 재출발 71~96 %, 전 속도가 명령보다 느림(0.35 → 0.331, 0.40 → 0.372)이라 cycle gate 2.5~3.0M 1/8(구간 속도 0.33 미만으로 실패).
- 걸음 품질 도구 보완: 종종걸음 판정은 speed/cadence 보폭으로(측정 보폭은 실제보다 약 12 % 작음), roll은 진동(std)과 평균 기울기(lean)를 분리. v11d 0.35 roll 진동 4.4°(v10d 3.8°), lean +0.1°.
- **scratch 파이프라인 문제 1: 처음부터 학습하면 정책이 빨리 넘어지는 쪽을 학습함**(`m3_e2e_v11e_scratch`, 에피소드 0.7 → 0.24 s). 초기 무작위 정책의 포화 비용(가중치 15)이 초당 약 -6이라 넘어짐 벌점(-3)보다 살아 있는 비용이 큼.
- **단계별 reward 덮어쓰기 기능 추가**(코드): curriculum 단계에 `reward`(가중치)와 `reward_options`를 넣으면 그 단계 학습 동안 기본값을 대체함(`M3Env.set_stage`에서 `reward_weights`/`reward_options` 갱신, 평가에는 적용되지 않음, `read_config`에서 단계별 검증).
- `configs/m3_e2e_v11f.json` = v11e + 과거 계보의 가중치 순서를 단계별로 담은 e2e 설정: walk_020 포화 3·충격 10·tracking 3.5·cadence 0.5·clearance 0.15·stance 0.5·보폭 대칭 끔, walk_025/030 포화 8·충격 10, walk_035 충격 20, walk_0375 포화 15·tracking 4.5, walk_040부터 기본값(포화 15, 충격 35, tracking 6, cadence 3).
- **scratch 파이프라인 문제 2: v11f scratch가 update 300까지 발을 들지 않음**(에피소드 0.8~0.95 s, 앞으로 쓰러지며 0.15 m/s, single_support·clearance 항목 0. v7은 update 61에 single support 시작). 유력 원인: v9에서 `balance`에 넣은 roll 각속도 벌점이 체중 이동을 막음. walk_020 `balance` 0.3/0.1 시험 학습 진행 중(세션 임시 폴더).
- `tracking_width` 옵션 추가(기본 0.05). 검증(v11d 정책): 0.40 명령에서 0.376으로 걸을 때 tracking 초당 4.43 → 2.99(폭 0.03).
- `configs/m3_e2e_v11g.json` = v11d + `tracking_width` 0.03 + robust 슬롯 0.40 × 2. v11d 3M에서 `--init`, stop_restart부터 3M 진행 중.
- **scratch 발견 문제 해결**: walk_020 `balance` 0.3에서 update 201부터 교대 착지 시작(update 300에 alternating 1.18/s, 에피소드 4.7 s). `balance` 0.1은 서 있기로 수렴, 1.0은 update 300까지 발을 들지 않음.
- **`configs/m3_e2e_v11h.json`(e2e 정식 설정)** = v11g 기본값 + walk 단계별 덮어쓰기(walk_020 포화 3·충격 10·tracking 3.5·cadence 0.5·clearance 0.15·stance 0.5·balance 0.3·보폭 대칭 끔, walk_025/030 포화 8·충격 10·tracking 3.5, walk_035 충격 20, walk_0375 포화 15·tracking 4.5, walk 단계 tracking 폭 0.05). **처음부터 30M 학습 시작**:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v11h_e2e" --config configs/m3_e2e_v11h.json train --transitions 30000000
  ```
  2.75M에 walk_020 통과 → walk_025. 이 run의 코드는 `myeongyul_runs/code_snapshot_v11h_e2e/`에 보관(이후 코드가 바뀌면 이 스냅샷을 복원해야 `--resume` 가능).
- **v11g(v11d 3M `--init`, tracking 폭 0.03): stop_restart 통과(2.0M 진급).** cycle 0.5~2.0M 모두 8/8·재출발 100 %, 0.40 std 1.25M 6/8, 1.75M 7/8(0.381), 2.0M 8/8(0.384). 2.0M 걸음: cadence 0.35에서 4.24(v11d 4.52), 보폭 비대칭 0.20/0.25/0.30/0.35/0.40 = 20/18/13/9/3 %, 걸을 때 발끝 -2~-3°, 발 간격 10.2~10.5 cm. 남은 문제: roll 진동 4.0~5.2°(속도가 빠를수록 큼), 정지 발끝 -13/-18°(좌우 비대칭).
- `configs/m3_e2e_v11i.json` = v11g + balance 2.0 + `stand_home_yaw` 10. v11g best_stop_restart(2.0M)에서 `--init`, stop_restart부터 3M 진행 중. v11g는 robust 계속 진행.
- **v11g가 robust 단계 gate도 2회 연속 통과(2.25M 91/112, 2.5M 93/112, 전 속도 8/8) → 전 curriculum 단계를 통과한 첫 정책.** 최선: `myeongyul_runs/m3_e2e_v11g/M3_E2E/checkpoints/curriculum/best_robust.pt`(2.25M).
  - 프로필별(2.25M/2.5M): nominal 8/7, delay 7/7, **bias 0/0**, mount 8/6, friction 8/8, backlash 4/7, drop 6/5, low_voltage 7/8, weak_drive 5/6, impact 8/8, wood 8/8, marble 7/8, grass 7/7, arms 8/8.
  - bias 실패 원인: 자이로 바이어스 0.15°/s가 heading 추정에 누적(36 s에 약 5°)되어 횡이탈 20~67 cm, course ±2~5°. 절대 방향 센서가 없으면 원리적으로 못 막는 오차라 실기에서는 정지 중 자이로 바이어스 보정이나 상위 조향이 필요(한계로 기록).
  - 종합 보고서(`myeongyul_runs/m3_e2e_v11g/report_best_robust_2250k/report.md`): 163/184. std 0.20~0.40 모두 8/8, cycle 8/8, wood std/cycle 8/8, marble 8/7, grass 8/7, arms 8/8, delay 7, low_voltage 7, drop 6, weak_drive 5, backlash 4, bias 0. 걸음: cadence 4.18~4.35, 보폭 비대칭 0.20/0.25/0.30/0.35/0.40 = 29/16/12/13/8 %, swing 높이 1.4~1.7 cm, 발 간격 10.3~10.5 cm, 걸을 때 발끝 -2~-3°, roll 진동 4.1~5.4°(sway 판정).
- v11i(balance 2 + `stand_home_yaw` 10): 재출발 78~95 %, cycle 4~6/8로 불안정해 1.0M에서 중단.
- `configs/m3_e2e_v11j.json` = v11g + balance 2.0. v11g best_robust(2.25M)에서 `--init`, robust 단계 2M 진행 중(roll 흔들림 대응).
- v11j(balance 2.0, robust): roll 진동 5.1~5.4°로 줄지 않고 robust gate 84 → 54/112, cycle 충격 2.0~2.25로 악화 → 1.0M에서 중단. roll 흔들림은 balance 가중치로 줄지 않음(몸통 COM 횡 흔들림은 0.3~0.5 cm로 작고 몸 전체를 기울이는 방식).
- **e2e(`m3_e2e_v11h_e2e`, 처음부터) 진행: walk_020 2.25M → walk_025 3.75M → walk_030 4.25M → walk_035 5.25M → walk_0375 5.75M → walk_040 6.25M 통과 → stop_restart.** 이전 이어 학습 계보는 같은 지점까지 약 25M.
  - walk_040 통과 시점(6.25M) 걸음: 보폭 비대칭 0.20~0.40 모두 0.7~1.5 %, cadence 4.06~4.14(목표 근처), 0.40 보폭 8.6 cm, swing 높이 1.3~1.5 cm, 발끝 +2~+4°, 발 간격 11.1~11.9 cm. roll 진동 4.7~5.3°.
  - stop_restart: 7.75M cycle 6/8, 8.0M cycle 8/8·재출발 100 %, std 충격 1.27~1.47(v11g 1.6~1.8).
  - 정지 자세(8.0M): home 평균 편차 3.5°(v11g 5.9°, v10e 8.8°), hip yaw +3.6/+5.3°(약간 바깥), 발 간격 10.4 cm. **이어 학습 계보에서 생긴 비대칭·정지 발끝 안쪽 회전·다리 오므림이 처음부터 학습하면 생기지 않음.**
- **학습 최적화: 병렬 평가(`parallel_evaluation`, 작업자 수, 기본 0 = 순차)** 추가(`tools/m3_e2e.py`): 평가 시점에 그 블록이 실행할 평가(기준 0.35, gate, 속도별)를 spawn 작업자에 한꺼번에 맡기고 원래 순서대로 결과를 받음. 작업자는 같은 가중치로 Actor를 다시 만들고 스레드 1개라 결과가 순차와 동일. 검증(smoke, 같은 init·seed, 6회 평가 34개): metrics.csv 전부 동일, 전체 162 s → 80 s(평가 구간 153 s → 70 s).
- e2e 재현성 확인용 두 번째 seed run 시작: `configs/m3_e2e_v11h_seed2.json`(seed 20261223), `myeongyul_runs/m3_e2e_v11h_e2e_seed2`, 30M.
- **e2e(`m3_e2e_v11h_e2e`)가 처음부터 전 curriculum 통과.** robust gate 8.25M 53, 8.5M 81, 8.75M 68, 9.0M 68, 9.25M 78, **9.5M 102/112(91 %), 9.75M 96(86 %), 10.0M 97(87 %)**, 10.25M 79. 초반 robust 실패는 저마찰 노면(marble 0~1/8, wood 0~5/8)의 정지·재출발 포함 전체 충격 p95 1.80~1.99. 9.5M 이후 wood/marble 8/8. 최선: `myeongyul_runs/m3_e2e_v11h_e2e/M3_E2E/checkpoints/curriculum/best_robust.pt`(9.5M). 단계 통과 시점: walk_020 2.25M, walk_025 3.75M, walk_030 4.25M, walk_035 5.25M, walk_0375 5.75M, walk_040 6.25M, stop_restart 8.0M, robust 9.5M(rank 기준 최선).
- 재현성: 두 번째 seed(`m3_e2e_v11h_e2e_seed2`)가 4.25M에 walk_035, 8.5M에 stop_restart 진행 중(첫 seed와 비슷한 속도).
- 실기 노면 실험 준비 문서 `docs/FIELD_TEST.md` 작성: 시뮬레이션 가정값, 마찰·무르기·요철 보정 측정법, 컨트롤러 요구사항(명령 ramp, 팔 컨트롤러 분리, 자이로 바이어스 보정), 실험 절차, 기록 항목, 판정 기준.
- README를 v11 기준으로 갱신(1절 현재 상태, 2절 e2e 커맨드·종합 평가, 4절 curriculum·단계별 덮어쓰기, 5절 가중치·버전 표, 7절 계보, 8절 도구).
- **e2e robust 최선(9.5M) 종합 보고서(`myeongyul_runs/m3_e2e_v11h_e2e/report_best_robust/report.md`): 174/184**(v11g 163/184). std 0.20~0.40 8/8, cycle 8/8, delay·mount·friction·backlash·low_voltage·weak_drive·impact 8/8, drop 6/8, bias 1/8(heading 드리프트), wood·marble·arms std/cycle 8/8, grass std 8/8·cycle 7/8. 걸음: cadence 3.90~3.98, 보폭 비대칭 0.7~8 %, swing 높이 1.5~2.2 cm, 발끝 +4~+5°, 발 간격 11.2~11.6 cm, 걸음 시간 좌우 차이 5~8 %(평균 기준). **남은 문제: roll 진동 4.7~5.8°(진폭 약 ±8°).** 첫 e2e run은 10.4M에서 중단(최선 체크포인트 확보).
- `tools/gait_quality.py`: 걸음 시간 비대칭을 중앙값 대신 평균으로(50 Hz 양자화 때문에 0.24/0.26 s가 번갈아 나와 중앙값이면 8 %가 됨).
- roll 원인 분석: 몸 기준 중력 벡터의 앞뒤 성분은 평균 5°(앞으로 기울임)·진동 0.9°, 좌우 성분 진동 6.1°. balance의 roll 각속도 벌점을 2배로 해도 줄지 않았으므로(v11j) roll 각도 자체 비용 옵션 `reward_options.roll_weight` 추가: `balance`에 `roll_weight × min((g_lateral/0.10)², 4)`. 검증(e2e 정책 0.35): balance 초당 -0.78 → -1.90(가중치 1), -4.14(가중치 3).
- `configs/m3_e2e_v11k_roll1.json`, `_roll3.json` = v11h + `roll_weight` 1/3 + `parallel_evaluation` 2. e2e best_robust(9.5M)에서 `--init`, robust 단계 2M씩 병렬 진행 중.

### 2026-12-23 · Claude (자율 진행 계속)
- roll 미세 조정 결과(e2e best_robust 9.5M에서 robust 2M):
  - `m3_e2e_v11k_roll1`: robust 0.25~2.0M 96/96/101/103/102/101/89/102. best 1.0M(103/112). 종합 보고서 **175/184**(bias 1/8, drop 6/8 외 전부 8/8). roll 진동 4.0~5.0°(e2e 4.7~5.8°), 보폭 비대칭 0.9~3.2 %, 걸음 시간 비대칭 0.9~5.4 %, cadence 4.06~4.12, swing 높이 1.2~2.0 cm.
  - `m3_e2e_v11k_roll3`: best 0.75M(103/112). 종합 보고서 175/184. roll 3.6~4.7°이지만 0.40 보폭 비대칭 11.8 %, 걸음 시간 비대칭 최대 7.4 %.
  - **최종 추천 정책: `myeongyul_runs/m3_e2e_v11k_roll1/M3_E2E/checkpoints/curriculum/best_robust.pt`**(대칭이 가장 좋고 강건성 동일).
- 재현성: seed 2(`m3_e2e_v11h_e2e_seed2`)도 걷기 5.5M, stop_restart 8.5M, robust 9.75M(85)·10.0M(88) 연속 통과로 전 단계 통과. 이후 계속 학습하면 robust gate가 38~77로 흔들림(10.5M nominal 1/8: 결정적 평가에서 재출발 직후 넘어짐, 학습 중에는 거의 안 넘어짐). 11.5M에서 중단.
- **`stop_after_curriculum` 옵션 추가**(`tools/m3_e2e.py`): 마지막 단계를 patience만큼 연속 통과하면 그 평가를 마지막으로 학습 종료(영상·요약 저장 포함). smoke 검증: 4000 중 2400에서 종료.
- **최종 e2e 구성 `configs/m3_e2e_v12.json`(+`_smoke`)** = v11h + `roll_weight` 1 + `parallel_evaluation` 3 + `stop_after_curriculum`. 최종 검증 run 시작(코드 스냅샷 `myeongyul_runs/code_snapshot_v12_e2e/`):
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v12_e2e" --config configs/m3_e2e_v12.json train --transitions 20000000
  ```
- 추천 정책 영상: `myeongyul_runs/m3_e2e_v11k_roll1/videos_best_robust/`(std_020/030/035/040, cycle_035, std_marble, std_grass, cycle_grass, cycle_arms). 프레임 확인: 정지 중 곧게 서고 두 발이 나란함(발끝 약간 바깥), 10 s 명령 후 약 1.1 s에 0.37 m/s까지 가속, 기울기 6.6~8.2°.
- **v12 첫 시도 실패**: `roll_weight` 1을 기본값(전 단계)으로 넣었더니 walk_020에서 걷기를 발견하지 못하고 서 있기로 수렴(3.875M까지 gate 속도 0, 교대 착지 0). roll 각도 비용도 balance 1.0과 같이 발 떼기에 필요한 체중 이동을 막음. run은 `myeongyul_runs/m3_e2e_v12_rollall_failed`로 보관.
- **v12 수정**: 기본 `roll_weight` 없음, robust 단계에서만 `reward_options.roll_weight` 1.0(검증된 순서: roll 없이 전 단계 통과 → robust에서 roll 추가). 다시 시작(같은 커맨드, `myeongyul_runs/m3_e2e_v12_e2e`). 첫 업데이트 보상이 v11h와 동일(-0.1109): robust 전까지 v11h와 같은 학습.
- 추천 정책 노면 여유도(0.35, 8회, 스크립트 세션 임시 폴더 `surf_margin.py`): μ 0.30 cycle 7/8(완주 8/8), μ 0.25 cycle 5/8(완주 8/8), 잔디 요철 8 mm std 8/8. `docs/FIELD_TEST.md`에 반영.
- **v12(수정판) 처음부터 학습 완료**: 9.75M에 자동 종료(robust 96·92/112 연속 통과). 단계 통과 시점은 v11h와 동일(robust 전까지 비트 단위로 같은 학습). 종합 보고서(`myeongyul_runs/m3_e2e_v12_e2e_p2/report_best_robust/report.md`) **168/184**: grass cycle 2/8(두세 번째 재출발에서 넘어짐), marble cycle 7/8, drop 6/8, bias 1/8 외 8/8. 걸음: cadence 4.0, roll 진동 3.9~5.0°, 보폭 비대칭 2~7 %(0.20은 12 %).
  - 원인: 자동 종료가 robust 진입 후 약 1.75M 만에 학습을 끝내 강건성이 덜 다져짐(추천 정책 roll1은 robust 약 3M).
  - 대응: 단계별 `patience`(연속 통과 횟수) 키 추가(`tools/m3_e2e.py`, 기본은 전역 `curriculum_patience`). v12 robust 단계 `patience` 3. 이 run은 `m3_e2e_v12_e2e_p2`로 보관하고 같은 커맨드로 다시 학습 시작.
  - 결정성 확인: 같은 코드·설정의 smoke 학습 2회가 업데이트별 보상과 KL까지 동일. 본 학습에서도 v12와 v11h가 1.0M까지 평가 결과 동일.
- drop 프로필(센서 패킷 손실) 6/8 원인: 실패 2건 모두 넘어짐이 아니라 상태 추정기 status가 2(hold) → 5(fault)로 바뀌어 종료(그 순간 기울기 6.4~6.5°, 한 건은 정지 중). 정책이 아니라 추정기 고장 감지가 패킷 손실에 반응한 것이라, 실기에서는 fault 처리 계층(재시도·안전 정지 후 재개)이 필요(한계로 기록).
- patience 3 시험(`m3_e2e_v12_patience3_stopped`): 9.75M까지 v12와 동일(결정적), 이후 robust 10.0M 67·10.25M 55로 하락해 중단. robust 단계 학습률은 v12 3e-5, roll1 미세 조정 2e-5로 비슷하여 학습률 차이는 원인이 아님. robust 평가가 프로필당 8회라 정책 변화에 따라 재출발 성공 여부로 통과 수가 크게 흔들리는 것으로 봄. v12 설정은 patience 없이(전역 2) 되돌림: 현재 `configs/m3_e2e_v12.json`이 완료된 `m3_e2e_v12_e2e`의 config와 동일.
- 문서 최종 갱신: PROGRESS 현재 상태·다음 작업·run 표, README(1절, 버전 표, 계보), `docs/M3_E2E.md`(v12 절), AGENTS.md, `docs/FIELD_TEST.md`(여유도, 추정기 fault).
- 자율 진행 결과 요약: 다양한 속도(0.20~0.40 m/s) 8/8, 정지·재출발 8/8, 노면 3종·팔 동작 준비와 학습·평가, end-to-end 파이프라인(v12, 9.75M, 결정적, 병렬 평가로 평가 시간 절반, 자동 종료), 이상 보행 검사 도구와 교정(절뚝임 20~56 % → 1~3 %, 정지 발끝 안쪽 회전·다리 오므림 해소, 종종걸음 없음), 강건성(14 프로필, seed 2 재현, 노면 여유도). 남은 문제: roll 진동 4~5°, bias heading 드리프트, 추정기 fault.
- Stop hook 지적(휘청임 금지 지침 미충족: roll 진동 4~5°)에 따라 흔들림 감소 작업 재개. 관찰: 발 간격이 넓을수록 roll이 큼(v10d 9.9 cm·3.8°, roll3 10.4~11.1 cm·3.6~4.7°, e2e 11.2~11.6 cm·4.7~5.8°).
- `reward_options.wide_threshold` 추가: 발 간격이 이 값(m)보다 넓으면 `clip((width-thr)/0.03, 0, 1)`를 stance 비용에 더함(좁은 쪽 10 cm 기준은 그대로). 검증(roll1 정책 0.35): stance 초당 -0.26 → -0.52.
- `configs/m3_e2e_v12a.json` = v12 + robust 단계 roll 2·wide 0.105, `v12b` = roll 3·wide 0.105. roll1 best_robust에서 `--init`, robust 2M씩 병렬(`myeongyul_runs/m3_e2e_v12a_ft`, `_v12b_ft`).
- v12a/v12b 미세 조정은 `stop_after_curriculum` 때문에 0.5M에 종료(robust 100~101/112). 0.35 roll 4.8 → 4.4~4.5°, 발 간격 11.3 → 10.8~11.0 cm, 0.20은 3.8~3.9°(기준 안). 학습이 짧아 자동 종료를 끈 3M 미세 조정으로 이어감: `configs/m3_e2e_v12c.json`(roll 3, wide 0.105), `v12d`(roll 5, wide 0.102), v12b_ft latest에서 `--init`, robust.
- v12c(roll 3·wide 0.105)/v12d(roll 5·wide 0.102) 3M 결과(평가 시점별 정책을 `snapshots/`에 저장하는 감시 스크립트 사용, 1.75M부터): **roll은 4° 아래로 내려감**(v12d 1.75~3.0M roll 최대 3.3~3.6°, 걸음 판정 OK, 발 간격 9.8~10.5 cm)이나 **잔디가 0/8**, robust 63~89. 잔디 실패는 대부분 첫 재출발 직후(11.0~12.0 s). 정지에서 첫발을 떼려면 좌우 체중 이동(roll)이 필요한데 roll 비용이 이를 막음.
- `reward_options.roll_steady` 추가: roll 비용을 명령이 목표의 99 % 이상인 일정 속도 보행에만 적용(정지·감속·출발 가속 0.96 s 동안은 0). 검증(roll1 정책 cycle): 재출발 첫 1 s balance 초당 -0.41, 이후 -4.47, 보행 -4.46.
- `configs/m3_e2e_v12e.json`(robust: roll 5, wide 0.102, roll_steady), `v12f`(roll 3). roll1 best_robust에서 `--init`, robust 3M씩, 자동 종료 끔, snapshot 감시.
- v12a/b(자동 종료로 0.5M), v12c/d(3M, roll_steady 없음: roll 3.3~3.6°이나 잔디 0/8). `roll_steady`(일정 속도 보행에만 roll 비용) 추가 후 v12e(roll 5·wide 0.102)·v12f(roll 3)를 roll1 best_robust에서 3M 미세 조정. 평가 시점별 정책은 감시 스크립트로 `snapshots/`에 저장하고 `select_snap.py`(세션 임시 폴더)로 gate·속도별 통과·걸음 판정을 함께 비교.
  - v12e: roll 최대 0.25M 4.4° → 1.0M 3.9° → 2.75M 3.5° → 3.0M 3.3°. robust 85~101. 1.0M(100/112, 종합 172/184, 0.20 보폭 비대칭 표시)과 2.75M(98/112, 종합 169/184, 평지 판정 전부 OK) 중 **2.75M을 추천 정책으로 선정**(한쪽 다리 계열 이상이 없음). `checkpoints/curriculum/recommended.pt`로 복사, 영상 `videos_recommended/`. 프레임 확인: 보행 중 전체 기울기 3.2~4.9°(이전 7~10°).
  - v12f(roll 3): roll 3.7~4.6°로 판정이 끝까지 남음.
- `save_evaluation_checkpoints` 옵션 추가(`tools/m3_e2e.py`): 평가 시점마다 `snapshots/transitions_*.pt` 저장(smoke 확인). `configs/m3_e2e_v12_robust_ft.json` = v12e + 이 옵션(robust 미세 조정용):
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<ft_run>" --config configs/m3_e2e_v12_robust_ft.json train --transitions 3000000 \
    --init "$PWD/myeongyul_runs/<e2e_run>/M3_E2E/checkpoints/curriculum/best_robust.pt" --stage robust
  ```
- 최종 추천 정책 노면 여유도: μ 0.30 cycle 5/8, μ 0.25 cycle 0/8(완주 7/8), 잔디 요철 8 mm std 3/8(이전 roll1은 7/5/8). `docs/FIELD_TEST.md`에 두 정책 비교와 사용 권장(평지·일반 잔디는 추천 정책, 요철 심한 곳은 roll1) 반영.
- drop 원인 확정: `confidence_monitor.py`는 패킷이 2번 연속 빠지면(`streak >= 2`) fault를 켜고 해제하지 않음(영구 정지). 손실률 1 %면 36 s 시험 1회당 약 16 % 확률 → 8회 중 1~2회 실패와 일치. 정책과 무관한 연구 원본 플랜트의 안전 설계라 수정 여부는 사용자 결정 사항.
- **사용자 결정 요청(알림 발송)**: (1) 추정기 fault 해제 로직(예: 패킷이 다시 들어오면 일정 시간 후 재개) 추가 여부(연구 원본 플랜트 수정), (2) 자이로 바이어스의 정지 중 보정을 시뮬레이션에 모델링할지(bias 프로필은 보정 후 잔여 바이어스라고 볼 수도 있음). 둘 다 정책만으로는 해결 불가.
- 거친 노면 여유 확대: `SURFACES`에 `grass_rough`(요철 8 mm), `slippery`(μ 0.30) 추가, `configs/m3_e2e_v12g.json` = `m3_e2e_v12_robust_ft` + robust 프로필 16종. recommended(2.75M)에서 `--init`, robust 3M(`myeongyul_runs/m3_e2e_v12g_ft`, 평가 시점별 snapshot 저장).
- v12g(robust 16 프로필: +grass_rough·slippery) 미세 조정 결과(2.5M까지, 3M에서 스스로 종료 예정): 평가 시점별 gate/잔디/거친 잔디/미끄러움/대리석 = 0.25M 106/5/3/7/8, 0.5M 109/6/2/7/8, 0.75M 102/4/0/5/7, **1.0M 113/6/5/8/8**, 1.25M 105/6/2/8/8, 1.5M 112/8/1/8/8(0.35 std 0/8, 발끝 표시), 1.75M 107, 2.0M 110(발끝 표시), 2.25M 101, 2.5M 101. roll 최대 3.2~3.5°.
  - **거친 노면용 후보: `myeongyul_runs/m3_e2e_v12g_ft/M3_E2E/snapshots/transitions_001000000.pt`(+`_actor.jit`)**. 걸음: roll 2.6~3.3°, 0.25~0.40 판정 OK, 0.20만 일부 회차 비대칭(평균 8 %). 종합 보고서(`tools/m3_report.py`)는 아직 안 돌림 → 다음 세션 첫 작업.
- 사용자 요청(출근)으로 여기서 정리. 다음 세션: (1) v12g 1.0M 종합 보고서·노면 여유도 확인 후 추천/예비 정책 교체 판단, (2) 사용자 결정 대기 2건(추정기 fault 해제 로직, 자이로 바이어스 보정 모델링).
- **v12g 1.0M 종합 보고서 172/184**(`myeongyul_runs/m3_e2e_v12g_ft/report_1000k/report.md`): delay cycle 7/8, grass cycle 6/8, drop 6/8, bias 1/8 외 8/8. 여유도 μ 0.30 cycle 8/8, μ 0.25 7/8, 잔디 요철 8 mm 5/8. roll 2.6~3.3°. **추천 정책을 v12g 1.0M으로 교체**: `myeongyul_runs/m3_e2e_v12g_ft/M3_E2E/checkpoints/curriculum/recommended.pt`(+`_actor.jit`). 남은 걸음 표시: 0.20 m/s 8회 중 2회 걸음 시간 좌우 차이 8.1·10.2 %(약 20 ms), 잔디 8회 중 1회 횡 COM 1.56 cm(roll 2.8°).
- `reward_options.step_time_symmetry` 추가: 일정 속도 교대 착지마다 직전 착지로부터의 시간을 발별 EMA로 갱신하고 상대 차이에 `min(diff/10 %, 6)`을 symmetry 비용에 더함(상태 `step_time_ema`, `since_landing_prev`). 검증(v12g 정책 0.20): 발별 걸음 시간 L 0.244~0.251 s / R 0.233~0.235 s, symmetry 초당 -0.55 → -0.84. `configs/m3_e2e_v12h.json` = v12g + 이 옵션. v12g recommended에서 robust 2M(`myeongyul_runs/m3_e2e_v12h_ft`).
- v12h(걸음 시간 대칭 추가) 2M 결과: gate 108/91/108/101/104/108/89/101(128회 중). 2.0M 종합 161/184, 걸음 판정 전부 OK(0.20 시간 차이 4 %, 잔디 횡 COM 0.87 cm), 보폭 차이는 11~13 %로 증가, 여유도 μ 0.30 8/8·μ 0.25 4/8·요철 8 mm 3/8. 강건성이 낮아 추천은 v12g 1.0M 유지, v12h 2.0M은 판정이 깨끗한 대안으로 기록.
- 마무리(사용자 요청, 인터넷 중단 후 재개): 추천/대안/예비 정책 정리, 문서 갱신. 학습 프로세스 없음.
- Stop hook 지적에 따라 계속 진행: v12h 1.5M 종합 170/184, **걸음 판정 9개 전부 OK**, 여유도 μ 0.30 8/8·μ 0.25 6/8·요철 8 mm 7/8 → **추천 정책 교체**(`m3_e2e_v12h_ft/M3_E2E/checkpoints/curriculum/recommended.pt`, 영상 `videos_recommended/`).
- `fault_recovery_steps` 옵션 구현·검증: 추천 정책 drop cycle 6/8 → 8/8(5스텝), nominal 8/8 유지(v12g 정책에서도 drop 8/8).
- 자이로 바이어스 정지 중 보정 옵션을 시도했다가 되돌림: 정상 프로필에서도 정지마다 추정치가 0.18 → 0.73°/s로 커지고 heading이 더 틀어져 0/8. 상태 추정기가 이미 내부에서 바이어스를 보정하므로 바깥에서 빼면 이중 보정이 됨. bias 해결은 추정기(연구 원본) 수정 또는 절대 방향 정보가 필요해 사용자 결정 사항.
- 계속 진행(Stop hook): 잔디 정지·재출발 4/8, 0.40 std 7/8 개선 시도. `configs/m3_e2e_v12i.json` = v12h + robust 프로필에 grass·grass_rough 한 번 더(학습 비중 2배, gate에도 두 번 포함). v12h recommended(1.5M)에서 robust 2M(`myeongyul_runs/m3_e2e_v12i_ft`, 평가 시점별 snapshot).
- v12i(잔디 비중 2배) 2M 결과(gate 144회 기준, 잔디·거친 잔디는 16회 기준): 0.25M 123(잔디 12·거친 10, 0.40 7/8), 0.5M 111, **0.75M 117(잔디 14/16·거친 8/16, 전 속도 8/8, 0.25 m/s 보폭 차이 15.5 %로 비대칭 판정)**, 1.0M 90(0.40 0/8), 1.25M 85, 1.5M 98, 1.75M 74, 2.0M 105(0.40 0/8). 잔디는 강해졌지만 걸음 판정이 깨끗하고 전 속도 8/8인 시점이 없어 **추천 정책은 v12h 1.5M 유지**. v12i 0.75M(`m3_e2e_v12i_ft/M3_E2E/snapshots/transitions_000750000.pt`)은 잔디 강화 후보로 기록.
- `configs/m3_e2e_v12j.json` = v12i + symmetry 가중치 1.0(0.5에서). v12i 0.75M snapshot(잔디 강함, 0.25 m/s 보폭 비대칭 15.5 %)에서 robust 1.5M(`myeongyul_runs/m3_e2e_v12j_ft`): 잔디 강건성 유지 + 대칭 회복 시도.
- v12j(symmetry 1.0) 1.5M 결과(gate 144회 기준): 0.25M 114, **0.5M 108(전 속도 8/8, 걸음 판정 OK)**, 0.75M 106(0.40 0/8), 1.0M 27, 1.25M 96, 1.5M 105. 0.5M 종합 169/184(걸음 판정 9개 OK, 0.40 8/8, grass cycle 5/8, weak_drive 7/8, drop 5/8, bias 0/8)이지만 여유도 μ 0.30 6/8·μ 0.25 0/8·요철 8 mm 2/8로 v12h 1.5M(8/8·6/8·7/8)보다 크게 낮음 → **추천은 v12h 1.5M 유지**.
- 결론: 잔디·0.40 강건성과 걸음 대칭·거친 노면 여유가 서로 상충해, 같은 방식의 미세 조정으로는 더 나아지지 않음(v12g/h/i/j 네 번 확인). 다음 방법 후보: 평가 회차를 늘린 선택(정책 선택 잡음 감소), 여러 시점 정책 가중치 평균, 잔디 재출발 전용 커리큘럼.
- **정책 가중치 평균 시도**(`myeongyul_runs/m3_e2e_v12k_avg`): v12h 1.5M과 v12j 0.5M actor를 섞음. avg50(0.5:0.5) 169/184(잔디 흔들림 표시, grass cycle 3/8), **avg30(0.7:0.3) 170/184, 걸음 판정 9개 OK, std 전 속도 8/8, weak_drive 8/8**. 여유도 μ 0.30 8/8, μ 0.25 4/8, 요철 8 mm 5/8, drop(복구 켬) 8/8. → **추천 정책을 avg30으로 교체**(0.40 m/s 7/8 해소). v12h 1.5M은 거친 노면 대안.
- 잔디 정지·재출발(4/8) 원인 확정: 실패 4건 모두 추정기 status 4(SLIP_SUSPECT) 4스텝 → 5(FAULT)로 종료, 기울기 3~4°(넘어짐 아님). `confidence_monitor.py`의 `bad >= 5`(미끄러짐 의심 연속) 잠금이 무른 잔디 재출발에서 오경보. 고장 복구(5스텝) 켜면 grass cycle 8/8, grass_rough cycle 6/8.
- **고장 복구를 켠 추천 정책 종합 평가 176/184**(bias 0/8만 실패, 걸음 판정 9개 OK).
- 고장 복구(5스텝)를 켠 추천 정책 여유도: 잔디 요철 8 mm std 7/8(끄면 5/8), 정지·재출발 6/8, μ 0.25 cycle 4/8(8/8 완주, 실패는 착지 충격 p95 1.81~1.84로 기준 1.8 근소 초과와 횡이탈 11.3 cm 1회, 기울기 8°대로 안정). 남은 여유도 실패는 넘어짐이 아닌 경계선 품질 기준.
- 자이로 바이어스 분석(결정 근거): 추정기는 자이로 적분으로 방향을 구하고 가속도로는 기울기만 보정(yaw 보정 없음, 내부 바이어스 추정 없음). 기본 설정의 자이로 바이어스 표준편차 0.012°/s, bias 프로필 0.15°/s. 정지 중 자이로 측정 평균 0.05°/s ≈ 실제 각속도 0.08°/s로 측정 자체는 정확. 앞선 정지 중 보정 실패 원인은 되먹임: 추정 오차 → 방향 추정 틀어짐 → 정책이 서 있는 동안 제자리 회전으로 방향 보정 → 그 실제 회전을 바이어스로 학습(0.18 → 0.73°/s). 따라서 정책을 켜기 전(부팅 후 정지 상태)에 보정하는 방식이 맞음. 실기는 펌웨어 부팅 보정으로, 시뮬레이션은 bias 프로필을 보정 후 잔여 바이어스로 바꿀지(평가 기준 변경) 사용자 결정 필요.
- **부팅 자이로 보정 옵션 `gyro_boot_calibration`**(config, 기본 꺼짐, `simulator/m3_env.py`): 리셋 때 정지 상태 2 s(500 Hz 1000샘플) 평균을 가정한 오프셋(실제 바이어스 + 평균 잡음 gyro_std/√1000)을 이후 모든 자이로 측정에서 뺌. 검증: bias 프로필 cycle 0/8 → 8/8, nominal 8/8 유지.
- **두 시스템 옵션을 켠 추천 정책 종합 평가 184/184**(`myeongyul_runs/m3_e2e_v12k_avg/report_avg30_system/report.md`), 걸음 판정 9개 전부 OK.
- **결정(Claude, 전권 위임에 따라)**: 시스템 옵션 두 가지를 현재 기준 구성에 켬. `configs/m3_e2e_v13.json`(e2e, = v12 + `fault_recovery_steps` 5 + `gyro_boot_calibration`), `configs/m3_e2e_v13_robust_ft.json`(robust 미세 조정, = v12j + 두 옵션), `configs/m3_e2e_v13_smoke.json`. 코드 기본값은 이전 run 재현성 때문에 꺼진 상태 유지. v13_robust_ft는 184/184를 낸 평가 설정(`m3_e2e_v12_eval_system`)과 동일 → **기준 구성(v13)에서 추천 정책 종합 184/184, 걸음 판정 9개 OK**. 사용자에게 알림으로 보고한 사항이며 실기 펌웨어 적용은 별도로 필요.
- 가정 밖 거친 노면 여유 개선 시도: 이전 미세 조정은 모두 고장 복구 없이 학습해 잔디 재출발 오경보에서 에피소드가 끝났음. `configs/m3_e2e_v13_robust_ft.json`(시스템 옵션 켬)으로 avg30에서 robust 1.5M(`myeongyul_runs/m3_e2e_v13_ft`, snapshot 저장).
- v13 미세 조정(시스템 옵션 켜고 학습): gate 0.25M 97, 0.5M 114, 0.75M 132/144. 0.75M은 0.40 std 0/8, 0.20 비대칭 표시라 추천 정책보다 못함. 사용자 요청으로 0.875M에서 중단하고 마무리. **추천 정책은 `m3_e2e_v12k_avg` recommended 유지**(v13 기준 구성에서 종합 184/184, 걸음 판정 9개 OK).

### 2026-12-23 · Claude (reward 코드 정리)
- 사용자 요청: 보상 코드의 버전별 분기 정리.
- 백업: `myeongyul_runs/code_snapshot_before_reward_cleanup/`(tools, rl, simulator, configs).
- `simulator/reward.py`(365줄 → 259줄): `reward_terms_v1`과 v2~v9 분기를 지우고 v10 경로만 남김. 속도 판정(`_speed`), 착지·cadence(`_gait_events`), 자세 비용(`_stance_cost`), 좌우 대칭(`_symmetry_cost`), 균형(`_balance_cost`)으로 나눔. 환경 상태를 바꾸는 순서는 그대로 둠. 옵션 목록은 파일 맨 위 docstring에 적음.
  - 모든 v10+ config가 `speed_judge: smoothed`, `overshoot_after_ramp: true`였으므로 이 동작을 고정하고, 두 키는 그 값일 때만 허용(다른 값이면 오류).
  - `lead_cue`(v10g, 효과 없음) 제거. actor 관측 7번은 항상 0으로 유지(입력 53개, 기존 체크포인트 호환).
- `simulator/m3_env.py`: `reward_version` 분기, `stride_forward`(EMA 판정용), lead cue 상태 3개 제거. `reward_weights`/`reward_options`를 생성자에서 초기화.
- `tools/m3_e2e.py`: `reward_version` 10만 허용(1~9는 snapshot 안내 오류), `gait_cadence_hz`는 더 이상 요구하지 않음, 보상 항목 22개 고정, 학습 루프의 항상 참이던 `v2` 분기 제거, 순위는 `criteria_rank`만 사용, `--config` 기본값 `configs/m3_e2e_v2.json` → `configs/m3_e2e_v13.json`.
- 검증(전부 비트 단위 동일):
  - 고정 정책 rollout(추천 정책 + 노이즈 0.15, 24 env × 1500 스텝, 정리 전/후 코드): v13 walk_020, v13 stop_restart, v13_robust_ft robust, v12_eval_system robust, v11 stop_restart(`step_symmetry: true`), v10h stop_restart. 보상 항목 22개, 총보상, 관측 모두 동일.
  - 학습 smoke: `configs/m3_e2e_v13_smoke.json` walk_020 400 transitions(정리 전 smoke와 비교), robust 단계 400 transitions(정리 전/후 코드 동시 실행). training.jsonl, 평가 CSV 18개, summary.json 동일.
  - config 검증: v10~v13 config 51개 통과. v1~v9 config와 v10g(27개 중 `m3_ppo*` 2개는 원래부터 m3_e2e용이 아님)는 거부됨.
- 문서: README(보상 절, 버전 관리 규칙: 이제 reward 변경은 기본값이 기존 동작인 옵션으로 추가), `docs/M3_E2E.md`(현재 구성 v13, 명령 예시, 이력 안내), AGENTS.md 갱신.

- 추천 정책 영상에 나무 바닥 추가: `myeongyul_runs/m3_e2e_v12k_avg/videos_recommended/std_wood.mp4`(20 s), `cycle_wood.mp4`(36 s). 다른 영상과 같이 `report_avg30`의 평가 궤적(`std_wood`, `cycle_wood`, 각 8/8 통과)을 `rl.evaluation.video`로 렌더링함.

### 2026-12-23 · Claude (영상 개선, 대규모 신뢰도 평가, 팔 자료 조사)
- 영상: `rl/evaluation.py`에 `video_model()` 추가(원본 백업 `myeongyul_runs/code_snapshot_before_video_colors/`). 영상 전용 모델 복사본에서만 배경을 밝은 하늘색 그라데이션으로, 바닥을 60 m × 60 m 체크무늬(한 칸 0.25 m)로 바꾸고, 평가 프로필에 따라 바닥 색을 구분함(기본 회청색, wood 갈색, marble 흰 대리석색, grass 녹색, grass_rough 진한 녹색, slippery 하늘색). 화면 위에 바닥 이름 표시. 물리 모델은 바꾸지 않음. `rl/*.py`가 바뀌었으므로 기존 run은 `--resume` 불가.
- 추천 정책 영상 11개(`myeongyul_runs/m3_e2e_v12k_avg/videos_recommended/`) 재생성. 출처를 `report_avg30`(시스템 옵션 끔)에서 **`report_avg30_system`(v13 기준, 옵션 켬)**으로 바꿈. 이전 `cycle_grass` 영상에는 추정기 오경보로 21 s에 끝난 시도가 들어 있었음.
- 대규모 신뢰도 평가 도구 `tools/m3_reliability.py` 추가(fingerprint 대상 아님): 조건마다 시드 shard를 병렬 실행하고 완주·넘어짐(기울기 ≥ 30°)·추정기 고장 종료·기타 종료, gate 통과, 넘어짐률의 단측 95 % Clopper-Pearson 상한, gate 미달 항목을 집계. 통과한 시도의 trace는 지움.
  ```bash
  python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v12k_avg --config configs/m3_e2e_v13_robust_ft.json \
    --actor myeongyul_runs/m3_e2e_v12k_avg/checkpoints/recommended_actor.jit \
    --output myeongyul_runs/m3_e2e_v12k_avg/reliability_v13_200 --trials 200 --jobs 8
  ```
- 팔 자료 조사(Google Drive 공유 폴더, 읽기만 함): `02_Integrated_Guide.pdf` Part 03(17~19쪽), 구동계 표(11쪽). 확인한 사양: 어깨 Pitch 1축/팔(정책과 별도 규칙으로 제어), 축 부호 −X/−X, 어깨축 높이 329 mm·간격 164 mm(M3 모델과 일치), 모터 XC330-T181-T(23 g, 스톨 0.76 N·m, 무부하 104 rpm, 11.1 V), F 팔 길이(차렷 수직 125 mm, 직선 141.44 mm, 회전반경 128.55 mm), 소켓 27° 굽힘 고정, 소매 48.4 × 70.7 mm, 설계 자세 0°·23°·56°. 시뮬과의 차이는 아래 "다음 작업" 참고.
- 대규모 신뢰도 평가 결과(514 s): std/cycle × 기본·wood·marble 1200회 넘어짐 0, std_grass 1/200(9.9 s), **cycle_grass 15/200**(13회가 재출발 1.1~2.5 s 뒤, 1회 감속 중, 처음 출발에서는 0회). 추정기 고장 종료는 0(고장 복구 옵션 덕분). 8회 평가에서는 cycle_grass 8/8이었음.

### 2026-12-23 · Claude (잔디 지형 변형, 잔디 재출발 미세 조정 준비)
- 실패 분석(`reliability_v13_200/cycle_grass`): 15회 중 13회가 재출발 1.1~2.5 s 뒤. 넘어진 위치가 재출발 지점 3곳(y −2.27, −4.45, −6.65 m)에 몰림(결정적 정책 + 고정 지형). 학습 에피소드는 20 s라 2·3번째 재출발 지점의 지형에서는 재출발을 학습한 적이 없음. 정지 자세는 모든 바닥에서 앞으로 약 8° 기울어 있음(평지 넘어짐 0이라 원인으로 보지 않음, 기록만).
- 백업: `myeongyul_runs/code_snapshot_before_v13b/`.
- `simulator/m3_env.py`: config `terrain_variants`(기본 1 = 기존 지형 하나, 결과 비트 단위 동일 확인)와 `evaluation_terrain_variant`(기본 0). 변형 k는 시드 20261222+k로 만든 높이맵(잔디·거친 잔디). 학습 reset마다 변형을 무작위 선택, 평가는 지정 변형만 사용. `surface_key`에 변형 번호 추가.
- `tools/m3_e2e.py`: 두 키 검증(1..16, 0..63). `tools/m3_reliability.py`: `--terrain-variant`, 체크포인트(.pt) 입력 지원(actor를 jit으로 내보내 평가, 추천 정책 .pt와 .jit 결과 동일 확인).
- 검증: v13_robust_ft robust 단계 rollout(24 env × 1500 스텝) 변경 전후 비트 단위 동일. v13b 설정에서 잔디 변형 8개가 서로 다른 높이맵이고 reset마다 고르게 선택됨. 평가 env는 지정 변형만 만듦. smoke 학습(`configs/m3_e2e_v13b_grass_ft_smoke.json`, --init 추천 정책, robust 400 transitions) 정상.
- 기준선(추천 정책, 학습에 없던 지형 변형 12, 각 200회): std_grass 넘어짐 7, cycle_grass 넘어짐 36(`myeongyul_runs/m3_e2e_v12k_avg/reliability_v13_grass_unseen12/`).
- 구성 `configs/m3_e2e_v13b_grass_ft.json` = v13_robust_ft + `terrain_variants` 8 + robust 프로필에 grass 3개 추가(21개 중 grass 5, grass_rough 2) + cycle 비율 0.5→0.6 + seed 73611. 참고: v12i(잔디 비중 2배)는 잔디는 강해졌지만 0.40과 걸음 대칭이 흔들렸으므로 스냅샷을 대규모 평가로 골라야 함.
  ```bash
  # 1) 미세 조정 학습(2M, 250k마다 snapshots/ 저장)
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13b_grass_ft" --config configs/m3_e2e_v13b_grass_ft.json \
    train --init myeongyul_runs/m3_e2e_v12k_avg/checkpoints/recommended.pt --stage robust --transitions 2000000
  # 2) 스냅샷마다 대규모 평가(학습에 없던 잔디 지형 12, 조건당 100회)
  for s in myeongyul_runs/m3_e2e_v13b_grass_ft/M3_E2E/snapshots/transitions_*.pt; do
    python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13b_grass_ft --config configs/m3_e2e_v13b_grass_ft.json \
      --actor "$s" --output "myeongyul_runs/m3_e2e_v13b_grass_ft/rel_$(basename "$s" .pt)" --trials 100 --jobs 8 \
      --checks std_035,std_040,cycle_035,std_grass,cycle_grass --terrain-variant 12
  done
  ```
- `m3_e2e_v13b_grass_ft` 실행 결과(사용자 실행, 935k에서 사용자 중단): 학습 중 gate 250k 135/168(잔디 40/40, 거친 잔디 14/16, 0.40 0/8 포화 25 %), 500k 25/168, 750k 8/168. 0.35 직진 관절 포화가 17.6 → 19.8 → 21.9 %로 계속 늘어 gate가 무너짐(넘어짐은 거의 없음). 잔디 비중 확대가 기본 걸음을 관절을 세게 쓰는 쪽으로 옮김(v12i와 같은 양상).
- 250k 스냅샷 대규모 평가(조건당 200회, 잔디는 학습에 없던 지형 12, `myeongyul_runs/m3_e2e_v13b_grass_ft/rel_250k_unseen12/reliability.md`): **cycle_grass 넘어짐 15/200(7.5 %, 추천 정책 36/200 → Fisher p = 0.002로 유의하게 감소)**, std_grass 6/200(추천 7/200, 차이 없음), std_035·cycle_035 200/200, **std_040 넘어짐 0이지만 gate 0/200(관절 포화 약 25 %, 추천 정책 16.4 %)**. 잔디 재출발은 좋아졌지만 0.40 m/s 포화가 기준(20 %)을 넘어 추천 정책으로 바로 쓰기 어려움.
- 결정(사용자): B안 = 지형 변형만 넣은 미세 조정. 목표는 "모든 상황에서 전반적으로 문제 없이 수행". 구성 `configs/m3_e2e_v13c_terrain_ft.json` = v13_robust_ft + `terrain_variants` 8 + seed 73711(프로필 비중, cycle 비율, 보상은 추천 정책을 만든 v13 robust 미세 조정과 동일).
- `tools/m3_reliability.py --checks report`: 종합 평가와 같은 23개 조건을 한 번에 지정.
  ```bash
  # v13c 미세 조정(2M, 250k마다 snapshots/)
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13c_terrain_ft" --config configs/m3_e2e_v13c_terrain_ft.json \
    train --init myeongyul_runs/m3_e2e_v12k_avg/checkpoints/recommended.pt --stage robust --transitions 2000000
  # 스냅샷 1단계 선별(23개 조건 x 16회, 잔디는 학습에 없던 지형 12)
  python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13c_terrain_ft.json \
    --actor myeongyul_runs/m3_e2e_v13c_terrain_ft/M3_E2E/snapshots/transitions_000250000.pt \
    --output myeongyul_runs/m3_e2e_v13c_terrain_ft/screen_250k --checks report --trials 16 --jobs 8 --terrain-variant 12
  ```
- v13c 학습 중 gate(잔디는 원래 지형 16회): 250k 138/144(0.40 8/8, 포화 0.35 12.7 %·0.40 17.0 %), 500k 142(0.40 5/8), 750k 120, 1.0M 126, 1.25M 124, 1.5M 134(0.40 0/8, 포화 22.3 %). 0.40 포화가 후반에 다시 늘어나는 경향.
- 23개 조건 선별(조건당 16회, 잔디는 학습에 없던 지형 12): 추천 정책 넘어짐 4/368(모두 cycle_grass, 12/16 완주), **v13c 250k 넘어짐 0/368**(cycle_grass 16/16, gate 미달은 std_040 충격 3회와 cycle_weak_drive 구간 포화 3회뿐). 결과: `myeongyul_runs/m3_e2e_v12k_avg/screen_recommended_unseen12/`, `myeongyul_runs/m3_e2e_v13c_terrain_ft/screen_250k/`.
- 사용자 지시: 다음 개선 단계에서 팔 동작 구현을 함께 진행(계획은 "다음 작업" 0-1).
- 사용자 지시: 팔 구현은 보류. v13c 분석 후 관절 포화 개선(포화 비용 상향, 관절별 가중)을 다음 작업으로 진행. 0.40 m/s 포화 관절: 추천 정책 허리 yaw 16.4 %·왼 고관절 pitch 16.3 %·왼 고관절 roll 16.0 %, v13c 1.75M 허리 yaw 23.7 %·왼 고관절 roll 19.6 %.
- v13c 스냅샷 23개 조건 선별(조건당 16회, 학습에 없던 잔디 지형 12) 넘어짐: 250k 0, 500k 0, 750k 1, 1.0M 7, 1.25M 4, 1.5M 1, 1.75M 5, 2.0M 2. 후반으로 갈수록 0.40 포화·약한 구동이 무너짐(1.0M 이후 cycle_weak_drive 0/16).
- 200회 정밀 확인(잔디는 지형 12; 추천 정책 기준선 포함):

  | 조건 | 추천 정책 | v13c 250k | v13c 500k |
  |---|---|---|---|
  | std_grass 넘어짐 | 7/200 | 6/200 | **0/200** |
  | cycle_grass 넘어짐 | 36/200 | **3/200** | 7/200 |
  | std_035, cycle_035, cycle_low_voltage | 200/200 | 200/200 | 200/200 |
  | std_040 gate | **198/200** | 180/200(충격 20) | 161/200(충격 39) |
  | cycle_weak_drive gate | **200/200** | 168/200(구간 포화) | 193/200 |

  잔디는 크게 좋아졌지만 0.40 착지 충격과 약한 구동 여유가 줄어 어느 스냅샷도 모든 조건에서 추천 정책 이상은 아님 → 추천 정책 유지. 결과: `myeongyul_runs/m3_e2e_v13c_terrain_ft/rel_{250k,500k}_unseen12/`, `myeongyul_runs/m3_e2e_v12k_avg/reliability_v13_040_weak/`.
- 관절 포화 개선 구현(백업 `myeongyul_runs/code_snapshot_before_v13d/`): reward 옵션 `saturation_joint_weights`(관절 13개 배율, 기본 꺼짐). 포화 배열 열 순서가 행동 순서(0 = 허리 yaw)와 같음을 관절별 단독 명령으로 확인. rollout 검증: 옵션 끄면 변경 전과 비트 단위 동일, 켜면 포화 항목만 바뀜(허리 2·고관절 roll 1.5에서 포화 비용 합 1.21배), 나머지 21개 항목 동일.
  ```bash
  # A: 관절별 포화 가중
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13d_satjoint_ft" --config configs/m3_e2e_v13d_satjoint_ft.json \
    train --init myeongyul_runs/m3_e2e_v13c_terrain_ft/M3_E2E/snapshots/transitions_000500000.pt --stage robust --transitions 1500000
  # B: 포화 비용 전체 상향
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13d_sat22_ft" --config configs/m3_e2e_v13d_sat22_ft.json \
    train --init myeongyul_runs/m3_e2e_v13c_terrain_ft/M3_E2E/snapshots/transitions_000500000.pt --stage robust --transitions 1500000
  ```

- `m3_e2e_v13d_satjoint_ft`(A: 관절별 포화 가중, v13c 500k에서 1.5M, 사용자 실행) 결과: 0.40 허리 yaw 포화는 2.4~5.6 %로 크게 줄었지만(v13c 1.75M 23.7 %) 학습 중 gate 250k 134 → 1.5M 101/144, 약한 구동은 모든 평가에서 0/8(왼 무릎·왼 발목 pitch 구간 포화 17~24 %로 부담 이동), 학습 지형 잔디도 1.0M 이후 8~10/16. 23개 조건 선별(학습에 없던 잔디 지형 12): 250k 넘어짐 10/368(std_grass 7, cycle_grass 3, weak_drive 0/16), 500k 11/368(std_grass 4, cycle_grass 7, weak_drive 0/16). 출발점 v13c 500k(넘어짐 0/368)보다 나쁨. 해석: 정책이 고르지 않은 지형에서 허리 회전으로 균형을 잡는데, 허리를 막자 그 수단이 사라지고 다리로 부담이 몰림. **A안 폐기.** 다음 후보는 B안(`configs/m3_e2e_v13d_sat22_ft.json`, 포화 비용 전체 15 → 22).

### 2026-12-23 · Claude (전권 진행: 포화 B안, 가중치 평균, 고장 중 명령 유지 → 새 추천 정책)
- B안(`m3_e2e_v13d_sat22_ft`, 포화 비용 22, v13c 500k에서 1.5M, Claude 실행): gate 134 → 125 → 124 → 128 → 102 → 23/144, 1.5M은 평균 20 s 만에 넘어짐. 250k 선별(직전 명령 유지 옵션 켬): 약한 구동 0/16, 패킷 손실 넘어짐 2/16 → 탈락. A안·B안 모두 포화 비용만으로는 해결되지 않음.
- 가중치 평균(이전 추천 정책 : v13c 500k): 23개 조건 × 16회 넘어짐 70:30 1, 50:50 0, 30:70 0(약한 구동 9/16). 50:50 200회: 잔디 직진 2, 정지·재출발 4로 좋았지만 패킷 손실 정지·재출발 14/200 넘어짐(이전 정책 7/200).
- 패킷 손실 넘어짐 분석: 대부분 넘어지기 0.2~0.6 s 전에 추정기 FAULT 5스텝(0.1 s)이 있었고, 그동안 행동이 0(기본 자세)으로 바뀜. → `fault_hold_action` 옵션 추가(백업 `myeongyul_runs/code_snapshot_before_fault_hold/`, 끄면 rollout 비트 단위 동일). 이전 정책 7 → 2, 50:50 14 → 7. 남은 경우는 재출발 0.9 s 뒤 다리 자기 접촉(FAULT 없음).
- 60:40·70:30 200회(옵션 켬): 60:40 drop 5, cycle_grass 8, std_grass 1, weak 200/200, std_040 200/200 / 70:30 drop 7, cycle_grass 7, std_grass 6. → **60:40 채택.** 종합 평가 184/184, 23개 조건 선별 넘어짐 1/368, 걸음 판정 0.20 m/s만 경계선.
- 산출물: `myeongyul_runs/m3_e2e_v13e_avg/`(rec{30,50,60,70}_*.pt, checkpoints/recommended.pt·_actor.jit, videos_recommended/ 11개, report_rec60_hold/, screen_*, rel_*), 구성 `configs/m3_e2e_v13e_terrain_hold_ft.json`.
  ```bash
  # 새 추천 정책 종합 평가
  python -B tools/m3_report.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13e_terrain_hold_ft.json \
    --actor myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended_actor.jit --output myeongyul_runs/m3_e2e_v13e_avg/report_rec60_hold --jobs 6
  ```

- 확인 실험 `m3_e2e_v13f_hold_ft`(새 추천 정책에서 `configs/m3_e2e_v13e_terrain_hold_ft.json`로 500k): gate 250k 128/144, 500k 104/144, **0.40 m/s 두 시점 모두 0/8**(새 추천 정책은 200회 중 200 통과). 짧은 미세 조정도 곧바로 0.40 여유를 깎음 → 채택하지 않음, **추천 정책은 `m3_e2e_v13e_avg` 60:40 유지.** 결론: 지금 구조에서 robust 미세 조정은 잔디·외란 쪽 이득과 0.40 포화 여유를 맞바꾸는 경향이 반복되므로, 다음 개선은 미세 조정 반복보다 (1) 학습 중 0.40·약한 구동 비중이나 gate를 강화한 처음부터 학습(v13 e2e + 지형 변형 + 고장 중 명령 유지), (2) 허리 모터 등 하드웨어 여유 검토가 우선.
- 0.20 m/s 걸음 대칭 확인: 65:35 평균(`myeongyul_runs/m3_e2e_v13e_avg/rec65_terrain35.pt`)도 0.20 판정 asym(걸음 시간·보폭 차이 7.6/7.4 %, 60:40은 8.1/6.9 %), 0.25는 둘 다 OK. 비율 조정으로는 바뀌지 않아 **60:40 유지로 마무리.** 0.20 대칭과 패킷 손실 중 재출발 접촉(5/200)은 다음 처음부터 학습 단계의 과제로 남김.
- 처음부터 학습 시작(Claude, goal 진행): `configs/m3_e2e_v13g_e2e.json` = v13 e2e + `terrain_variants` 8 + `fault_hold_action` + `save_evaluation_checkpoints`(seed 73521 유지). robust 통과 시 자동 종료.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13g_e2e" --config configs/m3_e2e_v13g_e2e.json train --transitions 14000000
  ```
- 처음부터 학습 1차(`myeongyul_runs/m3_e2e_v13g_e2e_failed_rng`, 7.4M에서 Claude 중단): walk_020에서 걷기를 찾지 못함(에피소드 약 1 s, gate 0/8 지속; 같은 seed의 v12 e2e는 1M부터 걷기 시작). 무작위 행동 rollout은 v12·v13·v13g 모두 같은 양상이라 환경 버그는 아님. 원인: `terrain_variants` > 1이면 잔디가 없는 단계에서도 reset마다 지형 번호를 뽑아 난수 흐름이 바뀌었고, 처음부터 학습의 걷기 발견은 이런 차이에 민감함. **수정**(백업 `myeongyul_runs/code_snapshot_before_variant_rng/`): 고르지 않은 바닥 행에서만 지형 번호를 뽑음 → walk_020에서 v13과 v13g rollout 비트 단위 동일. (v13c·v13d·v13f run의 난수 흐름과는 달라짐, 정리 전 코드는 백업에 있음.) 2차를 같은 명령으로 재시작.
- 처음부터 학습 2차(`myeongyul_runs/m3_e2e_v13g_e2e_failed_2nd`, 2.1M에서 Claude 중단): 난수 수정 뒤에도 2M까지 에피소드 0.93 s, walk_020 gate 0/8(v12 e2e는 1.5M에 4.7 s, 2M에 20 s). walk_020에서 v13g와 v13은 비트 단위로 같으므로 **v13 설정(= v12 + `fault_recovery_steps` + `gyro_boot_calibration`) 자체가 seed 73521로 처음부터 걷기를 찾지 못한다**는 뜻. 부팅 보정이 reset마다 난수를 추가로 뽑아 학습 경로를 바꾸는 것이 가장 유력한 원인(시스템 옵션은 v12 e2e 이후 미세 조정·평가에서만 검증됨). **처음부터 학습 파이프라인으로 확인된 설정은 아직 v12뿐.** 추천 정책은 `m3_e2e_v13e_avg` 60:40 유지로 goal 마무리.

- 부팅 보정 난수 분리(백업 `myeongyul_runs/code_snapshot_before_bootcal_rng/`): config `boot_calibration_own_rng`(기본 false = 기존 run 불변)가 켜지면 부팅 보정 잡음을 전용 생성기(seed + 7000003)에서 뽑음. walk_020 300스텝 뒤 주 난수 상태가 v12와 같음(v13g는 다름) 확인. 구성 `configs/m3_e2e_v13h_e2e.json`(= v13g + 이 옵션, seed 73521), `configs/m3_e2e_v13h_e2e_seed2.json`(seed 20261223). 두 seed를 동시에 처음부터 학습해 걷기 발견(2M 전후 에피소드 길이)부터 확인.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13h_e2e" --config configs/m3_e2e_v13h_e2e.json train --transitions 14000000
  ```
- v13h 처음부터 학습: seed 73521은 1.5M까지 에피소드 약 1 s로 걷기를 못 찾아 중단(`myeongyul_runs/m3_e2e_v13h_e2e_failed_seed73521`; 주 난수는 v12와 같아도 실패 → 부팅 보정된 자이로 관측·고장 복구 자체가 이 seed의 초반 경로를 바꿈). **seed 20261223(`myeongyul_runs/m3_e2e_v13h_e2e_seed2`)은 1.5M 2.9 s → 2.25M 11.8 s → 약 2.5M에 walk_020 통과**: 시스템 옵션 + 지형 변형 + 고장 중 명령 유지를 켠 처음부터 학습이 작동함을 확인(seed에 민감). 계속 학습 중.
- v13h seed2 처음부터 학습 결과(`myeongyul_runs/m3_e2e_v13h_e2e_seed2`, 12.5M에서 Claude 중단): walk_020 2.5M, walk_025, walk_030 5.5M, walk_035, walk_0375 6.5M, walk_040 7.8M, stop_restart 10.25M 통과 → **시스템 옵션 + 지형 변형 + 고장 중 명령 유지 설정의 처음부터 학습 파이프라인이 끝까지 작동함을 확인**(v12보다 단계별로 느리고 seed에 민감). robust gate는 31·17·11·82·26·103·15/112로 불안정, 2회 연속 통과 못함. best_robust(12.25M, 103/112) 23개 조건 선별: 넘어짐 15/368(cycle 여러 외란에서 1~3회, std_grass 3) → 추천 정책(60:40, 1/368)보다 나빠 **채택 안 함.**
- goal 마무리: 추천 정책은 `myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt` 유지. 다음 과제: robust 단계 불안정(처음부터 학습 시 robust 평가가 크게 출렁임 → robust 학습률 감소나 patience·best 선택 기준 강화), 0.20 m/s 대칭, 패킷 손실 재출발 접촉.
- 저학습률 미세 조정 `m3_e2e_v13i_lowlr_ft`(`configs/m3_e2e_v13i_lowlr_ft.json` = v13e + 학습률 5e-5·max 1e-4, 125k마다 평가, 추천 정책에서 750k): gate 130·128·124·116·128·128/144, 0.40은 125k부터 0/8(포화 21.5 %, 충격 1.82), 750k에서 8/8(포화 19.3 %). 750k 200회: std_040 198, cycle_drop 넘어짐 11, cycle_grass 1, std_grass 3, **cycle_weak_drive 2/200**(구간 포화). → 채택 안 함. **결론: 현재 보상 구조에서는 robust 미세 조정이 학습률과 상관없이 관절 포화 여유를 먼저 깎음.** 다음 개선은 포화를 학습 중 제약(예: 포화가 기준에 가까우면 큰 벌점, 약한 구동·저전압 프로필 비중 상향, 스냅샷 선택에 포화 포함)으로 다루거나 하드웨어 여유를 늘리는 구조적 변경이 필요.
- 포화 제약 옵션 `saturation_barrier`(백업 `myeongyul_runs/code_snapshot_before_sat_barrier/`): 관절별 포화 이동평균(τ 2 s)이 기준을 넘으면 ((ema − 기준)/0.10)² 합을 포화 항목에 추가. 끄면 비트 단위 동일, 켜면 포화 항목만 바뀜. `m3_e2e_v13j_barrier_ft`(기준 0.18, 추천 정책에서 750k): 0.40 포화 21.7 → 31.5 %로 오히려 증가, gate 85 → 0/144, 약한 구동 계속 0/8 → **실패.**
- 가설: 가중치 평균 정책이나 바뀐 보상으로 시작하는 미세 조정은 critic이 맞지 않아 첫 정책 기울기가 잘못됨(v13f·v13i·v13j 모두 첫 평가부터 0.40 붕괴). → `critic_warmup_updates`(백업 `myeongyul_runs/code_snapshot_before_critic_warmup/`, `rl/m3_ppo.py`): 처음 N번 업데이트는 critic만 학습, 그동안 학습률 유지. 끄면 학습 로그 비트 단위 동일(v13 smoke). 시험: `configs/m3_e2e_v13k_warmup_ft.json`(= v13e + 예열 20 업데이트, 125k마다 평가), 추천 정책에서 750k.
- critic 예열 결과(`m3_e2e_v13k_warmup_ft`): gate 117·132·123·125·115·118/144, 0.40은 250k 6/8·375k 7/8 외 0/8, 약한 구동 125k 3/8 이후 0/8, 잔디(학습 지형) 375k 이후 16/16. 0.40 포화가 예열 직후(actor 업데이트 5번) 이미 23.3 %. 추천 정책은 같은 평가에서 0.40 포화 15.2 %, 약한 구동 11.0 %로 여유가 있으므로, **robust 단계 보상의 최적점 자체가 gate가 허용하는 포화보다 높은 쪽에 있다**(critic 불일치만의 문제가 아님). 포화 비용 상향(B)·관절별 가중(A)·barrier도 모두 실패 → 다음은 robust 보상 항목 중 포화를 키우는 요인(충격·tracking·roll·외란 프로필 구성) 분석과 gate 지표를 직접 반영하는 보상 설계가 필요. 추천 정책은 60:40 유지.
- 원인 분석: 같은 robust rollout(확률적 행동)에서 보상 항목 비교 — 포화가 큰 정책(v13k 125k)이 추천 정책보다 학습 보상 총합이 낮음(0.40: −0.089 vs −0.072, 전 속도: −0.032 vs −0.014)이고 넘어짐도 많음. **보상이 포화 큰 걸음을 선호하는 것이 아니라, PPO 업데이트가 보상이 더 낮은 쪽으로 정책을 옮김**(앞의 "보상 최적점" 가설 기각). mirror loss·학습 중 포화 통계는 미세 조정 간 차이 없음. 첫 업데이트 KL은 0.06~0.13(목표 0.01)이었지만 저학습률 run(첫 KL 0.019)도 같은 붕괴 → 첫 스텝 크기도 주원인 아님.
- 가중치 평균이 포화를 낮추는 정규화 효과(평균 15.2 % < 원본 16.4 %)에 착안한 스냅샷 평균(SWA, v13k 375k~750k 평균) 시험: 단독은 약한 구동 0/100·0.40 0/100, 추천 정책과 50:50도 약한 구동 4/100 → 실패.
- **이번 goal 정리**: 추천 정책 `m3_e2e_v13e_avg` 60:40 유지. 이 정책 위에서 미세 조정으로 강건성을 더 올리는 시도(일반, 잔디 강조, 포화 가중·상향·barrier, 저학습률, critic 예열, SWA)는 모두 0.40 m/s·약한 구동의 결정적 포화 여유를 지키지 못함. 결정적 평가(평균 행동)와 확률적 학습 rollout의 차이가 핵심일 가능성이 큼(학습은 확률적 행동의 보상을 올리지만 평균 행동의 포화 여유는 관리하지 않음) → 다음 과제: 평균 행동 rollout을 학습 신호나 체크포인트 선택에 직접 넣는 방법(예: 평가 기반 early stopping을 포화 기준으로, 결정적 rollout 비율 추가), 행동 std 하한 조정.
- **행동 노이즈 가설 확인**: `m3_e2e_v13l_lowstd_ft`(`configs/m3_e2e_v13l_lowstd_ft.json` = v13k + `min_action_std` 0.02·`max_action_std` 0.04, 추천 정책의 std 약 0.077을 0.04로 묶음, 500k): gate 133·137·137·**141**/144, 0.40 m/s 모든 시점 8/8(포화 16.6~17.8 %), 약한 구동 500k 8/8. **처음으로 미세 조정이 결정적 포화 여유를 지킴** → 학습 노이즈와 결정적 평가의 차이가 미세 조정 붕괴의 주원인. 다만 500k 200회(학습에 없던 잔디 지형 12): std_040 200, weak 198, drop 넘어짐 4, cycle_grass 11, **std_grass 13**(추천 정책 1) → 잔디 일반화가 나빠져 채택 안 함. 추천 정책과 50:50: weak·0.40 200/200, drop 6, cycle_grass 4, std_grass 9 → 혼재라 채택 안 함.
- 다음 과제(갱신): 저노이즈(`max_action_std` 0.04) 미세 조정을 기본 방법으로 삼고 잔디 일반화를 함께 지키기(지형 변형 수 늘리기, 학습에 없던 지형으로 스냅샷 선택). 추천 정책은 `m3_e2e_v13e_avg` 60:40 유지.
- 저노이즈 재검증: 지형 변형 16(`m3_e2e_v13m_lowstd_terrain16_ft`) → 약한 구동 전 구간 0/8, 0.40 포화 22 %대로 실패. 시드만 바꾼 v13l(`m3_e2e_v13l_lowstd_ft_seed2`)은 학습 중 gate 134 → 139/144, 0.40 모든 시점 8/8로 v13l과 비슷했지만, **500k 200회(학습에 없던 잔디 지형 12): std_grass 넘어짐 46, cycle_grass 29, weak gate 113/200(넘어짐 11), drop 17** → 매우 나쁨. **정정: "저노이즈가 미세 조정 붕괴를 막는다"는 앞의 결론은 학습 중 gate(조건당 8회, 학습 지형)에서만 맞았고 대규모·학습에 없던 지형 평가로는 확인되지 않음.** 학습 중 gate는 미세 조정 선택에 쓸 수 없을 만큼 대규모 평가와 어긋남.
- 최종(이번 goal): 추천 정책 `m3_e2e_v13e_avg` 60:40 유지. 이 세션에서 확인된 것: (1) 지형 변형 + 가중치 평균으로 잔디 일반화 크게 개선, (2) 고장 중 명령 유지로 패킷 손실 넘어짐 감소, (3) 시스템 옵션을 켠 처음부터 학습이 stop_restart까지 작동(seed 의존), (4) 추천 정책 위 미세 조정은 여러 방법 모두 대규모 평가에서 추천 정책을 넘지 못함, (5) 학습 중 8회 gate는 신뢰도가 낮아 스냅샷 선택은 반드시 대규모 평가로 해야 함.
- 스냅샷 선택 신뢰도 개선(설정만): `configs/m3_e2e_v13n_select_ft.json` = v13e + 학습 중 평가 잔디를 학습에 없던 지형(`evaluation_terrain_variant` 12) + 평가 seed 8개(조건당 16회). smoke(--init 추천 정책, robust 200 transitions) 정상. 앞으로 미세 조정은 이 설정을 기준으로 하고, 최종 선택은 `tools/m3_reliability.py` 200회로.
- 0.20 m/s 비대칭 재측정(추천 정책, seed 16개 × 2 = 32회): gate 32/32 통과, 시행별 걸음 시간 좌우 차이 6.1~8.0 %(평균 6.9 %, 8 % 초과 0회). 걸음 판정 표의 요약값 7.4/7.4 %도 기준 아래이나 판정 도구가 일부 시행 기준으로 asym 표시를 냄 → 8회 평가의 8.1 %는 표본 변동, 실질 문제 아님으로 정리.
- 처음부터 학습 시드 의존성(`configs/m3_e2e_v13h_e2e_seed3.json`, seed 31415, 2.75M까지): 에피소드 1.5M 2.1 s → 1.75M 6.9 s → 2.0M 16.1 s → 2.25M 20 s로 **걷기 발견**(2.75M에 walk_020 gate는 아직 미통과, seed2는 2.5M 통과). 시스템 옵션을 켠 설정에서 걷기 발견은 3개 seed 중 2개(seed 73521만 실패). 남은 과제: robust 단계 안정화, 패킷 손실 재출발(5/200).
- 패킷 손실 재출발 시험: 패킷이 빠진 스텝에서도 추정기 예측 상태로 계산한 정책 출력을 쓰는 옵션(`missing_use_policy`) → 추천 정책 cycle_drop 넘어짐 5/200으로 변화 없음(delay·cycle_035 200/200). 효과 없어 코드는 되돌림(백업 `myeongyul_runs/code_snapshot_before_missing_policy/`). 남은 넘어짐(재출발 0.9 s 뒤 다리 자기 접촉)은 정책 학습 쪽 과제.

### 2026-12-23 · Claude (goal: 과제 1번부터 순서대로)
- **1. 실기 배포 준비**: `deploy/m3_runtime.py`(numpy 정책 + 상태 추정기 + 명령 램프 + 부팅 자이로 보정 + 고장 복구·고장 중 명령 유지 + 패킷 누락 시 명령 유지, torch·MuJoCo 불필요), `tools/export_deploy.py`(번들 생성), `tools/check_deploy.py`(폐루프 비교). 번들: `myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle/`. 검증: 런타임에 torch 정책을 넣으면 시뮬레이션 제어기와 행동·추정 상태 비트 단위 동일(정지·재출발 drop·grass·nominal, 직진 nominal, 각 2 seed, 결과 8/8 일치). numpy 정책은 torch와 3e-7 이내. 실기 절차는 `docs/FIELD_TEST.md` 6절. 실기 시험 자체는 로봇이 필요해 미실시.

- **2. 패킷 손실 재출발**: `configs/m3_e2e_v13o_drop_ft.json`(v13n + robust 프로필에 drop 3개 추가, cycle 0.6, 500k). 학습 중 drop 64/64였지만 125k 단독은 200회 drop 넘어짐 10(악화). 추천 정책과 50:50 평균(`myeongyul_runs/m3_e2e_v13e_avg/rec50_drop250k.pt`): drop 3/200(추천 5), weak·0.40 200/200, 잔디는 지형별 편차가 커서 지형 12·13·14 합산(각 600회) 비교: 잔디 직진 14 vs 추천 3, 잔디 정지·재출발 13 vs 25, 잔디 합 27 vs 28 → 추천 정책과 사실상 동등. 75:25는 drop 4, std_grass 11(지형 12). 결론: 패킷 손실 넘어짐 5 → 3은 유의하지 않아 추천 정책 유지. **지형 하나로 비교하면 결론이 뒤집힘**(추천 정책 cycle_grass: 지형 12 8, 13 16, 14 1).
- **3. 평가 신뢰도**: `evaluation_terrain_variants`(목록, 평가 env가 seed % 길이로 지형 선택; 백업 `myeongyul_runs/code_snapshot_before_eval_variants/`), `tools/m3_reliability.py --terrain-variant 12,13,14`. `configs/m3_e2e_v13n_select_ft.json`에 [12,13,14] 반영. 검증: 정책 6개를 학습에 안 쓴 지형 61·62·63에서 5개 핵심 조건 × 16회로 평가 → 통과 합계 순위 rec50drop 79, rec60 78, v13c500 76, drop125 75, v13c250 72, lowstd2 72. 200회 평가의 상·하위와 일치(넘어짐 수는 16회로 0~4라 순위 구분 불가). **선택 기준 = 여러 학습 외 지형에서 핵심 조건 통과 합계**(최종은 200회 × 여러 지형).
- **4. 관절 포화 여유·하드웨어**: config `extra_profiles`(임의 외란 프로필, 백업 `myeongyul_runs/code_snapshot_before_extra_profiles/`; `tools/m3_e2e.py eval`도 허용) + `configs/m3_e2e_v13e_margin_sweep.json`. 추천 정책, 0.35 m/s, 각 100회(`myeongyul_runs/m3_e2e_v13e_avg/margin_sweep*`):
  | 조건 | 정지·재출발 | 직진 |
  |---|---|---|
  | 모터 힘 90 %(weak_drive) | 200/200 | – |
  | 85 % | 통과 0, 넘어짐 0(구간 포화) | – |
  | 80 % | 넘어짐 75 | 통과 0, 넘어짐 0(포화) |
  | 75 %, 70 % | 넘어짐 100 | 70 %: 넘어짐 100 |
  | 전압 10.0 V / 9.5 V | 99 / 0(포화, 넘어짐 0) | – |
  | **12 V 공급** | 100/100 | – |
  | 12 V + 힘 85 % | **100/100** | – |
  | 12 V + 힘 80 % | 통과 30, **넘어짐 0** | 99/100 |
  포화가 큰 관절(힘 85 %): 왼 무릎(XM430) 15.4 %, 좌우 고관절 roll(XC430) 13 %, 허리 yaw(XL430) 12.6 %. **결론: 시뮬레이션 기준 모터 힘 여유는 약 15 %. 모터 전원을 12 V로 안정화하면(예산안의 12 V DC-DC) 힘 80 %까지 넘어짐 0.** 하드웨어 권고: 모터 전원 12 V 유지(배터리 전압 강하 영향 차단), 실기 서보 토크가 사양의 85 % 이상인지 확인, 무릎·고관절 roll 발열 감시.
- **5. 미세 조정 표준 절차**(오늘 실험에서 가장 안정적이었던 방식): ① 현재 추천 정책에서 robust 미세 조정(`configs/m3_e2e_v13n_select_ft.json` 기반, 250k~500k만) → ② `tools/average_policies.py --out X.pt recommended.pt:0.5~0.7 snapshot.pt:0.5~0.3`(추천 정책 60:40을 비트 단위로 재현 확인) → ③ `tools/m3_reliability.py --terrain-variant 61,62,63`로 핵심 조건 × 16회 통과 합계로 후보 선별 → ④ 상위 후보를 조건당 200회 × 지형 12·13·14로 확인, 모든 조건에서 현재 이상일 때만 교체. 미세 조정 단독 스냅샷은 대규모 평가에서 한 번도 추천 정책을 넘지 못했음.
- **6. 팔 구현(임시값)**: `simulator/m3_env.py`에 config `arm_model: "f_arm"`(+`arm_mass_kg`, 기본 0.045 = D314 팔 임시값; 백업 `myeongyul_runs/code_snapshot_before_arm_model/`): 팔 프록시를 F 팔(어깨축→장갑 끝 141 mm, 차렷 수직 125 mm, 손 안쪽 30 mm·앞 59 mm, 반지름 24 mm 캡슐)로 교체, 질량·관성(막대 근사) 반영, 어깨 토크를 XC330-T181-T 토크-속도 한계(스톨 0.76 N·m, 무부하 10.9 rad/s)로 제한. 프로필 `arm_gestures`(설계 자세 0°·23°·56°를 0.5~2.5 s마다 선택, 2 rad/s). 끄면 rollout 비트 단위 동일. 영상(`rl/evaluation.video(..., arm_mass=)`)에도 설계 팔 표시: `myeongyul_runs/m3_e2e_v13e_avg/videos_farm/cycle_arm_gestures_farm.mp4`. 평가(`configs/m3_e2e_v13e_farm_eval.json`, 추천 정책, 각 100회, 잔디는 지형 12·13·14): std_035·cycle_035·std_arm_gestures·cycle_arm_gestures·cycle_arms 100/100, std_040 99(충격 1), cycle_grass 97(넘어짐 3) → **설계 팔(+42 g)에서도 재학습 없이 걸음.** 남은 것: 실제 팔 질량·CAD(기계팀), 소매-허벅지 충돌은 아직 계산 안 함(팔 충돌 비트는 기존 프록시와 같음).
- **7. robust 단계 불안정**: `configs/m3_e2e_v13p_robust_stable.json`(= v13h seed2 + max_lr 1e-4 + critic 예열 20 + 평가 지형 12·13·14 + 평가 seed 8개), seed2의 best_stop_restart에서 robust 2.5M. gate 165·54·44·97·61·102·115·155·16·195/224 → 평가를 조건당 16회로 늘려도 출렁임. 2.25M(16/224) 분석: 넘어짐 206회가 모두 2·3·4번째 재출발 1~2 s 뒤(처음 출발은 0) → **원인은 결정적 재출발이 업데이트마다 되고/안 되고 뒤집히는 것**(평가 잡음이 아님). 후반 스냅샷 평균(SWA 1.75~2.5M): 23개 조건 × 16회(지형 61~63) 넘어짐 88/368(악화), 마지막 2.5M: 17/368(통과 350/368), 추천 정책은 1/368. → 대응: robust 단계는 매 평가 스냅샷을 대규모 평가로 골라야 함(`save_evaluation_checkpoints` + `tools/m3_reliability.py`). 재출발 자체를 안정화하는 학습 장치는 미해결.
- **8. 처음부터 학습 시드 의존성**: 시스템 옵션 설정(`configs/m3_e2e_v13h_e2e_seed*.json`)에서 seed 4개 중 3개가 걷기 발견(seed2 2.5M에 walk_020 통과, seed4 27182: 1.5M 4.5 s → 1.75M 20 s, 2.75M에 walk_025, seed3 31415: 2.25M에 20 s), seed 73521만 실패. **운영 규칙: 2M까지 에피소드 길이가 2 s 미만이면 seed를 바꿔 다시 시작**(걷기를 찾은 seed는 모두 1.75~2.25M 사이에 20 s에 도달).
- goal(과제 1~8번 순서대로) 정리: 1 배포 번들·런타임(비트 단위 검증), 2 패킷 손실 강조 평균(5 → 3, 유의하지 않아 추천 정책 유지), 3 여러 지형 평가·선택 기준 검증, 4 모터 힘 여유 15 %·12 V 공급 시 80 %까지 넘어짐 0, 5 미세 조정 표준 절차·평균 도구, 6 설계 팔(임시 45 g)·인사 동작 구현(재학습 없이 100/100), 7 robust 불안정 원인 = 결정적 재출발 뒤집힘(대규모 평가로 스냅샷 선택), 8 seed 3/4 걷기 발견·재시작 규칙. 추천 정책은 `m3_e2e_v13e_avg` 60:40 유지.
- **7 보강 — 재출발 안정화 학습 장치**: `rl/m3_ppo.py` config `low_noise_env_fraction`/`low_noise_scale`(기본 꺼짐, 끄면 학습 로그 비트 단위 동일; 백업 `myeongyul_runs/code_snapshot_before_low_noise_envs/`): 앞쪽 f 비율의 환경은 탐색 노이즈를 s배로 줄여 결정적 행동에 가까운 rollout을 학습에 섞음. `configs/m3_e2e_v13q_lownoise_envs.json`(= v13p + f 0.3, s 0.3), seed2 best_stop_restart에서 robust: gate 159·145·185·91·187·198/224로 **출렁임이 크게 줄고(최저 16 → 91) 1.5M에 2회 연속 통과로 자동 종료**(v13p는 2.5M까지 미통과), 0.40 모든 평가 16/16. 단 best_robust의 23개 조건 × 16회(지형 61~63): 통과 344/368, 넘어짐 22(지연·backlash 등) vs 추천 정책 366/368, 넘어짐 2 → 추천 정책 유지. 처음부터 학습 파이프라인의 robust 단계에는 이 옵션을 쓰는 것을 권장.
- **2 보강 — 패킷 손실 재출발 원인 분석**(Fable 5.2 분석 시도는 사용 크레딧 필요로 중단, 직접 분석): 실패 trace 10건 모두 2·3번째 재출발(20·30 s) 0.74~0.84 s 뒤 다리 자기 접촉, 그때 오른 고관절 roll 0.30~0.35 rad(17~20°); 7건은 재출발 뒤 패킷 누락이 아예 없음 → 재출발 직후 누락이 원인이 아님. 60 seed × 2(120회) 재측정: 넘어진 3회의 재출발 직전(20 s) 방향 추정 오차 평균 1.12° vs 성공 117회 0.41°, 옆 위치 오차·누적 누락 수는 차이 없음 → 앞선 누락으로 쌓인 방향 추정 오차를 재출발 첫걸음에서 바로잡으려는 큰 고관절 동작이 유력(표본 3회라 약한 근거). 후보 대책: 정지 중 방향 기준 재설정, 재출발 첫걸음 동안 방향 오차 반영 완화(학습 필요).
- 저노이즈 환경 섞기를 추천 정책 미세 조정에 적용(`configs/m3_e2e_v13r_lownoise_ft.json` = v13o drop 강조 + f 0.3·s 0.3, 500k): gate 255·251·190·120/336, 0.40 m/s 모든 평가 0/16 → 채택 안 함. 이 옵션은 처음부터 학습의 robust 단계 안정화(v13q)에는 효과가 있었지만, 가중치 평균 정책의 미세 조정에는 도움이 되지 않음(평균 정책의 결정적 포화 여유가 첫 업데이트부터 깎이는 문제는 그대로).
- goal(과제 1~8번 순서대로) 최종: 로봇 실기 시험(1번)은 실제 로봇이 있어야 해 시뮬레이션 쪽 준비(배포 번들·비트 단위 검증)까지만 가능. 2번 원인 분석·5 → 3(유의하지 않음), 7번 robust 단계는 저노이즈 환경 섞기로 안정화(처음부터 학습), 8번은 seed 3/4 발견 + 재시작 규칙. 추천 정책은 `m3_e2e_v13e_avg` 60:40 유지.
- 2번 대책 시험 — 재출발 순간 추정기 방향 기준을 현재 추정 방향으로 재설정(`restart_heading_reset`): 추천 정책 cycle_drop 넘어짐 6/200(이전 5/200), cycle_035·cycle_bias 200/200, cycle_grass(지형 12·13·14) 넘어짐 9 → 효과 없어 코드 되돌림(백업 `myeongyul_runs/code_snapshot_before_heading_reset/`). 방향 추정 오차 가설은 지지되지 않음. 지금까지 시험한 대책(누락 시 정책 출력 사용, 방향 재설정, drop 강조 미세 조정 + 평균 5 → 3)은 모두 유의한 개선 없음 → 패킷 손실(1 %) 중 정지·재출발 넘어짐률은 약 1.5~3 %로 남은 한계. 실기에서는 통신 손실률 자체를 낮추는 것(전장: 버스 구성·케이블·baud rate)이 가장 확실한 대책.
- 7·8번 추가 진행: 저노이즈 환경 섞기를 처음부터 켠 처음부터 학습 2개 동시 실행(`configs/m3_e2e_v13s_e2e_seed2.json` seed 20261223, `configs/m3_e2e_v13s_e2e_seed73521.json` seed 73521; = v13h + low_noise 0.3/0.3 + 평가 지형 12·13·14 + 평가 seed 8 + 스냅샷 저장). 목적: (7) robust까지 통과한 처음부터 정책의 품질을 표준 선택 절차로 추천 정책과 비교, (8) 걷기를 못 찾던 seed 73521이 이 설정에서 찾는지.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13s_e2e_seed2" --config configs/m3_e2e_v13s_e2e_seed2.json train --transitions 16000000 --no-video
  ```
- **정정**: 저노이즈 환경 섞기를 처음부터 켠 처음부터 학습(`m3_e2e_v13s_e2e_seed2`, `_seed73521`, 3M에서 중단, `*_failed_stand`)은 둘 다 **제자리 서기로 수렴**(속도 0, 교대 착지 0; 에피소드 20 s는 넘어지지 않았을 뿐). 앞서 "seed 73521이 걷기를 찾았다"는 보고는 틀림. 탐색 노이즈가 걷기 발견에 필요(v10e와 같은 현상). → 단계별 설정 지원: curriculum 단계 키 `low_noise_env_fraction`(학습 루프가 단계 전환·재개 시 적용; 백업 `myeongyul_runs/code_snapshot_before_stage_low_noise/`). robust 단계에만 켠 `configs/m3_e2e_v13t_e2e_seed2.json`(seed 20261223), `_seed4.json`(seed 27182)으로 처음부터 학습 재시작(걷기 단계 학습 경로는 v13h와 동일).
- 처음부터 학습(robust 단계에만 저노이즈 환경 섞기) 결과: **seed2(`m3_e2e_v13t_e2e_seed2`)는 걸음 단계 ~7.6M, stop_restart, robust를 180·192/224로 2회 연속 통과해 10.75M에 자동 종료**(v13h는 robust에서 15~103으로 출렁이며 미통과). 그러나 best_robust 23개 조건 × 16회(지형 61~63): 통과 317/368, 넘어짐 50(지연·backlash·저전압 등 정지·재출발) → 추천 정책(366/368, 넘어짐 2)에 크게 못 미쳐 채택 안 함. seed 27182(`_seed4`)는 stop_restart에서 6.1M → 12.4M 동안 0/16·16/16·0/16 뒤집힘으로 미통과해 중단(정지·재출발 단계에도 같은 재출발 불안정 → 이 단계에도 저노이즈 환경 섞기 적용이 다음 후보).
- 결론: 처음부터 학습 파이프라인은 이제 전 단계를 안정적으로 통과할 수 있으나(seed2), 결과 정책의 강건성은 추천 정책(긴 미세 조정 계보 + 대규모 평가 선택 + 가중치 평균)에 미치지 못함. 추천 정책 `m3_e2e_v13e_avg` 60:40 유지.
- 8번 대책 시험 — 초기 행동 std 0.2 → 0.3(seed 73521, 2.75M, `myeongyul_runs/m3_e2e_v13u_e2e_seed73521_std03`): 0.20 m/s 속도는 0.13까지 올랐지만 교대 착지 0회(앞으로 쏠리는 이동이지 걸음이 아님), walk_020 미통과 → 효과 없어 코드 되돌림(백업 `myeongyul_runs/code_snapshot_before_initial_std/`). seed 73521은 시도한 설정(기본, 난수 분리, 저노이즈, 초기 std 0.3) 모두에서 걷기를 찾지 못함 → seed 재시작 규칙 유지.
- 7번 계속: 처음부터 학습 seed2 best_robust(10.75M)에서 robust 단계를 저노이즈 환경 섞기(0.3/0.3)로 3M 더 학습(`configs/m3_e2e_v13w_robust_cont.json`, 자동 종료 끔, 평가마다 스냅샷 저장). 스냅샷을 학습 외 지형 61~63 × 16회로 골라 추천 정책(366/368)과 비교 예정.

### 2026-12-24 Claude — v13w (scratch seed2 robust 추가 3M) 종료
- 학습 중 gate(robust, 224회): 250k 148, 500k 50, 750k 149, 1M 146, 1.25M 63, 1.5M 38, 1.75M 37, 2M 52, 2.25M 71, 2.5M 118, 2.75M 116, 3M 86. 시작점 best_robust(180·192)보다 낮고 흔들림 큼 → 저노이즈 환경 섞기로도 장기 robust 학습은 개선 안 됨.
- 상위 3개(250k·750k·1M) 학습 외 지형 61~63 × 23조건 × 16회 선별 진행:
  `python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13e_terrain_hold_ft.json --actor myeongyul_runs/m3_e2e_v13w_robust_cont/M3_E2E/snapshots/transitions_<t>.pt --output myeongyul_runs/m3_e2e_v13w_robust_cont/screen_t61-63_<t> --checks report --trials 16 --terrain-variant 61,62,63`
- 학습 외 지형 61~63 선별 결과(23조건 × 16회, 넘어짐/368): 250k 82, 750k 74, 1M 79. 시작점 v13t seed2 best_robust 50, 추천 정책 2. 넘어짐은 모두 정지·재출발(cycle) 조건(backlash·low_voltage·weak_drive·drop·arms 순), 직진 std는 거의 전부 통과. 결론: 저노이즈 환경 섞기는 robust gate 통과는 돕지만 장기 추가 학습은 재출발 강건성을 오히려 떨어뜨림 → 추천 정책 유지, 이 줄기 추가 학습 중단. 결과 폴더 `myeongyul_runs/m3_e2e_v13w_robust_cont/screen_t61-63_<t>/`.

### 2026-12-24 Claude — v13x: stop_restart 단계에도 저노이즈 환경 섞기(seed4)
- 가설: v13t seed4가 stop_restart에서 6.75M 동안 0/16 ↔ 16/16로 흔들리며 통과 못 한 것도 robust와 같은 결정적 재출발 뒤집힘. config `configs/m3_e2e_v13x_sr_lownoise_seed4.json` = v13t seed4 + stop_restart 단계 `low_noise_env_fraction` 0.3.
  `nohup python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13x_sr_lownoise_seed4" --config configs/m3_e2e_v13x_sr_lownoise_seed4.json train --init myeongyul_runs/m3_e2e_v13t_e2e_seed4/M3_E2E/checkpoints/curriculum/best_walk_040.pt --stage stop_restart --transitions 8000000 --no-video &`
- v13x 결과(8M, 진급 없음): stop_restart gate가 원래 seed4(0/16 대부분)와 달리 4M 이후 대부분 14~16/16(4.0M·4.25M·5.25M·5.75M·6.0M·7.5M 16/16) → **stop_restart 결정적 재출발 흔들림도 저노이즈 환경 섞기로 해결됨.** 새 병목은 all-speeds 중 0.40: 포화는 13~15 %로 낮아졌지만 속도 0.371~0.377(하한 0.38) 미달로 0/16. 6.5M 이후 다시 포화 22 %대.
- 후속 v13y: stop_restart 속도 슬롯에 0.40 하나 추가(0.40 비중 2/8 → 3/9), v13x 5.25M 스냅샷(재출발 16/16, 0.40 포화 13.5 %, 속도 0.377)에서 시작.
  `nohup python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13y_sr_fast_seed4" --config configs/m3_e2e_v13y_sr_fast_seed4.json train --init myeongyul_runs/m3_e2e_v13x_sr_lownoise_seed4/M3_E2E/snapshots/transitions_005250000.pt --stage stop_restart --transitions 4000000 --no-video &`
- v13y 결과(약 1.75M에서 중단): 0.40 속도 0.375~0.378로 변화 없음(0.40 슬롯 추가 효과 없음), 재출발 gate도 16 → 5 → 1/16로 다시 흔들림. 중단.
- **결론(7·8번)**: 저노이즈 환경 섞기는 stop_restart·robust 두 단계 모두에서 결정적 재출발 뒤집힘을 줄이는 데 효과가 있음(seed4 stop_restart 6.75M 미통과 → 4M부터 대부분 14~16/16). 하지만 seed4 줄기는 0.40 속도 미달(0.371~0.378 < 0.38)이 새 병목으로 남고, 처음부터 학습한 정책의 최종 품질(v13t seed2 50/368, v13w 74~82/368)은 추천 정책(2/368)에 크게 못 미침. 처음부터 학습 줄기의 추가 조정은 비용 대비 효과가 낮아 중단하고, 추천 정책 계보 유지. 향후 처음부터 재학습할 때 권장 설정: stop_restart·robust 단계 `low_noise_env_fraction` 0.3(`configs/m3_e2e_v13x_sr_lownoise_seed4.json` 형식).

### 2026-12-24 Claude — 8번: seed 자동 교체 도구 `tools/m3_seed_retry.py`
- 근거: 1M transitions 시점 `goal_020_alternating_landings`(최근 100k 평균)가 실패 run 3개(v13g 2nd, v13h seed73521, v13s seed73521)는 0, 성공 run 6개(v13h seed2/3/4 228/231/211, v12 208, v13t seed2/4)는 200 이상으로 완전히 갈림. 지금까지는 2M 넘어서까지 기다려 판단했음.
- 도구: seed 목록을 차례로 시도, seed별 config 사본(`<work>_seed<seed>.config.json`)으로 `tools/m3_e2e.py train` 실행, 1M에서 교대 착지 50 미만이면 프로세스 그룹 종료 후 `<work>_seed<seed>_failed_nowalk`로 이름 바꾸고 다음 seed. 통과하면 끝까지 학습. fingerprint 대상 아님.
  `python -B tools/m3_seed_retry.py --work myeongyul_runs/m3_e2e_vX_e2e --config configs/m3_e2e_v13.json --seeds 73521,20261223,31415,27182 -- --transitions 20000000 --no-video`
- 검증: 과거 9개 run 로그에 판정 함수 적용(위 값과 일치). 실제 실행 시험(check 20k, 기준 1e9로 강제 실패): seed 73521 → 중단·이름 변경 → seed 11 → 중단·이름 변경 → "no seed discovered walking", 종료 코드 1, 남은 프로세스 없음.
- 8번 정리: seed 73521 자체는 v13 설정에서 걷기를 못 찾지만(여러 설정 시도), 실패를 1M에서 자동 감지·교체하므로 처음부터 학습 파이프라인이 seed에 막히지 않음.

### 2026-12-24 Claude — 2번: 패킷 손실 재출발 넘어짐 원인 확정 + 대책 `missing_extrapolate`
- 손실률 스윕(추천 정책, cycle 0.35, 200회, `configs/m3_e2e_v13e_drop_sweep.json` extra_profiles): 0 % 0/200(`drop_sweep_base`), 0.2 % 3, 0.5 % 2, 1 % 5(이전), 2 % 11(`myeongyul_runs/m3_e2e_v13e_avg/drop_sweep/`). 손실률에 비례하지 않음 → "실기 손실률 낮추기"만으로는 부족(이전 권고 정정).
- 넘어짐 16건 전부: 치명적 재출발 직전 정지 구간에 손실 패킷이 있고, 대부분 감속 시작 후 0.72~0.78 s(트레이스 838~841, 1338~1341, 338~340 스텝). 같은 시드 0 %/0.2 % 관측 비교(70071): 손실 1회 뒤 정지 자세가 앞뒤로 엇갈림(고관절 pitch −0.054/+0.067, 발목 pitch +0.071/−0.054 rad), 몸통 실제 yaw −0.17 rad로 멈춤 → 다음 재출발 1.1 s 뒤 넘어짐.
- 강제 단일 손실 시험(손실 0 % 기본에서 한 스텝만 손실, 스크립트 scratchpad `force_loss.py`): 838 또는 839 스텝 한 번 손실이면 5개 시드 중 4개 넘어짐(원래 넘어진 적 없는 70001·70010 포함). 600~900의 다른 스텝은 전부 무사. 손실 패킷의 관절각을 직전 속도로 한 스텝 예측(q + dq·0.02)하면 4/4 무사.
- 구현: 시스템 옵션 `missing_extrapolate`(기본 꺼짐, `simulator/m3_env.py`, 검증 `tools/m3_e2e.py`). 백업 `myeongyul_runs/code_snapshot_before_missing_extrapolate/`. fingerprint 바뀜(기존 run resume 불가).
- 대규모 확인 진행: `python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13e_drop_sweep_extrap.json --actor myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended_actor.jit --output myeongyul_runs/m3_e2e_v13e_avg/drop_sweep_extrap --checks cycle_drop_002,cycle_drop_005,cycle_drop,cycle_drop_020 --trials 200`
- 결과(200회, 같은 시드·설정, 넘어짐 꺼짐 → 켬): 0.2 % 3 → **0**, 0.5 % 2 → **0**, 1 % 5(같은 설정 재측정 `drop_sweep_010_base` 5) → **1**, 2 % 11 → **2**. 합계 21 → 3(`myeongyul_runs/m3_e2e_v13e_avg/drop_sweep_extrap/`). 손실 없는 조건은 옵션 켬/끔 metrics.csv가 바이트 단위로 같음(cycle_035·std_035·cycle_grass 각 32회, `extrap_nominal_check(_base)`).
- 새 평가 기준 설정 `configs/m3_e2e_v13f_eval.json`(= v13e_terrain_hold_ft + `missing_extrapolate`). 배포: `deploy/m3_runtime.py`가 `deploy.json`의 `missing_extrapolate`로 같은 예측 수행, `tools/export_deploy.py`가 플래그 기록. 새 번들 `myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v13f/`, `check_deploy --torch-policy` cycle:drop·cycle:nominal 각 4시드 8/8 비트 일치(대조: 이전 번들은 1.28 s에 갈라짐 → 검사가 이 처리에 민감함). `docs/FIELD_TEST.md` 6절 갱신(펌웨어는 누락 틱에 마지막 q, dq + missing=True 전달).
  `python -B tools/export_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13f_eval.json --checkpoint myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --out myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v13f`
  `python -B tools/check_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13f_eval.json --checkpoint myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --bundle myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v13f --cases cycle:drop,cycle:nominal --seeds 4 --torch-policy`

### 2026-12-24 Claude — 8번: seed 73521 실패 원인 = 부팅 자이로 보정
- 1M 발견 시험(`tools/m3_seed_retry.py`, seed 73521, 0.20 교대 착지): v12 + 지형 변형 + 자이로 보정 0 / v12 + 고장 복구·유지 208 / v12 + 자이로 보정만 **0** / v12 + 지형 변형만 208(v12 원본 208). → 처음부터 자이로 보정을 켜면 이 seed는 걷기를 발견하지 못함. 추천 정책 계보도 자이로 보정 없이 학습하고 평가에서만 켰음(184/184).
- 구현: 학습 단계 키 `gyro_boot_calibration`(단계별로 켜고 끔, 평가는 config 값; `simulator/m3_env.py` set_stage, 검증 `tools/m3_e2e.py`). 백업 `myeongyul_runs/code_snapshot_before_stage_gyro_cal/`. fingerprint 바뀜.
- 새 처음부터 학습 구성 `configs/m3_e2e_v13_stagegyro.json` = v13 + `boot_calibration_own_rng` + walk_020·walk_025 단계만 자이로 보정 끔. seed 73521로 전 curriculum 확인 중:
  `nohup python -B tools/m3_seed_retry.py --work myeongyul_runs/m3_e2e_v13_stagegyro --config configs/m3_e2e_v13_stagegyro.json --seeds 73521 -- --transitions 20000000 --no-video &`
  (work = `myeongyul_runs/m3_e2e_v13_stagegyro_seed73521`)
- v13_stagegyro seed 73521 결과: 1M 교대 착지 208(발견), 단계 진급 walk_025 2.5M, walk_030 3.75M(여기서 자이로 보정 켜짐, gate 8/8 유지), walk_035 4.5M, walk_0375 5.0M, walk_040 5.5M, stop_restart 6.0M, robust 진입 ~6.5M. **seed 73521이 v13 계열 설정에서 처음으로 전 단계 진입(8번 해결)**. robust gate는 98 → 46 → 66 → 36 → 18/112로 흔들리며 하락(저노이즈 없는 robust의 알려진 불안정) → 9.1M에서 중단.
- 이어서 robust만 저노이즈 0.3으로: `configs/m3_e2e_v13_stagegyro_lownoise.json`(= stagegyro + stop_restart·robust `low_noise_env_fraction` 0.3)
  `nohup python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13_stagegyro_robust_ln" --config configs/m3_e2e_v13_stagegyro_lownoise.json train --init myeongyul_runs/m3_e2e_v13_stagegyro_seed73521/M3_E2E/checkpoints/curriculum/best_stop_restart.pt --stage robust --transitions 6000000 --no-video &`
- `tools/m3_seed_retry.py`: 래퍼가 SIGTERM/SIGINT를 받으면 학습 프로세스 그룹도 종료하도록 수정(이전엔 래퍼만 죽고 학습이 남았음). 시험: 래퍼 kill 후 남은 프로세스 0.
- v13_stagegyro_robust_ln: robust 500k에서 gate 106·102/112 → 자동 종료(`myeongyul_runs/m3_e2e_v13_stagegyro_robust_ln/M3_E2E/checkpoints/curriculum/best_robust.pt`). **seed 73521 처음부터 학습 전 curriculum 통과(총 약 6.5M + 0.5M)**.
- 학습 외 지형 61~63 × 23조건 × 16회, 평가 설정 `configs/m3_e2e_v13f_eval.json`: 이 정책 **넘어짐 0/368**, gate 355/368(cycle_grass 8/16 횡이탈, cycle_weak_drive 14 충격 등). 추천 정책 같은 설정 넘어짐 1/368(cycle_grass), gate 367/368. 이전 처음부터 학습 정책(v13t seed2 50, v13w 74~82)보다 크게 좋음 → 7번에 진전. 조건당 200회(지형 12~14) 비교 진행: `rel200_v13f`.
- 조건당 200회 비교(지형 12~14, `configs/m3_e2e_v13f_eval.json`, 넘어짐 / gate): 처음부터 학습 seed 73521 정책 vs 추천 정책 — cycle_grass 3 / 129 vs 9 / 191, std_grass 2 / 180 vs 1 / 199, cycle_drop 0 / 199 vs 1 / 199, std_040 1 / 198 vs 0 / 200, cycle_weak_drive 1 / 180 vs 0 / 200. 합계 넘어짐 7 vs 11, gate 886 vs 989(`rel200_v13f`). → 넘어짐은 비슷하거나 적지만(잔디 정지·재출발은 더 좋음) 잔디 횡이탈(lateral 68)·약한 구동 충격(18)으로 gate가 낮음. 추천 정책 유지. 7번: 처음부터 학습한 정책이 넘어짐 기준으로 추천 정책 수준에 도달(이전 처음부터 학습 정책은 학습 외 지형 50~82/368).
- **처음부터 학습 권장 구성(갱신)**: `configs/m3_e2e_v13_stagegyro_lownoise.json`(v13 + walk_020·025 자이로 보정 끔 + stop_restart·robust 저노이즈 0.3) + `tools/m3_seed_retry.py`.

### 2026-12-24 Claude — 1번 준비: 연속 패킷 손실 요구 사양, 계산량
- 연속 손실 묶음 시험(scratchpad `burst_loss.py`, 추천 정책, v13f 설정, 손실 0 % 기본에 36 s 정지·재출발마다 길이 L 묶음 6번, 60회): 넘어짐 L=1 1/60(예측 끔 0/60), L=3 10/60(끔 17), L=5 51/60(끔 54), L=8 60/60(끔 60). 묶음 동안 정책이 다틱 예측 관절각으로 계속 행동(고장 시 유지 대신)해도 L=3 13, L=5 46, L=8 58 → 개선 없음.
- 결론: 2개(40 ms) 넘는 연속 손실은 현재 정책·제어기로 감당 못 함 → 실기 통신 요구 사양으로 `docs/FIELD_TEST.md` 6절에 추가(연속 손실 길이 분포를 먼저 측정). 실제로 잦으면 연속 손실을 넣은 학습이 다음 후보.
- 계산량: 번들 numpy 정책 틱당 약 19만 MAC, Mac에서 47 µs(20 ms 주기 대비 충분).

### 2026-12-24 Claude — 연속 손실(burst) 대응 미세 조정 v13g
- 센서 모델 옵션 추가: 프로필 키 `drop_burst`(틱당 묶음 시작 확률), `drop_burst_len`(최장 길이, 2..len 균등), 기본 꺼짐; 사용하는 행이 없으면 난수 소비 없음 → 기존 설정 비트 일치 확인(cycle_drop shard_000 metrics 동일). 학습 단계 profiles에 `extra_profiles` 이름 허용. 백업 `myeongyul_runs/code_snapshot_before_drop_burst/`.
- 평가 프로필 `burst5` = drop 0.5 % + drop_burst 0.004(36 s에 약 7번) + 최장 5(`configs/m3_e2e_v13f_burst_eval.json`). 추천 정책 64회: cycle_burst5 넘어짐 32·추정기 종료 7(통과 25/64), std_burst5 넘어짐 28·종료 5(31/64) (`myeongyul_runs/m3_e2e_v13e_avg/burst5_base`).
- 미세 조정(robust 프로필에 burst5 ×2 추가, seed 76011): `nohup python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v13g_burst_ft" --config configs/m3_e2e_v13g_burst_ft.json train --init myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --stage robust --transitions 1000000 --no-video &`
- 결과(burst5, 64회, 넘어짐 cycle / std): 추천 정책 32 / 28, v13g 500k 36 / 32, 1M 29 / 23, 추천과 50:50 평균 500k 27 / 26, 1M 31 / 31 → 의미 있는 개선 없음. 연속 손실 동안은 고장 상태로 직전 명령을 유지해 정책이 반응할 기회가 없어서 학습으로 풀리지 않음(묶음 동안 정책이 예측 상태로 행동하게 한 무학습 시험도 개선 없음). **결론: 연속 손실 2개(40 ms) 이하는 실기 통신 요구 사양으로 확정**(`docs/FIELD_TEST.md` 6절). 추천 정책 유지. 연속 손실이 실측으로 잦다면 추정기 예측으로 행동을 이어가는 제어기 + 그 상태로 학습하는 큰 작업이 필요.

### 2026-12-24 Claude — 1번 준비: 실기 로그 점검 도구 `tools/field_log_check.py`
- 실기 펌웨어 Packet 로그(.npz)를 받아 손실률, 연속 손실 길이 분포, 2틱 초과 연속 손실(요구 사양 위반) 수, 번들 추정기·고장 규칙 재생 상태 분포, 안전 정지, 기록 상태와 재생 상태 일치를 보고(numpy/scipy만 사용, 로봇에서도 실행 가능).
- 검증: 시뮬레이션에서 만든 로그(scratchpad `make_field_log.py`, 36 s 정지·재출발): drop 1 % → 손실 15, 최장 1, PASS, 상태 일치 1800/1800. burst5 → 최장 5, 2틱 초과 7회, 고장 59틱, CHECK, 상태 일치 1800/1800.

### 2026-12-24 Claude — 새 번들 설정(v13f)으로 추천 정책 영상 재생성
- 종합 평가 `myeongyul_runs/m3_e2e_v13e_avg/report_v13f/`(config `configs/m3_e2e_v13f_eval.json`) **184/184**.
- 영상 12개 `myeongyul_runs/m3_e2e_v13e_avg/videos_recommended_v13f/`: 기존 11개(std_020·030·035·040, cycle_035, std/cycle_wood, std_marble, std/cycle_grass, cycle_arms) + 패킷 손실 정지·재출발 `cycle_drop`. 이전 영상 `videos_recommended/`는 그대로 둠. 정책 가중치는 같고 바뀐 건 패킷 누락 처리뿐이라 손실 없는 영상은 이전과 거의 같음.
  `python -B tools/m3_report.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v13f_eval.json --actor myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended_actor.jit --output myeongyul_runs/m3_e2e_v13e_avg/report_v13f --jobs 4` 후 각 항목을 `rl.evaluation.video`로 렌더링.

### 2026-12-24 (Claude) — 기계팀 F 팔 자료 확인 (Drive `Myeongyul_V1_67cm_F_Arm_Handoff`, 읽기만 함)
- 자료: 팔 한쪽 질량·COM·관성 4경우(A M3 기준 23.97 g, B 완성 추정 29.49 g, 하한 16.89 g, 상한 38.05 g; COM은 어깨 좌표 (44.4, −6.6, −44.5) mm로 경우 간 1 mm 이내), MuJoCo 예제 `Sim/f_arm_67cm.xml`(fullinertia), 팔·소매·장갑 STL(어깨 좌표, mm), 가동 범위 접촉 계산, 의상 질량, 2,918 vs 2,903 g 차이.
- 우리 코드와 비교: 기본 플랜트 `Models/M3.xml`의 팔 inertial은 A와 같음(질량·COM·관성 일치) → 지금까지 학습·평가의 팔 동역학은 기계팀 기준값. 팔 관절 범위 −15~100°도 일치. 총질량 2.903233 kg도 M3와 일치.
- 다른 점: config `arm_model: "f_arm"`(임시)은 45 g, COM이 어깨 안쪽 15 mm·앞 30 mm·아래 62 mm(축에서 69 mm), 막대 근사 관성 → 최대 중력 토크 약 0.030 N·m, 축 관성 약 2.9e-4 kg·m²로 자료(B 0.0129 N·m, 1.20e-4)보다 2~3배 큼(보수적). 기하도 자료와 다름(자료는 COM이 혼 바깥면에서 바깥쪽 44 mm). 이 임시 설정으로도 추천 정책이 재학습 없이 걸었으므로 상한(38 g)까지는 이미 여유 있음.
- 할 일 후보: `f_arm`을 자료 B(fullinertia)와 STL 기반 형상으로 교체, 하한~상한 민감도 평가, 소매-허벅지 충돌 확인. 주의: CAD에 어깨 멈춤턱 없음(−15/100°는 소프트웨어 한계), 52° 이상 어깨 봉제부 천 당김은 실물 확인 필요(`arm_gestures`의 56° 포함), 87° 이상은 천천히.

### 2026-12-24 (Claude) — v14: 기계팀 CAD 팔 반영 + 개선 묶음
- 코드(백업 `myeongyul_runs/code_snapshot_before_v14_arm/`): `simulator/m3_env.py`에 `arm_model: "f_arm_cad"`(+`arm_case` A/B/low/high, 학습 `arm_cases` 무작위화, 모델 = 노면 × 팔 경우, 팔 경우 추첨은 별도 난수), `apply_arm_cad`(자료 질량·COM·전체 관성 → 주축 분해, 소매+장갑 캡슐), 경우별 팔 중력 보상. `tools/m3_e2e.py` 설정 검증·영상 팔(`video_arm`), `rl/evaluation.py` 영상에 CAD 팔. `tools/m3_reliability.py --help` 오류(`%`) 수정.
- 검증: 경우 A의 팔 질량·COM·관성이 플랜트 기본 팔과 일치(왼팔 |dI| 5e-12, 오른팔은 거울상이라 COM 0.014 mm 차). 전신 질량 A 2.903227 / B 2.914266 / low 2.889067 / high 2.931400 kg. 기존 설정(v13f_eval, v13e_farm_eval)은 변경 전후 robust 단계 학습 env rollout 400스텝 해시가 같음(비트 단위 동일). 학습 env(노면 21 × 팔 4 = 모델 84)에서 팔 경우가 고르게 뽑힘. 스모크(`v14_ft`, --init 추천 정책, robust 10k) 정상, 약 5,000 tr/s.
- 소매-허벅지(추천 정책, 0.35 m/s, 16 env × 20 s): B arms·B arm_gestures·high arms·B 기본 모두 팔 접촉 0, 소매-다리 최소 간격 35.8 mm, 소매-몸통 6.0 mm(기계팀 계산 팔-몸판 6.3 mm와 비슷). 팔 최대 각도 arms 98~100°, arm_gestures 61°.
- 설정: `configs/m3_e2e_v14_eval.json`(+`_armlow`, `_armhigh`), `configs/m3_e2e_v14_ft.json`(seed 74811), `configs/m3_e2e_v14.json`(처음부터, seed 73521). 내용은 `docs/M3_E2E.md` v14 절.
- 평가 진행: 추천 정책 × CAD 팔 B/low/high × 25조건(보고서 23 + `std/cycle_arm_gestures`) × 16회, 학습 외 지형 61~63: `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14_screen.sh`(결과 `myeongyul_runs/m3_e2e_v13e_avg/screen_v14_arm{B,low,high}_t61-63/`).
- 학습 명령(사용자 실행):
  ```bash
  # 1) 미세 조정(표준 절차 ①, 500k)
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v14_ft" --config configs/m3_e2e_v14_ft.json train --init myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --stage robust --transitions 500000 --no-video
  # 2) (선택) 처음부터
  python -B tools/m3_seed_retry.py --work myeongyul_runs/m3_e2e_v14_scratch --config configs/m3_e2e_v14.json --seeds 73521,20261223,4 -- --transitions 20000000 --no-video
  ```
- v14 평가 결과(추천 정책 × CAD 팔, 25조건 × 16회, 학습 외 지형 61~63, 넘어짐/400): **B 1, low 0, high 1**(넘어짐은 모두 cycle_grass, gate 미달도 그 1건뿐). 설계 인사 동작 std/cycle 16/16. 이전 플랜트 팔 기준(23조건 v13f) 1/368과 같은 수준 → 추천 정책은 CAD 팔 질량 범위 전체에서 재학습 없이 걸음. v14 미세 조정 후보의 비교 기준은 이 결과.
- v14 미세 조정 완료(`myeongyul_runs/m3_e2e_v14_ft`, 사용자 실행, 500k): 학습 중 gate(학습 외 지형 12~14, 304회) 250k 250, 500k 246. 250k 약점 weak_drive 0/16·grass 20/32·grass_rough 16/32·marble 11/16·slippery 11/16, 500k는 weak_drive 15/16로 개선되었으나 grass_rough 2/32·slippery 0/16.
- 표준 절차 ②: 평균 후보 `myeongyul_runs/m3_e2e_v14_avg/candidates/avg{60,50}_{250,500}k.pt`(추천 정책 : 스냅샷 = 0.6:0.4, 0.5:0.5).
  `python -B tools/average_policies.py --out myeongyul_runs/m3_e2e_v14_avg/candidates/avg60_500k.pt myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt:0.6 myeongyul_runs/m3_e2e_v14_ft/M3_E2E/snapshots/transitions_000500000.pt:0.4`
- 표준 절차 ③ 진행: 후보 6개(평균 4 + 스냅샷 단독 2) × 25조건 × 16회, 학습 외 지형 61~63, CAD 팔 B(`bash /private/tmp/claude-501/s/481090959724/scratchpad/v14_cand_screen.sh`, 결과 `myeongyul_runs/m3_e2e_v14_avg/screen_<후보>_t61-63/`). 비교 기준: 추천 정책 넘어짐 1/400.
- 표준 절차 ③ 결과(25조건 × 16회, 지형 61~63, CAD 팔 B; 넘어짐/400, gate 미달): 추천 정책 1(cycle_grass 1) / **avg50_500k 1(cycle_grass 1, 동률)** / avg60_250k 1(+weak_drive gate 14 미달) / avg50_250k 2(+weak_drive 14) / avg60_500k 3 / ft250k 3(weak_drive 16, marble 4) / ft500k 7(cycle_grass 7). 스냅샷 단독은 이번에도 평균보다 나쁨.
- 표준 절차 ④ 진행: 추천 정책 vs avg50_500k, 6조건(cycle_grass, std_grass, cycle_drop, std_040, cycle_weak_drive, cycle_arm_gestures) × 200회, 지형 12·13·14, CAD 팔 B(`bash /private/tmp/claude-501/s/481090959724/scratchpad/v14_confirm.sh`, 결과 `myeongyul_runs/m3_e2e_v14_avg/confirm200_<정책>_t12-14/`).
- 표준 절차 ④ 결과(6조건 × 200회, 지형 12·13·14, CAD 팔 B; 넘어짐, gate): 추천 정책 cycle_grass 12·188 / std_grass 2·197 / cycle_drop 0·200 / std_040 0·200 / cycle_weak_drive 0·198 / cycle_arm_gestures 0·200(합 넘어짐 14/1200). avg50_500k cycle_grass **48**·151 / std_grass 0·200 / cycle_drop 1·199 / std_040 0·196(충격 4) / cycle_weak_drive 0·200 / cycle_arm_gestures 0·200(합 49/1200). → **추천 정책 유지**(잔디 정지·재출발이 크게 나빠짐). 추천 정책의 cycle_grass는 이전 플랜트 팔 v13f 9/200 → CAD 팔 B 12/200(유의하지 않음).
- 교훈: 지형 61~63 × 16회 선별에서는 avg50_500k cycle_grass 1/16였으나 지형 12~14 × 200회에서는 48/200 → 잔디 정지·재출발은 지형에 따라 차이가 커서 16회 선별로는 못 거름. 선별 단계에 cycle_grass를 여러 지형 × 많은 회차로 따로 넣어야 함. v14 미세 조정(팔 질량 무작위화 + arm_gestures + 학습 중 누락 예측)은 잔디 재출발을 약하게 만듦(원인 미분리).

### 2026-12-24 (Claude) — 잔디 재출발 약화 원인 분리 실험 시작
- 요인 하나씩: `configs/m3_e2e_v14a_ctrl_ft.json`(= v13n_select_ft, seed 74811만 v14_ft와 같게), `v14b_arm_ft`(+CAD 팔 무작위), `v14c_gest_ft`(+robust `arm_gestures`), `v14d_extrap_ft`(+`missing_extrapolate`). v14_ft = 대조군 + 세 요인(설정 비교로 확인).
- 각각 추천 정책에서 robust 500k 미세 조정 → 500k 스냅샷 단독·추천 정책과 50:50 평균을 cycle_grass × 200회(지형 12·13·14, CAD 팔 B)로 평가. v14_ft 500k 단독도 같은 평가.
  `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14_ablation.sh`(결과 `myeongyul_runs/m3_e2e_v14_ablation/`, 학습 run `myeongyul_runs/m3_e2e_v14{a_ctrl,b_arm,c_gest,d_extrap}_ft/`).
- run 폴더 정리 준비: 102개 run(37 GB)을 유지 13 / 실패·미채택 39(15.7 GB) / 대체됨 45(16.8 GB)로 분류하고 실패 이유를 `docs/RUNS_ARCHIVE.md`에 기록. 삭제는 사용자 확인 후 진행(실패: 작은 기록만 `myeongyul_runs/_archive_records/`로 옮기고 삭제, 대체됨: trace·스냅샷만 삭제 약 14.5 GB).
- run 폴더 정리 실행(사용자 승인): 실패·미채택 39개 삭제(작은 기록은 `myeongyul_runs/_archive_records/<run>/`), 대체된 45개는 평가 trace(`*.npz`)·`snapshots/` 삭제. `myeongyul_runs/` 37 GB → 7.9 GB. 유지 13개·코드 백업·진행 중 v14 실험은 그대로. 목록과 실패 이유는 `docs/RUNS_ARCHIVE.md`. `docs/M3_E2E.md` 예시 명령의 삭제된 run 경로는 `<run>`으로 바꿈.
- 원인 분리 중간 결과(2026-12-24 17:14, cycle_grass 200회, 지형 12~14, CAD 팔 B, 넘어짐/기준 통과; 추천 정책 12/188): 대조군 500k 39/158·평균 17/182, +CAD 팔 무작위 55/144·평균 34/166, +arm_gestures 66/133·평균 64/135, 세 요인 모두 82/117·평균(이전) 48/151. arm_gestures가 가장 크게 약하게 하고 평균으로도 회복 안 됨, CAD 팔 무작위가 그다음. 대조군 평균 17은 추천 정책 12와 200회로는 큰 차이 아님. d_extrap 학습 중.
- 원인 분리 완료(17:33): +`missing_extrapolate` 500k **14/179**, 평균 19/180(대조군 39/158·평균 17/182). 최종 순위(넘어짐 증가 원인): arm_gestures(66/64) > CAD 팔 무작위(55/34) > 대조군 미세 조정 자체(39/17), missing_extrapolate는 학습에 넣으면 좋아짐(평가 설정 v14_eval에 이 옵션이 켜져 있어 대조군은 학습·평가 불일치였음). 결과 `myeongyul_runs/m3_e2e_v14_ablation/`.
- d_extrap 6조건 200회 확인 시작(사용자 요청): `m3_e2e_v14d_extrap_ft` 500k 단독과 추천 정책 50:50 평균, 설정 `configs/m3_e2e_v14_eval.json`(CAD 팔 B), 지형 12~14. 추천 정책 비교값은 이전 `myeongyul_runs/m3_e2e_v14_avg/confirm200_recommended_t12-14`(같은 설정·지형, 14/1200) 재사용.
  `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14d_confirm.sh`(결과 `myeongyul_runs/m3_e2e_v14_ablation/confirm200_d_extrap_*`).
- d_extrap 6조건 200회 결과(넘어짐/gate, 추천 정책 → 500k 단독 → 평균50): cycle_grass 12/188 → 14/179 → 19/180, std_grass 2/197 → 5/195 → 1/199, cycle_drop 0/200 → 1/199 → 1/199, std_040 0/200 → 0/185(포화 13) → 0/182(충격 18), cycle_weak_drive 0/198 → **11/0** → 0/65(구간 진행 방향·포화), cycle_arm_gestures 모두 0/200. 합계 14 → 31 → 21/1200. 결론: 추천 정책 유지, 추천 정책 기반 robust 미세 조정 줄기 중단.
- v14s 설정 생성: `configs/m3_e2e_v14s.json`(v14와의 차이는 robust `profiles`에서 `arm_gestures` 제거 하나, diff로 확인). `inspect` 통과(CAD 팔 low 모델 질량 2.889 kg, actor 53, critic 95). 학습 명령(사용자 실행):
  `nohup /opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_seed_retry.py --work myeongyul_runs/m3_e2e_v14s_e2e --config configs/m3_e2e_v14s.json --seeds 73521,20261223,31415,27182 -- --transitions 20000000 --no-video > myeongyul_runs/m3_e2e_v14s_e2e.log 2>&1 &`
  완료 후 비교: 25조건 × 16회(지형 61~63, `configs/m3_e2e_v14_eval.json`) → 6조건 × 200회(지형 12~14), 기준은 추천 정책 `myeongyul_runs/m3_e2e_v14_avg/confirm200_recommended_t12-14`(14/1200).
- v14s 처음부터 학습 시작(사용자 실행, 위 명령): 실제 학습 폴더는 `myeongyul_runs/m3_e2e_v14s_e2e_seed73521`(seed 자동 교체 도구가 seed 접미사를 붙임), 125k에서 walk_020 진행 중.
- v14s 진행(seed 73521, 1M 걷기 확인 통과): 단계 통과 walk_020 2.5M, walk_025 3.75M, walk_030 4.5M, walk_035 5.1M, walk_0375 6.0M, walk_040 6.59M(0.25~0.40 모두 8/8, 0.40 속도 0.388). v12 e2e(2.25/3.75/4.25/5.25/5.75/6.25M)와 비슷. stop_restart 진행 중.
- **v14s 처음부터 학습 완료**: seed 73521 한 번에, **명령 하나로 8.75M에 전 curriculum 통과 후 자동 종료**(stop_restart 8.32M, robust gate 92~100/112). 정책 `myeongyul_runs/m3_e2e_v14s_e2e_seed73521/M3_E2E/checkpoints/curriculum/best_robust.pt`. 비교 평가 시작(25조건 × 16회 지형 61~63 → 6조건 × 200회 지형 12~14, `configs/m3_e2e_v14_eval.json`):
  `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14s_eval.sh`(결과 같은 run 폴더 `screen_v14_armB_t61-63/`, `confirm200_t12-14/`).
- v14s 평가 결과(best_robust 8.5M, CAD 팔 B): 25조건 × 16회(지형 61~63) 넘어짐 7/400(cycle_grass 4, std_grass 1, cycle_backlash 1, cycle_marble 1; cycle_marble gate 4/16 충격 10), 추천 정책 1/400. 6조건 × 200회(지형 12~14) 넘어짐/gate: cycle_grass 68/127, std_grass 52/141, cycle_drop 0/200, std_040 0/200, cycle_weak_drive 6/193, cycle_arm_gestures 0/200, 합계 126/1200(추천 14/1200). 결론: 처음부터 학습만으로는 잔디 강건성이 추천 정책에 크게 못 미침, 추천 정책 유지.
- v14s 잔디 마무리 미세 조정 준비: 원인 = v14s robust는 `grass_rough`·`slippery`를 학습한 적이 없고 잔디 비중이 추천 계보(v13c)의 절반. `configs/m3_e2e_v14s_terrain_ft.json` = v14s + robust 프로필 `grass_rough, slippery, grass, grass_rough` 추가 + seed 74813 + 평가 seed 8개 + `save_evaluation_checkpoints` + `stop_after_curriculum` false(diff로 확인, reward는 v14s 그대로). `inspect` 통과. 학습 명령(사용자 실행):
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v14s_terrain_ft" --config configs/m3_e2e_v14s_terrain_ft.json train --init myeongyul_runs/m3_e2e_v14s_e2e_seed73521/M3_E2E/checkpoints/curriculum/best_robust.pt --stage robust --transitions 1000000 --no-video`
  완료 후: 250k~1M snapshot × v14s와 50:50·40:60(v14s 0.6) 평균 → 25조건 × 16회(지형 61~63) 선별 → 상위 후보 6조건 × 200회(지형 12~14). 비교 기준 추천 정책 1/400, 14/1200.
- v14s 잔디 마무리 미세 조정 시작(사용자 실행, 위 명령, `myeongyul_runs/m3_e2e_v14s_terrain_ft`): robust 단계 30k 진행 확인.
- v14s 잔디 마무리 250k 학습 중 gate 43/288(nominal cycle 2/16, grass 2/32, grass_rough 0/32, slippery 0/16)로 붕괴. 직접 확인(16회, CAD 팔 B, 기본 지형): 시작 정책 cycle_035 16/16·cycle_grass 14/16 → 250k 4/16·0/16. 걷기(0.35 std 16/16)는 유지되나 정지·재출발이 무너짐. 500k gate 확인 중.
- v14s 잔디 마무리 500k gate 63/288(nominal 9/16, grass 4/32, grass_rough·slippery 0, low_voltage·weak_drive 0)로 회복 미미 → 중단 권고. 원인 추정: 추천 계보는 v12h에서 grass_rough·slippery를 1개씩(roll_weight 5) 넣은 뒤 v12i에서 2배로 단계적으로 늘렸음. v14s는 처음 보는 두 바닥을 한 번에 2배 비중(16개 중 5개)으로 넣어 충격이 큼.
- v14s 잔디 마무리 1차(`m3_e2e_v14s_terrain_ft`) 500k 후 중단(사용자). 단계적 구성 `configs/m3_e2e_v14s_terrain2_ft.json` = v14s + 단계 `robust_rough1`(robust 프로필 + grass_rough, slippery) → `robust_rough2`(+ grass_rough, slippery, grass, grass_rough; v13c와 같은 구성), 두 단계 robust reward_options `roll_weight` 5·`wide_threshold` 0.102·`roll_steady`(추천 계보 v12h~v13c와 같음), seed 74817, 평가 seed 8개, snapshot 저장, 자동 종료 끔. `inspect` 통과. 학습 명령(사용자 실행):
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v14s_terrain2_ft" --config configs/m3_e2e_v14s_terrain2_ft.json train --init myeongyul_runs/m3_e2e_v14s_e2e_seed73521/M3_E2E/checkpoints/curriculum/best_robust.pt --stage robust_rough1 --transitions 2000000 --no-video`
  선별: `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14st2_select.sh`(STEPS 환경변수로 snapshot 지정, v14s와 50:50·60:40 평균 → 25조건 × 16회).

- v14s 단계적 잔디 마무리 시작(사용자 실행, `myeongyul_runs/m3_e2e_v14s_terrain2_ft`): robust_rough1 75k 진행 확인.
- v14s 단계적 잔디 마무리(`m3_e2e_v14s_terrain2_ft`)도 붕괴: robust_rough1 gate(마지막 단계가 아니면 nominal cycle만 평가함, `tools/m3_e2e.py` 886행) 250k 4/16, 500k 4/16, 750k 0/16. 비중이 작아도(거친 잔디·미끄러운 바닥 각 1) 정지·재출발이 무너짐 → 바닥 비중이 원인이 아니라, 알려진 한계 "robust 통과 후 계속 학습하면 결정적 재출발이 흔들림"과 같은 현상으로 판단.
  v14s와 50:50 평균(16회, CAD 팔 B, 기본 지형; cycle_035 / cycle_grass 통과): 1차 250k 15/7, 단계적 250k 15/5, 500k 15/3. 시작 정책 v14s 16/14. 평균으로 기본 바닥 재출발은 회복되지만 잔디 재출발은 시작 정책보다 나빠짐(잔디를 더 학습했는데 잔디 재출발이 악화) → v14s 계보 미세 조정 중단 권고.
- 단계적 마무리 학습 중단(사용자 요청, Claude가 중단). **허용 범위 조사 시작**: `configs/m3_e2e_v14_envelope.json` = v14_eval(CAD 팔 B, 시스템 옵션 4개) + `extra_profiles` 34개(지연 10~20 ms, IMU 바이어스 0.3~1.0 dps, IMU 장착 기울기 1~4°, 관절 영점 0.5~2°, 백래시 1~2°, 평바닥 마찰 0.50~0.25, 옆 밀기 4~8 N, 무작위 손실 3·5 %, 연속 손실 최대 3·4·6개, 모터 힘 85·80 %, 전압 10.0 V, 12 V+힘 80 %, 접촉 센서 오검출 10·20 %). 추천 정책, 정지·재출발 0.35 m/s, 조건당 50회, 평바닥.
  `bash /private/tmp/claude-501/s/481090959724/scratchpad/envelope.sh`(결과 `myeongyul_runs/m3_e2e_v13e_avg/envelope_v14_t50/`).
- 허용 범위 조사 결과(추천 정책, `configs/m3_e2e_v14_envelope.json`, cycle 0.35 × 50회, 평바닥; 넘어짐/gate; 기준 cycle_035 0/50): 지연 10 ms 0/50, 12 ms 0/47, 16 ms 1/0(충격), 18 ms 10/0(20 ms는 센서 모델 한계 19 ms 초과로 제외) · 자이로 바이어스 0.3·0.6·1.0 dps 1·1·8 · IMU 장착 1·2·4° 0·3·22 · 관절 영점 0.5·1·2° 0·7·27 · 백래시 1·1.25·1.5·2° 2·30·49·50 · μ 0.50·0.40·0.30 0, 0.25 0(gate 22, 충격) · 옆 밀기 4·5·6·8 N(0.1 s) 0·10·21·50 · 무작위 손실 3·5 % 3·5(+추정기 고장 6) · 연속 손실 2~3·2~4·2~6개(틱당 시작 0.2 %) 3·8·15 · 힘 85 % 0(gate 0, 포화), 80 % 43, 10.0 V 0(gate 38), 12 V+힘 80 % 0(gate 8) · 디딤발 판단 뒤집힘(`contact_flip`, 추정기 내부 판단이며 하드웨어 센서 아님) 0.5·1·2·5·10·20 % 7·10·22·49·50·50. 결과 `myeongyul_runs/m3_e2e_v13e_avg/envelope_v14_t50/`, `envelope_v14_t50_refine/`. 정리 문서 `docs/HW_ENVELOPE.md`.
- **디딤발 판단 오류 개선 미세 조정 시작(사용자 요청, Claude 실행)**: `configs/m3_e2e_v14e_contact_ft.json` = `v14d_extrap_ft`(원인 분리에서 가장 나았던 구성) + robust 프로필에 `contact_005`·`contact_01`·`contact_02`(`extra_profiles`, 추정기 디딤발 판단 틱당 0.5·1·2 % 뒤집힘) + seed 74821(diff로 확인, reward 변경 없음). 추천 정책에서 robust 500k → 250k·500k 단독, 추천 정책과 50:50·60:40 평균 → 25조건 + 디딤발 3조건 × 16회(지형 61~63, `configs/m3_e2e_v14_envelope.json`). 기준: 추천 정책 디딤발 0.5·1·2 % 50회 중 넘어짐 7·10·22.
  `bash /private/tmp/claude-501/s/481090959724/scratchpad/v14e_pipeline.sh`(학습 `myeongyul_runs/m3_e2e_v14e_contact_ft`, 결과 `myeongyul_runs/m3_e2e_v14e_contact_avg/`).
- v14e 학습 완료(500k). 학습 중 gate(지형 12~14, 336회): 250k 277, 500k 296. 디딤발 0.5·1·2 %: 250k 15·15·9/16, 500k 16·16·8/16(추천 정책 50회 gate 43·39·21/50). 약점: weak_drive 0/16(두 시점, 이전 미세 조정들과 같은 패턴), grass_rough 18/32, slippery 14/16. 후보 선별 진행 중.
- **v14e 결과: 디딤발 판단 오류 개선 효과 없음 → 추천 정책 유지.** 선별(25조건 + 디딤발 3조건 × 16회, 지형 61~63, CAD 팔 B) 넘어짐 합계/448: avg50_250k 21, avg50_500k 17, avg60_250k 18, avg60_500k 17, ft250k 16, ft500k 24(대부분 디딤발 조건); 모든 후보 cycle_weak_drive gate 0~2/16, std_040 gate 저하. 디딤발 3조건 16회 넘어짐(0.5/1/2 %): 추천 6/4/9, 후보 2~4/2~6/9~12. 50회 확인(envelope 같은 seed): 추천 7/10/22 → ft250k 4/7/26, avg60_500k 5/7/19(유의하지 않음). 학습 중 gate의 16/16은 seed 운. 플랜트 팔(학습 설정)로도 1 % 50회 추천 12 vs ft500k 10 → 팔 차이 아님.
  해석: 틱마다 무작위로 뒤집히는 디딤발 판단은 추정기 내부 상태(속도·위치)를 오염시키고 정책은 관측만으로 이를 구분하지 못해 학습으로 견디기 어려움. 대책 후보는 추정기 쪽 디딤발 판단 시간 필터(히스테리시스 등) — 추정기 원본은 `research/`(수정 금지)이므로 `simulator/`·`deploy/` 쪽 래퍼로 구현하고 실기 런타임도 같게 해야 함(사용자 결정 필요).
- **시스템 옵션 `contact_filter` 추가(사용자 승인, 기본 0 = 꺼짐)**: 추정기 디딤발 판단(`mix`)을 최근 N틱(홀수 ≥ 3) 중앙값으로 필터. 추정기 원본(`research/`, 수정 금지)은 그대로 두고 `simulator/contact_filter.py`의 하위 클래스(원본 update 복사 + 필터 블록)로 구현. `simulator/m3_env.py`(옵션·상태 필드 `mix_hist`), `tools/m3_e2e.py`(검증), `deploy/m3_runtime.py`(deploy.json `contact_filter`), `tools/export_deploy.py`(키 기록 + 번들 `estimator/contact_filter.py` 복사). 백업 `myeongyul_runs/code_snapshot_before_contact_filter/`.
  검증(`/private/tmp/claude-501/s/481090959724/cf_check.py`, 학습 환경 400스텝 rollout 해시): 꺼짐 = 백업 코드(v14_eval ce0eaef1…, v14e_contact_ft f462e409… 동일), 필터를 항등으로 바꾸면 원본 추정기와 동일(f462e409…, 디딤발 뒤집힘 포함) → 복사가 정확함. 켜면 달라짐(bf58d6f9…).
  평가 시작(재학습 없음, 추천 정책 + `contact_filter` 3): 디딤발 0.5·1·2·5 % × 50회와 기준 cycle_035(`configs/m3_e2e_v14_envelope_cf3.json`), 25조건 × 16회 지형 61~63(`configs/m3_e2e_v14_eval_cf3.json`). `bash /private/tmp/claude-501/s/481090959724/scratchpad/cf_eval.sh`.
- **`contact_filter` 3 결과(추천 정책, 재학습 없음)**: 디딤발 뒤집힘 50회 넘어짐 0.5 % 7 → **0**, 1 % 10 → **1**, 2 % 22 → **1**, 5 % 49 → 26(기준 cycle_035 0/50 유지). 25조건 × 16회(지형 61~63) 넘어짐 **1/400**(cycle_grass 1, 필터 없을 때와 같음). 결과 `myeongyul_runs/m3_e2e_v13e_avg/envelope_cf3_contact/`, `screen_v14_cf3_t61-63/`. 6조건 × 200회 확인 시작(`bash /private/tmp/claude-501/s/481090959724/scratchpad/cf_confirm.sh`, 비교 기준 필터 없음 14/1200).
- `contact_filter` 3 6조건 × 200회(지형 12~14, CAD 팔 B; 넘어짐/gate, 필터 없음 → 켬): cycle_grass 12/188 → 16/184, std_grass 2/197 → 0/200, cycle_drop 0/200 → 0/200, std_040 0/200 → 0/200, cycle_weak_drive 0/198 → 0/200, cycle_arm_gestures 0/200 → 0/200. 합계 14 → 16/1200(동등). 결과 `myeongyul_runs/m3_e2e_v13e_avg/confirm200_cf3_t12-14/`. → 채택.
- 채택 작업: `configs/m3_e2e_v14f_eval.json`(= v14_eval + `contact_filter` 3, `v14_eval_cf3`과 같음). 번들:
  `python -B tools/export_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14f_eval.json --checkpoint myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --out myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v14f`
  `python -B tools/check_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14_envelope_cf3.json --checkpoint myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt --bundle myeongyul_runs/m3_e2e_v13e_avg/deploy_bundle_v14f --cases cycle:nominal,cycle:drop,cycle:env_contact01 --seeds 4 --torch-policy` → 12/12 일치(행동·추정기 차이 0). 대조: 필터 없는 v13f 번들은 env_contact01에서 0.12 s에 갈라짐(1/2 결과 불일치) → 검사가 필터에 민감함.
  문서: `docs/FIELD_TEST.md` 6절(번들 v14f, 필터 설명), `docs/HW_ENVELOPE.md` 10절(필터 결과)·점검 목록, `AGENTS.md`.
- 추천 정책 영상 14개(v14f 설정 = `deploy_bundle_v14f`와 같은 제어기, CAD 팔 B) `myeongyul_runs/m3_e2e_v13e_avg/videos_recommended_v14f/`: std_020·030·035·040, cycle_035, std/cycle_wood, std_marble, std/cycle_grass, cycle_arms, cycle_drop + 새로 cycle_arm_gestures, cycle_contact01(디딤발 오판 1 %, `configs/m3_e2e_v14_envelope_cf3.json`). 영상마다 평가 8회 중 통과 8회(contact01만 7/8, 영상에 나오는 앞 2회는 통과). 각 항목 `tools/m3_e2e.py eval --video`(스크립트 `/private/tmp/claude-501/s/481090959724/scratchpad/videos_v14f.sh`). 이전 영상 `videos_recommended_v13f/`는 그대로.
- **추천 정책 계보 재현 도구(2026-12-25, 사용자 요청)**: 추천 정책은 v11h 처음부터 9.5M → v11k roll1 1.0M → v12e 2.75M → v12g 1.0M → v12h 1.5M → v12i 0.75M → v12j 0.5M → 평균 v12h:v12j 0.7:0.3(v12k) → v13c 0.5M → 평균 v12k:v13c 0.6:0.4(각 run `contract.json`의 initialization으로 확인). `tools/m3_full_train.py`(계획 파일대로 학습·평균을 순서대로 실행, 끝난 단계는 건너뛰고 중단된 학습은 이어 감, 단계별 저장 체크포인트와 actor·critic 비트 비교, `pipeline.json`/`pipeline.md`) + 계획 `configs/m3_full_train_v13e.json`.
  사전 검증: 평균 두 단계는 저장된 v12k·v13e와 차이 0. v13c 500k를 현재 코드로 재생하면 첫 업데이트부터 다름(최대 차이 0.012) → 코드 스냅샷으로 첫 3업데이트 보상 비교(`/private/tmp/claude-501/s/481090959724/probe.sh`): v13d 직전 코드 같음, `before_variant_rng` 같음, `before_bootcal_rng` 다름 → 원인은 12-23 19:12 변경(잔디 지형 변형 추첨을 요철 노면 행만 하도록 바꿔 v13c처럼 `terrain_variants`를 쓰는 run의 난수 흐름이 바뀜).
  대응(백업 `myeongyul_runs/code_snapshot_before_full_train/`): config `terrain_variant_draw`("uneven" 기본 = 현재 동작, "all" = 첫 구현), `configs/m3_e2e_v13c_terrain_ft_replay.json`(= v13c + "all"), 계획의 p8이 이를 사용. 현재 코드 + replay 설정으로 v13c 첫 3업데이트 같음. 기본 동작 불변: v14f_eval·v13c·v14s 학습 환경 400스텝 해시가 백업 코드와 같음. 다른 단계 현재 코드 첫 3업데이트 비교: v11h(처음부터)·v12e·v12g·v12h·v12i 모두 같음(v11k roll1·v12j는 원래 시작 파일이 없어 전체 실행에서 확인).
  전체 재현 실행 시작: `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_full_train.py --plan configs/m3_full_train_v13e.json --root myeongyul_runs/m3_full_v13e`
- **2단계(진짜 학습 한 번) 구현 진행(사용자 목표, 밤사이)**: `tools/m3_e2e.py`(백업 `myeongyul_runs/code_snapshot_before_single_run/`)에 단일 실행 계보 기능 추가, 모두 기본 꺼짐:
  stage `"transitions"`(그 단계 고정 학습량, 채우면 gate와 무관하게 다음 단계), stage `"restart": true`(+`"run"`: 최상위 설정 덮어쓰기) = 그 단계에서 `train --init <직전 가중치> --stage <단계>`를 새로 시작한 것과 같게(새 optimizer·seed·env, 실행 설정 = 기본 설정 + run, 커리큘럼 = 그 phase 단계들), stage `"init_mix"`(앞 단계 끝 가중치들의 actor 평균으로 시작, critic은 첫 항목), 최상위 `"final_mix"`(끝에 `checkpoints/final.pt`·`final_actor.jit`). 체크포인트에 `stage_start`·`named_weights` 저장(이어 학습 가능). `read_config` → `validate_config` + `validate_phases`(phase 실행 설정마다 검증).
  기존 설정 불변 확인: v13c replay·v11h 처음부터 첫 3업데이트 보상이 원래 run과 같음.
  단일 설정 `configs/m3_e2e_v15_full.json`(생성 스크립트 `/private/tmp/claude-501/s/481090959724/scratchpad/single/make_lineage.py`): v11h 커리큘럼(robust에 1.5M 예산 → 9.5M에서 종료) + p2~p8 단계(각 phase 설정의 robust 단계 + 예산 + restart + run 차이) + p8 `init_mix` [[p5,0.7],[p7,0.3]] + `final_mix` [[p8@start,0.6],[p8,0.4]]. phase별 실행 설정이 원래 phase 설정과 최상위·단계 모두 같음(검증 출력 diff 없음). 작은 예산(p5~p8, 50k/50k/25k/25k) 등가 시험 진행 중.
- 등가 시험 통과: 단일 실행(p5~p8 작은 예산, restart·init_mix·final_mix)의 final.pt = 따로 실행 4번 + `average_policies` 2번의 결과(actor·critic 차이 0), p8 끝 가중치도 차이 0.
- 계보 재현 중간 결과(`myeongyul_runs/m3_full_v13e/pipeline.md`): p2_v11k_roll1 = 저장된 v11k roll1 best_robust와 차이 0 → p1 처음부터 9.5M도 원래와 같음.
- **단일 실행 전체 학습 시작**(재현과 동시 실행, 결과는 속도와 무관):
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work myeongyul_runs/m3_e2e_v15_full --config configs/m3_e2e_v15_full.json train --transitions 17500000 --no-video`
  기대: `checkpoints/final.pt` = 추천 정책 `m3_e2e_v13e_avg/checkpoints/recommended.pt`(차이 0).
- **단일 실행 전체 학습 완료(2026-12-26 03:37, 약 2시간 17분, 재현 실행과 동시)**: `myeongyul_runs/m3_e2e_v15_full/M3_E2E/checkpoints/final.pt`가 추천 정책 `myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt`와 **actor·critic 최대 차이 0.0(비트 단위 동일)**. 단계 진행: 걸음 단계 gate 통과 → robust 8.0M → 예산으로 9.5M p2, 10.5M p3, 13.25M p4, 14.25M p5, 15.75M p6, 16.5M p7, 17.0M p8 → 17.5M 종료 후 final_mix. 마지막 평가 gate 142/144(0.40 5/8, 이는 p8 끝 가중치이며 final은 평균).
  → **추천 정책을 설정 하나·명령 하나로 처음부터 재현 가능**: `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work <새 폴더> --config configs/m3_e2e_v15_full.json train --transitions 17500000 --no-video` → `checkpoints/final.pt`, `final_actor.jit`.
- seed 의존성 확인 실행 시작(같은 레시피, seed만 변경: 최상위 20261223 — v11h에서 걷기 찾은 seed —, p8 20261413): `configs/m3_e2e_v15_full_seed2.json`
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work myeongyul_runs/m3_e2e_v15_full_seed2 --config configs/m3_e2e_v15_full_seed2.json train --transitions 25000000 --no-video`
  목적: 비트 재현과 별개로 레시피 자체가 seed가 달라도 추천 정책 수준을 내는지. 끝나면 final.pt를 추천 정책과 같은 화면(지형 61~63 25조건×16회, 지형 12~14 6조건×200회, `configs/m3_e2e_v14f_eval.json`)으로 비교.
- **계보 재현 도구 전체 완료(2026-12-26 04:0x)**: `myeongyul_runs/m3_full_v13e/pipeline.md` — p2·p3·p4·p5·p7·a1(v12k 평균)·p8·a2(v13e 평균) 모두 저장본과 최대 차이 0(p1·p6은 저장본 없음, 다음 단계 일치로 간접 확인). `myeongyul_runs/m3_full_v13e/final.pt` = 추천 정책. 단일 실행(`m3_e2e_v15_full`)과 단계별 도구 두 방식 모두 추천 정책을 비트 단위로 재현.
- **seed 2 레시피 확인 학습 완료(2026-12-26 05:5x, 약 2시간)**: 걸음 단계 gate 통과 → stop_restart → robust → 예산 재시작 10.0M p2 … 17.5M p8 → 18.0M 종료 후 final_mix(`myeongyul_runs/m3_e2e_v15_full_seed2/M3_E2E/checkpoints/final.pt`). 학습 중 평가(p8 끝 가중치): gate 0/144 — **넘어짐 0, 모든 탈락이 최대 횡이탈 > 10 cm**(중앙값 13.9 cm, 진행 방향 |course| 중앙값 0.1°, 포화·기울기·충격 모두 통과). 횡이탈은 p6(16.0M, 0/8, 중앙값 11.2 cm)부터 기준을 넘기 시작했고 p2~p5 구간은 0.35 m/s 5~8/8(중앙값 6~7.5 cm). 원래 seed는 같은 지점 142/144.
  final.pt 신뢰도 화면 진행 중(추천 정책과 같은 조건: `configs/m3_e2e_v14_eval_cf3.json`, 지형 61~63 25조건×16회 / 지형 12~14 6조건×200회):
  `python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14_eval_cf3.json --actor myeongyul_runs/m3_e2e_v15_full_seed2/M3_E2E/checkpoints/final.pt --output myeongyul_runs/m3_e2e_v15_full_seed2/screen_cf3_t61-63 --checks report --trials 16 --terrain-variant 61,62,63`
  `python -B tools/m3_reliability.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14_eval_cf3.json --actor myeongyul_runs/m3_e2e_v15_full_seed2/M3_E2E/checkpoints/final.pt --output myeongyul_runs/m3_e2e_v15_full_seed2/confirm200_cf3_t12-14 --checks std_040,std_grass,cycle_grass,cycle_weak_drive,cycle_drop,cycle_arm_gestures --trials 200 --terrain-variant 12,13,14`
- **seed 2 final.pt 신뢰도 화면 결과**: 지형 61~63 23조건×16회 = **넘어짐 0/368**(추천 1/400), 지형 12~14 6조건×200회 = **넘어짐 0/1200**(추천 16/1200, 잔디 정지·재출발 16 → 0). 그러나 **gate 통과 0 — 모든 시행이 최대 횡이탈 > 10 cm 하나로 탈락**.
  궤적 분석(pose x = 횡방향): 출발 가속 구간 처음 4 s에 한쪽(-x)으로 약 9~11 cm 밀린 뒤 거의 나란히 직진(4 s 이후 이탈 변화 10 s당 0.7 cm 이하, 흔들림 1.3 cm). 원래 seed(p8 끝)는 끝 이탈 1.5 cm, 최대 4.7 cm. 10.0M(p2 시작)의 seed 2는 끝 3.7 cm → 후반 미세 조정 단계에서 출발 편향이 생김.
  → 레시피는 seed가 달라도 넘어짐 면에서는 추천 이상, 출발 직진성에서 seed 의존. 넘어짐 0이 매력적이어서 경로 보상 강화 미세 조정 시도: `configs/m3_e2e_v15s2_path_ft.json`(= v13c 설정 + reward `path` 1.0 → 3.0)
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work myeongyul_runs/m3_e2e_v15s2_path_ft --config configs/m3_e2e_v15s2_path_ft.json train --transitions 500000 --no-video --init myeongyul_runs/m3_e2e_v15_full_seed2/M3_E2E/checkpoints/final.pt --stage robust`
- 경로 보상 미세 조정 학습 중 평가: 250k gate 140/144(횡이탈 > 10 cm 0, 중앙값 3.5 cm), **500k gate 144/144**(0.25·0.30·0.35·0.40 모두 8/8, 넘어짐 0, 횡이탈 중앙값 4.5 cm). 500k·250k 스냅샷 신뢰도 화면 진행 중(같은 두 명령, `--actor myeongyul_runs/m3_e2e_v15s2_path_ft/M3_E2E/snapshots/transitions_000<t>.pt`, 출력 `myeongyul_runs/m3_e2e_v15s2_path_ft/screen_cf3_t61-63_<t>`, `confirm200_cf3_t12-14_<t>`).
- **경로 보상 미세 조정 신뢰도 화면 결과**(`configs/m3_e2e_v14_eval_cf3.json`; 추천 정책 같은 화면: 지형 61~63 넘어짐 1/400·통과 399/400, 지형 12~14 넘어짐 16/1200·통과 1184/1200):
  - **250k**: 지형 61~63 23조건×16회 넘어짐 0/368·통과 **368/368**, 지형 12~14 6조건×200회 넘어짐 **0/1200**·통과 **1200/1200**(잔디 정지·재출발 200/200).
  - 500k: 넘어짐 0/368·0/1200이지만 0.40 m/s 포화 초과(16회 중 2, 200회 중 37) → 250k가 후보.
  추가 확인 진행: 종합 평가 `tools/m3_report.py`(v13f·v14f 설정, 출력 `myeongyul_runs/m3_e2e_v15s2_path_ft/report_v13f_250k`, `report_v14f_250k`), 인사 동작 2조건×16회.
- **경로 보상 미세 조정 250k 추가 확인**(`myeongyul_runs/m3_e2e_v15s2_path_ft/M3_E2E/snapshots/transitions_000250000.pt`, jit `myeongyul_runs/m3_e2e_v15s2_path_ft/actor_250k.jit`): 인사 동작 2조건×16회 32/32 → 지형 61~63 **25조건×16회 넘어짐 0/400·통과 400/400**(추천 1/400·399/400). 종합 평가 v14f 설정 **184/184**, v13f 설정 183/184(잔디 정지·재출발 1회 기준 미달, 넘어짐 아님). **걸음 품질 9개 모두 OK**(추천은 0.20 m/s 걸음 시간 좌우 차이 8.1 %로 8/9; 후보는 0.20 m/s 4.7/3.1 %). 발끝 각도 +2~6°(추천 +5~9°), 발 간격 10.6~11.6 cm(추천 10.0~10.7), 발 높이 좌우 고름(1.59/1.66 vs 1.34/1.21).
  주의: `tools/m3_report.py`는 `.pt`가 아니라 jit actor만 받음(m3_reliability 출력 폴더의 `actor.jit` 사용).
  하드웨어 허용 범위 비교 진행(추천과 같은 `configs/m3_e2e_v14_envelope.json`, 42조건×50회, 출력 `myeongyul_runs/m3_e2e_v15s2_path_ft/envelope_v14_t50_250k`).
- **후보(v15s2 경로 250k) 하드웨어 허용 범위 비교**(`configs/m3_e2e_v14_envelope.json` 42조건×50회, `myeongyul_runs/m3_e2e_v15s2_path_ft/envelope_v14_t50_250k`): 전체 넘어짐 추천 557 → 후보 401, 기준 통과 1197 → 1425.
  - 크게 좋아짐: **백래시** 1.0° 2→0, 1.25° 30→0, 1.5° 49→0, 2.0° 50→0(2°에서도 넘어지지 않음, 속도 기준만 41회 미달) — 현재 가장 빡빡한 하드웨어 요구였던 항목. 영점 1° 7→1, 2° 27→14. IMU 장착 2° 3→0, 4° 22→10. 자이로 바이어스 1°/s 8→3. 밀기 5 N 10→0, 6 N 21→13, 8 N 50→35. 패킷 손실 3 % 3→0, 5 % 5→0, 연속 2~4개 8→1. 힘 80 % 43→11, 마찰 0.25 통과 22→50.
  - **나빠짐: 지연** 12 ms 0/50 동일, 14 ms 0→15/50(필터 설정, `/private/tmp/claude-501/s/481090959724/scratchpad/envelope_cf3_delay14.json`), 16 ms 1→38~42, 18 ms 10→50. 디딤발 오판은 필터 없이 1 % 10→16·2 % 22→35로 나빠지나 **필터(cf3) 켜면 동일**(0.5·1·2 % 0·1·2 vs 0·1·1).
  - 학습 지연 프로필이 8 ms 하나뿐 → 12·14 ms 프로필을 robust 학습에 추가한 미세 조정 시작: `configs/m3_e2e_v15s2_delay_ft.json`(= v15s2_path_ft + extra_profiles delay12·delay14 + robust profiles에 추가)
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work myeongyul_runs/m3_e2e_v15s2_delay_ft --config configs/m3_e2e_v15s2_delay_ft.json train --transitions 500000 --no-video --init myeongyul_runs/m3_e2e_v15s2_path_ft/M3_E2E/snapshots/transitions_000250000.pt --stage robust`
- 지연 확장 미세 조정 결과(학습 중 gate 250k 160/160, 500k 158/160). 지연·백래시 화면(필터 설정 + delay14, 조건당 50회, 넘어짐/통과):
  - 250k: 12 ms 0/50, 14 ms 0/50, 16 ms 43/0, 백래시 1.5° 0/50, 영점 1° 0/32.
  - **500k: 12 ms 0/50, 14 ms 0/50(추천 0/0 충격 초과), 16 ms 0/0(추천과 같음, 충격 초과), 백래시 1.5° 0/50, 영점 1° 0/36** → 지연 약점 해소, 백래시 강점 유지.
  500k 전체 평가 진행(25조건×16, 6조건×200, 종합 v14f, 허용 범위 42조건×50; 출력 `myeongyul_runs/m3_e2e_v15s2_delay_ft/`).
- **교체 후보 v15s2(지연 확장 500k) 전체 평가 완료(2026-12-26 08:1x)** — `myeongyul_runs/m3_e2e_v15s2_delay_ft/M3_E2E/snapshots/transitions_000500000.pt`(jit `myeongyul_runs/m3_e2e_v15s2_delay_ft/actor_500k.jit`). 계보: v15_full_seed2(단일 실행, seed 20261223) → 경로 보상 3.0 250k(`m3_e2e_v15s2_path_ft`) → 지연 12·14 ms 프로필 추가 500k(`m3_e2e_v15s2_delay_ft`). 추천 정책 대비(같은 설정·seed):
  - 지형 61~63 25조건×16회(`configs/m3_e2e_v14_eval_cf3.json`): 넘어짐 **0/400**·통과 **400/400**(추천 1/400·399/400).
  - 지형 12~14 6조건×200회: 넘어짐 **2/1200**(잔디 직진 1, 잔디 정지·재출발 1)·통과 1198/1200(추천 16/1200·1184/1200, 잔디 정지·재출발 16).
  - 종합 v14f **184/184**, 걸음 품질 **9/9 OK**(추천 8/9).
  - 허용 범위 42조건×50회(`configs/m3_e2e_v14_envelope.json`, 필터 없음): 넘어짐 합계 **557 → 283**, 기준 통과 1197 → 1484. 백래시 1.25° 30→0, 1.5° 49→0, 2° 50→0 / 영점 1° 7→0, 2° 27→9 / IMU 장착 4° 22→8 / 바이어스 1°/s 8→1 / 패킷 3·5 % 3·5→0 / 힘 80 % 43→0 / 지연 12·16·18 ms 0·1·10 → 0·0·10(같음). 나빠진 곳: 밀기 6 N 21→23(비슷), 5 N 10→4는 개선, 디딤발 오판 2 %(필터 없음) 22→27(필터를 켠 운용 설정에서는 경로 250k 기준 동일).
  → **모든 핵심 화면에서 추천 이상**. 추천 정책 교체·번들 재생성은 사용자 확인 후 진행(추천 파일은 그대로 둠).
- 주의: zsh에서 `$W`처럼 여러 단어를 담은 변수는 나뉘지 않음(인자 오류로 한 번 실패). `m3_reliability.py --checks`에 `report`와 개별 조건을 섞으면 오류 → 따로 실행. `cycle_env_delay20`은 지원하지 않는 프로필(이전 결과의 0/0도 같은 이유).

### 2026-12-26 Claude — 추천 정책 교체(사용자 승인): v15s2
- 새 추천 정책 폴더 `myeongyul_runs/m3_e2e_v15s2_rec/`: `checkpoints/recommended.pt`(= `m3_e2e_v15s2_delay_ft/M3_E2E/snapshots/transitions_000500000.pt`), `recommended_actor.jit`, `README.md`(계보). 이전 추천 정책 파일(`m3_e2e_v13e_avg`)은 그대로 둠.
- 번들 `myeongyul_runs/m3_e2e_v15s2_rec/deploy_bundle_v14f/`:
  `python -B tools/export_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14f_eval.json --checkpoint myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt --out myeongyul_runs/m3_e2e_v15s2_rec/deploy_bundle_v14f`
  `python -B tools/check_deploy.py --work myeongyul_runs/m3_e2e_v13c_terrain_ft --config configs/m3_e2e_v14_envelope_cf3.json --checkpoint myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt --bundle myeongyul_runs/m3_e2e_v15s2_rec/deploy_bundle_v14f --cases cycle:nominal,cycle:drop,cycle:env_contact01 --seeds 4 --torch-policy` → **12/12 결과 일치, 행동·추정기 차이 0**.
- 디딤발 오판(필터 켬, `configs/m3_e2e_v14_envelope_cf3.json`, 50회): 0.5·1·2·5 % 넘어짐 0·1·1·21(이전 정책 0·1·1·26). 출력 `myeongyul_runs/m3_e2e_v15s2_rec/envelope_cf3_contact/`.
- 영상 14개 `myeongyul_runs/m3_e2e_v15s2_rec/videos_recommended_v14f/`(이전과 같은 목록·설정, 스크립트 `/private/tmp/claude-501/s/481090959724/scratchpad/rec_v15s2.sh`): **모두 8/8 통과**(이전 정책은 cycle_contact01 7/8).
- 문서 갱신: `README.md`(추천 정책 행), `AGENTS.md`, `docs/HW_ENVELOPE.md`(맨 위에 새 정책 기준 허용치 표 — 백래시 1° → 1.5°, IMU 장착 1° → 2°, 지연 10 → 12 ms, 무작위 손실 1 → 3 %; 이전 표는 아래에 보존; 점검 목록 갱신), `docs/FIELD_TEST.md`(번들 명령·경로), `docs/M3_E2E.md`(v15 절 메모).

### 2026-12-26 Claude — 새 추천 정책도 설정 하나로(v16, 사용자 요청)
- `configs/m3_e2e_v16_full.json`(생성 스크립트 `/private/tmp/claude-501/s/481090959724/scratchpad/v16/make_v16.py`) = `configs/m3_e2e_v15_full_seed2.json` + 재시작 단계 2개: `p9_path`(= `configs/m3_e2e_v15s2_path_ft.json` robust, 250k, `init_mix` = v15 최종 평균 [[p8_v13c@start, 0.6], [p8_v13c, 0.4]]), `p10_delay`(= `configs/m3_e2e_v15s2_delay_ft.json` robust, 500k, p9 끝에서 시작). 최상위 `final_mix` [[p10_delay, 1.0]] → `checkpoints/final.pt`, `final_actor.jit` = p10 끝.
- 코드(백업 `myeongyul_runs/code_snapshot_before_v16_full/tools/m3_e2e.py`): `validate_config`의 단계 프로필 검사를 첫 실행 구간 단계에만 적용(뒤 구간은 `validate_phases`가 그 구간 실행 설정으로 검사 — p10의 `extra_profiles` delay12·delay14는 그 구간 run에만 있음). 기존 설정 검증 결과 같음, 알 수 없는 프로필·run에서 extra_profiles를 뺀 경우는 여전히 거절.
- p9·p10 구간 실행 설정(`run_config`) = 원래 미세 조정 설정(최상위·단계 모두 차이 없음).
- 뒷부분 시험 진행: init_mix를 뺀 사본으로 `--init myeongyul_runs/m3_e2e_v15_full_seed2/M3_E2E/checkpoints/final.pt --stage p9_path` → final.pt를 추천 정책과 비교.
- 뒷부분 시험 통과: p9 250k → 재시작 → p10 500k → final_mix, **final.pt = 추천 정책 `m3_e2e_v15s2_rec` recommended.pt(차이 0.0)**.
- 전체 학습 시작(약 2시간 반 예상):
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work myeongyul_runs/m3_e2e_v16_full --config configs/m3_e2e_v16_full.json train --transitions 25000000 --no-video`
  기대: 18.0M에 p9, 18.25M에 p10, 18.75M 종료 → `checkpoints/final.pt` = 추천 정책(차이 0).
- 전체회의(2026-12-26 22:30)용 정리 문서 작성(사용자 요청): Claude Docs 「M3 보행 강화학습 진행 정리 (전체회의용)」 https://claude.ai/artifact/9jmpb11qekf6L8QZ3TdMnm (한눈에 보기, 요청 3가지 대비, 진행 경과, 현재 정책 성능, 하드웨어 조건, 재현성, 남은 과제, 용어·파일 위치). v16 전체 학습 확인 결과가 나오면 재현성 절 5번 갱신 필요.
- `docs/HW_ENVELOPE.md` 새 정책 표의 밀기 단위 오기 수정("4 N·s" → "4 N(0.4 N·s), 0.1 s 동안").
- 전체회의용 진행 상황을 사용자 Google 문서 「12.26(토)」(https://docs.google.com/document/d/1KOeka3kDSlzLjgtL6U5WG0dtsrQGPd55cxeqTPzgLqU/edit)에 작성(사용자 요청: 내부 버전 이름·파일 경로 없이). Discord_Archive(Drive, 읽기만) 확인 내용: 12/21 강화학습팀 과제 3가지, 옷 끼임 우려(12/23), 음성팀 Speech-to-Action "제자리 돌기"(정책은 직진 속도·정지만 지원 → 명령 형식 요청), 기계팀 허용 범위 조사 예정(12/23). 문서 구성: 요약, 과제별 진행 표, 성능 표(12/23 정책 대비), 주요 진행, 협조 요청(허용치 표, 제어 보드 연동, 동작 명령, 옷), 남은 과제.
  - 회의 문서에 향후 일정 추가: 12/29(화) 부팀장과 향후 계획 수립, 1월 초중순 강화학습팀 전체 회의(사용자 요청).
- **v16 전체 학습 완료(2026-12-26 12:24, 2시간 25분)**: `myeongyul_runs/m3_e2e_v16_full/M3_E2E/checkpoints/final.pt`(+`final_actor.jit`) = 추천 정책 `myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt`, **actor·critic 최대 차이 0.0**. 단계: 걸음 단계 gate 통과 → robust → 10.0M p2 … 17.5M p8 → 18.0M p9_path → 18.25M p10_delay → 18.75M 종료. 마지막 gate 158/160(0.25~0.40 모두 8/8). → **현재 추천 정책을 설정 하나·명령 하나로 처음부터 재현 가능**:
  `/opt/anaconda3/envs/myeongyul/bin/python -B tools/m3_e2e.py --work <새 폴더> --config configs/m3_e2e_v16_full.json train --transitions 25000000 --no-video`
- README 갱신(GitHub 업데이트 준비, 사용자 요청): 1절 현재 상태(2026-12-26: 추천 정책 v15s2, 설정 하나로 재현 `configs/m3_e2e_v16_full.json`, 성능, 하드웨어 허용 범위, 실기 준비, 시스템 옵션 5종, 알려진 한계), 2절 빠른 시작(재현 명령, `m3_reliability`·번들 명령, 단일 실행 계보 키 설명), 3절 저장소 구조(새 도구·문서), 5절 버전 이력(v13~v16), 7절 계보. 이전 README 사본 `/private/tmp/claude-501/s/481090959724/scratchpad/README_before_20261226.md`. 커밋은 하지 않음(사용자가 직접).
