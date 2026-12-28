# `okfreq` CLI reference

`okfreq` creates and maintains the requirements subset. Commands accept either
a project root or a requirements-bundle root; bundle discovery finds
`.agents/requirements/` or `requirements/` where applicable.

```bash
okfreq COMMAND --help
```

## Setup and authoring

| Command | Purpose |
|---|---|
| `okfreq init [PATH] [--force]` | Create or merge the default requirements scaffold. Existing files are not replaced, except with `--force`, which replaces `guidelines/requirements.guidelines.md` with the packaged text. The command prints whether that guideline was installed, kept, replaced or already up to date. A new `config.yml` has the ten {ref}`wording rules <okfreq-wording>` as warnings; a file that exists is not changed. |
| `okfreq new strs TITLE --description TEXT --project TEXT [--scope NAME] [--origin NAME] [--derives-from ID]... [--user-need TEXT] [--lifecycle draft\|proposed] [--path PATH]` | Create a stakeholder requirement with a stable allocated ID and UUID. `--lifecycle proposed` marks a requirement delivered with its implementation; the default is `draft`. In mode `linked-swrs-and-acceptance-paths` the body gets a `### Main paths` section and the frontmatter a pre-filled `scenarios:` entry `S1`. |
| `okfreq new swrs TITLE --description TEXT --project TEXT --derives-from ID [--derives-from ID]... [--scope NAME] [--origin NAME] [--lifecycle draft\|proposed] [--path PATH]` | Create a software requirement derived from one or more configured parent requirements. `--user-need` is rejected for derived tiers. `--lifecycle` works as for StRS. In mode `linked-swrs-and-acceptance-paths` the body gets numbered `### Scenario S<n>:` headings and a pre-filled `scenarios:`. |
| `okfreq import SOURCE [--path PATH]` | Merge configuration while preserving destination values on conflicts and preserving unknown keys. |
| `okfreq config-merge SOURCE [--path PATH]` | Explicit spelling of the same conflict-preserving configuration merge. |
| `okfreq move ID --scope SCOPE [--mapping FILE] [--path PATH] [--yes]` or `okfreq move --from FILE ...` | Move requirements to another scope under new IDs; see {ref}`move a requirement <okfreq-move>`. |

The configured `id_policy` controls allocation. The current implementation
supports `scope-prefix-sequence`. An existing ID changes only through
{ref}`okfreq move <okfreq-move>`, on request; no other command renumbers a
requirement.

## Inspect and validate

| Command | Purpose |
|---|---|
| `okfreq validate [PATH] [--json] [--prose] [--check-links] [--project-root DIR]` | Validate metadata, configuration, IDs, hierarchy, exemptions, derivation, supersession (`superseded_by` as one path and `replaced_by` as a list of IDs) and `relates_to` links, and optionally annotated file targets. Prose and skipped-root findings are advisory. Requirement schema files that are unparsable or not mappings produce `W17`; empty ones produce informational `I1` (listed, never counted as errors, and `--json` has an `infos` list). `I2` is retired: a `superseded_by` that is a list, or an ID where a path is expected, is an error whose message gives the two fields to write for each replacement. Also reports a `status` that disagrees with the lifecycle, an `approved_at` without a UTC offset, malformed projection annotations, and the base OKF findings of `okf-schema validate` on `tiers/` (except `W3`, `W4`, `W7` and `W27`), among them `W24` for an unknown `okf_version` and `W25`, `W26` and `W28` for a `tiers/` that does not follow OKF 0.3 (they never change the exit code). A `.md` file under `tiers/` with no frontmatter or no `id` is an error: an annex goes outside `tiers/`. A link on disk that leaves `tiers/` is refused with exit code **2** and the refusal is printed alone (see {ref}`okfreq-tiers-link`); every other error exits **1**. In mode `linked-swrs-and-acceptance-paths` it also runs the marker scan and reports, as errors, a scenario fragment that is missing or unknown, a malformed `scenarios:`, `@accepts_req` on a SwRS, and a bundle SwRS schema older than 0.18.0; and it prints the advisory warnings `W003` (a live StRS declares no `scenarios:`) and `W004` (a live StRS has no counting `@accepts_req`, unless it has a justified waiver). The warnings appear with or without `--prose` and never change the exit code. See [acceptance paths](okfreq-acceptance-paths.md). It also checks the text of the scopes in `config.yml`: a `title` or a `description` that is empty or not a text, or an `apart` that is not `true` or `false`, is an error (exit 1) even in a bundle with no requirement, and a described scope that no requirement has is the warning `W005`, which never changes the exit code and is silent while the bundle has no requirement; see {ref}`describe the scopes <okfreq-scope-descriptions>`. A wrong `follows` of a scope (not a mapping, no `name`, an unquoted or empty `version`, a `url` that is not `http(s)`) or a `known_deviation` that is not a non-empty text is an error (exit 1), and `W008` names a requirement with a `known_deviation` whose scope follows no standard, without changing the exit code; see {ref}`name the standard a scope follows <okfreq-scope-standard>`. In every coverage mode it runs the marker scan and reports each leaf requirement (SwRS) in force and not exempt that has no implementation marker or no test marker: the warning `W006`, or, with `missing_markers: error` in `config.yml`, an error that exits 1; see {ref}`missing markers <okfreq-missing-markers>`. It runs the {ref}`wording rules <okfreq-wording>` that `config.yml` turns on, with or without `--prose`: the warning `W007`, or, at level `error`, an error that exits 1. A wrong `wording` setting exits 1. |
| `okfreq lint [PATH] [--prose] [--check-links] [--project-root DIR] [--check|--diff]` | Validate, then regenerate requirement-directory navigation and the OKF projection of each requirement (`status`, `verified`, Links section). `--check` fails on stale indexes or projections and on a `log.md` heading that is not `## YYYY-MM-DD`, newest first, without writing; `--diff` previews changes. Exit codes are those of `validate`: 2 when a link leaves `tiers/`, 1 for any other error; nothing is written on error. It reports the same findings, `W005`, `W006`, `W007` and `W008` included, and `--check` does not fail on them; with `missing_markers: error`, or a {ref}`wording rule <okfreq-wording>` at level `error`, the finding is an error: `lint` and `lint --check` exit 1 and write nothing. Only the lines of the keys it changes are written again. |
| `okfreq index [PATH]` | Print the stable requirement ID index. |
| `okfreq search QUERY [PATH]` | Search IDs, titles, and descriptions. |
| `okfreq in-file FILE` | Print one requirement document. |
| `okfreq scope [PATH]` | Print configured scope-to-source/test mappings as JSON, with the `title`, `description`, `apart` and `follows` of each scope that has them: the place to read what a scope holds before choosing one for a requirement. Prints `{}` when `config.yml` lists no scope. |
| `okfreq graph [PATH] [--json]` | Show computed `derived_by` links; `--json` adds authored `derives_from`, `relates_to`, computed `supersedes`, `superseded_by` as one requirement ID (`null` when none) and `replaced_by` as a list of IDs. Exit non-zero for broken targets. |
| `okfreq trace [PATH] [--json]` | Scan configured source, test and acceptance markers (`@implements_req`, `@tests_req`, `@accepts_req`). |
| `okfreq trace-compare BEFORE AFTER --mapping FILE` | Check that no marker evidence was lost when requirements were renumbered or merged; see {ref}`compare traces <okfreq-trace-compare>`. |
| `okfreq status [PATH]` | Print lifecycle counts and structural health. |

