# M3 E2E 보행 학습 진행 기록 (Codex ↔ Claude 공유)

> 기록 규칙은 [AGENTS.md](../AGENTS.md) 참고. "현재 상태"와 "다음 작업"은 항상 최신으로 덮어쓰고, "작업 로그"는 아래에 추가만 한다.

## 현재 상태 (2026-12-22, Claude)

- **요구사항: 보행 속도 최소 0.35 m/s(실기 기준).** 시뮬 목표는 0.40 m/s nominal 통과와 0.35 m/s 외란 프로필 통과. 판정 기준은 아래 "확정된 결정" 참고.
- **v6/v7 scratch 실패 원인 확정(ablation): v6에서 도입한 EMA τ 0.6 s 속도 판정이 주원인, 명령 ramp 중 과속 벌점이 부원인.** 초반 에피소드(약 0.7 s 만에 넘어짐)에서 앞으로 내미는 동작이 보상을 받지 못해 걷기를 발견하지 못했음. mirror loss는 무관. `configs/m3_e2e_v7.json`에 `reward_options = {speed_judge: smoothed, overshoot_after_ramp: true}`를 반영함. ablation에서 v4와 같은 속도로 걷기를 발견함(update 64). 
- **v7 본 학습(`m3_e2e_v7_main`, 8M) 결과: 걸음 빈도와 대칭은 개선됐지만 진행이 느림.**
  - 0.20 gate 8/8은 7.0M에 처음 통과(v4는 2.25M)했고 7.0M에 walk_035로 진급. 8M에서 walk_035는 0/8.
  - 개선된 점(7M, 0.20): **cadence 3.31/s, 보폭 6.0 cm(0.27L)**(v5는 6.18/s, 3.2 cm). **좌우 대칭 회복**(feetΔx +0.17 cm, 좌우 관절 평균각 거의 같음). 포화 6~8%(v5 0.20은 11%).
  - 문제 1: **좁은 보폭 폭(stance width).** 좌우 발이 골반에서 3.2~3.6 cm(기준 자세 5.25 cm)로 두 다리를 모두 안쪽으로 모음(hip roll +5~6°). 그 결과 3~6M 동안 0.20 gate 실패 대부분이 geometry(다리 사이 간격 < -0.05 mm, 충돌)였음.
  - 문제 2: walk_035 진입 후 1M 동안 방향 유지 붕괴. 진행 방향 -7~-10°, 횡이탈 72~97 cm, 포화 22%, 충격 2.0~2.2 BW이고 명령 추종 실패(0.25/0.35 명령에 0.234/0.254). 평가할 때마다 악화되는 추세. path/heading 벌점은 각각 30 cm, 3×0.35 rad에서 포화되어 그 이상 벗어나면 gradient가 없음.
  - 0.20 충격 p95가 4M 1.44에서 7M 1.76 BW로 기준(1.8)에 근접함.
- **v10i(`m3_e2e_v10i`, 3M, v10h best_stop_restart 2.5M에서 `--init`, home 비용 상한 4) 결과: 결정적 재출발이 대부분 성공하게 됨. gate 최고 4/8(2.75M), 진급 기준(6/8 × 2회 연속)에는 아직 못 미침.**
  - cycle gate 통과 / 재출발 1회당 성공률: 0.25·0.5M 0/8·0%, 0.75M 0/8·27%, 1.0M 2/8·62%, 1.25M 1/8·59%, 1.5M 2/8·70%, **1.75M 3/8·91%**, 2.0M 1/8·42%, 2.25M 1/8·56%, 2.5M 3/8·71%, **2.75M 4/8·78%**, 3.0M 2/8·65%. 학습 중 넘어짐 1~5%(v10h 3~12%).
  - 36 s를 완주하고도 실패한 trial은 착지 충격 때문: 1.75M에 완주 6개 중 3개가 충격 p95 1.81~1.83 BW로 기준 1.8을 근소하게 넘음. 통과 trial은 최대 기울기 8~11°, 포화 5.5~6.1%, 횡이탈 3.6~5.8 cm, 정지 이동 0.6~1.7 mm, 구간 속도 0.336~0.345.
  - 정지 자세(9.9 s, home 대비): 무릎 +22°(v10e) → +17°(0.25M) → **+12/+11°(3.0M)**, hip pitch -15/-20° → -7/-12°, ankle pitch -8/-3° → -5/+1°, 평균 편차 8.8° → 6.9°. **발끝 안쪽 회전(hip yaw)은 -11.5/-14.3°로 그대로.** 발 간격 10.9~11.5 cm(정상). 상한을 없앴는데도 hip yaw만 줄지 않는 것은, 감속 마지막 걸음에서 발이 안쪽으로 돌아간 채 착지하고 그 뒤에는 발이 바닥에 붙어 있어 돌릴 수 없기 때문으로 추정(미검증).
  - 0.40 std: 1.5M 5/8(0.380), 2.25M 1/8 외 0/8. 속도 0.369~0.380.
  - best 체크포인트: `checkpoints/curriculum/best_stop_restart.pt`는 1.5M(2/8)로 선택됨(rank가 gate 통과 수보다 0.40 등 전체 속도 결과를 우선한 것으로 보임). gate 기준 최선 시점은 1.75M(재출발 91%)과 2.75M(4/8). 영상(`videos/best_0xx.mp4`, `gate_best.mp4`)은 1.5M 정책.
- **정지 자세 '다리 오므림' 점검(사용자 지적, v10h gate_best 영상).** 발 간격 자체는 v10h에서 정상(정지 10.3~10.9 cm, home 10.5, v10e 정지는 8.5 cm로 좁았음). 오므린 것처럼 보이는 원인은 정지 중 발끝 안쪽 회전(hip yaw, 걷기 -5° → 정지 -11~-14°)과 무릎 굽힘(home 대비 +18~21°). 기존 toe 비용은 12.6°에서, v10h home 비용은 14.3°에서 상한이라 이 범위에서 gradient가 거의 없었음. v10i(상한 제거)로 함께 다룸.
- **v10h(`m3_e2e_v10h`, 3M, v10e 4M에서 `--init`, 정지 중 home 자세 비용 4.0) 결과: 결정적 cycle gate가 처음으로 통과 trial을 냄(2.5M 2/8, 2.75M 2/8). 3.0M은 0/8로 다시 떨어져 불안정함.**
  - 재출발 1회당 성공률(trial당 재출발 최대 3번, 넘어진 시각으로 계산): 0.25~1.5M 0%, 1.75M 20%, 2.0M 25%, 2.25M 0%, **2.5M 62%(10/16), 2.75M 71%(12/17)**, 3.0M 11%. 같은 학습량의 v10g(첫발 신호, 사실상 대조군)는 약 10~15%, v10e 4M은 20%.
  - 통과 trial 품질(2.75M): 최대 기울기 10~11°, RMS 3.7~3.9°, 포화 5.5~5.9%, 충격 1.77~1.92(61003_0은 충격 1.92로 실패). 정지 이동 1.3~3.7 mm. 넘어지는 trial은 여전히 재출발 직후 기울기 30°.
  - **정지 자세는 거의 바뀌지 않음**(9.9 s, home 대비 평균 편차 8.5~9.4°, v10e 8.8°). 무릎 +22 → +18°, hip pitch -15/-20 → -10/-17°로 조금 줄었지만 hip yaw는 -6/-8 → -12/-14°로 오히려 커짐. 원인: 비용이 관절별 0.25 rad(14.3°)에서 상한이라, 이미 그보다 크게 벗어난 무릎(18~22°)과 오른쪽 hip pitch(17~20°)에는 gradient가 없었음. 설계 결함.
  - 0.40 std: 1.0M 5/8(0.380) 외에는 0/8, 속도 0.346~0.377.
  - 최선 체크포인트: `m3_e2e_v10h/M3_E2E/checkpoints/curriculum/best_stop_restart.pt`(2.5M).
- **v10g(`m3_e2e_v10g`, 3M, v10e 4M에서 `--init`, `lead_cue` 첫발 신호) 결과: 결정적 cycle gate 0/8(12번 평가 모두). 첫발 신호를 거의 학습하지 못함.**
  - gate: 모든 평가에서 대부분 trial이 11.3~12.2 s에 넘어짐(재출발 2번 중 1번까지 간 trial이 2.25M·3.0M에 1~2개). 정지 이동 0.7~3.9 mm, 충격 ≤ 1.78, 포화 ≤ 11.5%.
  - 0.40 std: 1.75M 3/8(0.380) 외에는 0/8, 속도 0.367~0.379.
  - 신호 추종(`cue_follow.py`, 3M, 16 env × 22 s): 재출발 첫걸음이 신호 발과 일치하는 비율이 확률적 행동 10/33, 결정적 16/34로 우연 수준. 관측 7번 첫 층 가중치 크기 0.065(다른 입력 약 2.5)로 1.75M 이후 거의 변화 없음. 첫걸음 `single_support` 부호 차이(가중치 0.6 × dt × swing 시간)가 너무 작은 보상이었음.
  - 결정적 정책도 재출발 후 한 발이 잠깐 떨어지기는 함(34번 모두 single support 발생). 첫발 선택만의 문제가 아니라 그 뒤 걸음이 커지지 못하는 문제임.
  - 액추에이터 프로필 결정적 cycle 평가(v10e 4M, 0.35, 7 프로필 × 8): delay·bias·backlash·mount·weak_drive·low_voltage는 대부분 11.4~11.9 s에 넘어짐. friction만 5/8이 36 s 완주(나머지는 2·3번째 재출발에서 넘어짐). gate 통과는 56개 중 0. 실기의 불완전성이 재출발을 자연스럽게 해결해 주리라 기대하기 어려움.
  - 정지 자세가 처음 출발 자세와 다름(v10e 4M, seed 61031/62011, 9.9 s): 무릎 52~53°(양쪽), hip yaw -6/-8°, hip pitch 좌 -21° / 우 -26°(앞뒤로 엇갈린 발), 골반 3.5 mm 낮음. 처음 출발(리셋 직후 기준 자세 근처)은 결정적 정책으로도 모든 속도에서 성공함.
- **v10f 시험 학습 3종(각 1M, v10e 4M latest에서 `--init`, stop_restart) 결과: 모두 결정적 cycle gate 0/8(첫 재출발 직후 11.3~12.1 s에 넘어짐). 원인 재진단함.**
  - A `m3_e2e_v10f_mirror01`(mirror_weight 0.1): 효과 없음. 0.35 좌우 비대칭 1.5~3.6%로 걸음은 대칭 유지. 학습 중 넘어짐 2~5%.
  - B `m3_e2e_v10f_std002`(std 하한 0.02): 실제 std가 거의 그대로(0.048~0.12)라 노이즈 감소 실험이 되지 못함.
  - B′ `m3_e2e_v10f_stdmax003`(std 상한 0.03, `min_action_std` 0.01 / `max_action_std` 0.03): 학습 중 노이즈를 0.03 이하로 줄여도 학습 중 넘어짐은 3~7%로 적음. 결정적 gate는 250k·500k에 1~2 trial만 21.4 s까지(재출발 2번 중 1번 성공), 1M에는 0.
  - 공통: 0.40 std 속도 0.363~0.379로 하한 0.38 미달(stop_restart 중 퇴행 지속).
  - **재진단(v10e 4M, seed 61031, 결정적 vs 노이즈 0.5배 트레이스 비교):**
    - 결정적: 정지 중 두 발 하중 14.1/14.4로 완전히 정지. 재출발 후에도 한 발이 완전히 들리는 순간이 없음(하중이 7~21 사이에서만 오감). 몸만 앞으로 가속하면서 기울기 0.4° → 24°로 넘어짐. 정지 자세는 원래 좌우 약 3° 비대칭(hip pitch, ankle pitch, hip yaw)이고, 재출발 뒤에는 좌우 관절 차이가 ±20°까지 커지므로 "완전 대칭 상태라 움직이지 못함"은 아님.
    - 노이즈 0.5배: 정지 중에도 체중이 좌우로 흔들림(16/12 ↔ 12/17). 재출발 0.6 s 만에 한쪽 발 하중이 0이 되는 정상 걸음이 됨.
    - 평가에는 이미 Phase 6-0 센서 노이즈(IMU, 엔코더)가 들어가 있는데도 결정적 정책은 완전히 정지함. 그래서 실기에서도 같은 문제가 생길 가능성이 높음.
    - 해석: 학습에서는 항상 행동 노이즈가 정지 중 체중 흔들림을 만들어 첫 발 떼기를 대신해 줌. 왼발 먼저와 오른발 먼저 둘 다 성공하므로 정책 평균(mean)은 둘을 상쇄해 "가만히 서 있기"로 남음. 그래서 mirror 완화나 노이즈 크기 조절로는 고쳐지지 않음.
- **v10e(`m3_e2e_v10e`, 4M, v10d best_walk_040에서 `--init`, stop_restart cycle 100%) 결과: stop_restart 0/8 그대로. 단, 원인이 "노이즈 없는(결정적) 평가에서만 재출발 실패"로 좁혀짐.**
  - cycle gate(0.35): 정지 중 이동은 0.5M부터 0.1~0.5 mm로 해결. 하지만 0.5~4.0M 모든 평가에서 첫 재출발(10 s) 직후 11.3~11.8 s에 넘어짐(최대 기울기 30~32°). 4.0M에 처음으로 1 trial이 재출발 3번 중 2번 성공(31.8 s).
  - 학습 중(확률적 행동)에는 재출발이 됨: 넘어진 에피소드 비율이 0~1M 42%, 1~2M 36%, 2~3M 6%, 3~4M 4%로 줄어듦(모든 환경이 cycle이라 매 에피소드 10 s에 재출발 포함).
  - 노이즈 검증(4.0M latest, cycle 0.35, seed 4개 × 2, 학습 정책 std 0.05~0.13 기준 배율):
    - 노이즈 0(=gate): 0/8, 36 s 완주 0
    - **노이즈 0.5배: 7/8 통과, 8/8 36 s 완주**(정지 이동 0.1~0.2 cm)
    - 노이즈 1.0배: 8/8 완주, 통과 1/8(횡이탈 > 10 cm, 충격 등 노이즈로 인한 품질 저하)
    - 노이즈 0.5배를 재출발 전 0.5 s ~ 후 0.3 s에만: 0/8. 후 1.0 s까지: 6/8 통과(7/8 완주)
    - 대조군 v10d best_walk_040 + 노이즈 0.5배: 8/8 완주하지만 정지 이동 10~11 cm(정지를 못 배운 정책)
  - 해석: v10e는 정지와 재출발을 실제로 배웠지만, 재출발 후 첫 약 1 s 동안은 탐색 노이즈가 있어야 걸음이 시작됨. 평균 행동만 쓰면 두 발을 디딘 채 체중만 옮기다 넘어짐. 학습은 항상 노이즈가 있는 상태로 진행되므로 이 결함이 보상에 드러나지 않음. mirror loss 0.5(학습 중 mirror_loss 0.005~0.008)로 정책이 거의 완전한 좌우 대칭이라 대칭 정지 자세에서 어느 발로 시작할지 정하지 못하는 것이 기여했을 가능성이 있음. **v10d 분석의 "대칭 때문이 아님" 결론(σ 0.03 노이즈 1/8)은 재출발을 덜 배운 정책에서 나온 것이라 이번 결과로 수정함.**
  - std 보행 gate: 0.25/0.30/0.35는 전 구간 8/8. 0.40은 2.75M 7/8 외에는 0/8이고, 속도가 0.365~0.375로 하한 0.38 미달(stop_restart 학습 중 0.40 퇴행).
  - 검증 스크립트: 세션 임시 폴더 `noise_eval.py`, `noise_window.py`.
