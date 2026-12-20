"""Offline tests for Phase 02.02 source discovery."""

from __future__ import annotations

from dataclasses import replace
import io
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

import pytest

from datasets.discovery.config import DiscoverySettings, load_settings
from datasets.discovery.models import (
    DiscoveryQuery,
    DiscoveryValidationError,
    SourceCandidate,
    SourceProvider,
    SourceReviewStatus,
    SourceType,
)
from datasets.discovery.providers import (
    GITHUB_API,
    HUGGINGFACE_API,
    GitHubRepositoryProvider,
    HuggingFaceDatasetProvider,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderSearchPage,
)
from datasets.discovery.registry import SourceRegistry, SourceRegistryError
from datasets.discovery.service import SourceDiscoveryService
from datasets.schemas import ContentType

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "source_discovery_config.json"
NOW = "2026-12-20T12:00:00Z"


class FakeResponse:
    def __init__(self, payload: object, *, final_url: str | None = None, headers: dict | None = None):
        self.body = json.dumps(payload).encode("utf-8")
        self.headers = headers or {}
        self.final_url = final_url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]

    def geturl(self) -> str:
        return self.final_url or "https://api.github.com/search/repositories"


def candidate(
    external_id: str = "openai/example",
    *,
    provider: SourceProvider = SourceProvider.GITHUB,
    url: str | None = None,
    language: str | None = "python",
    content_language: str | None = "en",
    stars: int | None = 250,
    fork: bool = False,
    archived: bool = False,
    review_status: SourceReviewStatus = SourceReviewStatus.PENDING,
    review_note: str | None = None,
) -> SourceCandidate:
    if provider is SourceProvider.GITHUB:
        url = url or f"https://github.com/{external_id}"
        source_type = SourceType.REPOSITORY
    elif provider is SourceProvider.HUGGINGFACE:
        url = url or f"https://huggingface.co/datasets/{external_id}"
        source_type = SourceType.DATASET
    else:
        url = url or "https://example.org/source"
        source_type = SourceType.OTHER
    return SourceCandidate(
        source_id=SourceCandidate.make_id(provider, external_id),
        provider=provider,
        external_id=external_id,
        name=external_id.rsplit("/", 1)[-1],
        source_url=url,
        source_type=source_type,
        discovered_at=NOW,
        last_seen_at=NOW,
        description="A candidate source for discovery tests.",
        programming_languages=(language,) if language else (),
        content_languages=(content_language,) if content_language else (),
        content_types=(ContentType.SOURCE_CODE, ContentType.DOCUMENTATION) if provider is SourceProvider.GITHUB else (ContentType.STRUCTURED_DATA,),
        topics=("machine-learning",),
        tags=("task_categories:text-generation",) if provider is SourceProvider.HUGGINGFACE else (),
        reported_license="MIT",
        stars=stars if provider is SourceProvider.GITHUB else None,
        forks=12 if provider is SourceProvider.GITHUB else None,
        downloads=1000 if provider is SourceProvider.HUGGINGFACE else None,
        likes=5 if provider is SourceProvider.HUGGINGFACE else None,
        is_fork=fork,
        is_archived=archived,
        discovery_query="code dataset",
        review_status=review_status,
        review_note=review_note,
    )


def github_payload(items: list[dict] | None = None, **overrides) -> dict:
    value = {
        "total_count": len(items or []),
        "incomplete_results": False,
        "items": items or [],
    }
    value.update(overrides)
    return value


def github_item(**overrides) -> dict:
    value = {
        "full_name": "owner/code-project",
        "name": "code-project",
        "html_url": "https://github.com/owner/code-project",
        "description": "Code examples and developer tooling.",
        "language": "Python",
        "topics": ["code-generation", "developer-tools"],
        "stargazers_count": 1234,
        "forks_count": 100,
        "fork": False,
        "archived": False,
        "updated_at": "2026-12-19T10:00:00Z",
        "license": {"spdx_id": "MIT", "name": "MIT License"},
        "default_branch": "main",
        "owner": {"login": "owner"},
    }
    value.update(overrides)
    return value


