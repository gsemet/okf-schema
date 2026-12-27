# Set Up an OKF-KB (Knowledge Base)

Quick reference for initializing and using an OKF-KB.

Start with the self-contained [OKFKB tutorial](../tutorials/okfkb-workflow.md)
for the concepts, illustrations and a worked investigation. Use this page to
look up fields and commands, the [design rationale](../explanation/okfkb-choices.md)
for trade-offs, and the [agent-maintenance guide](maintain-okfkb-with-skills.md)
for ongoing workflows.

## Quick setup

### 1. Initialize

```bash
mkdir my-kb
cd my-kb
okfkb init
```

Creates: `index.md`, `log.md`, and tier folders (`findings/`, `concepts/`, `principles/`, etc.).

### 2. Record a Finding

```bash
okfkb new-finding . --title "What was observed"
```

Creates `findings/YYYY.MM.DD-HH.MM-<slug>.md` with template frontmatter.
Agent edits, then:

```bash
okfkb update .
```

### 3. Index

```bash
okf-schema index --path .
```

Regenerates `index.md` files. Run `okfkb update .` to regenerate indexes and
also lint frontmatter, including links, backlinks, and computed `derives_to`.
Authored `derived_from` and `log.md` remain unchanged.

### 4. Validate

```bash
okfkb validate .
```

Strictly checks required fields, timestamps, schema values, and link validity.

## Declare navigable evidence links

New KB schemas use generic `okf-schema` annotations so a parser or editor can
recognize a list of files rather than guess from string values. `Base.schema.yaml`
provides these annotations to Findings, Concepts, and every other KB type:

```yaml
properties:
  derived_from:
    type: array
    items:
      type: string
      x-okf-link: {resolution: bundle-relative-stem, syntax: plain}
  derives_to:
    type: array
    items:
      type: string
      x-okf-link: {resolution: bundle-relative-stem, syntax: plain}
  links:
    type: array
    items:
      type: string
      x-okf-link: {resolution: bundle-relative, syntax: plain}
  backlinks:
    type: array
    items:
      type: string
      x-okf-link: {resolution: bundle-relative, syntax: plain}
```

For example, a Concept at `knowledge/concepts/cache-policy.md` records its
evidence using extensionless bundle paths:

```yaml
derived_from:
  - findings/2026.10.05-cache-observation
links:
  - structures/cache.md
```

The consumer resolves the evidence to
`knowledge/findings/2026.10.05-cache-observation.md` and the related structure
to `knowledge/structures/cache.md`. After `okfkb update knowledge`, the Finding
can contain the generated reciprocal edge:

```yaml
derives_to:
  - concepts/cache-policy
```

The reverse link resolves to `knowledge/concepts/cache-policy.md`. Author
`derived_from`; keep `derives_to` generated. The annotations describe file
navigation, not whether evidence justifies a Concept or promotion.

```bash
okfkb validate knowledge --check-links
okf-schema validate --path knowledge --strict --check-links
```

Both commands use the base API checker. The KB command always runs in strict
mode: it treats warnings, including skipped `W15` checks, as failures, except
`W19` and `W25` to `W28`. File-target checking remains opt-in. Existing KB schemas and files are
not migrated; local schemas remain authoritative. Use the
[general contract](write-custom-schema.md) for custom links such as a
project-relative evidence attachment.

## Add the Agent Workflows

Deploy the project-local capture and interactive consolidation skills:

```bash
okfkb install-skills --local-agents
```

This installs the complete four-skill family into `.agents/skills/`. Use
`--local-copilot` for `.github/skills/`; an explicit destination names the
skills directory itself. Two of the workflows are:

- **`okfkb`** teaches the lifecycle, chooses the right knowledge type, routes
  empirical discoveries to `okfkb-record-findings`, and navigates from stable tiers to
  raw evidence.
- **`okfkb-gardening`** performs an explicitly invoked, autonomous maintenance
  pass. It repairs graph mechanics, reconciles Finding lifecycles, consolidates
  stable knowledge, refreshes operational/planning layers, and runs checks
  discovered from the project's `AGENTS.md`.

Gardening may update every KB layer except Principles. It reports Principle
candidates with rationale and evidence; a human must explicitly agree before a
Principle is created or changed.

