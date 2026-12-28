# Operating okfreq without the source repository

Use this reference for commands, configuration, navigation, and troubleshooting.
It is shipped inside the skill; no project source checkout or documentation site
is needed. Run the installed CLI. Use `okfreq COMMAND --help` to check flags if
an older installed release differs. Project-local guidelines override examples.

## A complete first workflow

From the target project's root:

```bash
okfreq init .
okfreq new strs "A user exports portable reports" --path . --project demo \
  --description "The reporting capability SHALL provide portable reports." \
  --user-need "Users need to review reports offline."
okfreq new swrs "The export returns CSV" --path . --project demo \
  --description "When export is requested, the service SHALL return CSV." \
  --derives-from StRS-default-001
```

With no existing bundle this creates `.agents/requirements/`, unless project
agent configuration selects `.github/`. An explicit `requirements/` path creates
a top-level bundle. Read the generated config and guideline before continuing.
IDs in this example assume default settings and an empty bundle; use the IDs
actually returned. Fill the StRS need and constraints, then the SwRS nominal and
failure scenarios and verification notes. Scaffold placeholders remain advisory
prose findings, not completed requirements.

Implement the behavior and test it. Put comment markers near the corresponding
source and tests, using the configured spellings:

Use `# @implements_req SwRS-default-001` in source and
`# @tests_req SwRS-default-001` in the corresponding test file. In mode
`linked-swrs-and-acceptance-paths` (see the configuration notes below), a
requirement that declares `scenarios:` takes a fragment on each test marker,
`# @tests_req SwRS-default-001#S1`, and the acceptance test of a StRS path takes
`# @accepts_req StRS-default-001#S1`.

```bash
okfreq trace . --json
okfreq update-coverage . --diff
okfreq update-coverage .
okfreq update-coverage . --check
okfreq validate . --prose --check-links --project-root .
okfreq lint . --prose --check-links --project-root .
okfreq generate-report . --output-json dist/requirements-report.json \
  --output-summary-md dist/requirements-report.md
okfreq generate-report . --html-single dist/requirements-report.html \
  --html-site dist/requirements-site --html-chunks dist/requirements-chunks
```

`--check` exits non-zero when generated fields are stale. `--diff` prints the
proposed updates without writing. Validation is read-only; lint validates then updates only marked index blocks. `validate
--json` emits structural findings; an unindexable document instead fails with
an explicit file-path error. Missing/malformed mapping frontmatter or a missing
string ID must be repaired before graph operations or reporting can continue.
No requirement is silently dropped from totals.

Exit code **2** when a link leaves `tiers/` (a symbolic link to a file or a directory, or a
junction, whose target is outside `tiers/`): every command that loads the requirements refuses
it (`validate`, `lint`, `index`, `search`, `trace`, `status`, `graph`, `update-coverage`,
`generate-report`, `new strs`, `new swrs`, `archive`, `retire`, `supersede`, `purge`), reads nothing
behind the link and writes nothing. The refusal is printed alone; copy the content into
`tiers/`, or remove the link, then run the command again. With `validate --json` the refusal is
the only entry of `errors`. Otherwise `validate` and `lint` exit **1** for any error and 0 without
one. A `.md` file under
`tiers/` with no frontmatter stays an error (it is a requirement without an ID): put
annexes and notes outside `tiers/`. An unknown `okf_version` in `tiers/index.md` is
`W24`, once. `validate` and `lint` also print `W25` (unreadable `tiers/index.md`
frontmatter), `W26` (a frontmatter line that is not exactly `---`) and `W28` (a `log.md`
with entries and no date heading): fix them as the message says, the exit code does not
change. `W27` (an `index.md` with no section of links) is left out, like `W4`.

Moving an existing project to OKF 0.3: (1) run `okfreq init` in an empty folder and
copy the changed properties of its `tiers/_schema/base.schema.yaml` into the
project's (`superseded_by` a string with `resolution: path-field`, projection label
"Superseded by"; `replaced_by` a list of requirement IDs, projection "Replaced by"),
keeping the project's own edits: `okfreq init --force` refreshes only the guideline;
(2) for each requirement whose `superseded_by` is a list or a single ID, rerun
`okfreq supersede TARGET MAIN OTHER... --yes` with the main replacement first (the one
a reader following a link to the old requirement should land on; ask when unsure);
(3) set `okf_version: "0.3"` in `tiers/index.md`; (4) run `okfreq update-coverage`,
`okfreq validate` and `okfreq lint`; (5) regenerate any saved report: its
`format_version` is now 3 and the report schema accepts only 3.

A scope described in `config.yml` keeps its `title`, `description` and `apart` as
written in its entry of the JSON report, adds `Title` and `Description` columns to the
Markdown "By scope" table and names the area in both HTML reports; a project that
describes no scope gets the report it had.

A JSON report also produces a sibling `.schema.json` file. Without output
options, `generate-report` writes JSON, schema and Markdown under the resolved
bundle's parent's `dist/`; it does not print the report body to stdout. Prefer
explicit project `dist/` paths for predictable placement. `--html-single FILE`
writes one self-contained HTML page and `--html-site DIR` a multi-page site
(`index.html` is its home page); `--html-chunks DIR` writes the page bodies, `viewer.css`, `viewer.js`,
`search-index.js` and a `manifest.json` for a site that adds its own head, header and footer (embedding
and restyling are in the `embedding.md` reference of this skill); naming any of the three writes only
the files you name. Use case diagrams are drawn at generation with Chromium
(`okf-schema[diagrams]`, `playwright install chromium`); `--require-diagrams` fails instead of writing the
source as text. The
HTML reports are white, light only, with no option for another look; a host of `--html-chunks`
replaces the `--okfreq-*` settings it needs (default values in `embedding.md`). The
site writer overwrites its own files, keeps any other file and deletes nothing, so
empty the folder first for a clean site. A bundle that cannot be read writes nothing.
All the reports leave retired requirements (`superseded`, `deprecated`, `archived`,
read from the configured lifecycle field) out of every figure and out of the decision
on a use case: a use case whose behaviours are all retired is `missing`. A retired
requirement keeps its record in the JSON report, with `coverage_target: false`. In the
modes `linked-swrs` and `linked-swrs-and-validation-test`, an exempt SwRS
(`annotation_exemption: true`) is no coverage target but still needs a `@tests_req`
marker for its use case: with one it is `covered`, without one `missing`, so report that
gap; in `linked-swrs-and-acceptance-paths` it counts as `exempt`.

