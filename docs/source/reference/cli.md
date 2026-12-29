# CLI Reference

The `okf-schema` command-line tool provides subcommands for managing OKF bundles.

## Global options

```bash
okf-schema [OPTIONS] COMMAND [ARGS]...
```

| Option | Description |
|--------|-------------|
| `-h, --help` | Show help message and exit. |
| `--version` | Show version and exit. |
| `-v, --verbose` | Increase verbosity (up to 3). |
| `-q, --quiet` | Suppress non-error output. |

---

## `okf-schema init`

Create a new OKF bundle directory structure.

```bash
okf-schema init NAME [--pattern PATTERN]
```

Creates a directory `NAME/bundle/` with `index.md`, `log.md`, and `_schema/_base.schema.yaml`.
The root `index.md` declares `okf_version: "0.3"`. The command refuses an existing
`NAME` and never rewrites a schema.

`_base.schema.yaml` describes `type`, `title`, `description`, `resource`, `tags`, `links`
and `backlinks`, and the OKF 0.3 provenance fields `generated` (`by`, `at`), `verified`,
`status`, `stale_after` and `sources`. It no longer describes the superseded `timestamp`.
`status` is limited to `draft`, `stable` and `deprecated`; any other value is an error (E4)
for the types whose schema refers to `_base.schema.yaml` with `$ref`. No key inside the
provenance fields is required. A bundle created earlier keeps its own schema. See
[Write a custom schema](../how-to/write-custom-schema.md).

| Option | Description |
|--------|-------------|
| `--pattern` | Use a named scaffold pattern. `kb` creates the opinionated knowledge-base layout. |

---

## `okf-schema new`

Create a new OKF concept file with frontmatter template.

```bash
okf-schema new --path ROOT --name CONCEPT [--type TYPE] [--title TITLE]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `--path` | ✅ | — | Root directory for the new concept. |
| `--name` | ✅ | — | Relative path of the concept (without `.md`). |
| `--type` | — | `concept` | Concept type. |
| `--title` | — | (derived from name) | Concept title. |

The file gets `type`, `title`, an empty `description`, `tags: []` and a `generated` block:
`at` is the current time in UTC, as `YYYY-MM-DDTHH:MM:SSZ`, and `by` is `''`, for the
author to fill in with an actor such as `human:<id>` or `<producer>/<version>`. The block
is written in every bundle, whatever `okf_version` it declares.

```yaml
generated:
  by: ''
  at: '2026-12-15T10:00:00Z'
```

After `Created concept '<path>'.` on stdout, the command prints one line on stderr, with
exit code 0:

```text
Warning: 'generated.by' is empty in '<path>'. Set it to the author, such as 'human:<id>' or '<producer>/<version>'.
```

`--quiet` hides the `Created concept` line and keeps the warning, as `validate` and `lint`
keep theirs. In a 0.3 bundle, `validate` and `lint` also report W22 for the file until `by`
is set, so `validate --strict` fails on a fresh concept; fill `by` (and `description`) first.
When the file already exists, the command prints only its error and exits 1.

---

## `okf-schema validate`

Validate an OKF bundle against its schemas.

```bash
okf-schema validate --path BUNDLE [--schema-db DIR] [--strict]
	[--check-links] [--project-root DIR]
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `--path` | ✅ | — | Root directory of the OKF bundle. |
| `--schema-db` | — | `_schema/` inside bundle | Override schema directory. |
| `--strict` | — | `False` | Treat warnings as errors. |
| `--check-links` | — | `False` | Check opt-in `x-okf-link` annotations. |
| `--project-root` | — | — | Explicit root for `project-relative` targets. |

A schema file that is empty prints `INFO [I1] schema file '<name>' is empty` and
never fails validation, even with `--strict`. A schema file that cannot be
parsed or is not a mapping prints `WARNING [W17] schema file '<name>' cannot be
parsed: <reason>`; `--strict` turns it into a failure. Either way the type stays
without schema. See [validation codes](validation-codes.md).

---

## `okf-schema validate-md`

Validate standalone markdown files without requiring an OKF bundle.

```bash
okf-schema validate-md --input 'notes/**/*.md' --schemas-dir ./schemas [--strict]
	[--check-links] [--bundle-root DIR] [--project-root DIR]
```

