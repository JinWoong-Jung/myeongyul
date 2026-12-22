"""Evaluate completed checkpoints while the separate training worker continues."""
import sys
import time
from selection import numbers
from common631 import TMP
def main():
    completed=set()
    while True:
        candidates=sorted((TMP/"archive").glob("path*.pt"))
        for file in candidates:
            if file.stem not in completed:
                result=numbers(file.stem,"validation")
                print(file.stem,result["safe"],result["speed_pass"],result["impact_30ms_p95_BW"],flush=True)
                completed.add(file.stem)
        if "pathA_2000k" in completed and "pathB_2000k" in completed:return
        time.sleep(12)
if __name__=="__main__":main()