The home page of `--html-site` and of `--html-chunks` shows one example requirement with
coloured excerpts of its code and test markers; the one-page report has no example. The
optional `report_example` of `config.yml` chooses it. A named requirement must be an
active SwRS with a scenario, a code marker and a test marker. A use case (StRS), or a
requirement of another tier than SwRS, is never shown: unless it is retired or exempt from
markers, the reason given is `it has no code marker`, so name a SwRS instead. A value that is
not text, such as a list or a map, gives `the value is not a requirement ID`. When the entry
cannot be shown, the
command writes one warning to stderr, for example
`okfreq: report_example SwRS-MYPROJECT-CORE-012 cannot be shown: it has no test marker. The report shows SwRS-MYPROJECT-CORE-003 instead.`,
keeps its exit code and shows the automatic choice, or no example when none can be shown.
Report that line to the user. To fix it, name another requirement, add the missing scenario
or marker when the work really exists, or remove the entry; never add a marker only to make
the warning go away. `lint` and `validate` do not check this entry.

## Configuration and ownership

The bundle root owns `config.yml`, `guidelines/` and, once a requirement has
moved or been purged, `mappings/` (old to new IDs, written by `okfreq move` and
`okfreq purge` and committed; never under `tiers/`, not created by `okfreq init`); its `tiers/` owns `_schema/`
and requirement documents. Source and test scan paths are project-relative,
whereas tier folders are relative to `tiers/`.

The commands read `config.yml` in the folder given or, failing that, in its
`tiers` (old layout), `requirements`, `.agents/requirements` or
`.github/requirements` folder. Without one, `validate`, `lint`, `trace`, `status`,
`scope`, `update-coverage`, `generate-report`, `move`, `purge`, `new`,
`config-merge` and `import` exit 1, print nothing on standard output, create
nothing and print on standard error `Error: no config.yml in FOLDER, nor in its
requirements, .agents/requirements or .github/requirements folder` (`archive`,
`retire` and `supersede` too, once they have found the requirement). `index`,
`search` and `graph` need no `config.yml`. Check the folder you gave first; run
`okfreq init` only when the user wants a new requirements bundle.

```yaml
version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true,
    owner_email: product-owner@example.org}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}
id_policy: scope-prefix-sequence
strs_test_coverage_mode: linked-swrs-and-validation-test   # or linked-swrs, or linked-swrs-and-acceptance-paths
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
missing_markers: warning   # optional: warning (default) or error
report_example: SwRS-CORE-003   # optional: the example of the HTML report
scopes:
  core: {id_token: CORE, folder: core, source_dirs: [src], test_dirs: [tests]}
  payments:
    title: Payments
    description: Taking a payment and *refunding* it; invoices are in `billing`.
    id_token: PAY
    source_dirs: [src/payments]
    test_dirs: [tests/payments]
    owner_email: payments-lead@example.org
    tiers:
      SwRS: {approval_lock: true}
```

- Older configurations say `levels` instead of `tiers` and list
  `lifecycle.values`; both are still read. Write the new names, never both keys.
  The accepted lifecycle values are the `enum` of the lifecycle field in
  `tiers/_schema/base.schema.yaml`. `lifecycle.field` names that field: a
  hand-written schema must use the same name for the property and its `required`
  entry (`okfreq init` always generates `req_lifecycle`).

- `missing_markers` is optional and top-level: how `validate` and `lint` report a
  requirement of a leaf tier (SwRS) that is in force (not `draft`, `deprecated` or
  `superseded`), not exempt, and without an implementation marker in `source_dirs` or a
  test marker in `test_dirs`, in every StRS coverage mode. `warning`, the default, gives
  `W006` and leaves the exit code alone; `error` gives the same text without a code,
  ending in `(missing_markers: error)`, and exit 1. Any other value is an error. `okfreq
  init` does not write it. Change the level only when the project asks for it.
- `wording` is optional and top-level: checks on the form of each requirement, one level per
  rule. `off` gives nothing, `warning` gives `W007` and leaves the exit code alone, `error`
  gives the same text without a code, ending in `(wording.<rule>.level: error)`, and exit 1
  (`lint` then writes nothing). A rule that is not listed is off, so an existing project sees
  no change; `okfreq init` writes all ten rules as `warning` in a new configuration.
  `deprecated` and `superseded` requirements are not checked, `draft` ones are, and `--prose`
  has no effect on these rules. Every listed rule needs a `level`:

  | Rule | Reports | Settings (default) |
  |---|---|---|
  | `one_shall` | a `description` without exactly one `SHALL` in capitals (`SHALL NOT` counts) | none |
  | `description_length` | a `description` over the limit | `max_words` (60) |
  | `implementation_detail` | inline code, or a number with a unit, in the title or the description | `units` (`[px, ms]`) |
  | `title_length` | a title over the limit | `max_characters` (70) |
  | `title_imperative` | a title whose first word is one of the English verbs | `verbs` (Add, Allow, Export, Write and others; your list replaces it) |
  | `subject` | words before `SHALL` that are not a listed name; nothing while `names` is empty | `names` (`[]`) |
  | `actors` | a StRS title naming no listed actor; nothing while `names` is empty | `names` (`[]`) |
  | `sections` | a missing or misplaced mandatory heading; the first heading is the title | `tiers` (StRS: Normative behavior, User Need; SwRS: Normative behavior, Scenario, Verification notes) |
  | `scenario_kind` | a `###` heading whose first word is `Scenario` (any letter case) with no kind in parentheses before its title, or an unknown kind | `kinds` (nominal, boundary, refusal, failure) |
  | `use_case_diagram` | a `### Use case diagram` section in a SwRS | none |

  A wrong rule, level, setting or value is an error that names it, exit 1. A scenario kind
  is written `### Scenario S1 (nominal): <title>`; it is not part of the `scenarios:` title,
  and `okfreq new swrs` writes the kinds only while `scenario_kind` is on. Turn a rule on in
  `config.yml`, or merge a file that holds only the `wording` block with
  `okfreq config-merge`. `off` needs no quotes: it is read as the text `off`.
- `report_example` is optional and top-level: the ID of the requirement shown as the
  example of the multi-page HTML report. Without it, the first requirement that can be
  shown is taken, without a warning. `okfreq init` does not write it and keeps an
  existing one.
- `id_token` controls new ID spelling; `folder` groups new documents by scope.
- `title`, `description` and `apart` are optional and describe a scope for the
  reports. `title` is plain text and replaces the identifier in the reports.
  `description` is one sentence of inline Markdown (emphasis, code and `http(s)`
  links only; any other markup shows as text): say what the scope holds and, when
  useful, what it does not. `apart: true` lists the scope under "Other areas" in
  the HTML site, for what is not a product area. A scope is *described* when it has
  one of them; the described scopes come first in the reports, in file order.
  Write the text of a description between quotes when it holds a colon followed
  by a space. `okfreq scope .` prints these keys: read them before choosing the
  `scope` of a new requirement. The identifier stays the identity: never rename
  it to change what a report shows, change the `title`.
  Never change existing IDs or UUIDs when changing allocation settings.
