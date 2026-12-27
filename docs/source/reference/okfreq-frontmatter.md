# `okfreq` frontmatter reference

Every native or imported requirement is an OKF-compatible Markdown file. YAML
frontmatter identifies the requirement and records authored relationships. The
Markdown body remains useful for rationale, examples, constraints, and review
notes. Unknown properties are allowed and must be preserved.

## Common fields

| Field | Required | Ownership | Meaning |
|---|---:|---|---|
| `type` | yes | authored | Configured tier, such as `StRS` or `SwRS`. |
| `id` | yes | authored | Stable human-readable identifier. Never change an ID by hand: `okfreq move` is the only way. A move gives a new ID in another scope and keeps `uuid`, lifecycle, `approved_by` and `approved_at` (see {ref}`okfreq-move`). |
| `uuid` | yes | authored | Globally unique identity. Native requirements receive a generated UUID; imported requirements must provide one. |
| `title` | yes | authored | Short human-readable name: present tense, no imperative, no final period. |
| `description` | yes | authored | The requirement statement. It should describe observable, bounded behavior or intent. |
| `project` | yes | authored | Project or product owning the requirement. |
| `scope` | yes | authored | Scope used for ownership, allocation, and scan mapping. Choose it from the scope's `description` in `config.yml` (`okfreq scope .` prints it); the reports match a description to a requirement by the exact name, letter case included. See {ref}`describe the scopes <okfreq-scope-descriptions>`. |
| `tier` | yes | authored | Tier label used by the requirements hierarchy. |
| `req_lifecycle` | yes | authored | One of `draft`, `proposed`, `approved`, `deprecated`, or `superseded`; see {ref}`okfreq-lifecycle-states`. The field name is `lifecycle.field` in `config.yml` (`req_lifecycle` by default, distinct from the OKF `status`), and the values are its `enum` in the base schema. |
| `origin` | yes | authored | Source of the requirement, such as `native`, `imported`, or a tool name. |
| `derives_from` | conditional | authored | IDs of higher-level requirements, with case-sensitive Markdown filename-stem navigation hints. Native `SwRS` requirements need at least one `StRS` ID. |
| `depends_on` | no | authored | Semantic prerequisite or dependency IDs. This is not generated coverage. |
| `superseded_by` | when `req_lifecycle: superseded` | authored | One path to the requirement that replaces this one, the main replacement, written from the root of `tiers/` (`/swrs/core/SwRS-new-001.md`) or from the file's own directory. Required exactly when the lifecycle is `superseded`; written by `okfreq supersede`. It goes with the generated `status: deprecated`. |
| `replaced_by` | no | authored | List of the IDs of the other requirements that replace this one, besides the main one in `superseded_by`. Allowed only beside `superseded_by`; absent when there is a single replacement. An OKF-KB extension: OKF 0.3 has no such field. Written by `okfreq supersede`. |
| `relates_to` | no | authored | List of requirement IDs related to this one laterally, at any level or scope, for example a sibling feature or a requirement from another release. It has no derivation, supersession or coverage meaning and no generated inverse. |
| `verification_method` | no | authored | Controlled method used to verify the requirement, for example `test`, `analysis`, `inspection`, or `demonstration`. |
| `verification_criteria` | no | authored | Optional pass criteria that make verification concrete. |
| `user_need` | StRS | authored | Stakeholder outcome preserved separately from the normative StRS behavior. `okfreq new strs` leaves an explicit placeholder when `--user-need` is omitted. |
| `annotation_exemption` | SwRS | authored | Whether implementation and test marker coverage is intentionally exempted. New SwRS documents default to `false`. |
| `exemption_reason` | SwRS | authored | Conditional justification required when `annotation_exemption` is `true`. Explain why repository source/test coverage is not applicable and point to external justification or verification documents when available. |
| `acceptance_exemption` | StRS, optional | authored | Whether acceptance of the whole StRS is intentionally waived because no automated test can accept it. It applies only in mode `linked-swrs-and-acceptance-paths`; see {ref}`okfreq-acceptance-exemptions`. Distinct from a SwRS's `annotation_exemption`. |
| `acceptance_exemption_reason` | StRS, conditional | authored | Justification required when `acceptance_exemption` is `true`: why automated acceptance is not possible. It is not acceptance evidence. |
| `scenarios` | no | authored | Main paths (StRS) or transition scenarios (SwRS), each `{id: S<n>, title: <text>}`; see {ref}`okfreq-declared-scenarios`. |
| `known_deviation` | no | authored | Where the behaviour deviates from the standard its scope follows; see {ref}`okfreq-known-deviations`. Any tier. |
| `external_id` | no | authored | Identifier of the corresponding requirement in an external system. It is not a local file reference. |
| `external_url` | no | authored | URI of the corresponding requirement in an external system. |
| `owner_email` | no | authored | Owner of this requirement when it differs from the configured one. Replaces `default_owner_email`. |
| `approved_by` | when `req_lifecycle: approved` | authored | Email of the owner who agreed to the current content. Recorded only on the owner's explicit agreement. |
| `approved_at` | when `req_lifecycle: approved` | authored | ISO 8601 datetime with an explicit UTC offset (`2026-10-28T09:00:00+01:00`) of that agreement, updated with every agreed change. A bare date is rejected. |

