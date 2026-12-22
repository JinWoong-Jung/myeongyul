from motion35 import *
import pandas as pd,hashlib,subprocess,os,shutil
U=R/'tables';U.mkdir(exist_ok=True)
def sha(n):return hashlib.sha256(n.read_bytes()).hexdigest()
def write(a,n):a.to_csv(U/(n+'.csv'),index=False,encoding='utf-8-sig')
files=[W/'Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization/checkpoints/pathB_5000k.pt',V/'models/Myeongyul_V1_Integrated_Assembly.step',W/'K210_040_Phase1/motor_options.csv']+list((V/'models').glob('K210_*.xml'))
for root in ['K210_040_Phase1','K210_040_Phase2','K210_040_Phase3','Myeongyul_Part6_3_1_K210_Gait_Stability_Optimization']:
    for f in ['scripts/*.py','configs/*.json']:files.extend(sorted((W/root).glob(f)))
write(pd.DataFrame([dict(path=str(n.relative_to(W)),sha256=sha(n)) for n in files]),'inputs')
counts=[]
for n in sorted(D.glob('*.csv')):
    df=pd.read_csv(n)
    if not set(['complete','seed','lead','duration','speed'])<=set(df):continue
    counts.append(dict(file=n.name,trials=len(df),falls_or_early=len(df)-df.complete.sum(),seeds=' '.join(map(str,sorted(df.seed.unique())))))
print('trials',sum(k['trials'] for k in counts),'early',sum(k['falls_or_early'] for k in counts))
write(pd.DataFrame(counts),'counts')
a=pd.read_csv(D/'matched.csv');assert len(a)==270
assert a.groupby('name').size().eq(30).all()
assert not a.duplicated(['name','mass','seed','lead']).any()
check=[]
for name,g in a.groupby('name'):
    row=g[(g.mass=='rep')&(g.seed==35801)&(g.lead==0)].iloc[0]
    clip=np.load(E/('final_'+name+'.npz'))
    assert clip['qpos'].shape==(1000,22)
    com=clip['com'];gr=clip['grf'];s=clip['sat']
    load=np.mean(gr[1500:].sum(1))
    speed=(com[150,1]-com[-1,1])/16.98
    sat=s[150:].mean(0).max()*100
    assert abs(speed-row.speed)<1e-5 and abs(sat-row.max_sat)<.0001 and abs(load-1)<.01
    assert np.max(abs(np.linalg.norm(clip['qpos'][:,3:7],axis=1)-1))<.00001
    z=np.load(T/('final_'+name+'_500.npz'))
    ts=100*(abs(z['applied'][1500:]-z['raw'][1500:])>1e-5).mean(0).max()
    assert abs(ts-sat)<.03
    peaks=[]
    for side in gr.T:
        spans=[]
        for u,v in np.flatnonzero(np.diff(np.r_[False,side>=.05,False])).reshape(-1,2):
            if v-u<20:continue
            if spans and u-spans[-1][1]<20:spans[-1][1]=v
            else:spans.append([u,v])
        peaks.extend((a,max(side[a:min(a+15,b)])) for a,b in spans if a>0)
    impact,whole=[np.percentile([v for a,v in peaks if a>=start],95) for start in (1500,0)]
    assert abs(impact-row.impact)<.00001 and abs(whole-row.whole_p95)<.00001
    check.append(dict(name=name,speed=speed,weight_check=load,clip_50=sat,clip_500=ts,impact=impact,whole=whole,transmission=g.transmission.max()))
    if name in ['B_quarter','B_limit','B_P3']:
        np.savez_compressed(E/(name+'_forces.npz'),**{k:z[k] for k in ['joint_wrench_anchor_axis','raw','applied','lower','upper','dq','q']})
write(pd.DataFrame(check),'checks')
print(pd.DataFrame(check).round(5).to_string(index=False))
c=pd.concat([pd.read_csv(D/n) for n in ['collisions.csv','quarter_fit.csv']]);assert len(c)==296
assert not ((c.neutral==0)&(c.hits>0)).any()
ff=os.environ.get('FFMPEG') or shutil.which('ffmpeg') or str(next(Path('C:/Program Files').glob('ANSYS Inc/ANSYS Student/*/tp/ffmpeg/*/winx64/ffmpeg.exe')))
out=subprocess.run([ff,'-hide_banner','-i',str(R/'K210_V1_CAD.mp4'),'-f','null','-'],capture_output=True,check=True)
msg=out.stderr.decode('utf-8','replace')
print(msg[-330:]);assert 'frame=  600' in msg or 'frame=600' in msg
if (R/'README.md').exists():
    write(pd.DataFrame([dict(path=n.relative_to(R).as_posix(),bytes=n.stat().st_size,sha256=sha(n)) for n in sorted(R.rglob('*')) if n.is_file() and n.name!='manifest.csv' and '__pycache__' not in n.parts]),'manifest')

