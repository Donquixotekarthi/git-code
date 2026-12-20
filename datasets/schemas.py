"""Versioned, deterministic dataset metadata schemas for Git Code.

This module defines metadata contracts only. It does not acquire datasets,
verify third-party licenses, scan content for secrets, or run a processing
pipeline. Those operations belong to later Phase 02 stages.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Any, Iterable, Mapping
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
CONFIG_VERSION = 1

_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SLUG_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_LANGUAGE_PATTERN = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_SEMVER_PATTERN = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")


class SchemaValidationError(ValueError):
    """Raised when dataset metadata violates its declared schema."""


class ContentType(str, Enum):
    SOURCE_CODE = "source_code"
    DOCUMENTATION = "documentation"
    PLAIN_TEXT = "plain_text"
    STRUCTURED_DATA = "structured_data"


class PermissionStatus(str, Enum):
    UNKNOWN = "unknown"
    PENDING = "pending"
    PERMITTED = "permitted"
    REJECTED = "rejected"
    RESTRICTED = "restricted"


class LicenseStatus(str, Enum):
    UNKNOWN = "unknown"
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    DENIED = "denied"
    REVIEW_REQUIRED = "review_required"


class QualityStatus(str, Enum):
    PENDING = "pending"
    PASSED = "passed"
    REJECTED = "rejected"
    QUARANTINED = "quarantined"


class ValidationStatus(str, Enum):
    NOT_VALIDATED = "not_validated"
    VALID = "valid"
    INVALID = "invalid"


class Split(str, Enum):
    UNASSIGNED = "unassigned"
    TRAIN = "train"
    VALIDATION = "validation"
    TEST = "test"


class SecretScanStatus(str, Enum):
    NOT_SCANNED = "not_scanned"
    CLEAR = "clear"
    FLAGGED = "flagged"


class SensitiveDataStatus(str, Enum):
    NOT_ASSESSED = "not_assessed"
    CLEAR = "clear"
    FLAGGED = "flagged"


class ContaminationStatus(str, Enum):
    UNKNOWN = "unknown"
    NOT_ASSESSED = "not_assessed"
    CLEAR = "clear"
    SUSPECTED = "suspected"
    CONFIRMED = "confirmed"


class FilterAction(str, Enum):
    NORMALIZE = "normalize"
    FILTER = "filter"
    REDACT = "redact"
    QUARANTINE = "quarantine"
    DEDUPLICATE = "deduplicate"
    VALIDATE = "validate"
    REJECT = "reject"


def _fail(field_name: str, message: str) -> None:
    raise SchemaValidationError(f"{field_name}: {message}")


def _text(value: Any, field_name: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        _fail(field_name, "must be a string")
    if not allow_empty and not value.strip():
        _fail(field_name, "must not be empty")
    if "\x00" in value:
        _fail(field_name, "must not contain NUL characters")
    return value


def _optional_text(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    return _text(value, field_name)


def _identifier(value: Any, field_name: str) -> str:
    value = _text(value, field_name)
    if not _ID_PATTERN.fullmatch(value):
        _fail(field_name, "must be 1-128 safe identifier characters")
    return value


def _slug(value: Any, field_name: str) -> str:
    value = _text(value, field_name)
    if not _SLUG_PATTERN.fullmatch(value):
        _fail(field_name, "must be a lowercase snake_case identifier")
    return value


def _enum(value: Any, enum_type: type[Enum], field_name: str) -> Enum:
    if isinstance(value, enum_type):
        return value
    if not isinstance(value, str):
        _fail(field_name, "must be a string enum value")
    try:
        return enum_type(value)
    except ValueError:
        choices = ", ".join(item.value for item in enum_type)
        _fail(field_name, f"unsupported value {value!r}; expected one of: {choices}")


def _optional_positive_int(value: Any, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _fail(field_name, "must be a positive integer")
    return value


def _timestamp(value: Any, field_name: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    value = _text(value, field_name)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _fail(field_name, "must be an ISO-8601 timestamp with a timezone")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail(field_name, "must include a timezone (for example, Z or +00:00)")
    normalized = parsed.astimezone(timezone.utc).isoformat(timespec="microseconds")
    return normalized.replace("+00:00", "Z")


def _https_url(value: Any, field_name: str) -> str | None:
    value = _optional_text(value, field_name)
    if value is None:
        return None
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
    except ValueError:
        _fail(field_name, "must be a valid HTTPS URL")
    try:
        parsed.port
    except ValueError:
        _fail(field_name, "contains an invalid port")
    if parsed.scheme.lower() != "https" or not hostname or parsed.username or parsed.password:
        _fail(field_name, "must be an HTTPS URL with a host and no embedded credentials")
    if any(character.isspace() for character in value):
        _fail(field_name, "must not contain whitespace")
    return value


def _language_tag(value: Any, field_name: str) -> str | None:
    value = _optional_text(value, field_name)
    if value is None:
        return None
    if not _LANGUAGE_PATTERN.fullmatch(value):
        _fail(field_name, "must be a BCP-47-style language tag such as 'en' or 'en-US'")
    parts = value.split("-")
    return "-".join([parts[0].lower(), *(part.upper() if len(part) == 2 else part for part in parts[1:])])


def _json_value(value: Any, field_name: str) -> Any:
    """Validate and copy strict JSON values without key/type coercion."""
    def visit(item: Any, path: str) -> Any:
        if item is None or isinstance(item, (str, bool, int)):
            return item
        if isinstance(item, float):
            if item != item or item in (float("inf"), float("-inf")):
                _fail(path, "must not contain NaN or infinity")
            return item
        if isinstance(item, list):
            return [visit(child, f"{path}[{index}]") for index, child in enumerate(item)]
        if isinstance(item, dict):
            result = {}
            for key, child in item.items():
                if not isinstance(key, str):
                    _fail(path, "JSON object keys must be strings")
                result[key] = visit(child, f"{path}.{key}")
            return result
        _fail(path, "must contain only JSON-compatible values")

    try:
        return visit(value, field_name)
    except RecursionError:
        _fail(field_name, "exceeds the maximum supported nesting depth")


def _check_keys(data: Any, expected: set[str], field_name: str) -> Mapping[str, Any]:
    if not isinstance(data, dict):
        _fail(field_name, "must be a JSON object")
    actual = set(data)
    missing = expected - actual
    unknown = actual - expected
    if missing:
        _fail(field_name, f"missing field(s): {', '.join(sorted(missing))}")
    if unknown:
        _fail(field_name, f"unknown field(s): {', '.join(sorted(unknown))}")
    return data


def _string_list(value: Any, field_name: str, *, slug_items: bool = False) -> tuple[str, ...]:
    if not isinstance(value, list):
        _fail(field_name, "must be a list")
    items = tuple(
        _slug(item, f"{field_name}[{index}]") if slug_items else _text(item, f"{field_name}[{index}]")
        for index, item in enumerate(value)
    )
    if len(set(items)) != len(items):
        _fail(field_name, "must not contain duplicate entries")
    return items


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _enum_json(value: Enum) -> str:
    return str(value.value)


@dataclass(frozen=True, slots=True)
class SourceProvenance:
    """Traceable origin and permission metadata for one dataset sample."""

    source_id: str
    source_url: str | None = None
    repository_id: str | None = None
    license_id: str = "UNKNOWN"
    license_status: LicenseStatus = LicenseStatus.UNVERIFIED
    license_evidence_url: str | None = None
    attribution: str | None = None
    retrieved_at: str | None = None
    source_revision: str | None = None
    permission_status: PermissionStatus = PermissionStatus.PENDING
    authorization_basis: str | None = None
    usage_restrictions: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_id", _identifier(self.source_id, "provenance.source_id"))
        object.__setattr__(self, "source_url", _https_url(self.source_url, "provenance.source_url"))
        object.__setattr__(self, "license_evidence_url", _https_url(self.license_evidence_url, "provenance.license_evidence_url"))
        for name in ("repository_id", "attribution", "source_revision", "authorization_basis", "usage_restrictions"):
            object.__setattr__(self, name, _optional_text(getattr(self, name), f"provenance.{name}"))
        object.__setattr__(self, "license_id", _text(self.license_id, "provenance.license_id"))
        object.__setattr__(self, "license_status", _enum(self.license_status, LicenseStatus, "provenance.license_status"))
        object.__setattr__(self, "permission_status", _enum(self.permission_status, PermissionStatus, "provenance.permission_status"))
        object.__setattr__(self, "retrieved_at", _timestamp(self.retrieved_at, "provenance.retrieved_at", optional=True))
        if self.license_status is LicenseStatus.VERIFIED and self.license_id.upper() in {"UNKNOWN", "NOASSERTION"}:
            _fail("provenance.license_id", "a verified license must have an identified license")
        if self.license_status is LicenseStatus.VERIFIED and not self.license_evidence_url:
            _fail("provenance.license_evidence_url", "is required when license_status is 'verified'")
        if self.permission_status is PermissionStatus.PERMITTED and not self.authorization_basis:
            _fail("provenance.authorization_basis", "is required when permission_status is 'permitted'")
        if self.permission_status is PermissionStatus.PERMITTED and self.license_status is LicenseStatus.DENIED:
            _fail("provenance.permission_status", "cannot be 'permitted' when license_status is 'denied'")

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "source_url": self.source_url,
            "repository_id": self.repository_id,
            "license_id": self.license_id,
            "license_status": _enum_json(self.license_status),
            "license_evidence_url": self.license_evidence_url,
            "attribution": self.attribution,
            "retrieved_at": self.retrieved_at,
            "source_revision": self.source_revision,
            "permission_status": _enum_json(self.permission_status),
            "authorization_basis": self.authorization_basis,
            "usage_restrictions": self.usage_restrictions,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "SourceProvenance":
        keys = {"source_id", "source_url", "repository_id", "license_id", "license_status", "license_evidence_url", "attribution", "retrieved_at", "source_revision", "permission_status", "authorization_basis", "usage_restrictions"}
        value = _check_keys(data, keys, "provenance")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class TokenizerMetadata:
    tokenizer_id: str
    tokenizer_version: str
    token_count: int
    vocabulary_size: int | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tokenizer_id", _identifier(self.tokenizer_id, "training.tokenizer.tokenizer_id"))
        object.__setattr__(self, "tokenizer_version", _text(self.tokenizer_version, "training.tokenizer.tokenizer_version"))
        token_count = _optional_positive_int(self.token_count, "training.tokenizer.token_count")
        if token_count is None:
            _fail("training.tokenizer.token_count", "is required and must be a positive integer")
        object.__setattr__(self, "token_count", token_count)
        object.__setattr__(self, "vocabulary_size", _optional_positive_int(self.vocabulary_size, "training.tokenizer.vocabulary_size"))

    def to_dict(self) -> dict[str, Any]:
        return {"tokenizer_id": self.tokenizer_id, "tokenizer_version": self.tokenizer_version, "token_count": self.token_count, "vocabulary_size": self.vocabulary_size}

    @classmethod
    def from_dict(cls, data: Any) -> "TokenizerMetadata":
        value = _check_keys(data, {"tokenizer_id", "tokenizer_version", "token_count", "vocabulary_size"}, "training.tokenizer")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class TrainingMetadata:
    category: str
    objective: str
    split: Split = Split.UNASSIGNED
    tokenizer: TokenizerMetadata | None = None
    pipeline_version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "category", _slug(self.category, "training.category"))
        object.__setattr__(self, "objective", _slug(self.objective, "training.objective"))
        object.__setattr__(self, "split", _enum(self.split, Split, "training.split"))
        if self.tokenizer is not None and not isinstance(self.tokenizer, TokenizerMetadata):
            _fail("training.tokenizer", "must be TokenizerMetadata or null")
        object.__setattr__(self, "pipeline_version", _optional_text(self.pipeline_version, "training.pipeline_version"))

    def to_dict(self) -> dict[str, Any]:
        return {"category": self.category, "objective": self.objective, "split": _enum_json(self.split), "tokenizer": self.tokenizer.to_dict() if self.tokenizer else None, "pipeline_version": self.pipeline_version}

    @classmethod
    def from_dict(cls, data: Any) -> "TrainingMetadata":
        value = _check_keys(data, {"category", "objective", "split", "tokenizer", "pipeline_version"}, "training")
        value = dict(value)
        if value["tokenizer"] is not None:
            value["tokenizer"] = TokenizerMetadata.from_dict(value["tokenizer"])
        return cls(**value)


@dataclass(frozen=True, slots=True)
class RecordMetadata:
    created_at: str = field(default_factory=_now_utc)
    processed_at: str | None = None
    processing_version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _timestamp(self.created_at, "metadata.created_at"))
        object.__setattr__(self, "processed_at", _timestamp(self.processed_at, "metadata.processed_at", optional=True))
        object.__setattr__(self, "processing_version", _optional_text(self.processing_version, "metadata.processing_version"))
        if self.processed_at and self.processed_at < self.created_at:
            _fail("metadata.processed_at", "must not be earlier than created_at")

    def to_dict(self) -> dict[str, Any]:
        return {"created_at": self.created_at, "processed_at": self.processed_at, "processing_version": self.processing_version}

    @classmethod
    def from_dict(cls, data: Any) -> "RecordMetadata":
        value = _check_keys(data, {"created_at", "processed_at", "processing_version"}, "metadata")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class SecurityMetadata:
    secret_scan_status: SecretScanStatus = SecretScanStatus.NOT_SCANNED
    sensitive_data_status: SensitiveDataStatus = SensitiveDataStatus.NOT_ASSESSED
    contamination_status: ContaminationStatus = ContaminationStatus.UNKNOWN
    leakage_group_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "secret_scan_status", _enum(self.secret_scan_status, SecretScanStatus, "security.secret_scan_status"))
        object.__setattr__(self, "sensitive_data_status", _enum(self.sensitive_data_status, SensitiveDataStatus, "security.sensitive_data_status"))
        object.__setattr__(self, "contamination_status", _enum(self.contamination_status, ContaminationStatus, "security.contamination_status"))
        object.__setattr__(self, "leakage_group_id", None if self.leakage_group_id is None else _identifier(self.leakage_group_id, "security.leakage_group_id"))

    def to_dict(self) -> dict[str, Any]:
        return {"secret_scan_status": _enum_json(self.secret_scan_status), "sensitive_data_status": _enum_json(self.sensitive_data_status), "contamination_status": _enum_json(self.contamination_status), "leakage_group_id": self.leakage_group_id}

    @classmethod
    def from_dict(cls, data: Any) -> "SecurityMetadata":
        value = _check_keys(data, {"secret_scan_status", "sensitive_data_status", "contamination_status", "leakage_group_id"}, "security")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class FilterEvent:
    occurred_at: str
    action: FilterAction
    reason: str
    pipeline_version: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "occurred_at", _timestamp(self.occurred_at, "filtering_history.occurred_at"))
        object.__setattr__(self, "action", _enum(self.action, FilterAction, "filtering_history.action"))
        object.__setattr__(self, "reason", _text(self.reason, "filtering_history.reason"))
        object.__setattr__(self, "pipeline_version", _optional_text(self.pipeline_version, "filtering_history.pipeline_version"))

    def to_dict(self) -> dict[str, Any]:
        return {"occurred_at": self.occurred_at, "action": _enum_json(self.action), "reason": self.reason, "pipeline_version": self.pipeline_version}

    @classmethod
    def from_dict(cls, data: Any) -> "FilterEvent":
        value = _check_keys(data, {"occurred_at", "action", "reason", "pipeline_version"}, "filtering_history[]")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class DatasetRecord:
    sample_id: str
    dataset_id: str
    content: str
    content_type: ContentType
    provenance: SourceProvenance
    training: TrainingMetadata
    metadata: RecordMetadata = field(default_factory=RecordMetadata)
    security: SecurityMetadata = field(default_factory=SecurityMetadata)
    schema_version: int = SCHEMA_VERSION
    encoding: str = "utf-8"
    content_length_bytes: int | None = None
    content_sha256: str | None = None
    content_language: str | None = None
    programming_language: str | None = None
    quality_status: QualityStatus = QualityStatus.PENDING
    validation_status: ValidationStatus = ValidationStatus.NOT_VALIDATED
    filtering_history: tuple[FilterEvent, ...] = ()
    duplicate_of: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample_id", _identifier(self.sample_id, "sample_id"))
        object.__setattr__(self, "dataset_id", _identifier(self.dataset_id, "dataset_id"))
        content = _text(self.content, "content", allow_empty=True)
        if not content.strip():
            _fail("content", "must contain non-whitespace text")
        try:
            content_bytes = content.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            _fail("content", "must be valid Unicode encodable as UTF-8")
        object.__setattr__(self, "content", content)
        object.__setattr__(self, "content_type", _enum(self.content_type, ContentType, "content_type"))
        encoding = _text(self.encoding, "encoding")
        if encoding.lower().replace("_", "-") != "utf-8":
            _fail("encoding", "only UTF-8 is supported in schema version 1")
        object.__setattr__(self, "encoding", "utf-8")
        if not isinstance(self.provenance, SourceProvenance):
            _fail("provenance", "must be SourceProvenance")
        if not isinstance(self.training, TrainingMetadata):
            _fail("training", "must be TrainingMetadata")
        if not isinstance(self.metadata, RecordMetadata):
            _fail("metadata", "must be RecordMetadata")
        if not isinstance(self.security, SecurityMetadata):
            _fail("security", "must be SecurityMetadata")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int):
            _fail("schema_version", "must be an integer")
        if self.schema_version != SCHEMA_VERSION:
            _fail("schema_version", f"unsupported version {self.schema_version}; this build supports {SCHEMA_VERSION}")
        actual_length = len(content_bytes)
        if self.content_length_bytes is not None and (isinstance(self.content_length_bytes, bool) or not isinstance(self.content_length_bytes, int) or self.content_length_bytes != actual_length):
            _fail("content_length_bytes", f"must be the integer UTF-8 byte length ({actual_length})")
        object.__setattr__(self, "content_length_bytes", actual_length)
        actual_hash = hashlib.sha256(content_bytes).hexdigest()
        if self.content_sha256 is not None and (not isinstance(self.content_sha256, str) or not _SHA256_PATTERN.fullmatch(self.content_sha256) or self.content_sha256 != actual_hash):
            _fail("content_sha256", "does not match the SHA-256 digest of content")
        object.__setattr__(self, "content_sha256", actual_hash)
        object.__setattr__(self, "content_language", _language_tag(self.content_language, "content_language"))
        object.__setattr__(self, "programming_language", None if self.programming_language is None else _slug(self.programming_language, "programming_language"))
        object.__setattr__(self, "quality_status", _enum(self.quality_status, QualityStatus, "quality_status"))
        object.__setattr__(self, "validation_status", _enum(self.validation_status, ValidationStatus, "validation_status"))
        if not isinstance(self.filtering_history, (tuple, list)):
            _fail("filtering_history", "must be a list or tuple of FilterEvent values")
        history = tuple(self.filtering_history)
        if any(not isinstance(event, FilterEvent) for event in history):
            _fail("filtering_history", "every entry must be a FilterEvent")
        object.__setattr__(self, "filtering_history", history)
        object.__setattr__(self, "duplicate_of", None if self.duplicate_of is None else _identifier(self.duplicate_of, "duplicate_of"))
        if self.duplicate_of == self.sample_id:
            _fail("duplicate_of", "must not refer to the same sample")
        if self.quality_status is QualityStatus.PASSED:
            if self.validation_status is not ValidationStatus.VALID:
                _fail("quality_status", "cannot be 'passed' unless validation_status is 'valid'")
            if self.provenance.permission_status is not PermissionStatus.PERMITTED:
                _fail("quality_status", "cannot be 'passed' unless source permission is 'permitted'")
            if self.security.secret_scan_status is not SecretScanStatus.CLEAR:
                _fail("quality_status", "cannot be 'passed' unless secret_scan_status is 'clear'")
            if self.security.sensitive_data_status is not SensitiveDataStatus.CLEAR:
                _fail("quality_status", "cannot be 'passed' unless sensitive_data_status is 'clear'")
            if self.security.contamination_status is not ContaminationStatus.CLEAR:
                _fail("quality_status", "cannot be 'passed' unless contamination_status is 'clear'")
            if self.duplicate_of is not None:
                _fail("quality_status", "a duplicate record cannot be marked 'passed'")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "sample_id": self.sample_id,
            "dataset_id": self.dataset_id,
            "content": self.content,
            "content_type": _enum_json(self.content_type),
            "content_language": self.content_language,
            "programming_language": self.programming_language,
            "encoding": self.encoding,
            "content_length_bytes": self.content_length_bytes,
            "content_sha256": self.content_sha256,
            "provenance": self.provenance.to_dict(),
            "training": self.training.to_dict(),
            "metadata": self.metadata.to_dict(),
            "security": self.security.to_dict(),
            "quality_status": _enum_json(self.quality_status),
            "validation_status": _enum_json(self.validation_status),
            "filtering_history": [event.to_dict() for event in self.filtering_history],
            "duplicate_of": self.duplicate_of,
        }

    def to_json(self) -> str:
        """Return canonical JSON: sorted keys, compact separators, UTF-8 text."""
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"

    @property
    def fingerprint(self) -> str:
        """SHA-256 of this record's canonical serialized representation."""
        return hashlib.sha256(self.to_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, data: Any) -> "DatasetRecord":
        keys = {"schema_version", "sample_id", "dataset_id", "content", "content_type", "content_language", "programming_language", "encoding", "content_length_bytes", "content_sha256", "provenance", "training", "metadata", "security", "quality_status", "validation_status", "filtering_history", "duplicate_of"}
        value = dict(_check_keys(data, keys, "record"))
        value["provenance"] = SourceProvenance.from_dict(value["provenance"])
        value["training"] = TrainingMetadata.from_dict(value["training"])
        value["metadata"] = RecordMetadata.from_dict(value["metadata"])
        value["security"] = SecurityMetadata.from_dict(value["security"])
        if not isinstance(value["filtering_history"], list):
            _fail("filtering_history", "must be a list")
        value["filtering_history"] = tuple(FilterEvent.from_dict(item) for item in value["filtering_history"])
        return cls(**value)

    @classmethod
    def from_json(cls, text: str) -> "DatasetRecord":
        data = _loads_strict(text, "record JSON")
        return cls.from_dict(data)