def hf_item(**overrides) -> dict:
    value = {
        "id": "org/code-dataset",
        "description": "A dataset card for code tasks.",
        "lastModified": "2026-12-18T10:00:00Z",
        "downloads": 4321,
        "likes": 17,
        "tags": ["language:en", "programming_language:python", "license:apache-2.0", "task_categories:text-generation"],
        "cardData": {"license": "apache-2.0"},
        "gated": False,
    }
    value.update(overrides)
    return value


def query(provider: SourceProvider = SourceProvider.GITHUB, **overrides) -> DiscoveryQuery:
    values = {"provider": provider, "text": "code dataset", "limit": 10}
    values.update(overrides)
    return DiscoveryQuery(**values)


def test_repository_config_loads_and_locks_phase_scope():
    settings = load_settings(CONFIG_PATH)
    assert settings.default_provider == "github"
    assert settings.default_limit == 20
    assert settings.maximum_limit == 50
    assert settings.github_enabled and settings.huggingface_enabled
    assert settings.registry_path == "datasets/manifests/source_registry.json"


def test_discovery_settings_reject_unknown_fields():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["surprise"] = True
    with pytest.raises(DiscoveryValidationError, match="unknown"):
        DiscoverySettings.from_dict(payload)


def test_discovery_settings_reject_invalid_scope_expansion():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["scope_controls"]["content_download_enabled"] = True
    with pytest.raises(DiscoveryValidationError, match="metadata-only"):
        DiscoverySettings.from_dict(payload)


def test_discovery_settings_reject_default_limit_above_maximum():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["default_limit"] = 51
    with pytest.raises(DiscoveryValidationError, match="not exceed"):
        DiscoverySettings.from_dict(payload)


def test_discovery_settings_reject_parent_traversal_registry_path():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["registry_path"] = "../outside.json"
    with pytest.raises(DiscoveryValidationError, match="repository-relative"):
        DiscoverySettings.from_dict(payload)


@pytest.mark.parametrize("limit", [0, -1, 101, True])
def test_query_rejects_invalid_limits(limit):
    with pytest.raises(DiscoveryValidationError, match="between 1 and 100"):
        query(limit=limit)


def test_query_normalizes_languages_and_serializes_deterministically():
    value = query(programming_languages=("Python", "python", "C++"), content_languages=("EN-us",))
    assert value.programming_languages == ("python", "c++")
    assert value.content_languages == ("en-US",)
    assert value.to_dict()["limit"] == 10


def test_query_rejects_unbounded_text_and_control_characters():
    with pytest.raises(DiscoveryValidationError, match="200 characters"):
        query(text="x" * 201)
    with pytest.raises(DiscoveryValidationError, match="control characters"):
        query(text="code\x00dataset")


def test_query_rejects_provider_specific_minimum_stars():
    with pytest.raises(DiscoveryValidationError, match="only supported"):
        query(SourceProvider.HUGGINGFACE, minimum_stars=10)


def test_query_requires_filter_when_language_match_is_mandatory():
    with pytest.raises(DiscoveryValidationError, match="requires at least one"):
        query(require_language_match=True)


def test_candidate_identity_is_stable_and_provider_scoped():
    first = SourceCandidate.make_id("github", "Owner/Repo")
    second = SourceCandidate.make_id("github", "owner/repo")
    third = SourceCandidate.make_id("huggingface", "owner/repo")
    assert first == second
    assert first != third
    assert first.startswith("src_")


def test_candidate_rejects_mismatched_stable_identity():
    item = candidate()
    with pytest.raises(DiscoveryValidationError, match="does not match"):
        replace(item, source_id="src_wrong")


def test_candidate_rejects_non_https_and_embedded_credentials():
    with pytest.raises(DiscoveryValidationError, match="HTTPS"):
        candidate(url="http://github.com/owner/repo")
    with pytest.raises(DiscoveryValidationError, match="credentials"):
        candidate(url="https://user:pass@github.com/owner/repo")


def test_candidate_rejects_wrong_provider_host():
    with pytest.raises(DiscoveryValidationError, match="github.com"):
        candidate(url="https://example.org/owner/repo")


def test_candidate_rejects_timestamp_without_timezone():
    item = candidate()
    with pytest.raises(DiscoveryValidationError, match="timezone"):
        replace(item, discovered_at="2026-12-20T10:00:00")


