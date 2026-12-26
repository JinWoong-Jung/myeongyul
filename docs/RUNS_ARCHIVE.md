# 학습 run 기록과 정리 (2026-12-24, Claude)

`myeongyul_runs/` 정리 기준과 실패·미채택 run의 기록. 자세한 경과는 `docs/PROGRESS.md` 작업 로그(run 이름으로 검색).
정리 전 전체: run 폴더 102개(+ 코드 백업 37개), 37 GB.

## 1. 유지 (현재 기준·추천 정책 계보·진행 중)

| run | 이유 |
|---|---|
| `m3_e2e_v13e_avg` | **현재 추천 정책**(`checkpoints/recommended.pt`), 배포 번들 `deploy_bundle_v13f/`, 영상, 평가 결과 |
| `m3_e2e_v12k_avg` | 이전 추천 정책(avg30) |
| `m3_e2e_v13c_terrain_ft` | 추천 정책 평균 재료(500k), **모든 평가 명령의 `--work`(네이티브 빌드 `.plant`)** |
| `m3_e2e_v12h_ft`, `m3_e2e_v12j_ft` | 이전 추천 정책(v12k avg30) 재료 |
| `m3_e2e_v12_e2e` | 처음부터 학습으로 검증된 v12 기준 run |
| `m3_e2e_v13_stagegyro_seed73521`, `m3_e2e_v13_stagegyro_robust_ln` | 처음부터 학습 권장 구성(stagegyro + 저노이즈) 결과 |
| `m3_e2e_v14_ft`, `m3_e2e_v14_avg`, `m3_e2e_v14_ablation`, `m3_e2e_v14{a_ctrl,b_arm,c_gest,d_extrap}_ft` | v14(CAD 팔)와 잔디 재출발 원인 분리 실험 |
| `m3_contact_friction_audit`, `m3_e2e_preflight_verified` | 학습 run이 아닌 검증 기록(작음) |
| `code_snapshot_*` (37개) | 코드 수정 전 백업(AGENTS.md 규칙, 합계 수 MB) |

## 2. 실패·미채택 run (39개, 15.7 GB)

### 2-1. 처음부터 학습에서 걷기를 찾지 못함

| run | 구성 | 실패 내용 |
|---|---|---|
| `m3_e2e_scratch_10m` | 초기 scratch | 10M 동안 walk_020 미통과 |
| `m3_e2e_v2_scratch_1m` | v2 | 0.20 완주는 했으나 gate 0/8(포화 54 %, 충격 2.65 BW, 종종걸음) |
| `m3_e2e_v3_scratch` | v3 | 0.20 gate 0/8(속도 0.226 초과) |
| `m3_e2e_v6` | v6 | 제자리 서기로 수렴(보폭 제곱 착지 보상 때문) |
| `m3_e2e_v7` | v7(reward_options 없음) | v6와 같이 걷기 발견 실패 |
| `m3_e2e_v11e_scratch`, `m3_e2e_v11f_scratch` | v11 scratch | 초기 포화 비용(15)이 넘어짐 벌점보다 커서 빨리 넘어지는 쪽을 학습(에피소드 0.7 → 0.24 s) → v12 단계별 보상의 계기 |
| `m3_e2e_v12_rollall_failed` | v12 초안 | roll 비용을 전 단계에 켬 → 서 있기로 수렴 |
| `m3_e2e_v13g_e2e_failed_rng` | v13g | `terrain_variants` 추첨이 잔디 없는 단계의 난수 흐름을 바꿈 → 수정 |
| `m3_e2e_v13g_e2e_failed_2nd` | v13g(난수 수정 후) | 부팅 자이로 보정 때문에 seed 73521이 걷기 못 찾음 |
| `m3_e2e_v13h_e2e_failed_seed73521` | v13h | 같은 원인(부팅 보정·고장 복구가 초반 경로를 바꿈) |
| `m3_e2e_v13s_e2e_seed2_failed_stand`, `m3_e2e_v13s_e2e_seed73521_failed_stand` | v13s | 3.1M까지 서 있기로 수렴 |
| `m3_e2e_v13u_e2e_seed73521_std03` | 초기 행동 std 0.3 | 앞으로 쏠리는 이동만, 교대 착지 0 → 코드 되돌림 |
| `m3_e2e_v13z_a_seed73521_failed_nowalk`, `m3_e2e_v13z_c_seed73521_failed_nowalk` | 요인 분리(자이로+지형, 자이로만) | 1M 교대 착지 0 → **원인 = 첫 단계부터 부팅 자이로 보정**(stagegyro로 해결) |

### 2-2. 학습 중 붕괴·흔들림으로 중단