| Option | Required | Description |
|--------|----------|-------------|
| `--input` | ✅ | Glob for markdown files. Repeat the option to supply multiple patterns. |
| `--schemas-dir` | ✅ | Directory containing `<type>.schema.{json,json5,yaml,yml}` files. |
| `--strict` | — | Treat warnings as errors. |
| `--check-links` | — | Check opt-in `x-okf-link` annotations. |
| `--bundle-root` | — | Root for `bundle-relative`, `bundle-relative-stem`, and `filename-stem` targets. |
| `--project-root` | — | Explicit root for `project-relative` targets. |

## `x-okf-link` annotations

Schemas may attach the non-validating `x-okf-link` annotation to a string schema,
including an array's `items` schema. It lets parsers and editors distinguish a
single file link or a list of file links from ordinary string values, without
changing the JSON Schema type or guessing from property names. See
[Declare file links](../how-to/write-custom-schema.md)
for a complete schema and matching frontmatter example. It has two required keys:

```yaml
type: string
x-okf-link:
  resolution: project-relative
  syntax: plain
```

For example, a schema can describe a scalar design file and a list of source
files while keeping both values as ordinary strings:

```yaml
properties:
  design:
    type: string
    x-okf-link: {resolution: document-relative, syntax: plain}
  implemented_in_files:
    type: array
    items:
      type: string
      x-okf-link: {resolution: project-relative, syntax: plain}
```

The matching frontmatter is then unambiguous to a parser or editor:

```yaml
design: ../design/export.md
implemented_in_files:
  - src/export.py
  - src/report.py
```

`resolution` is one of `document-relative`, `bundle-relative`,
`bundle-relative-stem`, `project-relative`, or `filename-stem`. Document-relative paths start at the
Markdown document's parent directory. Bundle-relative paths start at the bundle
root. Bundle-relative stems resolve a precise extensionless Markdown path:
`findings/cache-observation` means `findings/cache-observation.md` under the
bundle root, not a basename search. Project-relative paths use `--project-root`, then the document's containing
Git root; they never fall back to the current working directory or an editor
workspace. Filename stems search Markdown basenames inside the bundle, without
the `.md` suffix, and matching is case-sensitive. Duplicate stems are errors.

`syntax` is either `plain` or `wikilink`. Wikilinks may include a heading or
block fragment and a display label, such as `[[notes.md#heading|Read this]]`.
Only the target file is checked; fragment existence is not checked. Exact paths
keep their extensions and do not receive an automatic `.md` suffix.
Only `bundle-relative-stem` appends `.md` to the full relative target.

Checking is disabled by default, so ordinary JSON Schema validation is unchanged.
With `--check-links`, missing exact targets, root escapes, ambiguous stems, and
malformed annotations produce `E10`. An unavailable root or inaccessible matching candidate
produces `W15`, explicitly identifying the skipped field and reason. Bundle and
project-relative paths reject absolute paths and symlink escapes; document-relative
paths may use `../`.
The generic API owns this behavior and both opinionated layers reuse it.
New scaffolds annotate their default link fields; existing schemas and bundles
are left unchanged, with no migration required.

An annotation may also include optional navigation metadata:

```yaml
x-okf-link:
  resolution: project-relative
  syntax: plain
  basename_marker: '@implements_req'
  id_marker: id
```

`basename_marker` records the marker prefix a consumer can search for in the
resolved file. `id_marker` names the frontmatter field supplying the
requirement identity, normally `id`; a basename is the filename without its
extension. Together, these hints let an editor open directly on the line containing
`@implements_req <requirement-id>` or `@tests_req <requirement-id>`. They are
advisory metadata: `--check-links` resolves files but does not validate marker
locations or test execution.

---

## `okf-schema lint`

Lint frontmatter: convert block-style lists to inline, move a legacy `timestamp`
to `generated.at`, auto-update `links` and `backlinks` fields from markdown body
content, and maintain the projections the schemas declare for plain OKF consumers.
Only the lines of the keys it changes are written again: quotes, spacing, comments,
key order and every nested list keep their exact bytes, and a second run changes
nothing. A nested list is never flattened.

```bash
okf-schema lint --path BUNDLE [--check] [--diff] [--links|--no-links] \
    [--link-projection|--no-link-projection]
```

