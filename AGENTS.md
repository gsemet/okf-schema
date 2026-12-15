# AGENTS.md

**okf-schema**: A CLI tool and Python library for working with OKF (Open Knowledge Format) bundles — validating frontmatter metadata against JSONSchema, formatting while preserving comments, and managing bundle structure.

This implementation targets **OKF 0.3** and still reads 0.2 and 0.1 bundles. The OKF 0.3
specification is in `skills/okf-schema/references/okf-v0.3.md`, and the guide to move an older bundle
is `skills/okf-schema/references/migrate-to-okf-0.3.md`.

Primary tech stack: Python 3.12+, Click, ruamel.yaml, jsonschema, UV

---

## Priority Hierarchy

When instructions conflict, this order applies (highest wins):

1. **Guidelines** — domain-specific rules registered below
2. **AGENTS.md** (this file) — general project information and pointers
3. **Skills / Prompts** — task-specific workflows; yield to guidelines

---

## Registered Guidelines

Read the applicable guideline before changing its scope:

| Guideline | Applies to |
|-----------|------------|
| [`.github/guidelines/product-maintenance.guidelines.md`](.github/guidelines/product-maintenance.guidelines.md) | Every public behavior change: runtime, human docs, standalone agent skills, scaffold guidance, requirements, examples, tests and packaging |
| [`src/okf_schema/data/requirements/guidelines/requirements.guidelines.md`](src/okf_schema/data/requirements/guidelines/requirements.guidelines.md) | Single maintained requirements workflow: this project follows the same guideline it installs into other projects |
| [`requirements/guidelines/project.guidelines.md`](requirements/guidelines/project.guidelines.md) | This repository's additions to it (paths, scopes, checks): requirement documents, `okfreq`, traceability, generated artifacts. `requirements/guidelines/requirements.guidelines.md` is the installed copy; do not edit |
| [`.github/guidelines/git-commit-message.guidelines.md`](.github/guidelines/git-commit-message.guidelines.md) | Every Git commit message |
| [`.github/guidelines/release-process.guidelines.md`](.github/guidelines/release-process.guidelines.md) | Version pull requests: the release notes file, its format and the same notes in the pull request description |
| [`.github/guidelines/python-unittest.guidelines.md`](.github/guidelines/python-unittest.guidelines.md) | Python unit tests and their fixtures |
| [`.github/guidelines/python-module-documentation.guidelines.md`](.github/guidelines/python-module-documentation.guidelines.md) | Python Docstring and typing rules |

---

## Product consistency contract

Read the [product maintenance guideline](.github/guidelines/product-maintenance.guidelines.md)
for every feature or behavior fix, including changes limited to packaged content.

- **Human documentation:** `docs/source/` teaches users purpose, commands, outputs,
  failure handling and limits. `README.md` routes readers to maintained entrypoints.
- **Standalone agent skills:** `skills/` is packaged and installed outside this
  repository. Agents must be able to operate from the installed CLI, their target
  project and bundled references, without this tool's code or documentation site.
  Route detail from each `SKILL.md`; verify every resource is shipped and reachable.
- **Scaffold guidance:** `src/okf_schema/data/` supplies new-project defaults.
  Preserve existing project policy when installing or initializing.
- **Own requirements:** first read the [shipped requirements guideline](src/okf_schema/data/requirements/guidelines/requirements.guidelines.md),
  the only maintained copy of the shared instructions (the installed
  `requirements/guidelines/requirements.guidelines.md` is its `okfreq init --force`
  output, never edited), then this repository's
  [project guideline](requirements/guidelines/project.guidelines.md), which init
  never touches. Project paths, scopes and coverage policy come from `requirements/config.yml`.
  `requirements/` states observable contracts and links real
  source/test evidence. Preserve identities, regenerate owned fields, and exercise
  applicable features rather than maintaining nominal coverage alone. Run
  `okfreq lint requirements` to refresh tier/directory navigation; append meaningful
  authored changes and decisions to `requirements/tiers/log.md`.
- **Concrete examples:** `examples/` demonstrates supported workflows and failures.
  Keep generators, checked-in outputs and executable scenarios synchronized.
- **Verification:** `tests/`, `justfile`, packaging and CI keep these surfaces working.

