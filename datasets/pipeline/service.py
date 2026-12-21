"""Composable end-to-end pipeline for already authorized source content."""
from __future__ import annotations
import hashlib,json
from pathlib import Path
import os, tempfile
from .models import Stage,add_event
from .storage import RawDatasetStore
from .cleaning import clean_record,CleaningPolicy
from .quality import assess_quality,QualityPolicy
from .deduplication import deduplicate
from .classification import classify_record
from .tokenization import tokenize_record,tokenizer_fingerprint
from .splitting import split_records
from .validation import validate_dataset
from .versioning import build_manifest,write_version

class DatasetPipeline:
    def __init__(self,*,raw_store,tokenizer,config,cleaning_policy=None,quality_policy=None,processed_root=None,manifests_root=None):
        self.raw_store=RawDatasetStore(raw_store); self.tokenizer=tokenizer; self.config=config
        self.processed_root=Path(processed_root) if processed_root is not None else Path(config.processed_path)
        self.manifests_root=Path(manifests_root) if manifests_root is not None else Path(config.manifests_path)
        self.cleaning_policy=cleaning_policy or CleaningPolicy(); self.quality_policy=quality_policy or QualityPolicy(min_characters=config.min_characters,max_characters=config.max_characters)
    def process(self,records,*,config_sha256=None):
        records=tuple(records)
        if not records: raise ValueError("pipeline requires at least one acquired record")
        # Require a 02.04 acquisition event and the digest attestation emitted only
        # after the 02.03 evaluator passes. This prevents accidental bypass by raw
        # hand-authored PipelineRecord JSONL inputs.
        for record in records:
            attestation=dict(record.metadata)
            digest=attestation.get("governance_review_sha256","")
            if attestation.get("compliance_decision")!="gate_passed" or len(digest)!=64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise ValueError(f"record {record.sample_id} lacks a valid 02.03 governance attestation")
            if not any(event.stage is Stage.ACQUIRED for event in record.stage_history):
                raise ValueError(f"record {record.sample_id} lacks the 02.04 acquisition event")
        # Preserve original acquired payloads before any transformation.
        for record in records: self.raw_store.put(record)
        cleaned=tuple(clean_record(r,self.cleaning_policy) for r in records)
        assessed=tuple(assess_quality(r,self.quality_policy) for r in cleaned)
        deduped,groups=deduplicate(assessed,normalized=True)
        rejected=tuple(r for r in deduped if r.quality_state.value!="passed" or r.duplicate_of is not None)
        accepted=tuple(r for r in deduped if r.quality_state.value=="passed" and r.duplicate_of is None)
        classified=tuple(classify_record(r) for r in accepted)
        tokenized=tuple(tokenize_record(r,self.tokenizer) for r in classified)
        split=split_records(tokenized,train=self.config.train_ratio,validation=self.config.validation_ratio,test=self.config.test_ratio,seed=self.config.split_seed,group_by=self.config.split_group_by)
        validated=validate_dataset(split,tokenizer=self.tokenizer,require_tokenized=self.config.require_tokenized)
        config_digest=config_sha256 or hashlib.sha256(self.config.to_json().encode()).hexdigest()
        manifest=build_manifest(validated,dataset_id=self.config.dataset_id,pipeline_version=self.config.pipeline_version,config_sha256=config_digest,tokenizer_sha256=tokenizer_fingerprint(self.tokenizer),rejected_records=rejected,duplicate_groups=groups)
        version_path=write_version(manifest,self.manifests_root)
        # Processed artifacts are immutable and keyed by the deterministic dataset version.
        processed_root=self.processed_root/self.config.dataset_id
        processed_root.mkdir(parents=True,exist_ok=True)
        processed_path=processed_root/(manifest["dataset_version"]+".jsonl")
        payload="".join(record.to_json() for record in validated)
        if processed_path.exists():
            if processed_path.read_text(encoding="utf-8")!=payload:
                raise ValueError("immutable processed dataset path contains different content")
        else:
            fd,name=tempfile.mkstemp(prefix=".dataset-",dir=processed_root)
            try:
                with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as handle:
                    handle.write(payload); handle.flush(); os.fsync(handle.fileno())
                os.replace(name,processed_path)
            finally:
                if os.path.exists(name): os.unlink(name)
        rejected_path=processed_root/(manifest["dataset_version"]+".rejected.jsonl")
        rejected_payload="".join(record.to_json() for record in rejected)
        if rejected_path.exists():
            if rejected_path.read_text(encoding="utf-8")!=rejected_payload: raise ValueError("immutable rejection artifact contains different content")
        else:
            fd,name=tempfile.mkstemp(prefix=".rejected-",dir=processed_root)
            try:
                with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as handle:
                    handle.write(rejected_payload); handle.flush(); os.fsync(handle.fileno())
                os.replace(name,rejected_path)
            finally:
                if os.path.exists(name): os.unlink(name)
        return {"records":validated,"rejected_records":rejected,"duplicate_groups":groups,"manifest":manifest,"version_path":str(version_path),"processed_path":str(processed_path),"rejected_path":str(rejected_path)}
