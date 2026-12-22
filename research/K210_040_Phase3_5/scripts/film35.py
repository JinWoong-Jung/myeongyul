from motion35 import *
import os,time,subprocess,shutil
from PIL import Image,ImageDraw,ImageFont
import vtk
from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy,numpy_to_vtkIdTypeArray
def poly(v,f):
    points=vtk.vtkPoints();points.SetData(numpy_to_vtk(np.ascontiguousarray(v,np.float32),deep=True))
    cells=vtk.vtkCellArray()
    cells.SetData(numpy_to_vtkIdTypeArray(np.arange(0,f.size+1,3,dtype='int64'),deep=True),numpy_to_vtkIdTypeArray(f.astype('int64').ravel(),deep=True))
    pd=vtk.vtkPolyData();pd.SetPoints(points);pd.SetPolys(cells)
    return pd
def render():
    start=time.time()
    w,h=520,650
    ren=vtk.vtkRenderer();win=vtk.vtkRenderWindow();win.SetOffScreenRendering(1);win.SetSize(w,h);win.AddRenderer(ren)
    win.SetMultiSamples(0)
    ren.SetBackground(.71,.79,.86);ren.SetBackground2(.94,.97,1.);ren.GradientBackgroundOn()
    ren.SetUseFXAA(True)
    ren.SetUseSSAO(True);ren.SetSSAORadius(.026);ren.SetSSAOBias(.00035);ren.SetSSAOKernelSize(20);ren.SetSSAOBlur(True)
    def actor(pd,color,flat=False):
        mapper=vtk.vtkPolyDataMapper();mapper.SetInputData(pd)
        a=vtk.vtkActor();a.SetMapper(mapper);p=a.GetProperty()
        p.SetColor(*(x/255 for x in bytes.fromhex(color)));p.SetAmbient(1 if flat else .28);p.SetDiffuse(0 if flat else .79);p.SetSpecular(0 if flat else .21);p.SetSpecularPower(28)
        ren.AddActor(a);return a
    groups={};mats={}
    motion=dict(np.load(T/'motion.npz'))
    for n,b,c,v,f in mesh():
        if 'reservation' in n:continue
        g=groups.setdefault((b,c),[[],[],0])
        g[0].append(v);g[1].append(f+g[2]);g[2]+=len(v)
    for (b,c),(vs,fs,_) in groups.items():
        a=actor(poly(np.vstack(vs),np.vstack(fs)),c)
        a.SetUserMatrix(mats.setdefault(b,vtk.vtkMatrix4x4()))
    def box(x,y,z,l,d,t,col):
        q=vtk.vtkCubeSource();q.SetCenter(x,y,z);q.SetXLength(l);q.SetYLength(d);q.SetZLength(t);q.Update()
        return actor(q.GetOutput(),col,True)
    box(0,-4,-.006,7,16,.012,'DCE6ED')
    for i in range(-10,11):box(i*.1,-4,0, .001,14,.0001,'A7C0D1' if i else '57AEAD')
    for i in range(-18,98):box(0,-i*.1,0,2,.001 if i%5 else .002,.0002,'B9CCD8' if i%5 else '8AA5B9')
    lights=vtk.vtkLightKit();lights.SetKeyLightIntensity(.88);lights.SetKeyToFillRatio(2.4);lights.AddLightsToRenderer(ren)
    cam=ren.GetActiveCamera();cam.ParallelProjectionOn()
    img=vtk.vtkWindowToImageFilter();img.SetInput(win);img.SetInputBufferTypeToRGB();img.ReadFrontBufferOff();img.ShouldRerenderOff()
    def snap(k,i,a):
        for b,x in mats.items():x.DeepCopy(motion[k+b][i].ravel())
        y=motion[k][i,1];z=.145 if a==3 else .288
        xy=[(.95,-.95),(0,-1.3),(1.3,0),(0,-1.3)][a]
        cam.SetPosition(xy[0],y+xy[1],z+(.18 if a==0 else .072));cam.SetFocalPoint(0,y,z);cam.SetViewUp(0,0,1);cam.SetParallelScale(.182 if a==3 else .351)
        cam.SetClippingRange(.4,3.)
        win.Render();img.Modified();img.Update()
        return Image.fromarray(vtk_to_numpy(img.GetOutput().GetPointData().GetScalars()).reshape(h,w,3)[::-1].copy())
    print('ready',time.time()-start)
    for a in range(4):snap('B_form',191,a).save(T/f'view{a}.png')
    print('renders',time.time()-start)
    if 'preview' in sys.argv:return
    video(snap)
