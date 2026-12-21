"""Deterministic exact and normalized-content deduplication."""
from __future__ import annotations
from dataclasses import replace
import hashlib,re,unicodedata
from .models import Stage, add_event

def normalized_fingerprint(text):
    normalized=unicodedata.normalize("NFKC",text).replace("\r\n","\n").replace("\r","\n")
    normalized="\n".join(line.strip() for line in normalized.splitlines())
    normalized=re.sub(r"\s+"," ",normalized).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

def deduplicate(records,*,normalized=True):
    ordered=sorted(records,key=lambda r:(r.source_id,r.sample_id)); seen={}; output=[]; groups={}
    for record in ordered:
        # Never normalize source code: indentation and case can be semantic.
        key=(record.content_sha256 if record.content_type!="plain_text" or not normalized else normalized_fingerprint(record.content))
        if key in seen:
            canonical=seen[key]; updated=replace(record,duplicate_of=canonical,quality_state=record.quality_state if record.quality_state.value!="passed" else "rejected",quality_reasons=tuple(sorted(set(record.quality_reasons+ ("duplicate_of:"+canonical,)))))
            output.append(add_event(updated,Stage.DEDUPLICATED,("duplicate",f"canonical={canonical}")))
            groups.setdefault(canonical,[]).append(record.sample_id)
        else:
            seen[key]=record.sample_id; output.append(add_event(record,Stage.DEDUPLICATED,("canonical",)))
    return tuple(output),{k:tuple(v) for k,v in sorted(groups.items())}
