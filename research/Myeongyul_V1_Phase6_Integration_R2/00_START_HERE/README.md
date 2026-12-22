# 명율이 V1 기술 기준 원본

[**I6-R2 변경 요약**](../R2_UPDATE.md) · [팀별 검토](../02_Team_Handoff/README.md) · [구매 전과 입고 후](../04_Project_Management/R2_Verification_Plan.md) · [원본 간 차이](../06_Research_Index/R2_Provenance.md)

대규모 사전 연구를 종료한다. 아래의 조건과 판단은 팀에서 독립적으로 확인하고 개선할 수 있는 출발점이다.

2026년 12월 17일 · SKKAI · Phase 6-Integration · 인수인계판 I6-R2

**첫 판단은 기준 설계 유지, 발목 체결·보호 회로·배선의 부분 수정이다.** 이 폴더는 책임자와 분야별 검토자가 같은 근거를 다시 계산하고 다음 자료에 인용하기 위한 원본이다. 물리 시험이나 구매·제작·동작 승인은 없다.

|목적|열 문서|찾는 정보|
|---|---|---|
|현재 판단|[14개 질문과 답](../FINAL_INTEGRATION_SUMMARY.md) · [핵심 요약](Executive_Summary.md)|유지·변경·보류와 미실행 범위|
|설계와 판본|[현재 상태](Current_Design_Status.md) · [통합 기준](../01_Integrated_Design/Design_Baseline.md) · [통합 검토](../01_Integrated_Design/System_Integration_Report.md)|설계 ID와 모델, 연구 간 충돌|
|주문 검토|[BOM](../01_Integrated_Design/Integrated_BOM.xlsx) · [집계 규칙](../01_Integrated_Design/BOM_Guide.md) · [상태표](../04_Project_Management/Purchase_Readiness_Register.csv)|부품별 다음 결정과 조건|
|담당 분야|[기술 원본 6개](../02_Team_Handoff/README.md) · [AI 공통 입력](../03_AI_Review/PROJECT_CONTEXT.md)|요구사항과 반증 방법|
|다음 회차|[검토 일정](../04_Project_Management/Review_Cadence.md) · [통합 20건](../04_Project_Management/Open_Issues.csv)|담당, 종료 기준, 영향 범위|
|계산 재검토|[M3 검산](../08_Dynamics_Integration/M3_Baseline_Reference.md) · [5-B.1](../08_Dynamics_Integration/Harness_Reconciliation.md) · [STEP](../07_CAD_Implementation_Handoff/STEP_Review_Results.md)|재집계와 신규 형상 검사|
|출처·그림|[연구 계보](../06_Research_Index/Research_Lineage.md) · [문제별 찾기](../06_Research_Index/Problem_Solution_Index.md) · [시각 자료](../05_Visual_Materials/Visual_Asset_Index.md)|근거의 원본 위치와 재사용 한계|
|검증|[패키지 점검](../QUALITY_CHECK.md) · [진행 기록](../PROGRESS.md)|이번에 한 일과 남은 일|

## 판본을 안전하게 인용하는 방법

설계 ID → 이슈 ID → 검토 과제 → 원본 행 또는 실행 ID 순서로 확인한다. 같은 모델명이라도 추정기와 입력 궤적·표본 범위가 다르면 분리한다. 수치 입력은 UTF-8 BOM CSV, 설명은 Markdown, 원본은 [Evidence](../06_Research_Index/Evidence), 추적은 [파일 원장](../06_Research_Index/Source_Version_Register.csv)이다. 표의 Evidence 하위 경로는 패키지 루트의 06_Research_Index/Evidence를 기준으로 한다.

전체 폴더를 같은 구조로 유지한다. 구 문서 내부의 기존 링크는 과거 전체 트리를 전제로 하는 경우가 있다. 새 색인과 로컬·Drive 위치를 먼저 사용한다. 과거 스크립트는 참고 사본이므로 원본 폴더에서 실행하지 않는다. 향후 Discord 안내와 Drive 공유는 책임자가 검토한 판본으로 진행한다.

## 폴더 이동 후 확인

배포 직후나 변경 전에 최상위 폴더에서 `python -B verify_package.py`를 실행하면 된다. [검사 코드](../verify_package.py)는 Python 3.10 이상 표준 라이브러리만 사용한다. 인터넷과 기존 연구 폴더에 연결하지 않고 [목록](../SHA256SUMS.txt)과 각 파일의 SHA-256, 출처 원장, 새 Markdown의 로컬 링크를 확인한다. PASS는 로컬 목록과의 일치를 뜻한다. 목록 자체의 출처 인증, 추가 파일 검사, 문서의 기술적 타당성 검증은 포함하지 않는다. 작업용 사본에서 표를 수정하면 Changed가 표시되므로 I6-R2 기준 사본을 별도로 보존한다.

공유 전 접근 권한을 확인한다. 근거 사본에는 기존 컴퓨터의 사용자 경로, 비공개 Drive 주소, 연구 코드와 정책 파일이 포함된다. 공개 배포 범위는 책임자가 결정한다.