- **v10d(`m3_e2e_v10d`, 4M) 결과: 0.40 m/s 통과(시뮬 nominal 목표 달성). walk_040에서 0.25/0.30/0.35/0.40 모두 8/8(2.25M, 2.5M) → stop_restart 진급. stop_restart는 0/8.**
  - **현재 최선 정책: `m3_e2e_v10d/M3_E2E/checkpoints/curriculum/best_walk_040.pt`(2.5M).** 다시 평가해도 0.40에서 8/8: 0.386 m/s, 포화 18.4%, 충격 1.70 BW, tilt RMS 4.8°, 최대 6.7°, 횡이탈 최대 4.5 cm. 걸음: cadence 4.38/s, 보폭 8.8 cm(0.40L). 자세: 발 간격 9.9 cm, 발끝 -5.7/-0.1°, 무릎 35°. 영상: `myeongyul_runs/m3_e2e_v10d/eval_best_walk_040_at_040/M3_gait.mp4`.
  - 충격 가중치 35의 효과: walk_040 전 구간에서 0.40 충격이 1.64~1.77로 유지됨(v10c 1.81~2.08). 0.40은 250k, 1.0M, 2.0M, 2.25M, 2.5M에 8/8.
  - stop_restart(36 s cycle: 걷기 → 감속 → 정지 → 10 s에 재출발, 3회 반복):
    - 2.75M: 36 s 완주와 구간 속도는 통과했지만, 정지 중 이동 8.6 cm(기준 ≤ 3 cm)로 8/8 실패.
    - 3.5~4.0M: 정지 중 이동은 1~2 mm로 해결됐지만, 8/8 모두 첫 재출발 직후(11.24~11.26 s) 넘어짐. 트레이스를 보면 재출발 때 두 발 모두 하중이 0.33 BW 이상으로 남아 발을 들지 못하고, 체중만 좌우로 옮기다가 앞으로 기울어(6.7° → 30°) 넘어짐.
    - 대칭 함정 가설 검증(4M 정책, cycle 0.35, seed 4개 × 2): 결정적 행동 0/8, 행동 노이즈 σ 0.03에서 1/8(두 번째 재출발 21.26 s에 넘어짐), 10 s에 hip pitch를 한 번 밀어도 0/8. 즉 대칭 때문이 아니라 정지 자세에서 걸음을 시작하는 능력이 없음.
    - stop_restart 학습 중 0.40 std는 3.0~3.5M에 속도 0.358~0.371로 퇴행했다가 3.75~4.0M에 0.385~0.388로 회복(포화 21~24%).
- **v10c(`m3_e2e_v10c`, 5M) 결과: walk_035(500k) → walk_0375(1.75M·2.0M 통과) → walk_040 진급. 0.40은 2.25M에 2/8까지 도달. 남은 실패는 착지 충격 하나.**
  - **당시 최선 정책: `m3_e2e_v10c/M3_E2E/checkpoints/curriculum/best_walk_0375.pt`(2.0M).** 0.25/0.30/0.35/0.375 모두 8/8. 0.375: 0.368 m/s, 포화 16%, 충격 1.70 BW, cadence 4.53/s, 보폭 8.1 cm, 걸음시간 CV 1.1%, 좌우 비대칭 0.2%, tilt RMS 4.5°. 자세: 발 간격 10.4 cm, 발끝 -3.6/-2.4°, 무릎 38°.
  - 0.40(walk_040): 포화 16~19%와 속도 0.377~0.386은 기준 안(포화 15, tracking 4.5 효과). 실패 원인은 2.25M 충격 6/8, 2.5M 이후 충격 8/8. 충격 p95가 1.81(2.25M) → 2.08(3.75M, 4.75M)로 학습할수록 상승하고 하위 속도도 충격 때문에 퇴행함(이전 run들과 같은 후반 충격 상승 패턴).
  - 0.40 최선 시점(2.25M) 영상: `myeongyul_runs/m3_e2e_v10c/M3_E2E/videos/gate_best.mp4`.
- **v10b(`m3_e2e_v10b`, 4M) 결과: 0.25/0.30/0.35 모두 8/8(500k, 750k 연속) → walk_040 진급. 자세까지 바른 첫 0.35 통과.**
  - **당시 최선 정책: `m3_e2e_v10b/M3_E2E/checkpoints/curriculum/best_walk_035.pt`(500k).** 0.35: 0.341 m/s, 포화 15%, 충격 1.65 BW, cadence 4.52/s, 보폭 7.5 cm(0.34L), 걸음시간 CV 2.0%, 좌우 비대칭 0.6%, 흔들림 0.8 cm, tilt RMS 3.6°. 자세: 발 간격 10.3 cm, 발끝 -1.4/-1.1°, 무릎 39°. 다시 평가해도 0.35 8/8. 영상: `myeongyul_runs/m3_e2e_v10b/eval_best_walk_035_at_035/M3_gait.mp4`.
  - 남은 개선점: swing clearance 1.1~1.3 cm(발을 낮게 듦)는 v10에서 clearance를 강화했는데도 변화가 없음.
  - walk_040(1.0~4.0M): 0.40은 0/8. 실패 원인은 포화 21~28%(8/8, hip pitch L22/R22, 허리 15, ankle pitch 13~16)와 일부 속도(0.372~0.389). 3.75M 이후에는 모든 속도에서 충격이 1.8~2.0으로 올라가며 하위 속도도 퇴행함.
- **v10(`m3_e2e_v10`, 5M) 결과: 다리 자세 문제(쪼그림·안짱·좁은 stance)는 해결됐고, 남은 실패 원인은 착지 충격 하나.**
  - curriculum: walk_025는 250k에 best, walk_030은 4.5M·4.75M 연속 통과 후 4.75M에 walk_035로 진급. 5M이 walk_035의 첫 평가.
  - 자세(`tools/leg_posture.py`, 4.75M 0.35 / v9d 2.75M 0.35): 지지 포함 평균 무릎 39.4° / 53.0°(기준 자세 30°), 발끝 L/R -1.2·-2.9° / -8.7·-9.9°, 발 간격 10.4 / 9.0 cm(기준 자세 10.5). 0.20도 무릎 41°, 발끝 ±0.6°, 간격 10.2 cm. 단, swing clearance는 1.3 cm로 늘지 않음(v9d 1.0~1.5).
  - 걸음(4.75M 0.35): 0.334 m/s, cadence 4.53/s, 보폭 7.4 cm(0.33L), 흔들림 0.9 cm, tilt RMS 3.3°(v9d 4.5°).
  - gate(4.75M): 0.20 8/8, 0.25 8/8, 0.30 6/8(충격 2건 실패), 0.35 7/8(충격 1건 실패). 포화 6~16%로 여유 있음. 5M: 모든 속도에서 충격(1.87~2.03 BW) 때문에 0/8. 무릎을 펴면서 착지가 딱딱해진 것으로 보임(v9d 0.35 충격 1.66~1.77).
- **v9d(`m3_e2e_v9d`, 5M) 결과: 긴 보폭으로 0.25/0.30/0.35 모두 8/8 통과(2.75M, 3.0M 연속) → walk_040 진급. 첫 0.35 전체 통과.**
  - **당시 최선 정책: `m3_e2e_v9d/M3_E2E/checkpoints/curriculum/best_walk_035.pt`(2.75M).** 0.35 m/s: cadence 4.14/s, **보폭 8.2 cm(0.37L)**, 포화 14~15%, 충격 1.77 BW, 횡이탈 ≤ 7 cm, 흔들림 0.7 cm, tilt RMS 4.5°, 좌우 비대칭 1.6%. 같은 정책을 다시 평가해도 0.35에서 8/8. 영상: `myeongyul_runs/m3_e2e_v9d/eval_best_walk_035_at_035/M3_gait.mp4`.
  - 사용자 질문 "보폭을 늘릴 수 없나"에 대한 답: 가능함. 포화 가중치 8 + 긴 보폭 cadence 목표(0.35에서 4.0/s) + 점진 curriculum 조합에서 v5(5.5/s, 6.3 cm, 포화 18%)보다 긴 보폭과 낮은 포화로 통과함.
  - 점진 curriculum 진행: walk_025는 1.0M, walk_030은 1.25M, walk_035는 2.75M에 best, 3.0M에 walk_040 진급.
  - walk_040(3.25~5M): 0.40은 0/8. 5M 기준 실패 원인은 속도 8/8(0.375~0.376, 하한 0.38에 미달)과 충격 6/8(약 1.81 BW). 포화는 19%로 기준 이내(4M에서는 22%). 하위 속도는 5M에 0.25/0.30 8/8, 0.35 6/8, 0.20 7/8.
  - 자세: hip yaw가 좌우 모두 -9~-12°로 대칭(발끝 방향 회전). L/R off 3.9/4.8 cm, feetΔx -0.5 cm로 약간의 비대칭이 다시 나타남.
- **v9b(`m3_e2e_v9b`, 4M) 결과: 명령 추종이 정확해지고 0.30을 처음 통과(3.75M, 4M에서 8/8). 0.35는 hip pitch 포화로 여전히 0/8.**
  - 4M 기준 명령 0.20/0.25/0.30/0.35에 실제 0.209/0.261/0.308/0.352. 횡이탈 최대 3~5 cm, 진행 방향 ±0.2°, 충격 1.53~1.58 BW, 흔들림 0.2 cm, L/R off 5.2/4.6 cm. gate 실패 원인은 포화뿐임(0.25: 20~21%로 경계, 0.35: 27~31%).
  - cadence는 0.35에서 6.1/s(목표 범위 5.2~6.9), 보폭 5.7 cm까지 올라갔지만 포화는 줄지 않음. 0.35 관절별 포화: hip pitch L30/R24, ankle pitch 16, 무릎 16, hip yaw 12~14, hip roll 10.
  - 포화 원인 분류: v9b의 hip pitch는 |dq| p95 4.1 rad/s에서도 허용 토크가 hold의 100%(속도 감소 없음). |tau| RMS가 hold의 0.69배(v5 0.53~0.59). 즉 v9(4.7/s)는 토크-속도 한계, v9b(6.1/s)는 빠른 다리 가감속 때문에 토크 자체의 한계에 걸림. 0.35를 통과한 v5(5.5/s)는 hip pitch 포화 12~13%.
  - 0.30 최선: `m3_e2e_v9b/M3_E2E/checkpoints/curriculum/best_walk_035.pt`(3.75M, 0.30만 8/8).
- **v9(`m3_e2e_v9`, 5M) 결과: 사용자가 지적한 세 가지(직진, 흔들림, 다리 오므림)는 해결됐고, 남은 병목은 0.35의 hip pitch 포화.**
  - 0.20 gate는 250k와 500k에 8/8로 walk_035 진급. walk_035는 4.5M 동안 0/8.
  - 5M 기준(0.35 / 0.20): 진행 방향 +0.1° / -0.1°, 횡이탈 최대 4 / 10 cm. 걸음당 흔들림 0.5 / 0.5 cm(v8 1.5 / 1.2), tilt RMS 4.2 / 5.0°. L/R off 5.1·4.9 / 5.1·5.0 cm(기준 자세 5.25, v8 4.6·4.0), feetΔx +0.1 cm.
  - 명령 추종이 생기기 시작함: 명령 0.20/0.25/0.30/0.35에 실제 0.230/0.273/0.315/0.355. 다만 낮은 속도는 과속(0.20, 0.25가 속도 기준 초과).
  - 0.35 실패 원인: 8개 trial 모두 포화(hip pitch L37/R34%, 무릎 약 20%, 허리 11%), 충격 초과 3개(1.79 BW 안팎). cadence는 0.35에서 4.71/s, 보폭 7.5 cm. 0.20에서는 cadence 5.0/s(목표 3.5)로 목표보다 빠름.
  - 비교: 0.35를 통과한 v5 500k는 cadence 5.5/s, 보폭 6.3 cm, hip pitch 포화 11~13%. 즉 0.35에서 hip pitch 포화를 20% 아래로 낮추려면 cadence가 약 5.5/s 이상이어야 할 가능성이 큼. v9의 0.35 목표(5.0/s ±15%)가 여전히 낮음.
- **v8(`m3_e2e_v8`, 5M) 결과: 0.20은 해결, 0.35는 실패.**
  - 0.20 gate는 250k와 500k에 8/8로 walk_035 진급. geometry 실패가 사라지고, 대칭·cadence 3.4/s·포화 4~6%를 유지함. **현재 0.20 최선: `m3_e2e_v8/M3_E2E/checkpoints/curriculum/best_walk_020.pt`(250k).**
  - walk_035 4.5M 동안 0/8. (1) 명령 추종 실패: 학습 중에도 명령 0.20~0.35의 실제 속도 차이가 0.04 m/s 안팎. 과속한 0.20 환경의 보상이 음수가 되는데도 한 속도로 걸음. (2) cadence가 3.1~3.2/s로 고정되고 속도는 보폭으로만 올림(0.34 m/s에서 보폭 11 cm = 0.5L). 그 결과 0.35에서 포화 30~34%, 충격 2.2~2.5 BW.
  - 포화 원인(`tools/saturation_regimes.py`, 0.35): v8은 hip pitch 포화의 67~77%가 swing 중이고 |dq| p95 5.1~5.2 rad/s(v5 500k는 3.5~3.8). 무릎은 |dq| p95 6.4 rad/s에서 허용 토크가 hold의 14%뿐(v5는 4.7 rad/s, 43%). 즉 **긴 보폭·낮은 cadence 걸음은 다리를 크게 휘두르느라 관절 속도가 토크-속도 한계를 넘음.** 0.35를 8/8 통과한 v5(cadence 5.5/s, 보폭 6.3 cm, 포화 18%)가 M3 서보에는 오히려 유리했음.
  - 해석: 사람 보행의 Froude 상사로 정한 cadence 목표 3.5/s는 0.20에서는 적절하지만 0.35~0.40에서는 M3 모터 포락선에 맞지 않음. 걸음 빈도는 속도에 따라 높아져야 함.
- **당시(v5) 확보된 최선 정책: `myeongyul_runs/m3_e2e_v5/M3_E2E/checkpoints/curriculum/best_walk_035.pt`(v5 500k).**
  - 0.20/0.25/0.30/0.35 모두 8/8. 실제 속도 0.200/0.247/0.296/0.349. 0.35 포화 18%, 충격 1.57 BW.
  - 한계: 초당 약 5.5걸음의 종종걸음(0.35 보폭 6.3 cm = 0.29L), 좌우 비대칭(두 발이 로봇 왼쪽으로 1.8 cm 치우침, 골반 yaw 약 6°).
- **0.40 m/s는 아직 한 번도 통과하지 못함**(v4, v5 모두 포화 27~35%로 0/8). 0.40을 학습하면 하위 속도의 포화도 20%를 넘어 퇴행함. 1차 분석으로는 물리적 한계가 아니라 걸음 방식(높은 cadence의 무릎 속도, 비대칭 자세, 착지 제동)이 주원인임. v6 결과로 다시 판단.
- 지금까지 밝혀진 걸음 문제와 v6/v7의 대응:

  | 문제 | 원인 | v6/v7 대응 |
  |---|---|---|
  | 종종걸음(초당 5.3~7.2걸음, 보폭 0.17~0.30L) | `gait_activity`가 착지 직후 1에서 매 스텝 4% 감쇠하고, 이 값이 tracking/progress/upright/stall에 곱해져 cadence가 높을수록 이득. 착지 보상도 cadence에 중립. | 목표 걸음 주기(1/3.5 s) 동안 `gait_activity` 유지. 목표보다 잦은 착지에 `cadence` 비용. |
  | 좌우 비대칭 걸음(학습할수록 악화) | 대칭을 직접 보는 reward가 없음. mirror loss 0.1은 약함. | 1초 평균 좌우 다리 관절각 차이에 `symmetry` 벌점. mirror_weight 0.5. scratch 시작. |
  | 순간 속도 판정 | 0.1 s 평활 속도에 오목한 quality/tracking/과속 벌점을 적용(효과는 작다고 확인됨) | v6의 EMA τ 0.6 s 판정은 scratch에서 걷기 발견을 막아 v7에서 0.1 s 평활로 되돌림 |
  | 명령 초과 속도 | v4 과속 벌점 버그(no-op) | v5에서 수정(절대 초과속도 0.10 m/s에서 quality 0). v7은 명령 ramp 이후에만 적용 |

## 확정된 결정 (사용자)

1. "최소 0.35 m/s"는 실기 기준. 시뮬에서는 0.40 nominal 통과와, robust 단계(10개 외란 프로필)에서 0.35 cycle gate 통과를 목표로 함.
2. 0.40에서도 gate 기준을 그대로 적용함(포화 ≤ 20% 등).
3. 통과 판정 속도는 0.25~0.40. 0.20은 학습 비중만 소량 유지하고 판정에서 제외(평가와 기록은 계속함).
4. v6는 버전 번호를 유지한 채 위 내용을 모두 반영하고, scratch로 학습함.
- 참고: 한때 "최고 속도 0.35"로 정하고 walk_040을 제거했으나(2026-12-22), 요구사항이 "최소 0.35"로 확인되어 위 결정으로 대체됨.


## 다음 작업

(2026-12-22 v10i 분석 후 사용자 요청으로 작업 중단, 다음 날 이어서 진행)

1. 재출발은 v10i로 대부분 해결됨(재출발 성공률 65~91%). 남은 gate 실패 원인 3가지 중 무엇부터 할지 결정:
   - (a) 남은 재출발 실패(1회당 10~35%): 코드 변경 없이 v10i를 이어 학습해 볼 수 있음:
     ```bash
     python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10i" \
       --config configs/m3_e2e_v10i.json train --transitions 5000000 --resume
     ```
   - (b) 착지 충격 p95 1.81~1.83(기준 1.8 근소 초과). cycle에서는 감속·재출발 걸음이 포함되어 std보다 충격이 큼.
   - (c) 0.40 std 속도 퇴행(0.369~0.380, 하한 0.38). stop_restart의 gate_all_speeds가 0.40 std 통과도 요구하므로 진급에 필요.
