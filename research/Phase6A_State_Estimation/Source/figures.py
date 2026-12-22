"""All panels are read from the simulation register and 50 Hz traces."""
from pathlib import Path
import os
os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[1]/'Checks/mpl'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
from matplotlib.colors import LinearSegmentedColormap
from logging_io import save
import numpy as np,csv
root=Path(__file__).resolve().parents[1]
def records(path):return list(csv.DictReader((root/path).open(encoding='utf-8-sig')))
def read(case):
    with np.load(root/'Logs/traces'/(case+'.npz')) as z:return dict(z)
def trace(m,scene='std',v=35,seed=61003,lead=0):
    return read(('test' if seed<62000 else 'confirm')+f'_{m}_N2_W_{scene}_nominal_{seed}_{lead}_{v}')
ink='#162D43';teal='#007C71';amber='#C45429';gray='#5A7083';blue='#456CC9';paper='#F4F7FA'
plt.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,
    'axes.spines.left':False,'axes.spines.bottom':False,'axes.labelcolor':ink,'text.color':ink,'xtick.color':gray,'ytick.color':gray,
    'axes.titleweight':'bold','axes.titlelocation':'left','xtick.major.size':0,'ytick.major.size':0,'xtick.major.pad':7,'ytick.major.pad':7,
    'axes.titlepad':12,'font.size':11,'axes.grid':True,'axes.axisbelow':True,'grid.color':'#DEE6EB','grid.linewidth':.7})
def header(f,title,sub):
    f.text(.057,.93,title,weight='bold',fontsize=20,color=ink)
    f.text(.057,.876,sub,fontsize=11.5,color=gray)
def footer(f,name,note):
    f.text(.057,.035,note,fontsize=10,color=gray)
    f.savefig(root/'Graphs'/(name+'.png'),dpi=165)
    plt.close(f)
def outcomes():
    data=records('Checks/Combined_W.csv')
    fig,axs=plt.subplots(1,2,figsize=(13,6.4));fig.subplots_adjust(left=.092,right=.969,wspace=.19,top=.76,bottom=.18)
    header(fig,'0.35 m/s에서는 반복까지 통과했고, 0.40 m/s 재출발은 불안정했다','N2_W  /  독립 검증과 추가 검증 합계  /  두 시작 위상  /  사전 정한 모든 판정을 만족한 횟수')
    for a,sc,title in zip(axs,['std','cycle'],['20초 직진','36초 정지 및 재출발']):
        a.set_title(title);a.set_xlim(-.5,2.5);a.set_ylim(0,1.21)
        for i,(m,label,c) in enumerate([('B2','방향만',gray),('A_x','실제 X 대조',blue),('D2','누적 변위',amber),('F3','상대 변위',teal)]):
            r=[next(d for d in data if d['method']==m and d['requested']==v and d['scenario']==sc) for v in ['0.2','0.35','0.4']]
            x=np.arange(3)+.217*(i-1.5);h=np.array([int(d['passed'])/int(d['n']) for d in r])
            a.bar(x,h,width=.18,color=c,label=label,zorder=2)
            for j,z in enumerate(r):a.text(x[j],h[j]+.025,z['passed']+'/'+z['n'],ha='center',fontsize=8.7,color=c,weight='bold')
        a.set_xticks([0,1,2],['0.20 m/s','0.35 m/s','0.40 m/s']);a.set_yticks([0,.25,.50,.75,1],['0%','25%','50%','75%','100%'])
        a.grid(axis='x',visible=False)
    axs[0].legend(loc='lower left',ncol=4,bbox_to_anchor=(.22,1.026),frameon=False,fontsize=10,columnspacing=1.2,handlelength=1.4)
    footer(fig,'01_performance','실제 X 대조군만 시뮬레이터의 횡좌표를 쓴다. 중단은 실패에 포함한다. 동일 시드의 두 위상은 독립 표본이 아니다.')