| run | 실패 내용 |
|---|---|
| `m3_e2e_v10j_imp50` | impact 50 → 재출발 0~38 %로 악화, 0.875M 중단 |
| `m3_e2e_v12_patience3_stopped` | robust 통과 후 계속 학습 → 67·55로 하락(자동 종료·best 체크포인트 도입 계기) |
| `m3_e2e_v13h_e2e_seed2` | robust 단계 결정적 재출발 뒤집힘으로 12.6M까지 통과 못 함(gate 15/112) |
| `m3_e2e_v13t_e2e_seed4` | stop_restart 0/16 ↔ 16/16 흔들림(12.75M) |
| `m3_e2e_v13y_sr_fast_seed4` | 0.40 슬롯 추가해도 0.40 속도 미달 그대로, 1.75M 중단 |
| `m3_e2e_v13w_robust_cont` | 처음부터 학습 정책 robust 3M 추가 → 학습 외 지형 넘어짐 74~82/368(시작점 50, 추천 2) |

### 2-3. 미세 조정 실험 중 채택하지 않은 것

| run | 시도 | 결과 |
|---|---|---|
| `m3_e2e_v12c_ft`, `m3_e2e_v12d_ft` | roll 비용(roll_steady 없음) | roll은 줄었지만 잔디 0/8(재출발 체중 이동 막음) |
| `m3_e2e_v13_ft` | 시스템 옵션 켠 robust 미세 조정 | 거친 노면 여유 개선 시도, 채택 안 함 |
| `m3_e2e_v13b_grass_ft` | 잔디 비중 증가 + 지형 변형 | 0.40 포화 25 %로 대체 불가 |
| `m3_e2e_v13d_sat22_ft` | 포화 비용 상향 | gate 23/144 |
| `m3_e2e_v13d_satjoint_ft` | 관절별 포화 가중 | 약한 구동 0/8, 선별 넘어짐 10~11/368 |
| `m3_e2e_v13f_hold_ft` | 새 추천 정책에서 500k | 0.40 0/8 |
| `m3_e2e_v13g_burst_ft` | 연속 패킷 손실 학습 | 유의한 개선 없음 |
| `m3_e2e_v13i_lowlr_ft` | 저학습률 | 포화 여유 먼저 깎임, 패킷 손실 넘어짐 11/200 |
| `m3_e2e_v13j_barrier_ft` | 포화 barrier | 포화 오히려 증가, gate 0/144 |
| `m3_e2e_v13k_warmup_ft` | critic 예열 | 0.40 붕괴 그대로 |
| `m3_e2e_v13l_lowstd_ft`, `m3_e2e_v13l_lowstd_ft_seed2` | 행동 std 제한 | 학습 중 gate는 좋았으나 200회에서 잔디 넘어짐 13~46 |
| `m3_e2e_v13m_lowstd_terrain16_ft` | std 제한 + 지형 16 | 약한 구동 0/8, 포화 22 % |
| `m3_e2e_v13o_drop_ft` | 패킷 손실 비중 증가 | 평균 정책도 추천과 동등 → 채택 안 함 |
| `m3_e2e_v13p_robust_stable` | robust 안정화(max_lr·예열) | gate 16~195/224 출렁임 |
| `m3_e2e_v13r_lownoise_ft` | 저노이즈를 미세 조정에 | 0.40 0/16 |

## 3. 대체된 run (45개, 16.8 GB; 당시 성공했지만 이후 버전으로 대체)

v3 ft~v5, v7_main~v9d, v10~v10k, v11a~v11k, v12a/b/e/f/g/i ft, v13h seed3·4(walk_025 시험), v13q(저노이즈 robust), v13t seed2(처음부터 학습 통과), v13x(stop_restart 저노이즈), v13z b·d(요인 분리 성공 조건). 결과는 `docs/PROGRESS.md` Run 요약 표와 작업 로그에 있음.

## 4. 정리 방식 (2026-12-24 실행 완료: 37 GB → 7.9 GB)

- 실패·미채택(2절): 작은 기록(`config.json`, `summary.json`, `logs/progress.csv`, 마지막 `curriculum_gate/metrics.csv`)만 `myeongyul_runs/_archive_records/<run>/`로 옮기고 폴더 삭제.
- 대체된 run(3절): 폴더는 두고 평가 trace(`*.npz`)와 `snapshots/`만 삭제(약 14.5 GB). 설정·요약·로그·지표 CSV·`checkpoints/`(best 정책)는 유지.
- 유지(1절)는 손대지 않음.

- 실행 결과: 실패·미채택 39개 삭제(기록 5.2 MB는 `myeongyul_runs/_archive_records/`; `m3_e2e_v12_patience3_stopped`, `m3_e2e_v13t_e2e_seed4`는 마지막 평가가 중단된 상태라 마지막 gate 지표 파일 없음), 대체된 45개는 trace·스냅샷 삭제(각 폴더 25~135 MB로 축소, `checkpoints/` 유지). 삭제된 run의 스냅샷을 쓰는 명령(PROGRESS 과거 기록)은 더 이상 실행되지 않음.
