---
name: okfreq-requirements
description: 'Shared, project-independent guidance for maintaining okfreq requirement bundles.'
---

# Requirements guidelines

<!-- @implements_req SwRS-OKFSCHEMA-OKFREQ-002 -->

Use this guide for an okfreq requirements bundle. Resolve project-specific paths,
scopes, identifiers, commands and constraints from the project's governing
instructions, configuration and schemas, not from another project's examples.

## Bundle layout

The bundle root owns `config.yml`, this `guidelines/` folder and an optional
human-authored `index.md` overview. `tiers/` owns `_schema/`, `index.md`,
`log.md` and the configured tier folders, such as `strs/` and `swrs/`.
Requirement documents live only under `tiers/`.

## Before editing

- Read the nearest `AGENTS.md`, constitution and registered requirements rules.
  Follow the project's authority order; this shared guide does not override it.
- Read every other guideline in this `guidelines/` folder (by convention
  `project.guidelines.md`). Project guidelines specialize this shared text and
  win where they differ. Never edit this file for project rules:
  `okfreq init <bundle> --force` replaces it with the packaged text. Put them in
  a separate file of the folder, which initialization never touches.
- Read the bundle's `config.yml` and every schema under `tiers/_schema/`.
- Derive tiers, folders, ID prefixes, scopes, lifecycle values, owners and
  approval locks, marker syntax,
  evidence directories and coverage policy from that configuration. Do not
  hard-code another project's names, paths, counts or commands.
- Use `okfreq` for creation, validation, indexing, traceability, and lifecycle changes.
- Use the project's configured environment and task runner; `okfreq` in this
  guide stands for the prescribed invocation, including its environment wrapper.
- Read `okfreq --help` for the authoritative command options.
- When backfilling an existing feature, specify what the code does today (see
  "Anchored to the code"), from the source, the tests and the documentation.
- Follow the governing project's policy for known defects. Describe verified
  behavior accurately, record discrepancies explicitly, and use a `Known issues`
  section when required. Never present a planned fix as already implemented.
- Missing evidence is a coverage gap. Do not repair it by inventing markers,
  approvals, external ownership, exemptions or successful test results.

## Anchored to the code

- Requirements state what the software does today, never the desired state.
- A behaviour that looks wrong is still specified as it behaves, with a line
  "Known issue: …" in the SwRS. The fix changes the code, the test and the SwRS
  in the same change.
- The anchor is the marker pair: `@implements_req` at the code that produces the
  behaviour, `@tests_req` at the test that checks it. When marked code or tests
  move, the markers move in the same change.
- A requirement never names a backlog item or ticket; the ticket names the
  requirement.

## Granularity

- One SwRS is one observable behaviour, with all its scenarios: the nominal
  case, each refusal and each boundary. Do not split them into several SwRS.
- A rule shared by many features (a refusal, a validation, a limit) is written
  once and cited by `depends_on`; it is not repeated per feature.
- Settings, commands and buttons are scenarios of the behaviour they drive, not
  SwRS of their own, unless the project guideline says otherwise.
- An StRS is a user use case; a scope usually has 3 to 8.
- A project may set a finer or coarser rule in its own guideline section.

## Scopes

- A scope is a capability of the product, named as its users would name it. It
  is not a test group or suite, nor a process.
- Tests and scopes can be organised differently: `test_dirs` links them, and a
  new test group does not call for a new scope.
- A project that keeps requirements about its own release or tooling puts them
  in a scope marked `apart: true`, never in a product scope.

## Form of a requirement

These rules guide the requirements written or edited from now on. An older
requirement stays valid and is not rewritten only for its form. A project
guideline may specialise each rule (names of subjects, limits, extra sections).

