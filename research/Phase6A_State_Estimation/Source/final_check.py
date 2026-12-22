"""Release cross-checks. Verification mode is read-only and needs only Python 3.12."""
from pathlib import Path
from collections import Counter, defaultdict
import argparse, csv, hashlib, json, math, re, statistics
from logging_io import save
R=Path(__file__).resolve().parents[1]
C=R/'Checks'
manifest=C/'Package_SHA256.csv'
receipt=C/'Package_Checks.csv'

def rows(filename):
    with (R/filename).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def check_manifest():
    records=rows(manifest)
    if len(records)<1000:
        raise ValueError('incomplete manifest')
    for row in records:
        path=(R/row['file']).resolve()
        if not path.is_relative_to(R) or path.stat().st_size!=int(row['bytes']) or sha(path)!=row['sha256']:
            raise ValueError(row['file'])
    print('verified',len(records),'files')
def main(make):
    output=[]
    def test(key,ok,extra):
        if not ok:
            raise ValueError((key,extra))
        output.append(dict(test=key,passed=1,detail=extra))
    docs=['README','Design_Decision_Brief','State_Estimation_Report','SimToReal_Interface','Hardware_Validation_Plan','Phase6B_Handoff']
    test('reports', all((R/(stem+'.md')).stat().st_size>1000 for stem in docs),len(docs))
    failures=[]
    count=outer=0
    for md in R.rglob('*.md'):
        note=md.read_text(encoding='utf-8-sig')
        if '\ufffd' in note or note.count('```')%2:
            failures.append(md.name)
        for url in re.findall(r'\]\(([^)]+)\)',note):
            if url.startswith(('https://','http://','#')):
                continue
            target=(md.parent/url.split('#')[0]).resolve()
            if not target.is_relative_to(R):
                outer+=1
                if not (R.parent/'Phase3C234_Integrated_System_Engineering').is_dir():
                    continue
            count+=1
            if not target.exists() and not(make and target in [manifest,receipt]):
                failures.append((str(md),url))
    test('local references',not failures,failures or f'{count} links checked, {outer} sibling references listed')
    for p in (R/'Source').rglob('*.py'):
        compile(p.read_text(encoding='utf-8-sig'),str(p),'exec')
    test('python compilation',True,len(list((R/'Source').rglob('*.py'))))
    for path in (R/'Configs').glob('*.json'):
        json.loads(path.read_text(encoding='utf-8-sig'))
    audit=rows('Privileged_Information_Audit.csv')
    test('provenance',len(audit)==75 and all((R/x['evidence']).exists() for x in audit)
         and set(x['grade'] for x in audit)==set('ABCD') and sorted(int(x['actor_index']) for x in audit if x['actor_index'])==list(range(52)),len(audit))
    test('sensors',len(rows('Sensor_Requirements.csv'))==8,8)
    test('hardware identifiers',len(rows('Configs/joint_map.csv'))==15 and all(x[k]=='TBD' for x in rows('Configs/joint_map.csv') for k in ('hardware_id','zero','sign')),15)
    reg=rows('Experiment_Register.csv')
    cnt=Counter(r['section'] for r in reg)
    test('design',len(reg)==len({r['id'] for r in reg})==808 and cnt==dict(archive=6,legacy=96,screen=72,clean=12,tune=70,test=264,confirm=160,robust=104,transition=24),dict(cnt))
    test('traces',len({r['trace'] for r in reg})==808 and all((R/r['trace']).stat().st_size>0 for r in reg),808)
    test('sensor pairs',all((R/r['sensor_npz']).is_file() and (R/'Logs'/(r['id']+'_expected.npz')).is_file() for r in reg if r['sensor_npz']),sum(bool(r['sensor_npz']) for r in reg))
    truth=Counter(r['truth_input'] for r in reg)
    test('truth and tx',truth=={'none':608,'COM_x_50Hz':98,'quat+guard':74,'COM+quat+guard':28} and all(r['transmitted']=='0' and r['scoring_truth']=='1' for r in reg),dict(truth))
    outcomes=Counter(r['reason'] for r in reg)
    test('outcomes',outcomes=={'finished':640,'tilt>30deg':155,'confidence_stop':13},dict(outcomes))
    failed={r['id'] for r in rows('Checks/Failed_Trials.csv')}
    test('every failed trial registered',len(failed)==345 and failed=={r['id'] for r in reg if r['passed']=='0'},len(failed))
    test('transition IDs',{r['id'] for r in rows('Transition_Probe.csv')}=={r['id'] for r in reg if r['criterion']=='transition_probe'},24)
    core=[x for x in reg if x['section']!='transition']
    val=[x for x in core if x['model']=='N2_W' and x['section'] in ('test','confirm') and x['method'] in ('D2','B2','A_x','F3')]
    for path,inp,cols in [('Method_Comparison.csv',core,'section model scenario stress requested method truth_input'),
                          ('Checks/Combined_W.csv',val,'scenario requested method truth_input')]:
        groups=defaultdict(list)
        def key(x):
            return tuple(x[k] for k in cols.split())
        for x in inp:
            groups[key(x)].append(x)
        got=rows(path)
        assert len(got)==len(groups)
        for g in got:
            bag=groups[key(g)]
            assert int(g['n'])==len(bag)
            for k,l in [('passed','passed'),('strict','strict_band'),('finished','complete'),('n_stop_ok','n_stop_ok'),('n_restart_ok','n_restart_ok')]:
                assert int(g[k])==sum(int(x[l] or 0) for x in bag)
            for k in ('actual','lat_max_mm','rmse_mm','mae_mm','p95_mm','yaw_err_deg','forward_rmse_mm','com_vx_rmse_ms','guard_pct'):
                v=[float(x[k]) for x in bag if int(x['complete']) and x[k] and math.isfinite(float(x[k]))]
                if v:
                    assert math.isclose(statistics.mean(v),float(g[k+'_complete_mean']),abs_tol=1e-9)
        test(path,True,len(got))
    for key,value in [('Validation',35),('Timestamp_Tests',9),('Mass_Changes',6)]:
        log=rows('Checks/'+key+'.csv')
        test(key,len(log)==value and all(x['passed']=='1' for x in log),len(log))
    log=rows('Checks/Config_Roundtrip.csv')
    test('model config',len(log)==12 and max(float(x['max_abs_error']) for x in log)<1e-10,len(log))
    log=rows('Checks/Repeatability.csv')
    test('repeatability',len(log)==36 and all(int(x['trace_fields'])==18 and x['same_outcome']=='1' and float(x['max_abs_delta'])<1e-6 for x in log),len(log))
    log=rows('Checks/Isolation.csv')
    test('isolation',len(log)==80 and all(float(x['max_abs'])==0 and not int(x['sent']) for x in log),len(log))
    log=rows('Checks/Guard_Replay.csv')
    test('independent guard',sum(int(r['frames']) for r in log)==14018 and sum(int(r['active']) for r in log)==219 and all(r['count_mismatch']=='0' and r['sent']=='0' for r in log),'219 active, 0 mismatches')
    log=rows('Checks/Common_Stream.csv')
    test('common streams',len(log)==50 and len(set(x['id'] for x in log))==10 and all(math.isfinite(float(r[k])) for r in log for k in ['rmse_x_mm','rmse_forward_mm','p95_us']),len(log))
    log=rows('Checks/Alignment.csv')
    test('posture windows',len(log)==298 and len({r['id'] for r in log})==128 and all(r['source']=='truth_pose_evaluation_only' for r in log),len(log))
    log=rows('Checks/Assertions.csv')
    test('mock supervisor',len({r['case'] for r in log})==24 and all(r['physical_tx']=='False' and r['assertion']=='ok' for r in log),24)
    log=rows('Checks/recording_mock_level.csv')
    test('timestamped stand',len(log)==100 and all(r['sent']=='0' and r['state']=='OK' and abs(float(r['com_x_mm']))<1e-8 for r in log),100)
    test('videos',all(sha(R/'Walking_Videos'/x['name'])==x['sha256'] and x['decoded']=='yes' for x in rows('Checks/Videos.csv')),2)
    if make:
        save(receipt,output)
        files=[f for f in sorted(R.rglob('*')) if f.is_file() and f!=manifest and '__pycache__' not in f.parts and f.parent!=C/'mpl']
        save(manifest,[dict(file=f.relative_to(R).as_posix(),bytes=f.stat().st_size,sha256=sha(f)) for f in files])
        check_manifest()
    print('passed',len(output),'package checks')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    args=parser.add_mutually_exclusive_group()
    args.add_argument('--verify',action='store_true')
    args.add_argument('--make-manifest',action='store_true')
    opt=parser.parse_args()
    if not __debug__:
        raise RuntimeError('assertions must be on')
    if opt.verify:
        check_manifest()
    else:
        main(opt.make_manifest)
