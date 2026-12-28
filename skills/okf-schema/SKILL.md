---
name: okf-schema
description: 'Validate, lint, and manage OKF (Open Knowledge Format) bundles using the okf-schema CLI and Python API. Use when the user mentions OKF validation, validate a knowledge bundle, check OKF conformance, lint frontmatter, OKF schema validation, bundle integrity, broken links in OKF, or wants to initialize or manage an OKF bundle structure. Also use for okf-schema CLI commands, JSONSchema validation of OKF concepts, or formatting OKF frontmatter.'
metadata:
  keywords: [okf, open-knowledge-format, okf-schema, validator, lint, frontmatter, markdown, jsonschema, knowledge, knowledge-base, knowledge-bundle, bundle-validation]
  url: https://github.com/gsemet/okf-schema
---

# okf-schema

**okf-schema** is a CLI tool and Python library for working with **OKF (Open Knowledge Format)** bundles — validating frontmatter metadata against JSONSchema, formatting while preserving comments, key order, and quote styles, and managing bundle structure.

## Overview

## Progressive references

Keep this entrypoint as the first read, then load only the reference that
matches the task:

| Need | Read |
|---|---|
| Current OKF contract (0.3) | [OKF v0.3](references/okf-v0.3.md) |
| Move an older bundle to 0.3 | [Migrate to OKF 0.3](references/migrate-to-okf-0.3.md) |
| Older OKF contracts | [OKF v0.2](references/okf-v0.2.md), [OKF v0.1](references/okf-v0.1.md) |
| Source-content conversion | [Conversions guide](references/conversions.md) |

## Agent configuration directory precedence

When project instructions or agent configuration are expected under `.agents/`,
resolve the directory in this order:

1. Use `.agents/` when it exists.
2. Otherwise use `.github/` as the fallback.

Never prefer `.github/` over an existing `.agents/` directory, and do not create
both locations for the same configuration.

[OKF (Open Knowledge Format)](./references/okf-v0.3.md) is a markdown-based knowledge format where each concept is a markdown file with YAML frontmatter. An OKF bundle is valid if it follows the structural rules defined in the OKF specification: reserved files (`index.md`, `log.md`), YAML frontmatter delimiters, relative markdown links, and so on.

`okf-schema` is a **validator and toolkit layered on top of OKF**. It does not change the OKF format; it adds:

- **JSONSchema validation** of frontmatter via auto-discovered `_schema/` definitions
- **Bundle integrity checks** (broken links, missing `index.md`, malformed `log.md`, reserved-file violations)
- **Linting** of frontmatter: converts block-style lists to inline while preserving inline and block comments, key order, custom quotes, nested lists and unknown keys, and rewriting only the lines of the keys it changes. It prints every error and warning it could not fix, with the change to make
- **OKF 0.3 provenance/trust/lifecycle** validation (W3, W8-W13, W16, W20-W24)
- **Version policy**: 0.3 is the target. Bundles that declare `okf_version: "0.2"`, `"0.1"` or nothing are still read with the 0.3 rules (three differences: a `sources[].resource` path is also tried from the bundle root, the other path fields are not checked, no `W22` and no unreadable-`at` part of `W21`). An unknown version (`"0.2.1"`, `"1.0"`, a typo) gives `W24`; the bundle is never refused. To move an older bundle to 0.3, follow the [migration guide](./references/migrate-to-okf-0.3.md)
- **Bundle boundary**: a file or directory below the bundle root whose real path is outside it (a symbolic link or junction, `_schema/` included) is refused by every command that reads the bundle: `Error: Concept path is outside the bundle: PATH (bundle: BUNDLE)`, exit code **2**, nothing written, nothing outside read. Copy the content into the bundle or remove the link
- **Bundle management** via CLI and Python API: init, list, show, trust, stats, index

In other words: **all `okf-schema` bundles are OKF bundles, but not all OKF bundles need `okf-schema`.** You can author plain OKF without schemas, then opt into validation later by adding a `_schema/` directory.

## OKF at a Glance

If you are new to OKF, here are the essentials:

- **Bundle** — A directory tree of `.md` files. The unit of distribution.
- **Concept** — One markdown file = one unit of knowledge. Must have YAML frontmatter with a non-empty `type` field.
- **Reserved files** — `index.md` (directory listing, no frontmatter except at bundle root) and `log.md` (change history, bundle root only).
- **Links** — Standard markdown links between concepts. Broken links are permitted by the spec.

