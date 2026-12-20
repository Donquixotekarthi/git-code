"""Strict configuration for the 02.03 license/provenance gate."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

from .models import EvidenceKind, GovernanceValidationError

_SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


def _boolean(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise GovernanceValidationError(f"{name} must be a boolean")
    return value


@dataclass(frozen=True, slots=True)
class GovernancePolicy:
    policy_version: str = "1.0.0"
    require_source_revision: bool = True
    require_provenance_evidence: bool = True
    require_license_evidence: bool = True
    require_explicit_training_use: bool = True
    require_attribution_compliance: bool = True
    require_reviewer_identity: bool = True
    require_review_rationale: bool = True
    require_candidate_license_reconciliation: bool = True
    provenance_evidence_kinds: tuple[EvidenceKind, ...] = (
        EvidenceKind.SOURCE_METADATA, EvidenceKind.SOURCE_REVISION, EvidenceKind.DATASET_CARD,
        EvidenceKind.OWNERSHIP_STATEMENT,
    )
    license_evidence_kinds: tuple[EvidenceKind, ...] = (
        EvidenceKind.LICENSE_TEXT, EvidenceKind.LICENSE_METADATA, EvidenceKind.PERMISSION_GRANT,
        EvidenceKind.PUBLIC_DOMAIN_STATEMENT, EvidenceKind.OWNERSHIP_STATEMENT,
    )
    attribution_evidence_kinds: tuple[EvidenceKind, ...] = (EvidenceKind.ATTRIBUTION_NOTICE, EvidenceKind.LICENSE_TEXT)

    def __post_init__(self) -> None:
        if not isinstance(self.policy_version, str) or not _SEMVER.fullmatch(self.policy_version):
            raise GovernanceValidationError("policy_version must be semantic version text")
        for name in (
            "require_source_revision", "require_provenance_evidence", "require_license_evidence",
            "require_explicit_training_use", "require_attribution_compliance", "require_reviewer_identity",
            "require_review_rationale", "require_candidate_license_reconciliation",
        ):
            _boolean(getattr(self, name), name)
        for name in ("provenance_evidence_kinds", "license_evidence_kinds", "attribution_evidence_kinds"):
            value = getattr(self, name)
            if not isinstance(value, (tuple, list)) or not value:
                raise GovernanceValidationError(f"{name} must be a non-empty array")
            try:
                normalized = tuple(item if isinstance(item, EvidenceKind) else EvidenceKind(item) for item in value)
            except (TypeError, ValueError) as exc:
                raise GovernanceValidationError(f"{name} contains an unsupported evidence kind") from exc
            if len(set(normalized)) != len(normalized):
                raise GovernanceValidationError(f"{name} must not contain duplicates")
            object.__setattr__(self, name, normalized)

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_version": self.policy_version,
            "require_source_revision": self.require_source_revision,
            "require_provenance_evidence": self.require_provenance_evidence,
            "require_license_evidence": self.require_license_evidence,
            "require_explicit_training_use": self.require_explicit_training_use,
            "require_attribution_compliance": self.require_attribution_compliance,
            "require_reviewer_identity": self.require_reviewer_identity,
            "require_review_rationale": self.require_review_rationale,
            "require_candidate_license_reconciliation": self.require_candidate_license_reconciliation,
            "provenance_evidence_kinds": [x.value for x in self.provenance_evidence_kinds],
            "license_evidence_kinds": [x.value for x in self.license_evidence_kinds],
            "attribution_evidence_kinds": [x.value for x in self.attribution_evidence_kinds],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "GovernancePolicy":
        if not isinstance(data, dict):
            raise GovernanceValidationError("policy must be a JSON object")
        expected = {
            "policy_version", "require_source_revision", "require_provenance_evidence", "require_license_evidence",
            "require_explicit_training_use", "require_attribution_compliance", "require_reviewer_identity",
            "require_review_rationale", "require_candidate_license_reconciliation", "provenance_evidence_kinds",
            "license_evidence_kinds", "attribution_evidence_kinds",
        }
        missing, unknown = expected - set(data), set(data) - expected
        if missing or unknown:
            parts = []
            if missing: parts.append(f"missing: {', '.join(sorted(missing))}")
            if unknown: parts.append(f"unknown: {', '.join(sorted(unknown))}")
            raise GovernanceValidationError("policy fields invalid (" + "; ".join(parts) + ")")
        return cls(**data)


@dataclass(frozen=True, slots=True)
class GovernanceConfig:
    config_version: int
    policy: GovernancePolicy
    discovery_registry_path: str = "datasets/manifests/source_registry.json"
    review_registry_path: str = "datasets/manifests/governance_reviews.json"

    def __post_init__(self) -> None:
        if isinstance(self.config_version, bool) or self.config_version != 1:
            raise GovernanceValidationError(f"unsupported config_version: {self.config_version!r}")
        if not isinstance(self.policy, GovernancePolicy):
            raise GovernanceValidationError("policy must be a GovernancePolicy")
        for name in ("discovery_registry_path", "review_registry_path"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                raise GovernanceValidationError(f"{name} must be non-empty path text")
            from pathlib import PurePosixPath
            path = PurePosixPath(value)
            if path.is_absolute() or ".." in path.parts or not value.endswith(".json"):
                raise GovernanceValidationError(f"{name} must be a repository-relative JSON path without traversal")

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_version": self.config_version,
            "discovery_registry_path": self.discovery_registry_path,
            "review_registry_path": self.review_registry_path,
            "policy": self.policy.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Any) -> "GovernanceConfig":
        if not isinstance(data, dict):
            raise GovernanceValidationError("configuration must be a JSON object")
        expected = {"config_version", "discovery_registry_path", "review_registry_path", "policy"}
        missing, unknown = expected - set(data), set(data) - expected
        if missing or unknown:
            raise GovernanceValidationError(f"configuration fields invalid; missing={sorted(missing)}, unknown={sorted(unknown)}")
        return cls(
            config_version=data["config_version"], policy=GovernancePolicy.from_dict(data["policy"]),
            discovery_registry_path=data["discovery_registry_path"], review_registry_path=data["review_registry_path"],
        )

    @classmethod
    def from_json(cls, text: str) -> "GovernanceConfig":
        if not isinstance(text, str):
            raise GovernanceValidationError("configuration JSON must be text")
        try:
            def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
                result: dict[str, Any] = {}
                for key, value in pairs:
                    if key in result: raise ValueError(f"duplicate JSON key: {key}")
                    result[key] = value
                return result
            return cls.from_dict(json.loads(text, object_pairs_hook=unique, parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid constant {x}"))))
        except (json.JSONDecodeError, ValueError) as exc:
            raise GovernanceValidationError(f"invalid configuration JSON: {exc}") from exc
