# 명율이 V1 센서·상태 추정·PPO 인터페이스

기준은 N2_W, H1, F, E-X, pathB_5000k의 동결 Actor다. **무송신 전용**이다. [로컬 설정](Source/legacy/Deployment_Code/settings.json)은 mock, physical_tx=false, 실물 ID·부호·영점 15개 모두 미정이다. 센서 기록 처리와 가상 플랜트만 있다. 포트 개방, 모터 제어, 보행 허가를 위한 절차를 제공하지 않는다.

## 1. 입출력 경계

```text
가상 측정 또는 오프라인 SI 기록
   │  q 15 / dq 13 / gyro·specific force 각 10×3 / 시각·결측
   ▼
sensor_interface → state_estimator ← kinematics + contact_estimation
                        │  ↘ confidence_monitor → 상태·중단 판정
    기동 목표와 위상 → locomotion_controller → 명령 특징 3
                        ▼
       52칸 관측 → 동결 Actor → 13칸 원시 행동 → 기존 행동 보정
                      ↖ 다음 관측용 원시 행동       │
                  무송신 재생은 여기까지 기록 ←────┘
                                     │  시뮬레이션에 한함
                       q,dq 기하 검사 → 가상 서보 → MuJoCo
                                                    └→ 채점 전용 기록
```

[센서](Source/sensor_interface.py) · [기구학](Source/kinematics.py) · [접촉](Source/contact_estimation.py) · [추정기](Source/state_estimator.py) · [신뢰도](Source/confidence_monitor.py) · [횡보정](Source/locomotion_controller.py) · [기존 관측·행동 수식](Source/legacy/Deployment_Code/dry.py) · [기록](Source/logging_io.py)

센서 기반 closed loop는 [experiment.py](Source/experiment.py)와 [simulate.py](Source/legacy/simulate.py)의 onboard 경로다. 무송신은 [dry_run.py](Source/dry_run.py)의 replay가 이 수식을 재구성한다. 실제 좌표, 자세 쿼터니언, 발 반력, 접촉과 거리, 올바른 시작 방향을 제공하는 정답 입력은 허용하지 않는다. A와 A_x, legacy 및 archive는 명시적 대조로만 사용한다. 승패를 산출하는 평가기와 비정상 물리를 종료하는 코드는 별도로 둔다.

## 2. 좌표와 관절

- 세계 좌표는 +X 왼쪽, −Y 전진, +Z 위다. 초기 골반이 수평이고 출발선에 정렬됐다고 가정한다. 위쪽에서 볼 때 양의 yaw는 반시계 회전이다. 전진 기록은 −ΔY, 횡위치는 ΔX다. 센서가 제공하는 전역 방위는 없다.
- IMU 로컬 축은 +x 전진, +y 왼쪽, +z 위다. 정지·수평에서 비력은 (0,0,+9.81) m/s², 정책의 단위 중력 방향은 (0,0,−1)이다. R은 IMU 벡터를 세계로 보내는 회전이다. att는 R의 roll, pitch, yaw이고 제어 yaw는 처음 yaw를 뺀 뒤 명령 필터에서 각도를 감싼다. 중립 IMU의 세계 yaw는 −π/2다.
- [N2_W 설정](Configs/N2_W.json)에서 몸통 기준 IMU 위치는 (−0.04785, 0.0449, 0.059155) m, 장착 회전은 wxyz=(0.70710678,0,0,−0.70710678)이다. CAD의 torso 원점은 골반 링크 기준 z=0.3009 m다. 자유기저 좌표 원점과 실제 골반 부품 중심이 다를 수 있으므로 표식과의 변환을 따로 교정한다.
- 수치는 m, s, kg, rad, rad/s, m/s²를 쓴다. 파일의 길이·각도 표시 열만 mm·°로 바꾼다. FK와 센서 수치는 float64, 정책은 float32다. [관절 번호표](Configs/joint_map.csv)의 index가 코드 순서다. XML의 물리적 qpos 순서와 다르다.

|배열 범위|순서|중립 모델 축|
|---|---|---|
|0|torso_yaw|+Z|
|1~6|l_hip_yaw, l_hip_roll, l_hip_pitch, l_knee, l_ankle_pitch, l_ankle_roll|+Z, +Y, +X, +X, +X, +Y|
|7~12|r_hip_yaw, r_hip_roll, r_hip_pitch, r_knee, r_ankle_pitch, r_ankle_roll|−Z, −Y, +X, +X, +X, −Y|
|13~14|gesture_L, gesture_R|−X, −X. COM 계산에만 위치 사용|