The conformance rules every OKF bundle must satisfy:
1. Every concept has parseable YAML frontmatter with a non-empty `type` field. A `.md` file with no frontmatter or no `type` is not a concept (an annex, a `README.md`): it gets `W19` and is left out of the bundle's relations.
2. Reserved files follow their defined structure when present.
3. A link that leaves the bundle is not followed.

For current lifecycle, provenance, and trust details, see
[OKF v0.3](./references/okf-v0.3.md). The
[OKF v0.2](./references/okf-v0.2.md) and [OKF v0.1](./references/okf-v0.1.md)
references document the older rules and the legacy metadata used during migration.
Trust uses only current `verified` events (an event with `by`, a readable `at`, not
older than `generated.at`); a date alone is the start of that day in UTC; a
`stale_after` that cannot be read is never shown as fresh (`stale: malformed`,
`[STALE?]`).

## Installation

Install or upgrade the Python CLI tool with `uv`. It requires Python 3.12 or later:

```bash
uv tool install okf-schema
uv tool upgrade okf-schema
```

This tool installation exposes the `okf-schema`, `okfkb`, and `okfreq` console
commands. It is separate from installing agent skill folders: use
`okf-schema install-skills` to copy the packaged `okf-schema` skill into an
agent's skills directory.

## Quickstart

```bash
# Initialize a new OKF bundle
okf-schema init my-bundle

# Create a new concept (it prints a reminder that generated.by is empty)
okf-schema new --path my-bundle --name concepts/architecture --type concept --title "Architecture"
# Edit the file: set generated.by to the author (human:<id> or <producer>/<version>) and write description

# Validate the bundle
okf-schema validate --path my-bundle
# Or with a strict mode that treats warnings as errors
okf-schema validate --path my-bundle --strict

# Lint frontmatter
okf-schema lint --path my-bundle

# Find backlinks to a concept (extension is optional)
okf-schema backlinks --path my-bundle concepts/react-pattern
```

## Create a Bundle

Step-by-step workflow to build a conformant bundle from scratch:

```bash
# 1. Initialize the bundle directory
okf-schema init my-bundle

# 2. Add concepts
okf-schema new --path my-bundle --name metrics/mrr --type Metric --title "Monthly Recurring Revenue"
okf-schema new --path my-bundle --name metrics/churn --type Metric --title "Monthly Churn Rate"

# 3. Edit the generated files, then regenerate indexes.
#    `new` writes `generated.at` and leaves `generated.by: ''` (it prints a reminder on stderr).
#    Fill `generated.by` with the author (`human:<id>`, `<producer>/<version>`) and write the
#    `description`; never invent an author you do not know. Until then `validate` reports W22
#    and `--strict` fails.
okf-schema index --path my-bundle

# 4. Lint frontmatter for compactness
okf-schema lint --path my-bundle

# 5. Validate strictly before shipping
okf-schema validate --path my-bundle --strict
```

## CLI Reference

