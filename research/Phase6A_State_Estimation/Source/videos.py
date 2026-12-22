"""Render logged qpos and COM only. Diagnostic views, not product surface models."""
from common import *
from PIL import Image,ImageDraw,ImageFont
import subprocess,shutil
V=R/'Walking_Videos'
ffmpeg=shutil.which('ffmpeg') or str(next(Path('C:/Program Files').glob('ANSYS Inc/ANSYS Student/*/tp/ffmpeg/*/winx64/ffmpeg.exe')))
ink='#142F46';slate='#516D80';green='#007F70';orange='#BF5029';blue='#385EAF';line='#DFE8ED';bg='#F2F6F8'
@functools.lru_cache(None)
def font(size,bold):
    return ImageFont.truetype('C:/Windows/Fonts/malgun'+('bd' if bold else '')+'.ttf',size)
def label(d,x,y,t,n=18,col=ink,bold=False,a='lm'):
    d.text((x,y),t,font=font(n,bold),fill=col,anchor=a)
def chart(d,x,y,w,h,series,idx,ymax,xmax,threshold=None):
    low=0 if threshold==30 else -ymax
    def point(k,v):return (x+w*(k+1)/50/xmax,y+h*(ymax-v)/(ymax-low))
    for sec in np.arange(0,xmax+1,2):
        u=x+w*sec/xmax
        d.line((u,y,u,y+h),fill=line,width=1)
        label(d,u,y+h+18,str(sec),14,slate,a='mm')
    for v in ([0,15,30] if low==0 else [-ymax,0,ymax]):
        _,j=point(0,v)
        d.line((x,j,x+w,j),slate if not v else line,1)
        label(d,x-10,j,f'{v:.0f}',14,slate,a='rm')
    if threshold:
        for v in ([threshold] if low==0 else [threshold,-threshold]):
            _,j=point(0,v)
            for u in range(x,x+w,12):d.line((u,j,u+6,j),fill='#B79A83',width=1)
    for ar,col in series:
        p=[point(k,v) for k,v in enumerate(ar[:idx+1])]
        if len(p)>1:d.line(p,fill=col,width=2)
        u,j=p[-1];d.ellipse((u-4,j-4,u+4,j+4),fill=col)
    label(d,x+w+13,y+h+18,'초',14,slate)
def skeleton(z):
    m=model('N2_W');d=mj.MjData(m)
    points=[]
    for q in z['pose']:
        d.qpos[:]=q;mj.mj_kinematics(m,d)
        v=[d.joint(k).xanchor.copy() for k in ['torso_yaw','l_hip_yaw','l_knee','l_ankle_pitch','r_hip_yaw','r_knee','r_ankle_pitch','gesture_L','gesture_R']]
        v+=[d.body(k).xipos.copy() for k in ['head','arm_L','arm_R']]
        v+=[d.site(s+'_sole_corner_'+str(j)).xpos.copy() for s in 'lr' for j in range(4)]
        v+=[d.site('imu').xpos.copy()]
        points.append(v)
    return np.array(points)
