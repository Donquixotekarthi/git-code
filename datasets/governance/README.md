# Dataset Governance Checks

Phase 02.03 checks the provenance and license-review evidence attached to a source discovered in Phase 02.02. It is metadata-only and offline.

- `models.py`: strict, versioned evidence and review records.
- `checks.py`: fail-closed gate evaluation against a discovered candidate.
- `registry.py`: deterministic, atomic JSON persistence with append-only review history.
- `config.py`: strict policy configuration.
- `cli.py`: `template`, `record`, and `check` commands.

The SHA-256 string in an `EvidenceReference` is syntax-checked; this implementation does not fetch the URL, verify the hash against remote bytes, parse legal text, authenticate the reviewer, or provide legal advice. An explicit reviewer decision is required. A provider-reported license label is only a hint.

Run `python -m datasets.governance.cli --help` from the repository root.
