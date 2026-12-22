"""Replay a pre-aligned SI recording with monotonic timestamps. File I/O only."""
from pathlib import Path
import argparse
import numpy as np
from dry_run import dry, R, replay, save

def prepare(a):
    required = {'t_ns','joint_ns','imu_ns','q','dq','gyro','accel','missing'}
    if set(a)!=required:
        raise ValueError('only calibrated, timestamped sensor channels allowed')
    t = a['t_ns']
    n = len(t)
    if n<2:
        raise ValueError('need at least two frames')
    dims = dict(t_ns=(),joint_ns=(),imu_ns=(10,),q=(15,),dq=(13,),
                gyro=(10,3),accel=(10,3),missing=())
    for k,shape in dims.items():
        v = a[k]
        if v.shape!=(n,*shape) or not np.isfinite(v).all():
            raise ValueError('invalid '+k)
        if k.endswith('_ns') and (v.dtype!=np.int64 or (v<0).any()):
            raise ValueError('timestamp type or sign')
        if k in ('q','dq','gyro','accel') and v.dtype.kind!='f':
            raise ValueError('SI floating-point values required')
    j=a['joint_ns']
    imu=a['imu_ns']
    miss=a['missing']
    if miss.dtype!=np.bool_ or miss[0]:
        raise ValueError('invalid first joint reading or flag type')
    if (np.diff(t)!=20_000_000).any() or (np.diff(imu.ravel())!=2_000_000).any():
        raise ValueError('align the 50/500 Hz clocks first')
    if (imu[:,-1]>t).any() or (j>t).any():
        raise ValueError('noncausal timestamp')
    if (np.diff(j)[~miss[1:]]<=0).any() or (np.diff(j)[miss[1:]]!=0).any():
        raise ValueError('invalid joint timestamp or missing flag')
    for k in ('q','dq'):
        if np.any(a[k][1:][miss[1:]]!=a[k][:-1][miss[1:]]):
            raise ValueError('missing sample must carry last value')
    # Lost packets are handled by streak count and the inertial bridge. The last
    # valid sample keeps its original acquisition-to-control age during the hold.
    joint_age=(t-j)*1e-9
    for i in np.flatnonzero(miss):
        joint_age[i]=joint_age[i-1]
    imu_age=(t-imu[:,-1])*1e-9
    if imu_age[0]>.008 or joint_age[0]>.012:
        raise ValueError('stale initial alignment')
    # Start at known stationary alignment. No forward gyro prediction on tick 0.
    imu_age[0]=0.
    return dict(q=a['q'].astype(float),dq=a['dq'].astype(float),
                gyro=a['gyro'].astype(float),accel=a['accel'].astype(float),
                missing=miss,flip=np.zeros(n,bool),joint_age=joint_age,
                imu_age=imu_age)

def selftest():
    name='test_F3_N2_W_cycle_nominal_61003_0_35'
    with np.load(R/'Logs'/(name+'_input.npz'),allow_pickle=False) as raw:
        a={k:raw[k].copy() for k in ('q','dq','gyro','accel','missing')}
    t=1_000_000_000+np.arange(len(a['q']),dtype=np.int64)*20_000_000
    a.update(t_ns=t,joint_ns=t-4_000_000,
        imu_ns=t[:,None]-2_000_000*np.arange(10,0,-1,dtype=np.int64))
    # At tick zero, only the measured waist angle initializes orientation.
    # Initial simulated dq is perturbed, so use zero age for the startup pose.
    a['joint_ns'][0]=t[0]
    out=[]
    for name_,change in [('repeated tick',lambda z:z['t_ns'].__setitem__(3,t[2])),
           ('IMU gap',lambda z:z['imu_ns'].__setitem__((2,4),t[2])),
           ('future encoder',lambda z:z['joint_ns'].__setitem__(2,t[2]+1)),
           ('invalid q',lambda z:z['q'].__setitem__((3,8),np.nan)),
           ('unknown key',lambda z:z.update(base=np.zeros(len(t)))),
           ('unflagged stale',lambda z:z['joint_ns'].__setitem__(2,z['joint_ns'][1])),
           ('missing first',lambda z:z['missing'].__setitem__(0,True))]:
        bad={k:v.copy() for k,v in a.items()}
        change(bad)
        try:
            prepare(bad)
        except ValueError as e:
            out.append(dict(test=name_,passed=1,detail=str(e),sent=0))
        else:
            raise AssertionError(name_)
    packet=prepare(a)
    # No read of ground truth during replay.
    calc,log=replay(dry.load(),packet,method='F3',speed=35,cycle=True)
    with np.load(R/'Logs'/(name+'_expected.npz'),allow_pickle=False) as z:
        maximum=max(np.max(abs(calc[k]-z[k])) for k in calc)
    assert len(log)==1800 and maximum<2e-5 and all(r['sent']==0 for r in log)
    out.append(dict(test='F3 36s simulated stream + synthetic times',passed=1,detail=str(maximum),sent=0))
    lost={k:v.copy() for k,v in a.items()}
    lost['missing'][20:22]=True
    for k in ('joint_ns','q','dq'):
        lost[k][20:22]=lost[k][19]
    _,log=replay(dry.load(),prepare(lost),method='F3',speed=35,cycle=True)
    assert len(log)==22 and [r['state'] for r in log[-2:]]==['MISSING','FAULT']
    out.append(dict(test='two lost packets',passed=1,detail='MISSING then FAULT',sent=0))
    save(R/'Checks'/'Timestamp_Tests.csv',out)
    print(len(out),'checks passed. Max error',maximum)
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    opt=parser.add_mutually_exclusive_group(required=True)
    opt.add_argument('--input',type=Path)
    opt.add_argument('--self-test',action='store_true')
    parser.add_argument('--method',choices=['D2','F3'],default='F3')
    parser.add_argument('--speed',type=int,choices=[20,35,40],default=35)
    parser.add_argument('--lead',type=int,choices=[0,1],default=0)
    parser.add_argument('--cycle',action='store_true')
    parser.add_argument('--stand',action='store_true')
    args=parser.parse_args()
    if args.self_test:
        selftest()
    else:
        out=R/'Checks'/('recording_'+args.input.stem+'.csv')
        if out.exists():
            raise FileExistsError(out)
        with np.load(args.input,allow_pickle=False) as z:
            a=dict(z)
        stream=prepare(a)
        result,log=replay(dry.load(),stream,method=args.method,speed=args.speed,
                     lead=args.lead,cycle=args.cycle,stand=args.stand)
        for i,r in enumerate(log):
            r.update(t_ns=int(a['t_ns'][i]),imu_ns=int(a['imu_ns'][i,-1]),
                     joint_ns=int(a['joint_ns'][i]),missing=int(a['missing'][i]),
                     forward_mm=-1000*result['com'][i,1],delta_z_mm=1000*result['com'][i,2],
                     roll_deg=np.rad2deg(result['att'][i,0]),pitch_deg=np.rad2deg(result['att'][i,1]),
                     method=args.method,speed_cm_s=0 if args.stand else args.speed,lead=args.lead,cycle=int(args.cycle))
        assert all(r['sent']==0 for r in log)
        save(out,log)
        print('read-only replay',len(log),'ticks, end state',log[-1]['state'],out)
