Git Code — Technology Stack Policy

1. Purpose

Define the initial technology direction for Git Code's AI model, Android application and coding-agent infrastructure.

Technology choices are provisional until validated through implementation.

2. Android Application

- Primary language: Kotlin
- UI framework: Jetpack Compose
- Build system: Gradle
- Platform: Android
- Architecture: Modular application architecture

Responsibilities:

- User interface.
- Project management.
- Code editing.
- AI communication.
- Terminal interface.
- Permission management.

3. AI Model Development

- Language: Python
- Core framework: PyTorch
- Numerical computing: NumPy
- Data processing: Python-based open-source tools
- Model format: Safetensors where appropriate

Responsibilities:

- Tokenizer development.
- Model architecture.
- Training.
- Evaluation.
- Checkpoint management.

4. Agent Engine

Initial technology direction:

- Python for the agent orchestration prototype.
- Structured tool interfaces.
- Repository indexing and search.
- Controlled command execution.
- Explicit user approval for sensitive operations.

The final runtime architecture will be validated before production implementation.

5. Version Control

- Git for source control.
- GitHub or another suitable free Git hosting service, subject to evaluation.
- Branch-based development.
- Documented commit conventions.

6. Testing

- Python: pytest.
- Android: JUnit and Android testing tools.
- UI: Android UI testing framework.
- Integration: automated interface and workflow tests.

7. Infrastructure

- Termux for Android-based development coordination.
- Local computing for lightweight workloads.
- Free GPU notebook sessions when available.
- No paid cloud dependency under the initial budget policy.

8. Data and Model Storage

- Git for source code and documentation.
- Separate storage for large datasets and model checkpoints.
- Dataset manifests for provenance and licensing.
- Checkpoint backups and verification.

9. Security

- No hardcoded credentials.
- Restricted tool execution.
- User approval for destructive operations.
- Dependency review.
- Safe handling of repository files.

10. Technology Selection Rules

1. Prefer free and open-source technologies.
2. Evaluate Android compatibility.
3. Consider hardware limitations.
4. Avoid unnecessary dependencies.
5. Record major technology changes in the decision log.
6. Verify compatibility before upgrading dependencies.

11. Implementation Status

Status: Initial technology direction documented. No production implementation is implied.

Document version: 1.0
Project: Git Code