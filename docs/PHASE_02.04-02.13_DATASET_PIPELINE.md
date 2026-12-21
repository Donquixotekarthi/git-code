# Git Code — Phase 02.04–02.13 Dataset Engineering Pipeline

**Specification version:** 1.0.0
**Implementation scope:** 02.04 Data Acquisition through 02.13 Dataset Versioning
**Runtime target:** Python 3.14, Android/Termux, standard library only
**Prerequisite checkpoint:** Phase 02.03, commit `d61c1ea` on `develop`

## 1. Purpose and scope

This release connects the existing Phase 02.01 schema foundation, 02.02 source discovery, and 02.03 fail-closed license/provenance review gate to a reproducible dataset-processing pipeline. It does not train a model, modify the tokenizer implementation, or change the Android app/provider interfaces.

The pipeline accepts only content represented by a `PipelineRecord`. The acquisition service requires a `SourceCandidate` and a `SourceComplianceReview`, calls the existing 02.03 `evaluate_source` policy, and refuses to fetch unless the decision is `gate_passed`. A human review is still responsible for legal interpretation; the software validates recorded evidence and decisions and does not provide legal conclusions.

## 2. Stage map

| Stage | Module | Responsibility | Durable output |
|---|---|---|---|
| 02.04 | `acquisition.py` | Gate-check a source, require a pinned revision URL, bound bytes, decode UTF-8 | Acquired record with review digest and source revision |
| 02.05 | `storage.py` | Content-addressed, immutable raw objects and append-only manifest | `datasets/raw/objects/` and `datasets/raw/manifests/raw.jsonl` |
| 02.06 | `cleaning.py` | Conservative text normalization with auditable stage events | Cleaned in-memory records; raw objects unchanged |
| 02.07 | `quality.py` | Size, text-density, repetition, possible-secret and possible-PII heuristics | Pass/reject/quarantine states and reason codes |
| 02.08 | `deduplication.py` | Exact and normalized-text duplicate grouping | Canonical records and duplicate references |
| 02.09 | `classification.py` | Conservative content/programming-language classification | Explicit type/language fields; unknown remains unknown |
| 02.10 | `tokenization.py` | Integrate existing byte-level BPE tokenizer | Token IDs and tokenizer fingerprint |
| 02.11 | `splitting.py` | Deterministic source-group-aware train/validation/test split | Stable split assignment from seed and group key |
| 02.12 | `validation.py` | Validate hashes, quality, token round-trip, duplicates and leakage | Validated records or actionable validation errors |
| 02.13 | `versioning.py` | Canonical immutable manifest and processed artifact paths | Content-derived dataset version and SHA-256 manifest |

## 3. Governance and acquisition safeguards

- Acquisition evaluates the current 02.03 governance policy before calling a fetcher.
- Only shortlisted discovery candidates can pass the existing governance evaluator.
- GitHub raw URLs must identify the exact reviewed repository and full commit hash.
- Hugging Face dataset resolve URLs must identify the exact reviewed repository and full commit hash.
- Built-in network fetching is HTTPS-only, host-allowlisted, redirect-disabled, timeout-bounded, and byte-limited.
- A custom fetcher can be injected for tests or controlled environments; it must obey the same `max_bytes` contract.
- Non-UTF-8/binary payloads are rejected in this text-corpus stage rather than silently decoded.
- Each acquired record stores the governance review digest and `gate_passed` attestation metadata for audit traceability.
- No credentials, tokens, or secrets are embedded in configuration or source code.

## 4. Raw-data immutability and processing

Raw objects are addressed by SHA-256 and written through a temporary file followed by an atomic link. Existing content-addressed objects are re-hashed before reuse. A sample ID cannot be rebound to different raw bytes. Raw objects are never rewritten by cleaning, filtering, classification, or tokenization.

Source code is preserved byte-for-byte by the cleaning stage because whitespace and Unicode normalization can change indentation, identifiers, or multiline string semantics. Text normalization is limited to declared newline, Unicode, trailing-space, and blank-line rules. Every transformation appends a timestamped stage event.