- `derives_from` is authored; `derived_by` is computed. `depends_on` is authored
  dependency metadata, not a second derivation graph.
- `superseded_by` is one authored path to the main replacement and `replaced_by`
  the list of the other replacement IDs (write both with `okfreq supersede`, never
  by flipping the lifecycle alone); `supersedes` is the computed inverse of both. `relates_to` is an authored list for
  lateral links that mean neither derivation nor replacement; it has no inverse,
  so declare it on one side only. A `superseded_by` that is a list, or a legacy single ID, is an
  error that reads like `W23` (it names the item to keep and the two lines to paste);
  `I2` is retired.
- Only the eight listed `generated_fields` are supported. Omitting a generated
  field leaves it unmanaged; unsupported names fail. A StRS never carries
  `implemented_in_files`. It carries `tested_in_files` and `accepted_in_files`
  only in mode `linked-swrs-and-acceptance-paths`; in the other modes
  `okfreq update-coverage` removes both from a StRS. A SwRS never carries
  `accepted_in_files`. `id_pattern` must not admit `#`.
- The default StRS mode is `linked-swrs`: every linked SwRS needs a test marker
  and at least one SwRS must exist. The stricter mode also needs a direct
  `@tests_req StRS-...` marker in a configured test file. This is a defined
  validation test, not proof of execution. Do not put implementation markers on StRS.
- The third mode, `linked-swrs-and-acceptance-paths`, measures each declared main
  path of a StRS. Declare paths in the StRS frontmatter as
  `scenarios: [{id: S1, title: ...}]` (ids `S<n>` from 1, unique, never reused or
  renumbered; a SwRS declares its transition scenarios the same way). Tests name
  one with a fragment glued to the ID. `@accepts_req StRS-X#S<n>` accepts a
  path, `@tests_req StRS-X#S<n>` or `@tests_req SwRS-X#S<n>` tests one. The two
  counters, tested and accepted, are independent; the StRS is covered when its
  linked SwRS are covered and it is accepted. Rule in short: once a requirement
  declares `scenarios:`, a marker with no fragment or an undeclared one is an
  error that does not count; without `scenarios:`, a fragment is an error and a
  fragmentless marker covers the whole requirement. `@accepts_req` on a SwRS is an
  error; in the other two modes `@accepts_req` and fragments are read but count
  for nothing. Recommendation: put `@accepts_req` on the test closest to the final
  product, which may be costly and run in a main-branch pipeline, and
  `@tests_req` on cheaper tests that run on every pull or merge request.
  Markers are links, not proof of a run.
- A StRS that no automated test can accept may carry an authored, justified
  waiver: `acceptance_exemption: true` and a non-blank
  `acceptance_exemption_reason`. It is not acceptance evidence and not a SwRS
  `annotation_exemption`; being slow or expensive is not a reason. Never invent
  one; it needs the owner's agreement.
- `annotation_exemption: true` needs a non-empty `exemption_reason`. Use only
  for an agreed exception; report it separately, never as observed coverage.
- Unknown producer metadata is preserved. `external_id` and `external_url`
  describe external tracker identity; they are not local requirement IDs.
- `okfreq config-merge incoming.yml --path .` (alias `import`) merges config,
  preserves destination values on conflicts and reports the conflicts. It does
  not import requirement documents from a tracker. A legacy `levels` key is
  renamed `tiers` on both sides; a legacy `lifecycle.values` list is not imported
  into a configuration that names `lifecycle.field` and is reported as a conflict.
  The merged configuration gets the checks of every command that reads
  `config.yml` (`tiers` beside `levels`, two marker kinds with one keyword,
  `retired_ids`, `strs_test_coverage_mode`, `missing_markers`, `wording`): a
  failure refuses the merge with exit 1 and one line `Error: SOURCE: ...`, and
  `config.yml` is not changed. Fix the source file. A wrong value that is not
  copied, because the destination has that setting, is only a conflict (exit 0).
- Additional tiers require compatible schemas and config. The creation CLI
  offers `new strs` and `new swrs`; do not invent `new sysrs` commands.

## Standards and known deviations

When a scope implements a published standard (a data format, a protocol, a
markup), name it once in the `follows` of the scope, not in its `description`.
Write requirements only for what the product adds and where it differs, and write
each difference in the `known_deviation` field of the requirement concerned.

```yaml
# config.yml
scopes:
  markdown:
    follows:
      name: GFM
      version: '0.29'
      url: https://github.github.com/gfm/
```

```yaml
# frontmatter of a requirement of that scope
known_deviation: 'Nested lists, section 5.3: a list item indented by one space stays in the parent paragraph.'
```

- `follows.name` is a required plain text. `version` (plain text, between quotes)
  and `url` (`http://` or `https://`) are optional. Take them from the project's
  own code, tests or documents; ask when none says which standard applies.
- `known_deviation` is one or two sentences of inline Markdown: the section or
  example concerned, and what the product does instead. Put it between quotes
  when it holds a colon followed by a space. Leave it out when no deviation is
  known. Never write one from memory of the standard: cite behaviour you checked.
- The reports say `Follows GFM 0.29: 1 known deviation` (or `no known deviation`)
  for each scope that follows a standard and has a requirement, and list the
  deviations of requirements that are not retired. This reports what the project
  wrote; it is not a proof of conformance.
- `okfreq scope .` prints `follows`: read it before writing a requirement in the
  scope.

Findings of `validate` and `lint`, and their repair:

- `config.yml: scopes.NAME.follows must be a mapping with a name, and optionally
  a version and a url`, `...follows.name must be a non-empty text`,
  `...follows.version must be a non-empty text; put it between quotes, as in
  '0.29'`, `...follows.url must be an http:// or https:// address`: errors,
  exit 1. Fix the value in `config.yml`; the reports leave a wrong value out.
- `<file>: known_deviation must be a non-empty text`: an error, exit 1. Write the
  text, or remove the field.
- `W008 <file>: ID has a known_deviation, but its scope NAME follows no
  standard`: a warning, the exit code does not change. Name the standard in
  `scopes.NAME.follows`, or remove the field when the scope follows none. When the
  message adds that `config.yml` gives `follows` to the same name in another
  letter case, use one spelling for the scope.

