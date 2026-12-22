from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(__file__).resolve().parents[1];D=R/'data'
def read(name):return pd.concat([pd.read_csv(D/f'{name}_{c}.csv') for c in 'ABCD'],ignore_index=True)
def put(df,n):
    df.to_csv(D/(n+'.csv'),index=False,encoding='utf-8-sig',float_format='%.7g')
def aggregate(df,keys):
    out=[]
    for k,t in df.groupby(keys,sort=False):
        v=t[t.complete==1]
        info=dict(zip(keys,k))
        info.update(n=len(t),complete_n=len(v),geom_n=t.geom.sum(),safe_n=t.safe.sum(),band_n=t.pass040.sum(),
            at040_n=((t.safe==1)&(t.speed>=.4)).sum(),near_n=((t.safe==1)&(abs(t.speed-.4)<=.01)).sum(),
            speed_sd=v.speed.std(),v_min=v.speed.min(),v_max=v.speed.max(),impact_max=v.impact.max(),gap_min=v.gap_mm.min())
        for col in 'speed impact tilt_deg lat_m max_lat_m hp ap knee hr max_sat stride_m com_z_mm pelvis_z_mm com_x_mm down20 knee_deg width_mm forward_mm com_down20 double_pct air_pct foot_sep_p05_mm track_rms_deg bus13_mean_A mean13_W heat13_A2 kg full_speed'.split():
            if col in t:info[col]=v[col].mean()
        if 'max_lat_m' in t:
            info.update(interference_n=t.interference_s.notna().sum(),worst_lateral_m=v.max_lat_m.max(),max_A=v.bus13_peak_A.max(),max_leg_A=v.peak_leg_A.max(),max_streak_ms=v.leg_above_2p5_ms.max(),within10cm_n=((v.max_lat_m<=.1)&(v.pass040==1)).sum())
        out.append(info)
    return pd.DataFrame(out)
if __name__=='__main__':
    opts=pd.read_csv(R.parent/'K210_040_Phase1/motor_options.csv')
    pars=[]
    for c in 'ABCD':
        f=json.loads((R/'configs'/f'{c}.json').read_text())
        pars.append(dict(code=c,choice=f['choice'],pack=f['pack'],**f['parameters']))
        for group,n in [('search',400),('refine',400),('validation',72),('ablation',66),('test',60)]:
            df=pd.read_csv(D/f'{group}_{c}.csv')
            assert len(df)==n and (df.code==c).all()
            allowed={'search':f['train_seeds'],'refine':f['train_seeds'],'validation':[f['validation_seed']],'ablation':[241081],'test':f['test_seeds']}[group]
            assert set(df.seed)==set(allowed)
            if group=='test':
                assert df.groupby(['mass','seed','lead']).size().eq(2).all() and len(df.trial.unique())==60
                assert not set(f['test_seeds'])&set(f['train_seeds']+[f['validation_seed'],241081])
    p=pd.DataFrame(pars).merge(opts[['pack','delta_KRW','all15_motor_KRW','with_fittings_delta_g']])
    put(p,'selected')
    t=read('test');v=t[t.complete==1];a=read('ablation')
    assert (t.geom==t.safe_geometry).all() and np.allclose(v.weight_check,1,atol=.015) and t.tx_error_Nm.max()<1e-4
    assert (((t.complete==1)&(t.geom==1)&(t.impact<=1.8)&(t.landings>=20)&t.speed.between(.36,.44))==t.pass040).all()
    s=aggregate(t,['code','mode']).merge(p[['code','delta_KRW','all15_motor_KRW','with_fittings_delta_g']])
    put(s,'summary');put(aggregate(t,['code','mode','mass']),'mass_summary')
    ab=aggregate(a,['code','change']);put(ab,'sensitivity')
    val=aggregate(read('validation'),['code','choice']);put(val,'shortlist')
    fail=t[t.pass040==0].copy()
    def why(r):
        if not r.complete:return 'early termination'
        return ' + '.join([l for b,l in [(not r.geom,'geometry'),(r.impact>1.8,'impact'),(not .36<=r.speed<=.44,'speed'),(r.landings<20,'events')] if b])
    fail['reason']=fail.apply(why,axis=1);put(fail[['trial','reason','duration','interference_s','gap_mm','hit_N','rom_deg','speed','impact']],'failures')
    for name,keys in [('phase',['joint','bin']),('joints',['joint','motor'])]:
        raw=read(name)
        if name=='joints':assert len(raw)==13*240
        tab=raw.merge(v[['trial','code','mode']]).groupby(['code','mode']+keys).mean(numeric_only=True).reset_index()
        put(tab,name+'_means')
    events=read('events').merge(v[['trial','code','mode']])
    check=events.groupby('trial').impact.quantile(.95)
    assert np.allclose(check,v.set_index('trial').loc[check.index,'impact'],atol=1e-5)
    corr=[]
    for (c,m),g in events.groupby(['code','mode']):
        for k in ['down20','com_down20','knee_deg','width_mm','forward_mm','knee_vel','ankle_deg']:
            corr.append(dict(code=c,mode=m,variable=k,n=len(g),r=g.impact.corr(g[k]),low_half=g[g.impact<=g.impact.median()][k].mean(),top_decile=g[g.impact>=g.impact.quantile(.90)][k].mean()))
    put(pd.DataFrame(corr),'landing_associations')
    print(s.T.round(4).to_string())
    print(ab[['code','change','complete_n','geom_n','safe_n','band_n','speed','impact_max','max_sat','lat_m']].round(3).to_string(index=False))
    print('check',v.weight_check.min(),v.weight_check.max(),'tx',t.tx_error_Nm.max(),'events',len(events))
    print(t[t.interference_s.notna()].groupby(['code','mode'])[['first_double','first_sep_mm','first_fore_mm','interference_s','first_phase_deg']].mean())
    print('params',p.iloc[:,:8].round(4).to_string(index=False))