def test_candidate_timestamp_is_normalized_to_utc():
    item = replace(candidate(), discovered_at="2026-12-20T17:30:00+05:30")
    assert item.discovered_at == "2026-12-20T12:00:00.000000Z"


def test_candidate_round_trip_is_canonical_and_preserves_reported_license_as_hint():
    item = candidate()
    restored = SourceCandidate.from_json(item.to_json())
    assert restored == item
    assert restored.to_json() == item.to_json()
    assert restored.reported_license == "MIT"
    assert restored.review_status is SourceReviewStatus.PENDING


def test_candidate_deserializer_rejects_unknown_fields():
    payload = candidate().to_dict()
    payload["license_verified"] = True
    with pytest.raises(DiscoveryValidationError, match="unknown fields"):
        SourceCandidate.from_dict(payload)


def test_candidate_deserializer_rejects_duplicate_json_keys():
    with pytest.raises(DiscoveryValidationError, match="duplicate JSON key"):
        SourceCandidate.from_json('{"schema_version":1,"schema_version":1}')


def test_candidate_rejects_non_json_provider_metadata():
    item = candidate()
    with pytest.raises(DiscoveryValidationError, match="JSON-compatible"):
        replace(item, provider_metadata={"bad": object()})


def test_github_provider_builds_bounded_search_and_normalizes_result():
    provider = GitHubRepositoryProvider()
    payload = github_payload([github_item()])
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(payload)) as mocked:
        page = provider.search(query(programming_languages=("python",), minimum_stars=100))
    request = mocked.call_args.args[0]
    params = parse_qs(urlsplit(request.full_url).query)
    assert params["per_page"] == ["10"]
    assert "language:python" in params["q"][0]
    assert "stars:>=100" in params["q"][0]
    assert "fork:false" in params["q"][0]
    assert len(page.candidates) == 1
    result = page.candidates[0]
    assert result.provider is SourceProvider.GITHUB
    assert result.source_type is SourceType.REPOSITORY
    assert result.programming_languages == ("python",)
    assert result.reported_license == "MIT"
    assert result.review_status is SourceReviewStatus.PENDING
    assert result.content_types == ()
    assert result.is_archived is False
    assert result.content_types == ()


def test_github_provider_can_include_archived_and_forked_sources():
    provider = GitHubRepositoryProvider()
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([]))) as mocked:
        provider.search(query(include_forks=True, include_archived=True))
    search_text = parse_qs(urlsplit(mocked.call_args.args[0].full_url).query)["q"][0]
    assert "fork:false" not in search_text
    assert "archived:false" not in search_text


def test_github_provider_rejects_wrong_query_provider():
    with pytest.raises(ValueError, match="requires a github"):
        GitHubRepositoryProvider().search(query(SourceProvider.HUGGINGFACE))


def test_github_provider_rejects_overlong_qualified_query():
    with pytest.raises(ValueError, match="256 characters"):
        GitHubRepositoryProvider().search(query(text="x" * 200, programming_languages=("a" * 64,), minimum_stars=100))


def test_github_provider_skips_malformed_items_and_reports_warnings():
    provider = GitHubRepositoryProvider()
    payload = github_payload([{}, "not-an-object", github_item()])
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(payload)):
        page = provider.search(query())
    assert len(page.candidates) == 1
    assert len(page.warnings) == 2


def test_github_provider_preserves_incomplete_search_flag():
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([], incomplete_results=True))):
        page = GitHubRepositoryProvider().search(query())
    assert page.incomplete_results is True


def test_github_provider_uses_optional_token_only_in_request_header():
    token = "unit-test-placeholder-not-a-real-token"
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([]))) as mocked:
        GitHubRepositoryProvider(token=token).search(query())
    request = mocked.call_args.args[0]
    assert request.get_header("Authorization") == f"Bearer {token}"
    assert token not in json.dumps(github_payload([]))


