"""Build model family. Preserve inertial-independent XML exactly."""
from ledger import *
from common import mj,model,sha,M,F,I,js
from export_config import export
from scipy.spatial.transform import Rotation
def native(tag):
 m=model(tag);d=mj.MjData(m);mj.mj_forward(m,d)
 links={};origin={}
 for i in range(1,m.nbody):
  n=m.body(i).name;rot=d.ximat[i].reshape(3,3)
  assert np.allclose(d.xmat[i].reshape(3,3),np.eye(3))
  links[n]=(m.body_mass[i]*1e3,d.xipos[i]*1e3,rot@np.diag(m.body_inertia[i]*1e9)@rot.T)
  origin[n]=d.xpos[i]*1e3
 assert np.linalg.norm(combine(links.values())[1]-d.subtree_com[0]*1000)<1e-7
 return links,origin
def raw():
 frag=(D/'inertials_nominal_fragment.xml').read_text(encoding='utf-8-sig')
 rows=read(D/'inertials_nominal.csv')
 el=dict(re.findall(r'<!-- (\w+) -->\s*(<inertial [^>]+>)',frag))
 assert len(el)==len(rows)==17
 for r in rows:
  for key in ('fullinertia','mass_kg','pos_m'):
   assert r[key] in el[r['body']]
 return el
def element(link,org):
 w,c,J=link
 vals,U=np.linalg.eigh(J)
 assert valid(J) and vals.min()>0
 if np.linalg.det(U)<0:U[:,0]*=-1
 q=np.roll(Rotation.from_matrix(U).as_quat(),1)
 return f'<inertial mass="{w*.001:.17g}" pos="{fmt((c-org)*.001)}" quat="{fmt(q)}" diaginertia="{fmt(vals*1e-9)}" />'
