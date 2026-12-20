# Git Code — Phase 02.02: Source Discovery

**Phase:** 02 — Dataset Engineering
**Stage:** 02.02 — Source Discovery
**Specification version:** 1.0
**Implementation status:** Implemented in the working copy; Termux verification and owner review pending.

## 1. Objective

Discover and catalogue candidate sources that may be relevant to the Git Code coding-focused corpus. The output of this stage is a traceable, queryable inventory of source metadata. It is not a dataset and it is not evidence that a source may legally or contractually be used for model training.

The implementation starts with two public metadata catalogs:

- GitHub repository search for candidate source-code repositories.
- Hugging Face dataset search for candidate dataset repositories.

The provider interface is intentionally independent of these implementations so additional catalogs can be added without changing the candidate, filtering, or registry contracts.

## 2. Inputs and outputs

### Inputs

A `DiscoveryQuery` specifies:

- Provider (`github` or `huggingface`).
- Search text.
- Bounded result limit (1–100; the shipped configuration defaults to 20 and caps CLI requests at 50).
- Optional programming-language and content-language filters.
- Optional GitHub minimum-star threshold.
- Explicit switches for including forks and archived GitHub repositories.
- Whether a requested language match is mandatory when provider metadata is absent.

### Outputs

A `DiscoveryResult` records the original query, discovery timestamps, provider counts, filtered counts, incomplete-result state, warnings, and normalized `SourceCandidate` records.

Each candidate records a stable provider-scoped ID, external ID, canonical URL, source type, description, discovery/last-seen timestamps, provider-reported languages and tags, content-type hints, source metrics, provider metadata, and a human review state. Candidates enter the registry as `pending`.

A provider-reported license string is stored only as `reported_license`. It is not converted into a verified license status and is not a permission decision.

## 3. Architecture

```text
CLI / caller
    |
DiscoveryQuery
    |
SourceDiscoveryService
    |-- GitHubRepositoryProvider
    |-- HuggingFaceDatasetProvider
    |
ProviderSearchPage
    |
Deterministic filters + stable-ID deduplication
    |
DiscoveryResult
    |-- dry-run JSON output (default)
    `-- explicit --save -> SourceRegistry
                         `-> datasets/manifests/source_registry.json
```

### Module responsibilities

| File | Responsibility |
|---|---|
| `datasets/discovery/models.py` | Strict query and candidate types, stable IDs, canonical serialization, field validation |
| `datasets/discovery/providers.py` | Bounded HTTPS metadata requests and provider-specific response normalization |
| `datasets/discovery/service.py` | Provider-independent orchestration, deterministic filtering, deduplication and result accounting |
| `datasets/discovery/registry.py` | Versioned JSON registry, atomic writes, stable ordering and review-state preservation |
| `datasets/discovery/config.py` | Strict machine-readable discovery configuration validation |
| `datasets/discovery/cli.py` | Explicit command-line discovery and opt-in registry persistence |
| `configs/source_discovery_config.json` | Provider enablement, limits, timeouts, registry location and non-expansion scope controls |
| `tests/datasets/test_source_discovery.py` | Offline tests for contracts, providers, safety behavior, service and registry |

## 4. Provider behavior

### GitHub

Uses the public REST repository search endpoint over HTTPS. Search text is URL-encoded; result count is bounded; default filters exclude forks and archived repositories unless explicitly enabled. The adapter extracts only repository metadata, including the repository URL, primary language, topics, update time, star/fork counts and the API-reported license label.

Unauthenticated GitHub repository search is limited to 10 search requests per minute. The implementation makes one request per command, does not retry automatically, reads `Retry-After` / rate-limit reset signals, and surfaces rate-limit failures instead of looping. An optional `GITHUB_TOKEN` environment variable may be used to authenticate public metadata requests; the token is sent only in the request header and is never written to the registry or output.

### Hugging Face

Uses the public Hub dataset listing API to search dataset-card metadata. The request explicitly expands only metadata fields needed for discovery (`description`, `lastModified`, `cardData`, and `tags`). The adapter records dataset identity, tags, language hints, provider-reported license hint, downloads, likes and update time. It does not request repository file lists, Parquet files, dataset rows or dataset contents.

### Provider errors

Network errors, HTTP errors, rate limits, invalid JSON, unexpected response shapes, oversized responses and redirects to an unexpected host produce explicit provider exceptions. Malformed individual result rows are skipped with a warning; one malformed row does not invalidate otherwise usable results.

