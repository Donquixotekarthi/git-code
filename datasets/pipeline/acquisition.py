"""Permission-gated acquisition primitives. Network access is opt-in via an injected fetcher."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit
import hashlib
from .models import PipelineRecord, AcquisitionDenied, Stage, add_event
from datasets.governance.checks import evaluate_source
from datasets.governance.config import GovernancePolicy

class ContentFetcher(Protocol):
    def fetch(self, url: str, *, max_bytes: int) -> bytes: ...

@dataclass(frozen=True, slots=True)
class AcquisitionPolicy:
    max_bytes_per_sample: int = 2_000_000
    allowed_hosts: tuple[str,...] = ("raw.githubusercontent.com","huggingface.co","cdn-lfs.huggingface.co")
    def __post_init__(self):
        if isinstance(self.max_bytes_per_sample,bool) or not isinstance(self.max_bytes_per_sample,int) or self.max_bytes_per_sample<1: raise ValueError("max_bytes_per_sample must be positive")
        if not self.allowed_hosts or any(not isinstance(h,str) or not h for h in self.allowed_hosts): raise ValueError("allowed_hosts must be non-empty host names")

class HTTPSFetcher:
    """Bounded HTTPS fetcher with strict host allow-list and redirects disabled."""
    def fetch(self,url,*,max_bytes):
        import urllib.request, urllib.error
        parsed=urlsplit(url)
        if parsed.scheme!="https" or parsed.hostname not in {"raw.githubusercontent.com","huggingface.co","cdn-lfs.huggingface.co"}: raise ValueError("URL host is not allowed by the built-in fetcher")
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        opener=urllib.request.build_opener(NoRedirect)
        req=urllib.request.Request(url,headers={"User-Agent":"GitCode-DatasetPipeline/1.0","Accept":"application/octet-stream"})
        with opener.open(req,timeout=20) as response:
            if response.status!=200: raise ValueError(f"unexpected HTTP status {response.status}")
            length=response.headers.get("Content-Length")
            if length and int(length)>max_bytes: raise ValueError("remote object exceeds configured size limit")
            data=response.read(max_bytes+1)
        if len(data)>max_bytes: raise ValueError("remote object exceeds configured size limit")
        return data

class AcquisitionService:
    def __init__(self,fetcher:ContentFetcher|None=None,policy:AcquisitionPolicy|None=None,governance_policy:GovernancePolicy|None=None):
        self.fetcher=fetcher or HTTPSFetcher(); self.policy=policy or AcquisitionPolicy(); self.governance_policy=governance_policy or GovernancePolicy()
    def acquire(self,candidate,review,*,dataset_id:str,license_review_id:str,content_url:str|None=None,sample_id:str|None=None):
        result=evaluate_source(candidate,review,self.governance_policy)
        if result.decision.value!="gate_passed": raise AcquisitionDenied(f"source {candidate.source_id} did not pass 02.03 gate: {result.decision.value}; blockers={result.blockers}; review_items={result.review_items}")
        url=content_url or candidate.source_url
        parsed=urlsplit(url)
        if parsed.scheme!="https" or not parsed.hostname: raise AcquisitionDenied("acquisition URL must be HTTPS")
        if parsed.hostname not in self.policy.allowed_hosts: raise AcquisitionDenied("acquisition host is not in the configured allow-list")
        revision=review.provenance.source_revision
        parts=[part for part in parsed.path.split("/") if part]
        if candidate.provider.value=="github":
            # raw.githubusercontent.com/{owner}/{repo}/{full-commit}/{path}
            if parsed.hostname!="raw.githubusercontent.com" or len(parts)<4 or "/".join(parts[:2])!=candidate.external_id or parts[2]!=revision:
                raise AcquisitionDenied("GitHub content URL must pin the exact 02.03-reviewed commit")
        elif candidate.provider.value=="huggingface":
            # huggingface.co/datasets/{repo}/resolve/{full-commit}/{path}
            if parsed.hostname!="huggingface.co" or len(parts)<6 or parts[0]!="datasets" or "/".join(parts[1:3])!=candidate.external_id or "resolve" not in parts or parts[parts.index("resolve")+1:parts.index("resolve")+2]!=[revision]:
                raise AcquisitionDenied("Hugging Face content URL must pin the exact 02.03-reviewed commit")
        else:
            raise AcquisitionDenied("provider is not supported by the acquisition adapter")
        payload=self.fetcher.fetch(url,max_bytes=self.policy.max_bytes_per_sample)
        if not isinstance(payload,bytes) or not payload: raise ValueError("fetcher must return non-empty bytes")
        if len(payload)>self.policy.max_bytes_per_sample: raise ValueError("fetcher exceeded configured size limit (max_bytes_per_sample)")
        try: text=payload.decode("utf-8",errors="strict")
        except UnicodeDecodeError as exc: raise ValueError("acquired content is not valid UTF-8; binary acquisition is not supported by this stage") from exc
        if not text.strip(): raise ValueError("acquired content is empty")
        sid=sample_id or hashlib.sha256((candidate.source_id+"\0"+hashlib.sha256(payload).hexdigest()).encode()).hexdigest()[:32]
        record=PipelineRecord(sid,dataset_id,candidate.source_id,review.provenance.source_revision,candidate.source_url,license_review_id,text,raw_sha256=hashlib.sha256(payload).hexdigest(),content_type=getattr(candidate.content_types[0],"value",candidate.content_types[0]) if candidate.content_types else "plain_text",programming_language=getattr(candidate.programming_languages[0],"value",candidate.programming_languages[0]) if candidate.programming_languages else None,metadata=(("compliance_decision","gate_passed"),("governance_review_sha256",review.digest())))
        return add_event(record,Stage.ACQUIRED,(f"bytes={len(payload)}",f"sha256={record.raw_sha256}"))
