# 학습 환경·처리량 감사

| 항목 | 실제 실행값 |
|---|---|
| 런타임 | Windows 11 x64, Python 3.12.11, MuJoCo 3.14.0, PyTorch 2.12.1+cpu, NumPy 2.2.6 |
| 계산 | CPU 벡터 환경 100개, C++/OpenMP 물리, PyTorch 단일 스레드 학습기. 학습과 평가의 서보 적분기 공유 |
| 시간 간격 | 물리·서보 0.002 s, 정책 0.020 s. 환경 하나의 1스텝은 10개 물리 틱 |
| 입출력 | actor 관측 52, critic 특권 관측 120, 평균 행동 13. 명령·IMU·관절 상태·직전 행동·보행 위상을 원본 순서로 조립 |
| 정책 | 초기 pi5_xc430, 은닉층 512/256/128, actor·critic 정규화 및 좌우 대칭 변환 사용. 제스처 2축은 보행 행동 외부에서 유지 |
| 제어 | 행동 단위당 1 rad를 원본 home에 더하고 관절 한계에 제한. 30° 무릎 양발 지지 home을 기준으로 사용. 공칭 Kp 4.0 N·m/rad, 가속도와 위치 오차의 부호가 반대일 때 12.0, Kd 0.162 N·m·s/rad. 500 Hz마다 구동·제동 한계 적용 |
| PPO | rollout 25, 100 × 25 = 2,500 transition/update, 4 minibatch × 2 epoch, 기본 minibatch 625. γ 0.97, GAE λ 0.95, clip 0.20, entropy 0.001, value 0.25, max grad norm 1.0 |
| 미세조정 | Adam 및 원본 상태 복원, 최초 LR 2.5×10⁻⁵, 목표 KL 0.006. 업데이트 안에서는 KL에 따라 LR을 조절하고 다음 업데이트 시작 전에 1–4×10⁻⁵로 제한 |

원본 PhoneBot 설정은 1,024환경, unroll 20, epochs 4, LR 3×10⁻⁴, entropy 0.005였다. 60 cm 학습에서는 물리 틱과 관측·행동 인터페이스를 유지하면서 현재 CPU에 맞춰 병렬도와 업데이트량을 조정했다. 작은 LR과 짧은 epoch로 초기 정책의 급격한 변화를 줄이고 250k 간격에서 과속·간섭·낙상을 먼저 판정했다. 학습 손실 로그의 LR은 업데이트 내부에서 보고한 값이므로 다음 업데이트의 제한값을 일시적으로 넘을 수 있다. [원본 하이퍼파라미터](configs/original_pi5_xc430.json) · [실행 환경](evidence/runtime.json) · [관절표](evidence/active_motor_map.csv)

벤치마크 2,500회는 0.628초, **3,979회/초**, 단순 외삽한 1M은 약 4분 11초였다. 실제 후보별 1M은 4분 18초–4분 56초였다. 70 cm 로그의 512 × 20 = 10,240회/update와 비교할 때 업데이트 횟수나 물리 틱 수를 학습 샘플 수로 계산하면 안 된다. 예를 들어 과거 ft03은 8,007,680 transition, 43.2분이었다. [벤치마크](evidence/throughput_benchmark.csv) · [실제 각 실행](Training_Run_Manifest.csv) · [70 cm 로그](evidence/70cm_training_runs.csv)

원본 팀 코드를 로컬 사본에 포함했고, 현재 패키지 입력으로 동결 정책과 체크포인트 재개를 확인했다. 복원 후 같은 행동 1스텝에서 행동·보상·물리 상태·종료 판정의 최대 차이는 모두 0이었다. 다른 CPU·라이브러리 빌드에서 장기 궤적이 비트 단위로 같을지는 독립 확인 대상이다. [재개 확인](evidence/restart_test.json) · [재현 절차](README.md)
