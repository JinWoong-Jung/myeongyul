"""Check prior 15a shuffle and loaded-slip definitions before holdout or extension decisions."""
from selection import *
def check(label):
    path=DEV/("gait_"+label+".csv")
    if path.is_file():r=rows(path)
    else:
        cs=[case(lead=l,seed=PROTO["validation_seeds"][0]) for l in (0,1)]
        r=runs_one(label,cs,getmap(label),"validation_gait",True);write(path,r)
    def value(k,fn):return fn(float(x[k]) for x in r)
    lift=value("min_side_swing_lift_mm",min);slip=value("slip_over_stride_pct",max)
    return dict(policy=label,lowest_side_lift_mm=lift,worst_slip_pct_stride=slip,clear=bool(lift>=5 and slip<=10 and all(int(float(x["complete"])) for x in r)))
if __name__=="__main__":
    import sys
    for label in sys.argv[1:]:print(check(label),flush=True)