def test_huggingface_provider_parses_dataset_metadata_without_content():
    provider = HuggingFaceDatasetProvider()
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse([hf_item()], final_url=HUGGINGFACE_API)) as mocked:
        page = provider.search(query(SourceProvider.HUGGINGFACE))
    request = mocked.call_args.args[0]
    params = parse_qs(urlsplit(request.full_url).query)
    assert params["search"] == ["code dataset"]
    assert params["limit"] == ["10"]
    assert set(params["expand"]) == {"description", "lastModified", "cardData", "tags"}
    assert len(page.candidates) == 1
    result = page.candidates[0]
    assert result.source_type is SourceType.DATASET
    assert result.source_url == "https://huggingface.co/datasets/org/code-dataset"
    assert result.programming_languages == ("python",)
    assert result.content_languages == ("en",)
    assert "task_categories:text-generation" in result.tags
    assert result.reported_license == "apache-2.0"
    assert result.downloads == 4321
    assert result.review_status is SourceReviewStatus.PENDING


def test_huggingface_provider_does_not_misclassify_invalid_language_tags():
    payload = [hf_item(tags=["language:python", "task_categories:text-generation"])]
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(payload, final_url=HUGGINGFACE_API)):
        page = HuggingFaceDatasetProvider().search(query(SourceProvider.HUGGINGFACE))
    assert len(page.candidates) == 1
    assert page.candidates[0].content_languages == ()


def test_huggingface_provider_skips_non_namespaced_ids():
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse([hf_item(id="badid")], final_url=HUGGINGFACE_API)):
        page = HuggingFaceDatasetProvider().search(query(SourceProvider.HUGGINGFACE))
    assert page.candidates == ()
    assert page.warnings


def test_huggingface_provider_rejects_wrong_query_provider():
    with pytest.raises(ValueError, match="requires a huggingface"):
        HuggingFaceDatasetProvider().search(query())


def test_http_rate_limit_429_is_reported_without_retry():
    error = HTTPError(GITHUB_API, 429, "Too Many Requests", {"Retry-After": "30"}, io.BytesIO(b"slow down"))
    with patch("datasets.discovery.providers.urlopen", side_effect=error) as mocked:
        with pytest.raises(ProviderRateLimitError) as caught:
            GitHubRepositoryProvider().search(query())
    assert caught.value.retry_after_seconds == 30
    assert mocked.call_count == 1


def test_http_403_without_rate_limit_is_not_misreported_as_rate_limit():
    error = HTTPError(GITHUB_API, 403, "Forbidden", {}, io.BytesIO(b"access denied"))
    with patch("datasets.discovery.providers.urlopen", side_effect=error):
        with pytest.raises(ProviderRequestError, match="HTTP 403"):
            GitHubRepositoryProvider().search(query())


def test_invalid_json_response_is_rejected():
    response = FakeResponse({})
    response.body = b"not-json"
    with patch("datasets.discovery.providers.urlopen", return_value=response):
        with pytest.raises(ProviderResponseError, match="valid finite"):
            GitHubRepositoryProvider().search(query())


def test_oversized_response_is_rejected():
    response = FakeResponse({})
    response.body = b" " * 2048
    with patch("datasets.discovery.providers.urlopen", return_value=response):
        with pytest.raises(ProviderResponseError, match="exceeded"):
            GitHubRepositoryProvider(max_response_bytes=1024).search(query())


def test_cross_host_redirect_is_rejected():
    response = FakeResponse({}, final_url="https://attacker.example/redirected")
    with patch("datasets.discovery.providers.urlopen", return_value=response):
        with pytest.raises(ProviderResponseError, match="unexpected host"):
            GitHubRepositoryProvider().search(query())


def test_provider_response_shape_is_validated():
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse({"items": "not-a-list"})):
        with pytest.raises(ProviderResponseError, match="items array"):
            GitHubRepositoryProvider().search(query())


class StaticProvider:
    def __init__(self, provider, page):
        self.provider = provider
        self.page = page
        self.calls = 0

    def search(self, _query):
        self.calls += 1
        return self.page


def test_service_filters_language_star_fork_and_archived_metadata():
    items = (
        candidate("org/a", language="python", stars=100),
        candidate("org/b", language="rust", stars=100),
        candidate("org/c", language="python", stars=4),
        candidate("org/d", language="python", stars=100, fork=True),
        candidate("org/e", language="python", stars=100, archived=True),
    )
    provider = StaticProvider(SourceProvider.GITHUB, ProviderSearchPage(items, total_available=5))
    result = SourceDiscoveryService({"github": provider}).discover(query(programming_languages=("python",), minimum_stars=50))
    assert [item.external_id for item in result.candidates] == ["org/a"]
    assert result.fetched_count == 5
    assert result.filtered_count == 4


