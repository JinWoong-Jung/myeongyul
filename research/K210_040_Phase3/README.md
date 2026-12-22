# 명율이 K210 · Phase 3

**2026-12-12　|　60 cm V1　|　시뮬레이션 연구**

고관절 피치 두 곳을 **XC430-W240-T**로 바꾸고 무릎의 XM430-W210-T는 유지하는 안을 추천한다. 기존 대비 모터 비용은 226,600원, 고정물을 포함한 추정 질량은 17.2 g 증가한다. 세 모터를 동일 예산으로 탐색한 결과, 목표 속도와 잠정 포화 기준을 함께 통과한 가장 저렴한 구성이다.

- 11.024 V, 마찰계수 1.0, 구동 지연 2 ms, 횡위치 보정 10 Hz에서 20초 직진 30/30 통과. 평균 0.4007 m/s, 착지 P95 평균 1.607 BW, 최대 관절 포화율 평균 13.9%.
- 같은 조건에서 120초 직진 6/6 통과. 세 차례 정지·재출발을 포함한 36초 시험은 첫발 고정 15/15, 양쪽 첫발 허용 27/30 통과.
- 추가 지연, 저전압과 낮은 마찰에서는 실패가 남았다. 실측 위치 추정, 서보 응답, 전원과 열 검증이 필요하다. 현재 단계에서는 실제 구매와 실물 0.4 m/s 운용 승인을 보류한다.

[상세 보고서](Report.md) · [방법·한계·재현](Verification.md) · [보행 영상](gait.mp4) · [추천 제어 설정](configs/recommended.json) · [최종 조건별 표](tables/locked.csv) · [실패 목록](tables/failures.csv)

![최종 시험 결과](figures/00_final.png)

## 자료 안내

| 내용 | 파일 |
|---|---|
| 모터별 비교 | [그래프](figures/01_motors.png) · [전체 요약](tables/performance.csv) · [질량별 결과](tables/mass.csv) |
| 경로 및 정지 제어 | [비교 그래프](figures/02_control.png) · [이전 설정 강건성](figures/03_stress.png) · [위치 추정 시험](tables/location.csv) |
| 최종 평가 | [직진 원자료](data/locked.csv) · [양쪽 출발](tables/both_trials.csv) · [반복 보행 구간 재검산](tables/aligned_check.csv) · [감속 탐색](tables/derated.csv) |
| 제어와 검산 | [보정치](tables/parameters.csv) · [코드](scripts/) · [시행 수 및 시드](tables/counts.csv) · [기존 입력 해시](tables/inputs.csv) · [공유 파일 해시](manifest.csv) |
| 물리 기록 | [대표 및 반복 궤적](evidence/) · [초기 중복 대응표](tables/duplicates.csv) · [영상 미리보기](preview.jpg) |

탐색·선정·확인·실패를 포함한 분석 분모는 12,078회다. 초기 위상 고정으로 중복된 30행을 제외했다. Phase 2 대조 재생 12회는 별도다. 이 폴더에는 새 결과와 재현 코드만 담았다. 실행할 때는 원래 로컬 모델과 정책이 필요하다.
