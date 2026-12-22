# 검증 방법과 재현

## 읽는 순서

- [원장](tables/counts.csv)은 시뮬레이션 6,458시행과 조기 종료 728건을 담는다. 최적화·선정·별도 조건이 모두 들어 있어 이 숫자를 합산 성공률로 해석하지 않는다. rank와 아래 표는 집계다. 같은 조건에서 다른 설정을 쓴 시행도 각각 한 번으로 계산했다.
- [최종 원자료](data/matched.csv) 9설정, [추가 대조](data/extra_matched.csv) 2설정은 같은 질량·시드·첫발로 구성됐다. [요약](tables/frontier.csv)에서 ok는 경로와 포화 기준 통과, goal은 여기에 0.39~0.41 m/s 조건을 더한 횟수다. sd는 시행 간 표본 표준편차, impact는 시행별 순항 착지 P95 평균, worst_p95는 그 최댓값이다. 비용은 원, 질량은 kg, added_g는 g다.
- [독립 강건성](data/confirm.csv)과 [추가 발목](data/extra_stress.csv)은 360xx 시드다. [반복 정지](data/restart.csv)와 [추가 발목 정지](data/extra_restart.csv)는 359xx다. [예비 외란](data/stress.csv)과 [보정 강도별 외란](data/stress2.csv)의 cycle은 재출발 때 최초 위상을 재사용한 진단이다. 최종 판정은 restart의 strict를 쓴다. cycle 행의 speed와 restart_speed에는 정지 시간이 섞여 있으므로 순항 속도로 사용하지 않는다.
- 실패 원인은 [직진](tables/straight_failures.csv), [예비 외란](tables/perturbation_failures.csv), [재출발](tables/restart_failures.csv) 및 각 원자료의 complete, geom, impact, whole_p95, lat_max, tilt_deg, tilt_max, reserve로 확인한다. 조기 종료된 시행의 이후 구간 속도·충격 미검출은 결측이다. 예비 stress 집계의 속도에는 조기 종료 전 구간도 섞일 수 있어 정량 결론은 독립 confirm 및 완주 시행을 사용했다.

## 동역학과 판정

로컬 Phase 1~3과 Part 6.3.1의 pathB_5000k PPO, 정규화, 60 cm V1의 MuJoCo 3.14.0 XML과 500 Hz 기존 구동 엔진을 사용했다. 정책은 50 Hz로 고정했다. 교체 시 양측 링크 질량, 관성 및 고정물 추정량, 모터별 디지털화된 N–T 곡선을 적용했다. 12 V 가정에서 전압에 따라 속도와 토크를 환산한 기존 추정 모델이다. 실측 토크·속도·유격·전류·온도 한계의 보증치가 아니다. 13축의 양의 기계출력과 효율 0.65, 정지전류·정지토크 비율과 무부하 전류로 고손실 전력을 근사했다. 팔·상체 전장과 배터리 변환 손실은 제외했다.

XC 고관절 기준 질량은 2.8000 / 2.9036 / 3.0127 kg이다. 11.024 V, 마찰 1, 구동 지연 2 ms, 초기 관절 오차 ±0.65°, 두 첫발을 기준으로 했다. 횡방향 CoM은 10 Hz 한 패킷 지연과 10 mm 표준편차의 잡음을 적용했다. IMU와 근접 보호는 실제보다 유리할 수 있다. 외란은 4.50초부터 0.10초간 첫발에 따라 반대 방향으로 작용한다. 28 ms는 구동 8 ms와 관측 20 ms의 조합이다.

