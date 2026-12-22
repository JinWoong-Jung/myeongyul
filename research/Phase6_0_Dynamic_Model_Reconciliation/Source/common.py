from pathlib import Path
import sys,os
S=Path(__file__).resolve().parent
sys.path.insert(0,str(S/'legacy'))
from walk324 import *
S=Path(__file__).resolve().parent
L=R/'Logs'
F=R/'Configs'
def summary(rows_):
 for x in rows_:
    print(x['method'],x['model'],x['scenario'],x['requested'],x['lead'],x['passed'],x['duration'],round(x['actual'],4),round(x['lat_max']*1000,1),round(x.get('rmse_mm',float('nan')),1),x.get('reason',''))
def extra(row,f,k):
 start=150 if len(f)>155 else 0
 for j,key in enumerate(names): row['sat_pct_'+key]=100*float(f[start:,13+j].mean())
 row['max_roll_pitch_combined_deg']=float(k[:,0].max())
 row['target_speed_error']=row['actual']-row['requested']
 if row['scenario']=='cycle':
    stops=[row[f'stop{i}'] for i in range(3)]
    row['n_stop_windows']=sum(int(np.isfinite(v)) for v in stops)
    row['n_stop_ok']=sum(int(v<=.03) for v in stops)
    row['n_restart_windows']=sum(int(np.isfinite(row[f'v{i}'])) for i in range(1,4))
    row['n_restart_ok']=sum(int(abs(row[f'v{i}']-row['requested'])<=.02 and abs(row[f'dir{i}'])<=5 and row[f'sat{i}']<=20) for i in range(1,4))
def why(e,i,read):
 if -read.gravity[i,2]<np.cos(np.pi/6):return 'tilt>30deg'
 if read.base_height[i]<db['start'][2]-.08:return 'base_drop>80mm'
 if not np.isfinite(e.states[i]).all():return 'nonfinite'
 return 'speed_limit'
def caseid(row):
 return '_'.join(str(row[k]) for k in ['section','method','model','scenario','stress','seed','lead'])+'_'+str(round(row['requested']*100))
