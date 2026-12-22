from pathlib import Path
import numpy as np,json,sys,csv
R=Path(__file__).resolve().parents[1];W=R.parent;T=W/'p35temp';E=R/'evidence';D=R/'data'
V=W/'Myeongyul_Part6_4_Final_Engineering_Integration_V1'
clips=['B_P3','B_form','B_limit']
comparison=['final_B_P3','final_B_quarter','final_B_half']
def palette(n,b):
    if 'hip_pitch__case' in n:return '038B8C'
    if n.endswith('output') or 'horn' in n or 'idler' in n:return 'C7D5E1'
    if n.startswith(('XC','XL')) or n in ['r_case','l_case']:return '34475A'
    if n.endswith(('thigh','shank')):return 'E7EEF4' if n.endswith('thigh') else 'C2D6E4'
    if n.startswith('shoe'):return '293C51'
    if n.startswith('route'):return 'DC8850'
    if n in ('BX_L_137','BX_L_151','BX_L_152'):return 'F4F7FC'
    if n.startswith(('BX','Rev1','arm_','hip_guard')):
        if n in ['BX_L_000','Rev1_print_2','arm_L','arm_R']:return 'DCEAF5'
        if b=='head':return '2B4557'
        if n.startswith('Rev1'):return '9BAEC0' if b.endswith('foot') else 'D6E5F1'
        return '206972' if n[-1] in '0358' else '4B6277'
    return '879CB3'
def mesh():
    data=np.load(T/'mesh.npz')
    for info in json.loads((T/'mesh.json').read_text()):
        n=info['name'];b=info['body']
        v=data[n];f=data[n+'__f']
        if 'hip_pitch' in n:
            src=n.replace('XL430','XC430').replace('hip_pitch','ankle_pitch')
            v=data[src]*[1,-1,-1]+[0,-.0456,.260];f=data[src+'__f']
            n=n.replace('XL430','XC430')
        yield n,b,palette(n,b),v,f
def build():
    sys.path.insert(0,str(W/'p60scratch/packages'))
    import mujoco as mj
    m=mj.MjModel.from_xml_path(str(V/'models/K210_rep.xml'));d=mj.MjData(m);mj.mj_forward(m,d)
    pit=d.xpos.copy();rot=d.xmat.copy().reshape(-1,3,3)
    out={};links=[m.body(i).name for i in range(m.nbody)]
    for k in clips+comparison:
        data=np.load(E/(k+'.npz'));Q=data['qpos']
        print(k,Q.shape)
        arr=np.zeros((len(Q),m.nbody,4,4))
        for t,q in enumerate(Q):
            d.qpos[:]=q;mj.mj_kinematics(m,d)
            rt=d.xmat.reshape(-1,3,3)@rot.transpose(0,2,1)
            arr[t,:,:3,:3]=rt;arr[t,:,:3,3]=d.xpos-np.einsum('bij,bj->bi',rt,pit)
            arr[t,:,3,3]=1
        for i,b in enumerate(links):out[k+b]=arr[:,i]
        out[k]=data['com']
    np.savez(T/'motion.npz',**out)
    with open(D/'link_map.csv','w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['name','link','color','vertices','faces'])
        for n,b,c,v,faces in mesh():
            assert b in links,b
            w.writerow([n,b,c,len(v),len(faces)])
if __name__=='__main__':build()

