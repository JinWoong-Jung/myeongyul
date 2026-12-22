# 실행 검증 기록

공유 폴더를 읽고 별도 로컬 작업 사본에서 실행했다. Windows x64, Python 3.12.14, MuJoCo 3.14.0, CPU PyTorch 2.12.1, NumPy 2.2.6, SciPy 1.13.0, CadQuery 2.8.0/OCP 7.9.3.1.1을 새 시험 경로에 설치했다. MSVC로 6.3, 6.3.1, 6-0 스텝퍼를 직접 빌드했다.

| 항목 | 실제 결과 | 확인한 범위 |
|---|---|---|
| 설치·import·XML/mesh 로드 | 통과. M3 2.903233 kg, nq=22, nv=21, 액추에이터 15, 물리 dt=0.002 s | 새 설치 경로에서 Python·DLL 및 M3 입력 확인 |
| M3 TorchScript 추론 | 통과. 입력 1×52에서 유한한 1×13 행동 출력 | Phase 6-0의 동결 Actor와 M3 결합 |
| Actor와 학습본 일치 | 저장 관측 100×52로 Part 6.3.1 Actor 및 M3 배포 Actor를 대조. 전체 학습본과 최대 절대 행동 차이 각각 **0.0** | 보관된 `pathB_5000k` 체크포인트의 정규화 포함 |
| M3 F3 폐루프 | 0.35 m/s 명령, 시드 61003, 양 초기 위상 20초 완주 및 평가 통과 **2/2**. 실측 순변위 기준 0.34762 / 0.34661 m/s | [F3 지표](../verification/m3_f3_metrics.csv) |
| M3 D2 폐루프 | 같은 조건 **2/2**. 0.34716 / 0.34698 m/s | [D2 지표](../verification/m3_d2_metrics.csv) |
| 보행 영상 | 1280×720, 25fps, 500프레임, 20초. FFmpeg 디코딩 확인 | [M3 골격 영상](../verification/M3_gait_smoke.mp4) |
| Phase 6-A 센서 재생 | 정지 100틱, 보행 패킷 1,800틱. 송신 0회. 보행 샘플의 최대 행동 차이 2.32×10⁻⁷ | 기존 입력/기대 출력 파일과 비교 |
| 60cm K210 정책 평가 | `pathB_5000k`, 0.20 m/s 명령, 시드 631403, 양 초기 위상 20초 완주. 0.20067 / 0.20006 m/s | [K210 지표](../verification/k210_020_metrics.csv) |
| 60cm 신규 PPO→저장→재개 | 랜덤 초기화에서 100 transition·1 update. 같은 저장 상태로 200 transition·2 updates까지 재개. Adam state 16개, Actor 정규화 표본 200→400 | [학습 로그](../verification/k210_scratch_resume_training.csv) |
| 60cm 기존 PPO 체크포인트 재개 | `pathB_5000k`로부터 5,000,000→5,002,500 transition, 2,000→2,001 updates. Adam state 16개 보존 및 새 상태 저장 | [재개 로그](../verification/pathB_resume_training.csv) |

검증은 위 조건의 실행과 파일 입출력에 해당한다. 0.40 m/s의 기존 장기·외란 성능, 다른 PC의 수치 일치, 신규 M3 학습, 실제 하드웨어 송신 및 보행 승인은 범위 밖이다. 상기 두 PPO 시험은 **각각 2회 및 1회 업데이트**다. Torch 2.12에서 기존 `ppo.py` 손실 진단의 텐서 스칼라 변환 경고가 출력됐으며 저장·재개는 완료됐다.

Part 6.3과 6.3.1에서 원본 매니페스트와 함께 보관한 파일은 각각 181개와 230개다. 두 묶음 모두 SHA-256이 원본 기록과 일치했다.