| Option | Description |
|--------|-------------|
| `--check` | Report files that would change without modifying. |
| `--diff` | Show unified diff without modifying. |
| `--links` | Update `links` and `backlinks` from markdown body (default). |
| `--no-links` | Skip updating `links` and `backlinks`. |
| `--link-projection` | Maintain the generated `### Links` body section of every field whose `x-okf-link` carries a `link-projection` label, and `status` from an `x-okf-status-projection` mapping (default). |
| `--no-link-projection` | Leave the generated section and `status` untouched. |

The `--links` body scan ignores the generated section, so `links`/`backlinks`
reflect authored links only. After its changes, `lint` prints every error and every
warning it did not fix, with the same codes and text as `okf-schema validate` run
without options on the bundle it leaves (schema errors `E4`, broken links `W2`,
missing fields `W1`, missing indexes `W4`, and the others), each with the change to
make. `--check` and `--diff` write nothing, so they print what `validate` reports on
the files as they are. `sources`, `verified` and `parameters` stay in block form, so
`W7` can still be printed for them, with the inline form to write by hand. Files
that are not concepts (`W19`) are never written. Every `log.md` heading must be exactly
`## YYYY-MM-DD`, newest first, one per date: lint prints `W5`/`W18` warnings and
`--check` exits 1 on them, as it does on files that would change. An incomplete or
repeated generated section fails with an error and nothing is written. A bundle that
holds a link leaving it (see Exit codes below) is refused with exit code 2
before anything is read or written. See
{doc}`../how-to/write-custom-schema`.

A file that is not UTF-8, or whose frontmatter holds a value that cannot be read, is
printed with E1 and left as it is; the other files are linted and the exit code is not
changed. See {ref}`unreadable files <cli-unreadable-files>`.

---

## `okf-schema list`

List all concepts in an OKF bundle.

```bash
okf-schema list --path BUNDLE
```

Output format: `path  type  title`. A concept whose `stale_after` has been reached is
marked `[STALE]`; one whose `stale_after` cannot be read is marked `[STALE?]`, so it
is never presented as fresh. Files that are not concepts (W19) are not listed. A file
that cannot be read is listed by its file name and reported on standard error
({ref}`unreadable files <cli-unreadable-files>`).

---

## `okf-schema show`

Print a concept file exactly as stored.

```bash
okf-schema show --path BUNDLE CONCEPT_PATH
```

### Output

Standard output is the file byte for byte: frontmatter style, comments, line
endings, encoding and body. It writes no file.

`show` does not parse or validate the file. A file without frontmatter, with
invalid YAML or that is not valid UTF-8 is printed as is, with exit code `0`.
Use `okf-schema validate` to check it.

Nothing is added to the file, in particular no trust tier and no staleness line:
use {ref}`okf-schema trust <cli-trust>`.

The Python API `show_bundle` returns `trust_tier`, `stale` and `raw` (the stored
text). It raises `UnicodeDecodeError` for a file that is not valid UTF-8.

(cli-show-concept-path)=

### `CONCEPT_PATH`

`CONCEPT_PATH` is one of the following:

- A name from the bundle root, with or without a leading `/`: `api/health-check`
  and `/api/health-check` name the same concept, from any terminal folder. A name
  is never read from the current working directory.
- An absolute disk path inside the bundle. It is inside the bundle when one of its
  folders, symbolic links followed, is the real path of `--path` (links followed
  too), so a path spelled through a symlinked folder (macOS `/tmp`, a symlinked
  `--path`) is accepted.

A `/` path that is not a disk path inside the bundle is read from the bundle root,
so on POSIX `/etc/passwd` is searched in the bundle and not found.

The `.md` extension is optional. The exact path is used when it is a file, else
`<name>.md`. A directory is never a concept: with both `api/` and `api.md`,
`api` shows `api.md`.

```bash
# A name from the bundle root, with or without ".md"
okf-schema show --path my-bundle api/health-check
okf-schema show --path my-bundle api/health-check.md

# The same concept, with a leading "/"
okf-schema show --path my-bundle /api/health-check

# An absolute disk path inside the bundle
okf-schema show --path /home/me/my-bundle /home/me/my-bundle/api/health-check
```

### Errors

`show` exits with code `2` and reads nothing outside the bundle when the concept
cannot be shown:

| Message | Meaning |
|---------|---------|
| `Error: Concept not found: <path>` | No file matches the name inside the bundle. A directory with no matching `.md` file gets this error too. |
| `Error: Concept path is outside the bundle: <name> (bundle: <bundle>)` | The real path leaves the bundle, for example `../outside`, a Windows drive path elsewhere, or a symbolic link whose target is outside the bundle (a linked file, or a file reached through a linked directory). The error is the same whether or not something exists there. |