(okfreq-known-deviations)=

## Known deviations

When the scope of a requirement follows a standard
(the `scopes.<scope>.follows` key, see {ref}`name the standard a scope follows <okfreq-scope-standard>`), `known_deviation` says where the
behaviour differs from it:

```yaml
known_deviation: 'Nested lists, section 5.3: a list item indented by one space stays in the parent paragraph.'
```

Write one or two sentences of inline Markdown that name the section or the example concerned,
and what the product does instead. The standard and its version come from the scope, so they
need not be repeated, and a line break counts as a space. The body of the requirement states
what the product actually does. Without the field, the requirement has no known deviation, and
`okfreq new` does not write it. Put a value that holds a colon followed by a space between
quotes.

The reports list the deviations of the requirements that are not retired (`superseded`,
`deprecated` or `archived`), with the ID and the title of each, and the page of the requirement
shows `Known deviation from NAME VERSION` with the text. The text is converted like a scope
description: raw HTML is shown as you typed it, and only `http://` and `https://` links are
links.

`okfreq lint` and `okfreq validate` check the field:

- `<file>: known_deviation must be a non-empty text` is an error (exit 1). An empty text, a
  number, an unquoted date, a list and `null` are refused.
- `W008 <file>: SwRS-X has a known_deviation, but its scope NAME follows no standard. Name the
  standard in scopes.NAME.follows of config.yml, or remove the field.` is a warning: it does
  not change the exit code, and `lint --check` does not fail on it. A retired requirement does
  not raise it, nor does a scope whose `follows` is wrong, which has its own error. When
  `config.yml` gives `follows` to the same name in another letter case, the message adds it.

A project created before the field existed accepts it: unknown properties are allowed, and
its `base.schema.yaml` need not declare it.

(okfreq-lifecycle-states)=

## Lifecycle states

The lifecycle says how freely a requirement may change. Only people change it,
through the commands below or an explicit edit; okfreq never infers it.

| State | Meaning | Change rule |
|---|---|---|
| `draft` | A requirement proposal, not implemented yet. | Free. `okfreq retire` can delete it for good. A project whose requirements are delivered with the code they describe should not keep drafts on its default branch: create them with `okfreq new --lifecycle proposed` in the change that implements them. |
| `proposed` | Implemented and in force, but not frozen. | Changes through the project's usual plan and review, with no explicit owner agreement. |
| `approved` | Frozen by its owner. | Any significant change (normative statement, scenarios, verification criteria, deprecation or supersession) needs the owner's explicit, justified agreement, recorded in `approved_by` and `approved_at`. Editorial fixes that keep the meaning are free, and so is an edit that only adds `scenarios:` to the frontmatter, or only adds `known_deviation` and leaves the body intact: it leaves `approved_by` and `approved_at` unchanged unless the owner gives a new approval, and is logged in `tiers/log.md` naming the agreement. Allowed only where `approval_lock` is true for the tier and scope. |
| `deprecated` | No longer in force, without replacement (`okfreq archive`). | Kept for history until `okfreq purge` deletes it; its ID is never reused. |
| `superseded` | Replaced by the requirement at `superseded_by`, and those in `replaced_by` (`okfreq supersede`). | Kept for history until `okfreq purge` deletes it. |

