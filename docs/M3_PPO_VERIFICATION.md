# M3 PPO 실행 검증

Python 3.12.14, MuJoCo 3.14.0, PyTorch 2.12.1 CPU, Windows x64 및 MSVC에서 실행했다. 기존 연구 XML·메시·제어 소스는 바이트 그대로 사용했고 쓰기는 시험 작업 디렉터리에 한정했다.

| 확인 항목 | 실제 결과 |
|---|---|
| M3 모델 및 기존 추론 | 2.903233 kg, nq=22, nv=21, 액추에이터 15. 52채널 Actor에서 유한한 13축 행동 확인 |
| K210 Actor 이전 | 저장된 관측 100개에서 M3 동결 Actor와 최대 절대 행동 차이 0.0. Actor 정규화 유지, Critic·Critic 정규화·Adam은 M3에서 초기화 |
| M3 신규 학습 | 랜덤 초기화, 1차 및 저장·재개 후 2차 업데이트에서 각 **131개 유효 transition** 수집. 각각 네 에피소드가 조기 종료했으며 PPO 업데이트와 저장은 완료. [학습 기록](../verification/m3_ppo/scratch_training.json) |
| M3 미세조정 및 재개 | 1차는 공칭 0.20 m/s에서 **800개**, 저장·재개 후 2차는 지연 프로필 0.35 m/s에서 **592개** 수집. 2차에서 두 에피소드 조기 종료. [학습 기록](../verification/m3_ppo/transfer_training.json) |
| 저장·재개 재현성 | 같은 설정의 연속 2회 업데이트와 1회 저장 후 재개한 결과의 Actor·Critic·정규화·Adam·Torch RNG·이력 값이 정확히 일치. [대조 결과](../verification/m3_ppo/checks.json) |
| 학습 Actor 평가 및 영상 | 미세조정한 Actor의 F3 공칭 0.35 m/s 직진 평가 **2/2 통과**. 순변위 속도 0.34242 / 0.34107 m/s. 1280×720, 500프레임, 20초 영상 디코딩 확인. [지표](../verification/m3_ppo/learned_f3_metrics.csv) · [영상](../verification/m3_ppo/M3_ppo_finetuned.mp4) |
| 랜덤 초기화 Actor 평가 | 0.20 m/s F3 공칭 두 초기 위상에서 각 0.9초에 기울기가 30°를 초과해 종료. [지표](../verification/m3_ppo/learned_scratch_metrics.csv) |
| 보상 및 설정 변경 | 같은 시드와 첫 배치에서 `reward.tracking=1.5→0`으로 바꾸자 해당 평균 보상항이 **0.01345192→0**이 됐다. 재개 실험 2차 업데이트에는 지연 프로필과 0.35 m/s 커리큘럼이 적용됐다. [보상 시험](../verification/m3_ppo/tracking_zero.json) |
| 기존 M3 추론 회귀 | 시드 61003, 0.35 m/s, 20초, 각 초기 위상에서 기존 F3 **0.34762 / 0.34661 m/s**, D2 **0.34716 / 0.34698 m/s**와 일치. 원본 평가 CSV 전체에서 바뀐 항목은 추정기 실행 시간 p50/p95였다. [F3](../verification/m3_ppo/frozen_f3_summary.json) · [D2](../verification/m3_ppo/frozen_d2_summary.json) |
| 로컬 의존성 | 리포지토리의 M3 입력·코드와 공유 PPO 모듈만 옮긴 별도 디렉터리에서 공개 패키지를 설치한 Python 경로로 랜덤 초기화 업데이트와 보상 변경 실행. 과거 `p4env`·`p4work`·`p60scratch`·`p63scratch` 경로는 필요하지 않았다. |

이 결과는 실행 경로와 저장·재개의 검증이다. 순변위 속도 변화는 정책 성능 향상으로 해석할 수 없다. 장시간 학습 수렴, 모든 DR 프로필의 조합, 질량·관성 DR, 0.40 m/s 강건성, Linux/WSL 및 실물 동작은 후속 검증 범위다.
