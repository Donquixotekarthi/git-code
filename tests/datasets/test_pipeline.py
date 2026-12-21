"""Offline tests for Phase 02.04-02.13 dataset pipeline."""
from __future__ import annotations
from dataclasses import replace
import hashlib, json, os
from pathlib import Path
import pytest

from agent.tokenizer.byte_bpe import ByteLevelBPETokenizer
from datasets.discovery.models import SourceCandidate, SourceProvider, SourceReviewStatus, SourceType
from datasets.governance.models import (ApprovedUse,EvidenceKind,EvidenceReference,LicenseDecision,LicenseReview,ProvenanceReview,RightsBasis,SourceComplianceReview)
from datasets.pipeline import *
from datasets.pipeline.acquisition import AcquisitionService,AcquisitionPolicy
from datasets.pipeline.models import Stage,add_event

NOW="2026-12-21T03:30:00Z"; REV="a"*40

def make_candidate(name="openai/example"):
    return SourceCandidate(source_id=SourceCandidate.make_id(SourceProvider.GITHUB,name),provider=SourceProvider.GITHUB,external_id=name,name=name,source_url="https://github.com/"+name,source_type=SourceType.REPOSITORY,discovered_at=NOW,last_seen_at=NOW,discovery_query="coding corpus",reported_license="MIT",programming_languages=("python",),content_languages=("en",),content_types=("source_code",),stars=20,forks=1,review_status=SourceReviewStatus.SHORTLISTED)

def make_review(c):
    evidence=(EvidenceReference("ev-license",EvidenceKind.LICENSE_TEXT,"https://evidence.example/license","b"*64,NOW,"reviewer"),EvidenceReference("ev-source",EvidenceKind.SOURCE_METADATA,"https://evidence.example/source","c"*64,NOW,"reviewer"),EvidenceReference("ev-revision",EvidenceKind.SOURCE_REVISION,"https://evidence.example/revision","d"*64,NOW,"reviewer",source_revision=REV))
    provenance=ProvenanceReview(c.source_id,c.source_url,c.provider.value,c.external_id,"openai",REV,NOW,("ev-source","ev-revision"),revision_url=f"https://github.com/{c.external_id}/commit/{REV}")
    license_review=LicenseReview(source_id=c.source_id,reviewed_license="MIT",rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,decision=LicenseDecision.APPROVED,approved_uses=(ApprovedUse.MODEL_TRAINING,),evidence_ids=("ev-license",),obligations_reviewed=True,reported_license_reconciled=True,reviewer_id="reviewer",reviewed_at=NOW,rationale="Reviewed for this explicit training purpose.")
    return SourceComplianceReview(c.source_id,provenance,license_review,evidence,NOW)

class FakeFetcher:
    def __init__(self,payload=b"def useful_function():\n    return 'reproducible training sample'\n"): self.payload=payload; self.calls=[]
    def fetch(self,url,*,max_bytes): self.calls.append((url,max_bytes)); return self.payload

def rec(sid="s1",source="src1",content="def useful_function():\n    return 'reproducible training sample'\n"):
    return add_event(PipelineRecord(sid,"gitcode_corpus",source,REV,"https://github.com/owner/repo","review-1",content,raw_sha256=hashlib.sha256(content.encode()).hexdigest(),metadata=(("compliance_decision","gate_passed"),("governance_review_sha256","a"*64))),Stage.ACQUIRED,("test-approved-fixture",))

def test_pipeline_config_loads_and_round_trips():
    path=Path(__file__).resolve().parents[2]/"configs/dataset_pipeline_config.json"
    config=PipelineConfig.from_json(path.read_text())
    assert PipelineConfig.from_json(config.to_json())==config

def test_pipeline_config_rejects_unknown_fields():
    d=PipelineConfig().to_dict(); d["surprise"]=True
    with pytest.raises(ValueError,match="unknown"): PipelineConfig.from_json(json.dumps(d))

def test_pipeline_config_rejects_path_traversal():
    d=PipelineConfig().to_dict(); d["raw_store_path"]="../outside"
    with pytest.raises(ValueError,match="traversal"): PipelineConfig(**d)