On an `approved` requirement, only adding the field is covered by the exception
below; changing or removing a deviation already written needs the owner's
approval.

## Lifecycle, ownership and approval

| State | Meaning | What an agent may do |
|---|---|---|
| `draft` | Proposal, not implemented yet. | Create it only ahead of its implementation; `okfreq retire` can delete it. Should not reach the default branch. |
| `proposed` | Implemented and in force, not frozen. | Change it with the code, through the usual plan and review. New requirements delivered with their code: `okfreq new ... --lifecycle proposed`. |
| `approved` | Frozen by its owner. | Never decide alone to approve it, change its meaning, deprecate or supersede it. Editorial fixes that keep the meaning are allowed, and so is an edit that only adds `scenarios:` to the frontmatter, or only adds `known_deviation` and leaves the body intact: keep `approved_by` and `approved_at` unchanged unless the owner gives a new approval, and log it in `tiers/log.md` naming the owner's agreement. Changing or removing a deviation already written is not covered. |
| `deprecated` | Not in force, no replacement. | `okfreq archive TARGET --yes`. |
| `superseded` | Replaced by `superseded_by`. | `okfreq supersede TARGET NEW... --yes`. |

A `deprecated` or `superseded` requirement stays in the bundle until `okfreq purge`
deletes it, with all the others, on the user's request
([procedure](#purge-retired-requirements)).

- Owner and lock come from `config.yml`: `scopes.<scope>.tiers.<tier>` first,
  then `scopes.<scope>.owner_email` (owner only), then `tiers.<tier>`. By default
  StRS are lockable (`approval_lock: true`) and SwRS are not.
- `default_owner_email` is generated by `okfreq update-coverage`; never edit it.
  An authored `owner_email` names a different owner for one requirement.
- `okfreq validate` fails on `approved` without `approved_by` and `approved_at`,
  or where the tier and scope are not lockable. Repair:
  1. Check the task or plan: did the owner agree to this change? The agreement is
     usually given during planning, out of your sight. When the task asks for the
     change, proceed as if the owner agreed.
  2. Set `approved_by` to the owner's email (`owner_email`, else
     `default_owner_email`) and `approved_at` to the current date and time with its
     UTC offset, for example `2026-10-28T09:00:00+01:00` (a bare date is rejected).
     Then run `okfreq update-coverage`: it writes the OKF `verified` event.
  3. List the approved requirements you touched in the pull or merge request and
     request the owner's review of those files (a `CODEOWNERS` rule usually blocks
     the merge until then).
  4. If nothing in the task asks for the change, restore the previous content and
     lifecycle, and report the conflict instead.
- Never set `approved` on a tier or scope whose `approval_lock` is false; never
  edit `approval_lock` or an owner in `config.yml` without the owner's request.

## Native OKF projection

`tiers/` is a plain OKF v0.3 bundle. okfreq writes the fields a consumer that
knows only OKF reads; never edit them, change their source instead:

| Generated | From | Declared by |
|---|---|---|
| `status` | `req_lifecycle` (`draft` to `draft`, `proposed`/`approved` to `stable`, `deprecated`/`superseded` to `deprecated`) | `x-okf-status-projection` on the lifecycle property; `status` in `generated_fields` |
| `verified` (`by: human:<approved_by>`, `at: <approved_at>`) | `approved_by`, `approved_at` | `verified` in `generated_fields` |
| `### Links` section between `<!-- okf:links:start -->` and `<!-- okf:links:end -->` | relation fields | `link-projection` label in the field's `x-okf-link` |

- `okfreq new`, `archive` and `supersede` write `status` with the lifecycle;
  `okfreq update-coverage` and `okfreq lint` refresh all three.
- After a hand edit of `req_lifecycle`, `okfreq validate` reports the stale
  `status`: run `okfreq update-coverage`, never edit `status`.
- `okfreq lint --check` and `okfreq update-coverage --check` fail on a stale
  projection; `okfreq validate` also runs the base OKF checks on `tiers/` and
  rejects a `link-projection` on `project-relative` fields or an incomplete status
  mapping.

## File navigation and target checks

Generated schemas annotate relationship items as `filename-stem` and evidence
items as `project-relative`. Relationships must use unique, case-sensitive
Markdown basenames matching their IDs. Graph validation still uses frontmatter
IDs, so moving or renaming a file can leave the graph valid while navigation
fails. `external_id` remains an ordinary external identifier.

Custom fields may use `x-okf-link: {resolution: ..., syntax: ...}` on a scalar
string or on string array `items`. Both keys are required:

| Resolution | Target |
|---|---|
| `document-relative` | Exact path from the current Markdown file, allowing `../`. |
| `bundle-relative` | Exact path from the bundle root, including its extension. |
| `bundle-relative-stem` | Bundle path without `.md`; the checker appends `.md`. |
| `project-relative` | Exact path from `--project-root`, otherwise the containing Git root. |
| `filename-stem` | Unique Markdown basename without extension anywhere in the bundle. |

`syntax: plain` uses an ordinary path; `syntax: wikilink` accepts
`[[target#heading|label]]`. Query, fragment and label are separated from the
filename; headings and block anchors are not checked. Absolute targets and
bundle/project escapes are rejected. Missing or ambiguous stems and missing
exact files produce `E10`; unavailable roots or inaccessible candidates produce
`W15` skipped checks. A warning is not a verified target. No workspace/CWD root
is guessed. Checks are opt-in and do not migrate existing schemas.

Navigation hints are advisory: `id_marker: id` identifies requirement identity,
`basename_marker` supplies a marker prefix such as `@implements_req`,
`show_line_number: true` guides opening at a marker, and
`tooltip_shows_fields`/`preview_shows_fields` list target metadata to display.
The CLI checks files; it does not render tooltips or find marker lines for editors.

## Inspection, lifecycle and repair

