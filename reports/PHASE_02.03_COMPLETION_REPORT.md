# Git Code Phase 02.03 — Completion Report

**Stage:** License & Provenance Checks
**Status:** Implemented in working copy; Termux verification and project-owner approval pending.
**Target branch:** `develop`
**Implementation baseline expected by installer:** `aa623e7` (Phase 02.02 commit)

## Delivered components

- `datasets/governance/models.py`
- `datasets/governance/checks.py`
- `datasets/governance/registry.py`
- `datasets/governance/config.py`
- `datasets/governance/cli.py`
- `datasets/governance/__init__.py`
- `configs/license_provenance_config.json`
- `tests/datasets/test_governance.py`
- `docs/PHASE_02.03_LICENSE_PROVENANCE.md`

The repository structure document and root README are also updated by the installer.

## Technical behavior

The implementation records typed evidence references, source identity/revision, attribution obligations, license/right basis, purpose-specific reviewer decisions, restrictions and review rationale. It evaluates each compliance record against the exact Phase 02.02 `SourceCandidate` and a strict, configurable policy. The default decision is fail-closed: missing or unresolved evidence remains `review_required`; explicit rejection, unresolved restrictions, or identity conflicts are `blocked`; only a complete, internally consistent human-reviewed record can return `gate_passed`.

The registry is versioned, canonical and atomically written. Review revisions are append-only per source, and checks use the latest revision without deleting prior decisions. The CLI provides review-template generation, strict record ingestion, and offline checks.

## Safety boundaries

No source content is downloaded. No HTTP requests are made. No license text is interpreted automatically. Provider-reported license metadata is not treated as permission. The evidence SHA-256 field is syntax-checked only; this code does not fetch evidence URLs or verify their bytes. Reviewer identity is recorded but not authenticated. A gate pass is not legal advice or independent legal validation and does not itself authorize acquisition.

## Verification

Working-copy environment: Python 3.13.5, pytest 9.0.2. The full suite passed **409 tests**: the 309-test baseline from Phases 02.01 and 02.02 plus 100 Phase 02.03 tests. Compilation, CLI help smoke test and `git diff --check` also passed in the working copy. This is not a Termux 3.14.10 result.

Verification commands to run from the repository root:

```bash
python -m compileall -q datasets/governance tests/datasets
python -m pytest -q
python -m datasets.governance.cli --help
```

Working-copy verification is performed separately from Termux verification. The installer runs compilation and the full regression suite in the target Termux environment, verifies `git diff --check`, and rolls back its overlay if any verification step fails. Phase 02.03 must not be marked fully verified until the installer completes successfully on the project owner's device.

## Protected components

The installer does not edit tokenizer, model/provider interfaces, API implementation, Android app code, raw/processed datasets, or the Git history. It refuses to install unless the branch and base commit match the expected 02.02 checkpoint and the working tree is clean apart from the preserved `backups/` directory.

## Next stage

Phase 02.04 — Data Acquisition. It must consume only source candidates that passed 02.03 and have separate explicit owner authorization. No acquisition is performed by this stage.