For every change, review all six surfaces and update affected ones in the same
change. Explain concrete reasons for any unaffected surface in the change summary.
Maintain the [feature/evidence map](docs/source/explanation/project-feature-coverage.md).
Use disposable examples for alternate policies, exemptions and lifecycle operations;
do not invent live approvals or traceability evidence. Run `just preflight` and
review its generated diffs before reporting completion.

---

## Knowledge Base

`okf-schema` bundles an opinionated knowledge base (`okfkb`) with a stratified
model for agent-driven experimental findings traceability.

### Stratified Layers

| Layer | Purpose | Schemas |
|-------|---------|---------|
| Storage | Raw, immutable observations | Finding |
| Testing | Testable ideas and procedures | Hypothesis, Experiment |
| Semantic | Stable understanding | Concept, Structure |
| Governance | Human-agreed standards | Principle |
| Operational | Reproducible workflows | Playbook |
| Planning | Planned deliverables | Outcome |
| Lookup | External sources | Reference |

### Agent Reading Path

```
index.md       ← table of contents
log.md         ← recent changes
findings/ ↓    ← raw evidence, most recent first
hypotheses/ ↓  ← testable ideas
experiments/ ↓ ← planned investigations
concepts/ ↓    ← stable knowledge
structures/ ↓  ← system composition
principles/ ↓  ← team standards
playbooks/ ↓   ← reproducible operations
outcomes/ ↓    ← planned deliverables
```

For the guideline bundled into new knowledge bases, see
`src/okf_schema/data/kb/guidelines/knowledge-base.guidelines.md`.

---

## OKF Specification

This tool is an opinionated implementation of Open Knowledge Format 0.3. Its
current text is at `skills/okf-schema/references/okf-v0.3.md`; the 0.2 and 0.1
references remain available for compatibility and migration context.
The OKF spec defines the structure, metadata, and validation rules for knowledge bundles.

OKF-Schema adds structure and may enforce additional rules beyond the spec.

General rule of thumb:

- Bundles generated by OKF-Schema are valid OKF bundles.
- Other OKF bundles may not be OKF-Schema compliant.

---

## Technology Stack

- **Language**: Python 3.12+
- **CLI Framework**: Click
- **YAML Processing**: ruamel.yaml
- **Validation**: jsonschema
- **Package Manager**: uv
- **Build Tool**: setuptools (via pyproject.toml)
- **Task Runner**: just

---

## Preflight Validation

Before submitting changes, run:

```bash
just preflight
```

This covers: style-check → lint → requirements lint → release notes check → typecheck → test.
All checks must pass before committing.

---

## Quick Navigation

- **[README](./README.md)** — Project overview, quickstart, and Python API
- **[CONTRIBUTING](./CONTRIBUTING.md)** — Developer setup and conventions
- **[pyproject.toml](./pyproject.toml)** — Dependencies, scripts, and metadata
- **[justfile](./justfile)** — All available development commands

---

## Setup & Development

### Install & Run

- **Install dependencies**: `just dev` or `uv sync --all-groups`
- **Run CLI**: `uv run -- okf-schema --help`
- **Build package**: `uv build`

### Development Environment

- **Required Python**: 3.12+ (see `pyproject.toml`)
- **Virtual env**: `.venv/` managed by uv
- **Environment**: No special env vars required

---

## Testing & Quality

### Running Tests

- **Run all tests**: `just test` or `uv run -- pytest`
- **Run tests fast (parallel)**: `just test-fast`
- **Generate coverage**: `pytest --cov=okf_schema`

### Code Standards

- **Formatting**: ruff (`just style` to fix, `just style-check` to verify)
- **Linting**: ruff (`just lint`)
- **Type checking**: ty + mypy (`just typecheck`)

---

## Project Structure

```
okf-schema/
├── src/okf_schema/      # Main package code
│   ├── cli.py           # Click CLI entry point
│   ├── api.py           # Public Python API
│   ├── _internal/       # Internal implementation
│   └── schemas/         # Built-in JSONSchema definitions
├── tests/               # pytest test suite
├── docs/                # Sphinx documentation source
├── justfile             # Task automation
├── pyproject.toml       # Project configuration
└── uv.lock              # Pinned dependency lockfile
```

---

## Before You Commit

1. Run `just preflight` — all checks must pass
2. Ensure tests cover your changes
3. Follow conventional commit messages
4. Update `README.md` or `docs/` if public APIs change
