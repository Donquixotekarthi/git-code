# Git Code — Phase 02.03: License & Provenance Checks

**Phase:** 02 — Dataset Engineering
**Stage:** 02.03 — License & Provenance Checks
**Specification version:** 1.0
**Implementation status:** Implemented in the working copy; Termux verification and project-owner review pending.

## 1. Objective

Evaluate each Phase 02.02 source candidate against recorded license and provenance evidence before any data acquisition. This stage creates a fail-closed gate with three outcomes:

- `gate_passed`: the configured evidence requirements and explicit human decision are present and internally consistent for the model-training use.
- `review_required`: evidence or a required human decision is missing, incomplete, or unresolved.
- `blocked`: a source identity conflict, explicit rejection/restriction, or other hard stop is recorded.

`gate_passed` means the record passes Git Code's configured intake gate. It is not an independent legal conclusion, a guarantee of copyright status, or legal advice. The project owner retains final approval authority.

## 2. Scope and non-goals

This stage validates and records evidence references, reviewer decisions, attribution obligations, source identity and pinned source revisions. It does **not** fetch arbitrary URLs, download repositories or datasets, interpret license prose, run an SPDX compatibility engine, authenticate the reviewer, determine copyright ownership, or provide legal advice. It does not admit or acquire source contents. Those actions remain outside 02.03.

A provider-reported license label in the discovery candidate is a hint only. A license label is never treated as proof of permission for model training.

## 3. Inputs and outputs

### Inputs

- The versioned Phase 02.02 source registry (`datasets/manifests/source_registry.json`).
- A human-prepared governance review record for a source candidate.
- Evidence references including an HTTPS evidence location, evidence kind, capture timestamp, capturer, and SHA-256 digest assertion.
- The configured policy (`configs/license_provenance_config.json`).

### Outputs

- Strict, versioned review records stored at `datasets/manifests/governance_reviews.json` (only after an explicit `record` command).
- Deterministic check results with blockers, unresolved review items and warnings.
- A conservative `gate_passed`, `review_required`, or `blocked` outcome for each discovered source.

Evidence content is not copied or downloaded. The referenced evidence must be retained by the project in a durable, access-controlled location under its applicable storage policy.

## 4. Architecture

```text
Phase 02.02 SourceRegistry
          |
          +---- discovered SourceCandidate
          |
Human evidence capture and review record (JSON)
          |
          +---- EvidenceReference[]
          +---- ProvenanceReview
          +---- LicenseReview
          |
SourceComplianceReview
          |
ComplianceRegistry (atomic, versioned JSON)
          |
GovernancePolicy + evaluate_source()
          |
GATE_PASSED | REVIEW_REQUIRED | BLOCKED
```

- `datasets/governance/models.py` - Evidence, provenance, license and result contracts; strict validation and canonical serialization.
- `datasets/governance/checks.py` - Fail-closed evaluation against a discovered candidate and policy.
- `datasets/governance/registry.py` - Versioned, deterministic, atomic registry with append-only review history.
- `datasets/governance/config.py` - Strict policy and configuration validation.
- `datasets/governance/cli.py` - Review-template, record and check commands.
- `configs/license_provenance_config.json` - Default evidence requirements and registry paths.
- `tests/datasets/test_governance.py` - Offline tests for records, gate decisions, configuration, registry and CLI contracts.

## 5. Evidence and review requirements

### 5.1 Evidence references

Each evidence reference records:

- Stable evidence ID and evidence kind.
- HTTPS evidence URL.
- SHA-256 digest string.
- Time of capture and identity of the capturer.
- Optional source revision and description.

Supported evidence kinds include license text/metadata, permission grants, public-domain statements, ownership statements, source metadata/revision, attribution notices, dataset cards, terms of service, and other documented evidence.

The implementation validates digest syntax only. It does not fetch the evidence URL or compare the digest with remote bytes. The person recording evidence is responsible for capturing and retaining the underlying snapshot and calculating its digest correctly.

### 5.2 Provenance review

