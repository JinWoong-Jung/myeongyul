from mesh35 import *
p=parts();out=[]
def measure(m,part,target):
    for j,t in enumerate(part.Solids()):
        a=t.BoundingBox();b=target.BoundingBox()
        if any(getattr(a,x+'max')<getattr(b,x+'min') or getattr(b,x+'max')<getattr(a,x+'min') for x in 'xyz'):continue
        inter=t.intersect(target)
        for k in inter.Solids():
            g=k.BoundingBox()
            if k.Volume()<.0001:continue
            out.append(dict(variant=m,print_part=n,solid=j,parent_volume=t.Volume(),overlap_mm3=k.Volume(),center_mm=list(k.Center().toTuple()),bounds_mm=[getattr(g,x+y) for y in ('min','max') for x in 'xyz']))
            with open(R/'data/fit_regions.csv','w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=out[0]);w.writeheader();w.writerows(out)
def shape(n):return cq.Compound.makeCompound(p[n][1])
for s,ids in [('l',[12,13]),('r',[17,16])]:
    xc=shape('XC430_'+s+'_ankle_pitch__case').rotate((0,-22.8,56),(1,-22.8,56),180).translate((0,0,148))
    xm=shape(s+'_case').rotate((0,-22.8,126.5),(1,-22.8,126.5),-90).translate((0,0,77.5))
    for i in ids:
        n='Rev1_print_'+str(i)
        measure('XC430',xc,shape(n))
        measure('XM430_W210',xm,shape(n))
        print(n,len(out))