## Navigating the KB

Four commands expose the KB as agent-native **navigation tools** — pull the right granularity
instead of loading whole folders:

```bash
# Coarse ranked search across titles, context, tags, body
okfkb search "pll lock time" --tier findings

# Exact fetch of a single node
okfkb get findings/2026.07.03-14.20-pll-temp-drift.md

# Read a whole stable tier (top-down entry point)
okfkb read concepts --status active

# Structured query: filter DSL (flat frontmatter)
okfkb query "type:finding confidence:>=high tag:pll status:active"

# Structured query: arrow traversal over links and computed derivations
#   -> follows links, <- follows backlinks, ^ follows derives_to
okfkb query "finding[tag=pll,confidence=high] ^ concept ^ principle"
```

**When to use which:** `read` a stable tier for the big picture, `query`/`search` to locate
relevant nodes by criteria, then `get` a specific node for evidence-level detail. See the
[KB Commands Reference](../reference/kb-commands.md) for the full `query` grammar.

## Schema Reference

### Findings: `findings/YYYY.MM.DD-HH.MM-<slug>.md`

Historical observations recorded by humans or agents. The body/claim is preserved by maintenance policy.

```yaml
type: Finding
title: What was observed?
confidence: low | medium | high | confirmed
context: System state, configuration, environment
generated:
  at: 2026-07-04T14:30:00Z
  by: human:alice
tags: [domain, tags]
links: [findings/..., concepts/...]
backlinks: []  # Auto-computed
kb_status: active | contradicted | superseded
contradicted_by: [findings/...]
status: deprecated                     # written together with kb_status: superseded
superseded_by: /findings/<new-name>.md # ONE path (OKF 0.3), the main replacement
replaced_by: [findings/<other-name>]   # the other replacements, when there are several
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
```

### Concepts: `concepts/<name>.md`

Stable understanding promoted from converged findings.

```yaml
type: Concept
title: Stable understanding
description: Concise explanation of the stable idea
derived_from: [findings/<extensionless-name>, findings/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
links: [concepts/..., principles/...]
backlinks: []
kb_status: active | deprecated
```

### Hypotheses: `hypotheses/<name>.md`

Testable propositions.

```yaml
type: Hypothesis
title: Proposition to test
description: Testable explanation of observations
derived_from: [findings/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
links: []
kb_status: proposed | under_test | confirmed | falsified
```

### Experiments: `experiments/<name>.md`

Planned investigations.

```yaml
type: Experiment
title: What are we testing?
description: Reusable procedure for testing the hypothesis
hypothesis: hypotheses/...
steps: [Prepare the target, Run the measurement, Capture the signals]
expected_signals: [Signal expected if true, Signal expected if false]
kb_status: proposed | active | retired | superseded
superseded_by: /experiments/<new-name>.md   # one path, with status: deprecated
replaced_by: [experiments/<other-name>]     # the others, when there are several
derived_from: [hypotheses/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
```

### Principles: `principles/<name>.md`

Team-agreed standards (rarely created, high stakes).

```yaml
type: Principle
title: Standard or policy we agree on
description: Human-agreed normative rule
rationale: Why this rule exists
authority: team
derived_from: [findings/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
```

### Structures: `structures/<name>.md`

System composition patterns.

```yaml
type: Structure
title: System composition or pattern
description: How the subject is composed or works
derived_from: [findings/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
links: [concepts/...]
kb_status: active | deprecated
```

### Outcomes: `outcomes/<name>.md`

Planned deliverables.

```yaml
type: Outcome
title: Project or deliverable
description: Planned result derived from stable knowledge
kb_status: planned | in_progress | done | cancelled
deliverable: Concrete artifact or result
derived_from: [concepts/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
```

### Reference: `reference/<name>.md`

External sources.

```yaml
type: Reference
title: Paper/link title
description: What this source contributes
authoritative_source: https://example.com/specification
schema_version: v2.1
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
links: [concepts/..., findings/...]
```

### Playbooks: `playbooks/<name>.md`

Operational how-to notes.

