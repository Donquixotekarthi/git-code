"""Command-line entry point for explicit source discovery searches."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

from .config import load_settings
from .models import DiscoveryQuery, SourceProvider
from .providers import GitHubRepositoryProvider, HuggingFaceDatasetProvider, ProviderRateLimitError, SourceProviderError
from .registry import SourceRegistry, SourceRegistryError
from .service import SourceDiscoveryService

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "source_discovery_config.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Discover source metadata for Git Code; does not download dataset contents.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="discovery configuration JSON")
    parser.add_argument("--provider", choices=("github", "huggingface"), help="source catalog provider")
    parser.add_argument("--query", required=True, help="search text")
    parser.add_argument("--limit", type=int, help="maximum results (1-100 and bounded by config)")
    parser.add_argument("--language", action="append", default=[], help="programming language filter; repeatable")
    parser.add_argument("--content-language", action="append", default=[], help="content language filter; repeatable")
    parser.add_argument("--min-stars", type=int, help="GitHub minimum repository stars")
    parser.add_argument("--include-forks", action="store_true", help="include forked repositories")
    parser.add_argument("--include-archived", action="store_true", help="include archived repositories")
    parser.add_argument("--require-language-match", action="store_true", help="exclude results without requested language metadata")
    parser.add_argument("--save", action="store_true", help="upsert metadata candidates into the local registry")
    parser.add_argument("--registry", help="override the configured registry path (must remain within repository)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = load_settings(args.config)
        provider_name = args.provider or settings.default_provider
        enabled = settings.github_enabled if provider_name == "github" else settings.huggingface_enabled
        if not enabled:
            raise ValueError(f"provider {provider_name!r} is disabled in configuration")
        limit = args.limit if args.limit is not None else settings.default_limit
        if isinstance(limit, bool) or not 1 <= limit <= settings.maximum_limit:
            raise ValueError(f"limit must be between 1 and configured maximum {settings.maximum_limit}")
        provider = SourceProvider(provider_name)
        query = DiscoveryQuery(
            provider=provider, text=args.query, limit=limit,
            programming_languages=tuple(args.language), content_languages=tuple(args.content_language),
            minimum_stars=args.min_stars, include_forks=args.include_forks,
            include_archived=args.include_archived, require_language_match=args.require_language_match,
        )
        providers = {}
        if settings.github_enabled:
            providers["github"] = GitHubRepositoryProvider(
                token=os.environ.get("GITHUB_TOKEN"), timeout=settings.request_timeout_seconds,
                max_response_bytes=settings.max_response_bytes,
            )
        if settings.huggingface_enabled:
            providers["huggingface"] = HuggingFaceDatasetProvider(
                timeout=settings.request_timeout_seconds, max_response_bytes=settings.max_response_bytes,
            )
        result = SourceDiscoveryService(providers).discover(query)
        output = result.to_dict()
        if args.save:
            registry_value = args.registry or settings.registry_path
            registry_path = Path(registry_value)
            if registry_path.is_absolute() or ".." in registry_path.parts:
                raise ValueError("registry path must remain inside the repository")
            inserted, updated = SourceRegistry(ROOT / registry_path).upsert(result.candidates)
            output["registry"] = {"path": registry_path.as_posix(), "inserted": inserted, "updated": updated}
        print(json.dumps(output, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False))
        return 0
    except (ValueError, SourceProviderError, SourceRegistryError) as exc:
        print(f"source-discovery error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
