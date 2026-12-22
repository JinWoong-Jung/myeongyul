from mesh35 import *
from OCP.gp import gp_Trsf
p=parts()
def shape(n):return cq.Compound.makeCompound(p[n][1])
def loc(a):
    t=gp_Trsf();t.SetValues(*a[:3,:].ravel());return cq.Location(t)
def xc(s,kind):
    return shape('XC430_'+s+'_ankle_pitch__'+kind).rotate((0,-22.8,56),(1,-22.8,56),180).translate((0,0,148))
motion=dict(np.load(T/'motion.npz'))
report=[]
def check(side,clip,i,what,A,n,B):
    dist=A.distance(B);vol=0
    if dist<.005:
        try:vol=sum(abs(t.Volume()) for t in A.intersect(B).Solids())
        except Exception:vol='kernel_error'
    report.append(dict(side=side,clip=clip,frame=i,part1=what,part2=n,gap_mm=dist,intersection_mm3=vol))
    print(side,clip,i,what,n,round(dist,4),vol,flush=True)
    with open(R/'data/fit.csv','w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=report[0]);w.writeheader();w.writerows(report)
for s,pr in [('l',[12,13]),('r',[17,16])]:
    case=xc(s,'case');output=xc(s,'output')
    old=shape('XL430_'+s+'_hip_pitch__case')
    for part in ['Rev1_print_'+str(j) for j in pr]+['XC430_'+s+'_hip_roll__case',s+'_thigh']:
        for k,o in [('XL_case',old),('XC_case',case),('XC_output',output)]:check(s,'neutral',-1,k,o,part,shape(part))
    base=s+'_hip_roll'
    for clip in ['B_P3','B_form','B_limit']:
        rel=np.linalg.inv(motion[clip+base])@motion[clip+s+'_thigh']
        ang=np.arctan2(rel[:,2,1],rel[:,1,1]);n=s+'_thigh'
        for i in (ang.argmin(),ang.argmax()):
            a=rel[i].copy();a[:3,3]*=1000
            check(s,clip,i,'XC_case',case,n,shape(n).moved(loc(a)))

