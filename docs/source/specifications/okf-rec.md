# OKF-REC

OKF-REC is a set of requirements kept as an OKF bundle, in two tiers: stakeholder requirements
(StRS) and software requirements (SwRS). The command is `okfreq` (also `okf-schema req`).

## Why it exists

A requirement that lives in a ticket or a wiki page drifts. The code changes, the test changes, the
page stays as it was, and nobody can say which test checks which statement. Identifiers get reused
for something else. A change of meaning slips in without the person who owns the requirement hearing
about it.

OKF-REC keeps each requirement as a small Markdown file with an ID that is never reused. A
software requirement names the stakeholder requirement it serves, and a one-line marker in a source
or test file links the code to the requirement. `okfreq` reads those markers, writes the lists of
linked files, and tells you what is missing. It does not run your tests. A marker is a link, and the
report says so.

## What it looks like

```text
requirements/
├── config.yml                 # tiers, scopes, marker keywords, coverage mode
├── guidelines/
│   └── requirements.guidelines.md
├── mappings/                  # old to new IDs, written by okfreq move and purge
└── tiers/                     # this folder is the OKF bundle
    ├── index.md
    ├── log.md
    ├── _schema/               # one schema per tier
    ├── strs/                  # StRS-<scope>-<number>.md
    └── swrs/                  # SwRS-<scope>-<number>.md
```

`okfreq init requirements` creates it, except `mappings/`: `okfreq move` and `okfreq purge` write
it when requirements move or are purged, and you commit it. The source and test folders that the markers are read
from are set per scope in `config.yml`; a new project reads `src` and `tests`.

The complete rules are in the
[OKF-REC specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-rec.md). It can
be read without the OKF text. The examples below are run by the test suite, on the tool as it is today.

## Two tiers, one chain

A stakeholder requirement says what someone observes. A software requirement says what the software
does, in terms a test can check, and points to the stakeholder requirement it serves with
`derives_from`. The examples start from this stakeholder requirement:

<!-- fixture: strs-parent file=requirements/tiers/strs/StRS-demo-001.md -->

```markdown
---
type: StRS
id: StRS-demo-001
uuid: 11111111-1111-4111-8111-111111111111
title: A user exports reports
description: The tool SHALL export reports.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: StRS
derives_from: []
user_need: Users review the figures offline.
---

## A user exports reports

### Normative behavior

The tool SHALL export reports.

## User Need

Users review the figures offline.
```

A software requirement that derives from it:

<!-- valid: swrs-ok file=requirements/tiers/swrs/SwRS-demo-002.md -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
annotation_exemption: false
---

## The export writes CSV

### Normative behavior

The service SHALL write the selected rows as CSV.

### Scenario (nominal): Two rows are selected

- WHEN the user exports them
- THEN the file holds both rows

### Verification notes

- Method: test
```

You create files like these with `okfreq new strs` and `okfreq new swrs`, which choose the ID and
the UUID. An ID has the form `<prefix>-<scope>-<number>`. It changes only through `okfreq move`,
which moves the requirement to another scope and keeps its UUID, and an old ID is never reused, even
after the requirement is retired or moved. Leave out `annotation_exemption` and `okfreq validate` refuses the
file:

<!-- invalid: swrs-without-exemption file=requirements/tiers/swrs/SwRS-demo-002.md expect=error message="'annotation_exemption' is a required property" -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
---

## The export writes CSV

### Normative behavior

The service SHALL write the selected rows as CSV.

### Scenario (nominal): Two rows are selected

- WHEN the user exports them
- THEN the file holds both rows

### Verification notes

- Method: test
```

## Who writes what

Some fields are yours and some belong to the tool. You write `title`, `description`, `derives_from`,
`scenarios` and the lifecycle. `okfreq` writes `status`, `derived_by`, `supersedes`, the three
`..._in_files` lists, `verified` and `default_owner_email`. Run `okfreq update-coverage requirements`
or `okfreq lint requirements` to refresh them, and do not edit them by hand.

The lifecycle `req_lifecycle` has five values: `draft`, `proposed`, `approved`, `deprecated` and
`superseded`. Only a person, or a command a person runs, changes it. Approval is the owner's decision:
a coding agent never approves a requirement on its own, and records the owner's email and the date
only when the owner has agreed.

## Replace a requirement

When a requirement is replaced, it stays in place with its ID and its UUID. `okfreq supersede OLD NEW
[NEW...] --yes` records the replacement. The first `NEW` is the main one: it goes in
`superseded_by`, as one path. Any others go in `replaced_by`, by ID. After
`okfreq supersede SwRS-demo-001 SwRS-demo-002 SwRS-demo-003 --yes` and `okfreq update-coverage`, the old
requirement reads:

<!-- valid: replacement file=requirements/tiers/swrs/SwRS-demo-001.md -->

```markdown
---
type: SwRS
id: SwRS-demo-001
uuid: 33333333-3333-4333-8333-333333333331
title: The export writes text
description: The service SHALL write the selected rows as text.
project: demo
scope: default
req_lifecycle: superseded
status: deprecated
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
annotation_exemption: false
superseded_by: /swrs/SwRS-demo-002.md
replaced_by: [SwRS-demo-003]
---

## The export writes text
```

<!-- valid: replacement file=requirements/tiers/swrs/SwRS-demo-002.md -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 33333333-3333-4333-8333-333333333332
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
annotation_exemption: false
supersedes: [SwRS-demo-001]
---

## The export writes CSV

### Normative behavior

The service SHALL write the selected rows as CSV.

### Scenario (nominal): Two rows are selected

- WHEN the user exports them
- THEN the file holds both rows

### Verification notes

- Method: test
```

<!-- valid: replacement file=requirements/tiers/swrs/SwRS-demo-003.md -->

```markdown
---
type: SwRS
id: SwRS-demo-003
uuid: 33333333-3333-4333-8333-333333333333
title: The export writes JSON
description: The service SHALL write the selected rows as JSON.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from: [StRS-demo-001]
annotation_exemption: false
supersedes: [SwRS-demo-001]
---

## The export writes JSON

### Normative behavior

The service SHALL write the selected rows as JSON.

### Scenario (nominal): Two rows are selected

- WHEN the user exports them
- THEN the file holds both rows

### Verification notes

- Method: test
```

`supersedes` on the new requirements is generated. `okfreq retire` refuses to delete a requirement
that another one names in either field.

The old requirement keeps its file until you ask `okfreq purge` to delete the superseded and
deprecated requirements. It refuses while a requirement that stays or a marker still cites one,
retires their IDs and writes a mapping file of old ID to replacement. Preview it first: without
`--yes` it writes nothing.

## A standard and its deviations

Part of a product often just implements a published standard. Writing that standard again as
requirements helps nobody. A scope names it instead, in `follows` of `config.yml`, and a requirement
says where its behaviour differs, in `known_deviation`. The reports list those differences for each
scope. They are what the project wrote: `okfreq` does not check conformance, so an empty list is not a
proof of it.

## Check the wording

A new project checks how its requirements are written: the `wording` key of `config.yml` lists ten
rules, all as warnings. A requirement that breaks one gets the warning `W007`, or an error when the
level of the rule is `error`. A project that has no `wording` key has no rule. The requirements of
this page break none: a title in the present tense, one `SHALL` in the description, the sections of
their tier and a kind on each scenario heading. The checks read the form of a text, not its meaning.
The rules and their settings are in the
[configuration reference](../reference/okfreq-configuration.md).

## Keep notes out of `tiers/`

Every Markdown file under `tiers/` is read as a requirement. A glossary or a design note
belongs next to the requirements folder, not inside it:

<!-- invalid: annex-inside file=requirements/tiers/notes.md expect=error -->

```markdown
# Notes

Some notes that are not a requirement.
```

This file has no frontmatter and no `id`, so `okfreq validate` reports an error. Move it out of `tiers/`.

## Tracing in code

This section follows one small feature, from the requirement to the tests that cover it. The
project reads the acceptance paths of each stakeholder requirement, which is the third coverage
mode: set `strs_test_coverage_mode: linked-swrs-and-acceptance-paths` in `config.yml`.

The feature exports a report as CSV. Start with the stakeholder requirement, with one main path, `S1`:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=requirements/tiers/strs/StRS-default-001.md -->

```markdown
---
type: StRS
id: StRS-default-001
uuid: 65186664-d106-4976-90e1-19110d402306
title: Readable reports
description: The tool SHALL export the rows of a report as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: StRS
derives_from: []
user_need: Users review the figures in a spreadsheet.
scenarios:
- id: S1
  title: Export a report
---

## Readable reports

### Normative behavior

The tool SHALL export the rows of a report as CSV.

### Main paths

#### Path S1: Export a report

1. The user opens a report.
2. The user asks for a CSV export.
3. The user opens the file in a spreadsheet and sees the same rows.

## User Need

Users review the figures in a spreadsheet.
```

Then the software requirement that derives from it. It declares one scenario, `S1`:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=requirements/tiers/swrs/SwRS-default-001.md -->

```markdown
---
type: SwRS
id: SwRS-default-001
uuid: 7fc5095c-829b-4966-8cfa-890df3608fff
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: draft
status: draft
origin: native
tier: SwRS
derives_from:
- StRS-default-001
annotation_exemption: false
scenarios:
- id: S1
  title: Selected rows are written
