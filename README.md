Git Code

An independent AI model and Android-first AI coding-agent platform.

Vision

Git Code aims to develop an independently trained AI model and a complete AI-powered software development environment.

Core Projects

1. Git Code AI

An original AI model with its own tokenizer, architecture implementation and independently trained weights.

2. Git Code App

An Android-first coding agent for repository understanding, code generation, editing, testing, debugging and project management.

3. Git Code Evolve

A controlled research subsystem for evaluating improvements to the model and coding agent.

Development Principles

- Zero-budget development.
- Open-source technologies wherever possible.
- Modular architecture.
- Security-first tool execution.
- Testing and verification at every phase.
- No fabricated completion claims.

Project Status

Current development branch: `develop`.

Completed foundations: Phase 00 governance; Phase 01 model/provider interfaces and Byte-Level BPE tokenizer.

Current phase: Phase 02 — Dataset Engineering.

Current stage: 02.03 — License & Provenance Checks (implementation in working-copy review; Termux verification and project-owner approval pending).

Documentation

See the "docs/" directory for phase documentation and technical records.

---

Git Code — Build independently. Verify everything. Evolve responsibly.
## Dataset engineering pipeline (Phase 02)

The dataset foundation and discovery/governance layers are in `datasets/`. The remaining Phase 02.04–02.13 processing pipeline is implemented in `datasets/pipeline/`; see `docs/PHASE_02.04-02.13_DATASET_PIPELINE.md` for the stage contracts, safeguards, limitations, and CLI usage. The acquisition service is fail-closed against the Phase 02.03 compliance evaluator.