Only a Phase 02.02 candidate marked `shortlisted` can pass the gate; pending/deferred candidates require discovery triage and rejected candidates are blocked. The provenance record must bind to the exact discovery candidate using source ID, provider, external ID and canonical source URL. For GitHub and Hugging Face candidates, the pinned revision must be a full 40- or 64-character commit hash; mutable names such as `main`, `master`, `latest` or `HEAD` are not accepted. The default policy also requires a revision URL, source owner, source metadata evidence and source-revision evidence. Revision evidence that declares a different commit blocks the source.

Where attribution is required, the review must contain the attribution text and a linked attribution notice or license evidence reference.

### 5.3 License review

The license review records the reviewed license identifier, rights basis, explicit reviewer decision, approved uses, supporting evidence, restrictions, obligations, reviewer identity, timestamp and rationale.

Rights bases include an open-source license, open-data license, direct permission, public domain, owner-created material, other documented basis, and unknown. The evidence kind must support the selected rights basis (for example, a direct-permission basis requires permission-grant evidence).

The model-training purpose must be explicitly listed among approved uses. Evaluation-only, internal-research-only, redistribution-only, or unspecified permission does not pass the model-training gate. Known restrictions are blocked pending a separate documented resolution/policy review; they are not silently ignored.

If the discovery provider's reported license differs from the reviewed license, the mismatch requires explicit reconciliation and is retained as a warning after reconciliation.

## 6. Default gate policy

The shipped policy:

- Requires immutable source revision and associated evidence.
- Requires license evidence and provenance evidence.
- Requires an explicit human decision for model-training use.
- Requires reviewer identity, review timestamp and rationale for final decisions.
- Requires attribution fulfillment when attribution is declared mandatory.
- Requires reported-license mismatches to be explicitly reconciled.
- Does not allow an unknown rights basis to pass.

The policy is intentionally conservative. Changing the policy requires a versioned review and project-owner approval; it must not be weakened merely to make a candidate pass.

## 7. CLI usage

Run from the repository root:

```bash
# Display commands. No network request is made.
python -m datasets.governance.cli --help

# Print a blank, source-bound review template.
python -m datasets.governance.cli template --source-id github:owner/repository

# Validate and record a completed human review JSON file.
python -m datasets.governance.cli record --input path/to/completed-review.json

# Evaluate all discovered candidates against recorded reviews.
python -m datasets.governance.cli check
```

`template` output contains conspicuous placeholders and pending/unknown states; it is not a valid approval record until completed. `record` rejects duplicate JSON keys, malformed records and source IDs absent from the discovery registry. `check` reads local registries only and performs no network access.

## 8. Security, privacy and cost boundaries

- Standard library only; no paid provider, API, or external package is required.
- No network calls or content downloads occur in 02.03.
- HTTPS evidence URLs reject embedded credentials.
- Evidence and registry records have bounded field sizes and strict schemas.
- Registry writes are deterministic, atomic and reject symbolic-link targets, duplicate review revisions and unsupported versions.
- New reviews append to the per-source audit history; older decisions are not silently overwritten.
- Evidence text is not embedded in the registry; retain underlying evidence snapshots under appropriate access controls.
- Reviewer identity is a recorded assertion, not independently authenticated by this tool.
- No personal or sensitive data should be copied into descriptions or free-text notes.

## 9. Testing and acceptance criteria

- [x] Evidence references are validated and serializable.
- [x] Provenance is bound to the exact discovered source identity and a pinned revision.
- [x] License decisions require explicit reviewer metadata.
- [x] Model-training authorization is explicit and purpose-specific.
- [x] Evidence kinds are checked against the recorded rights basis.
- [x] Attribution obligations are enforced when declared.
- [x] Unresolved restrictions block passage.
- [x] Missing, mismatched or rejected reviews fail closed.
- [x] Versioned review registry uses deterministic atomic persistence.
- [x] CLI supports template, record and offline check workflows.
- [x] Offline tests cover accepted, rejected and incomplete paths.
- [ ] Full Termux Python 3.14.10 regression run and project-owner review.

## 10. Handoff to Phase 02.04

Phase 02.03 produces a decision record and a conservative source gate. Phase 02.04 may acquire only sources that passed the gate and received explicit project-owner authorization. A 02.03 gate result must not be interpreted as authorization to download, store or redistribute material by itself. Source-specific restrictions and attribution requirements must travel with the source manifest into later stages.

## 11. Limitations

This checker validates metadata consistency and policy completeness; it does not make legal determinations.
