# 명율이 M3 보행 RL 저장소

> 개인적으로 여러 방법을 시도해 보기 위해 만든 사적인 실험용 저장소입니다. 팀 공식 저장소가 아닙니다.

67 cm, 2.903233 kg 이족보행 로봇 **M3**의 보행 정책을 MuJoCo 시뮬레이션에서 PPO로 학습하는 저장소다. 이 문서는 개발에 참여하는 팀원을 위한 안내서다. 매일 바뀌는 실험 상태와 수치는 [docs/PROGRESS.md](docs/PROGRESS.md)에 기록하고, 이 README에는 구조, 실행 방법, 규칙만 둔다.

## 1. 현재 상태 요약 (2026-12-26)

| 항목 | 내용 |
|---|---|
| 요구사항 | 보행 속도 **최소 0.35 m/s(실기 기준)**. 시뮬 목표는 0.40 m/s nominal 통과와 0.35 m/s 외란 프로필 통과. 팀 과제(12/21): 다양한 바닥(교내 나무, 대리석, 잔디; 계단 제외), 간단한 팔 동작(위·아래), 0.35 m/s 이상 |
| **추천 정책** | **`myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt`**(+`recommended_actor.jit`, 계보는 같은 폴더 `README.md`). 평가 기준 설정 `configs/m3_e2e_v14f_eval.json`(CAD 팔 B + 시스템 옵션 5종) |
| **설정 하나로 재현** | `configs/m3_e2e_v16_full.json` 하나로 처음부터 학습하면 약 2시간 25분(18.75M transitions) 뒤 `checkpoints/final.pt`가 추천 정책과 **비트 단위로 같다**(2026-12-26 확인). 학습은 결정적(같은 seed·설정·코드면 결과 동일) |
| 성능(시뮬레이션) | 0.20~0.40 m/s 직진, 0.35 m/s 정지·재출발 3회, 외란 9종, 노면 3종, 팔 동작 통과. 넘어짐: 학습에 없던 잔디 지형 25조건 × 16회 **0/400**, 6조건 × 200회 **2/1200**(이전 정책 16). 종합 평가 184/184, 걸음 품질 판정 9/9 OK(0.35 m/s cadence 약 4.1/s, 보폭 약 7 cm, 발 간격 약 11 cm, roll 진동 약 3°) |
| 하드웨어 허용 범위 | [docs/HW_ENVELOPE.md](docs/HW_ENVELOPE.md)(전장부·기계팀용). 관절 백래시 ≤ 1.5°(권장 1°), 영점 ≤ 1°(권장 0.5°), IMU 장착 ≤ 2°, 지연 ≤ 12 ms, 패킷 손실 무작위 ≤ 3 %·연속 ≤ 2개, 12 V 안정화, 서보 토크 ≥ 사양 85 % |
| 실기 준비 | 배포 번들 `myeongyul_runs/m3_e2e_v15s2_rec/deploy_bundle_v14f/`(numpy 런타임 `deploy/m3_runtime.py`, torch·MuJoCo 불필요, 시뮬레이션 제어기와 행동·추정 상태 비트 단위 일치 12/12), 실기 절차·로그 점검은 [docs/FIELD_TEST.md](docs/FIELD_TEST.md). 영상 14개 `videos_recommended_v14f/`(모두 8/8) |
| 시스템 옵션(config, 기본 꺼짐) | `fault_recovery_steps`(추정기 고장 복구), `gyro_boot_calibration`(부팅 자이로 보정), `fault_hold_action`(고장 중 직전 명령 유지), `missing_extrapolate`(패킷 누락 틱 관절각 예측), `contact_filter`(디딤발 판단 중앙값 필터). 런타임·번들에도 같은 동작이 들어 있다 |
| 알려진 한계 | 직진 속도와 정지·재출발만 학습(방향 전환·제자리 돌기 없음). 다리·몸통 옷은 미반영(팔 소매·장갑은 반영). 지연 16 ms 이상, 옆 밀기 6 N(0.1 s) 이상에서 넘어짐 증가. 자이로만으로 방향을 재므로 오래 걸으면 방향이 서서히 틀어짐. 노면 마찰·무르기는 추정값(실기 보정 필요). 0.40 m/s 초과는 미시험. 같은 레시피도 seed에 따라 출발 직진성이 달라질 수 있음 |
| 이전 추천 정책 | `m3_e2e_v13e_avg`(~12-25, 재현 설정 `configs/m3_e2e_v15_full.json`), `m3_e2e_v12k_avg`(~12-23). 비교 수치는 [docs/PROGRESS.md](docs/PROGRESS.md) |

## 2. 빠른 시작

### 환경 (macOS Apple Silicon / Linux x86-64 CPU)

Python 3.12, MuJoCo 3.14.0, PyTorch CPU를 사용한다. macOS는 Xcode Command Line Tools(`xcode-select --install`)가 필요하다. 영상 생성에는 FFmpeg(`libx264` 또는 `libopenh264`)가 필요하다. 네이티브 스텝퍼(C++/OpenMP)는 실행할 때 작업 디렉터리 사본에서 CMake로 빌드되며, 연구 원본은 수정하지 않는다.

