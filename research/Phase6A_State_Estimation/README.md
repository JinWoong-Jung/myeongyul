# 명율이 V1 · Phase 6-A

**기존 pathB_5000k로 전신 COM 정답 없이 평지 보행을 시험했다.** N2_W에서 몸통 IMU와 엔코더를 결합한 D2 추정기, 최근 횡변위에 가중치를 주는 F3 보정을 대표 후보로 정했다. 신규 학습, 실물 구동, 부품 구매, 외부 업로드는 수행하지 않았다.

|목표 속도|20초 직진|36초 정지·재출발|해석|
|---|---:|---:|---|
|0.20 m/s|6/6|6/6|저속 검증|
|0.35 m/s|16/16|16/16|직진 평균 0.3415 m/s. 반복에서 엄격 속도대까지 만족한 시험 14/16|
|0.40 m/s|9/16|0/16|같은 추정기의 누적 D2도 직진 11/16, 반복 0/16|

위 표는 F3의 W 명목 조건만 집계했다. 센서 오차를 키우거나 좌우 질량을 바꾼 시험은 별도다. **실물 성능, Pi 5 마감 준수, 카메라 보정과 최신 Inventor 판본은 미검증**이다. 3017.01 g은 기존 배선 반영 추정 질량이다.

## 읽는 순서

- [설계 판단 요약](Design_Decision_Brief.md)에서 선택 이유와 보류 조건을 확인한다.
- [전체 보고서](State_Estimation_Report.md)에서 정답 의존 경로, 아카이브 재현, 후보별 오차·기동·외란과 여덟 가지 결론을 볼 수 있다.
- [20초 횡이탈 영상](Walking_Videos/lateral.mp4)과 [재출발 중단 영상](Walking_Videos/restart.mp4)은 실제 저장한 시뮬레이션 자세를 같은 축척으로 그렸다. [영상 설명](Walking_Videos/README.md)과 [처리 결과](Checks/Videos.csv)를 함께 본다.
- [센서 인터페이스와 Inventor 교체](SimToReal_Interface.md), [실물 검증 계획](Hardware_Validation_Plan.md), [Phase 6-B 인계](Phase6B_Handoff.md)에서 다음 작업을 이어갈 수 있다.
- [선행 자료와 Drive 대조](References/Source_Review.md), [논문·구현·라이선스](References/Research.md), [문제와 한계](Checks/Issues.md)에 검토 범위를 기록했다.

![N2_W의 보행 성능](Graphs/01_performance.png)

## 데이터 위치

|자료|읽을 때 주의할 점|
|---|---|
|[입력 감사표](Privileged_Information_Audit.csv) · [센서 요구표](Sensor_Requirements.csv) · [관절 순서](Configs/joint_map.csv)|관측 52개와 외부 보정·평가 경로를 구분한다. ID와 영점은 미정이다.|
|[전체 808건](Experiment_Register.csv) · [실패 345건](Checks/Failed_Trials.csv)|id로 연결한다. 원본 재현과 탈락한 탐색도 포함한다.|
|[방법별 256개 그룹](Method_Comparison.csv) · [W 검증 합계](Checks/Combined_W.csv)|기존 기준 784건의 단계별 집계와 선별한 test·confirm의 W 집계다. 0.20은 test만 있다.|
|[속도 전환 24건](Transition_Probe.csv) · [공통 입력 50건](Checks/Common_Stream.csv)|속도 전환만 808건에 포함된다. 공통 입력, 재생과 재실행은 중복 실험으로 합산하지 않았다.|
|[모델](Models) · [동결 입력](Inputs) · [설정](Configs)|N2_X·N2_W XML, 메시, 추론본, 시작 자세, 속도·센서·모터 조건. 새 CAD 반영은 새 모델 이름으로 관리한다.|
|[소스](Source) · [단계별 로그](Logs) · [808개 궤적](Logs/traces)|원장의 trace가 상대 경로다. 대표 조건에서만 센서 입력과 대조 출력을 별도 NPZ에 저장했다.|
|[그래프](Graphs) · [영상](Walking_Videos) · [검증](Checks) · [근거](References)|그림은 저장 수치와 궤적에서 생성했다. 검증표는 보행 성공률과 구분한다.|

