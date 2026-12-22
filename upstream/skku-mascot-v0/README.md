# SKKU 마스코트 로봇 V0 뼈대

PhoneBot 하체(13관절)를 그대로 쓰고, 그 위에 마스코트 "율전이"용 상체 뼈대를 새로 설계한 1차 설계본입니다.
모든 형상은 CadQuery 코드로 만들어지며, 치수는 `cad/params.py` 한 곳에서 바꿉니다.
겉모습(원단 머리 덮개와 얼굴, 유건, 의상)은 따로 만들고, 이 저장소는 그 안의 뼈대, 원단을 거는 머리 폼과 스냅 스터드, 골반의 고관절 가리개, 전장 배치를 다룹니다.

## 먼저 볼 것

| 보고 싶은 것 | 파일 |
|---|---|
| 설계 설명서 (소유자가 읽는 문서) | `docs/design.md`, PDF는 `docs/design.pdf` |
| 설계 상세도 | `out/renders/06_detail_figure_pi5.png` |
| 전체 모습 | `out/renders/02_overview_front_pi5.png`, `03_overview_back_pi5.png` |
| 머리 외곽을 뺀 뼈대 | `out/renders/04_skeleton_no_shell_pi5.png` |
| 치수 도면 | `out/renders/01_dimension_sheet_pi5.png` |
| 돌려 보는 3D | `out/viewer/viewer_pi5.html` (더블클릭, 인터넷 필요) |
| 전원과 배선 설계 | `electrical/electrical_design.md` |
| 배선도 | `electrical/wiring_diagram.png` (연결 목록은 `electrical/wiring.json`) |
| CAD에서 열기 | `out/step/skku_mascot_v0_pi5.step` (Onshape, FreeCAD, Fusion 등) |
| 출력용 부품 | `out/printables/stl/*.stl`, `out/printables/step/*.step` (머리 폼 18조각, 고관절 가리개 4조각, 가리개 잠금 파일럿을 넣은 PhoneBot PelvisTop `phonebot_pelvis_top` 포함) |
| 질량과 간섭 점검 결과 | `out/report/checks_pi5.json`, `out/report/bom_pi5.json` |
| 한복 패턴 초안 | `out/costume/` (이전 목표인 발목 길이 한복, `docs/design.md` 10.3절) |
| 홍보용 그림과 포스터 | `out/concept/` (홍보용 일러스트, 설계 근거 아님) |

파일 이름의 `pi5`를 `jetson`으로 바꾸면 Jetson 카트리지 구성의 결과물입니다.

## 폴더 구성

```
cad/         설계 코드
             params: 치수, frame: 몸통 통, 뚜껑, 가슴 카트리지, 배터리 스톱, 배선 트레이,
             head: 목 기둥과 머리 받침 휠, head_form: 머리 폼(늑골 등롱),
             form_profile: 머리 폼 조각의 평면 단면 계산, anchors: 의상 스냅 스터드,
             hip_guard: 고관절 가리개(고리와 받침, 다리 간격 계산), actuators: 하체 서보 구성과 질량,
             limbs: 팔과 신발 조각, vitamins: 구매 부품 대용품, assembly: 조립,
             checks: 질량, 무게중심, 간섭 점검, views: 그림, export: STEP, STL, BOM, 3D 보기
costume/     CAD 치수에서 잰 한복 패턴 초안(측정, 펼치기, 패턴 조각, 제작 순서)
figure/      설계 상세도(06_detail_figure): 실제 CAD 모델의 선화와 반쪽 예상 완성 모습(컨셉 이미지를 본뜬 그림)
sim/         MuJoCo 모델과 자세별 관절 토크 시험(정적 자세, 스쿼트, 제자리 디딤)
sim/walk/    보행 정책 학습과 평가(병렬 시뮬레이션 환경, 보상, PPO 학습기, 공칭 조건 평가)
concept/     홍보용 그림과 포스터 (설계 근거 아님)
tests/       설계 규칙 자동 검사
docs/        설계 설명서와 PDF, 실측과 조사 근거(docs/research)
electrical/  전원과 배선 설계, 넷리스트, 배선도
vendor/      PhoneBot 원본 STEP (CC BY-NC 4.0, 비상업적 이용만)
out/         생성물 (렌더, STEP, STL, 3D 보기, 점검 결과, 의상 패턴, 홍보용 그림)
cache/       PhoneBot STEP을 부품군별로 나눈 캐시
```

## 다시 만들기

Python 3.10 이상에서 한 번만 설치합니다.

```bash
python -m pip install cadquery pillow numpy pytest pytest-cov
```

저장소 최상위 폴더에서 아래를 순서대로 실행하면 모든 생성물이 갱신됩니다. `pi5` 자리에 `jetson`을 넣으면 Jetson 카트리지 구성이 만들어집니다.

