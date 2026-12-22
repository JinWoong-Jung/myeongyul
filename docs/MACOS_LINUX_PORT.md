# macOS 및 Linux CPU 이식 기록

2026-12-21, macOS Apple Silicon에서 Python 3.12 Conda 환경으로 실행 경로를 확인했다. 실행 로그와 PPO 체크포인트는 [검증 결과 디렉터리](../verification/macos_2026-12-21/)에 저장했다.

## 적용한 변경

- 기존 `requirements.txt`와 연구 원본은 그대로 두고 `environment.yml`, `environment-linux-x86_64.yml`, `requirements-macos-arm64.txt`, `requirements-linux-x86_64-cpu.txt`를 추가했다. 두 Conda 환경의 이름은 `myeongyul`, Python은 3.12다.
- `tools/native/CMakeLists.txt`와 `tools/native_build.py`가 작업 사본에서만 MuJoCo 바인딩을 `dlopen`/`dlsym` 방식으로 바꾸고 `.dylib` 또는 `.so`를 빌드한다. macOS에서는 PyTorch가 쓰는 OpenMP 런타임과 같은 dylib를 연결해 런타임 중복 초기화를 피한다. Linux는 PyTorch 패키지의 OpenMP 런타임이 있으면 해당 라이브러리를 연결한다.
- `tools/run.py`는 Windows 빌드 경로를 유지하면서 macOS/Linux 빌드도 시작한다. M3 영상의 글꼴 경로도 작업 사본에서 macOS/Linux 글꼴 후보를 찾도록 바꾼다.
- `tools/m3_worker.py`의 `inspect`는 M3 XML, 질량·관절 수, TorchScript 입력/출력과 native MuJoCo 10스텝을 검사한다. `tools/m3_ppo.py`의 각 PPO 업데이트 로그에는 시뮬레이션과 optimizer 시간, transition/s, 프로세스 CPU 시간/비율, peak RSS가 추가된다.
- MuJoCo XML, mesh, 센서·모터·제어 코드, 체크포인트 및 원본 C++/Windows 빌드 파일은 변경하지 않았다. 동작 변경은 플랫폼 호환과 측정 로그에 한정했다.

## macOS 확인 결과

환경은 [environment.json](../verification/macos_2026-12-21/environment.json)에 기록했다: macOS 27.0.1 arm64, Python 3.12.16, PyTorch 2.12.1, MuJoCo 3.14.0, Apple Clang 21, CMake 4.5.2, 논리 CPU 10개. PyTorch는 CPU로 실행했다.

| 검사 | 결과 |
|---|---|
| M3 XML 및 정책 | 질량 2.903233 kg, `nq=22`, `nv=21`, 액추에이터 15개, 물리 timestep 0.002 s, Actor 52→13. 출력 유한값 |
| C++ native library | CMake/OpenMP dylib 빌드·로드 성공, MuJoCo 10스텝 유한 상태 |
| K210 0.20 m/s | 20초 두 위상 완주, 0.200667 / 0.200060 m/s. [metrics](../verification/macos_2026-12-21/k210_020/metrics.csv) |
| M3 F3 0.35 m/s | 두 위상 통과, 0.347619 / 0.346559 m/s. [metrics](../verification/macos_2026-12-21/m3_f3/metrics.csv), [영상](../verification/macos_2026-12-21/m3_f3/M3_gait.mp4) |
| M3 D2 0.35 m/s | 두 위상 통과, 0.347164 / 0.346982 m/s. [metrics](../verification/macos_2026-12-21/m3_d2/metrics.csv), [영상](../verification/macos_2026-12-21/m3_d2/M3_gait.mp4) |
| scratch PPO | smoke 설정 1회 update, reward/forward/backward/optimizer/checkpoint/TorchScript export 확인. 랜덤 초기 정책이 조기 종료되어 유효 transition 131개, 종료 4건 |
| K210→M3 fine-tuning | 1회 update 후 같은 설정으로 resume해 2회 완료. 1차 800개, 2차 592개 유효 transition |
| Fine-tuned Actor 평가 | F3 목표 0.35 m/s 두 위상 통과, 0.342423 / 0.341071 m/s. [metrics](../verification/macos_2026-12-21/m3_finetuned_eval/metrics.csv), [영상](../verification/macos_2026-12-21/m3_finetuned_eval/M3_gait.mp4) |

M3 F3 결과는 Windows 보관 기준 0.34762/0.34661 m/s와 차이가 각각 약 −0.000001/−0.000051 m/s다. D2는 Windows 기준 0.34716/0.34698 m/s와 사실상 같다. K210 결과도 보관 기준 0.20067/0.20006 m/s와 일치했다. 짧은 fine-tuning 뒤의 속도는 실행 경로 확인값이며 정책 개선을 뜻하지 않는다.

## CPU 병렬 처리량

각 조합에서 K210 Actor로 초기화해 smoke 설정 1회 update를 수행했다. transition/s는 실제 유효 transition을 시뮬레이션 경과 시간으로 나눈 값이다. CPU 사용률은 해당 프로세스 CPU 시간/벽시계 시간이며 논리 코어 합산 방식이라 100%를 넘을 수 있다. [원시 측정 CSV](../verification/macos_2026-12-21/parallel_benchmark.csv).

| 환경 수 | 스레드 | Simulation s | PPO update s | Transition/s | CPU % | Peak RSS MB |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | 0.578 | 0.029 | 346 | 56 | 1,053 |
| 2 | 1 | 0.388 | 0.024 | 1,031 | 96 | 1,086 |
| 4 | 1 | 0.531 | 0.028 | 1,507 | 95 | 1,075 |
| 4 | 2 | 0.416 | 0.027 | 1,925 | 124 | 1,071 |
| 8 | 2 | 0.554 | 0.035 | 2,889 | 141 | 1,091 |
| 8 | 4 | 0.541 | 0.038 | 2,956 | 166 | 1,093 |

첫 설정은 `environments=8`, `threads=2`를 권한다. 이번 짧은 한 번의 측정에서 8/4는 8/2보다 약 2.3% 빨랐지만 CPU 점유가 더 높아, 긴 학습을 시작할 때 8/2가 더 균형적이다. 반복 측정과 실제 장기 학습에서 다시 조정한다.

## Linux 및 RTX 4090 서버

Linux x86-64용 Conda/requirements 파일과 CMake/OpenMP 로직은 만들었지만 이 Mac에서 실제 Linux 실행은 확인할 수 없었다. SKKAI 서버에서 CPU 경로와 동적 라이브러리 로드를 먼저 확인해야 한다. CUDA 학습을 원하면 `requirements-linux-x86_64-cpu.txt`의 CPU 전용 PyTorch 줄을 서버 드라이버와 호환되는 PyTorch CUDA 빌드로 바꾼다. MuJoCo native/OpenMP 물리 계산은 계속 CPU에서 동작한다. CUDA PyTorch가 신경망 계산을 가속할 수 있으나 GPU 물리 시뮬레이션은 제공하지 않는다.
