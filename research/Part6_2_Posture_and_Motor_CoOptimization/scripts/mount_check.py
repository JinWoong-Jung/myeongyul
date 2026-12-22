"""Place the actual X430 vendor STEP using the Rev1 assembly occurrence transforms (millimetres)."""
from model62 import OUT,writecsv,np
import cadquery as cq
from itertools import combinations
from pathlib import Path
REV=OUT.parent/"p4work/PhoneBot_Final_CAD_Review"
def box(s):
    b=s.BoundingBox()
    return np.array([b.xmin,b.ymin,b.zmin]),np.array([b.xmax,b.ymax,b.zmax])
def intersect(a,b):
    low,high=box(a);bl,bh=box(b)
    if np.any(np.minimum(high,bh)-np.maximum(low,bl)<.001):return 0.
    return max(0.,a.intersect(b).Volume())
def main():
    cad=OUT/"CAD";cad.mkdir(exist_ok=True)
    asm=cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))),"STEP")
    entries={n.split("/")[-1]:(shape,loc) for shape,n,loc,_ in asm}
    vendor=cq.importers.importStep(str(REV/"00_vendor_cad/XM430_idler.stp")).val()
    body=max(vendor.Solids(),key=lambda x:x.Volume())
    printed=entries["phonebot_printed_rev1"][0].Solids()
    axes=("hip_roll","hip_pitch","knee","ankle_pitch","ankle_roll")
    out=[];stack={}; totals=[]
    for side in "lr":
        for axis in axes:
            j=side+"_"+axis
            src,loc=next(v for k,v in entries.items() if k.endswith("_"+j))
            new=body.located(loc);old=max(src.Solids(),key=lambda a:a.Volume()).located(loc)
            stack[j]=new
            for i,p in enumerate(printed):
                v=intersect(new,p)
                if v>.001:out.append(dict(joint=j,other=f"printed_{i}",volume_mm3=v))
            hit=sum(r["volume_mm3"] for r in out if r["joint"]==j)
            ob=box(old);nb=box(new)
            totals.append(dict(joint=j,old_main_mm3=old.Volume(),XM_main_mm3=new.Volume(),printed_overlap_mm3=hit,
                    old_bbox_mm=str([q.round(3).tolist() for q in ob]),new_bbox_mm=str([q.round(3).tolist() for q in nb]),
                    origin_mm=str(loc.toTuple()[0]),orientation_xyz_deg=str(loc.toTuple()[1]),
                    review="neutral STEP, original occurrence; connector insertion and loaded deflection open"))
            if side=="l" and axis in ("knee","hip_roll","hip_pitch"):
                scene=cq.Assembly(name=j+"_review");scene.add(body,name="XM430_vendor_main",loc=loc,color=cq.Color(.22,.54,.75))
                low,high=box(new)
                for i,p in enumerate(printed):
                    bl,bh=box(p)
                    if np.all(np.minimum(high+4,bh)-np.maximum(low-4,bl)>0):
                        scene.add(p,name="Rev1_print_"+str(i),color=cq.Color(.83,.68,.46,.65))
                scene.save(str(cad/(j+"_XM430_Rev1.step")))
    for (a,x),(b,y) in combinations(stack.items(),2):
        v=intersect(x,y)
        if v>.001:out.append(dict(joint=a,other=b,volume_mm3=v))
    writecsv(OUT/"data/mounting_compatibility.csv",totals)
    if out:writecsv(OUT/"evidence/neutral_CAD_intersections.csv",out)
    print([(r['joint'],round(r['printed_overlap_mm3'],3)) for r in totals],flush=True)
if __name__=="__main__":main()