```bash
python -m cad.base                    # PhoneBot STEP을 읽어 캐시를 만든다. 처음 한 번만
python -m cad.checks pi5              # 질량, 무게중심, 간섭, 팔 흔들기, 가리개 회전 간격 점검
python -m cad.views pi5               # 01 ~ 04 그림
python -m figure.sheet pi5            # 06 설계 상세도
python -m cad.export pi5              # STEP, 출력용 STEP과 STL, 3D 보기, BOM
python electrical/draw_wiring.py      # 배선도
python -m costume.sheet               # 한복 패턴 초안
python -m concept.compose pi5         # 홍보용 그림
python -m concept.poster pi5          # 홍보용 포스터 (바로 앞의 figure.sheet 결과를 쓴다)
python -m sim.run pi5                 # 자세별 관절 토크 시험 (mujoco, scipy 설치 필요, 약 1분)
python -m sim.walk.train pi5 --out out/walk/pi5 --steps 60000000 --ease-from 0.1 --ease-steps 30000000
                                      # 보행 정책 학습 (torch 설치 필요, 12스레드 CPU에서 초당 약 15,000 스텝, 약 1시간 10분)
python -m sim.walk.evaluate pi5 out/walk/pi5/checkpoint.pt   # 학습한 정책 평가, out/report/walk_policy_pi5.md
python -m pytest tests --ignore=tests/test_build_pdf.py   # 설계 규칙 검사
python -m pytest --noconftest tests/test_build_pdf.py     # 문서 PDF 도구 검사
python docs/build_pdf.py              # docs/design.md를 docs/design.pdf로
```

`cad.checks`는 부품이 겹치거나, 검사에 실패한 쌍이 있거나, 몸통 회전 간격이 5 mm 미만이거나, 가리개 조각의 회전 간격이 요구(고리와 뒤 받침 5.0 mm, 앞 받침 3.0 mm)보다 작거나, 팔이 허용 범위 안에서 무엇에 닿으면 0이 아닌 종료 코드를 냅니다.

그림 명령에는 Windows의 맑은 고딕(`C:/Windows/Fonts/malgun.ttf`, `malgunbd.ttf`)이 있어야 합니다. `cad.views`, `electrical/draw_wiring.py`는 이 글꼴을 직접 열고, 없으면 `FileNotFoundError`로 멈춥니다. `figure.sheet`의 글자는 Pretendard Bold이고, 설치되어 있지 않으면 맑은 고딕 굵은 글꼴을 씁니다. `concept.compose`는 나눔고딕이나 Noto Sans CJK로도 돌고, `concept.poster`는 Pretendard가 없으면 맑은 고딕을 씁니다.

`concept.poster`는 같은 구성의 `figure.sheet`가 만든 `out/renders/_raw/detail_<c>/main.png`를 읽습니다. 그래서 `figure.sheet`를 먼저 돌려야 합니다.

## 2026-11-16 소유자 결정

- 주 퓨즈 F1은 Eaton Bussmann HHM 홀더(12 AWG 리드, 연속 24 A)와 20 A 퓨즈입니다. F1의 연속 부하 최대(Pi 5 11.2 A, Jetson 13.4 A)는 연속 한계 16 A의 70%, 84%입니다. F3가 10 A까지 오르는 짧은 최대(13.2 A, 15.4 A)에서 Jetson 구성은 0.6 A가 남습니다. F3, F6는 HHL 홀더 그대로입니다.
- 고관절 가리개 앞 받침은 몸통 회전 간격 3.0 mm 예외를 씁니다(`cad/checks.py`의 `YAW_GAP_WAIVERS`). 나머지는 5 mm 규칙을 지킵니다.
- Pi 5 헤더 플러그는 51 × 5 mm 핀 영역 크기의 맨 2×20 암 소켓 헤더입니다.
- Jetson 캐리어는 캐리어 구멍에 바로 세우는 출력 스탠드오프로 고정합니다. 스탠드오프는 키트의 구멍을 실측한 뒤 넣습니다. 15 V 승압 보드와 통 앞면 사이에는 폴리이미드 테이프를 붙입니다.
- 고관절 좌우축 XC430 케이스는 M2.5 × 4 나사로 잡습니다(진입 2.45 mm).
- 자세한 내용은 `docs/design.md` 13절 2번과 `electrical/electrical_design.md` 15.1절에 있습니다.

## 2026-11-22 기구 검증 반영