Which requirements can be frozen, and by whom, is set per tier and per scope in
`config.yml` ({ref}`okfreq-ownership-and-approval`):
by default StRS can be approved and SwRS cannot. `okfreq validate` fails on an
`approved` requirement whose tier and scope are not lockable, or that lacks
`approved_by` or `approved_at`.

A coding agent never approves a requirement, and never changes an approved one, on
its own decision. The owner's agreement is usually given during planning, where
the agent cannot see it. So when its task changes an approved requirement, the
agent proceeds as if the owner agreed: it records the owner's email in
`approved_by` and the current date and time with its offset in `approved_at`, names
the requirement in the pull or merge request, and requests the owner's review of the
file. A review rule such as `CODEOWNERS` then blocks the merge until the owner
approves.

There is one exception, for an edit that only adds `scenarios:` to the
frontmatter of an approved requirement (see {ref}`okfreq-declared-scenarios`), or
only adds `known_deviation` (see {ref}`okfreq-known-deviations`), and leaves its
body intact. The agent leaves `approved_by` and `approved_at` unchanged, unless
the owner gives a new approval, and appends an entry to the bundle's
`tiers/log.md` that names the owner's agreement. Changing a heading to align it
with `scenarios:`, or any other body edit, is not part of the exception and
follows the rule above. Neither is changing or removing a `known_deviation`
already written. An acceptance waiver is authored
metadata too: it does not give the agent approval to edit an approved
requirement.

`okfreq update-coverage` then writes the generated `status` and
`verified` fields that plain OKF consumers read:

```yaml
req_lifecycle: approved
status: stable                                   # generated from req_lifecycle
default_owner_email: product-owner@example.org   # generated from config.yml
approved_by: product-owner@example.org
approved_at: 2026-10-28T09:00:00+01:00
verified:                                        # generated from the approval
  by: human:product-owner@example.org
  at: 2026-10-28T09:00:00+01:00
```

(okfreq-okf-projection)=

## Native OKF projection

The `tiers/` folder is a plain OKF 0.3 bundle (`okf_version: "0.3"`; 0.2 and 0.1 are still read). okfreq keeps its own vocabulary
and generates, as the schemas declare, the fields a consumer that knows only OKF
reads:

| okfreq field | OKF field | Declared by |
|---|---|---|
| `req_lifecycle` | `status` (section 5.4) | `x-okf-status-projection` on the lifecycle property |
| `approved_by`, `approved_at` | `verified` (section 5.2), by a `human:` actor | built in, when `verified` is in `generated_fields` |
| `derives_from`, `derived_by`, `depends_on`, `superseded_by`, `replaced_by`, `supersedes`, `relates_to` | Markdown links in the body (section 6.1) | `link-projection` in each field's `x-okf-link` (`superseded_by` uses the `path-field` resolution: it is a path, not an ID) |

| `req_lifecycle` | `status` | Read as |
|---|---|---|
| `draft` | `draft` | work in progress |
| `proposed`, `approved` | `stable` | current |
| `deprecated`, `superseded` | `deprecated` | retired |

The relations become one generated section at the end of the body, one group per
annotated field in schema order, one relative link per value with the target
title. A value that does not resolve stays as code, so no broken link is written:

```markdown
<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-demo-001](../../strs/core/StRS-demo-001.md): Export portable reports
<!-- okf:links:end -->
```

Removing a `link-projection` label removes its group from every section on the
next `okfreq lint` or `update-coverage`; renaming it renames the group. Links that
leave the bundle (`project-relative`, such as `implemented_in_files`) cannot be
projected: `okfreq validate` rejects such a label, a status mapping to a value
outside `draft | stable | deprecated` or missing a lifecycle value, and a `status`
that disagrees with the lifecycle. `okfreq lint --check` and
`okfreq update-coverage --check` fail on a stale section, `status` or `verified`.

## Tier-specific Markdown bodies

`okfreq new` deliberately emits different authoring scaffolds for the two
default tiers. Angle-bracket text is an unfinished gap and should remain
visible until it is replaced with evidence-based content. The first Markdown
heading repeats the frontmatter `title`; update both together when renaming
a requirement. EARS describes the statement format, not the document title.

An StRS preserves stakeholder intent without prescribing software design. Its
main paths are the stakeholder-observable flows that acceptance tests walk; each
`#### Path S<n>: <title>` heading matches an entry of `scenarios:`:

