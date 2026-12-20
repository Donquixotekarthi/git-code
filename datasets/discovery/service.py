"""Provider-independent source discovery orchestration and deterministic filtering."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

from .models import DiscoveryQuery, SourceCandidate
from .providers import ProviderSearchPage, SourceSearchProvider


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    query: DiscoveryQuery
    candidates: tuple[SourceCandidate, ...]
    fetched_count: int
    filtered_count: int
    total_available: int | None
    incomplete_results: bool
    warnings: tuple[str, ...]
    started_at: str
    completed_at: str

    def to_dict(self) -> dict[str, object]:
        return {
            "query": self.query.to_dict(),
            "fetched_count": self.fetched_count,
            "accepted_count": len(self.candidates),
            "filtered_count": self.filtered_count,
            "total_available": self.total_available,
            "incomplete_results": self.incomplete_results,
            "warnings": list(self.warnings),
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "candidates": [candidate.to_dict() for candidate in self.candidates],
        }


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


class SourceDiscoveryService:
    """Run a bounded search and apply deterministic metadata filters."""

    def __init__(self, providers: Mapping[str, SourceSearchProvider]) -> None:
        self._providers = dict(providers)
        if not self._providers:
            raise ValueError("at least one source provider must be configured")

    def discover(self, query: DiscoveryQuery) -> DiscoveryResult:
        started_at = _now_utc()
        provider = self._providers.get(query.provider.value)
        if provider is None:
            raise ValueError(f"no provider configured for {query.provider.value!r}")
        page: ProviderSearchPage = provider.search(query)
        unique: dict[str, SourceCandidate] = {}
        for candidate in page.candidates:
            if candidate.provider is not query.provider:
                raise ValueError("provider returned a candidate for a different provider")
            unique.setdefault(candidate.source_id, candidate)
        fetched_count = len(page.candidates)
        accepted: list[SourceCandidate] = []
        for candidate in unique.values():
            if not query.include_forks and candidate.is_fork:
                continue
            if not query.include_archived and candidate.is_archived:
                continue
            if query.minimum_stars is not None and (candidate.stars is None or candidate.stars < query.minimum_stars):
                continue
            if query.programming_languages:
                has_match = bool(set(query.programming_languages).intersection(candidate.programming_languages))
                if query.require_language_match and not has_match:
                    continue
                if candidate.programming_languages and not has_match:
                    continue
            if query.content_languages:
                has_match = bool(set(query.content_languages).intersection(candidate.content_languages))
                if query.require_language_match and not has_match:
                    continue
                if candidate.content_languages and not has_match:
                    continue
            accepted.append(candidate)
        accepted = accepted[:query.limit]
        return DiscoveryResult(
            query=query,
            candidates=tuple(accepted),
            fetched_count=fetched_count,
            filtered_count=fetched_count - len(accepted),
            total_available=page.total_available,
            incomplete_results=page.incomplete_results,
            warnings=page.warnings,
            started_at=started_at,
            completed_at=_now_utc(),
        )
