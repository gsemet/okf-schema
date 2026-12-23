# `okfreq` configuration reference

The project-owned configuration is `config.yml` at the root of the requirements
bundle: `requirements/config.yml` in this repository, or
`.agents/requirements/config.yml` in a project initialized by `okfreq init`. It
defines the hierarchy, identifiers, lifecycle policy, scanning conventions, and
generated-field ownership. `okfreq init` creates a conservative default. Each
requirement type selects the schema with the matching filename: `type: StRS`
uses `strs.schema.yaml`, while `type: SwRS` uses `swrs.schema.yaml`. Both tier
schemas extend `base.schema.yaml`.

The bundle is split into a control layer and a document layer:

```text
requirements/
├── config.yml                 configuration (this reference)
├── guidelines/                requirements.guidelines.md (installed by `okfreq init`,
│                              replaced by `--force`) and your own project guideline files
└── tiers/
    ├── _schema/base.schema.yaml
    ├── _schema/strs.schema.yaml
    ├── _schema/swrs.schema.yaml
    ├── index.md               generated navigation block + authored introduction
                               (frontmatter `okf_version: "0.3"`)
    ├── log.md                 authored dated change history
    ├── strs/                  stakeholder requirements
    └── swrs/                  software requirements

  Every `.md` file under `tiers/` is a requirement or a reserved file: a file with
  no frontmatter or no `id` is an error, so an annex (a note, a README, a design
  document) lives outside `tiers/`, for example next to `config.yml`. A link on
  disk that leaves `tiers/` is reported by `okfreq validate` and `okfreq lint`
  (exit code 2); okfreq still loads `tiers/` itself as before.

  Generated reports are written to `dist/requirements-report.json`,
  `dist/requirements-report.schema.json`, and `dist/requirements-report.md` by
  the project workflow. They are build artifacts, not requirements-bundle content.
```

For the rationale behind these linkage-based coverage values and the current
absence of test execution results, see [What `okfreq` coverage really
means](../explanation/okfreq-coverage-boundaries.md).

Every `okfreq` command accepts either the project root or the bundle root and
resolves `config.yml` itself. The `tiers.<tier>.folder` values are relative to
`tiers/`. A scope's optional `folder` is relative to its tier folder, while
`source_dirs` and `test_dirs` are relative to the project root.

```yaml
version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true,
    owner_email: product-owner@example.org}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}
id_policy: scope-prefix-sequence
strs_test_coverage_mode: linked-swrs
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
  core: {id_token: CORE, folder: core, source_dirs: [src], test_dirs: [tests]}
  payments:
    title: Payments
    description: Taking a payment and *refunding* it; invoices are in `billing`.
    id_token: PAY
    folder: payments
    source_dirs: [src/payments]
    test_dirs: [tests/payments]
    owner_email: payments-lead@example.org
    tiers:
      SwRS: {approval_lock: true}
```

## Settings

| Key | Role |
|---|---|
| `version` | Configuration contract version. |
| `tiers` | Maps each tier to its document folder, ID prefix, allowed parent tiers, `approval_lock` and optional `owner_email` (see {ref}`okfreq-ownership-and-approval`). Additional tiers use the same generic derivation rules. Configurations written before 0.16.0 use the key `levels`, which is still read; a file must not declare both. |
| `id_policy` | Allocation strategy. `scope-prefix-sequence` is currently supported; `okfreq new` rejects unsupported values. Existing documents are never renumbered. |
| `strs_test_coverage_mode` | StRS test-coverage rule. Choose `linked-swrs`, `linked-swrs-and-validation-test` or `linked-swrs-and-acceptance-paths`; the default is `linked-swrs`. See {ref}`okfreq-strs-test-coverage-modes`. |
| `lifecycle.field` | Frontmatter field that holds the lifecycle state, `req_lifecycle` by default, so it never collides with the OKF `status` that okfreq generates from it. The accepted values are the `enum` of that field in `tiers/_schema/base.schema.yaml`; their meanings are in {ref}`okfreq-lifecycle-states`. A schema you write by hand must use the same name for the property and its `required` entry; `okfreq init` always generates `req_lifecycle`, with its `x-okf-status-projection` mapping, because it runs before you can edit `config.yml`. A legacy `lifecycle.values` list is still read and takes precedence over the schema. |
| `markers` | Implementation, test and acceptance marker keywords (`implements`, `tests`, `accepts`; defaults `@implements_req`, `@tests_req`, `@accepts_req`) and the regular expression used to recognise IDs. The entire match is the requirement ID, so `id_pattern` must not admit `#`: a `#S<n>` fragment glued to the ID is read separately (see {ref}`okfreq-declared-scenarios`). A configuration written before `accepts` existed keeps working: the default keyword applies. |
| `generated_fields` | Fields `update-coverage` may regenerate. Supported values are `derived_by`, `supersedes`, `implemented_in_files`, `tested_in_files`, `accepted_in_files`, `default_owner_email`, `status` and `verified` (see {ref}`okfreq-okf-projection`); unsupported values fail explicitly. A configuration that lists the fields explicitly keeps that list: add `supersedes` to maintain the backlink of `superseded_by`, and `default_owner_email` to write each requirement's configured owner. |
| `report_example` | Optional ID of the requirement the home page of the HTML site and of the chunks shows as its example; see {ref}`okfreq-report-example`. `okfreq init` does not write it. |
| `retired_ids` | IDs that were deleted with `okfreq retire` and must never be allocated again. Optional list of ID strings, written by `okfreq retire`; `okfreq new` numbers after the highest of the existing and retired IDs, `okfreq validate` rejects a document with a listed ID, and `okfreq import`/`config-merge` take the union of both lists. |
| `scopes` | Per-scope title, description and `apart` flag (see {ref}`okfreq-scope-descriptions`), ID token, requirement subfolder, source/test ownership, and optional ownership overrides (`owner_email`, `tiers.<tier>.approval_lock`, `tiers.<tier>.owner_email`). Keep `source_dirs` and `test_dirs` separate. |

