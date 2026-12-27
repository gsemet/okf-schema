---
name: okfreq-gardening
description: 'Audit and improve an okfreq requirements bundle by finding missing traceability, stale requirements, broken hierarchy links, coverage gaps, and configuration drift while preserving authored content and generated-field ownership.'
metadata:
  keywords: [okfreq, requirements, traceability, gardening, audit, coverage, StRS, SwRS]
  url: https://github.com/gsemet/okf-schema
---

# okfreq gardening

<!-- @implements_req SwRS-OKFSCHEMA-OKFREQ-008 -->

This specialized workflow extends the foundational `okfreq` skill. Load the
`okfreq` skill first so the requirements goal, StRS-to-SwRS model,
project-guideline precedence, and traceability semantics remain in force
throughout gardening. Do not assume that installed skills share a directory.

Read the bundle's `guidelines/requirements.guidelines.md` during Phase 1, after
checking the project's own `AGENTS.md`, then any project guideline in the same
folder (by convention `project.guidelines.md`), which wins where it specializes
the shared text. `okfreq init` installs the shared file; if it is missing or
outdated, run `okfreq init <bundle> --force`, which replaces it with the
packaged text and never touches the project files.

Perform an explicit, evidence-based maintenance pass over an `okfreq` bundle.
The primary users are coding agents working on brownfield projects where source
code, tests, and requirements have drifted apart. The workflow discovers gaps,
proposes safe changes, and validates the result. It does not silently invent
requirements, evidence, IDs, UUIDs, lifecycle transitions, or coverage.

Invoke this skill only when the user asks to audit, garden, refresh, reconcile,
or maintain an `okfreq` requirements base. Do not run it proactively during an
unrelated implementation task.

## Non-negotiable boundaries

- Resolve the bundle root before anything else: it is the directory that owns
   `config.yml`. Prefer a top-level `requirements/`; otherwise resolve the agent
   configuration directory, using `.agents/` when it exists and `.github/` only
   as a fallback. Never prefer `.github/` over an existing `.agents/` directory,
   and do not create both locations for the same configuration.
- Treat the bundle as split. The bundle root owns `config.yml`, `guidelines/`,
   `mappings/` (old to new IDs, written by `okfreq move` and `okfreq purge`) and
   generated reports;
   `<bundle>/tiers/` owns `_schema/`, `index.md`,
   `log.md`, and the tier folders. Read `config.yml` and every file in
   `<bundle>/tiers/_schema/` before editing anything.
- Preserve requirement IDs, UUIDs, authored frontmatter, unknown properties,
  YAML comments, and Markdown bodies.
- Never hand-edit `derived_by`, `supersedes`, `implemented_in_files`, `tested_in_files`,
  `accepted_in_files`, `default_owner_email`, indexes or reports. Use explicit `okfreq` commands for generated data.
- Never claim implementation or test coverage without source evidence and
  markers. Markers are links, not proof that tests pass.
- Never change lifecycle or approval state as an incidental edit.
- Never renumber existing IDs by hand: an ID changes only with `okfreq move`, on
   the user's request. New IDs must be collision-safe and stable.
- Imported requirements remain read-only by default; change them only through an
  explicit migration or import operation.
- Preserve unrelated user work and inspect the worktree before writing.

For CLI syntax, configuration, skipped link checks and report destinations, read
the installed `okfreq` skill's `references/operations.md`; it is packaged and
requires no access to the tool's source repository or documentation site.

## Phase 1 — Discover project rules and scope

1. Resolve the bundle root. Prefer an explicit path; otherwise look for
   `requirements/`, then `<agent-config>/requirements/`, where `<agent-config>`
   is `.agents/` when it exists and `.github/` otherwise. Confirm the choice by
   the presence of `config.yml`. Stop if no unique bundle exists.
2. Read the nearest `AGENTS.md`, the bundle's own
   `guidelines/requirements.guidelines.md`, any other applicable guidelines,
   `config.yml`, and every schema in `tiers/_schema/`. If the bundle guideline
   is absent, use the `okfreq` skill's bundled reference guideline as the
   fallback; a project-local guideline always takes precedence.
3. Confirm the bundle resolves as expected before auditing content. Run
   `okfreq validate <bundle> --prose`; a traceback or a missing-schema error means the
   layout and the tool disagree, and that drift is the first finding to fix.