두 다리의 모델 home은 hip_pitch −0.109988249, knee +0.523598776, ankle_pitch −0.413610527 rad이며 나머지는 0이다. 엔코더의 기계적 영점과 모델 home을 구분한다. 실물 변환은 부호 s∈{−1,+1}, 영점 c₀에 대해 q=s(c−c₀)2π/4096, dq=s·v·0.229·2π/60이다. 전원 복귀, 카운트 경계, 반전, 감속기 간극 및 ID 중복을 검사하고 검증되지 않은 축은 변환하지 않는다. 어깨 2축을 13축 정책에 추가하지 않는다.

## 3. 한 제어 주기의 데이터

[Packet](Source/sensor_interface.py)의 tick은 0부터 1씩 증가한다. 제어 50 Hz, IMU 500 Hz, 물리 적분 2 ms다. 표의 T는 파일의 틱 수다. update에 들어갈 때는 T 대신 병렬 시험 수가 선두 차원이고 단독 재생은 1이다.

|원본 센서 파일 필드|형상|정의|
|---|---|---|
|q, dq|T×15, T×13|모델 각도와 각속도. home을 미리 빼지 않는다.|
|gyro, accel|각 T×10×3|오래된 것부터 10개. 오른손 각속도와 중력을 포함한 비력.|
|joint_age, imu_age|각 T|초 단위로 전달한 관절 측정 나이와 IMU 예측 시간.|
|missing|T, bool|관절 묶음 누락. 누락 시 이전 유효 q,dq를 보존하고 별도 표시한다.|
|flip|T, bool|실험 전용 지지 가중치 반전. 일반 재생은 전부 false다.|

명목 4/4/2 ms는 명령·관절·IMU 순이다. 명령 지연은 가상 서보 첫 2개 하위 단계에 이전 목표를 쓰는 방식이다. 관절은 이전 제어 블록의 10−joint_ms/2 인덱스다. IMU는 이전 두 블록에서 10개씩 읽으며 가장 최근 것은 직전 블록의 9−imu_ms/2 인덱스다. 적분 전 기준으로 마지막 물리 표본 자체가 경계보다 2 ms 앞선다. 명목 관절은 경계보다 4 ms 전, IMU 마지막 표본도 경계보다 약 4 ms 전이다. IMU 예측에는 기존 지연 정의인 2 ms를 넣었다. 관절 13축과 회전은 전달 나이의 70%만큼 1차 예측한다. 실제 취득 시각을 확인하기 전에는 이 숫자를 USB 지연이나 실물에서 최적인 보상으로 사용할 수 없다.

초기에는 정지·수평, 알려진 진행 방향과 측정 허리각을 이용한다. 중력과 자이로 방향을 교정한 상태를 가정한다. 첫 추정은 골반·COM 이동 0, 초기 스냅숏 저장, 속도·누적 오차·이전 행동 0에서 출발한다. 첫 제어 후부터 IMU 10개를 순차 적분한다. 일반 정지·재출발 동안 추정기와 상대변위 이력을 유지한다. 10초마다 명령 위상만 초기화한다. 고장 후에는 이전 스트림을 잇지 않는다. 정지, 정렬, 원인 제거와 수동 재초기화를 각각 확인한 새 세션이 필요하다.

출력은 pos·vel 13, gyro·gravity 각 3, att 3, 상대 yaw, 골반 변위 pelvis와 필터 속도 velocity, COM 변위 com과 그 첫 원소 x, 왼발 가중치 left, 양발 후보 double, 양발 변위 불일치 conflict (m), 관성 속도 잔차 innovation (m/s), status다. imu_dead는 드리프트 비교용이다. pelvis의 z는 발 최저 높이 보정값이다. velocity는 보정 전 증분의 저역 필터라 z를 고도 변화율의 검증값으로 쓰지 않는다.

## 4. 동결 PPO 연결

|0 기준 반개구간|입력|
|---|---|
|[0,3), [3,6)|최신 IMU 각속도와 추정 중력 방향|
|[6,9)|전진 명령 특징, 0, yaw 보정 명령|
|[9,22), [22,35)|예측 q−home, 측정 dq|
|[35,48)|이전 13개 원시 Actor 출력. 보정·포화·지연을 거친 값과 별개|
|[48,52)|cos L, cos R, sin L, sin R|

