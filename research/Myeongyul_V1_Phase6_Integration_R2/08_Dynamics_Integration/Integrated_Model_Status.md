# 분기 결합 판단

**I6-R2 · 2026-12-17**  H2 v5 #eb004e32be는 우선 검토 후보다. 정상 보행 모델에서 JM34 접촉은 0이고 복합 전압 9.99977 V는 미달이다. M3은 기존 배선을 유지한다. [최신 변경 요약](../R2_UPDATE.md) · [검토 항목](../04_Project_Management/R2_Verification_Plan.md)

**M3 동결, 다음 통합 모델 생성 보류.** [장부](Mass_Delta_Register.csv)의 TOTAL·WHOLE은 확인용 합계다. M5와 M3D는 독립 대조다.

- M2 → M3는 3,117.111 → 2,903.233 g이다. PETG 75개는 고체 약 777.56 g에서 명목 563.67 g으로 바뀌었다. 계산 격자 0.2 mm, 벽 1.2 mm, 캡 0.8 mm, 충전 30%다. 6-D의 0.2 mm 적층과 4~6벽·40~70% 조합은 부위별 검토 후보로 둔다. M4 2,522.244~3,383.802 g은 가정 시나리오의 양끝이다. 확률 구간은 정의되지 않았다. [M3/Checks/Print_0.2.csv](../06_Research_Index/Evidence/M3/Checks/Print_0.2.csv) · [M3/Material_Assumptions.csv](../06_Research_Index/Evidence/M3/Material_Assumptions.csv) · [D6/Material_Properties.csv](../06_Research_Index/Evidence/D6/Material_Properties.csv)
- ANK-D는 M3의 좌우 ankle 약 +10.220 g씩, foot +2.170 g씩이다. 가상 M3D 2,928.013 g은 후판·회전판·핀·부시 계산만 반영했다. 시임·유지구·실제 마찰·새 나사는 미결이다. 61003 양 위상에서 0.35는 전후 2/2, 0.40은 1/2다. 분담 전 최대 굽힘은 각각 4.414→4.917, 4.704→5.005 N·m다. 네 조건의 대조만으로 구조와 보행을 승인할 수 없다. [D6/Calculations/M3D.csv](../06_Research_Index/Evidence/D6/Calculations/M3D.csv) · [D6/Mass_Delta_By_Link.csv](../06_Research_Index/Evidence/D6/Mass_Delta_By_Link.csv)
- M3 케이블 67분할 중 18개 구간 약 25.044 g의 링크 이동은 총질량 불변이다. 6-C D−A의 전력선 차이 31.49 g에 대응 기준 2.446 g을 보정한 M5_pair는 신규 46.25 − 제거 LO_05/12 12.314 = +33.936 g이다. 부속 가정 M5_access는 +52.336 g이다. [M3/Checks/Harness_D_Delta.csv](../06_Research_Index/Evidence/M3/Checks/Harness_D_Delta.csv) · [M3/Phase5B1_Handoff.md](../06_Research_Index/Evidence/M3/Phase5B1_Handoff.md)
- [5-B.1 최초 전달표](Harness_Provisional.csv)는 이력이다. [수정 결과](Harness_Reconciliation.md)에서 H2 v5는 H0 대비 +28.74 g, 다리 −0.14 g이다. [링크 원장](B1_R2_Link_Properties.csv)은 5-A.8 기준이며 M3 증감란은 공란으로 유지한다.
- 다음 통합 조건은 I01~12 중 해당 변경의 전후 도면, 링크 장부, 전기 조건 및 고정점, 가동 간섭 보고와 검토자의 동의다. 누락된 센서 및 보호 소자는 미산정으로 둔다. [변경 입력](Link_Inertia_Update_Requirements.md)과 [남은 검사](../07_CAD_Implementation_Handoff/Unverified_Geometry.md)를 함께 갱신한다.

## I12 · 경로 판본과 단자 질량

[R2 경로와 단자 대조](Route_Revision_Audit.md)에서 H2 v5와 무릎 단자 귀속 수정 내역을 확인한다. I12에는 클립 고정·굽힘·관절 한계가 남는다. I09는 복합 9.99977 V 미달, I18은 M3 분할 대조를 추적한다.
