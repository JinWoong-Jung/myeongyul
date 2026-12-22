"""Round-trip without an additional walking trial or writes to an archived model."""
from common import *
import inventor,export_config,runtime,tempfile
from kinematics import Body
from experiment import Trial
from logging_io import save
def test():
    oldM=M;oldF=F
    baseline=model('N2_W')
    with tempfile.TemporaryDirectory(dir=C) as tmp:
        import shutil
        folder=Path(tmp)
        shutil.copytree(M/'meshes',folder/'meshes')
        shutil.copy2(M/'N2_W.xml',folder/'N2_W.xml')
        import experiment
        inventor.M=inventor.F=runtime.M=export_config.F=export_config.M=experiment.M=experiment.F=folder
        try:
            spec=load(F/'N2_W.json')
            js(folder/'roundtrip.json',spec)
            m=inventor.make(folder/'roundtrip.json','N2_COPY')
            out=[]
            for k in ['body_mass','body_ipos','body_inertia','jnt_axis','jnt_pos','body_pos','site_pos']:
                err=float(np.max(abs(getattr(m,k)-getattr(baseline,k))))
                assert err<1e-11
                out.append(dict(check=k,max_abs_error=err))
            spec['links'][2]['mass_kg']+=.001
            spec['links'][2]['com_m'][0]+=.0002
            spec['imu_xyz_m'][0]+=.0001
            spec['motors']={'l_knee':{'torque_scale':.95,'speed_scale':.98}}
            js(folder/'test.json',spec)
            v=inventor.make(folder/'test.json','N2_CHANGE')
            trial=Trial('check','nominal',['F3'],[('N2_CHANGE',10,0,'std')],1)
            e=trial.engine('B',[('N2_CHANGE','std')],[0])
            for key,actual,expected in [('head_mass_kg',v.body_mass.sum()-m.body_mass.sum(),.001),
                 ('imu_x_m',v.site('imu').pos[0]-m.site('imu').pos[0],.0001),
                 ('head_COM_x_m',v.body('head').ipos[0]-m.body('head').ipos[0],.0002),
                 ('left_knee_hold',e.hold[4]/db['Bhold'][4],.95),('left_knee_rpm',e.free[4]/db['Bfree'][4],.98)]:
                assert abs(actual-expected)<1e-10
                out.append(dict(check=key,actual=actual,expected=expected,max_abs_error=abs(actual-expected)))
            save(C/'Config_Roundtrip.csv',out);print('OK',len(out))
        finally:
            inventor.M=runtime.M=export_config.M=experiment.M=oldM
            inventor.F=export_config.F=experiment.F=oldF
if __name__=='__main__':test()
