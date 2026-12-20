"""Atomic versioned registry for source compliance review records."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any, Iterable

from .models import SourceComplianceReview

REGISTRY_VERSION = 1


class ComplianceRegistryError(ValueError):
    """Raised when governance review registry data is unsafe or malformed."""


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result: raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not permitted: {value}")


class ComplianceRegistry:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> tuple[SourceComplianceReview, ...]:
        if not self.path.exists(): return ()
        if self.path.is_symlink(): raise ComplianceRegistryError("registry path must not be a symbolic link")
        try:
            raw = self.path.read_text(encoding="utf-8")
            if len(raw.encode("utf-8")) > 20_000_000: raise ComplianceRegistryError("registry exceeds 20 MB safety limit")
            payload = json.loads(raw, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant)
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            if isinstance(exc, ComplianceRegistryError): raise
            raise ComplianceRegistryError(f"cannot read registry {self.path}: {exc}") from exc
        if not isinstance(payload, dict) or set(payload) != {"registry_version", "reviews"}:
            raise ComplianceRegistryError("registry must contain exactly registry_version and reviews")
        version = payload["registry_version"]
        if isinstance(version, bool) or version != REGISTRY_VERSION:
            raise ComplianceRegistryError(f"unsupported registry_version: {version!r}")
        if not isinstance(payload["reviews"], list): raise ComplianceRegistryError("registry.reviews must be an array")
        result: list[SourceComplianceReview] = []
        seen: set[tuple[str, str]] = set()
        try:
            for raw_review in payload["reviews"]:
                review = SourceComplianceReview.from_dict(raw_review)
                identity = (review.source_id, review.created_at)
                if identity in seen: raise ComplianceRegistryError(f"duplicate review revision: {identity[0]} at {identity[1]}")
                seen.add(identity)
                result.append(review)
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ComplianceRegistryError): raise
            raise ComplianceRegistryError(f"invalid review record: {exc}") from exc
        return tuple(sorted(result, key=lambda item: (item.source_id, item.created_at)))

    def save(self, reviews: Iterable[SourceComplianceReview]) -> None:
        if self.path.is_symlink(): raise ComplianceRegistryError("registry path must not be a symbolic link")
        unique: dict[tuple[str, str], SourceComplianceReview] = {}
        for review in reviews:
            if not isinstance(review, SourceComplianceReview): raise ComplianceRegistryError("entries must be SourceComplianceReview instances")
            identity = (review.source_id, review.created_at)
            if identity in unique: raise ComplianceRegistryError(f"duplicate review revision: {identity[0]} at {identity[1]}")
            unique[identity] = review
        payload = {"registry_version": REGISTRY_VERSION, "reviews": [unique[key].to_dict() for key in sorted(unique)]}
        serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(serialized); handle.flush(); os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except OSError as exc:
            if temporary is not None:
                try: temporary.unlink(missing_ok=True)
                except OSError: pass
            raise ComplianceRegistryError(f"cannot safely write registry: {exc}") from exc

    def upsert(self, review: SourceComplianceReview) -> None:
        """Append a review revision; never silently erase a prior decision."""
        if not isinstance(review, SourceComplianceReview): raise ComplianceRegistryError("review must be SourceComplianceReview")
        existing = list(self.load())
        for previous in existing:
            if previous.source_id != review.source_id:
                continue
            if previous.digest() == review.digest():
                return  # idempotent retry
            if review.created_at <= previous.created_at:
                raise ComplianceRegistryError("new review revision must have a later created_at; prior history is preserved")
        existing.append(review)
        self.save(existing)

    def get(self, source_id: str) -> SourceComplianceReview | None:
        matches = [item for item in self.load() if item.source_id == source_id]
        return matches[-1] if matches else None

    def latest_by_source(self) -> dict[str, SourceComplianceReview]:
        latest: dict[str, SourceComplianceReview] = {}
        for item in self.load():
            latest[item.source_id] = item
        return latest