`trace` separates valid leaf coverage, unknown IDs, non-leaf markers, and scan
warnings. The same ID may be marked several times in one file, for example beside
distinct tests; the file is listed once, and `marker_counts` (see
{ref}`compare traces <okfreq-trace-compare>`) says how many markers it holds. The `duplicates` key remains in the JSON
reports for compatibility and is always empty. Marker spellings and the ID regular
expression come from `config.yml`.

`trace` also reports `@accepts_req` markers (the summary line reads
`implemented: N; tested: N; accepted: N; missing IDs: N`) and, with `--json`, an
`accepted` list and `scenario_markers`: one entry per marker that carries a
fragment (its verb, ID, fragment, file and line). On a StRS, `validation_tests`
keeps listing the raw `@tests_req` files in every mode. `trace` reports what the
files contain; it is the only place where a rejected marker still appears. Which
markers count is decided by `validate`, `update-coverage` and `generate-report`
in the mode `linked-swrs-and-acceptance-paths`.

Every non-reserved Markdown document under `tiers/` must have mapping
frontmatter and a non-empty string `id`. Missing or malformed documents fail
with their file path before indexing or reporting; they are never silently
omitted from requirement counts. Repair them rather than deleting them to
make validation pass. `index.md`, `log.md`, schemas and guidelines are excluded.

A finding of `validate`, `lint` and `status` is a warning when it starts with a
warning code (`W` and digits, such as `W006`) and informational when it starts
with an `I` code. Every other finding is an error, whatever the first letter of
the path it names.

(okfreq-no-config)=

### A folder without `config.yml`

The commands read `config.yml` in the folder given or, failing that, in its
`tiers` (old layout), `requirements`, `.agents/requirements` or
`.github/requirements` folder. When there is none, `validate`, `lint`, `trace`,
`status`, `scope`, `update-coverage`, `generate-report`, `move`, `purge`,
`new strs`, `new swrs`, `config-merge` and `import` print one line on standard
error, naming the folder given and the places searched:

```text
Error: no config.yml in /home/me/project, nor in its requirements, .agents/requirements or .github/requirements folder
```

The exit code is 1, nothing is printed on standard output and nothing is created.
`archive`, `retire` and `supersede` print the same line once they have found the
requirement; an unknown ID is reported as before. `index`, `search` and `graph`
need no `config.yml`. To create one, run `okfreq init`.

(okfreq-unreadable-file)=

### A file that cannot be read

A file that is not UTF-8, or that holds a value the parser cannot read (such as the date
`2026-13-45`), stops the command with one `Error:` line that names the file and the
cause, exit code 1. Nothing is written, and the command stops at the first such file.

| File | Commands | Line |
|------|----------|------|
| Requirement document under `tiers/` | every command that loads the requirements (`new strs`, `new swrs`, `validate`, `lint`, `index`, `search`, `trace`, `move`, `purge`, `status`, `update-coverage`, `graph`, `generate-report`, `archive`, `retire`, `supersede`) | `Error: <path>: missing or invalid mapping frontmatter: <cause>; ...` |
| `index.md` or `log.md` under `tiers/`, not UTF-8 | `validate`, `lint` (also with `--check` and `--diff`), `status`, `generate-report` | `Error: E1 <path>: ...` |
| `tiers/log.md`, not UTF-8 | `retire`, which reads it before it deletes anything | `Error: E1 <path>: ...` |
| `config.yml`, or the file given to `import` or `config-merge` | every command that reads it | `Error: invalid configuration: <path>: <cause>; ...` |
| File given to `in-file`, not UTF-8 | `in-file` | `Error: File '<path>' is not valid UTF-8 ...` |
| Installed guideline, not UTF-8 | `init --force`, which leaves it as it is | `Error: File '<path>' is not valid UTF-8 ...` |

A requirement schema that cannot be read behaves as one with a syntax error: `validate`
ends with `Error: missing requirement schema ...`, which holds the `W17` finding when the
file is `base.schema.yaml` or a type schema. An absent `base.schema.yaml` gives the same
line with its path only. `scope`, `import`, `config-merge` and `trace-compare` read no
Markdown file of the bundle. Save a file that is not UTF-8 as UTF-8 from the tool that
knows its encoding; correct a value that cannot be read, or quote it to keep it as text.

(okfreq-tiers-link)=

### A link that leaves `tiers/`

A symbolic link, to a file or to a directory, or a Windows junction inside
`tiers/` whose target is outside `tiers/` (`_schema/` included) is refused by
every command that loads the requirements: `validate`, `lint`, `index`, `search`,
`trace`, `status`, `graph`, `update-coverage`, `generate-report`, `new strs`,
`new swrs`, `archive`, `retire`, `supersede`, `move` and `purge`. The command prints on standard
error:

```text
Error: TIERS: Concept path is outside the bundle: PATH (bundle: TIERS). Copy the content into the bundle, or remove the link.
```

`TIERS` is the `tiers/` folder and `PATH` is the link as seen from it. The exit
code is **2** whatever the options. The command reads nothing behind the link and
writes nothing.

- The refusal is printed alone: any other error appears once the link is removed.
- `validate --json` still prints its JSON object on standard output, with the
  message (without `Error: `) as the only entry of `errors`, empty `warnings` and
  `infos`, and `requirements: 0`.
- An error in the command line itself, such as a missing `--yes`, keeps its own
  message and exit code.
- From Python, the functions that load the requirements raise `BundleBoundaryError`,
  a `FileNotFoundError`.
- `init`, `scope`, `import`, `config-merge`, `in-file`, `trace-compare` and
  `install-skills` do not load the requirements and are not concerned.
- Limit: a link whose name starts with a dot, or that sits in a directory whose
  name starts with a dot, is not checked, and okfreq can read what is behind it.

**How to fix**: copy the content into `tiers/`, or remove the link. A link whose
target stays inside `tiers/` is not concerned, and `tiers/` or the bundle may
itself be reached through a link.

### Maintain requirement navigation and history

`okfreq lint requirements` validates first, then creates or refreshes
`tiers/index.md`, every configured tier's index, and every scope/ancestor index
needed to reach the requirements. For example, `tiers/swrs/okfreq/index.md`
lists the scope's requirements with their IDs, titles and descriptions; parent
indexes link to child indexes.

```bash
okfreq lint requirements --diff   # preview, no writes
okfreq lint requirements          # refresh generated navigation
okfreq lint requirements --check  # fail if navigation is missing or stale
```

The generator owns only the block between `<!-- okfreq:index:start -->` and
`<!-- okfreq:index:end -->`. It preserves all authored content outside the block,
including frontmatter and existing introductions. A new block is appended to an
existing index without replacing its content. Broken delimiters fail before any
index is written. Requirement mutations and coverage generation remain separate.
`okfreq index` continues to print requirement IDs; it does not generate files.