### 원장의 열

- section은 archive, legacy, screen, clean, tune, test, confirm, robust, transition이다. [첫 검증 조건](Configs/selection.md)과 [추가 확인 조건](Configs/confirmation.md)을 고정하고 집계했다. 첫 6행은 아카이브 재현용이다. 고정 X와 횡이득 제거는 같은 기능 대조다.
- truth_input은 none 608건, COM_x_50Hz 98건, COM+quat+guard 28건, quat+guard 74건이다. scoring_truth=1은 모든 시험에서 평가에 정답을 썼다는 뜻이다. transmitted=0은 물리 전송이 없다는 뜻이다. 가상 서보는 물리 모델 내부에서만 관절 상태를 읽는다.
- complete는 완주, reason은 종료 이유, passed는 종합 판정, verdict는 세부 실패 조건이다. finished라도 탈락할 수 있다. strict_band는 엄격 종합 기준이다. 다속도 비교에 단일 목표용 과거 열 goal_legacy와 strict를 사용하지 않는다. 그룹표의 strict는 strict_band 통과 수다.
- 직진은 requested, actual, err를 사용한다. 반복은 네 이동 창의 평균 actual, v0~v3·dir0~dir3·sat0~sat3, stop0~stop2와 n_stop_ok, n_restart_ok로 읽는다. stop_ok는 정지 이동과 기하·경로가 함께 들어가는 기준이다. 전환 시험은 criterion=transition_probe, first·second, v0~v2와 direction0~direction2를 사용한다.
- lat_max_mm은 출발선에서 최대 이탈, rmse_mm은 COM 횡위치 추정 오차다. drift20_mm과 drift36_mm은 부호 있는 끝 오차다. 전체 시간에 도달하지 못하면 비워 둔다. 오차가 작은 중단 사례도 성공률 분모에 포함한다. 그룹표의 complete_mean은 통과 여부와 무관한 완주 평균이다. 근접 보정 개입률은 guard_pct, 각 보행축 포화는 sat_pct_로 시작한다.
- 접미사 _ms 중 com_vx_rmse_ms, lateral_vel_pelvis_rmse_ms, slip_peak_ms, slip_window_p50_ms 및 slip_window_p95_ms는 m/s다. lag_ms와 통신 지연은 ms다. 센서 궤적의 t번째 cmd와 status는 블록 시작, com과 est 등 평가는 블록 끝이다. 0번 평가가 0.02초다. 구형 archive·legacy의 com은 월드 좌표이고 rpy는 두 축의 도 단위 기록이다. 센서 궤적은 출발점 상대 com, 세 축 rad 단위 rpy와 att를 쓴다.
- 개별 센서 파일은 Logs의 ID_input.npz와 ID_expected.npz다. 시험 전체를 보려면 [실험 원장](Experiment_Register.csv)의 sensor_npz가 채워진 행을 찾는다. 대표 무송신 재생 12건의 ID는 [DryRun](Checks/DryRun.csv)에 있다.

## 실행과 재현

작업 기준은 Windows 11 x64, Python 3.12.11, MuJoCo 3.14.0, PyTorch CPU다. [환경 기록](Checks/Environment.json)과 [패키지 버전](Source/requirements.txt)을 참조한다. 아래는 이 PC의 Myeongyul 폴더를 기준으로 한 PowerShell 명령이다. 기존 p4env와 상위 p60scratch/packages를 재사용했다. 다른 환경에서 단순 무송신 재생에는 NumPy, SciPy, CPU용 PyTorch가 필요하다. 인터넷·실물 연결은 실행에 필요하지 않다.

**먼저 파일 무결성만 읽기 전용으로 검사**할 수 있다. 이후 재현 명령은 이 연구 폴더의 같은 이름 결과를 갱신한다. 원래 결과를 남기려면 동급 경로에 새 이름으로 이 폴더를 복제한 뒤 실행한다. 이전 연구 폴더에는 쓰지 않는다. 검사에 assert를 쓰므로 Python 최적화 옵션을 켜지 않는다.

```powershell
Set-Location .\Phase6A_State_Estimation
$py = '..\p4env\Scripts\python.exe'
& $py -B -X utf8 Source/final_check.py --verify
```

