"""Deterministic group-aware train/validation/test splitting."""
from __future__ import annotations
from dataclasses import replace
import hashlib
from .models import Split,Stage,add_event

class SplitError(ValueError): pass

def split_records(records,*,train=0.90,validation=0.05,test=0.05,seed="git-code-v1",group_by="source_id"):
    if any(isinstance(x,bool) or not isinstance(x,(int,float)) for x in (train,validation,test)): raise SplitError("split ratios must be numeric")
    if min(train,validation,test)<0 or abs(train+validation+test-1.0)>1e-9: raise SplitError("split ratios must be non-negative and sum to 1")
    if group_by not in {"source_id","dataset_id"}: raise SplitError("group_by must be source_id or dataset_id")
    groups={}
    for r in records: groups.setdefault(getattr(r,group_by),[]).append(r)
    assigned={}
    for group in groups:
        value=int.from_bytes(hashlib.sha256((seed+"\0"+group).encode()).digest()[:8],"big")/2**64
        assigned[group]=Split.TRAIN if value<train else Split.VALIDATION if value<train+validation else Split.TEST
    out=[]
    for r in records:
        split=assigned[getattr(r,group_by)]
        out.append(add_event(replace(r,split=split),Stage.SPLIT,(f"group_by={group_by}",f"split={split.value}",f"seed={seed}")))
    return tuple(out)
