"""Fail-closed evaluation of recorded license and provenance review evidence."""
from __future__ import annotations

from typing import Iterable
from urllib.parse import urlsplit

from datasets.discovery.models import SourceCandidate, SourceReviewStatus
from .config import GovernancePolicy
from .models import (
    ApprovedUse, ComplianceDecision, ComplianceResult, EvidenceKind, LicenseDecision,
    RightsBasis, SourceComplianceReview,
)



def _revision_url_matches_candidate(candidate: SourceCandidate, revision_url: str, revision: str) -> bool:
    """Require provider revision links to identify the exact candidate and commit."""
    try:
        parsed = urlsplit(revision_url)
        parts = [part for part in parsed.path.split("/") if part]
    except ValueError:
        return False
    if candidate.provider.value == "github":
        expected = candidate.external_id.split("/") + ["commit", revision]
        return parsed.scheme == "https" and parsed.hostname == "github.com" and parts == expected
    if candidate.provider.value == "huggingface":
        expected = ["datasets", *candidate.external_id.split("/"), "tree", revision]
        return parsed.scheme == "https" and parsed.hostname == "huggingface.co" and parts == expected
    return parsed.scheme == "https" and bool(parsed.hostname)

def evaluate_source(
    candidate: SourceCandidate,
    review: SourceComplianceReview | None,
    policy: GovernancePolicy | None = None,
) -> ComplianceResult:
    """Evaluate a candidate against recorded evidence; never infer legal rights.

    GATE_PASSED means the required human assertions and evidence references are
    present and internally consistent under the supplied policy. It is not an
    independent legal conclusion, nor a substitute for owner approval.
    """
    if not isinstance(candidate, SourceCandidate):
        raise TypeError("candidate must be a SourceCandidate")
    policy = policy or GovernancePolicy()
    blockers: list[str] = []
    review_items: list[str] = []
    warnings: list[str] = []

    def block(code: str) -> None:
        if code not in blockers: blockers.append(code)

    def review_needed(code: str) -> None:
        if code not in review_items: review_items.append(code)

    if candidate.review_status is SourceReviewStatus.REJECTED:
        block("discovery_candidate_rejected")
    elif candidate.review_status is SourceReviewStatus.DEFERRED:
        review_needed("discovery_candidate_deferred")
    elif candidate.review_status is not SourceReviewStatus.SHORTLISTED:
        review_needed("discovery_candidate_not_shortlisted")
    if review is None:
        review_needed("compliance_review_missing")
    elif review.source_id != candidate.source_id:
        block("source_identity_mismatch")
    else:
        provenance = review.provenance
        license_review = review.license
        evidence_by_id = {item.evidence_id: item for item in review.evidence}

        if provenance.source_url != candidate.source_url:
            block("provenance_source_url_mismatch")
        if provenance.provider != candidate.provider.value:
            block("provenance_provider_mismatch")
        if provenance.external_id.casefold() != candidate.external_id.casefold():
            block("provenance_external_id_mismatch")
        expected_owner = candidate.external_id.split("/", 1)[0]
        if provenance.source_owner.casefold() != expected_owner.casefold():
            review_needed("source_owner_not_reconciled_with_provider_identity")
        if policy.require_source_revision and not provenance.source_revision:
            review_needed("immutable_source_revision_missing")
        if provenance.source_revision:
            if provenance.revision_url is None:
                review_needed("revision_url_missing")
            elif not _revision_url_matches_candidate(candidate, provenance.revision_url, provenance.source_revision):
                block("source_revision_url_mismatch")
            if policy.require_provenance_evidence:
                kinds = {evidence_by_id[item].kind for item in provenance.evidence_ids}
                if not (kinds & set(policy.provenance_evidence_kinds)):
                    review_needed("provenance_evidence_missing")
                revision_evidence = [evidence_by_id[item] for item in provenance.evidence_ids if evidence_by_id[item].kind is EvidenceKind.SOURCE_REVISION]
                if not revision_evidence:
                    review_needed("source_revision_evidence_missing")
                elif any(item.source_revision != provenance.source_revision for item in revision_evidence):
                    if any(item.source_revision is None for item in revision_evidence):
                        review_needed("source_revision_evidence_not_bound_to_revision")
                    if any(item.source_revision is not None and item.source_revision != provenance.source_revision for item in revision_evidence):
                        block("source_revision_evidence_mismatch")
        elif policy.require_provenance_evidence:
            review_needed("provenance_evidence_missing")

        if not provenance.source_owner.strip():
            review_needed("source_owner_missing")

        if candidate.reported_license:
            reported = " ".join(candidate.reported_license.casefold().split())
            reviewed = " ".join(license_review.reviewed_license.casefold().split())
            if reported != reviewed and not license_review.reported_license_reconciled:
                if policy.require_candidate_license_reconciliation:
                    review_needed("reported_license_mismatch_not_reconciled")
                else:
                    warnings.append("reported_license_differs_from_reviewed_license")
            elif reported != reviewed:
                warnings.append("reported_license_mismatch_manually_reconciled")

        if license_review.decision is LicenseDecision.REJECTED:
            block("license_review_rejected")
        elif license_review.decision is LicenseDecision.RESTRICTED:
            block("license_review_restricted")
        elif license_review.decision is not LicenseDecision.APPROVED:
            review_needed("human_license_decision_not_approved")

        if license_review.rights_basis is RightsBasis.UNKNOWN:
            review_needed("rights_basis_unknown")
        if license_review.restrictions:
            block("license_restrictions_require_separate_resolution")
        if license_review.obligations and not license_review.obligations_reviewed:
            review_needed("license_obligations_not_reviewed")
        if policy.require_license_evidence:
            license_kinds = {evidence_by_id[item].kind for item in license_review.evidence_ids}
            if not (license_kinds & set(policy.license_evidence_kinds)):
                review_needed("license_evidence_missing")
            basis_evidence = {
                RightsBasis.OPEN_SOURCE_LICENSE: {EvidenceKind.LICENSE_TEXT, EvidenceKind.LICENSE_METADATA},
                RightsBasis.OPEN_DATA_LICENSE: {EvidenceKind.LICENSE_TEXT, EvidenceKind.LICENSE_METADATA},
                RightsBasis.DIRECT_PERMISSION: {EvidenceKind.PERMISSION_GRANT},
                RightsBasis.PUBLIC_DOMAIN: {EvidenceKind.PUBLIC_DOMAIN_STATEMENT},
                RightsBasis.OWNER_CREATED: {EvidenceKind.OWNERSHIP_STATEMENT},
                RightsBasis.OTHER_DOCUMENTED: {EvidenceKind.OTHER, EvidenceKind.PERMISSION_GRANT},
                RightsBasis.UNKNOWN: set(),
            }[license_review.rights_basis]
            if basis_evidence and not (license_kinds & basis_evidence):
                review_needed("evidence_does_not_support_recorded_rights_basis")

        if policy.require_explicit_training_use and ApprovedUse.MODEL_TRAINING not in license_review.approved_uses:
            review_needed("model_training_use_not_explicitly_approved")
        if license_review.decision is LicenseDecision.APPROVED:
            if policy.require_reviewer_identity and not license_review.reviewer_id:
                review_needed("reviewer_identity_missing")
            if policy.require_review_rationale and not license_review.rationale:
                review_needed("license_review_rationale_missing")
            if not license_review.reviewed_at:
                review_needed("license_review_timestamp_missing")

        attribution_required = license_review.attribution_required or provenance.attribution_required
        if attribution_required and policy.require_attribution_compliance:
            if not provenance.attribution_text:
                review_needed("required_attribution_text_missing")
            attr_kinds = {evidence_by_id[item].kind for item in provenance.attribution_evidence_ids}
            if not (attr_kinds & set(policy.attribution_evidence_kinds)):
                review_needed("required_attribution_evidence_missing")

    if blockers:
        decision = ComplianceDecision.BLOCKED
    elif review_items:
        decision = ComplianceDecision.REVIEW_REQUIRED
    else:
        decision = ComplianceDecision.GATE_PASSED
    return ComplianceResult(
        source_id=candidate.source_id, decision=decision, blockers=tuple(sorted(blockers)),
        review_items=tuple(sorted(review_items)), warnings=tuple(sorted(warnings)),
        policy_version=policy.policy_version,
    )


def evaluate_many(candidates: Iterable[SourceCandidate], reviews: dict[str, SourceComplianceReview], policy: GovernancePolicy | None = None) -> tuple[ComplianceResult, ...]:
    """Return deterministic results in source-ID order."""
    ordered = sorted(candidates, key=lambda item: item.source_id)
    return tuple(evaluate_source(item, reviews.get(item.source_id), policy) for item in ordered)
