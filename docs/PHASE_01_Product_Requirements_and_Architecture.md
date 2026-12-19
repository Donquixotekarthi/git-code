# GIT CODE
## Phase 01 — Product Requirements & Architecture

**Status:** In Progress  
**Version:** 2.0  
**Stage:** Product Design and Architecture

---

## 1. Objective

Define the product requirements, system architecture, component responsibilities, communication interfaces, security boundaries, and data flows for Git Code.

Git Code consists of four major components:

1. Git Code AI — the independently developed AI model.
2. Git Code App — the Android-first user application.
3. Git Code Agent — the coding-agent and orchestration engine.
4. Git Code Evolve — the controlled research and improvement subsystem.

The model and application are equally important and will be developed in parallel.

## 2. Product Vision

Git Code aims to become an integrated AI-powered software development platform.

The platform will enable users to:
- Interact with an AI coding assistant.
- Explore and understand software repositories.
- Generate, explain, and modify code.
- Plan and execute development tasks.
- Review proposed code changes.
- Run tests and troubleshoot problems.
- Manage projects through an Android application.
- Improve the original AI model through controlled research.

Frontier-level capability is a long-term ambition, not a guaranteed result.

## 3. System Architecture

### 3.1 High-Level Architecture

```text
                     GIT CODE PLATFORM
                             |
              +--------------+--------------+
              |              |              |
          GIT CODE APP   AGENT ENGINE   GIT CODE EVOLVE
              |              |              |
              |       MODEL INTERFACE       |
              |              |              |
              |         GIT CODE AI         |
              |              |              |
              +--------------+--------------+
                             |
                    CONTROLLED TOOLS
                             |
              +--------------+--------------+
              |              |              |
          REPOSITORY       TERMINAL       TESTING
           ACCESS          EXECUTION      SYSTEM
```

This is a logical architecture. It does not prescribe the final deployment topology or communication protocol.

### 3.2 Git Code AI

Responsibilities:
- Independently implemented tokenizer.
- Independently designed model architecture.
- Training from randomly initialized weights.
- Model checkpoint creation and loading.
- Text generation and inference.
- Coding-focused evaluation.
- Optimization and deployment preparation.

External models may be used temporarily during development through a provider-neutral interface. Their weights and identities must never be presented as the original Git Code model.

### 3.3 Git Code App

The Android-first application will provide:
- AI chat interface.
- Repository and project explorer.
- Code viewer and editor.
- File management.
- Terminal integration.
- Code generation and explanation.
- Debugging and testing workflows.
- Task planning and progress display.
- Diff review.
- Approval and rejection controls.
- Model-provider configuration.

### 3.4 Git Code Agent

Responsibilities:
- Interpret coding requests.
- Break tasks into structured plans.
- Understand repository structure.
- Retrieve relevant project context.
- Coordinate model interaction.
- Prepare code changes.
- Execute authorized tools.
- Run tests and analyze results.
- Report progress and failures.
- Enforce permission boundaries.

### 3.5 Git Code Evolve

Responsibilities:
- Manage controlled research experiments.
- Evaluate model and agent performance.
- Track configurations and results.
- Compare experiments.
- Produce research reports.
- Propose improvements.
- Preserve reproducibility and experiment history.

Evolve cannot independently modify or deploy production components.

## 4. Architectural Principles

The system must follow these principles:

1. Modularity: Components should be independently developed and maintained.
2. Clear interfaces: Communication contracts must be documented.
3. Provider neutrality: Temporary external models must remain separate from Git Code AI.
4. Security: All external actions must pass through controlled tools.
5. Human authorization: Restricted operations require explicit approval.
6. Reproducibility: Training and experiments must be traceable.
7. Testability: Components must support independent testing.
8. Mobile-first design: The application must prioritize Android usability.
9. Cost discipline: Development must prioritize free and open-source infrastructure.
10. Separation of concerns: UI, agent logic, model inference, and research must not be unnecessarily coupled.

## 5. Functional Requirements

### 5.1 AI Model Requirements

- FR-AI-01: Support text tokenization and detokenization.
- FR-AI-02: Implement an independently designed model architecture.
- FR-AI-03: Support training from randomly initialized weights.
- FR-AI-04: Support checkpoint saving and loading.
- FR-AI-05: Provide inference through a defined model interface.
- FR-AI-06: Support coding-focused evaluation.
- FR-AI-07: Track model configurations and versions.

### 5.2 Android Application Requirements

- FR-APP-01: Provide an AI chat interface.
- FR-APP-02: Allow users to open and browse project files.
- FR-APP-03: Provide code viewing and editing.
- FR-APP-04: Display proposed changes as diffs.
- FR-APP-05: Allow users to approve or reject proposed actions.
- FR-APP-06: Display task progress and execution results.
- FR-APP-07: Support project and repository management.
- FR-APP-08: Provide a mobile-friendly development experience.

