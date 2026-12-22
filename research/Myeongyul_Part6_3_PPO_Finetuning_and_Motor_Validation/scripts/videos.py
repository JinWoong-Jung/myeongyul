"""Render time-indexed recorded free-base qpos only; encode all comparisons at real time, 20 fps."""
import argparse,json,os,shutil,subprocess,contextlib
from engine import *
from PIL import Image,ImageDraw,ImageFont
from model62 import writecsv
from metrics import rms
FPS=20;W=320;H=238;FOOT=60
def ffmpeg():
    f=os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if f:return f
    candidates=sorted(Path(os.environ.get("ProgramFiles","C:/Program Files")).glob("ANSYS Inc/ANSYS Student/*/tp/ffmpeg/*/winx64/ffmpeg.exe"))
    if not candidates:raise FileNotFoundError("Set FFMPEG to an ffmpeg executable")
    return str(candidates[-1])
def pick(pack,step,scene="straight",lead=0,mass="rep",cond="nominal",split="final"):
    folder=ROOT/("handoff/wrench_500Hz" if split=="final" else "data/baseline_500Hz")
    return next(folder.glob(f"{split}_{pack}_C_{step}_{scene}_20_{mass}_{cond}_41391_{lead}.npz"))
def main():
    sel={p:json.loads((ROOT/"configs"/f"selection_{p}.json").read_text()) for p in SCALE}
    def final(p,scene="straight",**kw):return pick(p,sel[p]["selected"],scene,**kw)
    groups=[]
    for p in SCALE:
        learned=sel[p]["best_trained"];after=final(p) if learned==sel[p]["selected"] else pick(p,learned,split="before")
        groups.append((f"before_after_{p}",[("Original | 0",pick(p,0,split="before")),(f"PPO | {learned//1000}k",after)],0.,5.,142.))
    for key,scene,start,end,angle in [("three_target020","straight",0.,7.,142.),("start_stop","stop",0.,10.,0.),("small_recovery","small",3.,7.,90.),("large_stop","large",3.,7.,142.)]:
        groups.append((key,[(f"{p} | {sel[p]['selected']//1000}k",final(p,scene)) for p in SCALE],start,end,angle))
    groups.append(("failure_examples",[("S0 original | NT",pick("S0",0,split="before")),("K210 | compound",final("K210","large",mass="max",cond="compound"))],0.,5.5,90.))
    matches=[]
    for p in SCALE:
        cp=sel[p]["selected"];f=next((ROOT/"handoff/matched_speed_500Hz").glob(f"calibrated_{p}_C_{cp}_straight_20_rep_nominal_81031_0_cmd*.npz"),None)
        if f:matches.append((f"{p} | {cp//1000}k",f))
    if len(matches)==3:groups.append(("actual_speed_matched_020",matches,0.,8.,142.))
    font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf",14)
    heading=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf",15)
    for name,items,start,end,angle in groups:
        destination=ROOT/"videos"/(name+".mp4");log=ROOT/"videos"/(name+"_frames.csv")
        if destination.exists() and log.exists():continue
        cams=[];opt=mj.MjvOption();opt.geomgroup[:]=1;opt.sitegroup[:]=0
        frame_rows=[];cols=len(items);ticks=np.arange(round(start*FPS),round(end*FPS)+1)
        with contextlib.ExitStack() as stack:
            for label,path in items:
                with np.load(path) as z:
                    q=z["qpos"];com=z["com"];grf=z["grf"];mode=z["mode"];info=json.loads(str(z["info"]))
                m=model(dict(pack=info["pack"],mass=info["mass"]));d=mj.MjData(m)
                r=stack.enter_context(mj.Renderer(m,height=H,width=W));cam=mj.MjvCamera();cam.azimuth=angle;cam.elevation=-10;cam.distance=1.0
                m.vis.headlight.ambient[:]=[.7]*3
                for g in range(m.ngeom):
                    k=m.geom(g).name
                    if "proxy" in k:m.geom_rgba[g]=[.64,.73,.78,1]
                    elif k.startswith("cad_"):m.geom_rgba[g]=[.23,.32,.4,1]
                cams.append((label,path,m,d,r,cam,q,com,grf,mode,info))
            tmp=destination.with_name(name+"_encoding.mp4")
            command=[ffmpeg(),"-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W*cols}x{H+FOOT}","-r",str(FPS),"-i","-","-an","-c:v","libopenh264","-b:v","1500k","-pix_fmt","yuv420p","-threads","2","-movflags","+faststart",str(tmp)]
            proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            try:
                for no,tick in enumerate(ticks):
                    t=tick/FPS;frame=Image.new("RGB",(cols*W,H+FOOT),"#F4F6F8");draw=ImageDraw.Draw(frame)
                    for col,(title,path,m,d,r,cam,q,com,grf,mode,c) in enumerate(cams):
                        i=min(int(round(t/.002)),len(q)-1);d.qpos[:]=q[i];mj.mj_forward(m,d);cam.lookat[:]=[*com[i,:2],.265]
                        r.update_scene(d,camera=cam,scene_option=opt);scene=r.scene
                        for side,color in (("l",[.07,.52,.59,1]),("r",[.87,.36,.17,1])):
                            parts=["torso"]+[side+"_"+s for s in ("hip_yaw","thigh","shank","ankle","foot")]
                            for a,b in zip(parts,parts[1:]):
                                x,y=d.xpos[m.body(a).id],d.xpos[m.body(b).id]
                                if np.linalg.norm(x-y)<1e-6:continue
                                g=scene.geoms[scene.ngeom];scene.ngeom+=1;mj.mjv_initGeom(g,mj.mjtGeom.mjGEOM_CAPSULE,np.zeros(3),x,np.eye(3).ravel(),np.array(color,dtype="f4"))
                                mj.mjv_connector(g,mj.mjtGeom.mjGEOM_CAPSULE,.009,x,y)
                        # Ground cross marks are fixed in world coordinates at 0.10 m intervals.
                        for gpos in np.arange(-4.5,1.1,.10):
                            if abs(gpos-com[i,1])>.7:continue
                            for a,b in (([-.18,gpos,.001],[.18,gpos,.001]),):
                                g=scene.geoms[scene.ngeom];scene.ngeom+=1;mj.mjv_initGeom(g,mj.mjtGeom.mjGEOM_CAPSULE,np.zeros(3),np.zeros(3),np.eye(3).ravel(),np.array([.48,.55,.60,1],dtype="f4"));mj.mjv_connector(g,mj.mjtGeom.mjGEOM_CAPSULE,.00065,np.array(a),np.array(b))
                        frame.paste(Image.fromarray(r.render()),(W*col,0));j=max(0,i-500);speed=(com[j,1]-com[i,1])/max(.002,(i-j)*.002)
                        state="FALL / last recorded pose" if i==len(q)-1 and len(q)<10000 else ("stop cmd" if mode[i]==2 else "slowing" if mode[i] else "walking")
                        draw.text((W*col+8,H+1),f"{c['pack']}   {title}",font=heading,fill="#142C42");draw.text((W*col+8,H+22),f"{i*.002:.2f}s   {speed:+.3f} m/s   {state}",font=font,fill="#263F52")
                        draw.text((W*col+8,H+40),f"Target {c['goal']:.2f} m/s   |   L/R load {grf[i,0]:.0f}/{grf[i,1]:.0f} N",font=font,fill="#455E68")
                        frame_rows.append(dict(frame=no,panel=col,source=path.name,frame_t=t,physics_index=i,physics_t=i*.002,actual_m_s=speed,mode=int(mode[i]),L_N=grf[i,0],R_N=grf[i,1]))
                    proc.stdin.write(frame.tobytes())
                    if name=="three_target020" and no==38:frame.save(ROOT/"figures/policy_video_preview.png")
            finally:
                proc.stdin.close();msg=proc.stderr.read();rc=proc.wait()
                if rc:raise RuntimeError(msg.decode(errors="replace"))
            tmp.replace(destination);writecsv(log,frame_rows)
        print(name,len(ticks),flush=True)
if __name__=="__main__":main()

