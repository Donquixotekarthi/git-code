"""Atomic, versioned JSON registry for discovered source metadata."""

from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .models import REGISTRY_VERSION, SourceCandidate, SourceReviewStatus


class SourceRegistryError(ValueError):
    """Raised when a discovery registry cannot be read or safely updated."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not permitted: {value}")


class SourceRegistry:
    """Persist discovered metadata without fetching or storing source contents."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> tuple[SourceCandidate, ...]:
        if not self.path.exists():
            return ()
        if self.path.is_symlink():
            raise SourceRegistryError("registry path must not be a symbolic link")
        try:
            raw = self.path.read_text(encoding="utf-8")
            if len(raw.encode("utf-8")) > 20_000_000:
                raise SourceRegistryError("registry exceeds the 20 MB safety limit")
            payload = json.loads(raw, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            if isinstance(exc, SourceRegistryError):
                raise
            raise SourceRegistryError(f"cannot read registry {self.path}: {exc}") from exc
        if not isinstance(payload, dict) or set(payload) != {"registry_version", "sources"}:
            raise SourceRegistryError("registry must contain exactly registry_version and sources")
        if isinstance(payload["registry_version"], bool) or payload["registry_version"] != REGISTRY_VERSION:
            raise SourceRegistryError(f"unsupported registry_version: {payload['registry_version']!r}")
        if not isinstance(payload["sources"], list):
            raise SourceRegistryError("registry.sources must be an array")
        candidates: list[SourceCandidate] = []
        seen: set[str] = set()
        try:
            for item in payload["sources"]:
                candidate = SourceCandidate.from_dict(item)
                if candidate.source_id in seen:
                    raise SourceRegistryError(f"duplicate source_id in registry: {candidate.source_id}")
                seen.add(candidate.source_id)
                candidates.append(candidate)
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SourceRegistryError):
                raise
            raise SourceRegistryError(f"registry contains an invalid source candidate: {exc}") from exc
        return tuple(sorted(candidates, key=lambda item: item.source_id))

    def save(self, candidates: tuple[SourceCandidate, ...] | list[SourceCandidate]) -> None:
        if self.path.is_symlink():
            raise SourceRegistryError("registry path must not be a symbolic link")
        unique: dict[str, SourceCandidate] = {}
        for candidate in candidates:
            if not isinstance(candidate, SourceCandidate):
                raise SourceRegistryError("registry entries must be SourceCandidate instances")
            if candidate.source_id in unique:
                raise SourceRegistryError(f"duplicate source_id: {candidate.source_id}")
            unique[candidate.source_id] = candidate
        payload = {
            "registry_version": REGISTRY_VERSION,
            "sources": [unique[key].to_dict() for key in sorted(unique)],
        }
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp", delete=False) as handle:
                temporary_path = Path(handle.name)
                handle.write(serialized)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
        except OSError as exc:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise SourceRegistryError(f"cannot atomically write registry {self.path}: {exc}") from exc

    def upsert(self, discovered: tuple[SourceCandidate, ...] | list[SourceCandidate]) -> tuple[int, int]:
        """Insert/update candidates; preserve existing human review decisions."""
        current = {item.source_id: item for item in self.load()}
        inserted = 0
        updated = 0
        seen_in_batch: set[str] = set()
        for candidate in discovered:
            if not isinstance(candidate, SourceCandidate):
                raise SourceRegistryError("discovery batch entries must be SourceCandidate instances")
            if candidate.source_id in seen_in_batch:
                raise SourceRegistryError(f"duplicate source_id in discovery batch: {candidate.source_id}")
            seen_in_batch.add(candidate.source_id)
            existing = current.get(candidate.source_id)
            if existing is None:
                current[candidate.source_id] = candidate
                inserted += 1
            else:
                current[candidate.source_id] = replace(
                    candidate,
                    discovered_at=existing.discovered_at,
                    review_status=existing.review_status,
                    review_note=existing.review_note,
                )
                updated += 1
        self.save(tuple(current.values()))
        return inserted, updated

    def set_review(self, source_id: str, status: SourceReviewStatus | str, note: str | None = None) -> SourceCandidate:
        current = {item.source_id: item for item in self.load()}
        if source_id not in current:
            raise SourceRegistryError(f"unknown source_id: {source_id}")
        try:
            updated = current[source_id].with_review(status, note)
        except ValueError as exc:
            raise SourceRegistryError(str(exc)) from exc
        current[source_id] = updated
        self.save(tuple(current.values()))
        return updated
