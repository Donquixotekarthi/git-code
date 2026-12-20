# Git Code — Phase 02.01: Data Strategy

**Phase:** 02 — Dataset Engineering
**Stage:** 02.01 — Data Strategy
**Specification version:** 1.0
**Schema version:** 1
**Implementation status:** Implemented in this working copy; verification recorded in the accompanying phase report.

## 1. Objective and boundary

Establish the versioned metadata, validation, configuration, provenance, quality, security and reproducibility contract that later dataset stages must follow. The initial corpus scope is coding-focused, while the schema remains extensible to instruction following, reasoning, mathematics and technical knowledge.

This stage defines the dataset record contract. It does **not** acquire sources or datasets, determine whether a third-party license legally permits model training, execute secret or personal-data scanning, clean content, deduplicate corpus files, create train/validation/test partitions, or tokenize samples. Those activities belong to the later stages in the Phase 02 roadmap.

## 2. Repository placement

The approved repository architecture assigns dataset storage and manifest governance to `datasets/`. Phase 02.01 therefore adds:

- `datasets/schemas.py` — versioned record types, validation rules and serialization.
- `datasets/__init__.py` — stable public exports for the dataset schema API.
- `configs/dataset_config.json` — machine-readable dataset strategy and policy.
- `tests/datasets/test_schemas.py` — unit and policy tests.

Raw, processed and manifest storage directories remain unchanged. The schema code is kept separate from `model/training/` because the corpus metadata and governance contract must not depend on a future model-training implementation.

## 3. Record model

A schema-v1 `DatasetRecord` contains:

| Area | Contract |
|---|---|
| Identity | Safe sample ID, dataset ID and explicit schema version |
| Content | Non-empty UTF-8 text, content type, optional programming/content language, byte length and SHA-256 |
| Provenance | Source ID, optional HTTPS source URL/repository identifier, license ID/status/evidence, attribution, retrieval timestamp, source revision, permission status, authorization basis and usage restrictions |
| Training | Category, objective, split, optional tokenizer ID/version/token count/vocabulary size and pipeline version |
| Record metadata | Creation time, optional processing time and processing version |
| Quality | Pending/passed/rejected/quarantined state, validation state, filter history and duplicate reference |
| Security/governance | Secret scan state, sensitive-data assessment, contamination state and leakage-group ID |

Required fields are explicit in the dataclasses and strict deserializers. Optional values are serialized as `null`, so a canonical record has a stable field set. The schema does not invent a source, license, attribution, permission decision, scan result or validation result.

## 4. Provenance and permissions

License status and source permission are separate fields. A public URL or public repository identifier is not proof of permission to use the material for model training.

- Unknown and unverified license states are representable and remain visibly unverified.
- A `verified` license requires an identified license and an HTTPS evidence URL.
- A `permitted` source requires an explicit authorization-basis record.
- Rejected and restricted sources are blocked by the default dataset policy.
- A record cannot pass the quality gate while source permission is pending, unknown, rejected or restricted.

`authorization_basis` is an audit note, not legal advice or an automated legal conclusion. Stage 02.03 must perform source-specific license and provenance review before acquisition.

## 5. Content integrity and serialization

Schema version 1 stores content as UTF-8 text. `content_length_bytes` is the encoded byte length, not the Python character count. `content_sha256` is calculated from the exact UTF-8 content bytes; supplied values are checked against the content.

`to_json()` uses sorted keys, compact separators, UTF-8 characters and a trailing newline. `from_json()` rejects invalid JSON, duplicate object keys, non-finite numeric constants, missing fields and unknown fields. Record fingerprints are SHA-256 hashes of canonical serialized records.

The reader accepts schema version 1 only. Unsupported versions fail explicitly. No implicit migration is performed. A future schema version must add a separately reviewed migration function and tests; it must not reinterpret v1 fields silently.

## 6. Configuration

`configs/dataset_config.json` defines:

- dataset identity and semantic dataset version;
- coding-focused scope;
- supported content types, programming languages and content languages;
- training categories and objectives;
- allowed quality states;
- required provenance fields and source-permission policy;
- validation requirements;
- processing pipeline version and UTF-8 defaults;
- a reserved `future_extensions` JSON object.

Configuration is separate from Python implementation. Unknown top-level configuration keys fail validation. Future extensions are allowed only inside the explicit `future_extensions` object.

## 7. Quality and governance invariants

A record may be marked `passed` only when:

1. schema/content validation is `valid`;
2. source permission is `permitted`;
3. secret scanning is explicitly `clear`;
4. sensitive-data assessment is explicitly `clear`;
5. contamination status is explicitly `clear`;
6. the record is not marked as a duplicate.

The schema stores security assessment states; it does not perform scans. Default states are `not_scanned`, `not_assessed` and `unknown`, never `clear`.

Collection-level validation rejects duplicate sample IDs, unknown duplicate references, duplicate/original split disagreement, identical content hashes assigned across splits, and leakage groups spanning multiple splits. These checks establish enforceable boundaries for the later 02.08, 02.11 and 02.12 stages; they do not yet implement a deduplication or splitting pipeline.

## 8. Supported scope and extensibility

The initial configuration includes common programming languages and selected human-language tags. Additional language/content categories must be added deliberately to the dataset configuration and reviewed with representative tests. Category and objective identifiers use stable lowercase snake_case values. The schema supports extensible categories/objectives through configuration rather than hard-coding the full future capability set into the record class.

The `future_extensions` object is reserved for JSON-compatible metadata only. It does not imply that future objectives, modalities or training pipelines are implemented.

## 9. Dependencies and runtime

The implementation uses the Python standard library only. It does not add third-party packages, download data, access paid APIs, change the Android application, or modify the Byte-Level BPE tokenizer or model/provider interfaces.

The source uses Python features available in Python 3.10+ and is intended to run on the project's Python 3.14.10 Termux environment. The working-copy verification runtime and exact test command are recorded in `reports/PHASE_02.01_COMPLETION_REPORT.md`.

## 10. Gate to Phase 02.02

Phase 02.02 Source Discovery must not begin until the project owner reviews and approves Phase 02.01. Before that gate, the schema/configuration tests and the existing regression suite must pass, the diff must be reviewed, and the source/provenance policy must remain explicit. No dataset files or training samples are introduced by this stage.
