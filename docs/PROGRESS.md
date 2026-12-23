# M3 E2E 보행 학습 진행 기록 (Codex ↔ Claude 공유)

> 기록 규칙은 [AGENTS.md](../AGENTS.md) 참고. "현재 상태"와 "다음 작업"은 항상 최신으로 덮어쓰고, "작업 로그"는 아래에 추가만 한다.

## 현재 상태 (2026-12-23, Claude)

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
- **알려진 한계**: 자이로 바이어스 heading 드리프트(상태 추정기가 내부적으로 바이어스를 보정하므로 바깥에서 보정하면 이중 보정이 됨 → 추정기 수정 또는 절대 방향 센서 필요). 패킷 손실 시 추정기 fault 종료(복구 옵션 있음). robust 통과 후 계속 학습하면 결정적 재출발이 흔들림(seed 2, patience 3 시험에서 확인 → 자동 종료와 best 체크포인트로 대응). 노면 μ·무르기는 추정값(실기 보정 필요). 이어 학습 계보(v10e~v11g)에서는 비대칭·정지 발끝 안쪽 회전이 누적됐으나 처음부터 학습하면 생기지 않음.

## 확정된 결정 (사용자)

1. "최소 0.35 m/s"는 실기 기준. 시뮬에서는 0.40 nominal 통과와, robust 단계(10개 외란 프로필)에서 0.35 cycle gate 통과를 목표로 함.
2. 0.40에서도 gate 기준을 그대로 적용함(포화 ≤ 20% 등).
3. 통과 판정 속도는 0.25~0.40. 0.20은 학습 비중만 소량 유지하고 판정에서 제외(평가와 기록은 계속함).
4. v6는 버전 번호를 유지한 채 위 내용을 모두 반영하고, scratch로 학습함.
- 참고: 한때 "최고 속도 0.35"로 정하고 walk_040을 제거했으나(2026-12-22), 요구사항이 "최소 0.35"로 확인되어 위 결정으로 대체됨.


## 다음 작업

1. 실기 시험: 추천 정책(`m3_e2e_v12k_avg` recommended)으로 `docs/FIELD_TEST.md` 절차. 실기 펌웨어에도 고장 후 재개(0.1 s)와 부팅 자이로 보정(정책 시작 전 2 s)을 넣어야 함.
2. 시뮬 개선 후보: 가정 밖 거친 노면 여유(μ 0.25 충격 경계선, 요철 8 mm 정지·재출발 6/8), 평가 회차 확대로 정책 선택 안정화.
3. 정리: reward 코드 v2~v12 분기 정리 후 v13 설정으로 scratch 재현.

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