4. Read the project task runner and CI configuration to identify validation and
   test commands. Do not assume a universal runner.
5. Record configured tiers, parent relationships, ID policy, lifecycle values,
   owners and approval locks, marker keywords, generated-field ownership, and
   scope mappings.
6. Inspect `git status` so pre-existing changes are not attributed to gardening.

## Phase 2 — Establish a read-only baseline

Run the project-prescribed validation and test checks before changing files.
Then inspect requirements frontmatter before bodies and inventory:

- every requirement by ID, UUID, tier, scope, origin, and lifecycle;
- authored `derives_from`, `depends_on`, `superseded_by` and `relates_to` relationships;
- generated `derived_by`, `supersedes`, implementation, and test fields;
- verification methods and criteria;
- unknown producer metadata and preservation-sensitive comments;
- source and test files covered by each configured scope.

Use the following commands as appropriate:

```console
okfreq status .
okfreq validate . --prose
okfreq lint . --prose --check
okfreq index .
okfreq graph . --json
okfreq trace . --json
```

Keep schema errors, graph errors, marker errors, missing IDs, lifecycle counts,
and scan warnings as separate findings.

Read each `W006`: a requirement in force, not exempt, with no implementation marker or no
test marker. A marker is a link, not proof that a test passes or that the code is right.
When every requirement is reported, check the folders of the scopes first (key
`warnings` of `okfreq trace . --json`). When the bundle is too large to read with its code
and tests in one pass, plan the large-bundle audit (check 7 of the
[meaning audit](references/audit.md)) before any change.

Read the `W007` findings (wording rules of `config.yml`) with the other warnings and report
them by rule, with counts and example IDs. A campaign to reword requirements is the
project's decision, not part of an audit; never lower a level or remove a rule.

## Phase 3 — Repair structural and graph issues

1. Identify malformed frontmatter, missing required fields, invalid UUIDs, invalid
   tiers, invalid lifecycle values, and unknown hierarchy targets.
2. Detect orphaned upper-level requirements and requirements whose parent tier
   violates the configured hierarchy.
3. Use `okfreq graph` to inspect reverse derivation. Rebuild generated
   `derived_by` and `supersedes` only through `okfreq update-coverage` after
   previewing it. Every `superseded` requirement must name its replacements in
   `superseded_by`; report one that does not instead of guessing a replacement. A
   `superseded_by` that is a list is an error: the first replacement is the main one
   only when its author chose it; ask which one a reader following a link to the old
   requirement should land on.
4. Never repair an uncertain relationship by guessing. Report it as an open
   discrepancy and ask for a decision.
5. Preserve all authored and unknown metadata while making approved repairs.
6. Read `W005` (`scopes.NAME is described but no requirement has this scope`) as a
   discrepancy in `config.yml`, not as a failure: it never changes the exit code. When it
   adds `requirements use Payments: correct the letter case`, the key and the requirements
   spell the scope differently, and scope names are compared exactly: propose changing the
   key (or the `scope` of the requirements, if the owner agrees), never both. Otherwise ask
   whether the scope is unused (remove its description) or still lacks its requirements.
   Report a scope that has requirements but no `title` or `description` as a gap to write,
   not as an error: the scope stays valid and shows its identifier.
7. Read `W008` (`ID has a known_deviation, but its scope NAME follows no standard`) as a
   discrepancy: it never changes the exit code. Propose naming the standard in the
   `follows` of the scope, or removing the field when the scope follows none; when the
   message adds another letter case, propose one spelling. Ask which standard and version
   apply when the project does not say.
8. Look for a standard or a deviation written as plain text: a `description` that says which
   standard the scope follows, or a body or note that says where the behaviour differs from
   one. Propose moving the standard into `follows` (`name`, `version`, `url`) and the
   difference into `known_deviation`, so the reports show them. Never guess a deviation, and
   on an approved requirement only add the field, leaving its body and approval intact.

## Phase 4 — Audit source and test traceability

Run `okfreq trace . --json` and classify results:

- `implemented` — source files containing implementation markers;
- `tested` — test files containing test markers;
- `missing_ids` — markers that reference no known requirement;
- `duplicates` — always empty: the same ID may be marked several times in one
  file, and in several files; the key is kept for report compatibility;
- `non_leaf` — markers on an upper-level requirement, normally a warning;
- `warnings` — missing or otherwise incomplete scan locations;
- `marker_counts` — for every requirement, the number of markers of each verb, file
  and `#S<n>` fragment. Before merging requirements, save this trace:
  `okfreq trace-compare` checks afterwards that nothing was lost (`okfreq move`
  runs this check itself).