```markdown
---
scenarios:
  - id: S1
    title: Export every row
---

## Export portable reports

### Normative behavior

<stakeholder-observable SHALL statement>

### Main paths

#### Path S1: Export every row

1. <first step the stakeholder observes>
2. <next step, up to the observable outcome>

### Preserved stakeholder intent

## User Need

<stakeholder need in the stakeholder's language>

### Rationale and constraints

- <known constraint, exclusion, or rationale>
```

`okfreq new strs` writes the `### Main paths` section and its `scenarios:` entry
in mode `linked-swrs-and-acceptance-paths` only; in the other modes it writes
the body without that section, and a StRS may add one by hand. Add one
`#### Path S<n>: <title>` heading and one `scenarios:` entry per main path.

An SwRS describes software behavior that implementation and tests can observe.
Its transition scenarios match its `scenarios:` entries. In mode
`linked-swrs-and-acceptance-paths`, `okfreq new swrs` writes the numbered
headings below and pre-fills `scenarios:`; in the other modes it writes
unnumbered `### Scenario:` headings and no `scenarios:`:

```markdown
---
scenarios:
  - id: S1
    title: Write the selected rows
  - id: S2
    title: Write an empty selection
---

## Write CSV output

### Normative behavior

<observable, bounded software SHALL response>

### Scenario S1: <nominal behavior>

- GIVEN <precondition and relevant inputs>
- WHEN <trigger or action>
- THEN <single observable, verifiable outcome>

### Scenario S2: <boundary or failure behavior>

- GIVEN <boundary precondition or failure>
- WHEN <trigger or action>
- THEN <observable recovery, rejection, or boundary outcome>

### Verification notes

- Method: <test, inspection, analysis, or demonstration>
- Criteria: <objective pass condition>
```

StRS documents do not receive SwRS scenarios or verification notes. SwRS
documents do not receive `User Need` or stakeholder rationale/constraints.

(okfreq-scenario-kind)=

### Scenario kind

A SwRS scenario heading may name its kind in parentheses:
`### Scenario S1 (nominal): <title>`, or `### Scenario (nominal): <title>` without an id.

| Kind | The scenario shows |
|---|---|
| `nominal` | the expected behaviour on valid input |
| `boundary` | a limit or an edge of the accepted input |
| `refusal` | a request the software turns down |
| `failure` | something that goes wrong while the software acts |

A kind is required only where the {ref}`wording rule <okfreq-wording>` `scenario_kind` is on, and
that rule can name other kinds. While it is on and its kinds hold `nominal` and `boundary`,
`okfreq new swrs` writes those two kinds in the headings above. The kind is not part of the
title of a `scenarios:` entry. The HTML report shows the kind of each scenario, and reads a
heading without one as `nominal`.

### Annotation exemptions

`annotation_exemption` is a boolean policy decision for a `SwRS` requirement;
it is not evidence that the requirement has been implemented or tested. Keep it
`false` unless repository-level source and test markers genuinely cannot apply.
When it is `true`, `exemption_reason` must be a non-empty, authored
justification. State what makes normal coverage impossible or inappropriate,
what evidence is used instead, and include a path or URL to an external
justification, verification report, safety case, certification record, or other
reviewable document when one exists.

```yaml
annotation_exemption: true
exemption_reason: >-
  Hardware-in-the-loop evidence is maintained outside this repository. See
  https://requirements.example.test/verification/REQ-4821 and report HIL-2026-04.
```

The schema requires `exemption_reason` whenever `annotation_exemption` is
`true`, and `okfreq validate`/`okfreq lint` reject an exemption without that
justification. The reason does not make test execution available to the report;
it records why repository marker coverage is intentionally excluded. See the
**Generated and externally maintained fields** section above for the distinction
between authored exemption metadata and generated coverage.

(okfreq-declared-scenarios)=

## Declared scenarios

`scenarios:` is one authored frontmatter field shared by both tiers. On a StRS it
lists its **main paths**; on a SwRS its **transition scenarios**. The tier says
which, so an entry has no `kind`:

```yaml
scenarios:
  - id: S1
    title: Wait for a render
  - id: S2
    title: The source is gone
```

