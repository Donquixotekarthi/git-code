"""Final dataset invariants and cross-record leakage checks."""
from __future__ import annotations
import hashlib
from collections import defaultdict
from .models import QualityState,Split,Stage,IntegrityError,add_event
from .deduplication import normalized_fingerprint

class DatasetValidationError(ValueError):
    def __init__(self,issues): self.issues=tuple(issues); super().__init__("; ".join(self.issues))

def validate_dataset(records,*,tokenizer=None,require_tokenized=True,require_split=True,require_quality_pass=True,group_by="source_id"):
    if group_by not in {"source_id","dataset_id"}: raise ValueError("group_by must be source_id or dataset_id")
    issues=[]; ids=set(); split_by_content={}; split_by_normalized={}; groups=defaultdict(set)
    for r in records:
        if r.sample_id in ids: issues.append(f"duplicate_sample_id:{r.sample_id}")
        ids.add(r.sample_id)
        digest=hashlib.sha256(r.content.encode("utf-8")).hexdigest()
        if digest!=r.content_sha256: issues.append(f"content_hash_mismatch:{r.sample_id}")
        if require_quality_pass and r.quality_state is not QualityState.PASSED: issues.append(f"quality_not_passed:{r.sample_id}:{r.quality_state.value}")
        if require_split and r.split is Split.UNASSIGNED: issues.append(f"split_unassigned:{r.sample_id}")
        if require_tokenized and (not r.token_ids or not r.tokenizer_fingerprint): issues.append(f"tokenization_missing:{r.sample_id}")
        if tokenizer is not None and r.token_ids:
            try:
                if tokenizer.decode(r.token_ids)!=r.content: issues.append(f"tokenizer_roundtrip_failed:{r.sample_id}")
            except Exception: issues.append(f"tokenizer_decode_failed:{r.sample_id}")
        if r.duplicate_of: issues.append(f"duplicate_record_present:{r.sample_id}")
        split_by_content.setdefault(r.content_sha256,set()).add(r.split)
        normalized_key=r.content_sha256 if r.content_type!="plain_text" else normalized_fingerprint(r.content)
        split_by_normalized.setdefault(normalized_key,set()).add(r.split)
        groups[getattr(r,group_by)].add(r.split)
    for digest,splits in split_by_content.items():
        if len(splits-{Split.UNASSIGNED})>1: issues.append(f"content_leakage:{digest}")
    for digest,splits in split_by_normalized.items():
        if len(splits-{Split.UNASSIGNED})>1: issues.append(f"normalized_content_leakage:{digest}")
    for group,splits in groups.items():
        if len(splits-{Split.UNASSIGNED})>1: issues.append(f"split_group_leakage:{group}")
    if issues: raise DatasetValidationError(sorted(set(issues)))
    return tuple(add_event(r,Stage.VALIDATED,("dataset_invariants_passed",)) for r in records)
