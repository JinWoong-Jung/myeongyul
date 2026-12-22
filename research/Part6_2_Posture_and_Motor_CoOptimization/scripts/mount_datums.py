"""Diagnose Rev1 datum discrepancies. Translation is along the existing hinge axis only."""
from mount_check import *
def main():
    root=cq.Assembly.load(str(next((REV/"06_Inventor_Rev1").glob("*.stp"))),"STEP")
    entries={n.split("/")[-1]:(a,l) for a,n,l,_ in root}
    vendor=cq.importers.importStep(str(REV/"00_vendor_cad/XM430_idler.stp")).val()
    casing=max(vendor.Solids(),key=lambda a:a.Volume());prints=entries["phonebot_printed_rev1"][0].Solids()
    rows=[]
    for axis in ("knee","hip_roll","hip_pitch","ankle_pitch","ankle_roll"):
        name="l_"+axis;original,loc=next(v for k,v in entries.items() if k.endswith("_"+name))
        for label,delta,shape in [("installed_stock",0,original)]+[("XM_vendor",i,casing) for i in ((-3.,0.,3.) if axis in ("hip_roll","hip_pitch","ankle_roll") else (0.,))]:
            placement=loc*cq.Location(cq.Vector(0,0,delta));v=shape.located(placement);parts=[]
            for i,p in enumerate(prints):
                if intersect(v,p)>.001:
                    common=v.intersect(p);b=common.located(placement.inverse*common.location()).BoundingBox()
                    parts.append((i,common.Volume(),[round(a,2) for a in (b.xmin,b.xmax,b.ymin,b.ymax,b.zmin,b.zmax)]))
            rows.append(dict(joint=name,part=label,axial_shift_mm=delta,printed_overlap_mm3=sum(x[1] for x in parts),printed_solids_and_local_bounds=str(parts)))
    writecsv(OUT/"evidence/mount_datum_sensitivity.csv",rows)
if __name__=="__main__":main()

