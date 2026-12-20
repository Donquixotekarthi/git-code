"""Bounded, metadata-only adapters for public source catalog APIs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import time
from typing import Any, Mapping, Protocol
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from .models import DiscoveryQuery, SourceCandidate, SourceProvider, SourceType

GITHUB_API = "https://api.github.com/search/repositories"
HUGGINGFACE_API = "https://huggingface.co/api/datasets"
DEFAULT_TIMEOUT_SECONDS = 12
DEFAULT_MAX_RESPONSE_BYTES = 2_000_000
USER_AGENT = "Git-Code-Source-Discovery/0.1"


class SourceProviderError(RuntimeError):
    """Base error for source-provider failures."""


class ProviderRateLimitError(SourceProviderError):
    """Raised when a provider says the discovery request is rate limited."""

    def __init__(self, provider: str, message: str, retry_after_seconds: int | None = None) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.retry_after_seconds = retry_after_seconds


class ProviderRequestError(SourceProviderError):
    """Raised for transport or non-rate-limit HTTP failures."""


class ProviderResponseError(SourceProviderError):
    """Raised when a provider response is malformed or unexpectedly large."""


@dataclass(frozen=True, slots=True)
class ProviderSearchPage:
    candidates: tuple[SourceCandidate, ...]
    total_available: int | None = None
    incomplete_results: bool = False
    warnings: tuple[str, ...] = ()


class SourceSearchProvider(Protocol):
    provider: SourceProvider

    def search(self, query: DiscoveryQuery) -> ProviderSearchPage: ...


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _retry_after(headers: Mapping[str, Any]) -> int | None:
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if raw is not None:
        try:
            return max(0, int(raw))
        except (TypeError, ValueError):
            pass
    reset = headers.get("X-RateLimit-Reset") or headers.get("x-ratelimit-reset")
    if reset is not None:
        try:
            return max(0, int(reset) - int(time.time()))
        except (TypeError, ValueError):
            pass
    return None


def _fetch_json(request: Request, *, timeout: int, max_response_bytes: int, expected_host: str, provider: str) -> tuple[Any, Mapping[str, Any]]:
    try:
        response = urlopen(request, timeout=timeout)
    except HTTPError as exc:
        headers = exc.headers or {}
        body = exc.read(4096).decode("utf-8", errors="replace") if hasattr(exc, "read") else ""
        has_retry_after = headers.get("Retry-After") is not None or headers.get("retry-after") is not None
        primary_limit_exhausted = str(headers.get("X-RateLimit-Remaining", "")) == "0"
        is_rate_limited = exc.code == 429 or (
            exc.code == 403 and (has_retry_after or primary_limit_exhausted or "rate limit" in body.lower())
        )
        if is_rate_limited:
            message = "search request rate limited; stop and respect the provider reset headers"
            raise ProviderRateLimitError(provider, message, _retry_after(headers)) from exc
        raise ProviderRequestError(f"{provider}: HTTP {exc.code} {exc.reason}: {body[:300]}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderRequestError(f"{provider}: network request failed: {exc}") from exc

    with response:
        final_url = response.geturl() if hasattr(response, "geturl") else request.full_url
        from urllib.parse import urlsplit
        if urlsplit(final_url).hostname != expected_host:
            raise ProviderResponseError(f"{provider}: redirected to an unexpected host")
        raw = response.read(max_response_bytes + 1)
        headers = response.headers or {}
    if len(raw) > max_response_bytes:
        raise ProviderResponseError(f"{provider}: response exceeded {max_response_bytes} bytes")
    try:
        payload = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_json_pairs,
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ProviderResponseError(f"{provider}: response was not valid finite UTF-8 JSON") from exc
    return payload, headers


def _unique_json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _optional_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _optional_text(value: Any) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _topic_list(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str) and item and len(item) <= 128 and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:+/-]{0,127}", item))[:200]


def _language_tags(tags: tuple[str, ...], prefix: str) -> tuple[str, ...]:
    values = []
    for tag in tags:
        if tag.startswith(prefix):
            value = tag.split(":", 1)[1]
            if re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", value):
                values.append(value)
    return tuple(values)


class GitHubRepositoryProvider:
    """Search public GitHub repository metadata; never clones or downloads content."""

    provider = SourceProvider.GITHUB

    def __init__(self, token: str | None = None, *, timeout: int = DEFAULT_TIMEOUT_SECONDS, max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 30:
            raise ValueError("timeout must be an integer between 1 and 30 seconds")
        if isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int) or not 1024 <= max_response_bytes <= 4_000_000:
            raise ValueError("max_response_bytes must be between 1024 and 4000000")
        if token is not None and (not isinstance(token, str) or not token.strip()):
            raise ValueError("token must be a non-empty string when supplied")
        self._token = token.strip() if token else None
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes

    def search(self, query: DiscoveryQuery) -> ProviderSearchPage:
        if query.provider is not self.provider:
            raise ValueError("GitHub provider requires a github DiscoveryQuery")
        qualifiers = [query.text]
        if not query.include_forks:
            qualifiers.append("fork:false")
        if not query.include_archived:
            qualifiers.append("archived:false")
        if query.minimum_stars is not None:
            qualifiers.append(f"stars:>={query.minimum_stars}")
        if len(query.programming_languages) == 1:
            qualifiers.append(f"language:{query.programming_languages[0]}")
        search_text = " ".join(qualifiers)
        if len(search_text) > 256:
            raise ValueError("GitHub search query including qualifiers must not exceed 256 characters")
        url = f"{GITHUB_API}?{urlencode({'q': search_text, 'sort': 'stars', 'order': 'desc', 'per_page': query.limit})}"
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        request = Request(url, headers=headers, method="GET")
        payload, _ = _fetch_json(request, timeout=self.timeout, max_response_bytes=self.max_response_bytes, expected_host="api.github.com", provider="github")
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            raise ProviderResponseError("github: response must contain an items array")
        total = _optional_int(payload.get("total_count"))
        incomplete = payload.get("incomplete_results", False)
        if not isinstance(incomplete, bool):
            raise ProviderResponseError("github: incomplete_results must be a boolean")
        candidates: list[SourceCandidate] = []
        warnings: list[str] = []
        for index, item in enumerate(payload["items"]):
            if not isinstance(item, dict):
                warnings.append(f"skipped malformed repository item at index {index}")
                continue
            external_id = _optional_text(item.get("full_name"))
            name = _optional_text(item.get("name"))
            source_url = _optional_text(item.get("html_url"))
            if not external_id or not name or not source_url:
                warnings.append(f"skipped repository item without identity/name/url at index {index}")
                continue
            language = _optional_text(item.get("language"))
            private_flag = item.get("private", False)
            fork_flag = item.get("fork", False)
            archived_flag = item.get("archived", False)
            if not all(isinstance(flag, bool) for flag in (private_flag, fork_flag, archived_flag)):
                warnings.append(f"skipped repository item with invalid visibility/fork/archive flags: {external_id!r}")
                continue
            if private_flag:
                warnings.append(f"skipped private repository result: {external_id!r}")
                continue
            license_info = item.get("license") if isinstance(item.get("license"), dict) else {}
            license_hint = _optional_text(license_info.get("spdx_id")) or _optional_text(license_info.get("name"))
            updated = _optional_text(item.get("updated_at"))
            try:
                candidates.append(SourceCandidate(
                    source_id=SourceCandidate.make_id(self.provider, external_id),
                    provider=self.provider,
                    external_id=external_id,
                    name=name,
                    source_url=source_url,
                    source_type=SourceType.REPOSITORY,
                    discovered_at=_utc_now(),
                    last_seen_at=_utc_now(),
                    last_updated_at=updated,
                    description=_optional_text(item.get("description")),
                    programming_languages=(language,) if language else (),
                    content_types=(),
                    topics=_topic_list(item.get("topics")),
                    reported_license=license_hint,
                    stars=_optional_int(item.get("stargazers_count")),
                    forks=_optional_int(item.get("forks_count")),
                    is_fork=fork_flag,
                    is_archived=archived_flag,
                    discovery_query=query.text,
                    provider_metadata={
                        "default_branch": _optional_text(item.get("default_branch")),
                        "owner": (item.get("owner") or {}).get("login") if isinstance(item.get("owner"), dict) else None,
                    },
                ))
            except (ValueError, TypeError) as exc:
                warnings.append(f"skipped invalid repository item {external_id!r}: {exc}")
        return ProviderSearchPage(tuple(candidates), total, incomplete, tuple(warnings))


class HuggingFaceDatasetProvider:
    """Search public Hugging Face dataset-card metadata; never fetch dataset files."""

    provider = SourceProvider.HUGGINGFACE

    def __init__(self, *, timeout: int = DEFAULT_TIMEOUT_SECONDS, max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES) -> None:
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 1 <= timeout <= 30:
            raise ValueError("timeout must be an integer between 1 and 30 seconds")
        if isinstance(max_response_bytes, bool) or not isinstance(max_response_bytes, int) or not 1024 <= max_response_bytes <= 4_000_000:
            raise ValueError("max_response_bytes must be between 1024 and 4000000")
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes

    def search(self, query: DiscoveryQuery) -> ProviderSearchPage:
        if query.provider is not self.provider:
            raise ValueError("Hugging Face provider requires a huggingface DiscoveryQuery")
        query_params = [
            ("search", query.text),
            ("limit", query.limit),
            ("expand", "description"),
            ("expand", "lastModified"),
            ("expand", "cardData"),
            ("expand", "tags"),
        ]
        url = f"{HUGGINGFACE_API}?{urlencode(query_params)}"
        request = Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}, method="GET")
        payload, _ = _fetch_json(request, timeout=self.timeout, max_response_bytes=self.max_response_bytes, expected_host="huggingface.co", provider="huggingface")
        if not isinstance(payload, list):
            raise ProviderResponseError("huggingface: response must be a JSON array")
        candidates: list[SourceCandidate] = []
        warnings: list[str] = []
        for index, item in enumerate(payload):
            if not isinstance(item, dict):
                warnings.append(f"skipped malformed dataset item at index {index}")
                continue
            external_id = _optional_text(item.get("id"))
            if item.get("private") is True:
                warnings.append(f"skipped private dataset result: {external_id or 'unknown'}")
                continue
            if not external_id or "/" not in external_id:
                warnings.append(f"skipped dataset item without a namespaced id at index {index}")
                continue
            encoded_id = quote(external_id, safe="/")
            tags = _topic_list(item.get("tags"))
            content_languages = _language_tags(tags, "language:")
            programming_languages = tuple(
                tag.split(":", 1)[1].lower()
                for tag in tags
                if tag.startswith(("programming_language:", "programming-language:"))
                and re.fullmatch(r"[A-Za-z][A-Za-z0-9_+#.-]{0,63}", tag.split(":", 1)[1])
            )
            license_hint = next((tag.split(":", 1)[1] for tag in tags if tag.startswith("license:") and tag.split(":", 1)[1]), None)
            card_data = item.get("cardData") if isinstance(item.get("cardData"), dict) else {}
            if not license_hint:
                license_hint = _optional_text(card_data.get("license"))
            updated = _optional_text(item.get("lastModified"))
            try:
                candidates.append(SourceCandidate(
                    source_id=SourceCandidate.make_id(self.provider, external_id),
                    provider=self.provider,
                    external_id=external_id,
                    name=external_id.rsplit("/", 1)[-1],
                    source_url=f"https://huggingface.co/datasets/{encoded_id}",
                    source_type=SourceType.DATASET,
                    discovered_at=_utc_now(),
                    last_seen_at=_utc_now(),
                    last_updated_at=updated,
                    description=_optional_text(item.get("description")) or _optional_text(card_data.get("pretty_name")),
                    programming_languages=programming_languages,
                    content_languages=content_languages,
                    content_types=(),
                    tags=tags,
                    topics=tuple(tag for tag in tags if ":" not in tag),
                    reported_license=license_hint,
                    downloads=_optional_int(item.get("downloads")),
                    likes=_optional_int(item.get("likes")),
                    discovery_query=query.text,
                    provider_metadata={"gated": item.get("gated") if isinstance(item.get("gated"), (bool, str)) else None},
                ))
            except (ValueError, TypeError) as exc:
                warnings.append(f"skipped invalid dataset item {external_id!r}: {exc}")
        return ProviderSearchPage(tuple(candidates), None, False, tuple(warnings))
