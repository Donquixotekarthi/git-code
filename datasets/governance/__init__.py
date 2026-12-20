"""License and provenance review gates for discovered training sources."""
from .checks import evaluate_many, evaluate_source
from .config import GovernanceConfig, GovernancePolicy
from .models import (
    ApprovedUse, ComplianceDecision, ComplianceResult, EvidenceKind, EvidenceReference,
    GovernanceValidationError, LicenseDecision, LicenseReview, ProvenanceReview,
    Restriction, RightsBasis, SourceComplianceReview,
)
from .registry import ComplianceRegistry, ComplianceRegistryError

__all__ = [
    "ApprovedUse", "ComplianceDecision", "ComplianceRegistry", "ComplianceRegistryError",
    "ComplianceResult", "EvidenceKind", "EvidenceReference", "GovernanceConfig",
    "GovernancePolicy", "GovernanceValidationError", "LicenseDecision", "LicenseReview",
    "ProvenanceReview", "Restriction", "RightsBasis", "SourceComplianceReview",
    "evaluate_many", "evaluate_source",
]
