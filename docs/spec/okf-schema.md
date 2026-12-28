# OKF-schema specification

| | |
|---|---|
| **Specification** | OKF-schema: the rules that `okf-schema` checks and writes in an OKF bundle |
| **Command** | `okf-schema` |
| **Base** | [OKF 0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md) (a copy is in [okf-v0.3.md](../../skills/okf-schema/references/okf-v0.3.md)) |
| **Tool version** | 0.23.0 |
| **Companions** | [OKF-KB](okf-kb.md) (the knowledge base) and [OKF-REC](okf-rec.md) (the requirements) |

This document says what a bundle must hold to be accepted by `okf-schema`, who writes
each part, which command checks it and which code it gives. It is for a person or an
agent that writes bundles and for a person that writes a tool that reads them. It does
not copy OKF 0.3: it names the OKF section a rule comes from, and says where
`okf-schema` is stricter. It reads the older OKF 0.2 and 0.1 bundles (see
[Declared version](#declared-version)).

This file is a repository document. It is not part of the wheel and not part of the
installed skills.

## Terms

The words MUST, MUST NOT, SHOULD and MAY are used as in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

- **Bundle**: a directory of Markdown files that OKF describes. The **bundle root** is
  the directory that is given to a command.
- **Concept**: a Markdown file that is not reserved and has frontmatter with a `type`.
- **Annex**: a Markdown file that is not reserved and has no frontmatter or no `type`.
  It is not a concept.
- **Reserved file**: `index.md` or `log.md`.
- **Author**: the person or the agent that writes the file by hand.
- **Tool**: `okf-schema`, when it writes the part itself.
- **Finding**: one line of output of the form `[CODE] message`, with a severity
  (error, warning or information) and a code (`E4`, `W3`, `I1`).
- **Link that leaves the bundle**: a file or a directory below the bundle root whose real
  path is outside it (a symbolic link or a Windows junction).

## How the examples are checked

Every example in this document is a file that the test suite writes to a disk and gives
to `okf-schema validate`. Nothing is written by hand in a second place.

- An example marked `valid` gives no error and no warning.
- An example marked `invalid` gives exactly the codes that it names, and the prose after it
  explains each code.
- An example marked `gap` shows a known gap (see [Known gaps](#known-gaps)): the test
  checks that the tool still behaves as the entry says.
- A block marked `fixture` is a supporting file (a schema) that is written beside every
  example of this document.
- An example is checked in a bundle that has a root `index.md` with `okf_version: "0.3"`,
  and an `index.md` in each folder, unless the example shows the opposite.

The schemas that the examples need are these two fixtures.

<!-- fixture: note-schema file=_schema/note.schema.yaml -->
```yaml
$schema: https://json-schema.org/draft/2020-12/schema
type: object
properties:
  type: {const: note}
  title: {type: string}
  description: {type: string}
  priority: {enum: [low, high]}
required: [type, title, description]
```

<!-- fixture: ticket-schema file=_schema/ticket.schema.yaml -->
```yaml
$schema: https://json-schema.org/draft/2020-12/schema
type: object
properties:
  type: {const: ticket}
  title: {type: string}
  description: {type: string}
  parent:
    type: string
    x-okf-link: {resolution: filename-stem, syntax: plain}
required: [type, title, description]
```

## Bundle and documents

1. A bundle MUST be a directory. `okf-schema validate` on anything else gives `E0`.
2. A root `index.md` SHOULD exist and SHOULD have the frontmatter key `okf_version`
   (OKF section 8.1). The author writes it. `okf-schema init` writes it for a new bundle.
3. `index.md` and `log.md` are reserved. Only the root `index.md` MAY have frontmatter. Any
   other `index.md` or `log.md` with frontmatter gives `E3`.
4. A concept is a file with frontmatter that holds a `type`. A file with no frontmatter, or
   with frontmatter and no `type`, is an annex. The tool gives `W19` for it and runs no
   other check on it, apart from the one of rule 8 (`W26`). An annex is left out of `list`, `graph`, `backlinks`, the generated
   indexes and the concept counts of `stats`, and `lint` never writes it.
5. A `.md` file MUST be UTF-8 (OKF section 4), and frontmatter MUST be a YAML mapping.
   Unreadable YAML gives `E1`, and so does a value that cannot be read, such as the date
   `2026-13-45` or the time `2026-01-01T25:00:00`. A file that is not UTF-8, an `index.md`
   or a `log.md` included, gives `E1` and no other finding: nothing in it is read, and the
   tool neither guesses nor converts its encoding.
6. A folder below the bundle root that holds a concept SHOULD hold an `index.md`. `W4` is given when
   such a folder, or one that holds a `log.md`, does not.
   `okf-schema index` writes it.
7. The frontmatter of the root `index.md`, when it has one, MUST be readable (OKF sections 4,
   8.1 and 11.1). When it cannot be read, the tool gives `W25` once, ignores all its keys
   (`okf_version` included) and applies the rules of a bundle with no version.
8. The line that opens and the line that closes a frontmatter block MUST be exactly `---`
   (OKF section 4). The tool still reads a block whose line only starts with `---`, and gives
   `W26` for that line, on a concept, an annex, the root `index.md` and each file of
   `validate-md`.
9. An `index.md` of a folder that holds a concept, or that has one below it, SHOULD have a section
   of links (OKF section 8): a heading with at least one link somewhere below it. `W27` is given
   when it has none. Fenced code, code spans and HTML comments do not count.
10. The entries of a `log.md` SHOULD stand under date headings (OKF section 9). `W28` is given when
    the file has text other than headings and no heading that is exactly a date, unless `W5` is
    given for it.

<!-- valid: concept-minimal file=note.md -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
tags: [cache]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing

The cache holds 100 entries.
```

<!-- invalid: unreadable-frontmatter file=broken.md expect=E1 -->
```markdown
---
type: note
title: [unclosed
---

# Broken
```

`E1`: the frontmatter opens and cannot be read as a YAML mapping. The author corrects the YAML.

<!-- invalid: impossible-date file=dated.md expect=E1 -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
generated: {at: 2026-13-45, by: "human:ann"}
---

# Cache sizing
```

`E1`: there is no month 13, so the frontmatter cannot be read. The message gives what the
parser refuses. The author corrects the value. A quoted `"2026-13-45"` is a text and gives no
`E1`.

<!-- invalid: annex-without-frontmatter file=readme.md expect=W19 -->
```markdown
# Notes for readers

This file has no frontmatter, so it is an annex and not a concept.
```

`W19`: apart from `W26`, nothing else is checked on an annex. The author does nothing if
the file is an annex, or adds frontmatter with a `type` to make it a concept.

<!-- invalid: reserved-log-with-frontmatter file=log.md expect=E3 -->
```markdown
---
type: log
---

## 2026-07-01

- Created the bundle.
```

`E3`: `log.md` never has frontmatter. The author removes the block.

### Folders without an index

<!-- invalid: folder-without-index noindex=1 file=notes/cache.md expect=W4 -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing
```

`W4`: the folder `notes/` holds a concept and no `index.md`. The author runs
`okf-schema index --path BUNDLE`, which writes it.

### What OKF 0.3 refuses and the tool still reads

<!-- invalid: unreadable-root-index file=index.md expect=W25 -->
```markdown
---
okf_version: "0.3"
okf_version: "0.3"
---

# Bundle
```

`W25`: a key is written twice, so the frontmatter cannot be read and no key of it applies. The
author corrects the YAML at the line that the message names.

<!-- invalid: delimiter-line-too-long file=note.md expect=W26 -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
----

# Cache sizing
```

`W26`: the closing line has four dashes. The author writes `---` alone on that line.

<!-- invalid: index-without-section file=index.md expect=W27 -->
```markdown
---
okf_version: "0.3"
---

- [Cache sizing](note.md)
```

<!-- invalid: index-without-section file=note.md -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing
```

`W27`: the entry has no heading above it. The author writes a heading such as `# Contents` above
the list.

<!-- invalid: log-without-date-heading file=log.md expect=W28 -->
```markdown
# Update Log

- Created the bundle.
```

`W28`: the entry stands under no date. The author puts it under a heading `## 2026-07-01`.

## Schema selection

1. The tool reads the schemas from `_schema/` in the bundle, or from the folder given with
   `--schema-db`. A schema file is named `<type>.schema.json`, `<type>.schema.json5`,
   `<type>.schema.yaml` or `<type>.schema.yml`.
2. A concept is checked against the schema whose name is its `type` value, written exactly
   (the match is case-sensitive). A value that does not match gives `W6`: the concept is
   accepted and is not checked.
3. A concept that breaks its schema gives `E4`, one finding for each problem, with the
   path of the property.
4. A schema file that is empty gives `I1`. A schema file that cannot be read, or whose top
   level is not a mapping, gives `W17`. In both cases the type has no schema, so its
   concepts get `W6`. `I1` never fails a command, not even with `--strict`.
5. A schema property MAY carry the annotations described in
   [Links](#links) and [Projections](#projections). They are not JSON Schema keywords and
   do not change the result of the schema.

<!-- invalid: schema-violation file=wrong-priority.md expect=E4 -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
priority: urgent
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing
```

`E4`: `priority` is not in the list `low`, `high` that `note.schema.yaml` declares. The author
changes the value or the schema.

<!-- invalid: type-without-schema file=memo.md expect=W6 -->
```markdown
---
type: memo
title: Cache sizing
description: How the cache is sized.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing
```

`W6`: there is no `memo.schema.*` in `_schema/`. The concept is accepted and not checked.
The author writes the schema or uses a type that has one.

<!-- invalid: missing-title-and-description file=bare.md expect=W1,W1,W6 -->
```markdown
---
type: memo
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Bare
```

`W1`: one finding for a missing `title` and one for a missing `description`. A `null`, an empty
string and an empty list count as absent, here and in every rule. The type `memo` has no
schema here, so `W6` is also given.

## Lint and the formatting of the frontmatter

`okf-schema lint --path BUNDLE` rewrites the frontmatter of the concepts. It is the only
command that writes concepts, apart from `index`.

1. A block list is written as an inline list (`tags: [a, b]`). `W7` is the finding that asks
   for it. A list of mappings in `sources`, `verified` and `parameters` stays in block form,
   so `W7` can still be printed for them (see [Known gaps](#known-gaps)).
2. Only the lines of the keys that change are written again. Quotes, spacing, comments, key
   order and every nested list keep their bytes. A nested list is never flattened and never
   gives a finding.
3. A second run changes nothing.
4. `lint` moves a legacy `timestamp` to `generated.at` (`W8`). It does not invent
   `generated.by`.
5. `lint` writes `links` and `backlinks` from the Markdown links of the body, unless
   `--no-links` is given.
6. After its changes, `lint` prints every error and warning that it did not fix, with the
   same codes and text as `validate` run without options on the bundle that it leaves.
   `--check` and `--diff` write nothing and print what `validate` reports on the files as
   they are. `--check` exits 1 when a file would change, and on `W5` and `W18`.

<!-- valid: nested-list file=nested.md -->
```markdown
---
type: note
title: Matrix
description: A value that holds a list in a list.
matrix: [[1, 2], [3, 4]]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Matrix
```

A list inside a list is accepted under any key. The former error `E5` is retired.

<!-- invalid: block-list file=tagged.md expect=W7 -->
```markdown
---
type: note
title: Tagged
description: A note with a block list.
tags:
  - cache
  - memory
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Tagged
```

`W7`: the list is in block form. `okf-schema lint` writes `tags: [cache, memory]`.

<!-- invalid: legacy-timestamp file=old.md expect=W8 -->
```markdown
---
type: note
title: Old
description: A note that still has the OKF 0.1 timestamp.
timestamp: "2026-07-01T00:00:00Z"
---

# Old
```

`W8`: `timestamp` is the OKF 0.1 field. `lint` writes its value to `generated.at`. A
`timestamp` hides `W3` for the same file.

## Links

### Markdown links between concepts

A Markdown link in the body of a concept, of an `index.md` or of a `log.md` MUST point to a
file or a directory that exists. `W2` is given for a broken one. A `#anchor` is ignored, a
percent-encoded path is decoded, an external link (`https://`, `mailto:`) is not checked, and
the anchor itself is never verified. `W2` is a warning, as OKF 0.3 section 6.1 accepts a
broken link.

<!-- valid: link-ok file=a.md -->
```markdown
---
type: note
title: A
description: A note with a good link.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

See [the other note](b.md#part).
```

<!-- valid: link-ok file=b.md -->
```markdown
---
type: note
title: B
description: The target of the link.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# B
```

<!-- invalid: link-broken file=c.md expect=W2 -->
```markdown
---
type: note
title: C
description: A note with a broken link.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

See [a missing note](missing.md).
```

`W2`: `missing.md` does not exist. The author creates the file, corrects the link or removes it.
The tool writes the `links` and `backlinks` fields of the frontmatter from the links that
exist (`lint`), and never writes the part of the body that the author wrote.

### File-link annotations (`x-okf-link`)

A string property of a schema MAY carry `x-okf-link` to say that its value names a file.
The annotation is ignored by the JSON Schema check. The check is opt-in: it runs with
`validate --check-links`.

| Key | Values |
|---|---|
| `resolution` | `document-relative`, `bundle-relative`, `bundle-relative-stem`, `project-relative`, `filename-stem`, `path-field` |
| `syntax` | `plain`, `wikilink` |
| `link-projection` | a non-empty label; see [Projections](#projections) |

An annotation that is malformed, a target that is missing, a target that leaves its root
and a stem that matches no file or several give `E10`. A check that cannot run because a root
is not available gives `W15`. `W15` and `E10` are given only with `--check-links`.

<!-- valid: file-link-ok file=parent.md args="--check-links" -->
```markdown
---
type: note
title: Parent
description: The target of the file link.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Parent
```

<!-- valid: file-link-ok file=child.md args="--check-links" -->
```markdown
---
type: ticket
title: Child
description: A ticket whose parent is the note named parent.
parent: parent
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Child
```

<!-- invalid: file-link-missing file=orphan.md args="--check-links" expect=E10 -->
```markdown
---
type: ticket
title: Orphan
description: A ticket whose parent does not exist.
parent: nobody
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Orphan
```

`E10`: no Markdown file is named `nobody`. The author creates it or corrects the value.

## Projections

A schema MAY ask `lint` to write two things for the readers that do not know the schema.

1. `link-projection: <Label>` on an `x-okf-link` writes a `### Links` section at the end of
   the body, between the lines `<!-- okf:links:start -->` and `<!-- okf:links:end -->`,
   with one list for each label. The tool writes it. The author MUST NOT edit it. It is not
   part of the authored body. The resolution MUST stay in the bundle (`bundle-relative`,
   `bundle-relative-stem`, `filename-stem`, `path-field`).
2. `x-okf-status-projection: {<value>: draft|stable|deprecated, ...}` on a property that has
   an `enum` writes the OKF `status` from that property. Every value of the `enum` MUST be
   mapped. The tool writes `status`. The author MUST NOT edit it.

A projection that cannot be applied gives `E11`.

<!-- valid: status-projected file=task.md -->
```markdown
---
type: note
title: Task
description: A note whose status is written by the tool.
state: done
status: stable
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Task
```

In this example the schema of the project would declare `x-okf-status-projection` on `state`.
After `lint`, `status` follows `state`. The example is the state after `lint`: `lint --check`
exits 0 on it.

## Provenance, trust and staleness

OKF sections 5.1 to 5.5 define the fields. `okf-schema` checks them like this.

1. `generated.at` is the time of the last meaningful change. The author or the producing agent
   writes it. A missing one gives `W3`, with or without a `generated` block. `W3` is the only
   finding for it.
2. `generated.by` is an actor. A `generated` block with no `by`, or with an `at` that cannot be
   read, gives `W22`. `W22` is given only to a bundle that declares `"0.3"` or an unknown
   version.
3. `verified` is a list of `{by, at}` events, or one such mapping. An entry that has no `by`
   or no `at` is ignored by the trust tier and gives `W21`. In an OKF 0.3 bundle an unreadable
   `at` gives `W21` too.
4. An actor is `<producer>/<version>`, `human:<id>`, `team:<id>`, `process:<id>` or any
   `<prefix>:<id>`. Another string in `verified[].by` gives `W10`. `W10` does not change the
   trust tier.
5. The trust tier is computed, never written: `human-reviewed` when a current event is by
   `human:<id>`, `machine-confirmed` when a current event exists, otherwise `unverified`. An
   event is current when its `at` is not earlier than `generated.at`.
   `okf-schema trust CONCEPT` prints it.
6. `stale_after` is an ISO 8601 date or datetime with an offset. A concept is stale when the
   instant, in UTC, is equal to or later than it (`W11`). A value that cannot be read gives
   `W16`, and the concept is never shown as fresh. A `null` or empty value is absent.
7. A `sources` entry MUST have a `resource` (`W20` otherwise: the entry is ignored). Two entries
   of one file that have the same `id` give `E8`. A footnote `[^id]` with no `sources` entry
   of that `id` gives `W12`. A body section `# Citations` gives `W9`: citations belong in
   `sources`.

<!-- valid: provenance-full file=full.md -->
```markdown
---
type: note
title: Revenue note
description: A note with sources and a verification.
sources: [{id: policy, resource: "https://wiki.example/revenue-policy", title: Revenue policy}]
generated: {at: "2026-07-01T00:00:00Z", by: "reference_agent/model-1"}
verified: {by: "human:ann", at: "2026-07-02T00:00:00Z"}
stale_after: "2099-01-01T00:00:00Z"
---

# Revenue note

Revenue is recognised on delivery.[^policy]

[^policy]: Revenue policy
```

<!-- invalid: no-generated-at file=nogen.md expect=W3 -->
```markdown
---
type: note
title: No time
description: A note with no generated.at.
---

# No time
```

`W3`: add `generated.at`.

<!-- invalid: generated-without-by file=noby.md expect=W22 -->
```markdown
---
type: note
title: No actor
description: A note whose generated block has no by.
generated: {at: "2026-07-01T00:00:00Z"}
---

# No actor
```

`W22`: add `generated.by`. A block with no `at` gives `W3`, not `W22`.

<!-- invalid: verified-incomplete file=ver.md expect=W21 -->
```markdown
---
type: note
title: Half verified
description: A verified entry with no at.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
verified: [{by: "human:bob"}]
---

# Half verified
```

`W21`: the entry is ignored. Add `at`.

<!-- invalid: actor-unrecognised file=actor.md expect=W10 -->
```markdown
---
type: note
title: Odd actor
description: A verified entry whose actor has no known form.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
verified: {by: "Alice", at: "2026-07-02T00:00:00Z"}
---

# Odd actor
```

`W10`: write `human:alice` for a person. `Alice` still counts as machine-confirmed.

<!-- invalid: stale file=stale.md expect=W11 -->
```markdown
---
type: note
title: Old note
description: A note whose stale_after has passed.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
stale_after: "2020-01-01T00:00:00Z"
---

# Old note
```

`W11`: the content needs a new check. Update it and write a later `stale_after`, or remove the field.

<!-- invalid: stale-unreadable file=stale2.md expect=W16 -->
```markdown
---
type: note
title: Odd date
description: A note whose stale_after cannot be read.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
stale_after: tomorrow
---

# Odd date
```

`W16`: write a date, or a datetime with an offset.

<!-- invalid: source-without-resource file=nosrc.md expect=W20 -->
```markdown
---
type: note
title: Source with no resource
description: A sources entry that has only a title.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources: [{id: paper, title: A paper}]
---

# Source with no resource
```

`W20`: the entry is ignored. Add `resource`.

<!-- invalid: source-duplicate-id file=dup.md expect=E8 -->
```markdown
---
type: note
title: Two sources, one id
description: Two sources with the same id.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources: [{id: paper, resource: "https://example.com/a.pdf"}, {id: paper, resource: "https://example.com/b.pdf"}]
---

# Two sources, one id
```

`E8`: the footnote `[^paper]` could not tell the two apart. This rule is ours, not OKF 0.3.

<!-- invalid: footnote-unmatched file=foot.md expect=W12 -->
```markdown
---
type: note
title: Footnote
description: A footnote with no source.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Footnote

A claim.[^missing]
```

`W12`: add a `sources` entry with `id: missing`.

## Lifecycle and replacement

`status` is `draft`, `stable` or `deprecated`; absent means `stable`. `superseded_by` is one
path, written with `status: deprecated`. A list in `superseded_by`, or a `superseded_by` with no
`status: deprecated`, gives `W23` in every bundle. The message of the list case gives, for each
item, the two lines to paste. `replaced_by` (a list of the other replacements) is not OKF: it
is an extension of OKF-KB and OKF-REC, and it is never used as a link.

<!-- valid: replaced file=old.md -->
```markdown
---
type: note
title: Old
description: A note that a newer note replaces.
status: deprecated
superseded_by: /new.md
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Old
```

<!-- valid: replaced file=new.md -->
```markdown
---
type: note
title: New
description: The note that replaces the old one.
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
---

# New
```

<!-- invalid: superseded-list file=many.md expect=W23 -->
```markdown
---
type: note
title: Many
description: A note with a list in superseded_by.
status: deprecated
superseded_by: [/a.md, /b.md]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Many
```

`W23`: write `superseded_by: /a.md` and `replaced_by: [/b.md]`. The paths `/a.md` and `/b.md`
do not exist here, and a path field of a `superseded_by` list is not looked up on disk.

<!-- invalid: superseded-without-deprecated file=live.md expect=W23 -->
```markdown
---
type: note
title: Live
description: A note with superseded_by and a live status.
superseded_by: /new.md
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Live
```

<!-- invalid: superseded-without-deprecated file=new.md expect=W23 -->
```markdown
---
type: note
title: New
description: The note that live.md names, so that the path resolves.
generated: {at: "2026-07-02T00:00:00Z", by: "human:ann"}
---

# New
```

`W23`: add `status: deprecated`.

## Path fields

`resource`, `sources[].resource`, `computation`, `executor.resource`, `attester.resource` and
`superseded_by` are path fields (OKF section 6.2). One resolver serves all of them.

1. A value with a URI scheme is a URL and is not checked on disk.
2. A value that starts with `/` is resolved from the bundle root. Any other value is resolved
   from the folder of the file that holds it.
3. A percent-encoded value is decoded, and a `#fragment` is ignored.
4. A path that leaves the bundle is external. It is never read and no missing file is reported.
5. A path that does not resolve gives `W13`. `sources[].resource` is checked in every bundle;
   the other fields only in a bundle that declares `"0.3"`.

<!-- valid: path-field-ok file=withfile.md -->
```markdown
---
type: note
title: With a file
description: A note whose source is a file of the bundle.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources: [{id: data, resource: /references/data.csv}]
---

# With a file
```

<!-- valid: path-field-ok file=references/data.csv -->
```text
a,b
1,2
```

<!-- invalid: path-field-missing file=nofile.md expect=W13 -->
```markdown
---
type: note
title: Missing file
description: A note whose source file does not exist.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources: [{id: data, resource: /references/missing.csv}]
---

# Missing file
```

`W13`: create the file, correct the path or write a URL.

## Declared version

`okf_version` in the frontmatter of the root `index.md` says which rules apply. A YAML number
`0.3` reads as the quoted `"0.3"`.

| Declared | Rules |
|---|---|
| `"0.3"` | OKF 0.3 |
| `"0.2"`, `"0.1"`, or none | OKF 0.3, with three differences: a `sources[].resource` path is also tried from the bundle root; the path fields other than `sources[].resource` are not checked; `W22` is not given and an unreadable `verified[].at` is not part of `W21` |
| any other value | OKF 0.3, best effort, and the warning `W24` once for the bundle |

The version alone never gives an error and the bundle is never refused.

<!-- invalid: unknown-version file=index.md expect=W24 -->
```markdown
---
okf_version: "1.0"
---

# Bundle
```

`W24`: `"1.0"` is not a version that this tool knows. The author writes `okf_version: "0.3"`.

## The bundle boundary

A bundle MUST NOT hold a link that leaves it.

1. `validate`, `list`, `index`, `backlinks`, `lint` and `stats` refuse a bundle that holds
   a link that leaves it: a file, a directory, or `_schema/` or a schema file in it. So do
   the `okfkb` commands that read the whole bundle (`update`, `validate`, `search`, `get`,
   `read`, `query`). The command prints
   `Error: Concept path is outside the bundle: PATH (bundle: BUNDLE). Copy the content into the bundle, or remove the link.`
   and exits with 2, whatever the options (`--strict`, `--check` and `--diff` included).
   `PATH` is the link as seen from the bundle root.
2. The refusal happens before anything is read or written. The files behind the link are
   never opened.
3. A name that starts with a dot is not looked at. A link whose target is inside the bundle
   is accepted.
4. In the Python API, `validate_bundle`, `list_bundle`, `graph_bundle`, `search_bundle`,
   `format_bundle`, `lint_bundle`, `index_bundle`, `backlinks_bundle`, `stats_bundle` and
   `update_bundle` raise `BundleBoundaryError`, which is a `FileNotFoundError`.
5. `show` and `trust` read one concept. They refuse a concept that is reached through a link
   that leaves the bundle with the shorter message
   `Concept path is outside the bundle: CONCEPT (bundle: BUNDLE)`.
6. To share schemas between bundles, copy them or name the folder with `--schema-db`.
   Markdown links, URLs and path fields are not links in this sense.

The test suite builds each kind of link (a Markdown file, a directory, `_schema/`) and checks
the message and the exit code for each command. It skips with a message when the host cannot
create a link.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | No error. Warnings are allowed unless `--strict` is given. `I1` never fails. |
| 1 | An error was found, or a warning with `--strict`. |
| 2 | The bundle holds a link that leaves it. No finding is printed. |

## Findings

One row for each code in force. A code that was retired is never reused: `E2`, `E5`, `E6`,
`E7` and `E9`. A code that starts with `E` stays an error, so a rule that was softened got a
new `W` code.

| Code | Severity | Meaning | Written or fixed by |
|---|---|---|---|
| `E0` | error | The bundle path is not a directory | author |
| `E1` | error | Frontmatter cannot be read as a mapping, or the file is not UTF-8 | author |
| `E3` | error | A reserved file has frontmatter it must not have | author |
| `E4` | error | The frontmatter breaks the schema of its type | author |
| `E8` | error | Two `sources` entries have the same `id` | author |
| `E10` | error | A file link is malformed, missing or ambiguous (`--check-links`) | author |
| `E11` | error | A projection annotation in a schema cannot be applied | author |
| `W0` | warning | A standalone path is not a file (`validate-md`) | author |
| `W1` | warning | `title` or `description` is missing | author |
| `W2` | warning | A Markdown link points to a missing file | author |
| `W3` | warning | `generated.at` is missing | author |
| `W4` | warning | A folder below the root that holds a concept or a `log.md` has no `index.md` | tool (`index`) |
| `W5` | warning | A `log.md` heading is not `## YYYY-MM-DD` | author |
| `W6` | warning | No schema for the `type` | author |
| `W7` | warning | A block list in the frontmatter | tool (`lint`) |
| `W8` | warning | The legacy `timestamp` field | tool (`lint`) |
| `W9` | warning | A body section `# Citations` | author |
| `W10` | warning | An actor of `verified[].by` has no known form | author |
| `W11` | warning | `stale_after` has been reached | author |
| `W12` | warning | A footnote has no `sources` entry | author |
| `W13` | warning | A path field does not resolve | author |
| `W14` | warning | The derivation graph of an OKF-KB bundle is stale or invalid | tool (`okfkb update`) |
| `W15` | warning | A file-link check was skipped (`--check-links`) | author |
| `W16` | warning | `stale_after` cannot be read | author |
| `W17` | warning | A schema file cannot be parsed | author |
| `W18` | warning | `log.md` dates are repeated or out of order | author |
| `W19` | warning | The file is not a concept | author |
| `W20` | warning | A `sources` entry has no `resource` | author |
| `W21` | warning | A `verified` entry is incomplete | author |
| `W22` | warning | A `generated` block has no `by` or an unreadable `at` | author |
| `W23` | warning | `superseded_by` is not used as OKF 0.3 defines it | author |
| `W24` | warning | `okf_version` is unknown | author |
| `W25` | warning | The frontmatter of the root `index.md` cannot be read | author |
| `W26` | warning | A frontmatter line is not exactly `---` | author |
| `W27` | warning | An `index.md` has no section of links | author |
| `W28` | warning | A `log.md` has entries and no date heading | author |
| `I1` | information | A schema file is empty | author |

## Where okf-schema is stricter than OKF 0.3

Stricter means that the tool reports something that OKF 0.3 accepts or does not ask for. `E4` and
`E8` are errors. The other codes are warnings. With `okf-schema validate`, they make the run fail
only with `--strict`. `okf-schema lint --check` also fails on `W5` and `W18`. `okfkb validate`
fails on every warning except `W19` and `W25` to `W28`.

- `E4`: the schema is the project's; OKF 0.3 has no schema language and accepts unknown keys.
- `E8`: two `sources` entries have the same `id`; OKF 0.3 does not state this rule.
- `W1`: no `title` or no `description`; OKF 0.3 makes both optional.
- `W2`: a link to a missing file; OKF 0.3 says that a broken link is not malformed.
- `W3`: no `generated.at`; in OKF 0.3 the family is optional and only `generated.by` is required.
- `W4`: a folder below the root holds a concept or a `log.md` and no `index.md`; OKF 0.3 makes the
  file optional.
- `W5`: any level-2 heading of `log.md` that is not exactly a date; OKF 0.3 rules only the date headings.
- `W6`: a `type` with no schema, in a bundle with schemas; OKF 0.3 accepts unknown types.
- `W7`: a block list in the frontmatter; OKF 0.3 accepts any YAML mapping.
- `W8`: the legacy `timestamp` key; OKF 0.3 accepts an unknown key.
- `W10`: a `verified[].by` in no known actor form. The name before `/` or `:` must start with a
  letter and hold only letters, digits, `.`, `_`, `-`; OKF 0.3 sets no such limit.
- `W12`: a footnote with no `sources` id, `[^1]` included; OKF 0.3 allows ordinary footnotes.
- `W13`: a path field naming a missing file, or a scope with `/` or `.`; OKF 0.3 requires no such
  file, `computation` apart, and does not read a scope as a path.
- A bundle that holds a link to the outside is refused with exit code 2; OKF 0.3 only says not to
  follow it and not to read outside the root.
- `--strict` makes every warning fail the run, also the ones that OKF 0.3 says are no reason to
  reject a bundle.
- The key order, the quotes and the comments of the frontmatter are kept by `lint`, and
  a list inside a list is accepted: these are not stricter, they are written here because a
  reader expects `lint` to rewrite the file.
- A second extension is `replaced_by` (see [Lifecycle and replacement](#lifecycle-and-replacement)).

## Conformance checklist

A bundle conforms when all of these hold.

- [ ] `okf-schema validate --path BUNDLE --strict` exits 0.
- [ ] `okf-schema lint --path BUNDLE --check` exits 0.
- [ ] The root `index.md` has `okf_version: "0.3"`.
- [ ] No link leaves the bundle.
- [ ] Each concept has a `type` that has a schema, a `title`, a `description` and `generated`
      with `at` and `by`.
- [ ] No part that the tool writes (`links`, `backlinks`, `status` of a projection, the
      `### Links` section, the zone of an `index.md`) was edited by hand.

## Reasons for the main choices

- **A warning rather than an error.** OKF 0.3 requires that a consumer accepts a file that is
  incomplete. A new rule is a warning, and only `--strict` makes it fail. The retired `E`
  codes show the cost of the other way: an error cannot be softened without a new code.
- **A schema chosen by the exact `type`.** The name of the type is the only link between a
  file and its rules. A guess from a folder or a file name would move the rules when a file
  moves.
- **`lint` keeps the bytes.** Agents read the first lines of a file. A rewrite that changes
  quotes, order or comments creates diffs that hide the real change.
- **Exit code 2 for a link that leaves the bundle.** A command that follows the link would read
  or write outside the bundle that the user named. The refusal is a different exit code, so
  a script can tell it from a normal failure.

## Known gaps

Each entry is a difference between this document and what the tool does at the tool version of the
header, or a rule that nothing checks. The test suite checks that each gap is still real. When a
gap is closed, its entry and its check are removed in the same change.

1. **W7 on block lists that `lint` keeps.** `validate` gives `W7` for the block list of
   `sources`, `verified` or `parameters`, although `lint` leaves these in block form and
   `OKF` accepts them. The message gives the inline form to write by hand.

<!-- gap: w7-block-lists file=sourced.md -->
```markdown
---
type: note
title: Sourced
description: A note with a block list in sources.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources:
  - id: paper
    resource: https://example.com/a.pdf
---

# Sourced
```

2. **W13 on a scope descriptor.** OKF 0.3 section 5.1 lets `sources[].resource` be a
   description of a scope that is not a path. A description that holds a `/` is read as a
   path and gives `W13`.

<!-- gap: w13-scope-resource file=scope.md -->
```markdown
---
type: note
title: Scope
description: A note whose source is a scope descriptor.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
sources: [{id: dash, resource: dashboards/exec-revenue}]
---

# Scope
```

3. **Attested Computation is not checked.** OKF 0.3 section 10.2 requires `runtime` for the type
   `Attested Computation` and gives `parameters` entries a `name` and a `type`.
   `okf-schema` has no built-in check of these fields. A concept of this type without
   `runtime` is accepted. Only the path fields (`computation`, `executor.resource`,
   `attester.resource`) are checked, with `W13`. A project that needs the check writes a
   schema for the type.

<!-- gap: attested-computation-unchecked file=revenue.md -->
```markdown
---
type: Attested Computation
title: Revenue
description: A computation with no runtime and a parameter with no type.
parameters: [{name: year}]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Revenue
```

The tool gives only `W6` for this file: it has no schema for the type and no rule of its own.

4. **A link in prose counts as a section of links.** OKF 0.3 section 8 groups the entries of an
   index under a heading. `W27` only looks for a heading with a link below it, so an index whose
   only link is inside a sentence is accepted.

<!-- gap: w27-link-in-prose file=index.md -->
```markdown
---
okf_version: "0.3"
---

# About

The size of the cache is explained in [one note](note.md).
```

<!-- gap: w27-link-in-prose file=note.md -->
```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing
```

5. **Log entries above the first date heading.** OKF 0.3 section 9 groups the entries of a log by
   date. `W28` is given only when the log has no date heading at all, so an entry that stands above
   the first one is accepted.

<!-- gap: w28-entries-above-first-date file=log.md -->
```markdown
# Update Log

- Changed the size of the cache.

### 2026-07-01

- Created the bundle.
```
