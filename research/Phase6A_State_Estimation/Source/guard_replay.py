"""Independent encoder-based clearance replay. No dynamics, truth pose, driver or TX."""
from common import R, C, I, L, db, mj, model, rows, load, F
from logging_io import save
import numpy as np
from time import perf_counter_ns

def minimum(m, d, q, pairs):
    d.qpos[db['q']] = q
    mj.mj_kinematics(m, d)
    return min(mj.mj_geomDistance(m, d, a, b, .011, None) for a,b in pairs)

def test():
    m = model('N2_W')
    d = mj.MjData(m)
    iv = db['idx'][71:81].astype(int)
    pairs = [(i,j) for i in iv[:5] for j in iv[5:]]
    assert len(pairs) == 25
    home = db['home']
    lo, hi = db['lim'].T
    gain = load(F/'experiment.json')['base']['predict']
    result = []
    for row in rows(C/'DryRun.csv'):
        name = row['id']
        if name == 'stand':
            continue
        assert '_N2_W_' in name
        with np.load(L/(name+'_input.npz'),allow_pickle=False) as p:
            dq = p['dq']
            q = p['q'][:,:13]+gain*p['joint_age'][:,None]*dq
        # Pre-guard residuals are the second input to the geometry stage.
        with np.load(L/(name+'_expected.npz'),allow_pickle=False) as data:
            pre = data['action']
        counters, elapsed, corrected_gap = [], [], []
        for x,u,r in zip(q,dq,pre,strict=True):
            t0 = perf_counter_ns()
            init = np.clip(home+r,lo,hi)
            ahead = x + .042*u
            count = 0
            if min(minimum(m,d,x,pairs),minimum(m,d,ahead,pairs)) < .010:
                for count in range(1,5):
                    target = init.copy()
                    target[[2,8]] -= np.deg2rad(1.5)*count
                    target[[1,7]] *= 1-.15*count
                    g = minimum(m,d,ahead+.45*(target-x),pairs)
                    if g >= .010:
                        break
                corrected_gap.append(g)
            counters.append(count)
            elapsed.append((perf_counter_ns()-t0)*.001)
        with np.load(L/'traces'/(name+'.npz'),allow_pickle=False) as data:
            logged = data['guard']
        assert logged.shape == (len(counters),)
        result.append(dict(id=name,frames=len(counters),active=sum(n>0 for n in counters),
            count_mismatch=int(np.count_nonzero(logged!=counters)),
            after_4_under_10mm=sum(g<.010 for g in corrected_gap),
            min_predicted_after_mm=1000*min(corrected_gap) if corrected_gap else '',
            geometry_p95_us=np.percentile(elapsed[10:],95),sent=0))
    save(C/'Guard_Replay.csv',result)
    for key in ('frames','active','count_mismatch','after_4_under_10mm','sent'):
        print(key, sum(r[key] for r in result))
    assert len(result)==12 and not any(r['count_mismatch'] for r in result)
if __name__=='__main__':
    test()
