# Phase 02.04–02.13 — Working-Copy Completion Report

**Status:** Implemented in the working copy; awaiting actual Termux installation/verification and owner approval.
**Prerequisite commit:** `d61c1ea` (`develop`)
**Working-copy baseline:** 409 existing tests passed before implementation.
**New tests:** 58.
**Full working-copy result:** 467 passed.

## Delivered modules

- `datasets/pipeline/models.py` — strict pipeline records, stage events, state enums.
- `datasets/pipeline/acquisition.py` — 02.03-gated, pinned-revision, bounded acquisition.
- `datasets/pipeline/storage.py` — content-addressed raw objects and append-only manifest; atomic publication uses `os.replace` rather than relying on `os.link`, which is absent from some Termux Python builds.
- `datasets/pipeline/cleaning.py` — conservative normalization; source code is not rewritten.
- `datasets/pipeline/quality.py` — deterministic heuristics, reason codes, quarantine.
- `datasets/pipeline/deduplication.py` — deterministic exact/code and normalized-text deduplication.
- `datasets/pipeline/classification.py` — conservative content/programming-language classification.
- `datasets/pipeline/tokenization.py` — existing byte-level BPE integration and tokenizer fingerprint.
- `datasets/pipeline/splitting.py` — deterministic group-aware splits.
- `datasets/pipeline/validation.py` — record, hash, token, duplicate and leakage checks.
- `datasets/pipeline/versioning.py` — immutable content-derived dataset versions.
- `datasets/pipeline/service.py` — orchestration and durable outputs.
- `datasets/pipeline/cli.py` — offline processing CLI.
- `configs/dataset_pipeline_config.json` — strict pipeline defaults.
- `tests/datasets/test_pipeline.py` — 57 offline tests.

## Stage coverage

| Stage | Implementation status |
|---|---|
| 02.04 Data Acquisition | Implemented; requires existing 02.03 gate pass and pinned URLs |
| 02.05 Raw Dataset Storage | Implemented; immutable content-addressed objects |
| 02.06 Data Cleaning | Implemented; conservative and auditable |
| 02.07 Quality Filtering | Implemented; pass/reject/quarantine and reason ledger |
| 02.08 Deduplication | Implemented; code-safe exact matching and normalized text matching |
| 02.09 Classification | Implemented; conservative, unknown allowed |
| 02.10 Tokenizer Integration | Implemented; existing BPE unchanged |
| 02.11 Dataset Splitting | Implemented; deterministic source-group splitting |
| 02.12 Dataset Validation | Implemented; hashes, round-trip, quality and leakage checks |
| 02.13 Dataset Versioning | Implemented; immutable manifest and processed artifacts |

## Verification performed

- `python -m compileall -q datasets/pipeline` — passed.
- `python -m pytest -q tests/datasets/test_pipeline.py` — 58 passed, including an explicit test that removes `os.link` to model Termux builds without that API.
- `python -m pytest -q` — 467 passed.
- CLI help smoke test is included in the new test suite.

## Platform compatibility note

The initial Termux installation attempt correctly rolled back after five storage tests exposed that `os.link` is unavailable in the phone environment. The storage publisher has been changed to use same-directory temporary files followed by atomic `os.replace`. A dedicated regression test deletes `os.link` before exercising the store; this passes in the working environment. The fix still requires a fresh run in the actual Termux repository before acceptance.

## Safety and limitations

- The acquisition service invokes the existing 02.03 evaluator before fetching.
- Built-in network acquisition is limited to HTTPS GitHub raw and Hugging Face pinned resolve URLs, with exact repository/revision checks, redirects disabled, and a byte ceiling.
- Non-UTF-8 payloads are rejected; binary datasets are outside this text-corpus implementation.
- Heuristic secret/PII detection can have false positives/negatives; flagged content is quarantined, not automatically redacted.
- Source-code text is not normalized because whitespace/Unicode changes can alter semantics.
- Processing currently loads the input record collection in memory. Large-corpus streaming is a future hardening task.
- This is not legal advice and does not automatically approve licenses.
- No actual user dataset was downloaded during tests.
- The working copy was reconstructed from the available Phase 02.01 snapshot and 02.02/02.03 installer overlays. The installer therefore checks the user's actual `develop` checkpoint `d61c1ea` before applying changes.

## Acceptance gate

This report does not claim Termux acceptance. The installer must pass Python compilation, CLI smoke test, the full pytest suite, and whitespace checks in the user's actual Termux repository. The user must review and approve before commit/push. The installer does not commit or push.
