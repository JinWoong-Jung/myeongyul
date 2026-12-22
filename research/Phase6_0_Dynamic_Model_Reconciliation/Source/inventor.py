"""Apply named SI link configuration to a NEW model. Topology changes require reindexing."""
from common import *
import argparse,re
from xml.etree import ElementTree as ET
def fmt(a):return ' '.join(format(float(x),'.17g') for x in a)
def make(source,output):
    if not re.fullmatch('N2_[A-Za-z0-9_]+',output):raise ValueError('use a new N2_ tag')
    target=M/(output+'.xml');dest=F/(output+'.json')
    if target.exists() or dest.exists():raise FileExistsError(output)
    spec=load(source)
    if Path(spec['xml']).name!=spec['xml']:raise ValueError('model path')
    base=M/spec['xml']
    if sha(base)!=spec['xml_sha256']:raise ValueError('source SHA256')
    tree=ET.parse(base);root=tree.getroot()
    assert len(spec['links'])==17
    for b in spec['links']:
        e=root.find(".//body[@name='%s']"%b['name'])
        e.set('pos',fmt(b['origin_m']));e.set('quat',fmt(b['quat_wxyz']))
        if b['joint']:
            j=e.find('joint')
            if j.get('name')!=b['joint']:raise ValueError('joint order')
            j.set('pos',fmt(b['pivot_m']));j.set('axis',fmt(b['axis']))
        inert=e.find('inertial')
        if b['mass_kg']<=0 or min(b['inertia_kg_m2'])<=0:raise ValueError('invalid inertia')
        inert.attrib.pop('fullinertia',None)
        inert.set('mass',str(b['mass_kg']));inert.set('pos',fmt(b['com_m']))
        inert.set('diaginertia',fmt(b['inertia_kg_m2']));inert.set('quat',fmt(b['principal_wxyz']))
    imu=root.find(".//site[@name='imu']")
    imu.set('pos',fmt(spec['imu_xyz_m']));imu.set('quat',fmt(spec['imu_wxyz']))
    root.find(".//site[@name='pcb_imu']").set('pos',fmt(spec['imu_xyz_m']))
    for side,corners in spec['sole_corners_m'].items():
        for j,c in enumerate(corners):
            if not np.allclose(c,[float(x) for x in root.find(".//site[@name='%s_sole_corner_%d']"%(side,j)).get('pos').split()]):
                raise ValueError('update matching collision geometry and sites in base XML first')
    tree.write(target,encoding='utf-8',xml_declaration=True)
    from export_config import export
    export(output)
    if 'motors' in spec:js(dest,dict(load(dest),motors=spec['motors']))
    new=model(output);verify_indices(new)
    return new
def verify_indices(m):
    assert (m.nq,m.nv,m.nbody,m.ngeom,m.nu,m.nsensordata)==(22,21,18,51,15,202)
    expected=names+['gesture_L','gesture_R']
    assert [m.actuator(j).name for j in range(m.nu)]==expected
    assert all(m.joint(k).qposadr[0]==j for j,k in zip(list(db['q'])+[8,9],expected))
    assert np.allclose(m.jnt_range[db['idx'][39:52]],db['lim'])
    assert m.opt.timestep==.002 and m.site('imu').id==db['idx'][-1]
    assert [m.geom(int(i)).name for i in db['idx'][71:81]]==['cad_'+s+'_'+k for s in 'lr' for k in ['heel','toe','print','motor_mount','idler_mount']]
    assert [m.sensor('cad_gap_'+str(i)).adr[0] for i in range(25)]==db['idx'][81:106].tolist()
    ref=model('N2_W')
    assert all(np.array_equal(getattr(m,k),getattr(ref,k)) for k in ['jnt_type','jnt_bodyid','jnt_dofadr','geom_bodyid','actuator_trnid','sensor_adr','sensor_objid','sensor_dim','sensor_type'])
    assert [m.geom(i).name for i in range(m.ngeom)]==[ref.geom(i).name for i in range(ref.ngeom)]
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('config',type=Path);ap.add_argument('new_tag')
    args=ap.parse_args();make(args.config,args.new_tag)
