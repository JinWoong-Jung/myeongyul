# Phase 6-0 진행 기록 · 2026-12-16

- 지정 Drive 폴더 및 문서 확인. Inventor 5-A.9, 5-A.8 질량 장부와 MuJoCo 조각, 5-A.7 부품 메시를 확보했다. 5-B.1 변경은 확인된 자료 범위에 한해 분리한다.
- Phase 6-A 모델과 추정·제어 코드를 새 폴더에 복제했다. 원본 모델 및 학습·정규화 자료는 읽기 전용으로 대조한다.
- 실물 계량·송신·제작·구매·업로드를 수행하지 않는다. 개별 사건의 원본은 Logs에 구분한다.

## 실행 순서와 확인 내용

| 단계 | 완료한 작업 | 검사 근거 |
|---|---|---|
| 자료 대조 | 요청 경로 13개를 추적했다. 문서·원파일 49건과 최상위 조립체를 별도 보존했다. 6-A 문서 3건의 본문과 원본 X·W가 일치했다. | [자료 대조](Checks/Drive_Readback.csv) · [상위 조립체](Checks/Native_Parent.csv) |
| 기존 결과 재현 | pathB_5000k의 Actor와 정규화 텐서 11개를 비교했다. 동반 실행 376건 중 F3 76건의 이전 시계열 18개씩이 모두 일치했다. | [정책](Checks/Actor_Tensors.csv) · [재현](Checks/Phase6A_Reproduction.csv) |
| 물성 구성 | 부품 624행을 정리하고 PETG 75개의 출력 조건을 복셀 적분했다. M0~M5의 10개 후보와 추가 53개를 만들었다. | [판본](Model_Version_Register.csv) · [물성 검산](Checks/Moment_Closure.csv) |
| 기구학 | 15축과 구동 기록 48건, 독립 자세 142개를 대조했다. O-19는 네 자세군의 정적 스캔과 보행 24건을 확인했다. | [관절](Joint_Kinematics_Audit.csv) · [O-19](Checks/O19_Walking.csv) |
| 동역학 | 예비 8건 이후 양 위상·속도별 시험을 확대했다. 600건을 주시험으로 고정했다. 나머지 대조·반복·하중을 포함해 1,994개 고유 실행 ID를 등록했다. | [원장](Experiment_Register.csv) · [판정](Walking_Comparison.csv) |
| 하중 인계 | 500 Hz 8건을 저장하고 6-D의 원본 수신 표에서 8개 SHA-256을 대조했다. 같은 M3 조건의 재실행 4건은 자세열 차이 0이었다. | [시계열](Load_Handoff/Index.csv) · [반력과 충격량](Load_Handoff/Validation.csv) |
| 수치 민감도 | 하중과 주시험에서 동일 시드 결과가 갈린 이유를 추론 크기 대조 4건으로 분리했다. 추가 단건 추론 64건을 별도 집계했다. | [2행·30행 추론](Checks/Replay/Width.csv) · [단건 판정](Checks/Single/Pairs.csv) |
| 시각화 | 실행 자료에서 그래프 6장과 후면 보행 영상 2개를 생성했다. 디코딩으로 각각 900프레임과 301프레임을 확인했다. | [그림 모음](Checks/Figure_Index.png) · [영상](Checks/Videos.csv) |
| 재생성 | 새 폴더에서 기존 복셀 결과로 모델을 만들고 XML 해시 63/63 일치를 확인했다. | [재생성 검사](Checks/Regeneration.csv) |

## 검사 중 수정 내역

- 하중 교차 검사는 초기의 4건 부분표를 6-D에서 직접 읽은 [8건 원본 수신표](../Phase6D_Structural_Reliability/Checks/direct.csv)로 바로잡고 이름과 해시를 동시에 비교했다.
- 영상에서 이전 시간축을 그리던 중복 렌더링을 제거하고 두 영상을 재생성했다.
- 임시 복사 시 컴파일 산출물 제외 패턴이 CAD 메시 OBJ에도 적용되는 것을 확인했다. Source에만 제외 규칙을 적용한 후 XML 재생성에 성공했다.
- 별도 6-D 실행이 쓴 궤적 4개는 소유권을 유지하고 [제외 목록](Checks/External_Traces.csv)에 기록했다. 6-D의 보강 후보와 6-C의 배선 대안을 구분했다.

## 확인하지 못한 항목

상위 IAM을 확보한 뒤 연결된 모든 IPT·IAM의 네이티브 구속과 질량 속성을 다시 계산하지 못했다. 대용량 STEP을 내려받지 못했다. 5-B.1 확정 자료와 실물 계량값도 확인되지 않았다. M5는 6-C 기반 가상 비교다. [미해결 항목](Open_Issues.md)과 [최종 검사표](Checks/QA.csv)에 후속 판단의 근거를 정리했다.