For each requirement, determine whether it has credible implementation and test
links. Distinguish these cases:

1. **Existing behavior, missing marker:** propose adding the correct marker near
   the relevant function, class, module, or test.
2. **New behavior with no requirement:** propose a new configured-tier
   requirement through `okfreq new`, link it with `derives_from`, and do not
   repurpose an existing ID.
3. **Requirement with no matching behavior:** report `req_not_in_code`; do not
   delete or silently deprecate it.
4. **Behavior delivered by shipped non-code content:** when a requirement is
   satisfied by packaged prompt, skill, or data files, add that location to the
   relevant scope in `config.yml` and place the marker in the file itself, using
   a comment form the format allows. Do not attribute it to unrelated code.
5. **Infrastructure or generated code:** record an explicit exemption rationale
   instead of forcing a misleading marker.

Ask for confirmation before modifying source, tests, authored requirement
content, or scope mappings. Add markers in comments appropriate for the language
and keep them close to the behavior they identify.

For each `W006`, find the code or the test that already does what the requirement says and
propose its marker; when there is none, report the gap. Never add a marker, a test or an
`annotation_exemption` to silence it. `missing_markers: error` in `config.yml` makes the
finding an error: that level is the project's choice, never changed during an audit.

Then run the [meaning audit](references/audit.md), read-only. It checks what markers and
links mean, not only that they exist: marker placement, tests against scenarios, parent
fit, StRS consistency, missing StRS, readability of StRS, and the method for large
bundles.

### Tier-specific authoring contract

When an approved gap requires `okfreq new`, preserve the distinct generated
formats instead of applying one generic requirement template:

- **StRS — stakeholder intent:** provide one stakeholder-observable `SHALL`
  statement as `--description` and the stakeholder's underlying outcome as
  `--user-need`. Use the frontmatter title as the first heading. Complete `Normative behavior`, `User Need`,
  and `Rationale and constraints`. Do not add SwRS scenarios, verification
  notes, or implementation markers to an StRS. Add a direct validation-test
  marker only for a real stakeholder test, as required by the configured mode.
  In mode `linked-swrs-and-acceptance-paths`, close an acceptance gap this way:
  declare `scenarios:` (`- id: S1` / `title: ...`) in the frontmatter only, from
  the `#### Path` headings of the body, with ids `S1`, `S2`, ... in order and never
  reused or renumbered, and leave the body untouched. On an approved StRS this is
  the only allowed edit: keep `approved_by` and `approved_at` unchanged unless the
  owner gives a new approval, and log it in `tiers/log.md` naming the owner's
  agreement. Then put the right `#S<n>` fragment on each existing marker of that
  requirement, and choose `@accepts_req` over `@tests_req` for the test closest to
  the final product (possibly costly, run in the main-branch pipeline); keep
  `@tests_req` on cheaper tests. A justified `acceptance_exemption` waiver, with a
  non-blank `acceptance_exemption_reason`, is only for a StRS no automated test can
  accept, never because a test is slow or expensive, and needs the owner's
  agreement. Never invent a test, a marker or a waiver to silence `W003` or `W004`.
- **SwRS — software behavior:** provide one observable, bounded `SHALL`
  response as `--description` and at least one valid StRS parent with
  `--derives-from`. Complete nominal and boundary/failure GIVEN-WHEN-THEN
  scenarios plus objective verification notes. Do not add a `User Need` or
  stakeholder-constraints section to an SwRS.

Treat every angle-bracket item emitted by the scaffold as an explicit authoring
gap. Replace it with evidence-based content or leave it visible and report the
requirement as incomplete; never delete a placeholder merely to silence prose
validation. Use the generated frontmatter as-is: `user_need` belongs to StRS,
while annotation exemption intent belongs to SwRS.

## Phase 5 — Update generated coverage safely

After markers are reviewed, preview generated updates:

```console
okfreq update-coverage . --check
okfreq update-coverage . --diff
okfreq update-coverage .
```

The command may update only fields owned by `okfreq`: reverse derivation and
coverage fields. Verify that bodies, comments, quotes, IDs, UUIDs, unknown
properties, authored derivations, dependencies, and verification criteria are
unchanged. If a generated update would overwrite external ownership, stop and
report the conflict.

