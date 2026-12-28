# OKF-KB specification

| | |
|---|---|
| **Specification** | OKF-KB: a knowledge base for coding agents, kept as an OKF bundle |
| **Command** | `okfkb` (the same commands are `okf-schema kb`) |
| **Base** | [OKF 0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md) (a copy is in [okf-v0.3.md](../../skills/okf-schema/references/okf-v0.3.md)) and [OKF-schema](okf-schema.md) |
| **Tool version** | 0.23.0 |
| **Companions** | [OKF-schema](okf-schema.md) (the generic rules) and [OKF-REC](okf-rec.md) (the requirements) |

This document says how a knowledge base is organized, which types of document it has, which
fields each type needs, who writes each field and which command checks it. It can be read on
its own: the few generic rules that it needs are repeated in [Rules from OKF-schema](#rules-from-okf-schema),
and the full list of codes is in [OKF-schema](okf-schema.md#findings).

An OKF-KB bundle is a valid OKF 0.3 bundle. A bundle that follows OKF-KB is valid for OKF-schema,
and a valid OKF-schema bundle is not necessarily an OKF-KB bundle.

This file is a repository document. It is not part of the wheel and not part of the installed skills.

## Terms

The words MUST, MUST NOT, SHOULD and MAY are used as in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

- **Knowledge base (KB)**: an OKF bundle with the nine folders and the schemas of this document.
- **Document**: a concept of the KB. It has a `type` that is one of the nine types.
- **Annex**: a Markdown file with no frontmatter or no `type`. It is not a document.
- **Author**: the person or the agent that writes the file by hand.
- **Tool**: `okfkb`, when it writes the part itself.
- **Reviewer**: a person, or an agent that a person asked, who checks the findings and writes the
  lifecycle fields of a finding (`okfkb-distill` is the skill that does it).

## How the examples are checked

Every example is a file that the test suite writes in a KB bundle, with the packaged schemas
in `_schema/`, and gives to `okf-schema kb validate`. This command is strict: any warning fails
it, except `W19` and `W25` to `W28`, which are printed and do not fail. A root `index.md` and an
`index.md` in each folder are added to every example unless the example shows the opposite.

- An example marked `valid` gives no finding.
- An example marked `invalid` gives exactly the codes it names. The prose after it explains each one.
- An example marked `gap` shows a known gap (see [Known gaps](#known-gaps)).

## Rules from OKF-schema

1. A document has frontmatter, with a `type` that names its schema in `_schema/` (`E4` when the
   frontmatter breaks it, `W6` when the type has no schema).
2. A document SHOULD have `generated.at` and `generated.by` (`W3`, `W22`). The author writes them.
3. A Markdown link of the body MUST point to an existing file (`W2`).
4. A list in the frontmatter is written inline: `tags: [a, b]` (`W7`). `okf-schema lint` and
   `okfkb update` do it.
5. A path field (`superseded_by`) that does not resolve gives `W13`. A `superseded_by` that is a
   list, or that is set without `status: deprecated`, gives `W23`.
6. A bundle MUST NOT hold a link that leaves it (see [The bundle boundary](#the-bundle-boundary)).

## Layers and types

The KB has nine types, in seven layers. Each type has one folder, and a document of a type
MUST be in the folder of its type.

| Layer | Type | Folder | Use it for | Nature |
|---|---|---|---|---|
| Storage | `Finding` | `findings/` | A raw observation at a time T | Empirical, immutable |
| Testing | `Hypothesis` | `hypotheses/` | A testable idea to validate | Testable, mutable |
| Testing | `Experiment` | `experiments/` | A reusable test procedure | Template, run once or twice |
| Semantic | `Concept` | `concepts/` | A stable idea: "what is this?" | Explanatory, mutable |
| Semantic | `Structure` | `structures/` | How an object is composed or works | Descriptive, mutable |
| Governance | `Principle` | `principles/` | A standard that humans agreed | Normative, stable |
| Operational | `Playbook` | `playbooks/` | A reproducible workflow | Procedural, mutable |
| Planning | `Outcome` | `outcomes/` | A planned deliverable | Goal-oriented, mutable |
| Lookup | `Reference` | `reference/` | External papers, lookup tables | Lookup, immutable |

`okfkb init PATH` writes the nine folders, the ten schema files (`Base` and one for each type),
a root `index.md` and a `log.md`.

### How to choose the type

1. If you saw something happen, and you can say when: `Finding`. Write it down without
   judgment. Do not use a finding for a stable truth, a procedure or a standard.
2. If you have an idea that a test can prove false: `Hypothesis`.
3. If you describe how to run a test: `Experiment`. It has a `hypothesis` and `steps`.
4. If it explains what something is: `Concept`. If it explains what something is made of: `Structure`.
5. If humans agreed on it as a rule: `Principle`. An agent MUST NOT write a principle that no
   human agreed to.
6. If it is a list of steps to do again and again: `Playbook`.
7. If it is a result that the team plans to deliver: `Outcome`.
8. If it is material that comes from outside the team: `Reference`.

Write only what is not obvious to a coding agent. Link to the code and to other documents
rather than copy them. Keep each file short, with the main point first.

## Fields

### Fields of every document

| Field | Required | Written by | Meaning |
|---|---|---|---|
| `type` | yes | author | One of the nine types, written exactly |
| `title` | yes | author | A non-empty string |
| `description` | yes | author | A non-empty string, one sentence |
| `tags` | no | author | A list of keywords |
| `generated` | no (`W3` if `at` is missing) | author | `{at, by}`: when and by whom the content was written |
| `verified` | no | author or reviewer | A list of `{by, at}` events |
| `status` | no | author | OKF lifecycle: `draft`, `stable` or `deprecated` |
| `stale_after` | no | author | A date or datetime with an offset |
| `kb_status` | by type | author | The KB lifecycle of the type (see below) |
| `derived_from` | no | author | Bundle-relative paths, with no extension, of the documents this one comes from |
| `derives_to` | tool | tool | The reverse of `derived_from`, written by `okfkb update`. Never edit it |
| `links`, `backlinks` | tool | tool | Paths of the documents linked from or to this one. Never edit them |

The schema `Base` requires `type`, `title` and `description`. `timestamp` is the OKF 0.1 field:
it is accepted and gives `W8`.

### Fields of each type

The test suite compares this table with the schemas in `src/okf_schema/data/kb/_schema/`.

| Type | Folder | Required, beyond `type`, `title`, `description` | `kb_status` values | Other fields |
|---|---|---|---|---|
| `Finding` | `findings/` | `confidence`, `context` | `active`, `contradicted`, `superseded` | `contradicts`, `supersedes`, `contradicted_by`, `superseded_by`, `replaced_by` |
| `Hypothesis` | `hypotheses/` | `kb_status` | `proposed`, `under_test`, `confirmed`, `falsified` | `confirmed_by`, `falsified_by` |
| `Experiment` | `experiments/` | `hypothesis`, `steps` | `proposed`, `active`, `retired`, `superseded` | `expected_signals`, `max_runs`, `superseded_by`, `replaced_by` |
| `Concept` | `concepts/` | none | `active`, `deprecated` | `related_concepts`, `prerequisites` |
| `Structure` | `structures/` | none | `active`, `deprecated` | `subject`, `parts`, `related_concepts` |
| `Principle` | `principles/` | none | none | `rationale`, `authority` |
| `Playbook` | `playbooks/` | none | `active`, `deprecated`, `superseded` | `superseded_by`, `replaced_by`, `estimated_duration`, `tools_required` |
| `Outcome` | `outcomes/` | `kb_status` | `planned`, `in_progress`, `done`, `cancelled` | `deliverable`, `execution_playbooks` |
| `Reference` | `reference/` | none | none | `schema_version`, `authoritative_source` |

- `Finding.confidence` is `low`, `medium`, `high` or `confirmed`. `context` is a non-empty string
  that says what the author believed and what was tested.
- `Experiment.steps` is a list of strings with at least one item. `max_runs` is an integer of at least 1.
- `Reference.authoritative_source` is a URI.
- A type that lists no `kb_status` values does not declare the field. A value there is not checked.

One valid example and one invalid example for each type follow. The invalid example breaks one
rule of the schema, and the prose after it says which one. The comment and the line
`derives_to: []` at the end of each frontmatter are what `okfkb update` writes; see
[The derivation graph](#the-derivation-graph).

### Finding

<!-- valid: finding-ok file=findings/cache-cold.md -->
```markdown
---
type: Finding
title: Cache is cold
description: The first call is slow.
confidence: high
context: Measured on three runs of the same build.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold
```

<!-- invalid: finding-bad file=findings/cache-cold.md expect=E4 -->
```markdown
---
type: Finding
title: Cache is cold
description: The first call is slow.
confidence: certain
context: Measured on three runs of the same build.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold
```

`E4`: `confidence` is not one of `low`, `medium`, `high`, `confirmed`. The author corrects the value.

### Hypothesis

<!-- valid: hypothesis-ok file=hypotheses/warm-cache.md -->
```markdown
---
type: Hypothesis
title: Warm cache helps
description: A warm cache makes the second call faster.
kb_status: proposed
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Warm cache helps
```

<!-- invalid: hypothesis-bad file=hypotheses/warm-cache.md expect=E4 -->
```markdown
---
type: Hypothesis
title: Warm cache helps
description: A warm cache makes the second call faster.
kb_status: active
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Warm cache helps
```

`E4`: `kb_status` is not one of `proposed`, `under_test`, `confirmed`, `falsified`. The author corrects the value.

### Experiment

<!-- valid: experiment-ok file=experiments/time-two-calls.md -->
```markdown
---
type: Experiment
title: Time two calls
description: Run the call twice and time both.
hypothesis: hypotheses/warm-cache
steps: [Start the service, Call it twice, Compare the times]
kb_status: proposed
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Time two calls
```

<!-- invalid: experiment-bad file=experiments/time-two-calls.md expect=E4 -->
```markdown
---
type: Experiment
title: Time two calls
description: Run the call twice and time both.
hypothesis: hypotheses/warm-cache
steps: []
kb_status: proposed
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Time two calls
```

`E4`: `steps` has no item. The author corrects the value.

### Concept

<!-- valid: concept-ok file=concepts/cache.md -->
```markdown
---
type: Concept
title: Cache
description: What the cache holds.
kb_status: active
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache
```

<!-- invalid: concept-bad file=concepts/cache.md expect=E4 -->
```markdown
---
type: Concept
title: Cache
description: What the cache holds.
kb_status: draft
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache
```

`E4`: `kb_status` is not one of `active`, `deprecated`. The author corrects the value.

### Structure

<!-- valid: structure-ok file=structures/cache-parts.md -->
```markdown
---
type: Structure
title: Cache parts
description: How the cache is composed.
subject: Cache
parts: [index, store]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache parts
```

<!-- invalid: structure-bad file=structures/cache-parts.md expect=E4 -->
```markdown
---
type: Structure
title: Cache parts
description: How the cache is composed.
subject: Cache
parts: index
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache parts
```

`E4`: `parts` is not a list. The author corrects the value.

### Principle

<!-- valid: principle-ok file=principles/measure-first.md -->
```markdown
---
type: Principle
title: Measure first
description: Measure before you change.
rationale: Changes without a measure cannot be compared.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Measure first
```

<!-- invalid: principle-bad file=principles/measure-first.md expect=E4 -->
```markdown
---
type: Principle
title: Measure first
description: Measure before you change.
rationale: [one, two]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Measure first
```

`E4`: `rationale` is not a string. The author corrects the value.

### Playbook

<!-- valid: playbook-ok file=playbooks/clear-cache.md -->
```markdown
---
type: Playbook
title: Clear the cache
description: Steps to clear the cache.
kb_status: active
estimated_duration: 5 minutes
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Clear the cache
```

<!-- invalid: playbook-bad file=playbooks/clear-cache.md expect=E4 -->
```markdown
---
type: Playbook
title: Clear the cache
description: Steps to clear the cache.
kb_status: retired
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Clear the cache
```

`E4`: `kb_status` is not one of `active`, `deprecated`, `superseded`. The author corrects the value.

### Outcome

<!-- valid: outcome-ok file=outcomes/faster-start.md -->
```markdown
---
type: Outcome
title: Faster start
description: The service starts in under a second.
kb_status: planned
deliverable: A release note.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Faster start
```

<!-- invalid: outcome-bad file=outcomes/faster-start.md expect=E4 -->
```markdown
---
type: Outcome
title: Faster start
description: The service starts in under a second.
deliverable: A release note.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Faster start
```

`E4`: `kb_status` is missing. The author corrects the value.

### Reference

<!-- valid: reference-ok file=reference/cache-rfc.md -->
```markdown
---
type: Reference
title: Cache RFC
description: The external document that defines the cache protocol.
authoritative_source: https://example.com/cache-rfc
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache RFC
```

<!-- invalid: reference-bad file=reference/cache-rfc.md expect=E4 -->
```markdown
---
type: Reference
title: Cache RFC
description: The external document that defines the cache protocol.
authoritative_source: 12
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache RFC
```

`E4`: `authoritative_source` is not a string. The author corrects the value.


A document with no `generated` is checked by the generic rules and not by its type schema: the
schemas do not require `generated`.

<!-- invalid: no-generated file=findings/no-time.md expect=W3 -->
```markdown
---
type: Finding
title: No time
description: A finding with no generated block.
confidence: low
context: Written in a hurry.
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# No time
```

`W3`: add `generated.at`. The packaged guideline lists `generated.at` as required for a finding
and the schema does not: the warning is what makes `okfkb validate` fail on it.

## Status and `kb_status`

Two fields describe the lifecycle, and they have different jobs.

- `status` is the OKF 0.3 field. It is `draft`, `stable` or `deprecated`. A reader that knows
  only OKF reads this one.
- `kb_status` is the KB field. Its values depend on the type (see the table above). The queries
  of `okfkb` (`read --status`, `query status:`) read this one.
- A document with `kb_status: superseded` MUST also have `status: deprecated`. Nothing checks it
  (see [Known gaps](#known-gaps)).
- A document that a newer one replaces has `status: deprecated`, and `superseded_by` when a
  replacement exists.

## Finding immutability

1. The body and the claim of a finding MUST NOT change once written. The author does not reword it
   and does not delete it. The `### Links` section that the tool writes is not part of the body.
2. To correct a finding, the author writes a new finding with `contradicts: [<id>]` or
   `supersedes: [<id>]`.
3. The only edits of an existing finding are the lifecycle fields: `kb_status`
   (`contradicted` or `superseded`), `status: deprecated`, `contradicted_by`, `superseded_by`
   and `replaced_by`. The reviewer appends them.
4. After a change of verified content, `generated.at` is updated. A `verified` event that is older
   than `generated.at` no longer counts, and the trust tier drops until a new check.
5. Converged findings move into a concept, a structure or a principle through the `okfkb-distill`
   skill, with a human decision. A principle is always agreed with a person.

No command checks rule 1 (see [Known gaps](#known-gaps)). A review of the diff does.

## Replacement

A document that a newer one replaces keeps its file.

1. `superseded_by` is **one path**, a string: the main replacement. It is the document that a
   reader who follows a link to the old one should reach, because `okfkb update` rewrites links to
   it. It is written from the bundle root (`/findings/new.md`) or relative to the file.
2. `replaced_by` is a **list** of the other replacements, as identifiers or paths. It is never used to
   rewrite a link.
3. `status: deprecated` is written with them, and `kb_status: superseded` for a type that has it.
4. A list in `superseded_by` gives `W23`. For a `Finding` and an `Experiment`, whose schemas declare a
   string, it also gives `E4`.
5. The new document MAY list the old ones in `supersedes`.
6. A deprecated document with no `superseded_by` is retired: links to it are not rewritten.

Migration of an old list: keep the main replacement in `superseded_by`, move the other items to
`replaced_by`, and add `status: deprecated`.

<!-- invalid: migration-before file=findings/old.md expect=E4,W23 -->
```markdown
---
type: Finding
title: Old
description: A finding with a list in superseded_by.
confidence: low
context: Before the migration.
status: deprecated
kb_status: superseded
superseded_by: [/findings/new.md, /findings/other.md]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Old
```

`E4`: the schema of a finding declares `superseded_by` as a string. `W23`: OKF 0.3 takes a single path.

<!-- valid: migration-after file=findings/old.md -->
```markdown
---
type: Finding
title: Old
description: A finding that two newer findings replace.
confidence: low
context: After the migration.
status: deprecated
kb_status: superseded
superseded_by: /findings/new.md
replaced_by: [/findings/other.md]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Old
```

<!-- valid: migration-after file=findings/new.md -->
```markdown
---
type: Finding
title: New
description: The main replacement of the old finding.
confidence: high
context: Measured again.
supersedes: [findings/old]
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# New
```

<!-- valid: migration-after file=findings/other.md -->
```markdown
---
type: Finding
title: Other
description: The second replacement of the old finding.
confidence: high
context: Measured on another build.
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Other
```

## The derivation graph

1. `derived_from` is a list of canonical paths from the bundle root, with no extension
   (`findings/cache-cold`). The author writes it.
2. `derives_to` is the reverse list. `okfkb update` computes it from the `derived_from` of the other
   documents. The author MUST NOT edit it. It is written under the comment
   `# knowledge graph fields generated automatically — do not edit manually`.
3. `okfkb update` also writes `links`, `backlinks` and a `### Links` section at the end of the body,
   between `<!-- okf:links:start -->` and `<!-- okf:links:end -->`, with one list for
   `Derived from` and one for `Derives to`. The author MUST NOT edit it.
4. `W14` is given when a `derived_from` entry is not an existing path, or when `derives_to` is
   missing or stale. `okfkb validate` only reports it. `okfkb update` fixes it.

<!-- valid: derivation-ok file=findings/a.md -->
```markdown
---
type: Finding
title: A
description: The source finding.
confidence: high
context: Measured.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: [findings/b]
---

# A
```

<!-- valid: derivation-ok file=findings/b.md -->
```markdown
---
type: Finding
title: B
description: A finding that comes from A.
confidence: high
context: Measured after A.
derived_from: [findings/a]
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# B
```

<!-- invalid: derivation-stale file=findings/a.md expect=W14 -->
```markdown
---
type: Finding
title: A
description: The source finding, whose derives_to is stale.
confidence: high
context: Measured.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# A
```

<!-- invalid: derivation-stale file=findings/b.md -->
```markdown
---
type: Finding
title: B
description: A finding that comes from A.
confidence: high
context: Measured after A.
derived_from: [findings/a]
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# B
```

`W14`: `findings/b` declares that it comes from `findings/a`, and `findings/a` does not list it in
`derives_to`. Run `okfkb update PATH`.

## Files that are not documents

A `.md` file with no frontmatter, or with frontmatter and no `type`, is an annex (a `README.md`,
a note for readers). It is not a document of the KB. It gets `W19` and no other check (apart from
`W26`, for a frontmatter line that is not exactly `---`), it is left out of the indexes, the queries
and the graph, and `okfkb update` never writes in it. `okfkb validate` prints `W19` and does not
fail on it, and does the same for `W25` to `W28`. A concept MAY link to an annex.

<!-- invalid: annex file=annexes/notes.md expect=W19 -->
```markdown
# Notes for readers

This file has no frontmatter. It is not a document of the knowledge base.
```

`W19`: nothing to fix if the file is an annex. To make it a document, add frontmatter with a `type`.

## A self-contained bundle

A KB MUST be readable from its own folder. A document MUST NOT depend on a file outside the bundle:
no link to a path outside it, and no link that leaves it (see below). External material goes into a
`Reference` document, or into `sources` with a URL.

<!-- invalid: outside-link file=concepts/leaky.md expect=W2 -->
```markdown
---
type: Concept
title: Leaky
description: A concept that links to a file outside the bundle.
kb_status: active
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Leaky

See [the report](../../report.md).
```

`W2`: the target is not in the bundle. Copy the content into a `Reference` document, or link to a URL.

## The bundle boundary

A KB bundle MUST NOT hold a link that leaves it (a symbolic link or a Windows junction to a file or
a directory outside the bundle, `_schema/` included). `okfkb update`, `validate`, `search`, `get`,
`read` and `query` refuse such a bundle: they print
`Error: Concept path is outside the bundle: PATH (bundle: BUNDLE). Copy the content into the bundle, or remove the link.`
and exit with 2. Nothing is written and nothing outside the bundle is read. `okfkb init` and
`okfkb new-finding` do not walk the bundle and do not refuse. The rule and its test are the same as
in [OKF-schema](okf-schema.md#the-bundle-boundary).

## A file that cannot be read

A `.md` file that is not UTF-8, or a concept whose frontmatter holds a value that cannot be read,
gives `E1`, as in [OKF-schema](okf-schema.md#bundle-and-documents). `okfkb validate` fails on it
with exit 1. `okfkb update` leaves its bytes, maintains the other files and keeps the exit code of
its pending changes; it counts such an `index.md` as `skipped`. `search`, `read` and `query` print
`E1` and give the results of the other files with exit 0. `get` on that file prints `E1` and no
content, and exits with 1.

## Who may do what

| Action | Agent | Human |
|---|---|---|
| Write a `Finding` (`okfkb new-finding`, `okfkb-record-findings`) | yes | yes |
| Change the body of a finding | no | no |
| Append the lifecycle fields of a finding | with a review | yes |
| Write a `Hypothesis`, an `Experiment`, a `Playbook`, an `Outcome` | yes | yes |
| Promote a hypothesis to a concept or a structure | no, only on a human decision | yes |
| Promote findings to a concept, a structure or a principle (`okfkb-distill`) | with human confirmation | yes |
| Write or change a `Principle` | no | yes |
| Edit `derives_to`, `links`, `backlinks` or the `### Links` section | no | no |

A falsified hypothesis stays in the KB with `kb_status: falsified`.

## Reading a knowledge base

An agent reads from the most stable layer to the evidence.

1. `index.md`: the table of contents. 2. `log.md`: the recent changes. 3. `principles/`,
then `concepts/` and `structures/`: the settled understanding. 4. `playbooks/` and `outcomes/`:
the workflows and the plans. 5. `hypotheses/` and `experiments/`: the tests. 6. `findings/`, most
recent first: the evidence. 7. `reference/`: the external material.

| Command | Use |
|---|---|
| `okfkb init [PATH]` | Write the folders, the schemas, `index.md` and `log.md` |
| `okfkb new-finding [PATH] --title T` | Write a finding: `findings/YYYY.MM.DD-HH.MM-<slug>.md` |
| `okfkb update [PATH]` | Write the indexes, the inline lists, `links`, `backlinks`, `derives_to`, and the `### Links` section. `--check` and `--diff` report these changes and write nothing; `--check` exits 1 when there is one |
| `okfkb validate [PATH]` | Check the KB. Strict: a warning fails it, except `W19` and `W25` to `W28` |
| `okfkb search TEXT [PATH]` | Ranked substring search |
| `okfkb get ID [PATH]` | One document, by id or path |
| `okfkb read TIER [PATH]` | A whole tier |
| `okfkb query EXPR [PATH]` | A filter, or a walk of the links (`->`, `<-`, `^`) |
| `okfkb install-skills [PATH]` | Install the skills and the guideline into a project |

Each date heading of `log.md` is exactly `## YYYY-MM-DD`, newest first, one for each date.

## Where this document and the packaged guideline differ

The packaged guideline `knowledge-base.guidelines.md` is the short version that agents read in a
project. When it and a schema differ, the schema decides what `okfkb validate` accepts.

- The guideline lists `generated.at` as required for a finding. The schema does not require
  `generated`; `W3` does, in the generic validator.
- The guideline says that `kb_status: superseded` goes with `status: deprecated`. The schemas do not
  check it.
- The guideline says that the body of a finding is frozen. No command checks it.

## Conformance checklist

A knowledge base conforms when all of these hold.

- [ ] `okfkb validate PATH` exits 0.
- [ ] `okfkb update PATH --check` reports nothing to change.
- [ ] Each document is in the folder of its type, and has the required fields of its type.
- [ ] No finding body was reworded or deleted.
- [ ] No principle was written without a human agreement.
- [ ] `superseded_by` is one path, and `replaced_by` holds the others.
- [ ] No link leaves the bundle, and no document links to a file outside it.
- [ ] `derives_to`, `links`, `backlinks` and the `### Links` section were written by `okfkb update`.

## Reasons for the main choices

- **Nine types in layers.** The layers separate what was seen (findings) from what is believed
  (concepts) and from what is decided (principles). An agent can dump findings freely, and a
  stable document needs a deliberate promotion.
- **Immutable findings.** A finding is evidence. A correction is a new finding that points to the
  old one, so the history of what was believed stays readable.
- **One main replacement.** A link has one target. `superseded_by` is that target and `replaced_by` is
  the rest, so the links that `okfkb update` rewrites are never ambiguous.
- **`derives_to` is computed.** Two authored copies of one edge drift apart. One authored side and one
  computed side cannot.
- **`okfkb validate` is strict.** A knowledge base is read by agents that cannot ask. A warning that
  stays is a doubt that stays. `W19` is an exception, because an annex is not a mistake. `W25` to
  `W28` (a bundle that does not follow OKF 0.3) are the others: they are reported, and a knowledge
  base that passes today does not start to fail because of them.

## Known gaps

Each entry is a rule that nothing checks, or a difference with the guideline, at the tool version of
the header. The test suite checks that each gap is still real. The gaps of
[OKF-schema](okf-schema.md#known-gaps) apply to a KB bundle too.

1. **The body of a finding is not protected.** Rewording a finding gives no finding.

<!-- gap: finding-immutability-unchecked file=findings/cache-cold.md -->
```markdown
---
type: Finding
title: Cache is cold
description: The first call is slow.
confidence: high
context: Measured on three runs of the same build.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold

The first call takes two seconds.
```

2. **`kb_status: superseded` without `status: deprecated` is accepted.** The guideline asks for both.

<!-- gap: superseded-status-unchecked file=findings/old.md -->
```markdown
---
type: Finding
title: Old
description: A finding marked superseded and not deprecated.
confidence: low
context: Nothing checks the pair.
kb_status: superseded
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Old
```

3. **`replaced_by` is declared by three types only.** `Finding`, `Experiment` and `Playbook` declare
   `superseded_by` and `replaced_by`. A `Concept`, a `Structure`, a `Principle`, a `Hypothesis`, an
   `Outcome` or a `Reference` may carry them, and their values are not checked.

<!-- gap: replaced-by-undeclared file=concepts/old.md -->
```markdown
---
type: Concept
title: Old
description: A concept whose replaced_by has the wrong type.
kb_status: deprecated
status: deprecated
replaced_by: 5
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Old
```