2. 정지 중 발끝 안쪽 회전(hip yaw -11~-14°) 미해결. 감속 마지막 걸음의 발 착지 방향 확인 필요.
3. best 선정: stop_restart 단계에서 rank가 gate 통과 수가 적은 1.5M을 골랐음. `criteria_rank` 순서 확인 필요.
4. 그 다음: robust 단계 → 설정 하나로 scratch부터 재현하는 기준 run.

## Run 요약

| run (`myeongyul_runs/…`) | config | 시작점 | 학습량 | 결과 요약 | 주요 체크포인트 |
|---|---|---|---|---|---|
| `m3_e2e_v2_scratch_1m` | v2 | scratch | 2M | 0.20 완주 8/8, gate 0/8(포화 54%, 충격 2.65 BW, 종종걸음) | – |
| `m3_e2e_v3_ft_from_v2_2m` | v3 | v2 2M `--init` | 2M | 0.20 gate 8/8(1.0M, 1.25M). walk_035에서 명령 추종 실패(0.20 명령에 0.334로 걸음), 0.35 포화 39% | `checkpoints/curriculum/best_walk_020.pt`(1.25M) |
| `m3_e2e_v3_scratch` | v3 | scratch | 2M | 0.20 gate 0/8(속도 0.226만 초과). 걸음 품질은 ft보다 좋음 | – |
| `m3_e2e_v4` | v4(과속 벌점 버그) | scratch | 6M | walk_035 전체 통과(4.75M), walk_040 0.40 0/8(포화). 0.20 속도 초과 | `checkpoints/curriculum/best_walk_035.pt`(4.75M) |
| `m3_e2e_v5` | v5 | v4 4.75M `--init`, `--stage walk_035` | 3M | 속도 정확도 개선, walk_035 전체 통과(500k). 보폭 보상 역효과, 0.40 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(500k, 현재 최선)** |
| `m3_e2e_v6` | v6 | scratch | 8M | 실패: 걷기를 발견하지 못하고 제자리 서기로 수렴(보폭 제곱 착지 보상 때문) | – |
| `m3_e2e_v7` | v7(reward_options 없음) | scratch | 1.5M(시험) | 실패: v6와 동일하게 걷기를 발견하지 못함 | – |
| `m3_e2e_v7_main` | v7 + reward_options | scratch | 8M | 0.20 gate 8/8(7.0M). cadence 3.3/s, 보폭 0.27L, 대칭 회복. 좁은 stance로 geometry 실패가 잦고, walk_035에서 방향 유지 붕괴(8M 0/8) | `checkpoints/curriculum/best_walk_020.pt`(7.0M) |
| `m3_e2e_v8` | v8 | v7_main 7M `--init`, walk_020 | 5M | 0.20 gate 8/8(250k, 500k). walk_035 0/8: 명령 추종 실패, cadence 3.2/s 고정·긴 보폭으로 0.35 포화 30~34%, 충격 2.2~2.5 | `checkpoints/curriculum/best_walk_020.pt`(250k) |
| `m3_e2e_v9` | v9 | v8 250k `--init`, walk_020 | 5M | 0.20 gate 8/8(250k, 500k). walk_035 0/8. 직진·흔들림·다리 간격 해결, 명령 추종이 생기기 시작함. 0.35 hip pitch 포화 34~37% | `checkpoints/latest.pt`(5M), `checkpoints/curriculum/best_walk_020.pt`(250k) |
| `m3_e2e_v9b` | v9b(v9 + cadence 목표 상향) | v9 5M `--init`, walk_035 | 4M | 명령 추종 정확, 0.30 8/8(3.75M, 4M). 0.35 hip pitch 포화 27~31%로 0/8 | `checkpoints/latest.pt`(4M), `checkpoints/curriculum/best_walk_035.pt`(3.75M) |
| `m3_e2e_v9c` | v9c(v9b + saturation 8, 0.35 cadence 5.5, 점진 curriculum) | v9b 4M `--init`, walk_030 | 보류(v9d 성공) | – | – |
| `m3_e2e_v9d` | v9d(saturation 8, 긴 보폭 cadence 3.5/4.0/4.5, 점진 curriculum) | v9 250k `--init`, walk_025 | 5M | **0.25/0.30/0.35 8/8(2.75M, 3.0M)**, walk_040 진급. 0.40은 속도 0.376(하한 미달)과 충격 경계로 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(2.75M, 현재 최선)**, `best_walk_040.pt` |
| `m3_e2e_v10` | v10 | v9d best_walk_035 `--init`, walk_025 | 5M | 자세 해결(무릎 39°, 발끝 ±3°, 간격 10.4 cm). walk_030 통과 후 4.75M에 walk_035 진급. 5M은 충격으로 0/8 | `checkpoints/latest.pt`(5M), `checkpoints/curriculum/best_walk_030.pt` |
| `m3_e2e_v10b` | v10b(v10 + impact 20) | v10 5M `--init`, walk_035 | 4M | **0.25/0.30/0.35 8/8(500k, 750k)** → walk_040. 0.40은 포화 21~28%로 0/8 | **`checkpoints/curriculum/best_walk_035.pt`(500k, 현재 최선)** |
| `m3_e2e_v10c` | v10c(v10b + saturation 15, tracking 4.5, walk_0375) | v10b best_walk_035 `--init`, walk_035 | 5M | **0.25~0.375 8/8(2.0M)** → walk_040. 0.40은 2.25M 2/8, 이후 충격으로 0/8 | **`checkpoints/curriculum/best_walk_0375.pt`(2.0M, 현재 최선)**, `best_walk_040.pt`(2.25M) |
| `m3_e2e_v10d` | v10d(v10c + impact 35) | v10c best_walk_0375 `--init`, walk_040 | 4M | **0.25~0.40 8/8(2.25M, 2.5M) → stop_restart.** stop_restart 0/8(정지 이동 → 재출발 실패) | **`checkpoints/curriculum/best_walk_040.pt`(2.5M, 현재 최선)** |
| `m3_e2e_v10i` | v10i(v10h + home 비용 상한 4) | v10h best_stop_restart(2.5M) `--init`, stop_restart | 3M | 결정적 재출발 성공률 65~91%(1.75M 이후), gate 최고 4/8(2.75M). 완주 후 실패는 충격 1.81~1.83. 정지 무릎 +12°로 개선, 발끝 안쪽 회전은 그대로 | `checkpoints/latest.pt`(3M), `best_stop_restart.pt`(1.5M) |
| `m3_e2e_v10h` | v10h(v10e + 정지 중 home 자세 비용 4.0) | v10e 4M `--init`, stop_restart | 3M | 결정적 cycle gate 첫 통과 trial(2.5M·2.75M 2/8, 재출발 성공률 62~71%), 3.0M 0/8. 정지 자세는 거의 그대로(비용 상한 결함) | `checkpoints/curriculum/best_stop_restart.pt`(2.5M) |
| `m3_e2e_v10g` | v10g(v10e + lead_cue 첫발 신호) | v10e 4M `--init`, stop_restart | 3M | 결정적 재출발 0/8. 첫발 신호를 학습하지 못함(신호 발 일치 우연 수준) | – |
| `m3_e2e_v10f_mirror01` / `_std002` / `_stdmax003` | v10e + mirror 0.1 / std 하한 0.02 / std 상한 0.03 | v10e 4M `--init`, stop_restart | 각 1M | 모두 결정적 재출발 0/8. 노이즈 의존 원인 재진단(위 참고) | – |
| `m3_e2e_v10e` | v10e(v10d + stop_restart cycle 100%) | v10d best_walk_040 `--init`, stop_restart | 4M | stop_restart 0/8. 정지는 해결, 결정적 평가에서 재출발 직후 넘어짐(노이즈 0.5배면 7/8). 0.40 속도 퇴행 | `checkpoints/latest.pt`(4M) |

- 코드 백업: `myeongyul_runs/code_snapshot_before_v{3,4,5,6,7,8,9,10}/`, `code_snapshot_before_v7_options/`. 각 버전 구현 직전의 `tools/m3_e2e.py`, `simulator/`, `rl/` 원본임. 코드를 수정할 때마다 fingerprint가 바뀌어 이전 run은 `--resume`할 수 없고, 해당 백업을 복원하면 다시 가능함.

## 분석 도구 (fingerprint 대상 아님, resume에 영향 없음)

| 도구 | 용도 | 사용법 |
|---|---|---|
| `tools/gait_metrics.py` | cadence, 보폭, 보폭/다리길이, 걸음시간 CV, 좌우 비대칭, 흔들림, 양발지지 | `python3 tools/gait_metrics.py <eval dir>` |
| `tools/posture_symmetry.py` | FK 기반 발 위치 치우침(feetΔx), 좌우 발 간격, 골반 yaw, 좌우 관절 평균각 | `python -I tools/posture_symmetry.py <run>/.plant/ <eval dir>` |
| `tools/saturation_regimes.py` | 포화가 지지/swing, hold/drive/brake 중 어디서 생기는지, 요구 토크 대비 허용 토크 | `python -B tools/saturation_regimes.py <work> "label\|actor.jit\|config.json\|speed"` |

- v5부터 평가 `metrics.csv`에 `cadence_hz`, `step_length_cm`, `step_time_cv_pct`, `step_lr_asymmetry_pct`가 자동 기록됨.
- 영상 카메라는 로봇 정면(azimuth 90)이라 화면 오른쪽이 로봇의 왼쪽(+x)임.

## Gate 지표 추이

0.20 m/s std gate, 8 trials 평균. 기준: 포화 ≤ 20%, 충격 ≤ 1.8 BW, 횡이탈 ≤ 10 cm, 속도 0.18~0.22 m/s.

| run | transitions | 통과 | 완주(s) | 속도 | 횡이탈(cm) | 최대기울기(°) | 포화(%) | 충격 p95(BW) | 양발지지(%) |
|---|---|---|---|---|---|---|---|---|---|
| v2 scratch | 250k | 0/8 | 0.9 | 0.107 | 0.1 | 30.8 | 14.9 | – | 99.9 |
| v2 scratch | 500k | 0/8 | 1.0 | 0.218 | 1.0 | 31.7 | 29.7 | – | 46.6 |
| v2 scratch | 750k | 0/8 | 1.8 | 0.253 | 3.3 | 31.3 | 44.0 | – | 34.4 |
| v2 scratch | 1.00M | 0/8 | 20.0 | 0.224 | 28.1 | 6.2 | 32.5 | 1.80 | 25.9 |
| v2 scratch | 1.25M | 0/8 | 20.0 | 0.222 | 46.9 | 6.8 | 39.9 | 1.92 | 21.3 |
| v2 scratch | 1.50M | 0/8 | 20.0 | 0.261 | 27.3 | 6.2 | 40.6 | 1.69 | 6.1 |
| v2 scratch | 1.75M | 0/8 | 20.0 | 0.239 | 3.1 | 6.0 | 46.4 | 2.50 | 0.7 |
| v2 scratch | 2.00M | 0/8 | 20.0 | 0.229 | 2.3 | 6.7 | 54.0 | 2.65 | 1.2 |
| v3 ft (v2 2M에서) | +250k | 0/8 | 20.0 | 0.226 | 1.6 | 4.4 | 28.1 | 1.65 | 9.4 |
| v3 ft | +500k | 0/8 | 20.0 | 0.215 | 19.0 | 4.6 | 20.8 | 1.76 | 13.1 |
| v3 ft | +750k | 0/8 | 20.0 | 0.210 | 15.8 | 4.9 | 16.7 | 1.55 | 19.8 |
| **v3 ft** | **+1.00M** | **8/8** | 20.0 | 0.216 | 5.5 | 5.4 | 14.3 | 1.66 | 17.1 |
| **v3 ft** | **+1.25M** | **8/8** | 20.0 | 0.212 | 5.1 | 5.9 | 14.3 | 1.64 | 18.3 |
| v3 ft (walk_035 진입 후, 0.20 명령 별도 eval) | +2.00M | 0/8 | 20.0 | **0.334** | 6.8(최대) | – | 22.9 | 1.68 | – |
| v3 scratch | 250k | 0/8 | 0.6 | 0.146 | 0.1 | 31.0 | 0.9 | – | 99.9 |
| v3 scratch | 500k | 0/8 | 0.7 | 0.146 | 0.7 | 30.9 | 9.9 | – | 57.9 |
| v3 scratch | 750k | 0/8 | 1.0 | 0.186 | 2.4 | 31.3 | 14.6 | – | 38.4 |
| v3 scratch | 1.00M | 0/8 | 1.6 | 0.217 | 2.8 | 31.3 | 11.3 | – | 44.4 |
| v3 scratch | 1.25M | 0/8 | 15.8 | 0.108 | 21.8 | 18.8 | 8.9 | 1.50 | 64.6 |
| v3 scratch | 1.50M | 0/8 | 20.0 | 0.235 | 15.8 | 6.0 | 13.0 | 1.71 | 33.9 |
| v3 scratch | 1.75M | 0/8 (속도만 실패) | 20.0 | 0.225 | 5.8 | 6.4 | 13.0 | 1.46 | 31.4 |
| v3 scratch | 2.00M | 0/8 (속도만 실패) | 20.0 | 0.226 | 3.5 | 5.6 | 13.3 | 1.44 | 26.2 |
| v4 scratch (2M까지 v3 scratch와 동일) | 2.25M | **8/8** | 20.0 | 0.212 | 4.7 | 5.6 | 11.6 | 1.41 | 26.9 |
| v4 scratch | 2.50M | **8/8** → walk_035 진급 | 20.0 | 0.212 | 2.8 | 5.8 | 10.0 | 1.51 | 26.2 |

v4 walk_035/walk_040 전체 속도 gate(명령 속도별 평균 실제 속도 / 통과):

| transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.35 포화(%) | 0.35 충격(BW) |
|---|---|---|---|---|---|---|
| 2.75M | 0.261 / 0 | 0.266 / 0 | 0.273 / 0 | 0.279 / 0 | 15.7 | 2.00 |
| 3.00M | 0.264 / 0 | 0.279 / 0 | 0.294 / 0 | 0.309 / 0 | 16.2 | 1.89 |
| 3.25M | 0.252 / 0 | 0.278 / 0 | 0.304 / 0 | 0.334 / 0 | 17.6 | 1.87 |
| 3.50M | 0.217 / 3 | 0.255 / 8 | 0.294 / 8 | 0.330 / 2 | 13.3 | 1.58 |
| 3.75M | 0.221 / 1 | 0.266 / 8 | 0.309 / 8 | 0.350 / 8 | 15.9 | 1.51 |
| 4.00M | 0.209 / 5 | 0.255 / 8 | 0.298 / 8 | 0.344 / 8 | 14.3 | 1.57 |

v4 4M 이후(6M까지 resume):

| transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 | 비고 |
|---|---|---|---|---|---|---|
| 4.25M | 0.208 / 3 | 0.260 / 8 | 0.306 / 8 | 0.355 / 8 | – | |
| 4.50M | 0.208 / 8 | 0.257 / 8 | 0.308 / 8 | 0.357 / 8 | – | 전체 통과 1회 |
| **4.75M** | **0.212 / 8** | **0.261 / 8** | **0.308 / 8** | **0.357 / 8** | – | 전체 통과 2회 → walk_040 |
| 5.00M | 0.218 / 8 | 0.262 / 8 | 0.309 / 8 | 0.357 / 8 | 0.404 / 0 (포화 28%) | |
| 5.25M | 0.221 / 0 | 0.265 / 8 | 0.314 / 8 | 0.363 / 5 | 0.409 / 0 (포화 30%) | |
| 5.50M | 0.218 / 0 | 0.266 / 8 | 0.314 / 8 | 0.364 / 0 | 0.408 / 0 (포화 27%) | |
| 5.75M | 0.217 / 0 | 0.262 / 8 | 0.310 / 8 | 0.360 / 0 | 0.406 / 0 (포화 30%) | |
| 6.00M | 0.220 / 1 | 0.263 / 8 | 0.311 / 8 | 0.362 / 0 (포화 24%) | 0.408 / 0 (포화 29%) | |

v5 전체 속도 gate(실제 속도 / 통과, 괄호는 cadence/s와 보폭 cm):