A scope entry may name individual files as well as directories, and it may point
at non-Python deliverables. When a requirement is satisfied by shipped prompt or
data content rather than by executable code, add that location to the scope and
place the marker in the file itself instead of forcing a misleading code marker.

(okfreq-strs-test-coverage-modes)=

### StRS test-coverage modes

The configured mode affects only the stakeholder-level test coverage shown in
generated reports. It does not change SwRS source coverage or SwRS test-link
coverage.

With the default mode:

```yaml
strs_test_coverage_mode: linked-swrs
```

an StRS is covered when it derives at least one SwRS and every linked SwRS has a
configured `@tests_req` marker. With the stricter mode:

```yaml
strs_test_coverage_mode: linked-swrs-and-validation-test
```

the same linked-SwRS rule must be satisfied and at least one configured test
file must directly define a validation test for the StRS:

```python
# @tests_req StRS-CORE-001
```

The marker establishes that a validation test is defined. `okfreq` does not
parse test-runner results, so it cannot infer whether that test executed or
passed. StRS source coverage is not computed; StRS requirements are reported
in a separate stakeholder table without a source column.

The third mode measures a StRS by its declared main paths instead:

```yaml
strs_test_coverage_mode: linked-swrs-and-acceptance-paths
```

The StRS is covered when the same linked-SwRS rule is satisfied and the StRS is
**accepted**: every main path declared in its `scenarios:` has a counting
`@accepts_req StRS-CORE-001#S<n>` marker (or, without `scenarios:`, one
fragmentless `@accepts_req`), or a justified `acceptance_exemption` waives
acceptance. `@tests_req StRS-CORE-001#S<n>` markers feed a separate **tested**
counter. A SwRS that declares `scenarios:` is test-covered when every declared
scenario has a `@tests_req SwRS-ID#S<n>` marker. Existing configurations are
unchanged: the new mode is opt-in, and the other two modes read `scenarios:`,
`@accepts_req` and `#S<n>` without requiring or counting them. The
[acceptance paths reference](okfreq-acceptance-paths.md) has the rules, findings and
worked examples, and the
[explanation](../explanation/okfreq-acceptance-paths.md) says how to choose.

Set `id_token` when the identifier spelling differs from the frontmatter scope
name, such as `scope: core` with `id_token: CORE`. Set `folder` to group newly
created requirements below their configured tier, producing paths such as
`tiers/swrs/core/SwRS-PROJECT-CORE-001.md`. Both settings are optional; without
them, `okfreq new` preserves the supplied scope token and writes directly into
the tier folder for backward compatibility.

(okfreq-report-example)=

## Choose the example of the HTML report

The home page of `--html-site` and of `--html-chunks` shows one requirement as a real example:
its statement, its first scenario, and the lines of code around its code marker and its test
marker. `report_example` names that requirement. It is an optional top-level key of
`config.yml`. `okfreq init` does not write it, and running `init` again on a bundle keeps the
entry you added.

```yaml
report_example: SwRS-MYPROJECT-CORE-012
```

Without the key, the report shows the first requirement, in ID order, that can be shown. A
requirement can be shown when all of these hold:

- it is an active software requirement (SwRS);
- it has at least one scenario;
- it is not exempt from markers;
- it has a code marker and a test marker. In the mode `linked-swrs-and-acceptance-paths`, a
  requirement that declares `scenarios:` needs a test marker for each of them.

