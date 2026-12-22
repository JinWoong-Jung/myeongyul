"""Batch FK in SI. No simulator import or access to an estimated base translation."""
import numpy as np
from scipy.spatial.transform import Rotation as Rot
def mat(q):
    return Rot.from_quat(np.roll(q,-1,axis=-1)).as_matrix()
def rotvec(v):
    return Rot.from_rotvec(v.reshape(-1,3)).as_matrix().reshape(*v.shape[:-1],3,3)
def mv(a,b):
    return (a@b[...,None])[...,0]
def tr(a):
    return a.swapaxes(-1,-2)
class Body:
    def __init__(self,spec):
        links=spec['links']
        self.labels=[b['name'] for b in links]
        self.tree=[(j,b['parent'],spec['joints'].index(b['joint']) if b['joint'] else None,
                    np.array(b['origin_m']),mat(b['quat_wxyz']),np.array(b['pivot_m'] or [0]*3))
                   for j,b in enumerate(links) if j]
        self.axes=np.empty((15,3))
        for b in links:
            if b['joint']:self.axes[spec['joints'].index(b['joint'])]=b['axis']
        self.w=np.array([b['mass_kg'] for b in links])
        self.w/=self.w.sum()
        self.com=np.array([b['com_m'] for b in links])
        self.imu=mat(spec['imu_wxyz'])
        self.offset=np.array(spec['imu_xyz_m'])
        self.soles=np.array([spec['sole_corners_m'][s] for s in 'lr'])
        self.feet=[self.labels.index(s+'_foot') for s in 'lr']
        self.torso=self.labels.index('torso')
    def forward(self,q,R):
        # R maps IMU coordinates (forward, left, up) to +X left, -Y forward, +Z up.
        n=len(q)
        J=rotvec(self.axes*q[...,None])
        O=np.empty((n,len(self.labels),3,3));P=np.zeros((n,len(self.labels),3))
        O[:,0]=R@tr(self.imu)@tr(J[:,0])@self.tree[0][4].T
        for i,parent,k,t,r,pivot in self.tree:
            base=O[:,parent]@r
            P[:,i]=P[:,parent]+O[:,parent]@t
            O[:,i]=base if k is None else base@J[:,k]
            if k is not None:P[:,i]+=(base-O[:,i])@pivot
        self.foot_rotation=O[:,self.feet]
        self.links=P+mv(O,self.com)
        com=self.w@self.links if self.w.ndim==1 else (self.w[:,None,:]@self.links)[:,0]
        feet=P[:,self.feet,None,:]+self.soles@tr(O[:,self.feet])
        pcb=P[:,self.torso]+O[:,self.torso]@self.offset
        return feet,com,pcb
