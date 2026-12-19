Git Code — Project Structure

1. Purpose

Define the planned repository organization for the Git Code project.

This is a proposed structure. Directories will be created when their corresponding implementation phases begin.

2. Planned Repository Layout

GIT-CODE/
│
├── README.md
├── LICENSE
├── .gitignore
│
├── docs/
│   ├── PHASE_00_Foundation_and_Governance.md
│   ├── PROJECT_DECISIONS.md
│   ├── PROJECT_RISK_REGISTER.md
│   └── PROJECT_STRUCTURE.md
│
├── app/
│   ├── android/
│   ├── core/
│   ├── ui/
│   └── integration/
│
├── model/
│   ├── tokenizer/
│   ├── architecture/
│   ├── training/
│   ├── evaluation/
│   └── checkpoints/
│
├── agent/
│   ├── engine/
│   ├── tools/
│   ├── repository/
│   ├── memory/
│   └── security/
│
├── evolve/
│   ├── experiments/
│   ├── evaluation/
│   └── reports/
│
├── datasets/
│   ├── raw/
│   ├── processed/
│   └── manifests/
│
├── tests/
│   ├── model/
│   ├── app/
│   └── agent/
│
├── scripts/
│
└── reports/

3. Directory Responsibilities

app/

Contains the Android application and its shared application components.

model/

Contains the original AI model implementation, tokenizer, training pipeline, evaluation and checkpoints.

agent/

Contains coding-agent logic, tools, repository understanding, memory and security controls.

evolve/

Contains controlled self-improvement research and experiments.

datasets/

Contains dataset organization and manifests. Large datasets may be stored separately.

tests/

Contains automated and manual verification tests.

scripts/

Contains development, setup and maintenance scripts.

reports/

Contains project reports and development summaries.

docs/

Contains project specifications, decisions, phase documentation and technical records.

4. Directory Ownership and Accountability

Every directory has a designated technical owner responsible for its architecture, implementation quality, documentation, testing, and maintenance.

4.1 Ownership Table

Directory| Responsible Owner| Main Responsibility
"/" (Project Root)| Project Governance| Overall repository organization and project-wide configuration
"docs/"| Documentation and Governance| Technical documentation, decisions, specifications and phase records
"app/"| Android Application Engineering| Android application architecture and application functionality
"app/android/"| Android Engineering| Android platform implementation
"app/core/"| Application Architecture| Shared application logic and core services
"app/ui/"| UI Engineering| Screens, components and user interactions
"app/integration/"| Integration Engineering| Communication between the application and AI services
"model/"| AI Model Engineering| Original AI model implementation and training
"model/tokenizer/"| Tokenizer Engineering| Tokenizer implementation and vocabulary management
"model/architecture/"| Model Architecture Engineering| Neural network architecture and model implementation
"model/training/"| Model Training Engineering| Training pipelines, configurations and optimization
"model/evaluation/"| Model Evaluation Engineering| Model benchmarks, validation and capability evaluation
"model/checkpoints/"| Model Operations| Model checkpoint organization and recovery
"agent/"| AI Agent Engineering| Coding-agent architecture and orchestration
"agent/engine/"| Agent Runtime Engineering| Agent execution loop and task management
"agent/tools/"| Tool Integration Engineering| Tool definitions and controlled tool execution
"agent/repository/"| Repository Intelligence Engineering| Repository indexing, navigation and code understanding
"agent/memory/"| Context and Memory Engineering| Context management and retrieval
"agent/security/"| Security Engineering| Permissions, sandboxing and execution safeguards
"evolve/"| AI Research Engineering| Controlled model and agent improvement experiments
"evolve/experiments/"| Experiment Engineering| Experiment definitions and execution
"evolve/evaluation/"| Research Evaluation| Experiment evaluation and comparisons
"evolve/reports/"| Research Documentation| Research findings and experiment reports
"datasets/"| Data Engineering| Dataset acquisition, processing, validation and manifests
"datasets/raw/"| Data Acquisition| Original dataset organization
"datasets/processed/"| Data Processing| Cleaned and transformed datasets
"datasets/manifests/"| Data Governance| Dataset metadata, provenance and licensing records
"tests/"| Quality Assurance| Cross-project testing strategy and test organization
"tests/model/"| Model Testing| Model correctness and training tests
"tests/app/"| Application Testing| Application functionality and UI tests
"tests/agent/"| Agent Testing| Agent behavior, tool execution and security tests
"scripts/"| Developer Infrastructure| Setup, automation and maintenance scripts
"reports/"| Project Reporting| Project-wide progress, validation and completion reports

4.2 Ownership Rules

1. Each directory must have one primary accountable technical owner.
2. Other engineering roles may contribute, but the primary owner remains accountable.
3. Changes affecting multiple directories require coordination between their owners.
4. Security-related changes require review by the Security Engineering owner.
5. Model training changes must be reviewed against reproducibility and evaluation requirements.
6. No owner may bypass project-wide security and approval policies.
7. Ownership changes must be recorded in "PROJECT_DECISIONS.md".
8. A directory owner is responsible for maintaining relevant documentation and tests.

4.3 Current Ownership Assignment

During the initial development period:

- Project Owner: User — final project decisions and approval.
- AI Engineering: AI model design and implementation responsibilities.
- Android Engineering: Application development responsibilities.
- Agent Engineering: Coding-agent implementation responsibilities.
- Security Engineering: Security architecture and safeguards.
- Quality Assurance: Testing and verification.
- Documentation and Governance: Project records and phase documentation.

These are functional responsibilities, not claims that separate engineering teams or employees currently exist.

4.4 Accountability Principle

The project owner retains final authority over scope, budget, security policy and phase completion.

Technical ownership does not grant permission to make destructive changes or bypass approval requirements.

5. Implementation Status

Status: Ownership model defined; actual implementation remains pending.

Document version: 1.1
Project: Git Code

4. Organization Rules

1. Keep model, application and agent components modular.
2. Do not place secrets or API keys in version control.
3. Do not commit large datasets or model checkpoints without reviewing repository limits.
4. Keep generated files separate from source files.
5. Document major architectural changes.
6. Update this document when the approved repository structure changes.

5. Implementation Status

Status: Planned structure.

The directories and components are not considered implemented merely because they appear in this document.

Document version: 1.0
Project: Git Code


Save the file and reply **Done**.

Next we'll establish the development workflow and version-control rules. 🚀