| v5 transitions | 0.20 | 0.25 | 0.30 | 0.35 | 0.40 |
|---|---|---|---|---|---|
| 250k | 0.201 / 8 (5.8, 3.5) | 0.249 / 8 | 0.295 / 8 | 0.344 / 8 (5.3, 6.5) | – |
| **500k** | **0.200 / 8** (6.2, 3.2) | **0.247 / 8** | **0.296 / 8** | **0.349 / 8** (5.5, 6.3) | – → walk_040 진급 |
| 1.00M | 0.199 / 8 | 0.247 / 8 | 0.296 / 8 | 0.348 / 1 (포화 21%) | 0.393 / 0 (포화 29%) |
| 2.00M | 0.196 / 8 | 0.245 / 8 | 0.295 / 0 (포화 21%) | 0.346 / 7 | 0.391 / 0 (포화 27%) |
| 3.00M | 0.199 / 8 (7.2, 2.8) | 0.245 / 0 (포화 21%) | 0.296 / 0 (포화 22%) | 0.347 / 0 (6.4, 5.5, 포화 23%) | 0.393 / 0 (6.1, 6.4, 포화 30%) |

v3 ft의 0.35 m/s std gate(walk_035 단계, 기준 속도 0.33~0.37):

| run | transitions | 통과 | 속도 | 횡이탈(cm) | 포화(%) | 충격 p95(BW) | 양발지지(%) |
|---|---|---|---|---|---|---|---|
| v3 ft | +1.25M (walk_020 종료) | 0/8 | 0.217 | 6.6 | 13.9 | 1.57 | 21.1 |
| v3 ft | +1.50M | 0/8 | 0.278 | 2.8 | 14.2 | 1.58 | 22.1 |
| v3 ft | +1.75M | 0/8 | 0.353 | 10.7 | 30.7 | 1.87 | 23.2 |
| v3 ft | +2.00M | 0/8 | 0.364 | 11.3 | 39.1 | 1.48 | 28.0 |

## 작업 로그

### 2026-12-21 · Codex
- v2 reward로 scratch PPO 1M transitions 학습. 750k~1M 구간에서 20초 완주를 처음 달성(8/8). 횡이탈과 포화가 기준을 초과해 gate는 0/8.
- 다음 단계로 같은 설정에서 2M까지 연장을 권장함.

### 2026-12-21 · Claude
- 2M까지 연장 완료. 명령:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v2_scratch_1m" \
    --config configs/m3_e2e_v2.json train --transitions 2000000 --resume
  ```
- 결과(위 표): 횡이탈은 해결됐지만 포화와 충격이 악화됨. 2M 관절별 포화율: 무릎 L55/R52%, hip pitch L36/R25%, hip roll L26/R37%. 1M 때는 무릎 21/14%.
- v2 reward 진단(`simulator/reward.py`):
  - `alternating_step`(0.5)은 dt를 곱하지 않고 착지마다 지급됨. step_quality가 swing 0.25 s에서 포화하므로, 초당 4회 이상 착지하면 초당 보상이 최대가 되어 종종걸음을 억제하지 못함.
  - `single_support`(1.2)가 양발 지지를 사실상 없앴고, 그 결과 매 착지 충격이 커짐.
  - `saturation`(0.7·dt)은 초당 약 -0.3으로 tracking(초당 최대 3.5)에 비해 무시할 수준. `impact`(0.55·dt, 1.8 BW 초과분)는 착지 보상보다 약 25배 작음.
  - best 선정에 쓰는 `gait_rank`/`rank`는 포화와 충격을 보지 않아서 2M이 best로 선정됨.
- 코드 변경. v1/v2 동작은 유지했고, 변경 전 원본은 `myeongyul_runs/code_snapshot_before_v3/`에 백업:
  - `simulator/reward.py`: `reward_version: 3` 추가. v2 항목은 그대로 두고 tracking 폭 0.075→0.05, step_time 0.25→0.35 s, impact 기준 1.8→1.5 BW, saturation을 0.25·평균 + 0.75·최대 관절로 변경.
  - `simulator/m3_env.py`: v2의 고정 목표 슬롯/접촉 상태를 v3에서도 사용(`>= 2`).
  - `rl/evaluation.py`: `criteria_rank` 추가. trial별로 충족한 gate 기준 비율, 포화 초과, 충격 초과를 반영하며 v3의 best 선정에 사용.
  - `tools/m3_e2e.py`: version 3 허용, `train --init <checkpoint.pt>` 추가(다른 run의 actor/critic 가중치로 새 run 시작, optimizer는 새로 생성, schema와 action scale이 일치해야 함).
  - `configs/m3_e2e_v3.json`: v2 대비 `reward_version` 3, saturation 0.7→3.0, impact 0.55→10.0, single_support 1.2→0.6.
  - 주의: 이 수정으로 fingerprint가 바뀌어 v2 run은 더 이상 `--resume`할 수 없음. 백업을 복원하면 다시 가능.
- v3 fine-tune 시작:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" \
    --config configs/m3_e2e_v3.json train --transitions 1000000 \
    --init "$PWD/myeongyul_runs/m3_e2e_v2_scratch_1m/M3_E2E/checkpoints/latest.pt"
  ```
- gate 지표 표 생성 스크립트(run 디렉터리에서 실행):
  ```bash
  cd myeongyul_runs/<run>/M3_E2E && python3 - <<'EOF'
  import csv,glob,statistics as s
  for d in sorted(glob.glob("evaluations/transitions_*")):
      try: rows=list(csv.DictReader(open(d+"/curriculum_gate/metrics.csv")))
      except FileNotFoundError: continue
      m=lambda k: s.mean(float(r[k]) for r in rows if r[k] not in ("","None")) if any(r[k] not in ("","None") for r in rows) else float("nan")
      print(d[-9:], f"{sum(r['passed']=='True' for r in rows)}/8", *(f"{m(k):.3f}" for k in ("duration","actual_m_s","max_lateral_m","max_tilt_deg","max_saturation_pct","whole_impact_p95_bw","double_support_pct")))
  EOF
  ```
- v3 fine-tune 완료(+1M, 약 3분). 결과는 위 표와 같고, +1M에서 gate 8/8 통과. 0.35 m/s reference는 0/8(20초 완주, 속도 0.222, 포화 16.6%).
  - 해석: 포화 54%→14%, 충격 2.65→1.66 BW, 양발 지지 1%→17%, 착지 수 147→133회/20초. 종종걸음이 완화되면서 모든 기준이 충족됨.
  - 영상: `myeongyul_runs/m3_e2e_v3_ft_from_v2_2m/M3_E2E/videos/gate_latest.mp4`(0.20 m/s), `latest.mp4`(0.35 m/s)

### 2026-12-22 · Claude
- 사용자가 v3 run을 2M까지 resume 실행했고, Claude는 모니터링 후 분석함.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" \
    --config configs/m3_e2e_v3.json train --transitions 2000000 --resume
  ```
- +1.25M에서 0.20 gate 8/8을 재통과해 walk_035로 자동 진입. walk_035에서는 0.35 속도는 맞췄지만 포화가 14→39%로 증가함. 또 정책이 명령을 무시하고 한 속도로 걸음(0.20 명령에 0.334 m/s). 원인 추정: progress가 명령 이상에서 포화, 0.20 비중 25%, gate가 0.35만 평가.
- 0.20 명령 별도 평가 명령(출력은 임시 폴더):
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_ft_from_v2_2m" eval \
    --actor myeongyul_runs/m3_e2e_v3_ft_from_v2_2m/M3_E2E/checkpoints/latest_actor.jit --speed 0.2 --output <dir>
  ```