A path with `..` or a symbolic link whose real path stays inside the bundle works.

For the bundle root (`.` or `/`), `show` reports "not found", unless a file
`<bundle name>.md` exists beside the bundle: that file is outside the bundle, so
the "outside the bundle" error is reported.

### Limits

- Following links does not change letter case. On a case-insensitive file system
  such as macOS, an absolute `CONCEPT_PATH` whose bundle part is spelled in
  another case than the real path of `--path` (for example `/Users/me/KB/x.md`
  when that real path is `/Users/me/kb`) is not recognized as inside the bundle:
  it is read from the bundle root and reported as
  `Error: Concept not found: ...`. Spell the bundle part as its real path does,
  or pass a name from the bundle root.
- The bundle-root reading is for a leading `/` only. On Windows, a `CONCEPT_PATH`
  starting with `\` (for example `\api\status`) is a path from the root of the
  drive, as Windows reads it, and gets
  `Error: Concept path is outside the bundle: ...` unless that path is inside the
  bundle.
- Git Bash on Windows rewrites an argument starting with `/` into a path under its
  install folder before `okf-schema` receives it (`/api/status` becomes
  `C:/Program Files/Git/api/status`), which is then refused as outside the bundle.
  Write the name without `/` (`api/status`), or set `MSYS_NO_PATHCONV=1`.

---

(cli-trust)=

## `okf-schema trust`

Print a concept's trust tier and staleness.

```bash
okf-schema trust --path BUNDLE CONCEPT_PATH
```

`CONCEPT_PATH` is read as for `show`: see
{ref}`CONCEPT_PATH <cli-show-concept-path>`.

### Output

The first line is `trust: <tier>`. The tier is one of `unverified`,
`machine-confirmed` or `human-reviewed`, and is derived from the concept's
`verified` field only; a single mapping counts as one entry. For the actor forms,
see W10 in the [validation codes](validation-codes.md).

A second line, `stale: true`, follows when `stale_after` has been reached: an
instant with its offset, or a bare date from that day on (UTC). There is no such
line when `stale_after` is absent (an empty value counts as absent).

An unreadable `stale_after` prints `stale: malformed` instead. A bare date is the
start of that day in UTC, and the result does not depend on the time zone of the
machine. Only current `verified` events count: an event dated before
`generated.at`, or without `by` or a readable `at`, is ignored (W21).

No score is printed.

```console
$ okf-schema trust --path my-bundle api/health-check
trust: unverified
```

```console
$ okf-schema trust --path my-bundle api/old-endpoint
trust: human-reviewed
stale: true
```

### Exit codes

| Code | Case |
|------|------|
| `0` | Every tier, including `unverified`. A file without frontmatter, with invalid YAML or with a value that cannot be read (such as the date `2026-13-45`) gives `trust: unverified`; for the last one, E1 is also printed on standard error. |
| `2` | A missing concept, or a path leaving the bundle: `Error: ...`, as for `show`. |
| `2` | A file that is not valid UTF-8, which `show` prints as is: the single line `Error: Concept file is not valid UTF-8: <path>`. |

The command writes no file.

---

## `okf-schema index`

Maintain one marked zone in each `index.md` of an OKF bundle, and leave the rest
of the file alone.

```bash
okf-schema index --path BUNDLE
```

The zone is the lines between two HTML comments, each alone on its line and
outside a fenced code block:

```markdown
<!-- okf:index:start -->
<!-- Generated by okf-schema index; write your own text outside this block. -->

- [Clock](clock.md) — The system clock.  [concept]

<!-- okf:index:end -->
```

The command rewrites what is between the comments, and nothing else. Every byte
outside them is yours: headings, sections, tables, other lists, comments, front
matter, trailing spaces and line endings (`\n` or `\r\n`) stay as they are. The
lines inside the zone are generated, so a line you add there is dropped at the
next run, and words you edit in an entry are replaced by the text of the concept or
of the subdirectory index (see below). Write your own text, or your own list of
links, outside the zone: a link you add there is neither refreshed nor copied into
the zone.

What happens to each `index.md`:

- **No file, or an empty body** (front matter or not): the file is created with a
  `# <folder>` title, the schema introduction when there is one, then the zone.
  Front matter is kept as written.
