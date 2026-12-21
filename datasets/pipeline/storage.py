"""Content-addressed immutable raw storage and canonical JSONL manifests."""
from __future__ import annotations
from pathlib import Path
import hashlib, json, os, tempfile
from .models import PipelineRecord, IntegrityError

class RawDatasetStore:
    def __init__(self,root): self.root=Path(root)
    def put(self,record:PipelineRecord)->Path:
        digest=record.raw_sha256 or hashlib.sha256(record.content.encode("utf-8")).hexdigest()
        manifest_path=self.root/"manifests"/"raw.jsonl"
        if manifest_path.exists():
            for existing in manifest_path.read_text(encoding="utf-8").splitlines():
                if not existing: continue
                row=json.loads(existing)
                if row.get("sample_id")==record.sample_id and row.get("object_sha256")!=digest:
                    raise IntegrityError("sample_id already maps to different raw content")
        target=self.root/"objects"/digest[:2]/digest
        target.parent.mkdir(parents=True,exist_ok=True)
        data=record.content.encode("utf-8")
        if hashlib.sha256(data).hexdigest()!=digest: raise IntegrityError("record raw_sha256 does not match content")
        if target.exists():
            if target.read_bytes()!=data: raise IntegrityError("content-address collision or corrupted existing object")
        else:
            fd,name=tempfile.mkstemp(prefix=".incoming-",dir=target.parent)
            try:
                with os.fdopen(fd,"wb") as f: f.write(data); f.flush(); os.fsync(f.fileno())
                # Publish the fully-written object atomically. The temporary file is
                # created in the target directory, so replace stays on one filesystem.
                # A content digest is verified above; concurrent writers for this same
                # digest therefore publish identical bytes. os.replace is supported by
                # Python on Termux, unlike os.link on some Android builds.
                os.replace(name,target)
                if target.read_bytes()!=data: raise IntegrityError("content-address collision or corrupted existing object")
            finally:
                if os.path.exists(name): os.unlink(name)
        self._append_manifest(record,digest)
        return target
    def _append_manifest(self,record,digest):
        path=self.root/"manifests"/"raw.jsonl"; path.parent.mkdir(parents=True,exist_ok=True)
        item={"sample_id":record.sample_id,"dataset_id":record.dataset_id,"source_id":record.source_id,"source_revision":record.source_revision,"license_review_id":record.license_review_id,"governance_review_sha256":dict(record.metadata).get("governance_review_sha256"),"object_sha256":digest,"object_path":f"objects/{digest[:2]}/{digest}"}
        line=json.dumps(item,sort_keys=True,separators=(",",":"))+"\n"
        # Append-only manifest; duplicate sample IDs with conflicting digests are rejected.
        if path.exists():
            for existing in path.read_text(encoding="utf-8").splitlines():
                if not existing: continue
                row=json.loads(existing)
                if row.get("sample_id")==record.sample_id:
                    if row.get("object_sha256")!=digest: raise IntegrityError("sample_id already maps to different raw content")
                    return
        with path.open("a",encoding="utf-8",newline="\n") as f: f.write(line); f.flush(); os.fsync(f.fileno())
    def get(self,digest):
        if not isinstance(digest,str) or len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest): raise ValueError("digest must be lowercase SHA-256")
        path=self.root/"objects"/digest[:2]/digest
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest: raise IntegrityError("raw object checksum mismatch")
        return data
