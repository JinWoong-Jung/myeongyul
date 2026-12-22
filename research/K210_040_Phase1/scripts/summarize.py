"""Aggregate complete runs separately from falls and audit paired inputs."""
from pathlib import Path
import os, hashlib, sys
import numpy as np
import pandas as pd
out=Path(__file__).resolve().parents[1]
data=out/'data'
root=out.parent
os.environ['MPLCONFIGDIR']=str(root/'p631scratch/mpl')
os.environ['OMP_NUM_THREADS']='1'
S=root/'Part6_2_Posture_and_Motor_CoOptimization'
P=root/'Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization'
V=root/'Myeongyul_Part6_4_Final_Engineering_Integration_V1'
def write(table,filename):
    table.to_csv(out/filename,index=False,encoding='utf-8-sig',float_format='%.8g')
def load(paths):
    return pd.concat([pd.read_csv(i) for i in sorted(paths)],ignore_index=True)
files=list(data.glob('*_joints.csv'))
j=load(files)
t=load([p.with_name(p.name.replace('_joints.csv','.csv')) for p in files])
assert t.trial.is_unique and len(j)==13*len(t) and not j.duplicated(['trial','joint']).any()
assert set(j.trial)==set(t.trial) and t.tx_error_Nm.max()<1e-6
assert t.loc[t.complete==1,'duration_s'].eq(20).all()
assert t.loc[t.complete==0,'speed_pass'].eq(0).all()
assert not t.duplicated(['split','pack','internal','mass','seed','lead']).any()
assert pd.read_csv(data/'reproduction_delta.csv').iloc[:,1:].abs().max().max()<1e-5
t['u']=t.internal.round(6)
t['stage']=t.split.str.replace('holdout_','',regex=False)
t['abs_lat_m']=t.lateral_displacement_m.abs()
t['incl_start']=t.forward_displacement_m/t.duration_s
t['pass_geometry']=t.complete*t.safe_geometry
t['actual_040']=((t.speed_m_s>=.4)&(t.complete==1)).astype(int)
t['impact_ok']=((t.impact_30ms_p95_BW<=1.8)&(t.complete==1)).astype(int)
t['speed_complete']=t.speed_m_s.where(t.complete.eq(1))
keys=['stage','u','pack']
def aggregate(frame,keys):
    count=frame.groupby(keys).agg(n=('trial','size'),finished=('complete','sum'),geom_ok=('pass_geometry','sum'),
        speed_geom=('speed_pass','sum'),impact_ok=('impact_ok','sum'),combined=('impact_pass','sum'),at_least_040=('actual_040','sum'),
        first_end_s=('duration_s','min'),last_end_s=('duration_s','max'),kg=('kg','mean'))
    done=frame[frame.complete.eq(1)].groupby(keys)
    cols=['speed_m_s','incl_start','impact_30ms_p95_BW','hip_pitch_sat_pct','ankle_pitch_sat_pct','hip_roll_sat_pct',
          'knee_sat_pct','ankle_roll_sat_pct','tilt_rms_deg','abs_lat_m','bus13_mean_A','mean13_W','low13_mean_A','heat13_A2']
    return count.join(done[cols].mean()).join(done.agg(speed_sd=('speed_m_s','std'),min_speed=('speed_m_s','min'),max_speed=('speed_m_s','max'),
        max_lat_m=('abs_lat_m','max'),peak_bus_A=('bus13_peak_A','max'),peak_leg_A=('peak_leg_A','max'),
        leg_longest_ms=('leg_above_2p5_ms','max'),peak_tilt=('tilt_peak_deg','max'),worst_impact=('impact_30ms_p95_BW','max'))).reset_index()
summary=aggregate(t,keys)
write(summary,'comparison.csv')
write(aggregate(t,keys+['mass']),'by_mass.csv')
paired=t[t.stage.isin(['repeat','yawConfirm','repro'])]
for key,df in paired.groupby(keys):
    assert len(df)==30 and len(df[['mass','seed','lead']].drop_duplicates())==30
    assert set(df.seed)=={631403,631409,631421,631433,631439}