- 기구설계팀 검증의 목 기둥 개선안을 `cad/head.py`에 넣었습니다. 케이블 구멍을 Z 432 ~ 448로 올리고 모서리를 R3으로 둥글렸으며, 관과 플랜지 사이와 플랜지 테두리에 R2.5를 넣었습니다. 검증팀이 해석한 STEP과 형상이 같습니다.
- 목 기둥 개선안으로 전체 질량, 무게중심, 간섭 0건, 몸통 회전 간격 6.5 mm는 바뀌지 않았습니다(질량은 아래 발목 서보 변경 뒤 2,455.8 g입니다).
- 목 플랜지 나사 4개는 머리 지름 5.5 mm 이하의 육각 구멍붙이 나사를 와셔 없이 씁니다.
- 검증에서 넘어온 나머지 일은 `docs/design.md` 13절 13번에 있습니다.

## 2026-11-22 자세별 관절 토크 시험

- `sim/`에 MuJoCo 모델과 시험 코드를 넣었습니다. 설치는 `python -m pip install mujoco scipy`입니다.
- 결과는 `out/report/sim_torque_pi5.md`, `sim_torque_jetson.md`에 있고 요약은 `docs/design.md` 11.1절에 있습니다.
- 아래 수치는 발목 앞뒤축을 XC430으로 바꾼 뒤 다시 돌린 결과입니다(모델 질량 2,455.8 g, Jetson 2,540.5 g). 시뮬레이션 한도는 모든 관절에서 0.93 N m 그대로입니다.
- 고관절 앞뒤축은 한도의 절반 수준입니다. 발목 앞뒤축과 무릎은 자세에 따라 한도를 넘고, 고관절 좌우축은 한 발 서기에서 XC430 정지 토크의 83 ~ 88%를 씁니다. Jetson 구성은 몸통을 돌린 한 발 서기에서 고관절 좌우축이 1.703 N m로 정지 토크 1.7 N m를 넘습니다.
- 발목 앞뒤축의 평상 질량 최대는 1.444 N m(Jetson 1.500 N m)로 XC430 정지 토크의 0.85배(0.88배)입니다. 무거운 의상 1.3배에서는 압력중심이 발끝 모서리 12 ~ 14 mm 안에 오면 정지 토크를 넘으므로, 압력중심을 발 가운데 구간에 두는 보행 조건이 함께 필요합니다.
- 정적 자세와 미리 정한 동작의 시험입니다. 걷기는 아래 보행 정책 학습에서 봅니다.
- 소유자 결정: 발목 앞뒤축 서보 2개를 XC430-W240-T로 바꿨습니다. 하체 서보는 XC430 4개(고관절 좌우축, 발목 앞뒤축)와 XL430 9개입니다. 관절 구성, 질량표, 부품표, 넷리스트, 시뮬레이션, 주문 목록(`docs/order_list.md` 2절), 소요예산안에 들어갔습니다. 발목 케이스는 원본의 M2.5 × 12 접시머리 8개씩이 혼 축 방향 구멍에 6.70 ~ 9.15 mm 들어가고 옆 구멍을 쓰지 않아 새로 살 나사가 없습니다. XC430 축 방향 구멍의 실제 깊이와 무릎 서보는 `docs/design.md` 13절 13번에 남은 일로 적었습니다.

## 2026-11-23 보행 정책 학습

- `sim/walk/`에 보행 정책의 학습 환경, 학습기, 평가 코드를 넣었습니다. PhoneBot 논문의 관측 52개, 관절 목표각 13개(50 Hz), 서보 모델, 보상 27개 항, 경험마다 좌우를 뒤집은 복사본을 함께 학습하는 좌우 대칭 복사를 따릅니다. 논문이 값을 밝히지 않은 설정은 공개 환경(MuJoCo Playground)에서 가져와 `docs/research/playground_joystick_facts.md`에 정리했습니다.
- 학습한 정책이 MuJoCo 시뮬레이션에서 걷습니다. 무작위화, 노이즈, 지연, 유격, 밀기를 끈 조건에서 명령 하나를 20초씩 준 평가에서, 서기, 앞으로 0.1 ~ 0.5 m/s, 뒤로, 옆으로, 제자리 돌기 8개 명령 모두 끝까지 서 있었습니다(왼발 먼저와 오른발 먼저 16회).
- 평균 속도는 앞으로 0.2 m/s 명령에 0.123 m/s, 0.5 m/s 명령에 0.258 m/s, 왼쪽 돌기 0.5 rad/s 명령에 0.512 rad/s입니다(모든 관절 토크 한도 0.93 N m 조건, Pi 5 구성, 학습 4,006만 스텝).
- XC430 관절의 토크를 정지 토크 비(1.7 / 1.4)로 키운 조건에서도 따로 학습했고, 같은 8개 명령에서 모두 서 있었습니다(앞으로 0.2 m/s 명령에 0.155 m/s). 이 조건의 학습에는 `--out out/walk/pi5_xc430 --xc430-torque-scale 1.2142857`을, 평가에는 `--name walk_policy_pi5_xc430`을 붙입니다.
- 논문 보상만으로 2,048만 스텝을 학습한 정책은 서기를 배웠습니다. 그래서 초반 3,000만 스텝 동안 벌점 항(힘, 매끄러움, 자세, 걸음 모양)의 가중치를 0.1배에서 1배로 올리고, 들어 올릴 차례인 발에 남은 하중에 주는 보조 벌점을 0으로 줄여 가는 방식을 더해 걸음을 얻었습니다. 마지막 약 1,000만 스텝은 논문 보상 그대로입니다.
- 결과는 `out/report/walk_policy_pi5.md`, `walk_policy_pi5_xc430.md`, 영상은 `out/video/sim_walk_policy_pi5.mp4`, 정책은 `out/walk/`에 있고 설명은 `docs/design.md` 11.2절에 있습니다. 설치는 `python -m pip install mujoco scipy torch`입니다.
- 시뮬레이션 결과입니다. 의상의 마찰, 다리끼리의 접촉, XC430의 실제 토크-속도 곡선은 모델에 넣기 전이고, 실물이 걷는지는 XC430 벤치 측정과 조립 뒤의 보행 시험에서 정합니다.

