"""Engineering illustrations use the actual review STEP solids and assembly colours."""
from figures62 import *
import cadquery as cq
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
def main():
    fig=plt.figure(figsize=(13,5));tab=csvd("mounting_compatibility")
    for i,name in enumerate(("l_knee","l_hip_roll","l_hip_pitch")):
        ax=fig.add_subplot(1,3,i+1,projection="3d");asm=cq.Assembly.load(str(OUT/"CAD"/(name+"_XM430_Rev1.step")),"STEP")
        vs=[]
        for shape,n,l,_ in asm:
            a=shape.located(l);verts,faces=a.tessellate(.7,.4);v=np.array([p.toTuple() for p in verts]);vs.extend(v)
            mesh=Poly3DCollection(v[np.array(faces)],edgecolor="none",alpha=.90 if "vendor" in n else .18,
                                 facecolor="#207087" if "vendor" in n else "#c3945f");ax.add_collection3d(mesh)
        vs=np.array(vs);cen=.5*(vs.min(0)+vs.max(0));rad=max(np.ptp(vs,axis=0))*.52
        ax.set(xlim=(cen[0]-rad,cen[0]+rad),ylim=(cen[1]-rad,cen[1]+rad),zlim=(cen[2]-rad,cen[2]+rad))
        ax.set_box_aspect((1,1,1));ax.view_init(23,-49);ax.set_axis_off()
        val=float(tab[tab.joint==name].printed_overlap_mm3.iloc[0]);ax.set_title(name[2:].replace("_"," ") + f"  |  {val:.1f} mm³ overlap")
    save(fig,"mounting_review")
if __name__=="__main__":main()