| Part | StRS | SwRS |
|---|---|---|
| Title (`title`, repeated as the first heading) | Present tense, says what someone obtains: "A reader exports the selected rows" | Present tense, says what the software does: "The export writes the selected rows as CSV" |
| Statement (`description`, which `okfreq new` also writes under `### Normative behavior`) | One EARS sentence about an outcome the stakeholder observes | One EARS sentence about one observable response of the software |
| User need (`user_need` and `## User Need`) | The need behind the statement, in the stakeholder's words, without a solution | None |
| Rationale | `### Rationale and constraints` | No section of its own: see below |

- **Title:** short, not an imperative ("Export the rows"), no final period.
- **Statement:** one sentence in an EARS form (always true, `When`, `While`,
  `Where`, or `If … then`), with exactly one `SHALL` and one named subject. Use
  the same name for the same subject everywhere. Example: "When a reader
  requests an export, the service SHALL write the selected rows as UTF-8 CSV."
- **Several SHALLs:** refusals and boundaries of the same behaviour are
  scenarios of the SwRS. A second, unrelated behaviour is another requirement
  (see "Granularity").
- **Implementation detail:** no function, class, file or internal message name
  and no internal value in the title or the statement. Such a detail goes in
  the scenarios when it is observable, otherwise in the verification notes. It
  stays when it is the requirement itself, for example a public command name, an
  output format or a limit the user relies on.
- **Rationale of a SwRS:** its reason is the user need and the rationale of the
  StRS it derives from. Why a behaviour was chosen or changed goes in the
  `tiers/log.md` entry that names the SwRS. Do not add a rationale section to a
  SwRS.

`okfreq` can check these rules. The `wording` block of `config.yml` states one
level per rule (`off`, `warning` or `error`), and a finding names the
requirement and the rule.

- A finding is a reason to read the text again, not to reword it blindly: the
  checks read the form of a text, not its meaning. A text with no finding can
  still be a poor requirement.
- A detail that is the requirement itself stays, whatever the
  `implementation_detail` rule says about it.

## Standards the product relies on

- When a library or platform implements a published standard for the product,
  presume that it conforms. Do not restate the standard as requirements.
- Name the standard, and its version, in the `follows` of the scope that relies
  on it (`scopes.<scope>.follows` in `config.yml`), not in its `description`:
  `name`, and optionally `version`, between quotes, and `url`.
- Specify only what the product adds to the standard and where it deviates from
  it.
- List the known deviations. Each is written in the `known_deviation` field of
  the requirement that describes the behaviour, in one or two sentences that
  name the section or example concerned, and what the product does instead; it
  need not repeat the standard or its version. The body states what the product
  actually does. A deviation that is a defect also follows the "Known issue"
  rule of "Anchored to the code".
- Link examples of the standard as evidence: a test that runs an example of the
  standard carries the `@tests_req` marker of the requirement that specifies the
  addition or the deviation.
- An example that only shows plain conformance has no requirement to mark. The
  project guideline links the test that runs the examples of the standard.

## Identities

- Never reuse or hand-allocate an ID; create with `okfreq new`.
- Never change an ID by hand, nor rename a requirement file. `okfreq move` is the
  only way, when the user asks for a requirement to change scope: preview first
  (`okfreq move <ID> --scope <scope>`, or `--from <file>` for many), then `--yes`,
  then `okfreq update-coverage` and `okfreq lint`. Correct the citations it lists
  as not changed, and commit its mapping file (`mappings/` at the bundle root)
  with the move. The old ID is retired.
- `okfreq new` numbers a requirement one above the highest number ever used in
  its level prefix and scope, counting the IDs in `retired_ids` of `config.yml`.
  A number freed by deleting a file is therefore not handed out again, and
  `okfreq validate` rejects a requirement whose ID is listed as retired.
- Retire published requirements with `okfreq archive` or `okfreq supersede`,
  never by deleting the file by hand. A retired requirement stays in the bundle
  until `okfreq purge` removes it.
- `okfreq purge` deletes the superseded and deprecated requirements in bulk, and
  is the only way to delete a published one; `archived` ones are not purged. Run
  it only on the user's request: preview first (`okfreq purge`, or with
  `--scope <scope>`), correct what blocks (a current requirement or a marker that
  cites one), then `--yes`, then `okfreq update-coverage` and `okfreq lint`. It
  records the IDs in `retired_ids` and writes each old ID and its replacement to a
  mapping file in `mappings/`: commit that file with the purge.