- **A zone is present**: only the zone is updated, where it stands.
- **A list that an earlier version generated** (a `# ` title, an optional
  introduction, then only generated entries up to the end of the file): the zone
  takes the place of the list. In the bundle root only, the sentence `No concepts
  or subdirectories found.` written alone in the last paragraph is replaced too.
- **Any other text**: it stays, and the zone is added at the end after one blank
  line. A folder with nothing to list and no zone nor generated list is left
  alone.

### Warnings

For each list item outside the zone (outside fenced blocks and HTML comments)
that starts with a link, the command checks the first link. It warns when the
target is a file or folder that does not exist, or a folder with no concept at
any depth. Web pages, `mailto:` links, anchor-only links and any existing file
are not reported. The line is kept as written:

```text
Warning: tables/index.md: entry 'A' links './a.md', which reaches no concept; kept as written
```

An `index.md` whose comments do not form one zone is skipped: the file is not
touched, it counts under `skipped`, and one warning says what to fix. This
covers a start without an end, an end without a start, an end before the start,
more than one start or end, and a fenced block that is never closed while a
start or end comment is missing (an unclosed block after a complete zone is fine). Warnings are printed on stderr, also with `--quiet`, and
the exit code stays 0.

Before 0.20.0 the command rewrote the whole file and dropped what you had written.

The bundle root always gets an `index.md`. Another directory gets one when it
directly holds a Markdown file and also holds a concept (a Markdown file other
than `index.md` and `log.md`) or a direct, non-hidden subdirectory with Markdown
files at any depth. So a non-root directory that holds only `index.md` or
`log.md`, without such a subdirectory, is skipped: its index is not regenerated.
A non-root directory with no Markdown file of its own, only subdirectories, gets
no `index.md`.

The zone of each index lists the concepts of its directory and those
subdirectories, one `- [<dir>](./<dir>/) — <summary>` line per subdirectory.
A directory with nothing to list holds the sentence `No concepts or
subdirectories found.` in its zone.
The command prints how many indexes it updated, created and left unchanged.

A concept that cannot be read keeps its entry, under its file name and without
description; the next run after the file is corrected restores both. An `index.md`
that is not UTF-8 is left as it is and counted under `skipped`. Each is reported with
E1 on standard error, and the exit code stays 0
({ref}`unreadable files <cli-unreadable-files>`).

A file or folder whose name is not valid Unicode is listed too: its invalid characters
are written as escapes (`\udc80`) in the text and percent-encoded in the link, which the
link check follows.

### Concept descriptions

At each run, the description of a concept entry is the `description` of the concept's
front matter; the text already in the zone is never read. Change the `description`
and run the command again to refresh the entry, which is then counted as `updated`. The
form is `- [<title>](<file>.md) — <description>  [<type>]`:

- A concept with no `description`, or an empty one, gets an entry without it,
  `- [<title>](<file>.md)  [<type>]`. Words you wrote there, or left from a
  description since removed, go away. `validate` reports the missing field (W1).
- A `description` that ends with `[...]` is written whole, followed by the type tag.
- A `description` on several lines is written whole on one line: the line breaks, with
  the blank lines and the indentation around them, give one space, and nothing is cut.

### Subdirectory summaries

The summary of a `./<dir>/` entry is computed again at each run, whatever the
summary already written, from the first of these that applies:

1. **The schema.** When all concepts of `<dir>` share one type with a schema, the
   schema `x-okf-summary` is used, else its `description` (cut at 120
   characters), when it has one of them. It replaces any text already written.
2. **The introduction** of `<dir>/index.md`.
3. **The generic sentence** ``Auto-generated index for concepts in `<dir>`.``, when
   there is no introduction.

The introduction is all the text before the first list of the subdirectory
index (a line starting with `- `, `* `, `+ `, or a number followed by `. ` or
`) `), or the whole body when it has no list. Blank lines, headings and lines
starting with `<!--` are skipped, and the remaining lines are joined with spaces
into one line. A list entry or a heading is never used as a summary. Then:

- Relative links are rewritten to work from the parent index: in `api/index.md`,
  `[guide](guide.md#setup)` becomes `[guide](api/guide.md#setup)`,
  `[up](../README.md)` becomes `[up](README.md)` and `[top](#top)` becomes
  `[top](api/index.md#top)`. External and `/`-prefixed links are kept as
  written. A link already broken stays broken, and `validate` reports it (W2).
