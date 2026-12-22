"""Synchronized orthographic-like MuJoCo comparisons from archived states, identical camera and time."""
from model62 import *
from PIL import Image,ImageDraw
from contextlib import ExitStack
def render(items,filename,ts):
    screens=[];frames=[]
    opt=mj.MjvOption();opt.geomgroup[:]=1;opt.sitegroup[:]=0
    cam=mj.MjvCamera();cam.azimuth=142;cam.elevation=-9;cam.distance=1.07
    width,height=225,210;cols=len(items) if len(items)<4 else 3;rows=(len(items)+cols-1)//cols
    with ExitStack() as stack:
        for label,pat in items:
            file=next(f for f in sorted((OUT/"traces").glob(pat)) if not f.stem.endswith("_ground"))
            e=json.loads((TEMP/"cases"/(file.stem+".json")).read_text())["episode"]
            with np.load(file) as z:q=z["qpos"];modes=z["mode"][:,0];contact=z["grf_z"]
            m=model(e);d=mj.MjData(m);rend=stack.enter_context(mj.Renderer(m,width=width,height=height))
            m.vis.headlight.ambient[:]=[.75]*3
            for i in range(m.ngeom):
                name=m.geom(i).name
                if "proxy" in name:m.geom_rgba[i]=[.60,.70,.78,1]
                if name.startswith("cad_"):m.geom_rgba[i]=[.28,.36,.43,1]
            screens.append((label,q,modes,contact,m,d,rend,e))
        for t in ts:
            img=Image.new("RGB",(cols*width,rows*(height+34)),"white");draw=ImageDraw.Draw(img)
            for j,(label,q,modes,contact,m,d,rend,e) in enumerate(screens):
                i=min(int(round(t/dt)),len(q)-1);d.qpos[:]=q[i];mj.mj_forward(m,d)
                cam.lookat[:]=[*d.subtree_com[0,:2],.265];rend.update_scene(d,camera=cam,scene_option=opt);scene=rend.scene
                for side,color in (("l",[.05,.55,.65,1]),("r",[.87,.36,.20,1])):
                    links=["torso"]+[side+"_"+n for n in ("hip_yaw","thigh","shank","ankle","foot")]
                    for a,b in zip(links,links[1:]):
                        x,y=[d.xpos[m.body(z).id] for z in (a,b)]
                        if np.linalg.norm(y-x)<1e-6:continue
                        g=scene.geoms[scene.ngeom];scene.ngeom+=1;mj.mjv_initGeom(g,mj.mjtGeom.mjGEOM_CAPSULE,np.zeros(3),x,np.eye(3).ravel(),np.array(color,dtype="f4"));mj.mjv_connector(g,mj.mjtGeom.mjGEOM_CAPSULE,.009,x,y)
                xx=j%cols*width;yy=j//cols*(height+34)
                img.paste(Image.fromarray(rend.render()),(xx,yy))
                draw.text((xx+4,yy+height+1),label,fill="#173143")
                status="tilt stop" if i==len(q)-1 and e["outcome"]!="complete" else ["walk","slow","stop cmd"][int(modes[i])]
                draw.text((xx+4,yy+height+15),f"{i*dt:.2f} s  {status}  Fz {contact[i,0]:.0f}/{contact[i,1]:.0f} N",fill="#173143")
            frames.append(img)
    if filename=="nominal":
        sheet=Image.new("RGB",(frames[0].width,frames[0].height*3),"white")
        for i,k in enumerate((5,10,15)):sheet.paste(frames[k],(0,i*frames[0].height))
        sheet.save(OUT/"figures/posture_sequence.png")
    frames=[f.quantize(colors=128) for f in frames]
    frames[0].save(OUT/"videos"/(filename+".gif"),save_all=True,append_images=frames[1:],duration=60,loop=0)
if __name__=="__main__":
    render([("6.1 baseline","legacy_S0_stock*0.45_20_0*.npz"),("Knee target -6 deg","legacy_S0_shallow*0.432_20_0*.npz"),
            ("NT baseline","NT_S0_stock*0.45_20_0*.npz"),("Knee M210","NT_K210_stock*0.422_20_0*.npz"),
            ("Knee + ankle M210","NT_KA_stock*0.414_20_0*.npz"),("Knee + hip roll/pitch","NT_KRP_stock*0.384_20_0*.npz")],"nominal",np.arange(0,3.01,.06))
    render([("KR: staged stop","NT_KR_stock*push_large*staged.npz"),("KRP: staged stop","NT_KRP_stock*push_large*staged.npz"),
            ("KA: DS transition","NT_KA_stock*push_large*support_stop.npz")],"disturbance",np.arange(3.6,5.42,.06))

