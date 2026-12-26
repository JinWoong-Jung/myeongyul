# M3 전용 End-to-End PPO 개발 가이드

## 현재 기준과 구조

2026-12-17 I6-R2에서 동결된 2.903233 kg M3 명목 동역학을 사용한다. 기존 하네스가 포함되어 있으며 H2와 ANK-D는 별도 기구 변경 후보다. 이전 K210 학습 결과는 비교 자료로 유지한다. 신규 보행 정책은 랜덤 초기화된 Actor/Critic으로 시작해 같은 Optimizer와 정책을 계속 학습한다. M4/M5는 별도 물리 가정이므로 정책 이름에 사용하지 않는다.

| 경로 | 역할 |
|---|---|
| `tools/m3_e2e.py` | 새 학습, 평가, benchmark, resume 진입점 |
| `simulator/m3_env.py` | 병렬 환경, 센서 지연/노이즈, 독립 에피소드, 모델 입력 계약 |
| `simulator/reward.py` | M3 기준 Reward(`reward_version` 10 하나, 옵션 목록은 파일 docstring) |
| `rl/m3_ppo.py` | Actor, Critic, PPO, GAE, Mirror Loss, KL 기반 Learning Rate |
| `rl/evaluation.py`, `simulator/render.py` | 독립 평가, 원시 궤적, 영상 |
| `configs/m3_e2e_v13.json` | 현재 본 학습 구성(처음부터 전 curriculum, `--config` 생략 시 기본값) |
| `configs/m3_e2e_v13_robust_ft.json` | robust 미세 조정 구성 |
| `configs/m3_e2e_v13_smoke.json` | 현재 단기 실행 검증 구성 |
| `configs/m3_e2e.json`, `configs/m3_e2e_v2.json`~`v9d`, `v10g` | 이전 실험 기록. 현재 코드에서는 실행 안 됨(`myeongyul_runs/code_snapshot_before_reward_cleanup/` 코드 필요) |
| `research/Phase6_0_Dynamic_Model_Reconciliation/` | M3 XML/meshes/FK/플랜트 원본 |
| `research/` 내 이전 연구 및 기존 `tools/run.py` | 과거 실험과 동결 정책 재현 자산 |

기존 연구 자료는 원래 상대경로로 유지한다. 과거 검증 스크립트와 SHA-256 파일이 그 경로를 참조한다. 새 work 디렉터리에는 M3 XML과 필요한 메시, 센서/서보 코드 및 보정 입력만 복사한다. 기존 `pathB_5000k_actor.pt`, `pathB_5000k.pt`, K210 PPO 구현은 복사하거나 읽지 않는다. `control.json`에는 과거 정책 메타데이터와 실제 모터/인덱스 계약이 함께 존재하고, 새 환경은 모터/인덱스 계약만 사용한다. XML 해시, 총질량, nq/nv/nu를 검사한다. 공개된 C++ native servo의 관절 제한, 모터 포락선, 충돌 예측 guard, 기존 2개 어깨 제어는 유지한다. `Selected.json`의 저수준 서보 gain 두 값만 사용한다. 이전 정책에 맞춘 command mapping, gait clock, 위상 잔차 및 F3 외부 경로 보정은 학습 경로에서 사용하지 않는다.

### 관측과 행동 계약

Actor 입력은 53개이고 출력은 13개(tanh, 정규화 관절 행동)이다. v2에서는 홈 기준 목표 관절각을 `action_scale_rad`의 관절별 대칭 스케일로 계산한다. 기존 v1은 모든 축이 1 rad 범위였고, v2는 허리 0.25 rad 및 좌우 hip yaw/roll/pitch·knee·ankle pitch/roll 각각 0.45/0.50/0.85/0.65/0.45/0.35 rad를 사용한다. M3 기준 보행의 실제 관절 변위와 모터 포화 결과를 참고했고 물리적 관절 제한과 guard는 유지한다. 전방/좌측/상향 IMU 좌표의 gyro 3, gravity 3, 속도 명령 3, 홈 기준 관절각 13, 관절속도 13, 직전 Actor 행동 13, 추정 전방/횡속도 2, 추정 방향 sin/cos 2, 추정 횡변위 1이다. 현재 명령은 전방 속도이며 나머지 두 명령 채널은 0이다. 센서 추정기는 기존 D2를 활용하되 외부 위상 prior를 0으로 둔다. 실제 로봇용 센서만 Actor에 입력한다. 시뮬레이터 참값은 Critic과 Reward에 제한한다.

Critic 입력은 Actor 53개와 실제 root 속도 6, 높이 1, COM 변위 3, 적용 토크 13, 포화 13, 양발 접촉 하중 2, 발 수평 속력 2, 발 높이 2를 합한 95개다. 각 채널은 물리 단위 기반 고정 스케일로 정규화하고 ±10 범위로 제한한다. 과거 입력 통계나 학습 중 급변하는 분산을 사용하지 않는다. 기존 1000회 실험에서 속도와 센서 조건이 바뀐 시점에 큰 Critic loss가 발생했으므로 이 설계의 안정성을 실제 장기 실험으로 검증한다.