- 2M에서 0.35 실패 원인: 8개 trial 모두 포화 초과, 7개는 횡이탈 초과도 겹침. 속도, 방향, 충격은 통과.
- v3 scratch 2M(사용자 실행) 완료 후 분석. 명령:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v3_scratch" \
    --config configs/m3_e2e_v3.json train --transitions 2000000
  ```
  결과는 위 표 참고. 2M에서 8개 trial 모두 속도(0.223~0.227)만 실패. curriculum은 walk_020에 머묾.
- v4 구현(코드 수정 전 원본은 `myeongyul_runs/code_snapshot_before_v4/`에 백업). 이 수정으로 v3 run들도 fingerprint가 바뀌어 resume 불가.
  - `simulator/reward.py`: `reward_version: 4` = v3 + 과속 벌점. `quality = clip(p,0,1) - clip((p-1)/0.5,0,1)`(p = 평활 전진속도/명령). 명령의 110% 속도면 0.8, 150% 이상이면 0. quality는 tracking, progress, upright, 착지 보상에 곱해지므로 과속하면 보상 전반이 줄어듦.
  - `tools/m3_e2e.py`: config에 `gate_all_speeds: true`가 있으면 해당 단계에서 학습하는 모든 보행 속도(0 제외, std, nominal)를 평가하고, **가장 낮은 통과율**로 curriculum 진급과 단계별 best를 판정. 진행 출력에 `all speeds 0.20:x/8 ...`가 표시되고 `summary.json`의 `latest_curriculum_gate.all_speeds`에도 기록됨. version 3 이상은 best 선정에 `criteria_rank`를 사용. `eval --speed`에 0.25와 0.3 추가.
  - `configs/m3_e2e_v4.json`: reward 가중치는 v3와 동일. curriculum 속도:
    - walk_035 = 0.2×2, 0.25, 0.3, 0.35×2
    - walk_040 = 0.2, 0.25, 0.3, 0.35, 0.4×2
    - stop_restart = 0, 0.2, 0.25, 0.3, 0.35, 0.4
    - robust = 0, 0.1, 0.2, 0.25, 0.3, 0.35, 0.4×2
  - `configs/m3_e2e_v4_smoke.json` 추가. smoke test 통과 항목: 기본 config, 0.35 단계에서 네 속도 gate 경로, resume, eval 0.25.
- v4 scratch 4M(사용자 실행) 완료 후 분석. 결과는 위 표 참고. walk_020 통과(2.25M, 2.5M) 후 walk_035에서 0.25/0.30/0.35는 8/8, 0.20은 5/8.
  - 3.75M에서 0.20의 실패 7건은 모두 속도 0.220~0.223(상한 0.22 초과). 4M에서 실패 3건은 모두 횡이탈 10.1~10.8 cm.
  - v4 과속 벌점 버그 발견: `progress`가 이미 `clip(..., -1, 1)`된 값이라 `clip((progress-1)/0.5,0,1)`이 항상 0임. 그래서 v4 reward는 실질적으로 v3와 같고, 2M까지 수치가 v3 scratch와 완전히 동일함. 명령 추종 회복은 중간 속도 curriculum과 0.20 비중 확대의 효과임. 원인은 Claude가 공식을 따로 계산해 검증했을 뿐 실제 reward 코드 경로로 확인하지 않았기 때문. v5에서 수정함(v4 코드는 재현성을 위해 유지).
- 걸음 품질 분석(v4 4M 정책, `tools/gait_metrics.py` 추가. fingerprint 대상이 아니라 resume에 영향 없음). 다리 길이 L = 0.22 m(엉덩이에서 발바닥까지).

  | 명령 | 실제 | cadence | 보폭 | 보폭/L | 걸음시간 CV | 좌우 비대칭 | 양발지지 | tilt RMS |
  |---|---|---|---|---|---|---|---|---|
  | 0.20 | 0.209 | 5.59/s | 3.7 cm | 0.17 | 5.3% | 5.7% | 27% | 4.2° |
  | 0.25 | 0.255 | 5.48/s | 4.7 cm | 0.21 | 8.5% | 13.5% | 28% | 4.4° |
  | 0.30 | 0.298 | 5.41/s | 5.5 cm | 0.25 | 6.3% | 8.7% | 31% | 4.6° |
  | 0.35 | 0.344 | 5.30/s | 6.5 cm | 0.30 | 6.2% | 10.4% | 31% | 4.9° |
  | (v2 2M, 0.20) | 0.229 | 7.47/s | 3.1 cm | 0.14 | 6.9% | 2.1% | 13% | 3.8° |

  - cadence가 속도와 무관하게 초당 약 5.4걸음으로 고정돼 있고, 속도는 보폭으로만 조절함. Froude 수 기반 동역학 유사성(Alexander)으로 추정한 자연스러운 보행은 0.20에서 보폭 약 0.35L·초당 약 2.6걸음, 0.35에서 약 0.5L·초당 약 3.3걸음. 즉 보폭은 절반, cadence는 약 2배 수준.
  - 원인 추정: 착지 보상이 `착지당 min(swing/0.35s, 1)`이라, 초당 보상은 swing 시간 비율에만 비례하고 cadence와는 무관함. 그래서 긴 보폭을 선호할 유인이 없음. clearance 벌점도 발 높이 2.5 cm 미만만 봄.
  - 외란 강건성(아직 학습하지 않은 robust 프로필, 프로필당 8 trial, 통과/완주):

    | 프로필 | 0.35 | 0.20 |
    |---|---|---|
    | nominal | 8/8, 8/8 | 5/8, 8/8 |
    | impact(2 N, 0.1 s) | 8/8, 8/8 | 4/8, 8/8 |
    | delay | 8/8, 8/8 | 7/8, 8/8 |
    | friction | 8/8, 8/8 | 8/8, 8/8 |
    | backlash | 8/8, 8/8 | 7/8, 8/8 |
    | low_voltage | 8/8, 8/8 | 6/8, 8/8 |
    | mount | 8/8, 8/8 | 3/8, 8/8 |
    | weak_drive | 0/8(포화 22.7%), 8/8 | 7/8, 8/8 |
    | drop | 7/8, 7/8 | 4/8, 7/8 |
    | bias | 3/8, 7/8(횡이탈 최대 37 cm) | 1/8, 8/8 |

    0.20의 실패는 대부분 횡이탈 10~12 cm. 넘어진 경우는 160 trial 중 bias 1회, drop 2회뿐임.
  - 개선 후보(현재 run이 끝난 뒤, v5에서 과속 버그 수정과 함께):
    - 속도에 비례하는 보폭 목표, 또는 cadence 상한 shaping.
    - 착지 보상을 보폭(착지 시 발의 전후 간격)에 비례하도록 변경.
    - 걸음 품질 지표(cadence, 보폭, 걸음시간 CV, 좌우 비대칭)를 평가 CSV에 기록(통과 기준이 아닌 모니터링용).
- v4 6M resume(사용자 실행) 완료 후 분석. 결과는 위 표 참고. walk_035 전체 통과(4.5M, 4.75M) 후 walk_040에서 0.40은 매번 0/8(포화 27~30%), 하위 속도 퇴행.
  - 6M 실패 원인: 0.40은 8건 모두 포화. 0.35도 8건 모두 포화. 0.20은 속도 초과 6건, 횡이탈 1건.
  - 0.35 관절별 포화 비교(4.75M → 6M): 허리 11→19%, 왼쪽 무릎 15→24%, 왼쪽 hip pitch 10→19%, 왼쪽 ankle pitch 11→19%. 0.40 학습이 0.35 걸음도 더 거칠게 만듦.
  - 걸음 지표(`tools/gait_metrics.py`): 0.40에서 초당 5.13걸음, 보폭 8.0 cm(0.36L), 걸음시간 CV 4.3%.
- v5 구현(코드 수정 전 원본은 `myeongyul_runs/code_snapshot_before_v5/`에 백업. 이 수정으로 v4 run도 resume 불가):
  - `simulator/reward.py` `reward_version: 5`:
    - (a) 과속 벌점 수정: `quality -= clip((평활속도 - 명령)/0.10, 0, 1)`. gate 허용오차처럼 절대값 기준이고, 0.02 m/s 빠르면 quality 20% 감소. v4의 no-op 코드는 재현성을 위해 그대로 둠.
    - (b) 착지 보상을 swing 시간 대신 보폭 기준으로: `stride = clip(보폭/목표, 0, 1)^2`, 목표 = max(명령, 0.1)/`gait_cadence_hz`. 보폭은 착지 순간 뒷발에서 착지발까지의 전진 거리(월드 -y, 발바닥 중심 framepos). 제곱 credit이라 같은 속도에서 초당 보상 ≈ v²/(cadence·목표²)가 되어 cadence가 높을수록 손해임.
  - `rl/evaluation.py`: metrics.csv에 `cadence_hz`, `step_length_cm`, `step_time_cv_pct`, `step_lr_asymmetry_pct` 추가(모니터링용, 통과 기준 아님).
  - `tools/m3_e2e.py`: version 5와 `gait_cadence_hz`(1~8) 검증 추가. `train --stage <name>`으로 새 run을 지정한 curriculum 단계부터 시작(`--init`과 함께 사용, `--resume`과는 함께 쓸 수 없음). contract.json에 `start_stage` 기록.
  - `configs/m3_e2e_v5.json` = v4 + `reward_version` 5, `gait_cadence_hz` 3.5, `alternating_step` 0.5→0.8. `configs/m3_e2e_v5_smoke.json` 추가.
  - 검증(v4 4.75M 정책을 v5 환경에서 실제로 걷게 함):
    - 착지 시 보폭은 0.20에서 3.5 cm, 0.35에서 6.4 cm이고 음수는 0%. 좌우 접촉과 발 위치 순서가 일치함. 착지당 보상은 약 0.3.
    - 같은 rollout에서 v4와 v5를 비교하면, 과속 0~0.02일 때 진행 보상이 0.885배, 0.02~0.05일 때 0.779배로 기대값과 일치.
    - smoke test 통과: `--init`/`--stage`, 걸음 지표 열 기록, `--resume`과 `--stage`를 함께 쓰면 거부.
- v5 3M(사용자 실행) 완료 후 분석. 결과는 위 표 참고. 과속 벌점 수정은 성공(모든 속도에서 실제 속도가 명령 이하), 보폭 보상은 역효과(cadence 증가, 보폭 감소), 0.40은 0/8(포화 27~35%). walk_035는 250k와 500k에서 전체 통과해 500k에 진급.
  - 0.35 관절별 포화(v5 500k → 3M): 허리 14→20%, 왼쪽 무릎 18→23%, 오른쪽 hip pitch 13→21%, 오른쪽 ankle pitch 14→21%. 0.40(3M): 무릎 L30%, hip pitch R29%, 허리 26%.
  - `tools/gait_metrics.py`의 라벨 출력 버그(상대경로) 수정. 평가 CSV의 cadence와 보폭은 이 도구 결과와 일치함.
- 결정: 최고 속도 0.35 m/s(사용자). v6 구현(원본은 `myeongyul_runs/code_snapshot_before_v6/`에 백업. 이 수정으로 v5 run도 resume 불가).
  - v5 원인 추정 정정: 검증 rollout에서 0.1 s 평활 속도의 표준편차는 0.004~0.008 m/s에 불과해서, "한 걸음 안의 속도 변동 벌점" 효과는 작음. 대신 v2부터 있던 `gait_activity`(교대 착지 후 매 스텝 4% 감쇠)가 tracking/progress/upright/stall에 곱해져 cadence를 높일수록 이득이었음. v5 정책 기준 평균 0.85였고, 초당 3.5걸음으로 걸으면 약 0.77로 떨어짐.
  - `simulator/reward.py` `reward_version: 6`(v5 위에 추가):
    - tracking, quality, 과속 벌점을 `stride_forward`(전진속도 EMA, τ 0.6 s)로 판정. `min(progress,0)`의 역주행 판정은 기존 0.1 s 평활 속도를 유지.
    - `gait_activity`: 교대 착지 후 1/`gait_cadence_hz` 동안 1로 유지하고, 다음 한 주기 동안 선형으로 0까지 감소.
    - 새 reward 항목 `cadence`: 교대 착지마다 `-clip(1 - 착지간격·gait_cadence_hz, 0, 1)`(dt 미적용, 가중치 0.5). 착지 간격은 이전 착지 이후의 실제 경과 시간.
  - `simulator/m3_env.py`: 상태 `stride_forward`, `since_landing`, `since_alternate` 추가(reset과 snapshot 포함).
  - `tools/m3_e2e.py`: version 6과 reward 키 `cadence` 허용.
  - `configs/m3_e2e_v6.json`: v5 + `reward_version` 6, `cadence` 0.5. walk_040 제거, 모든 속도 상한 0.35. curriculum:
    - walk_020 = 0.2
    - walk_035 = 0.2×2, 0.25, 0.3, 0.35×2
    - stop_restart = 0, 0.2, 0.25, 0.3, 0.35×2
    - robust = 0, 0.1, 0.2, 0.25, 0.3, 0.35×2
  - `configs/m3_e2e_v6_smoke.json` 추가.
  - 검증(v5 500k 정책을 v6 환경에서 같은 rollout으로 비교):
    - `cadence` 항목이 기대값과 오차 0으로 일치(0.20: 초당 6.2걸음일 때 착지당 -0.216, 0.35: 5.6걸음일 때 -0.186). 처음 구현에서 착지 간격을 한 스텝 짧게 계산하는 off-by-one을 발견해 수정함.
    - EMA 속도의 표준편차는 0.001~0.002로 0.1 s 평활(0.004~0.008)보다 작음. `gait_activity`는 v5 평균 0.85에서 v6 1.00으로 바뀜.
    - smoke test 통과: `--init`/`--stage`, walk_035에서 stop_restart로 진급, 36 s cycle gate, `reward_cadence` 로깅, resume.
- 좌우 비대칭 분석(`tools/posture_symmetry.py` 추가. 평가 트레이스의 qpos로 FK 계산):
  - 영상 카메라는 azimuth 90으로 로봇 정면에서 촬영함. 화면 오른쪽 = +x = 로봇의 왼쪽(왼다리 x = +0.052).
  - 미러 규칙 검증: hip roll/yaw와 ankle roll의 mirror sign은 +1이고, FK에서 같은 값을 넣으면 좌우 발이 정확히 거울 대칭으로 움직임. 즉 설정 오류가 아니라 학습된 걸음임.
  - 추이(feetΔx = 두 발 중점 - 골반 x; 대칭이면 L/R off는 각각 5.25 cm):

    | run/eval | feetΔx | L off | R off | hip yaw L/R | hip roll L/R | ankle roll L/R |
    |---|---|---|---|---|---|---|
    | v2 2M | +0.27 | 6.5 | 6.0 | +2.5/+1.3 | -3.5/-2.4 | +2.1/+4.8 |
    | v3 ft 1.25M | +0.06 | 5.7 | 5.6 | +4.0/+4.0 | -0.5/-1.1 | -0.4/+1.9 |
    | v3 scratch 2M | +0.59 | 5.5 | 4.3 | +8.6/+6.5 | -0.5/+2.9 | +0.1/-1.0 |
    | v4 2.5M | +0.65 | 5.3 | 4.0 | +10.2/+8.3 | +0.4/+3.9 | -0.7/-1.1 |
    | v4 4.75M | +1.78 | 6.8 | 3.3 | +13.4/-1.5 | -3.0/+4.8 | +2.0/-2.2 |
    | v4 6M | +2.55 | 7.4 | 2.3 | +12.2/-6.9 | -5.5/+7.4 | +2.3/-4.1 |
    | v5 500k(v6 시작점) | +1.77 | 6.7 | 3.1 | +14.4/+0.1 | -3.3/+4.5 | +2.5/-1.8 |
    | v5 3M | **+4.08** | 8.8 | **0.6** | +20.1/-7.0 | -10.7/+10.2 | +7.9/-6.0 |

  - 골반 yaw도 v5에서 +5~7°(정면 기준으로 로봇 왼쪽을 향함).
  - 원인 추정: reward에 좌우 대칭이나 발 위치 대칭을 직접 보는 항목이 없음. mirror loss(가중치 0.1)는 equivariance만 약하게 유도하고, v5 학습 동안 0.042→0.08로 증가함. 그래서 비대칭 걸음이 하나의 안정 해로 자리잡고 curriculum을 이어갈수록 누적됨.
  - 영향 가능성: 오른발이 골반 중심선 아래로 들어와 지지 기반이 좁아짐. 관절 포화도 좌우가 비대칭(v5 3M 0.40: 왼쪽 무릎 30% vs 오른쪽 11%, 오른쪽 hip pitch 29% vs 왼쪽 21%)이라 0.40 포화의 원인 중 하나일 수 있음.
- v6 업데이트(버전 번호 유지, v6로 학습한 run이 아직 없음):
  - `simulator/reward.py`: 새 reward 항목 `symmetry` = `-mean(min((EMA_1s(q_L - q_R)/0.10 rad)^2, 4))`. 대상은 다리 6쌍(hip yaw/roll/pitch, 무릎, ankle pitch/roll)이고 mirror sign이 모두 +1이라 대칭이면 차이 평균이 0. 가중치 0.5, dt 적용.
  - `simulator/m3_env.py`: 상태 `symmetry_ema`(n×6) 추가(reset과 snapshot 포함). `tools/m3_e2e.py`: v6 reward 키에 `symmetry` 추가.
  - `configs/m3_e2e_v6.json`, `configs/m3_e2e_v6_smoke.json`: `symmetry` 0.5, `mirror_weight` 0.1→0.5.
  - 시작점을 v5 500k에서 scratch로 변경(v5 500k는 이미 feetΔx +1.8 cm이고 종종걸음 습관이 있음).
  - 검증(v6 환경, 0.20 m/s rollout, 1초 EMA 기준 L-R 평균):
    - v5 500k: hip yaw +13.2°, hip roll -6.7°, hip pitch +8.7°, knee +3.5°, ankle pitch -11.5°, ankle roll +4.4°. symmetry 항목 -1.05/s.
    - v3 scratch best_walk_020: +3.0°, -3.6°, -0.4°, +3.4°, -3.5°, +1.3°. symmetry 항목 -0.13/s.
    - FK 자세 분석(`tools/posture_symmetry.py`)과 일치. smoke test 통과(scratch 시작, resume, `reward_symmetry` 로깅).
  - `tools/posture_symmetry.py` 추가(fingerprint 대상 아님).
- 요구사항 변경: 최소 0.35 m/s(사용자 전달, 원문 "최소 35m/s"를 0.35 m/s로 해석). 결정이 필요한 사항:
  1. "최소 0.35"의 조건: 시뮬 nominal인지, 실기인지, 외란 프로필(weak_drive, low_voltage 등) 포함인지.
  2. 0.40 gate 기준: 포화 ≤ 20%를 유지할지(현재 0.40의 병목은 포화 27~35%).
  3. 필요한 속도 범위: 0.20을 gate에 계속 둘지.
  4. v6 진행 방식: walk_040을 다시 넣고 바로 학습할지, 0.35 상한으로 먼저 학습할지. 0.40 실현 가능성 분석(모터 포락선)을 병행할지.
  5. 0.40이 포락선을 넘는다면: 기구 변경 후보(H2/ANK-D), 기준 완화, 목표 하향 중 선택.
- 결정 반영(v6, 버전 번호 유지):
  - `tools/m3_e2e.py`: curriculum 단계에 선택 옵션 `gate_speeds` 추가. `gate_all_speeds`일 때 이 목록의 속도만 통과 판정에 쓰고, 나머지 학습 속도는 평가와 기록만 함. 검증 규칙: 학습 속도의 부분집합이고 0 제외, std 단계는 gate_speed를 포함해야 함.
  - `configs/m3_e2e_v6.json`, `configs/m3_e2e_v6_smoke.json` curriculum(속도 / gate):
    - walk_020: 0.2 / 0.2
    - walk_035: 0.2, 0.25, 0.3, 0.35×3 / 0.25, 0.3, 0.35
    - walk_040: 0.2, 0.25, 0.3, 0.35×2, 0.4×2 / 0.25~0.4
    - stop_restart: 0, 0.2, 0.25, 0.3, 0.35×2, 0.4 / cycle 0.35 + 0.25~0.4
    - robust: 같은 속도, 10개 프로필 / cycle 0.35 + 0.25~0.4
  - smoke test 통과: gate 표시와 판정에서 0.20 제외, 0.20 평가는 command_summary에 기록, walk_035→walk_040 진급, 잘못된 gate_speeds 거부.
  - 참고(네이티브 모터 모델 `sensor_plant.cpp`): "포화"는 PD 요구 토크(raw)가 허용 토크(속도에 따른 토크-속도 곡선, 정지 hold, 역방향 brake)를 넘은 서브스텝의 비율임. 즉 물리적으로 필요한 토크라기보다 정책이 목표 각도를 공격적으로 주는 정도에도 좌우됨.
- 0.40 실현 가능성 1차 분석(`tools/saturation_regimes.py`. 1 seed, 2 env, 10 s rollout이라 대략적인 지표임). 대상: v5 3M(walk_040 학습)의 0.40과 0.35, v5 500k의 0.35.
  - 포화는 대부분 지지 중에 발생(85~100%). 예외는 왼쪽 hip pitch로 swing이 약 70%.
  - 정지 hold 한계에서의 포화는 0~2%뿐임. **정지 토크(체중 지지)는 충분함.**
  - 대부분 토크-속도 곡선 구간(drive)에서 발생. 무릎 |dq| p95가 0.40에서 5.6 rad/s이고, 그 속도에서 허용 토크는 hold의 29%뿐임(0.35/v5 500k: 4.7 rad/s, 43%). 즉 높은 cadence로 지지 중 무릎을 빠르게 굽혔다 펴는 걸음이 토크-속도 한계에 걸림.
  - 오른쪽 hip roll의 demand/cap이 0.40에서 4.4, 0.35에서 3.4로 큼. 좌우 비대칭 자세(오른쪽 hip roll +10°)를 유지하느라 생기는 포화로 보임.
  - ankle pitch 포화는 92~100%가 제동(brake) 구간, 즉 착지 충격 흡수 중.
  - 허리(torso_yaw) 포화 15~27%는 지지 중 drive 구간. 빠른 다리 휘두름으로 생기는 yaw 반작용을 상쇄하는 중으로 보임.
  - |tau| RMS는 hold의 0.5~0.7배로, 평균 토크 사용률이 높은 편임.
  - 결론: 0.40 포화는 걸음 방식(cadence, 무릎 속도, 비대칭, 착지)에서 오는 부분이 커서, 아직 물리적 한계라고 볼 근거는 없음. v6가 겨냥하는 개선 방향과 일치함. 확정 판단은 v6의 walk_040 결과, 필요하면 궤적 최적화로 할 것.
- PROGRESS.md 정리(사용자 요청): "현재 상태"를 최신 스냅샷으로 재작성. "확정된 결정", "Run 요약", "분석 도구" 섹션 추가. 조각난 표를 병합하고, 로그의 "현재 상태 참고" 참조를 자체 설명으로 교체. 정리 전 원본은 세션 임시 폴더에 보관함.
- v6 scratch 8M 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료를 모니터링 중.
- v6 scratch 8M 결과 분석: 실패(제자리 서기). 보상 항목별 초당 값을 v4 scratch와 비교함(update 101 기준):
  - `alternating_step`: v4 +0.34, v6 **0**. tracking: v4 +0.76, v6 +0.03. v6는 이후로도 착지 보상을 전혀 받지 못함.
  - update 301: v6 `stall` -0.34, `upright` +0.10, `saturation` -0.52, `termination` 0(넘어지지 않음), 합계 -0.84/s. 서 있는 것이 국소 최적임.
  - `cadence`/`symmetry` 항목은 |값| < 0.02/s로 원인이 아님.
  - 원인: v5의 보폭 기준 착지 보상. 제곱 credit이라 초반의 짧은 걸음에 보상이 거의 없음. v3/v4는 `min(swing/0.35s, 1)`이라 발을 떼기만 해도 보상을 받아 걷기를 발견했음. v5에서 이 보상은 걷는 정책에서 fine-tune할 때만 써봤고(그때도 보폭은 오히려 줄었음), scratch는 이번이 처음.
  - 수정 후보:
    - (a) 착지 보상을 v3/v4의 swing 시간 기준으로 되돌림. cadence 억제는 v6의 `cadence` 비용과 `gait_activity` 유지가 담당함.
    - (b) 그 상태로 1.5M 정도의 짧은 pilot을 먼저 돌려, 착지 보상이 나타나는지(v4는 update 100 무렵) 확인한 뒤 본 학습.
- v7 구현(원본은 `myeongyul_runs/code_snapshot_before_v7/`에 백업. 이 수정으로 v6 run은 resume 불가):
  - `simulator/reward.py` `reward_version: 7` = v6 + 착지 보상을 swing 시간 기준(`min(air/0.35 s, 1)`)으로 복원. v5/v6의 보폭 제곱 credit은 v7에서 사용하지 않음. cadence 비용, gait_activity 유지, EMA 속도 판정, 과속 벌점, symmetry는 v6 그대로.
  - `configs/m3_e2e_v7.json`, `configs/m3_e2e_v7_smoke.json` = v6 + `reward_version` 7, `alternating_step` 0.8→0.5(v3/v4 값). curriculum, gate_speeds, mirror_weight 0.5, symmetry 0.5, cadence 0.5는 v6와 동일.
  - `tools/m3_e2e.py`: version 7 허용.
  - 검증(v5 500k 정책, 0.35 rollout): 착지당 credit(가중치 제외)이 v4 0.376, v7 0.374, v6 0.512. v7이 v4와 같은 swing 시간 기준으로 계산됨. smoke test 통과(scratch, resume).
  - 버전 번호를 올린 이유: v6로 실제 학습한 run(`m3_e2e_v6`)이 있어서, 같은 이름으로 내용을 바꾸면 재현성이 깨짐.
- v7 시험 학습 1.5M(사용자 실행) 결과: 실패. 착지 보상 `reward_alternating_step`이 300 update 내내 0(v4는 update 67부터 > 0.1/s). 1.5M 평가에서 0.20은 20초 서 있기(속도 0), 0.35는 2.3초 만에 넘어짐.
  - v6 진단 정정: 보폭 제곱 credit을 되돌려도 같은 결과이므로, 그것만이 원인은 아님.
  - 단서: 착지가 나타나기 전부터 tracking이 v4보다 낮음(update 20: v4 +0.11, v7 +0.06; update 50: +0.14 vs +0.02; update 100: +0.73 vs +0.02). v4에서는 넘어지기 직전에 앞으로 몸을 내미는 동작이 progress/tracking을 받아 걷기 발견의 단서가 됐음.
  - 원인 후보(v4 이후 바뀐 것):
    - (1) v5 과속 벌점: 시작 후 약 1초의 명령 ramp 동안 명령이 거의 0이라, 앞으로 내미는 동작이 "과속"이 되어 quality가 0이 됨. v4에서는 이 벌점이 버그로 작동하지 않았음.
    - (2) v6 EMA τ 0.6 s 속도 판정: 0.7초 만에 넘어지는 초반 에피소드에서는 평균 속도가 충분히 오르지 않음.
    - (3) mirror_weight 0.5: 초반 탐색을 제약할 수 있음.
    - cadence와 symmetry는 착지가 없어서 0이므로 원인이 아님.
  - 제안: 500k(100 update) 짧은 ablation으로 원인을 특정(v4는 update 67에 착지 보상 등장). 후보: (A) mirror_weight 0.1(config만 변경), (B) 과속 벌점을 명령 ramp가 끝난 뒤에만 적용, (C) 속도 판정을 0.1 s 평활로 되돌림. (B)와 (C)는 config 옵션화가 필요해 코드 변경이 들어감.
- ablation 준비와 실행(Claude 직접 실행, 사용자 승인):
  - 코드: `reward_options` 추가(원본은 `myeongyul_runs/code_snapshot_before_v7_options/`). `speed_judge`는 `"ema"`(기본) 또는 `"smoothed"`(0.1 s), `overshoot_after_ramp`(기본 false)는 명령 ramp가 목표에 도달한 뒤에만 과속 벌점을 적용함. 옵션을 지정하지 않으면 v7과 동일하게 동작함. v6 이상에서만 허용.
  - rollout 검증(v5 500k 정책, 0.20, 첫 0.96 s ramp 구간 합계): tracking이 기본 0.77, `speed_judge=smoothed` 3.07(4배). 즉 EMA 판정이 초반 보상을 크게 깎음. `overshoot_after_ramp` 단독은 차이 없음(EMA가 늦게 올라와 ramp 중 과속 판정이 나지 않음). 그래서 smoothed와 함께 쓸 때만 의미가 있음.
  - 실험(각 750k, 같은 seed, scratch, work는 세션 임시 폴더): A = mirror_weight 0.1, C = speed_judge smoothed, CB = smoothed + overshoot_after_ramp. 기준선은 v7 pilot(300 update 동안 착지 보상 0)과 v4(update 67에 등장).
- ablation 결과(각 750k, 같은 seed). `reward_alternating_step` > 0.1/s가 처음 나온 update와 update 150의 tracking:

  | 실험 | 착지 보상 등장 | tracking @150 |
  |---|---|---|
  | v4(기준) | 67 | +0.97 |
  | v7 pilot | 없음 | +0.01 |
  | A mirror_weight 0.1 | 없음 | +0.01 |
  | C speed_judge smoothed | 90 | +1.01 |
  | CB smoothed + overshoot_after_ramp | **64** | +0.91 |

  - 결론: EMA τ 0.6 s 판정이 주원인(초반 tracking/quality를 억눌러 앞으로 내미는 동작이 보상을 못 받음). ramp 중 과속 벌점이 부원인(C는 90, CB는 64). mirror loss는 무관.
  - 결정: `configs/m3_e2e_v7.json`과 `configs/m3_e2e_v7_smoke.json`에 `reward_options = {"speed_judge": "smoothed", "overshoot_after_ramp": true}` 반영(CB와 동일한 config). reward_version은 7 유지(코드 변경 없음). `m3_e2e_v7` pilot은 옵션 이전 config로 돌았고, 그 config는 run의 `M3_E2E/config.json`에 보존됨.
  - EMA 판정을 넣었던 이유(한 걸음 안의 속도 변동 벌점)는 v6 검증에서 효과가 작다고 이미 확인됨(0.1 s 평활 표준편차 0.004~0.008 m/s).
- v7 본 학습 시작(사용자 실행, `m3_e2e_v7_main`, 8M). Claude가 update 150에서 걷기 발견 여부를 확인한 뒤 종료까지 모니터링함.
- v7 본 학습 1차 확인(update 150): 착지 보상이 update 64에 등장해 ablation CB와 동일함(150에서 +0.34/s, tracking +0.91). 걷기 발견 단계는 정상 통과. 종료까지 계속 모니터링함.
- v7 본 학습 8M 완료 후 분석:
  - 0.20 gate 통과: 5.0M 5/8, 6.5M 5/8, 6.75M 6/8, 7.0M 8/8 → walk_035 진급. 3~6M의 실패는 대부분 geometry(3M/4M은 8개 trial 모두 geometry 실패이고, 일부는 횡이탈). 다리 사이 최소 간격이 약 0 mm이고 일부 충돌(hit 7~11).
  - 7M 0.20(`tools/gait_metrics.py`): 0.199 m/s, cadence 3.31/s, 보폭 6.0 cm(0.27L), 걸음시간 CV 6.3%, 좌우 비대칭 11.3%, 흔들림 1.1 cm, 양발지지 15%.
  - 대칭(`tools/posture_symmetry.py`): 7M feetΔx +0.17 cm, L/R off 3.6/3.2 cm, hip roll L/R +5.0/+6.0°, ankle roll -5.4/-5.2°. 대칭은 회복했지만 두 다리를 모두 모은 좁은 stance임(v5는 feetΔx +1.55, 6.7/3.6 cm).
  - walk_035(7.25~8M): 0.20/0.25/0.30/0.35 명령에 실제 0.223/0.234/0.245/0.254. 횡이탈 최대 72~97 cm, 진행 방향 평균 -7~-10°, 포화 22%, 충격 2.0~2.2 BW. 8M 0.35의 골반 yaw -8.4°.
- 결정(사용자): B안(v8), walk_020부터 시작. v8 구현(원본은 `myeongyul_runs/code_snapshot_before_v8/`. 이 수정으로 v7 run들은 resume 불가):
  - `simulator/reward.py` `reward_version: 8` = v7 +
    - 새 reward 항목 `stance` = `-(narrow + tight)`. `narrow = clip((0.08 - 좌우 발 간격)/0.03, 0, 1)`이고, 간격은 로봇 좌측축(root yaw) 기준이며 기준 자세는 10.5 cm. `tight = clip((0.004 - f[80])/0.004, 0, 1)`이고, f[80]은 25개 자기충돌 간격 센서의 스텝 내 최솟값(gate 기준 ≥ -0.05 mm). 가중치 1.0, dt 적용.
    - `path`/`heading` 벌점 상한을 3에서 10으로 올림(path 30 cm → 1 m, heading 1.05 rad → 3.5 rad까지 계속 증가). v1 reward 함수는 변경하지 않음.
  - `tools/m3_e2e.py`: version 8과 reward 키 `stance` 허용.
  - `configs/m3_e2e_v8.json`, `configs/m3_e2e_v8_smoke.json` = v7 + `reward_version` 8, `stance` 1.0. reward_options(smoothed, overshoot_after_ramp)는 유지.
  - 검증(0.20 rollout):
    - v7 7M: 발 간격 평균 7.0 cm(최소 6.4), 간격 < 4 mm인 시간 24%, `stance` -0.41/s.
    - v5 500k: 10.8 cm, 0%, 0.
    - v7 8M(0.35, 최대 이탈 72 cm)에서 |x| > 30 cm 구간의 path 항목: v7 -1.05/s(상한), v8 -2.02/s.
    - smoke test 통과(`--init` v7 best_walk_020, walk_020→walk_035 진급, `reward_stance` 로깅).
- v8 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 500k에서 중간 확인 후 종료까지 모니터링함.
- v8 중간 확인(500k): 0.20 gate가 250k와 500k에서 8/8(geometry 8/8, 횡이탈 최대 5 cm, 포화 4~6%, 충격 1.47~1.64, cadence 3.4/s, 보폭 5.9 cm)로 통과해 500k에 walk_035로 진급. 대칭은 feetΔx -0.02 cm로 유지. L/R off는 3.7/3.8 cm로 v7(3.6/3.2)보다 조금 넓어졌지만 기준 자세(5.25)보다는 좁음. 다리 사이 간격 margin 덕분에 geometry 실패는 사라짐. 아직 학습하지 않은 0.35 reference는 0.217 m/s, 충격 2.0~2.16 BW.
- v8 5M 완료 후 분석:
  - walk_035 평가(명령 0.20/0.25/0.30/0.35의 실제 속도 / 0.35 포화 / 0.35 충격):
    - 1.0M: 0.173/0.185/0.193/0.201, 15%, 1.85
    - 2.0M: 0.221/0.231/0.239/0.246, 23%, 1.92
    - 3.0M: 0.261/0.275/0.285/0.293, 25%, 2.13
    - 3.5M: 0.302/0.319/0.333/0.343, 34%, 2.46
    - 4.5M: 0.206/0.236/0.261/0.281, 18%, 1.84
    - 5.0M: 0.273/0.290/0.305/0.319, 30%, 2.11
  - 모든 평가에서 0/8. 횡이탈 최대 6~79 cm, 진행 방향 ±8° 안에서 진동함. cadence는 3.1~3.3/s로 고정되고 보폭만 6→11 cm로 변함. geometry는 거의 8/8.
  - 학습 중 goal별 실제 속도(goal_metrics.csv): update 700에서 0.288/0.300/0.310/0.310, update 1000에서 0.253/0.268/0.282/0.293. 0.20 goal의 평균 보상이 음수(-0.04)까지 떨어져도 한 속도로 걸음.
  - 0.35 포화 원인 비교(v8 5M vs v5 500k, `tools/saturation_regimes.py`):
    - hip pitch 포화: v8 L27/R29%(swing 67~77%, |dq| p95 5.1~5.2), v5 L11/R13%(|dq| p95 3.5~3.8).
    - 무릎: v8 L29%, |dq| p95 6.4에서 허용 토크 14%. v5 L18%, 4.7에서 43%.
- 사용자 관찰(v8 영상): (1) 직진하지 못하고 옆으로 샘, (2) 몸이 많이 흔들림, (3) 다리를 오므리고 걸음. 수치로 확인함(v8 4.5M 0.35 / v8 250k 0.20 / v5 500k 0.35):
  - 횡이탈 최대 29~32 / 4~5 / 4~6 cm, 진행 방향 -1.8~-2.4° / ≈0 / ≈0°.
  - 걸음당 몸의 좌우 흔들림 1.5 / 1.2 / 0.6 cm, tilt RMS 6.9 / 5.9 / 5.0°.
  - L/R off 4.6·4.0 / 3.5·3.6 / 6.7·3.1 cm(기준 자세 5.25). cadence 3.2 / 3.4 / 5.5/s.
  - 원인: (1) heading/path 가중치가 0.3/0.35로 약함. (2) 낮은 cadence로 단일 지지 시간이 길어져 좌우 흔들림 증가, 흔들림 벌점도 약함. (3) v8 stance 기준(발 간격 8 cm)이 기준 자세 10.5 cm보다 관대함.
- 사용자 우려: reward가 조잡해지는 것. 현재 항목 22개(v2 19개 + cadence/symmetry/stance), `simulator/reward.py`에 v2~v9 분기가 누적됨(247줄). v9는 새 항목 없이 기존 항목의 목표값과 가중치만 조정하기로 함. v9 결과를 본 뒤 정리를 제안할 예정.
- v9 구현(원본은 `myeongyul_runs/code_snapshot_before_v9/`. 이 수정으로 v8 run은 resume 불가). **reward 항목 목록은 v8과 동일함.**
  - `cadence`: 목표 cadence를 `gait_cadence_points`([[0.2,3.5],[0.35,5.0],[0.4,5.5]])로 명령 속도에 따라 선형 보간. 목표 주기 ±15% 밖이면 빠른 쪽과 느린 쪽 모두 선형 비용.
  - 착지 보상의 swing 기준 시간: 0.35 s 고정 대신 목표 주기의 60%.
  - `gait_activity` 유지 시간도 명령별 목표 주기를 따름.
  - `stance`: 발 간격 기준 8 cm → 9.5 cm.
  - `balance`: 기존 tilt²와 drop²에 `min((IMU roll 각속도/1.5 rad/s)², 4)`를 더함.
  - config(`configs/m3_e2e_v9.json`, `_smoke`): `lateral` 0.35→1.0, `path` 0.35→1.0, `heading` 0.3→1.0, `gait_cadence_points` 추가. `tools/m3_e2e.py`: version 9와 `gait_cadence_points` 검증.
  - 검증(rollout, v8 대비 v9):
    - IMU gyro[0]과 roll 변화율의 상관 -0.98~-1.00, pitch 변화율과는 0.05~0.34. gyro[0]이 roll 속도임을 확인.
    - cadence 항목이 기대값과 오차 0으로 일치. v8 5M(0.35, 착지 간격 0.31 s, 목표 0.20 s)은 착지당 -0.21, v5 500k(0.35, 0.18 s)는 -0.009, v8 250k(0.20, 0.30 s, 목표 0.286 s)는 0.
    - stance(v8 250k): -0.20 → -0.70/s. balance: -0.09~-0.15 → -0.5~-0.8/s.
    - smoke test 통과(`--init` v8 best_walk_020, walk_020→walk_035 진급).
- v9 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 500k에서 중간 확인 후 종료까지 모니터링함.
- v9 중간 확인(500k): 0.20 gate가 250k와 500k에서 8/8로 통과해 walk_035로 진급. 0.20 기준으로 흔들림 0.6 cm(v8 1.2), tilt RMS 4.3°(v8 5.9), cadence 3.9/s, 보폭 5.2 cm, 충격 1.45 BW, 포화 6%, 횡이탈 최대 7 cm, 진행 방향 +1.2°. 다리 간격은 L/R off 3.7/4.0 cm로 v8(3.5/3.6)보다 약간만 넓어짐(기준 자세 5.25).
- v9 5M 완료 후 분석. walk_035 평가(명령 0.20/0.25/0.30/0.35의 실제 속도, 0.35 포화, 0.35 충격):
  - 1.0M: 0.191/0.201/0.209/0.216, 16%, 1.66
  - 2.0M: 0.232/0.244/0.254/0.263, 24%, 1.72
  - 3.0M: 0.250/0.264/0.277/0.288, 27%, 1.68
  - 3.75M: 0.285/0.306/0.323/0.334, 54%, 1.84
  - 4.5M: 0.238/0.292/0.331/0.360, 40%, 1.91
  - 5.0M: 0.230/0.273/0.315/0.355, 37%, 1.79
  - 2.75M 이후 모든 속도에서 진행 방향 ±0.5°, 횡이탈 3~13 cm. cadence는 4.3~5.0/s로 이전 v7/v8(3.2)보다 높아졌지만 0.35 목표 5.0보다 약간 낮음(4.6~4.7).
  - 5M 관절별 포화: 0.35에서 hip pitch L37/R34, 무릎 L19/R20, hip yaw R13, ankle pitch R11, 허리 11. 0.20에서 무릎 18/20, hip pitch 14/9. 2M 0.35에서는 ankle pitch L24, 무릎 20, hip pitch 19/12였다가, 속도가 오르면서 hip pitch로 집중됨.
  - 걸음(`tools/gait_metrics.py`, 5M): 0.35는 cadence 4.71/s, 보폭 7.5 cm(0.34L), 흔들림 0.5 cm, tilt RMS 4.2°, 양발지지 14%. 0.20은 cadence 5.01/s, 보폭 4.6 cm, 흔들림 0.5 cm, tilt RMS 5.0°.
  - 자세(`tools/posture_symmetry.py`, 5M): 0.35는 feetΔx +0.14 cm, L/R off 5.1/4.9 cm, hip roll L/R +0.3/+0.4°. 0.20은 +0.10, 5.1/5.0 cm.
- 결정(사용자): cadence 목표 상향(config만 변경), v9 5M에서 walk_035부터 시작.
  - 처음 제안한 [[0.2,4.5],[0.35,5.5],[0.4,6.0]]은 ±15% 허용 범위 때문에 0.35 하한이 4.78/s가 됨. v9 5M 정책(0.35에서 4.67/s)이 받는 비용이 착지당 -0.036으로 거의 없음(rollout 측정).
  - 그래서 하한이 약 5.2/s가 되도록 **[[0.2,4.5],[0.35,6.0],[0.4,6.5]]**로 정함. 0.35 허용 범위 5.2~6.9/s는 0.35를 통과한 v5(5.5/s)를 포함하고, 같은 정책의 비용은 착지당 -0.121. 0.20은 하한 3.9/s로, 현재 정책의 5.0/s는 범위 안(비용 -0.008).
  - 새 config `configs/m3_e2e_v9b.json`(+`_smoke`): v9와 `gait_cadence_points`만 다름. reward 코드를 바꾸지 않아 v9 run은 여전히 resume 가능.
  - smoke test 통과(`--init` v9 latest.pt, walk_035에서 시작).
- v9b 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v9b 4M 완료 후 분석:
  - walk_035 평가 추이(명령 0.20/0.25/0.30/0.35의 실제 속도 / 통과, 0.35 포화, 0.35 cadence):
    - 250k: 0.214/7, 0.262/5, 0.311/0, 0.348/0, 27%, 4.9
    - 1.0M: 0.217/1, 0.267/0, 0.313/0, 0.353/0, 33%, 5.4
    - 2.0M: 0.213/0, 0.262/1, 0.311/0, 0.354/0, 29%, 5.8
    - 3.0M: 0.210/0, 0.259/0, 0.305/0, 0.347/0, 27%, 5.9
    - 3.75M: 0.210/0, 0.261/1, 0.309/8, 0.352/0, 28%, 6.1
    - 4.0M: 0.209/0, 0.261/0, 0.308/8, 0.352/0, 30%, 6.1
  - 모든 평가에서 횡이탈 ≤ 7 cm, |course| ≤ 0.2°, 충격 1.41~1.88. 0.20/0.25 포화 20~23%(무릎 20~22, ankle pitch 17).
  - 걸음(4M 0.35): cadence 6.16/s, 보폭 5.7 cm(0.26L), 흔들림 0.2 cm, tilt RMS 4.9°, 좌우 비대칭 3.0%. 자세: feetΔx +0.27 cm, L/R off 5.2/4.6 cm.
  - 포화 원인(`tools/saturation_regimes.py`, 4M 0.35): 왼쪽 hip pitch 29.9%(swing 67%, drive 73% / brake 26%), demand/cap 1.18, |tau| RMS / hold 0.69, |dq| p95 4.13에서 허용 토크 1.00. 무릎 16%(지지 100%, demand/cap 1.9).
- 사용자 피드백(v9b 영상): "여전히 종종걸음이라 흔들림이 크고 불안정해 보임, 보폭을 늘릴 수 없는지". 그리고 "0.20 → 0.35로 바로 가지 말고 0.25 → 0.30 → 0.35로 점진적으로" 제안.
  - 보폭 관련 데이터(0.35, 각 run의 정책): v8 cadence 3.2/s·보폭 11 cm → 포화 30~34%, v9 4.7/s·7.5 cm → 37%, v5 5.5/s·6.3 cm → 18%(통과), v9b 6.1/s·5.7 cm → 27~31%. 0.20에서는 v7/v8이 3.3/s·6 cm로 포화 6~8%였으므로 긴 보폭이 문제없음. 0.35의 긴 보폭은 지금까지 포화 기준을 넘었지만, run마다 reward 차이가 섞여 있어 물리적 불가능이라고 단정할 수 없음. 그래서 포화 가중치를 강하게 둔 상태로 긴 보폭(v9d)을 직접 시험하기로 함.
  - 수치상 흔들림(v9b 0.35): 걸음당 좌우 흔들림 0.2 cm, tilt RMS 4.9°. 좌우 흔들림은 작음. 영상에서 보이는 불안정감은 초당 6걸음의 빠른 상하·기울기 진동일 가능성이 있음(tilt RMS는 v9 4.2°에서 4.9°로 약간 증가).
  - 점진 curriculum: walk_025(0.2, 0.25×2 / gate 0.25), walk_030(0.2, 0.25, 0.3×2 / gate 0.25, 0.3), walk_035(0.2, 0.25, 0.3, 0.35×2 / gate 0.25~0.35)를 추가함. config만 변경했고 코드는 단계 수와 무관하게 동작함. smoke test에서 walk_025 시작, 0.25 gate 평가를 확인.
  - 새 config `configs/m3_e2e_v9c.json`, `configs/m3_e2e_v9d.json`(+`_smoke`). reward 코드는 바꾸지 않아 v9/v9b run도 resume 가능.
- v9d 학습 시작(사용자가 v9d를 먼저 선택, 커맨드는 "다음 작업" 참고). Claude가 종료까지 모니터링함. v9c는 v9d 결과를 본 뒤 결정.
- v9d 5M 완료 후 분석. 평가 추이(명령 0.20/0.25/0.30/0.35의 실제 속도 / 통과, 0.35 포화):
  - 1.0M: 0.210/8, 0.245/8, –, 0.290/0, 12%(walk_025)
  - 1.25M: 0.214/8, 0.265/8, 0.295/8, 0.318/0, 14%(walk_030 진입)
  - 2.0M: 0.204/8, 0.252/8, 0.291/8, 0.328/0, 10%
  - 2.75M: 0.212/8, 0.263/8, 0.303/8, 0.341/8, 15%(walk_035 전체 통과)
  - 3.0M: 0.204/8, 0.254/8, 0.300/8, 0.341/8, 14% → walk_040
  - 5.0M: 0.213/7, 0.260/8, 0.304/8, 0.343/6, 17%. 0.40은 0.376/0(포화 19%, 충격 1.81).
  - 0.35 관절별 포화(2.75M): hip pitch L15/R12, 무릎 10/13, ankle pitch 8/7, 허리 5. 0.40(5M): hip pitch 17/16, 무릎 19/16.
  - 걸음(`tools/gait_metrics.py`): 0.20(2.75M) cadence 4.36/s·보폭 4.9 cm, 0.35(2.75M) 4.14/s·8.2 cm, 0.40(5M) 4.15/s·9.1 cm. 흔들림 0.7 cm, tilt RMS 4.1~5.1°, 걸음시간 CV 2.4~4.3%.
  - best_walk_035 정책 0.35 영상 렌더링: `myeongyul_runs/m3_e2e_v9d/eval_best_walk_035_at_035/`(재평가 8/8).
- 사용자 피드백(v9d 영상): "아직 다리를 어색하게 오므리는 종종걸음이 유지됨. 이것도 해결해야 함." FK로 측정함(`tools/leg_posture.py` 추가, fingerprint 대상 아님). 기준 자세 / v9d 0.35·0.40 / v5 0.35:
  - 평균 무릎 굽힘 30° / **53~54°** / 32°.
  - 발끝 각도(+바깥, -안쪽) 0 / **-8~-12°(안짱)** / L+20·R-6.
  - swing 중 발 높이 – / **1.0~1.7 cm** / 1.5 cm.
  - 발 간격 10.5 / 8.6~9.7 / 10.4 cm.
  - 해석: 무릎을 깊게 굽힌 쪼그린 자세, 안짱 발끝, 낮은 발 들기가 겹쳐 "오므린 종종걸음"으로 보임. reward에 무릎 굽힘과 발끝 방향을 보는 항목이 없었고, clearance는 2.5 cm 기준·가중치 0.15로 약했음.
- v10 구현(원본은 `myeongyul_runs/code_snapshot_before_v10/`. 이 수정으로 v9 계열 run은 resume 불가). **reward 항목 수는 그대로(22개)이고, 기존 `stance`와 `clearance`의 범위만 넓힘.**
  - `stance` = narrow + tight + **toe** + **crouch**. narrow 기준 9.5 → 10 cm. toe = 좌우 평균 `clip((|hip yaw| - 0.07 rad)/0.15, 0, 1)`(hip yaw 0.2 rad ≈ 발끝 11.5°로 FK 확인, mirror sign +1이라 + = 바깥). crouch = 접지한 다리의 `clip((knee - 0.70 rad)/0.35, 0, 1)` 평균(40° 초과부터 벌점, 기준 자세 30°). swing 무릎은 보지 않음.
  - `clearance`: 기준 발 높이 2.5 → 4 cm. config 가중치 0.15 → 0.5.
  - `configs/m3_e2e_v10.json`(+`_smoke`) = v9d + `reward_version` 10, `clearance` 0.5. saturation 8, 긴 보폭 cadence 목표, 점진 curriculum은 v9d와 동일.
  - 검증(rollout): stance 항목(v9 → v10)이 v9d best_walk_035(지지 무릎 51°, hip yaw -9°)는 -0.17 → -1.47/s, v5 500k(지지 무릎 29°, 왼쪽 hip yaw +14°)는 0 → -0.52/s, v3ft best_walk_020(28°, +4°)는 0 → -0.08/s. 접지 중 발바닥 높이는 약 1 mm라 clearance가 지지 발을 벌하지 않음. smoke test 통과(walk_025 시작).
- v10 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v10 5M 완료 후 분석:
  - 평가 추이(명령 속도별 실제 속도 / 통과). 4.75M까지는 walk_030 단계라 0.30이 curriculum_gate이고 0.35는 reference:
    - 1.0M: 0.212/8, 0.252/8, 0.291/0, 0.328/0. 0.30·0.35 충격 1.9~2.1.
    - 2.5M: 0.211/8, 0.255/8, 0.297/3, 0.334/0
    - 3.25M: 0.213/8, 0.255/8, 0.295/8, 0.331/0
    - 4.5M: 0.209/8, 0.254/8, 0.294/7, 0.330/6
    - 4.75M: 0.208/8, 0.256/8, 0.297/6, 0.334/7(walk_030 2회 연속 통과 → walk_035)
    - 5.0M(walk_035): 0.207/0, 0.252/0, 0.294/0, 0.334/0. 모두 충격 실패(1.87, 1.94, 2.03, 2.00 BW).
  - 0.35 포화 13~17%, 횡이탈 ≤ 8 cm로 다른 기준은 여유 있음. 속도 0.330~0.335로 하한(0.33)에 가까움.
- 결정(사용자): B안. `configs/m3_e2e_v10b.json`(+`_smoke`) = v10 + `impact` 10→20. reward 코드는 변경하지 않아 v10 run은 resume 가능. config 검증 통과.
- v10b 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- v10b 4M 완료 후 분석:
  - walk_035: 250k에 0.30 4/8, 0.35 0/8(충격 1.86) → 500k 전체 8/8(충격 1.65) → 750k 전체 8/8(충격 1.59~1.61) → walk_040 진급. 충격 가중치 20의 효과가 바로 나타남.
  - walk_040 평가(0.40 gate 속도 / 포화 / 충격): 1.0M 0.372/23%/1.64, 2.0M 0.381/22%/1.69, 3.25M 0.380/22%/1.77, 4.0M 0.383/28%/2.01. 실패: 2M 포화 8·속도 1, 3.25M 포화 8·속도 4, 4M 충격 8·포화 8.
  - 하위 속도는 1~3.25M 동안 대체로 유지(0.25/0.30/0.35 8/8이 많음)되다가 3.75M 이후 충격 증가로 퇴행. 0.20은 0.22~0.23으로 가끔 과속.
  - 자세(`tools/leg_posture.py`): 500k 0.35 간격 10.3 cm, 발끝 -1.4/-1.1°, 무릎 39°, clearance 1.3 cm. 2M 0.40 간격 10.1 cm, 무릎 38.5°.
- 저장소 정리(사용자 요청, Claude):
  - `README.md` 전면 개편: 팀원 개발자용. 현재 상태 요약, 빠른 시작, 저장소 구조, 시스템 구성(관측·행동·PPO·curriculum·gate), reward v10 항목과 버전 이력, run 디렉터리 구조, 체크포인트 공유 방법, 분석 도구, 개발 규칙, 레거시 경로, 무결성 기록. 상단에 "개인 실험용 저장소" 안내 한 줄(사용자 요청).
  - `.gitignore` 재작성: `/myeongyul_runs/`, 131 MB STEP(GitHub 100 MB 한도 초과), Python 캐시, 네이티브 빌드 산출물(.dll/.so/.dylib/.lib/.o, CMake 파일; 메시 `.obj`는 제외하지 않음), TensorBoard, OS/에디터 파일(`.vscode/`는 로컬 절대 경로를 담고 있어 제외). 임시 git으로 시뮬레이션해서 manifest 파일 중 제외되는 것은 STEP 하나뿐임을 확인. 올라갈 용량은 약 338 MB(연구 체크포인트 .pt 41개가 212 MB)이고 10 MB 초과 파일은 없음.
  - 삭제: `__pycache__` 5개(tools, simulator, research/Part6_3_1 scripts), 루트 `.DS_Store`. 모두 manifest에 없고 재생성 가능.
  - 무결성 기록(`MANIFEST_SHA256.csv`, `M3_E2E_SHA256SUMS.txt`)은 과거 시점 기록이라 갱신하지 않음. check_release는 README.md, .gitignore, tools/focus_eval.py, tools/native_build.py, tools/run.py에서 차이가 남(의도된 변경).
  - `myeongyul_runs/` 정리는 사용자 확인 대기(실패 run, 대체된 갈래, 과거 기준 run).
- 0.40 공략 방향(사용자 승인). 근거로 포화 원인을 분류함(`tools/saturation_regimes.py`, v10b best_walk_035의 0.35 vs best_walk_040의 0.40):
  - hip pitch 포화 L11.7/R10.6% → L26.8/R23.4%. |dq| p95 4.1 → 4.9 rad/s이고 그 속도에서도 허용 토크는 hold의 100%(속도 한계 아님), |tau| RMS/hold 0.60 → 0.66. swing 비중 54~65%. 즉 swing 중 **토크 한계**.
  - cadence는 0.35와 0.40 모두 4.4~4.5/s로 같고 보폭만 7.6 → 8.8 cm로 늘었음.
  - torso_yaw 포화가 0.40에서 15.6%로 새로 생김(지지 중 drive, |dq| p95 2.9 rad/s에서 허용 토크 54%로 속도 한계).
  - 가설(단순 진자 모델): 같은 속도에서 swing 최고 각속도는 cadence와 무관하고, 최고 가속도(토크)는 cadence에 비례함. 따라서 cadence를 낮추면 hip pitch 토크가 줄 수 있음. 다만 지금까지 결과는 다른 요인과 섞여 있으므로 비교 실험으로 확인하기로 함.
- 0.40 cadence 비교 실험 결과(Claude 직접 실행, 각 1.5M, v10b best_walk_040에서 walk_040 시작, `gait_cadence_points`의 0.40 값만 다름). 1.5M 기준:

  | 실험 | 0.40 목표(밴드) | 0.40 실제 cadence / 보폭 | 0.40 속도 / 통과 | 0.40 포화 | 0.40 충격 | 0.35 통과 |
  |---|---|---|---|---|---|---|
  | cad36 | 3.6 (3.1~4.1) | 4.4 / 8.9 cm | 0.386 / 0 | 26% | 1.81 | 1/8 |
  | cad45 | 4.5 (3.8~5.2) | 4.4 / 8.7 cm | 0.385 / 0 | 25% | 1.81 | 5/8 |
  | cad55 | 5.5 (4.7~6.3) | 4.5 / 8.6 cm | 0.384 / 0 | 25% | 1.83 | 0/8 |

  - 전 구간(250k~1.5M)에서도 세 실험 모두 0.40 cadence 4.3~4.5/s, 포화 22~28%로 차이 없음. 정책이 cadence 목표에 반응하지 않음.
  - 원인: 현재 cadence 비용이 약함. 예: 목표 3.6에서 4.4/s의 비용은 착지당 약 0.04 × 가중치 0.5, 목표 5.5에서는 약 0.10 × 0.5. 다른 보상이 정하는 선호 cadence(약 4.4/s)를 바꾸기에 부족함.
  - 공통 관찰: 0.40 속도는 0.38~0.386으로 하한(0.38)을 넘는 경우가 많아짐. 실패는 포화 22~28%가 주원인이고, 후반 충격이 1.8 근처까지 상승. 1.5M 동안 하위 속도(특히 0.20 과속, 0.35 충격·포화)가 퇴행하는 경향.
- 2차 비교 실험 A/B/C 시작(사용자 승인). A = saturation 15, B = cadence 가중치 3 + 0.40 목표 3.6, C = cadence 가중치 3 + 0.40 목표 5.5. 나머지는 v10b와 동일.
- 2차 비교 실험 결과(Claude 직접 실행, 각 1.5M, v10b best_walk_040에서 walk_040 시작). 기준선은 1차 cad45(0.40 포화 22~28%, 0/8):

  | 실험 | 변경 | 0.40 실제 cadence / 보폭 | 0.40 포화 | 0.40 통과(최고) | 0.40 속도 |
  |---|---|---|---|---|---|
  | A | saturation 15 | 4.2~4.3 / 8.7~9.1 cm | **16~20%** | **3/8 (1.0M)** | 0.376~0.381 |
  | B | cadence 가중치 3, 0.40 목표 3.6 | **4.1** / 9.1~9.5 cm | 22~26% | 0/8 | 0.380~0.387 |
  | C | cadence 가중치 3, 0.40 목표 5.5 | 4.2~4.5 / 8.5~8.7 cm | 21~25% | 0/8 | 0.379~0.381 |

  - A의 0.40 실패 원인: 0.75M 속도 8, 1.0M 포화 4·속도 2, 1.25M 속도 7, 1.5M 충격 8·속도 6. 포화 최대 15.9~20.7%로 기준선 근처. 속도 0.375~0.382로 하한 0.38 바로 아래. 포화 벌점 때문에 속도를 약간 양보하는 것으로 보임. 1.0M 0.40 관절별 포화: hip pitch L20/R17, ankle pitch R14, 무릎 R14, hip yaw 8~10, 허리 9(1차의 15.6%에서 감소).
  - A의 하위 속도: 0.25 대부분 8/8, 0.30 6~8/8, 0.35 1~8/8(변동), 0.20은 0.22 근처 과속.
  - B: cadence 가중치 3에서 cadence가 4.4 → 4.1/s로 실제로 낮아졌지만 포화는 그대로 → 단순 진자 가설("cadence를 낮추면 swing 토크 감소")은 이 범위에서 지지되지 않음.
  - C: 목표 5.5에도 cadence가 오르지 않음(정책이 높은 cadence를 거부).
- 결정(사용자): v10c 본 학습(tracking 상향 포함). `configs/m3_e2e_v10c.json`(+`_smoke`) = v10b + `saturation` 8→15, `tracking` 3.5→4.5, curriculum에 walk_0375(학습 0.2/0.25/0.3/0.35/0.375×2, gate 0.25/0.3/0.35/0.375) 추가해 총 8단계. reward 코드는 그대로라 v10b run은 resume 가능.
  - smoke test: `--stage walk_0375`로 0.375 gate 평가가 동작함. 진행 출력에는 0.375가 소수 둘째 자리 반올림으로 "0.38"로 표시됨(판정은 0.375 기준). `eval --speed` CLI 선택지에는 0.375가 없음(코드 수정 시 fingerprint가 바뀌므로 보류).
- v10c 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함.
- 동료 피드백 점검(사용자 요청). 피드백 내용: (1) 짧게 돌린 거면 K210에서 넘어온 흔들림일 수 있으니 기존 M3 정책과 같은 seed로 비교, (2) traces에서 tilt RMS와 최댓값 확인, (3) M3 설정에서 좌우 mirror 손실이 꺼져 있는 것 같음.
  - 피드백은 레거시 M3 PPO 경로(`tools/run.py m3-train`, `tools/m3_ppo.py`) 기준으로 정확함. 그 경로는 K210 `pathB_5000k`에서 시작하고 `PPOConfig(mirror=False)`임(`docs/M3_PPO.md`에도 "mirror 손실 비활성화"로 명시).
  - 현행 E2E 경로(`tools/m3_e2e.py`)는 다름: (1) K210 가중치를 쓰지 않음(계보 `m3_e2e_v7_main` scratch → v8 → v9 → v9d → v10 → v10b). (2) `metrics.csv`에 `rms_tilt_deg`와 `max_tilt_deg`가 기록되고 gate 기준(≤ 12°, ≤ 20°)에 포함됨. `tools/gait_metrics.py`는 tilt RMS와 걸음당 흔들림을 출력하고, v9부터 `balance`에 IMU roll 각속도가 들어감. (3) mirror loss는 v2에서 0.1, v6부터 0.5이며, v6부터 좌우 관절각 차이에 `symmetry` 보상도 있음(v10b feetΔx 약 0.1~0.3 cm, 좌우 걸음 비대칭 0.6%).
  - 같은 seed 비교(0.35 m/s, seed 61003, 2 trial). 기존 M3 정책 기록은 `verification/m3_f3_metrics.csv`, `m3_d2_metrics.csv`이고, 기준이 같음(`results.py`: tilt_deg > 12 또는 tilt_max > 20이면 실패):
    - Phase 6-0 F3: RMS tilt 9.94/10.17°, 최대 13.03/13.98°
    - Phase 6-0 D2: 9.92/10.15°, 최대 12.58/13.82°
    - v10b best_walk_035: **3.63/3.60°, 최대 5.65/5.64°**(8 trial 평균 RMS 3.6°, 최대 5.68°)
- v10c 5M 완료 후 분석:
  - 단계: walk_035는 250k·500k 통과(500k 진급). walk_0375는 0.75M 3/8, 1.0M 8/8, 1.25M 4/8, 1.5M 3/8, 1.75M 8/8, 2.0M 8/8(진급). walk_040은 2.25M 2/8(충격 6 실패), 이후 0/8.
  - 0.40 gate(속도 / 포화 / 충격): 2.25M 0.383/19%/1.81, 2.5M 0.383/17%/1.84, 3.25M 0.377/18%/1.85(속도도 8 실패), 4.5M 0.384/17%/1.87, 5.0M 0.386/18%/1.93. 2.5M 이후 실패는 거의 충격만.
  - tracking 4.5의 효과: 0.40 속도가 v10b의 0.372~0.389에서 0.380~0.386으로 안정됨. 포화가 다시 늘지는 않음(16~19%).
  - 자세·걸음(`tools/leg_posture.py`, `tools/gait_metrics.py`): 2.0M 0.375는 간격 10.4 cm, 발끝 -3.6/-2.4°, 무릎 37.9°, clearance 1.1 cm, cadence 4.53/s, 보폭 8.1 cm. 2.25M 0.40은 간격 10.0 cm, 무릎 37.3°, cadence 4.45/s, 보폭 8.6 cm(0.39L).
- 결정(사용자): v10d. `configs/m3_e2e_v10d.json`(+`_smoke`) = v10c + `impact` 20→35. reward 코드는 그대로라 v10c run은 resume 가능. config 검증 통과.
- v10d 학습 시작(사용자 실행, 커맨드는 "다음 작업" 1번). Claude가 종료까지 모니터링함. README 6절에 영상 4종(latest/best/gate_latest/gate_best)의 의미 표를 추가함.
- v10d 4M 완료 후 분석: 위 "현재 상태" 참고. best_walk_040 정책의 0.40 영상을 렌더링해 재평가함(8/8). 재출발 실패 진단용 스크립트는 세션 임시 폴더(`check_restart.py`)에 있음.
- 문서 갱신(사용자 요청): README 1절(현재 상태: 0.40 통과, stop_restart 진행 중), 2절 커맨드(v10d 기준), 4절 curriculum(walk_0375 포함 8단계), 5절 reward 가중치(tracking 4.5, saturation 15, impact 35)와 버전 표(v10c, v10d), 7절 계보(→ v10c → v10d), 9절 예시. `docs/M3_E2E.md`에 v10b/v10c/v10d 요약 추가. AGENTS.md의 현재 구성은 이미 v10d.
- 결정(사용자): B안. `configs/m3_e2e_v10e.json`(+`_smoke`) = v10d + stop_restart `cycle_probability` 0.5 → 1.0. robust 단계는 0.5 유지. reward 코드는 그대로라 v10d run은 resume 가능. config 검증 통과.
- v10e 4M 완료 후 분석(사용자 실행): 위 "현재 상태" 참고. 학습 로그의 넘어짐 비율과 gate 결과가 다른 점에서 출발해, 학습 수준 행동 노이즈를 넣은 cycle 평가로 노이즈 의존을 확인함(노이즈 0: 0/8, 0.5배: 7/8, 재출발 후 1.0 s까지만 노이즈: 6/8).
- 결정(사용자): 재출발 노이즈 의존 해결 후보 A/B를 1M 시험 학습으로 비교(Claude 실행).
  - 코드: `rl/m3_ppo.py` `Actor(min_std)`와 config 키 `min_action_std`(기본 0.05 = 기존과 동일, 0.005~0.2 검증은 `tools/m3_e2e.py`). 백업 `myeongyul_runs/code_snapshot_before_v10f/`. fingerprint가 바뀌어 v10e 이전 run은 `--resume` 불가.
  - config: `configs/m3_e2e_v10f_mirror01.json`(v10e + `mirror_weight` 0.1), `configs/m3_e2e_v10f_std002.json`(v10e + `min_action_std` 0.02).
  - 실행:
    ```bash
    for n in mirror01 std002; do python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10f_$n" --config configs/m3_e2e_v10f_$n.json train --transitions 1000000 --init "$PWD/myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest.pt" --stage stop_restart --no-video; done
    ```
- v10f 시험 학습 결과: 위 "현재 상태" 참고. 1차 B(하한 0.02)가 실제 노이즈를 줄이지 못해 상한 옵션(`max_action_std`, 기본 0.7 = 기존과 동일)을 추가하고 `configs/m3_e2e_v10f_stdmax003.json`(min 0.01, max 0.03)으로 B′를 실행함:
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10f_stdmax003" --config configs/m3_e2e_v10f_stdmax003.json train --transitions 1000000 --init "$PWD/myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest.pt" --stage stop_restart --no-video
  ```
  트레이스 비교로 원인을 "정지 중 완전 정지 + 첫 발을 떼지 못함"으로 수정함.
