# 율전이 V0 로봇 자료 묶음 안내

2026-12-02에 묶은 설계와 시뮬레이션 자료입니다. 전체 설명과 다시 만드는 순서는 같은 폴더의 `README.md`에 있습니다.

## 2026-11-22 묶음에서 달라진 것

- 발목 앞뒤축 서보 2개를 XC430-W240-T로 바꿨습니다. 하체 서보는 XC430 4개(고관절 좌우축, 발목 앞뒤축)와 XL430 9개이고, 전체 질량은 2,455.8 g(Pi 5), 2,540.5 g(Jetson)입니다. 질량표, 부품표, 점검 결과(`out/report/`), 전원과 배선 설계, 넷리스트, 주문 목록에 들어갔습니다.
- 형상을 만드는 코드는 그대로입니다. 전체 조립 STEP, 출력용 STEP과 STL, 3D 모델은 2026-11-22 묶음과 같은 파일입니다.
- 자세별 관절 토크 시험을 넣었습니다. 코드는 `sim/`, 결과는 `out/report/sim_torque_pi5.md`, `sim_torque_jetson.md`입니다.
- 보행 정책 학습을 넣었습니다. 코드는 `sim/walk/`, 학습한 정책과 학습 기록은 `out/walk/`, 평가 결과는 `out/report/walk_policy_pi5.md`, `walk_policy_pi5_xc430.md`, 영상은 `out/video/`입니다.
- 설계 설명서 PDF(`docs/design.pdf`)를 2026-12-02에 원문 `docs/design.md`에서 다시 만들었습니다(37쪽). 11.1절에 자세별 토크 시험, 11.2절에 보행 정책 학습이 있습니다.
- 설계 상세도와 전체 그림(`out/renders/`)을 새로 그렸습니다.

## 묶음 나눔

한 덩어리 zip과, 같은 내용을 여섯으로 나눈 zip이 있습니다. 여섯 개를 같은 곳에 풀면 `skku-mascot-v0` 폴더 하나로 합쳐집니다.

| 파일 | 내용 |
|---|---|
| `part_1_cad_pi5` | Pi 5 전체 조립 STEP, 출력용 STEP과 STL 40개씩, 질량과 간섭 점검 결과와 부품표, 설계 코드, 테스트, README |
| `part_2_jetson_phonebot` | Jetson 전체 조립 STEP, PhoneBot 원본 STEP, 캐시 |
| `part_3_viewer_renders` | 돌려 보는 3D(HTML과 GLB), 치수 도면과 전체 그림 |
| `part_4_docs_electrical` | 설계 설명서(md, pdf), 주문 목록, 조사 자료, 전원과 배선 설계, 의상 패턴과 홍보용 그림 |
| `part_5_sim_walk` | 시뮬레이션 코드(`sim/`, `sim/walk/`), 토크 시험 결과, 보행 정책 2개와 학습 기록, 평가 결과 |
| `part_6_sim_video` | 시뮬레이션 영상 3개 |

## 바로 열어 볼 파일

| 보고 싶은 것 | 파일 |
|---|---|
| 전체 조립 CAD | `out/step/skku_mascot_v0_pi5.step`, `out/step/skku_mascot_v0_jetson.step` |
| 출력용 부품 파일 40개 | `out/printables/stl/`, `out/printables/step/` |
| 돌려 보는 3D | `out/viewer/viewer_pi5.html` (더블클릭), 모델 파일은 `out/viewer/model_pi5.glb` |
| 치수 도면과 전체 그림 | `out/renders/` |
| 설계 설명서 | `docs/design.pdf`, 원문은 `docs/design.md` |
| 전원과 배선 | `electrical/electrical_design.md`, `electrical/wiring_diagram.png` |
| 부품 주문 목록 | `docs/order_list.md` |
| 질량, 간섭 점검과 부품표 | `out/report/checks_pi5.json`, `out/report/bom_pi5.json` |
| 자세별 관절 토크 | `out/report/sim_torque_pi5.md` |
| 보행 정책 평가 | `out/report/walk_policy_pi5.md`, `out/report/walk_policy_pi5_xc430.md` |
| 걷는 영상 | `out/video/sim_walk_policy_pi5.mp4` |
| 스쿼트와 제자리 디딤 영상 | `out/video/sim_squat_and_step_pi5.mp4` |
| 학습한 정책 | `out/walk/pi5/checkpoint.pt`, `out/walk/pi5_xc430/checkpoint.pt` |
| PhoneBot 원본 하체 | `vendor/phonebot/PhoneBot_Asm.step` |

## 들어 있는 것

- 설계 코드: `cad/`, `figure/`, `costume/`, `concept/`, `electrical/draw_wiring.py`
- 시뮬레이션 코드: `sim/`, `sim/walk/`
- 생성물: `out/`의 `step`, `printables`, `viewer`, `renders`, `report`, `walk`, `video`, `costume`, `concept`
- 문서: `docs/design.md`, `docs/design.pdf`, `docs/order_list.md`, `docs/research/`
- 검사: `tests/`
- 원본과 캐시: `vendor/phonebot/`, `cache/`

## 따로 보관하는 것

- 기획서(`docs/proposal`), 논문(`docs/paper`), 웹페이지(`docs/site`)와 그 세 가지의 테스트 파일은 프로젝트 폴더에 따로 있습니다.
- 참여 인원 사진(`out/profile_photos`)과 시뮬레이션 실행 로그(`MUJOCO_LOG.TXT`)는 프로젝트 폴더에만 둡니다.

## 읽을 때 참고

- 보행 결과는 MuJoCo 시뮬레이션 결과입니다. 의상의 마찰, 다리끼리의 접촉, XC430의 실제 토크와 속도 곡선은 모델에 넣기 전이고, 실물 보행은 XC430 벤치 측정과 조립 뒤의 보행 시험에서 정합니다.
- `out/video/sim_walk_interim_10M_pi5.mp4`는 학습 1,000만 스텝 시점의 중간 영상이고, 최종 정책의 영상은 `sim_walk_policy_pi5.mp4`입니다.
- 시뮬레이션을 다시 돌리려면 `python -m pip install mujoco scipy torch`가 필요합니다. 명령은 `README.md`의 "다시 만들기"에 있습니다.
- `out/concept/`은 홍보용 그림이고, `out/costume/`과 `costume/`은 이전 목표인 발목 길이 한복 초안입니다. 현재 겉모습 목표는 `README.md`의 주의 항목에 있습니다.
- `docs/research/`의 작업용 임시 경로는 `<임시 작업 폴더>`로 바꿔 적었습니다.
- PhoneBot 원본 형상(`vendor/phonebot/`, 전체 조립 STEP과 3D 모델에 포함된 하체)은 CC BY-NC 4.0입니다. 출처 표기와 비상업적 이용 조건을 따릅니다. 자세한 내용은 `vendor/phonebot/NOTICE.txt`에 있습니다.