@dataclass(frozen=True, slots=True)
class ProvenancePolicy:
    required_fields: tuple[str, ...] = ("source_id", "license_id", "permission_status")
    require_permission_decision_before_acquisition: bool = True
    reject_unpermitted_sources: bool = True
    require_attribution_when_permitted: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.required_fields, (list, tuple)):
            _fail("provenance_requirements.required_fields", "must be a list or tuple")
        fields = _string_list(list(self.required_fields), "provenance_requirements.required_fields")
        allowed = {"source_id", "source_url", "repository_id", "license_id", "license_status", "attribution", "retrieved_at", "source_revision", "permission_status", "authorization_basis"}
        unknown = set(fields) - allowed
        if unknown:
            _fail("provenance_requirements.required_fields", f"unsupported field(s): {', '.join(sorted(unknown))}")
        object.__setattr__(self, "required_fields", fields)
        for name in ("require_permission_decision_before_acquisition", "reject_unpermitted_sources", "require_attribution_when_permitted"):
            if not isinstance(getattr(self, name), bool):
                _fail(f"provenance_requirements.{name}", "must be a boolean")

    def to_dict(self) -> dict[str, Any]:
        return {"required_fields": list(self.required_fields), "require_permission_decision_before_acquisition": self.require_permission_decision_before_acquisition, "reject_unpermitted_sources": self.reject_unpermitted_sources, "require_attribution_when_permitted": self.require_attribution_when_permitted}

    @classmethod
    def from_dict(cls, data: Any) -> "ProvenancePolicy":
        value = _check_keys(data, {"required_fields", "require_permission_decision_before_acquisition", "reject_unpermitted_sources", "require_attribution_when_permitted"}, "provenance_requirements")
        value = dict(value)
        value["required_fields"] = tuple(value["required_fields"]) if isinstance(value["required_fields"], list) else value["required_fields"]
        return cls(**value)


