# 원본과 공유본 대조

## 확인한 원본

Windows 작업 트리 `Desktop/SKKAI/yuljeon`의 2026-12-02 V0 배포 사본과 Part 6.4 모델을 확인했다. 최신 학습·제어 연구의 주요 입력은 Google Drive에 있었으며, Drive 데스크톱에서 새 로컬 리포지토리로 읽어 복사했다. `research/`는 기존 연구 폴더 이름과 핵심 내부 구조를 유지한다. `tools/`는 설치된 패키지와 별도 작업 사본을 활용하는 진입점이다.

| 항목 | 기존 Drive에서 확인 | 공유 폴더에서 확인 |
|---|---|---|
| 전체 PPO 코드, Actor·Critic, 학습 환경 | Part 6.3/6.3.1 `scripts/team/sim/walk/`, `scripts/study.py`, `focus_env.py`, `train_focus.py` | 양쪽 연구의 원본 소스와 V0 ZIP의 코드 사본 |
| 보상, 관측·행동, 커리큘럼, DR | 팀 walk 모듈 및 단계마다 붙은 실험 소스와 설정 | 모델별 코드·난수 시드·실험 설정 유지 |
| 학습 재개 | `checkpoints/`의 완전 학습본, `study.py`, `train_focus.py` | 기존 초기·중간·최종 체크포인트와 배포용 재개 진입점 |
| Adam과 정규화 | 전체 체크포인트 `optimizer`, `actor_norm`, `critic_norm`, 학습 스냅샷의 `generator`, `environment`, `obs` | 6.3.1 `pathB_5000k.pt`에서 모두 확인. Adam state 16개. 초기 `COMMON`은 V0 learner/robot 포맷이며 최신 실험 resume 형식과 구분 |
| TorchScript | 6.3.1 Actor와 Phase 6-A/6-0 실행 입력 | 정규화가 포함된 Actor. 6.3.1 저장본은 `.jit`, 6-0은 `*_actor.pt` |
| MuJoCo XML·메시, 최신 M3 | Phase 6-0 `Models/`와 `Configs/`; R2 결정 및 변경 등록 | M3와 참조 모델, 메시, FK·모터·센서 입력, R2 자료. M3 직접 로드·실행 |
| D2/F3, C++와 빌드 | Phase 6-A/6-0 `Source/`, Part 6.3/6.3.1 `scripts/` | 3종 스텝퍼 소스, 원본 CMD, 읽기 전용 센서 샘플 |
| 시뮬레이션·평가·영상 | 원본 단계별 Python/CSV와 영상 분산 | 새 진입점으로 M3와 60cm K210 재실행, M3 영상 생성 |
| Python 의존성 | 각 연구 README/런타임 기록 및 기존 로컬 런타임 | 프로젝트 공통 `requirements.txt`; 별도 설치 시험. 가상환경 자체는 로컬 시험 위치에 둠 |
| 0.40 Phase 1~3.5 및 R2 | 단계별 Drive 폴더. R2는 최종 판단과 주요 R2 검증 근거 | 코드·설정·대표 결과 및 연결 입력. 전체 과거 선별·CAD 보고서 재빌드는 별도 환경 필요 |

## 확보하지 못한 항목과 재현 범위

- **기존 Git 저장소 이력과 원격 URL**은 조사한 V0 사본과 연구 트리에서 확인하지 못했다. 이 폴더는 기존 작업 파일을 바탕으로 만든 배포본이다.
- **기존 `p4env`, `p4work`, `p60scratch`, `p63scratch`, `p631scratch`의 전체 당시 상태**는 확보하지 못했다. 역사적 문서가 이를 참조한다. 최신 진입점에는 설치 패키지와 로컬 산출물 경로를 사용한다. `p63scratch`와 `p631scratch`는 실행 시 지정한 작업 사본에서 생성되는 결과 경로다. 공개되지 않은 중간 iteration·실험 캐시까지 복원하는 것은 별도다.
- **이전 팀의 `K210_TestKit.zip`과 최초 고속 보정 계수 21개**는 로컬·Drive 검색에서 찾지 못했다. Phase 2의 22개 계수는 21개 원본과 별도의 후속 최적화다. 새 패키지는 Phase 1~3.5의 후속 자료를 보존한다.
- 이전 연구에서 **M3 전용 PPO 학습 체크포인트**는 확인되지 않았다. 이 리포지토리에 M3 신규 학습과 K210 Actor 이전 경로를 구현했다. 새 실험은 [M3 학습 설계와 실행 검증](M3_PPO.md)을 참조한다.
- Phase 6-0 모델 생성의 부품별 질량 원자료 전체, CAD 원생 조립·외부 참조, 500Hz 전수 계측 및 장기 학습 로그는 원본 폴더에 연결했다. 이 저장소는 실행·재학습 입력을 중심으로 선별했다. 역사적 원본 보고서와 원본 매니페스트에 언급된 그림·영상·대용량 증거는 원본 링크에서 확인한다. 다른 PC·컴파일러 간 비트 단위 수치 일치와 장시간 보행 학습 품질은 확인이 필요하다.

## 관련 Drive 원본

- [Astra 연구 상위](https://drive.google.com/drive/folders/1YLd-2LFqCsPrgSKQYEng9nleRkdTTBzJ)
- [Part 6.2](https://drive.google.com/drive/folders/1GdgEipv9AH9gJB06hzK21JwP2vVp48uw) · [Part 6.3](https://drive.google.com/drive/folders/1ab_fpDgL4ddkilfVtG8Z0Wl_deCyrAxU) · [Part 6.3.1](https://drive.google.com/drive/folders/1BIYFlZjx8ml6oV-K0Gt2w_Lg3zV7N2yX) · [Part 6.4](https://drive.google.com/drive/folders/1MYHqTEm4_acbrfRdxgV9CMUb1StgAtJK)
- [K210 0.40 Phase 1](https://drive.google.com/drive/folders/11qIWONa0dEPRPY2n9g_EbLDBVeYBTVVw) · [Phase 2](https://drive.google.com/drive/folders/1sAEz6vBkaV95faVAKmCJMsByyZ3dTYUc) · [Phase 3](https://drive.google.com/drive/folders/1z2oF0XF_tQ0_OhVJ-OGwhyhQ9t-1Is88) · [Phase 3.5](https://drive.google.com/drive/folders/14Cv2Huvxbl0WOsmk8o7UhL4Yz-vfbs0a)
- [Phase 6-A](https://drive.google.com/drive/folders/1JrU-5ix7hf6Mdn-pvufAOLfA-iAHPDO1) · [Phase 6-0](https://drive.google.com/drive/folders/1hrGgM_vJQIzkocC0EOklAZLcntPjm9mO) · [Phase 6 Integration R2](https://drive.google.com/drive/folders/1JyYvzXbr_GR7X7jLEzWrB6BBPrr-XxJj)