Quality filtering is heuristic, not a guarantee of security or privacy. Possible credentials and personal-data patterns are quarantined with reason codes. They are not automatically redacted. Rejected and duplicate records are written to a versioned rejection artifact and represented in the version manifest; they are not silently discarded.

## 5. Deduplication and classification

Normalized duplicate matching preserves case. Source-code records use exact content hashes only, avoiding unsafe whitespace normalization of semantically meaningful code. Other text can use Unicode NFKC and whitespace-normalized fingerprints. Canonical selection is deterministic by source ID and sample ID.

Classification is conservative. File extensions and strong source-code markers may identify programming language/content type. Natural language is not guessed from ASCII characters; absent trustworthy language metadata, the language remains unknown for later classification work.

## 6. Tokenization, splitting, and validation

The pipeline uses `agent.tokenizer.byte_bpe.ByteLevelBPETokenizer` as-is. It does not alter tokenizer code or train a new vocabulary. Each tokenized record records the tokenizer SHA-256 fingerprint. Validation checks decode/encode round-trip against the original processed text.

Splitting is deterministic from a configured seed and groups records by source ID by default, preventing a single source from being spread across train/validation/test. Validation also checks exact and normalized-content leakage across splits, duplicate IDs, content hashes, quality status, tokenization, and duplicate flags.

## 7. Versioning

The dataset version is SHA-256 over canonical JSON containing dataset identity, pipeline version, configuration digest, tokenizer digest, sorted accepted-record entries, rejected-record summaries, and duplicate groups. Version manifests and processed JSONL artifacts are immutable and idempotent: re-writing identical content succeeds; a conflicting payload at an existing version path fails.

## 8. Configuration and command line

Configuration lives in `configs/dataset_pipeline_config.json`. Paths are repository-relative and reject traversal. The command line accepts a JSONL of already acquired `PipelineRecord` objects and a saved tokenizer JSON:

```bash
python -m datasets.pipeline.cli --help
python -m datasets.pipeline.cli \
  --input datasets/manifests/acquired_records.jsonl \
  --tokenizer model/tokenizer/gitcode_bpe.json
```

The CLI does not bypass governance: its input records must be produced by the permission-gated acquisition service. For a production deployment, the acquired-record JSONL should be generated from the approved discovery and compliance registries, not hand-authored.

## 9. Resource and compatibility notes

- Standard library only; no paid service or required cloud storage.
- Per-sample acquisition is byte-bounded; no unbounded response reads.
- Current processing is record-oriented and loads the supplied JSONL records into memory. It is suitable for small/medium batches on Termux; very large corpora will require a later streaming orchestration pass before large-scale use.
- Token IDs are serialized in processed JSONL, which increases storage. The tokenizer fingerprint makes the vocabulary identity explicit.
- The built-in source adapters currently support pinned GitHub raw content and pinned Hugging Face dataset resolve URLs. Other providers require an explicit adapter and allow-list extension.
- PII/secret detection uses conservative regular-expression heuristics and can produce false positives and false negatives. Human review is required for quarantined content.

## 10. Verification and release gate

Working-copy verification is performed with:

```bash
python -m compileall -q datasets/pipeline
python -m datasets.pipeline.cli --help
python -m pytest -q
```

The pre-existing Phase 02.01–02.03 baseline contains 409 passing tests. This release adds 58 tests. The working-copy result is **467 passed**. A regression test removes `os.link` to model Termux Python builds without hard-link support; the raw object store publishes verified same-directory temporary files with atomic `os.replace`. The installer repeats compilation, CLI smoke testing, the complete pytest suite, and `git diff --check` in the user's Termux repository. Phase 02.04–02.13 is not considered accepted until that local verification passes and the project owner reviews the result.

## 11. Explicit non-goals

- No dataset is downloaded automatically by the installer.
- No training is run and no model weights are generated.
- No legal interpretation or automatic license approval is performed.
- No raw dataset is deleted or overwritten.
- No commit or push is performed by the installer.
- No changes are made to the tokenizer, model provider architecture, API, or Android application.