- 계측은 출발 3초 후부터 세계 −Y 전진 속도를 계산한다. 접촉력은 500 Hz로 체중 5% 이상, 40 ms 이상 접촉만 세고 40 ms 미만의 간격을 합친다. 초기 접촉을 제외하고 착지 후 최대 30 ms의 발별 피크를 모아 P95를 구한다. 순항 및 출발 포함 모두 1.8 BW 이하, 순항 검출 건수는 시험 초 수 이상을 요구한다.
- 기존 낙상·비정상 종료 판정과 발 간극 ≥ −0.05 mm, 양발 접촉력 ≤ 0.1 N, 모델 ROM 초과 ≤ 2°, 횡방향 최대 이탈 ≤ 0.10 m, 기울기 RMS ≤ 12°, 최대 ≤ 20°를 적용했다. 제어 탐색 중 ROM은 50 Hz, trace 최종 직진은 500 Hz다. gap_mm은 엔진의 근접 지표로 CAD 전체 최단 거리가 아니다.
- 2 ms 단위 요구·전달 토크 차이가 0.00001 N·m를 초과한 비율을 축별로 구해 최댓값 ≤ 20%를 잠정 여유 기준으로 썼다. 음의 방향 토크 여유는 포화 요구가 발생했음을 뜻한다. 20%는 실물 연속 정격 기준이 아니다. 120초 통과도 열평형 증거가 아니다.
- 36초 시험은 6·16·26초에 1.35초 감속, 10·20·30초에 위상 [0, −π]로 출발한다. 정지 말기 1.98초 이동량 ≤ 30 mm, 완주·기하·전 구간 착지·이탈·기울기를 stop_ok로 판정한다. strict는 3.02~6초와 10초씩 뒤의 세 구간이 모두 0.39~0.41 m/s이고 각 최대축 포화 ≤ 20%여야 한다. 속도형의 strict 실패와 실제 낙상을 구분한다. 속도형은 21/30 완주, 19/30 stop_ok였다.
- 대표 9건은 저장된 CoM, 접촉력, 500 Hz 요구·전달 토크로 속도·착지·포화를 다시 계산했다. [검산표](tables/checks.csv)에서 평균 수직력 합은 0.9987~1.0004 BW다. 엔진 내부 전달 토크 차이는 0이었다. 힘과 모멘트는 관절 기준 합력과 합모멘트의 축 투영 및 수직 성분이다.

## 실험 설계

1. 35101에서 각 구성 8개 명령 배율 × 3개 주파수 × 첫발 2개를 시험했다. A·C는 Phase 3 속도형, B는 Phase 3의 2 ms 권고값, D는 Phase 2에서 시작했다. 시작점이 달라 모터 단독 효과의 완전 분리에는 한계가 있다.
2. A~D는 각각 CMA-ES 32세대 × 10개 × 2첫발, 6.5초로 640회씩 탐색했다. 35201~35207을 순환하고 질량을 교대했다. 명령·주파수·PD 배율·관절별 위상 보정 외에 고관절 요, 롤 2차 성분, 발목 롤, 롤 위치 피드백을 추가했다. 0.50 목표 오차와 착지·포화·자세 불이익을 동시에 줄였다. B에만 0.40 목표의 자세 탐색 640회를 추가했다. [손실함수](scripts/tune35.py)에서 과도한 축 포화와 충격에 미리 벌점을 준다.
3. 35301에서 10초 후보를 선정하고 354xx에서 후보별 18회로 확인했다. B 설정을 타 모터에도 전이했다. E는 전이 시험이다. 355xx 외란·장시간·목표 추종, 356xx 감속, 357xx 제어 변수 혼합 결과는 최종 설정 선택에 썼다. 358xx 이후에 신규 후보를 재탐색하지 않고, 추가 E·C 대조에서 이미 정한 설정을 같은 시드에도 적용했다. 361xx 별도 경계 확인을 병기했다.
4. 시드 수와 조건은 [시행 원장](tables/counts.csv)에 있다. 초기 자세 5개와 두 첫발, 질량 3개를 조합한 30회는 서로 다른 실물 30대에 해당하지 않는다. 관측기 오차와 외란도 제한된 분포다. 30/30으로 현장 성공 확률을 확정할 수 없다.

## 파일과 재실행

원래 로컬 프로젝트 최상위에 이 폴더와 기존 K210_040_Phase1, Phase2, Phase3 및 Part 6.2, 6.3.1, 6.4, p60scratch, p631scratch 환경이 있어야 한다. [기존 입력 지문](tables/inputs.csv)은 핵심 모델·정책·소스의 SHA-256이다. 이 폴더만으로 새 컴퓨터에 전체 시뮬레이터를 설치할 수는 없다. 실행 시 기존 결과에 덮어쓰므로 복제한 작업 폴더에서 실행한다. 명령 예시는 프로젝트 루트 PowerShell 기준이다.

