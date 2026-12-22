"""Offline, no vendor software. Use Python 3.11+ in a copy under 08_Dynamics_Integration. Reads evidence only."""
import csv,json,collections,hashlib
from pathlib import Path as P
root=P(__file__).resolve().parent.parent
R=root/'06_Research_Index/Evidence'
w=R/'B1';q=w/'Verification';e=q/'Electrical';m=q/'Mass';i=q/'Inventor';out=P(__file__).resolve().parent/'B1_Checks'
out.mkdir(exist_ok=True)
def txt(x):return x.read_text('utf-8-sig')
def rows(x):return list(csv.DictReader(s for s in txt(x).splitlines() if not s.startswith('#')))
def js(x):return json.loads(txt(x))
def save(name,h,x):
 with (out/name).open('w',newline='',encoding='utf-8-sig') as f:
  a=csv.writer(f);a.writerow(h.split('|'));a.writerows(x)
a=js(m/'mass_summary.json');net=js(e/'networks.json');seg=rows(m/'cable_mass_by_segment_link.csv');eq=rows(e/'voltage_by_case.csv')
rr=rows(w/'Handoff/Cable_Route_Schedule.csv');lk=rows(m/'link_mass_com_inertia.csv');reg=rows(w/'Handoff/Electrical_Recalculation.csv')
assert len(rows(e/'validation_vs_6C.csv'))==10 and all(t['result']=='PASS' for t in rows(e/'validation_vs_6C.csv'))
parts=rows(R/'M3/Part_To_Link_Mapping.csv');parts=[t for t in parts if t['category']=='cables']
routes={x['electrical_segment']:x['route'] for x in rr if x['variant']=='H0' and x['electrical_segment'] in [s['segment'] for s in net['H0']]}
assert len(routes)==17
vol=[];ma=[];pair=[];dyn=[];cs=[];hlink=[]
for z in ['H0','H1','H2']:
 for case in ['low','combined']:
  traces=[t for t in eq if t['network']==z and t['case']==case];assert len(traces)==8
  t=min(traces,key=lambda t:float(t['knee_min_V']))
  s=min([r for r in traces if r['trace']!='cycle_align'],key=lambda r:float(r['knee_min_V']))
  straight=next(r for r in traces if r['trace']=='std_align')
  ref=next(r for r in reg if r['network']==z and r['case']==case and r['record']=='case_summary')
  assert float(t['knee_min_V'])==float(ref['knee_min_V_all_traces']) and float(s['knee_min_V'])==float(ref['knee_min_V_excl_failure_record'])
  vol.append([z,case,straight['knee_min_V'],s['knee_min_V'],s['trace'],round(float(s['knee_min_V'])-10,3),t['knee_min_V'],t['trace'],round(float(t['knee_min_V'])-10,3)])
 elec=0;allocated=0
 for seg0 in net[z]:
  k=seg0['segment'];est=seg0['mm']*seg0['g_m']/1000+seg0['fixed_g'];elec+=est
  v=sum(float(t['cable_mass_g']) for t in seg if t['variant']==z and t['segment']==k);allocated+=v
  group=[x for x in rr if x['variant']==z and x['electrical_segment']==k]
  pair.append([z,k,' '.join(t['route'] for t in group),round(seg0['mm'],3),seg0['g_m'],seg0['fixed_g'],round(est,5),round(v,5),round(v-est,5)])
 new=sum(float(x['nominal_g']) for x in rows(m/'new_parts.csv') if x['variant']==z)
 bas=sum(t['mm']*t['g_m']/1000+t['fixed_g'] for t in net['H0'])
 ma.append([z,round(elec,5),round(allocated,5),round(allocated-elec,5),round(new,3),round(elec+new-bas,5),a[z]['total_delta_vs_H0_g'],a[z]['harness_total_est_g'],a[z]['leg_moving_delta_g']])
 for row in lk:
  if row['variant']!=z:continue
  L=row['link'];x=sum(float(t['nominal_g']) for t in parts if t['link']==L)
  b=sum(float(t['cable_mass_g']) for t in seg if t['variant']=='H0' and t['link']==L)
  c=sum(float(t['cable_mass_g']) for t in seg if t['variant']==z and t['link']==L)
  hlink.append([z,L,row['base_5A8_mass_g'],row['delta_mass_g'],row['mass_g'],round(b,4),round(c,4),round(x,4),'미적용'])
 if z!='H2':
  allrows=rows(q/'Dynamic'/z/'summary_by_route.csv')
  assert sum(int(n) for n in {t['set']:t['frames'] for t in allrows}.values())==15205
  for name in dict.fromkeys(t['set'] for t in allrows):
   entries=[t for t in allrows if t['set']==name and t['min_clear_mm']]
   if not entries:continue
   t=min(entries,key=lambda t:float(t['min_clear_mm']))
   dyn.append([z]+[t[k] for k in ['set','cls','frames','route','min_clear_mm','frame','part','contact_frames','pinch_frames']])
 for source in ['reservation','neutral']:
  filename=i/(source+'_interference_'+z+'.json')
  if not filename.exists():continue
  for x in js(filename)['neutral']['rows']:
   cs.append([z,source,x['item'],x['other'],x['cls'],x['mm3'],x['at']])
save('Knee_V.csv','variant|case|std_align_V|min_excluding_failure_V|worst_excl|margin_excl_V|min_all_V|worst_all|margin_all_V',vol)
save('Mass_Closure.csv','variant|network_g|distributed_g|residual_g|new_parts_g|delta_if_cut_only_incl_parts_g|reported_delta_g|reported_harness_g|reported_moving_delta_g',ma)
save('Segment_Closure.csv','variant|segment|route_members|cut_mm|g_m|fixed_g|expected_g|distributed_g|excess_g',pair)
save('Link_Bridge.csv','variant|link|base_5A8_g|reported_delta_g|reported_g|H0_DXL_g|variant_DXL_g|M3_all_cable_g|M3',hlink)
save('Dynamic_Worst.csv','variant|set|cls|frames|route|min_clear_mm|frame|part|contact_frames|pinch_frames',dyn)
save('Neutral_Contacts.csv','variant|mode|item|other|class|mm3|location',cs)
group=[]
for seg0,r in routes.items():
 sub=[x for x in parts if x['part']=='cable_'+r or x['part'].startswith('cable_'+r+'_')]
 assert sub
 info=next(x for x in pair if x[0]=='H0' and x[1]==seg0)
 group.append([seg0,r,len(sub),round(sum(float(x['nominal_g']) for x in sub),5),info[6],info[7],' '.join(sorted(set(x['link'] for x in sub))),' '.join(sorted(set(x['link'] for x in seg if x['variant']=='H0' and x['segment']==seg0))),' '.join(x['part'] for x in sub)])
save('H0_M3_Overlap.csv','segment|route|M3_n|M3_g|wire_plug_g|H0_allocated_g|M3_links|H0_links|M3_parts',group)
print('M3 same route mass g',sum(r[3] for r in group),'rows',sum(r[2] for r in group))
print(ma,vol)
print([x for x in pair if x[0]=='H2' and x[1] in ['L35','knee_L','knee_R','W2']])
