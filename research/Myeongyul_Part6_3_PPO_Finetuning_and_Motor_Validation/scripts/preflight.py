import csv,hashlib,json,time
from engine import *
from model62 import writecsv
def main():
    records=[]
    for pack in SCALE:
        m=model({"pack":pack});e=Engine(pack,[m],[0,0,0,0],4)
        e.par[:2,7]=1.;act=policy(pack,0)
        last=np.zeros((4,13));age=np.zeros((4,2));phase=np.array([[0,np.pi],[np.pi,0]]*2);start=None;end=np.zeros((4,3));alive=np.ones(4,bool);ev=np.full(4,20.)
        for k in range(1000):
            c=np.zeros((4,3));t=k*.02;u=min(1,t/.90);c[:,0]=.2*SCALE[pack]*u*u*(3-2*u)
            obs,_=observation(e,e.read(),c,last,np.where(np.linalg.norm(c,axis=1)[:,None]>=.05,phase,np.pi),age)
            last=act(obs);e.advance(last);phase=(phase+2*np.pi*.02*1.5+np.pi)%(2*np.pi)-np.pi
            r=e.read();bad=fallen(e,r);end[alive]=e.f[alive,82:85]
            if k==49:start=end.copy()
            ev[alive&bad]=(k+1)*.02;alive&=~bad
            if np.any(bad):e.reset(np.flatnonzero(bad),np.zeros(bad.sum(),int))
        for i in range(4):
            records.append(dict(pack=pack,motor="LEGACY" if i<2 else "NT",lead=i%2,survival_s=ev[i],forward_m_s=(start[i,1]-end[i,1])/19 if ev[i]==20 else None,mass_kg=m.body_mass.sum(),cmd=.2*SCALE[pack]))
    writecsv(ROOT/"evidence/preflight_reproduction.csv",records)
    print(records,flush=True)
if __name__=="__main__":main()

