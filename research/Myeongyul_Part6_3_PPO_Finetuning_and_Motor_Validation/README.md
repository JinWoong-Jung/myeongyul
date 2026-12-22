# 명륜이·율전이 Part 6.3 연구 자료

60 cm 기체의 S0·K210·KA를 같은 PPO 예산에서 비교한 로컬 결과다. 기구 검토에는 K210을 조건부 기준으로 제안한다. 큰 외란 안전 정지, 착지 충격, 양발 지지와 실물 열·전원 여유가 남아 있다. [요약](00_Executive_Summary.md) · [후보 비교 CSV](Candidate_Comparison.csv) · [Part 6.4 인수인계](12_Part6_4_Handoff.md)

## 보고서

| 질문 | 자료 |
|---|---|
| 무엇을 계승했고 어디까지 재현했는가 | [01 연구 입력·70 cm 교훈](01_Research_Inputs_and_Previous_70cm_Lessons.md) · [02 학습 환경](02_Training_Environment_Audit.md) · [03 모델·체크포인트](03_Model_and_Checkpoint_Validation.md) |
| 무엇을 학습했고 어떤 정책이 적합한가 | [04 보상과 커리큘럼](04_Reward_and_Curriculum_Design.md) · [05 PPO 결과](05_PPO_Training_Report.md) · [실행 원장](Training_Run_Manifest.csv) · [체크포인트 비교](Checkpoint_Evaluation.csv) |
| 실제 속도·자세·부하·외란 성능은 어떤가 | [06 보행 품질](06_Gait_Quality_Comparison.md) · [07 관절 하중](07_Joint_Load_and_Motor_Analysis.md) · [08 강건성과 정지](08_Robustness_and_Safe_Stop.md) |
| 무엇을 선택하고 어떤 위험을 넘겨야 하는가 | [09 전원](09_Electrical_Load_Analysis.md) · [10 모터 및 비용](10_Motor_Cost_and_Final_Recommendation.md) · [11 위험과 미검증 항목](11_Remaining_Risks.md) · [12 인수인계](12_Part6_4_Handoff.md) |

## 데이터·영상 읽는 방법

- `data/episodes.csv`의 824행은 고정 명령 시험이다. `split`은 validation, final, before, ablation이다. `data/calibrated_trials.csv` 188행은 별도로 실제 속도를 맞춘 독립 시험이다. 케이스 하나가 각 표의 한 행이며 낙상 행의 정상 주기량은 결측값을 허용한다. `cal_` 접두어는 속도 보정 시험 결과를 뜻한다. [고정 명령 원장](data/episodes.csv) · [보정 시험 원장](data/calibrated_trials.csv)
- `pack`은 모터 구성, `step`은 원본 뒤 추가 학습 전이 수, `lead`는 초기 좌우 위상의 두 설정, `goal`은 실제 목표 m/s, `internal_override`는 보정한 내부 정책 명령이다. `complete`는 20초 생존이며 `safe_geometry`는 발 형상 간극 ≥−0.05 mm, 상호 접촉 ≤0.1 N, 실제 관절각의 모델 제한 초과 ≤2° 판정이다. 설계 STEP 결합 자세 검사와 독립이다. [품질 계산](scripts/metrics.py) · [평가 설정](configs/protocol.json)
- 그림 01–16은 학습·고정 명령 평가, 그림 17은 실속도를 맞춘 비교다. 영상은 동일 클립 내 같은 시점·배율로 기록된 500 Hz 원 궤적을 20 fps 실제 시간으로 재생한다. `actual_speed_matched_020`는 보정 실속도, `three_target020`는 기존 명령으로 같은 목표를 준 경우다. 전후 비교의 학습 정책은 S0 500k, K210·KA 250k다. 작은·큰 외란 클립은 고정 명령 사례다. 마지막 물리 시각 이후 정지한 화면은 낙상으로 종료된 궤적이다. [그림](figures) · [영상](videos) · [9개 영상 프레임 검증](evidence/video_frame_check.csv)
- `checkpoints`에는 공통 0과 B/C 18개 학습 상태, `training_logs`에는 6개 실행의 전체 업데이트·보상 항목이 있다. `handoff`에는 축 하중과 선택 정책 인덱스, `models`에는 독립 MJCF 9개와 공통 메시·질량·모터 곡선, `evidence`에는 STEP 입력·70 cm 공식 기준·재현 및 교차검사가 들어 있다. [선택 정책](handoff/policy_index.csv) · [공학 판정과 검증](Verification_Matrix.csv)

