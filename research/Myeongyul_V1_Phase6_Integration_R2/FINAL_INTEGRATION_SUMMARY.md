# 명율이 V1 Phase 6-Integration · I6-R2

[**R1/R2 변경 요약**](R2_UPDATE.md) · [설계 상태](00_START_HERE/Current_Design_Status.md) · [이슈 대응표](04_Project_Management/B1_Issue_Crosswalk.csv) · [구매 전과 입고 후](04_Project_Management/R2_Verification_Plan.md)

사전 연구 종료. H2 v5 #eb004e32be는 검토 후보로 남긴다. 정상 JM34 접촉 해소와 복합 전압 미달을 분리해 판단한다.

2026년 12월 17일 · SKKAI · **부품 검토와 후속 설계의 공통 출발점**. 제작·주문·가동 승인 0건.

## 1. 현재 어디까지 왔는가

5-A.9 조립 좌표와 6-0 M3 명목 동역학을 분리해 고정했다. 원래 사용한 설계와 후속 제안을 연결하는 [기술 원본](00_START_HERE/README.md)이다. 최종 제작 질량과 현품 성능은 미확정이다.

## 2. 무엇을 유지하고 무엇을 바꿀까

N2 Balanced, PhoneBot 300 mm 다리, 고관절 HIP-H1, Knee A의 기본 축, 1축 F 팔, E-X, TTL 15축과 동결 PPO를 유지한다. [판정표](00_START_HERE/Current_Design_Status.md)에서 발목 단측 지지·Pitch 나사·PCB 및 독립 차단은 수정 대상으로 분리했다. ANK-D와 HAR-H2는 독립 후보다.

## 3. 가장 중요한 성과

M3 2,903.233 g과 COM [0.704, −9.102, 281.399] mm를 장부에서 재집계하고 MuJoCo의 중립 계산까지 확인했다. 기존 명목 시험에서 0.35 직진 15/16·반복 16/16, 0.40 직진 12/16·반복 9/16이다. 빠른 반복 시험은 모두 완주했고 7건은 최대 횡이탈 100 mm를 넘었다. [실행별 근거](08_Dynamics_Integration/Cycle40_Audit.csv)

## 4. 어떤 가정이 충돌했는가

[32개 대조 항목](01_Integrated_Design/Assumption_Conflict_Register.csv)에 PETG 출력 조건, P03 PETG/CFRP, P02 PE/PU, Knee A 베어링과 허리 지지, 혼·배선 중복, 알루미늄 공법, AV 형상과 전력·추정기 판본을 기록했다. 5-B.1 질량 적분 오류와 단자 귀속을 수정했다. H2 v5는 283.4 g 추정이며 M3 통합값은 미산정이다. [기준 확인](08_Dynamics_Integration/Harness_Reconciliation.md)

## 5. 첫 해결 문제

1. 발목 Pitch 나사 16개가 모델에서 4.05/4.50 mm 겹친다. 실제 규격과 물림을 개별 확인한다.
2. A와 D 양쪽에서 기존 LO_06/13 배선의 약 0.241 mm 내부점을 찾았다. 후방 지지의 하중 분담, 신발·케이블과 공차를 함께 검토한다.
3. 스탠드오프 물리 충돌 해소 후 남은 PCB-R 부품 점유, UP_03·무릎 리드와 SV_13 접근을 검토한다.
4. H2 v5 복합 9.99977 V는 프로젝트 하한에 미달한다. [정밀값 대조](08_Dynamics_Integration/B1_R2_Voltage_Check.csv)와 [포트·기구 검토](07_CAD_Implementation_Handoff/Harness_CAD_Addendum.md)를 함께 확인한다.

[STEP 결과](07_CAD_Implementation_Handoff/STEP_Review_Results.md) · [5-B.1 추가 검사](07_CAD_Implementation_Handoff/Harness_CAD_Addendum.md)

## 6. 각 분야의 다음 판단