목표 0.20/0.35/0.40 m/s의 정상 특징은 각각 0.287/0.598/0.727790354다. 단위를 가진 실속도로 읽지 않는다. [H1](Inputs/H1.json)과 [Selected](Inputs/Selected.json)의 기동 감쇠와 0.96초 램프를 보존한다. 위상은 1.5331965 Hz, 첫 (0,−π) 또는 (−π,0)에서 진행한다. 반복의 재출발은 (0,−π)로 복귀한다. 명령 벡터 크기가 0.05 미만이면 정책 입력 위상만 π,π로 둔다.

수치 유효성을 확인한 관측을 ±100으로 제한하고 내부 정규화가 포함된 TorchScript에 한 번 넣는다. 결과는 tanh를 거친 13개다. 기존 위상 잔차와 자세·속도 보정, 직전 보정 행동 대비 0.1배 변화분의 ±0.08 제한이 이어진다. [무송신 로그](Checks/DryRun.csv)의 action은 이 단계의 home 대비 잔차다. 원시 Actor, 보정 잔차, 목표 각도, 실제 적용 토크는 서로 다른 신호다.

시뮬레이션만 [39개 수치](Source/legacy/sensor_plant.cpp)로 행동 13, 예측 관절각 13, 측정 속도 13을 전달한다. 별도 기하 상태에서 양발 5×5쌍의 현재와 42 ms 뒤 간격이 10 mm 미만이면 최대 4단계 보정한다. [독립 재생](Source/guard_replay.py)에서 기록된 개입 단계와 대조했다. 간격 탐색 상한은 11 mm다. 11 mm로 잘린 결과로 실제 여유를 추정할 수 없다. 기하 계산은 아직 MuJoCo에 의존하며 Pi의 경량 독립 구현은 남아 있다.

## 5. 결측과 저신뢰

[상태 판별 코드](Source/confidence_monitor.py)는 여러 조건이 겹치면 5, 2, 4, 3, 1, 0 순서로 우선한다. 아래 한계값은 시뮬레이션 가정이다.

|상태|현재 구현|실물 검증에서 검토할 대응|
|---|---|---|
|0 OK|그 외 정상 틱|일치도와 데이터 나이를 계속 감시|
|1 DEGRADED|관절 나이 >6 ms 또는 잔차 >0.35 m/s|신규 가속 억제, 유지 시간과 복귀 조건 시험|
|2 MISSING|관절 묶음 한 번 누락. 관성으로 한 틱 연결하고 직전 보정 잔차 유지|결측 시각과 연속 횟수 표시, 두 번째부터 계속 외삽 금지|
|3 CONTACT_UNCERTAIN|양발 후보이며 변위 불일치 >9 mm|양발 전환과 센서 불일치를 분리하고 속도 상한 시험|
|4 SLIP_SUSPECT|3의 조건에 잔차 >0.28 m/s|심한 미끄럼 후보. 오경보가 많아 외부 기준으로 판정 교정|
|5 FAULT|연속 누락 ≥2, 연속 의심 ≥5, IMU 나이 >8 ms 또는 관절 >12 ms 중 하나. 래치|추가 출력 금지, 감독기와 독립 보호 시험. 자동 재시작 금지|

명목 시뮬레이션에서 1·3·4는 표시만 한다. 감속 제어를 검증하지 않았다. 5는 해당 20 ms 블록을 마친 뒤 가상 시험을 종료하고 무송신 재생은 상태를 기록한 뒤 빠져나온다. 불연속 tick·차원 오류·비유한 입력·음수 나이·IMU >10 ms·관절 >60 ms는 처리 예외다. 실물에서는 예외와 5를 보내기 전에 차단하는 별도 감독기가 필요하다. [기존 감독기 고장 모의](Checks/Assertions.csv)는 서로 별개로 실행한 시험이며 그 한계값과 신규 추정기의 한계값은 아직 통합하지 않았다.

## 6. 기록 재생과 Pi 5 구성

[모의 예제](Checks/mock_level.npz)는 2초 수평 정지 데이터다. [시각 검사](Checks/Timestamp_Tests.csv)에는 36초 합성 시각의 가상 센서 재생과 잘못된 시각·입력·연속 누락 시험을 남겼다. 실제 획득 장치는 연결하지 않았다.

