from supervisor import *
from pathlib import Path
import csv,json
root=Path(__file__).resolve().parents[3]/'Checks'
def pre():
    m=Monitor()
    for i,s in enumerate(['boot','test','calibrate','accept','stand','walk']):
        r=m.step(Sample(seq=i,manual=True),.4 if i==5 else 0,s)
    assert r['state']=='WALKING_HIGH_SPEED'
    return m
def main():
    out=[];traces=[];C='CONTROLLED_STOP';E='EMERGENCY_STOP';F='FAULT';S='STANDING'
    cases={'joint_age':[({'joint_ms':8},C)],'consecutive_loss':[({'fresh':False},C),({'fresh':False},F)],'imu_counter':[({'seq':5},F)],'imu_age':[({'imu_ms':11},F)],'voltage':[({'volts':10.8},C),({'volts':9.9},F)],'temperature':[({'temp':56},C),({'temp':68},F)],'invalid_command':[({'valid':False},F)],'inference':[({'process':False},F)],'estimator':[({'estimate':.68},C),({'estimate':.38},F)],'deadline':[({'cycle_ms':23},C),({'cycle_ms':23},F)],'partial_update':[({'partial':True},F)],'NaN':[({'rpm':float('nan')},F)],'slip':[({'slipping':True},C)],'tilt':[({'tilt':26},F)],'saturation':[({'saturated':True},C)],'oc':[({'overcurrent':True},E)],'regen':[({'volts':11.95},E)],'button':[({'estop':True},E)],'proximity':[({'person':True},C)],'stop':[({'request':'stop'},C),({'stopped':True},S),({},S)],'derate':[({'speed':.35},'DERATING'),({},'DERATING')],'stop_timeout':[({'request':'stop'},C)]*99+[({},F)],'estop_priority':[({'overcurrent':True,'process':False,'imu_ms':40},E)],'repower':[({'estop':True},E),({'power':False},'POWER_OFF'),({},F)]}
    for name,steps in cases.items():
        m=pre()
        for i,(data,expect)in enumerate(steps):
            a=dict(data);v=a.pop('speed',.40);request=a.pop('request','tick');sample=Sample(**dict({'seq':6+i},**a))
            r=m.step(sample,v,request)
            assert r['state']==expect and not r['physical_tx'],(name,i,r)
            if expect in (C,E,F,'POWER_OFF',S):assert r['speed_cap']==0
            if expect in (E,F,'POWER_OFF')or not sample.fresh:assert not r['permit_shadow']
            if expect=='DERATING':assert r['speed_cap']<=.35
            if i<2 or i==len(steps)-1:out.append(dict(case=name,expected=expect,assertion='ok',inject=repr(data),**r))
        if m.latch:
            seq=10+len(steps)
            assert m.step(Sample(seq=seq,release=True),0,'reset')['state'] in [E,F]
            assert m.step(Sample(seq=seq+1,manual=True,release=True,physical_reset=True,stopped=True),0,'reset')['state']=='BOOT'
            assert m.step(Sample(seq=seq+2,manual=True),.2,'walk')['state']=='BOOT'
        traces.extend(dict(case=name,**r) for r in m.events)
    for f,z in [('Assertions',out),('Transitions',traces)]:
        with (root/(f+'.csv')).open('w',encoding='utf-8-sig',newline='') as a:
            w=csv.DictWriter(a,fieldnames=z[0].keys());w.writeheader();w.writerows(z)
    print(len(cases),len(out),len(traces))
if __name__=='__main__':main()