```bash
# macOS
conda env create --file environment.yml          # 기존 환경이면: conda env update --name myeongyul --file environment.yml
conda activate myeongyul
python -m pip install -r requirements-macos-arm64.txt -r requirements-training.txt

# Linux x86-64 CPU
conda env create --file environment-linux-x86_64.yml
conda activate myeongyul
python -m pip install -r requirements-linux-x86_64-cpu.txt -r requirements-training.txt
```

Windows x64 원본 환경은 `requirements.txt`를 사용한다(레거시 경로, 10절). CUDA 학습을 하려면 CPU 전용 PyTorch 핀을 서버 드라이버에 맞는 CUDA 빌드로 바꿔야 한다. 물리 시뮬레이션은 CPU에서만 돈다.

### 동작 확인

```bash
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/e2e_inspect" --config configs/m3_e2e_v13_smoke.json inspect
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/e2e_smoke" --config configs/m3_e2e_v13_smoke.json train --transitions 400 --no-video
```

### 학습, 이어 학습, 평가

```bash
# 추천 정책을 처음부터 재현(설정 하나, 명령 하나, 약 2시간 25분). 결과: M3_E2E/checkpoints/final.pt, final_actor.jit
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v16_full.json train --transitions 25000000 --no-video

# end-to-end 학습(처음부터, 전 curriculum). --work는 실험마다 새 경로를 쓴다.
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v12.json train --transitions 20000000

# 같은 run 연장: config와 코드 fingerprint가 같아야 함
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v12.json train --transitions 30000000 --resume

# 다른 run의 체크포인트에서 시작(actor/critic만 가져오고 optimizer는 새로 생성), 원하는 curriculum 단계부터
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<new_run>" --config configs/<cfg>.json train --transitions 3000000 \
  --init "$PWD/myeongyul_runs/<run>/M3_E2E/checkpoints/curriculum/best_<stage>.pt" --stage <stage>

# 독립 평가(+영상). 속도: 0.1/0.2/0.25/0.3/0.35/0.4, 모드: std(20 s) 또는 cycle(36 s, 정지·재출발)
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v12.json eval \
  --actor myeongyul_runs/<run>/M3_E2E/checkpoints/curriculum/best_robust_actor.jit \
  --speed 0.35 --mode cycle --profiles nominal,grass --video --output myeongyul_runs/<run>/eval_grass

# 정책 하나 종합 평가(속도별·정지재출발·외란 9종·노면·팔 + 걸음 품질 검사, 병렬)
python -B tools/m3_report.py --work myeongyul_runs/<run> --config configs/m3_e2e_v12.json \
  --actor <actor.jit> --output myeongyul_runs/<run>/report_<name> --jobs 3
```

넘어짐 확률(조건당 수백 회)과 실기 번들:

```bash
# 학습에 없던 잔디 지형 61~63에서 25조건 × 16회 / 지형 12~14에서 핵심 6조건 × 200회
python -B tools/m3_reliability.py --work myeongyul_runs/<run> --config configs/m3_e2e_v14_eval_cf3.json --actor <ckpt.pt> \
  --output <dir> --checks report --trials 16 --terrain-variant 61,62,63
python -B tools/m3_reliability.py --work myeongyul_runs/<run> --config configs/m3_e2e_v14_eval_cf3.json --actor <ckpt.pt> \
  --output <dir> --checks std_040,std_grass,cycle_grass,cycle_weak_drive,cycle_drop,cycle_arm_gestures --trials 200 --terrain-variant 12,13,14
# 하드웨어 허용 범위(42조건 × 50회)
python -B tools/m3_reliability.py --work myeongyul_runs/<run> --config configs/m3_e2e_v14_envelope.json --actor <ckpt.pt> --output <dir> --checks <cycle_env_...> --trials 50
# 배포 번들 만들기와 폐루프 검증(docs/FIELD_TEST.md 6절)
python -B tools/export_deploy.py --work myeongyul_runs/<run> --config configs/m3_e2e_v14f_eval.json --checkpoint <ckpt.pt> --out <bundle>
python -B tools/check_deploy.py --work myeongyul_runs/<run> --config configs/m3_e2e_v14_envelope_cf3.json --checkpoint <ckpt.pt> \
  --bundle <bundle> --cases cycle:nominal,cycle:drop,cycle:env_contact01 --seeds 4 --torch-policy
```

`tools/m3_report.py`는 TorchScript actor(`*_actor.jit`)만 받는다. `m3_reliability.py`는 `.pt`도 받고 출력 폴더에 `actor.jit`을 만든다.

**단일 실행 계보 키**(stage, 모두 기본 꺼짐): `transitions`(그 단계 고정 학습량, 채우면 gate와 무관하게 다음 단계), `restart`(+`run`: 그 단계에서 새 optimizer·seed·env로 시작하고 최상위 설정을 덮어씀 = `train --init <직전 가중치> --stage <단계>`와 같음), `init_mix`(앞 단계 끝 가중치들의 actor 평균으로 시작). 최상위 `final_mix`는 학습 끝에 지정한 가중치를 평균해 `checkpoints/final.pt`로 저장한다. 손으로 이어 붙이던 미세 조정·가중치 평균 계보를 설정 하나로 옮길 때 쓴다(`docs/M3_E2E.md` v15 절).