- The field is a non-empty list of mappings with exactly `id` and `title`. The
  `id` is `S` followed by a number from 1 (`S1`, `S2`, ...); the `title` is
  non-empty.
- **An id is never reused**, even after its scenario is removed, and is not
  renumbered when scenarios are reordered or removed: a test marker
  `@tests_req StRS-X#S2` must keep naming the same scenario. `okfreq` does not
  check this; it is authoring discipline.
- Tests name an entry with a `#S<n>` fragment on a marker. In mode
  `linked-swrs-and-acceptance-paths` the fragment is mandatory on every
  `@tests_req` or `@accepts_req` whose target declares `scenarios:`; see the
  [acceptance paths reference](okfreq-acceptance-paths.md) for the rule, the
  counters and the findings.
- `okfreq update-coverage` never generates or rewrites `scenarios:`.

**Declare it from the headings of the body.** For a StRS, one entry per
`#### Path S<n>: <title>` heading under `### Main paths`; for a SwRS, one entry
per `### Scenario S<n>: <title>` heading. Give the entries ids `S1`, `S2`, ... in
order, and use the same id and title in the frontmatter and in the heading
(`#### Path S1: Wait for a render`). A {ref}`scenario kind <okfreq-scenario-kind>` in a heading is
left out of the title. Matching them is authoring guidance that
keeps readers and tests in step; `okfreq` does not enforce it. Legacy headings
(`Path 1: Title`, `Scenario: Title`) still work: `W003` reads them and suggests
the block to paste.

**On an approved requirement**, adding only `scenarios:` is a frontmatter-only
edit: the body stays exactly as it was and the change is logged in the bundle's
`tiers/log.md`. The project's owner decides whether this metadata change needs a
new approval; without one, `approved_by` and `approved_at` stay unchanged and
the log entry names the agreement. Aligning headings changes the body, so it
needs the owner's agreement under the normal approval rules.

(okfreq-acceptance-exemptions)=

### Acceptance exemptions

`acceptance_exemption` and `acceptance_exemption_reason` are authored StRS
fields. In mode `linked-swrs-and-acceptance-paths` they waive acceptance for the
**whole StRS** when the requirement cannot be accepted by an automated test,
for example an interactive review by a person:

```yaml
acceptance_exemption: true
acceptance_exemption_reason: >-
  The path is an interactive review by a person; no deterministic command
  can accept it.
```

A reason is required when the flag is `true`. The waiver is a policy decision,
not acceptance evidence: it creates no marker, leaves `accepted` and the path
counts unchanged, does not relax the linked-SwRS rule or silence `W003`, and
stops `W004`. It is distinct from a SwRS's `annotation_exemption` and
`exemption_reason` above, which exempt that SwRS from source and test coverage;
neither waives the other. The owner reviews a waiver under the project's
approval rules and removes it when it is no longer justified; being slow or
expensive is not a reason. See
[why and when to waive acceptance](../explanation/okfreq-acceptance-paths.md)
and the [reference](okfreq-acceptance-paths.md).

## Supersession and related requirements

A superseded requirement keeps its document, ID and UUID and names its
replacements: one path in `superseded_by`, the main replacement (OKF 0.3, §5.4),
and the IDs of the others in `replaced_by` (our extension). `okfreq supersede`
writes both fields in one step. **The first replacement you give is the main one**:
it is the one a reader who follows a link to the old requirement should land on.
The others are written to `replaced_by` in the order given. Any previous value of
both fields is replaced, so `replaced_by` goes when there is a single replacement.

```bash
okfreq supersede SwRS-export-001 SwRS-export-010 SwRS-export-011 --path requirements --yes
okfreq update-coverage requirements
```

```yaml
# SwRS-export-001.md (authored)
req_lifecycle: superseded
status: deprecated                 # generated from the lifecycle
superseded_by: /swrs/export/SwRS-export-010.md
replaced_by: [SwRS-export-011]
# SwRS-export-010.md and SwRS-export-011.md (generated)
supersedes:
  - SwRS-export-001
```

`okfreq validate` and `okfreq lint` fail, naming the file, when:

- `req_lifecycle` is `superseded` and `superseded_by` is absent or empty;
- `superseded_by` or `replaced_by` is set while the lifecycle is anything else
  (clear it, or restore `superseded`), or `replaced_by` is set without
  `superseded_by`;
