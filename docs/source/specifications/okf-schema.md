# OKF-schema

OKF-schema is what `okf-schema` adds on top of OKF 0.3. The command is `okf-schema`.

## Why it exists

OKF 0.3 lets you describe anything. A concept is a Markdown file with a `type` in its
frontmatter, and every other field is yours. That freedom is useful, and it also lets mistakes through. A typo in a field name, a priority nobody defined, a link to a file that
moved: OKF accepts all of them, so nothing tells you that the bundle drifted.

OKF-schema fills that gap without changing the format. You write a schema for each type, and the tool
checks every concept against it. It also tidies the frontmatter, keeps links up to date and
reports where a statement comes from. A bundle that follows OKF-schema is still a plain OKF
bundle, and any OKF reader can open it.

## What it looks like

A bundle is a folder of Markdown files with one extra folder for the schemas:

```text
my-notes/
├── index.md              # table of contents; okf_version lives here
├── log.md                # what changed, newest day first
├── _schema/
│   └── note.schema.yaml  # the rules for type: note
└── cache-sizing.md       # a concept
```

The file name of a schema is the `type` it checks. A concept with `type: note` is checked against
`_schema/note.schema.yaml`.

The complete rules are in the
[OKF-schema specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-schema.md).
This page walks through the main ideas with small examples. Each one is run by the test suite,
so what you read here is what the tool does.

## Check a concept against its schema

Start with the schema. This one says that a `note` has a title and a description, and that its
optional `priority` is `low` or `high`:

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

A note that follows it passes with no finding:

<!-- valid: note-ok file=cache-sizing.md -->

```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
priority: high
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing

The cache holds 100 entries.
```

Change the priority to `urgent` and `okf-schema validate --path my-notes` stops you:

<!-- invalid: note-bad-priority file=cache-sizing.md expect=E4 -->

```markdown
---
type: note
title: Cache sizing
description: How the cache is sized.
priority: urgent
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Cache sizing

The cache holds 100 entries.
```

The finding is `E4`. Its message names the property, the value found and the values allowed:

```text
ERROR   [E4] Schema validation failed for '.../cache-sizing.md': [priority] 'urgent' is not one of ['low', 'high']. Found: 'urgent'. Rule (schema 'note'): enum is ['low', 'high']. Fix: set 'priority' to one of ['low', 'high'].
```

A concept whose type has no schema is accepted, with the warning `W6`. Warnings fail
`okf-schema validate` only with `--strict`. `okf-schema lint --check` also fails on `W5` and
`W18`, and `okfkb validate` fails on every warning except `W19` and `W25` to `W28`. Fields the schema does not mention are accepted, unless your own schema forbids them.

## Let lint keep the frontmatter tidy

`okf-schema lint --path my-notes` rewrites only the lines that need it. A block list becomes an
inline list, and your comments, key order and quotes stay as they are. Before:

<!-- lint-in: tidy file=tidy.md -->

```markdown
---
type: note
title: Tidy
description: A note with a block list.
# keep the tags short
tags:
  - cache
  - memory
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

# Tidy
```

After:

<!-- lint-out: tidy file=tidy.md -->

```markdown
---
type: note
title: Tidy
description: A note with a block list.
# keep the tags short
tags: [cache, memory]
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
links: []
backlinks: []
---

# Tidy
```

The last two fields are the graph fields that `lint` writes; the section on links below explains
them. Run it twice and the second run changes nothing. `okf-schema lint --check` writes nothing and exits
with 1 when a file would change, so you can use it in a CI job. After its fixes, `lint` prints every
finding it could not fix, so one command is enough to know what is left to repair by hand.

## Links that stay true

A Markdown link in a concept has to point to a file that exists. A link to a missing file gives
the warning `W2`:

<!-- invalid: link-broken file=links.md expect=W2 -->

```markdown
---
type: note
title: Links
description: A note with a broken link.
generated: {at: "2026-07-01T00:00:00Z", by: "human:ann"}
---

See [a missing note](missing.md).
```

`lint` also writes the `links` and `backlinks` fields from the Markdown links of the body, so the
graph of the bundle can be read without parsing the text. Pass `--no-links` to leave them alone.

## Say where a statement comes from

Three optional fields record provenance. `generated` says when and by whom the text was written,
`sources` lists what it relies on, and `verified` records who checked it:

<!-- valid: provenance file=revenue.md -->

```markdown
---
type: note
title: Revenue note
description: A note with a source and a review.
sources: [{id: policy, resource: "https://wiki.example/revenue-policy", title: Revenue policy}]
generated: {at: "2026-07-01T00:00:00Z", by: "reference_agent/model-1"}
verified: {by: "human:ann", at: "2026-07-02T00:00:00Z"}
stale_after: "2099-01-01T00:00:00Z"
---

# Revenue note

Revenue is recognised on delivery.[^policy]
```

`okf-schema trust revenue.md` prints `trust: human-reviewed`, because a person verified the note after it
was last written. If the text changes later and `generated.at` moves forward, the review no
longer counts and the tier drops until someone checks again. Once `stale_after` has passed, the
command also prints `stale: true`.

A note with no `generated.at` gets `W3`. A `generated` block with no `by` gets `W22`.

## Keep the bundle in one piece

A bundle has to hold everything it needs. OKF-schema refuses a symbolic link, to a file or to a
folder, whose target is outside the bundle, `_schema/` included. The commands that read the
whole bundle stop with exit code 2:

```text
Error: Concept path is outside the bundle: PATH (bundle: BUNDLE). Copy the content into the bundle, or remove the link.
```

Copy the content in, or delete the link. A link whose target stays inside the bundle is fine, and so is
a plain URL or a path field that points elsewhere.

## Know which version a bundle follows

`okf_version` in the root `index.md` says which rules apply. A bundle that declares `"0.2"`, `"0.1"` or
nothing is read with the 0.3 rules, minus a few checks that older bundles could not satisfy. A version the tool does not know
gets the 0.3 rules and one warning, `W24`.

## Where to go next

- The [OKF-schema specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-schema.md)
  for every rule, code and known gap.
- The [OKF 0.3 text](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md),
  which the specification builds on.
- The [getting started tutorial](../tutorials/getting-started.md) to build your first bundle.
- The [validation codes](../reference/validation-codes.md) and the [CLI reference](../reference/cli.md).
