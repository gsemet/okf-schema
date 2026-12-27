# Build a requirement base

```{admonition} Want to understand the why first?
:class: tip

Read the full [Requirements traceability tutorial](../tutorials/okfreq-traceability.md)
to learn what requirements are, why traceability is useful, and how the `StRS`
and `SwRS` layers connect implementation to test evidence. This page is the
short, procedural setup path.
```

This guide sets up a small, agent-friendly requirements base. The examples use
an export feature: the stakeholder describes the user outcome, the software
requirement describes observable behavior, and source and test markers connect
that behavior to evidence.

For the boundary between marker linkage and executed test-result evidence, see
[What `okfreq` coverage really means](../explanation/okfreq-coverage-boundaries.md).

1. Install `okf-schema` in the project environment.
   Install it in the same development environment used by local checks so the
   command is also available in CI.
2. Initialize the requirements bundle with `okfreq init .`.
   This creates `.agents/requirements/` with `config.yml` at its root, a
   `guidelines/` folder holding the installed `requirements.guidelines.md`, and
   a `tiers/` folder holding the schema, the `strs/` and `swrs/` folders, an
   index, and a log. Existing files are never overwritten.
3. Review `.agents/requirements/config.yml` (or `requirements/config.yml` for
   this repository).
   Add scopes for each independently scanned part of the project and adjust
   `source_dirs` and `test_dirs` before scanning. Keep these mappings scoped:
   implementation and test evidence can belong to different directories. Give
   each scope a `title` and a one-sentence `description` (what it holds and,
   when useful, what it does not), and `apart: true` for what is not a product
   area; the reports show them, the order of the file is the order of the
   reports, and `okfreq scope .` shows them to whoever places a requirement. A
   scope you describe before its first requirement is reported by `W005` only
   once the bundle has a requirement (see
   {ref}`describe the scopes <okfreq-scope-descriptions>`). Set
   `strs_test_coverage_mode` to `linked-swrs` for decomposition-based
   stakeholder coverage, or to `linked-swrs-and-validation-test` when each
   stakeholder outcome also needs a directly marked validation-test definition.
   Choose `linked-swrs-and-acceptance-paths` when each stakeholder main path
   needs an acceptance test: declare the paths in `scenarios:` and mark tests with
   `@accepts_req` or `@tests_req` plus a `#S<n>` fragment (see
   [Acceptance paths](../reference/okfreq-acceptance-paths.md) and
   [Why `okfreq` measures acceptance paths](../explanation/okfreq-acceptance-paths.md)).
   When a library or a platform implements a published standard for a scope (a
   data format, a protocol, a markup), name it in `follows` of that scope, with
   its version between quotes, and write requirements only for what the product
   adds or does differently. Say where it differs in the `known_deviation` field
   of the requirement that describes the behaviour; the reports then list the
   deviations of each scope. They are what the project wrote, not a conformance
   test (see {ref}`name the standard a scope follows <okfreq-scope-standard>`).
4. Create a stakeholder requirement:
   `okfreq new strs "A user exports a portable report" --description "When report export is requested, the reporting capability SHALL make a portable report available." --user-need "Users need a portable report for offline review." --project demo`.
   This creates a draft `StRS` with a generated UUID and stable ID such as
   `StRS-default-001`. A `draft` is a proposal not implemented yet: when the
   requirement describes code that already exists, add `--lifecycle proposed`.
   Name the requirement owner with `tiers.StRS.owner_email` in `config.yml`; only
   that owner approves a requirement, on tiers whose `approval_lock` allows it. Its body separates normative stakeholder-observable
   behavior, the preserved user need, and rationale/constraints. It does not
   contain software scenarios or verification notes.
5. Create a software requirement with its parent:
   `okfreq new swrs "The export writes the selected rows as CSV" --description "When export is requested, the service SHALL write the selected rows as UTF-8 CSV." --project demo --derives-from StRS-default-001`.
   Native `SwRS` documents must derive from at least one `StRS`. Keep the
   `derives_from` relationship authored; reverse `derived_by` links are computed.
   Fill both generated GIVEN-WHEN-THEN scenarios and the verification notes.
   SwRS documents do not contain a stakeholder `user_need` section.
6. Ask your coding agent to implement the software requirement and add tests.
   Explicitly name the requirement ID and ask the agent to add
   `@implements_req SwRS-default-001` in the implementation and
   `@tests_req SwRS-default-001` in the corresponding test file. Put a
   marker beside each relevant test case; the same ID may repeat in one file. The markers make the links discoverable without claiming that
   the tests passed.
7. Run `okfreq trace .` to inspect marker references and missing IDs, then run
   `okfreq update-coverage . --check` to preview generated coverage fields.
   Use `--diff` to review the exact changes; only run without a preview flag
   when you intend to update `implemented_in_files` and `tested_in_files`.
8. Run `okfreq validate . --prose` before committing. Structural failures make
   the command fail; advisory prose findings expose unfinished template gaps.
   A SwRS in force (not `draft`, `deprecated` or `superseded`) and not exempt
   with no implementation or no test marker gives the warning `W006`. Put the
   marker beside the code or the test that already does this; a requirement
   written before its code stays `draft` until the markers exist.
   Use the [`okfreq` CLI reference](../reference/okfreq-cli.md) and the
   [tutorial](../tutorials/okfreq-traceability.md)
   for the concepts behind the workflow.

In CI, run `okfreq validate .` as a required job after the environment is
installed. Keep generated indexes and coverage updates explicit; preview
generated changes before applying them. A typical CI job is equivalent to:

