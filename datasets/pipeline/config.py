"""Strict configuration for Phase 02.04-02.13."""
from __future__ import annotations
from dataclasses import dataclass
import json
from pathlib import PurePosixPath

@dataclass(frozen=True,slots=True)
class PipelineConfig:
    config_version:int=1
    pipeline_version:str="1.0.0"
    dataset_id:str="gitcode_corpus"
    raw_store_path:str="datasets/raw"
    processed_path:str="datasets/processed"
    manifests_path:str="datasets/manifests"
    max_bytes_per_sample:int=2_000_000
    min_characters:int=20
    max_characters:int=2_000_000
    train_ratio:float=0.90
    validation_ratio:float=0.05
    test_ratio:float=0.05
    split_seed:str="git-code-v1"
    split_group_by:str="source_id"
    require_tokenized:bool=True
    def __post_init__(self):
        if isinstance(self.config_version,bool) or self.config_version!=1: raise ValueError("unsupported pipeline config version")
        if not self.pipeline_version or not self.dataset_id: raise ValueError("pipeline_version and dataset_id are required")
        for name in ("raw_store_path","processed_path","manifests_path"):
            p=PurePosixPath(getattr(self,name))
            if p.is_absolute() or ".." in p.parts: raise ValueError(f"{name} must be repository-relative without traversal")
        for name in ("max_bytes_per_sample","min_characters","max_characters"):
            value=getattr(self,name)
            if isinstance(value,bool) or not isinstance(value,int): raise ValueError(f"{name} must be an integer")
        if self.max_bytes_per_sample<1 or self.min_characters<1 or self.max_characters<self.min_characters: raise ValueError("invalid size limits")
        for name in ("train_ratio","validation_ratio","test_ratio"):
            value=getattr(self,name)
            if isinstance(value,bool) or not isinstance(value,(int,float)): raise ValueError(f"{name} must be numeric")
        if min(self.train_ratio,self.validation_ratio,self.test_ratio)<0 or abs(self.train_ratio+self.validation_ratio+self.test_ratio-1)>1e-9: raise ValueError("split ratios must sum to 1")
        if not isinstance(self.require_tokenized,bool): raise ValueError("require_tokenized must be boolean")
        if not isinstance(self.split_seed,str) or not self.split_seed: raise ValueError("split_seed must be non-empty text")
        if self.split_group_by not in {"source_id","dataset_id"}: raise ValueError("unsupported split_group_by")
    def to_dict(self): return {k:getattr(self,k) for k in self.__dataclass_fields__}
    def to_json(self): return json.dumps(self.to_dict(),sort_keys=True,indent=2)+"\n"
    @classmethod
    def from_json(cls,text):
        def pairs(items):
            d={}
            for k,v in items:
                if k in d: raise ValueError(f"duplicate JSON key: {k}")
                d[k]=v
            return d
        d=json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError("invalid JSON constant")))
        if not isinstance(d,dict): raise ValueError("pipeline config must be an object")
        expected=set(cls.__dataclass_fields__)
        if set(d)!=expected: raise ValueError(f"pipeline config fields mismatch; missing={sorted(expected-set(d))}; unknown={sorted(set(d)-expected)}")
        return cls(**d)