An optional `requirements/index.md` is a human-authored overview and is preserved.
Agents maintain dated change records in `requirements/tiers/log.md` (singular):
affected requirements, rationale, decisions and verification evidence, under
exact `## YYYY-MM-DD` headings, newest first, with any topic in a `### Topic`
sub-heading. Lint never rewrites logs or invents change history, but `--check`
fails on a non-conforming heading (`W5`, `W18`).

### Check annotated file targets

`okfreq init` writes `x-okf-link` annotations into the generated requirement
schemas. The defaults include filename-stem links for requirement relationships,
project-relative links for generated source and test evidence, marker navigation
hints, requirement description hints for tooltips/previews, and line-number
hints for source/test markers. These presentation hints are advisory: `okfreq`
does not render the UI. Existing schemas are preserved and are not migrated.
Checking targets is deliberately opt-in:

```bash
okfreq validate . --check-links --project-root .
```

The `--project-root` option controls `project-relative` source and test paths.
Without it, the containing Git root of each requirement document is used. The
checker does not use the current working directory or an editor workspace as an
implicit root. Requirement relationships use case-sensitive Markdown filename
stems; source and test evidence uses exact project-relative paths. `E10` reports
malformed annotations, missing exact files, root escapes, and ambiguous stems.
`W15` reports a skipped check when a required root or filename-stem workspace is
unavailable. A missing stem in a known bundle is `E10`. Warnings do not make `okfreq lint` fail on their own.

(okfreq-trace-compare)=

## Compare traces after renumbering or merging

{ref}`okfreq move <okfreq-move>` renumbers a requirement, rewrites its markers and
runs this check itself. Merging requirements means rewriting their markers by hand
or by script: `trace-compare` shows that every file and every marker is still
there, under its new ID. Save a trace before the change and one after it, write which
old ID became which new ID, then compare:

```bash
okfreq trace --json > before.json
# merge the requirements and rewrite their markers
okfreq trace --json > after.json
okfreq trace-compare before.json after.json --mapping mapping.yml
```

```text
OK: 41 requirements before, 40 after, 2 mapped; files, marker counts and scenario fragments are the same.
```

The command reads these three files and nothing else (no bundle, no source), and
writes no file.

### The mapping file

One flat mapping of old ID to new ID. A name that ends in `.json` is read as
JSON, any other name as YAML.

```yaml
SwRS-SHOP-CORE-004: SwRS-SHOP-PAY-001   # renumbered
SwRS-SHOP-CORE-005: SwRS-SHOP-PAY-001   # merged into the same requirement
SwRS-SHOP-CORE-007: null                # purged with no replacement
```

- An ID that the file does not name keeps its ID; `{}` compares two traces that
  should be the same.
- The entries apply all at once, not one after the other: `A: B` with `B: A`
  swaps two requirements.
- A new ID may exist before the change. Unless it is renamed itself, its own
  evidence is added to what joins it.
- `null` is for a requirement that has no marker: one that had markers is a
  difference.
- An old ID may stay in the bundle (a `superseded` requirement, for example) once
  no marker names it.
- Refused: a file that is not one mapping, a key that is not a text, a value
  that is neither a text nor `null` (put a number in quotes), an empty ID, an old
  ID written twice, and an old ID that the before trace does not hold.

### What is compared

Each requirement of the before trace is carried to its new ID. There, the after
trace must hold the same set of files for implementation, test and acceptance
markers, the same total number of markers of each of the three, and the same
number of each `#S<n>` fragment of test and acceptance markers. A gain is a
difference, as much as a loss. A requirement with no marker is compared too: it
may not disappear or appear without the mapping saying so.

Each difference is one line, in the natural order of the IDs. `(from ...)` names
the old IDs carried to the new one.

```text
SwRS-SHOP-PAY-001 (from SwRS-SHOP-CORE-004, SwRS-SHOP-CORE-005): tests: file lost: tests/test_pay.py
SwRS-SHOP-PAY-001 (from SwRS-SHOP-CORE-004, SwRS-SHOP-CORE-005): tests: 5 markers before, 4 after
SwRS-SHOP-PAY-001 (from SwRS-SHOP-CORE-004, SwRS-SHOP-CORE-005): tests #S2: 2 markers before, 1 after
```

| Line | Meaning |
|---|---|
| `NEW: implements: file lost: PATH` (or `file added`) | The set of files of a verb changed. |
| `NEW: tests: 5 markers before, 4 after` | The number of markers of a verb changed. |
| `NEW: tests #S2: 2 markers before, 1 after` | The number of markers of one scenario changed. |
| `NEW (from OLD): not in the after file` | The new ID is not a requirement of the after trace. |
| `OLD: disappeared, and the mapping does not name it` | A requirement is gone. |
| `NEW: appeared, and the mapping does not name it` | A requirement is new and nothing is mapped to it. |
| `OLD: mapped to null but had 3 markers (implements 1, tests 2)` | A purged requirement had evidence. |
| `OLD: mapped to NEW but still has 2 markers` | Markers still name the old ID (`mapped to null` likewise). |

### Exit codes

| Code | Meaning | Output |
|---|---|---|
| 0 | Nothing lost or gained. | The `OK:` line; `mapped` counts the entries of the mapping. |
| 1 | Differences. | The lines, then `3 differences in 2 requirements.` |
| 2 | Unusable input, or a missing file or option. | One `Error:` line on standard error that names the file; nothing on standard output. |

A character that the encoding of the output cannot write (a redirected Windows
output, for example) is printed escaped, such as `\u2192`.

The three files may be in UTF-8, with or without a byte order mark, or in UTF-16
with one, which is what `>` writes in Windows PowerShell 5.1.

### The `marker_counts` key

`okfreq trace --json` ends with `marker_counts`: one entry per requirement of the
bundle, in every tier, with or without markers.

```json
"marker_counts": {
  "SwRS-SHOP-CORE-004": {
    "implements": {"files": {"src/pay.py": 1}, "fragments": {}},
    "tests": {"files": {"tests/test_pay.py": 3}, "fragments": {"S1": 2}},
    "accepts": {"files": {}, "fragments": {}}
  }
}
```

Every marker is counted, repeated ones too, and as written in the files, in every
coverage mode. A marker with no fragment counts in `files` only, and the fragment
of an implementation marker is not read, so `implements.fragments` is empty. An ID
that no requirement has stays in `missing_ids` only. The other keys, the summary
line of `trace` and the reports of `generate-report` do not change.

### Limits

- Links are compared, not test results: run the tests too.
- The before trace must carry `marker_counts`. For a trace made by an older
  `okfreq`, check out the earlier commit and trace it again.
- Markers that name an unknown ID (`missing_ids`) are not compared.
- A folder missing from both scans is not seen: read `warnings` of both traces
  first.
- Scenario numbers are expected to stay the same, so a merge that renumbers
  scenarios shows differences.

## Generated coverage and reports

