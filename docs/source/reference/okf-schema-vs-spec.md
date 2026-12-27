# OKF-Schema vs. OKF Specification

`okf-schema` is an opinionated implementation of the
[Open Knowledge Format (OKF) specification](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md),
version **0.3**. A copy of the 0.3 text, with its source commit, ships with the agent
skill (`skills/okf-schema/references/okf-v0.3.md`). `okf-schema` checks many of the
rules of OKF 0.3, not all of them, and enforces additional constraints that go
beyond the spec.

Run `okf-schema validate --strict` to make the warnings count, because some breaks
of the specification are only warnings. For example, a `log.md` with the heading
`## July 6` breaks §9 and passes without `--strict`, with the warning W5.

A bundle can also pass `validate --strict` with no finding and still break OKF 0.3.
These cases are known, and there can be others:

* The frontmatter of the root `index.md` is not a readable YAML mapping (§11.1),
  for example a YAML list, or a key written twice.
* An `index.md` has no section that groups entries under a heading (§8): it is
  empty, holds only prose, or lists entries with no heading.
* A `log.md` does not group its entries under `YYYY-MM-DD` headings (§9): for
  example, it holds only prose, or it writes a date as `# July 6` or `### July 6`.
  `validate` checks only the lines that start with `## `, so it also misses a date
  heading that is underlined with `---` or is indented.
* The frontmatter of a concept holds a line such as `----`, which starts with `---`
  and is not exactly `---`. `validate` ends the frontmatter at that line, so it does
  not see a YAML error that this line or a later one makes (§4, §11.1).

This page documents those differences so you can decide whether `okf-schema`'s
stricter model fits your use case.

The rules themselves, written for agents, are in the
[OKF-schema specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-schema.md).
[OKF-schema](../specifications/okf-schema.md) explains them in plain words.

## Version policy

The tool applies the 0.3 rules to every bundle and still reads bundles written for
0.2 and 0.1. For a bundle that declares 0.2 or earlier, or no version, the
specification says that a consumer MAY apply fallbacks (§12.1). For a version that
a consumer does not know, it says that the consumer SHOULD NOT refuse the bundle
(§12). `okf_version` in the root `index.md` changes only three things for an older
bundle (`"0.1"`, `"0.2"`, or no version): a `sources[].resource` path is also tried
from the bundle root, the other path fields are not checked, and incomplete
provenance gives no new warning. A value the tool does not know (`"0.2.1"`,
`"1.0"`, a typo) gets the warning W24 and the 0.3 rules; the bundle is never
refused. See [Validation codes](validation-codes) for the full table. To move a
bundle to 0.3, follow `skills/okf-schema/references/migrate-to-okf-0.3.md`.

## Frontmatter is validated against JSONSchema

### What the spec says

The OKF spec requires only that every concept have a `type` field (§4.1). The value
can be any string. The text of OKF 0.3 §4.1:
> OKF does not register type values centrally. Consumers MUST accept unknown types.
> Usually, a consumer treats an unknown type as a generic concept.

The spec also permits any additional frontmatter keys beyond the standard fields.
The start of **Extensions**, in OKF 0.3 §4.1:
> Producers MAY add keys at any level, also inside mappings that this specification
> defines (for example a `sources` entry, `generated`, a `verified` entry,
> `executor`, or `attester`). Consumers MUST NOT reject documents that contain
> unknown keys. A producer that modifies an existing file MUST keep the keys that it
> does not know.

### What OKF-Schema does

`okf-schema` treats the `type` field as a **schema selector**. A concept with
`type: concept` is validated against `_schema/concept.schema.yaml` (or `.json`,
`.json5`). Every field in the frontmatter is checked against the schema:

* **Required fields** missing → validation error
* **Wrong types** (e.g., string where integer expected) → validation error
* **Unknown fields** → controlled by the schema's `additionalProperties` setting
  (see [Additional properties are schema-controlled](#vs-spec-additional-properties))

This makes `okf-schema` bundles self-describing and machine-enforceable. The
trade-off is that you must maintain a schema for every concept type you use: in a
bundle that has schemas, a type without one gets the warning W6.

(vs-spec-additional-properties)=

## Additional properties are schema-controlled

### What the spec says

The spec is permissive: producers may add any keys they like, and consumers must
not reject them (§4.1).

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

## Root concepts and attachments

### What the spec says

The OKF spec places no restriction on where concept files live. A bundle may
contain `.md` files at the root level (§3):

```
my_bundle/
├── index.md
├── overview.md          # ← valid in plain OKF
└── tables/
    └── orders.md
```

### What OKF-Schema does

`okf-schema` follows the specification: concept documents may live at the root
or in nested subdirectories (§3). Files that are not Markdown are assets (§3.2):
document validation ignores them, so images and other attachments may live
alongside the concepts that reference them:

```
my_bundle/
├── index.md
├── overview.md
└── assets/
    └── architecture.png
```

In `overview.md`, a standard relative Markdown reference such as
`![Architecture](assets/architecture.png)` is validated as an internal link.

## Relative paths are preferred over bundle-relative paths

### What the spec says

The OKF specification allows both relative paths (`../tables/orders.md`) and
bundle-relative paths (`/tables/orders.md`) for internal links. Both are valid
according to the spec (§6).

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

## `links` and `backlinks` — managed link metadata

### What the spec says

The OKF specification defines cross-linking in §6.1 as standard markdown links
between concept bodies. The relationship is *implicit*: a link from concept A
to concept B exists only in the prose of A. There is no prescribed way to
enumerate outgoing links from a concept's metadata, nor to discover which
concepts point to a given target without scanning every file.

The text of OKF 0.3 §6.1:
> A link from concept A to concept B asserts a *relationship*. The text near the
> link tells the specific kind (references, joins-with, depends-on). The link
> itself does not.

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

1. **Scan** — The concepts are read, and only their links are taken. `index.md`,
   `log.md`, a `.md` file that is not a concept (W19), and any file or folder whose
   name starts with `.` are left out.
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

(vs-spec-stricter)=

## Rules stricter than OKF 0.3

A rule is *stricter* when `okf-schema` reports something that OKF 0.3 accepts or
does not ask for. A code that starts with `E` is an error. A code that starts with
`W` is a warning, which fails the run only with `--strict`.
[Validation codes](validation-codes) gives the detail of each code.

| Code | Reported by okf-schema | OKF 0.3 |
|------|------------------------|---------|
| E4 | The frontmatter breaks the project's own schema. This includes an unknown key when the schema sets `additionalProperties: false`, and a single value where the schema wants a list | No schema language; unknown keys are never a reason to reject (§4.1); one item is accepted as a list of one (§11.2) |
| E8 | Two `sources` entries with the same `id`: footnotes could not tell them apart. This rule is ours | Not stated (§5.1 only calls `id` a stable key) |
| W1 | No `title` or no `description` | Both optional (§4.1) |
| W2 | A Markdown link to a file that does not exist | Accepted, "not malformed" (§6.1) |
| W3 | No `generated.at` | The family is optional (§5), and only `generated.by` is REQUIRED in it (§5.2) |
| W4 | A folder below the bundle root that holds a concept or a `log.md`, and no `index.md` | Optional (§8, §11.2) |
| W5 | Any level-2 heading of `log.md` that is not exactly a date, such as `## Notes` | Only date headings must have the `YYYY-MM-DD` form (§9). For a date in another form, W5 follows OKF |
| W6 | A `type` with no schema, in a bundle that has schemas | Unknown types are accepted (§4.1) |
| W7 | A block-style list in the frontmatter | Any YAML mapping (§4); the examples of §5.1 use block lists |
| W8 | The legacy `timestamp` key | Replaced by `generated.at` (Appendix B.1); an unknown key is accepted (§4.1) |
| W10 | A `verified[].by` in no known actor form. The name before `/` or `:` must start with a letter and hold only letters, digits, `.`, `_` and `-` | Two actor forms, with no limit on these characters (§7) |
| W12 | A footnote whose label is no `sources` id, an ordinary footnote `[^1]` included | Footnotes are part of the body syntax (§4.2); only a footnote that attributes a claim uses a source `id` (§5.1) |
| W13 | A path field that names a missing file. A scope descriptor that holds a `/` or a `.` is read as a path | No rule requires the file to exist, apart from `computation`, which is then missing (§10.3); a scope descriptor is not a path (§6.2) |

Two stricter rules have no code:

* **A link to the outside stops the command.** A bundle that holds a symbolic link
  or a Windows junction whose target is outside it is refused with exit code 2.
  `validate`, `list`, `index`, `backlinks`, `lint`, `stats` and the okfkb commands
  refuse such a bundle, and read nothing outside it. The `okfreq` commands that load
  the requirements do the same for a link that leaves `tiers/`. OKF only says not to
  follow it (§3.2) and not to read outside the root (§6).
* **`--strict` makes every warning fail the run**, also for things that §11.2 says
  are no reason to reject a bundle (missing optional fields, unknown types, broken
  links, a missing `index.md`).

### The other codes

The other codes in force are not stricter rules. A code that follows OKF 0.3
reports something that comes from the named section. It does not check every rule
of that section, as the known cases at the top of this page show.

**Follow OKF 0.3**: E1 (§4, §11.1), E3 (§8 and §9), W9 (§4.2), W11 and W16 (§5.5),
W18 (§9), W19 (§3.2), W20 (§5.1, §11.2), W21 (§5.2, §11.2), W22 (§5, §5.2),
W23 (§5.4), W24 (§12).

**About the tool's own features or arguments, not about OKF**: E0, E10, E11, W0,
W14, W15, W17, I1.

E3 on a `log.md` follows the specification: §9 says that `log.md` has no
frontmatter. A file that is not a concept (W19) is a warning, not an error. It is
left out of the relations of the bundle.

## Differences kept on purpose with OKF 0.3

* **Path fields are not graph edges.** The specification lets fields such as
  `resource`, `computation` and `superseded_by` hold a path (§6.2), and makes a path
  field that resolves to a concept an edge of the bundle graph (§6.4). `okf-schema`
  resolves and checks these fields (W13), but `graph`, `backlinks` and the `links`
  written by `lint` still follow the Markdown links of the body only.
* **Attested Computation rules are not checked yet.** `computation`, `executor` and
  `attester` paths are checked like other path fields; their other rules are not.
* **`replaced_by` is our extension.** OKF 0.3 gives `superseded_by` one path, with
  `status: deprecated` (§5.4). `okfkb` and `okfreq` write the other replacements in a
  list, `replaced_by`, and never rewrite a link to it.
* **`okfkb` and `okfreq` treat a file that is not a concept in their own way.**
  `okfkb validate` prints W19 without failing on it; `okfreq` keeps its error for a
  `.md` under `tiers/` with no frontmatter.

The duplicate `sources` id (E8), the link to the outside and the warning W19 are
explained in [Rules stricter than OKF 0.3](#vs-spec-stricter).

This project's [requirements report](requirements-report.md) shows these differences of
`okf-schema` under the scope `core`, which follows OKF 0.3.

## Summary of differences

| Aspect | OKF Spec | OKF-Schema |
|--------|----------|------------|
| `type` field | Required, any string | Selects a schema in `_schema/`. A type with no schema is accepted with the warning W6, given only when the bundle has schemas |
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

## See also

- [Design Principles](../explanation/design-principles) — the principles that motivate these differences.
- [Why an Opinionated Knowledge Base?](../explanation/okfkb-choices) — how opinionation works in practice.
- [Write a Custom Schema](../how-to/write-custom-schema) — authoring schemas that enforce these constraints.
- [Getting Started](../tutorials/getting-started) — tutorial covering bundle creation and validation.