```yaml
type: Playbook
title: How to do X
description: Reproducible workflow that produces a result
kb_status: active | deprecated | superseded
superseded_by: /playbooks/<new-name>.md     # one path, with status: deprecated
replaced_by: [playbooks/<other-name>]       # the others, when there are several
derived_from: [concepts/<extensionless-name>]
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
links: []
```

### Superseding a document

OKF 0.3 gives `superseded_by` **one path** to the concept that replaces this one,
written with `status: deprecated`. Write `kb_status: superseded` together with
`status: deprecated`. The path is from the bundle root (`/findings/new.md`) or from
the file's own directory. When several documents replace one, `superseded_by` holds
the main one: the replacement a reader who follows a link to the old document should
land on, because `okfkb update` rewrites links to it. The others go in `replaced_by`
(a list of identifiers or paths, the form of `supersedes` and `contradicted_by`; an
OKF-KB extension that is never used to rewrite a link). A `superseded_by` that is a
list gives `W23`, with the title, description and state of each item and the two
fields to paste for each choice. A project that copied older schemas, where
`superseded_by` is declared as a list, gets `E4`: the message names the schema file
and the properties to write there. Run `okfkb init` in an empty folder and copy the
changed `superseded_by` and `replaced_by` properties into the project's schemas,
keeping the project's own edits. Never use `okfkb init --force` for this: it
overwrites `index.md` and `log.md`.

## Linking Your Documents

Author ordinary Markdown body links to connect related documents. For example,
in `concepts/pll-timing.md`:

```markdown
See the [source inspection](../findings/actual-generated-filename.md).
```

After update, generated metadata may look like the following; these are not
arrays to maintain manually:

```yaml
links:
  - findings/2026-07-03-root-cause.md
  - concepts/subsystem-behavior.md
  - principles/timeout-policy.md
```

Run `okfkb update .` to materialise links, backlinks, and reciprocal
`derives_to` fields and regenerate indexes. Author `derived_from`; never edit
the computed section.

## Frontmatter Validation

```bash
okfkb validate .
```

Verifies:
- Required fields present
- Confidence values valid (`low`, `medium`, `high`, `confirmed`)
- `generated.at` timestamps in ISO 8601 format
- All `links:` point to existing files
- `kb_status:` values match the type schema

A `.md` file that is not a concept (no frontmatter, or no `type`: an annex, a
`README.md`) is printed as `W19` and does not fail `okfkb validate`. Neither do
`W25` to `W28`, which report a bundle that does not follow OKF 0.3. Any other
warning still fails it. A bundle that holds a link leaving it (a symbolic link or
junction to the outside) is refused with exit code 2.

## Tips for Success

1. **Findings are immutable** — once created, only update lifecycle fields (`kb_status`, `status: deprecated`, `contradicted_by`, `superseded_by`, `replaced_by`), and update `generated.at` after editing verified content, because the trust tier drops until it is verified again
2. **Link relevant evidence** — the surrounding sentence should explain the relationship
3. **Index after batches** — run `okf-schema index` after each editing session
4. **Use tags for filtering** — tags help agents search by domain
5. **Review `log.md` regularly** — keep it human-readable; summarize weekly changes
6. **Principles are rare** — only for team consensus decisions
7. **Promotion requires judgment** — consider evidence quality, independence,
  scope, counter-evidence, and reuse value rather than relying on a fixed count
8. **Garden after meaningful batches** — explicitly invoke `okfkb-gardening`
  for autonomous consolidation and maintenance
9. **Principles remain human decisions** — gardening proposes; people agree

## Further Reading

- [OKF-KB Design Choices](../explanation/okfkb-choices.md) — Philosophy, tradeoffs, design rationale
- [OKFKB tutorial](../tutorials/okfkb-workflow.md) — Concepts, illustrations and a fictional worked investigation
- [Maintain an OKFKB with agent skills](maintain-okfkb-with-skills.md) — Capture, navigate, consolidate, garden, and validate
- [Bootstrap an Existing KB](../how-to/bootstrap-knowledge-base) — Migrating legacy findings
- [Building a Knowledge Graph](../tutorials/knowledge-graph) — Optional generic link mechanics
- [Lint Before Commit](../how-to/lint-before-commit) — Keeping frontmatter consistent
- [KB Commands Reference](../reference/kb-commands) — Full CLI reference