| Command | Purpose |
|---|---|
| `okfreq update-coverage [PATH] [--check|--diff]` | Recompute only configured generated fields (`derived_by`, `supersedes`, `implemented_in_files`, `tested_in_files`, `accepted_in_files`, `default_owner_email`, `status`, `verified`) and the generated Links section of every `link-projection` field; see {ref}`okfreq-okf-projection`. `--check` reports drift and exits non-zero when stale; `--diff` prints previews; both are read-only. In mode `linked-swrs-and-acceptance-paths` it also writes a StRS's `tested_in_files` and `accepted_in_files` (each only when listed in `generated_fields`); in the other modes it removes both from a StRS. |
| `okfreq generate-report [PATH] [--output-json FILE] [--output-summary-md FILE] [--html-single FILE] [--html-site DIR] [--html-chunks DIR [--folder-links]] [--require-diagrams]` | Generate a detailed JSON report and concise Markdown summary with SwRS source/test-link coverage, configured StRS test coverage, and combined leaf traceability coverage. StRS source coverage is not applicable. Retired requirements (`superseded`, `deprecated`, `archived`, read from the configured lifecycle field) keep their record, with `coverage_target: false`, and are left out of every total, scope figure, list of missing implementation or tests, list of exemptions and use case decision; a retired StRS has no row in the Markdown report. In the modes `linked-swrs` and `linked-swrs-and-validation-test`, an exempt SwRS with a test marker reads `covered` for its use case (see {ref}`coverage modes <okfreq-strs-test-coverage-modes>`). Each requirement record also lists `derives_from`, `superseded_by` (one ID or `null`), `replaced_by` (a list of IDs), the computed `supersedes` and `relates_to`. The report has `format_version` 3, in every coverage mode, and its schema accepts 3 only. In mode `linked-swrs-and-acceptance-paths` each StRS record gains `paths`, `tested`, `accepted`, `acceptance_tests` and an optional `acceptance_exemption`, and the Markdown tables gain `Tested` and `Accepted` columns (StRS) and a `Missing transitions` column (SwRS); see [acceptance paths](okfreq-acceptance-paths.md). A scope that `config.yml` describes carries its `title`, `description` and `apart` in its entry of `scopes`, as written, and in the Markdown report the "By scope" table gains `Title` and `Description` columns, in the order of the file; `format_version` stays 3, and a project that describes no scope gets the report it had. See {ref}`describe the scopes <okfreq-scope-descriptions>`. `--html-chunks DIR` writes the page bodies and a manifest for another site to embed (see {ref}`report formats <okfreq-report-formats>`); `--folder-links`, valid only with `--html-chunks`, ends the links of the bodies and of the search index with a folder instead of `index.html` (see {ref}`links without index.html <okfreq-formats-folder-links>`). When a scope follows a standard (`follows`), every report shows it with the known deviations of its requirements: a section of the area page, a block on the requirement page, a "Standards followed" section of the one-page report and of the Markdown report, `conformance` in the JSON report and `follows` and `known_deviations` in the manifest. okfreq reports what the project wrote; "no known deviation" is not a proof of conformance. Without a standard, the reports are unchanged. |

Without output options, the command writes JSON, JSON Schema and Markdown
under the resolved bundle's parent directory in `dist/` and prints their paths.
Use explicit output paths when reports must live in the project root's `dist/`.
Naming `--html-single`, `--html-site` or `--html-chunks`, with or without the JSON and Markdown
options, writes only the files you name. Generated artifacts should be regenerated
rather than edited manually.

### HTML reports

`--html-single FILE` writes the whole report as one page that needs no script, no
network and no other file: styles are inline and its figure is drawn in SVG.
`--html-site DIR` writes a site you can open from the disk or serve as it is:

- `index.html`, with the layers, the areas, the figures and a search box;
- `<scope>/index.html` for each area, `<scope>/<ID>/index.html` for each active
  use case and behaviour (a requirement of another tier gets a page named after its
  tier);
- `viewer.css`, `viewer.js`, `search-index.js` and `site.css`; and
- `mermaid.min.js`, only when a use case has a Mermaid diagram that could not be drawn.

The home page of the site and of the chunks shows one requirement with the lines of code around
its markers: numbered as in the file, the marker line highlighted, and coloured by the language
of the file name. `report_example` in `config.yml` chooses the requirement. When the one it names
cannot be shown, a run that writes an HTML report prints one line to standard error, once,
for example `okfreq: report_example SwRS-MYPROJECT-CORE-012 cannot be shown: it has no test
marker. The report shows SwRS-MYPROJECT-CORE-003 instead.`, and goes on with the same exit code.
See {ref}`okfreq-report-example`.

Both reports are white, in a light and in a dark system: a white page, very light grey cards,
the same text and scope colours, and no dark mode and no option to change it. This
repository publishes its own report that way at <https://gsemet.github.io/okf-schema/> and,
in the documentation's theme, as {ref}`its requirements report <okfreq-requirements-report>`.
`--html-chunks` carries the same default values, which the host's own rules replace. The guide
[Embed the okfreq report in another site](../how-to/okfreq-embed-report.md) shows how.

The site reads two forms in the text of a StRS, and shows what it finds:

- `### Main paths`: one `#### Path S1: title` heading per path, then numbered
  lines that are the states of the path. An indented bullet under a state, written
  `- SwRS-AREA-001: label`, cites the behaviour that leads out of that state, and
  `- Option SwRS-AREA-002 (refusal): label` another outcome (`nominal`,
  `boundary` or `refusal`). A bullet counts as a citation when its ID is a
  requirement of the bundle or holds a hyphen, so `- Note: text` is not one. A state
  or a label may run over several lines. A state with no citing bullet is still
  drawn, joined to the next one by a plain line; the map shows a pill, dots and a
  caption only where a behaviour is cited.
- `### Use case diagram`: the first fenced block marked `mermaid` in that section is drawn
  when the report is generated, by the shipped Mermaid script in headless Chromium, as an
  inline SVG whose colours are `--okfreq-diagram-*` variables. This needs
  `okf-schema[diagrams]` and `playwright install chromium`. Without them the command prints
  one warning and writes the block as text, drawn in the reader's browser by `mermaid.min.js`
  as before. `--require-diagrams` turns that case into the error `okfreq: --require-diagrams:
  ...` with exit code 1 and writes nothing. A block that Mermaid refuses stops the command
  with `Cannot draw the use case diagram of ID (file): message`.

`--html-chunks DIR` writes the same pages for a site that has its own head, header and
footer, and restyles the report:

- `<page>/index.html`, the body only of each page of `--html-site` (the home page, each area,
  each active requirement), in one `<div class="okfreq-report">` wrapper with no `html`,
  `head`, `header`, `footer` or script element;
- `viewer.css`, `viewer.js` and `search-index.js`, the stylesheet and the script of the
  bodies (History, Search, Play), without `mermaid.min.js` (the diagrams are drawn in the bodies); and
- `manifest.json`, written last, which lists every page with its title, description,
  breadcrumb, scope and colour, the Mermaid source of a use case diagram, the figures and
  the requirements, active or not.

`--folder-links` makes the links of the chunks end with a folder (`core/`) instead of
`index.html`, for a host that serves a folder as its index; the manifest then says
`"links": "folder"`. Without `--html-chunks` the command stops with `Error: --folder-links needs
--html-chunks: it sets the links of the chunks.` and exit code 1. The site and the single page
keep their links.