| Task | Command or interpretation |
|---|---|
| List/find requirements | `okfreq index .`, `okfreq search CSV .`, `okfreq in-file FILE` |
| Inspect scope and hierarchy | `okfreq scope .` (`{}` when `config.yml` lists no scope), `okfreq graph . --json` |
| Inspect lifecycle health | `okfreq status .` |
| Inspect marker evidence | `okfreq trace . --json` |
| Move to another scope | `okfreq move ID --scope SCOPE`, or `okfreq move --from FILE`; preview, then `--yes`: see [the procedure](#move-a-requirement). |
| Check evidence after renumbering or merging | `okfreq trace-compare before.json after.json --mapping mapping.yml`, see [the procedure](#check-traces-after-renumbering-or-merging). |
| Archive explicitly | `okfreq archive ID --path . --yes` sets `deprecated`, never deletes. |
| Supersede explicitly | `okfreq supersede OLD NEW [NEW2...] --path . --yes` sets `superseded`, writes `superseded_by` (the first NEW, as a `/` path from `tiers/`) and `replaced_by` (the other NEWs, as IDs) and preserves identity; then run `okfreq update-coverage` to refresh `supersedes`. Validation requires a `superseded_by` on every superseded requirement, forbids it and `replaced_by` otherwise, and rejects unknown, self, repeated or cyclic targets. |
| Delete the retired requirements, when the user asks | `okfreq purge` (or `--scope SCOPE`) previews, then `--yes` deletes every `superseded` and `deprecated` requirement, never an `archived` one: see [the procedure](#purge-retired-requirements). |
| Discard a never-published draft | `okfreq retire ID --path . --reason TEXT --yes` deletes it, lists the ID in `retired_ids` of `config.yml` and logs it in `tiers/log.md`. It refuses a non-draft, a requirement referenced by `derives_from`, `depends_on`, `relates_to`, `superseded_by`, `replaced_by` or a `@implements_req`, `@tests_req` or `@accepts_req` marker, and a missing `--yes`; resolve the reference first. Afterwards run `update-coverage` and `lint`. |

`okfreq new` numbers after the highest number ever used in the level prefix and
scope, counting `retired_ids`; a number is never reused. Never delete a requirement
file by hand (the highest number would be allocated again). Three commands delete
one: `okfreq retire` (a draft), `okfreq move` (the old file of a moved
requirement) and `okfreq purge` (the superseded and deprecated ones). Anything
published is first retired with `archive` or `supersede`. `validate` reports a
document whose ID is listed in `retired_ids`.

Only run lifecycle mutations when authorized. Preview/review config and authored
changes before applying; preserve imported requirements unless their migration
is part of the task. A duplicate trace marker means the same ID appears twice
in one file; evidence in multiple files is legitimate. `missing_ids` needs a
real requirement or a corrected marker; `non_leaf` needs inspection of the
configured hierarchy. Missing scan directories make coverage incomplete.

A finding of `validate`, `lint` and `status` is a warning only when it starts with
a warning code (`W` and digits), and informational with an `I` code. Every other
finding is an error, also one that starts with a path such as `W:\...`.

In mode `linked-swrs-and-acceptance-paths`, `validate` and `lint` also report
marker errors (they carry no code; each names the file and line) and two
warnings that never change the exit code. Repairs:

- *Marker has no scenario fragment* although the requirement declares
  `scenarios:`: name the scenario the test really exercises (`@tests_req SwRS-X#S1`)
  or remove the marker. Never guess a fragment.
- *Fragment names no declared scenario*: fix the fragment, or add the scenario to
  `scenarios:` first. A fragment on a requirement with no `scenarios:` is the same
  error: declare the scenarios or drop the fragment.
- *`@accepts_req` on a SwRS*: use `@tests_req SwRS-X#S<n>` there and put
  `@accepts_req` on the StRS.
- *Malformed `scenarios:`*: each entry is `{id: S<n>, title: <text>}`, ids unique.
- *Bundle SwRS schema older than 0.18.0* (`accepted_in_files is not refused`): add
  under `properties:` of `tiers/_schema/swrs.schema.yaml` the property
  `accepted_in_files` with `type: array` and `maxItems: 0` and a description that
  says it is never present; `okfreq init` never replaces existing schemas.
- `W006`, in every mode (`SwRS-X has no implementation marker (@implements_req) in the
  source_dirs`, or `no test marker (@tests_req) in the test_dirs`, or both): put the
  missing marker beside the code or the test that already does what the requirement says;
  when there is none, report the gap. Never add a marker, a test or an exemption only to
  silence it; an `annotation_exemption` with its `exemption_reason` needs the owner. A
  marker is a link, not proof that a test passes or that the code is right. When every
  requirement is reported, look first at the folders of the scopes (`okfreq trace . --json`,
  key `warnings`). A requirement written before its code is a `draft`, which is not
  reported.
- `W007` (`SwRS-X breaks wording rule one_shall: the description holds 2 SHALL, expected 1`,
  or the same text without a code at level `error`): reread the text and reword it so that it
  keeps its meaning; a detail that is the requirement itself (a command name, a format, a
  limit the user relies on) stays. The checks read the form, not the meaning. On an
  `approved` requirement ask its owner before changing the text. Never lower a level, remove
  a rule or add a name to a list only to silence a finding; a level is the project's choice.
  After rewording a `description`, keep its copy under `### Normative behavior` and the
  scenario titles in step.
- `W005` (`scopes.NAME is described but no requirement has this scope`): the scope
  is described in `config.yml` and no requirement carries it. If the message says
  `requirements use Payments: correct the letter case`, the names differ only in letter
  case: change the key in `config.yml` (or the `scope` of the requirements) to one
  spelling; scope names are compared exactly. Otherwise write the requirements of the
  scope, or remove the description when the scope is not used. It never changes the
  exit code, and it is silent while the bundle has no requirement.
- `config.yml: scopes.NAME.title must be a non-empty text` (also `description`, and
  `apart must be true or false`): an error, exit 1; fix the value, the reports ignore it
  until then.
- `W003` (a live StRS declares no `scenarios:`): read the suggested block, adjust
  ids and titles to the main paths in the body, and paste it into the frontmatter
  only, logging it in `tiers/log.md` on an approved StRS.
- `W004` (a live StRS has no counting `@accepts_req`): mark the existing test
  closest to the final product with `@accepts_req StRS-X#S<n>`, or, when no
  automated test can accept it, ask the owner about a justified waiver. Never write
  a test or a marker only to silence it.

A file that cannot be read (not UTF-8, or a frontmatter value such as the date
`2026-13-45`) stops a command with exit 1 and one line that names it; nothing is written:

- a requirement document under `tiers/`: every command that loads the requirements refuses;
- an `index.md` or `log.md` under `tiers/` that is not UTF-8: `validate`, `lint` (with
  `--check` and `--diff`), `status` and `generate-report` give `Error: E1 <path>: ...`, and
  so does `retire` with such a `log.md`;
- the file given to `in-file`, or the installed guideline on `init --force`, when it is not
  UTF-8: `Error: File '<path>' is not valid UTF-8 ...`;
- `requirements/config.yml`, or the file given to `import` or `config-merge`:
  `Error: invalid configuration: <path>` with the cause.

Save the file as UTF-8, or correct the value; do not rewrite it from a guess of its
encoding. A requirement schema file with either fault gives `W17`, and a command that needs
it, `base.schema.yaml` included, says `missing requirement schema … (W17 …)`. The same line
with no `W17` means the file is absent or holds no schema (empty, or comments only).

For structural errors repair the indicated file, do not delete it to reduce the
error count. For `E10` fix the target, filename ambiguity, or annotation; for
`W15` provide the correct root or restore access. For `W17` (a requirement schema file
that is unparsable or not a mapping) repair the named file; `I1` (an empty schema file) is
informational and does not fail validation. For stale coverage preview and
regenerate it. Execute the project's actual tests separately and report their
results independently from marker percentages. For broad drift audits locate
the installed `okfreq-gardening` skill by name.

## Move a requirement

The ID of a requirement holds its scope. When a requirement belongs to another
scope, `okfreq move` is the only way to give it a new ID: never edit an `id`,
rename a file or rewrite markers by hand, and never recreate it with `new` and
`supersede`. Move only what the user asked to move.

The moved requirement keeps its UUID, text, lifecycle, `owner_email` and, when
approved, `approved_by` and `approved_at`. It gets the next number of the target
scope and the old ID is added to `retired_ids`; nothing else stays at the old ID.
The tier does not change. The target scope must be in `config.yml`.

1. Preview. Nothing is written without `--yes`:

```bash
okfreq move ID --scope SCOPE --path .
okfreq move --from moves.yml --path .    # many at once
```

The bulk file is one flat mapping of requirement ID to target scope (`.json` is
read as JSON, any other name as YAML); numbers are given in the order of the file.

```yaml
SwRS-SHOP-CORE-004: export
SwRS-SHOP-EXPORT-002: core
```

2. Read the preview to the user: each old and new ID and file, `owner:` (an
   approved requirement gets another owner; `no owner` when there is none), the
   requirements that name a moved one (`approved, approval kept` marks an approved
   one whose authored text is edited), the markers per file, and `Cited elsewhere,
   not changed`. Read them these lines too, there only when they apply:
   - `Warning: scope NAME: a folder of source_dirs outside the project is not
     scanned` (or `test_dirs`): `config.yml` gives an absolute path outside the
     project. Its markers are not rewritten; correct them there yourself. Do not
     write that path into a requirement.
   - `W008 FILE: NEW has a known_deviation, but its scope SCOPE follows no standard.
     ...`: a warning that `okfreq validate` will give only after this move. The move
     still works; ask the user whether the target scope should follow the standard,
     or the field should go, or the requirement should stay where it is.
   - `Link definitions to check by hand: N`, then `FILE:LINE: PATH`: see below.
3. Apply with the same command and `--yes`. It prints the trace check, the path of
   the mapping file and what to run next.
4. Run `okfreq update-coverage .` and `okfreq lint .`, then the tests.
5. Correct each listed citation, and commit the move together with its mapping
   file, `<bundle>/mappings/move-<date>-<n>.yml`. `--mapping FILE` writes it to a
   new file elsewhere instead.

What is rewritten: the file (new ID in the folder of the target scope, old file
removed); the relation fields of every requirement, `superseded_by` paths, other
frontmatter text (not `external_id` nor `external_url`), bodies and links; markers
of the three keywords in the configured source and test directories, with their
`#S<n>` fragments, every other byte kept; `retired_ids`; one entry per requirement
in `tiers/log.md`, whose history is never rewritten; and the mapping file. An ID
after an escape such as `\n`, in a double-quoted value or in code, is whole. A
`[Note]: some words` line that is no Markdown link is text.

**Check by hand**, after the move, each line of `Link definitions to check by
hand`: a `[label]: path` reference definition with a tab before its `[`, indented
four spaces or more right after another definition, or with a Markdown link
written inside its path. `FILE` is the new file, `LINE`
the line of the file as it was read, and `PATH` the path written there before the
move. Its old IDs are replaced, but the path is not computed again and may point
nowhere; `okfreq validate --check-links` does not report it. Every other reference
definition that the command reads is computed again, also with its destination on
the next line, in a quote, in a list, or after a HTML comment or indented code.

No block means that the command left none of the definitions it read to you, not
that every link works. It follows the block rules of CommonMark itself, without a
Markdown parser, and does not resolve a path written with backslash escapes or HTML
entities. When the moved files, or those that link to them, hold such paths or
deeply nested reference definitions, open those links after the move.

**Another letter case.** When `markers.id_pattern` opens with global flags that
include `i`, such as `(?i)(swrs|strs)-[a-z0-9-]+-\d+`, a marker that names a moved ID
in another case gets the new ID and is counted with the markers. Any other mention
in another case is listed under `Cited elsewhere, not changed`, as written. A text
that is exactly the ID of another requirement is that requirement. A hand
comparison with `okfreq trace-compare` of traces saved before and after shows the
respelled markers as gained. With the default pattern, the letter case counts.

**Windows.** A read-only requirement cannot be moved, because Windows does not
delete a read-only file: the move fails with `Nothing was changed.` Remove the
read-only attribute first, with the user's agreement.

What is only listed, with file and line: every other old ID in the project folder,
such as documents, scripts, a docstring or the second ID of a marker comment,
authored text of an `index.md`, `report_example` in `config.yml`, and a web
address. With git these are the files git tracks or does not ignore, else all of
them outside `.git`, `.venv`, `node_modules` and `__pycache__`. Binary files and
the log history are not listed. Links of `tiers/log.md` to a moved file become
`W2` warnings; leave the history as it is.

Refused, with exit code 1 and nothing written, all problems printed together:

| Message | What to do |
|---|---|
| `unknown requirement: ID` | Check the ID with `okfreq index .`. |
| `unknown scope: NAME; config.yml has: ...` | Use a configured scope; adding one is the user's decision. `has: none` means that `config.yml` lists no scope. |
| `ID is already in scope NAME.` | Nothing to move. |
| `ID is approved, and tier TIER cannot be approved in scope NAME (approval_lock is false). ...` | Ask the owner to allow it in `config.yml`, or keep the requirement where it is. Never drop the approval. |
| `NEW does not match markers.id_pattern: its markers would not be read.` | Report the `id_token` of the scope or the pattern to the user. |
| `NEW is already named by markers in FILE, FILE: correct them first.` | Fix the wrong markers, then preview again. |
| `requirement ID collision: NEW` | A file of that name exists; inspect it. |
| `FILE leaves the project; it is not changed.` | A file to change is a link that leaves the project. |
| `FILE already exists; choose another name.` | Give `--mapping` a new file. |
| `FILE names no requirement to move.` | The bulk file is empty. |

Exit code 2 is a usage error or an unusable `--from` file (one `Error:` line:
`cannot be read as JSON`, `cannot be read as YAML`, `is not a mapping of
requirement ID to scope.`, `ID must map to the name of one scope.`, `the ID KEY
must be a text; put it in quotes.`, `ID is there twice.`). Fix the file.

**Recovery.** A move is all or nothing. If a write or the trace check fails, or it
is interrupted with Ctrl-C, every file gets its former content back and the message
ends with `Nothing was changed.`: fix the reason and preview again. If a file
cannot be put back, the message lists `Restore FILE from COPY` (the copy is kept)
or `Delete FILE`: do exactly that, or restore from version control, and check that
the project is clean before anything else. A process killed from outside restores
nothing and prints nothing: the copies stay in an `okfreq-move-*` folder of the
system's temporary folder, and version control is the other way back.

`Warning: the folder of copies could not be removed: FOLDER` (standard error, of
`move` and `purge`) changes neither the result nor the exit code: the move or the
purge, or its rollback, is complete. Tell the user which folder to delete. A copy
kept on purpose, named by `Restore` lines, has no such warning; keep it until
those lines are done.

## Purge retired requirements

Superseded and deprecated requirements stay in the bundle until `okfreq purge`
deletes them, all in one run. It retires their IDs, so that no number is given
again, and writes a file that says what replaces each old ID. Purge only when the
user asks: the text of a purged requirement is then only in version control.

It takes the lifecycle values `superseded` and `deprecated` only, read from the
field that `lifecycle.field` of `config.yml` names; `deprecated` is what
`okfreq archive` writes. `archived` requirements are not purged, though the reports
call them retired too, nor are drafts, proposed and approved ones or any value of
the project's own. `--scope SCOPE` purges the requirements whose `scope` field is
SCOPE, without regard to case; without it, every scope.

1. Commit first. Then preview; nothing is written without `--yes`:

```bash
okfreq purge --path .
okfreq purge --scope SCOPE --path .
okfreq purge --mapping FILE --path .   # the mapping file elsewhere
```

2. Read the preview to the user: the count, each ID with what replaces it and its
   file, the requirements whose generated fields change, and `Cited elsewhere, not
   changed`. `superseded, no replacement in force` means the chain ends on a
   deprecated or an already purged requirement. A `Warning: scope NAME: a folder of
   source_dirs outside the project is not scanned` line (or `test_dirs`) means a
   marker there neither blocks nor is listed: search that folder yourself. With a
   case-insensitive `markers.id_pattern`, a purged ID written in another letter
   case, marker or not, is listed and does not block: correct it too.
3. Correct what blocks (below), then preview again.
4. Apply with the same command and `--yes`. It prints the trace check, the path of
   the mapping file and what to run next.
5. Run `okfreq update-coverage .` and `okfreq lint .`, then the tests. Correct the
   listed citations, and commit the purge together with its mapping file.

With nothing to purge, the command exits 0, writes nothing and prints
`No superseded or deprecated requirement to purge.` (or `... to purge in scope
NAME.`).

**What blocks.** A purge is refused while something that stays cites a requirement
that it would delete. The command corrects no citation.

| Citation | In the refusal | How to solve it |
|---|---|---|
| A relation field (`derives_from`, `depends_on`, `relates_to`, `replaced_by`, `superseded_by`) or any other frontmatter text | `cited by ID (depends_on)` | Name the requirement in force, or remove the ID. |
| The body of a requirement: the whole ID, with or without `#S<n>`, in code blocks too, or a link to its file | `cited by ID (body, line 42)` | Rewrite the sentence or the link. |
| A marker of any of the three keywords in the configured source and test directories, also where the folder does not count that verb | `markers in FILE:LINE` | Move the marker to the requirement in force, when the code or test really serves it, or remove it. |

Changing an `approved` requirement to remove a citation needs its owner. Every
requirement that stays is read, whatever its lifecycle: an `archived` one blocks,
and with `--scope` so does a retired one of another scope (purge that scope first,
or every scope). Citations between purged requirements, the generated
`derived_by`, `supersedes` and Links section, `external_id`, `external_url`, IDs
inside a web address and IDs in other files do not block; the last are listed.

**Refused**, with exit code 1 and nothing written, all problems printed together:

| Message | What to do |
|---|---|
| `cannot purge ID (now NEW): cited by ...` | Correct the citing requirement. `(now NEW)` is the requirement in force, `(no replacement)` when there is none. |
| `cannot purge ID (now NEW): markers in FILE:LINE, FILE:LINE` | Correct the markers. |
| `unknown scope: NAME; config.yml has: ...` | Use a listed scope, or one the message says requirements also have. |
| `ID is superseded, but superseded_by names no requirement: correct it first (okfreq validate).` | Repair `superseded_by` with the replacement the user confirms (`okfreq supersede`). |
| `supersession cycle A -> B -> A: correct it first.` | Ask which requirement is in force, then break the cycle. |
| `FILE already exists; choose another name.` | Give `--mapping` a new file. |
| `FILE leaves the project; it is not changed.` | A file to change or delete is a link that leaves the project. |

**The mapping file** is `<bundle>/mappings/purge-<date>-<n>.yml` (`--mapping FILE`
writes it to a new file instead, as JSON for a `.json` name). It has one entry per
purged requirement: old ID to the requirement in force at the end of the
`superseded_by` chain, or `null`. `replaced_by` is not followed: the preview and a
YAML comment name those IDs.

```yaml
SwRS-DEMO-CORE-003: SwRS-DEMO-CORE-007
SwRS-DEMO-CORE-004: SwRS-DEMO-CORE-007  # also replaced by SwRS-DEMO-CORE-008
SwRS-DEMO-CORE-005: null
```

**What is written:** the files of the purged requirements are removed (folders and
`index.md` files stay); in the requirements that stay, the purged IDs leave
`derived_by`, `supersedes` and the Links section, and nothing else changes;
`retired_ids` gains the IDs; `tiers/log.md` gains one entry, its history never
rewritten (its links to a purged file become `W2` warnings; leave them); and the
mapping file is created. No marker, source file or document is changed.

**Recovery.** A purge is all or nothing. If a write, a deletion or the trace check
fails, or it is interrupted with Ctrl-C, every file gets its former content back
and the message ends with `Nothing was changed.`: fix the reason and preview again.
If a file cannot be put back, the message lists `Restore FILE from COPY` (the copy
is kept): do exactly that, or restore from version control, and check that the
project is clean before anything else. A process killed from outside restores
nothing: run `okfreq purge --yes` again, which finishes the work. That second run
writes its own mapping file and log entry, and maps to `null` a chain whose
replacement is already deleted: keep the first mapping file, which holds the full
replacements. Version control is the other way back; the copies stay in an
`okfreq-purge-*` folder of the system's temporary folder.

There is no undo, no purge of one chosen requirement and no purge of a draft
(`okfreq retire` does that).

## Check traces after renumbering or merging

Run this check whenever requirements are merged or renumbered by hand: it shows
that each file and each marker is still there, under its new ID. It does not
change requirements or markers, and writing the mapping is your job. `okfreq move`
and `okfreq purge` need none of this: each writes its own mapping and runs this
check itself.

1. Before any change, save the trace: `okfreq trace . --json > before.json`.
   Read its `warnings`: a source or test folder that is missing from both traces
   is not compared, so fix it first.
2. Merge the requirements and rewrite their markers; new IDs come from
   `okfreq new`. This check does not allow an ID change by itself: an existing
   requirement keeps its ID, which only `okfreq move` changes, on request.
3. Save the trace again: `okfreq trace . --json > after.json`.
4. Write the mapping of old ID to new ID, then compare:

```bash
okfreq trace-compare before.json after.json --mapping mapping.yml
```

```yaml
SwRS-SHOP-CORE-004: SwRS-SHOP-PAY-001   # renumbered
SwRS-SHOP-CORE-005: SwRS-SHOP-PAY-001   # merged into the same requirement
SwRS-SHOP-CORE-007: null                # gone with no replacement, had no marker
```

The mapping is one flat mapping; a name ending in `.json` is read as JSON, any
other as YAML. An ID it does not name keeps its ID (`{}` compares traces that
should be the same). Entries apply all at once, so `A: B` with `B: A` swaps.
A new ID may already exist: its own evidence is added to what joins it. An old
ID may stay in the bundle once no marker names it. Refused: a key that is not a
text, a value that is neither a text nor `null` (quote a number), an empty ID, an
old ID written twice, and an old ID that `before.json` does not hold.

Compared for each requirement under its new ID: the set of files of the
implementation, test and acceptance markers, the number of markers of each of
the three, and the number of each `#S<n>` fragment of test and acceptance
markers. A requirement with no marker may not disappear or appear unmapped.

Exit code 0 prints `OK: ...` with the counts: nothing was lost or gained. Exit
code 2 is unusable input (one `Error:` line naming the file, nothing on standard
output). Exit code 1 lists the differences; fix the project or the mapping, save
`after.json` again and compare again:

| Line | What to do |
|---|---|
| `file lost`, `N markers before, fewer after` | A marker was dropped: put it back in that file, under the new ID. |
| `file added`, `N markers before, more after` | A marker was added or given the wrong ID: move it back. Add tests in a separate change. |
| `#S<n>: ... before, ... after` | Restore the scenario fragment. When a merge had to renumber scenarios on purpose, report each such line with its reason. |
| `not in the after file` | Create the new requirement, or correct the new ID in the mapping. |
| `disappeared` or `appeared, and the mapping does not name it` | Add the missing mapping entry only when that renaming is intended; otherwise undo the deletion or creation. |
| `mapped to null but had N markers` | That requirement had evidence: map it to the requirement that takes it over, or ask before dropping the evidence. |
| `but still has N markers` | Rewrite the markers that still name the old ID. |

Never edit a saved trace, and never write a mapping entry only to silence a
line. Traces compare links, not test results: run the tests too. Markers naming
an unknown ID (`missing_ids`) are not compared; read that list of `after.json`,
which must hold nothing new. A trace without `marker_counts` comes from an older
`okfreq`: check out the earlier commit and trace it again with this version.

## Navigation and authored change history

After substantive changes run `okfreq lint <bundle>`: it creates `tiers/index.md`,
configured tier indexes and all requirement/scope ancestor indexes. Each lists
immediate subdirectories and requirements with their IDs, titles and descriptions.
Only the block bounded by `<!-- okfreq:index:start -->` and
`<!-- okfreq:index:end -->` is generated; preserve authored prose and frontmatter
outside it. `<bundle>/index.md` is an optional authored overview.

Use `okfreq lint <bundle> --diff` to preview without writes and `--check` to
fail on stale indexes without writes. Structural validation runs before writing.
`okfreq index <bundle>` prints IDs, not generated Markdown. Do not confuse these
commands or claim lint is entirely read-only without a preview flag.

Append a dated entry to `<bundle>/tiers/log.md` for substantive requirement
changes. Record affected IDs/relative links, changes, rationale, decisions/open
questions and actual verification results, preserving prior entries. Each date
heading is exactly `## YYYY-MM-DD`, newest first, one per date; put a topic in a
`### Topic` sub-heading. `okfreq lint --check` fails on any other heading (`W5`,
`W18`). The canonical filename is singular `log.md`. Lint never generates log
content. Routine regeneration alone needs no invented history or approval.

## Backfill an existing feature and install the maintenance loop

Start with one bounded feature. Read its agreed documentation, implementation
and tests, then propose a draft stakeholder outcome and observable software
behaviors. Identify evidence and unresolved assumptions. Existing code is not
sufficient evidence of desired behavior: do not turn bugs or incidental design
choices into stakeholder requirements. Review the intended contract before
creating drafts. Preserve working code when only its documentation or links need
updating.

Create StRS/SwRS through the CLI, fill both bodies and add one configured marker
per requirement ID per source/test file. A file can address several requirements;
a requirement can refer to several files. Do not duplicate a marker for each
case in a test file. Run the real tests separately from link inspection.

Register the bundle's local guideline, config, schemas and affected requirement
reading path in the target project's AGENTS.md or equivalent instructions.
Require stable IDs/UUIDs, unchanged approval state unless explicitly decided,
real evidence, heading/title consistency and authored log entries for substantive
changes. Use the project's actual task runner and dependency environment.

Separate local generation from CI checks:

```bash
# Preview, then refresh intentionally after reviewing the diff.
okfreq update-coverage requirements --diff
okfreq lint requirements --diff --prose --check-links --project-root .
okfreq update-coverage requirements
okfreq lint requirements --prose --check-links --project-root .
# CI: check freshness and targets without rewriting files.
okfreq lint requirements --check --prose --check-links --project-root .
okfreq update-coverage requirements --check
```

Adapt the example bundle path. Run normal tests in the same preflight and keep
runtime dependencies locked. These checks do not require every feature to have
a requirement. A SwRS in force without its markers is the warning `W006`, which
fails these checks only with `missing_markers: error`; inspect trace/report gaps
and establish any stronger delivery policy explicitly. Prose warnings remain
advisory. Keep generated reports in explicit project dist/ paths and distinguish
linkage from test execution and human approval in the final report.
