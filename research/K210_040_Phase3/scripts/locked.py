"""Final frozen XC operating profile. No training or selection on this set."""
from evaluate import *
p=np.array([json.loads((F/'margin_B.json').read_text())['parameters'][k] for k in KEYS])
reset=json.loads((F/'restart_margin.json').read_text())
co.savejson(F/'recommended.json',dict(motor='XC430-W240-T x 2 Hip Pitch',base=dict(zip(KEYS,p)),scale_0ms=1.01,scale_2ms=1.025,
    restart=reset,restart_phase_rad=[0.,-np.pi],location='10 Hz, one packet delay, 0.010 m sigma',voltage=11.024))
cases.update(lag2=(0,11.024,1,0,0),long2=(0,11.024,1,0,0),v108=(0,10.8,1,0,0),v105=(0,10.5,1,0,0),grip2=(1,11.024,1,0,0),slip2=(2,11.024,1,0,0),p2=(0,11.024,1,0,2),p4=(0,11.024,1,0,4))
out=[]
for keys,ss,seconds in [(['normal','lag2'],[32101,32107,32113,32117,32119],20),(['lag4','lag8','lag28','grip2','slip2','p2','p4','v108','v105','mix'],[32131,32137],12),(['long2'],[32141],120)]:
    tasks=group(keys,ss)
    for j in range(0,len(tasks),18):
        bb=tasks[j:j+18]
        pp=np.tile(p,(len(bb),1))
        pp[:,0]*=np.array([1.01 if k=='normal' else 1.025 for m,s,l,k in bb])
        save={i:f'locked_{k}' for i,(m,s,l,k) in enumerate(bb) if m==0 and s==ss[0] and l==0}
        rr=sim('B',pp,bb,seconds,save,trace=seconds<=20,loc=['slow']*len(bb))
        out.extend(dict(seconds=seconds,**r) for r in rr)
    print(keys[0],len(out),sum(r['goal'] for r in out))
    co.write(D/'locked.csv',out)