Actor/Critic은 SiLU MLP 512/256/128이고 Actor 표준편차를 학습한다. PPO는 실제 M3 trajectory의 likelihood ratio로 업데이트한다. Mirror Loss는 거울 반전한 관측의 Actor 평균과 원본 평균의 거울 반전 사이 MSE를 추가한다. 관절 13개 좌우 사상, IMU polar/axial 벡터 부호, 방향 및 횡변위의 부호를 M3 기준으로 정의했다. M3의 좌우 질량이 정확히 동일하지 않으므로 강제로 대칭이 되도록 구조를 제한하지 않고 soft loss를 적용한다. 현재 초기 가중치는 0.1이며 검증 후 조정한다.

## 환경 설정

기존 Mac Conda `myeongyul` 환경 Python 3.12 및 MuJoCo 3.14.0 사용. 기존 Mac/Linux requirements는 유지한다. TensorBoard와 tqdm을 공통 추가 파일로 설치한다.

```bash
cd /Users/jinwoong/myeongyul
conda activate myeongyul
python -m pip install -r requirements-training.txt
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/e2e_inspect_new" --config configs/m3_e2e_v13_smoke.json inspect
```

## 학습

본 설정은 병렬 100개, native OpenMP 8 스레드, 20초 에피소드(1000 policy steps), 50 policy steps per rollout이다. 넘어지거나 최대 에피소드 길이에 달한 각 환경을 개별 reset한다. 시간 제한은 최종 관측의 Critic value로 bootstrap하고 실제 낙상은 terminal 처리한다. 한 PPO update는 정확히 5000 transitions를 수집한다. 10M transitions는 2000 updates다. 종료된 환경의 가짜 패딩 transition은 학습하지 않는다.

```bash
# 1. 자체 실행 검증, 2회 update
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/e2e_v13_smoke_new" \
  --config configs/m3_e2e_v13_smoke.json train --transitions 400

# 2. 처음부터 전 curriculum(약 10M에서 robust 통과 후 자동 종료)
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" \
  --config configs/m3_e2e_v13.json train --transitions 20000000

# 3. 중단된 학습 이어가기(같은 config와 코드 fingerprint일 때만)
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" \
  --config configs/m3_e2e_v13.json train --transitions 20000000 --resume
```

다른 실험에서는 새 `--work` 경로를 사용한다. 기존 v1 10M 실행은 원본 결과로 보존한다. Reward 및 행동 스케일이 변경되었으므로 v1 체크포인트를 v2 학습에서 재개하지 않는다. resume은 동일 config/fingerprint와 work 디렉터리에서 지원한다. 기존 v1 Actor는 기존 실험의 `config.json` 또는 `configs/m3_e2e.json`으로 독립 평가할 수 있다. `eval` 명령은 `--config`를 생략하면 Actor의 상위 실험 디렉터리에서 `config.json`을 찾는다. 별도 경로에 복사한 정책은 `--config`를 지정한다. 플랫폼별 native loader가 fingerprint에 포함되므로 다른 운영체제로 full-state resume하는 동작은 별도 검증이 필요하다.

### 자동 Curriculum

1. 0.20 m/s 고정 보행 (100개 환경 전부)
2. 0.20/0.35 m/s 안정 보행 (25/75% 비중)
3. 0.20/0.35/0.40 m/s 보행 (25/25/50% 비중)
4. 정지 및 재출발
5. 센서 및 모터 환경 변화와 외란 대응

v1의 에피소드마다 목표를 다시 추첨하던 구조는 실패한 고속 환경을 저속/정지 환경으로 바꾸게 되어 실제 transition 비중이 크게 치우쳤다. v2는 단계마다 환경별 고정 목표/프로필/주기 명령 슬롯을 배정한다. 각 환경이 실패하여 reset해도 해당 슬롯의 목표를 계속 사용하므로 목표별 transition 비중을 유지한다. 단계 변경 시 기존 에피소드는 끝까지 수행한 후 새 슬롯에 합류한다. 초기 단계에서는 정지 명령을 넣지 않고 0.20 m/s 고정 보행을 확보한다. 50 update(250k transitions)마다 gate 평가를 하고, 현재 단계의 통과율이 75% 이상 연속 2회일 때 다음 단계로 넘어간다. 통과하지 못하면 같은 단계에 머무른다. 정상 학습 종료 시에도 해당 단계 gate를 평가한다. 마지막 단계에서는 nominal, delay, bias, mount, friction, backlash, drop, low voltage, weak drive, impact(2 N / 0.1 s) 프로필을 균형 배정한다. 마찰은 발바닥과 바닥을 동시에 설정한다. 질량/관성 DR, 임의 회전 및 횡이동 명령 학습은 후속 검증 대상이다.

### v2 Reward 개선

속도와 전진 보상은 0.075 m/s tracking 폭, 0.1초 수준의 속도 평활화, 명령 대비 진행 비율, 자세 안정성 및 최근 교대 착지 활동을 반영한다. 걷기 명령에서 제자리에 있을 때는 tracking/progress 보상이 없고 stall 비용을 받는다. 명시적인 정지와 정지·재출발의 정지 구간에서는 정지 속도 보상을 적용한다. 자세가 크게 기울거나 terminal이면 앞으로 넘어지면서 얻은 속도에는 전진 보상을 지급하지 않는다. 저수준 관절 제어는 기존 M3 네이티브 모터 모델을 사용하며, Actor는 새로 학습한다.