- Discard a draft that was never published (for example one merged into another
  requirement) with `okfreq retire <ID> --yes`, not with `rm` or `git rm`. It
  deletes the file, records the ID in `retired_ids` and appends an entry to
  `tiers/log.md`. It refuses a requirement that is not a draft or that another
  requirement (`derives_from`, `depends_on`, `relates_to`, `superseded_by`, `replaced_by`) or a
  marker still references: fix those first. Then run `okfreq update-coverage` and `okfreq lint`.
- Deleting a requirement file by hand skips the record: the number stays free
  if it was the highest one. Never delete a requirement file other than
  with `okfreq retire`, `okfreq move` or `okfreq purge`.

## While editing

- Use the frontmatter `title` verbatim as the first Markdown heading (`## Title`).
  Keep the heading synchronized when renaming a requirement; EARS describes
  the statement format, not the document title.
  The form of each is in "Form of a requirement".

- Store stakeholder requirements under `tiers/strs/<scope>/` and software
  requirements under `tiers/swrs/<scope>/`.
- Use the filename and ID convention established by the bundle.
- Choose the scope of a new requirement from the `description` the scope has in
  `config.yml` (`okfreq scope .` prints it). When no scope fits, ask for a
  decision instead of inventing one, and give a scope you add a `title` and a
  `description`.
  What a scope is: see "Scopes".
- Create requirements through `okfreq new`, never by allocating IDs or writing
  frontmatter manually. Preserve IDs, UUIDs, authored fields, unknown metadata,
  comments and bodies.
- Author parent relationships with `derives_from`. Retire a published requirement
  with `okfreq supersede OLD NEW [NEW...] --yes`, which writes the authored
  `superseded_by` path (one path, `/` is the bundle's `tiers/`, to the first
  `NEW`, the main replacement; required on every `superseded` requirement and
  only there) and the other replacements in `replaced_by` (a list of requirement
  IDs, in the order given, only beside `superseded_by`), with `status:
  deprecated`. Put the main replacement first. Link requirements that are merely
  connected with `relates_to`.
  Never hand-edit generated `derived_by`, `supersedes`, `implemented_in_files`,
  `tested_in_files`, `accepted_in_files`, `default_owner_email`, `status` or
  `verified` fields, nor the
  Links section between `<!-- okf:links:start -->` and `<!-- okf:links:end -->`.
- For leaf software requirements, add `@implements_req <ID>` markers near the
  implementation and `@tests_req <ID>` markers near corresponding tests. Do not
  use source markers on stakeholder or other non-leaf levels. A real direct
  stakeholder validation test may carry an StRS test marker when the configured
  coverage mode requires it, and a real acceptance test may carry an
  `@accepts_req <StRS-ID>#S<n>` marker in mode `linked-swrs-and-acceptance-paths`.
- A behavior fix changes the code, tests and SwRS together. Preserve the identity
  when refining the same contract; use lifecycle operations when replacing it.
- Define a cross-cutting rule once. Requirements that rely on it reference its
  ID through configured dependency fields instead of copying its scenarios.
- Use the project's shared vocabulary. Keep issue/backlog references outside
  normative statements so an issue's lifecycle cannot change their meaning.

## Lifecycle and approval

- The lifecycle is the `req_lifecycle` field (`lifecycle.field` in `config.yml`).
  OKF consumers read the generated `status` instead (`draft`, `stable` or
  `deprecated`), mapped by the `x-okf-status-projection` annotation of the base
  schema. Never write `status` yourself: change the lifecycle, then run
  `okfreq update-coverage`.
- `draft`: a proposal, not implemented yet. Requirements delivered with their
  code start `proposed` (`okfreq new ... --lifecycle proposed`); a draft on the
  default branch is a gap to report.