@dataclass(frozen=True, slots=True)
class ValidationPolicy:
    require_content_hash: bool = True
    reject_empty_content: bool = True
    reject_unknown_fields: bool = True
    require_language_classification: bool = False
    require_programming_language_for_code: bool = True

    def __post_init__(self) -> None:
        for name in ("require_content_hash", "reject_empty_content", "reject_unknown_fields", "require_language_classification", "require_programming_language_for_code"):
            if not isinstance(getattr(self, name), bool):
                _fail(f"validation_policy.{name}", "must be a boolean")
        if not self.reject_empty_content:
            _fail("validation_policy.reject_empty_content", "must remain true in schema version 1")
        if not self.reject_unknown_fields:
            _fail("validation_policy.reject_unknown_fields", "must remain true in schema version 1")
        if not self.require_content_hash:
            _fail("validation_policy.require_content_hash", "must remain true in schema version 1")

    def to_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in ("require_content_hash", "reject_empty_content", "reject_unknown_fields", "require_language_classification", "require_programming_language_for_code")}

    @classmethod
    def from_dict(cls, data: Any) -> "ValidationPolicy":
        keys = {"require_content_hash", "reject_empty_content", "reject_unknown_fields", "require_language_classification", "require_programming_language_for_code"}
        return cls(**_check_keys(data, keys, "validation_policy"))


