from results import *
from PIL import Image
import re
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
checks=[]
for parent,src in [('K210_040_Phase1','input_sha256'),('K210_040_Phase2','manifest')]:
    ref=R.parent/parent
    for r in pd.read_csv(ref/(src+'.csv')).itertuples():
        p=(ref if src=='manifest' else R.parent)/r.path
        if src=='manifest' and not r.path.startswith(('scripts/','configs/','data/test_')):continue
        assert sha(p)==r.sha256,p
        checks.append(dict(path=p.relative_to(R.parent).as_posix(),sha256=r.sha256))
for name in ['scripts/experiment.py','motor_options.csv']:
    p=R.parent/'K210_040_Phase1'/name
    checks.append(dict(path=p.relative_to(R.parent).as_posix(),sha256=sha(p)))
put(pd.DataFrame(checks),'inputs')
assert read('replay').iloc[:,1:].abs().max().max()<1e-6
assert read('locked').transmission.max()==0
counts=pd.read_csv(O/'counts.csv')
assert counts.trials.sum()==12078
train=set();test=set()
for row in counts.itertuples():
    dev=any(k in row.file for k in ('dev','train','refine','pilot'))
    (train if dev else test).update(str(row.seeds).split())
assert not train.intersection(test)
r=pd.read_csv(O/'aligned_trials.csv')
r=pd.concat([r[r.lead==0],pd.read_csv(O/'both_trials.csv')],ignore_index=True)
assert len(set(sha(R/'evidence'/(k+'.npz')) for k in r.trial))==90
u=[]
for row in r.itertuples():
    with np.load(R/'evidence'/(row.trial+'.npz')) as a:
        f=a['grf'];com=a['com'];sat=a['sat']
    assert len(f)==round(row.duration*500) and np.all(np.isfinite(com))
    ev=[]
    for side in range(2):
        contact=f[:,side]>=.05
        changes=np.diff(np.r_[0,contact.astype(int),0])
        groups=[]
        for start,end in zip(np.where(changes==1)[0],np.where(changes==-1)[0]):
            if end-start<20:continue
            if groups and start-groups[-1][1]<20:groups[-1][1]=end
            else:groups.append([start,end])
        ev.extend([(s,float(max(f[s:min(s+15,e),side]))) for s,e in groups if s])
    assert abs(np.percentile([v for s,v in ev],95)-row.p95)<1e-5
    for i in range(4):
        base=500*i
        if base+300>len(com):break
        impacts=[v for s,v in ev if base*10+1500<=s<base*10+3000]
        u.append(dict(trial=row.trial,env=row.env,segment=i,n=len(impacts),impact=np.percentile(impacts,95),
            speed=(com[base+150,1]-com[base+299,1])/2.98,saturation=100*sat[base+150:base+300].mean(0).max(),
            stop_v=np.linalg.norm(com[base+499,:2]-com[base+450,:2])/.98 if base+500<=len(com) else np.nan))
a=pd.DataFrame(u)
assert len(a[a.trial.str.startswith('aligned')])==120
assert len(a[a.trial.str.startswith('both_normal')])==120
put(a,'aligned_check')
print(a.groupby([a.trial.str.split('_').str[0],'env']).agg({'impact':['mean','max'],'speed':['min','max'],'saturation':'max','stop_v':'max','n':'min'}).to_string())
for f in (R/'figures').glob('*.png'):Image.open(f).verify()
for f in R.glob('*.md'):
    for link in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf-8')):
        if not link.startswith('https://'):assert (R/link).exists(),link
files=[p for p in sorted(R.rglob('*')) if p.is_file() and p.name!='manifest.csv']
manifest=pd.DataFrame([dict(path=p.relative_to(R).as_posix(),size=p.stat().st_size,sha256=sha(p)) for p in files])
print('duplicates',manifest[manifest.sha256.duplicated()].path.to_list())
assert manifest['size'].min()>0
manifest.to_csv(R/'manifest.csv',index=False,encoding='utf-8-sig')
print(len(files)+1,manifest['size'].sum())
