# 명율이 V1 · Phase 6-Integration 최종 갱신

**I6-R2　2026년 12월 17일　SKKAI**  
대규모 사전 설계 연구를 종료하고 팀 공동 개발과 독립 검증으로 전환한다. **H2 v5 #eb004e32be는 우선 검토 후보**로 남긴다. 정상 보행 모델의 JM34 접촉은 해소됐다. 복합 전압과 실제 고정 상태는 여전히 검증이 필요하다.

[시스템 상태](00_START_HERE/Current_Design_Status.md) · [팀별 검토](02_Team_Handoff/README.md) · [구매 전과 입고 후](04_Project_Management/R2_Verification_Plan.md) · [시각 자료](05_Visual_Materials/B1_R2_Visual_Index.md) · [출처 대조](06_Research_Index/R2_Provenance.md)

## 이번에 달라진 판단

| 항목 | 5-B.1 R1 · H2 v4 | 5-B.1 R2 · H2 v5 | 해석 |
|---|---|---|---|
| 경로 | #9339179f62 | #eb004e32be | 좌우 JM34만 국부 수정. 접속점, H0 및 H1 유지 |
| 정상 JM34 | 최소 −0.422 mm, 좌우 접촉 합 1,780 | 좌 +2.066 / 우 +2.013 mm, 접촉 0 | 고정 강체 가정. 측당 두 지점의 지지와 굽힘 확인 |
| Inventor JM34 | C35 584번 0.5602 mm³, D40f 606번 0.1439 mm³ | 기존 7개와 추가 1개 자세에서 물리 간섭 0 | 다른 경로의 발목 케이스 접촉은 남음 |
| 고관절 Roll 단일 스윕 | 양측 −7.5~0° | 좌 −30~0°, 우 −32.5~0° | 양의 한계 0°와 정상 사용각 차이 미결 |
| 무릎 복합 최저 전압 | 10.00041 V | **9.99977 V** | 실패 제외. 10.0 V 하한보다 약 0.23 mV 낮고 목표 10.1 V에도 미달 |
| 하네스 추정 질량 | 283.2 g | **283.4 g** | H0 대비 +28.74 g, 다리 가동부 −0.14 g |
| JM34 정지 굽힘 반경 | 좌 5.72 / 우 5.88 mm | 좌 5.35 / 우 5.57 mm | 반경 감소. 실제 선재 규격과 목업 확인 필요 |

**전압은 정밀값을 사용한다.** 전기 재계산 요약의 반올림값 10.0 V와 PASS는 정밀 계산과 상충한다. 실패 기록 포함 최저도 9.97749 V로 미달한다. [판정 대조](08_Dynamics_Integration/B1_R2_Voltage_Check.csv) · [접촉 집계](07_CAD_Implementation_Handoff/R2_JM34_By_Class.csv) · [위험 자세](07_CAD_Implementation_Handoff/R2_Risk_Poses.csv)

## 이전 통합 검토에서 해결한 것

- R1에서 케이블 끝점의 적분 가중치를 절단 질량으로 정규화했다. 52구간 잔차는 모두 0 g이다. H1/H2의 무릎 부하 단자 각 2 g은 전기 사슬 끝의 thigh로 옮겼다.
- v3 표와 v4 형상 혼용을 R1에서 정리했다. 현재 경로표·무릎 절단 길이·관성 자료는 v5 기준이다. [경로별 근거](08_Dynamics_Integration/Route_Revision_Audit.md)
- 퓨즈 예약 중심을 (4, 33.6, 412) mm로 옮겨 기존 스탠드오프와 접근선 간섭을 해소했다. PCB-R 부품 자리, 배터리 인출, 비상정지 정비 공간은 남았다. [기구별 검토](07_CAD_Implementation_Handoff/Harness_CAD_Addendum.md)

## 팀이 이어받는 판단

기존 20개 통합 ID를 유지했다. 5-B.1 기록 33개 중 미결 20개는 기존 7개 이슈에 연결했고, 해결 5개와 참고 8개도 보존했다. I02의 D 간격 참고까지 포함해 통합 이슈 8개가 갱신됐다. [전체 대응표](04_Project_Management/B1_Issue_Crosswalk.csv)에서 문제별 원인, 검증, 결과, 한계, 검토 분야와 완료 조건을 확인할 수 있다.

5-A.9 전신 CAD와 기존 배선 포함 M3 명목 모델 2,903.233 g을 유지한다. H2와 ANK-D는 각각 독립 후보다. M3의 17경로 121.576 g이 이미 대응하므로 새 하네스를 가산하거나 관성 조각을 자동 적용하지 않았다. [최신 링크별 질량·COM·관성](08_Dynamics_Integration/B1_R2_Link_Properties.csv)과 [적용 전 확인 조건](08_Dynamics_Integration/Link_Inertia_Update_Requirements.md)을 함께 본다.

제작 모델의 결합, 구매와 발주, 가공·통전, 신규 시뮬레이션, 학습, 실물 안전성 판정은 수행하지 않았다. 이전 일정은 검토 제안으로만 남긴다. [기존 통합 요약의 갱신판](FINAL_INTEGRATION_SUMMARY.md) · [검증 범위](QUALITY_CHECK.md) · [파일 변경 이력](R2_Change_Inventory.csv)
