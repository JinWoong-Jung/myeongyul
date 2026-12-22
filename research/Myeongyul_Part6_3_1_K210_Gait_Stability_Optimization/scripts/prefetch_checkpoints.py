"""Measure saved intermediate checkpoints while their independent training workers continue."""
import time
from selection import *
def main():
    while not (TMP/"jobs/freeze.log").exists() and not (ROOT/"configs/final_freeze.json").exists():
        candidates=sorted([*(TMP/"archive").glob("seed*.pt"),*(TMP/"archive").glob("path*.pt")])
        for file in candidates:
            if not (DEV/("validation_"+file.stem+".csv")).is_file():
                print("validation",file.stem,flush=True);numbers(file.stem,"validation")
        time.sleep(20)
if __name__=="__main__":main()