robust 단계 미세 조정(평가 시점마다 `snapshots/`에 정책 저장):

```bash
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<ft_run>" --config configs/m3_e2e_v12_robust_ft.json train --transitions 3000000 \
  --init "$PWD/myeongyul_runs/<e2e_run>/M3_E2E/checkpoints/curriculum/best_robust.pt" --stage robust
```

v12는 `"parallel_evaluation": 3`(학습 중 평가를 작업자 3개로 병렬 실행, 결과는 순차와 동일, 평가 시간 약 절반)과 `"stop_after_curriculum": true`(마지막 단계를 통과하면 종료)를 쓴다.

1M transitions는 Apple Silicon 10코어 기준 약 3분이 걸린다(250k마다 평가가 추가됨). 진행 바의 `S`는 curriculum 단계, `R`은 최근 평균 보상, `E`는 에피소드 길이(초), `F`는 넘어진 횟수, `G`는 현재 gate 통과 수다.

## 3. 저장소 구조

| 경로 | 역할 |
|---|---|
| `tools/m3_e2e.py` | **현행 진입점**: train / eval / benchmark / inspect, curriculum, gate, 체크포인트, resume/init/stage |
| `simulator/m3_env.py` | 100개 병렬 환경, 센서 지연·노이즈, 관측 계약(Actor 53 / Critic 95), 에피소드 관리 |
| `simulator/reward.py` | 보상 함수(`reward_version` 10 하나, 차이는 `reward_options`로만 둠) |
| `rl/m3_ppo.py` | Actor/Critic(SiLU MLP 512/256/128), PPO, GAE, mirror loss, KL 기반 LR |
| `rl/evaluation.py` | 결정적 평가, gate 판정(`score`), best 선정(`criteria_rank`), 영상 렌더링 |
| `configs/m3_e2e_v*.json` | 버전별 학습 구성. `*_smoke.json`은 짧은 동작 확인용 |
| `tools/gait_metrics.py`, `posture_symmetry.py`, `leg_posture.py`, `saturation_regimes.py` | 분석 도구(8절) |
| `simulator/contact_filter.py` | 디딤발 판단 중앙값 필터(추정기 원본 `research/`는 수정하지 않고 하위 클래스로 구현) |
| `tools/m3_reliability.py`, `m3_report.py`, `gait_quality.py` | 넘어짐 확률(조건당 수백 회), 종합 평가, 이상 보행 판정 |
| `deploy/m3_runtime.py`, `tools/export_deploy.py`, `check_deploy.py`, `field_log_check.py` | 실기 런타임(numpy), 번들 생성, 폐루프 검증, 실기 로그 점검 |
| `tools/average_policies.py`, `m3_seed_retry.py`, `m3_full_train.py` | 가중치 평균, 처음부터 학습 seed 자동 교체, 단계별 계보 재현 |
| `docs/HW_ENVELOPE.md`, `docs/FIELD_TEST.md`, `docs/RUNS_ARCHIVE.md` | 하드웨어 허용 범위, 실기 실험 절차, 정리한 run 기록 |
| `docs/PROGRESS.md` | **진행 기록**(현재 상태, 결정, run 요약, 작업 로그) |
| `docs/M3_E2E.md` | E2E 설계 상세(관측·행동 계약, curriculum, 버전별 reward 요약) |
| `AGENTS.md`, `CLAUDE.md` | AI 에이전트(Codex/Claude Code) 작업 규칙. 사람에게도 유효한 개발 규칙이 들어 있음 |
| `research/` | 연구 원본(M3 모델 XML/메시, 서보·센서 코드, K210 연구). **수정 금지** |
| `upstream/skku-mascot-v0/` | 팀 원본 V0 코드와 CAD |
| `verification/` | 날짜별 검증 기록과 선별한 결과물 |
| `tools/run.py`, `m3_ppo.py`, `k210_worker.py`, `focus_eval.py`, `m3_worker.py`, `m3_environment.py` | 레거시 경로(10절) |
| `myeongyul_runs/` | 로컬 작업 디렉터리(**git 제외**). 플랜트 사본, 네이티브 빌드, 체크포인트, 로그, 영상 |

## 4. 시스템 구성