| Subcommand | Description |
|-----------|-------------|
| `init <name>` | Create a new OKF bundle directory structure; its `_schema/_base.schema.yaml` describes `generated`, `verified`, `status` (`draft`, `stable`, `deprecated`), `stale_after` and `sources`, not `timestamp` |
| `new --path <dir> --name <name>` | Create a new concept file with frontmatter template, including `generated.at` (now, UTC) and `generated.by: ''` to fill in; prints a reminder on stderr, exit 0, kept by `--quiet` |
| `validate --path <bundle>` | Validate bundle structure and frontmatter |
| `validate --path <bundle> --strict` | Validate and treat warnings as errors |
| `lint --path <bundle>` | Lint frontmatter: convert block-style lists to inline (nested lists are never flattened, unchanged lines keep their bytes), then print every error and warning left, as `validate` would |
| `list --path <bundle>` | List all concepts in a bundle |
| `show --path <bundle> <concept>` | Print a concept file exactly as stored (not reformatted, not validated, no trust line); `.md` is optional; names start from the bundle root (a leading `/` is allowed); paths and symlinks leaving the bundle are refused (exit 2) |
| `trust --path <bundle> <concept>` | Print `trust: <tier>` (`unverified`, `machine-confirmed`, `human-reviewed`, from `verified`) and `stale: true` once `stale_after` is reached; exit 0 for every tier; a file that is not valid UTF-8 is refused (exit 2); a value that cannot be read gives `E1` on stderr and `trust: unverified` (exit 0); writes nothing |
| `index --path <bundle>` | Maintain one zone (between `<!-- okf:index:start -->` and `<!-- okf:index:end -->`, each alone on its line) in each `index.md`; everything outside it is never changed, so write your own text outside the zone, never inside it, and a new zone goes at the end of a file that has none. Warns on stderr (also with `--quiet`) about outside list entries that reach no concept, and skips (file untouched) an index whose comments are unpaired, repeated, reversed or hidden by an unclosed fence. Uses schema `title` and `x-okf-summary` for richer headings and descriptions when a directory contains a single concept type. Entries in the zone are rebuilt at each run, so text edited there is replaced: a concept entry shows the `description` of the concept (on one line; none when it has none), a subdirectory entry the schema summary or else the whole introduction before the first list of the subdirectory `index.md` (links rewritten, cut at 120 characters; never a list entry or heading), else a generic sentence. To change an entry, edit the concept or the introduction (or the schema `x-okf-summary`), never the entry; own words go outside the zone |
| `stats --path <bundle>` | Show bundle statistics. Broken links are counted in concept bodies as W2 counts them (`#...` anchors ignored, paths percent-decoded) |
| `backlinks --path <bundle> <target>...` | List concepts that link to the given target(s) |

Global options: `--version`, `--verbose` (`-v`), `--quiet` (`-q`).

### A file that cannot be read

A `.md` file that is not UTF-8, or whose frontmatter holds a value that cannot be read (the date
`2026-13-45`, the time `2026-01-01T25:00:00`), gives `E1` with the path, the cause and the fix.
Save the file as UTF-8, or correct the value; do not rewrite a file from a guess of its encoding
(a file written by `>` in Windows PowerShell 5.1 is UTF-16). No command changes such a file.

| Command | Result | Exit code |
|---|---|---|
| `validate`, `validate-md` | `E1`, the other files are checked | 1 |
| `lint` | `E1`, the other files are linted | 0 |
| `lint --check`, `--diff` | `E1`, nothing written | by the pending changes |
| `list`, `index` | `E1`; the file is listed or indexed by its file name | 0 |
| `stats`, `backlinks` | `E1`; the file counts as a concept; the links that can be read | 0 |
| `trust` on that file | not UTF-8: one `Error:` line. Value: `E1` and `trust: unverified` | 2, or 0 |
| `show` | the stored bytes, as for any file | 0 |

Every command of the table that prints `E1` prints it on stderr, the two `validate` included, so
`--format json` still parses. A root `index.md` with a value that cannot be read is `W25`; on
another `index.md` or a `log.md` it is `E3`. A schema file in `_schema/` with either fault gives
`W17` with the cause.

## Why schemas declare file links

A parser reading frontmatter sees only a `string` or an `array` of strings. It
cannot safely tell whether `design: ../design/export.md` is a file to open or
ordinary text, and it cannot tell whether every item in `attachments`
is a file reference without relying on property names. `x-okf-link` makes that
meaning explicit for parsers, editors, and other consumers while preserving
ordinary JSON Schema value types.
Use the base API for all layers: `validate_bundle(..., check_links=True)` or
`check_file_links` from `okf_schema.api` for already-parsed frontmatter. KB and
requirements bundles apply this shared contract; they do not define it.

Use `inspect_file_links` from `okf_schema.api` when an agent or editor needs to
navigate valid values as well as report invalid ones. It returns one structured
`FileLinkResult` per applicable annotated value, including `resolved_path`,
parsed query/fragment/label components, array identity, and a `valid`,
`invalid`, or `unavailable` status. Use `check_file_links` when only
`FileLinkDiagnostic` errors and warnings are needed. Neither API scans marker
lines or proves implementation or test execution; `basename_marker` and
`id_marker` remain advisory metadata for downstream consumers.

For example, this schema describes one scalar link and two different kinds of
link lists:

```yaml
properties:
    design:
        type: string
        x-okf-link: {resolution: document-relative, syntax: plain}
    attachments:
        type: array
        items:
            type: string
            x-okf-link: {resolution: project-relative, syntax: plain}
    related_notes:
        type: array
        items:
            type: string
            x-okf-link: {resolution: filename-stem, syntax: wikilink}
```

