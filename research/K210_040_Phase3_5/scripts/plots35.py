from motion35 import *
import os
os.environ['MPLCONFIGDIR']=str(T/'mpl')
import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import pandas as pd
from matplotlib.patches import Rectangle
U=R/'tables'
mpl.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#BFCCD7','text.color':'#18384E','axes.labelcolor':'#24455B','xtick.color':'#526B7E','ytick.color':'#526B7E'})
navy='#163C55';teal='#008579';orange='#CE561E';gray='#98AABA'
def save(f,n,title,sub):
    f.subplots_adjust(left=.09,right=.96,top=.78,bottom=.17,wspace=.3)
    f.text(.05,.91,title,fontsize=19,weight='bold')
    f.text(.05,.84,sub,fontsize=11,color='#526B7E')
    f.savefig(R/'figures'/n,dpi=145,facecolor='white');plt.close(f)
df=pd.read_csv(U/'frontier.csv').set_index('name')
names=['A_stock','B_P3','B_quarter','B_half','B_form','B_limit','C_350','D_210','E_AP']
lbl=['XL430','기존 XC','25%','50%','100%','속도형','W350','W210','XC + 발목']
f,(a,b)=plt.subplots(1,2,figsize=(13,6))
for ax in [a,b]:
    ax.grid(color='#DFE7EB',zorder=0);ax.axhline(.40,color='#7FA6B6',ls='--',lw=1);ax.set_ylim(.329,.435)
a.set_xlim(-6,63);a.set_xlabel('모터 추가 비용  (만 원)');a.set_ylabel('20초 시험 평균 속도  (m/s)')
b.set_xlabel('무릎 안쪽 편위 P95  (mm)     ← 작을수록 유리');b.set_xlim(6.7,13.8)
for i,k in enumerate(names):
    r=df.loc[k];col=(orange if k=='B_limit' else teal) if r.eligible_front else gray
    for j,ax in enumerate([a,b]):
        if j==0 and k in ('B_form','B_half','B_P3'):continue
        if j==1 and k[0]!='B':continue
        x=r.inward95 if j else r.cost/10000;y=r.speed
        ax.scatter(x,y,color=col,s=90,marker='o' if r.repeated else 'X',zorder=4)
        dx,dy=([(8,-6),(0,0),(9,-13),(0,0),(0,0),(8,5),(7,3),(-74,-9),(6,6)] if not j else [(0,0),(6,-13),(-20,12),(-22,-20),(-17,12),(7,5),(0,0),(0,0),(0,0)])[i]
        ax.annotate((lbl[i] if j else ('XC 25%' if i==2 else lbl[i])+'  '+str(int(r.ok))+'/30'),(x,y),xytext=(dx,dy),textcoords='offset points',fontsize=10)
for key,label,offs in [('C_low','W350 저속  30/30',(-115,-5)),('E_quarter','XC + 발목 25%  28/30',(-115,7))]:
    r=df.loc[key]
    a.scatter(r.cost/10000,r.speed,s=90,color=teal if r.eligible_front else gray,marker='o' if r.repeated else 'X',zorder=3)
    a.annotate(label,(r.cost/10000,r.speed),xytext=offs,textcoords='offset points',fontsize=9)
b.plot(df.loc[names[4:1:-1]+['B_limit'],'inward95'],df.loc[names[4:1:-1]+['B_limit'],'speed'],color=teal,alpha=.45,zorder=2)
f.text(.09,.045,'● 30회 전부 경로·포화 통과     × 미달      |      오른쪽은 동일 가격 XC430 후보만 확대해 비교. 선은 시험점 연결이며 중간 성능은 미검증.',fontsize=10)
save(f,'pareto.png','추가 비용 22.66만 원에서 순항과 최고속 후보가 갈린다','비용·속도·통과율·안쪽 편위의 비지배 후보 중 30회 모두 통과한 점을 색으로 표시했다. 장착 수정비는 제외했다.')
f,(a,b)=plt.subplots(1,2,figsize=(13,6))
ss=pd.read_csv(D/'restart.csv').groupby('policy').strict.sum()
for ax in (a,b):ax.grid(axis='y',color='#DAE3EA');ax.set_axisbelow(True)
for key,lab,col in zip(['B_P3','B_quarter','B_form','B_limit'],['기존','25%','100%','속도형'],[navy,teal,'#7652AD',orange]):
    q=np.load(E/('final_'+key+'.npz'))['qpos'][150:250,10:].reshape(-1,2,6)
    y,r,p=q[:,:,0],q[:,:,1],q[:,:,2]
    span=105+(np.cos(y)*np.sin(r)*(-24-77.5*np.cos(p))-np.sin(y)*(-16.8+77.5*np.sin(p))).sum(1)
    a.plot(3.02+np.arange(len(q))*.02,span,label=lab,color=col,lw=2)