- `proposed`: implemented, in force, not frozen. Change it with the code through
  the usual plan and review.
- `approved`: frozen by its owner. Never approve a requirement, change its
  meaning, deprecate it or supersede it on your own decision. Editorial fixes that
  keep the meaning are allowed, and so is an edit that only adds `scenarios:` to
  the frontmatter, or only adds `known_deviation`, and leaves the body intact:
  keep `approved_by` and `approved_at` unchanged, unless the owner gives a new
  approval, and log it in `tiers/log.md` naming the owner's agreement. Changing
  or removing a deviation already written is not covered.
- `okfreq move` changes the number of a requirement, not its text: an approved one
  keeps `approved_by` and `approved_at`, and so does an approved requirement that
  only cites it. When the move gives an approved requirement another owner, the
  preview and the log name the former and the new one: tell the user.
- The owner of a requirement is its `owner_email`, else its generated
  `default_owner_email` (from `config.yml`: scope and tier, then scope, then
  tier). Whether a tier may be approved is its `approval_lock`, which a scope can
  override per tier. Never edit owners or locks without the owner's request.
- When the task asks you to change an approved requirement, the owner usually
  agreed during planning, out of your sight: proceed as if they agreed. Set
  `approved_by` to the owner's email and `approved_at` to the current date and
  time with its UTC offset (ISO 8601, for example `2026-10-28T09:00:00+01:00`), list the
  approved requirements you touched in the pull or merge request, and request the
  owner's review of those files. If nothing in the task asks for the change,
  restore the previous content and report the conflict.
- `okfreq update-coverage` turns the approval into the generated OKF `verified`
  event (`by: human:<owner email>`, `at: <approved_at>`), so OKF consumers read the
  requirement as human-reviewed.
- `okfreq validate` fails on an `approved` requirement without `approved_by` and
  `approved_at`, or whose tier and scope are not lockable. Follow its message;
  never silence it by downgrading the lifecycle without the owner's agreement.

## Traceability markers

- Use the configured marker prefixes near actual evidence. With the defaults,
  put `@implements_req <ID>` near the implementation and `@tests_req <ID>` near
  each test that checks the behavior.
- The same requirement ID may appear more than once in a file, for example
  when several tests verify different scenarios of the same requirement.
  Keep a marker beside each relevant test or implementation point. Do not
  remove these links or consolidate them at the first test merely to make
  the ID unique per file. Repeating an identical marker at the same evidence
  point adds no useful information.
- `okfreq` accepts repeated markers silently and lists the file once in the
  generated coverage. That file-level list neither enumerates tests nor
  proves that each marked test ran successfully.
- Markers must start a line after optional indentation and a supported comment
  opener (`//`, `#`, `/*`, `*` or `<!--`). A marker after executable code on
  the same line is not recognized. In JSDoc, use a separate ` * ` line rather
  than the `/**` opening line.
- A requirement can declare its main paths (StRS) or transition scenarios (SwRS)
  in the frontmatter as `scenarios: [{id: S1, title: ...}]`. A test marker names
  one with a `#S<n>` fragment glued to the ID (`@tests_req SwRS-X#S1`,
  `@accepts_req StRS-X#S1`); only `S<n>` is a fragment. In mode
  `linked-swrs-and-acceptance-paths`, once a requirement declares `scenarios:`,
  every `@tests_req` or `@accepts_req` on it must carry a declared fragment, or it
  is an error and does not count. Never guess a fragment; name the scenario the
  test really exercises.
- Two verbs feed two independent counters: `@tests_req` (tested) and
  `@accepts_req` (accepted, StRS paths only). Put `@accepts_req` on the test
  closest to the final product, which may be costly and run in a main-branch
  pipeline, and `@tests_req` on cheaper tests that run on every pull or merge
  request. Markers are links, not proof that a test ran.
- A StRS that no automated test can accept may carry a justified
  `acceptance_exemption: true` with an `acceptance_exemption_reason`. It is not
  acceptance evidence, it is distinct from a SwRS `annotation_exemption`, and slow
  or expensive tests are no reason. It needs the owner's agreement.
