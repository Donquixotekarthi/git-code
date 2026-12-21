"""Typed, deterministic records for the Phase 02.04-02.13 data pipeline."""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib, json, re
from typing import Any

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")

class PipelineError(ValueError):
    """Invalid pipeline input or state."""
class AcquisitionDenied(PipelineError):
    """Acquisition was attempted without a passed governance gate."""
class IntegrityError(PipelineError):
    """Stored content does not match its manifest."""
class Stage(str, Enum):
    ACQUIRED="02.04"; RAW_STORED="02.05"; CLEANED="02.06"; QUALITY="02.07"
    DEDUPLICATED="02.08"; CLASSIFIED="02.09"; TOKENIZED="02.10"; SPLIT="02.11"
    VALIDATED="02.12"; VERSIONED="02.13"
class QualityState(str, Enum):
    PENDING="pending"; PASSED="passed"; REJECTED="rejected"; QUARANTINED="quarantined"
class Split(str, Enum):
    TRAIN="train"; VALIDATION="validation"; TEST="test"; UNASSIGNED="unassigned"

@dataclass(frozen=True, slots=True)
class StageEvent:
    stage: Stage
    occurred_at: str
    pipeline_version: str
    details: tuple[str, ...] = ()
    def to_dict(self): return {"stage":self.stage.value,"occurred_at":self.occurred_at,"pipeline_version":self.pipeline_version,"details":list(self.details)}

@dataclass(frozen=True, slots=True)
class PipelineRecord:
    sample_id: str
    dataset_id: str
    source_id: str
    source_revision: str
    source_url: str
    license_review_id: str
    content: str
    content_sha256: str = ""
    raw_sha256: str = ""
    content_type: str = "plain_text"
    language: str | None = None
    programming_language: str | None = None
    quality_state: QualityState = QualityState.PENDING
    quality_score: float | None = None
    quality_reasons: tuple[str, ...] = ()
    duplicate_of: str | None = None
    token_ids: tuple[int, ...] = ()
    tokenizer_fingerprint: str | None = None
    split: Split = Split.UNASSIGNED
    stage_history: tuple[StageEvent, ...] = ()
    metadata: tuple[tuple[str, str], ...] = ()
    schema_version: int = 1

    def __post_init__(self):
        for name in ("sample_id","dataset_id","source_id","license_review_id"):
            value=getattr(self,name)
            if not isinstance(value,str) or not _ID.fullmatch(value): raise PipelineError(f"{name} must be a safe identifier")
        for name in ("source_revision","source_url","content","content_type"):
            value=getattr(self,name)
            if not isinstance(value,str) or not value.strip(): raise PipelineError(f"{name} must be non-empty text")
        if not self.content.strip(): raise PipelineError("content must not be empty")
        try: encoded=self.content.encode("utf-8",errors="strict")
        except UnicodeEncodeError as exc: raise PipelineError("content must be valid UTF-8 text") from exc
        digest=hashlib.sha256(encoded).hexdigest()
        if self.content_sha256 and self.content_sha256 != digest: raise PipelineError("content_sha256 mismatch")
        object.__setattr__(self,"content_sha256",digest)
        if self.raw_sha256 and not _SHA.fullmatch(self.raw_sha256): raise PipelineError("raw_sha256 must be lowercase SHA-256")
        if self.quality_score is not None and (isinstance(self.quality_score,bool) or not isinstance(self.quality_score,(int,float)) or not 0<=self.quality_score<=1): raise PipelineError("quality_score must be between 0 and 1")
        if self.duplicate_of == self.sample_id: raise PipelineError("record cannot be duplicate of itself")
        if not isinstance(self.quality_state,QualityState): object.__setattr__(self,"quality_state",QualityState(self.quality_state))
        if not isinstance(self.split,Split): object.__setattr__(self,"split",Split(self.split))
        if not isinstance(self.metadata,(tuple,list)): raise PipelineError("metadata must be key/value pairs")
        normalized=[]; seen=set()
        for pair in self.metadata:
            if not isinstance(pair,(tuple,list)) or len(pair)!=2 or not all(isinstance(x,str) and x for x in pair): raise PipelineError("metadata entries must be non-empty string pairs")
            if pair[0] in seen: raise PipelineError("metadata keys must be unique")
            seen.add(pair[0]); normalized.append((pair[0],pair[1]))
        object.__setattr__(self,"metadata",tuple(sorted(normalized)))
        if isinstance(self.schema_version,bool) or self.schema_version != 1: raise PipelineError("unsupported pipeline record schema_version")
        if any(isinstance(x,bool) or not isinstance(x,int) or x<0 for x in self.token_ids): raise PipelineError("token_ids must contain non-negative integers")
    def to_dict(self):
        return {"schema_version":self.schema_version,"sample_id":self.sample_id,"dataset_id":self.dataset_id,"source_id":self.source_id,"source_revision":self.source_revision,"source_url":self.source_url,"license_review_id":self.license_review_id,"content":self.content,"content_sha256":self.content_sha256,"raw_sha256":self.raw_sha256,"content_type":self.content_type,"language":self.language,"programming_language":self.programming_language,"quality_state":self.quality_state.value,"quality_score":self.quality_score,"quality_reasons":list(self.quality_reasons),"duplicate_of":self.duplicate_of,"token_ids":list(self.token_ids),"tokenizer_fingerprint":self.tokenizer_fingerprint,"split":self.split.value,"stage_history":[x.to_dict() for x in self.stage_history],"metadata":[list(x) for x in self.metadata]}
    def to_json(self): return json.dumps(self.to_dict(),sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n"
    @classmethod
    def from_dict(cls,d):
        if not isinstance(d,dict): raise PipelineError("record must be an object")
        keys={"schema_version","sample_id","dataset_id","source_id","source_revision","source_url","license_review_id","content","content_sha256","raw_sha256","content_type","language","programming_language","quality_state","quality_score","quality_reasons","duplicate_of","token_ids","tokenizer_fingerprint","split","stage_history","metadata"}
        if set(d)!=keys: raise PipelineError(f"record fields mismatch; missing={sorted(keys-set(d))}, unknown={sorted(set(d)-keys)}")
        hist=tuple(StageEvent(Stage(x["stage"]),x["occurred_at"],x["pipeline_version"],tuple(x["details"])) for x in d["stage_history"])
        return cls(**{**d,"quality_state":QualityState(d["quality_state"]),"split":Split(d["split"]),"quality_reasons":tuple(d["quality_reasons"]),"token_ids":tuple(d["token_ids"]),"stage_history":hist,"metadata":tuple(tuple(x) for x in d["metadata"])})
    @classmethod
    def from_json(cls,text):
        def pairs(items):
            out={}
            for k,v in items:
                if k in out: raise PipelineError(f"duplicate JSON key: {k}")
                out[k]=v
            return out
        try: return cls.from_dict(json.loads(text,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(PipelineError(f"invalid JSON constant {x}"))))
        except (json.JSONDecodeError,TypeError) as exc: raise PipelineError(f"invalid record JSON: {exc}") from exc


def utc_now(): return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
def add_event(record: PipelineRecord, stage: Stage, details=(), version="1.0.0"):
    return __import__('dataclasses').replace(record,stage_history=record.stage_history+(StageEvent(stage,utc_now(),version,tuple(details)),))
