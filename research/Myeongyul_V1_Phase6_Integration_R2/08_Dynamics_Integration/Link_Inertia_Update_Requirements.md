# 부품 변경을 링크에 귀속하는 규칙

## I6-R2 · 적용 전 대조 자료

[51행 링크 원장](B1_R2_Link_Properties.csv)은 H0/H1/H2 각 17개 링크의 질량, COM, 중심 관성 6성분과 증감을 담았다. [단위 안내](../06_Research_Index/Evidence/B1_R2/MuJoCo_Handoff/README.md)와 [v5 XML 조각](../06_Research_Index/Evidence/B1_R2/MuJoCo_Handoff/inertial_H2_R2.xml)은 kg, m, kg·m²이며 원표는 g, mm, g·mm²다. Inventor 중립 월드 축 기준의 각 링크 COM 관성이다. link는 라벨이므로 조각을 MJCF에 그대로 붙일 수 없다.

| H2 v5 링크 | 질량 변화 g | COM y 변화 mm | 대각 관성 최대 변화 % |
|---|---:|---:|---:|
| pelvis | 14.695 | -0.216 | 11.23 |
| torso | 14.185 | -0.07 | 0.88 |
| l_hip_roll | 5.063 | -0.554 | 9.48 |
| l_thigh | -5.089 | 1.181 | 8.39 |
| l_ankle | -0.024 | -0.005 | 0.08 |
| r_hip_roll | 5.05 | -0.53 | 9.35 |
| r_thigh | -5.114 | 1.189 | 8.47 |
| r_ankle | -0.024 | -0.005 | 0.08 |

변화 기준은 5-A.8이다. R1의 H2 v4와 비교하면 hip_roll의 좌우 질량 증감이 +4.946/+4.940 g에서 +5.063/+5.050 g으로 바뀌었다. 두 발목도 각각 −0.024 g이므로 요약 문서의 ‘나머지 0’으로 대체하지 않는다. 배선 전용 분배표는 −0.025 g을 표시한다. 링크 모델을 인용할 때는 COM·관성 원장을 쓴다.

M3에서 유지·철거되는 선, 단자와 고정점 ID를 H0에 먼저 대응한다. 기준을 맞춘 뒤에만 후보와 H0의 차이를 별도 분기에서 검토한다. 각 질량의 1차 모멘트와 공통 원점 관성을 변환한 후 차분하고 새 COM으로 평행축 이동한다. 서로 다른 중심에 대한 관성 텐서의 직접 차감은 피한다. 적용·자동 갱신은 수행하지 않았다.

## 공통 계산 순서

기계·전장·디자인 담당자가 [입력 서식](Link_Change_Input.csv)을 제출하고 제어팀이 중립계 좌표와 관성 부호를 독립적으로 확인한다. 원래 장부와 후보 장부를 전후 두 개의 완전한 집합으로 각각 계산한다.

1. 각 기존 발생과 재료·고정점을 지정한다. 제거는 REMOVE, 추가는 ADD로 쓰고 질량 자체는 양수로 쓴다. 교체·귀속 변경은 양쪽 행을 쌍으로 남긴다. 가동선은 절단표 ID, 길이, 선밀도, 단자, 클립, 양 끝 링크를 적고 분할합을 한 번만 산입한다. 기준이 없는 변경값은 공란이다.
2. 원점은 링크 기준점, 자세 R은 부품계에서 링크계로의 회전이다. cᵢ는 부품 중심을 링크계로 변환한 위치다. 중심 관성 Jᵢ는 부품계의 대칭 텐서로 xx yy zz xy xz yz 순이다. CAD의 관성곱 표기와 실제 행렬 비대각 부호를 확인한다. 주관성만 주면 축 회전도 필요하다.
3. 총질량 M = Σmᵢ, 링크 중심 c = Σmᵢcᵢ/M. dᵢ = cᵢ − c, 중심 텐서 Jc = Σ[RᵢJᵢRᵢᵀ + mᵢ((dᵢᵀdᵢ)I − dᵢdᵢᵀ)]. I는 3차 단위행렬이다. 전후 Jc를 각각 산출한다. 각 항목의 중심 관성을 그대로 더하면 평행축 항이 누락된다.
4. CAD g·mm² → SI kg·m²는 ×10⁻⁹, g → kg와 mm → m는 ×10⁻³. 대칭·양의 주관성·삼각 부등식, 회전 직교성, 질량 합계, 중립 및 전 구속 자세 FK를 확인한다. 실측 질량만 있는 경우 중심·회전 불확실성을 별도 열에 둔다.
5. 새 분기에 XML과 추정기 JSON을 함께 만들고 SHA-256을 다시 발행한다. 동일 시드·선행 위상으로 0.20·0.35·0.40, 정지·재출발, 단건 추론, 지연 및 영점 감도를 대조한다. 전장·기계팀에 동일 시각 토크와 접촉력을 돌려준다.

[M3/Source/geometry.py](../06_Research_Index/Evidence/M3/Source/geometry.py) · [M3/Source/ledger.py](../06_Research_Index/Evidence/M3/Source/ledger.py) · [M3/Source/build.py](../06_Research_Index/Evidence/M3/Source/build.py) · [D6/Source/m3_delta.py](../06_Research_Index/Evidence/D6/Source/m3_delta.py) · [M3/Checks/Cable_Assignment.csv](../06_Research_Index/Evidence/M3/Checks/Cable_Assignment.csv) · [BOM별 구성](../01_Integrated_Design/BOM_M3_Crosswalk.csv)