def frame(name,zs,bones,idx):
    pic=Image.new('RGB',(1280,720),bg);d=ImageDraw.Draw(pic)
    title='재출발 직후 몸통 기울기' if name=='restart' else '방향 보정과 상대 변위 보정'
    label(d,48,51,title,32,ink,True)
    label(d,1232,51,f'{(idx+1)/50:05.2f} 초',26,ink,True,'rm')
    desc='위상 1    /    첫 재출발 전후    /    뒤에서 본 관절축과 링크 질량중심' if name=='restart' else '위상 0    /    0.35 m/s 직진    /    뒤에서 본 관절축과 링크 질량중심'
    label(d,48,99,'N2_W    /    시드 61003    /    '+desc,18,slate)
    for side,(z,b) in enumerate(zip(zs,bones)):
        left=44+side*610;cx=left+289
        col=[green,orange][side]
        heading=(['0.35 m/s   정상 진행','0.40 m/s   기울기 초과'][side] if name=='restart' else ['F3   상대 변위','B2   방향만'][side])
        d.rounded_rectangle([left,135,left+582,641],18,'white')
        label(d,left+23,166,heading,21,col,True)
        info=f"기울기   {z['tilt'][idx]:.1f}°" if name=='restart' else f"횡변위   {z['com'][idx,0]*1000:+.1f} mm"
        label(d,left+555,166,info,19,ink,True,'rm')
        floor=459
        for i in range(-4,5):
            x=cx-i*46
            d.line((x,200,x,floor),fill=line if i else '#B2C5D0',width=1 if i else 2)
        d.line((cx-260,floor,cx+260,floor),slate,2)
        for i in [-1,1]:
            u=cx+i*46
            for yy in range(205,floor-2,9):d.line((u,yy,u,yy+4),fill='#CAAC99')
        def pt(p):return (cx-460*p[0],floor-460*p[2])
        v=[pt(p) for p in b[idx]]
        for i,j in [(0,1),(0,4),(0,7),(0,8),(7,8),(0,9),(7,10),(8,11)]:
            d.line([v[i],v[j]],fill=ink,width=7)
        for a,c in [(0,blue),(1,green)]:
            m=1+a*3;f=12+a*4
            foot=(np.mean([x[0] for x in v[f:f+4]]),np.mean([x[1] for x in v[f:f+4]]))
            d.line([v[m],v[m+1],v[m+2],foot],c,8)
            d.line([v[f+i] for i in [0,1,3,2,0]],c,4)
        for j,(u,y) in enumerate(v[:12]):
            r=7 if j==9 else 4
            d.ellipse((u-r,y-r,u+r,y+r),'white',ink,2)
        u,y=v[-1]
        d.rectangle((u-4,y-4,u+4,y+4),fill=orange)
        label(d,left+22,219,'IMU',14,orange,True)
        label(d,left+22,245,'왼다리',14,blue,True)
        label(d,left+22,271,'오른다리',14,green,True)
        if name=='restart':
            label(d,left+23,487,'몸통 기울기 (도)   /   중단 기준 30°',15,slate,True)
            chart(d,left+70,512,460,81,[(z['tilt'],col)],idx,35,14,30)
            if idx>=499:label(d,left+555,217,'재출발' if idx<601 or not side else '시험 종료',18,col,True,'rm')
        else:
            label(d,left+23,487,'COM 횡변위 (mm)   /   점선 ±100 mm',15,slate,True)
            chart(d,left+70,512,460,81,[(z['com'][:,0]*1000,col)],idx,220,20,100)
    label(d,47,681,'MuJoCo 기록   /   1배속   /   바닥선과 격자 간격 100 mm   /   동일 축척   /   외피 생략',17,slate)
    label(d,1232,681,'SKKAI     PHASE 6-A',17,ink,True,'rm')
    return pic
def make(name,ids):
    zs=[dict(np.load(L/'traces'/(k+'.npz'))) for k in ids]
    bones=[skeleton(x) for x in zs]
    ns=min(len(x['pose']) for x in zs)
    assert ns%2==0
    out=V/(name+'.mp4')
    proc=subprocess.Popen([ffmpeg,'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','25','-i','-','-an','-c:v','libopenh264','-b:v','3000k','-pix_fmt','yuv420p','-threads','3','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
    for i in range(1,ns,2):
        img=frame(name,zs,bones,i)
        if i==ns-1:img.save(C/(name+'_end.png'))
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    assert proc.wait()==0
    cmd=[ffmpeg,'-v','error','-i',str(out),'-f','rawvideo','-pix_fmt','gray','-s','32x18','-']
    buff=subprocess.check_output(cmd)
    assert len(buff)==(ns//2)*32*18
    print(out.name,ns//2,'decoded')
    return dict(name=out.name,left=ids[0],right=ids[1],fps=25,frames=ns//2,seconds=ns*.02,sha256=sha(out),decoded='yes')
if __name__=='__main__':
    table(C/'Videos.csv',[make('restart',[f'test_F3_N2_W_cycle_nominal_61003_1_{v}' for v in [35,40]]),
                          make('lateral',[f'test_{m}_N2_W_std_nominal_61003_0_35' for m in ['F3','B2']])])
