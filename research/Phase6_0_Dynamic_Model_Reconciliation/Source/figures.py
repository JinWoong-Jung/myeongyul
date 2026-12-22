"""Plots from closed ledgers and archived runs only."""
import os
from geometry import *
os.environ['MPLCONFIGDIR']=str(root/'Checks/mpl')
import matplotlib as mpl
mpl.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.ticker import MultipleLocator
from matplotlib import font_manager
from results import f
mpl.rcParams.update({'font.family':font_manager.FontProperties(fname='C:/Windows/Fonts/malgun.ttf').get_name(),'axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'xtick.major.size':0,'ytick.major.size':0,'text.color':'#17374A','axes.labelcolor':'#48617A','xtick.color':'#49667A','ytick.color':'#49667A','axes.titleweight':'bold'})
ink='#15364A';teal='#007D70';blue='#345CA1';muted='#71899D';orange='#BB502A';rule='#DAE5EB';light='#EEF3F5'
def grid(a,axis='y'):
 a.set_axisbelow(True);a.grid(axis=axis,color=rule,linewidth=.75)
def header(fig,title,desc):
 fig.text(.065,.923,title,fontsize=21,weight='bold')
 fig.text(.065,.867,desc,fontsize=12,color='#50677A')
def save(fig,file,source):
 fig.text(.065,.035,source,fontsize=9,color='#546C7A')
 fig.text(.94,.035,'SKKAI    /    PHASE 6-0',ha='right',fontsize=9,weight='bold')
 fig.savefig(root/'Graphs'/(file+'.png'),dpi=155,facecolor='white');plt.close(fig)
def mass():
 a=read('Mass_Reconciliation.csv')
 fig=plt.figure(figsize=(13.8,7.6));header(fig,'같은 링크에서 달라진 질량','중립 자세, 몸 의상 포함   ·   왼쪽 다리 6개 링크   ·   실물 계량 전 추정치')
 ax=fig.add_axes([.145,.16,.43,.6]);priv=fig.add_axes([.685,.16,.25,.6])
 links=['l_hip_yaw','l_hip_roll','l_thigh','l_shank','l_ankle','l_foot'];y=np.arange(6)
 for j,(key,label,col) in enumerate(zip(['N2_X','N2_W','M2','M3'],['M0','M1','M2','M3'],[muted,blue,orange,teal])):
  m=[next(f(x,'g') for x in a if x['model']==key and x['link']==l)for l in links]
  ax.scatter(m,y+(j-1.5)*.145,color=col,s=63,label=label,zorder=4)
  if j==3:
   for i,v in enumerate(m):ax.text(v+6,i+.29,'%.1f'%v,color=teal,va='center',fontsize=10)
 ax.legend(frameon=False,ncol=4,loc='lower left',bbox_to_anchor=(0,1.01),borderaxespad=0,handletextpad=.3)
 ax.set(yticks=y,yticklabels=['고관절 요','고관절 롤','허벅지','정강이','발목','발'],xlim=(0,203),ylim=(5.6,-.6),xlabel='링크 질량 (g)');grid(ax,'x')
 z=read('Checks/O21_Bridge.csv');keys=['X_lower_only','X_full','M2_full','M3_full']
 zz=[float(next(x for x in z if x['link']=='l_shank' and x['group']==k)['world_COM_mm'].split()[2]) for k in keys]
 priv.set_title('왼쪽 정강이 COM 높이',loc='left',pad=15);priv.set(xlim=(80,119),ylim=(3.65,-.65),yticks=range(4),yticklabels=['M0 하체만','M0 전체','M2 전체','M3 전체'],xlabel='중립 좌표의 Z (mm)')
 grid(priv,'x')
 for i,(v,c) in enumerate(zip(zz,[muted,blue,orange,teal])):
  priv.hlines(i,80,v,color=c,lw=4);priv.scatter(v,i,color=c,s=86);priv.text(v+1.25,i,'%.1f'%v,va='center',color=c)
 save(fig,'01_link_mass','Mass_Reconciliation.csv   ·   Checks/O21_Bridge.csv   /   M0의 바지 배정만으로 정강이 COM이 약 14.7 mm 상승')
def gait():
 a=read('Walking_Comparison.csv');tags=['N2_X','N2_W','M2','M3','M5_pair','M5_access']
 fig=plt.figure(figsize=(13.8,7.6));header(fig,'같은 정책, 같은 시드에서의 통과 횟수','D2 + F3   ·   양쪽 시작 위상 각 8회   ·   전체 시험을 통과한 횟수 / 16회')
 for i,(v,sc) in enumerate([('0.35','std'),('0.35','cycle'),('0.4','std'),('0.4','cycle')]):
  ax=fig.add_axes([.189+i*.198,.14,.175,.605]);ax.set(xlim=(0,19),ylim=(5.65,-.65),xticks=[],yticks=range(6),yticklabels=['M0   N2_X','M1   N2_W','M2   Inventor','M3   정합 명목','M5   전력선','M5   부속 포함']if i==0 else ['']*6)
  ax.set_title(('%.2f'%float(v))+' m/s   '+('직진'if sc=='std' else '재출발'),pad=15,loc='left',fontsize=12)
  for j,k in enumerate(tags):
   r=next(x for x in a if x['requested']==v and x['scenario']==sc and x['model']==k)
   assert r['n']=='16'
   p=int(r['passed']);c=teal if j==3 else (blue if i<2 else muted)
   ax.barh(j,16,height=.42,color=light);ax.barh(j,p,height=.42,color=c);ax.text(18.7,j,str(p),ha='right',va='center',color=c if j==3 else ink,weight='bold')
 save(fig,'02_pass','Walking_Comparison.csv   /   20초 직진과 36초 3회 재출발은 서로 다른 시험이며, 각 재출발 구간은 독립 시행으로 세지 않음')
def lateral():
 fig=plt.figure(figsize=(13.8,7.6));header(fig,'0.40 m/s 재출발에서 누적된 횡이탈','M3   ·   시드 61057, 위상 1   ·   횡위치 기준은 시작 시점의 전신 COM   ·   +X는 로봇 왼쪽')
 ax=fig.add_axes([.105,.385,.83,.365]);bx=fig.add_axes([.105,.156,.83,.147])
 z=np.load('Logs/traces/main0_F3_M3_cycle_nominal_61057_1_40.npz');t=np.arange(len(z['com']))*.02+.018
 a=z['com'][:,0]*1000;b=z['est'][:,0]*1000
 for h in [ax,bx]:
  for lo in [6,16,26]:h.axvspan(lo,lo+4,color=light,lw=0)
  for lo in [10,20,30]:h.axvline(lo,color=muted,lw=1,ls=':')
  h.set(xlim=(0,36),xticks=np.arange(0,37,2));grid(h)
 ax.plot(t,a,color=teal,lw=1.6,label='시뮬레이터 COM');ax.plot(t,b,color=blue,lw=1.2,label='D2 추정')
 for lim in [-100,100]:ax.axhline(lim,color=orange,lw=1.3,ls='--')
 ax.set(ylabel='횡위치 (mm)',ylim=(-150,155),xticklabels=[]);ax.legend(ncol=2,frameon=False,loc='lower left',bbox_to_anchor=(-.005,1.005))
 ax.text(.35,113,'+100',ha='left',color=orange);ax.text(.35,-125,'-100',ha='left',color=orange)
 bx.plot(t,b-a,color=orange,lw=1.3);bx.set(ylabel='추정 오차 (mm)',xlabel='시간 (s)')
 save(fig,'03_lateral','Logs/traces/main0_F3_M3_cycle_nominal_61057_1_40.npz   /   회색은 감속과 정지, 세로 점선은 재출발 시점')
def o19():
 fig=plt.figure(figsize=(13.8,7.6));header(fig,'두 고관절이 함께 안쪽으로 돌 때의 간격','5-A.7 부품 메시와 5-A.9 축 정의   ·   양쪽 고관절 롤은 같은 수치   ·   발목 롤은 반대 수치')
 a=fig.add_axes([.108,.17,.48,.575]);b=fig.add_axes([.696,.17,.23,.575]);z=[x for x in read('Checks/O19_Sweep.csv')if x['series']=='straight'and 0<=f(x,'L')<=14]
 for k,label,col in [('legacy_mm','기존 발 주변 25쌍',blue),('leg_mm','정강이·발목 부품 볼록 껍질',teal)]:
  a.plot([f(x,'L')for x in z],[f(x,k)for x in z],lw=2.3,color=col,label=label)
 a.axhline(0,color=orange,ls='--');a.axhline(10,color=muted,ls=':');grid(a);a.set(xlabel='좌우 고관절 롤 (°)',ylabel='최소 간격 (mm)',xlim=(0,14));a.legend(loc='lower left',bbox_to_anchor=(-.03,1.005),frameon=False,ncol=2)
 z=read('Checks/O19_Walking.csv')
 for v,c in [(.35,blue),(.4,teal)]:
  b.scatter([f(x,'max_both_in_deg')for x in z if f(x,'speed')==v],[f(x,'min_leg_mm')for x in z if f(x,'speed')==v],label='%.2f'%v,s=43,color=c,alpha=.85)
 b.set(xlabel='동시 내전 최댓값 (°)',ylabel='다리 간격 최솟값 (mm)',ylim=(0,58));b.axhline(10,color=muted,ls=':');b.legend(ncol=2,loc='lower left',bbox_to_anchor=(0,1),frameon=False);grid(b)
 save(fig,'04_clearance','Checks/O19_Sweep.csv   ·   O19_Walking.csv   /   오른쪽은 M3 보행 24건의 시험별 극값. 두 극값의 발생 시점은 다를 수 있음')
def loads():
 fpath='Load_Handoff/loads_F3_M3_cycle_nominal_61003_0_40.npz';z=np.load(fpath)
 fig=plt.figure(figsize=(13.8,7.6));header(fig,'첫 재출발 전후의 접지와 무릎 하중','M3   ·   0.40 m/s   ·   하중 전용 실행 61003, 위상 0   ·   적분 간격 2 ms')
 t=z['time_s'];mask=(t>=9.7)&(t<12.2)
 for j,(title,vals)in enumerate([('발별 수직반력 (N)',z['grf_N'][:,:,2]),('무릎 구동 토크 (N·m)',z['tau_Nm'][:,[4,10]]),('무릎 합모멘트 (N·m)',np.linalg.norm(z['M_Nm'][:,[4,10]],axis=2))]):
  h=fig.add_axes([.173,.58-.225*j,.753,.168]);grid(h)
  for k,c in enumerate([blue,teal]):h.plot(t[mask],vals[mask,k],color=c,lw=1.05,label=['왼쪽','오른쪽'][k])
  h.axvline(10,color=orange,ls='--');h.set_xlim(9.7,12.2);h.text(-.07,.5,title,transform=h.transAxes,va='center',ha='right',fontsize=10)
  if not j:h.legend(loc='lower right',bbox_to_anchor=(1,1),ncol=2,frameon=False)
  if j<2:h.tick_params(labelbottom=False)
  else:h.set_xlabel('시간 (s)')
 save(fig,'05_loads',fpath+'    /    점선은 재출발 시점. 합모멘트는 관절축 기준 3성분의 크기')
def inference():
 zz=read('Checks/Single/Pairs.csv')
 fig=plt.figure(figsize=(13.8,7.6))
 header(fig,'정책을 한 건씩 계산했을 때의 횡이탈','M3   ·   각 점은 같은 시드와 시작 위상 한 쌍   ·   전체 64쌍 중 통과 판정이 바뀐 3쌍은 주황색')
 for idx,vel in enumerate(['35','40']):
  a=fig.add_axes([.115+.45*idx,.185,.35,.57])
  a.plot([31,140],[31,140],color=rule,lw=1.3,zorder=-1)
  for fn in [a.axhline,a.axvline]:fn(100,color=muted,ls='--',lw=1)
  for scen,marker,c,label in [('std','o',blue,'직진'),('cycle','^',teal,'정지·재출발')]:
   p=[z for z in zz if z['id'].endswith('_'+vel) and '_'+scen+'_' in z['id']]
   a.scatter([f(z,'main_lat_mm') for z in p],[f(z,'single_lat_mm')for z in p],s=58,marker=marker,color=[orange if z['main_pass']!=z['single_pass'] else c for z in p],edgecolors='white',lw=.65,label=label)
  a.set(xticks=[40,60,80,100,120,140],yticks=[40,60,80,100,120,140],xlim=(31,140),ylim=(31,140),xlabel='주시험 최대 횡이탈 (mm)')
  grid(a)
  if idx==0:
   a.set_ylabel('한 건씩 추론한 최대 횡이탈 (mm)')
   a.legend(loc='upper left',frameon=False)
  a.set_title('0.'+vel+' m/s',loc='left',pad=13)
 save(fig,'06_inference','Checks/Single/Pairs.csv   /   점선은 100 mm 기준, 대각선은 두 실행의 최대 횡이탈이 같은 경우')
if __name__=='__main__':
 for func in [mass,gait,lateral,o19,loads,inference]:
  func();print(func.__name__)
 from PIL import Image
 tile=Image.new('RGB',(1250,1035),'#e7eef0')
 for ix,p in enumerate(sorted((root/'Graphs').glob('*.png'))):
  img=Image.open(p).convert('RGB');img.thumbnail((620,340))
  tile.paste(img,((ix%2)*625,(ix//2)*345))
 tile.save(root/'Checks/Figure_Index.png')