def lateral():
    fig,axs=plt.subplots(2,1,figsize=(13,8));fig.subplots_adjust(left=.095,right=.96,top=.776,bottom=.14,hspace=.55)
    header(fig,'방향을 맞춰도 시작선에서 멀어질 수 있다','N2_W  /  0.35 m/s 직진  /  시드 61003  /  첫 단일 지지 왼발  /  왼쪽 +X')
    for j,ax in enumerate(axs):
        ax.set_xlim(0,20);ax.set_xticks(np.arange(0,21,2));ax.set_ylabel('횡변위 (mm)')
        ax.axhline(0,color=gray,lw=.65)
        if not j:
            ax.set_title('방식별 실제 COM 궤적');ax.axhspan(-100,100,color='#EAF5F2')
            for y in [-100,100]:ax.axhline(y,color='#68A59C',ls='--',lw=1)
            for m,c,lab in [('B2',amber,'방향만'),('F3',teal,'상대 변위')]:
                z=trace(m);x=z['com'][:,0]*1000;t=(1+np.arange(len(x)))/50
                ax.plot(t,x,color=c,lw=1.15,label=f'{lab}   최대 {np.max(abs(x)):.1f} mm')
        else:
            ax.set_title('상대 변위 보정 중 전신 COM 추정');ax.set_xlabel('경과 시간 (초)')
            ax.plot(t,x,color=ink,lw=1.65,label='MuJoCo 평가값')
            ax.plot(t,z['est'][:,0]*1000,color=teal,lw=1.35,ls='--',label='IMU + 엔코더')
        ax.legend(loc='lower right',bbox_to_anchor=(1,1.01),ncol=2,frameon=False,fontsize=10)
    footer(fig,'02_trajectory','음영은 ±100 mm 허용대다. 아래 두 선은 같은 궤적에서 나온 평가값과 추정값이다. 50 Hz 원시 표본을 사용했다.')
def cycle():
    fig,axs=plt.subplots(2,1,figsize=(13,7.6));fig.subplots_adjust(left=.09,right=.96,top=.774,bottom=.14,hspace=.57)
    header(fig,'같은 추정기에서 속도에 따라 재출발 결과가 갈렸다','N2_W  /  상대 변위 보정 F3  /  시드 61003  /  위상 1  /  36초 반복 시험')
    for j,(ax,spd) in enumerate(zip(axs,[35,40])):
        z=trace('F3','cycle',spd,61003,1);t=(np.arange(len(z['tilt']))+1)/50
        ax.set_title(f'목표 {spd/100:.2f} m/s     '+('세 차례 재출발 통과' if not j else f'{t[-1]:.2f}초 기울기 초과로 종료'))
        for u in [8,18,28]:
            ax.axvspan(u,u+2,color='#DDE8EF')
            ax.axvline(u+2,ls=':',color=gray)
        ax.set_xlim(0,36);ax.set_ylim(0,35);ax.set_ylabel('몸통 기울기 (도)')
        ax.set_xticks(np.arange(0,37,2));ax.axhline(30,color=amber,lw=.85,ls='--')
        ax.plot(t,z['tilt'],color=teal if j==0 else amber,lw=1.28)
        if j:
            ax.set_xlabel('경과 시간 (초)')
            ax.scatter(t[-1],z['tilt'][-1],color=amber)
            ax.text(21,14,'종료 이후 평가값 없음',color=gray)
    footer(fig,'03_restart','회색 음영은 정지 평가 구간이다. 점선은 재출발 명령 시점이고 주황 수평선은 30도 중단 기준이다.')
def stress():
    rows=records('Method_Comparison.csv')
    tags=['nominal','bias','mount','zero','backlash','friction','slip','contact','drop','fault','delay','asym','impact']
    titles=['기본','IMU 바이어스','장착 각도','영점 오차','유격','저마찰','일시 미끄럼','지지 반전','관절 결측','연속 결측','지연 증가','비대칭 질량','횡충격']
    fig,ax=plt.subplots(figsize=(11,8.4));fig.subplots_adjust(top=.772,left=.24,right=.92,bottom=.115)
    header(fig,'센서와 물리 조건을 하나씩 바꾼 결과','N2_W  /  시드 61211  /  각 칸은 두 시작 위상 중 직진 통과 횟수')
    cols=[(v,m) for v in ['0.35','0.4'] for m in ['D2','F3']]
    a=[[int(next(d['passed'] for d in rows if d['section']=='robust' and d['stress']==k and d['requested']==v and d['method']==m)) for v,m in cols] for k in tags]
    ax.grid(False);ax.imshow(a,cmap=LinearSegmentedColormap.from_list('tiles',['#F6E1D7','#E6EEF3','#B3DFD4']),aspect='auto',vmin=0,vmax=2)
    for i,row in enumerate(a):
        for j,z in enumerate(row):ax.text(j,i,str(z)+' / 2',ha='center',va='center',weight='bold',color=[amber,gray,'#005043'][z])
    ax.set_xticks(np.arange(4),['0.35   누적','0.35   상대','0.40   누적','0.40   상대']);ax.xaxis.tick_top()
    ax.set_yticks(np.arange(len(a)),titles)
    for x in [.5,1.5,2.5]:ax.axvline(x,color='white',lw=4 if x==1.5 else 1)
    for y in np.arange(.5,12.4):ax.axhline(y,color='white',lw=1)
    footer(fig,'04_robustness','외란 시점 이전의 중단도 실패에 포함했다. 연속 결측에 따른 신뢰도 중단은 낙상과 구분한다. 지연에는 시각 오차도 포함했다.')
if __name__=='__main__':outcomes();lateral();cycle();stress()
