---
name: okfreq
description: 'Understand, set up, author, implement, and maintain an okfreq requirements base that connects stakeholder intent to observable software behavior, source code, tests, and traceability reports, including embedding the report pages in another site. Use when the user mentions okfreq, living requirements, StRS or SwRS authoring, requirement derivation, implementation or test markers, requirement coverage, requirements lifecycle, or embedding or restyling the report in a site; route explicit brownfield audits to okfreq-gardening.'
metadata:
  keywords: [okfreq, requirements, living-requirements, traceability, StRS, SwRS, implementation-markers, test-markers, coverage]
  url: https://github.com/gsemet/okf-schema
---

# okfreq

<!-- @implements_req SwRS-OKFSCHEMA-OKFREQ-008 -->

Use `okfreq` to maintain a living requirements specification beside the code.
Its goal is to keep stakeholder intent connected to observable software
behavior, implementation, tests, and reviewable gap reports as the project
changes. Teach that model, identify the user's intent, then use the smallest
appropriate workflow.

This skill explains the **requirements and traceability lifecycle**. Use the
`okf-schema` skill for generic OKF conformance, schemas, frontmatter mechanics,
or implementation details of the underlying tool.

## Progressive references

Keep this entrypoint as the first read. The packaged operations reference is
self-contained: agents need the installed CLI and target project, not this
package's source code or documentation website. The requirements guideline is
not shipped with this skill: `okfreq init` installs it into the bundle as
`<bundle>/guidelines/requirements.guidelines.md`, and that file is the single
guideline to follow.

| Need | Read |
|---|---|
| Commands, backfilling existing features, harness setup, reports, or troubleshooting | [Standalone operations](references/operations.md) |
| Put the HTML report inside another site, restyle it, or check such a site (`--html-chunks`, the manifest, class names, the default neutral look, colour settings, format numbers) | [Embed the report](references/embedding.md) |

## Installation

Install or upgrade the Python CLI tool with `uv`. It requires Python 3.12 or later:

```bash
uv tool install okf-schema
uv tool upgrade okf-schema
```

This tool installation exposes the `okf-schema`, `okfkb`, and `okfreq` console
commands. It is separate from installing agent skill folders: use
`okfreq install-skills` to copy the packaged `okfreq` skill family into an
agent's skills directory.

## Start with project rules

1. Locate the requirements bundle. Prefer an explicit path, then a top-level
   `requirements/`, then `.agents/requirements/`, and finally
   `.github/requirements/`. The bundle root is the directory that owns
   `config.yml`; its requirement documents and schemas normally live in
   `tiers/`.
2. Read the nearest `AGENTS.md` and any requirements guideline it registers.
3. Read `<bundle>/guidelines/requirements.guidelines.md`, installed by
   `okfreq init`, then any other guideline file in that folder (by convention
   `project.guidelines.md`). The project files carry local paths, scopes,
   commands, and review rules and win where they specialize the shared text.
   Resolve project-specific paths, scopes, and quality commands from
   `config.yml`, `AGENTS.md`, and the project itself rather than assuming that
   example names apply universally.
4. Never put project rules in `requirements.guidelines.md`:
   `okfreq init <bundle> --force` replaces it with the packaged text, which is
   how a missing or outdated copy is installed or refreshed. It leaves every
   other file of `guidelines/` untouched.
5. Before changing requirements, read `config.yml` and every schema under
   `tiers/_schema/`. Local configuration and schemas define the actual tiers,
   hierarchy, IDs, lifecycle values, owners, approval locks, markers, scopes, and
   allowed fields.

## The goal of okfreq

`okfreq` demonstrates an agent-friendly way to keep production-level,
structured living requirements that stay aligned with code and tests and expose
traceability gaps. It does not pretend that generated files are the ultimate
source of stakeholder truth.

Treat the requirements base as a maintained, reviewable representation of what
the implemented system is expected to do. Compare it with the original intent,
then explicitly accept or adapt it as implementation teaches the team more.
Requirements may evolve; silent drift must not.

A useful requirement states one agreed behavior or constraint precisely enough
that a developer can implement it and a tester can decide whether it is
satisfied. It is not an issue title, design choice, code comment, or task.

## Core model

- **StRS captures stakeholder intent.** It states a stakeholder-observable goal
  or use case and preserves the underlying user need without prescribing the
  implementation.
- **SwRS captures observable software behavior.** It refines one or more StRS
  requirements into bounded behavior that code can implement and tests can
  observe.