[분야별 기술 원본](02_Team_Handoff/README.md)에서 기계는 체결과 재질·슬라이서, 전장은 보호와 하네스, 제어는 정렬·횡이탈과 동기 하중, 음성은 요구·광학·AEC·연산, 디자인은 복원·가봉·정비를 검토한다. 종이비행기는 별도 확장 경계만 남긴다.

## 7. 주문 전 결정

[20건의 선행 과제](04_Project_Management/Pre_Purchase_Task_Register.csv)에서 해당 부품의 정확한 SKU, 동봉·최종 수량, 치수·가공법, 전압·열·보호, 회로 변경과 조립 인터페이스, 가격·납기·반품을 확인한다. 18~22일 독립 검토와 상호 확인, 23일 수정 검토, 24일 전후 준비된 품목만 책임자 판단을 제안한다.

## 8. 입고 후 검증

[입고 후 과제](04_Project_Management/Post_Delivery_Task_Register.csv)는 질량·COM·조립 공차·복원력·내구성 실측, 전류·온도·전압 과도, 센서 보정과 무송신 기록부터 시작한다. 승인된 시험 범위 안에서 단축과 다축, 저속과 정지·재출발 순으로 검토하고 실측으로 모델을 갱신한다.

## 9. 먼저 구매 검토할 부품

[293행 BOM](01_Integrated_Design/Integrated_BOM.xlsx)의 B141~144 네 모터와 B147 U2D2가 우선 대조 5행이다. E24 Pi Active Cooler는 Pi 판본·동봉·고정·FAN·공간·견적 조건부다. 신규 발주 수량과 가격은 미확정이다. [조달 상태와 조건](04_Project_Management/Purchase_Readiness_Register.csv)

## 10. 무엇을 보류할까

설계 변경 157행, 안전 검토 22행, 목업 한정 25행, 별도 주문 제외 83행이다. 발목 본가공, 미정 나사·베어링, 배터리·변환기·퓨즈·차단부·PCB, 신규 하네스·미확정 AV·본봉제는 각 조건을 닫기 전 보류한다. 행 수는 구매 수량과 구분한다. [집계법](01_Integrated_Design/BOM_Guide.md)

## 11. Inventor 담당자에게 넘길 일

[IC01~08](07_CAD_Implementation_Handoff/Inventor_Change_Requests.md)에 발생·좌표·선후 관계와 반환 증빙을 적었다. 원본 파생 분기에서만 실제 구속·지그·위험 자세와 정비 스윕을 확인한다. 전체 D판 구조해석도 남아 있다.

## 12. 기존 연구를 어떻게 찾을까

[문제별 색인](06_Research_Index/Problem_Solution_Index.md)에서 시작해 [연구 계보](06_Research_Index/Research_Lineage.md), [원본 및 해시](06_Research_Index/Source_Version_Register.csv), [그림·수치·코드](05_Visual_Materials/Visual_Asset_Index.md)를 따라간다. 다음 자료에 모델·실험 ID와 조건을 같이 옮긴다.

## 13. 무엇이 아직 부족한가

H2 동적 선별과 위험 자세 8개를 대조했다. 실물 고정, 양의 Roll, 발목과 무릎 루프, 기판과 착의, M3 분할은 미결이다. 확정 도면, 음성팀 요구서, 실제 재고와 견적도 별도 확인한다.

## 14. 산출물 위치

[00 시작](00_START_HERE/README.md) · [01 통합 판단](01_Integrated_Design/System_Integration_Report.md) · [02 분야별 근거](02_Team_Handoff/README.md) · [03 AI 검토](03_AI_Review/PROJECT_CONTEXT.md) · [04 일정과 결정](04_Project_Management/Review_Cadence.md) · [05 시각 자료](05_Visual_Materials/Visual_Asset_Index.md) · [06 근거](06_Research_Index/Source_References.md) · [07 CAD](07_CAD_Implementation_Handoff/Critical_CAD_Checks.md) · [08 동역학](08_Dynamics_Integration/Integrated_Model_Status.md)

[검증 결과](QUALITY_CHECK.md) · [진행 기록](PROGRESS.md). 로컬에만 저장했다. 주문, 압축 묶음, 외부 업로드와 공유 게시를 수행하지 않았다.