- **물리/제어**: MuJoCo 500 Hz, 정책 50 Hz. 13축 관절 목표각 = 홈 자세 + `tanh(action) × action_scale_rad`(허리 0.25, 다리 hip yaw/roll/pitch, knee, ankle pitch/roll = 0.45/0.50/0.85/0.65/0.45/0.35 rad). 저수준은 원본 C++ 서보 모델(`research/Phase6_0_.../Source/legacy/sensor_plant.cpp`)로, PD, 토크-속도 곡선, hold/brake 한계, 자기충돌 예측 guard를 포함한다.
- **관측**: Actor 53 = gyro 3, gravity 3, 속도 명령 3, 관절각 13, 관절속도 13, 직전 행동 13, 추정 속도 2, 추정 방향 sin/cos 2, 추정 횡변위 1(실기에서 얻을 수 있는 값만). Critic 95 = Actor + 시뮬 참값(root 속도, 높이, COM, 토크, 포화, 접촉 하중, 발 속도·높이).
- **학습**: 100 env × 50 step = 업데이트당 5,000 transitions. PPO(clip 0.2, epoch 4, minibatch 8, γ 0.99, λ 0.95), target KL 0.01 기반 LR 조정, mirror loss 0.5(좌우 equivariance).
- **Curriculum**(v10c 이후, 8단계): 250k마다 평가하고, 현재 단계 gate를 **75% 이상으로 2회 연속** 통과하면 다음 단계로 간다. 환경마다 목표 속도 슬롯이 고정되어 있어 실패로 reset되어도 속도별 비중이 유지된다.

  | 단계 | 학습 속도(m/s) | gate(판정 속도) |
  |---|---|---|
  | walk_020 | 0.20 | 0.20 |
  | walk_025 | 0.20, 0.25×2 | 0.25 |
  | walk_030 | 0.20, 0.25, 0.30×2 | 0.25, 0.30 |
  | walk_035 | 0.20, 0.25, 0.30, 0.35×2 | 0.25~0.35 |
  | walk_0375 | 0.20, 0.25, 0.30, 0.35, 0.375×2 | 0.25~0.375 |
  | walk_040 | 0.20~0.35, 0.40×2 | 0.25~0.40 |
  | stop_restart | 0~0.40(0.40×2), 정지·재출발 주기 60%(v11) | 0.35 cycle + 0.25~0.40 |
  | robust | 같은 속도, 외란 10종(nominal, delay, bias, mount, friction, backlash, drop, low_voltage, weak_drive, impact) + 노면 3종(wood, marble, grass) + 팔(arms) | 0.35 cycle(14 프로필 × 8) + 0.25~0.40 |

  **단계별 reward 덮어쓰기(v11h)**: 단계에 `reward`/`reward_options`를 넣으면 그 단계 학습 동안만 기본값을 대체한다. 처음부터 학습할 때 포화 15·충격 35를 바로 쓰면 정책이 "빨리 넘어지는 쪽"을 배우고, roll 각속도 벌점(balance 1.0)이 있으면 발을 떼지 못한다. 그래서 walk_020은 포화 3, 충격 10, tracking 3.5, balance 0.3, walk_025/030은 포화 8, walk_035는 충격 20, walk_0375는 포화 15·tracking 4.5로 두고, walk_040부터 기본값(포화 15, 충격 35, tracking 6, cadence 3, tracking 폭 0.03)을 쓴다.

  `gate_all_speeds`가 켜져 있으면 `gate_speeds`의 **모든 속도가 동시에** 통과해야 진급한다(가장 낮은 통과율 기준). 0.20은 학습에는 쓰지만 판정에서는 뺐다(요구사항 결정).
- **gate 기준**(`rl/evaluation.py:score`, std 모드, seed 4개 × 2 trial = 8): 20초 완주, geometry OK(자기충돌 간격 ≥ -0.05 mm), 착지 충격 p95 ≤ 1.8 BW, 최대 횡이탈 ≤ 10 cm, 최대 기울기 ≤ 20°, RMS 기울기 ≤ 12°, **관절별 평균 포화율의 최댓값 ≤ 20%**, |진행 방향| ≤ 5°, |속도 − 명령| ≤ 0.02 m/s. 여기서 포화는 PD 요구 토크가 서보 허용 토크를 넘은 서브스텝 비율이다.

## 5. 보상(v10 코드 + v11 옵션, 22개 항목)과 버전 이력

`simulator/reward.py`의 `reward_terms`는 `reward_version` 10 하나만 남아 있다(2026-12-23 정리: v1~v9 분기, `lead_cue`, `speed_judge: ema`를 제거했고, 정리 전 코드는 `myeongyul_runs/code_snapshot_before_reward_cleanup/`에 있음). 버전 간 차이는 `reward_options`(파일 맨 위 docstring에 목록)와 단계별 덮어쓰기로만 둔다. 가중치는 config의 `reward`에 있다(`termination`, `alternating_step`, `cadence`는 이벤트당, 나머지는 초당).