- Implementation markers belong to configured `source_dirs`; test markers
  belong to configured `test_dirs`. When code or tests move, move their markers
  with them. Keep markers outside generated HTML/CSS strings.
- `okfreq validate` and `okfreq lint` report `W006` for a SwRS in force (not
  `draft`, `deprecated` or `superseded`) and not exempt that lacks an
  implementation or a test marker; `missing_markers: error` in `config.yml` makes
  it an error. Put the marker beside the code or the test that already does this,
  or report the gap; never add a marker or an exemption only to silence it.
- For declarative behavior that cannot carry a marker, use configured exemption
  fields only with an explicit, justified decision. Companion marker files,
  when permitted by project policy, identify their owning file and remain
  synchronized with its existence and behavior.

## Generated navigation metadata

`okfreq init` adds `x-okf-link` annotations to the generated schemas. They
declare requirement filename-stem links and project-relative source/test links,
including advisory `id_marker`, marker prefixes, tooltip/preview field hints,
and source/test line-number hints. These annotations guide editors and other
consumers; they do not execute tests or prove coverage. Existing schemas are
preserved and are not migrated by `okfreq init`.

## Native OKF bundle

The `tiers/` folder is a plain OKF 0.3 bundle (`okf_version: "0.3"`; a bundle that
declares 0.2 or 0.1 is still read): a consumer that knows only OKF
reads lifecycle, trust and relations from fields okfreq generates as the schemas
declare.

- A relation field whose `x-okf-link` carries a `link-projection` label (for
  example `link-projection: Derives from`) becomes a group of Markdown links in the
  generated `### Links` section at the end of the body. Removing the label removes
  the group; renaming it renames the group. Links that leave the bundle
  (`project-relative`) cannot be projected.
- `okfreq validate` also runs the base OKF checks on `tiers/` and reports a
  `status` that disagrees with the lifecycle and a malformed projection annotation.
  A link on disk that leaves `tiers/` (a symbolic link or a junction to the
  outside) is refused with exit code 2 by every `okfreq` command that loads the
  requirements, which then reads nothing behind it; any other error of
  `okfreq validate` gives 1.
- A Markdown file under `tiers/` with no frontmatter or no `id` is an error, so a
  requirement that loses its frontmatter does not silently drop out of coverage.
  Put an annex (a README, a diagram note) outside `tiers/`, for example at the
  bundle root, and never inside it.
- `okfreq lint --check` and `okfreq update-coverage --check` fail on a stale Links
  section, `status` or `verified`.

## Tier-specific authoring formats

- For an StRS, pass a stakeholder-observable `SHALL` statement as
  `--description` and the underlying outcome as `--user-need`. Complete the
  generated normative behavior, user need, and rationale/constraints sections.
  Do not add SwRS scenarios or verification notes. In mode
  `linked-swrs-and-acceptance-paths`, also write a `### Main paths` section with
  one `#### Path S<n>: <title>` heading per stakeholder-observable path (a short
  numbered list of steps up to the observable outcome), and declare each in the
  frontmatter `scenarios:` with the same id and title (`S1`, `S2`, ... in order).
  An id is never reused and is not renumbered when a path is reordered or removed:
  tests cite it.
- For an SwRS, pass one observable, bounded `SHALL` response as `--description`
  and at least one valid StRS ID with `--derives-from`. Complete the generated
  GIVEN-WHEN-THEN scenarios, adding one per refusal or boundary of the same
  behaviour, and the objective verification notes. Do not add an StRS user-need
  or stakeholder-constraints section. In mode `linked-swrs-and-acceptance-paths`,
  number the scenarios (`### Scenario S1: <title>`) and declare them in
  `scenarios:` the same way.
