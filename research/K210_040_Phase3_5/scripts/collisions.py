from film35 import *
import itertools
parts={n:(b,poly(v,f),v.min(0),v.max(0)) for n,b,c,v,f in mesh()}
motion=dict(np.load(T/'motion.npz'))
def checks():
    foot=lambda side,i:['Rev1_print_'+str(i),'shoe_heel_'+side,'shoe_toe_'+side]
    yield from itertools.product(foot('left',6),foot('right',0))
    for s,ids in [('l',[4,10,12,13,6]),('r',[8,14,17,16,0])]:
        carrier,ank,hpb,plate,footp=['Rev1_print_'+str(i) for i in ids]
        hp='XC430_'+s+'_hip_pitch__case';ap='XC430_'+s+'_ankle_pitch__case'
        th=s+'_thigh';sh=s+'_shank';case=s+'_case'
        for a,b in [(case,ap),(sh,hp),(case,hp),(th,sh),(th,ank),(s+'_plug_reservation',sh),(s+'_loom_OD4_R14_reservation',sh),
                    (carrier,'Rev1_print_2'),(carrier,'hip_guard_front_mount'),(carrier,'BX_L_000'),(th,hp),(th,plate),(th,hpb),(sh,case),(ank,footp),(sh,ank),
                    (hp,hpb),(hp,plate),(hp,'XC430_'+s+'_hip_roll__case'),(hp,carrier),(hp.replace('case','output'),th),(hp.replace('case','output'),plate)]:
            yield a,b
    for n in ['Rev1_print_2','hip_guard_front_mount','hip_guard_ring_left','hip_guard_ring_right','hip_guard_rear_mount']:yield n,'BX_L_000'
    for a,b in itertools.product(['l_thigh','l_shank','l_case','Rev1_print_10'],['r_thigh','r_shank','r_case','Rev1_print_14']):yield a,b
def bounds(n,k):
    b,_,lo,hi=parts[n];x=motion[k+b]
    center=x[:,:3,:3]@((lo+hi)/2)+x[:,:3,3]
    size=abs(x[:,:3,:3])@((hi-lo)/2)
    return center,size
def run():
    rows=[]
    extra='quarter' in sys.argv
    for j,(n1,n2) in enumerate(checks()):
        flt=vtk.vtkCollisionDetectionFilter();flt.SetCollisionModeToFirstContact();flt.SetNumberOfCellsPerNode(4);flt.SetBoxTolerance(0.000001);flt.SetCellTolerance(0)
        mats=[]
        for t,n in enumerate([n1,n2]):
            mat=vtk.vtkMatrix4x4();mats.append(mat)
            flt.SetInputData(t,parts[n][1]);flt.SetMatrix(t,mat)
        flt.Update();neutral=flt.GetNumberOfContacts()
        b1=parts[n1][0];b2=parts[n2][0]
        for key in (['final_B_quarter'] if extra else clips):
            c1,r1=bounds(n1,key);c2,r2=bounds(n2,key)
            gap=np.linalg.norm(np.maximum(0,abs(c1-c2)-r1-r2),axis=1)
            ids=np.where(gap<1e-6)[0];hits=[]
            rel=np.linalg.inv(motion[key+b1])@motion[key+b2]
            theta=rel[:,0,0]+rel[:,1,1]+rel[:,2,2]
            cand=set([int(gap.argmin()),int(theta.argmin()),int(theta.argmax()),int(np.load(E/(key+'.npz'))['gap'].argmin())])
            for x in rel[:,:3,3].T:cand.update([int(x.argmin()),int(x.argmax())])
            if len(ids):cand.update(ids[np.linspace(0,len(ids)-1,9).astype(int)].tolist())
            ix=sorted(cand.intersection(ids))
            if b1==b2:hits=ix if neutral else []
            else:
                for i in ix:
                    mats[0].DeepCopy(motion[key+b1][i].ravel());mats[1].DeepCopy(motion[key+b2][i].ravel())
                    flt.Update()
                    if flt.GetNumberOfContacts():hits.append(i)
            rows.append(dict(clip=key,a=n1,b=n2,body1=b1,body2=b2,neutral=neutral,n=len(gap),broad=len(ids),tested=len(ix),hits=len(hits),first=hits[0] if hits else -1,frames=' '.join(map(str,ix)),box_bound_mm=1000*gap.min()))
        if j%5==0:print(j,n1,n2,neutral,[r['hits'] for r in rows[-3:]])
        if j%5==0:
            with open(T/'collisions.csv','w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    with open(D/('quarter_fit.csv' if extra else 'collisions.csv'),'w',newline='') as f:w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
if __name__=='__main__':run()

