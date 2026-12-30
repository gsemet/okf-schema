# OKF-REC specification

| | |
|---|---|
| **Specification** | OKF-REC: requirements kept as an OKF bundle, with stakeholder and software tiers |
| **Command** | `okfreq` (the same commands are `okf-schema req`) |
| **Base** | [OKF 0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md) (a copy is in [okf-v0.3.md](../../skills/okf-schema/references/okf-v0.3.md)) and [OKF-schema](okf-schema.md) |
| **Tool version** | 0.23.2 |
| **Companions** | [OKF-schema](okf-schema.md) (the generic rules) and [OKF-KB](okf-kb.md) (the knowledge base) |

This document says how requirements are stored, which fields a requirement has, who writes each
field, how a requirement changes state, how source and test files are linked to it, and which
command checks each rule. It can be read on its own.

The `tiers/` folder of a requirements project is a valid OKF 0.3 bundle. A requirements project
follows OKF-REC when its requirements pass `okfreq validate`.

This file is a repository document. It is not part of the wheel and not part of the installed skills.

## Terms

The words MUST, MUST NOT, SHOULD and MAY are used as in
[RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

- **StRS**: a stakeholder requirement. It says what a stakeholder observes.
- **SwRS**: a software requirement. It says what the software does and what tests can observe.
- **Tier**: StRS or SwRS. The projects may configure other tiers.
- **Author**: the person or the agent that writes the file by hand.
- **Tool**: `okfreq`, when it writes the field itself.
- **Owner**: the person who agrees that a requirement is frozen.
- **Marker**: a keyword in a source or test file followed by a requirement ID: `@implements_req`,
  `@tests_req` or `@accepts_req`. A marker is a link, not a proof.
- **Annex**: a Markdown file of the project that is not a requirement.

## How the examples are checked

Every example is written in a new project that `okfreq init` creates, and given to `okfreq validate`.
A file shown as `fixture` is written beside every example of this page. The examples that are marked
`valid` give exit code 0. The examples marked `invalid` give exactly the number of errors they name:
the test counts one `error` for each line that starts with `Error:`. Warnings are named by their code
(`W003`, `W004`, `W006`, `W007`).

The fixture is a StRS that the software requirements derive from:

<!-- fixture: strs-parent file=tiers/strs/StRS-demo-001.md -->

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

## Layout

`okfreq init PATH` creates this project, and never replaces a file that exists:

```text
requirements/
  config.yml                           # tiers, scopes, markers, generated fields
  guidelines/requirements.guidelines.md
  tiers/                               # the OKF bundle
    index.md
    log.md
    _schema/base.schema.yaml           # fields of every tier
    _schema/strs.schema.yaml
    _schema/swrs.schema.yaml
    strs/                              # one folder for each tier
    swrs/
  mappings/                            # old to new IDs, written by okfreq move and purge
```

1. A requirement MUST be a Markdown file under `tiers/`, in the folder of its tier.
2. `config.yml` MUST name each tier with its folder, its prefix, the tiers it derives from and
   whether the owner can freeze it (`approval_lock`). By default, a StRS can be frozen and a SwRS cannot.
3. A file under `tiers/` that has no frontmatter or no `id` is an error. An annex MUST be kept
   outside `tiers/`.
4. The files of `tiers/_schema/` are the schemas. A project MAY change them. `okfreq init` never
   replaces them.
5. `tiers/index.md`, the scope indexes and the reports are generated. They SHOULD be regenerated with
   `okfreq index`, never edited.
6. `mappings/` is written by `okfreq` when requirements move or are purged: one file for each run,
   old ID to new ID or `null`. It SHOULD be committed with the change. It is never under `tiers/`, and `okfreq init` does not
   create it.

## Identity

1. An `id` has the form `<tier prefix>-<scope>-<number>`, as in `StRS-default-001`. It is allocated by
   `okfreq new`. It changes only through `okfreq move`, which moves the requirement to another
   scope and keeps its `uuid`. An old ID is never reused, even after the requirement is retired or
   moved.
2. The `uuid` is a UUID that identifies the requirement for good. `okfreq new` generates it, and an
   imported requirement MUST bring its own.
3. The `id_pattern` of `config.yml` is the regular expression that reads an ID in a marker. It MUST
   NOT accept `#`, because a `#S<n>` fragment follows the ID.

## Fields

An author writes the authored fields. The tool writes the generated ones, with `okfreq update-coverage`,
`okfreq lint` or the command that changes the state. The names of the generated fields are in
`generated_fields` of `config.yml`; a field that is not listed is left alone.

| Field | Tier | Required | Written by | Meaning |
|---|---|---|---|---|
| `type` | both | yes | author | The tier: `StRS` or `SwRS`. It selects the schema. |
| `id` | both | yes | tool at creation | Stable identifier. |
| `uuid` | both | yes | tool at creation | Global identity. |
| `title`, `description` | both | yes | author | Name, and the statement of the requirement. |
| `project`, `scope` | both | yes | author | Product, and the scope that maps the requirement to source and test folders. |
| `tier` | both | yes | author | Tier label. |
| `origin` | both | yes | author | `native`, `imported` or a tool name. |
| `req_lifecycle` | both | yes | author or a command | State of the requirement (see [Lifecycle](#lifecycle)). |
| `derives_from` | both | yes (a SwRS needs at least one StRS) | author | IDs of the higher requirements. |
| `user_need` | StRS | yes | author | The need of the stakeholder, apart from the normative statement. |
| `annotation_exemption` | SwRS | yes | author | `true` when source and test markers cannot apply. `exemption_reason` is then required. |
| `exemption_reason` | SwRS | when exempt | author | Why, and where the other evidence is. |
| `acceptance_exemption`, `acceptance_exemption_reason` | StRS | no | author | Waiver of acceptance for the whole StRS (mode with acceptance paths only). |
| `depends_on`, `relates_to` | both | no | author | IDs of prerequisites, and of related requirements. No generated inverse. |
| `superseded_by` | both | when superseded | `okfreq supersede` | One path to the main replacement, from `tiers/` (`/swrs/SwRS-demo-002.md`). |
| `replaced_by` | both | no | `okfreq supersede` | IDs of the other replacements. Only beside `superseded_by`. |
| `scenarios` | both | no | author | Main paths of a StRS, transitions of a SwRS: `{id: S<n>, title: ...}`. |
| `known_deviation` | both | no | author | Where the behaviour deviates from the standard its scope follows (see [Standard of a scope](#standard-of-a-scope)). |
| `verification_method`, `verification_criteria`, `external_id`, `external_url` | both | no | author | Free information. |
| `owner_email` | both | no | author | Owner, when it differs from the one of `config.yml`. |
| `approved_by`, `approved_at` | both | when approved | author, on the agreement of the owner | Email of the owner, and ISO 8601 date and time with a UTC offset. A bare date is refused. |
| `status` | both | generated | tool | OKF lifecycle, from `req_lifecycle`. |
| `verified` | both | generated | tool | `{by: human:<approved_by>, at: <approved_at>}`. |
| `default_owner_email` | both | generated | tool | Owner resolved from `config.yml`. |
| `derived_by`, `supersedes` | both | generated | tool | Inverse of `derives_from` and of `superseded_by`. |
| `implemented_in_files` | SwRS | generated | tool | Source files with an `@implements_req` marker. |
| `tested_in_files` | both | generated | tool | Test files with an `@tests_req` marker. On a StRS only in the mode with acceptance paths. |
| `accepted_in_files` | StRS | generated | tool | Test files with an `@accepts_req` marker, in the mode with acceptance paths only. |

Unknown fields are allowed and preserved.

A SwRS MUST declare `annotation_exemption`, as in the next example. A SwRS that is stated without it
is refused.

<!-- valid: swrs-ok file=tiers/swrs/SwRS-demo-002.md -->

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

<!-- invalid: swrs-without-exemption file=tiers/swrs/SwRS-demo-002.md expect=error message="'annotation_exemption' is a required property" -->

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

The error names the file and the missing property, and `okfreq validate` exits with 1.

## Lifecycle

`req_lifecycle` has five values. Only a person, or a command that a person runs, changes it. `okfreq`
never infers it.

| State | `status` generated | Meaning | Change rule |
|---|---|---|---|
| `draft` | `draft` | A proposal, not implemented. | Free. `okfreq retire` can delete it. |
| `proposed` | `stable` | In force, not frozen. | Through the usual plan and review. |
| `approved` | `stable` | Frozen by the owner. | A change of meaning needs the explicit agreement of the owner, recorded in `approved_by` and `approved_at`. Only where `approval_lock` is true. |
| `deprecated` | `deprecated` | No longer in force, no replacement (`okfreq archive`). | Kept until purged, its ID is never reused. |
| `superseded` | `deprecated` | Replaced (`okfreq supersede`). | Kept until purged, with `superseded_by`. |

1. An `approved` requirement MUST have `approved_by` and `approved_at`, and its tier and scope MUST be
   lockable.
2. A coding agent MUST NOT approve a requirement or change an approved one on its own decision. When
   its task changes one, it records the email of the owner and the current date and time, names the
   requirement in the pull request and asks the owner to review the file.
3. An edit that only adds `scenarios:` to the frontmatter of an approved requirement, or only adds
   `known_deviation` and leaves the body intact, MAY keep `approved_by` and `approved_at`. It MUST be
   logged in `tiers/log.md`. Changing or removing a deviation already written is not covered.
4. `status` MUST agree with `req_lifecycle`. `okfreq update-coverage` and `okfreq lint` write it.

A value outside the five is refused, and `status` no longer agrees with it. This is the SwRS of the
first example with `req_lifecycle: finished`:

<!-- invalid: lifecycle-unknown file=tiers/swrs/SwRS-demo-002.md expect=W006,error,error,error message="'finished' is not one of ['draft', 'proposed', 'approved', 'deprecated', 'superseded']" -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: finished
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

`okfreq validate` prints three errors and exits with 1: the value is not one of the five, `status` does
not match it (`run okfreq update-coverage`), and the lifecycle is invalid. It also prints the warning
`W006`: an unknown value counts as in force, and no file names the requirement (see
[Missing markers](#missing-markers)).

## Replacement

A superseded requirement keeps its file, its ID and its UUID until it is purged.

1. `superseded_by` is one path, to the main replacement, and is required when `req_lifecycle` is
   `superseded`. It MUST be absent in any other state.
2. `replaced_by` lists the IDs of the other replacements. It MUST NOT appear without `superseded_by`
   and is absent when there is one replacement.
3. A target MUST exist, MUST NOT be the requirement itself and MUST NOT be listed twice. The two fields
   MUST NOT form a cycle. A chain (`A` replaced by `B`, `B` by `C`) is allowed.
4. `supersedes` on a replacement is generated: the IDs of the requirements it replaces.
5. `okfreq supersede OLD NEW [NEW...] --yes` writes the two fields and the state in one step. The first
   replacement is the main one.
6. `okfreq retire` MUST refuse a requirement that another one names in either field.
7. `okfreq purge` deletes the `superseded` and `deprecated` requirements, and no other. It MUST refuse
   to delete one that a requirement that stays cites, in its frontmatter or its body, or that a marker
   names. The generated fields and Links section cite nothing.
8. `okfreq purge` MUST add each purged ID to `retired_ids` and MUST record it in a mapping file with
   the requirement in force at the end of its `superseded_by` chain, or `null`.

This is the result of `okfreq supersede SwRS-demo-001 SwRS-demo-002 SwRS-demo-003 --yes`, then
`okfreq update-coverage`:

<!-- valid: replacement file=tiers/swrs/SwRS-demo-001.md -->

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

<!-- valid: replacement file=tiers/swrs/SwRS-demo-002.md -->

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

<!-- valid: replacement file=tiers/swrs/SwRS-demo-003.md -->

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

A requirement that is `superseded` and has no `superseded_by` is refused:

<!-- invalid: superseded-without-target file=tiers/swrs/SwRS-demo-001.md expect=error message="superseded_by" -->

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
---

## The export writes text
```

The old text of `superseded_by` (a list, or an ID) is no longer read: the error shows what to write.

## Links

1. The relations `derives_from`, `derived_by`, `depends_on`, `superseded_by`, `replaced_by`,
   `supersedes` and `relates_to` are shown as Markdown links in one generated section at the end of the
   body, between `<!-- okf:links:start -->` and `<!-- okf:links:end -->`. The tool writes it.
2. A value that does not resolve stays as code, so the section never holds a broken link.
3. A path to a source or test file (`implemented_in_files`) leaves the bundle and is never projected.
4. `okfreq lint --check` and `okfreq update-coverage --check` fail when the section, `status` or
   `verified` is stale.

## Annexes

An annex is a Markdown file that is not a requirement: a glossary, a note, a plan. It MUST be kept
outside `tiers/`, because every Markdown file under `tiers/` is read as a requirement.

<!-- valid: annex-outside file=notes/glossary.md -->

```markdown
# Glossary

A **row** is one line of a report.
```

<!-- invalid: annex-inside file=tiers/notes.md expect=error -->

```markdown
# Notes

Some notes that are not a requirement.
```

The second file has no frontmatter and no `id`: it is an error. The fix is to move it out of `tiers/`.

## The bundle boundary

A requirements project follows the rule of [OKF-schema](okf-schema.md#the-bundle-boundary): a link
inside `tiers/` that leaves the bundle MUST NOT be followed. A symbolic link, to a file or to a
directory, and a Windows junction are such links when their target is outside `tiers/`, `_schema/`
included.

| Command | With such a link |
|---|---|
| `okfreq validate`, `lint`, `index`, `search`, `trace`, `status`, `graph`, `update-coverage`, `generate-report`, `new strs`, `new swrs`, `archive`, `retire`, `supersede`, `move`, `purge` | Refuses and exits with 2, whatever the options and beside any other error. Reads nothing behind the link and writes nothing. |

The message is `Error: TIERS: Concept path is outside the bundle: PATH (bundle: TIERS). Copy the content into the bundle, or remove the link.`, where `TIERS` is the `tiers/` folder and `PATH` is the link as seen from it. It goes to standard error.

- The refusal is printed alone. The other errors appear once the link is removed, and `validate` and
  `lint` then exit with 1 for them.
- `validate --json` still prints its JSON object on standard output: the message, without `Error: `,
  is the only entry of `errors`, `warnings` and `infos` are empty, and `requirements` is 0.
- An error in the command line itself keeps its own exit code.
- The functions of the Python API that load the requirements raise `BundleBoundaryError`.
- Limit: the check does not see a link whose name starts with a dot, or a link in a directory whose
  name starts with a dot. Such a link is not refused, and okfreq can read what is behind it.

## Markers

Three markers link files to requirements. Their keywords are set under `markers` of `config.yml`.
Two markers MUST NOT share one keyword.

| Marker | Written in | Names | Meaning |
|---|---|---|---|
| `@implements_req ID` | the `source_dirs` of the scope | a SwRS | This code implements the requirement. On a StRS, it is only evidence that is never source coverage. |
| `@tests_req ID` | the `test_dirs` of the scope | a SwRS or a StRS | This test checks the requirement or one of its scenarios. |
| `@accepts_req ID` | the `test_dirs` of the scope | a StRS | This test is the acceptance test of the StRS or of one of its main paths. |

1. A marker gives one ID, and at most one fragment: `@tests_req SwRS-demo-002#S1`. Only `#S` and
   digits is a fragment. Any other suffix is ignored.
2. A marker that names an unknown ID is listed as missing, as every marker is.
3. A marker is a link. `okfreq` does not run the test and does not read its result. The report keeps
   `execution_evidence.status: not_collected`.
4. `okfreq update-coverage` scans the files and writes the generated `..._in_files` fields.

### Missing markers

In every coverage mode, `okfreq validate` and `okfreq lint` report a requirement when all of this is
true:

- its tier is a leaf tier, one that no other tier derives from (the SwRS, in a new project);
- its lifecycle is not `draft`, `deprecated` or `superseded`;
- its `annotation_exemption` is not `true`;
- no `@implements_req` marker names it in the `source_dirs`, or no `@tests_req` marker names it in the
  `test_dirs`. `@accepts_req` is not a test marker.

There is one finding for each such requirement, and it says which marker is missing. One marker of
each kind is enough, whatever the number of scenarios. The optional `missing_markers` of `config.yml`
sets the level:

| `missing_markers` | Finding | Exit code |
|---|---|---|
| absent, or `warning` | `W006` | Not changed by it. |
| `error` | An error without a code, ending in `(missing_markers: error)`. | 1 |
| any other value | The configuration is refused when it is read. | 1 |

This SwRS is in force, and the project has no source or test file that names it:

<!-- invalid: missing-markers file=tiers/swrs/SwRS-demo-002.md expect=W006 message="has no implementation marker (@implements_req) in the source_dirs and no test marker (@tests_req) in the test_dirs of config.yml" -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: proposed
status: stable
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

`okfreq validate` prints the warning `W006` and exits with 0. The same requirement, in a project whose
`config.yml` asks for the error:

<!-- invalid: missing-markers-error file=config.yml expect=error message="(missing_markers: error)" -->

```yaml
version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}
missing_markers: error
```

<!-- invalid: missing-markers-error file=tiers/swrs/SwRS-demo-002.md -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV.
project: demo
scope: default
req_lifecycle: proposed
status: stable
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

`okfreq validate` prints one error and exits with 1, and `okfreq lint` then writes nothing. A value
that is not one of the two is refused:

<!-- invalid: missing-markers-unknown file=config.yml expect=error message="unsupported missing_markers: strict; expected one of: warning, error" -->

```yaml
version: 1
missing_markers: strict
```

`okfreq validate` prints one error and exits with 1. No requirement is read.

A marker is a link, not a proof that the test passes or that the code is right. When every requirement
is reported, look first at the folders of the scopes: `okfreq trace --json` lists a missing folder
under `warnings`.

## Wording rules

The optional `wording` key of `config.yml` lists checks of how requirements are written. Each rule
has a `level`:

| `level` | Finding | Exit code |
|---|---|---|
| `off`, or the rule is not listed | None. | Not changed. |
| `warning` | `W007` | Not changed by it. |
| `error` | An error without a code, ending in `(wording.<rule>.level: error)`. | 1 |

`okfreq init` writes the ten rules as warnings in a new `config.yml`. A project whose `config.yml`
has no `wording` key has no rule. `okfreq validate` and `okfreq lint` report each requirement that
is not `deprecated` or `superseded`, once for each rule that it breaks:

| Rule | A requirement breaks it when | Setting and default |
|---|---|---|
| `one_shall` | its `description` does not hold exactly one `SHALL`; `SHALL NOT` counts as one | none |
| `description_length` | its `description` has too many words | `max_words`: 60 |
| `implementation_detail` | its `title` or `description` holds inline code, or a number with a unit | `units`: `px`, `ms` |
| `title_length` | its `title` has too many characters | `max_characters`: 70 |
| `title_imperative` | its `title` starts with one of the verbs | `verbs`: a list of English verbs |
| `subject` | the words before `SHALL`, back to a comma or `then`, are not a listed name | `names`: empty, which reports nothing |
| `actors` | the `title` of a StRS names no listed actor | `names`: empty, which reports nothing |
| `sections` | a mandatory section of its tier is missing or out of order | `tiers`: the lists of section names |
| `scenario_kind` | a `###` heading whose first word is `Scenario`, in any letter case, has no kind in parentheses before its title, or an unknown one | `kinds`: `nominal`, `boundary`, `refusal`, `failure` |
| `use_case_diagram` | a SwRS has a `### Use case diagram` section | none |

A rule that does not exist, a `level` that is missing or not one of the three, a setting that the
rule does not have and a value of the wrong form refuse the configuration. The checks read the form
of a text, not its meaning: a requirement without a finding can still be wrong. The verbs are
English, and `SHALL` is the only keyword read.

This SwRS has two statements:

<!-- invalid: wording-one-shall file=tiers/swrs/SwRS-demo-002.md expect=W007 message="breaks wording rule one_shall: the description holds 2 SHALL, expected 1" -->

```markdown
---
type: SwRS
id: SwRS-demo-002
uuid: 22222222-2222-4222-8222-222222222222
title: The export writes CSV
description: The service SHALL write the selected rows as CSV and SHALL close the file.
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

`okfreq validate` prints the warning `W007` and exits with 0.

## Scenarios

`scenarios:` lists, in the frontmatter, the main paths of a StRS or the transition scenarios of a SwRS.

1. An entry is `{id: S<n>, title: <text>}`, with `n` from 1 and no leading zero. The `id` of a
   requirement are unique.
2. An `id` MUST NOT be reused after its scenario is removed, and MUST NOT be renumbered. A marker
   `StRS-demo-001#S2` MUST keep naming the same scenario. `okfreq` does not check this.
3. The body SHOULD have a heading for each entry (`#### Path S1: Title` on a StRS,
   `### Scenario S1: Title` on a SwRS).
4. `okfreq update-coverage` never writes `scenarios:`.
5. A SwRS scenario heading MAY name its kind: `### Scenario S1 (nominal): Title`, or
   `### Scenario (nominal): Title` without an id. The kinds are `nominal` (the expected behaviour on
   valid input), `boundary` (a limit or an edge of the accepted input), `refusal` (a request the
   software turns down) and `failure` (something goes wrong while the software acts). The kind is not
   part of the title in `scenarios:`. It is required only where the `scenario_kind` rule is on; while
   that rule holds `nominal` and `boundary`, `okfreq new swrs` writes them.

## Coverage modes

`strs_test_coverage_mode` in `config.yml` selects how a StRS is covered.

| Mode | A SwRS is test-covered when | A StRS is covered when |
|---|---|---|
| `linked-swrs` (default) | it has a `@tests_req` | it has a linked SwRS and all are covered |
| `linked-swrs-and-validation-test` | the same | the same, and one `@tests_req` names the StRS |
| `linked-swrs-and-acceptance-paths` | without `scenarios:`, a `@tests_req` with no fragment; with `scenarios:`, every `S<n>` has a `@tests_req SwRS-ID#S<n>` | the same linked-SwRS rule, and the StRS is accepted or has a justified waiver |

1. In the first two modes, `scenarios:` and `@accepts_req` are accepted and count for nothing.
2. In the third mode, a requirement that declares `scenarios:` MUST use a `#S<n>` fragment on each
   `@tests_req` and `@accepts_req` that names it. A marker without a fragment, with a fragment that is
   not declared, or with a fragment on a requirement that declares none, is an error and does not count.
3. In the third mode, `@accepts_req` on a SwRS is an error.
4. A StRS that declares paths has the counters `total`, `tested` and `accepted`. It is accepted when
   `accepted == total`. A StRS with no paths is accepted when an `@accepts_req` with no fragment counts.
5. A SwRS with a non-blank `exemption_reason` counts as `exempt` for its parent.
6. The waiver `acceptance_exemption: true`, with a reason, waives the acceptance of the whole StRS. It
   creates no evidence, and does not change any counter.

A mode that is not one of the three is refused when the configuration is read. This is the
`config.yml` of a new project with `strs_test_coverage_mode: strict`:

<!-- invalid: coverage-mode-unknown file=config.yml expect=error message="unsupported strs_test_coverage_mode: strict; expected one of: linked-swrs, linked-swrs-and-validation-test, linked-swrs-and-acceptance-paths" -->

```yaml
version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}
id_policy: scope-prefix-sequence
strs_test_coverage_mode: strict
lifecycle:
  field: req_lifecycle
markers:
  implements: '@implements_req'
  tests: '@tests_req'
  accepts: '@accepts_req'
  id_pattern: '[A-Za-z][A-Za-z0-9_-]*'
generated_fields: [derived_by, supersedes, implemented_in_files, tested_in_files,
  accepted_in_files, default_owner_email, status, verified]
retired_ids: []
scopes:
  default: {source_dirs: [src], test_dirs: [tests]}
```

`okfreq validate` prints one error and exits with 1. No requirement is read.

The findings of the third mode:

| Finding | When |
|---|---|
| error, `has no scenario fragment` | A marker without a fragment names a requirement that declares scenarios. |
| error, `names no declared scenario` | The fragment is not declared. |
| error, `Never present` | `@accepts_req` on a SwRS. |
| error, `scenarios:` | The field is malformed. |
| `W003` | A live StRS declares no `scenarios:`. The message gives a block to paste. |
| `W004` | A live StRS has no counting `@accepts_req`, and no waiver. |

A requirement is live in any state but `deprecated` and `superseded`. `W003` and `W004` do not change the
exit code. They are independent.

## Standard of a scope

A scope can name the published standard its behaviour follows, in `scopes.<scope>.follows` of
`config.yml`: a `name`, and optionally a `version` and a `url`. A requirement of that scope states
where its behaviour deviates from the standard in `known_deviation`.

1. `name` MUST be a non-empty text. `version`, when given, MUST be a non-empty text, between quotes
   when it looks like a number or a date. `url`, when given, MUST be an `http://` or `https://`
   address. Anything else is an error.
2. `known_deviation`, when present, MUST be a non-empty text: one or two sentences of inline Markdown
   that name the section or example concerned, and what the product does instead. Without the field,
   there is no known deviation.
3. `W008` names a requirement that has a `known_deviation` and whose scope follows no standard. It
   does not change the exit code, and a retired requirement does not raise it.
4. The reports show, for each scope that follows a standard and has a requirement, the standard and
   the deviations of its requirements that are not retired. A report states what the project wrote:
   okfreq does not check conformance, and "no known deviation" is not a proof of it.

## Report

`okfreq generate-report` writes a JSON report, a Markdown summary and HTML pages. The HTML output is a
single page (`--html-single`), a site (`--html-site`), or the page bodies with a `manifest.json` for another
site to embed (`--html-chunks`). The manifest has `manifest_format: okfreq-report-manifest` and its own
`format_version`, 1.

1. The JSON report has `report_format: okfreq-requirements-report` and `format_version: 3`.
2. Each requirement gives `superseded_by` as one ID, or `null`, and `replaced_by` as a list of IDs.
3. `execution_evidence.status` is `not_collected`.
4. In the third mode, a StRS adds `paths`, `tested`, `accepted`, `tests`, `acceptance_tests` and
   `acceptance_exemption`, and a SwRS that declares transitions adds `transitions`.
5. When a scope follows a standard, the JSON report adds `conformance`: `scope`, `name`, `version`,
   `url` and `known_deviations` (`id`, `title`, `text`) for each such scope, and the entry of the scope
   in the manifest adds `follows` and `known_deviations`.

## Workflow

| Step | Command |
|---|---|
| Create the project | `okfreq init requirements` |
| Create a requirement | `okfreq new strs ...`, `okfreq new swrs ...` |
| Check the files | `okfreq validate requirements` |
| Link files with markers, write the generated fields | `okfreq update-coverage requirements` |
| Format the files and regenerate the links | `okfreq lint requirements` |
| Regenerate the indexes | `okfreq index requirements` |
| Follow the markers | `okfreq trace requirements --json` |
| Read the state | `okfreq status requirements` |
| Write the reports | `okfreq generate-report requirements` |
| Replace, retire or archive | `okfreq supersede`, `okfreq retire`, `okfreq archive` |
| Move to another scope | `okfreq move` |
| Delete the superseded and deprecated requirements | `okfreq purge` |

## Conformance checklist

A requirements project follows OKF-REC when all of this is true:

- [ ] Every requirement is a Markdown file under `tiers/`, in the folder of its tier.
- [ ] Every requirement has `type`, `id`, `uuid`, `title`, `description`, `project`, `scope`,
  `req_lifecycle`, `origin` and `tier`, and its tier fields (`user_need`, `annotation_exemption`).
- [ ] An `id` changes only through `okfreq move`, which keeps the `uuid`, and no old `id` is reused.
- [ ] Every SwRS derives from at least one StRS.
- [ ] Every `approved` requirement has `approved_by` and `approved_at`, in a lockable tier.
- [ ] A superseded requirement has `superseded_by`, and no other requirement has it.
- [ ] No annex is under `tiers/`.
- [ ] No link in `tiers/` leaves the bundle.
- [ ] Generated fields are written by `okfreq update-coverage` and `okfreq lint`, never by hand.
- [ ] In the mode with acceptance paths, every marker of a requirement that declares scenarios has a fragment.
- [ ] `okfreq validate` exits with 0.

## Reasons for the main choices

- **Two tiers.** A stakeholder statement and a software statement change for different reasons. Keeping
  them apart lets the stakeholder statement stay stable when the software changes.
- **IDs never reused.** A marker in a test, a link in a document and a report all name an ID. A reused ID
  makes old evidence point to a new meaning.
- **One command changes an ID.** The ID holds the scope, so a scope reorganisation changes IDs.
  `okfreq move` rewrites what names them, checks that no trace evidence was lost and records old and new
  ID. A change by hand leaves markers and links behind.
- **A generated section and generated fields.** What a command can compute (inverse links, file lists,
  `status`) is not authored. An author edits one side of a relation and reads it from both.
- **Markers are links, not proofs.** A marker in a file can be true and the test still fail. The report
  says `not_collected` instead of claiming that tests ran.
- **A fragment for each scenario.** A requirement with several scenarios is covered when each one is
  tested, not when any test names it.
- **An owner approves.** Only a person knows whether a change of meaning is agreed. A tool or an agent
  that records it by itself would make the freeze meaningless.
- **Annexes outside `tiers/`.** Every file of `tiers/` is a requirement, so the files that are not requirements
  cannot hide a mistake in one.
- **A closed boundary.** A requirement that is a link to a file outside the project could change without
  review.

## Known gaps

None known at the tool version of the header.