def test_service_keeps_unknown_language_metadata_unless_strict_filter_requested():
    no_language = candidate("org/no-language", language=None)
    provider = StaticProvider(SourceProvider.GITHUB, ProviderSearchPage((no_language,)))
    normal = SourceDiscoveryService({"github": provider}).discover(query(programming_languages=("python",)))
    assert len(normal.candidates) == 1
    strict_query = query(programming_languages=("python",), require_language_match=True)
    strict = SourceDiscoveryService({"github": provider}).discover(strict_query)
    assert strict.candidates == ()


def test_service_deduplicates_candidates_by_stable_source_id():
    item = candidate()
    provider = StaticProvider(SourceProvider.GITHUB, ProviderSearchPage((item, item)))
    result = SourceDiscoveryService({"github": provider}).discover(query())
    assert result.fetched_count == 2
    assert len(result.candidates) == 1
    assert result.filtered_count == 1


def test_service_rejects_unconfigured_provider():
    service = SourceDiscoveryService({"github": StaticProvider(SourceProvider.GITHUB, ProviderSearchPage(()))})
    with pytest.raises(ValueError, match="no provider configured"):
        service.discover(query(SourceProvider.HUGGINGFACE))


def test_service_rejects_provider_returning_wrong_provider_candidate():
    item = candidate("org/data", provider=SourceProvider.HUGGINGFACE)
    service = SourceDiscoveryService({"github": StaticProvider(SourceProvider.GITHUB, ProviderSearchPage((item,)))})
    with pytest.raises(ValueError, match="different provider"):
        service.discover(query())


def test_discovery_result_is_json_serializable_and_records_counts():
    item = candidate()
    service = SourceDiscoveryService({"github": StaticProvider(SourceProvider.GITHUB, ProviderSearchPage((item,), total_available=25))})
    result = service.discover(query())
    payload = result.to_dict()
    assert payload["accepted_count"] == 1
    assert payload["total_available"] == 25
    assert json.loads(json.dumps(payload))["candidates"][0]["source_id"] == item.source_id


def test_registry_missing_file_is_empty(tmp_path):
    assert SourceRegistry(tmp_path / "registry.json").load() == ()


def test_registry_upsert_is_sorted_and_round_trips(tmp_path):
    registry = SourceRegistry(tmp_path / "registry.json")
    first, second = candidate("org/z"), candidate("org/a")
    assert registry.upsert((first, second)) == (2, 0)
    loaded = registry.load()
    assert [item.source_id for item in loaded] == sorted(item.source_id for item in (first, second))
    serialized = registry.path.read_text(encoding="utf-8")
    assert serialized.endswith("\n")
    assert registry.path.read_text(encoding="utf-8") == serialized


def test_registry_upsert_preserves_review_decisions_and_first_discovery_time(tmp_path):
    registry = SourceRegistry(tmp_path / "registry.json")
    original = candidate().with_review(SourceReviewStatus.SHORTLISTED, "reviewed manually")
    registry.upsert((original,))
    refreshed = replace(candidate(), name="Refreshed Name", discovered_at="2026-12-21T12:00:00Z", last_seen_at="2026-12-21T12:00:00Z")
    assert registry.upsert((refreshed,)) == (0, 1)
    saved = registry.load()[0]
    assert saved.name == "Refreshed Name"
    assert saved.discovered_at == original.discovered_at
    assert saved.last_seen_at == refreshed.last_seen_at
    assert saved.review_status is SourceReviewStatus.SHORTLISTED
    assert saved.review_note == "reviewed manually"


def test_registry_rejects_duplicate_batch_entries(tmp_path):
    item = candidate()
    with pytest.raises(SourceRegistryError, match="duplicate source_id in discovery batch"):
        SourceRegistry(tmp_path / "registry.json").upsert((item, item))


def test_registry_rejects_duplicate_ids_in_file(tmp_path):
    item = candidate().to_dict()
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"registry_version": 1, "sources": [item, item]}), encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="duplicate source_id"):
        SourceRegistry(path).load()


