# Git Code — Project Structure

**Document version:** 2.1
**Project:** Git Code
**Status:** Approved planned structure; implementation is incremental.

## 1. Purpose

Define the repository organization, directory responsibilities and technical ownership model for Git Code.

The repository contains the original AI model, Android application, coding-agent engine, research subsystem, datasets, tests and project documentation.

## 2. Repository Layout

```text
Git Code/
├── README.md
├── .gitignore
├── LICENSE                  # To be added when licensing is decided
├── configs/
│   ├── dataset_config.json
│   └── source_discovery_config.json
├── docs/
│   ├── PHASE_00_Foundation_and_Governance.md
│   ├── PHASE_00_COMPLETION_REPORT.md
│   ├── PHASE_01_Product_Requirements_and_Architecture.md
│   ├── PHASE_02.01_DATA_STRATEGY.md
│   ├── PHASE_02.02_SOURCE_DISCOVERY.md
│   ├── PHASE_02.03_LICENSE_PROVENANCE.md
│   ├── PROJECT_DECISIONS.md
│   ├── PROJECT_RISK_REGISTER.md
│   ├── PROJECT_SCOPE.md
│   ├── PROJECT_STRUCTURE.md
│   ├── GIT_WORKFLOW_AND_BRANCH_POLICY.md
│   ├── TECHNOLOGY_STACK.md
│   └── QUALITY_STANDARDS.md
├── app/
│   ├── android/
│   ├── core/
│   ├── ui/
│   └── integration/
├── model/
│   ├── tokenizer/
│   ├── architecture/
│   ├── training/
│   ├── evaluation/
│   └── checkpoints/
├── agent/
│   ├── engine/
│   ├── tools/
│   ├── repository/
│   ├── memory/
│   └── security/
├── evolve/
│   ├── experiments/
│   ├── evaluation/
│   └── reports/
├── datasets/
│   ├── __init__.py
│   ├── schemas.py
│   ├── discovery/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   ├── providers.py
│   │   ├── service.py
│   │   ├── registry.py
│   │   ├── config.py
│   │   └── cli.py
│   ├── governance/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   ├── checks.py
│   │   ├── registry.py
│   │   ├── config.py
│   │   └── cli.py
│   ├── raw/
│   ├── processed/
│   └── manifests/
├── tests/
│   ├── datasets/
│   ├── environment/
│   ├── model/
│   ├── app/
│   └── agent/
├── scripts/
└── reports/
```

This is the planned repository organization. Directories and components are implemented incrementally.

## 3. Directory Responsibilities

| Directory | Responsibility |
|---|---|
| `configs/` | Machine-readable project and dataset configuration |
| `docs/` | Specifications, decisions and phase records |
| `app/` | Android application |
| `app/android/` | Android platform implementation |
| `app/core/` | Shared application logic |
| `app/ui/` | Screens and user interactions |
| `app/integration/` | AI service integration |
| `model/` | Original AI model |
| `model/tokenizer/` | Tokenizer and vocabulary |
| `model/architecture/` | Neural network implementation |
| `model/training/` | Training pipelines |
| `model/evaluation/` | Model evaluation |
| `model/checkpoints/` | Model checkpoint organization |
| `agent/` | Coding-agent system |
| `agent/engine/` | Agent execution and orchestration |
| `agent/tools/` | Controlled tool execution |
| `agent/repository/` | Repository understanding |
| `agent/memory/` | Context and retrieval |
| `agent/security/` | Permissions and safeguards |
| `evolve/` | Controlled improvement research |
| `evolve/experiments/` | Experiment definitions |
| `evolve/evaluation/` | Experiment comparisons |
| `evolve/reports/` | Research findings |
| `datasets/` | Dataset record schemas and dataset organization |
| `datasets/discovery/` | Metadata-only candidate source discovery, provider adapters, filters and registry |
| `datasets/governance/` | Evidence records, license/provenance review, fail-closed source gate and compliance registry |
| `datasets/raw/` | Original datasets |
| `datasets/processed/` | Processed datasets |
| `datasets/manifests/` | Dataset metadata, provenance and discovered-source registry |
| `tests/` | Project testing |
| `tests/datasets/` | Dataset schema, source discovery, provenance and policy tests |
| `tests/environment/` | Environment smoke tests |
| `tests/model/` | Model tests |
| `tests/app/` | Application tests |
| `tests/agent/` | Agent tests |
| `scripts/` | Setup and automation scripts |
| `reports/` | Project progress and completion reports |

## 4. Directory Ownership and Accountability

Every directory has a designated functional owner responsible for its technical quality, documentation, testing and maintenance.

