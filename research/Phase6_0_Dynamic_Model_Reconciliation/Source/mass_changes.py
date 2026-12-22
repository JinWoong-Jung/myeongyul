"""Merge signed component changes about each link's own COM in SI units."""
import argparse, json, copy
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from logging_io import save

def read(path):
    return json.loads(Path(path).read_text(encoding='utf8'))

def shift(d):
    return (d @ d)*np.eye(3)-np.outer(d,d)

def combine(spec,ledger):
    spec=copy.deepcopy(spec)
    if ledger['frame']!='link' or ledger['base']+'.xml'!=spec['xml']:
        raise ValueError('wrong frame or base')
    links={x['name']:x for x in spec['links']}
    seen=set()
    parts={k:[] for k in links}
    for r in ledger['changes']:
        if not r['id'] or r['id'] in seen:
            raise ValueError('unique nonempty change id required')
        seen.add(r['id'])
        s={'add':1,'remove':-1}[r['operation']]
        m=float(r['mass_kg'])
        p=np.array(r['com_m'],float)
        inertia=np.array(r['I_link_kg_m2'],float)
        if p.shape!=(3,) or inertia.shape!=(3,3) or not np.isfinite(np.r_[m,p,inertia.ravel()]).all() or m<=0:
            raise ValueError('component mass or inertia')
        eig=np.linalg.eigvalsh(inertia)
        if not np.allclose(inertia,inertia.T,atol=1e-13,rtol=0) or min(eig)<-1e-14 or eig[2]>sum(eig[:2])+1e-13:
            raise ValueError('nonphysical component inertia')
        parts[r['link']].append((s*m,p,s*inertia))
    for k,items in parts.items():
        if not items:
            continue
        link=links[k]
        rot=Rotation.from_quat(np.roll(link['principal_wxyz'],-1)).as_matrix()
        items.append((link['mass_kg'],np.array(link['com_m']),rot@np.diag(link['inertia_kg_m2'])@rot.T))
        mass=sum(m for m,p,J in items)
        if mass<=0:
            raise ValueError('invalid total mass')
        c=sum(m*p for m,p,J in items)/mass
        I=sum(J+m*shift(p-c) for m,p,J in items)
        v,u=np.linalg.eigh(I)
        if min(v)<=0 or v[2]>v[0]+v[1]+1.e-13:
            raise ValueError('nonphysical combined inertia')
        if np.linalg.det(u)<0:
            u[:,0]*=-1
        link.update(mass_kg=mass,com_m=c.tolist(),inertia_kg_m2=v.tolist(),
            principal_wxyz=np.roll(Rotation.from_matrix(u).as_quat(),1).tolist())
    return spec

def test():
    root=Path(__file__).resolve().parents[1]
    base=read(root/'Configs/N2_W.json')
    edit=read(root/'Configs/mass_changes.json')
    assert combine(base,edit)==base
    change=dict(id='test_only',operation='add',link='torso',mass_kg=.01,com_m=[.035,0.,.02],
                I_link_kg_m2=np.diag([1.e-6,1.e-6,1.5e-6]).tolist())
    edit['changes']=[change]
    added=combine(base,edit)
    edit['changes']=[dict(change,operation='remove')]
    result=combine(added,edit)
    def unpack(b):
        a=b['links'][1]
        r=Rotation.from_quat(np.roll(a['principal_wxyz'],-1)).as_matrix()
        return a['mass_kg'],np.array(a['com_m']),r@np.diag(a['inertia_kg_m2'])@r.T
    m,c,j=unpack(base)
    q,p,k=unpack(added)
    r,s,h=unpack(result)
    checks=[('test change kg',q-m-.01),('first moment kg m',q*p-m*c-.01*np.array(change['com_m'])),
            ('inertia at link origin',k+q*shift(p)-j-m*shift(c)-np.array(change['I_link_kg_m2'])-.01*shift(np.array(change['com_m']))),
            ('restore mass',m-r),('restore center',c-s),('restore inertia',j-h)]
    values=[dict(test=name,max_abs=float(np.max(abs(v))),passed=int(np.max(abs(v))<1.e-12)) for name,v in checks]
    assert all(r['passed'] for r in values)
    save(root/'Checks/Mass_Changes.csv',values)
    print('checks passed',len(checks))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--self-test',action='store_true')
    p.add_argument('--config',type=Path)
    p.add_argument('--changes',type=Path)
    p.add_argument('--output',type=Path)
    a=p.parse_args()
    if a.self_test:
        test()
    else:
        if not all((a.config,a.changes,a.output)):
            p.error('provide --config, --changes and --output')
        result=combine(read(a.config),read(a.changes))
        with a.output.open('x',encoding='utf8') as f:
            json.dump(result,f,indent=2,ensure_ascii=False)
