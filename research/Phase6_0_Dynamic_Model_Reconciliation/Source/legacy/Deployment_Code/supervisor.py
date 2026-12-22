"""Tabletop logic only. Outputs are event labels. No electrical actuation path."""
from dataclasses import dataclass,replace,asdict
import math
@dataclass(frozen=True)
class Sample:
    # All defaults are synthetic healthy test data. Never substitute for missing fields on a real device.
    joint_ms:float=3.;imu_ms:float=1.;cmd_ms:float=3.;cycle_ms:float=19.;seq:int=0
    fresh:bool=True;volts:float=11.;temp:float=35.;tilt:float=4.;omega:float=1.;error:float=3.;rpm:float=22.
    health:bool=True;estimate:float=.99;process:bool=True;valid:bool=True;estop:bool=False
    overcurrent:bool=False;drive_error:bool=False;arm_safe:bool=True;stopped:bool=False
    release:bool=False;physical_reset:bool=False;manual:bool=False;power:bool=True
    partial:bool=False;slipping:bool=False;saturated:bool=False;person:bool=False;support:bool=True
class Monitor:
    def __init__(self):
        self.state='POWER_OFF';self.last=None;self.misses=self.over=self.stop_ticks=self.sat=0;self.speed=0.;self.events=[];self.latch=False
    def step(self,u,v=0.,request='tick'):
        before=self.state
        def result(state,reason,speed=0.,permit=False,action='inhibit'):
            self.speed=speed;self.state=state
            if state in ('FAULT','EMERGENCY_STOP'):self.latch=True
            r=dict(tick=len(self.events),before=before,state=state,reason=reason,speed_cap=speed,permit_shadow=permit,physical_tx=False,action=action,misses=self.misses,overruns=self.over)
            self.events.append(r);return r
        finite=all(math.isfinite(t) for t in [v,u.joint_ms,u.imu_ms,u.cmd_ms,u.cycle_ms,u.volts,u.temp,u.tilt,u.omega,u.error,u.rpm,u.estimate])
        if u.estop or u.overcurrent or (math.isfinite(u.volts) and u.volts>=11.9):
            return result('EMERGENCY_STOP','E_STOP_OR_ELECTRICAL',action='independent_trip_required')
        if not u.power:return result('POWER_OFF','supply_off')
        if u.fresh:self.misses=0
        else:self.misses+=1
        self.over=self.over+1 if u.cycle_ms>20 else 0
        self.sat=self.sat+1 if u.saturated else 0
        stuck=self.last is not None and u.seq<=self.last;self.last=u.seq
        critical=next((s for bad,s in [
            (not finite or min(u.joint_ms,u.imu_ms,u.cmd_ms,u.cycle_ms)<0,'invalid_number'),
            (not u.process,'process_failed'),(not u.support,'support_lost'),(u.drive_error or u.partial,'motor_fault_or_partial'),
            (not u.valid or not u.arm_safe or abs(u.error)>35 or abs(u.rpm)>120 or v<0 or v>.4,'bad_target_or_feedback'),
            (stuck or u.imu_ms>10,'frozen_IMU'),(self.misses>=2 or u.joint_ms>20 or u.cmd_ms>20,'lost_bus'),
            (self.over>=2 or u.cycle_ms>=40,'deadline_lost'),(u.estimate<.4 or not u.health,'lost_estimate'),
            (abs(u.tilt)>=25 or abs(u.omega)>8,'fall'),(u.volts<=10.0 or u.temp>=68,'outside_test_envelope')]if bad),None)
        warn=next((s for bad,s in [(not u.fresh or u.joint_ms>6,'delayed_joint'),(u.imu_ms>4 or u.cmd_ms>6 or self.over,'late'),
            (u.volts<10.65 or u.volts>11.6,'rail'),(u.temp>=60,'heat'),(u.estimate<.75,'estimate'),(abs(u.tilt)>18 or abs(u.omega)>6 or abs(u.error)>20,'tracking'),
            (u.slipping or self.sat>=3,'foot_or_limit'),(u.person,'occupied')]if bad),None)
        if self.latch:
            if not critical and not warn and u.manual and u.release and u.physical_reset and u.stopped and request=='reset' and v==0:
                self.latch=False;self.stop_ticks=0
                return result('BOOT','manual_recheck')
            mode='EMERGENCY_STOP' if before=='EMERGENCY_STOP' else 'FAULT'
            return result(mode,'reset_blocked')
        if critical:return result('FAULT',critical,action='inhibit_and_external_supervision')
        chain={'POWER_OFF':('boot','BOOT'),'BOOT':('test','SELF_CHECK'),'SELF_CHECK':('calibrate','CALIBRATION'),'CALIBRATION':('accept','READY'),'READY':('stand','STANDING')}
        if before in chain:
            cmd,after=chain[before]
            return result(after,'manual_step') if not warn and request==cmd and u.manual and v==0 else result(before,warn or 'wait')
        if before=='CONTROLLED_STOP' or request=='stop' or warn or (v==0 and before not in ['STANDING']):
            if u.stopped and not warn and u.fresh:
                self.stop_ticks=0;return result('STANDING','confirmed_no_restart')
            self.stop_ticks+=1
            if self.stop_ticks>=100:return result('FAULT','stop_unconfirmed',action='inhibit_and_external_supervision')
            return result('CONTROLLED_STOP',warn or 'stop_request',0.,u.fresh,'request_stop'if u.fresh else 'suppress_stale')
        if before=='STANDING' and not(request=='walk' and u.manual and v>0):return result('STANDING','manual_walk_required')
        cautious=u.volts<10.9 or u.temp>=55 or u.joint_ms>4 or u.imu_ms>2 or u.cmd_ms>4 or u.estimate<.90 or u.saturated
        if cautious or before=='DERATING' or (self.speed and v<self.speed):
            cap=min(v,self.speed or v,.2 if cautious else v)
            # Never promote automatically. Stop if the change would require a new slow gait.
            if before=='STANDING':return result('STANDING','reselect_low_before_start')
            if cap<.35 or self.speed<.35:return result('CONTROLLED_STOP','unverified_reduction',0.,True,'request_stop')
            return result('DERATING','request_1p35s_transition',cap,True,'request_ramp')
        if before!='STANDING' and v>self.speed:return result('CONTROLLED_STOP','increase_requires_reselection',0.,True,'request_stop')
        return result('WALKING_LOW_SPEED' if v<=.2 else 'WALKING_NORMAL' if v<=.35 else 'WALKING_HIGH_SPEED','research_only',v,True,'shadow_only')