- A scenario heading may state its kind:
  `### Scenario S<n> (<kind>): <title>`, or `### Scenario (<kind>): <title>` in a
  mode that does not number scenarios. The kinds are `nominal` (the expected
  behaviour on valid input), `boundary` (a limit or an edge of the accepted
  input), `refusal` (a request the software turns down) and `failure` (something
  goes wrong while the software acts). A kind is needed only where the project
  turns the `scenario_kind` rule on. The title in `scenarios:` has no kind.
- Cover nominal behavior and relevant refusal, failure or boundary cases.
  Group equivalent inputs and outcomes in a scenario table. Split unrelated
  behaviors rather than growing an unbounded scenario list in one SwRS.
- Settings, commands, buttons and protocol shapes belong to the bounded
  behavior they implement. State accepted values, defaults, malformed input
  and stale-request handling where applicable; avoid duplicate requirements
  for equivalent entry points.
- Replace every angle-bracket placeholder before review. A remaining placeholder
  is an explicit gap, not content to delete or silently reinterpret.
- For the title, statement, user need and rationale of each tier, see "Form of a
  requirement".

## After editing

- Run `okfreq validate --prose`, then `okfreq lint --prose` so unfinished
  scaffold placeholders remain visible as advisory findings.
- Refresh owned fields with `okfreq update-coverage <bundle>`. When the project
  root is known, add `--check-links --project-root <project>` to validation and
  lint. Inspect trace, graph, status and reports as appropriate.
- Preview generated updates with the command's `--check` or `--diff` options
  before applying them.
- Write generated reports to the project's designated output directory with
  `--output-json` and `--output-summary-md`, never into `tiers/`. Use a
  project-relative `dist/` directory when no output policy is defined. For a
  report people read in a browser, add `--html-single FILE` (one page) or
  `--html-site DIR` (a site) or `--html-chunks DIR` (page bodies and a manifest for another
  site to embed); an existing site or chunks folder is overwritten, not emptied.
- Missing or malformed requirement frontmatter and missing IDs fail explicitly;
  repair the document instead of dropping it from the reported inventory.
- Treat `draft`, `proposed`, and `approved` as distinct lifecycle states (see
  "Lifecycle and approval").
- Run the project's own test suite; a marker is a link, not proof that a test passes.
- Run the complete project quality gate. Do not claim complete traceability
  when non-exempt leaf requirements lack source or test links, markers reference
  unknown IDs, or validation/tests fail. Report unexecuted checks and failures.
- A behavior change updates affected requirements, tests, human documentation,
  release notes, standalone agent guidance and examples in the same change.
  Preserve unrelated working-tree edits and review generated diffs.
- Initialization preserves existing project files; it must not silently replace
  project policies with new defaults. The one exception is this file, which
  `okfreq init --force` replaces so that it can be refreshed.

## Navigation and change history

- Run `okfreq lint <bundle>` after adding, moving, removing or changing a
  requirement. It generates `tiers/index.md`, configured tier indexes and
  indexes in every directory containing requirements or their descendants,
  including scope folders such as `tiers/swrs/core/index.md`.
- Only content between `<!-- okfreq:index:start -->` and
  `<!-- okfreq:index:end -->` is generated. Do not hand-edit that block.
  Frontmatter, introductions and authored text outside it are preserved.
  The optional `<bundle>/index.md` overview is authored and is not generated.
- Preview with `okfreq lint <bundle> --diff`; use `--check` for read-only CI
  verification. Check mode fails when navigation is absent or stale. Structural
  validation must pass before lint writes any indexes.
- Agents append a dated entry to `<bundle>/tiers/log.md` after substantive
  requirement changes: record affected IDs or relative links, what changed,
  why it changed, decisions or open questions and actual verification results.
  Each date heading is exactly `## YYYY-MM-DD`, newest first, one per date: append
  to an existing date section, and put a topic in a `### Topic` sub-heading, never
  in the date heading. `okfreq lint --check` fails on any other heading.
- The canonical filename is `log.md`, not `logs.md`. It is authored history:
  lint must never regenerate or overwrite it. Do not add a history entry solely
  because identical generated artifacts were refreshed, or invent approvals or
  test results. Preserve previous entries.