`--html-chunks` and `--html-site` need two folders: `--html-site and --html-chunks need
two different folders: DIR.` stops the command when they are the same. A folder that is a
file, or a parent that is a file, stops it with `--html-chunks: PATH is a file, but the
pages need a folder there.` The writer overwrites its own files and deletes nothing. A host
that reads the manifest checks `manifest_format` and `format_version` first and stops its
build on a number it does not know. The names a host can rely on, how to customise the
bodies and the numbers of both contracts are in the {ref}`report formats <okfreq-report-formats>`
page. `--html-site` also writes `site.css`, the frame of the report's own site, which the
bodies do not use.

Links are relative and end in `index.html`. A use case page shows the diagram of
its use case, the main paths as a metro map (a step with no behaviour is a plain
line; Play walks a path step by step) and the behaviours the paths cite, with their
scenarios and the source and test files that carry their markers. When the project
sits in a Git checkout with a GitHub `origin`, file names link to that commit on
GitHub; otherwise they are plain text.

A scope that `config.yml` describes is named by its title in both reports: in the tables,
the headings, the breadcrumbs and the search, with the identifier in `<code>` where the
title replaces it. The home page row and the heading of the area page carry its description,
converted from inline Markdown (emphasis, code and `http(s)` links only; any other markup is
shown as text), and the meta description and the search use it without marks. The scopes
follow the order of `config.yml`, and a scope with `apart: true` is listed after the others
under "Other areas", in grey. The addresses of the pages stay the identifiers. A project
that describes no scope gets the pages it had.

Both reports are built in memory first, from the same data as the JSON report. A
bundle that cannot be read prints the usual error, exits 1 and writes nothing (a link
that leaves `tiers/` exits 2, see {ref}`okfreq-tiers-link`). A
requirement ID that is not a safe folder name (one with `..`, a path separator, a
control character or a character Windows refuses in a name; one that starts with a dot,
ends with a dot or a space, is a reserved Windows device name or is the name of a file
of the site; or one that differs from another ID in letter case alone) also stops the
site. `--html-single FILE` where FILE is a folder, and `--html-site
DIR` where DIR is a file, are errors that name the path. Missing parent folders
are created.

The site writer overwrites its own files without warning and never deletes: a
file you added to the folder stays, and the pages of a requirement that has since
been retired or renamed stay too, although no page links to them. Empty the
folder first when you want a clean site.

Retired requirements (`superseded`, `deprecated`, `archived`) have no page and are
listed apart on the home page; they are left out of every figure, as in the JSON and
Markdown reports, and a use case is decided on its other behaviours only. With a tier
between StRS and SwRS, or below SwRS, a use case reads `n/a` in the HTML reports
instead of a state, because SwRS is no longer the leaf tier.

## Lifecycle changes

| Command | Purpose |
|---|---|
| `okfreq archive TARGET [--path PATH] --yes` | Set the target lifecycle to `deprecated` without deleting it. |
| `okfreq supersede TARGET REPLACEMENT [REPLACEMENT...] [--path PATH] --yes` | Set the target to `superseded` and write `superseded_by` (the path of the first replacement, in the `/` form from `tiers/`, the main one) and `replaced_by` (the IDs of the others, in the order given), replacing any previous value of both; `replaced_by` goes when there is one replacement. The output names the main replacement and the others. Every ID must exist, a replacement must not be the target or repeat, and the replacements must not make `superseded_by` cyclic; otherwise nothing is written. Run `okfreq update-coverage` afterwards to refresh `supersedes`. |

Lifecycle mutations require explicit `--yes`. They preserve the requirement
body, stable ID, UUID, and unrelated frontmatter. Like `okfreq new`, they also
write the generated OKF `status` mapped from the new lifecycle and refresh the
generated Links section at the end of the body.

## Retire a draft

| Command | Purpose |
|---|---|
| `okfreq retire TARGET [--path PATH] [--reason TEXT] --yes` | Delete a never-published draft, add its ID to `retired_ids` in `config.yml` and append an entry to `tiers/log.md`. |

Use `retire` for a draft that was never published, for example one merged into
another requirement. A published requirement is archived or superseded instead,
because other documents, commits and reviews may cite it. Once retired that way, it
stays in the bundle until you {ref}`purge <okfreq-purge>` it.

`retire` changes nothing and exits non-zero when `--yes` is absent, the ID is
unknown, the requirement is not a `draft`, another requirement lists it in
`derives_from`, `depends_on` or `relates_to` or in `superseded_by` or `replaced_by`, or a configured source,
test or acceptance marker still names it. The error says which. After a successful retirement,
run `okfreq update-coverage` and `okfreq lint` to refresh generated fields and
indexes of the parents that lost a child.

`okfreq new` allocates one more than the highest number ever used for the tier
prefix and scope, counting existing requirements and retired IDs, so the retired
number, and any number freed by a deletion below the highest, is never handed out
again:

```console
$ okfreq new swrs "Palette search" … --scope palette    # SwRS-…-PALETTE-140
$ okfreq retire SwRS-…-PALETTE-140 --reason "Merged into 139" --yes
Retired SwRS-…-PALETTE-140; its number will not be reused
$ okfreq new swrs "Palette filters" … --scope palette   # SwRS-…-PALETTE-141
```

Deleting a file by hand records nothing: a number freed below the highest is
still skipped, but the highest one would be allocated again. Use `okfreq retire`
for a draft, `okfreq move` for another scope and `okfreq purge` for the superseded
and deprecated requirements.
`okfreq validate` reports an error for a requirement whose ID is in `retired_ids`.

(okfreq-move)=

## Move a requirement

```bash
okfreq move ID --scope SCOPE [--mapping FILE] [--path PATH] [--yes]
okfreq move --from FILE [--mapping FILE] [--path PATH] [--yes]
```

The ID of a requirement holds its scope. `okfreq move` gives it the next ID of
another scope, and it stays the same requirement: same UUID, text, lifecycle and
`owner_email`, and, when it is approved, the same `approved_by` and `approved_at`.
Everything that okfreq reads follows it, the old ID is retired and never given
again, and a file records which old ID became which new one. A requirement of any
lifecycle can be moved. This is the only way to change an ID.

Give `ID` with `--scope`, or `--from` alone; any other combination is a usage
error. The scope is matched without regard to case and must be in `config.yml`.
The tier does not change.

The new ID is `<tier prefix>-<scope token>-<number>`, numbered as by
`okfreq new`: one more than the highest number that an existing or retired ID of
that tier and scope has.

### Move many at once

The bulk file is one flat mapping of requirement ID to the name of the target
scope. A name that ends in `.json` is read as JSON, any other name as YAML, in the
encodings of the {ref}`mapping file <okfreq-trace-compare>`.

```yaml
SwRS-SHOP-CORE-004: export
SwRS-SHOP-CORE-007: export
SwRS-SHOP-EXPORT-002: core
```

All moves happen in one run: numbers are given in the order of the file, and
requirements may go in both directions and cite one another.

### Preview, then apply

Without `--yes`, the command writes nothing and prints what it would do:

