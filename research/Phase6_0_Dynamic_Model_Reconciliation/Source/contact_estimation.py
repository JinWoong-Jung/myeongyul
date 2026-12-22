"""Flat-floor, two-foot consistency heuristic using only sole geometry."""
import numpy as np
class Contacts:
    def __init__(self,n):
        self.prev=None
        self.left=np.full(n,.5)
    def update(self,feet,phase,ramp,flip):
        if self.prev is None:self.prev=feet
        mid=(feet+self.prev)*.5
        delta=feet-self.prev
        self.prev=feet
        z=mid[:,:,:,2];h=z.min(2)
        corners=np.exp(-(z-h[:,:,None])/.0008)
        corners/=corners.sum(2,keepdims=True)
        fixed=-(delta*corners[...,None]).sum(2)
        simple=-delta.mean(2)
        dh=h[:,1]-h[:,0]
        # Height evidence takes precedence; phase is a weak prior near ties.
        logit=dh/.0018+.22*np.sin(phase[:,0])*ramp
        left=1/(1+np.exp(-np.clip(logit,-30,30)))
        left=np.where(flip,1-left,left)
        double=abs(dh)<.003
        self.left=left
        w=np.column_stack((left,1-left))
        conflict=np.linalg.norm(fixed[:,0,:2]-fixed[:,1,:2],axis=1)
        self.candidates=fixed
        self.h=dh
        return ((simple*w[...,None]).sum(1),(fixed*w[...,None]).sum(1),h.min(1),
                left,double,conflict)