---

## The export writes CSV

### Normative behavior

The service SHALL write the selected rows as CSV.

### Scenario S1 (nominal): Selected rows are written

- GIVEN a report with three rows
- WHEN the service writes the rows
- THEN the output holds one CSV line per row

### Verification notes

- Method: test
```

The source file says which software requirement it implements. A marker starts its line, after an
optional comment opener:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=src/export.py -->

```python
# @implements_req SwRS-default-001
def export_rows(rows):
    return "\n".join(",".join(row) for row in rows)
```

A test names the requirement it checks. Because `SwRS-default-001` declares scenarios, the marker
carries the scenario in a fragment, `#S1`:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=tests/test_csv.py -->

```python
# @tests_req SwRS-default-001#S1
def test_rows_become_csv_lines():
    ...
```

A higher-level test traces the stakeholder path with the same kind of marker, aimed at the
stakeholder requirement:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=tests/test_report_flow.py -->

```python
# @tests_req StRS-default-001#S1
def test_export_flow():
    ...
```

The acceptance test, the one closest to the real product, accepts the same path with
`@accepts_req`:

<!-- valid: tracing mode=linked-swrs-and-acceptance-paths file=tests/test_acceptance.py -->

```python
# @accepts_req StRS-default-001#S1
def test_user_sees_the_rows():
    ...
```

No marker links one test to another. The two tests meet because they name the same path,
`StRS-default-001#S1`, one with `@tests_req` and the other with `@accepts_req`. The report shows
them together under that path.

Now run `okfreq update-coverage requirements`. It writes `implemented_in_files`, `tested_in_files` and
`accepted_in_files` into the two requirement files, and `okfreq validate requirements` reports
`2 requirements, 0 errors, 0 warnings`. To see the links as the tool read them, run
`okfreq trace requirements --json`. The `scenario_markers` list holds one entry for each marker that
has a fragment:

<!-- json: scenario-markers -->

```json
[
  {"marker": "accepts", "id": "StRS-default-001", "fragment": "S1", "file": "tests/test_acceptance.py", "line": 1},
  {"marker": "tests", "id": "SwRS-default-001", "fragment": "S1", "file": "tests/test_csv.py", "line": 1},
  {"marker": "tests", "id": "StRS-default-001", "fragment": "S1", "file": "tests/test_report_flow.py", "line": 1}
]
```

`okfreq generate-report requirements` writes the report. Its summary reads
`StRS paths: tested 1/1, accepted 1/1`: the one path of the stakeholder requirement has a test and
an acceptance test.

A marker is a link, not a proof. `okfreq` does not run `test_acceptance.py`, so the JSON report keeps
`execution_evidence.status: not_collected`. Run your tests in your usual way.

A software requirement in force (not `draft`, `deprecated` or `superseded`) and not exempt needs an
implementation marker and a test marker. Without one of them, `okfreq validate` gives the warning
`W006`, or an error when `config.yml` sets `missing_markers: error`. The requirements of this page are
drafts or have both.

### When a link is missing

Delete `tests/test_acceptance.py` and run `okfreq validate requirements` again. The path no longer
has an acceptance test, and the tool says so with the warning `W004`:

```text
W004 requirements/tiers/strs/StRS-default-001.md: StRS-default-001 has no acceptance test: no @accepts_req marker that counts names it. Mark the test closest to the final product that walks each main path with @accepts_req StRS-default-001#S<n> ...
```

The command still exits with 0, because `W004` is a warning. In the report, the summary now reads
`StRS paths: tested 1/1, accepted 0/1` and the stakeholder requirement is not covered.

Put the test back, then drop the fragment from `tests/test_csv.py`, so that the line reads
`# @tests_req SwRS-default-001`. That is an error, since the requirement declares scenarios:

```text
Error: tests/test_csv.py:1: @tests_req SwRS-default-001 has no scenario fragment; SwRS-default-001 declares scenarios S1: write @tests_req SwRS-default-001#S<n> (this marker does not count)
```

`okfreq validate` exits with 1, and the marker does not count until you add `#S1` back.

## Where to go next

- The [OKF-REC specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-rec.md)
  for every field, marker, coverage mode and the JSON report.
- The [requirements traceability tutorial](../tutorials/okfreq-traceability.md), which adds the
  requirements layer to an existing project.
- The [okfreq commands](../reference/okfreq-cli.md) and the
  [frontmatter reference](../reference/okfreq-frontmatter.md).
- [OKF-schema](okf-schema.md), the generic rules this page relies on.
