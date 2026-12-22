# 명율이 V1 · Phase 6-0

Inventor–MuJoCo 동역학 정합 · 2026-12-16 · SKKAI

**다음 보행 연구의 명목 기준은 [M3](Models/M3.xml) 2,903.23 g이다.** 0.35 m/s에서 직진 15/16, 정지·재출발 16/16을 통과했다. 목표 0.40에서 12/16, 9/16이다. 단건 추론에서는 0.35 반복도 15/16으로 바뀌었다. 모든 수치는 제작 전 모델의 계산값이다.

[설계 결정 요약](Design_Decision_Brief.md) · [상세 보고서](Dynamic_Model_Report.md) · [열린 문제](Open_Issues.md) · [진행 기록](PROGRESS.md)

## 결과를 찾는 방법

| 확인할 내용 | 자료 |
|---|---|
| 다음 단계 | [6-B 보행](Phase6B_Handoff.md) · [5-B.1 배선](Phase5B1_Handoff.md) · [6-D 구조 하중과 좌표](Load_Handoff/README.md) |
| 모델과 설정 | [판본 등록부](Model_Version_Register.csv) · [명목 XML](Models/M3.xml) · [메시](Models/meshes) · [고정 FK 설정](Configs/M3.json) · [센서와 지연](Configs/experiment.json) |
| O-21 물성 | [부품 624행](Part_To_Link_Mapping.csv) · [재질과 근거](Material_Assumptions.csv) · [질량](Mass_Reconciliation.csv) · [COM](COM_Reconciliation.csv) · [관성](Inertia_Reconciliation.csv) · [판본별 변화](Checks/Link_Changes.csv) |
| 기구학과 O-19 | [관절 15축](Joint_Kinematics_Audit.csv) · [142개 FK 자세](Checks/FK_Independent.csv) · [간격 스캔](Checks/O19_Sweep.csv) · [보행 중 간격](Checks/O19_Walking.csv) |
| 보행 | [모델별 60조건](Walking_Comparison.csv) · [실행 1,994건](Experiment_Register.csv) · [감도 70조건](Mass_Sensitivity.csv) · [실패 목록](Checks/Errors.csv) |
| 추가 진단 | [Oracle](Checks/Oracle_Comparison.csv) · [추정기 고정](Checks/Fixed_FK.csv) · [센서·접지](Checks/Stress.csv) · [추론 크기 대조 4건](Checks/Replay/Diagnostic_Register.csv) · [단건 추론 64건](Checks/Single/Diagnostic_Register.csv) |
| 원자료와 재현 | [요청한 Drive 자료](References/Drive_Index.json) · [텍스트와 원파일 구분](Checks/Drive_Readback.csv) · [상위 조립체](References/Native_Assembly_Index.json) · [입력 해시](Checks/Input_SHA256.csv) · [검사 결과](Checks/QA.csv) · [XML 재생성 해시](Checks/Regeneration.csv) |

### 보행 영상과 그래프

- [M3의 0.35 / 0.40 m/s 비교 · 36초](Walking_Videos/01_M3_lateral.mp4)는 후면에서 세 번의 정지와 재출발, 상대 횡이탈을 보여준다.
- [M1 / M3 첫 재출발 · 12.04초](Walking_Videos/02_restart.mp4)는 0.40 m/s에서 M1이 조기 종료되는 시점까지 같은 축척으로 비교한다.
- 각 영상은 MuJoCo의 기록된 qpos로 관절·발바닥·머리 중심을 다시 계산한 1배속 25 fps 진단 영상이다. 외피는 생략했다. [영상별 원본 ID와 디코딩](Checks/Videos.csv), [그림 6장](Graphs)을 참조한다.

![링크 질량, 보행, 횡이탈, 간격, 하중, 단건 추론 비교](Checks/Figure_Index.png)

## 해석 규칙

- M0는 N2_X, M1은 N2_W로 파일명과 등록부 tag를 유지한다. M2는 5-A.9 원장의 XML 적용 대조군, M3는 제작 가정 반영 기준, M4는 불확실성 4종과 M3 명목, M5는 6-C D안 기반 가상 배선 2종이다. 5-B.1 확정본은 확인하지 못했다. 6-D의 발목 보강 M3D는 별도다.
- 비교표의 std는 20초 직진, cycle은 36초 정지·재출발이다. passed는 전체 판정, complete는 종료 시각 도달, restarts_ok는 세 재출발 구간에서 속도·방향·포화가 맞은 수다. 성공률의 분모는 계획한 실행 수다. 평균 전진 속도는 완주 건만 사용한다.
- 등록부의 id가 기본키다. cohort가 main인 600건만 주시험이다. 실제 구간 속도는 actual, 최대 횡이탈은 lat_max(m), 횡추정 오차는 rmse_mm을 사용한다. 기존 속성 speed, lat_m, goal_legacy는 각각 다른 시간 범위·끝점·과거 속도 기준의 진단값이다. lead는 초기 위상이며 첫 지지발은 [별도 표](Checks/By_Measured_Support.csv)에 있다.
- trace는 이 폴더 기준 상대경로다. [원시 궤적](Logs/traces)의 NPZ에는 pose·com·est·grf 등 시계열 18개가 있다. 제어 블록의 마지막 적분 직전 시각은 0.018 + 0.020 × 행 번호(0부터) 초다. 외부 연구가 이 경로에 쓴 [6D_ 기록](Checks/External_Traces.csv)은 이번 분모에서 제외했다.
- CSV는 UTF-8 BOM을 쓰고, 벡터 값은 공백으로 구분한다. 중립 +X 왼쪽, −Y 전방, +Z 위, 관성은 xx yy zz xy xz yz 순서다. 필드명에 g·mm 또는 SI 단위를 표시했다. 질량 근거는 basis와 note를 함께 읽는다. 공칭값·CAD·연구 추정·가정과 미산입 참조 형상을 나눴다. 미확정 항목은 [이슈 목록](Open_Issues.md)에 명시했다.
- 최상위 Inventor 파일과 중립 삼각망, 장부는 확보했다. 전체 참조 연결 상태의 네이티브 재계산과 대용량 STEP 수신은 완료하지 못했다. 실물 계량, 모터 구동, 구매, PPO 재학습, 원본 수정, ZIP 생성 및 Drive 업로드는 수행하지 않았다.