def test_registry_rejects_unknown_registry_version(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"registry_version":99,"sources":[]}', encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="unsupported registry_version"):
        SourceRegistry(path).load()


def test_registry_rejects_duplicate_json_keys(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"registry_version":1,"registry_version":1,"sources":[]}', encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="duplicate JSON key"):
        SourceRegistry(path).load()


def test_registry_rejects_malformed_json_without_overwriting(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text("not-json", encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="cannot read registry"):
        SourceRegistry(path).upsert((candidate(),))
    assert path.read_text(encoding="utf-8") == "not-json"


def test_registry_set_review_updates_only_existing_candidate(tmp_path):
    registry = SourceRegistry(tmp_path / "registry.json")
    item = candidate()
    registry.upsert((item,))
    updated = registry.set_review(item.source_id, SourceReviewStatus.DEFERRED, "awaiting scope review")
    assert updated.review_status is SourceReviewStatus.DEFERRED
    assert registry.load()[0].review_note == "awaiting scope review"
    with pytest.raises(SourceRegistryError, match="unknown source_id"):
        registry.set_review("missing", SourceReviewStatus.REJECTED)


def test_registry_refuses_symlink_path(tmp_path):
    target = tmp_path / "target.json"
    target.write_text('{"registry_version":1,"sources":[]}', encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(SourceRegistryError, match="symbolic link"):
        SourceRegistry(link).save(())


def test_registry_save_uses_atomic_temp_file_cleanup(tmp_path):
    registry = SourceRegistry(tmp_path / "nested" / "registry.json")
    registry.save((candidate(),))
    assert len(registry.load()) == 1
    assert list(registry.path.parent.glob("*.tmp")) == []


def test_cli_help_is_available_without_network_access():
    from datasets.discovery.cli import build_parser

    parser = build_parser()
    parsed = parser.parse_args(["--query", "python code", "--provider", "github"])
    assert parsed.query == "python code"
    assert parsed.save is False


def test_candidate_rejects_provider_url_identity_mismatch():
    with pytest.raises(DiscoveryValidationError, match="path must match"):
        candidate("owner/right", url="https://github.com/owner/wrong")


def test_candidate_rejects_last_seen_before_first_discovery():
    with pytest.raises(DiscoveryValidationError, match="must not precede"):
        replace(candidate(), last_seen_at="2026-12-19T12:00:00Z")


def test_candidate_rejects_provider_metric_mismatch():
    with pytest.raises(DiscoveryValidationError, match="Hugging Face candidates cannot contain"):
        replace(candidate(provider=SourceProvider.HUGGINGFACE), stars=10)


def test_candidate_rejects_unnamespaced_provider_external_id():
    item = candidate()
    with pytest.raises(DiscoveryValidationError, match="namespaced owner/name"):
        replace(item, external_id="not-namespaced")


def test_discovery_settings_reject_duplicate_json_keys():
    with pytest.raises(DiscoveryValidationError, match="duplicate JSON key"):
        DiscoverySettings.from_json('{"config_version":1,"config_version":1}')


def test_discovery_settings_reject_boolean_config_version():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["config_version"] = True
    with pytest.raises(DiscoveryValidationError, match="unsupported"):
        DiscoverySettings.from_dict(payload)


def test_registry_rejects_boolean_version(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text('{"registry_version":true,"sources":[]}', encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="unsupported registry_version"):
        SourceRegistry(path).load()


def test_cli_dry_run_does_not_create_registry(tmp_path, monkeypatch, capsys):
    from datasets.discovery import cli

    config_path = tmp_path / "config.json"
    config_path.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([github_item()]))):
        result = cli.main(["--config", str(config_path), "--provider", "github", "--query", "code tools"])
    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["accepted_count"] == 1
    assert not (tmp_path / "datasets/manifests/source_registry.json").exists()


def test_cli_save_writes_only_discovered_metadata(tmp_path, monkeypatch, capsys):
    from datasets.discovery import cli

    config_path = tmp_path / "config.json"
    config_path.write_text(CONFIG_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([github_item()]))):
        result = cli.main(["--config", str(config_path), "--provider", "github", "--query", "code tools", "--save"])
    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output["registry"] == {"path": "datasets/manifests/source_registry.json", "inserted": 1, "updated": 0}
    saved = json.loads((tmp_path / "datasets/manifests/source_registry.json").read_text(encoding="utf-8"))
    assert len(saved["sources"]) == 1
    assert saved["sources"][0]["review_status"] == "pending"


