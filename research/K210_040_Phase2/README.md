# 명율이 K210 보행 최적화 · Phase 2

**0.400 m/s의 반복 운용은 아직 입증되지 않았다.** 60 cm V1에서 기존 모터 XL430을 유지하면 0.364 m/s, 고관절 피치를 양쪽 모두 XM430-W350으로 바꾸면 0.382 m/s를 20초 시험에서 반복했다. 두 조합 모두 30회 전부 완주했고 양발 간섭과 착지 P95 초과가 없었다. 속도 기준을 0.36~0.44 m/s로 둔 결과다. 실물 구매나 제작 변경은 보류하고 A와 C의 지연·전원·운동 여유를 다음 단계에서 비교할 것을 권한다.

[연구 보고서](Report.md) · [검증 근거와 재현 방법](Verification.md) · [보정 전후 영상 24초](gait.mp4) · [주 평가 비교표](data/summary.csv) · [선정한 보정 계수](data/selected.csv)

![비교 그래프](figures/01_comparison.png)

## 자료 찾기

- [위상별 관절 움직임](figures/02_phase.png) · [모터와 제어 설정 교차 시험](figures/03_crossover.png) · [영상 미리보기](preview.jpg)
- [질량별 성능](data/mass_summary.csv) · [관절 부하와 여유](data/joints_means.csv) · [위상별 평균](data/phase_means.csv) · [착지 사건 분석](data/landing_associations.csv)
- [후보 검증](data/shortlist.csv) · [제어 항목별 민감도](data/sensitivity.csv) · [추가 속도·교차 시험](data/boundary_summary.csv) · [주 평가 미통과 사유](data/failures.csv)
- [A 원자료](data/test_A.csv) · [B 원자료](data/test_B.csv) · [C 원자료](data/test_C.csv) · [D 원자료](data/test_D.csv) · [추가 시드 원자료](data/boundary.csv)
- [코드](scripts/) · [고정 설정](configs/) · [대표 궤적 8개](evidence/) · [기존 입력 해시](input_sha256.csv) · [공유 파일 목록 및 해시](manifest.csv)

## 검산 결과와 해석 범위

본 연구 4,496회와 비교 기준 재생 6회를 구분했다. 조기 종료는 1차 탐색 405회, 2차 357회, 후보 검증 15회, 주 평가 30회, 민감도 37회, 추가 시험 87회였다. 각 단계의 목적과 시간이 달라 하나의 통과율로 합산하지 않았다. 탐색 중 실패한 설정도 data의 search, refine, validation, ablation 및 boundary에 남겼다.

주 평가 240회의 13축 기록 3,120행과 완주 210회의 착지 10,980건을 확인했다. 정상 구간의 평균 양발 수직반력 합은 0.99920~1.00057 BW였다. 토크 제한 후 계산값과 전달값의 최대 차이는 0 N·m였다. 착지 사건으로 시행별 P95를 다시 계산해 대조했다. 실물의 접촉 특성이나 전원 여유는 이 검산으로 보장되지 않는다.

기존 고속 CMA-ES 보정 계수 21개는 확보하지 못했다. 기존 Phase 1 물리 환경에서 PPO를 동결하고 새 계수 22개를 탐색했다. A/B/C/D는 양측 고관절 피치 XL430-W250 / XC430-W240 / XM430-W350 / XM430-W210이다. 영상의 골반 연결선은 관절 위치를 표시한 도식이며 실물 부품 형상은 아니다. 이 폴더에는 새 결과와 재현 코드만 포함했다. 원본 환경·정책·모델은 기존 로컬 연구 자료에서 불러온다.
