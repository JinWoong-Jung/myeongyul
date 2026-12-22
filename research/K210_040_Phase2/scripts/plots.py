from analyze import *
import os
os.environ['MPLCONFIGDIR']=str(R.parent/'p631scratch/mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import fontManager
fontManager.addfont('C:/Windows/Fonts/malgun.ttf')
navy='#143249';teal='#007D76';orange='#BC4C19';grey='#8293A7'
mpl.rcParams.update({'font.family':'Malgun Gothic','font.size':11,'axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.left':False,'axes.spines.right':False,'axes.edgecolor':'#d1dce3','text.color':navy,'xtick.color':navy,'ytick.color':navy,'axes.labelcolor':navy,'axes.titlecolor':navy,'xtick.major.size':0,'ytick.major.size':0})
out=R/'figures';out.mkdir(exist_ok=True)
labels=['A   XL430','B   XC430','C   W350','D   W210']
def canvas(title,desc):
    fig,ax=plt.subplots(2,2,figsize=(13,8))
    fig.subplots_adjust(top=.805,left=.072,right=.969,bottom=.118,wspace=.22,hspace=.48)
    fig.text(.045,.933,title,fontsize=20,weight='bold')
    fig.text(.046,.885,desc,fontsize=12)
    for g in ax.flat:g.set_axisbelow(True);g.grid(axis='y',color='#e0e9ee')
    return fig,ax.flat
def save(f,name,note):
    f.text(.048,.035,note,color='#47637a',fontsize=10)
    f.savefig(out/name,dpi=150);plt.close(f)
b=pd.read_csv(D/'summary.csv')
f,ax=canvas('보정 후 W350이 가장 빨랐지만 0.400 m/s에는 미달했다','K210    /    모터별 20초 × 30회     ·     회색은 보정 전, 청록은 보정 후     ·     A의 보정 전 완주 기록은 없음')
xx=np.arange(4)
for j,(col,title,lim,cut) in enumerate([('speed','01   정상 구간 전진 속도  (m/s)',(.329,.412),.4),('impact','02   착지 P95  (체중 배수)',(1.48,2.64),1.8),('hp','03   고관절 피치 포화율  (%)',(0,70),None),('band_n','04   완주 · 기하 · 착지 · 속도 범위 동시 통과  (회)',(0,36),None)]):
    g=ax[j];g.set_title(title,loc='left',fontweight='bold',pad=10);g.set_ylim(*lim)
    g.set_xticks(xx,labels);g.set_xlim(-.55,3.55)
    if cut:g.axhline(cut,color=orange,ls='--',lw=1.5)
    if j==0:g.axhspan(.36,.4,color=teal,alpha=.055)
    for mode,color,pos in [('before',grey,-.18),('after',teal,.18)]:
        dat=b[b['mode']==mode];ys=dat[col].to_numpy()
        if j in [0,1]:
            g.scatter(xx+pos,ys,color=color,s=65,zorder=3)
            if j==0:g.vlines(xx+pos,dat.v_min,dat.v_max,color=color,lw=2)
            else:g.scatter(xx+pos,dat.impact_max,marker='_',s=150,color=color)
        else:g.bar(xx+pos,ys,width=.33,color=color)
        for i,y in enumerate(ys):
            value='—' if np.isnan(y) else f'{y:.{[3,2,1,0][j]}f}'
            offset=0.075 if j==0 else .018
            if j==1:offset=-.083 if mode=='after' else .128
            g.text(i+pos,lim[0]+.035*np.ptp(lim) if np.isnan(y) else y+offset*np.ptp(lim),value,ha='center',color=color,fontsize=10,weight='bold',bbox=dict(facecolor='white',edgecolor='none',pad=.3,alpha=.9) if j<2 else None)
save(f,'01_comparison.png','속도 선은 최저~최고, 착지 가로 표시는 시행별 P95 중 최댓값. 통과 범위는 0.36~0.44 m/s이며 0.400 m/s 도달과 구분한다. B의 착지 최댓값은 1.800297배다.')
p=pd.read_csv(D/'phase_means.csv')
f,ax=canvas('다리를 앞으로 내밀 때와 체중을 받을 때 부하가 달라진다','각 다리의 제어 위상을 45°씩 분할    /    양다리와 완주 시행의 평균    /    0번 구간은 -180°부터 시작')
for j,(col,title) in enumerate([('support_pct','01   해당 발 지지 비율  (%)'),('angle_deg','02   고관절 피치 각도  (°)'),('sat_pct','03   고관절 피치 포화율  (%)'),('torque','04   발목 피치 적용 토크 RMS  (N·m)')]):
    g=ax[j];g.set_title(title,loc='left',weight='bold',pad=10);g.set_xticks(range(8))
    for c,mode,color,lbl in [('A','after','#b66312','A 보정 후'),('C','after',teal,'C 보정 후'),('D','before',grey,'D 보정 전'),('D','after','#3854a4','D 보정 후')]:
        z=p[(p.code==c)&(p['mode']==mode)&(p.joint==('ankle_pitch' if j==3 else 'hip_pitch'))]
        g.plot(z.bin,z[col],marker='o',lw=2,ms=4,color=color,label=lbl,ls='--' if mode=='before' else '-')
    if j==0:g.legend(frameon=False,ncol=2,fontsize=9,loc='lower left')
save(f,'02_phase.png','대체로 3~4번 구간에서 발이 지면을 떠나고 5~6번에서 접촉한다. 구간 경계는 발의 실제 착지 시각과 일치하지 않는다. 전체 네 모터의 수치는 phase_means.csv에 수록했다.')
z=pd.read_csv(D/'boundary_summary.csv')
if len(z)==28:
    f,ax=canvas('같은 제어 설정을 다른 모터에 적용하면 어떻게 달라지나','별도 초기 자세 3종 × 질량 3종 × 선행발 2종    /    칸 안은 완주 · 기하 · 착지 통과 횟수와 완주 평균 속도')
    for j,c in enumerate('ABCD'):
        g=ax[j];g.set_title(labels[j]+' 장착',loc='left',weight='bold',pad=9)
        g.grid(False)
        q=z[(z.code==c)&(z.factor==1)]
        g.set_xlim(0,4);g.set_ylim(0,1);g.set_yticks([]);g.set_xticks(np.arange(4)+.5,[k+' 설정' for k in 'ABCD'])
        for i,row in enumerate(q.itertuples()):
            g.add_patch(plt.Rectangle((i+.015,0),.97,1,color=mpl.colormaps['GnBu'](.08+.82*row.safe_n/18)))
            ink='white' if row.safe_n>=12 else navy
            g.text(i+.5,.61,f'{row.safe_n}/18',color=ink,weight='bold',fontsize=17,ha='center')
            g.text(i+.5,.32,'미완주' if row.complete_n==0 else f'{row.speed:.3f} m/s',color=ink,ha='center')
    save(f,'03_crossover.png','추가 탐색용 20초 시험. 속도는 완주한 시행만의 평균이므로 통과 횟수를 먼저 확인한다. 주 평가 30회에는 포함하지 않았다.')