### 4.1 Ownership Table

| Directory | Responsible Owner |
|---|---|
| Project root | Project Governance |
| `docs/` | Documentation and Governance |
| `app/` | Android Application Engineering |
| `app/android/` | Android Engineering |
| `app/core/` | Application Architecture |
| `app/ui/` | UI Engineering |
| `app/integration/` | Integration Engineering |
| `model/` | AI Model Engineering |
| `model/tokenizer/` | Tokenizer Engineering |
| `model/architecture/` | Model Architecture Engineering |
| `model/training/` | Model Training Engineering |
| `model/evaluation/` | Model Evaluation Engineering |
| `model/checkpoints/` | Model Operations |
| `agent/` | AI Agent Engineering |
| `agent/engine/` | Agent Runtime Engineering |
| `agent/tools/` | Tool Integration Engineering |
| `agent/repository/` | Repository Intelligence Engineering |
| `agent/memory/` | Context and Memory Engineering |
| `agent/security/` | Security Engineering |
| `evolve/` | AI Research Engineering |
| `evolve/experiments/` | Experiment Engineering |
| `evolve/evaluation/` | Research Evaluation |
| `evolve/reports/` | Research Documentation |
| `configs/` | Project, data strategy and source discovery configuration |
| `datasets/` | Data Engineering |
| `datasets/discovery/` | Source Discovery Engineering |
| `datasets/raw/` | Data Acquisition |
| `datasets/processed/` | Data Processing |
| `datasets/manifests/` | Data Governance |
| `tests/` | Quality Assurance |
| `tests/datasets/` | Dataset Engineering Quality Assurance |
| `tests/environment/` | Development Infrastructure Testing |
| `tests/model/` | Model Testing |
| `tests/app/` | Application Testing |
| `tests/agent/` | Agent Testing |
| `scripts/` | Developer Infrastructure |
| `reports/` | Project Reporting |

### 4.2 Ownership Rules

1. Each directory has one primary accountable technical owner.
2. Other contributors may assist the primary owner.
3. Changes affecting multiple directories require coordination.
4. Security changes require security review.
5. Model training changes require reproducibility and evaluation review.
6. No owner may bypass project-wide security policies.
7. Ownership changes must be recorded in `PROJECT_DECISIONS.md`.
8. Owners are responsible for relevant documentation and tests.

### 4.3 Current Functional Assignments

- Project Owner: User — final project authority and approval.
- AI Engineering — model development.
- Android Engineering — application development.
- Agent Engineering — coding-agent development.
- Security Engineering — security architecture.
- Quality Assurance — testing and verification.
- Documentation and Governance — project records.

These are functional responsibilities, not claims that separate employees or teams currently exist.

### 4.4 Accountability

The project owner retains final authority over project scope, budget, security policy and phase completion.

Technical ownership does not authorize destructive changes or bypass approval requirements.

## 5. Organization Rules

1. Keep model, application and agent components modular.
2. Never commit secrets or API keys.
3. Review repository limits before committing large datasets or model checkpoints.
4. Keep generated files separate from source files.
5. Document major architectural changes.
6. Update this document when the approved repository structure changes.
7. Keep test files in their corresponding test directories.
8. Preserve reproducibility records for model experiments.

## 6. Implementation Status

**Status:** Repository structure and ownership model documented. Phase 02.01 adds the dataset schema package, dataset strategy configuration and schema tests. Phase 02.02 adds metadata-only source discovery providers, registry, configuration and tests. Phase 02.03 adds evidence-bound license/provenance review records, a fail-closed gate, compliance registry and CLI. These components are implemented incrementally under the approved `datasets/`, `configs/`, `docs/`, `reports/` and `tests/datasets/` locations.

The existence of a directory or ownership assignment does not prove that its software components have been implemented.

The environment smoke test currently exists under `tests/environment/`. Other implementation and testing work remains subject to its respective development phases.

**Document version:** 2.1
**Project:** Git Code

### Dataset engineering pipeline (Phase 02.04–02.13)

- `datasets/pipeline/` — permission-gated acquisition, immutable raw storage, conservative cleaning, quality/quarantine, deduplication, classification, BPE integration, group-aware splitting, validation, versioning, orchestration, and CLI.
- `configs/dataset_pipeline_config.json` — strict, repository-relative processing and split configuration.
- `tests/datasets/test_pipeline.py` — offline pipeline, governance-gate, storage, processing, tokenizer, split, validation, and versioning tests.
- `reports/PHASE_02.04-02.13_COMPLETION_REPORT.md` — working-copy verification and acceptance limitations.