한 발이 지면에서 떨어져 다른 발로 지지하는 짧은 구간과 실제 교대 착지에 별도 보상을 주고, 장시간 한 발로 정지하거나 두 발이 모두 뜨는 동작을 억제한다. 자세/높이 오차, 최대 축 및 평균 포화, 행동 변화, 접촉 충격, 전력, 간섭 및 실패 비용을 적용한다. 고정 gait phase나 기존 정책을 사용하지 않는다. 최초 개선안의 500k 실행에서 앞으로 기울며 넘어지는 동작이 관측되었으므로 자세 및 디딤 기반 보상으로 보완했다. 구체적인 검증 수치와 한계는 [v2 검증 보고서](../verification/m3_e2e_v2_2026-12-21/README.md)를 참고한다. 성공한 학습 가중치는 아직 검증되지 않았으므로 우선 1M 실행을 권장한다.

### v3/v4 Reward 및 전체 속도 gate

> 아래 v3~v10 설명은 이력이다. 2026-12-23에 v1~v9 분기, `lead_cue`, `speed_judge: ema`는 코드에서 제거됐고 v10 경로(+ `reward_options`)만 남았다. 정리 전후 v10~v13 config의 rollout 보상·관측과 학습 로그·평가 결과가 비트 단위로 같음을 확인했다.

- v3(`configs/m3_e2e_v3.json`): v2 정책이 종종걸음(양발 지지 약 1%, 무릎 포화 50% 이상, 충격 2.6 BW)으로 수렴한 문제를 보완함. tracking 폭 0.05, 착지 보상 목표 swing 0.35 s, 충격 기준 1.5 BW, 최대 포화 관절 중심의 포화 벌점, saturation 3.0, impact 10.0, single_support 0.6.
- v4(`configs/m3_e2e_v4.json`): v3에 명령 초과 속도 벌점을 추가하려 했으나 **구현 버그로 실제로는 작동하지 않음**(`progress`가 이미 1로 clip된 값이라 초과분이 항상 0, PROGRESS.md 참고). 그래서 실질적인 reward는 v3와 같고, 달라진 점은 curriculum에 중간 속도(0.25, 0.30)를 넣은 것. `gate_all_speeds`로 단계의 모든 보행 속도를 통과해야 진급함.
- v5(`configs/m3_e2e_v5.json`): 과속 벌점을 수정함(절대 초과속도 0.10 m/s에서 quality 0). 착지 보상은 보폭 기준(`clip(보폭/(명령/gait_cadence_hz),0,1)^2`)이라 짧은 보폭과 높은 cadence를 억제함. 평가 CSV에 cadence, 보폭, 걸음시간 CV, 좌우 비대칭을 기록함.
- v6(`configs/m3_e2e_v6.json`): 속도를 걸음 주기 단위(EMA τ 0.6 s)로 판정함. 착지 활동 보상은 목표 cadence 주기까지 유지되고, 목표보다 잦은 착지에는 `cadence` 비용을 줌. curriculum은 walk_040을 포함하고, `gate_speeds`로 0.25~0.40만 통과 판정에 씀(0.20은 학습만 함). 1초 평균 좌우 다리 관절각 차이에 `symmetry` 벌점을 주고 mirror loss 가중치는 0.5. scratch 학습을 권장함. 대칭 확인은 `tools/posture_symmetry.py`, 걸음 지표는 `tools/gait_metrics.py`.
- v7(`configs/m3_e2e_v7.json`): v6에서 착지 보상을 v3/v4의 swing 시간 기준으로 되돌림. `reward_options`로 속도 판정을 0.1 s 평활(`speed_judge: smoothed`)로 되돌리고, 과속 벌점은 명령 ramp 이후에만 적용(`overshoot_after_ramp: true`). v6의 EMA 판정은 scratch에서 걷기 발견을 막는다는 것이 ablation으로 확인됨(PROGRESS.md).
- v8(`configs/m3_e2e_v8.json`): v7에 `stance` 벌점을 추가함(좌우 발 간격 8 cm 미만, 자기충돌 간격 4 mm 미만). path/heading 벌점 상한은 3에서 10으로 올려 큰 이탈에도 gradient를 유지함.
- v9(`configs/m3_e2e_v9.json`): 항목 목록은 v8과 같고 목표값만 바꿈. cadence 목표를 명령 속도에 따라 보간(`gait_cadence_points`, 목표 ±15% 밖은 빠르거나 느려도 비용). swing 기준은 목표 주기의 60%, stance 기준 9.5 cm, balance에 IMU roll 각속도 포함. lateral/path/heading 가중치는 1.0.
- v9b/v9c/v9d: v9 reward의 config 변형. v9d(포화 가중치 8, cadence 목표 [[0.2,3.5],[0.35,4.0],[0.4,4.5]], 점진 curriculum walk_025/walk_030)가 처음으로 0.25~0.35를 통과함.
- v10(`configs/m3_e2e_v10.json`): 항목 수는 그대로이고, `stance`에 발끝 각도(|hip yaw| > 4°)와 지지 무릎 굽힘(> 40°)을 포함함. 발 간격 기준 10 cm. `clearance` 기준 4 cm, 가중치 0.5.
- v10b/v10c/v10d: v10 reward의 config 변형. v10b = 충격 20(0.35 통과). v10c = 포화 15, tracking 4.5, walk_0375 단계 추가(0.375 통과). v10d(`configs/m3_e2e_v10d.json`, 현재 본 학습 구성) = v10c + 충격 35로 **0.40 통과**. 이후 stop_restart 단계에서 재출발 실패가 남아 있음.
- v10e/v10f/v10g: stop_restart 대응. v10e = v10d + stop_restart cycle 100%. v10f = v10e + `mirror_weight` 0.1 또는 정책 std 범위(`min_action_std`/`max_action_std`, 기본 0.05/0.7) 시험(효과 없음). v10g(`configs/m3_e2e_v10g.json`) = v10e + `lead_cue: true`: actor 관측 7번(이전에는 항상 0)에 첫발 신호(+0.4 왼발, -0.4 오른발)를 넣고, 정지부터 재출발 후 첫걸음이 끝날 때까지만 켬. 재출발마다 신호 발을 교대함. 첫걸음의 `single_support` 보상은 신호 발이면 +, 반대 발이면 같은 크기의 -로 바뀜(항목 수 그대로). 신호 없는 체크포인트에서 `--init`하면 관측 7번의 첫 층 가중치를 0으로 시작함. **실기 배포 시 컨트롤러가 이 신호를 같은 규칙으로 넣어야 함.**
- v10h(`configs/m3_e2e_v10h.json`) = v10e + `reward_options.stand_home_weight: 4.0`: 정지 중(`standing`) 관절각이 기준 자세(home: hip pitch -6.3°, 무릎 30°, ankle pitch -23.7°)에서 벗어나면 `stance` 비용에 더함(관절별 0.05 rad까지 무료, 0.25 rad에서 최대, 13관절 평균 × 가중치). 항목 수 그대로. 처음 출발(리셋 직후 home)은 결정적 정책으로도 성공하므로 재출발 조건을 같게 만들려는 목적.
- v10i(`configs/m3_e2e_v10i.json`) = v10h + `reward_options.stand_home_cap: 4.0`: 관절별 home 비용의 상한을 1(0.25 rad)에서 4(0.85 rad)로 올려, v10h에서 상한을 넘어 gradient가 없던 무릎·hip pitch에도 비용이 계속 커지게 함. 기본값 1.0은 v10h와 같음.
  - 결과: v10h는 결정적 cycle gate 2/8(재출발 성공률 62~71%). v10i는 3M에서 재출발 성공률 65~91%, gate 최고 4/8(2.75M), 정지 무릎 +12°. 남은 실패는 재출발 일부, cycle 충격 1.81~1.83, 0.40 속도 퇴행. 학습 종료 영상은 v10i부터 마지막 단계 best 시점의 속도별 `videos/best_0xx.mp4`와 `gate_best.mp4`만 저장.