@dataclass(frozen=True, slots=True)
class ProcessingConfig:
    pipeline_version: str = "0.1.0"
    default_encoding: str = "utf-8"
    preserve_raw_content: bool = True
    deterministic_serialization: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "pipeline_version", _text(self.pipeline_version, "processing_config.pipeline_version"))
        default_encoding = _text(self.default_encoding, "processing_config.default_encoding")
        if default_encoding.lower().replace("_", "-") != "utf-8":
            _fail("processing_config.default_encoding", "must be utf-8 in schema version 1")
        object.__setattr__(self, "default_encoding", "utf-8")
        for name in ("preserve_raw_content", "deterministic_serialization"):
            if not isinstance(getattr(self, name), bool):
                _fail(f"processing_config.{name}", "must be a boolean")
        if not self.preserve_raw_content:
            _fail("processing_config.preserve_raw_content", "must remain true for dataset traceability")
        if not self.deterministic_serialization:
            _fail("processing_config.deterministic_serialization", "must remain true in schema version 1")

    def to_dict(self) -> dict[str, Any]:
        return {"pipeline_version": self.pipeline_version, "default_encoding": self.default_encoding, "preserve_raw_content": self.preserve_raw_content, "deterministic_serialization": self.deterministic_serialization}

    @classmethod
    def from_dict(cls, data: Any) -> "ProcessingConfig":
        keys = {"pipeline_version", "default_encoding", "preserve_raw_content", "deterministic_serialization"}
        return cls(**_check_keys(data, keys, "processing_config"))