- **Authored derivation points upward.** Author `derives_from`; let `okfreq`
  compute reverse `derived_by` links. Likewise author `superseded_by` (through
  `okfreq supersede OLD NEW...`: the first NEW is the main replacement, written as one
  `superseded_by` path; the others are `replaced_by` IDs) and let `okfreq` compute
  `supersedes`; use
  `relates_to` for lateral links with no derivation or replacement meaning.
- **Leaf requirements connect to evidence.** Place `@implements_req <ID>` near
   the relevant production behavior and `@tests_req <ID>` near each relevant
   test. The same ID may repeat at distinct evidence points in one file.
   StRS never receives implementation markers; in the stricter
   `linked-swrs-and-validation-test` mode, a direct `@tests_req <StRS-ID>` marker
   defines a stakeholder validation test. In mode
   `linked-swrs-and-acceptance-paths`, a requirement declares its main paths
   (StRS) or transition scenarios (SwRS) in a frontmatter `scenarios:` list of
   `{id: S<n>, title}`, tests name one with a `#S<n>` fragment glued to the ID
   (`@tests_req SwRS-X#S1`), and `@accepts_req StRS-X#S1` marks the acceptance
   test of a StRS path. Two independent counters result: tested and accepted.
   Put `@accepts_req` on the test closest to the final product, which may be
   costly and run in a main-branch pipeline, and `@tests_req` on cheaper tests
   run on every pull or merge request. A marker with no fragment on a requirement
   that declares `scenarios:` is an error and does not count.
- **Markers are links, not proof.** A test marker says where verification lives,
  not whether the test ran or passed. Run the project's real test suite.
- **Coverage and reports are generated views.** Keep implementation coverage,
  test-link coverage, structural health, and lifecycle counts separate; do not
  collapse them into a misleading success score.
- **Lifecycle is explicit.** Creating, formatting, linking, or testing a
  requirement never silently changes its lifecycle. A requirement delivered with
  its code starts `proposed`; `draft` is a proposal not implemented yet.