a.set_xlabel('출발 후 시간  (s)');a.set_ylabel('골반 좌표계 무릎 축 간격  (mm)');a.legend(ncol=4,fontsize=9,loc='upper right');a.set_ylim(73,108)
for i,k in enumerate(names[1:6]):
    r=df.loc[k];b.bar(i,r.ok,color='#C4D6DF',width=.64);b.bar(i,ss[k],color=teal if i==1 else navy,width=.42);b.text(i,ss[k]+.65,str(ss[k]),ha='center')
b.set_xticks(range(5),lbl[1:6]);b.set_ylim(0,34);b.set_ylabel('0.40 m/s 반복 정지·재출발 통과  (30회 중)')
f.text(.09,.04,'왼쪽은 대표 질량·35801·첫발 0 원시 궤적. 오른쪽 연한 막대는 목표 속도와 무관한 20초 경로·포화 통과 수. 속도형은 0.40 평가 대역을 벗어난다.',fontsize=10)
save(f,'form.png','무릎 간격을 가장 넓힌 설정은 정지와 재출발에 불리했다','25% 보정은 기존보다 무릎 간격 하위 5%를 2.35 mm 넓히고 최대축 포화율 평균을 0.73%p 낮췄다.')
reg=pd.read_csv(D/'fit_regions.csv')
f,axes=plt.subplots(1,2,figsize=(12,5.7))
for ax,n in zip(axes,['Rev1_print_12','Rev1_print_13']):
    ax.set_xlim(31,74);ax.set_ylim(189,243);ax.set_aspect('equal');ax.grid(color='#E4EBEF');ax.set_axisbelow(True)
    ax.add_patch(Rectangle((35.5,192.75),34,46.5,fc='#E2F0F3',ec=navy))
    q=reg[(reg.variant=='XC430')&(reg.print_part==n)]
    for s in q.bounds_mm:
        x,y,z,X,Y,Z=json.loads(s);ax.add_patch(Rectangle((x,z),X-x,Z-z,fc=orange))
    ax.axhline(204,ls='--',color=teal);ax.text(52.5,216,n+'\n%.2f mm³'%q.overlap_mm3.sum(),ha='center',va='center',weight='bold')
    ax.set_xlabel('X  (mm)');ax.set_ylabel('Z  (mm)')
save(f,'fit.png','XC430 하우징 네 모서리가 기존 출력물과 겹친다','왼쪽 다리의 전·후 출력물별 XZ 투영. 주황색은 교차 영역 경계 상자, 점선은 피치 축이다. 오른쪽 다리도 대칭이다.')
if (D/'confirm.csv').exists():
    z=pd.read_csv(D/'confirm.csv');z['ok']=z.route*z.reserve
    z.loc[z.complete==0,['speed','impact','max_sat']]=np.nan
    z=z.groupby(['policy','scenario']).agg({'complete':'sum','route':'sum','ok':'sum','goal':'sum','speed':'mean','impact':'mean','max_sat':'mean'}).reset_index()
    z.to_csv(U/'confirm.csv',index=False)
    if len(z)==27:
        f,axes=plt.subplots(1,2,figsize=(13,6.5))
        for ax,m,t in zip(axes,['ok','goal'],['경로와 포화 기준 통과','0.40 ± 0.01 m/s까지 통과']):
            tab=z.pivot(index='scenario',columns='policy',values=m).loc[['lag2','medV','vlow','grip2','push4','vf','lag8','mix','lag28'],['B_P3','B_quarter','B_limit']]
            a=tab.values;ax.imshow(a,cmap=LinearSegmentedColormap.from_list('soft',['#FAE0C9','#F4F7FA','#00796E']),aspect='auto',vmin=0,vmax=18)
            ax.set_xticks(range(3),['기존','25%','속도형']);ax.set_yticks(range(9),['기준 2 ms','10.8 V','10.5 V','마찰 0.65','4 N 외란','10.8 V · 4 ms','8 ms','복합','28 ms']);ax.set_xlabel(t)
            for j in range(9):
                for i in range(3):ax.text(i,j,str(int(a[j,i])),ha='center',va='center',color='white' if a[j,i]>14 else navy,weight='bold')
        save(f,'robust.png','0.40 m/s 유지에는 전압과 지연 조건이 중요하다','조건별 15초 독립 시험 18회. 복합 조건은 10.5 V · 마찰 0.65 · 지연 4 ms. 속도형은 명목 조건에서 더 빠르게 걷는다.')

