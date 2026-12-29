# Knowledge Base Commands

The `kb` subcommand group (also available as the standalone `okfkb` command) provides tools
for managing OKF knowledge-base bundles — an opinionated bundle type designed for
agent-facing experimental findings.

```bash
okfkb init [PATH]              # Scaffold a new knowledge base
okfkb install-skills [PATH]    # Install skills and guidelines
okfkb new-finding [PATH]       # Record a new Finding
okfkb update [PATH]            # Regenerate indexes and lint frontmatter
okfkb validate [PATH]          # Validate bundle (strict mode; W19, W25-W28 do not fail)
okfkb search TEXT [PATH]       # Ranked case-insensitive substring search
okfkb get ID [PATH]            # Exact fetch of one node by id/path
okfkb read TIER [PATH]         # Read a whole stable tier
okfkb query EXPR [PATH]        # Structured query (filter DSL + graph traversal)
```

`okfkb` is a standalone alias; `okf-schema kb <cmd>` and `okfkb <cmd>` are strictly equivalent.
Both write standard output and standard error as UTF-8, also when they are redirected on
Windows.

## `okfkb init`

Scaffold a canonical knowledge-base folder layout with 9 content directories,
10 schema YAML files, `index.md`, and `log.md`.

```bash
okfkb init [PATH]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | — | `.` (current directory) | Destination directory for the new knowledge base. |

| Option | Description |
|--------|-------------|
| `--force` | Overwrite an existing non-empty directory. |

**Scaffolded layout:**

```
<PATH>/
├── _schema/
│   ├── Base.schema.yaml
│   ├── Concept.schema.yaml
│   ├── Experiment.schema.yaml
│   ├── Finding.schema.yaml
│   ├── Playbook.schema.yaml
│   ├── Principle.schema.yaml
│   ├── Reference.schema.yaml
│   ├── Structure.schema.yaml
│   ├── Hypothesis.schema.yaml
│   └── Outcome.schema.yaml
├── concepts/
├── experiments/
├── findings/
├── playbooks/
├── hypotheses/
├── outcomes/
├── principles/
├── reference/
├── structures/
├── index.md
└── log.md
```

The root `index.md` already holds its marked zone, so `okfkb update --check` passes on a
new knowledge base. With `--force` over a folder that holds concepts, run `okfkb update`
next: it writes the zone and the index of each folder.

The same scaffold is available through the `--pattern` flag on `okf-schema init`:

```bash
okf-schema init my-kb --pattern kb
```

## `okfkb install-skills`

Deploy the bundled `okfkb-record-findings` and `okfkb-distill` skills, plus the
`knowledge-base.guidelines.md` guideline, into a target project directory.
Patches or creates `AGENTS.md` to reference the installed guideline.

```bash
okfkb install-skills [PATH]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | — | `.` (current directory) | Target project root. |

| Option | Description |
|--------|-------------|
| `--force` | Overwrite existing skill/guideline files (default: skip). |

**Install behaviour:**

- Detects whether `PATH/.agents/` or `PATH/.github/` exists; prefers `.agents/`; falls back
  to `.github/`; creates `.agents/` if neither exists.
- Copies skills to `<base>/skills/` and the guideline to `<base>/guidelines/`.
- Existing files are skipped (with a warning) unless `--force` is passed.
- `AGENTS.md` patching is always idempotent — the guideline reference is never duplicated.

## `okfkb new-finding`

Record a new empirical Finding in the KB bundle at PATH. Generates a timestamped,
schema-valid markdown file under `PATH/findings/` with the filename pattern
`YYYY.MM.DD-HH.MM-<slug>.md`.

```bash
okfkb new-finding [PATH] --title TEXT [OPTIONS]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `--title`, `-t` | **yes** | — | Short human-readable title. |
| `--description`, `-d` | no | *(title)* | One-line summary (defaults to title). |
| `--confidence`, `-c` | no | `low` | Confidence level: `low`, `medium`, `high`, or `confirmed`. |
| `--context` | no | `"No additional context recorded."` | Background and assumptions at recording time. |
| `--tags` | no | *(empty)* | Comma-separated keyword tags. |

**Example:**

```bash
okfkb new-finding my-kb/ \
  --title "Cache eviction too aggressive" \
  --confidence medium \
  --context "Observed under 500 RPS load; eviction rate 3× higher than expected." \
  --tags "cache,performance,memory"
```

**Generated file** (`my-kb/findings/2026.07.04-14.30-cache-eviction-too-aggressive.md`):

```yaml
---
type: Finding
title: Cache eviction too aggressive
description: Cache eviction too aggressive
confidence: medium
context: Observed under 500 RPS load; eviction rate 3× higher than expected.
generated:
  at: 2026-07-04T14:30:00Z
  by: bot:okf-schema