## 로컬 재현

기존 Windows 작업 공간을 기준으로 한다. [환경 기록](Checks/Actor_Contract.json)은 Python 3.12.11, NumPy 2.2.6, SciPy 1.13.0, MuJoCo 3.14.0, CPU PyTorch 2.12.1이다. 출력 복셀은 Numba 0.61.2, 그래프는 Matplotlib 3.10.0, 영상은 Pillow 11.1.0과 libopenh264가 있는 FFmpeg 및 맑은 고딕을 사용했다. 기존 p4env와 같은 상위 폴더의 p60scratch/packages를 읽는다. 이 폴더를 독립 실행 설치본으로 구성하지 않았다.

### 현재 결과 검사

Myeongyul 작업 폴더에서 PowerShell로 실행한다. [전체 파일 검증](Source/manifest.py)은 표준 라이브러리만 사용한다. [연구 QA](Source/qa.py)는 원본 연구, 6-D와 교차 대조하며 Checks 안에 검사표를 다시 쓴다.

```powershell
Set-Location .\Phase6_0_Dynamic_Model_Reconciliation
$python = '..\p4env\Scripts\python.exe'
& $python -B -X utf8 Source/manifest.py
& $python -B -X utf8 Source/qa.py --all --release
```

[SHA256SUMS.txt](SHA256SUMS.txt)는 자기 자신과 캐시, 타 연구 소유의 6D_ 궤적을 제외한다. XML만 열 때에도 Models/meshes의 18개 파일을 상대경로 그대로 유지한다. 소재·질량을 바꾸면 XML과 Configs의 같은 이름 JSON을 함께 갱신한다. 보행 실행기는 두 해시와 Actor 해시를 대조한다.

### 새 폴더에서 재생성

[재생성 도구](Source/rebuild.py)는 이미 있는 경로의 덮어쓰기를 거부한다. 같은 상위 폴더에 새 이름을 준다. 아래 세 명령은 목적별 선택이다.

```powershell
& $python -B -X utf8 Source/rebuild.py --check-models
& $python -B -X utf8 Source/rebuild.py P60Replay_models
& $python -B -X utf8 Source/rebuild.py P60Replay_all --voxelize --all
```

- 첫 명령은 새 임시 폴더에 입력과 코드만 복사해 저장된 출력 격자표로 XML을 재생성한다. 링크 물성·부품 계보·정책·격리 검사 후 [63개 해시 비교](Checks/Regeneration.csv)를 남긴다. 이 검사는 실행했다.
- 두 번째는 새 폴더에 모델과 계산 검사를 유지한다. 마지막 명령은 출력 격자를 처음부터 구하고 보행·분석·그림·영상을 재생성한다. 원본 연구 폴더들과 6-A 궤적이 같은 상대 위치에 있어야 한다. 이 연구의 전체 실험은 아래 단계별 스크립트로 실행했다. 마지막 일괄 명령으로 전체 1,994건을 다시 한 번 반복하지는 않았다.
- 제공된 [센서 커널](Source/legacy/sensor_plant.cpp)과 로깅 전용 [하중 커널](Source/legacy/loads.cpp)의 Windows DLL을 사용한다. 빌드가 필요할 때는 새 개발 사본에서 Visual Studio C++ x64 빌드 도구와 MuJoCo 3.14.0 헤더를 준비한 후 Source/build_sensor.cmd와 Source/build_loads.py를 사용한다. 보행 결과와 전달 하중 파일이 있는 현재 폴더에서 재실행하는 경우 기존 CSV를 건너뛰는 단계와 덮어쓰는 단계가 섞인다. 개발 사본을 따로 두는 이유다.

### 실행 순서와 원본 의존성

| 순서 | Source 안의 스크립트 | 데이터 |
|---|---|---|
| 1 | printing.py → build.py → audit.py | 실제 메시의 0.4/0.2 mm 격자, 링크 합성, XML과 FK. audit는 Phase 4와 3-C 원 모델도 읽는다. |
| 2 | evidence.py → provenance.py → isolation_check.py | 기존 Part 4~6 자료, p4work, 3-A·3-C·3-C.1·통합·6-A·6-C 입력, 두 체크포인트와 센서 경로 |
| 3 | reproduce.py → study.py 1 → study.py | 6-A 동반 배치 재현, 예비 8건 이후 후보별 명목과 감도 선별 |
| 4 | challenge.py → budget.py → confirm.py | 고정 FK, 지연·마찰·영점, 배선·비대칭, 확인 시드와 Oracle |
| 5 | loads.py → interface_loads.py → results.py → diagnose.py → collision.py | 500 Hz 하중, 50 Hz 궤적, 분리 집계, O-19 전용 관찰 |
| 6 | batch_diagnostic.py → single_inference.py → figures.py → videos.py → qa.py --all | 입력 행 수 영향, 그림과 영상, 전수 검사 |

[원자료 목록](Checks/Input_SHA256.csv)과 [이전 모델 계보](Checks/Legacy_Hashes.csv)에서 실제 입력 경로를 찾을 수 있다. 제공된 코드는 오프라인 모사에 사용했다. 외부 장치에 명령을 보내는 실행 단계는 없다.