- 결정(사용자): 첫발 신호 입력으로 진행. 구현(백업 `myeongyul_runs/code_snapshot_before_v10g/`):
  - `simulator/m3_env.py`: config `lead_cue`가 true이면 actor 관측 7번(이전에는 항상 0, mirror 부호 -1이라 좌우 반전 시 신호도 반전됨)에 `0.4 × lead × lead_pending`을 넣음. `lead`는 리셋 때 무작위 ±1(+1 왼발), 정지(standing) 중 `lead_pending`이 다시 켜지고 첫걸음 후 두 발이 모두 닿으면 꺼지며 `lead`가 반전됨. 상태 3개(`lead`, `lead_pending`, `first_swing`)는 snapshot에 포함. `lead_cue`가 없으면 난수 추출과 관측이 기존과 같음.
  - `simulator/reward.py`: 첫걸음(재출발 후 첫 single support부터 두 발 착지까지)의 `single_support` 보상에 신호 발이면 +1, 반대 발이면 -1을 곱함. 항목 수 그대로.
  - `tools/m3_e2e.py`: `lead_cue` 검증(boolean, reward_version ≥ 2). 신호 없는 체크포인트에서 `--init`하면 actor/critic 첫 층의 관측 7번 가중치를 0으로 시작함(입력이 항상 0이라 학습된 적 없는 무작위 초기값이었음).
  - config: `configs/m3_e2e_v10g.json`(+`_smoke`) = v10e + `lead_cue: true`.
  - 검증(v10e 4M 정책 + 학습 노이즈, cycle 0.35, 8 env × 24 s, 스크립트 세션 임시 폴더 `check_lead.py`): 0번 발이 왼발(발 간격 +10.3~10.7 cm), 관측 7번 = `0.4 × lead × pending` 매 스텝 일치, 첫걸음 후 신호 꺼짐과 재출발마다 교대(예: env 1 +1 → -1 → +1), 반대 발 첫걸음에서 `single_support` 음수(47 스텝). smoke 학습(`--init`, stop_restart, 2000 transitions)에서 관측 7번 가중치가 0에서 시작해 학습됨.
