"""Adapter to Git Code's existing byte-level BPE tokenizer."""
from __future__ import annotations
from dataclasses import replace
import hashlib,json
from .models import Stage,add_event

def tokenizer_fingerprint(tokenizer):
    payload=json.dumps(tokenizer.to_dict(),sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def tokenize_record(record,tokenizer,*,max_tokens=None):
    ids=tuple(tokenizer.encode(record.content))
    if max_tokens is not None and (isinstance(max_tokens,bool) or not isinstance(max_tokens,int) or max_tokens<1): raise ValueError("max_tokens must be a positive integer")
    if max_tokens is not None and len(ids)>max_tokens: raise ValueError(f"sample {record.sample_id} has {len(ids)} tokens; limit is {max_tokens}")
    fingerprint=tokenizer_fingerprint(tokenizer)
    result=replace(record,token_ids=ids,tokenizer_fingerprint=fingerprint)
    return add_event(result,Stage.TOKENIZED,(f"token_count={len(ids)}",f"tokenizer_sha256={fingerprint}"))