- a `superseded_by`, `replaced_by` or `relates_to` target is unknown, is the
  requirement itself or is listed twice, or `replaced_by` or `relates_to` is not a
  list of IDs;
- `superseded_by` is a list, or an ID where a path is expected: the message is the
  one of OKF warning `W23`, with one block per replacement (title, description,
  state, and the `superseded_by` and `replaced_by` lines to write for each choice),
  and no `W23` is added;
- `superseded_by` and `replaced_by` form a cycle (`A -> B -> A`). Chains (`A`
  replaced by `B`, `B` replaced by `C`) are allowed.

`okfreq retire` refuses a requirement that either field names. `supersedes`, the
generated inverse, stays a list of IDs and covers both fields. `okfreq graph` and
`okfreq generate-report` give `superseded_by` as one requirement ID (`null` when
there is none) and `replaced_by` as a list of IDs.

`relates_to` is deliberately one-directional and undirected in meaning: declare
it on one side, and read it from both. No inverse field is generated, because a
stored inverse doubles every edit and can go stale; `okfreq graph --json` shows the
authored side only. Use `depends_on` for a prerequisite and `derives_from` for
hierarchy; `relates_to` states only that two requirements concern each other.

### Existing bundles

The list form of `superseded_by` and the older single ID (`superseded_by:
SwRS-new-001`) are no longer read. There is no informational finding any more
(`I2` is retired): validation fails with the message above. Nothing is rewritten
for you. Convert by running `okfreq supersede OLD NEW [NEW...] --yes` again, putting
the main replacement first, or by editing the two fields by hand. When the
project's own `tiers/_schema/base.schema.yaml` still declares `superseded_by` as a
list, the error also names that file and the two properties to write in it (see
below). A requirement already marked `superseded` without `superseded_by` fails
validation: add the replacement. To maintain `supersedes`, add it to `generated_fields` in `config.yml`; bundles
that list the fields explicitly keep their current set until you do.

## Generated and externally maintained fields

| Field | Ownership | Meaning |
|---|---|---|
| `derived_by` | generated | Reverse links computed from other requirements’ `derives_from` fields. Do not author this as the source of truth. |
| `supersedes` | generated | Reverse links computed from other requirements’ `superseded_by` fields: the requirements this one replaces. Written by `okfreq update-coverage` when `supersedes` is in `generated_fields`, only where it has a value (or the field is already present). Do not author it. |
| `implemented_in_files` | generated or external tool | SwRS-only project-relative source paths containing implementation markers. It is optional and must never be invented. |
| `tested_in_files` | generated or external tool | Project-relative test paths containing test markers. Always on a SwRS; on a StRS only in mode `linked-swrs-and-acceptance-paths` (files of its counting `@tests_req` markers). It is optional and must never be invented. |
| `accepted_in_files` | generated or external tool | StRS project-relative test paths containing counting `@accepts_req` markers, in mode `linked-swrs-and-acceptance-paths` only. A SwRS never carries it: its schema refuses it. It is optional and must never be invented. |
| `default_owner_email` | generated | Owner resolved from `config.yml` for the requirement's tier and scope. Written by `okfreq update-coverage` when `default_owner_email` is in `generated_fields`, removed when no owner applies. An authored `owner_email` replaces it. |
| `status` | generated | OKF lifecycle mapped from `req_lifecycle` by `x-okf-status-projection`; see {ref}`okfreq-okf-projection`. Written by `okfreq new`, `archive`, `supersede`, `update-coverage` and `lint` when `status` is in `generated_fields`. |
| `verified` | generated | OKF trust event `{by: human:<approved_by>, at: <approved_at>}`, removed when the approval is incomplete. Written when `verified` is in `generated_fields`. |
| Links section | generated | Body section between `<!-- okf:links:start -->` and `<!-- okf:links:end -->`, one group per `link-projection` field. |

The schema is selected from the `type` value. Common fields are defined in
`tiers/_schema/base.schema.yaml`; `type: StRS` is validated by
`tiers/_schema/strs.schema.yaml`, and `type: SwRS` by
`tiers/_schema/swrs.schema.yaml`. StRS intentionally has no implementation
coverage fields, because source markers apply only to leaf SwRS requirements.
In mode `linked-swrs-and-acceptance-paths` a StRS also carries the generated
`tested_in_files` and `accepted_in_files`; in the other modes
`okfreq update-coverage` removes both from it. See the
[acceptance paths reference](okfreq-acceptance-paths.md).

