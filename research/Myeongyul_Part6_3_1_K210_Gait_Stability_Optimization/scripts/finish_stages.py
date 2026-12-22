"""Continue the frozen stage sequence using local checkpoints and idempotent evidence outputs."""
import json
import subprocess
import sys
import time
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent;LOG=ROOT.parent/"p631scratch"/"jobs";LOG.mkdir(parents=True,exist_ok=True)
def launch(key,script,*args):
    log=(LOG/(key+".log")).open("a",encoding="utf-8")
    proc=subprocess.Popen([sys.executable,"-B","-u",str(HERE/script),*map(str,args)],stdout=log,stderr=subprocess.STDOUT)
    log.close()
    print(key,"started",flush=True);return proc
def check(key,proc):
    if proc.wait():raise RuntimeError(key+" failed; see "+str(LOG/(key+".log")))
def job(key,script,*args):check(key,launch(key,script,*args))
def get(name):return json.loads((ROOT/"configs"/(name+".json")).read_text())
def main():
    while not (ROOT/"configs/path_choice.json").is_file():time.sleep(10)
    if not (ROOT/"configs/final_freeze.json").is_file():
        choice=get("path_choice")
        while choice["extend"]:
            goal=min(8000000,choice.get("main_path_total",2000000)+2000000)
            job("extend"+str(goal),"study_driver.py","extend","--budget",goal)
            job("gate"+str(goal),"selection.py","extension")
            choice=get("path_choice")
        candidate=choice["candidate"];dose=int(candidate.split("_")[-1][:-1])*1000
        choice["repeat_budget"]=dose
        import os
        dest=ROOT/"configs/path_choice.json";pending=dest.with_suffix(".pending");pending.write_text(json.dumps(choice,indent=2),encoding="utf-8");pending.replace(dest)
        seeds=[(str(i),launch("seed"+str(i),"study_driver.py","seeds","--index",i,"--budget",dose,"--threads",5)) for i in (1,2)]
        for i,p in seeds:check("seed"+i,p)
        job("freeze","independent.py","freeze")
    workers={k:launch(k,"independent.py",k) for k in ("traces","paired","robust","disturbance")}
    check("traces",workers.pop("traces"))
    cad=launch("STEP","step_review.py")
    diag=launch("diagnostics","diagnostics.py","reward")
    for k,p in workers.items():check(k,p)
    film=launch("videos","render_videos.py");load=launch("loads","engineering_loads.py","final")
    for k,p in [("CAD",cad),("diagnostics",diag),("videos",film),("loads",load)]:check(k,p)
    print("All training, holdouts, geometry and media jobs finished.",flush=True)
if __name__=="__main__":main()