def test_github_provider_discards_private_repositories_even_with_token():
    private_item = github_item(full_name="owner/private-repo", name="private-repo", html_url="https://github.com/owner/private-repo", private=True)
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([private_item]))):
        page = GitHubRepositoryProvider(token="unit-test-placeholder-not-real").search(query())
    assert page.candidates == ()
    assert any("private repository" in warning for warning in page.warnings)


def test_github_provider_skips_invalid_repository_flags():
    bad_item = github_item(fork="false")
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse(github_payload([bad_item]))):
        page = GitHubRepositoryProvider().search(query())
    assert page.candidates == ()
    assert any("invalid visibility/fork/archive" in warning for warning in page.warnings)


def test_huggingface_provider_discards_private_dataset_results():
    with patch("datasets.discovery.providers.urlopen", return_value=FakeResponse([hf_item(private=True)], final_url=HUGGINGFACE_API)):
        page = HuggingFaceDatasetProvider().search(query(SourceProvider.HUGGINGFACE))
    assert page.candidates == ()
    assert any("private dataset" in warning for warning in page.warnings)


def test_candidate_rejects_nested_non_string_provider_metadata_keys():
    with pytest.raises(DiscoveryValidationError, match="keys must be strings"):
        replace(candidate(), provider_metadata={"nested": {1: "bad-key"}})


def test_discovery_settings_reject_non_boolean_scope_flags():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["scope_controls"]["content_download_enabled"] = 0
    with pytest.raises(DiscoveryValidationError, match="must be booleans"):
        DiscoverySettings.from_dict(payload)


def test_discovery_settings_reject_non_json_registry_suffix():
    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    payload["registry_path"] = "datasets/manifests/registry.txt"
    with pytest.raises(DiscoveryValidationError, match=".json file path"):
        DiscoverySettings.from_dict(payload)


def test_provider_rejects_duplicate_json_keys():
    response = FakeResponse({})
    response.body = b'{"items":[],"items":[]}'
    with patch("datasets.discovery.providers.urlopen", return_value=response):
        with pytest.raises(ProviderResponseError, match="valid finite"):
            GitHubRepositoryProvider().search(query())


def test_candidate_rejects_oversized_description_and_review_note():
    with pytest.raises(DiscoveryValidationError, match="description must not exceed"):
        replace(candidate(), description="x" * 5001)
    with pytest.raises(DiscoveryValidationError, match="review_note must not exceed"):
        replace(candidate(), review_note="x" * 1001)


def test_candidate_rejects_oversized_provider_metadata():
    with pytest.raises(DiscoveryValidationError, match="64 KiB"):
        replace(candidate(), provider_metadata={"large": "x" * 66_000})


def test_discovery_settings_from_json_requires_text():
    with pytest.raises(DiscoveryValidationError, match="must be text"):
        DiscoverySettings.from_json(None)


def test_http_403_with_reset_header_but_remaining_quota_is_not_rate_limit():
    error = HTTPError(
        GITHUB_API, 403, "Forbidden",
        {"X-RateLimit-Remaining": "12", "X-RateLimit-Reset": "1892480000"},
        io.BytesIO(b"access denied"),
    )
    with patch("datasets.discovery.providers.urlopen", side_effect=error):
        with pytest.raises(ProviderRequestError, match="HTTP 403"):
            GitHubRepositoryProvider().search(query())


def test_http_403_with_exhausted_primary_quota_is_rate_limit():
    error = HTTPError(
        GITHUB_API, 403, "Forbidden",
        {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1892480000"},
        io.BytesIO(b"API rate limit exceeded"),
    )
    with patch("datasets.discovery.providers.urlopen", side_effect=error):
        with pytest.raises(ProviderRateLimitError) as caught:
            GitHubRepositoryProvider().search(query())
    assert caught.value.retry_after_seconds is not None