### 5.3 Agent Requirements

- FR-AG-01: Accept and interpret coding tasks.
- FR-AG-02: Create structured task plans.
- FR-AG-03: Inspect repository files and structure.
- FR-AG-04: Retrieve relevant code context.
- FR-AG-05: Propose code modifications.
- FR-AG-06: Execute permitted tools.
- FR-AG-07: Run available tests.
- FR-AG-08: Report task status and execution results.
- FR-AG-09: Request approval before restricted operations.

### 5.4 Evolve Requirements

- FR-EV-01: Manage controlled research experiments.
- FR-EV-02: Record experiment configurations.
- FR-EV-03: Evaluate model and agent performance.
- FR-EV-04: Compare experiment results.
- FR-EV-05: Generate improvement proposals.
- FR-EV-06: Preserve experiment history.
- FR-EV-07: Prevent unapproved production changes.

## 6. Non-Functional Requirements

- NFR-01: Architecture must be modular and maintainable.
- NFR-02: Components must have documented interfaces.
- NFR-03: User files and credentials must be protected.
- NFR-04: Destructive operations must require authorization.
- NFR-05: Tests must be repeatable and documented.
- NFR-06: Development must prioritize free and open-source tools.
- NFR-07: The application must be optimized for mobile usability.
- NFR-08: External model providers must remain separate from the original model identity.
- NFR-09: Failures must produce clear and actionable error information.
- NFR-10: Resource usage must be considered during development and deployment.

## 7. Component Communication Architecture

### 7.1 App to Agent Engine

The application communicates with the Agent Engine through a defined application interface.

The interface supports:
- Submitting coding requests.
- Displaying plans and progress.
- Presenting proposed changes.
- Collecting approval or rejection.
- Displaying execution results.

### 7.2 Agent Engine to Model

The Agent Engine communicates with AI models through a provider-neutral Model Interface.

It must support:
- Sending prompts and relevant code context.
- Receiving generated responses.
- Selecting configured model providers.
- Recording model identity and configuration.
- Keeping external models separate from Git Code AI.

### 7.3 Agent Engine to Repository Tools

Controlled repository tools support:
- Listing files.
- Reading permitted files.
- Searching project content.
- Preparing file modifications.
- Applying approved changes.
- Running authorized tests and commands.

### 7.4 Evolve Integration

Evolve communicates through controlled experiment and evaluation interfaces.

It may evaluate components and propose improvements, but production changes require independent review and authorization.

## 8. Core Interface Specifications

The following are planned interface operations, not implemented functions.

### 8.1 Model Interface

- `generate()` — generate a model response.
- `tokenize()` — convert text into tokens.
- `detokenize()` — convert tokens into text.
- `load_model()` — load a model checkpoint.
- `get_model_info()` — return model configuration and identity.

### 8.2 Agent Interface

- `submit_task()` — accept a user task.
- `create_plan()` — generate an execution plan.
- `inspect_project()` — examine repository structure.
- `propose_changes()` — prepare proposed modifications.
- `execute_action()` — execute an authorized action.
- `run_tests()` — run relevant tests.
- `get_task_status()` — return task progress.

### 8.3 Repository Interface

- `list_files()` — list permitted project files.
- `read_file()` — read file contents.
- `search_files()` — search repository content.
- `create_file()` — create a file.
- `modify_file()` — propose or apply an approved modification.
- `delete_file()` — delete a file only with required authorization.

### 8.4 Evolve Interface

- `create_experiment()` — register an experiment.
- `run_evaluation()` — evaluate a model or agent.
- `compare_results()` — compare experiment outcomes.
- `save_report()` — record experiment findings.
- `propose_improvement()` — submit an improvement proposal.

### 8.5 Interface Rules

- Inputs and outputs must be documented.
- Errors must use structured and understandable formats.
- Components must not depend on undocumented behavior.
- File operations must respect permission boundaries.
- Breaking interface changes must be versioned.
- Interfaces must be tested before integration.

## 9. Security and Permission Architecture

### 9.1 Security Principles

- Apply least-privilege access.
- Protect user files from unauthorized modifications.
- Never expose credentials in source code or logs.
- Validate tool inputs before execution.
- Separate model-generated suggestions from authorized actions.
- Record important operations for auditing.

### 9.2 Permission Levels

**Level 0 — Read Only**
- List permitted project files.
- Read permitted files.
- Search repository content.
- Inspect project configuration.

**Level 1 — Proposed Changes**
- Generate code.
- Prepare file modifications.
- Display diffs.
- Suggest commands without executing them.

