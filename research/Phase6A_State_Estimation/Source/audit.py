"""Create a per-channel provenance audit and a sensor shopping/validation boundary."""
from common import *
from logging_io import save
import collections
def build():
    audit=[]
    def row(path,item,kind,source,effect,real,unit='',index='',proof='legacy/simulate.py'):
        audit.append(dict(layer=path,item=item,grade=kind,previous=source,feeds=effect,real_route=real,unit=unit,actor_index=index,evidence='Source/'+proof))
    for r in rows(R/'References/Observation_Audit.csv'):
        i=int(r['index'])
        if i<3:a=('A','gyro, legacy/timing.py','PPO + hip roll','보정한 몸통 자이로')
        elif i<6:a=('B','D imu_quat → gravity','PPO','gyro 전파 + 저동적 비력 보정')
        elif i==6:a=('A','내부 목표 p0와 램프','PPO','생성값. 실속도와 분리')
        elif i==7:a=('A','직진 0','PPO','내부 생성값')
        elif i==8:a=('B','D COM X, D yaw → 보정 명령','PPO','D2/F3 추정량 + 상대 yaw')
        elif i<22:a=('A','가상 qpos 관절 부분','PPO + 잔차 + 간격','엔코더 각에서 home 차감. 시각 보상은 B')
        elif i<35:a=('A','가상 qvel 관절 부분','PPO + 잔차 + 간격','서보 보고 속도. 양자화와 필터 지연 동반')
        elif i<48:a=('A','tanh raw 13','PPO','소프트웨어 이력. 보정 명령과 구별')
        else:a=('A','명령 시계','PPO','소프트웨어 생성. 작은 명령에서는 π')
        row('PPO',r['name'],*a,unit=r['unit'],index=i)
    entries=[
    ('경로','전신 COM X 원값','D','d.subtree_com[0] → f[82]','10 Hz, 표준편차 10 mm, 1주기 지연 → 회전항','기준 A와 A_x에 한정','m','legacy/physics.cpp'),
    ('경로','시작선 기준 COM 변위','B','start_x도 기존 D','D2 누적, F3 감쇠, B2 미사용','지지발 변위와 17개 질량중심 합. t0 원점','m','state_estimator.py'),
    ('경로','장기 절대 X와 기준 방위','C','시뮬레이터 좌표계','검증 기준 또는 지도 기준 복귀','바닥 기준 태그·외부 카메라 등 독립 관측 필요','m, rad','locomotion_controller.py'),
    ('기저','골반 위치와 속도','D','자유기저 qpos, qvel','높이·폭주 종료, 위치 평가. Actor 직접 입력 없음','실측 대체는 아래 B','m, m/s','legacy/simulate.py'),
    ('기저','상대 골반 변위와 속도','B','기존 미사용','COM 추정','지지발 변화와 IMU. 루트 원점과 골반 링크 COM 구별','m, m/s','state_estimator.py'),
    ('자세','시뮬레이터 몸통 quaternion','D','framequat imu_quat','중력 방향과 yaw, 최초 방향, 종료','실센서 추론에는 주입하지 않음','wxyz','legacy/runtime.py'),
    ('자세','상대 roll pitch yaw','B','기존 D','상대 yaw 경로 및 아래 방향','출발 수평 가정. 자이로 누적과 가속도 보정. 절대 yaw 비관측','rad','state_estimator.py'),
    ('자세','센서 비력','A','accelerometer','자세 보조와 속도 전파','중력과 동가속도 혼합. 오프셋 유지','m/s²','sensor_interface.py'),
    ('링크','어깨 2축','A','qpos 8,9 및 내부 저수준 속도','PPO 밖. 전신 COM에는 두 각 포함','별도 축 엔코더. 보행 중 동작 명령 없음','rad','sensor_interface.py'),
    ('접지','발 접촉과 지면 반력 정답','D','l/r_floor_force, grf','착지 충격, 단일 지지 정답 평가','실제 필터에 미전달','N','legacy/sensor_plant.cpp'),
    ('접지','접촉 신뢰 가중치','B','위상·기하·관성 잔차','좌우 혼합과 전환','접촉 확률로 보정되지 않은 연속 가중치','0..1','contact_estimation.py'),
    ('접지','지면 반력 직접 계측','C','기존 미탑재','추후 평가','교정 힘판 또는 하중 센서 필요. 이진 접점은 힘 미제공','N','legacy/sensor_plant.cpp'),
    ('접지','접촉점 미끄럼 정답','D','contactForce, jac, qvel','평가 전용','독립 영상·힘판으로 대조 후보','m/s','legacy/sensor_plant.cpp'),
    ('접지','미끄럼 의심','B','기구학 모순 + 속도 잔차','감시, 지속시 시험 중단','양발 동반 미끄럼 누락 가능','m, m/s','confidence_monitor.py'),
    ('접지','발의 전역 위치와 속도','D','l_pos, r_pos, *_linvel, corners','보폭과 착지 분석','센서 추정기는 상대 좌표 FK만 사용','m, m/s','legacy/runtime.py'),
    ('간격','가상 거리·접촉 25쌍','D','d.sensordata[gap/hit]','기존 보호 및 평가','센서 후보에서는 평가만','m, N','legacy/physics.cpp'),
    ('간격','근접 보호','B','기존 D 관절과 예측 기하','목표 변경. PPO 이후','별도 기준 자세에 관측 q,dq만 복원, CAD 거리 25쌍 계산. 공차 검증 필요','m','legacy/sensor_plant.cpp'),
    ('명령','실제 의도와 통신 버퍼','A','요청→램프→p[0]→Actor','내부 기록. 4 ms 전 목표 유지','요청·발행·수신과 만료 기록 분리','s','legacy/timing.py'),
    ('명령','모터에 실제 적용된 시각과 토크','D','2 ms 가상 서보, raw/applied','물리와 부하 평가','지연은 응답에서 추정. 정확한 토크는 계측 필요','s, Nm','legacy/sensor_plant.cpp'),
    ('명령','직전 보정 행동','A','raw와 별도 prev','0.1 예측 0.08 rad 제한','무송신 로그에서 보정 전후 분리','rad','experiment.py'),
    ('명령','전진 실속도 되먹임 선택 분기','D','challenge와 hist[:,83]','기준에서 미사용','센서 모드에서 assert로 차단','m/s','legacy/simulate.py'),
    ('평가','비정상 기울기·기저 하강·속도','D','gravity, states, base_height','시뮬레이터 종료 판정','물리 보호 장치 성능과 구별','rad, m','legacy/simulate.py'),
    ('학습','특권 critic 입력','D','과거 120차원 훈련 전용','이번 추론·최적화에서 제외','추후 학습 시 actor와 분리','-','legacy/runtime.py')]
    for a in entries:row(*a[:-1],proof=a[-1])
    save(R/'Privileged_Information_Audit.csv',audit)
    data=[
    ('15축 위치','기존 후보','4096 count/rev','50 Hz, 지연 4 ms','영점 σ 0.04°→0.5°, 읽기 σ 0.01°','영점·부호·단회전 경계, 전원 복귀','ROBOTIS e-Manual, BOM 4종','기준안 증분 0'),
    ('13축 속도','기존 후보','0.229 rev/min 단위','50 Hz','추가 σ 0.003 rad/s','필터 지연과 실제 관절 속도 대조','ROBOTIS Present Velocity 128','기준안 증분 0'),
    ('몸통 자이로','U601 후보','2.8 mdps/√Hz','500 Hz, 설정 2 ms','백색 σ 0.028 °/s, 잔류 σ 0.012→0.15 °/s','정지·가열·진동·포화','TDK ICM-42688-P, 등가대역 100 Hz 가정','기준안 증분 0'),
    ('몸통 가속도계','U601 후보','70 µg/√Hz','500 Hz','백색 σ 0.00687 m/s², 잔류 σ 0.015→0.10 m/s²','6면 축·온도·장착 오차 σ 0.04→0.5°','TDK ICM-42688-P, 등가대역 100 Hz 가정','기준안 증분 0'),
    ('U2D2와 Pi 5','기존 후보','실시간성 미측정','50 Hz','명령/관절/IMU 4/4/2→8/8/4 ms, 시각 +1 ms, 누락 1% 또는 4연속','동시 부하에서 시간 기록과 예외 처리','BOM, Selected.json, 탐색','기준안 증분 0'),
    ('발 접점','미선정','보행 위상 검증용','미정','좌우 가중치 8% 반전만 시험','힘·절대위치 제공 안 됨. 지지판단 오류가 병목이면 평가','현재 BOM 미확정','추가 비용·질량 미견적. 2개 이상 입력, 가동부 배선과 디바운스 필요'),
    ('머리 RGB-D','기존 카메라 후보','영상·깊이·시각','실측 필요','영상 실험 없음','가림, E-X 변형, 깊이 정렬, 프레임 지연, 동시 추론','통합 센서 문서 HP60C 후보','재사용 전제. 연산·전력 증분 미측정'),
    ('고정 카메라와 표식','시험실 기준','외부 기준 궤적','60 fps 이상 설계 목표','측정 전','골반-표식 변환, 스케일, 시간, 가림, 재투영 잔차','AprilTag 3','대여 우선, 표식 질량 실측·비용 미정, 외부 PC 처리')]
    save(R/'Sensor_Requirements.csv',[dict(zip('item status spec rate exploration validation source delta'.split(),v)) for v in data])
    save(F/'joint_map.csv',[dict(index=i,**{k:('TBD' if v is None else v) for k,v in m.items()}) for i,m in enumerate(load(S/'legacy/Deployment_Code/settings.json')['mapping'])])
if __name__=='__main__':build()
