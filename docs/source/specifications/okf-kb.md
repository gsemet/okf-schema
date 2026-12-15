# OKF-KB

OKF-KB is a knowledge base kept as an OKF bundle, with nine document types. The command is `okfkb`
(also `okf-schema kb`).

## Why it exists

A team that works with coding agents learns things all the time: a measurement, a guess, a
decision, a procedure that worked. Notes pile up in one flat folder, and soon nobody can tell
an observation from an opinion. An old guess gets reworded into a fact. A measurement is edited
when the next one disagrees, and the first result is gone. An agent that reads the folder has no way
to know which page to trust.

OKF-KB gives each kind of knowledge its own type, folder and rules. Observations are written once
and never edited. Ideas, tests and settled knowledge sit in separate places. Every
document can say what it comes from, so you can follow a belief back to the evidence.

## What it looks like

```text
kb/
├── index.md          # table of contents
├── log.md            # recent changes, one heading per day
├── _schema/          # one schema per type, written by okfkb init
├── findings/         # what was observed, at a given time
├── hypotheses/       # ideas that a test can prove false
├── experiments/      # how to run such a test
├── concepts/         # what something is
├── structures/       # what something is made of
├── principles/       # rules the team agreed on
├── playbooks/        # steps to repeat
├── outcomes/         # what the team plans to deliver
└── reference/        # material from outside the team
```

The nine folders form seven layers: storage, testing, semantic, governance, operational, planning
and lookup. Create the whole tree with `okfkb init kb`.

The complete rules are in the
[OKF-KB specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-kb.md). It
can be read without the OKF text. The examples below are run by the test suite.

## Write down what you saw

A finding is a raw observation, with the time it was made. `okfkb new-finding kb --title "Cache is cold"`
creates the file `findings/YYYY.MM.DD-HH.MM-cache-is-cold.md`. You fill it in:

<!-- valid: finding-ok file=findings/cache-cold.md -->

```markdown
---
type: Finding
title: Cache is cold
description: The first call after a restart takes 900 ms.
confidence: medium
context: Measured on three runs of the same build.
generated: {at: "2026-07-01T09:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold

The first call after a restart takes 900 ms.
```

`confidence` and `context` are required. `confidence` is `low`, `medium`, `high` or `confirmed`, and
`context` says what you believed and what you tested. Write `certain` instead and `okfkb validate` reports
`E4`:

<!-- invalid: finding-bad-confidence file=findings/cache-cold.md expect=E4 -->

```markdown
---
type: Finding
title: Cache is cold
description: The first call after a restart takes 900 ms.
confidence: certain
context: Measured on three runs of the same build.
generated: {at: "2026-07-01T09:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold

The first call after a restart takes 900 ms.
```

The line `derives_to: []` and the comment above it are written by `okfkb update`. Leave them alone.

## Choose the type

| If you... | Write a |
|---|---|
| saw something happen and can say when | `Finding` |
| have an idea a test can prove false | `Hypothesis` |
| describe how to run such a test | `Experiment` |
| explain what something is, or what it is made of | `Concept` or `Structure` |
| record a rule people agreed on | `Principle` |
| list steps to repeat | `Playbook` |
| plan a deliverable | `Outcome` |
| keep material from outside the team | `Reference` |

A `Principle` needs a person's agreement. An agent does not write one alone, and does not turn a
hypothesis into a concept without a human decision.

## Correct a finding without rewriting it

The claim and the body of a finding never change. If a later measurement disagrees, you write a new
finding that points to the old one with `contradicts`. The old finding only gets lifecycle fields
added: `kb_status: contradicted` and `contradicted_by`.

<!-- valid: contradiction file=findings/cache-cold.md -->

```markdown
---
type: Finding
title: Cache is cold
description: The first call after a restart takes 900 ms.
confidence: medium
context: Measured on three runs of the same build.
kb_status: contradicted
contradicted_by: [findings/cache-warm]
generated: {at: "2026-07-01T09:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is cold

The first call after a restart takes 900 ms.
```

<!-- valid: contradiction file=findings/cache-warm.md -->

```markdown
---
type: Finding
title: Cache is warm after restart
description: The first call after a restart takes 40 ms once the cache file is reloaded.
confidence: high
context: Measured on ten runs, with the cache file kept between restarts.
contradicts: [findings/cache-cold]
generated: {at: "2026-07-03T09:00:00Z", by: "human:ann"}
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
---

# Cache is warm after restart

The first call after a restart takes 40 ms once the cache file is reloaded.
```

Nothing is deleted. Both observations stay, and a reader can see which one came later and disagrees.

## Replace a document

When a newer document takes the place of an old one, the old one keeps its file and gets
`status: deprecated`. `superseded_by` holds one path, the main replacement. If several documents
replace it, `replaced_by` lists the others:

<!-- valid: replacement file=findings/old.md -->

```markdown
---
type: Finding
title: Old
description: A finding that two newer findings replace.
confidence: low
context: Before the new measurements.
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

<!-- valid: replacement file=findings/new.md -->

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

<!-- valid: replacement file=findings/other.md -->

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

If you still have `superseded_by` as a list, keep the main replacement there, move the rest to
`replaced_by`, and add `status: deprecated`. The old list form gives `E4` on a finding and the warning `W23`.

## Follow a belief back to its evidence

`derived_from` lists the documents a document comes from, as paths from the bundle root without the
extension. `derives_to` is the reverse list, and `okfkb update` writes it for you:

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

`B` says it comes from `A`, but `A` does not list `B` in `derives_to`, so `okfkb validate` reports
`W14`. Run `okfkb update kb` and the lists, the links and the `### Links` section are written for you.

## Read a knowledge base

An agent reads from the most stable layer down to the evidence: `index.md`, `log.md`, then principles,
concepts and structures, then playbooks and outcomes, then hypotheses and experiments, and last the
findings, most recent first. The commands you use most:

| Command | What it does |
|---|---|
| `okfkb init kb` | Create the folders, the schemas, `index.md` and `log.md` |
| `okfkb new-finding kb --title T` | Create a finding |
| `okfkb update kb` | Write the indexes, the generated lists and the links |
| `okfkb validate kb` | Check the whole knowledge base |
| `okfkb search TEXT kb` | Search by text |
| `okfkb query EXPR kb` | Filter documents, or walk the links |

Like every bundle, a knowledge base holds no link that leaves it. A symbolic link to a file or a folder
outside it makes the commands that walk the bundle stop with exit code 2.

## Where to go next

- The [OKF-KB specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-kb.md)
  for every field, type and rule.
- The [first finding tutorial](../tutorials/okfkb-first-finding.md) and the
  [knowledge base workflow](../tutorials/okfkb-workflow.md).
- The [knowledge base commands](../reference/kb-commands.md).
- [OKF-schema](okf-schema.md), the generic rules this page relies on.