| 분류 | 항목(가중치, v11h 기본값 = walk_040 이후) | 내용 |
|---|---|---|
| 속도 | tracking 6.0, progress 2.0, stall 0.35 | 명령 속도 추종(0.1 s 평활 속도, 폭 0.03, walk 단계는 0.05). 명령 초과 시 quality 감소(명령 ramp 이후, 0.10 m/s 초과에서 0) |
| 방향 | lateral 1.0, path 1.0, heading 1.0 | 횡속도, 횡변위(상한 1 m), yaw 오차 |
| 자세/균형 | upright 0.5, balance 1.0 | tilt², 높이 저하², IMU roll 각속도² |
| 걸음 | single_support 0.6, alternating_step 0.5, cadence 3.0, flight 0.6 | 교대 착지(swing 시간 기준 credit), 속도별 목표 cadence(`gait_cadence_points`, ±15% 밖은 비용), 양발 공중 금지 |
| 다리 자세 | symmetry 0.5, stance 1.0, clearance 0.5 | 1 s 평균 좌우 관절각 차이 + (v11) 좌우 보폭 차이(선형, 10 %당 1) / 발 간격 < 10 cm, 자기충돌 간격 < 4 mm, 발끝 \|hip yaw\| > 4°(상한 3), 지지 무릎 > 40°, (정지 중) 기준 자세 편차(가중치 4, hip yaw ×4) / swing 발 높이 < 4 cm |
| 하드웨어 | saturation 15.0, impact 35.0, energy 0.02, action_rate 0.18, slip 0.3, collision 0.6 | 포화(0.25·평균 + 0.75·최대 관절), 1.5 BW 초과 충격 등 |
| 실패 | termination 3.0 | 넘어짐 |

| 버전 | 핵심 변경 | 결과 |
|---|---|---|
| v2 | 단계별 속도 슬롯, 교대 착지 보상 | 0.20 완주. 종종걸음(7.5걸음/s), 포화 54% |
| v3 | 포화·충격 강화, tracking 폭 축소 | 0.20 통과. 0.35에서 명령 추종 실패 |
| v4 | 중간 속도 curriculum, `gate_all_speeds` (과속 벌점은 **버그로 no-op**) | 0.20~0.35 통과. 좌우 비대칭 누적 |
| v5 | 과속 벌점 수정, 보폭 제곱 credit | 속도 정확. 보폭 credit은 역효과 |
| v6 | EMA 속도 판정, cadence 비용, symmetry | **scratch에서 걷기 발견 실패**(EMA 판정 때문) |
| v7 | swing credit 복원, `reward_options`(0.1 s 판정, ramp 후 과속 벌점) | cadence 3.3/s, 대칭 회복. 좁은 stance |
| v8 | stance(발 간격, 충돌 간격), path/heading 상한 상향 | geometry 해결. 0.35 실패 |
| v9 | 속도별 cadence 목표, roll 각속도, 방향 가중치 1.0 | 직진·흔들림 해결 |
| v9d | (config) 포화 8, 긴 보폭 cadence, 점진 curriculum | **긴 보폭으로 0.35 첫 통과** |
| v10 | stance에 발끝·지지 무릎, clearance 4 cm | 쪼그림·안짱 해결. 충격 증가 |
| v10b | (config) 충격 20 | 자세까지 바른 0.35 통과 |
| v10c | (config) 포화 15, tracking 4.5, walk_0375 단계 | 0.375 통과. 0.40은 포화·속도 해결, 충격으로 실패 |
| v10d | (config) 충격 35 | **0.40 통과(보행 최선)**. stop_restart에서 재출발 실패 |
| v10e | (config) stop_restart 주기 100% | 정지 해결. 노이즈 없는(결정적) 평가에서만 재출발 직후 넘어짐(행동 노이즈 0.5배면 7/8) |
| v10f | (config/옵션) mirror 0.1, 정책 std 하한·상한(`min_action_std`/`max_action_std`) | 효과 없음 |
| v10g | 첫발 신호 입력(`lead_cue`, 관측 7번) | 신호를 학습하지 못함, 효과 없음(코드에서 제거, 관측 7번은 항상 0) |
| v10h | 정지 중 기준 자세 비용(`reward_options.stand_home_weight` 4) | 결정적 재출발 첫 통과(2/8, 성공률 62~71%). 비용 상한 때문에 자세는 거의 그대로 |
| v10i | 비용 상한 제거(`stand_home_cap` 4) | 재출발 성공률 65~91%, gate 최고 4/8. 정지 무릎 +22° → +12°. 발끝 안쪽 회전은 그대로 |
| v10j/k | (config) 정지·재출발 비율 60%, 0.40 슬롯 2개 / + tracking 6 | 재출발 84~95%, tracking 6으로 0.40 속도 퇴행 해결 |
| v11 | 좌우 보폭 대칭 비용(`step_symmetry`) | stop_restart 학습 중 생긴 절뚝임(보폭 차이 20~50%) 교정, stop_restart 첫 통과 |
| v11c/d | cadence 3, `toe_cap`, 노면·팔을 robust에 추가 / 선형 보폭 대칭, `stand_home_yaw` | 저속 비대칭 56% → 14%. robust 87% |
| v11g | tracking 폭 0.03(`tracking_width`) | **전 단계 통과(이어 학습 계보)**, 종합 163/184 |
| v11h | 단계별 reward 덮어쓰기, walk_020 balance 0.3 | **처음부터 9.75M에 전 단계 통과**(seed 2는 10.0M). 걸음 대칭 1.5% 이내, 정지 자세 정상, 종합 174/184 |
| v12e | robust 미세 조정: roll 비용 5를 일정 속도 보행에만(`roll_steady`), 발 간격 10.2 cm 초과 비용(`wide_threshold`) | **추천 정책**: roll 5.7 → 3.3°(0.35), 평지 걸음 판정 전부 OK, 종합 169/184 |
| v11k/v12 | roll 각도 비용(`roll_weight` 1, robust 단계에서만), 병렬 평가, 통과 시 자동 종료 | v12 처음부터 9.75M 자동 종료(종합 168/184). e2e + roll 미세 조정(v11k_roll1) roll 진동 5.7 → 4.8°(0.35), 종합 175/184 |
| v13 | 시스템 옵션(고장 복구, 부팅 자이로 보정, 고장 중 명령 유지, 패킷 누락 예측), 잔디 지형 변형(`terrain_variants`), 조건당 200회 신뢰도 평가 | 학습에 없던 잔디 지형에서 정지·재출발 넘어짐 36 → 8/200(가중치 평균 정책) |
| v14 | 기계팀 CAD 팔(`arm_model: "f_arm_cad"`), 인사 동작, 하드웨어 허용 범위 조사, 디딤발 판단 필터(`contact_filter` 3) | 디딤발 오판 1 %에서 넘어짐 10 → 1/50 |
| v15 | 단일 실행 계보 키(`transitions`, `restart`, `run`, `init_mix`, `final_mix`) | 10단계 계보를 설정 하나로 비트 단위 재현. seed 2 + 경로 보상 3.0 + 지연 12·14 ms 미세 조정 = **현재 추천 정책** |
| v16 | v15 seed 2 + 경로·지연 재시작 단계 | 현재 추천 정책을 설정 하나로 비트 단위 재현 |