@dataclass(frozen=True, slots=True)
class DatasetConfig:
    dataset_id: str
    dataset_version: str
    name: str
    scope: str
    supported_content_types: tuple[str, ...]
    supported_programming_languages: tuple[str, ...]
    supported_content_languages: tuple[str, ...]
    training_categories: tuple[str, ...]
    training_objectives: tuple[str, ...]
    quality_states: tuple[str, ...]
    provenance_requirements: ProvenancePolicy = field(default_factory=ProvenancePolicy)
    validation_policy: ValidationPolicy = field(default_factory=ValidationPolicy)
    processing_config: ProcessingConfig = field(default_factory=ProcessingConfig)
    config_version: int = CONFIG_VERSION
    future_extensions: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "dataset_id", _identifier(self.dataset_id, "dataset_id"))
        if not isinstance(self.dataset_version, str) or not _SEMVER_PATTERN.fullmatch(self.dataset_version):
            _fail("dataset_version", "must use semantic version syntax (for example, 0.1.0)")
        object.__setattr__(self, "name", _text(self.name, "name"))
        object.__setattr__(self, "scope", _slug(self.scope, "scope"))
        if isinstance(self.config_version, bool) or not isinstance(self.config_version, int) or self.config_version != CONFIG_VERSION:
            _fail("config_version", f"unsupported config version; this build supports {CONFIG_VERSION}")
        for attr in ("supported_content_types", "supported_programming_languages", "training_categories", "training_objectives", "quality_states"):
            raw = getattr(self, attr)
            items = _string_list(list(raw) if isinstance(raw, tuple) else raw, attr, slug_items=True)
            if not items:
                _fail(attr, "must contain at least one supported value")
            object.__setattr__(self, attr, items)
        raw_languages = list(self.supported_content_languages) if isinstance(self.supported_content_languages, tuple) else self.supported_content_languages
        language_values = _string_list(raw_languages, "supported_content_languages")
        normalized_languages = tuple(_language_tag(item, "supported_content_languages[]") for item in language_values)
        if not normalized_languages:
            _fail("supported_content_languages", "must contain at least one supported value")
        if len(set(normalized_languages)) != len(normalized_languages):
            _fail("supported_content_languages", "must not contain duplicate entries after normalization")
        object.__setattr__(self, "supported_content_languages", normalized_languages)
        for item in self.supported_content_types:
            if item not in {value.value for value in ContentType}:
                _fail("supported_content_types", f"unsupported content type {item!r}")
        for item in self.supported_content_languages:
            _language_tag(item, "supported_content_languages[]")
        for item in self.quality_states:
            if item not in {value.value for value in QualityStatus}:
                _fail("quality_states", f"unsupported quality state {item!r}")
        if not isinstance(self.provenance_requirements, ProvenancePolicy):
            _fail("provenance_requirements", "must be ProvenancePolicy")
        if not isinstance(self.validation_policy, ValidationPolicy):
            _fail("validation_policy", "must be ValidationPolicy")
        if not isinstance(self.processing_config, ProcessingConfig):
            _fail("processing_config", "must be ProcessingConfig")
        if not isinstance(self.future_extensions, Mapping):
            _fail("future_extensions", "must be a JSON object")
        extension_input = dict(self.future_extensions)
        if any(not isinstance(key, str) for key in extension_input):
            _fail("future_extensions", "all object keys must be strings")
        extensions = _json_value(extension_input, "future_extensions")
        object.__setattr__(self, "future_extensions", extensions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_version": self.config_version,
            "dataset_id": self.dataset_id,
            "dataset_version": self.dataset_version,
            "name": self.name,
            "scope": self.scope,
            "supported_content_types": list(self.supported_content_types),
            "supported_programming_languages": list(self.supported_programming_languages),
            "supported_content_languages": list(self.supported_content_languages),
            "training_categories": list(self.training_categories),
            "training_objectives": list(self.training_objectives),
            "quality_states": list(self.quality_states),
            "provenance_requirements": self.provenance_requirements.to_dict(),
            "validation_policy": self.validation_policy.to_dict(),
            "processing_config": self.processing_config.to_dict(),
            "future_extensions": dict(self.future_extensions),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"

    @classmethod
    def from_dict(cls, data: Any) -> "DatasetConfig":
        keys = {"config_version", "dataset_id", "dataset_version", "name", "scope", "supported_content_types", "supported_programming_languages", "supported_content_languages", "training_categories", "training_objectives", "quality_states", "provenance_requirements", "validation_policy", "processing_config", "future_extensions"}
        value = dict(_check_keys(data, keys, "dataset_config"))
        for name in ("supported_content_types", "supported_programming_languages", "supported_content_languages", "training_categories", "training_objectives", "quality_states"):
            value[name] = tuple(value[name]) if isinstance(value[name], list) else value[name]
        value["provenance_requirements"] = ProvenancePolicy.from_dict(value["provenance_requirements"])
        value["validation_policy"] = ValidationPolicy.from_dict(value["validation_policy"])
        value["processing_config"] = ProcessingConfig.from_dict(value["processing_config"])
        return cls(**value)

    @classmethod
    def from_json(cls, text: str) -> "DatasetConfig":
        return cls.from_dict(_loads_strict(text, "dataset config JSON"))


def _loads_strict(text: str, field_name: str) -> Any:
    if not isinstance(text, str):
        _fail(field_name, "must be text")

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                _fail(field_name, f"contains duplicate object key {key!r}")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        _fail(field_name, f"contains invalid numeric constant {value}")

    try:
        return json.loads(text, object_pairs_hook=reject_duplicates, parse_constant=reject_constant)
    except SchemaValidationError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise SchemaValidationError(f"{field_name}: invalid JSON ({exc})") from None


def validate_record_against_config(record: DatasetRecord, config: DatasetConfig) -> None:
    """Validate one typed record against the declared dataset configuration."""
    if not isinstance(record, DatasetRecord):
        _fail("record", "must be DatasetRecord")
    if not isinstance(config, DatasetConfig):
        _fail("config", "must be DatasetConfig")
    if record.dataset_id != config.dataset_id:
        _fail("dataset_id", f"record belongs to {record.dataset_id!r}, expected {config.dataset_id!r}")
    provenance_values = record.provenance.to_dict()
    for required_field in config.provenance_requirements.required_fields:
        if provenance_values.get(required_field) in (None, ""):
            _fail(f"provenance.{required_field}", "is required by dataset provenance policy")
    if record.content_type.value not in config.supported_content_types:
        _fail("content_type", f"{record.content_type.value!r} is not supported by this dataset")
    if record.programming_language and record.programming_language not in config.supported_programming_languages:
        _fail("programming_language", f"{record.programming_language!r} is not supported by this dataset")
    if record.content_language and record.content_language not in config.supported_content_languages:
        _fail("content_language", f"{record.content_language!r} is not supported by this dataset")
    if config.validation_policy.require_language_classification and record.content_language is None:
        _fail("content_language", "is required by dataset validation policy")
    if config.validation_policy.require_programming_language_for_code and record.content_type is ContentType.SOURCE_CODE and record.programming_language is None:
        _fail("programming_language", "is required for source_code records by dataset validation policy")
    if record.training.category not in config.training_categories:
        _fail("training.category", f"{record.training.category!r} is not supported by this dataset")
    if record.training.objective not in config.training_objectives:
        _fail("training.objective", f"{record.training.objective!r} is not supported by this dataset")
    if record.quality_status.value not in config.quality_states:
        _fail("quality_status", f"{record.quality_status.value!r} is not supported by this dataset")
    if config.provenance_requirements.reject_unpermitted_sources and record.provenance.permission_status in {PermissionStatus.REJECTED, PermissionStatus.RESTRICTED}:
        _fail("provenance.permission_status", "source is rejected or restricted by dataset policy")
    if config.provenance_requirements.require_attribution_when_permitted and record.provenance.permission_status is PermissionStatus.PERMITTED and not record.provenance.attribution:
        _fail("provenance.attribution", "is required by dataset policy for permitted sources")
    if config.validation_policy.require_content_hash and not record.content_sha256:
        _fail("content_sha256", "is required by dataset validation policy")


def validate_split_isolation(records: Iterable[DatasetRecord]) -> None:
    """Reject leakage groups whose samples are assigned to multiple splits."""
    groups: dict[str, set[Split]] = {}
    for record in records:
        if not isinstance(record, DatasetRecord):
            _fail("records", "all items must be DatasetRecord")
        group = record.security.leakage_group_id
        if group and record.training.split is not Split.UNASSIGNED:
            groups.setdefault(group, set()).add(record.training.split)
    conflicts = {group: sorted(split.value for split in splits) for group, splits in groups.items() if len(splits) > 1}
    if conflicts:
        details = "; ".join(f"{group}: {', '.join(splits)}" for group, splits in sorted(conflicts.items()))
        _fail("training.split", f"leakage group spans multiple splits ({details})")


def validate_dataset_records(records: Iterable[DatasetRecord], config: DatasetConfig) -> None:
    """Validate record uniqueness, per-record policy, and split isolation."""
    seen: set[str] = set()
    materialized = tuple(records)
    for record in materialized:
        if not isinstance(record, DatasetRecord):
            _fail("records", "all items must be DatasetRecord")
        if record.sample_id in seen:
            _fail("sample_id", f"duplicate sample identifier {record.sample_id!r}")
        seen.add(record.sample_id)
        validate_record_against_config(record, config)
    by_id = {record.sample_id: record for record in materialized}
    for record in materialized:
        if record.duplicate_of and record.duplicate_of not in by_id:
            _fail("duplicate_of", f"references unknown sample {record.duplicate_of!r}")
        if record.duplicate_of:
            original = by_id[record.duplicate_of]
            if record.training.split is not Split.UNASSIGNED and original.training.split is not Split.UNASSIGNED and record.training.split is not original.training.split:
                _fail("training.split", "duplicate and original samples must share a split")
    hash_splits: dict[str, set[Split]] = {}
    for record in materialized:
        if record.training.split is not Split.UNASSIGNED:
            hash_splits.setdefault(record.content_sha256 or "", set()).add(record.training.split)
    conflicting_hashes = [digest for digest, splits in hash_splits.items() if len(splits) > 1]
    if conflicting_hashes:
        _fail("training.split", "identical content hashes must not cross dataset splits")
    validate_split_isolation(materialized)


def find_duplicate_groups(records: Iterable[DatasetRecord]) -> tuple[tuple[str, ...], ...]:
    """Return sorted groups of sample IDs with identical UTF-8 content hashes."""
    by_hash: dict[str, list[str]] = {}
    for record in records:
        if not isinstance(record, DatasetRecord):
            _fail("records", "all items must be DatasetRecord")
        by_hash.setdefault(record.content_sha256 or "", []).append(record.sample_id)
    groups = [tuple(sorted(sample_ids)) for sample_ids in by_hash.values() if len(sample_ids) > 1]
    return tuple(sorted(groups))