The matching frontmatter can then be consumed without guessing:

```yaml
design: ../design/export.md
attachments:
    - reports/export.csv
    - reports/summary.pdf
related_notes:
  - '[[Export-design#Decisions|Export design]]'
```

A consumer can open `design` relative to its document, resolve each
`attachments` item from the project root, and navigate the
`related_notes` wikilink by its Markdown filename stem. The values remain a
string and a list of strings; the annotation supplies the missing semantics.

Keep the annotation on the scalar string schema, or on an array's string
`items` schema for a list of links. Do not infer file-link semantics from
property names or path-like values.

An annotation may include optional navigation hints:

```yaml
x-okf-link:
    resolution: project-relative
    syntax: plain
    basename_marker: '@implements_req'
    id_marker: id
```

`basename_marker` records a marker prefix a consumer can search in the resolved
file; `id_marker` names the frontmatter field supplying the marker identity,
normally `id`. A basename is the filename without its extension. An editor can
use these hints to find `@implements_req <id>` or `@tests_req <id>` and open
directly at that line. These are advisory `x-okf-link` metadata, not standard
JSON Schema keywords: file-link checking resolves the target file but does not
validate marker locations or test results.

Consumers may also define presentation hints such as
`tooltip_shows_fields`, `preview_shows_fields`, and `show_line_number`. These
are advisory metadata for editors and navigation tools; the generic checker
does not render tooltips, previews, or line-number UI.

### Projections for plain OKF consumers

OKF reads relations only as Markdown links in the body and lifecycle only from
`status` (`draft | stable | deprecated`). A schema declares how richer metadata is
projected onto them; `okf-schema lint` (and `okfkb update`) maintains the result:

- `link-projection: <label>` inside `x-okf-link` turns each value of the field into
  a link in a generated `### Links` section at the end of the body, between
  `<!-- okf:links:start -->` and `<!-- okf:links:end -->`: one group per annotated
  field, in schema order, base schema first. Unresolved values stay as code. Only
  `filename-stem`, `bundle-relative` and `bundle-relative-stem` may be projected.
- `x-okf-status-projection: {<value>: draft|stable|deprecated, ...}` on a lifecycle
  property generates `status` right after it; every `enum` value needs a mapping.

Never edit the generated section or `status` by hand; change the source field or
the annotation and run `okf-schema lint`. `lint --no-link-projection` skips them,
`lint --check` fails when they are stale, and `lint --links` ignores the section
when it rebuilds `links`/`backlinks`. A malformed annotation is reported as `E11`.