tags: [cache, performance, memory]
links: []
backlinks: []
kb_status: active
---

# Finding: Cache eviction too aggressive

## Observation

<!-- Describe what you observed. -->

## Evidence

<!-- Add supporting evidence, logs, or test results. -->

## Implications

<!-- What does this mean? What should change? -->
```

**Filename convention:** The slug is derived from the title by lower-casing, replacing non-alphanumeric
runs with `-`, and truncating at 60 characters. `generated.at` uses the current UTC time.

## `okfkb update`

Update the marked zone of every `index.md` and lint frontmatter in a knowledge
base; text you wrote outside the zone is never changed. The descriptions in the
zone come from the concepts at each run and replace text edited there. Warnings about entries
that reach no concept, and indexes skipped for broken zone comments, are printed
on stderr as `Warning: <path>: ...` (see `okf-schema index`).
This is equivalent to running `okf-schema index` followed by `okf-schema lint`
— the recommended workflow after editing concepts. It then prints every error and
every warning it did not fix (the findings of `okfkb validate` without
`--check-links`), each with the change to make. `--check` and `--diff` write
nothing, so they print what validation reports on the files as they are; these
findings do not change the exit code. A nested list is never flattened and unchanged lines keep their
bytes. A `.md` file that is not a concept (W19) never gets `links`, `backlinks` or
`derives_to`.

A {ref}`file that cannot be read <e1-unreadable-file>`
(not UTF-8, or a frontmatter value such as the date `2026-13-45`) gives `E1` on the
error stream. It is left as it is, byte for byte, the other files are updated, and the
exit code follows the pending changes, as without it. An `index.md` that is not UTF-8
is counted as `skipped`. A KB schema `_schema/Base.schema.yaml` that cannot be read
gives `W17`; the derivations are then not computed and `derives_to` is left as written.

Links to a concept with `status: deprecated` and a `superseded_by` path are
rewritten to that path. A `superseded_by` that is a list, missing or outside the
bundle leaves the links as they are and is printed as deferred, with its reason. A
deprecated concept with no `superseded_by` is simply retired. `replaced_by` is never
used to rewrite a link.

```bash
okfkb update [PATH]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|--------|-------------|
| `--check` | Name each index and each file that would change, without modifying files; exit 1 when anything would. |
| `--diff` | Show the unified diff of each index, rewritten link and linted file, without modifying files; exit 0. |
| `--links` / `--no-links` | Update `links` and `backlinks` frontmatter fields (default: `--links`). |

**Example:**

```bash
okfkb update my-kb/
okfkb update my-kb/ --check
```

**Output:**

```
Index: 2 updated, 1 created, 5 unchanged, 0 skipped
Linted: concepts/test.md
Linted 1 file(s).
```

### Preview with `--check` and `--diff`

Neither option creates, changes or removes a file or a folder; with both, `--diff`
applies. The `Index:`, `Warning:` and `Superseded links ...` lines are the ones the
real run would print from the files as they are.

`--check` exits 1 when an index would be created or updated, a link to a superseded
concept rewritten, or a file linted. Otherwise it prints
`All files are properly linted.` and exits 0, as after a real `okfkb update`. An
index that is skipped is not a change. A new knowledge base from `okfkb init`
passes at once.

```
$ okfkb update my-kb --check
Index: 1 updated, 1 created, 0 unchanged, 0 skipped
Would index: /home/me/my-kb/index.md
Would index: /home/me/my-kb/concepts/index.md
Would lint: /home/me/my-kb/concepts/cache.md
```

The `Would lint:` lines come from the files as they are. When a link would be
rewritten, the real run can also lint the files that the new link reaches.

`--diff` prints the unified diff of each index that would change (from an empty file
for one that would be created), of each link that would be rewritten and of each file
that would be linted, and exits 0.

A real run rewrites a link one step. When the replacement is itself deprecated with a
`superseded_by`, the next `--check` reports that link again, and the next run moves it
one step further.

## `okfkb validate`

Validate a knowledge base bundle with strict mode (warnings treated as errors).
This is equivalent to running ``okf-schema validate --strict``, with two
exceptions, which are printed but do not fail the command: `W19` (a `.md` file
that is not a concept, such as an annex or a `README.md`), and `W25` to `W28`
(a bundle that does not follow OKF 0.3, see
[validation codes](validation-codes.md)). Any other warning still fails. When
those are the only findings, the exit code is 0. `okfkb update` prints them too.
A file that is not UTF-8 (a concept, an `index.md` or a `log.md`), or a concept with a
frontmatter value that cannot be read, is an `E1` error: the other files are still
checked and the exit code is 1.