## 5. Filtering and ranking policy

This version deliberately does not calculate an opaque relevance score or automatically shortlist sources. It applies only explicit, reproducible filters:

- Provider selection.
- Maximum result count.
- Optional programming-language and content-language intersection.
- Optional GitHub minimum-star threshold.
- Fork and archived-source inclusion switches.
- Stable-ID deduplication.

When language metadata is absent, candidates remain eligible by default but can be excluded with `require_language_match`. A language label is provider metadata, not an independent assessment of corpus quality.

Popularity values (stars, downloads, likes) are descriptive signals only. They are not quality, safety, legal permission, or training suitability scores.

## 6. Source registry

The default registry path is `datasets/manifests/source_registry.json`. It is created only when the user passes `--save`; a normal search is a dry run and writes nothing.

The registry has an explicit `registry_version` and a deterministic source ordering. Writes use a temporary file in the destination directory, flush/fsync, and atomic replacement. Malformed existing registries, duplicate source IDs, unsupported versions, and symbolic-link destinations are rejected rather than silently overwritten.

Re-discovery updates provider-observed metadata and `last_seen_at` while preserving the original `discovered_at` and any human review status/note. The review states (`pending`, `shortlisted`, `deferred`, `rejected`) describe discovery triage only. They do not represent license review or permission approval.

## 7. Security, privacy and cost boundaries

- HTTPS only; provider hostnames are fixed and redirect destinations are checked.
- Requests use bounded timeouts and response sizes.
- No arbitrary URL fetch feature is exposed.
- No repository clone, file listing, source-code retrieval, dataset file retrieval, archive extraction or content download occurs.
- Private source discovery is disabled in the supplied configuration.
- No credentials are accepted as command-line arguments or persisted. Optional GitHub credentials are read from `GITHUB_TOKEN` only.
- No personal data or secret scanning is performed in this stage; those checks belong to later data-quality/security processing and must occur before data is admitted to training.
- No license is verified and no source is approved for acquisition by this stage.
- Standard library only; no paid API or third-party dependency is introduced.

## 8. Usage

From the repository root:

```bash
# Inspect available options; no network request is made.
python -m datasets.discovery.cli --help

# Search GitHub for Python coding repositories (dry run; does not save).
python -m datasets.discovery.cli --provider github --query "code generation" --language python --min-stars 100 --limit 20

# Search public Hugging Face dataset metadata (dry run; does not save).
python -m datasets.discovery.cli --provider huggingface --query "code instruction" --limit 20

# Explicitly save discovered metadata candidates to the local source registry.
python -m datasets.discovery.cli --provider github --query "code generation" --language python --save
```

The CLI output is JSON so a later stage can consume it reproducibly. To authenticate GitHub search without storing a credential in the repository, set `GITHUB_TOKEN` in the process environment before running the command. Do not paste a token into chat, documentation, source files or command history.

## 9. API references

- [GitHub REST API — search endpoints](https://docs.github.com/en/rest/search/search): repository search syntax, result limits and search rate limits.
- [GitHub REST API — rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api): rate-limit handling and reset behavior.
- [Hugging Face Hub API — `list_datasets`](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api): dataset search, limits and metadata expansion fields.

These provider APIs may evolve. Adapter behavior is isolated and covered by mocked response tests so future API changes can be handled without affecting the registry contract.

## 10. Acceptance criteria

- [x] Provider-independent query/candidate/result contracts implemented.
- [x] GitHub repository metadata adapter implemented.
- [x] Hugging Face dataset metadata adapter implemented.
- [x] Explicit bounded filters and stable-ID deduplication implemented.
- [x] Deterministic, versioned registry with atomic persistence implemented.
- [x] Dry-run is the default; persistence requires explicit `--save`.
- [x] Rate-limit, HTTP, malformed-response, response-size and redirect safeguards implemented.
- [x] Offline unit tests cover providers, query validation, filtering and registry behavior.
- [x] No content downloads, license decisions, or private-source discovery introduced.
- [ ] Full Termux Python 3.14.10 regression run and project-owner review.

## 11. Stage boundary and handoff

02.02 ends with candidate source discovery and metadata registry creation. The next stage, 02.03 License & Provenance Checks, must independently evaluate license text, provenance evidence, attribution obligations, source restrictions and permission basis. No candidate may be treated as acquisition-approved solely because it appears in the discovery registry or reports a license label.
