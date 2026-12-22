from figures import *
t=pd.read_csv(O/'locked.csv').set_index('scenario')
f,ax=canvas('XC430 최종 설정   /   0.4 m/s에 도달하는 조건과 한계','왼쪽은 구동 지연 2 ms에서 세 차례 멈추고 다시 걸은 대표 궤적이다. 오른쪽은 별도 12초 시험의 통과 횟수다.')
f.subplots_adjust(wspace=.42)
a=np.load(R/'evidence/aligned_lag2_1.025_0_32003_0.npz')
z=a['com']
for i in (0,2):
    g=ax[i];g.set_xlim(0,36);g.set_xticks(range(0,37,4))
    for start in [6,16,26]:g.axvspan(start,start+4,color='#edb750',alpha=.18)
    if i==0:
        g.set_title('전진 속도 (m/s)   ·   1초 이동평균',loc='left',weight='bold')
        g.plot(np.arange(len(z)-50)/50+.52,z[:-50,1]-z[50:,1],color=teal)
        g.axhline(.4,color=red,ls='--',lw=1)
    else:
        g.set_title('횡편차 (cm)',loc='left',weight='bold');g.set_xlabel('시간 (초)')
        g.plot(np.arange(len(z))/50+.02,100*(z[:,0]-z[0,0]),color=teal)
        g.set_ylim(-12,12)
        for v in [-10,10]:g.axhline(v,color=red,ls='--',lw=1)
for g,names,lab,title in [(ax[1],['lag4','lag8','lag28','v108','v105'],['구동 4 ms','구동 8 ms','관측 포함 28 ms','10.8 V','10.5 V'],'지연 및 공급 전압'),(ax[3],['grip2','slip2','p2','p4','mix'],['마찰 0.65','마찰 0.45','외란 2 N','외란 4 N','복합 조건'],'마찰 및 외란')]:
    g.set_title(title,loc='left',weight='bold')
    g.grid(False);g.set_xlim(0,14);g.set_xticks([])
    g.set_yticks(np.arange(5),lab);g.invert_yaxis()
    for j,name in enumerate(names):
        r=t.loc[name]
        g.barh(j,12,color='#ecf1f4',height=.55)
        g.barh(j,r.goal,color=teal if r.goal>=10 else '#c97036',height=.55)
        g.text(12.3,j,f'{int(r.goal)}/12',va='center')
save(f,'00_final.png','주황 음영은 감속과 정지 구간이다. 통과에는 완주, 기하, 충격, 경로, 자세, 0.39~0.41 m/s, 최대 관절 포화율 20% 이하를 요구했다.')