- `train --stage <name>`: 새 run을 지정한 curriculum 단계부터 시작함(주로 `--init`과 함께 사용).
- `train --init <checkpoint.pt>`: 다른 run의 actor/critic 가중치로 새 run을 시작함(schema와 action scale이 같아야 함). 코드나 reward 변경으로 resume이 불가능할 때 사용함.
- 진행 기록과 수치는 [PROGRESS.md](PROGRESS.md)를 참고.

### v11: 보폭 대칭, 노면, 팔 (2026-12-22)

- reward 옵션(`reward_options`, 모두 기본값이면 이전과 동일):
  - `step_symmetry`: 일정 속도 구간의 교대 착지마다 발별 보폭 EMA를 갱신하고 좌우 상대 차이를 `symmetry` 비용에 더함. `true` = `min((diff/10 %)², 4)`, `"linear"` = `min(diff/10 %, 6)`(20 % 이상 비대칭에도 gradient).
  - `toe_cap`: `stance`의 발끝(hip yaw) 비용 상한(기본 1).
  - `stand_home_yaw`: 정지 중 기준 자세 비용에서 hip yaw 관절 배율(기본 1).
- 노면 프로필(`simulator/m3_env.py`의 `SURFACES`, 계단 제외): `wood`(μ 0.55), `marble`(μ 0.40), `grass`(μ 0.60, 바닥 solref 0.03, 높이맵 요철 최대 ±5 mm). μ와 무르기는 추정값이라 실기 발바닥 재질로 보정해야 함. 높이맵 충돌은 평면보다 착지 충격이 약 0.1 BW 크게 나오는 인공 효과가 있음. 무르기 0.04 이상과 높이맵을 함께 쓰면 발바닥이 파고드는 인공 현상이 생겨 0.03으로 제한함.
- 팔 프로필 `arms`: 보행 정책과 분리된 팔 컨트롤러가 `gesture_L/R`(pitch, 0 = 내림, 최대 1.6 rad)을 0.5~2.5 s마다 새 목표로 위아래로 움직임(최대 2 rad/s, 50 Hz PD + 중력 보상을 `qfrc_applied`로 적용). 정책은 팔 상태를 보지 않음. 팔은 각 24 g이라 100°를 들어도 무게중심 이동은 약 1 mm.
- 거친 변형(v12g): `grass_rough`(요철 8 mm), `slippery`(μ 0.30).
- 평가: `eval --profiles wood,marble,grass,arms`. 학습에 넣으려면 curriculum 단계의 `profiles`에 추가함(v11c부터 robust 단계 14종).
- 분석 도구: `tools/gait_quality.py`(이상 보행 판정), `tools/m3_report.py`(정책 하나의 종합 평가 보고서).

