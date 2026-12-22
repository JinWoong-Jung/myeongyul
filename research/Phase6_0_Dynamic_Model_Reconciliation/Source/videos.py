"""Render the recorded pre-integration poses (substep 10 of each block), no pose interpolation."""
from video_base import *
def bones(z,tag):
 m=model(tag);d=mj.MjData(m);out=[]
 for q in z['pose']:
  d.qpos[:]=q;mj.mj_forward(m,d)
  v=[d.joint(k).xanchor.copy() for k in ['torso_yaw','l_hip_yaw','l_knee','l_ankle_pitch','r_hip_yaw','r_knee','r_ankle_pitch','gesture_L','gesture_R']]
  v+=[d.body(k).xipos.copy() for k in ['head','arm_L','arm_R']]
  v+=[d.site(s+'_sole_corner_'+str(j)).xpos.copy() for s in 'lr' for j in range(4)]
  v+=[d.site('imu').xpos.copy()];out.append(v)
 return np.array(out)
def show(name,ids,tags,titles,header,desc,limit,tilt):
 zs=[dict(np.load(L/'traces'/(i+'.npz'))) for i in ids]
 frames=[bones(x,k) for x,k in zip(zs,tags)]
 ns=min(min(len(z['pose']) for z in zs),limit*50);ns-=ns%2;out=V/(name+'.mp4')
 proc=subprocess.Popen([ffmpeg,'-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','25','-i','-','-an','-c:v','libopenh264','-b:v','2400k','-pix_fmt','yuv420p','-threads','2','-movflags','+faststart',str(out)],stdin=subprocess.PIPE)
 for idx in range(1,ns,2):
  pic=frame(frames,idx);d=ImageDraw.Draw(pic)
  d.rectangle((0,0,1280,125),fill=bg)
  label(d,46,48,header,32,ink,True);label(d,47,97,desc+'    /    시드 61003    /    후면',18,slate)
  label(d,1232,53,f'{(idx+1)/50-.002:05.3f} 초',24,ink,True,'rm')
  for side,z in enumerate(zs):
   left=44+side*610;col=[green,orange][side]
   d.rectangle((left+10,141,left+570,190),fill='white')
   label(d,left+23,166,titles[side],21,col,True)
   text=f"기울기   {z['tilt'][idx]:.1f}°" if tilt else f"횡변위   {z['com'][idx,0]*1000:+.1f} mm"
   label(d,left+555,166,text,18,ink,True,'rm')
   d.rectangle((left+5,469,left+576,632),fill='white')
   if tilt:
    label(d,left+23,487,'IMU 기울기 (°)   /   점선 30°',15,slate,True)
    chart(d,left+70,512,460,81,[(z['tilt'],col)],idx,35,14,30)
   else:
    label(d,left+23,487,'상대 COM 횡변위 (mm)   /   점선 ±100 mm',15,slate,True)
    chart(d,left+70,512,460,81,[(z['com'][:,0]*1000,col)],idx,155,36,100)
   sec=(idx+1)/50-.002
   stage='감속' if sec%10>=6 and sec%10<7.35 else '정지' if sec%10>=7.35 else '재출발' if sec>=10 and sec%10<1 else '진행'
   label(d,left+556,220,stage,16,col,True,'rm')
  d.rectangle((955,652,1260,710),fill=bg)
  label(d,1232,681,'SKKAI    /    6-0     D2 + F3',17,ink,True,'rm')
  if idx==ns-1:pic.save(C/(name+'_end.png'))
  proc.stdin.write(pic.tobytes())
 proc.stdin.close();assert proc.wait()==0
 buff=subprocess.check_output([ffmpeg,'-v','error','-i',str(out),'-f','rawvideo','-pix_fmt','gray','-s','32x18','-'])
 assert len(buff)==ns//2*32*18
 print(name,ns//2,'decoded')
 return dict(file=out.name,left=ids[0],right=ids[1],fps=25,frames=ns//2,seconds=ns*.02,sha256=sha(out),decoded='yes')
if __name__=='__main__':
 one=show('01_M3_lateral',[f'main0_F3_M3_cycle_nominal_61003_0_{v}' for v in [35,40]],['M3','M3'],['M3     0.35 m/s','M3     0.40 m/s'],'정지와 재출발 세 번','시작 위상 0    /    36초 공통 구간',36,False)
 two=show('02_restart',[f'main0_F3_{t}_cycle_nominal_61003_1_40' for t in ['N2_W','M3']],['N2_W','M3'],['M1     기존 배선 모델','M3     정합 명목 모델'],'첫 재출발 이후의 몸통 기울기','시작 위상 1    /    0.40 m/s    /    M1 중단 시점까지',14,True)
 table(C/'Videos.csv',[one,two])
