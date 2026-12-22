"""Named mapping and inertial data for the separate encoder-only FK."""
from common import *
def export(tag):
 m=model(tag)
 joints=names+['gesture_L','gesture_R']
 links=[]
 for b in range(1,m.nbody):
    obj=m.body(b); ix=m.body_jntadr[b]
    if b==1 or ix<0:joint=None
    else:
        assert m.body_jntnum[b]==1 and m.jnt_type[ix]==mj.mjtJoint.mjJNT_HINGE
        joint=m.joint(ix).name
    links.append(dict(name=obj.name,parent=int(m.body_parentid[b]-1),origin_m=obj.pos,quat_wxyz=obj.quat,
      axis=m.jnt_axis[ix] if joint else None,pivot_m=m.jnt_pos[ix] if joint else None,
      joint=joint,mass_kg=float(obj.mass[0]),com_m=obj.ipos,inertia_kg_m2=obj.inertia,principal_wxyz=obj.iquat))
 corners={s:[m.site(s+'_sole_corner_'+str(i)).pos for i in range(4)] for s in 'lr'}
 js(F/(tag+'.json'),dict(joints=joints,links=links,sole_corners_m=corners,imu_xyz_m=m.site('imu').pos,imu_wxyz=m.site('imu').quat,
    xml_sha256=sha(M/(tag+'.xml')),xml=tag+'.xml',actor_sha256=sha(I/'pathB_5000k_actor.pt')))
 print(tag,m.nq,m.nv,m.nbody,m.body_mass.sum())
if __name__=='__main__':
 for k in ['N2_X','N2_W']:export(k)
