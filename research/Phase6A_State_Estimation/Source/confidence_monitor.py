import numpy as np
LABELS=['OK','DEGRADED','MISSING','CONTACT_UNCERTAIN','SLIP_SUSPECT','FAULT']
class Monitor:
    def __init__(self,n):
        self.streak=np.zeros(n,int)
        self.bad=np.zeros(n,int)
        self.fault=np.zeros(n,bool)
    def update(self,p,double,conflict,innovation):
        self.streak=np.where(p.missing,self.streak+1,0)
        inconsistent=double&(conflict>.009)
        slip=inconsistent&(innovation>.28)
        self.bad=np.where(slip,self.bad+1,0)
        self.fault|=(self.streak>=2)|(self.bad>=5)|(p.imu_age>.008)|(p.joint_age>.012)
        return np.select([self.fault,p.missing,slip,inconsistent,(p.joint_age>.006)|(innovation>.35)],[5,2,4,3,1],0)