- 기존 재생은 [dry_run.py](Source/dry_run.py)를 쓴다. 저장한 센서 12개에 대해 입력 NPZ만 연 상태로 재생한 뒤 별도의 expected와 대조한다. 전체 808건의 요약·궤적과 원시 센서가 저장된 일부 시험을 구분한다.
- 신규 기록은 [recording.py](Source/recording.py)에 전달한다. 키는 q, dq, gyro, accel, missing과 int64 나노초 t_ns[T], joint_ns[T], imu_ns[T,10]만 허용한다. 첫 다섯 필드의 형상과 단위는 3절과 같다. 50/500 Hz 고정 격자에 **미리 정렬된** 같은 단조 시계의 기록이어야 한다. 각 10개 IMU 시각은 제어 시각 이하이고 2 ms씩 증가한다. 관절 시각은 정상 시 증가하고 누락 시 직전 값, 각도와 속도를 함께 보존한다. 첫 틱 누락은 거부한다. 누락 중에는 마지막 정상 패킷의 예측 나이와 결측 연속 횟수를 따로 쓴다. 시작 자세는 정지 가정으로 첫 IMU 외삽을 생략한다. 이후 최신 IMU와 제어 시각의 실제 차이를 사용한다.
- 원시 비동기 버스 기록의 시계 교정, 재표본화와 보정값 추정은 입력 제작 단계다. 원본 취득 시각과 보간 구간도 별도 보존한다. 미래 표본을 끌어오면 온라인 처리와 달라진다. 동기화되지 않은 파일은 거부한다. 이 도구는 N2_W 및 정해진 명령 시나리오 전용이다. 센서만 되감은 다른 행동의 결과로 실제 이동 성능을 추론할 수 없다.
- Pi 5에서는 센서 취득과 시간순 버퍼, 50 Hz 추정·추론 작업, 비동기 기록, 별도 감독기를 나눈다. 기록 대기열은 크기를 제한하고 초과·누락을 계수한다. 영상은 별도 작업으로 둔다. 단일 CPU 추론으로 시작해 열 안정 후 P50/P95/P99/최대와 연속 마감 초과를 측정한다. 파일 입출력과 기하 처리도 실제 예산에 넣는다. Pi에서 코드를 실행한 기록은 없다.

```powershell
$py = '..\p4env\Scripts\python.exe'
& $py -B -X utf8 Source/recording.py --self-test
& $py -B -X utf8 Source/recording.py --input Checks/mock_level.npz --stand
```

두 번째 명령의 [출력](Checks/recording_mock_level.csv)은 이미 생성했다. 덮어쓰지 않으므로 재실행하려면 예제 NPZ를 새 이름으로 복사한다. 실제 파일도 결과를 Checks/recording_입력명.csv에 저장한다. 걷는 기록에는 --method F3 --speed 35 --lead 0, 반복이면 --cycle을 더한다. 속도 인자는 20, 35, 40 중 하나다. 모든 경로에서 sent=0이다.

## 7. Inventor 모델 교체

[현재 X](Configs/N2_X.json)와 [배선 추정 W](Configs/N2_W.json)는 형상·질량·센서 설정의 기준이다. [왕복 검사](Checks/Config_Roundtrip.csv)는 기존 W를 그대로 변환하고 별도 시험 복사본에서 머리 +1 g, 머리 COM +0.2 mm, IMU +0.1 mm, 왼무릎 토크·속도 계수 0.95/0.98의 반영을 확인했다. 최신 Inventor 데이터로 보행한 결과는 없다.

