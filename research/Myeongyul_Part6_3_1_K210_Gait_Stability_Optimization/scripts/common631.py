"""Shared paths, policy state loading and durable CSV for the K210 study."""
import csv
import hashlib
import json
import time
from pathlib import Path
from engine import ROOT, TMP, ORIGINAL, SEED, torch, ppo, policy, np

PREVIOUS = ROOT.parent/"Myeongyul_Part6_3_PPO_Finetuning_and_Motor_Validation"
PROTO=json.loads((ROOT/"configs/protocol.json").read_text(encoding="utf-8"))
BASES={"old0":ORIGINAL,"old250":ROOT/"checkpoints/K210_C_0250000.pt","old1m":ROOT/"checkpoints/K210_C_1000000.pt"}
def read_calibration(path):
    fitted = json.loads(path.read_text(encoding="utf-8"))
    if "values_from" in fitted:
        name = fitted["values_from"]
        if Path(name).name != name or name == path.name:
            raise ValueError(f"Invalid calibration reference in {path.name}")
        fitted = json.loads(path.with_name(name).read_text(encoding="utf-8"))
    if "mapping" not in fitted:
        raise ValueError(f"Missing calibration values for {path.name}")
    return fitted

def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as file:return list(csv.DictReader(file))
def write(path,records):
    records=list(records)
    if not records:return
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".pending")
    with temp.open("w",encoding="utf-8-sig",newline="") as dest:
        keys=list(dict.fromkeys(k for r in records for k in r))
        writer=csv.DictWriter(dest,fieldnames=keys);writer.writeheader();writer.writerows(records)
    temp.replace(path)
def savejson(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_suffix(".pending")
    temp.write_text(json.dumps(obj,indent=2,default=lambda v:v.item()),encoding="utf-8");temp.replace(path)
def digest(path):
    with path.open("rb") as file:return hashlib.file_digest(file,"sha256").hexdigest()
def path_for(label):
    if label in BASES:return BASES[label]
    p=TMP/"archive"/(label+".pt")
    return p if p.exists() else ROOT/"checkpoints"/(label+".pt")
def actor(label):
    if label=="old0":return policy("K210",0)
    s=torch.load(path_for(label),map_location="cpu",weights_only=False)
    learner=ppo.Learner(ppo.PPOConfig(**s["ppo"]));learner.load_state(s)
    return learner.act_mean
def model_version():return "K210-Rev1-NT11.024V-63"
from contextlib import contextmanager
@contextmanager
def local_lock(key):
    import errno
    import os
    locks=TMP/"locks";locks.mkdir(exist_ok=True)
    with (locks/(key+".lock")).open("a+b") as lock:
        lock.seek(0,2)
        if lock.tell()==0:lock.write(b"1");lock.flush()
        lock.seek(0)
        if os.name=="nt":
            import msvcrt
            while True:
                try:
                    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);break
                except OSError as exc:
                    if exc.errno not in (errno.EACCES,errno.EDEADLK,errno.EAGAIN):raise
                    time.sleep(3)
        else:
            import fcntl
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
        yield