Both `resolution` and `syntax` are required. Resolution is `document-relative`
(from the Markdown file's parent), `bundle-relative`, `bundle-relative-stem`, `project-relative`, or
`filename-stem` (case-sensitive Markdown basename without `.md`). Syntax is
independently `plain` or `wikilink`; wikilinks may contain heading/block
fragments and labels, but only the file target is checked. Exact paths keep
their extensions.
Use `bundle-relative-stem` for a precise extensionless Markdown path:
`observations/cache-run` resolves only to `<bundle>/observations/cache-run.md`.
It preserves folders and dots and does not search for a matching basename.

Checking is opt-in: `okf-schema validate --path BUNDLE --check-links
--project-root PROJECT`. `validate-md` also accepts `--bundle-root BUNDLE`.
Project roots use explicit input, then the containing Git root, never the
working directory or editor workspace. The CLI searches stems only in the
bundle: missing or duplicate matches fail; inaccessible candidates and unavailable
roots produce explicit `W15` skips, not proof of a valid target. Missing exact
targets, malformed annotations, and rooted escapes produce `E10`. Do not let
bundle/project-relative paths escape their roots, including through symlinks;
document-relative `../` is allowed. Normal validation remains unchanged.
New generic scaffolds annotate `links` and `backlinks`. Existing schemas and
bundles are not migrated; read local schemas rather than assuming annotations
are present. Use the `okfkb` and `okfreq` skills for their applied defaults.

## Knowledge Base Navigation (`okfkb`)

For opinionated knowledge-base bundles (created with `okfkb init`), four extra
commands expose the KB as agent-native **navigation tools** — pull the right
granularity instead of loading whole tier folders. `okfkb <cmd>` and
`okf-schema kb <cmd>` are equivalent.

| Command | Description |
|---------|-------------|
| `okfkb search TEXT [PATH]` | Ranked keyword search (titles, tags, type, context, body). Options: `--tier` (repeatable), `--limit`, `--format table\|json\|paths`. |
| `okfkb get ID [PATH]` | Exact fetch of one node by id/path/stem. Options: `--format md\|json\|frontmatter`. |
| `okfkb read TIER [PATH]` | Read a whole stable tier at once. Options: `--status`, `--format md\|frontmatter\|titles`. |
| `okfkb query EXPR [PATH]` | Structured query (filter DSL + graph traversal). Options: `--limit`, `--format table\|json\|paths`. |

**`query` — filter DSL** (flat frontmatter, space-separated terms, ANDed):

```bash
# key:value (equals) or key:<op>value where <op> is >= <= > < != ~
okfkb query "type:finding confidence:>=high tag:pll status:active"
okfkb query "type:concept title:~boot since:2026-07-01"
```

Confidence is ordinal (`low` < `medium` < `high` < `confirmed`) so `>=high` works.
Special keys: `type`/`tier`, `tag`, `since`/`until` (timestamp bounds).

**`query` — arrow traversal** (pocket-Cypher over `links`/`backlinks`/`derives_to`):

```bash
# -> follows links, <- follows backlinks, ^ follows computed derivation products
okfkb query "finding[tag=pll,confidence=high] ^ concept ^ principle"
okfkb query "concept[title~boot] -> playbook"
okfkb query "finding[status=active] ^ concept"
```

**Navigation convention — stop when sufficient.** Start at the highest tier that can
answer (`read principles` / `read concepts`), descend to `findings` only when the
higher tiers are insufficient, and stop once you have enough evidence. Do not load
whole tier folders when a `query` or `get` would do.

KB authoring commands: `okfkb init`, `okfkb install-skills`, `okfkb new-finding`,
`okfkb update`, `okfkb validate`. See the
[KB Commands Reference](../../docs/source/reference/kb-commands.md) for full details.

## Python API

```python
from okf_schema.api import validate_bundle, lint_bundle, list_bundle

# Validate
report = validate_bundle("path/to/bundle")
print(f"Conformant: {report.is_conformant}")
for err in report.errors:
    print(f"ERROR [{err.code}] {err.message}")

# Lint (convert block lists to inline; nothing else is rewritten)
results = lint_bundle("path/to/bundle", check=True)
for r in results:
    if r.changed:
        print(f"Would lint: {r.path}")

# List concepts
concepts = list_bundle("path/to/bundle")
for c in concepts:
    print(f"{c.path} ({c.type}): {c.title}")
```

## Validation Rules

### Errors (E0, E1, E3, E4, E8, E10, E11)

E2, E5, E6, E7 and E9 are retired in OKF 0.3 (no current code uses them): a file with no frontmatter or no `type` is `W19`, a nested list is accepted (as is a `log.md` below the root), a missing `generated.at` is `W3`, an incomplete `verified` entry is `W21`.

| Code | Rule | Description |
|------|------|-------------|
| E0 | Bundle path | Bundle validation target is not a directory |
| E1 | Readable file | The file is UTF-8 (`index.md` and `log.md` too); frontmatter that is present is valid YAML with values that can be read. Save the file as UTF-8, correct the value, or fix the YAML |
| E3 | Reserved file frontmatter | Only bundle-root `index.md` may have frontmatter; `log.md` must not |
| E4 | Schema validation | Frontmatter must validate against its type's JSONSchema |
| E8 | Duplicate source id | Two entries of `sources` share an `id` (a source with no `resource` is `W20`) |
| E10 | Annotated file link | Opt-in file target or annotation is invalid, ambiguous, or escapes its declared root |
| E11 | Projection annotation | A `link-projection` is empty or leaves the bundle, or an `x-okf-status-projection` maps to a non-OKF status or misses an `enum` value |

### Warnings (W0–W28)

| Code | Rule | Description |
|------|------|-------------|
| W0 | Standalone input | A `validate-md` input path is not a file |
| W1 | Missing recommended fields | `title` or `description` is missing or empty |
| W2 | Broken cross-links | Internal markdown link in a concept, an `index.md` or `log.md` points to a non-existent file. `#...` anchors are ignored (not verified) and the path is percent-decoded before the check; the target is reported as written |
| W3 | Missing provenance timestamp | No readable `generated.at` (or legacy `timestamp`) in frontmatter; the only code for this |
| W4 | Missing `index.md` | Directory with markdown files has no `index.md` |
| W5 | Non-ISO date heading | `log.md` date heading is not exactly `YYYY-MM-DD`; put a topic in a `### Topic` sub-heading |
| W6 | Missing schema | No schema found for the concept's `type` |
| W7 | Block-style lists | Frontmatter lists should use inline notation (e.g. `tags: [a, b]`) to keep frontmatter compact; nested lists are left as they are |
| W8 | Legacy timestamp | Migrate `timestamp` to `generated.at` with `okf-schema lint` |
| W9 | Legacy citations section | Move citations into `sources` and use footnotes |
| W10 | Actor syntax | A `verified[].by` actor is not `<producer>/<version>`, `human:<id>`, `process:<id>`, `team:<id>` or `<prefix>:<identifier>`; it still counts as machine-confirmed |
| W11 | Stale content | `stale_after` (ISO 8601 datetime with UTC offset, or bare date) is in the past |
| W12 | Source footnote | A body footnote has no matching `sources[].id` |
| W13 | Path field | A path field (`sources[].resource`, and in 0.3 bundles `resource`, `computation`, `executor.resource`, `attester.resource`, `superseded_by`) names a file that does not exist; `/` starts at the bundle root, any other path at the file's directory; a path leaving the bundle is never tested |
| W14 | KB derivation graph | Authored derivation paths are invalid or computed `derives_to` is stale |
| W15 | Skipped file-link check | Opt-in target checking lacks a root or filesystem access prevents inspection |
| W16 | Unparseable `stale_after` | Value is not an ISO 8601 datetime with UTC offset (or bare date), so W11 cannot run; fix or remove it |
| W17 | Unusable schema file | `schema file '<name>' cannot be parsed: <reason>`: syntax error, not UTF-8, a value that cannot be read, unreadable, or not a mapping; the type has no schema |
| W18 | Log order | `log.md` date headings repeat or are not newest first; `lint --check` fails on W5 and W18 |
| W19 | Not a concept | A `.md` file has no frontmatter, or no `type`: an annex (`README.md`, notes); it is left out of the relations. Not a failure for `okfkb validate` |
| W20 | Source without resource | A `sources` entry has no `resource` |
| W21 | Incomplete `verified` entry | A `verified` entry has no `by` or no `at` (in 0.3 bundles also an `at` that cannot be read); the event is ignored by the trust tier |
| W22 | Incomplete `generated` | 0.3 bundles only: `generated` has no `by` (or an empty one), or an `at` that cannot be read (a missing `at` is `W3`). A concept just made by `okf-schema new` has it until you set `by` |
| W23 | `superseded_by` misused | `superseded_by` is a list or an old single ID, or is set without `status: deprecated`. For a list the message shows each item (title, description, state) and the `superseded_by` / `replaced_by` lines to paste for each choice; never pick the main replacement without the user when the items differ in kind |
| W24 | Unknown `okf_version` | The root `index.md` declares a version that is not `0.1`, `0.2` or `0.3`; reported once; the bundle is still read as 0.3 |
| W25 | Unreadable root frontmatter | The frontmatter of the root `index.md` is invalid YAML (a duplicate key included), not a mapping, holds a value that cannot be read, is never closed or follows a byte order mark; all its keys, `okf_version` included, are ignored. The message gives the fix |
| W26 | Frontmatter line | A line that opens or closes the frontmatter is not exactly `---` (`----`, `---text`, trailing spaces); write `---` alone |
| W27 | Index without section | An `index.md` of a folder with concepts has no heading with a link below it; `okf-schema index` writes the list (add the heading by hand above existing text) |
| W28 | Log without date heading | A `log.md` has entries and no date heading: no heading, of any level or underlined, is exactly a `YYYY-MM-DD` date; write `## YYYY-MM-DD` |

`W25` to `W28` say that the bundle does not follow OKF 0.3. They fail `validate --strict`
only; `okfkb validate` prints them without failing.

### Informational (I1)

| Code | Rule | Description |
|------|------|-------------|
| I1 | Empty schema file | `schema file '<name>' is empty`: empty or comment-only file; the type has no schema. Shown as `INFO`, never fails validation, even with `--strict` |

An I1 or W17 file means a type is unchecked, not that its documents are valid.
Tell the user which file to fill or fix; do not invent its content (see Guardrails).

## Recommended Workflows

### Shipping a bundle
Run these three commands in order and fix all warnings before packaging:
```bash
okf-schema index --path <bundle>    # update the zone of each index.md
okf-schema lint --path <bundle>     # convert block lists to inline for compact frontmatter
okf-schema validate --path <bundle> --strict # check structure, schema, and links; fail on warnings
```
`index` rewrites only the zone between `<!-- okf:index:start -->` and `<!-- okf:index:end -->`, and prints `Warning:` lines on stderr: for an entry that reaches no concept, fix or remove the entry; for broken zone comments, repair them (one start, one end, in order); for an unclosed fenced code block, close it.

Only zip or distribute the bundle once `validate --strict` reports zero errors **and** zero warnings.

### Iterative authoring
1. Create or edit concepts.
2. Run `okf-schema validate --path <bundle>` to catch structural issues early.
3. Use `okf-schema lint --path <bundle> --check` to preview changes before applying them.
4. Use `okf-schema backlinks --path <bundle> <concept>` to see which concepts reference a target before editing it.
5. Fix errors, then re-validate.

### Schema development
1. Place `.schema.json`, `.schema.json5`, or `.schema.yaml` files in a `_schema/` directory inside the bundle root.
2. Add `title` and `x-okf-summary` to each schema for richer `index.md` generation.
3. Run `okf-schema validate --path <bundle>` — schemas are auto-discovered.
4. Iterate on schema definitions; JSON5 allows comments and trailing commas.
5. A new empty schema file reports `I1`; a syntax error reports `W17` with the file name and parser error.

## Guardrails

1. **Never invent schema fields.** If a type lacks a schema, report a W6 warning — do not hallucinate constraints.
2. **Preserve unknown frontmatter keys.** OKF allows extensions; the linter and validator must not strip them.
3. **Preserve frontmatter presentation.** The linter uses ruamel.yaml round-trip mode; comments, key order, custom quotes, and unknown keys must survive.
4. **Broken links are permitted by spec.** Report them as W2 warnings, not errors, unless `--strict` is used.
5. **Don't impose taxonomy.** Type values are free-form strings; okf-schema validates structure, not semantics.
6. **Ask before assuming bundle scope.** If the user mentions a bundle but no path, ask for the directory location.

## Output Format

When reporting validation results or presenting a bundle, use this structure:

1. **Directory tree** showing the bundle structure.
2. **Validation report** with errors and warnings grouped by code.
3. **Conformance verdict**: "Bundle is OKF conformant ✅" or "Bundle has N errors, M warnings ⚠️". A bundle with `W25` to `W28` does not follow OKF 0.3: never call it conformant.

Example:
```
my-bundle/
├── index.md
├── _schema/
│   └── metric.schema.json
└── metrics/
    ├── mrr.md
    ├── notes.md
    └── churn.md

Validation: 1 error, 3 warnings
- E4: metrics/mrr.md — schema validation failed
- W19: metrics/notes.md — not a concept (no frontmatter)
- W2: metrics/churn.md — broken link to a missing attachment
- W4: metrics/ — directory missing index.md
```

## Parser integration and composed link schemas

`okf_schema.api.inspect_file_links(frontmatter, schema, document_path,
bundle_root=..., project_root=...)` returns successful targets as well as
`invalid` (`E10`) and `unavailable` (`W15`) values. `check_file_links` returns
only diagnostics. `value_identity` is an escaped JSON Pointer (`/a.b` versus
`/a/b`, array `/refs/0`, `~0` for `~`, `~1` for `/`); use it for stable matching.
`field_path` is a human label, not an identity. No headings or marker lines are
parsed and navigation hints remain advisory.

Supported annotation locations are explicit properties, array items/prefixItems,
local refs, allOf, applicable anyOf/oneOf branches and the selected then/else.
Ref siblings jointly constrain applicability. Other schema keywords still
validate normally but do not contribute link annotations; use these supported
locations for links. A malformed null-character path produces E10. Stem indexes
are shared only within one inspection/validation call and refreshed next time,
so moving files cannot leave a persistent global cache stale.
