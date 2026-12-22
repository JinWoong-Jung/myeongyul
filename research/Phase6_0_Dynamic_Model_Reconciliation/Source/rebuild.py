"""Replay in an isolated sibling directory, never overwrite the research run.
Python in the environment used for Phase 6-0 is required. No hardware I/O.
"""
from pathlib import Path
import argparse, subprocess, shutil, sys, tempfile, hashlib, re, csv
R=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',nargs='?',help='new sibling name under the same research workspace')
    p.add_argument('--check-models',action='store_true',help='Verify only in a temporary sibling and record the hash comparison')
    p.add_argument('--all',action='store_true',help='Include all walking runs, diagnostics and video')
    p.add_argument('--voxelize',action='store_true',help='Recompute print grids instead of reusing 0.2 and 0.4 mm CSVs')
    args=p.parse_args()
    if args.check_models:
        if args.folder or args.all:p.error('Use --check-models without a folder or --all')
        with tempfile.TemporaryDirectory(prefix='P60Replay_check_',dir=R.parent) as tmp:
            dest=Path(tmp).resolve()
            assert dest.parent==R.parent and dest.name.startswith('P60Replay_check_')
            rebuild(dest,args)
        return
    if not args.folder or not re.fullmatch(r'P60Replay_[A-Za-z0-9_-]{1,32}',args.folder):p.error('Name must start with P60Replay_ and use A-Z, a-z, 0-9, _ or -')
    dest=R.parent/args.folder
    if dest.exists() or dest.resolve().parent!=R.parent:p.error('Use a new local sibling folder name')
    dest.mkdir()
    rebuild(dest,args)
def rebuild(dest,args):
    for x in ['Source','Inputs','References','Models/meshes']:
        skip=shutil.ignore_patterns('__pycache__','*.obj','*.exp','*.lib') if x=='Source' else None
        shutil.copytree(R/x,dest/x,ignore=skip)
    for k in ['Checks','Configs','Logs/traces','Graphs','Load_Handoff','Walking_Videos']:
        (dest/k).mkdir(parents=True)
    for f in ['Models/N2_W.xml','Models/N2_X.xml','Configs/experiment.json','Configs/joint_map.csv']:
        shutil.copyfile(R/f,dest/f)
    def step(file,*args):
        print('RUN',file,*args,flush=True)
        subprocess.run([sys.executable,'-B','-X','utf8','-u',str(dest/'Source'/(file+'.py')),*args],cwd=dest,check=True)
    if args.voxelize:step('printing')
    else:
        for s in ['0.2','0.4']:
            f='Checks/Print_'+s+'.csv'
            shutil.copyfile(R/f,dest/f)
    for key in ['build','audit','evidence','provenance','isolation_check']:step(key)
    def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
    entries=sorted((dest/'Models').glob('*.xml'))
    same=[f.name for f in entries if sha(f)==sha(R/'Models'/f.name)]
    print('XML identical to archived run',len(same),'of',len(entries),'in',dest,flush=True)
    if args.check_models:
        with (R/'Checks/Regeneration.csv').open('w',encoding='utf-8-sig',newline='') as sf:
            w=csv.writer(sf)
            w.writerow(['file','archived','regenerated','same','print_grid_source'])
            for f in entries:
                old=sha(R/'Models'/f.name);new=sha(f)
                w.writerow([f.name,old,new,int(old==new),'recomputed' if args.voxelize else 'frozen grids'])
    if len(entries)!=63 or len(same)!=len(entries):raise RuntimeError('Check model metadata and XML before walking')
    if args.all:
        step('reproduce')
        step('study','1')
        for key in ['study','challenge','budget','confirm','loads','interface_loads','results','diagnose','collision','batch_diagnostic','single_inference','figures','videos']:
            step(key)
        step('qa','--all')
        def count(path):
            with path.open(encoding='utf-8-sig') as f:
                return {tuple(x[k] for k in ('model','scenario','requested')):(x['n'],x['complete'],x['passed']) for x in csv.DictReader(f)}
        assert count(dest/'Walking_Comparison.csv')==count(R/'Walking_Comparison.csv')
        print('All group trial, completion and pass counts reproduced.')
if __name__=='__main__':main()
