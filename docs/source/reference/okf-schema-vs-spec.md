# OKF-Schema vs. OKF Specification

`okf-schema` is an opinionated implementation of the
[Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md),
version **0.3**. A copy of the 0.3 text, with its source commit, ships with the agent
skill (`skills/okf-schema/references/okf-v0.3.md`). Every bundle that passes
`okf-schema` validation is a valid OKF bundle, but the reverse is not always
true: `okf-schema` enforces additional constraints that go beyond the spec.

## Version policy

The tool applies the 0.3 rules to every bundle and still reads bundles written for
0.2 and 0.1, as the specification asks of a consumer (§12). `okf_version` in the
root `index.md` changes only three things for an older bundle (`"0.1"`, `"0.2"`, or
no version): a `sources[].resource` path is also tried from the bundle root, the
other path fields are not checked, and incomplete provenance gives no new warning.
A value the tool does not know (`"0.2.1"`, `"1.0"`, a typo) gets the warning W24 and
the 0.3 rules; the bundle is never refused. See
[Validation codes](validation-codes) for the full table. To move a bundle to 0.3,
follow `skills/okf-schema/references/migrate-to-okf-0.3.md`.

This page documents those differences so you can decide whether `okf-schema`'s
stricter model fits your use case.

The rules themselves, written for agents, are in the
[OKF-schema specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-schema.md).
[OKF-schema](../specifications/okf-schema.md) explains them in plain words.

## 1. Frontmatter is validated against JSONSchema

### What the spec says

The OKF spec requires only that every concept have a `type` field. The value can
be any string, and consumers must tolerate unknown types gracefully:

> Type values are **not** registered centrally. Producers SHOULD pick values
> that are descriptive and self-explanatory; consumers MUST tolerate unknown
> types gracefully.

The spec also permits any additional frontmatter keys beyond the standard fields:

> Producers MAY include any additional keys. Consumers SHOULD preserve unknown
> keys when round-tripping and SHOULD NOT reject documents with unrecognized
> fields.

### What OKF-Schema does

`okf-schema` treats the `type` field as a **schema selector**. A concept with
`type: concept` is validated against `_schema/concept.schema.yaml` (or `.json`,
`.json5`). Every field in the frontmatter is checked against the schema:

* **Required fields** missing → validation error
* **Wrong types** (e.g., string where integer expected) → validation error
* **Unknown fields** → controlled by the schema's `additionalProperties` setting
  (see §3 below)

This makes `okf-schema` bundles self-describing and machine-enforceable. The
trade-off is that you must maintain a schema for every concept type you use.

## 2. Root concepts and attachments

### What the spec says

The OKF spec places no restriction on where concept files live. A bundle may
contain `.md` files at the root level:

```
my_bundle/
├── index.md
├── overview.md          # ← valid in plain OKF
└── tables/
    └── orders.md
```

### What OKF-Schema does

`okf-schema` follows the specification: concept documents may live at the root
or in nested subdirectories. Non-Markdown files are ignored by document
validation, so images and other attachments may live alongside the concepts
that reference them:

```
my_bundle/
├── index.md
├── overview.md
└── assets/
    └── architecture.png
```

In `overview.md`, a standard relative Markdown reference such as
`![Architecture](assets/architecture.png)` is validated as an internal link.

## See also

- [Design Principles](../explanation/design-principles) — the principles that motivate these differences.
- [Why an Opinionated Knowledge Base?](../explanation/okfkb-choices) — how opinionation works in practice.
- [Write a Custom Schema](../how-to/write-custom-schema) — authoring schemas that enforce these constraints.
- [Getting Started](../tutorials/getting-started) — tutorial covering bundle creation and validation.
## 3. Additional properties are schema-controlled

### What the spec says

The spec is permissive: producers may add any keys they like, and consumers must
not reject them.

### What OKF-Schema does

`okf-schema` delegates this decision to JSONSchema's `additionalProperties`
keyword:

* If the schema sets `additionalProperties: true` (or omits the key), extra
  fields are allowed.
* If the schema sets `additionalProperties: false`, extra fields are rejected as
  validation errors.

This gives bundle authors explicit control over frontmatter strictness. A tightly
governed bundle (e.g., a production data catalog) can lock down fields; an
experimental bundle can remain open.

## 4. Relative paths are preferred over bundle-relative paths

### What the spec says

The OKF specification allows both relative paths (`../tables/orders.md`) and
bundle-relative paths (`/tables/orders.md`) for internal links. Both are valid
according to the spec.

### What OKF-Schema recommends

`okf-schema` resolves both styles correctly, but **relative paths are preferred**
for internal links:

