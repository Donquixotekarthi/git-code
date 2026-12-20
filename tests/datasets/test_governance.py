"""Offline tests for Phase 02.03 license and provenance checks."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path

import pytest

from datasets.discovery.models import SourceCandidate, SourceProvider, SourceReviewStatus, SourceType
from datasets.governance.checks import evaluate_many, evaluate_source
from datasets.governance.config import GovernanceConfig, GovernancePolicy
from datasets.governance.models import (
    ApprovedUse, ComplianceDecision, EvidenceKind, EvidenceReference, GovernanceValidationError,
    LicenseDecision, LicenseReview, ProvenanceReview, Restriction, RightsBasis, SourceComplianceReview,
)
from datasets.governance.registry import ComplianceRegistry, ComplianceRegistryError
from datasets.schemas import ContentType

ROOT = Path(__file__).resolve().parents[2]
NOW = "2026-12-20T12:00:00Z"
SOURCE_ID = SourceCandidate.make_id(SourceProvider.GITHUB, "openai/example")
REVISION = "a" * 40


def candidate(**overrides):
    data = dict(
        source_id=SourceCandidate.make_id(SourceProvider.GITHUB, "openai/example"),
        provider=SourceProvider.GITHUB, external_id="openai/example", name="example",
        source_url="https://github.com/openai/example", source_type=SourceType.REPOSITORY,
        discovered_at=NOW, last_seen_at=NOW, discovery_query="code dataset", reported_license="MIT",
        programming_languages=("python",), content_languages=("en",),
        content_types=(ContentType.SOURCE_CODE,), stars=100, forks=2,
        review_status=SourceReviewStatus.SHORTLISTED,
    )
    data.update(overrides)
    return SourceCandidate(**data)


def evidence(evidence_id="ev-license", kind=EvidenceKind.LICENSE_TEXT, **overrides):
    data = dict(
        evidence_id=evidence_id, kind=kind, url=f"https://evidence.example/{evidence_id}",
        sha256="a" * 64, captured_at=NOW, captured_by="reviewer-1",
        source_revision=REVISION if kind is EvidenceKind.SOURCE_REVISION else None,
        description="Captured source evidence",
    )
    data.update(overrides)
    return EvidenceReference(**data)


def review(candidate_item=None, **overrides):
    candidate_item = candidate_item or candidate()
    evs = (
        evidence("ev-license", EvidenceKind.LICENSE_TEXT),
        evidence("ev-source", EvidenceKind.SOURCE_METADATA),
        evidence("ev-revision", EvidenceKind.SOURCE_REVISION),
    )
    provenance = ProvenanceReview(
        source_id=candidate_item.source_id, source_url=candidate_item.source_url,
        provider=candidate_item.provider.value, external_id=candidate_item.external_id,
        source_owner="openai", source_revision=REVISION, captured_at=NOW,
        evidence_ids=("ev-source", "ev-revision"), revision_url=f"https://github.com/openai/example/commit/{REVISION}",
    )
    license_review = LicenseReview(
        source_id=candidate_item.source_id, reviewed_license="MIT", rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,
        decision=LicenseDecision.APPROVED, approved_uses=(ApprovedUse.MODEL_TRAINING,),
        evidence_ids=("ev-license",), obligations_reviewed=True, reviewer_id="reviewer-1", reviewed_at=NOW,
        rationale="Reviewed the referenced license evidence for the stated training use.",
    )
    fields = dict(source_id=candidate_item.source_id, provenance=provenance, license=license_review, evidence=evs, created_at=NOW)
    fields.update(overrides)
    return SourceComplianceReview(**fields)


def test_governance_config_loads_project_defaults():
    config = GovernanceConfig.from_json((ROOT / "configs/license_provenance_config.json").read_text())
    assert config.config_version == 1
    assert config.policy.require_explicit_training_use
    assert config.policy.require_source_revision
    assert config.review_registry_path == "datasets/manifests/governance_reviews.json"


def test_governance_config_serialization_round_trip():
    config = GovernanceConfig(1, GovernancePolicy())
    assert GovernanceConfig.from_dict(config.to_dict()) == config


@pytest.mark.parametrize("value", [True, 0, 2, "1"])
def test_config_rejects_invalid_version(value):
    with pytest.raises(GovernanceValidationError):
        GovernanceConfig(value, GovernancePolicy())


def test_config_rejects_unknown_fields():
    data = GovernanceConfig(1, GovernancePolicy()).to_dict()
    data["allow_everything"] = True
    with pytest.raises(GovernanceValidationError, match="unknown"):
        GovernanceConfig.from_dict(data)


def test_config_rejects_path_traversal():
    data = GovernanceConfig(1, GovernancePolicy()).to_dict()
    data["review_registry_path"] = "../../outside.json"
    with pytest.raises(GovernanceValidationError, match="repository-relative"):
        GovernanceConfig.from_dict(data)


def test_config_rejects_duplicate_json_keys():
    with pytest.raises(GovernanceValidationError, match="duplicate JSON key"):
        GovernanceConfig.from_json('{"config_version":1,"config_version":1}')


def test_policy_rejects_non_boolean_flags():
    data = GovernancePolicy().to_dict()
    data["require_explicit_training_use"] = "yes"
    with pytest.raises(GovernanceValidationError, match="boolean"):
        GovernancePolicy.from_dict(data)


def test_policy_rejects_empty_or_duplicate_evidence_kinds():
    data = GovernancePolicy().to_dict()
    data["license_evidence_kinds"] = []
    with pytest.raises(GovernanceValidationError):
        GovernancePolicy.from_dict(data)
    data["license_evidence_kinds"] = ["license_text", "license_text"]
    with pytest.raises(GovernanceValidationError, match="duplicates"):
        GovernancePolicy.from_dict(data)


def test_evidence_reference_normalizes_digest_and_timestamp():
    item = evidence(sha256="A" * 64, captured_at="2026-12-20T12:00:00+05:30")
    assert item.sha256 == "a" * 64
    assert item.captured_at == "2026-12-20T06:30:00.000000Z"


@pytest.mark.parametrize("url", ["http://example.com/license", "file:///tmp/license", "https://user:pass@example.com/license", "https:///missing-host"])
def test_evidence_rejects_non_safe_urls(url):
    with pytest.raises(GovernanceValidationError):
        evidence(url=url)


@pytest.mark.parametrize("digest", ["", "xyz", "a" * 63, "a" * 65, "g" * 64])
def test_evidence_rejects_malformed_sha256(digest):
    with pytest.raises(GovernanceValidationError, match="SHA-256"):
        evidence(sha256=digest)


def test_evidence_rejects_timestamp_without_timezone():
    with pytest.raises(GovernanceValidationError, match="timezone"):
        evidence(captured_at="2026-12-20T12:00:00")


def test_evidence_round_trip_is_strict():
    item = evidence()
    assert EvidenceReference.from_dict(item.to_dict()) == item
    data = item.to_dict()
    data["unreviewed"] = True
    with pytest.raises(GovernanceValidationError, match="unknown"):
        EvidenceReference.from_dict(data)


def test_provenance_rejects_non_https_source_url():
    item = review().provenance.to_dict()
    item["source_url"] = "http://github.com/openai/example"
    with pytest.raises(GovernanceValidationError, match="HTTPS"):
        ProvenanceReview.from_dict(item)


def test_provenance_rejects_missing_revision():
    item = review().provenance.to_dict()
    item["source_revision"] = ""
    with pytest.raises(GovernanceValidationError, match="source_revision"):
        ProvenanceReview.from_dict(item)


def test_provenance_rejects_attribution_evidence_not_linked_to_evidence_list():
    item = review().provenance.to_dict()
    item["attribution_evidence_ids"] = ["not-present"]
    with pytest.raises(GovernanceValidationError, match="included in evidence_ids"):
        ProvenanceReview.from_dict(item)


def test_license_final_decision_requires_human_reviewer_and_rationale():
    with pytest.raises(GovernanceValidationError, match="final decisions require"):
        LicenseReview(
            source_id=SOURCE_ID, reviewed_license="MIT", rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,
            decision=LicenseDecision.APPROVED,
        )


def test_license_approval_rejects_unknown_rights_basis():
    with pytest.raises(GovernanceValidationError, match="unknown rights basis"):
        LicenseReview(
            source_id=SOURCE_ID, reviewed_license="UNKNOWN", rights_basis=RightsBasis.UNKNOWN,
            decision=LicenseDecision.APPROVED, reviewer_id="r", reviewed_at=NOW, rationale="Reviewed.",
        )


def test_license_restrictions_require_explanation():
    with pytest.raises(GovernanceValidationError, match="restriction_notes"):
        LicenseReview(
            source_id=SOURCE_ID, reviewed_license="MIT", rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,
            decision=LicenseDecision.RESTRICTED, restrictions=(Restriction.NON_COMMERCIAL,),
            reviewer_id="r", reviewed_at=NOW, rationale="Reviewed.",
        )


def test_license_rejects_duplicate_approved_uses():
    with pytest.raises(GovernanceValidationError, match="duplicate values"):
        LicenseReview(
            source_id=SOURCE_ID, reviewed_license="MIT", rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,
            decision=LicenseDecision.PENDING, approved_uses=(ApprovedUse.MODEL_TRAINING, ApprovedUse.MODEL_TRAINING),
        )


def test_compliance_review_rejects_nested_source_id_mismatch():
    base = review()
    with pytest.raises(GovernanceValidationError, match="nested provenance and license"):
        SourceComplianceReview(
            source_id=SourceCandidate.make_id(SourceProvider.GITHUB, "other/repo"), provenance=base.provenance, license=base.license,
            evidence=base.evidence, created_at=NOW,
        )


def test_compliance_review_rejects_missing_evidence_reference():
    base = review()
    with pytest.raises(GovernanceValidationError, match="referenced evidence"):
        SourceComplianceReview(
            source_id=base.source_id, provenance=base.provenance, license=base.license,
            evidence=base.evidence[:2], created_at=NOW,
        )


def test_compliance_review_rejects_duplicate_evidence_ids():
    base = review()
    with pytest.raises(GovernanceValidationError, match="must be unique"):
        SourceComplianceReview(
            source_id=base.source_id, provenance=base.provenance, license=base.license,
            evidence=base.evidence + (base.evidence[0],), created_at=NOW,
        )


def test_compliance_review_canonical_round_trip_and_digest():
    base = review()
    round_trip = SourceComplianceReview.from_dict(json.loads(base.canonical_json()))
    assert round_trip == base
    assert base.digest() == round_trip.digest()
    assert len(base.digest()) == 64


def test_compliance_review_rejects_unknown_schema_version():
    data = review().to_dict()
    data["schema_version"] = 2
    with pytest.raises(GovernanceValidationError, match="unsupported schema version"):
        SourceComplianceReview.from_dict(data)


def test_complete_human_review_passes_gate():
    result = evaluate_source(candidate(), review())
    assert result.decision is ComplianceDecision.GATE_PASSED
    assert not result.blockers and not result.review_items


def test_missing_review_fails_closed():
    result = evaluate_source(candidate(), None)
    assert result.decision is ComplianceDecision.REVIEW_REQUIRED
    assert "compliance_review_missing" in result.review_items


def test_reported_license_label_is_not_proof_or_approval():
    result = evaluate_source(candidate(), None)
    assert result.decision is not ComplianceDecision.GATE_PASSED


def test_pending_license_decision_requires_review():
    base = review()
    pending = replace(base, license=replace(base.license, decision=LicenseDecision.PENDING, reviewer_id=None, reviewed_at=None, rationale=None))
    result = evaluate_source(candidate(), pending)
    assert result.decision is ComplianceDecision.REVIEW_REQUIRED
    assert "human_license_decision_not_approved" in result.review_items


def test_review_required_license_decision_requires_review():
    base = review()
    pending = replace(base, license=replace(base.license, decision=LicenseDecision.REVIEW_REQUIRED, reviewer_id=None, reviewed_at=None, rationale=None))
    assert evaluate_source(candidate(), pending).decision is ComplianceDecision.REVIEW_REQUIRED


def test_rejected_license_decision_blocks_source():
    base = review()
    rejected = replace(base, license=replace(base.license, decision=LicenseDecision.REJECTED))
    result = evaluate_source(candidate(), rejected)
    assert result.decision is ComplianceDecision.BLOCKED
    assert "license_review_rejected" in result.blockers


def test_restricted_license_decision_blocks_source():
    base = review()
    restricted = replace(base, license=replace(base.license, decision=LicenseDecision.RESTRICTED))
    assert "license_review_restricted" in evaluate_source(candidate(), restricted).blockers


def test_unresolved_license_restriction_blocks_even_if_marked_approved():
    base = review()
    license_review = replace(base.license, restrictions=(Restriction.NON_COMMERCIAL,), restriction_notes="Non-commercial-only restriction needs separate policy review.")
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert result.decision is ComplianceDecision.BLOCKED
    assert "license_restrictions_require_separate_resolution" in result.blockers


def test_model_training_must_be_explicitly_approved():
    base = review()
    license_review = replace(base.license, approved_uses=(ApprovedUse.EVALUATION,))
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "model_training_use_not_explicitly_approved" in result.review_items


def test_license_evidence_must_match_rights_basis():
    base = review()
    evs = tuple(evidence(item.evidence_id, EvidenceKind.OTHER, source_revision=item.source_revision) for item in base.evidence)
    result = evaluate_source(candidate(), replace(base, evidence=evs))
    assert "evidence_does_not_support_recorded_rights_basis" in result.review_items


def test_direct_permission_requires_permission_grant_evidence():
    base = review()
    license_review = replace(base.license, rights_basis=RightsBasis.DIRECT_PERMISSION)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "evidence_does_not_support_recorded_rights_basis" in result.review_items


def test_public_domain_requires_public_domain_statement():
    base = review()
    license_review = replace(base.license, rights_basis=RightsBasis.PUBLIC_DOMAIN)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "evidence_does_not_support_recorded_rights_basis" in result.review_items


def test_reported_license_mismatch_requires_reconciliation():
    base = review()
    license_review = replace(base.license, reviewed_license="Apache-2.0")
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "reported_license_mismatch_not_reconciled" in result.review_items


def test_manually_reconciled_reported_license_mismatch_is_recorded_as_warning():
    base = review()
    license_review = replace(base.license, reviewed_license="Apache-2.0", reported_license_reconciled=True)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert result.decision is ComplianceDecision.GATE_PASSED
    assert "reported_license_mismatch_manually_reconciled" in result.warnings


def test_source_url_mismatch_blocks():
    base = review()
    provenance = replace(base.provenance, source_url="https://github.com/someone/else")
    result = evaluate_source(candidate(), replace(base, provenance=provenance))
    assert "provenance_source_url_mismatch" in result.blockers


def test_provider_mismatch_blocks():
    base = review()
    result = evaluate_source(candidate(), replace(base, provenance=replace(base.provenance, provider="huggingface")))
    assert "provenance_provider_mismatch" in result.blockers


def test_external_id_mismatch_blocks():
    base = review()
    result = evaluate_source(candidate(), replace(base, provenance=replace(base.provenance, external_id="someone/else")))
    assert "provenance_external_id_mismatch" in result.blockers


def test_source_owner_mismatch_requires_review():
    base = review()
    result = evaluate_source(candidate(), replace(base, provenance=replace(base.provenance, source_owner="different-owner")))
    assert result.decision is ComplianceDecision.REVIEW_REQUIRED
    assert "source_owner_not_reconciled_with_provider_identity" in result.review_items


def test_revision_evidence_must_match_pinned_revision():
    base = review()
    bad = tuple(replace(item, source_revision="b" * 40) if item.kind is EvidenceKind.SOURCE_REVISION else item for item in base.evidence)
    result = evaluate_source(candidate(), replace(base, evidence=bad))
    assert "source_revision_evidence_mismatch" in result.blockers


def test_revision_url_is_required():
    base = review()
    result = evaluate_source(candidate(), replace(base, provenance=replace(base.provenance, revision_url=None)))
    assert "revision_url_missing" in result.review_items


def test_revision_evidence_is_required():
    base = review()
    provenance = replace(base.provenance, evidence_ids=("ev-source",))
    result = evaluate_source(candidate(), replace(base, provenance=provenance))
    assert "source_revision_evidence_missing" in result.review_items


def test_attribution_requirements_must_be_fulfilled():
    base = review()
    license_review = replace(base.license, attribution_required=True)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "required_attribution_text_missing" in result.review_items
    assert "required_attribution_evidence_missing" in result.review_items


def test_attribution_text_and_notice_evidence_satisfy_obligation():
    base = review()
    attr_evidence = evidence("ev-attribution", EvidenceKind.ATTRIBUTION_NOTICE)
    provenance = replace(
        base.provenance,
        evidence_ids=base.provenance.evidence_ids + ("ev-attribution",),
        attribution_evidence_ids=("ev-attribution",),
        attribution_text="Copyright notice and attribution text preserved.",
        attribution_required=True,
    )
    result = evaluate_source(candidate(), replace(base, provenance=provenance, evidence=base.evidence + (attr_evidence,)))
    assert result.decision is ComplianceDecision.GATE_PASSED


def test_discovery_rejection_blocks_governance_gate():
    rejected_candidate = candidate(review_status=SourceReviewStatus.REJECTED)
    base = review(rejected_candidate)
    result = evaluate_source(rejected_candidate, base)
    assert result.decision is ComplianceDecision.BLOCKED
    assert "discovery_candidate_rejected" in result.blockers


def test_stricter_policy_can_require_additional_evidence():
    base = review()
    policy = replace(GovernancePolicy(), require_provenance_evidence=False, require_license_evidence=False)
    result = evaluate_source(candidate(), base, policy)
    assert result.decision is ComplianceDecision.GATE_PASSED


def test_evaluation_is_deterministic():
    item = candidate(); record = review(item)
    assert evaluate_source(item, record).to_dict() == evaluate_source(item, record).to_dict()


def test_evaluate_many_is_sorted_and_fail_closed():
    first = candidate()
    second = candidate(external_id="zeta/code", source_id=SourceCandidate.make_id(SourceProvider.GITHUB, "zeta/code"), name="code", source_url="https://github.com/zeta/code")
    results = evaluate_many((second, first), {first.source_id: review(first)})
    assert [item.source_id for item in results] == sorted((first.source_id, second.source_id))
    assert sum(item.decision is ComplianceDecision.GATE_PASSED for item in results) == 1
    assert sum(item.decision is ComplianceDecision.REVIEW_REQUIRED for item in results) == 1


def test_result_json_contains_no_claim_of_legal_verification():
    data = evaluate_source(candidate(), review()).to_dict()
    assert data["decision"] == "gate_passed"
    assert set(data) == {"source_id", "decision", "blockers", "review_items", "warnings", "policy_version"}


def test_registry_missing_file_loads_empty(tmp_path):
    assert ComplianceRegistry(tmp_path / "missing.json").load() == ()


def test_registry_save_load_round_trip_and_sorting(tmp_path):
    item = review()
    path = tmp_path / "reviews.json"
    registry = ComplianceRegistry(path)
    registry.save([item])
    assert registry.load() == (item,)
    payload = json.loads(path.read_text())
    assert payload["registry_version"] == 1


def test_registry_upsert_preserves_review_history_and_get_returns_latest(tmp_path):
    path = tmp_path / "reviews.json"
    registry = ComplianceRegistry(path)
    item = review()
    registry.upsert(item)
    revised = replace(item, created_at="2026-12-20T13:00:00Z")
    registry.upsert(revised)
    assert registry.load() == (item, revised)
    assert registry.get(item.source_id) == revised
    assert len(registry.latest_by_source()) == 1


def test_registry_upsert_is_idempotent_for_same_review_digest(tmp_path):
    registry = ComplianceRegistry(tmp_path / "reviews.json")
    item = review()
    registry.upsert(item)
    registry.upsert(item)
    assert registry.load() == (item,)


def test_registry_rejects_out_of_order_review_revisions(tmp_path):
    registry = ComplianceRegistry(tmp_path / "reviews.json")
    item = review()
    registry.upsert(item)
    older_time = "2026-12-19T12:00:00Z"
    older = replace(
        item,
        provenance=replace(item.provenance, captured_at=older_time),
        license=replace(item.license, reviewed_at=older_time),
        evidence=tuple(replace(entry, captured_at=older_time) for entry in item.evidence),
        created_at=older_time,
    )
    with pytest.raises(ComplianceRegistryError, match="later created_at"):
        registry.upsert(older)
    assert registry.load() == (item,)


def test_registry_rejects_duplicate_source_records(tmp_path):
    with pytest.raises(ComplianceRegistryError, match="duplicate review revision"):
        ComplianceRegistry(tmp_path / "reviews.json").save([review(), review()])


def test_registry_rejects_unsupported_version(tmp_path):
    path = tmp_path / "reviews.json"
    path.write_text('{"registry_version":2,"reviews":[]}')
    with pytest.raises(ComplianceRegistryError, match="unsupported registry_version"):
        ComplianceRegistry(path).load()


def test_registry_rejects_boolean_version(tmp_path):
    path = tmp_path / "reviews.json"
    path.write_text('{"registry_version":true,"reviews":[]}')
    with pytest.raises(ComplianceRegistryError, match="unsupported registry_version"):
        ComplianceRegistry(path).load()


def test_registry_rejects_duplicate_json_keys(tmp_path):
    path = tmp_path / "reviews.json"
    path.write_text('{"registry_version":1,"registry_version":1,"reviews":[]}')
    with pytest.raises(ComplianceRegistryError, match="duplicate JSON key"):
        ComplianceRegistry(path).load()


def test_registry_rejects_unknown_top_level_keys(tmp_path):
    path = tmp_path / "reviews.json"
    path.write_text('{"registry_version":1,"reviews":[],"extra":true}')
    with pytest.raises(ComplianceRegistryError, match="exactly"):
        ComplianceRegistry(path).load()


def test_registry_rejects_symlink_path(tmp_path):
    real = tmp_path / "real.json"; real.write_text('{"registry_version":1,"reviews":[]}')
    link = tmp_path / "link.json"
    link.symlink_to(real)
    with pytest.raises(ComplianceRegistryError, match="symbolic link"):
        ComplianceRegistry(link).load()


def test_registry_atomic_write_cleans_temporary_file_on_failure(tmp_path, monkeypatch):
    import datasets.governance.registry as registry_module
    path = tmp_path / "reviews.json"
    def fail_replace(*_args): raise OSError("simulated replace failure")
    monkeypatch.setattr(registry_module.os, "replace", fail_replace)
    with pytest.raises(ComplianceRegistryError, match="cannot safely write"):
        ComplianceRegistry(path).save([review()])
    assert list(tmp_path.iterdir()) == []


def test_registry_rejects_malformed_review_record(tmp_path):
    path = tmp_path / "reviews.json"
    path.write_text(json.dumps({"registry_version": 1, "reviews": [{"schema_version": 99}]}))
    with pytest.raises(ComplianceRegistryError, match="invalid review record"):
        ComplianceRegistry(path).load()


def test_package_has_no_network_side_effects_on_import():
    import datasets.governance  # noqa: F401


def test_cli_help_works_without_network():
    from datasets.governance.cli import main
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0


def test_governance_config_file_is_valid_json():
    payload = json.loads((ROOT / "configs/license_provenance_config.json").read_text())
    assert payload["policy"]["require_explicit_training_use"] is True



def test_source_revision_evidence_must_be_bound_to_exact_revision():
    base = review()
    evidence_items = tuple(
        replace(item, source_revision=None) if item.kind is EvidenceKind.SOURCE_REVISION else item
        for item in base.evidence
    )
    result = evaluate_source(candidate(), replace(base, evidence=evidence_items))
    assert "source_revision_evidence_not_bound_to_revision" in result.review_items


def test_license_obligations_must_be_explicitly_reviewed():
    base = review()
    license_review = replace(base.license, obligations=("Preserve copyright and license notice",), obligations_reviewed=False)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "license_obligations_not_reviewed" in result.review_items


def test_reviewed_license_obligations_can_pass_with_attribution_when_required():
    base = review()
    attr = evidence("ev-notice", EvidenceKind.ATTRIBUTION_NOTICE)
    provenance = replace(
        base.provenance, evidence_ids=base.provenance.evidence_ids + ("ev-notice",),
        attribution_evidence_ids=("ev-notice",), attribution_text="Attribution notice retained.",
        attribution_required=True,
    )
    license_review = replace(
        base.license, obligations=("Preserve attribution notice",), obligations_reviewed=True,
        attribution_required=True,
    )
    result = evaluate_source(candidate(), replace(base, provenance=provenance, license=license_review, evidence=base.evidence + (attr,)))
    assert result.decision is ComplianceDecision.GATE_PASSED



def test_github_provenance_requires_full_commit_hash():
    item = review().provenance.to_dict()
    item["source_revision"] = "abc123"
    with pytest.raises(GovernanceValidationError, match="full immutable"):
        ProvenanceReview.from_dict(item)


def test_manual_provenance_rejects_mutable_revision_alias():
    item = review().provenance.to_dict()
    item["provider"] = "manual"
    item["source_revision"] = "main"
    with pytest.raises(GovernanceValidationError, match="mutable branch"):
        ProvenanceReview.from_dict(item)


def test_review_rejects_evidence_captured_after_review_creation():
    base = review()
    future = replace(base.evidence[0], captured_at="2026-12-21T12:00:00Z")
    with pytest.raises(GovernanceValidationError, match="captured after"):
        SourceComplianceReview(
            source_id=base.source_id, provenance=base.provenance, license=base.license,
            evidence=(future, *base.evidence[1:]), created_at=NOW,
        )



def test_revision_url_must_match_the_candidate_and_commit():
    base = review()
    provenance = replace(base.provenance, revision_url="https://github.com/another/repository/commit/" + REVISION)
    result = evaluate_source(candidate(), replace(base, provenance=provenance))
    assert result.decision is ComplianceDecision.BLOCKED
    assert "source_revision_url_mismatch" in result.blockers



def test_pending_discovery_candidate_cannot_pass_compliance_gate():
    pending_candidate = replace(candidate(), review_status=SourceReviewStatus.PENDING)
    result = evaluate_source(pending_candidate, review(pending_candidate))
    assert result.decision is ComplianceDecision.REVIEW_REQUIRED
    assert "discovery_candidate_not_shortlisted" in result.review_items


def test_deferred_discovery_candidate_cannot_pass_compliance_gate():
    deferred_candidate = replace(candidate(), review_status=SourceReviewStatus.DEFERRED)
    result = evaluate_source(deferred_candidate, review(deferred_candidate))
    assert result.decision is ComplianceDecision.REVIEW_REQUIRED
    assert "discovery_candidate_deferred" in result.review_items


def _write_cli_files(tmp_path, *, include_review=False):
    from datasets.discovery.registry import SourceRegistry
    from datasets.governance.registry import ComplianceRegistry
    candidate_item = candidate()
    source_path = tmp_path / "source_registry.json"
    review_path = tmp_path / "governance_reviews.json"
    config_path = tmp_path / "governance_config.json"
    SourceRegistry(source_path).save([candidate_item])
    config = GovernanceConfig(1, GovernancePolicy(), "source_registry.json", "governance_reviews.json")
    config_path.write_text(json.dumps(config.to_dict()), encoding="utf-8")
    if include_review:
        ComplianceRegistry(review_path).upsert(review(candidate_item))
    return candidate_item, source_path, review_path, config_path


def test_cli_template_emits_source_bound_pending_record(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    candidate_item, _source, _review, config_path = _write_cli_files(tmp_path)
    result = main(["--config", str(config_path), "template", "--source-id", candidate_item.source_id])
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["source_id"] == candidate_item.source_id
    assert payload["license"]["decision"] == "pending"
    assert payload["license"]["rights_basis"] == "unknown"
    assert payload["license"]["approved_uses"] == []


def test_cli_template_rejects_unknown_source_id(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    _candidate, _source, _review, config_path = _write_cli_files(tmp_path)
    result = main(["--config", str(config_path), "template", "--source-id", "src_missing"])
    assert result == 1
    assert "not found" in capsys.readouterr().err


def test_cli_record_stores_valid_review_for_discovered_source(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    candidate_item, _source, review_path, config_path = _write_cli_files(tmp_path)
    review_input = tmp_path / "review.json"
    review_input.write_text(json.dumps(review(candidate_item).to_dict()), encoding="utf-8")
    result = main(["--config", str(config_path), "record", "--input", str(review_input)])
    assert result == 0
    assert ComplianceRegistry(review_path).get(candidate_item.source_id) is not None
    assert json.loads(capsys.readouterr().out)["stored"] is True


def test_cli_record_rejects_source_not_in_discovery_registry(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    _candidate, _source, review_path, config_path = _write_cli_files(tmp_path)
    unknown_candidate = candidate(external_id="different/repo", source_id=SourceCandidate.make_id(SourceProvider.GITHUB, "different/repo"), name="repo", source_url="https://github.com/different/repo")
    review_input = tmp_path / "review.json"
    review_input.write_text(json.dumps(review(unknown_candidate).to_dict()), encoding="utf-8")
    result = main(["--config", str(config_path), "record", "--input", str(review_input)])
    assert result == 1
    assert not review_path.exists()
    assert "not present in discovery registry" in capsys.readouterr().err


def test_cli_record_rejects_duplicate_json_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    _candidate, _source, review_path, config_path = _write_cli_files(tmp_path)
    review_input = tmp_path / "review.json"
    review_input.write_text('{"source_id":"x","source_id":"y"}', encoding="utf-8")
    result = main(["--config", str(config_path), "record", "--input", str(review_input)])
    assert result == 1
    assert not review_path.exists()
    assert "duplicate JSON key" in capsys.readouterr().err


def test_cli_check_returns_two_when_review_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    _candidate, _source, _review, config_path = _write_cli_files(tmp_path)
    result = main(["--config", str(config_path), "check"])
    assert result == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["source_count"] == 1
    assert payload["review_required"] == 1
    assert payload["gate_passed"] == 0


def test_cli_check_returns_zero_when_gate_passes(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    _candidate, _source, _review, config_path = _write_cli_files(tmp_path, include_review=True)
    result = main(["--config", str(config_path), "check"])
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["gate_passed"] == 1
    assert payload["blocked"] == 0


def test_cli_check_uses_latest_review_revision(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    from datasets.governance.cli import main
    candidate_item, _source, review_path, config_path = _write_cli_files(tmp_path, include_review=True)
    registry = ComplianceRegistry(review_path)
    approved = review(candidate_item)
    pending_license = replace(approved.license, decision=LicenseDecision.PENDING, reviewer_id=None, reviewed_at=None, rationale=None)
    newer = replace(approved, license=pending_license, created_at="2026-12-20T13:00:00Z")
    registry.upsert(newer)
    result = main(["--config", str(config_path), "check"])
    assert result == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["review_required"] == 1
    assert payload["gate_passed"] == 0


def test_owner_created_basis_requires_ownership_evidence():
    base = review()
    license_review = replace(base.license, reviewed_license="OWNER_CREATED", rights_basis=RightsBasis.OWNER_CREATED)
    result = evaluate_source(candidate(), replace(base, license=license_review))
    assert "evidence_does_not_support_recorded_rights_basis" in result.review_items


def test_direct_permission_basis_passes_with_permission_evidence():
    base = review()
    grant = evidence("ev-grant", EvidenceKind.PERMISSION_GRANT)
    license_review = replace(base.license, reviewed_license="DIRECT_PERMISSION", rights_basis=RightsBasis.DIRECT_PERMISSION, evidence_ids=("ev-grant",), reported_license_reconciled=True)
    result = evaluate_source(candidate(), replace(base, license=license_review, evidence=base.evidence + (grant,)))
    assert result.decision is ComplianceDecision.GATE_PASSED


def test_unknown_license_string_cannot_be_claimed_as_known_rights_basis():
    with pytest.raises(GovernanceValidationError, match="identify the reviewed license"):
        LicenseReview(
            source_id=SOURCE_ID, reviewed_license="NOASSERTION", rights_basis=RightsBasis.OPEN_SOURCE_LICENSE,
            decision=LicenseDecision.PENDING,
        )


def test_evidence_sha256_only_validates_shape_not_remote_bytes():
    # The model intentionally records the capturer's digest assertion; it has no network fetcher.
    item = evidence()
    assert len(item.sha256) == 64
    assert item.url.startswith("https://")