- A result longer than 120 characters is cut at character 117 and ends with
  `...`. A link is never split: the cut moves to its start. When nothing is left
  before that link, the generic sentence is written.

For example, with `api/index.md` holding only a list of concepts, an earlier
version copied its first entry, with a link broken from the bundle root:

```markdown
- [api](./api/) — [Health Check](health-check.md)  [API Endpoint]
```

`okf-schema index` now writes, and repairs the line above into:

```markdown
- [api](./api/) — Auto-generated index for concepts in `api`.
```

The bundle root is processed before its subdirectories. On the first run of a new
bundle, an introduction is only picked up if the subdirectory `index.md` already
exists; otherwise the next run picks it up.

Words that belong to the index only go in a section of your own, outside the zone.
To change a summary, edit the introduction of `<dir>/index.md`, or the schema
`x-okf-summary` when the schema gives it.

---

## `okf-schema stats`

Show compact statistics for an OKF bundle.

```bash
okf-schema stats --path BUNDLE
```

Broken links are counted in concept bodies with the same check as the
[W2 warning](validation-codes.md): `#...` anchors are ignored and paths are
percent-decoded. Each one costs 10 health points (at most 30). Links in
`index.md` and `log.md` are not counted; run `validate` for those.

A file that cannot be read is counted as a concept, without its links, and reported
on standard error ({ref}`unreadable files <cli-unreadable-files>`).

---

## `okf-schema backlinks`

List all concepts that link to the given target concept(s).

```bash
okf-schema backlinks --path BUNDLE TARGETS...
```

One line is printed per backlink in the form `target ← source`.
Multiple target paths may be provided. The `.md` extension is optional. The links of
a file that cannot be read are unknown: it is reported on standard error and the links
of the other files are printed ({ref}`unreadable files <cli-unreadable-files>`).

---

## `okf-schema kb`

Run the opinionated knowledge-base command group. It includes `init`,
`install-skills`, `new-finding`, `update`, `validate`, `read`, `get`,
`search`, and `query`.

```bash
okf-schema kb --help
```

The same commands are also available through the `okfkb` executable. See
[KB Commands](kb-commands) for their complete syntax. Generic bundle search
is available through `okf_schema.api.search_bundle`, not as a top-level CLI
command.

---

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Success. |
| `1` | Validation or lint failure. |
| `2` | Runtime error (file not found, etc.), or a bundle that holds a link leaving it (below). |

(cli-unreadable-files)=

### A file that cannot be read

A file that is not UTF-8, or whose frontmatter holds a value that cannot be read, is
named with E1 on standard error, the other files are handled and the file is never
written. `validate` and `validate-md` exit 1; `lint`, `list`, `index`, `stats` and
`backlinks` exit 0, as for invalid YAML; `lint --check` and `lint --diff` exit as the
pending changes decide. `trust` on that file exits 0 with `trust: unverified` for such a
value, and 2 when the file is not UTF-8; `show` prints the stored bytes. The exit code of
every command is in [E1](validation-codes.md).

### A link that leaves the bundle

`validate`, `list`, `index`, `backlinks`, `lint`, `stats` and the `okfkb` commands
refuse a bundle that holds a file or directory below its root whose real path is
outside it (a symbolic link, a Windows junction), `_schema/` and the schema files in
it included:

```text
Error: Concept path is outside the bundle: PATH (bundle: BUNDLE)
```

`PATH` is the link as seen from the bundle root. The command prints no other
result, writes no file, reads nothing outside the bundle, and exits with 2 whatever
the options (`--strict`, `--check` and `--diff` included). Copy the content into
the bundle, or remove the link; to share schemas between bundles, copy them into
each one or name their directory with `--schema-db`. Names that start with `.`
(`.venv`) are skipped. `validate-md` takes the files it is given and does not change.

## See also

- [KB Commands](kb-commands) — knowledge-base specific commands (`okfkb`).
- [Python API](api) — programmatic interface to the same operations.
- [Getting Started](../tutorials/getting-started) — tutorial using these commands.
- [Validate in CI](../how-to/validate-in-ci) — CI examples for `validate --strict`.
- [Lint Before Commit](../how-to/lint-before-commit) — pre-commit hook for `lint`.
