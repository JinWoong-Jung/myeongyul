"""All properties in neutral assembly coordinates g, mm, g mm2, tensor order xx yy zz xy xz yz."""
from pathlib import Path
import re,json,csv
import numpy as np
from scipy.spatial import cKDTree
root=Path(__file__).resolve().parents[1]
D=root/'References'/'Inventor'
def read(f):
 with open(f,encoding='utf-8-sig') as fp:return list(csv.DictReader(fp))
def write(f,rr):
 rr=list(rr)
 with open(root/f,'w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,list(dict.fromkeys(k for r in rr for k in r)))
  w.writeheader();w.writerows(rr)
def fmt(v):
 return ' '.join('%.15g'%x for x in np.ravel(v))
def vec(v):return np.fromstring(v,sep=' ')
def pack(j):return j[np.triu_indices(3)][[0,3,5,1,2,4]]
def unpack(t):return np.array(t)[[[0,3,4],[3,1,5],[4,5,2]]]
def shift(c):return (c@c)*np.eye(3)-np.outer(c,c)
def combine(items):
 a=list(items);m=sum(x[0] for x in a)
 c=sum(w*p for w,p,j in a)/m
 return m,c,sum(j+w*shift(p-c) for w,p,j in a)
def moments(tr,surface=False):
 # Integrate barycentric coordinates on each triangle or on its oriented tetrahedron.
 o=tr[0,0];t=tr-o
 if surface:w=np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1)*.5;d=3
 else:w=np.einsum('ij,ij->i',t[:,0],np.cross(t[:,1],t[:,2]))/6;d=4
 vol=w.sum()
 if abs(vol)<1e-9 and not surface:return 0,*moments(tr,True)[1:]
 u=t.sum(1);c=w@u/(vol*d)
 S=(np.einsum('n,ni,nj->ij',w,u,u)+np.einsum('n,nki,nkj->ij',w,t,t))/(vol*d*(d+1))-np.outer(c,c)
 return abs(vol),c+o,np.trace(S)*np.eye(3)-S
def valid(J):
 e=np.linalg.eigvalsh(J)
 return e.min()>=-1e-6 and e[2]<e[:2].sum()+1e-5
def stl(n):
 p=D/(n+'.stl')
 a=np.fromfile(p,dtype=[('normal','3f4'),('v','(3,3)f4'),('attr','u2')],offset=84)
 assert len(a)*50+84==p.stat().st_size
 return a['v'].astype(float)
def xyz(r):return np.array([float(r['com_'+k]) for k in 'xyz'])
class Assembly:
 def __init__(self):
  self.parts=read(D/'mass_ledger_parts.csv')
  self.items=read(D/'mass_ledger_full_items.csv')
  h=json.loads((D/'hw_parts.json').read_text(encoding='utf-8-sig'))['parts']
  z=np.load(D/'hw_facets.npz')
  self.tr=z['V'][z['F']].astype(float);idx=z['FP'].astype(int)
  self.lk=np.array([p['link'] for p in h])[idx]
  self.name=np.array([p['leaf'].split(':')[0] for p in h])[idx]
  self.keys=list(dict.fromkeys((p['link'],p['leaf'].split(':')[0]) for p in h))
  self.ctr=self.tr.mean(1)
  self.groups={}
  s=np.argsort(idx,kind='stable')
  for i,ix in enumerate(np.split(s,np.flatnonzero(np.diff(idx[s]))+1)):
   p=h[idx[ix[0]]]
   self.groups.setdefault((p['link'],p['leaf'].split(':')[0]),[]).append(ix)
  self.groups={k:np.concatenate(v) for k,v in self.groups.items()}
  self.trees={}
 def mesh(self,link,n):
  return self.tr[self.groups[link,n]]
 def match(self,pattern):
  return self.tr[np.concatenate([v for (l,n),v in self.groups.items() if re.fullmatch(pattern,n)])]
 def nearest(self,t,allowed=None):
  if allowed not in self.trees:
   mask=self.lk!='Cables_5A6_C' if allowed is None else np.isin(self.lk,allowed)
   self.trees[allowed]=cKDTree(self.ctr[mask]),self.lk[mask]
  tree,names=self.trees[allowed]
  return names[tree.query(t.mean(1))[1]]
if __name__=='__main__':
 a=Assembly()
 for r in a.parts:
  if not float(r['mass_g']):continue
  t=a.mesh(r['link'],r['part']);v,c,j=moments(t)
  ratio=v/float(r['volume_mm3']);e=np.linalg.norm(c-xyz(r))
  if e>.5 or abs(ratio-1)>.05 or not valid(j):print(r['part'],round(ratio,2),round(e,2),valid(j))