* **Portability** — Relative paths work correctly when a subdirectory is copied
  or symlinked into another bundle.
* **Tooling compatibility** — More markdown renderers and editors handle
  relative paths natively.
* **Clarity** — A relative path like `../tables/orders.md` makes the directory
  relationship explicit at a glance.

Bundle-relative paths (starting with `/`) are still fully supported and
validated, but authors should default to relative paths unless there is a
specific reason to anchor to the bundle root.

## Differences kept on purpose with OKF 0.3

* **Path fields are not graph edges.** The specification (§6.2) lets fields such as
  `resource`, `computation` and `superseded_by` hold a path. `okf-schema` resolves
  and checks them (W13), but `graph`, `backlinks` and the `links` written by `lint`
  still follow the Markdown links of the body only.
* **Attested Computation rules are not checked yet.** `computation`, `executor` and
  `attester` paths are checked like other path fields; their other rules are not.
* **A duplicate `sources` id is an error (E8).** Footnotes could not tell the two
  entries apart. The specification does not say so; this rule is ours.
* **`replaced_by` is our extension.** OKF 0.3 gives `superseded_by` one path, with
  `status: deprecated`. `okfkb` and `okfreq` write the other replacements in a list,
  `replaced_by`, and never rewrite a link to it.
* **A link that leaves the bundle stops the command.** The specification (§3.2)
  only says not to follow it. `validate`, `list`, `index`, `backlinks`, `lint`,
  `stats` and the okfkb commands refuse such a bundle with exit code 2, and read
  nothing outside it. The `okfreq` commands that load the requirements do the same
  for a link that leaves `tiers/`.
* **A file that is not a concept is a warning (W19), not an error.** It is left out
  of the relations of the bundle. `okfkb validate` prints W19 without failing on it;
  `okfreq` keeps its error for a `.md` under `tiers/` with no frontmatter.

## Summary of differences

| Aspect | OKF Spec | OKF-Schema |
|--------|----------|------------|
| `type` field | Required, any string | Must match a schema file in `_schema/` |
| Frontmatter fields | Any keys allowed | Validated against JSONSchema |
| Extra / unknown keys | Always tolerated | Controlled by `additionalProperties` |
| Root `.md` files | Allowed | Allowed |
| Non-Markdown attachments | Allowed as referenced resources | Allowed and ignored by document validation |
| Internal link style | Relative or bundle-relative | Both supported; **relative preferred** |
| Link metadata | Implicit (only in body) | Explicit `links` / `backlinks` frontmatter |
| Schema location | None (spec does not use schemas) | `_schema/*.schema.{yaml,json,json5}` |

## What the linter does

The `okf-schema lint` command normalizes frontmatter without destroying human
edits. It uses `ruamel.yaml` in round-trip mode, which preserves:

* **Comments** — inline and block comments are kept intact
* **Key order** — frontmatter keys stay in their original sequence
* **Custom quotes** — single-quoted, double-quoted, and literal-block styles are
  retained

### Transformations applied

A nested list is never flattened: OKF 0.3 accepts a list inside a list under any
key, and an inline `[[a, b], c]` keeps its bytes. A block list that holds lists
becomes inline with the same nesting. Only the keys that change are written again:
every other frontmatter line keeps its exact bytes, and a second run changes
nothing.

1. **Convert block-style to inline (flow) style**

   The `lint` command (as opposed to `format`) also converts multi-line block
   lists into compact inline notation:

   ```yaml
   # Before
   tags:
     - sales
     - orders
     - revenue

   # After
   tags: [sales, orders, revenue]
   ```

   This keeps frontmatter compact, which matters for coding agents that often
   load only the first *n* lines of a file.

2. **Move `timestamp` to `generated.at`**

   The legacy OKF 0.1 field is rewritten, and no `generated.by` actor is invented.

3. **Auto-update `links` and `backlinks`**

   By default, `lint` scans each concept's markdown body for internal links
   and updates two frontmatter fields:

   - `links` — bundle-relative paths this concept links **to**
   - `backlinks` — bundle-relative paths of concepts that link **here**

   Use `--no-links` to skip this step.

After its changes, `lint` prints every error and every warning it did not fix,
with the same codes and text as `okf-schema validate` on the bundle it leaves, and
the change to make.

### Safety

The linter modifies files in place. Use `--check` to see which files would
change without writing anything, or `--diff` to preview the changes:

```bash
okf-schema lint --path my-bundle/bundle --check
okf-schema lint --path my-bundle/bundle --diff
```

Run `lint` before every commit to keep frontmatter formatting consistent across
the bundle.

## 5. `links` and `backlinks` — managed link metadata

### What the spec says

