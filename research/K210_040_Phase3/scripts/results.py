from pathlib import Path
import pandas as pd,numpy as np,json,os,hashlib
R=Path(__file__).resolve().parents[1];D=R/'data';O=R/'tables';O.mkdir(exist_ok=True)
def read(key):return pd.read_csv(D/(key+'.csv'))
def put(df,name):df.to_csv(O/(name+'.csv'),index=False,float_format='%.8g',encoding='utf-8-sig')
def summarize(raw,keys):
    info=[]
    for key,group in raw.groupby(keys,sort=False):
        t=group[group.complete==1]
        row=dict(zip(keys,key))
        row.update(n=len(group),finish=len(t),geometry=int(group.geom.sum()),safety=int(group.safety.sum()),route=int(group.route.sum()),goal=int(group.goal.sum()),
            band_route=int(((t.route==1)&(t.speed.between(.39,.41))).sum()),at400=int(((t.route==1)&(t.speed>=.4)).sum()),
            v_sd=t.speed.std(),v_min=t.speed.min(),v_max=t.speed.max(),max_impact=t.impact.max(),max_whole=t.whole_p95.max(),max_start=t.start_peak.max(),max_lateral=t.lat_max.max(),worst_sat=t.max_sat.max(),
            min_gap=t.gap_mm.min(),n_interference=((group.gap_mm<-.05)|(group.hit_N>.1)).sum())
        if 'peak_A' in t:row.update(worst_A=t.peak_A.max(),worst_leg=t.leg_A.max())
        for col in 'speed impact whole_p95 start_peak hp ap knee hr max_sat lat_max tilt_deg tilt_max stride_m amps power heat rms_deg hip_rms_deg ankle_rms_deg hip_req_Nm hip_out_Nm hip_short_Nm ankle_req_Nm ankle_out_Nm ankle_short_Nm slowest_3s'.split():
            if col in t:row[col]=t[col].mean()
        if t.stop_speed.notna().any():
            row.update(stop_max=t.stop_speed.max(),stop_drift_max=t.stop_drift.max(),restart=t.restart_speed.mean(),stop_ok=int(((t.route==1)&(t.stop_speed<=.025)&(t.stop_drift<=.03)&t.restart_speed.between(.39,.41)).sum()))
        info.append(row)
    return pd.DataFrame(info)
if __name__=='__main__':
    t=pd.concat([read(f'{s}_{c}').assign(stage='main' if s!='confirm' else 'confirm') for s in ['test','extra','confirm'] for c in ('BC' if s=='confirm' else 'ABC')],ignore_index=True)
    assert t.trial.is_unique
    z=summarize(t,['stage','code','mode','scenario']);put(z,'performance')
    put(summarize(t[t.scenario=='normal'],['stage','code','mode','mass']),'mass')
    put(summarize(pd.concat([read('probe_'+c) for c in 'ABC']),['code','probe']),'probes')
    put(summarize(read('feasibility'),['mode','position','scenario']),'location')
    put(summarize(read('final_test'),['option','scenario']),'final')
    put(summarize(pd.concat([read('transition_test_'+m).assign(mode=m) for m in ['speed','robust']]),['mode','option']),'restart')
    p=[]
    for c in 'ABC':
        for mode in ['robust','speed','margin']:
            if c=='A' and mode=='margin':continue
            path=(('margin_B' if c=='B' else 'margin') if mode=='margin' else c)
            g=json.loads((R/'configs'/(path+'.json')).read_text())
            if mode!='margin':g=g[mode]
            p.append(dict(code=c,mode=mode,**g['parameters']))
    put(pd.DataFrame(p),'parameters')
    log=[];fails=[]
    for f in sorted(D.glob('*.csv')):
        if f.stem.startswith('rank') or f.stem=='replay':continue
        df=read(f.stem)
        complete=df.complete==1
        assert (df.safety==((complete)&(df.geom==1)&(df.impact<=1.8)&(df.whole_p95<=1.8)&(df.landings>=df.get('seconds',df.duration)))).all()
        assert (df.route==((df.safety==1)&(df.lat_max<=.10)&(df.tilt_deg<=12)&(df.tilt_max<=20))).all()
        assert (df.goal==((df.route==1)&(df.max_sat<=20)&df.speed.between(.39,.41))).all()
        log.append(dict(file=f.name,trials=len(df),early=len(df)-int(complete.sum()),seeds=' '.join(map(str,sorted(df.seed.unique())))))
        if not f.stem.startswith(('test','extra','confirm','transition_test','feasibility','final_test','locked','derate')):continue
        for idx,r in df.iterrows():
            reasons=[]
            if not r.complete:reasons.append('termination')
            if not r.geom:reasons.append('geometry')
            if r.complete:
                if not r.safety and r.geom:reasons.append('landing')
                if r.lat_max>.1:reasons.append('lateral')
                if r.tilt_deg>12 or r.tilt_max>20:reasons.append('tilt')
                if not .39<=r.speed<=.41:reasons.append('speed')
                if r.max_sat>20 and r.scenario!='cycle':reasons.append('saturation')
                if r.scenario=='cycle' and (r.stop_speed>.025 or r.stop_drift>.03 or not .39<=r.restart_speed<=.41):reasons.append('stop/restart')
            if reasons:fails.append(dict(source=f.name,line=idx+2,code=r.code,mode=r.get('mode',r.get('option','')),scenario=r.scenario,mass=r.mass,seed=r.seed,lead=r.lead,duration=r.duration,reasons='|'.join(reasons)))
    put(summarize(read('locked'),['scenario']),'locked')
    a=read('derate')
    y=summarize(a,['scenario','factor'])
    y['derated_pass']=[int(((a.scenario==r.scenario)&(a.factor==r.factor)&(a.route==1)&(a.reserve==1)).sum()) for r in y.itertuples()]
    put(y,'derated')
    for name in ['aligned','repeated','both']:
        a=pd.read_csv(O/(name+'_trials.csv'))
        if name=='aligned':
            put(pd.DataFrame([dict(alias=k,retained=k[:-1]+'0') for k in a[a.lead==1].trial]),'duplicates')
            a=a[a.lead==0]
        log.append(dict(file=name+'_trials.csv',trials=len(a),early=int((1-a.complete).sum()),seeds=' '.join(map(str,sorted(a.seed.unique())))))
        for i,r in a[a.all_segments==0].iterrows():
            fails.append(dict(source=name+'_trials.csv',line=i+2,code='B',mode=name,scenario=r.env,mass=r.mass,seed=r.seed,lead=r.lead,duration=r.duration,reasons='termination' if not r.complete else 'segment criteria'))
    put(pd.DataFrame(log),'counts');put(pd.DataFrame(fails),'failures')
    print('n,early',pd.DataFrame(log)[['trials','early']].sum().to_dict())
    print(z[(z.scenario=='normal')|(z.code=='B')][['code','mode','scenario','n','finish','safety','route','band_route','goal','speed','v_sd','impact','max_whole','max_sat','max_lateral','stop_ok']].round(4).to_string(index=False))
    print(pd.read_csv(O/'final.csv')[['option','scenario','n','finish','route','goal','speed','impact','max_sat','max_lateral','stop_ok']].round(4).to_string(index=False))