j=j.merge(t[keys+['trial','complete']],on='trial',validate='many_to_one')
jmean=j[j.complete==1].groupby(keys+['joint','motor']).mean(numeric_only=True).reset_index()
write(jmean.drop(columns='complete'),'joint_summary.csv')
write(t[t.impact_pass==0][['trial','stage','pack','u','mass','seed','lead','duration_s','complete','safe_geometry','speed_pass','impact_30ms_p95_BW','speed_m_s','tilt_peak_deg','rom_excess_deg','min_foot_gap_mm','max_foot_contact_N']],'failures.csv')
prices=pd.read_csv(S/'data/motor_price_registry.csv').set_index('code')
spec=pd.read_csv(S/'data/motor_specifications.csv').set_index('code')
codes=j.groupby(['pack','joint']).motor.first().unstack()
costs=[]
for package,row in codes.iterrows():
    changed=row[row!=codes.loc['stock']]
    old=codes.loc['stock',changed.index]
    delta=sum(int(prices.loc[c,'KRW_VAT_included_each'])-int(prices.loc[old[k],'KRW_VAT_included_each']) for k,c in changed.items())
    dm=sum(spec.loc[c,'mass_g']-spec.loc[old[k],'mass_g'] for k,c in changed.items())
    installed=1000*(t[(t.pack==package)&(t.mass=='rep')].kg.iloc[0]-t[(t.pack=='stock')&(t.mass=='rep')].kg.iloc[0])
    assert abs(installed-dm-sum(2 if c.startswith('M') else .8 for c in changed))<.0001
    costs.append(dict(pack=package,delta_KRW=delta,all15_motor_KRW=1554300+delta,motor_delta_g=dm,with_fittings_delta_g=installed,
                      **{k:prices.loc[c,'sku'] for k,c in row.items()},shoulders='2 x XC330-T288-T'))
write(pd.DataFrame(costs),'motor_options.csv')
print('N',len(t),'falls',sum(t.complete==0),'joints',len(j))
cols=keys+['n','finished','geom_ok','speed_geom','combined','at_least_040','speed_m_s','speed_sd','impact_30ms_p95_BW','hip_pitch_sat_pct','ankle_pitch_sat_pct','knee_sat_pct','tilt_rms_deg','max_lat_m','mean13_W','peak_leg_A','leg_longest_ms']
print(summary[~summary.stage.isin(['screen','yawScreen'])][cols].round(4).to_string(index=False))
if '--peek' in sys.argv:sys.exit()
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
plt.rcParams.update({'font.family':'Malgun Gothic','axes.unicode_minus':False,'axes.spines.top':False,'axes.spines.right':False,
                     'axes.spines.left':False,'axes.spines.bottom':False,'axes.titleweight':'bold','axes.titlelocation':'left',
                     'font.size':11,'figure.facecolor':'#ffffff','text.color':'#142d40','axes.labelcolor':'#30485d',
                     'xtick.color':'#405669','ytick.color':'#405669'})
figdir=out/'figures'
figdir.mkdir(exist_ok=True)
packs=['HP_XC','HP_350','HP_210']
labels=['XC430-W240','XM430-W350','XM430-W210']
colors=['#237e94','#73549b','#dd663d']
s=summary[summary.stage.eq('yawConfirm')].set_index('pack').loc[packs]
fig,axes=plt.subplots(2,2,figsize=(13,8))
fig.subplots_adjust(top=.82,hspace=.55,wspace=.32,bottom=.16,left=.14,right=.95)
fig.text(.04,.94,'고관절 피치 교체 후 속도와 착지 충격',fontsize=21,weight='bold')
fig.text(.04,.885,'K210  |  방향 보정  ·  내부 입력 0.763186  ·  3개 질량 × 5개 초기 자세 × 2개 선행발  ·  조합별 30회',fontsize=12)
for ax,(field,title,lim,goal,fmt) in zip(axes.flat,[('speed_m_s','전진 속도 평균  (m/s)',.45,.4,'.3f'),('impact_30ms_p95_BW','착지 P95 평균  (체중 배수)',2.9,1.8,'.2f'),('hip_pitch_sat_pct','좌우 중 높은 고관절 피치 포화율  (%)',69,None,'.1f'),('max_lat_m','종료 시 최대 횡편차  (m)',max(s.max_lat_m)*1.28,None,'.2f')]):
    ax.barh(range(3),s[field],color=colors,height=.51)
    ax.set_yticks(range(3),labels);ax.invert_yaxis();ax.set_xlim(0,lim)
    ax.set_title(title,pad=10,fontsize=13);ax.grid(axis='x',color='#e4ebef');ax.set_axisbelow(True)
    ax.tick_params(length=0,pad=6)
    if goal:ax.axvline(goal,color='#98372d',ls='--',lw=1.4)
    for i,v in enumerate(s[field]):
        ax.text(v+lim*.012,i,format(v,fmt),va='center',weight='bold',bbox=dict(fc='white',ec='none',pad=.4))
