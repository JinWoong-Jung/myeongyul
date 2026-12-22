from analyze import *
from PIL import Image
import re
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
src=R.parent/'K210_040_Phase1'
items=[]
for r in pd.read_csv(src/'input_sha256.csv').itertuples():
    f=R.parent/r.path
    assert sha(f)==r.sha256,r.path
    items.append(dict(path=r.path,sha256=r.sha256))
for f in [src/'scripts/experiment.py',src/'data/yawConfirm_HP_210.csv',src/'motor_options.csv']:
    items.append(dict(path=f.relative_to(R.parent).as_posix(),sha256=sha(f)))
pd.DataFrame(items).to_csv(R/'input_sha256.csv',index=False,encoding='utf-8-sig')
t=read('test');z=pd.read_csv(D/'boundary.csv')
assert len(z)==504 and set(z.seed)=={241171,241177,241181} and not set(z.seed)&set(t.seed)
assert z.groupby(['code','controller','factor']).size().eq(18).all()
assert len(read('events'))==t.loc[t.complete==1,'landings'].sum()
assert (pd.read_csv(D/'replay_delta.csv').filter(regex='delta').abs().max()<.000001).all()
for row in t.itertuples():
    if row.mass=='rep' and row.seed==241103 and row.lead==0:
        with np.load(R/'evidence'/(row.trial+'.npz')) as a:
            assert len(a['qpos'])==round(100*row.duration) and np.isfinite(a['qpos']).all()
            if row.complete:assert abs((a['com'][302,1]-a['com'][-1,1])/16.97-row.speed)<.001
for f in (R/'figures').glob('*.png'): Image.open(f).verify()
for f in R.glob('*.md'):
    for s in re.findall(r'\]\(([^)]+)\)',f.read_text(encoding='utf-8')):
        if not s.startswith('https://'):assert (R/s).exists(),s
files=[f for f in sorted(R.rglob('*')) if f.is_file() and f.name!='manifest.csv']
assert all(f.stat().st_size and f.suffix not in ['.pyc','.tmp'] for f in files)
assert len(set(sha(f) for f in files))==len(files)
pd.DataFrame([dict(path=f.relative_to(R).as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in files]).to_csv(R/'manifest.csv',index=False,encoding='utf-8-sig')
print('verified',len(files),'files excluding manifest, bytes',sum(f.stat().st_size for f in files))
print('early termination counts',[(g,(read(g).complete==0).sum()) for g in ['search','refine','validation','test','ablation']],(z.complete==0).sum())
print('D noncompletion',z[(z.code=='D')&(z.controller=='D')&(z.factor==1)&(z.complete==0)][['seed','lead','mass','duration']])
print('max C +5',z[(z.code=='C')&(z.factor==1.05)].geom.sum())