When the named requirement cannot be shown, the command prints one line to standard error and
shows the first requirement that can be shown instead. The exit code does not change.

```text
okfreq: report_example SwRS-MYPROJECT-CORE-012 cannot be shown: it has no test marker. The report shows SwRS-MYPROJECT-CORE-003 instead.
```

When no requirement can be shown, the line ends with `The report shows no example.` and the home
page has no example card. The line gives the first reason of this table that holds:

| Reason | When |
|---|---|
| `the value is not a requirement ID` | the value is empty, text on several lines, or not text at all (a number, `true`, a list, a map). The line writes a value that has no JSON form as `{...}`, `[...]` or `...` |
| `no requirement has this ID` | no document has this ID |
| `it is retired` | the requirement is no longer active |
| `it has no scenario` | a software requirement (SwRS) has no `### Scenario` section |
| `it is exempt from markers` | it has `annotation_exemption: true`, with or without markers |
| `it has no code marker` | no `@implements_req` (or your keyword) names it. A use case (StRS), or a requirement of another tier than SwRS, gets this reason even with such a marker and never `it has no scenario`, unless it is retired or exempt from markers |
| `it has no test marker` | no `@tests_req` (or your keyword) names it, or a declared scenario lacks one in the mode above |

The line is printed once for a command, however many HTML reports it writes. The one-page
`--html-single` has no example card, but it reads the entry too. A command that writes no HTML
report does not read it, and neither do `okfreq lint` and `okfreq validate`.

(okfreq-scope-descriptions)=

## Describe the scopes

A scope is a name: the `scope` field of a requirement, an ID token, a folder. A project
can also say, in `config.yml`, what each scope is. The reports then show a title in
place of the identifier, the description beside it, and the scopes in the order you
chose. A reader of a report, and an agent that asks `okfreq scope .` where a new
requirement belongs, see the same text.

```yaml
scopes:
  payments:
    title: Payments
    description: Taking a payment and *refunding* it; invoices are in `billing`.
    id_token: PAY
    source_dirs: [src/payments]
    test_dirs: [tests/payments]
  release:
    title: Release
    description: The project itself, its release and its site.
    apart: true
    source_dirs: [scripts]
    test_dirs: [tests/release]
```

| Key | Value | When absent |
|---|---|---|
| `title` | A non-empty plain text. | The identifier is shown. |
| `description` | A non-empty inline Markdown text, one sentence: what the scope holds and, when useful, what it does not. | Nothing is shown in its place. |
| `apart` | `true` or `false`. | `false`. |

All three keys are optional, and a key set to `null` counts as absent. A text made only of
spaces is empty. A scope is **described** when it has a `title`, a `description` or
`apart: true`. The identifier stays the identity of the scope: the `scope` field of the
requirements, the ID tokens, the folders, the page addresses of the HTML site and the keys
of the JSON report do not change. `config.yml` keeps `version: 1`.

A description that holds a colon followed by a space, or starts with a backtick, is valid
YAML only between quotes:

```yaml
description: 'Findings: the raw evidence of the `okfkb` knowledge base.'
```

### Order

The HTML reports and the Markdown report list the scopes in one order: the described scopes
in the order of `config.yml`, then the configured scopes that are not described, in the same
order, then the scopes that only requirements name, in natural order (`a9` before `a10`).
When no scope is described, the HTML reports keep the order they had, and the Markdown report
keeps its alphabetical order.

### What a description may hold

A description is read as inline Markdown by the HTML reports, and only these marks are
converted: `*text*` and `_text_` (emphasis), `**text**` and `__text__` (strong emphasis),
`` `text` `` (code), `[text](https://example.org)` (a link) and a backslash before a
punctuation mark. Everything else, raw HTML included, is shown as the characters you wrote, so
`<b>` never becomes bold. An underscore inside a word (`source_dirs`) is not emphasis, a mark
that is not closed is text, and a line break becomes a space. Lists, headings, images and
reference links are not converted.

Only `http://` and `https://` links are kept as links. A relative link, `mailto:`,
`javascript:` or `data:` shows its text without a link. The `<meta name="description">` of an
area page and the search of the site use the same description without its marks. A title is
always plain text, even when it holds Markdown or HTML. The JSON report carries the title and
the description as you wrote them, and the Markdown report keeps the description as
Markdown.

### Findings

`okfreq lint` and `okfreq validate` check the keys:

- `config.yml: scopes.NAME.title must be a non-empty text`, and the same for `description`
  and for `apart must be true or false`, are errors (exit 1), also in a bundle with no
  requirement. A report written from such a bundle treats the wrong value as absent.
