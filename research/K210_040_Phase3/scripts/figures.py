from results import *
os.environ['MPLCONFIGDIR']=str(R.parent/'p631scratch/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
fontManager.addfont('C:/Windows/Fonts/malgun.ttf')
navy='#153148';teal='#00786e';red='#bb4614';grey='#8092a4'
mpl.rcParams.update({'font.family':'Malgun Gothic','font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.left':False,'axes.spines.right':False,'axes.edgecolor':'#d1dce3','text.color':navy,'xtick.color':navy,'ytick.color':navy,'axes.titlecolor':navy,'xtick.major.size':0,'ytick.major.size':0})
out=R/'figures';out.mkdir(exist_ok=True)
tab=pd.read_csv(O/'performance.csv')
idx=tab[(tab.scenario=='normal')&(tab.stage=='main')].set_index(['code','mode'])
def canvas(title,desc,n=2):
    f,ax=plt.subplots(2,n,figsize=(12,7.6))
    f.subplots_adjust(top=.81,left=.085,right=.965,bottom=.12,wspace=.21,hspace=.5)
    f.text(.052,.916,title,fontsize=19,weight='bold')
    f.text(.052,.866,desc)
    for g in ax.flat:g.set_axisbelow(True);g.grid(axis='y',color='#e0e9ee')
    return f,ax.flat
def save(f,name,note):
    f.text(.045,.034,note,color='#47637a',fontsize=10)
    f.savefig(out/name,dpi=145);plt.close(f)
f,axes=canvas('고관절 피치 모터와 보행 제어의 효과','표준 직진 시험   /   각 20초 × 30회     ·     회색은 Phase 2, 청록은 Phase 3 고속 설정     ·     주황 점선은 이번 평가 기준')
for g,(k,label,lim,cut) in zip(axes,[('speed','전진 속도  (m/s)',(.33,.423),.4),('impact','착지 P95  (체중 배수)',(1.2,1.94),1.8),('max_sat','가장 많이 포화된 관절의 포화율  (%)',(0,73),20),('lat_max','최대 횡편차의 평균  (cm)',(0,13),10)]):
    g.set_title(label,loc='left',weight='bold',pad=9)
    g.set_xticks(range(3),['A   XL430','B   XC430','C   W350']);g.set_ylim(*lim)
    g.axhline(cut,color=red,ls='--',lw=1.4,zorder=2)
    for mode,pos,color in [('P2',-.18,grey),('speed',.18,teal)]:
        vals=np.array([idx.loc[(c,mode),k] for c in 'ABC'])*(100 if k=='lat_max' else 1)
        xx=np.arange(3)+pos
        if k in ('speed','impact'):
            g.scatter(xx,vals,s=70,color=color,zorder=4)
            g.set_xlim(-.54,2.54)
            if k=='speed':
                for j,c in enumerate('ABC'):g.vlines(xx[j],idx.loc[(c,mode),'v_min'],idx.loc[(c,mode),'v_max'],color=color,lw=2.5)
        else:g.bar(xx,vals,width=.33,color=color)
        for x,y in zip(xx,vals):
            g.text(x,y+np.ptp(lim)*(.084 if k=='speed' else .04),f'{y:.3f}' if k=='speed' else f'{y:.2f}' if k=='impact' else f'{y:.1f}',ha='center',c=color,weight='bold',bbox=dict(fc='white',ec='none',alpha=.9,pad=.4))
save(f,'01_motors.png','속도 선은 시행별 최솟값과 최댓값이다. 허용 속도는 0.390~0.410 m/s다. 포화율 20%는 실물 정격과 별개인 선별 기준이다.')
f,ax=canvas('XC430에서 직진과 정지 후 재출발을 좌우한 조건','여유 우선 설정   /   대표 질량의 실제 시뮬레이션 궤적     ·     같은 초기 조건에서 보정 방식 비교',1)
for j,(names,labels,key) in enumerate([(['off_normal','slow_normal'],['횡위치 보정 해제','10 Hz 위치 보정'],'횡편차  (cm)'),(['base_cycle','reset_cycle'],['기존 감속','1.35초 감속과 위상 재설정'],'전진 속도  (m/s)')]):
    g=ax[j];g.set_title(key,loc='left',weight='bold',pad=9)
    for name,lab,color in zip(names,labels,[grey,teal]):
        z=np.load(R/'evidence'/f'B_margin_{name}.npz')['com']
        v=(z[:-25,1]-z[25:,1])/.5 if j else (z[:,0]-z[0,0])*100
        g.plot(np.arange(1,len(v)+1)/50+(.25 if j else 0),v,label=lab,color=color,lw=1.7)
    if j:g.axvspan(6,10,color='#edb750',alpha=.17);g.axhline(.4,color=red,ls='--',lw=1)
    else:g.axhspan(-10,10,color=teal,alpha=.07)
    g.legend(frameon=False,ncol=2,loc='lower left' if j else 'upper left');g.set_xlabel('시간 (초)')
save(f,'02_control.png','위쪽 음영은 ±10 cm, 아래쪽 음영은 감속 시작부터 재출발 명령까지다. 속도는 0.5초 구간 평균이다. 대표 1회이므로 집계표와 함께 해석한다.')
fig,g=plt.subplots(figsize=(12,5.5));fig.subplots_adjust(left=.17,right=.97,top=.75,bottom=.21)
labels=['표준','구동 4 ms','구동 8 ms','합계 28 ms','10.5 V','마찰 0.65','마찰 0.45','외란 2 N','외란 4 N','복합']
mat=[]
for code,mode in [('A','speed'),('C','speed'),('B','speed'),('B','robust'),('B','margin')]:
    v=tab[(tab.code==code)&(tab['mode']==mode)&(tab.stage==('confirm' if mode=='margin' else 'main'))].set_index('scenario')
    mat.append([(v.loc[k,'goal'],v.loc[k,'n']) for k in ['normal','lag4','lag8','lag28','lowV','grip','slip','push2','push','mix']])
g.imshow([[a/b for a,b in row] for row in mat],cmap='GnBu',vmin=-.15,vmax=1.1,aspect='auto')
for i,row in enumerate(mat):
    for j,(a,b) in enumerate(row):g.text(j,i,f'{a}/{b}',color='white' if a/b>.60 else navy,ha='center',va='center',weight='bold')
g.set_yticks(range(5),['XL430 고속','W350 고속','XC430 고속','XC430 강건성 우선','XC430 여유 우선'])
g.set_xticks(range(10),labels,rotation=16)
fig.text(.055,.896,'조건별 0.4 m/s 종합 통과 횟수',fontsize=19,weight='bold')
fig.text(.055,.813,'완주 · 기하 · 착지 · 경로 · 자세 · 속도 · 포화 기준을 모두 적용했다. 0회에는 속도 미달과 포화 초과도 포함된다.')
save(fig,'03_stress.png','표준 20초, 나머지 12초. 여유 우선은 별도 시드에서 평가했다. 복합은 마찰 0.65, 10.5 V, 구동 4 ms다. 28 ms는 관측 20 ms와 구동 8 ms의 합이다.')