def gen():
 x,origin=native('N2_X');w,_=native('N2_W')
 base=(M/'N2_W.xml').read_text(encoding='utf-8')
 parts=make()
 write('Part_To_Link_Mapping.csv',({**{k:v for k,v in r.items() if k!='props'},'local_link_COM_mm':fmt(r['props'][1][1]-origin[r['link']])} for r in parts))
 for mode,key in [(0,'light'),(1,'nom'),(2,'dense')]:
  write('Checks/Part_Tensors_'+key+'.csv',(dict(part=r['part'],link=r['link'],g=r['props'][mode][0],link_mm=fmt(r['props'][mode][1]-origin[r['link']]),Jc_gmm2=fmt(pack(r['props'][mode][2]))) for r in parts))
 nom=summarize(parts,x)
 models={};meta={};register=[];diff=[]
 def create(tag,b,role,note,src='M3',scope='family'):
  if tag not in ['N2_X','N2_W']:
   els=raw() if tag=='M2' else {l:element(p,origin[l]) for l,p in b.items()}
   import xml.etree.ElementTree as et
   bodies=et.fromstring(base).findall('.//body')
   patt=r'<inertial [^>]+>'
   original={et.tostring(b.find('inertial'),encoding='unicode').strip():b.get('name') for b in bodies}
   out,count=re.subn(patt,lambda m:els[original[m[0]]],base)
   assert count==17 and re.sub(patt,'',out)==re.sub(patt,'',base)
   (M/(tag+'.xml')).write_text(out,encoding='utf-8')
  loaded,_=native(tag)
  if b is not None:
   for name,(mass,c,J) in loaded.items():
    r=b[name]
    assert abs(mass-r[0])<1e-6 and np.linalg.norm(c-r[1])<1e-6 and np.max(abs(J-r[2]))<1e-3,name
  else:b=loaded
  models[tag]=b
  export(tag)
  mass,c,J=combine(b.values())
  assert valid(J)
  meta[tag]=dict(role=role,source=src,scope=scope,change=note)
  register.append(dict(tag=tag,**meta[tag],g=mass,neutral_mm=fmt(c),Jc_gmm2=fmt(pack(J)),estimate='계산·실측 전',xml_sha256=sha(M/(tag+'.xml'))))
  ref=models.get(src,w)
  for l,(g,p,j) in b.items():
   g0,p0,j0=ref[l]
   diff.append(dict(tag=tag,base=src,link=l,g=g,delta_g=g-g0,delta_com_mm=fmt(p-p0),delta_Jc_gmm2=fmt(pack(j-j0))))
 create('N2_X',x,'M0','E-X 원본','N2_X')
 create('N2_W',w,'M1','배선 원본','N2_X')
 create('M2',None,'M2','5A9 original fragment','N2_W')
 create('M3',nom,'M3','0.2 mm geometry model + corrected attachments','M2')
 for key in ('light','dense','legLight','heavyTop'):
  create('M4_'+key,summarize(parts,x,key),'M4',key)
 wire,full=harness(parts)
 create('M5_pair',summarize(wire,x),'M5','6C D minus A, after baseline bridge')
 create('M5_access',summarize(full,x),'M5','D plus assumed adapter and fixtures')
 def sensitivity(key,b,note,diagnostic=False,ref='M3'):
  create('S_'+key,b,'diagnostic' if diagnostic else 'sensitivity',note,ref,'screen')
 for l in ('all','head','torso','hip_yaw','hip_roll','thigh','shank','ankle','foot'):
  keys=[k for k in nom if k==l or k.endswith('_'+l) or l=='all']
  for sign in (1,-1):
   b=nom.copy()
   for k in keys:
    m,c,j=b[k];mass=m+sign*(m*.03 if l=='all' else 10/len(keys))
    b[k]=(mass,c,j*mass/m)
   sensitivity(l+('Up' if sign==1 else 'Down'),b,'동일 분포 '+l+(' +',' -')[sign<0]+('3%' if l=='all' else '10g 합계'))
 for d in ('thigh','shank'):
  for opt in ('mass','inertia','com'):
   b=nom.copy()
   for side in 'lr':
    key=side+'_'+d;m,c,j=b[key]
    b[key]=(m+5 if opt=='mass' else m,c+np.array([0,0,10]) if opt=='com' else c,1.2*j if opt=='inertia' else j)
   sensitivity(d+opt,b,d+' '+dict(mass='+5g/side',com='Z+10mm',inertia='Jc x1.2')[opt]+' only',True)
 for dist in (2.5,5,10,-5):
  b=nom.copy()
  for i,l in enumerate(['l_thigh','r_thigh']):
   m,c,j=b[l];p=m+dist*(1-2*i);b[l]=(p,c,j*p/m)
  sensitivity('asym'+str(int(dist*2)).replace('-','R'),b,'left thigh shift from right '+str(dist)+' g')
 assembly=Assembly()
 for key,func,fac in [('wire',lambda r:r['category']=='cables' and r['link'][:2] in ('l_','r_'),1.25),
   ('garment',lambda r:r['part'].startswith('costume_'),1.10),('noCloth',lambda r:r['part'].startswith('costume_'),0.),
   ('board',lambda r:r['part']=='elec_PCB_R',131/121),('print',lambda r:r['material']=='PETG',None)]:
  b=nom.copy()
  for l in b:
   stuff=[]
   for r in parts:
    if r['link']!=l:continue
    m,c,j=r['props'][1]
    if func(r):
     if fac is None:m,c,j=r['raw_g'],xyz(next(y for y in read(D/'mass_ledger_parts.csv') if y['part']==r['part'])),moments(assembly.mesh(l,r['part']))[2]*r['raw_g']
     else:m*=fac;j*=fac
    stuff.append((m,c,j))
   b[l]=combine(stuff)
  sensitivity(key,b,key+' '+str(fac if fac is not None else 'solid CAD'))
 for d in ('torso','upper','pelvis','legs','thigh','shank','foot','hip_yaw','ankle','hip_roll','head','arms'):
  b=w.copy()
  for k in b:
   if k==d or k.endswith('_'+d) or d=='legs' and k[:2] in ('l_','r_') or d=='upper' and k[:2] not in ('l_','r_') and k!='pelvis' or d=='arms' and k.startswith('arm'):b[k]=nom[k]
  sensitivity('swap_'+d,b,'M1 -> M3 replace '+d,False,'N2_W')
 # Legacy thrust bearing is not separately itemized in the 5A9 ledger. Use a ring proxy only for the what-if.
 b=nom.copy()
 b['pelvis']=combine([b['pelvis'],(21.7,np.array([0.,0.,298.9]),21.7*18**2*np.diag([.5,.5,1.]))])
 sensitivity('bearing',b,'old pelvic bearing +21.7g, r=18 mm thin ring proxy')
 for g0 in [5,10,20]:
  b=nom.copy();movers=[r for r in parts if r['category']=='cables' and r['link'][:2] in ('l_','r_')]
  f=g0/sum(r['nominal_g'] for r in movers)
  for l in b:
   b[l]=combine([b[l]]+[(f*r['nominal_g'],r['props'][1][1],f*r['props'][1][2]) for r in movers if r['link']==l])
  sensitivity('loom'+str(g0),b,'moving wire +'+str(g0)+'g total')
 for g0 in [1,-1,-2.5,-10]:
  b=nom.copy()
  for s,gpart in [('l',g0),('r',-g0)]:
   k=s+'_thigh';m,c,j=b[k];b[k]=(m+gpart,c,j*(1+gpart/m))
  sensitivity('shift'+str(int(g0*2)).replace('-','R'),b,'left thigh shift from right '+str(g0)+' g')
 write('Model_Version_Register.csv',register);write('Checks/Link_Changes.csv',diff)
 js(F/'models.json',meta)
 if __name__=='__main__':print('versions',len(models))
if __name__=='__main__':
 gen()