버전별 상세, 근거, 수치는 [docs/PROGRESS.md](docs/PROGRESS.md)와 [docs/M3_E2E.md](docs/M3_E2E.md)를 본다.

## 6. run 디렉터리 구조

```
myeongyul_runs/<run>/
├── .plant/                       플랜트 작업 사본(XML, 메시, 서보/센서 코드)과 네이티브 빌드
└── M3_E2E/
    ├── config.json, contract.json    학습 config 사본, 관측/행동 계약(initialization, start_stage 포함)
    ├── summary.json                  최신 상태, best 정보
    ├── checkpoints/
    │   ├── latest.pt / latest_actor.jit      전체 학습 상태 / 추론용 TorchScript
    │   ├── best.pt                          0.35 reference 기준 best
    │   └── curriculum/best_<stage>.pt       단계별 best(이어 학습과 배포에는 보통 이것을 사용)
    ├── evaluations/transitions_<N>/
    │   ├── reference_035/                   0.35 std 평가(metrics.csv, summary.json, traces/*.npz)
    │   ├── curriculum_gate/                 현재 단계 gate(0.35 std면 reference_035로 대체)
    │   └── command_<speed>/                 다른 학습 속도의 평가
    ├── logs/training.jsonl, progress.csv, goal_metrics.csv, tensorboard/
    └── videos/best_<속도>.mp4 (best_020 … best_040), gate_best.mp4
```

**영상**은 학습 종료 시 생성되며, 각 평가의 첫 2개 trial(seed 61003의 두 초기 자세)을 나란히 보여준다. 모두 **마지막 단계의 best 시점**(`curriculum/best_<stage>.pt`) 정책이며, 마지막 체크포인트(latest) 영상은 만들지 않는다. "gate"는 curriculum 단계 진급 시험(현재 단계의 판정 속도·모드로 하는 평가)을 뜻한다.

| 영상 | 내용 |
|---|---|
| `best_020.mp4` … `best_040.mp4` | 그 시점에 평가한 속도별 std 평가(20 s). 파일 이름은 속도 × 100(0.375는 `best_038`) |
| `gate_best.mp4` | 그 단계의 gate 평가(예: stop_restart이면 0.35 cycle 36 s) |

이 형식은 v10i부터 적용된다. 이전 run의 `videos/`에는 `latest.mp4`, `best.mp4`(0.35 기준 best), `gate_latest.mp4`, `gate_best.mp4`가 있다.

이전 단계의 best 정책(예: `best_walk_0375`)을 그 단계 속도로 보려면 `eval --video`로 따로 렌더링한다.

`metrics.csv`에는 gate 지표와 함께 `cadence_hz`, `step_length_cm`, `step_time_cv_pct`, `step_lr_asymmetry_pct`가 기록된다. `traces/*.npz`에는 50 Hz의 pose(qpos), com, tilt, speed, grf(10 서브스텝), saturation, gap, hit 등이 들어 있다.

## 7. 체크포인트와 결과 공유

`myeongyul_runs/`는 git에 올리지 않는다(run 하나당 150~250 MB). 현재 run 계보는 다음과 같다.