- **`approved` belongs to the owner.** It freezes a requirement; only the owner
  agrees to approve or change one, recorded in `approved_by` and `approved_at`.
  One exception: an edit that only adds `scenarios:` to the frontmatter of an
  approved requirement, or only adds `known_deviation`, leaving the body intact,
  may be done by the agent. It leaves `approved_by` and `approved_at` unchanged,
  unless the owner gives a new approval, and logs the edit in `tiers/log.md`
  naming the owner's agreement. Changing or removing a deviation already written
  is not covered.
  Owners and approval locks come from `config.yml` per tier and scope. Repair
  steps for an agent: [references/operations.md](references/operations.md#lifecycle-ownership-and-approval).
- **The bundle stays a native OKF bundle.** okfreq generates `status` from
  `req_lifecycle`, a `human:` `verified` event from the approval and a Links
  section from the relations, as the schemas declare. Never edit them by hand.
  Details: [references/operations.md](references/operations.md#native-okf-projection).

## Route the intent

| Intent | Action |
|---|---|
| Understand what belongs in requirements | Apply the core model and distinguish stakeholder outcomes from software behavior. |
| Set up a requirements base | Use the `okfreq-setup` skill when it is installed; otherwise run `okfreq init <project>` and review the generated configuration, schemas, and local guideline before authoring. |
| Capture stakeholder intent | Create an StRS with a stakeholder-observable `SHALL` statement and a preserved `--user-need`. |
| Refine intent into software behavior | Create an SwRS with one bounded `SHALL` response and at least one valid StRS `--derives-from` parent. |
| Implement a software requirement | Change code and focused tests together, add source/test markers near the evidence, run tests, then refresh coverage explicitly. |
| Place a new requirement | Read `okfreq scope .`: each scope may carry a `title` and a `description` saying what it holds. Pick the scope whose description fits, and say so when none does instead of inventing one. A scope with `follows` implements a published standard: require only what the product adds or changes, and write each difference in `known_deviation` (`W008` warns when the scope follows no standard); see [references/operations.md](references/operations.md#standards-and-known-deviations). |
| Inspect gaps or change impact | Use `trace`, `graph`, `status`, validation, and reports without mutating authored content. |
| Move a requirement to another scope, when the user asks | Run `okfreq move`, the only way to change an ID: preview, then `--yes`; follow [the procedure](references/operations.md#move-a-requirement). |
| Delete the superseded and deprecated requirements, when the user asks | Run `okfreq purge`, the only way to delete a published requirement: preview, then `--yes`; follow [the procedure](references/operations.md#purge-retired-requirements). |
| Merge or renumber requirements, when the owner asks | Save `okfreq trace . --json` before and after, then run `okfreq trace-compare` with a mapping of old ID to new ID: follow [the procedure](references/operations.md#check-traces-after-renumbering-or-merging). |
| Embed or restyle the HTML report in another site | Run `generate-report --html-chunks`, then follow `references/embedding.md`: format-number check, names, recipes, checks. Use case diagrams are drawn at generation (needs `okf-schema[diagrams]` and Chromium; `--require-diagrams` fails without). |
| Audit or reconcile a brownfield bundle | Use `okfreq-gardening`, which extends this skill with an explicit maintenance workflow. |
| Troubleshoot generic OKF structure or schemas | Use `okf-schema`. |

If a named specialized skill is unavailable, apply this skill's model and the
local requirements guideline directly.

## Set up safely

`okfreq init <project>` creates a split bundle without overwriting existing
files:

```text
<bundle>/
├── config.yml
├── guidelines/
│   └── requirements.guidelines.md
└── tiers/
    ├── _schema/
    ├── index.md
    ├── log.md
    ├── strs/
    └── swrs/
```

The `guidelines/` and `tiers/` directories are siblings under the requirements
bundle. Confirm that the project-local guideline was installed, then review and
adapt it for the repository. If initialization preserves an existing guideline,
keep using that local file; do not replace it with this skill's fallback.

## Why requirement schemas declare file links

Apply the generic `okf-schema` annotation and checker; `okfreq` does not own a
separate file-link type or resolution engine. The general contract belongs to
the `okf-schema` skill, while this section applies it to requirements evidence.

Requirement frontmatter uses strings for IDs and arrays for evidence. A parser
or editor otherwise cannot tell whether a value is a file to open, a local
requirement relationship, or an identifier in an external tool. `x-okf-link`
records that meaning without changing the frontmatter shape, and without
replacing the existing requirement-ID validation.

For example, a generated schema describes exact project files separately from
requirement filename stems:

```yaml
properties:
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
   external_id:
      type: string
```

The corresponding `SwRS` frontmatter might be:

```yaml
id: SwRS-demo-001
derives_from:
  - StRS-demo-001
implemented_in_files:
  - src/report/export.py
tested_in_files:
  - tests/test_export.py
external_id: DOORS-4821
```

With this metadata, a consumer can open `src/report/export.py` and
`tests/test_export.py` from the project root, navigate `StRS-demo-001` to the
Markdown file with that exact stem, and leave `DOORS-4821` as an external
identifier. The fields are still ordinary strings and lists of strings.

The optional navigation hints make the next editor action deterministic:
`basename_marker` records the marker prefix to search for in the resolved source
or test file, and `id_marker: id` says to use the requirement's `id` value as
the marker identity. A consumer can then find `@implements_req <id>` or
`@tests_req <id>` and open directly on that line. For a requirement link,
`id_marker: id` identifies the target frontmatter `id` line. A basename means
the filename without its extension. These hints are `x-okf-link` metadata for
consumers; `okfreq --check-links` verifies target files but does not scan marker
lines or treat them as proof of implementation or test success.

New bundles created by `okfreq init` also include advisory display hints:
`tooltip_shows_fields` and `preview_shows_fields` suggest that a consumer show
the linked requirement's `description`, while `show_line_number` requests the
source or test marker line in a navigation target. The CLI does not render
tooltips or previews itself; editors and other consumers decide how to present
these hints. Existing schemas are preserved and are not migrated automatically.

When an agent needs structured navigation data, use
`okf_schema.api.inspect_file_links` to obtain successful resolutions and
diagnostics together. Use `check_file_links` for validation-only workflows.
Neither API executes tests or treats a marker as proof beyond the configured
traceability report.

`implemented_in_files`, `tested_in_files` and `accepted_in_files` use exact project-relative paths.
`derives_from`, `derived_by`, `depends_on`, `replaced_by`, `supersedes`, and
`relates_to` use case-sensitive Markdown
filename stems without `.md`; `superseded_by` is one path (`/` from `tiers/`, or
relative to the file). Preserve the existing requirement-ID graph
validation and use matching requirement IDs and basenames for file navigation.
`external_id` is not a local-file annotation. Initialization preserves existing
schemas, so inspect them rather than assuming they already contain these hints.
Existing bundles are not migrated or rewritten. Do not replace their schemas
or change authored values merely to add file-navigation annotations.

```bash
okfreq validate requirements --check-links --project-root .
okfreq lint requirements --check-links --project-root .
```

Checks are off by default. Explicit project roots take precedence over Git
roots; the CLI cannot infer editor workspaces. Missing exact files and missing or
ambiguous bundle-local stems fail with `E10`; unavailable roots and inaccessible
candidates produce explicit `W15` skips. A skipped check is not a verified
link. Keep syntax separate from resolution: a `wikilink` can contain a heading
or label, while these generated fields use `plain` strings. Use the
`okf-schema` skill for the full annotation contract and custom scalar links.

## Author and implement requirements

Use the frontmatter `title` as the first Markdown heading (`## Title`),
keeping them synchronized when renaming a requirement. EARS is the statement
format, not a generic document heading.

1. Create or confirm the stakeholder outcome first. An StRS needs one
   stakeholder-observable normative behavior, the stakeholder's user need, and
   any known rationale or constraints. Do not add software scenarios or source
   markers. In mode `linked-swrs-and-acceptance-paths`, give the StRS a
   `### Main paths` section with one `#### Path S<n>: <title>` heading per
   stakeholder-observable path and a matching `scenarios:` frontmatter entry
   (`S1`, `S2`, ... in order, never reused or renumbered). Add a direct test
   marker only when the configured StRS coverage mode requires an explicit
   validation test or acceptance path.
2. Derive one or more SwRS requirements for independently observable software
   behaviors. Each SwRS needs a valid StRS parent, nominal and boundary/failure
   scenarios, and objective verification notes.
3. Replace every scaffold placeholder before review. A remaining angle-bracket
   placeholder is an explicit authoring gap, not text to delete merely to make
   prose checks quiet.
4. Implement the SwRS and focused tests. Put markers close to the behavior they
   identify, using the configured marker names and comment syntax appropriate
   for each file. `okfreq validate` and `okfreq lint` report a SwRS in force that
   lacks an implementation or a test marker (`W006`, or an error with
   `missing_markers: error` in `config.yml`); never add one only to silence it. They also report the
   wording rules that `wording` in `config.yml` turns on (`W007`, or an error at level
   `error`): reword without changing the meaning, ask the owner before touching an
   `approved` requirement, and never lower a level to silence a finding (settings and
   repair: [references/operations.md](references/operations.md#inspection-lifecycle-and-repair)).
5. Preview generated changes with `okfreq update-coverage <bundle> --check` or
   `--diff`, then apply them intentionally. Never hand-edit generated coverage,
   reverse links, indexes, or reports.
6. Run the local guideline's validation commands and the project's test suite.
   At minimum, validate and lint with prose checks and inspect trace output.

## Universal guardrails

1. Preserve requirement IDs, UUIDs, authored fields, unknown metadata, YAML
   comments, Markdown bodies, and authored relationships.
2. Never invent stakeholder intent, evidence, verification results, approval,
   exemptions, or lifecycle transitions.
3. Never change the ID of an existing requirement by hand. It changes only through
   `okfreq move`, on the user's request
   ([procedure](references/operations.md#move-a-requirement)). Allocate new
   identities through `okfreq new` under the configured ID policy.
4. Never treat generated `derived_by`, `supersedes`, `implemented_in_files`,
   `tested_in_files`, `accepted_in_files` or `default_owner_email` as authored
   truth.
5. Keep `okfreq` requirements independent from `okfkb` knowledge documents.
   They may coexist and both use OKF-compatible Markdown, but they have distinct
   purposes and lifecycles.
6. Preserve unrelated work and report unresolved intent or hierarchy questions
   instead of guessing.

## Completion

Summarize requirements and evidence changed, generated fields refreshed,
lifecycle changes explicitly approved, validation and test results, and any
remaining gaps. Do not claim complete traceability when a non-exempt leaf lacks
source or test evidence, markers reference unknown IDs, or validation/tests
failed or did not run.

## Maintain OKF navigation and history

After editing requirements run `okfreq lint <bundle>` to refresh marked indexes
at the tiers root and every tier/scope directory. Preserve authored text outside
the generated blocks and the optional bundle-root overview. Use `--diff` for a
read-only preview and `--check` for CI; lint otherwise writes generated navigation.
Append meaningful changes, affected IDs, rationale and actual verification to
`<bundle>/tiers/log.md`, preserving history, under a `## YYYY-MM-DD` heading (newest
first, one per date; a topic goes in a `### Topic` sub-heading). Logs are authored, never generated.
Read the bundled operations reference for marker delimiters and exact commands.