fig.text(.04,.055,'점선은 목표 속도 0.40 m/s와 착지 상한 1.8배. 평균은 완주 시행 기준. 같은 입력에서 기본 XL430은 30회 모두 조기 종료.',fontsize=11)
fig.savefig(figdir/'01_tradeoff.png',dpi=150);plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(13,6.7))
fig.subplots_adjust(top=.79,bottom=.22,left=.11,right=.98,wspace=.25)
fig.text(.04,.92,'모터 교체와 방향 보정의 효과',fontsize=20,weight='bold')
fig.text(.04,.86,'같은 입력 0.763186에서 완주한 20초 시행 비교  ·  속도는 출발 3초 이후 전신 질량중심의 전진 순변위 기준')
for ax,(k,title) in zip(axes,[('speed_m_s','전진 속도 (m/s)'),('abs_lat_m','종료 시 절대 횡편차 (m)')]):
    for i,p in enumerate(packs):
        for ii,group in enumerate(['repeat','yawConfirm']):
            values=t[(t.pack==p)&(t.stage==group)&(t.u>.76)&(t.complete==1)][k].to_numpy()
            x=i+[-.16,.16][ii]
            ax.scatter(x+np.linspace(-.06,.06,len(values)),np.sort(values),s=15,alpha=.58,color=['#8b9ca6',colors[i]][ii])
            ax.hlines(values.mean(),x-.12,x+.12,color='#132e40',lw=2.6)
    ax.set_xticks(range(3),labels);ax.set_title(title,pad=12);ax.grid(axis='y',color='#e4ebef');ax.tick_params(length=0)
    if k=='speed_m_s':ax.axhspan(.36,.44,color='#e8f5ee',zorder=-2)
fig.text(.05,.08,'각 조합에서 왼쪽 회색은 기존 정책, 오른쪽 색상은 방향 보정 추가. 점은 개별 시행, 가로선은 평균. 연녹색은 목표의 ±10% 구간.')
fig.savefig(figdir/'02_heading.png',dpi=145);plt.close(fig)
fig,axes=plt.subplots(1,2,figsize=(13,6.3))
fig.subplots_adjust(top=.78,bottom=.21,wspace=.28,left=.08,right=.97)
fig.text(.04,.92,'토크–속도 한계와 병목 이동',fontsize=20,weight='bold')
fig.text(.04,.85,'기존 제조사 그래프의 디지털화 구간  ·  기준 12 V 가정, 11.024 V로 환산  ·  실제 연속 허용 토크는 미확인')
for sku,lab,color in zip(['XL','XC','M350','M210'],['XL430-W250']+labels,['#53616d']+colors):
    xy=np.loadtxt(S/'evidence'/('nt_'+sku+'.csv'),delimiter=',',skiprows=1)*11.024/12
    axes[0].plot(xy[:,1],xy[:,0],label=lab,lw=2.5,color=color)
axes[0].set(xlabel='회전 속도 (rpm)',ylabel='토크 (N·m)');axes[0].legend(frameon=False,fontsize=9)
for k,(p,lab,color) in enumerate(zip(packs,labels,colors)):
    xx=jmean[(jmean.stage=='yawConfirm')&(jmean.pack==p)].set_index('joint')
    idx=['r_hip_pitch','r_knee','r_ankle_pitch','r_hip_roll']
    axes[1].bar(np.arange(4)+.24*(k-1),xx.loc[idx,'sat_pct'],width=.22,label=lab,color=color)
axes[1].set_xticks(range(4),['고관절 피치','무릎','발목 피치','고관절 롤'])
axes[1].set_ylabel('오른쪽 관절 포화율 (%)');axes[1].legend(frameon=False,fontsize=9)
for ax in axes:ax.grid(axis='y',color='#e4ebef');ax.set_axisbelow(True)
fig.text(.04,.06,'오른쪽은 방향 보정·입력 0.763186의 완주 시행 평균. 구동과 제동을 포함하며, 포화 시간은 열 허용 시간과 별개다.')
fig.savefig(figdir/'03_curves.png',dpi=145);plt.close(fig)
inputs=[V/'models'/f'K210_{m}.xml' for m in ['min','rep','max']]+[V/'data/gait/V1_nominal.csv',P/'checkpoints/pathB_5000k.pt',P/'configs/protocol.json',P/'configs/calibration/pathB_5000k.json',root/'p631scratch/physics631.dll',S/'data/motor_price_registry.csv',S/'evidence/legacy_check_4_motor_mass_location.csv']
inputs+=[P/'scripts'/f for f in ['rollout.py','engine.py','physics.cpp','metrics.py','common631.py']]
inputs+=[S/'evidence'/('nt_'+code+'.csv') for code in ['XL','XC','M210','M350']]
inputs+=[P/'models/p62_inputs/scripts'/f for f in ['model62.py','core_inputs.py']]
write(pd.DataFrame([{'path':f.relative_to(root).as_posix(),'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in inputs]),'input_sha256.csv')