- v10g 3M 완료 후 분석(사용자 실행, Claude 모니터링): 위 "현재 상태" 참고. 추가 진단으로 v10e 4M 정책의 액추에이터 프로필 결정적 cycle 평가(56 trial 통과 0)와 정지 자세·처음 출발 자세 비교를 함. 스크립트: 세션 임시 폴더 `cue_follow.py`, `v10g_table.py`.
  ```bash
  python -B tools/m3_e2e.py --work "$PWD/myeongyul_runs/m3_e2e_v10e" --config configs/m3_e2e_v10e.json eval --actor myeongyul_runs/m3_e2e_v10e/M3_E2E/checkpoints/latest_actor.jit --speed 0.35 --mode cycle --profiles delay,bias,backlash,mount,friction,weak_drive,low_voltage --output <출력 폴더>
  ```
- 결정(사용자): 정지 자세를 출발 자세로 맞추는 방향(v10h). 구현(백업 `myeongyul_runs/code_snapshot_before_v10h/`):
  - `simulator/reward.py`(v8+ stance 블록): `reward_options.stand_home_weight`가 0이 아니면 정지 중 `weight × mean_j clip((|q_j - home_j| - 0.05)/0.20, 0, 1)`를 stance 비용에 더함. 기본 0이라 기존 config는 동작이 같음.
  - `tools/m3_e2e.py`: `stand_home_weight` 검증(0~10, reward_version ≥ 8).
  - config: `configs/m3_e2e_v10h.json`(+`_smoke`) = v10e + `stand_home_weight` 4.0. `lead_cue`는 끔.
  - 검증(v10e 4M 결정적 정책, cycle 0.35, seed 61003, 4 env, 스크립트 세션 임시 폴더 `check_home.py`): 추가 비용이 걷기(1~6 s)와 감속(6~7.34 s) 중에는 0, 정지(7.44~10 s) 중에는 스텝당 -0.032(가중치·dt 포함). 기존 정지 중 stance 비용 -0.030의 약 2배가 됨. 정지 1회(약 2.6 s)당 약 -4.1. 정지 자세의 home 편차: hip pitch 15/19°, 무릎 22/22°, hip yaw 6/9°, ankle pitch 7/4°. 가중치 2.0(정지 1회당 약 -2)은 v10g처럼 신호가 약할 수 있어 4.0으로 정함. smoke 학습(`--init`, stop_restart) 통과.
