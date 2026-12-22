"""Run each training stage only after its required pre-holdout decision has been saved."""
import argparse
from common631 import *
from train_focus import run

def main():
    parser=argparse.ArgumentParser();parser.add_argument("stage",choices=["screen","paths","extend","seeds","recovery"])
    parser.add_argument("--path",choices=["A","B"]);parser.add_argument("--index",type=int,default=1);parser.add_argument("--budget",type=int);parser.add_argument("--threads",type=int,default=8)
    a=parser.parse_args();s0=PROTO["training"][0]
    if not json.loads((ROOT/"evidence/reproduction_timing.json").read_text())["matched"]:raise ValueError("Reference replay pending")
    if a.stage=="screen":
        for recipe in ["R0","R1","R2","R3","R4"]:
            run("screen_"+recipe,recipe,"old0",s0,250000,a.threads)
    elif a.stage=="paths":
        recipe=json.loads((ROOT/"configs/screen_choice.json").read_text())["recipe"]
        for path in ([a.path] if a.path else ["A","B"]):
            run("path"+path,recipe,"old0" if path=="A" else "old250",s0,2000000,a.threads)
    else:
        decision=json.loads((ROOT/"configs/path_choice.json").read_text())
        path=decision["path"];start="old0" if path=="A" else "old250";recipe=decision["recipe"]
        if a.stage=="extend":run("path"+path,recipe,start,s0,a.budget,a.threads)
        elif a.stage=="seeds":run("seed"+str(a.index),recipe,start,PROTO["training"][a.index],a.budget or decision["repeat_budget"],a.threads)
        elif a.stage=="recovery":run("stopFT",recipe,decision["candidate"],s0,a.budget or 500000,a.threads,recovery=True)
if __name__=="__main__":main()