```
m3_e2e_v7_main (scratch) → v8 → v9 (best_walk_020) → v9d (best_walk_035) → v10 → v10b (best_walk_035)
  → v10c (best_walk_0375) → v10d (best_walk_040) → v10e (stop_restart) → v10h → v10i → v10k
  → v11a → v11c → v11d → v11g (best_robust: 전 단계 통과, 이어 학습 계보)
  (v10f, v10g, v10j, v11b, v11i, v11j는 갈라진 시험 run)

m3_e2e_v11h_e2e (scratch, configs/m3_e2e_v11h.json 하나로 전 단계) → v11k_roll1 → v12e_ft → v12g_ft → v12h_ft(1.5M) ⊕ v12j_ft(0.5M) = v12k_avg (추천 정책, 가중치 평균 0.7:0.3)
m3_e2e_v11h_e2e_seed2 (같은 설정, seed만 다름: 재현성 확인)
m3_e2e_v12_e2e (scratch, configs/m3_e2e_v12.json: 최종 파이프라인 검증)
v12k_avg → v13c_terrain_ft(0.5M) → 가중치 평균 v12k:v13c 0.6:0.4 = v13e_avg (~12-25 추천 정책; configs/m3_e2e_v15_full.json 하나로 재현)
m3_e2e_v15_full_seed2 (단일 실행, seed 20261223) → v15s2_path_ft(250k) → v15s2_delay_ft(500k) = v15s2_rec (현재 추천 정책; configs/m3_e2e_v16_full.json 하나로 재현)
```

`m3_e2e_v11h_e2e`가 쓴 코드는 `myeongyul_runs/code_snapshot_v11h_e2e/`에 보관되어 있다(이후 코드가 바뀌면 이 스냅샷을 복원해야 `--resume` 가능).

팀에 정책을 공유할 때는 `checkpoints/curriculum/best_<stage>.pt`(이어 학습용 전체 상태, 약 6 MB)와 `*_actor.jit`(추론용), `config.json`, 평가 요약을 `verification/<날짜>_<내용>/`에 복사해서 올린다. 이어 학습으로 얻은 정책은 계보에 의존하므로, reward를 확정한 뒤 scratch로 한 번 재현 학습하는 것을 원칙으로 한다.

## 8. 분석 도구

평가 디렉터리(`traces/` 포함)를 인자로 받는다. 모두 fingerprint 대상이 아니라 resume에 영향이 없다.

```bash
python3 tools/gait_metrics.py <eval_dir>                       # cadence, 보폭, 보폭/다리길이, 걸음시간 CV, 좌우 비대칭, 흔들림, 양발지지
python -I tools/posture_symmetry.py <run>/.plant/ <eval_dir>   # 발 위치 치우침(feetΔx), 좌우 발 거리, 골반 yaw, 좌우 관절 평균각
python -I tools/leg_posture.py <run>/.plant/ <eval_dir>        # 발 간격, 발끝 각도, 무릎 굽힘, swing 발 높이
python -B tools/saturation_regimes.py <work> "label|actor.jit|config.json|0.35"   # 포화가 지지/swing, hold/drive/brake 중 어디서 생기는지
python -I tools/gait_quality.py <run>/.plant/ <eval_dir> [...]  # 이상 보행 판정: 종종걸음, 다리 끌기, 좁은 stance, 발끝, 흔들림, 좌우 비대칭, 이탈
python -B tools/m3_report.py --work <run> --config <cfg> --actor <jit> --output <dir>   # 정책 하나 종합 평가 보고서(report.md)
```

`gait_quality.py` 판정 기준(다리 길이 L = 0.22 m): 종종걸음은 속도/cadence 보폭 < 0.30 L(≥ 0.30 m/s) 또는 cadence > 5.5/s, 다리 끌기는 swing 높이 < 0.8 cm 또는 좌우 비 < 0.6, 좁은 stance < 8.5 cm, 발끝 > 10°, 흔들림은 횡 COM RMS > 1.5 cm 또는 roll 진동 > 4°, 비대칭은 걸음 시간 차이 > 8 % 또는 보폭 차이 > 15 %, 이탈은 course > 3° 또는 횡이탈 > 8 cm.

영상 카메라는 로봇 정면(azimuth 90)이라 **화면 오른쪽이 로봇의 왼쪽(+x)**이다. 다리 길이(엉덩이~발바닥)는 0.22 m다.

## 9. 개발 규칙