```console
$ okfreq validate . --prose
2 requirements, 0 errors
```

The command exits non-zero for missing required metadata, invalid UUIDs,
unknown derivation targets, invalid lifecycle values, or invalid configured
tiers. A missing marker does not fail the job unless `config.yml` says so:

```yaml
missing_markers: error
```

With it, `okfreq validate .` and `okfreq lint . --check` exit 1 on a SwRS in
force with a missing marker (see {ref}`missing markers <okfreq-missing-markers>`).
Set it once the bundle has no `W006` left. A marker is a link, not proof that a
test passes or that the code is right: run the normal project test suite as well.
When every requirement is reported, look first at the folders of the scopes
(`okfreq trace . --json`, key `warnings`).

See the [design explanation](../explanation/okfreq-choices.md) and the
[`okfreq` CLI reference](../reference/okfreq-cli.md) for rationale and commands.

For this repository, the maintained requirements bundle is `requirements/`: its
configuration is `requirements/config.yml`, its documents are under
`requirements/tiers/`, its project rules are in
`requirements/guidelines/project.guidelines.md`, and the shared guidance is the
installed `requirements/guidelines/requirements.guidelines.md`.

Keep project rules out of the installed guideline. `okfreq init <bundle> --force`
replaces `guidelines/requirements.guidelines.md` with the packaged text, which is
how an existing project refreshes it; it leaves every other file of
`guidelines/` and every requirement untouched. If you appended project sections
to the installed file, move them to a separate file such as
`guidelines/project.guidelines.md` before running `--force`.

To go from a project with no requirements bundle to a reviewable baseline in one
step, ask your agent to use the `okfreq-setup` skill (installed with
`okfreq install-skills`). It installs okfreq, initialises `requirements/`,
specifies every current behaviour as StRS and SwRS, adds `@implements_req` and
`@tests_req` markers, adds tests for untested behaviour and opens one pull
request, without asking you questions. It stops if a bundle already exists, and
it never merges. Behaviour that looks wrong is specified as it is, marked
"Known issue", and listed in the final report as a bug candidate. Review the
pull request like any other: the markers show where evidence is linked, not that
the specification is right.

The baseline guideline installed into the project explains the rules the
specification follows. Requirements describe what the code does today, anchored
by marker pairs; one SwRS is one observable behaviour with a scenario for each
refusal and boundary; a rule shared by many features is written once and cited
with `depends_on`; IDs are created by `okfreq new`, never reused (a draft that
was never published is discarded with `okfreq retire`), and published
requirements are archived or superseded rather than deleted (and
[`okfreq purge`](../reference/okfreq-cli.md) can delete those later). It also gives the
form of a requirement per tier (a present-tense title and one EARS statement with
one `SHALL`), defines a scope as a capability of the product rather than a test
group or a process, and asks to specify only what the product adds to a published
standard it relies on, or where it deviates from it, to name that standard in the
`follows` of the scope and to write each deviation in `known_deviation`. An ID is
never changed by hand: when a requirement belongs to another scope,
[`okfreq move`](../reference/okfreq-cli.md) is the only way to renumber it, and
it keeps the UUID and the approval. A project may override these rules only in
its own guideline section.

For an existing or brownfield requirements base, use the `okfreq-gardening`
skill from the repository's `skills/okfreq-gardening/SKILL.md` package to audit
gaps and configuration drift while preserving authored requirement content.
When the bundle has grown too fine or repetitive, the gardening skill proposes a
mapping to merge or supersede requirements and waits for your approval before
restructuring.

It can also audit what the commands cannot decide, without changing a file
first: where each marker is placed, whether the tests cover the scenarios,
whether a SwRS fits its parent, whether the StRS are consistent with each other,
which StRS is missing, and whether a StRS reads well. A large bundle is audited
one scope at a time, with a shared brief description and a synthesis at the end.
An `approved` StRS is only reported: its fix needs the owner.

## Check how requirements are written

A project made by `okfreq init` starts with the ten {ref}`wording rules <okfreq-wording>` as
warnings. A bundle that exists has none. Adopt them one at a time, so that each new finding is
one you can act on:

1. Turn one rule on as a warning, at the top level of `config.yml`:

   ```yaml
   wording: {one_shall: {level: warning}}
   ```

2. Run `okfreq validate .`, then read each requirement that `W007` names and correct its text. A
   requirement with two statements may be two behaviours: split it, or move the second one to a
   scenario. Do not reword blindly, and do not remove a detail that is the requirement itself. An
   `approved` requirement needs its owner's agreement.
3. When no finding is left, set the level to `error`, so that the bundle cannot regress.
4. Add the next rule.

`subject` and `actors` report nothing until you list the `names` your documents use. The checks
read the form of a text, not its meaning, so a requirement without a finding can still be bad:
they do not replace a review. The verbs of `title_imperative` are English, and `SHALL` is the
only keyword read.

## Maintain navigation and record changes

After authoring or moving requirements, run `okfreq lint <bundle>`. It generates
navigation blocks in `tiers/index.md`, configured tier folders and every scope
ancestor. Keep your introduction outside the markers; an optional bundle-root
`index.md` remains an authored overview. Use `--diff` for a read-only preview and
`--check` for CI. `okfreq index` prints IDs rather than generating these files.

After substantive changes, append a dated record to `<bundle>/tiers/log.md`:
which requirements changed, why, decisions/open questions and actual validation
results. Keep previous entries. Lint never generates the authored log.