## 재현과 무결성

배포 폴더의 상위 디렉터리에서 다음 PowerShell 명령으로 모든 파일 크기와 SHA-256을 읽어 대조할 수 있다. 이 검사에는 표준 Python만 필요하다. 매니페스트 한 파일은 자기 해시를 담을 수 없어 목록에서 제외했다. [SHA-256 목록](File_Manifest_SHA256.csv)

```powershell
$part63 = (Resolve-Path .\Myeongyul_Part6_3_PPO_Finetuning_and_Motor_Validation).Path
python -B "$part63\scripts\verify_release.py"
```

계산 재현은 별도 작업 사본에서 한다. 현재 PC는 상위 폴더의 `p4env\Scripts\python.exe`와 기존 `p60scratch\packages`를 사용한다. 독립 PC에서는 Python 3.12.11, CPU PyTorch 2.12.1, MuJoCo 3.14.0, NumPy 2.2.6, SciPy 1.13.0, pandas 2.2.2, CadQuery 2.8.0/OCP 7.9.3.1.1, Matplotlib 3.10.0, Pillow 11.1.0, Windows x64 MSVC C++ 도구와 FFmpeg가 필요하다. MuJoCo 패키지 디렉터리를 `MUJOCO_PY_PACKAGE`로 지정할 수 있다. 현재 런타임에서 독립 MJCF, 0-step JIT, 저장 정책 재개, 정적 반력 부호를 재검사했다. 다른 PC·컴파일러에서의 장기 수치 일치성은 확인 전이다.

```powershell
$partPython = (Resolve-Path .\p4env\Scripts\python.exe).Path
& "$part63\scripts\build_native.cmd"
& $partPython -B "$part63\scripts\verify_release.py" --core
& $partPython -B "$part63\scripts\check_runtime.py"
```

재현 순서는 동결 재생 `preflight.py`, 학습 `study.py`, 검증·최종 평가 `evaluate.py --stage all`, 기본 표 `tables.py`, 지배 조건 원자료 `critical_traces.py`, `trace_review.py`, 독립 속도 보정 `matched_speed.py`, `calibrated_tables.py`, `handoff_tables.py`다. 이어서 `cad_check.py`, `cad_foot_check.py`, `cad_summary.py`, `figures.py`, `matched_figure.py`, `videos.py`, `media_check.py`, `export_selected.py`를 쓴다. 기존 결과를 읽을 때는 재학습이나 재생성이 필요하지 않다. 원본 증빙 패키징 전용 `materials.py`는 기존 세 연구의 로컬 원장이 함께 있을 때 이용한다. [실행 코드](scripts)

중단 상태·실행 캐시는 연구 폴더 한 단계 위 `p63scratch`에 저장한다. 현재 PC에서 재개 시 `study.py`는 후보별 최신 resume 파일을 복원한다. 별도 작업 사본으로 옮겼다면 보관한 C 또는 B 체크포인트를 해당 작업 사본의 `p63scratch/<후보>_<방법>_resume.pt`에 복사해 이어갈 수 있다. `--core`와 기본 SHA 검사는 읽기 전용 검사다. `--seal`은 완성된 산출물과 매트릭스·해시를 재작성하므로 최종 파일을 새로 정리할 때 사용한다.