```text
SwRS-SHOP-CORE-004 -> SwRS-SHOP-EXPORT-001 (scope core -> export, approval kept)
  requirements/tiers/swrs/core/SwRS-SHOP-CORE-004.md
  -> requirements/tiers/swrs/export/SwRS-SHOP-EXPORT-001.md
  owner: alice@example.org -> bob@example.org
Requirements that name it: 2
  requirements/tiers/strs/core/StRS-SHOP-CORE-001.md
  requirements/tiers/swrs/core/SwRS-SHOP-CORE-006.md (approved, approval kept)
Markers: 5 in 2 files
  src/export.py: 1
  tests/test_export.py: 4
Cited elsewhere, not changed: 2
  docs/export.md:12: SwRS-SHOP-CORE-004
  requirements/config.yml:31: SwRS-SHOP-CORE-004
Nothing was written. Pass --yes to apply.
```

`Requirements that name it` lists the other requirements that the move edits.
`(approved, approval kept)` marks an approved one whose authored text cites a
moved requirement: its ID references change, its approval does not.

The report also says what the move does not see or rewrite. These lines are there
only when they apply:

| Line | Where | Meaning |
|---|---|---|
| `Warning: scope core: a folder of source_dirs outside the project is not scanned` | After `Markers:` | A folder of `source_dirs` or `test_dirs` is an absolute path outside the project. Its markers are not rewritten: correct them yourself. The path of the folder is written nowhere. |
| `W008 FILE: NEW has a known_deviation, but its scope SCOPE follows no standard. …` | After `Markers:` | The `W008` warning that `okfreq validate` will give after this move and does not give before: a requirement with a `known_deviation` leaves a scope that follows a standard for one that follows none. It does not block the move. |
| `Link definitions to check by hand: N` | After `Cited elsewhere` | {ref}`Reference definitions <okfreq-move-definitions>` whose path should change and was not computed. |

With `--yes`, the command builds the plan again from the files, so the IDs are
those of the preview if nothing changed in between. It prints the same report,
then:

```text
Moved 1 requirement. Trace check: OK: 41 requirements before, 41 after, 1 mapped; files, marker counts and scenario fragments are the same.
Mapping: requirements/mappings/move-2026-12-26-1.yml
Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.
```

Run those two commands, correct the citations that were only listed, and commit
the move with its mapping file.

### What is rewritten

| Where | Change |
|---|---|
| Moved requirement | A new file `<tier folder>/<scope folder>/<new ID>.md`; the old file is removed. `id` and `scope` change. Unknown fields, comments and text stay. |
| Relation fields of every requirement | `derives_from`, `depends_on`, `relates_to`, `replaced_by`, `derived_by`, `supersedes`: old ID to new ID. |
| `superseded_by` | A path to a moved file becomes the new path, and a relative path of a moved file is rewritten, both from `tiers/` in the `/` form. |
| Free frontmatter text and bodies of every requirement | Each whole old ID becomes the new one, in code blocks too; `#S<n>` stays. `external_id` and `external_url` are left alone. |
| Links in requirement bodies | A link to a moved file points to its new path. Relative links of a moved file, and relative paths that the project's schema resolves from the document, are computed again from the new folder. |
| Generated Links section | Projected again in every requirement the move touches. |
| Markers | In the configured source and test directories, each marker line that names an old ID gets the new one, for the three keywords, also in {ref}`another letter case <okfreq-move-case>` when the pattern reads it. Every other byte of the file stays: line endings, byte order mark, characters that are not UTF-8, file mode and symbolic links. |
| `config.yml` | The old IDs are added to `retired_ids`; comments and layout stay. |
| `tiers/log.md` | One entry per moved requirement under today's heading. The history is not rewritten. |
| Mapping file | `<bundle>/mappings/move-<date>-<n>.yml`, old ID to new ID, for this run; `<n>` is the first free number of the day. `--mapping FILE` writes it elsewhere instead, as JSON for a `.json` name, and refuses an existing file. {ref}`okfreq purge <okfreq-purge>` writes its own files to the same folder. |

Only whole IDs are replaced: `SwRS-A-001` is not found in `SwRS-A-0010`. All
replacements happen at once, so a new ID is never replaced in turn. A web address
that holds an old ID is not changed; it is listed. In a double-quoted
frontmatter value and in code, an ID right after an escape such as `\n` is a whole
one.

(okfreq-move-definitions)=

A link is an inline link or a reference definition. A line such as
`[Note]: values are rounded`, or a `[TODO]: <old ID>` that names no path, is
text: its old IDs are replaced and nothing else changes. So are a line inside a
running paragraph and code.

The path of a reference definition is computed again where CommonMark reads one:
also with its destination on the next line, in a quote, on the line of a list
marker, indented in a list item, right after a multi-line HTML comment or
indented code, and right after one of these.

**Limit.** A definition is not safe to rewrite when a tab stands before its `[`,
when it is indented four spaces or more right after another definition, or when
a Markdown link is written inside its path. There the old ID is
replaced, but the path of the definition is not computed again, and the command
lists it, in the preview and in the result:

```text
Link definitions to check by hand: 1
  requirements/tiers/swrs/export/SwRS-SHOP-EXPORT-001.md:42: ../core/SwRS-SHOP-CORE-006.md
```

The file is the new one, the line that of the file as it was read, and the path
the one written there before the move. Correct each of them:
`okfreq validate --check-links` does not report a broken reference definition.

No block means that the command left none of the definitions it read to you, not
that every link works. It follows the block rules of CommonMark itself, without a
Markdown parser, and does not resolve a path written with backslash escapes or
HTML entities.

(okfreq-move-case)=

### IDs in another letter case

A `markers.id_pattern` is case-insensitive when it opens with global flags that
include `i`, such as `(?i)(swrs|strs)-[a-z0-9-]+-\d+`. The trace scan then reads
a marker whatever its letter case, and the move follows it. The default pattern
has no such flag: nothing below applies to it.

- In the scanned files, a marker that names a moved ID in another case gets the
  new ID. It is counted in the `Markers:` block.
- Any other whole mention in another case, in a requirement or in a file that is
  read for citations, is not changed. It is listed under
  `Cited elsewhere, not changed` as it is written in the file.
- A text that is exactly the ID of another requirement of the bundle is that
  requirement: it is neither rewritten nor listed.

The trace check of the move knows these markers. When you compare two traces
saved before and after the move with `okfreq trace-compare`, it shows them as
gained: before the move, they named no requirement in its exact letter case.

The log entry names both IDs and scopes:

```markdown
- Moved SwRS-SHOP-CORE-004 (Export rows) from scope core to export; it is now
  SwRS-SHOP-EXPORT-001, approval kept. Its owner was alice@example.org and is now
  bob@example.org. Also edited, approval kept: SwRS-SHOP-CORE-006. The old number is never reused.
```

"Also edited" names the approved requirements that cite a moved one and do not
move themselves.

### What is only listed

