"""Real-time paired playback of representative trials. No interpolation of poses."""
from plant import *
ROOT=R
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
cmd=[ffmpeg(),'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{2*w}x{h+116}','-r','25','-i','-','-an','-c:v','libopenh264','-b:v','2500k','-pix_fmt','yuv420p','-threads','2','-movflags','+faststart',str(movie)]
with mj.Renderer(m,height=h,width=w) as r:
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        clips=[
            ('A_P2_normal','A_speed_normal','XL430  /  Phase 2','XL430  /  고속',0,6),
            ('C_P2_normal','C_speed_normal','W350  /  Phase 2','W350  /  고속',0,6),
            ('B_P2_normal','B_speed_normal','XC430  /  Phase 2','XC430  /  고속',0,6),
            ('B_robust_normal','B_robust_lag28','XC430  /  기본 지연','XC430  /  28 ms 지연',0,7),
            ('B_margin_off_normal','B_margin_slow_normal','XC430  /  횡위치 보정 해제','XC430  /  10 Hz 위치 보정',4,11),
            ('B_margin_base_cycle','B_margin_reset_cycle','XC430  /  기존 재출발','XC430  /  감속 및 위상 조정',5,15),
            ('series_lag2_1.025_2_31907_1','aligned_lag2_1.025_2_32003_0','최대 질량  /  재출발 실패 예','최대 질량  /  최종 위상 적용 예',5,16)]
        for jj,(file1,file2,title1,title2,begin,finish) in enumerate(clips):
            data=[dict(np.load(E/(key+'.npz'))) for key in (file1,file2)]
            for frame in range(begin*25,finish*25):
                cam.azimuth=145 if frame<100 or jj in (4,6) else 90
                im=Image.new('RGB',(2*w,h+116),'#102438');draw=ImageDraw.Draw(im)
                for side,a in enumerate(data):
                    left=side*w; accent=['#ffbd7b','#61e2cd'][side]
                    end=frame*2>=len(a['qpos'])
                    i=min(frame*2,len(a['qpos'])-1)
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
                    draw.text((left+16,9),[title1,title2][side],font=F,fill=accent)
                    draw.text((left+362,10),f'{(i+1)/50:.2f} s',font=S,fill='white')
                    c=a['com'];g=a['grf'][i*10+9]
                    status='조기 종료  ·  마지막 자세 고정' if end else f'수직 반력    L {g[0]:.2f}   R {g[1]:.2f} BW'
                    draw.text((left+16,50+h),status,font=F,fill=accent)
                    vel=(c[max(0,i-50),1]-c[i,1])*50/max(1,min(i,50))
                    msg=f'최근 1초 {vel:.3f} m/s     횡편차 {100*(c[i,0]-c[0,0]):+.1f} cm'
                    draw.text((left+16,h+83),msg,font=S,fill='white')
                draw.line((w,0,w,h+116),fill='#465a70',width=2)
                if jj==2 and frame==88:im.save(ROOT/'preview.jpg',quality=92)
                proc.stdin.write(im.tobytes())
            print(jj,'ok',flush=True)
    finally:
        proc.stdin.close()
        assert proc.wait()==0
subprocess.run([ffmpeg(),'-v','error','-xerror','-i',str(movie),'-f','null','-'],check=True)