1. **기록**: 실험 시작·종료, 코드·config·reward 변경, 방향 결정 때마다 `docs/PROGRESS.md`를 갱신한다("현재 상태"와 "다음 작업"은 덮어쓰고, "작업 로그"는 추가만 함). Codex와 Claude Code가 번갈아 작업하므로 대화 맥락에 의존하지 않는다.
2. **resume 조건**: `--resume`은 config와 구현 fingerprint(`tools/m3_e2e.py`, `rl/*.py`, `simulator/*.py`, native 빌드 파일, 플랜트 파일의 해시)가 같아야 한다. 이 파일들을 고치면 기존 run은 이어갈 수 없으니 새 `--work`에서 `--init`으로 시작한다. config만 바꿀 때는 새 config 파일을 만든다(예: `v10b`, `v10c`, `v10d`).
3. **코드 백업**: reward나 핵심 코드를 고치기 전에 `myeongyul_runs/code_snapshot_before_<버전>/`에 원본을 복사한다.
4. **reward 변경 검증**: 공식만 계산해 보지 말고, 실제 정책 rollout에서 해당 reward 항목 값을 기대값과 비교한다. v4에서 공식만 검증했다가 과속 벌점이 no-op인 버그를 놓친 적이 있다. 시작점을 바꾸는 scratch 학습은 1M 정도의 짧은 pilot으로 걷기 발견(교대 착지 보상 등장)을 먼저 확인한다.
5. **버전 관리**: reward를 바꿀 때는 `reward_options`에 새 옵션을 추가하고 기본값을 기존 동작으로 둔다(기존 config 결과가 그대로 유지됨). 쓰지 않는 분기를 정리할 때는 먼저 code snapshot을 남기고, 정리 전후 rollout 보상이 비트 단위로 같은지 확인한다(`reward_version` 1~9 config는 정리 전 snapshot 코드로만 실행됨).
6. **연구 원본 보존**: `research/`, `upstream/`의 XML·메시·C++·체크포인트는 수정하지 않는다. 모델을 바꿀 때는 해시, 질량 특성, FK 검증을 다시 하고 별도 버전으로 관리한다.

## 10. 레거시 경로

현행 개발에는 쓰지 않지만 과거 결과 재현을 위해 보존한다. 상세는 각 문서를 본다.

| 경로 | 진입 | 문서 |
|---|---|---|
| E2E v1(10M 실험) | `tools/m3_e2e.py` + `configs/m3_e2e.json` | [docs/M3_E2E.md](docs/M3_E2E.md) |
| M3 PPO(K210 정책 이전/미세조정) | `tools/run.py m3-train`, `m3-ppo-eval` + `configs/m3_ppo*.json` | [docs/M3_PPO.md](docs/M3_PPO.md), [검증](docs/M3_PPO_VERIFICATION.md) |
| M3 동결 정책 평가(Phase 6-0, D2/F3) | `tools/run.py m3 --speed 0.35 --method F3` | [docs/SMOKE_TEST.md](docs/SMOKE_TEST.md) |
| 60 cm K210 학습/평가(Part 6.3, 6.3.1) | `tools/run.py k210-train`, `focus-train`, `focus-eval` | [docs/SHARE_AUDIT.md](docs/SHARE_AUDIT.md) |
| macOS/Linux 포팅 | – | [docs/MACOS_LINUX_PORT.md](docs/MACOS_LINUX_PORT.md) |

```bash
python -B tools/run.py --work "$PWD/myeongyul_runs/m3_inspect" inspect
python -B tools/run.py --work "$PWD/myeongyul_runs/m3_f3" m3 --speed 0.35 --method F3
python -B tools/run.py --work "$PWD/myeongyul_runs/k210_020" focus-eval --policy pathB_5000k
```

### 연구 계보

| 연구 | 이 저장소에서 사용하는 자산 |
|---|---|
| 팀 원본 V0(2026-12-02) | `upstream/skku-mascot-v0/`의 `sim/walk/`, CAD 소스, Pi5 계열 정책 스냅샷 |
| Part 6.2 / 6.3 / 6.3.1 | 60 cm S0/K210/KA 비교, K210 보행 안정화(`pathB_5000k`) |
| K210 0.40 Phase 1~3.5 | 동결 정책의 모터·제어 보정·경계 조건 연구 |
| Phase 6-A | D2 상태 추정, F3 보정, 센서 패킷 |
| **Phase 6-0 / Integration R2** | **현행 M3 모델**: `Models/M3.xml`, `Models/meshes/`, `Configs/M3.json`, 서보·센서 코드(`Source/legacy/`) |
| Part 6.4 | V1 통합 어셈블리 CAD(131 MB STEP은 git 제외, 팀 드라이브 사용) |

[Part 6.3 Drive](https://drive.google.com/drive/folders/1ab_fpDgL4ddkilfVtG8Z0Wl_deCyrAxU) · [Part 6.3.1 Drive](https://drive.google.com/drive/folders/1BIYFlZjx8ml6oV-K0Gt2w_Lg3zV7N2yX) · [M3 Drive](https://drive.google.com/drive/folders/1hrGgM_vJQIzkocC0EOklAZLcntPjm9mO)

## 11. 무결성 기록

- `MANIFEST_SHA256.csv` + `python -B tools/check_release.py`: 최초 공유본 1,505개 파일의 해시. 현재 README.md, .gitignore, tools/focus_eval.py, tools/native_build.py, tools/run.py는 의도적으로 수정되어 "Contents differ"로 나온다. 연구 원본(`research/`, `upstream/`)에서 차이가 나면 문제다.
- `M3_E2E_SHA256SUMS.txt`: E2E v2 시점(2026-12-21)의 활성 코드 기록. 이후 v3~v10 작업으로 `tools/m3_e2e.py`, `rl/evaluation.py`, `simulator/*.py`, `docs/M3_E2E.md`가 달라졌다.