**Level 2 — User-Approved Changes**
- Create files.
- Modify existing files.
- Execute approved development commands.
- Run tests and builds.

**Level 3 — Restricted Operations**
- Delete important project data.
- Change security settings.
- Perform destructive system operations.
- Deploy or publish production releases.

Level 3 operations require explicit authorization and additional safeguards.

### 9.3 Execution Safety

- Validate commands before execution.
- Block dangerous operations or require additional confirmation.
- Never silently execute destructive operations.
- Support rollback where practical.
- Record execution results.
- Make approval specific to the proposed action.

### 9.4 Model Security Boundary

The AI model does not receive unrestricted operating-system access.

Filesystem access, terminal execution, network operations, and external actions must pass through controlled Agent Engine tools.

### 9.5 Credential Protection

- Keep credentials outside source code.
- Never commit secrets to Git.
- Avoid printing credentials in terminal output.
- Use environment-based configuration or appropriate secure storage.
- Do not expose credentials to model prompts.
- Revoke exposed credentials immediately.

## 10. Data Flow Architecture

### 10.1 User Coding Request Flow

1. User submits a coding request through the Android App.
2. App validates the request and submits it to the Agent Engine.
3. Agent Engine creates a task and determines required context.
4. Repository Interface retrieves permitted project information.
5. Agent Engine prepares model input.
6. Model Interface sends input to the configured AI model.
7. Model returns a response.
8. Agent Engine prepares an action proposal.
9. App displays the proposal and code differences.
10. User approves or rejects the proposed operation.
11. Agent Engine executes authorized operations.
12. Relevant tests run where applicable.
13. Results are returned to the App.

### 10.2 Model Training Data Flow

1. Collect permitted source datasets.
2. Record dataset origins and licensing information.
3. Validate and clean the data.
4. Prepare and tokenize training samples.
5. Create reproducible dataset manifests.
6. Train the original model from randomly initialized weights.
7. Save checkpoints and training metadata.
8. Evaluate model performance.
9. Record evaluation results.

### 10.3 Evolve Data Flow

1. Register a research experiment.
2. Define its configuration.
3. Select the model or agent version under evaluation.
4. Execute controlled evaluations.
5. Collect performance measurements.
6. Compare results with previous experiments.
7. Generate a research report.
8. Submit improvement proposals for review.

### 10.4 Data Integrity

- Track dataset versions and transformations.
- Preserve original dataset records where permitted.
- Record model checkpoint identifiers.
- Keep experiment configurations reproducible.
- Protect production data against unauthorized changes.
- Separate temporary data from persistent project data.

## 11. High-Level Execution Workflow

The overall coding workflow is:

1. User describes a development task.
2. Agent interprets the request.
3. Agent creates a task plan.
4. Repository context is collected.
5. Model generates an analysis or proposed solution.
6. Agent prepares proposed changes.
7. User reviews the changes.
8. Required permissions and approvals are obtained.
9. Authorized operations are executed.
10. Tests are performed.
11. Results and failures are reported.
12. User decides the next action.

## 12. Architectural Decisions and Open Questions

The following decisions require technical evaluation during implementation:

- Final Android application framework.
- Final model architecture and model size.
- Training framework and free compute strategy.
- Model inference and deployment environment.
- Agent tool execution architecture.
- Local versus remote execution boundaries.
- App-to-agent communication protocol.
- Secure credential storage implementation.
- Model checkpoint and dataset formats.
- Evolve experiment orchestration implementation.

No untested technology choice should be treated as a completed implementation decision.

## 13. Implementation Boundaries

This phase defines the intended system architecture.

It does not claim that the following have already been implemented:
- Original model architecture or weights.
- Android application functionality.
- Agent orchestration or repository tools.
- Production security enforcement.
- Model training infrastructure.
- Evolve experiment engine.
- Production deployment.

Each component must be implemented and validated in its assigned development phase.

## 14. Phase 01 Completion Criteria

Phase 01 can be considered complete when:

- [ ] Product vision and system scope are documented.
- [ ] All four major components have defined responsibilities.
- [ ] Functional requirements are documented.
- [ ] Non-functional requirements are documented.
- [ ] Component communication architecture is documented.
- [ ] Core interface specifications are documented.
- [ ] Security and permission architecture is documented.
- [ ] Main data flows are documented.
- [ ] Architectural decisions and unresolved questions are recorded.
- [ ] The document has been reviewed and committed to Git.

## 15. Phase Status

**Current status:** Architecture specification drafted.

**Implementation status:** Not yet implemented.

**Next stage:** Review and finalize the complete Phase 01 specification before beginning Phase 02.

