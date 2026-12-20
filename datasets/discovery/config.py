"""Strict configuration loader for the metadata-only discovery command."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from .models import DiscoveryValidationError


@dataclass(frozen=True, slots=True)
class DiscoverySettings:
    default_provider: str
    default_limit: int
    maximum_limit: int
    request_timeout_seconds: int
    max_response_bytes: int
    registry_path: str
    github_enabled: bool
    huggingface_enabled: bool

    @classmethod
    def from_dict(cls, payload: Any) -> "DiscoverySettings":
        expected = {
            "config_version", "default_provider", "default_limit", "maximum_limit", "request_timeout_seconds",
            "max_response_bytes", "registry_path", "providers", "scope_controls",
        }
        if not isinstance(payload, dict):
            raise DiscoveryValidationError("source_discovery_config must be a JSON object")
        if set(payload) != expected:
            missing = expected - set(payload)
            unknown = set(payload) - expected
            detail = []
            if missing:
                detail.append("missing: " + ", ".join(sorted(missing)))
            if unknown:
                detail.append("unknown: " + ", ".join(sorted(unknown)))
            raise DiscoveryValidationError("source_discovery_config " + "; ".join(detail))
        if isinstance(payload["config_version"], bool) or payload["config_version"] != 1:
            raise DiscoveryValidationError("unsupported source_discovery_config config_version")
        if not isinstance(payload["default_provider"], str) or payload["default_provider"] not in ("github", "huggingface"):
            raise DiscoveryValidationError("default_provider must be github or huggingface")
        def bounded_int(name: str, minimum: int, maximum: int) -> int:
            value = payload[name]
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise DiscoveryValidationError(f"{name} must be an integer from {minimum} to {maximum}")
            return value
        default_limit = bounded_int("default_limit", 1, 100)
        maximum_limit = bounded_int("maximum_limit", 1, 100)
        if default_limit > maximum_limit:
            raise DiscoveryValidationError("default_limit must not exceed maximum_limit")
        timeout = bounded_int("request_timeout_seconds", 1, 30)
        max_bytes = bounded_int("max_response_bytes", 1024, 4_000_000)
        registry_path = payload["registry_path"]
        if not isinstance(registry_path, str) or not registry_path.strip():
            raise DiscoveryValidationError("registry_path must be a non-empty relative path")
        path = Path(registry_path)
        if path.is_absolute() or ".." in path.parts or path.suffix.lower() != ".json":
            raise DiscoveryValidationError("registry_path must be a repository-relative .json file path")
        providers = payload["providers"]
        if not isinstance(providers, dict) or set(providers) != {"github", "huggingface"}:
            raise DiscoveryValidationError("providers must define exactly github and huggingface")
        for name, value in providers.items():
            if not isinstance(value, dict) or set(value) != {"enabled"} or not isinstance(value["enabled"], bool):
                raise DiscoveryValidationError(f"providers.{name}.enabled must be a boolean")
        scope = payload["scope_controls"]
        required_scope = {"metadata_only", "content_download_enabled", "license_decisions_enabled", "private_sources_enabled"}
        if not isinstance(scope, dict) or set(scope) != required_scope:
            raise DiscoveryValidationError("scope_controls has missing or unknown fields")
        if any(not isinstance(value, bool) for value in scope.values()):
            raise DiscoveryValidationError("scope_controls values must be booleans")
        if scope != {"metadata_only": True, "content_download_enabled": False, "license_decisions_enabled": False, "private_sources_enabled": False}:
            raise DiscoveryValidationError("02.02 scope_controls must remain metadata-only; downloads, license decisions and private sources are disabled")
        if not providers[payload["default_provider"]]["enabled"]:
            raise DiscoveryValidationError("default_provider must be enabled")
        if not any(value["enabled"] for value in providers.values()):
            raise DiscoveryValidationError("at least one discovery provider must be enabled")
        return cls(
            default_provider=payload["default_provider"], default_limit=default_limit,
            maximum_limit=maximum_limit, request_timeout_seconds=timeout,
            max_response_bytes=max_bytes, registry_path=registry_path,
            github_enabled=providers["github"]["enabled"],
            huggingface_enabled=providers["huggingface"]["enabled"],
        )

    @classmethod
    def from_json(cls, text: str) -> "DiscoverySettings":
        if not isinstance(text, str):
            raise DiscoveryValidationError("source discovery JSON must be text")
        def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"duplicate JSON key: {key}")
                result[key] = value
            return result
        try:
            payload = json.loads(text, object_pairs_hook=unique_pairs, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        except (json.JSONDecodeError, ValueError) as exc:
            raise DiscoveryValidationError(f"invalid source discovery JSON: {exc}") from exc
        return cls.from_dict(payload)


def load_settings(path: str | Path) -> DiscoverySettings:
    try:
        return DiscoverySettings.from_json(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise DiscoveryValidationError(f"cannot read discovery configuration {path}: {exc}") from exc