### v12: end-to-end 파이프라인 (2026-12-23)

- `configs/m3_e2e_v12.json` 하나로 처음부터 전 curriculum(walk_020 → walk_040 → stop_restart → robust)을 학습한다. 약 10M transitions에서 끝나고, 마지막 단계를 통과하면 자동으로 멈춘다(`stop_after_curriculum`).
- curriculum 단계별 `reward`/`reward_options` 덮어쓰기: 처음부터 포화 15·충격 35를 쓰면 정책이 빨리 넘어지는 쪽을 배우고, balance 1.0(roll 각속도 벌점)이면 발을 떼지 못한다. walk_020은 포화 3, 충격 10, tracking 3.5, cadence 0.5, clearance 0.15, stance 0.5, balance 0.3, 보폭 대칭 끔으로 시작하고 단계마다 키운다.
- 추가 옵션: `tracking_width`(기본 0.05, v12 0.03), `roll_weight`(몸통 roll 각도 비용, v12는 robust 단계에서만 1.0. 첫 단계부터 켜면 걷기를 발견하지 못하고 서 있기로 수렴), `parallel_evaluation`(평가 병렬 작업자 수, 결과는 순차와 동일), `stop_after_curriculum`, 단계별 `patience`(그 단계의 연속 통과 횟수, 기본은 `curriculum_patience`).
- 기준 run: `m3_e2e_v12_e2e`(9.75M 자동 종료, 종합 168/184), `m3_e2e_v11h_e2e`(9.75M 전 단계 통과), `m3_e2e_v11h_e2e_seed2`(10.0M 통과). 추천 정책: `m3_e2e_v11k_roll1` best_robust(e2e 정책에 robust 단계 roll 미세 조정 1M, 종합 175/184). 같은 방식의 미세 조정: `train --init <e2e run>/M3_E2E/checkpoints/curriculum/best_robust.pt --stage robust --transitions 1000000`.
- robust 통과 후 계속 학습하면 결정적 평가에서 재출발이 흔들림(seed 2, patience 3 시험). 자동 종료와 best 체크포인트를 쓴다.
- 시스템 옵션(config, 기본 꺼짐): `fault_recovery_steps`(추정기 FAULT 잠금을 패킷이 지정 스텝 연속 정상일 때 해제, 그 2배 넘게 지속될 때만 종료), `gyro_boot_calibration`(정책 시작 전 정지 2 s 자이로 평균을 빼는 부팅 보정). 추천 정책은 둘 다 켜면 종합 184/184.
- 흔들림 감소(v12e): robust 미세 조정에서 `roll_weight` 5 + `roll_steady`(명령이 목표의 99 % 이상인 일정 속도 보행에만 roll 비용. 정지·출발 중에도 roll 비용을 주면 첫발 체중 이동을 막아 잔디 재출발이 0/8이 됨) + `wide_threshold` 0.102(발 간격 10.2 cm 초과 비용). `save_evaluation_checkpoints`로 평가 시점별 정책을 저장하고 gate와 걸음 판정을 함께 보고 고른다. 추천 정책: `m3_e2e_v12e_ft` 2.75M(`recommended.pt`), roll 2.9~3.5°, 종합 169/184. 구성: `configs/m3_e2e_v12_robust_ft.json`.

### v14: 기계팀 CAD 팔과 지금까지의 개선 묶음 (2026-12-24)

- 팔 모델 `arm_model: "f_arm_cad"`: 기계팀 전달 자료(Drive `Myeongyul_V1_67cm_F_Arm_Handoff`, `Data/arm_inertial.json`)의 팔 질량·무게중심·전체 관성. `arm_case` = `A`(M3 기준 23.97 g, 플랜트 기본 팔과 같음), `B`(완성 추정 29.49 g, 기본), `low`(16.89 g), `high`(38.05 g). 학습 env는 `arm_cases` 목록에서 에피소드마다 하나를 뽑음(질량 무작위화, 별도 난수 생성기라 주 난수열은 그대로). 평가 env는 항상 `arm_case`. 소매+장갑 충돌·영상용 캡슐(반지름 24 mm)은 부품 무게중심으로 잡은 어깨 소켓(혼 바깥 38 mm)→장갑 끝(아래 125 mm, 앞 30 mm). 팔 PD의 중력 보상도 경우별 무게중심(축에서 45 mm, 앞쪽 8.4° 위상)을 씀. 어깨 토크는 XC330-T181-T 토크-속도 한계. 기존 `f_arm`(임시 45 g)은 그대로 남김. 영상은 config의 팔을 그대로 그림(`video_arm`).
- 설정:
  - `configs/m3_e2e_v14_eval.json` = v13f 평가 기준 + CAD 팔 B(질량 민감도 `..._armlow.json`, `..._armhigh.json`).
  - `configs/m3_e2e_v14_ft.json` = 미세 조정 표준 구성(v13n) + CAD 팔(학습 중 low/A/B/high 무작위) + robust 프로필에 설계 인사 동작 `arm_gestures` + `missing_extrapolate`를 학습에도 켬(배포 번들과 같은 관측).
  - `configs/m3_e2e_v14.json`(처음부터) = v13 stagegyro + 저노이즈(walk_020·025 부팅 자이로 보정 끔, stop_restart·robust `low_noise_env_fraction` 0.3) + `fault_hold_action` + `missing_extrapolate` + 잔디 지형 변형 8 + 학습 중 평가는 학습 외 지형 12·13·14 + CAD 팔 무작위 + `arm_gestures`. `tools/m3_seed_retry.py`로 실행.
