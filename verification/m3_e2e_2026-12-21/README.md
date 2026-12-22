# M3 E2E macOS 실행 검증 · 2026-12-21

Python 3.12.16 / MuJoCo 3.14.0 / PyTorch 2.12.1 CPU / Apple Silicon 10 logical CPU. TensorBoard 2.22.0 설치. 기계팀 원본 XML 및 체크포인트는 변경하지 않았다. 기존 매니페스트 검사에서는 이번 작업 시작 전부터 README.md, tools/focus_eval.py, tools/native_build.py, tools/run.py의 내용 차이가 있었다. 이전 무결성 기록을 보존하고 새 활성 실행 경로용 `M3_E2E_SHA256SUMS.txt`를 별도로 기록했다.

## 실제 검증

| 항목 | 결과 |
|---|---|
| M3 네이티브 CMake/OpenMP 빌드, 로드 | 성공, 2.903233 kg / nq 22 / nv 21 / nu 15 |
| 신규 Actor/Critic | 53/95 입력, Actor 13 출력, 이전 정책 파일 미포함 |
| 랜덤 초기화, 새 Reward, PPO forward/backward | 두 update 및 20 update 실행 완료 |
| Mirror | 반전 두 번 적용 시 동일, M3 6쌍 관절축 방향 일치, soft mirror loss 실제 기록 |
| 독립 reset | 1개 환경 reset 전후 나머지 환경 물리 및 추정기 상태 동일 |
| 시간 제한 | smoke에서 최대 에피소드 도달/독립 reset 확인 |
| Resume | 200→400 transition 재개와 연속 400 transition의 Actor, Critic, Adam, MuJoCo 상태, PPO RNG 정확히 동일 |
| Actor/Critic 가중치 변화 | 랜덤 초기 모델 대비 최대 절대 차이 0.0070109 / 0.0081961 |
| TorchScript export | Python Actor와 고정 입력에서 최대 오차 0.0 |
| DR | 10개 profile 모두 12 policy step 유한 관측 및 보상, nominal 1.0 / friction 0.65 접촉 실제 값 구분 |
| TensorBoard | loss series 100, 200, 300, 400 step을 읽음 |
| 100 환경 본 설정 | 100,000 transitions / 20 update 완료 |
| 영상 | 3D CPU MuJoCo 기하 렌더 MP4, 1280×480 / 49 frames. 디코딩 및 프레임 시각 확인 |

[검증 세부값](checks.json) · [실제 100k 학습 기록](../../myeongyul_runs/m3_e2e_preflight_verified/M3_E2E/training.jsonl) · [100k 평가 CSV](preflight_100k_metrics.csv) · [3D 영상](../../myeongyul_runs/m3_e2e_preflight_verified/M3_E2E/evaluations/transitions_000100000/reference_035/M3_gait.mp4) · [100k 종합 요약](preflight_100k_summary.json)

100k 실행의 첫/마지막 평균 보상은 -0.01381 → +0.01120, Critic 최대 value loss 0.2613, 최대 KL 0.01191이었다. 0.35 m/s 직진 평가는 0/8 통과, 약 1.94~2.04초에 조기 종료하였고 해당 구간 전진 속도는 0.059~0.065 m/s였다. 100k는 본 학습의 1% 실행 검증이다. 0.20 m/s의 stage gate도 아직 통과한 것으로 판정하지 않았다.

## CPU 처리량

각 조합을 warmup 후 3회 반복했다. transition/s에는 rollout 및 PPO optimizer 시간을 모두 포함한다. CPU 사용률은 논리 코어 합산이며 100%를 넘을 수 있다. peak RSS는 동일 benchmark 프로세스의 누적 최고 값이다. 100개/8 threads가 측정한 조합 중 가장 처리량이 높아 기본 설정으로 채택하였다. 64개/8 threads도 대안이다.

| 환경 / thread | Simulation s | PPO s | Transition/s | CPU % | Peak RSS MiB |
|---:|---:|---:|---:|---:|---:|
| 8 / 2 | 0.115 | 0.060 | 2,283 | 134 | 443 |
| 16 / 4 | 0.134 | 0.073 | 3,876 | 199 | 499 |
| 32 / 4 | 0.222 | 0.103 | 4,925 | 226 | 546 |
| 32 / 8 | 0.187 | 0.101 | 5,561 | 306 | 589 |
| 64 / 4 | 0.406 | 0.166 | 5,595 | 244 | 648 |
| 64 / 8 | 0.332 | 0.167 | 6,411 | 336 | 723 |
| 100 / 8 | 0.492 | 0.246 | 6,775 | 352 | 810 |

[Raw benchmark](parallel_benchmark.csv) · [평균](parallel_summary.csv)

100k 본 구성 실제 simulation+optimizer 시간 14.83초, 평균 약 6,747 transitions/s. 10M transitions의 순수 학습 시간 환산은 약 25분이다. 저장, 독립 평가, 렌더, 발열 등에 따라 전체 실행 소요 시간은 늘어난다. 아직 장기 학습의 수렴, Curriculum 단계 진입, 고속/정지/DR 성능, Linux/CUDA 및 실물 실행은 입증하지 않았다.