## 좌표계

원점은 몸통 회전축 바로 아래 지면입니다. +Z가 위, 로봇의 앞은 −Y, 로봇의 왼쪽이 +X입니다. 단위는 mm입니다.

## 주의

- 이 설계는 1차 설계안입니다. 시뮬레이션에서는 학습한 정책이 걷습니다(2026-11-23). 실물이 걷는지는 보행 시험에서 정합니다.
- 전체 질량은 2,455.8 g(Pi 5, Jetson 2,540.5 g)입니다. 고관절 좌우축 부담 지표는 XL430 시뮬레이션 토크 한도의 1.36배입니다. 고관절 좌우축 2개는 XC430-W240-T라 XC430 스톨 토크의 0.74배입니다. 1.36배는 고관절 좌우축의 지렛대로 잰 값이고, 다른 관절의 부담은 관절마다 지렛대를 넣은 자세별 토크 시험(`docs/design.md` 11.1절)으로 계산했습니다. 후속 과제는 `docs/design.md` 13절에 있습니다.
- 아래 테스트 수는 보행 정책 학습 코드(`sim/walk/`)를 넣은 뒤의 전체 실행 결과입니다(2026-11-23). 전체 테스트(`test_build_pdf.py` 제외) 942개 가운데 939개가 통과하고 3개는 예정된 보류(xfail)입니다. 보류 1개는 Jetson 캐리어 구멍 실측을 기다리고, 2개는 역구동 3배를 뺀 서보 모델로는 서 있지 못함을 적어 둔 시뮬레이션 테스트입니다. 설계 규칙 테스트가 576개, 논문 그림과 기획서와 웹페이지 검사가 89개, 자세별 토크 시험(`sim/`) 테스트가 165개, 보행 정책 학습(`sim/walk/`) 테스트가 112개입니다. 배터리 스톱과 가리개 앞 받침 간격은 소유자가 받아들인 3.0 mm 예외로 정리했고, 그 예외를 확인하는 테스트도 통과합니다. 실행 순서에 따라 실패하던 가리개 턱 테스트는 고쳤습니다(`docs/design.md` 13절 8번).
- 겉모습 목표는 공식 봉제 인형 모습(무릎 길이 파란 조끼, 가리개 고리에 거는 흰 바지, 검은 신발 덮개, 공식 인형 얼굴)으로 정해졌습니다. `costume/`과 `out/costume/`은 그 전 목표인 발목 길이 한복의 초안이고, 새 의상 재설계는 후속 과제입니다.
- 질량 중 머리 덮개, 한복, 유건, 배선, 퓨즈 홀더, PPTC, Pi 헤더 소켓 등은 가정값입니다. 형상이 없는 가정 항목도 모두 `bom_<c>.json`에 한 줄씩 있습니다. 원본 몸통 부품(TorsoBase, Power Hub Board)과 서보를 뺀 하체 질량도 논문 총질량 1.8 kg에 맞춘 질량 모델 값입니다. 실물을 만들면 계량해 `cad/checks.py`, `cad/vitamins.py`, `cad/actuators.py`, `cad/assembly.py`(스탠드오프, IMU 스페이서, 원본 부품 질량), `cad/head_form.py`(머리 폼 체결류)의 값을 고치세요.
- PhoneBot 원본 형상은 CC BY-NC 4.0이라 상업적으로 쓸 수 없습니다. 후원이나 협찬 형태가 이 조건에 맞는지 저작권자에게 확인해야 합니다.