def video(snap):
    ff=os.environ.get("FFMPEG") or shutil.which("ffmpeg") or str(next(Path("C:/Program Files").glob("ANSYS Inc/ANSYS Student/*/tp/ffmpeg/*/winx64/ffmpeg.exe")))
    from functools import lru_cache
    @lru_cache(None)
    def font(sz):return ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',sz)
    cols=['#ABC4DA','#54E3CB','#FFB169'];bg='#0B1F33'
    trials={k:dict(np.load(E/(k+'.npz'))) for k in clips+comparison}
    m=dict(np.load(T/'motion.npz'))
    def knee(k,i,b):return (m[k+b+'_shank'][i]@np.array([.0525 if b=='l' else -.0525,-.0228,.1265,1]))[:3]
    proc=subprocess.Popen([ff,'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1600x900','-r','25','-i','-','-an','-c:v','libopenh264','-b:v','8500k','-pix_fmt','yuv420p','-threads','3','-movflags','+faststart',str(R/'K210_V1_CAD.mp4')],stdin=subprocess.PIPE)
    st=time.time()
    try:
        for frame in range(600):
            i=frame*2 if frame<400 else 150+(frame-400)*2
            a=frame//100 if frame<400 else (1 if frame<500 else 3)
            im=Image.new('RGB',(1600,900),bg);d=ImageDraw.Draw(im)
            def txt(x,y,s,sz,c='white'):d.text((x,y),s,font=font(sz),fill=c,anchor='lm')
            txt(22,32,'K210   /   V1     +     GAIT LAB     3.5',24,'#72E3D2')
            txt(608,32,['01    출발   ·   45°','02    직진   ·   정면','03    보폭   ·   측면','04    무릎   ·   정면 확대'][a],23)
            txt(1230,32,f'XC430   /   1.0×      {(.02+i*.02):05.2f} s',21,'#BFD0DE')
            for j,k in enumerate(clips if frame<400 else comparison):
                x0=12+528*j;c=cols[j];z=trials[k]
                d.rectangle((x0,64,x0+519,116),fill='#17334C')
                d.rectangle((x0,64,x0+5,116),fill=c)
                txt(x0+18,89,(['Phase 3   기준','자세 개선','속도 개선'] if frame<400 else ['기준   /   최종 시험','권장   /   보정 25%','보정 50%'])[j],23,c)
                vel=-(z['com'][-1,1]-z['com'][150,1])/16.98
                txt(x0+335,89,f'{vel:.3f} m/s',23)
                im.paste(snap(k,i,a),(x0,117))
                X=[knee(k,i,b) for b in 'lr']
                delta=abs(((X[0]-X[1])@m[k+'pelvis'][i,:3,:3])[0])*1000
                if a==3:
                    for u in X:
                        px=x0+260+u[0]*650/.364
                        py=117+325-((u[2]-.145)*1.3+(u[1]-m[k][i,1])*.072)/1.302*650/.364
                        d.ellipse((px-8,py-8,px+8,py+8),fill='#132D40',outline='#FFB347',width=3)
                txt(x0+8,793,f'무릎 간격   {delta:4.0f} mm',19,c)
                gr=z['grf'][i*10+9]
                txt(x0+255,793,'접지력  L / R  %.2f / %.2f'%(gr[0],gr[1]),17)
                for n in range(2):
                    d.rectangle((x0+9+n*252,818,x0+251+n*252,825),fill='#35516B')
                    d.rectangle((x0+9+n*252,818,x0+9+n*252+min(242,121*gr[n]),825),fill=c)
            txt(20,861,'대표 질량  ·  2 ms  ·  궤적 원속 재생     /     속도는 3.02~20초 평균     /     접지력 단위 BW     /     고관절 XC430 가배치',19,'#B6CADB')
            d.rectangle((0,894,int(1600*(frame+1)/600),899),fill='#54E3CB')
            if frame in [40,155,247,352,537]:im.save(R/'figures'/('frame%d.jpg'%frame),quality=94)
            proc.stdin.write(im.tobytes())
            if frame%20==0:print(frame,round(time.time()-st,1),flush=True)
    finally:proc.stdin.close();assert proc.wait()==0
if __name__=='__main__':render()

