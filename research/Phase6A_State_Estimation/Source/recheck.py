"""Repeat the 0.35 m/s N2_W straight validation in scratch storage, never rewrite stored trials."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import experiment as ex
from logging_io import save

def main():
    selected=[x for x in ex.jobs('test') if x[:3]==('N2_W','std',[.35])]
    assert len(selected)==1
    previous=ex.L
    original={r['id']:r for r in ex.rows(ex.R/'Experiment_Register.csv')}
    checks=[]
    with TemporaryDirectory(dir=ex.C) as tmp:
        ex.L=Path(tmp)
        (ex.L/'traces').mkdir()
        try:
            runs=ex.run('test',*selected[0],save=False)
            for r in runs:
                key=r['id']
                old=original[key]
                diff={}
                with np.load(ex.L/'traces'/(key+'.npz'),allow_pickle=False) as a,np.load(ex.R/old['trace'],allow_pickle=False) as b:
                    assert set(a.files)==set(b.files)
                    for k in a.files:
                        assert a[k].shape==b[k].shape
                        diff[k]=float(np.max(np.abs(a[k].astype(float)-b[k].astype(float))))
                checks.append(dict(id=key,frames=round(50*r['duration']),trace_fields=len(diff),
                  max_abs_delta=max(diff.values()),com_abs_delta_m=diff['com'],est_abs_delta_m=diff['est'],
                  same_outcome=int(int(r['passed'])==int(old['passed']) and r['reason']==old['reason'])))
        finally:
            ex.L=previous
    save(ex.C/'Repeatability.csv',checks)
    print(len(checks),'trials. Maximum absolute trace difference',max(r['max_abs_delta'] for r in checks))
    assert len(checks)==36 and all(r['max_abs_delta']<1.e-6 and r['same_outcome'] for r in checks)
if __name__=='__main__':
    main()
