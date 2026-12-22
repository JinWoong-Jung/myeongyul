"""Evaluation only: peak timing, first sustained support, physically matched sensitivity pairs."""
from results import *
def run():
 rr=read(root/'Experiment_Register.csv');diag=[];events=[];matches=[]
 for x in rr:
  if x['cohort'] not in ('main','oracle'):continue
  with np.load(root/x['trace']) as z:
   y=z['com'][:,0]*1000;u=z['est'][:,0]*1000
   k=int(np.argmax(abs(y)));lat=max(abs(y));above=np.flatnonzero(abs(y)>100)
   gr=z['grf']>.05*9.81*f(x,'kg')
   left=gr[:,0]&~gr[:,1];right=gr[:,1]&~gr[:,0]
   def first(mask):
    if len(mask)<3:return 99999
    a=np.flatnonzero(np.convolve(mask.astype(float),np.ones(3),mode='valid')==3)
    return a[0] if len(a) else 99999
   l,r=first(left),first(right)
   support='L' if l<r else 'R' if l>r else 'unknown'
   diag.append(dict(id=x['id'],model=x['model'],method=x['method'],scenario=x['scenario'],target=x['requested'],lead=x['lead'],first_support=support,
    first_stance_s=.02*(min(l,r)+1) if l!=r else '',passed=x['passed'],complete=x['complete'],peak_s=.018+k*.02,peak_x_mm=y[k],estimate_at_peak_mm=u[k],error_at_peak_mm=u[k]-y[k],
    first_over_s=.018+above[0]*.02 if len(above)else '',n_above=len(above),max_discrepancy_mm=abs(lat-f(x,'lat_max')*1000)))
   if x['model']=='M3' and x['scenario']=='cycle':
    for j,start in enumerate([0,500,1000,1500]):
     s=slice(start,start+300)
     if len(y[s])<300:continue
     events.append(dict(id=x['id'],method=x['method'],target=x['requested'],window=j,start_s=start*.02,v_ms=x['v'+str(j)],heading_deg=x['dir'+str(j)],sat_pct=x['sat'+str(j)],
       max_lat_mm=max(abs(y[s])),tilt_peak_deg=max(z['tilt'][s]),max_error_mm=max(abs((u-y)[s])),rmse_mm=np.sqrt(np.mean((u-y)[s]**2))))
  if x['method']=='F3'and x['model']=='M3' and x['requested']=='0.4':
   ax=next(y for y in rr if y['method']=='A_x'and y['cohort']=='oracle' and all(x[k]==y[k]for k in ['scenario','model','seed','lead','requested']))
   matches.append(dict(case=x['id'],oracle=ax['id'],gain=int(ax['passed'])-int(x['passed']),lat_mm=f(x,'lat_max')*1000,lat_Ax_mm=f(ax,'lat_max')*1000,
       avg_speed=f(x,'actual'),avg_speed_Ax=f(ax,'actual'),trial_batch=x['batch'],ax_batch=ax['batch']))
 write('Checks/First_Support_and_Peaks.csv',diag);write('Checks/Restart_Windows.csv',events);write('Checks/M3_oracle_pairs.csv',matches)
 report=[]
 for (tag,sc,v,foot),subset in group([x for x in diag if x['method']=='F3'],['model','scenario','target','first_support']).items():
  report.append(dict(model=tag,scenario=sc,target=v,first_support=foot,n=len(subset),passed=sum(int(r['passed'])for r in subset),
   mean_max_x_mm=np.mean([abs(r['peak_x_mm']) for r in subset]),n_phase0=sum(r['lead']=='0'for r in subset),n_phase1=sum(r['lead']=='1'for r in subset)))
 write('Checks/By_Measured_Support.csv',report)
 print('first support',Counter((r['lead'],r['first_support']) for r in diag if r['model']=='M3'and r['method']=='F3'))
 print('all',Counter((r['lead'],r['first_support']) for r in diag if r['method']=='F3'))
 for scen in ['std','cycle']:
  m=[r for r in diag if r['method']=='F3' and r['scenario']==scen and r['model']=='M3' and r['target']=='0.4']
  print(scen,[(round(x['first_over_s'],2),round(x['peak_x_mm'],2),round(x['error_at_peak_mm'],2))for x in m if x['passed']=='0'])
  print('mean peak',np.mean([abs(x['peak_x_mm']) for x in m]))
 print('max diff',max(x['max_discrepancy_mm']for x in diag))
 # Distinguish trace-level mean failure and conclusion about nominal settings.
 print('cumulative',[(k,round(float(max(x['max_lat_mm']for x in events if x['window']==k and x['method']=='F3' and x['target']=='0.4')),2))for k in range(4)])
 print('all events',[(x['requested'],x['restarts_ok'],x['stop_windows_ok'])for x in read(root/'Walking_Comparison.csv') if x['model']=='M3' and x['scenario']=='cycle'])
 weights=[]
 for tr in ['N2_W','M3','M2','M5_pair','M5_access']:
  for scen in ['std','cycle']:
   for v in ['0.2','0.35','0.4']:
    items=[r for r in rr if r['cohort']=='main' and r['model']==tr and r['scenario']==scen and r['requested']==v]
    for name in load_contract():
     weights.append(dict(model=tr,scenario=scen,target=v,axis=name,n=len(items),peak_abs_Nm=max(f(r,'peakNm_'+name)for r in items),
       max_rad_s=max(f(r,'peakRadS_'+name)for r in items),mean_sat_pct=avg(f(r,'sat_pct_'+name)for r in items),worst_sat_pct=max(f(r,'sat_pct_'+name)for r in items)))
 write('Checks/Axis_Exposure.csv',weights)
def load_contract():return json.loads((root/'Checks/Actor_Contract.json').read_text())['ordered_names']
if __name__=='__main__':run()