- 효과 없어 넣지 않은 것: 연속 패킷 손실(burst) 학습, critic 예열, 포화 비용 상향·관절별 가중, robust 장기 추가 학습.
- 미세 조정 후 선택은 표준 절차(추천 정책과 가중치 평균 → 학습 외 지형 61~63 × 16회 선별 → 200회 확인).
- `configs/m3_e2e_v14s.json`: v14에서 robust 학습의 `arm_gestures`만 뺀 처음부터 학습 구성(인사 동작은 평가로만 확인, 학습 없이도 200/200). seed 73521이 명령 하나로 8.75M에 전 단계 통과했지만 잔디가 약함(200회 6조건 넘어짐 126/1200).
- `configs/m3_e2e_v14s_terrain_ft.json`: v14s 잔디 마무리 미세 조정. robust 프로필에 `grass_rough`·`slippery`·`grass`·`grass_rough`를 더함(추천 정책 계보의 v13c와 같은 비중), 학습 중 평가 seed 8개, 평가 시점 snapshot 저장. v14s `best_robust.pt`에서 `--init ... --stage robust`로 이어 학습하고, 평균은 v14s 자신과 함(다른 계보인 추천 정책과는 평균하지 않음).
  → 처음 보는 두 바닥을 한 번에 2배로 넣어 정지·재출발이 무너짐(250k gate 43/288). 대신 `configs/m3_e2e_v14s_terrain2_ft.json` 사용: robust 뒤에 `robust_rough1`(+`grass_rough`, `slippery`)·`robust_rough2`(+`grass_rough`, `slippery`, `grass`, `grass_rough`) 단계를 두고 둘 다 robust reward_options를 추천 계보(v12h~v13c)와 같은 `roll_weight` 5·`wide_threshold` 0.102·`roll_steady`로 둠. `--stage robust_rough1`로 시작하면 gate 통과 시 자동으로 2단계로 넘어감.

### v15: 추천 정책을 학습 한 번으로 (단일 실행 계보, 2026-12-26)

> 2026-12-26 추천 정책 교체: 이 레시피를 seed 20261223으로 돌린 `configs/m3_e2e_v15_full_seed2.json` 결과에 경로 보상 3.0 미세 조정 250k(`configs/m3_e2e_v15s2_path_ft.json`)와 지연 12·14 ms 프로필 미세 조정 500k(`configs/m3_e2e_v15s2_delay_ft.json`)를 더한 정책이 새 추천 정책 `myeongyul_runs/m3_e2e_v15s2_rec/checkpoints/recommended.pt`다. seed만 바꾼 단일 실행은 넘어짐 0이었지만 출발 4초 동안 옆으로 약 10 cm 밀려 경로 기준에서 전부 탈락했고(경로 보상으로 해결), 경로 보정 후에는 14 ms 지연에 약했다(지연 프로필로 해결). 아래 설명의 "추천 정책"은 이전 정책 `m3_e2e_v13e_avg`를 뜻한다.

> 새 추천 정책도 설정 하나로: `configs/m3_e2e_v16_full.json` = `configs/m3_e2e_v15_full_seed2.json` + 재시작 단계 `p9_path`(250k, `init_mix` = v15 최종 평균) + `p10_delay`(500k), `final_mix` [[p10_delay, 1.0]]. `train --transitions 25000000`(약 2시간 25분) → `checkpoints/final.pt`가 추천 정책과 비트 단위 동일(2026-12-26 확인). 재시작 구간에만 있는 `extra_profiles`는 그 구간 실행 설정으로 검사한다.

추천 정책 `myeongyul_runs/m3_e2e_v13e_avg/checkpoints/recommended.pt`는 손으로 이어 붙인 계보에서 나왔다.

```
v11h 처음부터 9.5M → v11k roll1 1.0M → v12e 2.75M → v12g 1.0M → v12h 1.5M ─┐
                                              v12h → v12i 0.75M → v12j 0.5M ─┴ 평균 0.7:0.3 (v12k)
v12k → v13c 0.5M → 평균 v12k:v13c 0.6:0.4 = 추천 정책
```

**한 번 실행 (권장): `configs/m3_e2e_v15_full.json`**

```bash
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/<run>" --config configs/m3_e2e_v15_full.json train --transitions 17500000 --no-video
```