`okfreq update-coverage` may update only the coverage fields it owns. It writes
atomically and supports preview modes. Reports, indexes, and scope indexes are
also generated artifacts and should be regenerated rather than manually edited.

### File-link annotations

These fields apply the generic `okf-schema` contract; `okfreq` does not own a
separate file-link type or resolution engine. New requirement scaffolds contain
the annotations below. Existing requirement schemas and documents are not
migrated or rewritten.

Requirement values are strings, so a consumer needs schema metadata to know
which values it can open as files. For example, this `SwRS` frontmatter records
the implementation file, its test, its parent requirement, and an external
tracker ID without changing any of their YAML types:

```yaml
---
type: SwRS
id: SwRS-demo-001
derives_from:
  - StRS-demo-001
implemented_in_files:
  - src/report/export.py
tested_in_files:
  - tests/test_export.py
external_id: DOORS-4821
---
```

The generated schema tells the consumer how to interpret each value:

```yaml
implemented_in_files:
  type: array
  items:
    type: string
    x-okf-link:
      resolution: project-relative
      syntax: plain
      basename_marker: '@implements_req'
      id_marker: id
      show_line_number: true
tested_in_files:
  type: array
  items:
    type: string
    x-okf-link:
      resolution: project-relative
      syntax: plain
      basename_marker: '@tests_req'
      id_marker: id
      show_line_number: true
derives_from:
  type: array
  items:
    type: string
    x-okf-link:
      resolution: filename-stem
      syntax: plain
      id_marker: id
      tooltip_shows_fields: [description]
      preview_shows_fields: [description]
```

`supersedes`, `replaced_by` and `relates_to` use the same array-of-strings
definition as `derives_from`, each with the `filename-stem` annotation shown
above. `superseded_by` is a single string, annotated as a path:

```yaml
superseded_by:
  type: string
  x-okf-link:
    resolution: path-field
    syntax: plain
    link-projection: Superseded by
replaced_by:
  type: array
  items:
    type: string
    x-okf-link: {resolution: filename-stem, syntax: plain}
```

The scaffold written by `okfreq init` contains them. An existing project's
`tiers/_schema/base.schema.yaml` is never rewritten, not even by `okfreq init
--force`, which only replaces the guideline: copy the changed property blocks
(`superseded_by` as a string, `replaced_by` as an array) from a freshly initialized
bundle (`okfreq init` in an empty folder), keeping the project's own edits. A schema
that still declares `superseded_by` as an array rejects the new form.

With a project containing `src/report/export.py`, `tests/test_export.py`, and
a requirement file named `StRS-demo-001.md`, the first two values resolve to
exact project-relative files and `StRS-demo-001` navigates by Markdown
filename stem. `DOORS-4821` remains an external identifier. The file-link
annotations guide navigation; they do not replace the existing requirement-ID
validation or prove that a source file implements the requirement. For source
and test evidence, `basename_marker` names the marker prefix to search in the
resolved file, while `id_marker: id` tells a consumer to use the requirement's
`id` value. The consumer can therefore find `@implements_req <id>` or
`@tests_req <id>` and open directly at that line. A basename is a filename
without its extension; these hints are advisory `x-okf-link` metadata and are
not checked by `okfreq --check-links`. `tooltip_shows_fields` and
`preview_shows_fields` tell a consumer which linked frontmatter fields are useful
in a hover or preview, while `show_line_number` requests line-aware source/test
navigation. The CLI validates targets but does not render those UI elements.

Link checking is opt-in:

```bash
okfreq validate . --check-links --project-root .
okfreq lint . --check-links --project-root .
```

The `okf-schema` repository applies these annotations to its own `requirements/`
bundle. For example, `SwRS-OKFSCHEMA-CORE-007` derives from
`StRS-OKFSCHEMA-CORE-003`; its generated implementation evidence points to
`src/okf_schema/file_links.py`, and its test evidence points to
`tests/test_file_links.py`. From the repository root, check those targets with:

```bash
okfreq validate requirements --check-links --project-root . --prose
```