```powershell
$py = '.\p4env\Scripts\python.exe'
$src = '.\K210_040_Phase3_5\scripts'
& $py -B "$src\model35.py" B A C D
& $py -B "$src\tune35.py" B Bn C D A
& $py -B "$src\validate35.py" B C D A E
foreach ($name in 'stress35','blend_control','matched','restart35','confirm35','boundary35','extension','select35','tables35','plots35') {
    & $py -B "$src\$name.py"
    if ($LASTEXITCODE) { throw $name }
}
foreach ($name in 'mesh35','motion35','fit35','regions','collisions') {
    & $py -B "$src\$name.py"
    if ($LASTEXITCODE) { throw $name }
}
& $py -B "$src\collisions.py" quarter
& .\p35temp\blender-4.5.3-windows-x64\blender.exe --background --factory-startup --threads 4 --python-exit-code 1 --python "$src\scene35.py"
& $py -B "$src\film35.py"
& $py -B "$src\verify35.py"
```

최종안만 다시 시험하려면 동봉한 configs를 유지하고 matched.py와 restart35.py부터 실행할 수 있다. recommended.json의 command 0.730574는 이미 배율을 반영한 내부 입력이다. 목표 속도를 다시 곱하지 않는다. 위상 1.5140 Hz, Kp·Kd 배율 0.9114·0.8665, 위치 보정 1.6462, 초기 명령 감축 8.68%다. 전체 36개 값과 순서는 configs/matched.json의 B_quarter 및 model35.py에 있다.

## 형상과 영상

[Inventor 자료](https://drive.google.com/drive/folders/1L5QmRVCdgmt1-Vu6UgZAm3vvYf7-FrLC)의 Component_Mapping 및 Joint_Axis_Mapping에서 연결 정보를 추려 cad_bindings.json에 담았다. 원본 STEP 700솔리드에서 출발해 모터 케이스와 출력측을 중심축 거리와 원래 부품 수로 분리하고 체결구는 링크별로 배정했다. 내부 상체 부품 일부는 높이와 링크 기준으로 묶었다. 시각화는 하우징 대체 배치와 색상 구분을 포함하며 출력물 형상은 바꾸지 않았다. 조립 확정본으로 사용할 수 없다.

영상과 Blender 장면은 같은 중립 형상과 부유 베이스 포함 22개 qpos에 순기구학을 적용했다. 프레임 변환은 현재 회전 × 중립 회전 전치, 평행이동은 현재 원점에서 회전한 중립 원점을 뺀 값이다. 포즈 평활화나 좌우 균형 보정 없이 50 Hz를 기록했다. Blender는 50 fps 상수 보간이며 1·1001·2001·3001·4001·5001 프레임에서 차례로 35401의 기준·자세·속도, 35801의 기준·25%·50%가 시작된다. 모두 대표 질량, 첫발 0이다. 파일 재개방 후 6,000프레임 중 13프레임 간격으로 17링크 행렬을 대조했다. MP4는 동일 데이터를 VTK로 2표본마다 렌더링해 25 fps, 1600×900, 24초로 인코딩했다. FFmpeg로 600프레임 전체 디코딩을 확인했다.

[참조 폴더](https://drive.google.com/drive/folders/1fhqkLkcOaN2hhUUZE44asvUHJSApAW4k) 목록은 확인했으나 K210_Walk.blend와 K210_Walk.mp4 원본 전송이 완료되지 않았다. 기존 장면 리그·재질을 재활용하지 못했고 영상 품질의 동등성은 미확인이다. 기존 Blender 장면 대신 새 장면을 만들었다. 동적 간섭의 전 자세 정밀 계산은 비용이 커서 전체 경계 상자와 선별 자세 표면 검사로 전환했다. [세 비교 궤적](data/collisions.csv)과 [권장 궤적](data/quarter_fit.csv)의 frames는 0부터 시작한다. B_*_forces.npz의 관절별 12열은 세계 좌표계 힘·관절점 모멘트·점·단위축 순서다. 정밀 계산용 임시 메시와 기타 고주파 중간 데이터는 공유에서 제외했다.

