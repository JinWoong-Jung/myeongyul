"""Real-time paired playback of representative trials. No interpolation of poses."""
from optimize import *
from render_videos import ffmpeg
from PIL import Image, ImageFont, ImageDraw
import subprocess
w,h=456,338
F=ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',19)
S=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',16)
m=mj.MjModel.from_xml_path(str(x.V/'models/K210_rep.xml'))
d=mj.MjData(m)
m.vis.headlight.ambient[:]=[.7]*3
for g in range(m.ngeom):
    key=m.geom(g).name
    if 'proxy' in key:m.geom_rgba[g]=[.66,.78,.85,1]
    elif key.startswith('cad_'):m.geom_rgba[g]=[.25,.36,.45,1]
cam=mj.MjvCamera();cam.elevation=-10;cam.distance=1.04
opt=mj.MjvOption();opt.geomgroup[:]=1;opt.geomgroup[5]=0;opt.sitegroup[:]=0
movie=ROOT/'gait.mp4'
cmd=[ffmpeg(),'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{2*w}x{h+116}','-r','20','-i','-','-an','-c:v','libopenh264','-b:v','2100k','-pix_fmt','yuv420p','-threads','2','-movflags','+faststart',str(movie)]
with mj.Renderer(m,height=h,width=w) as r:
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        for code,name in zip('ABCD',['XL430-W250','XC430-W240','XM430-W350','XM430-W210']):
            while not (D/f'test_{code}.csv').exists():time.sleep(3)
            rows=[a for a in co.rows(D/f'test_{code}.csv') if a['mass']=='rep' and a['seed']=='241103' and a['lead']=='0']
            assert len(rows)==2
            data=[dict(np.load(ROOT/'evidence'/(row['trial']+'.npz'))) for row in rows]
            for frame in range(120):
                cam.azimuth=145 if frame<80 else 90
                im=Image.new('RGB',(2*w,h+116),'#102438');draw=ImageDraw.Draw(im)
                for side,(a,row) in enumerate(zip(data,rows)):
                    left=side*w; accent=['#ffbd7b','#61e2cd'][side]
                    end=frame*5>=len(a['qpos'])
                    i=min(frame*5,len(a['qpos'])-1)
                    d.qpos[:]=a['qpos'][i];mj.mj_forward(m,d)
                    cam.lookat[:]=[*a['com'][i,:2],.275]
                    r.update_scene(d,camera=cam,scene_option=opt)
                    # Visual links between existing joint origins only. Physics and qpos are untouched.
                    for a0,b0 in [('torso','l_hip_yaw'),('torso','r_hip_yaw'),('l_hip_yaw','r_hip_yaw')]:
                        scene=r.scene
                        g=scene.geoms[scene.ngeom]
                        mj.mjv_initGeom(g,mj.mjtGeom.mjGEOM_CAPSULE,np.ones(3),np.zeros(3),np.eye(3).ravel(),np.array([.28,.44,.51,1],np.float32))
                        mj.mjv_connector(g,mj.mjtGeom.mjGEOM_CAPSULE,.012,d.body(a0).xpos,d.body(b0).xpos)
                        scene.ngeom+=1
                    im.paste(Image.fromarray(r.render()),(left,44))
                    tag=['보정 전','보정 후'][side]
                    draw.text((left+16,9),f'{code}   {name}    /    {tag}',font=F,fill=accent)
                    draw.text((left+365,10),f'{i/100:.2f} s',font=S,fill='white')
                    status='낙상 판정  ·  마지막 자세 고정' if end else f"수직 반력   L {a['grf'][i,0]/float(row['kg'])/9.81:.2f}   R {a['grf'][i,1]/float(row['kg'])/9.81:.2f} BW"
                    draw.text((left+16,50+h),status,font=F,fill=accent)
                    label='20초 미완주' if row['complete']=='0' else f"평균 {float(row['speed']):.3f} m/s     착지 P95 {float(row['impact']):.2f} BW"
                    draw.text((left+16,h+83),label,font=S,fill='white')
                draw.line((w,0,w,h+116),fill='#465a70',width=2)
                if frame==67:im.save(T/f'view_{code}.jpg')
                if code=='D' and frame==93:im.save(ROOT/'preview.jpg',quality=92)
                proc.stdin.write(im.tobytes())
            print(code,'ok',flush=True)
    finally:
        proc.stdin.close()
        assert proc.wait()==0
subprocess.run([ffmpeg(),'-v','error','-xerror','-i',str(movie),'-f','null','-'],check=True)