The StRS states why consumers need recognizable file references without changing
value types. The SwRS specifies the shared API, resolution modes, diagnostics,
and opt-in behavior; KB and requirements SwRS describe their applied conventions.
This is an explicitly maintained repository bundle, not an automatic migration
of other existing bundles.

If no project root is supplied, `okfreq` uses the containing Git root for
project-relative paths. It never infers an editor workspace or uses the current
working directory as a fallback. Missing exact targets and ambiguous filename
stems are `E10` errors. An unavailable root or inaccessible matching candidate is
reported as `W15` and skipped, because the CLI cannot infer which workspace the
author intended. `--check-links` does not check heading or block fragments in
wikilinks; it checks only the target file.

StRS documents do not have source coverage. The generated report gives StRS its
own stakeholder-test coverage record, computed from linked SwRS and the
configured `strs_test_coverage_mode`. A direct `@tests_req StRS-ID` marker in a
test file counts as a defined validation test when the
`linked-swrs-and-validation-test` mode is selected. In mode
`linked-swrs-and-acceptance-paths` the StRS is instead measured by its declared
main paths: `@tests_req StRS-ID#S<n>` tests a path and `@accepts_req
StRS-ID#S<n>` accepts it (see {ref}`okfreq-declared-scenarios`).

## Marker fields

The default marker keywords are:

```text
# In source code:
@implements_req REQUIREMENT-ID

# In tests code:
@tests_req REQUIREMENT-ID
@accepts_req STRS-ID
```

A test marker may carry a scenario fragment, `#S<n>`, glued to the ID:

```text
@tests_req REQUIREMENT-ID#S1
@accepts_req STRS-ID#S1
```

For example:

```python
# @implements_req SwRS-default-001
# @tests_req SwRS-default-001
# @accepts_req StRS-default-001#S1
```

The keywords and accepted ID pattern are configured in `config.yml`; the ID
pattern must not admit `#`. `@tests_req` marks a test of a requirement or of one
of its scenarios; `@accepts_req` marks the acceptance test of a StRS or of one
of its main paths. Only `S<n>` is a fragment: any other suffix is ignored. When
a requirement declares `scenarios:`, the fragment is mandatory in mode
`linked-swrs-and-acceptance-paths`; in the other modes it is ignored and
`@accepts_req` counts toward nothing. `trace`
reports implementation references, test references, acceptance references,
direct StRS validation-test references, unknown IDs, non-leaf references, and
scan warnings. Projects may configure other tiers; implementation markers on
non-leaf tiers do not count as leaf coverage.

```{admonition} Markers are file-level references
:class: warning

`okfreq` parses markers at the file level. It does not provide language-specific
parsers, AST analysis, or special support for Python, Rust, TypeScript, C/C++,
or another programming language. A marker is therefore evidence that a file
references a requirement, not proof that a particular function, class, or test
case implements or verifies it. Use normal language tooling, code review, and
the test runner for those stronger checks.
```

```{admonition} Test results are not parsed
:class: warning

The current traceability report parses `@tests_req` markers, but it does not
read test-runner output or determine whether a referenced test passed, failed,
was skipped, or ran at all. Its SwRS test-link coverage and configured StRS
coverage are therefore linkage metrics only. In theory, true requirement
coverage requires successful validation tests, connected to the requirement and
executed in the relevant validation run. Until test-result ingestion is
implemented, treat the report's execution evidence as `not_collected`.

Read [What `okfreq` coverage really means](../explanation/okfreq-coverage-boundaries.md)
for the rationale, limitations, and evidence model behind this behavior.
```

## Extending the model

Project-specific properties such as `safety_goal`, `owner`, `review_board`,
`risk_class`, or a producer’s external reference can be added directly to the
frontmatter. The bundled schema uses `additionalProperties: true`, so these
properties remain interoperable and are preserved by round-trip editing.

For a new tier, add an entry under `tiers` in `config.yml` with its folder,
ID prefix, and allowed parent tiers. Keep the same directional convention:
`derives_from` is authored and `derived_by` is computed. For new lifecycle
values or transition policies, update the configuration and validation policy
explicitly; do not silently reinterpret existing lifecycle states.

See the [requirements traceability tutorial](../tutorials/okfreq-traceability.md)
for examples and the [build requirement base guide](../how-to/okfreq-build-requirement-base.md)
for the setup workflow.