1. Configs/N2_W.json을 새 이름으로 복사한다. xml과 xml_sha256은 원판을 지정한다. 링크 이름·순서·부모 구조를 유지한다. 부모 기준 origin_m, quat_wxyz로 링크 길이·기준 자세를, 링크 기준 axis, pivot_m으로 단위 회전축·원점을 지정한다. 몸통 허리축과 홈 자세 변경 시 초기 정렬식과 시작 qpos도 확인한다.
2. 링크별 mass_kg, com_m, 주관성 inertia_kg_m2와 주축 회전 principal_wxyz를 동시에 갱신한다. 배선·외피가 어느 링크에 귀속됐는지 원장에 남긴다. W에 포함된 기존분을 먼저 대체한다. 합성 COM은 질량가중 평균으로, 관성은 각 부품 관성의 회전과 평행축 이동으로 갱신한다. mm→m, g→kg, kg·mm²→kg·m²의 10⁻⁶ 배를 확인한다.
3. 실제 IMU 장착 위치·회전은 imu_xyz_m, imu_wxyz에 반영한다. 보행 13축 중 개별 모터 보정은 최상위에 `"motors":{"l_knee":{"torque_scale":0.95,"speed_scale":0.98}}`처럼 넣는다. 이는 기존 곡선의 배율이다. 완전히 다른 특성 곡선은 Inputs/plant.npz의 Bgrid·Bhold·Bfree 복사본을 별도 판본으로 교체해야 한다. 어깨는 감쇠 모델이다. 공통 전압·토크·속도와 지연은 [실험 설정](Configs/experiment.json)에 둔다. 명령은 0~20 ms, 관절 2~18 ms, IMU 2~10 ms의 2 ms 격자만 쓴다. 신뢰도 중단 한계와 구별한다.
4. 변경 파일을 저장한 뒤 아래 명령을 연구 폴더 복사본에서 실행한다. 새 태그는 N2_로 시작하고 기존 파일을 덮지 않는다. 첫 줄 다음에 나오는 두 명령은 새 설정 확보 후의 예시다.

```powershell
$py = '..\p4env\Scripts\python.exe'
& $py -B -X utf8 Source/inventor.py Configs/inventor_input.json N2_REV01
& $py -B -X utf8 Source/experiment.py N2_REV01
```

[변환기](Source/inventor.py)가 Models/N2_REV01.xml과 Configs/N2_REV01.json을 만든다. 새 실험은 세 속도, 두 장면, 두 위상, 3시드와 F3/D2/B2/A_x로 Logs/N2_REV01.csv와 별도 궤적을 남긴다. 기존 종합 집계에 자동 혼입되지 않는다. 새 판본은 발·IMU·COM FK 대조, 접지와 초기 높이, 운동범위, CAD 간격과 질량 합계를 다시 확인한 뒤 비교한다.

동일한 17링크, 15축, 센서와 충돌 형상 인덱스가 전제다. 시각 메시와 접촉면은 길이 변경을 따라 자동 변형되지 않는다. 발 모서리가 바뀌면 새 기초 XML에서 site와 충돌체를 함께 바꾸고 해시를 갱신한다. 다른 토폴로지·관절 범위·시작 자세라면 인덱스와 기구학 검사를 먼저 재작성한다. Inventor 파일을 직접 가져오는 CAD 변환기는 포함하지 않았다.

### 배선·외피를 부품 단위로 바꿀 때

[질량 변경 설정](Configs/mass_changes.json)은 현재 빈 목록이다. [질량 합성기](Source/mass_changes.py)는 링크 기준 장착 위치와 관성 텐서로 변경분만 합성해 새 설정을 만든다. 이미 새 링크 총질량과 관성을 받아 직접 입력했다면 이 단계를 생략한다.

- 설정을 복사해 changes 배열에 부품별 객체를 입력한다. id는 변경 항목마다 고유하게, operation은 add 또는 remove, link는 기존 링크 이름, mass_kg는 양수로 쓴다. 위치 com_m은 해당 링크 원점 기준 3원소 벡터다. I_link_kg_m2는 **부품 자체 COM에 대해 링크 축으로 표현한** 3×3 대칭 행렬이다. 부호는 operation에서 한 번만 붙인다. 기존 부품을 이동할 때는 예전 항목 제거와 새 항목 추가를 짝지어 남긴다.
- 기존 [배선 증분 원장](../Phase3C234_Integrated_System_Engineering/Inputs/final_mass_ledger.csv)과 [좌표·관성표](../Phase3C234_Integrated_System_Engineering/05_Integration/Updated_Mass_and_Inertia.csv)는 중립 세계 좌표가 들어 있다. 링크 위치와 회전을 역적용한 뒤 사용한다. 원장과 실제 부품의 대응이 불명확하면 링크 총괄 자료로 대체한다.
- 아래는 독립 검사와 새 변경 파일이 있을 때의 실행 예다. [합성기 검사](Checks/Mass_Changes.csv)는 가상 질량의 추가·제거와 1차 모멘트·관성 보존 6항목이다. 시험 가상값은 기준 W에 적용하지 않았다.

```powershell
& $py -B -X utf8 Source/mass_changes.py --self-test
& $py -B -X utf8 Source/mass_changes.py --config Configs/N2_W.json --changes Configs/revision_changes.json --output Configs/inventor_input.json
```
