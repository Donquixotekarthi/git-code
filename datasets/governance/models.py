"""Strict, auditable records for source-license and provenance review.

This module records evidence references and human review assertions. It does not
fetch URLs, interpret legal text, authenticate reviewers, or provide legal advice.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Any, Mapping
from urllib.parse import urlsplit

GOVERNANCE_SCHEMA_VERSION = 1
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_COMMIT_RE = re.compile(r"^(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})$")
_MUTABLE_REVISIONS = {"main", "master", "latest", "head", "default", "develop", "stable"}


class GovernanceValidationError(ValueError):
    """Raised for malformed or internally inconsistent governance records."""


class EvidenceKind(str, Enum):
    LICENSE_TEXT = "license_text"
    LICENSE_METADATA = "license_metadata"
    PERMISSION_GRANT = "permission_grant"
    PUBLIC_DOMAIN_STATEMENT = "public_domain_statement"
    OWNERSHIP_STATEMENT = "ownership_statement"
    SOURCE_METADATA = "source_metadata"
    SOURCE_REVISION = "source_revision"
    ATTRIBUTION_NOTICE = "attribution_notice"
    DATASET_CARD = "dataset_card"
    TERMS_OF_SERVICE = "terms_of_service"
    OTHER = "other"


class RightsBasis(str, Enum):
    OPEN_SOURCE_LICENSE = "open_source_license"
    OPEN_DATA_LICENSE = "open_data_license"
    DIRECT_PERMISSION = "direct_permission"
    PUBLIC_DOMAIN = "public_domain"
    OWNER_CREATED = "owner_created"
    OTHER_DOCUMENTED = "other_documented"
    UNKNOWN = "unknown"


class LicenseDecision(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    RESTRICTED = "restricted"
    REVIEW_REQUIRED = "review_required"


class ApprovedUse(str, Enum):
    MODEL_TRAINING = "model_training"
    EVALUATION = "evaluation"
    INTERNAL_RESEARCH = "internal_research"
    REDISTRIBUTION = "redistribution"
    COMMERCIAL_USE = "commercial_use"


class Restriction(str, Enum):
    NON_COMMERCIAL = "non_commercial"
    SHARE_ALIKE = "share_alike"
    NO_DERIVATIVES = "no_derivatives"
    NO_MODEL_TRAINING = "no_model_training"
    NO_REDISTRIBUTION = "no_redistribution"
    SOURCE_TERMS = "source_terms"
    THIRD_PARTY_MATERIAL = "third_party_material"
    PERSONAL_DATA = "personal_data"
    OTHER = "other"


class ComplianceDecision(str, Enum):
    GATE_PASSED = "gate_passed"
    REVIEW_REQUIRED = "review_required"
    BLOCKED = "blocked"


def _fail(field: str, message: str) -> None:
    raise GovernanceValidationError(f"{field}: {message}")


def _text(value: Any, field: str, *, optional: bool = False, max_length: int = 4096) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        _fail(field, "must be a non-empty string")
    value = value.strip()
    if len(value) > max_length:
        _fail(field, f"must not exceed {max_length} characters")
    if "\x00" in value or any(ord(ch) < 32 and ch not in "\t\n\r" for ch in value):
        _fail(field, "contains a disallowed control character")
    return value


def _id(value: Any, field: str) -> str:
    value = _text(value, field, max_length=128)
    if not _ID_RE.fullmatch(value):
        _fail(field, "must contain 1-128 safe identifier characters")
    return value


def _enum(value: Any, enum_type: type[Enum], field: str) -> Enum:
    if isinstance(value, enum_type):
        return value
    if not isinstance(value, str):
        _fail(field, "must be a string enum value")
    try:
        return enum_type(value)
    except ValueError:
        _fail(field, f"unsupported value {value!r}; expected one of: {', '.join(x.value for x in enum_type)}")


def _url(value: Any, field: str, *, optional: bool = False) -> str | None:
    value = _text(value, field, optional=optional, max_length=2048)
    if value is None:
        return None
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        _ = parsed.port
    except ValueError:
        _fail(field, "must be a valid HTTPS URL")
    if parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password:
        _fail(field, "must be HTTPS with a host and no embedded credentials")
    if any(ch.isspace() for ch in value):
        _fail(field, "must not contain whitespace")
    return value


def _timestamp(value: Any, field: str, *, optional: bool = False) -> str | None:
    value = _text(value, field, optional=optional, max_length=64)
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _fail(field, "must be ISO-8601")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(field, "must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _string_tuple(value: Any, field: str, *, max_items: int = 100, max_length: int = 1024) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        _fail(field, "must be an array")
    if len(value) > max_items:
        _fail(field, f"must contain at most {max_items} items")
    result = tuple(_text(item, f"{field}[{i}]", max_length=max_length) for i, item in enumerate(value))
    if len(set(result)) != len(result):
        _fail(field, "must not contain duplicate values")
    return result


def _enum_tuple(value: Any, enum_type: type[Enum], field: str, *, max_items: int = 100) -> tuple[Enum, ...]:
    if not isinstance(value, (list, tuple)):
        _fail(field, "must be an array")
    if len(value) > max_items:
        _fail(field, f"must contain at most {max_items} items")
    result = tuple(_enum(item, enum_type, f"{field}[{i}]") for i, item in enumerate(value))
    if len(set(result)) != len(result):
        _fail(field, "must not contain duplicate values")
    return result


def _bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        _fail(field, "must be a boolean")
    return value


def _object(data: Any, required: set[str], optional: set[str], field: str) -> Mapping[str, Any]:
    if not isinstance(data, dict):
        _fail(field, "must be a JSON object")
    missing = required - set(data)
    unknown = set(data) - required - optional
    if missing:
        _fail(field, f"missing fields: {', '.join(sorted(missing))}")
    if unknown:
        _fail(field, f"unknown fields: {', '.join(sorted(unknown))}")
    return data


@dataclass(frozen=True, slots=True)
class EvidenceReference:
    """Pointer to retained evidence plus the digest asserted by its capturer.

    The SHA-256 value is syntax-validated only. This software does not fetch or
    authenticate the remote evidence URL and cannot verify the digest itself.
    """
    evidence_id: str
    kind: EvidenceKind
    url: str
    sha256: str
    captured_at: str
    captured_by: str
    source_revision: str | None = None
    description: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "evidence_id", _id(self.evidence_id, "evidence_id"))
        object.__setattr__(self, "kind", _enum(self.kind, EvidenceKind, "kind"))
        object.__setattr__(self, "url", _url(self.url, "url"))
        if not isinstance(self.sha256, str):
            _fail("sha256", "must be a 64-character hexadecimal SHA-256 digest")
        digest = self.sha256.strip().lower()
        if not _SHA256_RE.fullmatch(digest):
            _fail("sha256", "must be a 64-character hexadecimal SHA-256 digest")
        object.__setattr__(self, "sha256", digest)
        object.__setattr__(self, "captured_at", _timestamp(self.captured_at, "captured_at"))
        object.__setattr__(self, "captured_by", _text(self.captured_by, "captured_by", max_length=128))
        object.__setattr__(self, "source_revision", _text(self.source_revision, "source_revision", optional=True, max_length=256))
        object.__setattr__(self, "description", _text(self.description, "description", optional=True, max_length=1000))

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id, "kind": self.kind.value, "url": self.url,
            "sha256": self.sha256, "captured_at": self.captured_at, "captured_by": self.captured_by,
            "source_revision": self.source_revision, "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "EvidenceReference":
        keys = {"evidence_id", "kind", "url", "sha256", "captured_at", "captured_by", "source_revision", "description"}
        data = _object(data, keys, set(), "evidence")
        return cls(**data)


@dataclass(frozen=True, slots=True)
class ProvenanceReview:
    source_id: str
    source_url: str
    provider: str
    external_id: str
    source_owner: str
    source_revision: str
    captured_at: str
    evidence_ids: tuple[str, ...] = ()
    attribution_text: str | None = None
    attribution_evidence_ids: tuple[str, ...] = ()
    attribution_required: bool = False
    revision_url: str | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_id", _id(self.source_id, "source_id"))
        object.__setattr__(self, "source_url", _url(self.source_url, "source_url"))
        object.__setattr__(self, "provider", _text(self.provider, "provider", max_length=64).lower())
        object.__setattr__(self, "external_id", _text(self.external_id, "external_id", max_length=256))
        object.__setattr__(self, "source_owner", _text(self.source_owner, "source_owner", max_length=256))
        object.__setattr__(self, "source_revision", _text(self.source_revision, "source_revision", max_length=256))
        if self.provider in {"github", "huggingface"} and not _COMMIT_RE.fullmatch(self.source_revision):
            _fail("source_revision", "GitHub and Hugging Face sources require a full immutable 40- or 64-character commit hash")
        if self.provider == "manual" and self.source_revision.casefold() in _MUTABLE_REVISIONS:
            _fail("source_revision", "must identify a pinned revision, not a mutable branch or alias")
        object.__setattr__(self, "captured_at", _timestamp(self.captured_at, "captured_at"))
        object.__setattr__(self, "evidence_ids", tuple(_id(x, "evidence_ids[]") for x in _string_tuple(self.evidence_ids, "evidence_ids")))
        object.__setattr__(self, "attribution_text", _text(self.attribution_text, "attribution_text", optional=True, max_length=4000))
        object.__setattr__(self, "attribution_evidence_ids", tuple(_id(x, "attribution_evidence_ids[]") for x in _string_tuple(self.attribution_evidence_ids, "attribution_evidence_ids")))
        object.__setattr__(self, "attribution_required", _bool(self.attribution_required, "attribution_required"))
        object.__setattr__(self, "revision_url", _url(self.revision_url, "revision_url", optional=True))
        object.__setattr__(self, "notes", _text(self.notes, "notes", optional=True, max_length=4000))
        if not set(self.attribution_evidence_ids).issubset(self.evidence_ids):
            _fail("attribution_evidence_ids", "must be included in evidence_ids")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "source_url": self.source_url, "provider": self.provider,
            "external_id": self.external_id, "source_owner": self.source_owner,
            "source_revision": self.source_revision, "captured_at": self.captured_at,
            "evidence_ids": list(self.evidence_ids), "attribution_text": self.attribution_text,
            "attribution_evidence_ids": list(self.attribution_evidence_ids),
            "attribution_required": self.attribution_required, "revision_url": self.revision_url,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ProvenanceReview":
        keys = {"source_id", "source_url", "provider", "external_id", "source_owner", "source_revision", "captured_at", "evidence_ids", "attribution_text", "attribution_evidence_ids", "attribution_required", "revision_url", "notes"}
        data = _object(data, keys, set(), "provenance")
        return cls(**data)


@dataclass(frozen=True, slots=True)
class LicenseReview:
    source_id: str
    reviewed_license: str
    rights_basis: RightsBasis
    decision: LicenseDecision
    approved_uses: tuple[ApprovedUse, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    restrictions: tuple[Restriction, ...] = ()
    obligations: tuple[str, ...] = ()
    obligations_reviewed: bool = False
    attribution_required: bool = False
    reported_license_reconciled: bool = False
    reviewer_id: str | None = None
    reviewed_at: str | None = None
    rationale: str | None = None
    restriction_notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_id", _id(self.source_id, "source_id"))
        object.__setattr__(self, "reviewed_license", _text(self.reviewed_license, "reviewed_license", max_length=256))
        object.__setattr__(self, "rights_basis", _enum(self.rights_basis, RightsBasis, "rights_basis"))
        object.__setattr__(self, "decision", _enum(self.decision, LicenseDecision, "decision"))
        if self.rights_basis is not RightsBasis.UNKNOWN and self.reviewed_license.strip().casefold() in {"unknown", "noassertion", "none", "unlicensed"}:
            _fail("reviewed_license", "must identify the reviewed license or authorization basis")
        object.__setattr__(self, "approved_uses", _enum_tuple(self.approved_uses, ApprovedUse, "approved_uses"))
        object.__setattr__(self, "evidence_ids", tuple(_id(x, "evidence_ids[]") for x in _string_tuple(self.evidence_ids, "evidence_ids")))
        object.__setattr__(self, "restrictions", _enum_tuple(self.restrictions, Restriction, "restrictions"))
        object.__setattr__(self, "obligations", _string_tuple(self.obligations, "obligations", max_items=100, max_length=1000))
        object.__setattr__(self, "obligations_reviewed", _bool(self.obligations_reviewed, "obligations_reviewed"))
        object.__setattr__(self, "attribution_required", _bool(self.attribution_required, "attribution_required"))
        object.__setattr__(self, "reported_license_reconciled", _bool(self.reported_license_reconciled, "reported_license_reconciled"))
        object.__setattr__(self, "reviewer_id", _text(self.reviewer_id, "reviewer_id", optional=True, max_length=128))
        object.__setattr__(self, "reviewed_at", _timestamp(self.reviewed_at, "reviewed_at", optional=True))
        object.__setattr__(self, "rationale", _text(self.rationale, "rationale", optional=True, max_length=4000))
        object.__setattr__(self, "restriction_notes", _text(self.restriction_notes, "restriction_notes", optional=True, max_length=4000))
        if self.decision in {LicenseDecision.APPROVED, LicenseDecision.REJECTED, LicenseDecision.RESTRICTED}:
            if not self.reviewer_id or not self.reviewed_at or not self.rationale:
                _fail("license_review", "final decisions require reviewer_id, reviewed_at, and rationale")
        if self.decision is LicenseDecision.APPROVED and self.rights_basis is RightsBasis.UNKNOWN:
            _fail("rights_basis", "an approved review cannot use unknown rights basis")
        if self.restrictions and not self.restriction_notes:
            _fail("restriction_notes", "must explain listed restrictions")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "reviewed_license": self.reviewed_license,
            "rights_basis": self.rights_basis.value, "decision": self.decision.value,
            "approved_uses": [x.value for x in self.approved_uses], "evidence_ids": list(self.evidence_ids),
            "restrictions": [x.value for x in self.restrictions], "obligations": list(self.obligations),
            "obligations_reviewed": self.obligations_reviewed,
            "attribution_required": self.attribution_required,
            "reported_license_reconciled": self.reported_license_reconciled,
            "reviewer_id": self.reviewer_id, "reviewed_at": self.reviewed_at,
            "rationale": self.rationale, "restriction_notes": self.restriction_notes,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "LicenseReview":
        keys = {"source_id", "reviewed_license", "rights_basis", "decision", "approved_uses", "evidence_ids", "restrictions", "obligations", "obligations_reviewed", "attribution_required", "reported_license_reconciled", "reviewer_id", "reviewed_at", "rationale", "restriction_notes"}
        data = _object(data, keys, set(), "license")
        return cls(**data)


@dataclass(frozen=True, slots=True)
class SourceComplianceReview:
    source_id: str
    provenance: ProvenanceReview
    license: LicenseReview
    evidence: tuple[EvidenceReference, ...]
    created_at: str
    schema_version: int = GOVERNANCE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_id", _id(self.source_id, "source_id"))
        if not isinstance(self.provenance, ProvenanceReview):
            _fail("provenance", "must be a ProvenanceReview")
        if not isinstance(self.license, LicenseReview):
            _fail("license", "must be a LicenseReview")
        if self.provenance.source_id != self.source_id or self.license.source_id != self.source_id:
            _fail("source_id", "must match nested provenance and license source IDs")
        if not isinstance(self.evidence, (list, tuple)) or len(self.evidence) > 250:
            _fail("evidence", "must be an array containing at most 250 items")
        if any(not isinstance(item, EvidenceReference) for item in self.evidence):
            _fail("evidence", "items must be EvidenceReference instances")
        evidence_ids = [item.evidence_id for item in self.evidence]
        if len(set(evidence_ids)) != len(evidence_ids):
            _fail("evidence", "evidence_id values must be unique")
        available = set(evidence_ids)
        referenced = set(self.provenance.evidence_ids) | set(self.license.evidence_ids)
        if not referenced.issubset(available):
            missing = sorted(referenced - available)
            _fail("evidence", f"referenced evidence ID(s) are missing: {', '.join(missing)}")
        object.__setattr__(self, "evidence", tuple(sorted(self.evidence, key=lambda item: item.evidence_id)))
        object.__setattr__(self, "created_at", _timestamp(self.created_at, "created_at"))
        if self.provenance.captured_at > self.created_at:
            _fail("provenance.captured_at", "must not be later than the review created_at")
        if self.license.reviewed_at and self.license.reviewed_at > self.created_at:
            _fail("license.reviewed_at", "must not be later than the review created_at")
        for item in self.evidence:
            if item.captured_at > self.created_at:
                _fail("evidence.captured_at", f"{item.evidence_id} was captured after the review was created")
        if isinstance(self.schema_version, bool) or self.schema_version != GOVERNANCE_SCHEMA_VERSION:
            _fail("schema_version", f"unsupported schema version: {self.schema_version!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version, "source_id": self.source_id,
            "provenance": self.provenance.to_dict(), "license": self.license.to_dict(),
            "evidence": [item.to_dict() for item in sorted(self.evidence, key=lambda x: x.evidence_id)],
            "created_at": self.created_at,
        }

    def canonical_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)

    def digest(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, data: Any) -> "SourceComplianceReview":
        keys = {"schema_version", "source_id", "provenance", "license", "evidence", "created_at"}
        data = _object(data, keys, set(), "review")
        if not isinstance(data["evidence"], list):
            _fail("evidence", "must be an array")
        return cls(
            source_id=data["source_id"], provenance=ProvenanceReview.from_dict(data["provenance"]),
            license=LicenseReview.from_dict(data["license"]),
            evidence=tuple(EvidenceReference.from_dict(item) for item in data["evidence"]),
            created_at=data["created_at"], schema_version=data["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class ComplianceResult:
    source_id: str
    decision: ComplianceDecision
    blockers: tuple[str, ...] = ()
    review_items: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    policy_version: str = "1.0.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "decision": self.decision.value,
            "blockers": list(self.blockers), "review_items": list(self.review_items),
            "warnings": list(self.warnings), "policy_version": self.policy_version,
        }