### 모터 없이 한 번 재생

```powershell
& $py -B -X utf8 Source/dry_run.py --case test_F3_N2_W_cycle_nominal_61003_0_35
& $py -B -X utf8 Source/recording.py --self-test
```

첫 명령은 36초 가상 센서 1,800틱을 읽어 최신 추정과 관측·행동을 재생한다. [사례 기록](Checks/dry_test_F3_N2_W_cycle_nominal_61003_0_35.csv)에 시각·추정값·상태와 sent를 남긴다. 내장 정지 모의는 --case stand, 전체 선정 재생은 --case suite다. 두 번째 명령은 정렬 시각과 결측을 포함한 입력 검사를 실행한다. [외부 기록 형식](SimToReal_Interface.md)을 참조한다.

### 전체 재현

폐루프 시뮬레이션은 Windows x64용 [기존 DLL](Source/legacy/physics631.dll)과 [센서용 DLL](Source/legacy/sensor_plant.dll)을 사용한다. 같은 MuJoCo 버전과 MSVC 런타임이 필요하다. 센서 DLL을 다시 만들 때만 x64 C++ Build Tools, OpenMP와 MuJoCo 3.14 헤더가 있는 환경에서 `.\Source\build_sensor.cmd`를 실행한다. 인자로 include 폴더의 상위 경로를 줄 수 있다. 영상 재생성에는 맑은 고딕과 libopenh264 인코더를 포함한 FFmpeg가 필요하다. PATH 또는 기존 ANSYS 설치 위치에서 찾는다.

```powershell
function Invoke-Phase6AStudy {
    & $py -B -X utf8 -u @args
    if ($LASTEXITCODE -ne 0) { throw "Phase 6-A failed $args" }
}
Invoke-Phase6AStudy Source/reference_check.py
Invoke-Phase6AStudy Source/audit.py
Invoke-Phase6AStudy Source/baseline.py
foreach ($suite in 'screen','clean','tune','test','confirm','robust') {
    Invoke-Phase6AStudy Source/experiment.py $suite
}
Invoke-Phase6AStudy Source/transition.py
Invoke-Phase6AStudy Source/aggregate.py
Invoke-Phase6AStudy Source/bench_measured.py
Invoke-Phase6AStudy Source/alignment.py
Invoke-Phase6AStudy Source/dry_run.py --case suite
Invoke-Phase6AStudy Source/recording.py --self-test
Invoke-Phase6AStudy Source/guard_replay.py
Invoke-Phase6AStudy Source/isolation_check.py
Invoke-Phase6AStudy Source/swap_check.py
Invoke-Phase6AStudy Source/mass_changes.py --self-test
Invoke-Phase6AStudy Source/recheck.py
Invoke-Phase6AStudy Source/figures.py
Invoke-Phase6AStudy Source/videos.py
Invoke-Phase6AStudy Source/validate.py
Invoke-Phase6AStudy Source/final_check.py
```

Source/legacy는 기존 계산과 대조에 쓰는 내부 모듈이다. 직접 실행할 진입점은 위 목록을 사용한다. [검증 코드](Source/validate.py)는 상위 통합 연구 및 K210의 원본 해시까지 읽어 확인한다. Phase6A 폴더만 분리하면 그 대조와 상위 연구 링크 확인은 생략된다. 무송신 재생은 이 폴더 안의 Actor와 입력만 사용한다. 환경·실행시간과 압축 파일의 해시는 재실행 후 달라질 수 있다. 새 결과는 기존 해시표를 덮기 전에 내용과 실험 ID로 비교한다.

## 검증 기록

[35개 기본 검사](Checks/Validation.csv) · [원본 대조](Checks/Source_SHA256.csv) · [재현 6건](Checks/Archive_Parity.csv) · [관측 격리 80틱](Checks/Isolation.csv) · [36건 재실행](Checks/Repeatability.csv) · [근접 보정](Checks/Guard_Replay.csv) · [파일 시각 검사](Checks/Timestamp_Tests.csv) · [설정 왕복](Checks/Config_Roundtrip.csv) · [질량 합성](Checks/Mass_Changes.csv) · [최종 검사](Checks/Package_Checks.csv) · [파일별 SHA-256](Checks/Package_SHA256.csv)
