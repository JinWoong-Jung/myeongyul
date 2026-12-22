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
def frame(bones,idx):
    pic=Image.new('RGB',(1280,720),bg);d=ImageDraw.Draw(pic)
    for side,b in enumerate(bones):
        left=44+side*610;cx=left+289
        d.rounded_rectangle([left,135,left+582,641],18,'white')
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
    label(d,47,681,'MuJoCo 기록   /   1배속   /   바닥선과 격자 간격 100 mm   /   동일 축척   /   외피 생략',17,slate)
    return pic