After reviewed requirement changes, run `okfreq lint <bundle> --diff`, then
`okfreq lint <bundle>` to refresh tier/scope navigation. Keep authored text
outside generated blocks. Append a dated summary to `<bundle>/tiers/log.md`
with affected IDs, rationale, decisions and real validation evidence; never
regenerate the log or invent entries for a no-op pass.

## Phase 6 — Lifecycle and verification audit

Treat `draft`, `proposed`, `approved`, `deprecated`, and `superseded` as distinct.
An approved requirement needs configured verification information and successful
structural validation; a marker alone is insufficient. It also records its
owner's agreement (`approved_by`, `approved_at`) on a tier and scope whose
`approval_lock` is true; report a gap, never fill these fields yourself during an
audit. Implemented drafts are reported as candidates for `proposed`; the change
itself follows the user's decision. Lifecycle changes are
explicit and confirmed:

```console
okfreq archive REQUIREMENT-ID --yes
okfreq supersede OLD-ID REPLACEMENT-ID [REPLACEMENT-ID...] --yes
okfreq purge            # preview only; --yes deletes, on the user's request
```

Archive never deletes. Supersession requires at least one real replacement
target; the first is written to `superseded_by` (one path) and the others to the
`replaced_by` list. A draft
that was never published may be discarded with `okfreq retire ID --yes`, which
records the ID in `retired_ids` so the number is never reused; do not delete
requirement files by hand. Superseded and deprecated requirements stay until
`okfreq purge` deletes them, which only the user decides: report how many there
are, and follow "Purge retired requirements" in the `okfreq` skill's
`references/operations.md` when asked. Do not
mutate lifecycle state merely because prose, coverage, or indexes changed.

## Phase 6b — Simplify and restructure

Measure whether the bundle has grown too fine or repetitive for the local
guideline's granularity rule: several SwRS that are scenarios of one behaviour,
the same rule repeated per feature, near-duplicates across scopes, or SwRS that
describe internals rather than observable behaviour. Report the counts with
example IDs and a proposed mapping from old to new requirements.

Restructuring (merging, superseding or archiving requirements) changes the
contract: do it only after the user approves the proposed mapping. Without
approval, report the proposal and stop this phase. A requirement in the wrong
scope is moved with `okfreq move` once the user has approved the mapping: preview,
then `--yes`, following "Move a requirement" in the `okfreq` skill's
`references/operations.md`. Never delete a published
requirement as part of restructuring; supersede or archive it. Deleting the
retired ones with `okfreq purge` is a later, separate step that the user asks
for. Use `okfreq retire` only for drafts that were never published.

## Phase 7 — Reports and final validation

Generate separate metrics rather than a composite score:

Write generated reports to the project's `dist/` directory, never into the
requirements bundle or `tiers/`:

```console
okfreq generate-report <bundle> --output-json <project>/dist/requirements-report.json \
  --output-summary-md <project>/dist/requirements-report.md
```

To hand the report to people who read pages, add `--html-single <project>/dist/requirements-report.html`
(one self-contained page, white like the site) or `--html-site <project>/dist/requirements-site` (a site whose
home page is `index.html`), or `--html-chunks <project>/dist/requirements-chunks` (page bodies and a
`manifest.json` for another site to embed; the `okfreq` skill explains it). An existing site folder is overwritten file by file and never
emptied; empty it first for a clean site.

Report at least:

- schema and structural health;
- hierarchy and graph errors;
- implementation marker coverage;
- test marker coverage;
- missing, duplicate, and non-leaf references;
- lifecycle counts;
- unresolved discrepancies and exemptions.

Run the project-prescribed preflight after all approved changes. At minimum,
run `okfreq validate --prose`, `okfreq lint --prose`, and the normal project
tests. Prose findings remain advisory, but unresolved scaffold placeholders must
be reported as authoring gaps.

## Final report

Return a concise summary containing:

1. baseline errors and warnings;
2. requirements inspected and discrepancies by category, the findings of the seven checks
   of the meaning audit included, each category on its own;
3. markers added or proposed in source and tests;
4. generated fields updated and preview commands used;
5. lifecycle changes explicitly confirmed;
6. files changed and files intentionally preserved;
7. validation and test commands with results; and
8. unresolved questions requiring human decisions.

Do not claim that traceability is complete when evidence is missing or tests did
not run successfully.
