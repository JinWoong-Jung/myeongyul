# Agent instructions (Codex / Claude 공통)

이 저장소는 Codex와 Claude Code가 번갈아 작업한다. 대화 맥락은 넘어가지 않으므로 **진행 상황은 [docs/PROGRESS.md](docs/PROGRESS.md) 한 파일에만 기록**한다.

## 작업 시작 시
1. `docs/PROGRESS.md`의 "현재 상태"와 "다음 작업"을 먼저 읽는다.
2. 최근 실험 결과는 각 run의 `myeongyul_runs/<run>/M3_E2E/summary.json`과 `evaluations/transitions_*/curriculum_gate/metrics.csv`에서 직접 확인한다(문서보다 파일이 우선).

## 작업 중/종료 시 기록 규칙
- 실험을 시작/종료하거나, 코드·config·reward를 바꾸거나, 방향을 결정할 때마다 `docs/PROGRESS.md`를 갱신한다. 세션이 사용량 제한으로 갑자기 끊길 수 있으므로 끝에 몰아서 쓰지 않는다.
- "현재 상태"와 "다음 작업"은 항상 최신으로 덮어쓰고, "작업 로그"에는 날짜·에이전트(Codex/Claude)·내용을 맨 아래에 추가한다(과거 항목은 수정하지 않음).
- 실행한 명령은 그대로 복사 가능한 형태로 남긴다.
- 수치는 gate 기준(아래)과 함께 기록한다.

## 프로젝트 핵심 사실
- 진입점: `tools/m3_e2e.py` (train/eval/benchmark/inspect). 가이드: `docs/M3_E2E.md`.
- Python: conda env `myeongyul` (`/opt/anaconda3/envs/myeongyul/bin/python`), 항상 `python -B`.
- `--resume`은 config와 구현 fingerprint(`tools/m3_e2e.py`, `rl/*.py`, `simulator/*.py`, native 파일 해시)가 동일해야 한다. 이 파일들을 수정하면 기존 run은 resume 불가 → 새 `--work`에서 `--init <checkpoint.pt>`로 이어서 학습한다.
- 요구사항: 보행 속도 최소 0.35 m/s(실기 기준). 시뮬 목표는 0.40 nominal 통과와 0.35 외란 프로필 통과. 현재 기준 구성은 `configs/m3_e2e_v10e.json`(reward_version 10, saturation 15, tracking 4.5, impact 35, walk_0375 포함 8단계, stop_restart cycle 100%). v10f(std 범위)·v10g(`lead_cue` 첫발 신호, 관측 7번)는 재출발 시험 옵션이며 효과가 없었음. v10h(`configs/m3_e2e_v10h.json`) = v10e + 정지 중 기준 자세 비용(`reward_options.stand_home_weight` 4.0)으로 결정적 재출발이 처음 일부 통과함. v10i(`configs/m3_e2e_v10i.json`) = v10h + 비용 상한 제거(`stand_home_cap` 4.0)로 재출발 성공률 65~91%, 현재 최신 구성. 버전별 차이는 `docs/M3_E2E.md`와 `docs/PROGRESS.md`에 정리됨.
- 코드(`tools/m3_e2e.py`, `rl/`, `simulator/`)를 고치기 전에는 `myeongyul_runs/code_snapshot_before_<버전>/`에 원본을 백업함. reward를 바꾸면 반드시 실제 policy rollout으로 해당 항목 값을 검증함(v4에서 공식만 검증했다가 no-op 버그를 놓친 적이 있음).
- 분석 도구(fingerprint 대상 아님): `tools/gait_metrics.py`(cadence/보폭), `tools/posture_symmetry.py`(좌우 대칭, FK), `tools/saturation_regimes.py`(포화 원인 분류), `tools/leg_posture.py`(발 간격, 발끝 각도, 무릎 굽힘, 발 높이).
- std gate 통과 기준(속도는 명령 기준). 0.20 m/s의 경우(`rl/evaluation.py:score`): 20초 완주, geometry OK, 착지 충격 p95 ≤ 1.8 BW, 최대 횡이탈 ≤ 10 cm, 최대 기울기 ≤ 20°, RMS 기울기 ≤ 12°, 관절별 평균 포화율의 최댓값 ≤ 20%, 진행 방향 |course| ≤ 5°, 속도 |v − 0.20| ≤ 0.02 m/s.