- `W005 config.yml: scopes.payments is described but no requirement has this scope` is a
  warning: it does not change the exit code, and `lint --check` does not fail on it. It
  appears once the bundle has a requirement, whatever its lifecycle; a bundle with no
  requirement yet reports nothing, so a project can write its descriptions first. When
  requirements use the name in another letter case, the message adds
  `; requirements use Payments: correct the letter case`.

A scope that is not described gives no finding. Scope names are compared exactly, letter case
included, when a description is matched to the requirements; the lookups that `okfreq new` and
the ownership settings do already ignore the case, and do not change.

### Apart

A scope with `apart: true` is for what is not a product area, such as the project's own
release. The home page of the HTML site lists it in a second list headed "Other areas", after
the others, in a neutral grey (`#737373`) that takes none of the colours of the others. It
keeps its place in every table.

(okfreq-ownership-and-approval)=

## Ownership and approval

Some requirements must not change without their owner's agreement. Two settings
describe this, per tier and optionally per scope:

- `approval_lock`: whether a requirement of this tier may be `approved`, that is,
  frozen by its owner. `okfreq init` writes `true` for StRS and `false` for SwRS, so
  the policy is visible. When it is absent or `null`, a top tier (no
  `derives_from`) is lockable and a derived tier is not.
- `owner_email`: who approves the requirements of this tier, and any change to
  them once approved.

A scope can belong to someone else, or need a different policy. Each value is
resolved from the first place that sets it:

1. `scopes.<scope>.tiers.<tier>.approval_lock` or `.owner_email`, where `null` counts
   as unset;
2. `scopes.<scope>.owner_email` (the owner only; there is no scope-wide lock);
3. `tiers.<tier>.approval_lock` or `.owner_email`.

In the example above, every StRS is lockable and owned by
`product-owner@example.org`; the `payments` scope is owned by
`payments-lead@example.org`, and its SwRS are lockable too, which is rare.

With `default_owner_email` in `generated_fields`, `okfreq update-coverage` writes
the resolved owner into each requirement and removes the field once no owner
applies. Without it in `generated_fields`, `default_owner_email` is not maintained:
`update-coverage` neither writes nor removes it. A requirement can name a different
owner with the authored field `owner_email`, which replaces `default_owner_email`.

`okfreq validate` and `okfreq lint` fail on an `approved` requirement when:

- the resolved `approval_lock` is `false`: keep it `proposed`, or ask the owner to
  enable the lock for that tier or scope;
- `approved_by` or `approved_at` is missing, or `approved_at` is not an ISO 8601 datetime with a UTC offset. The message tells a coding agent that
  approval is the owner's decision. If the owner agreed (for example during
  planning), the agent records the owner's email and today's date, then requests
  the owner's review of the file on the pull or merge request; otherwise it
  restores the previous state.

okfreq cannot see who agreed: it checks that the agreement is recorded. Make the
recorded agreement binding with a review rule on the requirement files, such as a
`CODEOWNERS` entry naming the owner, so the merge waits for the owner's approval.
A malformed `approval_lock` (not a boolean) or `owner_email` (not an email
address) is reported with its dotted path in `config.yml`.

## Merging configuration

Configuration changes must be explicit. Use `okfreq config-merge FILE --path .`
to merge a compatible source configuration. Existing values are retained when
they conflict; conflicts are reported so the caller can decide what to change.
Unknown keys are preserved. This allows producer-specific metadata and future
settings without losing information.

For compatibility with configurations written before 0.16.0, a legacy `levels`
key is renamed `tiers` on both sides before merging. A legacy `lifecycle.values`
list is not imported into a configuration that names `lifecycle.field`; it is
reported as the conflict `lifecycle.values`.

Do not flatten scope mappings into one global source/test list. Scope ownership
is part of traceability evidence. Review the result with `okfreq scope .` and
validate it with `okfreq validate .`.

## Extending tiers and fields

Add a tier under `tiers` with a unique folder and prefix. For example, an
architecture tier could derive from `StRS` and be a parent of `SwRS`. Authored
links use `derives_from`; reverse `derived_by` links are computed. Replacement
links follow the same direction: `superseded_by` (one path) and `replaced_by` (the other IDs) are authored and `supersedes` is
computed, while `relates_to` is authored only.

Requirement documents may contain additional frontmatter fields because the
schema allows unknown properties. Add fields such as `team`, `safety_goal`, or
`external_reference` without changing the common identity fields. Preserve
unknown fields during generated updates and document any external ownership.

See the [`okfreq` frontmatter reference](okfreq-frontmatter.md) and the
[traceability tutorial](../tutorials/okfreq-traceability.md).