The OKF specification defines cross-linking in §5 as standard markdown links
between concept bodies. The relationship is *implicit*: a link from concept A
to concept B exists only in the prose of A. There is no prescribed way to
enumerate outgoing links from a concept's metadata, nor to discover which
concepts point to a given target without scanning every file.

> A link from concept A to concept B asserts a *relationship*. The specific
> kind of relationship is conveyed by the surrounding prose, not by the link
> itself.

### What OKF-Schema does

`okf-schema` treats the link graph as **first-class metadata**. The `lint`
command (with `--links`, the default) parses every concept's markdown body,
extracts internal links, and materialises them into two frontmatter fields:

| Field | Direction | Maintained by | Example value |
|-------|-----------|---------------|---------------|
| `links` | Outgoing | `lint --links` | `[tables/customers.md, playbooks/oncall.md]` |
| `backlinks` | Incoming | `lint --links` | `[tables/orders.md, metrics/revenue.md]` |

Both fields are **bundle-relative paths** (e.g. `tables/orders.md`), stored as
inline YAML lists and sorted alphabetically for stable diffs.

#### How it works

When you run `okf-schema lint --path my-bundle/bundle`:

1. **Scan** — Every `.md` file (except `index.md` and `log.md`) is read.
2. **Extract** — The markdown body is parsed with a link regex. External URLs,
   self-links, and paths that resolve outside the bundle are skipped.
3. **Resolve** — Relative paths (`../tables/orders.md`) are resolved to
   bundle-relative form (`tables/orders.md`).
4. **Build the graph** — An adjacency list is built: `outgoing[source] = [targets…]`.
5. **Invert** — A reverse map is built: `incoming[target] = [sources…]`.
6. **Write** — Each concept's frontmatter is updated. Empty lists are written
   explicitly so the frontmatter always reflects the current state.

#### Example: before and after lint

Consider `tables/orders.md`:

```markdown
---
type: BigQuery Table
title: Customer Orders
tags: [sales]
---

# Schema

| Column        | Type   | Description                              |
|---------------|--------|------------------------------------------|
| `customer_id` | STRING | Foreign key into [customers](customers.md). |

# Joins

Joined with [customers](customers.md) on `customer_id`.
```

After `okf-schema lint`:

```markdown
---
type: BigQuery Table
title: Customer Orders
tags: [sales]
links: [tables/customers.md]
backlinks: []
---

# Schema

| Column        | Type   | Description                              |
|---------------|--------|------------------------------------------|
| `customer_id` | STRING | Foreign key into [customers](customers.md). |

# Joins

Joined with [customers](customers.md) on `customer_id`.
```

Now consider `tables/customers.md`:

```markdown
---
type: BigQuery Table
title: Customers
tags: [sales]
---

# Overview

One row per customer. Referenced by [orders](orders.md).
```

After `okf-schema lint`:

```markdown
---
type: BigQuery Table
title: Customers
tags: [sales]
links: [tables/orders.md]
backlinks: [tables/orders.md]
---

# Overview

One row per customer. Referenced by [orders](orders.md).
```

Notice that `customers.md` has `backlinks: [tables/orders.md]` because
`orders.md` links to it. The `links` field on `customers.md` is
`[tables/orders.md]` because `customers.md` also links back to `orders.md`.

#### Why this matters

* **Agent consumption** — An agent can read only the frontmatter of a concept
  and immediately know its neighbourhood in the graph, without parsing the
  full body.
* **Stable diffs** — Because `links` and `backlinks` are sorted and inline,
  adding or removing a single link produces a minimal, readable diff.
* **Discoverability** — The `okf-schema backlinks` command scans concept
  bodies and resolves their markdown links, so it works even before metadata
  has been materialised. This is an O(n) bundle scan.
* **Validation** — The validator checks body markdown links against the
  bundle. Run `lint` to regenerate `links` and `backlinks`; those metadata
  arrays are not independently checked as link sources.

#### API access

The same graph is available programmatically:

```python
from okf_schema.api import graph_bundle, backlinks_bundle

# Full adjacency list
graph = graph_bundle("my-bundle/bundle")
# {"tables/orders.md": ["tables/customers.md"], ...}

# Backlinks for specific targets
results = backlinks_bundle("my-bundle/bundle", ["tables/orders.md"])
# [BacklinkResult(target="tables/orders.md", source="tables/customers.md", ...)]
```

#### Opting out

If you prefer to manage link metadata manually, or if your bundle is large
enough that frontmatter size matters, pass `--no-links`:

```bash
okf-schema lint --path my-bundle/bundle --no-links
```

This skips steps 1–6 above and leaves `links`/`backlinks` untouched.