- 결과는 `checkpoints/final.pt`와 `final_actor.jit`다(`final_mix`).
- 설정 하나에 계보 전체가 단계로 들어 있다. v11h 커리큘럼 뒤에 p2~p8 단계가 붙는다.
- 각 단계에서 쓰는 키(모두 기본 꺼짐이라 기존 설정 동작은 그대로다):

| 키 | 위치 | 뜻 |
|---|---|---|
| `transitions` | 단계 | 그 단계의 고정 학습량. 채우면 gate와 무관하게 다음 단계로 넘어간다. |
| `restart: true` | 단계 | 그 단계에서 `train --init <직전 가중치> --stage <단계>`를 새로 시작한 것과 같게 한다(새 optimizer·seed·env). |
| `run` | 단계 | `restart` 단계의 최상위 설정 덮어쓰기. 실행 설정 = 기본 설정 + `run`. |
| `init_mix` | 단계 | 앞 단계 끝 가중치들의 actor 평균으로 시작한다(critic은 첫 항목). |
| `final_mix` | 최상위 | 끝에 이름 붙은 가중치(`<단계>`, `<단계>@start`)를 평균한다. |

- 등가 시험: 작은 학습량에서 단일 실행 결과가 따로 실행 + `tools/average_policies.py` 결과와 actor·critic 차이 0이었다.
- 잔디 지형 변형 난수: v13c는 `terrain_variants` 첫 구현의 추첨 방식으로 학습됐다. 재현용 단계는 `terrain_variant_draw: "all"`을 쓴다(기본값 `"uneven"`은 현재 동작).

**계획 파일로 단계별 실행: `tools/m3_full_train.py --plan configs/m3_full_train_v13e.json --root myeongyul_runs/<run>`**

- phase마다 run 폴더를 따로 만든다.
- 저장된 원래 체크포인트와 단계마다 비트 비교한다(`pipeline.md`).

## 학습 진행 확인

일반 터미널에서는 tqdm 진행 바를 기본 표시한다. 누적 transition, 진행률, 경과시간, 예상 남은 시간, 처리량을 보여준다. `S`는 현재 Curriculum 단계/전체 단계, `R`은 최근 최대 20개 PPO update의 평균 transition 보상, `E`는 이번 update에서 종료된 에피소드의 평균 길이(초), `F`는 이번 update에서 실패 종료된 에피소드 수, `G`는 현재 Curriculum gate 평가 통과 횟수다. 아직 평가하지 않았거나 새 단계 진입 직후인 경우 `G--`이고 종료된 에피소드가 없으면 `E--`이다. 50 update마다 평가 결과와 단계 변경 메시지를 출력한다. 출력이 터미널이 아닌 경우(예: 로그 리다이렉션)에는 첫 update, 체크포인트 저장 시점과 마지막 update에 짧은 한 줄을 기록한다. `train --verbose`를 추가하면 기존처럼 모든 JSON 지표를 출력한다.

## 결과와 평가

새 실험의 구조는 다음과 같다. `.plant/`는 자동으로 생성하는 숨김 M3 작업 사본과 네이티브 빌드 파일이다.

```text
<work>/
├── .plant/
└── M3_E2E/
    ├── summary.json                 # 최신 저장 시점의 진행 상태
    ├── config.json
    ├── contract.json
    ├── checkpoints/
    │   ├── latest.pt
    │   ├── best.pt
    │   ├── latest_actor.jit
    │   ├── best_actor.jit
    │   ├── best.json
    │   └── curriculum/              # 단계별 최고 정책
    ├── logs/
    │   ├── progress.csv             # 핵심 지표만 읽기 쉽게
    │   ├── goal_metrics.csv         # 명령별 표본 비중/속도/실패/착지/포화
    │   ├── training.jsonl           # 전체 Reward / PPO 상세 지표
    │   └── tensorboard/
    ├── evaluations/
    │   ├── latest_metrics.csv
    │   ├── best_metrics.csv
    │   ├── latest_gate_metrics.csv  # 현재 단계 평가
    │   ├── latest_commands.csv      # 목표별 평가 요약
    │   └── transitions_<누적수>/    # 상세 평가/원시 궤적
    └── videos/                      # 정상 학습 종료 시 자동 생성
        ├── latest.mp4
        ├── best.mp4
        ├── gate_latest.mp4
        └── gate_best.mp4
```

