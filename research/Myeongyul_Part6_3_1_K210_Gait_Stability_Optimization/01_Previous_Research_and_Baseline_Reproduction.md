# 재현 환경과 대조군

기존 K210 정책의 20개 핵심 시행을 재생했다. 속도 최대 절대차 0.000000 m/s, 지속시간 최대차 0.0000 s. 기존 원본 및 250k의 같은 속도와 1M의 고정 명령 0.422를 구분했다. 묶음 추론 크기와 좌우 순서를 이전 재생과 맞췄다. [재현 시험](data/baseline_reproduction.csv)

100개 자유 부유 모델, 2 ms 물리주기, 20 ms 정책주기, 25-step rollout으로 PPO 업데이트당 2,500 transitions를 쓴다. actor 관측 52차원·행동 13차원, critic 120차원이며 기존 체크포인트의 정규화 상태·동작 순서를 복원했다. 제어 명령은 home 각도에 tanh 출력을 라디안으로 더하고 ROM과 기존 발 간극 보정을 적용한다. 새 탐색의 PPO는 미니배치 4, 2 epochs, 초기 LR 1.5e-5, 목표 KL .004다. 기존 70cm의 평가 정의 및 역전 사례는 비교 기준으로만 사용했다. [모델·런타임](models/p62_inputs/evidence/runtime.json) · [초기 처리량](evidence/throughput_benchmark.csv) · [70cm 기준](evidence/prior/15a_Gait_Evaluation_Standard.md) · [원본 이력](evidence/input_provenance.csv)

## 고정 물성과 구동기

| 질량 장부 | 상체 g | 전신 kg | home CoM 월드 x,y,z mm | CoM 기준 관성 Ixx,Iyy,Izz kg·m² |
| --- | --- | --- | --- | --- |
| min | 1393.64 | 2.779341 | 0.63, -25.75, 266.43 | 0.06355, 0.06486, 0.01317 |
| rep | 1497.28 | 2.882980 | 0.60, -25.60, 271.04 | 0.06602, 0.06747, 0.01386 |
| max | 1606.36 | 2.992064 | 0.56, -25.41, 275.50 | 0.06845, 0.07002, 0.01459 |

13축은 XL430-W250-T 7개, XC430-W240-T 4개, XM430-W210-T 무릎 2개다. 상체 어깨는 XC330-T288-T 2개다. 좌우 링크 길이와 관절축·앵커·발 형상은 Rev1 모델에서 가져왔다. [원본 관성 텐서](evidence/prior/full_mass_inertia.csv) · [모터 제원](models/p62_inputs/data/motor_specifications.csv)