- v10h 3M 완료 후 분석(사용자 실행, Claude 모니터링): 위 "현재 상태" 참고. 정지 자세 측정 스크립트: 세션 임시 폴더 `stand_pose.py`(gate trace의 9.9 s 관절각 - home).
- 결정(사용자): v10i. 구현(백업 `myeongyul_runs/code_snapshot_before_v10i/`): `simulator/reward.py`의 home 비용 상한을 `reward_options.stand_home_cap`(기본 1.0 = v10h, 1~10 검증은 `tools/m3_e2e.py`)으로 바꿈. `configs/m3_e2e_v10i.json`(+`_smoke`) = v10h + `stand_home_cap` 4.0.
  - 검증(v10h best_stop_restart 결정적 정책, cycle 0.35, seed 61003, 4 env, 세션 임시 폴더 `check_home_i.py`): 걷기·감속 중 추가 비용 0, 정지 중 v10e 대비 추가 비용이 스텝당 v10h -0.038 → v10i -0.049(상한을 넘은 무릎·hip pitch가 반영됨). smoke 학습(`--init`, stop_restart) 통과.
- 정지 자세 오므림 점검(사용자 요청): 위 "현재 상태" 참고. FK 스크립트: 세션 임시 폴더 `stand_width.py`.
- 영상 저장 방식 변경(사용자 요청: 속도별 저장, latest 저장 안 함). `tools/m3_e2e.py` 학습 종료 시: 마지막 단계 best 평가의 `command_*`/`reference_035`를 `videos/best_<속도×100>.mp4`로, 그 단계 gate를 `videos/gate_best.mp4`로 저장. latest/best(0.35 기준)/gate_latest 영상은 만들지 않음. smoke 학습(영상 포함)에서 best_020/025/030/035/040, gate_best 6개 생성 확인. README 6절 영상 표 갱신. 변경 전 파일은 `myeongyul_runs/code_snapshot_before_v10i/tools/m3_e2e.py.with_v10i_options`.
- v10i 학습(사용자 실행, Claude 모니터링) 3M 완료 후 분석: 위 "현재 상태" 참고. 사용자 요청으로 분석까지 하고 중단함. 다음 세션은 "다음 작업" 1번부터.
- 문서 갱신(사용자 확인 요청): README 1절(현재 상태: v10i, stop_restart gate 최고 4/8), 2절 커맨드(v10i config), 4절 curriculum(stop_restart 주기 100%), 5절 stance 설명과 버전 표(v10e~v10i), 7절 계보. `docs/M3_E2E.md`에 v10h/v10i 결과와 영상 방식 추가.