def test_acquisition_requires_governance_gate():
    c=make_candidate(); f=FakeFetcher(); service=AcquisitionService(f)
    bad=replace(make_review(c),license=replace(make_review(c).license,decision=LicenseDecision.PENDING))
    with pytest.raises(AcquisitionDenied): service.acquire(c,bad,dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/openai/example/"+REV+"/README.md")
    assert not f.calls

def test_acquisition_fetches_only_after_gate_passes():
    c=make_candidate(); f=FakeFetcher(); service=AcquisitionService(f)
    item=service.acquire(c,make_review(c),dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/openai/example/"+REV+"/README.md")
    assert item.source_id==c.source_id and item.raw_sha256==hashlib.sha256(f.payload).hexdigest()
    assert item.stage_history[-1].stage is Stage.ACQUIRED and len(f.calls)==1

def test_acquisition_rejects_non_allowlisted_host_before_fetch():
    c=make_candidate(); f=FakeFetcher(); service=AcquisitionService(f)
    with pytest.raises(AcquisitionDenied,match="allow-list"): service.acquire(c,make_review(c),dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://example.com/data.txt")
    assert not f.calls

def test_acquisition_rejects_invalid_utf8():
    c=make_candidate(); service=AcquisitionService(FakeFetcher(b"\xff\xfe"))
    with pytest.raises(ValueError,match="UTF-8"): service.acquire(c,make_review(c),dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/openai/example/"+REV+"/x")

def test_acquisition_enforces_byte_limit():
    c=make_candidate(); service=AcquisitionService(FakeFetcher(b"x"*40),AcquisitionPolicy(max_bytes_per_sample=10))
    with pytest.raises(ValueError,match="size limit"): service.acquire(c,make_review(c),dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/openai/example/"+REV+"/x")

def test_raw_store_is_content_addressed_and_round_trips(tmp_path):
    store=RawDatasetStore(tmp_path); item=rec(); path=store.put(item)
    assert path.exists() and store.get(item.raw_sha256)==item.content.encode()
    assert store.put(item)==path

def test_raw_store_works_without_os_link(tmp_path,monkeypatch):
    # Android/Termux Python builds may not expose os.link. Storage must not depend on it.
    monkeypatch.delattr(os,"link",raising=False)
    item=rec("termux-compatible")
    store=RawDatasetStore(tmp_path)
    path=store.put(item)
    assert path.exists()
    assert store.get(item.raw_sha256)==item.content.encode("utf-8")


def test_raw_store_rejects_bad_digest(tmp_path):
    store=RawDatasetStore(tmp_path)
    with pytest.raises(ValueError): store.get("z"*64)

def test_cleaning_normalizes_newlines_unicode_and_trailing_space():
    item=rec(content="Cafe\u0301  \r\n\r\n\r\nreturn 1  ")
    cleaned=clean_record(item)
    assert "Café\n\nreturn 1"==cleaned.content
    assert cleaned.stage_history[-1].stage is Stage.CLEANED
    assert item.content!=cleaned.content

def test_cleaning_rejects_empty_result():
    with pytest.raises(ValueError,match="empty"): clean_record(rec(content=" \n \n "))

def test_quality_passes_normal_code():
    result=assess_quality(rec())
    assert result.quality_state is QualityState.PASSED

def test_quality_quarantines_private_key_material():
    result=assess_quality(rec(content="-----BEGIN PRIVATE KEY-----\n"+"A"*100))
    assert result.quality_state is QualityState.QUARANTINED
    assert "possible_secret_material_detected" in result.quality_reasons

@pytest.mark.parametrize("content",["tiny","!!!"*30,"line\n"*30])
def test_quality_rejects_low_quality_content(content):
    result=assess_quality(rec(content=content),QualityPolicy(min_characters=20,max_repeated_line_ratio=.5))
    assert result.quality_state is QualityState.REJECTED

def test_normalized_fingerprint_ignores_whitespace_and_case():
    assert normalized_fingerprint("Hello  WORLD\r\n") == normalized_fingerprint(" Hello WORLD ")

def test_deduplication_marks_later_duplicate_and_keeps_canonical():
    a=assess_quality(rec("a","src-a")); b=assess_quality(rec("b","src-b", "def useful_function(): return 'reproducible training sample'"))
    rows,groups=deduplicate((b,a))
    assert rows[0].sample_id=="a" and rows[1].duplicate_of=="a"
    assert groups=={"a":("b",)}

def test_classification_uses_path_extension():
    result=classify_record(rec(),path="src/example.py")
    assert result.programming_language=="python" and result.content_type=="source_code"

def test_classification_keeps_unknown_language_when_uncertain():
    result=classify_record(rec(content="This is an ordinary paragraph with no reliable language markers."))
    assert result.programming_language is None

def test_tokenizer_round_trip_and_fingerprint():
    tokenizer=ByteLevelBPETokenizer(); item=tokenize_record(rec(),tokenizer)
    assert tokenizer.decode(item.token_ids)==item.content
    assert len(item.tokenizer_fingerprint)==64

def test_tokenizer_max_tokens_is_enforced():
    with pytest.raises(ValueError,match="limit is"): tokenize_record(rec(),ByteLevelBPETokenizer(),max_tokens=2)

def test_split_is_deterministic_and_group_aware():
    items=(rec("a","source-a"),rec("b","source-a"),rec("c","source-b"),rec("d","source-c"))
    one=split_records(items,seed="fixed"); two=split_records(items,seed="fixed")
    assert [x.split for x in one]==[x.split for x in two]
    assert one[0].split==one[1].split

def test_split_rejects_ratios_not_summing_to_one():
    with pytest.raises(ValueError,match="sum to 1"): split_records((rec(),),train=.8,validation=.1,test=.2)

def test_validation_rejects_unassigned_and_unprocessed_record():
    with pytest.raises(DatasetValidationError,match="quality_not_passed"): validate_dataset((rec(),))

def test_validation_rejects_duplicate_ids():
    a=rec(); b=replace(a,content="another valid content string",content_sha256="",raw_sha256="")
    with pytest.raises(DatasetValidationError,match="duplicate_sample_id"): validate_dataset((a,b),require_tokenized=False,require_split=False,require_quality_pass=False)

def test_version_manifest_is_deterministic():
    tokenizer=ByteLevelBPETokenizer(); item=assess_quality(rec()); item=classify_record(item); item=tokenize_record(item,tokenizer); item=split_records((item,),train=1,validation=0,test=0)[0]
    manifest=build_manifest((item,),dataset_id="gitcode_corpus",pipeline_version="1.0.0",config_sha256="a"*64,tokenizer_sha256=tokenizer_fingerprint(tokenizer))
    assert manifest["dataset_version"]==build_manifest((item,),dataset_id="gitcode_corpus",pipeline_version="1.0.0",config_sha256="a"*64,tokenizer_sha256=tokenizer_fingerprint(tokenizer))["dataset_version"]

def test_version_write_is_immutable_and_idempotent(tmp_path):
    tokenizer=ByteLevelBPETokenizer(); item=assess_quality(rec()); item=classify_record(item); item=tokenize_record(item,tokenizer); item=split_records((item,),train=1,validation=0,test=0)[0]
    manifest=build_manifest((item,),dataset_id="gitcode_corpus",pipeline_version="1.0.0",config_sha256="a"*64,tokenizer_sha256=tokenizer_fingerprint(tokenizer))
    path=write_version(manifest,tmp_path); assert write_version(manifest,tmp_path)==path

def test_version_rejects_tampered_manifest(tmp_path):
    tokenizer=ByteLevelBPETokenizer(); item=assess_quality(rec()); item=classify_record(item); item=tokenize_record(item,tokenizer); item=split_records((item,),train=1,validation=0,test=0)[0]
    manifest=build_manifest((item,),dataset_id="gitcode_corpus",pipeline_version="1.0.0",config_sha256="a"*64,tokenizer_sha256=tokenizer_fingerprint(tokenizer)); manifest["record_count"]=99
    with pytest.raises(ValueError,match="digest"): write_version(manifest,tmp_path)

def test_end_to_end_pipeline_persists_raw_processed_and_versioned_artifacts(tmp_path):
    config=PipelineConfig(min_characters=10,train_ratio=1,validation_ratio=0,test_ratio=0)
    items=(rec("a","source-a"),rec("b","source-b", "def another_function():\n    return 'second distinct training sample'\n"))
    result=DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests").process(items)
    assert len(result["records"])==2
    assert Path(result["version_path"]).exists() and Path(result["processed_path"]).exists()
    assert len(list((tmp_path/"raw"/"objects").rglob("*")))>=2

def test_pipeline_rejects_empty_input(tmp_path):
    config=PipelineConfig()
    with pytest.raises(ValueError,match="at least one"): DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests").process(())

def test_pipeline_record_canonical_json_round_trip():
    item=rec(); assert PipelineRecord.from_json(item.to_json())==item
    assert item.to_json()==PipelineRecord.from_json(item.to_json()).to_json()

def test_pipeline_record_rejects_unknown_fields():
    data=rec().to_dict(); data["untracked_field"]=1
    with pytest.raises(PipelineError,match="unknown"): PipelineRecord.from_dict(data)

def test_pipeline_record_rejects_hash_mismatch():
    data=rec().to_dict(); data["content_sha256"]="0"*64
    with pytest.raises(PipelineError,match="mismatch"): PipelineRecord.from_dict(data)

def test_raw_store_rejects_sample_id_rebinding(tmp_path):
    store=RawDatasetStore(tmp_path); store.put(rec())
    changed=rec(content="different but valid content payload")
    with pytest.raises(IntegrityError,match="different raw content"): store.put(changed)

def test_deduplication_preserves_case_sensitive_code():
    a=assess_quality(replace(rec("a","src-a", "const Foo = 1; this is a sufficiently long sample"),content_type="source_code"))
    b=assess_quality(replace(rec("b","src-b", "const foo = 1; this is a sufficiently long sample"),content_type="source_code"))
    rows,groups=deduplicate((a,b))
    assert all(row.duplicate_of is None for row in rows) and groups=={}

def test_github_acquisition_requires_exact_repository_and_revision():
    c=make_candidate(); service=AcquisitionService(FakeFetcher())
    with pytest.raises(AcquisitionDenied,match="pin the exact"):
        service.acquire(c,make_review(c),dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/other/repo/"+REV+"/README.md")

def test_acquisition_records_governance_review_digest():
    c=make_candidate(); review=make_review(c)
    item=AcquisitionService(FakeFetcher()).acquire(c,review,dataset_id="gitcode_corpus",license_review_id="review-1",content_url="https://raw.githubusercontent.com/openai/example/"+REV+"/README.md")
    assert dict(item.metadata)["governance_review_sha256"]==review.digest()
    assert dict(item.metadata)["compliance_decision"]=="gate_passed"

def test_split_grouping_prevents_source_cross_split():
    items=tuple(rec(str(i),"same-source",f"A distinct source sample number {i} with enough meaningful text.") for i in range(20))
    result=split_records(items,train=.5,validation=.25,test=.25,seed="grouped")
    assert len({r.split for r in result})==1

def test_validation_rejects_cross_split_duplicate_content():
    tokenizer=ByteLevelBPETokenizer(); base=assess_quality(rec())
    a=tokenize_record(classify_record(base),tokenizer)
    b=replace(a,sample_id="s2",split=Split.TEST,stage_history=())
    a=replace(a,split=Split.TRAIN)
    with pytest.raises(DatasetValidationError,match="content_leakage"): validate_dataset((a,b),tokenizer=tokenizer)

def test_classifier_does_not_guess_natural_language_from_ascii():
    item=classify_record(rec(content="This paragraph is written in plain ASCII but its language has not been reviewed."))
    assert item.language is None

def test_cli_help_is_available(capsys):
    from datasets.pipeline.cli import build_parser
    parser=build_parser()
    assert "permission-gated" in parser.format_help()

def test_pipeline_writes_rejected_records_instead_of_silently_dropping(tmp_path):
    config=PipelineConfig(min_characters=20,train_ratio=1,validation_ratio=0,test_ratio=0)
    good=rec("good","source-good")
    bad=rec("bad","source-bad","too short")
    result=DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests").process((good,bad))
    assert [r.sample_id for r in result["records"]]==["good"]
    assert [r.sample_id for r in result["rejected_records"]]==["bad"]
    assert Path(result["rejected_path"]).read_text().count('"sample_id":"bad"')==1
    assert result["manifest"]["rejected_record_count"]==1

def test_validation_rejects_source_group_leakage():
    tokenizer=ByteLevelBPETokenizer()
    a=tokenize_record(classify_record(assess_quality(rec("a","same-source"))),tokenizer)
    b=tokenize_record(classify_record(assess_quality(rec("b","same-source","def another_function(): return 'distinct content sample here'"))),tokenizer)
    a=replace(a,split=Split.TRAIN); b=replace(b,split=Split.TEST)
    with pytest.raises(DatasetValidationError,match="split_group_leakage"): validate_dataset((a,b),tokenizer=tokenizer)

def test_pipeline_config_rejects_boolean_integer_fields():
    data=PipelineConfig().to_dict(); data["max_bytes_per_sample"]=True
    with pytest.raises(ValueError,match="integer"): PipelineConfig(**data)

def test_pipeline_config_rejects_boolean_split_ratios():
    data=PipelineConfig().to_dict(); data["train_ratio"]=True
    with pytest.raises(ValueError,match="numeric"): PipelineConfig(**data)

def test_cleaning_preserves_source_code_whitespace_and_unicode_exactly():
    source="def f():\n    value = '''first\r\n\r\nlast'''  \r\n    return value\r\n"
    item=replace(rec(content=source),content_type="source_code")
    cleaned=clean_record(item)
    assert cleaned.content==source
    assert "source_code_preserved_without_rewrite" in cleaned.stage_history[-1].details

def test_source_code_deduplication_is_exact_not_whitespace_normalized():
    a=replace(rec("a","src-a","def f():\n    return 1"),content_type="source_code")
    b=replace(rec("b","src-b","def f(): return 1"),content_type="source_code")
    rows,groups=deduplicate((a,b))
    assert all(x.duplicate_of is None for x in rows) and groups=={}

def test_quality_quarantines_possible_personal_email():
    item=rec(content="This is a sufficiently long example containing person@example.com in the text.")
    result=assess_quality(item)
    assert result.quality_state is QualityState.QUARANTINED
    assert "possible_personal_data_detected" in result.quality_reasons

def test_quality_can_disable_personal_data_heuristics_explicitly():
    item=rec(content="This is a sufficiently long example containing person@example.com in the text.")
    result=assess_quality(item,QualityPolicy(scan_possible_personal_data=False))
    assert result.quality_state is QualityState.PASSED

def test_quality_policy_rejects_boolean_character_limits():
    with pytest.raises(ValueError,match="integers"): QualityPolicy(min_characters=True)

def test_end_to_end_pipeline_rejects_record_without_governance_attestation(tmp_path):
    item=replace(rec(),metadata=(),stage_history=())
    config=PipelineConfig(train_ratio=1,validation_ratio=0,test_ratio=0)
    pipeline=DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests")
    with pytest.raises(ValueError,match="governance attestation"): pipeline.process((item,))

def test_end_to_end_pipeline_rejects_record_without_acquisition_event(tmp_path):
    item=replace(rec(),stage_history=())
    config=PipelineConfig(train_ratio=1,validation_ratio=0,test_ratio=0)
    pipeline=DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests")
    with pytest.raises(ValueError,match="acquisition event"): pipeline.process((item,))

def test_pipeline_versions_all_rejected_batch_without_losing_rejections(tmp_path):
    config=PipelineConfig(min_characters=50,train_ratio=1,validation_ratio=0,test_ratio=0)
    result=DatasetPipeline(raw_store=tmp_path/"raw",tokenizer=ByteLevelBPETokenizer(),config=config,processed_root=tmp_path/"processed",manifests_root=tmp_path/"manifests").process((rec("bad","source-bad","short"),))
    assert result["records"]==()
    assert len(result["rejected_records"])==1
    assert result["manifest"]["record_count"]==0
    assert result["manifest"]["rejected_record_count"]==1
    assert Path(result["rejected_path"]).read_text(encoding="utf-8")
    assert Path(result["processed_path"]).read_text(encoding="utf-8")==""

def test_documentation_deduplication_preserves_line_break_semantics():
    a=replace(rec("a","src-a","heading\ncode block"),content_type="documentation")
    b=replace(rec("b","src-b","heading code block"),content_type="documentation")
    rows,groups=deduplicate((a,b))
    assert all(r.duplicate_of is None for r in rows) and groups=={}

def test_dataset_manifest_retains_governance_review_digest():
    tokenizer=ByteLevelBPETokenizer(); item=assess_quality(rec()); item=classify_record(item); item=tokenize_record(item,tokenizer); item=split_records((item,),train=1,validation=0,test=0)[0]
    manifest=build_manifest((item,),dataset_id="gitcode_corpus",pipeline_version="1.0.0",config_sha256="a"*64,tokenizer_sha256=tokenizer_fingerprint(tokenizer))
    assert manifest["records"][0]["governance_review_sha256"]=="a"*64