`Cited elsewhere, not changed` lists, with file, line and old ID, every old ID that
the move leaves in place in the project folder: in documents, scripts, sources and
tests outside a marker (a docstring, or the second ID of a marker comment),
authored text of an `index.md`, and settings of `config.yml` such as
`report_example`. With git, the files are those git tracks or does not ignore.
Without a repository, without the `git` program, or when `git` fails, every file
outside `.git`, `.venv`, `node_modules` and `__pycache__` is read. Binary files are
skipped, and the list is never cut. The log history, the mapping files and the
bulk file are not listed. When links of `tiers/log.md` point to a file that moves,
one line says how many: `okfreq validate` reports them as `W2` warnings.

### Owner

The owner of a requirement is its `owner_email`, else the default of its tier and
scope. A requirement with its own `owner_email` never changes owner by moving. When
an approved requirement gets another owner, its approval is kept, and the preview
and the log entry name the former and the new owner (`no owner` when there is
none).

### Refusals and exit codes

| Code | Meaning |
|---|---|
| 0 | A preview, or a completed move. |
| 1 | A refusal or a failure. |
| 2 | A usage error, or an unusable or missing `--from` file. |

These refusals are checked before anything is written, in the preview too. All the
problems of a run are printed together.

| Message | Cause and remedy |
|---|---|
| `unknown requirement: ID` | No requirement has this ID. |
| `unknown scope: NAME; config.yml has: core, export` | Use a configured scope, or add it to `config.yml` first. When `config.yml` lists no scope, the line ends with `config.yml has: none`. |
| `ID is already in scope NAME.` | The ID already has the prefix and token of the target scope. |
| `ID is approved, and tier TIER cannot be approved in scope NAME (approval_lock is false). Ask the owner to allow it in config.yml, or keep the requirement where it is.` | An approved requirement cannot go where its tier is not lockable. |
| `NEW does not match markers.id_pattern: its markers would not be read.` | Correct the scope's `id_token` or `markers.id_pattern`. |
| `NEW is already named by markers in FILE, FILE: correct them first.` | A marker names the ID that the move would give. |
| `requirement ID collision: NEW` | The target file already exists. |
| `FILE leaves the project; it is not changed.` | A file to change is a link that leaves the project. |
| `FILE already exists; choose another name.` | The `--mapping` file exists. |
| `FILE names no requirement to move.` | The bulk file is empty, or `{}`. |

A requirement whose ID does not fit its scope, because the `id_token` changed or
the `scope` field was edited by hand, is not "already in" that scope: moving it
there gives it a new number.

An unusable bulk file ends with exit code 2, one `Error:` line on standard error
and nothing on standard output:

| Message | Cause |
|---|---|
| `FILE cannot be read as JSON: DETAIL` (or `as YAML`) | The file does not parse. |
| `FILE is not a mapping of requirement ID to scope.` | It is not one mapping. |
| `FILE: ID must map to the name of one scope.` | A value is not a text, or is `null`. |
| `FILE: the ID KEY must be a text; put it in quotes.` | A key is not a text. |
| `FILE: ID is there twice.` | An ID is written twice. |

### When a move fails

A move is all or nothing. Before the first write, a copy of every file to change or
remove goes to an `okfreq-move-*` folder of the system's temporary folder. After
writing, the markers are scanned again and compared as by
{ref}`trace-compare <okfreq-trace-compare>`, and no old ID may still be a
requirement. If a write or this check fails, or you press Ctrl-C, every file gets
its former content back, created files and folders are removed, and the message
ends with `Nothing was changed.`

When a file cannot be put back, the others are, the copy is kept, and the message
lists each such file: `Restore FILE from COPY`, or `Delete FILE` for a file the
move created. Do what it says, or restore the files from version control.

(okfreq-copies-left)=

After a move that succeeds, or one that is fully undone, the folder of copies is
removed, read-only files included. When it still cannot be removed, the result and
the exit code stay the same, and one line on standard error names the folder for
you to delete:

```text
Warning: the folder of copies could not be removed: /tmp/okfreq-move-4f2a9c1b
```

A folder that is kept on purpose, because a file could not be put back, gets no
such warning: the `Restore` lines name it.

### Limits

- A process killed from outside restores nothing and prints nothing. The copies
  stay in the `okfreq-move-*` folder; version control is the other way back.
- A move changes a scope, not a tier. It does not merge or split requirements,
  choose a number, move source or test files, or renumber scenarios.
- Only the files okfreq reads are rewritten. IDs in other documents, scripts,
  repositories or tools are yours to correct, from the list and the mapping file.
- On Windows, a read-only requirement cannot be moved, because Windows does not
  delete a read-only file: the move fails with `Nothing was changed.` Remove the
  read-only attribute first.

(okfreq-purge)=

## Purge retired requirements

```bash
okfreq purge [--scope SCOPE] [--mapping FILE] [--path PATH] [--yes]
```

A superseded or deprecated requirement stays in the bundle until you purge it.
`okfreq purge` deletes all of them in one run, retires their IDs so that no number
is given again, and writes a file that says what replaces each old ID. Without
`--yes` it writes nothing.

It takes the lifecycle values `superseded` and `deprecated` only, read from the
field that `lifecycle.field` names; `deprecated` is what `okfreq archive` writes.
The reports also call `archived` requirements retired: `purge` keeps those, as it
keeps drafts, proposed and approved requirements and any value of your own.

Without `--scope` every scope is purged. With it, the requirements whose `scope`
field is SCOPE, without regard to case. A scope is known when `config.yml` lists it
or a requirement carries it.

### Preview, then purge

Commit first: after a purge, the text of a purged requirement is only in version
control.

```text
To purge: 3 requirements (2 superseded, 1 deprecated), all scopes
  SwRS-DEMO-CORE-003 (superseded, now SwRS-DEMO-CORE-007): requirements/tiers/swrs/core/SwRS-DEMO-CORE-003.md
  SwRS-DEMO-CORE-004 (superseded, now SwRS-DEMO-CORE-007, also replaced by SwRS-DEMO-CORE-008): requirements/tiers/swrs/core/SwRS-DEMO-CORE-004.md
  SwRS-DEMO-CORE-005 (deprecated, no replacement): requirements/tiers/swrs/core/SwRS-DEMO-CORE-005.md
Requirements whose generated fields change: 3
  requirements/tiers/strs/core/StRS-DEMO-CORE-001.md
  requirements/tiers/swrs/core/SwRS-DEMO-CORE-007.md
  requirements/tiers/swrs/core/SwRS-DEMO-CORE-008.md
Cited elsewhere, not changed: 1
  docs/export.md:12: SwRS-DEMO-CORE-003
Nothing was written. Pass --yes to purge.
```

The lists are complete. `superseded, no replacement in force` means that the chain
ends on a deprecated or an already purged requirement. An approved requirement whose
generated fields change is listed like the others: its approval stays.
`Cited elsewhere, not changed` is the list that
{ref}`okfreq move <okfreq-move>` prints: correct those places yourself.

When a folder of `source_dirs` or `test_dirs` is an absolute path outside the
project, one line before that list says so, in the preview and in the result. A
marker there neither blocks the purge nor is listed: correct it yourself.

```text
Warning: scope core: a folder of source_dirs outside the project is not scanned
```

With a {ref}`case-insensitive id_pattern <okfreq-move-case>`, a marker or another
mention that names a purged requirement in another letter case is listed under
`Cited elsewhere, not changed`. It does not block the purge.

