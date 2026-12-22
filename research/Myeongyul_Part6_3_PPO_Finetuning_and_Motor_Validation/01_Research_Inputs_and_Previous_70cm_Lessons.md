# 연구 입력과 기존 70 cm 보행 연구에서 가져온 기준

## 현재 기체의 기준

60 cm PhoneBot Rev1 하체의 축·앵커·골반 폭·링크 길이와 정책 인터페이스를 고정했다. 상체는 BX-L 몸통, SPLIT_C 머리, HP60C, 외피 200–300 g, 4S 2200 mAh를 포함한다. 최소·대표·최대 상체 질량은 1,393.64 / 1,497.28 / 1,606.36 g이다. 대표 상체 CoM은 설계 좌표 (1.16, 3.69, 389.84) mm, 주어진 좌표축에 대한 관성 대각 성분은 (0.012981, 0.011861, 0.008991) kg·m²이다. 시뮬레이션에는 비대각 성분과 모터 교체 질량까지 반영했다. [원본 질량 입력](models/p62_inputs/evidence/mass_input/data) · [전신 질량·CoM·관성 9조건](evidence/full_mass_inertia.csv)

Part 5.4–5.5 통합 원장, Part 6.0–6.1 정책 재현, Part 6.2 모터 곡선·자세 보정·전원 및 비용 원장을 선행 자료로 사용했다. Part 6.2의 이전 모델과 이번에 사용한 스냅샷의 관계는 원본 SHA 대조표와 입력 폴더에서 추적할 수 있다. [선행 파일 대조](evidence/previous_manifest_check.csv) · [보관한 Part 6.2 입력](models/p62_inputs) · [Part 6.2 원본 폴더](https://drive.google.com/drive/folders/1GdgEipv9AH9gJB06hzK21JwP2vVp48uw)

## 이전 연구에서 확인한 변화

70 cm의 보행 최적화 코드는 MuJoCo 접촉 및 PyTorch PPO 학습기를 사용했다. ft02/ft03 자료에서는 물리적으로 구동 가능한 목표각만 조절하고 외부 지지력은 주지 않았다. ft01에서 명령 0.10에 실제 0.053 m/s였던 V2가 ft03 2M에서 0.105 m/s를 냈다. 같은 비교에서 정지 시 최소 밑창 간격이 2.5→18.0 mm, 무릎 최장 포화가 42→54 ms였다. 속도·간섭 개선이 반복 부하까지 함께 개선하지는 않았다. [ft02/ft03 원본](https://drive.google.com/open?id=1hLUQeTBFIPN1OE97YzyzLirKVdTaQLzh) · [기존 학습 준비 문서](https://drive.google.com/open?id=1jJW3qLxmzTOkZgnv1uwpHLbvTLDadQfM)

70 cm 후속 자세 학습에서는 보상용 무릎 18°, 착지 시 30° 초과, 접지 중 18° 초과에 가중치를 분리했고 일부 run은 Hip Pitch와 Hip Roll 포화 가중치를 추가했다. action 기준 home은 보상 자세와 따로 유지했다. 당시에는 상체 질량 뱅크, 하체 질량 1.00–1.08배, 서보 토크 0.75–1.00배, 속도 0.90–1.00배, Kp 0.70–1.30배를 썼다. 60 cm에서는 실제 확보한 세 질량과 더 좁은 초기 구동 편차부터 시작했다. [자세 최적화 원본 코드](https://drive.google.com/open?id=1HQiWGNQSNUuP5Titlr4KIC6Rd2xDmTvM) · [기존 모터 연구 결론](https://drive.google.com/open?id=12rgcRDsdu70bbJuWkQPxQKlCpN7_14qW) · [기존 CAD·모델 검증](https://drive.google.com/open?id=1BVCXkxJ2A8x-BhOH_wxlgLBEvrw2cSIZ)

| 70 cm 자료 | 확인한 사항 | 이번 적용 |
|---|---|---|
| RL_PREP, ft01·ft02·ft03·ft03b | 팀 PPO 배치 시뮬레이션, 512환경, rollout 20, 50 Hz 제어와 2 ms 물리. 로그 마지막 누계와 실행시간을 재계산 | 실행시간 비교 단위를 환경 transition으로 통일. 현재 CPU 환경의 실측 처리율 사용 |
| 보행 타당성·자세/속도 최적화, m_hp210_kl | 무릎 굴곡·신전 집중과 Hip Roll 부하, 속도 보상 및 질량·모터 가정에 따른 병목 이동 | 좌우별 요구 토크와 전달 토크를 분리하고 착지 후 120 ms에서 재신전을 따로 비교 |
| Functional CAD V1·V2, V1_B·V2_FT | 조립 상태가 바뀌면 사용 가능한 관절 범위와 착지 자세도 달라짐. 학습 스텝 증가와 품질 향상이 일치하지 않음 | 원본 정책과 중간 정책 포함. 60 cm Rev1의 발 충돌과 결합 자세를 해당 CAD로 확인 |
| A+ V2 통합 검증·독립 교차검증 | 몸통 국소 진행 속도와 세계 좌표 전진 순변위, 순간 접촉과 하중 지지가 다름 | 고정 세계축 전신 CoM 3–20초, 5%·20% 체중 접촉, 30 ms 착지 피크, 보폭별 미끄러짐·흔들림을 분리 |

ft01은 19,384,320회/75.0분, ft02는 8,007,680회/35.3분, ft03은 8,007,680회/43.2분, ft03b는 4,003,840회/22.8분이었다. ft03의 2M·4M 중간 비교, 자세·속도의 단계별 2M 재시작, V2_FT@1M은 중간 정책을 남겨야 하는 근거다. 70 cm 연구의 세부 라이브러리 빌드 또는 모터·접촉 모델이 현재 환경과 같다고 가정하지 않았다. [훈련별 원본 로그 링크와 계산](evidence/70cm_training_runs.csv) · [기존 학습 준비 자료](https://drive.google.com/open?id=1jI5nN6wSmFQFSiixutPO94m3L4Dkpm0D)

공식 20행 표에서 V2_FT_1M의 전진 속도는 **0.1803 m/s**이다. 이전 요약의 0.1972 m/s는 이번 비교 기준에서 제외했다. 전신 질량 4.4024 kg, 위상 165.08°, 양발 지지 2.98%, 충격 P95 2.97 BW, 골반 roll 보폭 내 변화 15.39°, 미끄러짐 1.81% stride, 골반 상하 변화 8.66 mm가 해당 기체의 비교점이다. 실제 속도와 기구가 달라 60 cm 결과와의 차이를 모터 교체 또는 학습의 단독 효과로 해석할 수 없다. [평가 기준 사본](evidence/15a_Gait_Evaluation_Standard.md) · [공식 평가 원장](evidence/15_Gait_Quality_Metrics.csv) · [70 cm 연구 보관소](https://drive.google.com/drive/folders/1oZJfKSia2XbC6uFWK9iOi7WE5UOFil1k)