- `checkpoints/latest.pt`: 전체 학습 상태, Actor/Critic, Optimizer, 환경과 센서/추정기 상태, RNG 및 history. 25 update마다 atomic 저장하고 평가 직전/직후와 목표 도달 시에도 저장한다. `summary.json`은 저장 시점 및 평가 완료 시점의 상태를 기록한다.
- `checkpoints/latest_actor.jit`: 평가 시점과 최종 update의 추론 정책. `best.pt`, `best_actor.jit`, `best.json`은 동일 0.35 m/s 직진 평가에서 통과율 우선, 이후 진행 방향과 실제 교대 착지를 반영한 전진 거리, 완주 수 및 오차 순으로 선별한 최고 후보다. 통과하지 못한 경우에도 관측한 후보 중 최고 후보를 보존한다. 각 Curriculum 단계의 기준 평가 최고 후보는 `checkpoints/curriculum/best_<단계>.pt` 및 `best_<단계>_actor.jit`에 둔다.
- `logs/goal_metrics.csv`는 각 update의 목표 속도별 transition 비중, 명령 활성 구간 속도/오차, 실패/완주, 교대 착지 수 및 최대 축 평균 포화를 기록한다. `logs/progress.csv`는 요약된 진행 지표, `logs/training.jsonl`과 `logs/tensorboard/`는 상세 학습 기록이다. `evaluations/latest_metrics.csv`, `best_metrics.csv`는 상세 평가 폴더 내 같은 지표의 빠른 접근용 사본이다. 목표별 독립 평가를 `evaluations/latest_commands.csv`에 요약하고 단계별 폴더에 보존한다. 평가의 전체 착지 수, 교대 착지 수, 양발 접지율도 기록한다. 0.35 reference/현재 stage gate 및 훈련 속도의 전체 CSV·JSON·NPZ는 `evaluations/transitions_<누적수>/`에 있다.
- `videos/latest.mp4`와 `videos/best.mp4`는 학습 목표 도달 시 자동 생성한다. 둘 다 목표 0.35 m/s 표준 평가 영상이다. `gate_latest.mp4`, `gate_best.mp4`는 마지막으로 평가한 현재 단계의 정책을 별도로 렌더링한다. 초기 단계에서는 0.20 m/s 영상이므로 학습 단계에 맞는 결과를 확인하기 쉽다. `--no-video`로 비활성화할 수 있다. 각 영상 원본은 해당 평가 폴더의 `M3_gait.mp4`에도 보존한다. 3D offscreen context가 불가능한 macOS에서는 MuJoCo 모델의 메시·기하 프록시·충돌 메시를 CPU에서 렌더링하며 원본 평가의 `video.json`에 방법이 기록된다. 학습 중 중단 시에는 다음 종료까지 영상이 생기지 않을 수 있다.
- 기존 실험은 기존 `plant/`, `M3_E2E/latest.pt`, `M3_E2E/training.jsonl`, `M3_E2E/tensorboard/` 경로를 유지한다. 이전 레이아웃을 사용해 재개한 경우에도 요약 CSV 및 `videos/`를 추가한다.

```bash
tensorboard --logdir "$PWD/myeongyul_runs/<run>/M3_E2E/logs/tensorboard"
# 브라우저에서 http://localhost:6006

# 독립된 0.35 m/s 평가 및 영상
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_eval_035" eval \
  --actor "$PWD/myeongyul_runs/<run>/M3_E2E/checkpoints/best_actor.jit" \
  --speed 0.35 --video

# 36초 및 외란 조건 검증 (해당 Curriculum 후보가 저장된 이후)
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_eval_robust" eval \
  --actor "$PWD/myeongyul_runs/<run>/M3_E2E/checkpoints/curriculum/best_robust_actor.jit" \
  --speed 0.35 --mode cycle --profiles nominal,delay,bias,mount,friction,backlash,drop,low_voltage,weak_drive,impact --video
```

평가 기준은 기계팀의 20초 직진/36초 주기 기준(±0.02 m/s, 횡이탈 0.10 m, 최대 기울기 20°, 평균 기울기 RMS 12°, 모터 포화 20%, 착지 피크 P95 1.8 BW, 기구 간섭 기준)을 바탕으로 한다. 정지/재출발은 3개 정지 구간 이동량 ≤30 mm, 각 진행 구간 속도/방향/포화 기준을 추가한다. 신규 모델은 gait phase 입력이 없으므로 시드별 두 독립 시작 자세를 평가한다. 기계팀 과거 평가의 두 초기 위상과 완전히 동일한 시험은 아니며 독립 비교를 위한 기준이다.

## Linux 서버

`environment-linux-x86_64.yml`과 `requirements-linux-x86_64-cpu.txt`로 CPU 설치/검증 가능하다. CUDA는 서버 `nvidia-smi` 및 드라이버를 확인한 후 호환 CUDA PyTorch wheel을 설치한다. CPU 고정 PyTorch 요구 사항은 CUDA 설치에 사용하지 않는다. 나머지 MuJoCo, NumPy, SciPy 등 버전을 유지하고 `requirements-training.txt`를 추가한다. 명령에 `--device cuda` 옵션을 `train` 앞에 넣으면 PPO 네트워크 및 optimizer를 GPU에서 실행한다. 물리/센서 계산은 계속 CPU에서 이루어진다. CUDA와 Linux 실제 실행은 로컬 Mac에서 검증할 수 없었다. 서버 하드웨어에 맞춰 CPU 병렬 수 및 GPU 처리량 benchmark 후 학습을 시작한다.

```bash
python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/e2e_server_bench" --device cuda \
  benchmark --combinations 32:4,64:8,100:8,128:16 --repeats 3
```

## 검증 결과

[로컬 실행 검증과 CPU 처리량](../verification/m3_e2e_2026-12-21/README.md)을 참고한다. v2의 수정 및 실행 검증은 [v2 검증 보고서](../verification/m3_e2e_v2_2026-12-21/README.md)를 참고한다. 현재는 구현과 짧은 실행이 검증된 상태다. 장기 학습 및 실물 적용 성능은 독립 실험으로 확인한다.
