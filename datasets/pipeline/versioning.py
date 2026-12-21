"""Deterministic immutable dataset-version manifests."""
from __future__ import annotations
from pathlib import Path
import hashlib,json,os,tempfile
from .models import Stage,add_event

class VersioningError(ValueError): pass

def build_manifest(records,*,dataset_id,pipeline_version,config_sha256,tokenizer_sha256,rejected_records=(),duplicate_groups=None):
    ordered=sorted(records,key=lambda r:r.sample_id)
    if len({r.sample_id for r in ordered})!=len(ordered): raise VersioningError("sample IDs must be unique")
    entries=[{"sample_id":r.sample_id,"content_sha256":r.content_sha256,"source_id":r.source_id,"source_url":r.source_url,"source_revision":r.source_revision,"license_review_id":r.license_review_id,"governance_review_sha256":dict(r.metadata).get("governance_review_sha256"),"split":r.split.value,"token_count":len(r.token_ids)} for r in ordered]
    rejected=sorted(({"sample_id":r.sample_id,"content_sha256":r.content_sha256,"quality_state":r.quality_state.value,"quality_reasons":list(r.quality_reasons),"duplicate_of":r.duplicate_of} for r in rejected_records),key=lambda x:x["sample_id"])
    body={"manifest_schema_version":1,"dataset_id":dataset_id,"pipeline_version":pipeline_version,"config_sha256":config_sha256,"tokenizer_sha256":tokenizer_sha256,"record_count":len(entries),"records":entries,"rejected_record_count":len(rejected),"rejected_records":rejected,"duplicate_groups":{k:list(v) for k,v in sorted((duplicate_groups or {}).items())}}
    canonical=json.dumps(body,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    digest=hashlib.sha256(canonical.encode()).hexdigest()
    return {**body,"dataset_version":digest,"manifest_sha256":digest}

def write_version(manifest,root):
    root=Path(root); versions=root/"versions"; versions.mkdir(parents=True,exist_ok=True)
    digest=manifest.get("dataset_version")
    if not isinstance(digest,str) or len(digest)!=64 or manifest.get("manifest_sha256") != digest or hashlib.sha256(json.dumps({k:v for k,v in manifest.items() if k not in {"dataset_version","manifest_sha256"}},sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()!=digest: raise VersioningError("manifest digest is invalid")
    target=versions/(digest+".json"); payload=json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)+"\n"
    if target.exists() and target.read_text(encoding="utf-8")!=payload: raise VersioningError("immutable version path already contains different content")
    if not target.exists():
        fd,name=tempfile.mkstemp(prefix=".version-",dir=versions)
        try:
            with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f: f.write(payload); f.flush(); os.fsync(f.fileno())
            os.replace(name,target)
        finally:
            if os.path.exists(name): os.unlink(name)
    return target
