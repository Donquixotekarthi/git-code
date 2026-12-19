Git Code — Git Workflow and Branch Policy

1. Purpose

Define how source code, documentation, experiments and project changes are managed using Git.

2. Main Branches

main

- Contains stable, reviewed project changes.
- Must not contain unverified experimental work.
- Represents the primary project history.

develop

- Integration branch for approved development work.
- Receives completed feature branches after review.
- Used for integration testing before merging into main.

Feature Branches

Naming format:

"feature/short-description"

Examples:

- "feature/android-chat-interface"
- "feature/model-tokenizer"
- "feature/agent-engine"

Bug Fix Branches

Naming format:

"fix/short-description"

Documentation Branches

Naming format:

"docs/short-description"

Experimental Branches

Naming format:

"experiment/short-description"

Experimental work must not automatically enter stable branches.

3. Development Workflow

1. Start from the latest appropriate development branch.
2. Create a separate branch for the task.
3. Make focused changes.
4. Review the modified files.
5. Run relevant tests.
6. Record test results.
7. Merge only after the required review and verification.
8. Keep the main branch stable.

4. Commit Message Convention

Use the following prefixes:

- "feat:" — New functionality.
- "fix:" — Bug correction.
- "docs:" — Documentation changes.
- "test:" — Test additions or modifications.
- "refactor:" — Code restructuring.
- "security:" — Security-related changes.
- "build:" — Build and infrastructure changes.

Examples:

"docs: add phase 00 governance"

"feat: implement tokenizer"

"fix: resolve repository indexing error"

5. Branch Protection Policy

The following protections are required for the main branch:

1. No direct development commits.
2. Changes must pass through a review process.
3. Required tests must pass before merging.
4. Force pushes must be prohibited.
5. Branch deletion must be restricted.
6. Security-sensitive changes require additional review.
7. Failed checks must block merging.

The develop branch should also use review and testing requirements appropriate to the project.

These are intended policies. Actual platform-level branch protection must be configured when the repository hosting platform is selected.

6. Backup and Recovery

- Keep important work under version control.
- Maintain separate backups of important model checkpoints.
- Verify backups periodically.
- Never use Git as the only backup for large datasets or model weights.
- Document recovery procedures for critical project components.

7. Security Rules

- Never commit passwords, tokens, private keys or credentials.
- Use environment variables or secure secret storage.
- Review third-party dependencies.
- Do not commit sensitive personal information.
- Inspect changes before merging.

8. Experimental Work

Experimental branches must be isolated from stable development.

Before experimental work is merged:

- Review the implementation.
- Run relevant tests.
- Evaluate performance.
- Document known limitations.
- Obtain approval.

9. Completion Criteria

The Git workflow is considered established when:

- Branch naming conventions are documented.
- Commit conventions are documented.
- Review requirements are documented.
- Branch protection requirements are documented.
- Backup and security policies are documented.

10. Implementation Status

Status: Policy documented. Actual Git configuration and branch protections are pending.

Document version: 1.0
Project: Git Code