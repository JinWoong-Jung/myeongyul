"""Evaluation-only geometry for the next policy. Uses archived N2_W poses."""
from pathlib import Path
import csv,json
import numpy as np
from scipy.spatial.transform import Rotation
from logging_io import save
R=Path(__file__).resolve().parents[1]

def read(path):
    with path.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def main():
    trials=read(R/'Experiment_Register.csv')
    spec=json.loads((R/'Configs/N2_W.json').read_text(encoding='utf8'))
    links=spec['links']
    # Fixed head relative to torso in N2_W. Evaluate nominal kinematics, no sensor input.
    assert links[2]['name']=='head' and links[2]['joint'] is None
    assert np.allclose(links[1]['axis'],[0,0,1])
    from common import model, mj
    m=model('N2_W')
    d=mj.MjData(m)
    out=[]
    errors=[]
    for r in trials:
        if not (r['model']=='N2_W' and r['section'] in ('test','confirm') and
                r['method'] in ('D2','F3') and r['requested'] in ('0.35','0.4')):
            continue
        with np.load(R/r['trace'],allow_pickle=False) as data:
            z=data['pose'].astype(float)
            n=len(z)
            t=(np.arange(n)+1)*.02
            pr=Rotation.from_quat(np.roll(z[:,3:7],-1,axis=1)).as_matrix()
            tilt=np.degrees(np.arccos(np.clip(pr[:,2,2],-1.,1.)))
            y=z[:,7]
            q=Rotation.from_rotvec(np.c_[np.zeros((n,2)),y]).as_matrix()
            head=links[2]
            h=np.array(links[1]['origin_m'])+(q@(np.array(head['origin_m'])+np.array(head['com_m'])))
            headworld=z[:,:3]+(pr@h[:,:,None])[:,:,0]
            for i in (0, n//2, n-1):
                d.qpos[:]=z[i]
                mj.mj_normalizeQuat(m,d.qpos)
                mj.mj_forward(m,d)
                errors.append(float(np.max(abs(headworld[i]-d.body('head').xipos))))
            window={'start':t<=3,'walk':(t>3)&(t<=6)}
            if r['scenario']=='cycle':
                window['restart1']=(t>10)&(t<=13)
            for period,mask in window.items():
                if not mask.any():
                    continue
                k=tilt[mask]
                head_z=headworld[mask,2]*1000
                out.append(dict(id=r['id'],method=r['method'],requested=r['requested'],scene=r['scenario'],
                    window=period,frames=int(mask.sum()),full=int(mask.sum()==150),trial_passed=r['passed'],
                    pelvis_tilt_rms_deg=np.sqrt(np.mean(k**2)),pelvis_tilt_max_deg=k.max(),
                    head_com_z_span_mm=np.ptp(head_z),head_com_z_sd_mm=np.std(head_z),
                    torso_tilt_max_deg=np.max(data['tilt'][mask]),
                    guard_pct=100*np.mean(data['guard'][mask]>0),source='truth_pose_evaluation_only'))
    assert len(errors)==384 and max(errors)<1e-9
    print('head FK checks',len(errors),'max error m',max(errors))
    save(R/'Checks'/'Alignment.csv',out)
    for period in ('start','walk','restart1'):
        use=[x for x in out if x['method']=='F3' and x['scene']==('cycle' if period=='restart1' else 'std')
             and x['requested']=='0.35' and x['window']==period and x['full']]
        assert len(use)==16
        print(period,len(use),{k:np.mean([z[k] for z in use]).item() for k in
                              ['pelvis_tilt_rms_deg','head_com_z_span_mm','head_com_z_sd_mm','guard_pct']})
if __name__=='__main__':
    main()