```bash
okfkb validate [PATH] [--check-links] [--project-root DIR]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|---|---|
| `--check-links` | Check `x-okf-link` targets using the generic base API. Disabled by default. |
| `--project-root DIR` | Explicit project root for custom project-relative link fields. |

**Example:**

```bash
okfkb validate my-kb/
okfkb validate my-kb/ --check-links --project-root .
```

New default schemas annotate `links` and `backlinks` as exact bundle-relative
paths, and `derived_from` and generated `derives_to` as extensionless
bundle-relative Markdown paths. All values remain strings. For example,
`derived_from: [findings/cache-run]` checks `my-kb/findings/cache-run.md`, while
`links: [structures/cache.md]` checks that exact file. See
[KB setup](../how-to/setup-okfkb.md) for the schema/frontmatter example.
Existing bundles are not migrated or rewritten. `E10` reports invalid targets;
`W15` reports skipped checks and fails this strict command.

A bundle that holds a link leaving it (a symbolic link or junction to the outside,
`_schema/` included) is refused by every `okfkb` command that reads the bundle
(`update`, `validate`, `search`, `get`, `read`, `query`): the command prints
`Error: Concept path is outside the bundle: PATH (bundle: BUNDLE)` and exits with
code 2. Nothing is written and nothing outside the bundle is read.

**Output (valid):**

```
Bundle is conformant (0 errors, 0 warnings).
```

**Output (invalid):**

```
my-kb/concepts/missing-title.md
  WARNING [W1] Missing recommended field 'title'

Validation failed: 0 error(s), 1 warning(s) (strict mode).
```

**Output (only W19):**

```
my-kb/annexes/notes.md
  WARNING [W19] File is not a concept: it has no YAML frontmatter ...

Bundle is conformant (0 errors, 0 failing warnings, 1 not-a-concept notice(s)).
```

**Output (only W19 and `W25` to `W28`):**

```
my-kb/concepts/index.md
  WARNING [W27] '.../concepts/index.md' has no section of links: ...

Validation passed (0 errors, 0 failing warnings, 1 warning(s) that do not fail).
```

## Navigating the KB

`okfkb` exposes the knowledge base as a small set of **navigation tools**, so an agent (or
human) can actively pull the right granularity instead of loading whole tier folders into
context. The four commands mirror a natural drill-down:

| Command | Role |
|---------|------|
| `okfkb search` | Coarse ranked retrieval — "where might the answer be?" |
| `okfkb get` | Exact fetch of one node — "show me exactly this." |
| `okfkb read` | Read a whole stable tier — "give me the settled understanding." |
| `okfkb query` | Structured selection & graph traversal — "select by criteria / follow links." |

A typical top-down navigation is: `read principles` → `read concepts` → `query`/`search` to
locate supporting findings → `get` a specific finding for evidence-level detail.

### A file that cannot be read

A concept that is not UTF-8, or whose frontmatter holds a value that cannot be read
(the date `2026-13-45`), gives `E1` with the file, the cause and the fix, on the error
stream, so `--format json` output still parses. Save the file as UTF-8, or correct the
value; do not rewrite it from a guess of its encoding.

| Command | Result | Exit code |
|---|---|---|
| `search`, `read`, `query` | `E1`, and the results of the other files | 0 |
| `get` on that file | `E1`, no content | 1 |
| `get` on another file | that file; nothing is said about the unreadable one | 0 |

`okf-schema kb` runs the same commands with the same results.

## `okfkb search`

Ranked, case-insensitive substring search across node titles, type, description,
`context`, `tags`, and body text. Returns a
compact list of matches (tier, id, title, confidence) for follow-up `get`.

```bash
okfkb search TEXT [PATH] [OPTIONS]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `TEXT` | **yes** | — | Free-text query. |
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|--------|-------------|
| `--tier TIER` | Restrict search to one tier (`findings`, `concepts`, `principles`, …). Repeatable. |
| `--limit N` | Maximum number of results (default: `10`). |
| `--format table\|json\|paths` | Output format (default: `table`). |

**Example:**

```bash
okfkb search "pll lock time" my-kb/ --tier findings --limit 5
```

## `okfkb get`

Fetch a single node by its id or bundle-relative path and print it. This is the exact
drill-down after a `search` or `query`.