With `--yes`, the command prints the same report without its last line, then:

```text
Purged 3 requirements. Trace check: OK: 41 requirements before, 38 after, 3 mapped; files, marker counts and scenario fragments are the same.
Mapping: requirements/mappings/purge-2026-12-26-1.yml
Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.
```

Run those two commands and commit the purge with its mapping file. With nothing to
purge, with or without `--yes`, the command exits 0, writes nothing and prints
`No superseded or deprecated requirement to purge.`
(`No superseded or deprecated requirement to purge in scope NAME.` with `--scope`).

### What blocks a purge

A purge is refused while something that stays cites a requirement that it would
delete. `okfreq` never corrects a citation for you.

| Citation | In the refusal | How to solve it |
|---|---|---|
| A relation field (`derives_from`, `depends_on`, `relates_to`, `replaced_by`, `superseded_by`) or any other frontmatter text, such as `description` or a field of your own | `cited by ID (depends_on)` | Name the requirement in force, or remove the ID. |
| The body of a requirement: the whole ID, with or without `#S<n>`, in code blocks too, or a link to its file | `cited by ID (body, line 42)` | Rewrite the sentence or the link. The line is the line of the file. |
| A marker: any of the three keywords, in the configured source and test directories, also where the folder does not count that verb | `markers in FILE:LINE` | Move the marker to the requirement in force, or remove it. |

Every requirement that stays is read, whatever its lifecycle. So an `archived`
requirement that cites one blocks, and with `--scope` so does a superseded or
deprecated requirement of another scope: purge that scope first, or every scope.

These do not block: a citation from one purged requirement to another; the generated
`derived_by`, `supersedes` and Links section, from which the purged IDs are taken;
`external_id`, `external_url` and IDs inside a web address; a longer ID that starts
like a purged one; and IDs in other files, which are listed.

### The mapping file

The file holds one entry for each purged requirement, old ID to the requirement in
force that replaces it, or `null`. It is a
{ref}`mapping file of trace-compare <okfreq-trace-compare>`.

```yaml
SwRS-DEMO-CORE-003: SwRS-DEMO-CORE-007
SwRS-DEMO-CORE-004: SwRS-DEMO-CORE-007  # also replaced by SwRS-DEMO-CORE-008
SwRS-DEMO-CORE-005: null
```

The replacement is the end of the `superseded_by` chain, followed through
requirements whether they are purged or not; a draft counts. It is `null` for a
deprecated requirement, and for a chain that ends on a deprecated or an already
purged one. `replaced_by` is never followed: the preview and, in a YAML file, a
comment name those IDs. A JSON file has no comments.

The file is `<bundle>/mappings/purge-<date>-<n>.yml`; `<n>` is the first free number
of the day. `--mapping FILE` writes it elsewhere instead, as JSON for a `.json`
name, and refuses an existing file.

### What is written

| Where | Change |
|---|---|
| Purged requirements | The files are removed. Folders and `index.md` files stay; `okfreq lint` rewrites the indexes. |
| Requirements that stay | The purged IDs leave `derived_by` and `supersedes` (an emptied list stays `[]`), and the Links section is projected again. Nothing else changes: an approved requirement stays approved. |
| `config.yml` | The IDs are added to `retired_ids`; comments and layout stay. `okfreq new` numbers after them, and `okfreq validate` rejects a file that takes one again. |
| `tiers/log.md` | One entry under today's heading, whatever the number of requirements. |
| Mapping file | As above. |

The log entry is one line:

```markdown
- Purged 12 retired requirements (scope core): 10 superseded, 2 deprecated. Their numbers are never reused. Old ID to replacement: `requirements/mappings/purge-2026-12-26-1.yml`.
```

The history of the log is not rewritten. When its links point to a purged file, the
preview says how many; `okfreq validate` reports them as `W2` warnings.

### Purge refusals

A preview or a completed purge exits 0. A refusal or a failure exits 1. The
refusals are checked in the preview too, and all of them are printed together on
standard error, in place of the report.

| Message | Cause and remedy |
|---|---|
| `cannot purge ID (now NEW): cited by ...` | See {ref}`what blocks a purge <okfreq-purge>`. `(now NEW)` is the requirement in force; `(no replacement)` when there is none. |
| `cannot purge ID (now NEW): markers in FILE:LINE, FILE:LINE` | A marker still names the requirement. |
| `unknown scope: NAME; config.yml has: core, export; requirements also have: legacy` | Use one of these. The last part is there only when requirements carry a scope that `config.yml` does not list. |
| `ID is superseded, but superseded_by names no requirement: correct it first (okfreq validate).` | The field is absent, or names neither a requirement nor an already purged one. |
| `supersession cycle A -> B -> A: correct it first.` | Break the cycle. |
| `FILE already exists; choose another name.` | The `--mapping` file exists. |
| `FILE leaves the project; it is not changed.` | A file to change or delete is a link that leaves the project. |

### When a purge fails

A purge is all or nothing. Before the first write, a copy of every file to change or
delete goes to an `okfreq-purge-*` folder of the system's temporary folder. The
retired IDs and the mapping file are written first, then the requirements that stay
and the log, and the files are deleted last. The markers are then scanned again and
compared as by {ref}`trace-compare <okfreq-trace-compare>`, and no purged ID may
still be a requirement. If a write, a deletion or this check fails, or you press
Ctrl-C, every file gets its former content back, and the message ends with
`Nothing was changed.` A file that cannot be put back is listed with its copy:
`Restore FILE from COPY`.

The folder of copies is removed as {ref}`after a move <okfreq-copies-left>`. When
it cannot be, the result and the exit code stay the same, and standard error has
`Warning: the folder of copies could not be removed: FOLDER`.

A process killed from outside restores nothing. Run `okfreq purge --yes` again: it
finishes the work. That second run writes its own mapping file and log entry, and
maps to `null` a chain whose replacement is already deleted: keep the first mapping
file, which holds the full replacements. You can instead restore the files from
version control.

### Purge limits

- The text of a purged requirement is kept only by version control.
- The history of an HTML report no longer shows it. The coverage figures of the reports
  do not change, because they already leave retired requirements out; the JSON report
  loses the record of each purged requirement.
- A purge takes every superseded or deprecated requirement of the scopes chosen. It
  does not delete one chosen requirement, a draft or another lifecycle, and it has
  no undo.
- Only the files okfreq reads are changed. IDs in other documents, repositories or
  tools are yours to correct, from the list and the mapping file.

## See also

- [Configuration](okfreq-configuration) — hierarchy, scopes, markers, and generated fields.
- [Frontmatter](okfreq-frontmatter) — authored and generated field ownership.
- [Requirements traceability tutorial](../tutorials/okfreq-traceability) — end-to-end workflow.
- [Acceptance paths reference](okfreq-acceptance-paths) — `scenarios:`, `@accepts_req`, `#S<n>`, counters, findings and worked examples.
- [Why acceptance paths](../explanation/okfreq-acceptance-paths) — choosing the verb by execution cost.
- [Coverage boundaries](../explanation/okfreq-coverage-boundaries) — why test execution and pass/fail results are not parsed yet.
