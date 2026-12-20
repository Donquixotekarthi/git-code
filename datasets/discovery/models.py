"""Typed contracts for metadata-only training-source discovery."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import re
from typing import Any, Mapping
from urllib.parse import urlsplit

from datasets.schemas import ContentType

DISCOVERY_SCHEMA_VERSION = 1
REGISTRY_VERSION = 1
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SLUG_RE = re.compile(r"^[a-z][a-z0-9_+#.-]{0,63}$")
_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_TOPIC_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
_TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+/-]{0,127}$")


class DiscoveryValidationError(ValueError):
    """Raised when a discovery query or source candidate is invalid."""


def _text(value: Any, field_name: str, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip():
        raise DiscoveryValidationError(f"{field_name} must be a non-empty string")
    if "\x00" in value or any(ord(ch) < 32 and ch not in "\t\n\r" for ch in value):
        raise DiscoveryValidationError(f"{field_name} contains control characters")
    return value.strip()


def _bounded_text(value: Any, field_name: str, maximum: int, *, optional: bool = False) -> str | None:
    result = _text(value, field_name, optional=optional)
    if result is not None and len(result) > maximum:
        raise DiscoveryValidationError(f"{field_name} must not exceed {maximum} characters")
    return result


def _timestamp(value: Any, field_name: str, *, optional: bool = False) -> str | None:
    value = _text(value, field_name, optional=optional)
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DiscoveryValidationError(f"{field_name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise DiscoveryValidationError(f"{field_name} must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _url(value: Any, field_name: str, provider: "SourceProvider") -> str:
    value = _bounded_text(value, field_name, 2048)
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as exc:
        raise DiscoveryValidationError(f"{field_name} is not a valid HTTPS URL") from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise DiscoveryValidationError(f"{field_name} must be HTTPS and contain no embedded credentials")
    if any(ch.isspace() for ch in value):
        raise DiscoveryValidationError(f"{field_name} must not contain whitespace")
    host = parsed.hostname.lower()
    if provider is SourceProvider.GITHUB and host != "github.com":
        raise DiscoveryValidationError("source_url for github must use github.com")
    if provider is SourceProvider.HUGGINGFACE and host != "huggingface.co":
        raise DiscoveryValidationError("source_url for huggingface must use huggingface.co")
    return value


def _string_tuple(values: Any, field_name: str, pattern: re.Pattern[str], *, normalize_lower: bool = True, max_items: int = 100) -> tuple[str, ...]:
    if not isinstance(values, (list, tuple)):
        raise DiscoveryValidationError(f"{field_name} must be a list or tuple")
    if len(values) > max_items:
        raise DiscoveryValidationError(f"{field_name} exceeds {max_items} items")
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(values):
        item = _text(item, f"{field_name}[{index}]")
        if normalize_lower:
            normalized = item.lower()
        elif pattern is _LANGUAGE_RE:
            parts = item.split("-")
            normalized = "-".join([parts[0].lower(), *(part.upper() if len(part) == 2 else part for part in parts[1:])])
        else:
            normalized = item
        if not pattern.fullmatch(normalized):
            raise DiscoveryValidationError(f"{field_name}[{index}] has an invalid value")
        if normalized not in seen:
            result.append(normalized)
            seen.add(normalized)
    return tuple(result)


def _json_object(value: Any, field_name: str) -> dict[str, Any]:
    def validate(item: Any, path: str) -> None:
        if item is None or isinstance(item, (str, bool, int)):
            return
        if isinstance(item, float):
            if item != item or item in (float("inf"), float("-inf")):
                raise DiscoveryValidationError(f"{path} must be finite")
            return
        if isinstance(item, list):
            for index, child in enumerate(item):
                validate(child, f"{path}[{index}]")
            return
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise DiscoveryValidationError(f"{path} keys must be strings")
                validate(child, f"{path}.{key}")
            return
        raise DiscoveryValidationError(f"{path} must contain only JSON-compatible values")

    if not isinstance(value, dict):
        raise DiscoveryValidationError(f"{field_name} must be a JSON object")
    try:
        validate(value, field_name)
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(encoded.encode("utf-8")) > 65_536:
            raise DiscoveryValidationError(f"{field_name} exceeds the 64 KiB metadata limit")
        return json.loads(encoded)
    except (TypeError, ValueError, RecursionError) as exc:
        if isinstance(exc, DiscoveryValidationError):
            raise
        raise DiscoveryValidationError(f"{field_name} must contain finite JSON-compatible values") from exc


def _nonnegative_int(value: Any, field_name: str, *, optional: bool = True) -> int | None:
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise DiscoveryValidationError(f"{field_name} must be a non-negative integer")
    return value


def _enum(value: Any, enum_type: type[Enum], field_name: str) -> Enum:
    if isinstance(value, enum_type):
        return value
    if not isinstance(value, str):
        raise DiscoveryValidationError(f"{field_name} must be a string enum value")
    try:
        return enum_type(value)
    except ValueError as exc:
        expected = ", ".join(item.value for item in enum_type)
        raise DiscoveryValidationError(f"{field_name} has unsupported value {value!r}; expected {expected}") from exc


def _strict_object(data: Any, keys: set[str], field_name: str) -> Mapping[str, Any]:
    if not isinstance(data, dict):
        raise DiscoveryValidationError(f"{field_name} must be a JSON object")
    missing = keys - set(data)
    unknown = set(data) - keys
    if missing:
        raise DiscoveryValidationError(f"{field_name} is missing: {', '.join(sorted(missing))}")
    if unknown:
        raise DiscoveryValidationError(f"{field_name} has unknown fields: {', '.join(sorted(unknown))}")
    return data


class SourceProvider(str, Enum):
    GITHUB = "github"
    HUGGINGFACE = "huggingface"
    MANUAL = "manual"


class SourceType(str, Enum):
    REPOSITORY = "repository"
    DATASET = "dataset"
    DOCUMENTATION = "documentation"
    PACKAGE = "package"
    OTHER = "other"


class SourceReviewStatus(str, Enum):
    PENDING = "pending"
    SHORTLISTED = "shortlisted"
    DEFERRED = "deferred"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class DiscoveryQuery:
    provider: SourceProvider
    text: str
    limit: int = 20
    programming_languages: tuple[str, ...] = ()
    content_languages: tuple[str, ...] = ()
    minimum_stars: int | None = None
    include_forks: bool = False
    include_archived: bool = False
    require_language_match: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider", _enum(self.provider, SourceProvider, "provider"))
        text = _text(self.text, "text")
        if any(ord(ch) < 32 for ch in text):
            raise DiscoveryValidationError("text must not contain control characters")
        if len(text) > 200:
            raise DiscoveryValidationError("text must not exceed 200 characters")
        object.__setattr__(self, "text", text)
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) or not 1 <= self.limit <= 100:
            raise DiscoveryValidationError("limit must be an integer between 1 and 100")
        object.__setattr__(self, "programming_languages", _string_tuple(self.programming_languages, "programming_languages", _SLUG_RE))
        object.__setattr__(self, "content_languages", _string_tuple(self.content_languages, "content_languages", _LANGUAGE_RE, normalize_lower=False))
        object.__setattr__(self, "minimum_stars", _nonnegative_int(self.minimum_stars, "minimum_stars"))
        for name in ("include_forks", "include_archived", "require_language_match"):
            if not isinstance(getattr(self, name), bool):
                raise DiscoveryValidationError(f"{name} must be a boolean")
        if self.provider is not SourceProvider.GITHUB and self.minimum_stars is not None:
            raise DiscoveryValidationError("minimum_stars is only supported by the github provider")
        if self.require_language_match and not (self.programming_languages or self.content_languages):
            raise DiscoveryValidationError("require_language_match requires at least one language filter")

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider.value,
            "text": self.text,
            "limit": self.limit,
            "programming_languages": list(self.programming_languages),
            "content_languages": list(self.content_languages),
            "minimum_stars": self.minimum_stars,
            "include_forks": self.include_forks,
            "include_archived": self.include_archived,
            "require_language_match": self.require_language_match,
        }


@dataclass(frozen=True, slots=True)
class SourceCandidate:
    source_id: str
    provider: SourceProvider
    external_id: str
    name: str
    source_url: str
    source_type: SourceType
    discovered_at: str
    last_seen_at: str
    last_updated_at: str | None = None
    description: str | None = None
    programming_languages: tuple[str, ...] = ()
    content_languages: tuple[str, ...] = ()
    content_types: tuple[ContentType, ...] = ()
    topics: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    reported_license: str | None = None
    stars: int | None = None
    forks: int | None = None
    downloads: int | None = None
    likes: int | None = None
    is_fork: bool = False
    is_archived: bool = False
    discovery_query: str = ""
    review_status: SourceReviewStatus = SourceReviewStatus.PENDING
    review_note: str | None = None
    provider_metadata: dict[str, Any] = field(default_factory=dict)
    schema_version: int = DISCOVERY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider", _enum(self.provider, SourceProvider, "provider"))
        object.__setattr__(self, "source_type", _enum(self.source_type, SourceType, "source_type"))
        object.__setattr__(self, "review_status", _enum(self.review_status, SourceReviewStatus, "review_status"))
        source_id = _text(self.source_id, "source_id")
        if not _ID_RE.fullmatch(source_id):
            raise DiscoveryValidationError("source_id must use 1-128 safe identifier characters")
        object.__setattr__(self, "source_id", source_id)
        external_id = _text(self.external_id, "external_id")
        if self.provider in (SourceProvider.GITHUB, SourceProvider.HUGGINGFACE):
            parts = external_id.split("/")
            if len(parts) != 2 or any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", part) for part in parts):
                raise DiscoveryValidationError("external_id must be a namespaced owner/name identifier")
        if len(external_id) > 201:
            raise DiscoveryValidationError("external_id must not exceed 201 characters")
        object.__setattr__(self, "external_id", external_id)
        if source_id != self.make_id(self.provider, external_id):
            raise DiscoveryValidationError("source_id does not match the stable provider/external_id identity")
        object.__setattr__(self, "name", _bounded_text(self.name, "name", 256))
        normalized_url = _url(self.source_url, "source_url", self.provider)
        object.__setattr__(self, "source_url", normalized_url)
        if self.provider is SourceProvider.GITHUB:
            url_parts = [part for part in urlsplit(normalized_url).path.split("/") if part]
            if len(url_parts) != 2 or "/".join(url_parts).casefold() != external_id.casefold():
                raise DiscoveryValidationError("GitHub source_url path must match external_id")
        elif self.provider is SourceProvider.HUGGINGFACE:
            url_parts = [part for part in urlsplit(normalized_url).path.split("/") if part]
            if len(url_parts) != 3 or url_parts[0] != "datasets" or "/".join(url_parts[1:]).casefold() != external_id.casefold():
                raise DiscoveryValidationError("Hugging Face source_url path must identify the matching dataset")
        discovered_at = _timestamp(self.discovered_at, "discovered_at")
        last_seen_at = _timestamp(self.last_seen_at, "last_seen_at")
        object.__setattr__(self, "discovered_at", discovered_at)
        object.__setattr__(self, "last_seen_at", last_seen_at)
        if last_seen_at < discovered_at:
            raise DiscoveryValidationError("last_seen_at must not precede discovered_at")
        object.__setattr__(self, "last_updated_at", _timestamp(self.last_updated_at, "last_updated_at", optional=True))
        object.__setattr__(self, "description", _bounded_text(self.description, "description", 5000, optional=True))
        object.__setattr__(self, "reported_license", _bounded_text(self.reported_license, "reported_license", 256, optional=True))
        object.__setattr__(self, "review_note", _bounded_text(self.review_note, "review_note", 1000, optional=True))
        if self.discovery_query:
            object.__setattr__(self, "discovery_query", _bounded_text(self.discovery_query, "discovery_query", 200))
        elif self.discovery_query is None:
            object.__setattr__(self, "discovery_query", "")
        else:
            raise DiscoveryValidationError("discovery_query must be text")
        object.__setattr__(self, "programming_languages", _string_tuple(self.programming_languages, "programming_languages", _SLUG_RE))
        object.__setattr__(self, "content_languages", _string_tuple(self.content_languages, "content_languages", _LANGUAGE_RE, normalize_lower=False))
        object.__setattr__(self, "topics", _string_tuple(self.topics, "topics", _TOPIC_RE))
        object.__setattr__(self, "tags", _string_tuple(self.tags, "tags", _TAG_RE, max_items=200))
        if not isinstance(self.content_types, (tuple, list)):
            raise DiscoveryValidationError("content_types must be a list or tuple")
        content_types = tuple(_enum(item, ContentType, "content_types[]") for item in self.content_types)
        object.__setattr__(self, "content_types", tuple(dict.fromkeys(content_types)))
        for name in ("stars", "forks", "downloads", "likes"):
            object.__setattr__(self, name, _nonnegative_int(getattr(self, name), name))
        if self.provider is SourceProvider.GITHUB and (self.downloads is not None or self.likes is not None):
            raise DiscoveryValidationError("GitHub candidates cannot contain Hugging Face download/like metrics")
        if self.provider is SourceProvider.HUGGINGFACE and (self.stars is not None or self.forks is not None):
            raise DiscoveryValidationError("Hugging Face candidates cannot contain GitHub star/fork metrics")
        for name in ("is_fork", "is_archived"):
            if not isinstance(getattr(self, name), bool):
                raise DiscoveryValidationError(f"{name} must be a boolean")
        if isinstance(self.schema_version, bool) or self.schema_version != DISCOVERY_SCHEMA_VERSION:
            raise DiscoveryValidationError(f"unsupported source candidate schema_version: {self.schema_version!r}")
        object.__setattr__(self, "provider_metadata", _json_object(self.provider_metadata, "provider_metadata"))
        if self.provider is SourceProvider.GITHUB and self.source_type is not SourceType.REPOSITORY:
            raise DiscoveryValidationError("github candidates must have source_type='repository'")
        if self.provider is SourceProvider.HUGGINGFACE and self.source_type is not SourceType.DATASET:
            raise DiscoveryValidationError("huggingface candidates must have source_type='dataset'")

    @staticmethod
    def make_id(provider: SourceProvider | str, external_id: str) -> str:
        provider_value = _enum(provider, SourceProvider, "provider").value
        external_value = _text(external_id, "external_id")
        digest = hashlib.sha256(f"{provider_value}:{external_value.casefold()}".encode("utf-8")).hexdigest()
        return f"src_{digest}"

    def with_review(self, status: SourceReviewStatus | str, note: str | None = None) -> "SourceCandidate":
        return replace(self, review_status=status, review_note=note)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "source_id": self.source_id,
            "provider": self.provider.value,
            "external_id": self.external_id,
            "name": self.name,
            "source_url": self.source_url,
            "source_type": self.source_type.value,
            "discovered_at": self.discovered_at,
            "last_seen_at": self.last_seen_at,
            "last_updated_at": self.last_updated_at,
            "description": self.description,
            "programming_languages": list(self.programming_languages),
            "content_languages": list(self.content_languages),
            "content_types": [item.value for item in self.content_types],
            "topics": list(self.topics),
            "tags": list(self.tags),
            "reported_license": self.reported_license,
            "stars": self.stars,
            "forks": self.forks,
            "downloads": self.downloads,
            "likes": self.likes,
            "is_fork": self.is_fork,
            "is_archived": self.is_archived,
            "discovery_query": self.discovery_query,
            "review_status": self.review_status.value,
            "review_note": self.review_note,
            "provider_metadata": self.provider_metadata,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"

    @classmethod
    def from_dict(cls, data: Any) -> "SourceCandidate":
        keys = {
            "schema_version", "source_id", "provider", "external_id", "name", "source_url", "source_type",
            "discovered_at", "last_seen_at", "last_updated_at", "description", "programming_languages",
            "content_languages", "content_types", "topics", "tags", "reported_license", "stars", "forks",
            "downloads", "likes", "is_fork", "is_archived", "discovery_query", "review_status", "review_note",
            "provider_metadata",
        }
        value = dict(_strict_object(data, keys, "source_candidate"))
        for name in ("programming_languages", "content_languages", "content_types", "topics", "tags"):
            if isinstance(value[name], list):
                value[name] = tuple(value[name])
        return cls(**value)

    @classmethod
    def from_json(cls, text: str) -> "SourceCandidate":
        if not isinstance(text, str):
            raise DiscoveryValidationError("source_candidate JSON must be text")
        try:
            data = json.loads(text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            raise DiscoveryValidationError(f"invalid source_candidate JSON: {exc}") from exc
        return cls.from_dict(data)


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not permitted: {value}")