```bash
okfkb get ID [PATH] [OPTIONS]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `ID` | **yes** | — | Node id or bundle-relative path (e.g. `findings/2026.07.03-14.20-pll-temp-drift.md`). |
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|--------|-------------|
| `--format md\|json\|frontmatter` | What to print: full markdown, JSON node, or frontmatter only (default: `md`). |

**Example:**

```bash
okfkb get findings/2026.07.03-14.20-pll-temp-drift.md my-kb/ --format frontmatter
```

## `okfkb read`

Read an entire stable tier at once — a fast top-down entry point. Concatenates the nodes of a
tier (optionally filtered by status) so an agent can absorb the settled understanding before
descending to evidence.

```bash
okfkb read TIER [PATH] [OPTIONS]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `TIER` | **yes** | — | Tier name: `concepts`, `principles`, `structures`, `findings`, … |
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|--------|-------------|
| `--status STATUS` | Only include nodes with this KB lifecycle status (stored as `kb_status`; legacy `status` is accepted), such as `active` or `deprecated`. |
| `--format md\|frontmatter\|titles` | Full markdown, frontmatter only, or a title index (default: `md`). |

**Example:**

```bash
okfkb read concepts my-kb/ --status active
okfkb read principles my-kb/ --format titles
```

## `okfkb query`

Structured selection over the KB. `query` combines two complementary styles that can be used
independently: a flat **filter DSL** for frontmatter, and an **arrow traversal** for following
the `links` / `backlinks` / promotion graph (a lightweight, Cypher-inspired path syntax).

```bash
okfkb query EXPR [PATH] [OPTIONS]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `EXPR` | **yes** | — | A filter expression or a traversal path (see below). |
| `PATH` | — | `.` (current directory) | KB root directory. |

| Option | Description |
|--------|-------------|
| `--format table\|json\|paths` | Output format (default: `table`). |
| `--limit N` | Maximum number of results. |

### Filter DSL (flat frontmatter selection)

Space-separated `key:value` or `key:<operator>value` terms, all **ANDed** together.

| Key | Matches |
|-----|---------|
| `type` / `tier` | Node type / tier (`finding`, `concept`, `principle`, …) |
| `confidence` | Ordinal: `low` < `medium` < `high` < `confirmed` — supports ranges |
| `status` | KB lifecycle state from `kb_status` (`active`, `contradicted`, `deprecated`, …); legacy `status` is accepted |
| `tag` | Membership in the `tags` array |
| `title` | Exact title by default; substring or regular-expression match with `~` |
| `since` / `until` | Timestamp bounds (ISO date) |

| Operator | Meaning |
|----------|---------|
| `:` | equals (or *contains*, for list fields like `tags`) |
| `>=` `<=` `>` `<` | ordered comparison (confidence, timestamps) |
| `!=` | not equal |
| `~` | substring / regex match |

```bash
# High-confidence, active PLL findings
okfkb query "type:finding confidence:>=high tag:pll status:active"

# Concepts whose title mentions "boot", created since July
okfkb query "type:concept title:~boot since:2026-07-01"
```

### Arrow traversal (pocket-Cypher over the link graph)

A start-set node (with an optional inline filter in `[...]`) followed by one or more hops.
Each node label is a tier name; hops follow graph edges:

| Hop | Follows |
|-----|---------|
| `->` | outgoing `links` |
| `<-` | incoming `backlinks` |
| `^` | derivation edge (computed `derives_to`: source → derived document) |

Inline filters accept `=`, `>=`, `<=`, `~` (e.g. `[tag=pll,confidence=high]`).

```bash
# From high-confidence PLL findings, follow derivation into concepts and principles
okfkb query "finding[tag=pll,confidence=high] ^ concept ^ principle"

# Findings distilled into concepts
okfkb query "finding[status=active] ^ concept"
```

The result is the set of nodes reached by the **final** hop, printed as a table (tier, id,
title, confidence, status) or as `--format json` / `paths`.

> **Evolving syntax.** The `query` grammar is intentionally small and may still
> evolve. The filter DSL and arrow traversal cover the common day-to-day needs; a
> fuller `MATCH … RETURN` grammar may be added later if the arrow form proves too
> limiting.

## `okf-schema kb`

The `kb` subcommand group is also registered directly on the top-level `okf-schema` CLI:

```bash
okf-schema kb --help
okf-schema kb init [PATH]
okf-schema kb install-skills [PATH]
okf-schema kb new-finding [PATH] --title TEXT
okf-schema kb update [PATH]
okf-schema kb validate [PATH]
```

This is identical to `okfkb`; use whichever form is more convenient.

## See also

- [Bootstrap a Knowledge Base](../how-to/bootstrap-knowledge-base) — step-by-step guide to setting up a KB.
- [Why an Opinionated Knowledge Base?](../explanation/okfkb-choices) — design rationale behind the KB structure.
- [CLI Reference](cli) — full reference for all `okf-schema` commands.
- [Getting Started](../tutorials/getting-started) — broader tutorial on OKF bundles.
