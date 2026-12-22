import cadquery as cq,numpy as np,json,csv,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];W=R.parent;T=W/'p35temp'
V=W/'Myeongyul_Part6_4_Final_Engineering_Integration_V1'
def rows(n):return list(csv.DictReader(open(T/(n+'.csv'),encoding='utf-8-sig')))
def parts():
    ref=R/'configs/cad_bindings.json'
    if ref.exists():
        mp,axes=json.loads(ref.read_text())
    else:
        mp={k['occurrence']:{'link':k['link'],'solids_per_instance':int(k['solids_per_instance'])} for k in rows('mapping')}
        axes={k['servo_occurrence']:{a:k[a] for a in ['origin_mm','axis_dir']} for k in rows('axis')}
        ref.write_text(json.dumps([mp,axes],indent=1))
    assembly=cq.Assembly.load(str(V/'models/Myeongyul_V1_Integrated_Assembly.step'),'STEP')
    parts={}
    for a,key,l,col in assembly:
        name=key.split('/')[-1];ss=a.moved(l).Solids()
        if name=='BX_L_SPLIT_C_installed':
            print(name,len(ss))
            for i,s in enumerate(ss):
                nm='BX_L_%03d'%i
                z=s.Center().z
                parts[nm]=(mp.get(nm,{}).get('link','head' if z>405 else 'torso'),[s])
        elif name.startswith(('horn_screws','Lower_fasteners')):
            for i,s in enumerate(ss):
                nm=name+'_%03d'%i
                parts[nm]=(mp[nm]['link'],[s])
        elif name+'__case' in mp:
            z=axes[name];origin=np.array(json.loads(z['origin_mm']));ax=np.array(json.loads(z['axis_dir']))
            ss.sort(key=lambda s:np.linalg.norm(np.cross(np.array(s.Center().toTuple())-origin,ax)))
            ns=int(mp[name+'__output']['solids_per_instance'])
            for k,g in [('__case',ss[ns:]),('__output',ss[:ns])]:
                parts[name+k]=(mp[name+k]['link'],g)
                if name in ['XL430_l_hip_pitch','XC430_l_ankle_pitch']:
                    print(name+k,[np.round(s.Center().toTuple(),2).tolist() for s in g])
        else:
            if name not in mp:print('unmapped',name,len(ss))
            parts[name]=(mp.get(name,{}).get('link','torso'),ss)
    return parts
if __name__=='__main__':
    pp=parts();print(len(pp),sum(len(ss) for b,ss in pp.values()))
    group={};meta=[];frames={}
    for name,(b,ss) in pp.items():
        vs=[];fs=[]
        for s in ss:
            v,f=s.tessellate(.13,.32)
            fs.extend(np.asarray(f)+len(vs));vs.extend([p.toTuple() for p in v])
        if not vs:continue
        frames[name]=np.asarray(vs,np.float32)*.001;frames[name+'__f']=np.array(fs,np.int32)
        meta.append(dict(name=name,body=b,solids=len(ss),faces=len(fs),center=np.mean(vs,0).round(1).tolist()))
    print(sum(k['faces'] for k in meta))
    np.savez(T/'mesh.npz',**frames)
    (T/'mesh.json').write_text(json.dumps(meta))

