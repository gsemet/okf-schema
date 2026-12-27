# OKFREQ Example

This directory is a small, runnable example of requirements traceability.

## Overview

`okf-schema` brings schema validation for structured Markdown. It gives each
document a known shape, validates its metadata, and checks that the bundle is
consistent.

`okfreq` adds the requirements vocabulary and workflow on top of that
foundation. It connects stakeholder intent to software behavior, tracks the
requirement lifecycle, and records whether the behavior is implemented and
tested.

This example includes one Python requirement and one Rust requirement:
`SwRS-CORE-001` covers the Python CSV writer, while `SwRS-CORE-002` covers a
Rust CSV row formatter.

Here, a software requirement (`SwRS`) is simply a promise about observable
software behavior. `SwRS-CORE-001` says that the service writes CSV output, and
`SwRS-CORE-002` says that its Rust formatter returns a CSV row. A requirement is
not the implementation and it is not the test; it is the contract that the
code and test are expected to satisfy.

That is why this example contains a few different kinds of files: together
they show the path from the original need to the requirement, implementation,
test evidence, and traceability report.

## Acceptance paths

The example runs in the `linked-swrs-and-acceptance-paths` mode. The stakeholder
requirement `StRS-CORE-001` declares one main path, `S1` "Export selected rows for
offline review", in its `scenarios:` frontmatter and in a matching
`### Main paths` / `#### Path S1:` section. Each software requirement declares its
transitions the same way (`S1` and `S2`, with matching `### Scenario S<n>:` headings),
and every test names the one it checks with a `#S<n>` fragment.

The example uses the two test verbs:

- `@tests_req …#S<n>` marks a test of one scenario: the SwRS tests in
  `tests/test_export.py` and `tests/rust_export_test.rs`, and `test_export_rows`,
  the cheap in-process test that also walks the StRS path (`@tests_req StRS-CORE-001#S1`);
- `@accepts_req StRS-CORE-001#S1` marks the acceptance test of the path:
  `tests/test_acceptance_export.py`.

The acceptance test runs the export as a user does, in a separate process:
`python src/export.py <rows.json> <report.csv>` writes the report to disk and the
test reads it back, so it proves the delivered behavior and not only an imported
function. It is fast, so it runs with every other test. Below it, a slow variant of
the same path is written entirely in comments, with no implementation: it only shows
where a costly acceptance test of an installed product would go, in a pipeline that can
afford it. Its marker is inactive (`# # @accepts_req …`), so it is not collected as a
test and is not evidence; the tests check that without the fast marker the path is
no longer accepted and the `W004` warning returns.

The path itself is tested 1/1 and accepted 1/1, with no `W003` or `W004` warning.

## A standard and a known deviation

The scope `Core` follows [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180), dated October
2005, the description of the CSV format: `config.yml` names it in the `follows` of the scope.
`src/export.py` ends each record with LF, where section 2 of the RFC asks for CRLF, so
`SwRS-CORE-001` says so in its `known_deviation` field, and
`test_export_rows_ends_each_record_with_lf` shows it. The reports then say
`Follows RFC 4180 October 2005: 1 known deviation`: see the "Standards followed" section of
`dist/requirements-report.md`, `conformance` in the JSON report and the `follows` and
`known_deviations` keys of the scope in the manifest. This reports what the project wrote; it
is not a proof of conformance.

## A retired behaviour, and why the coverage is lower

The example holds a third behaviour, `SwRS-CORE-003` "The export writes TSV output", that the recipe
creates with `okfreq new swrs` and retires with `okfreq supersede SwRS-CORE-003
SwRS-CORE-001 --yes` (`okfreq retire` would delete the file). No source or test names it. It
is there so that the embeddable report's manifest shows every key: a retired requirement has
its scope, `active: false` and `path: null`.

The JSON and Markdown reports still count a retired requirement as a coverage target, so
`dist/requirements-report.md` reads 2 of 3 behaviours implemented and tested, and the use case
`StRS-CORE-001` is "missing". This is how those reports count today. The manifest and the HTML
reports count active requirements only, so `dist/requirements-manifest.json` gives 2 of 2,
100 %. Neither figure is a fault of the example.

## The embeddable report

`dist/requirements-manifest.json` is the manifest `okfreq generate-report --html-chunks DIR`
writes for this bundle, with the fixed date and version of the other reports.
`dist/requirements-manifest.schema.json` is its JSON Schema (`manifest_schema()`), which the
command does not write. A site that embeds the report can read both from the repository. The
manifest shows a use case with a diagram, a retired behaviour, and a scope whose description
holds a Markdown mark (`description` is the source, `description_html` its HTML). The recipe
writes the page bodies to a temporary folder and keeps only the manifest.

## Pointers

- [Requirements bundle](requirements/)
- [Stakeholder requirement](requirements/tiers/strs/StRS-CORE-001.md)
- [Python software requirement](requirements/tiers/swrs/SwRS-CORE-001.md)
- [Rust software requirement](requirements/tiers/swrs/SwRS-CORE-002.md)
- [Implementation](src/export.py)
- [Tests](tests/test_export.py)
- [Acceptance test](tests/test_acceptance_export.py)
- [Rust implementation](src/rust_export.rs)
- [Rust test](tests/rust_export_test.rs)
- [Traceability report](dist/requirements-report.md)
- [Embeddable report manifest](dist/requirements-manifest.json) and its
  [schema](dist/requirements-manifest.schema.json)

## Run the concrete workflows

From the repository root:

```bash
just refresh-okfreq-examples
uv run python examples/okfreq-examples/showcase.py
```

The first command regenerates the CSV requirements, runs the Python CSV tests
and the acceptance test, refreshes source/test evidence and validates file targets before writing JSON,
JSON Schema and Markdown reports under this example's `dist/`. Rust source and
test markers demonstrate linkage; this command does not run a Rust compiler.

The showcase creates a temporary shipping-manifest project and verifies:

- scoped IDs/folders, custom markers, authored dependencies and external demo metadata;
- the three StRS coverage modes, including a direct stakeholder validation marker and
  the `acceptance_paths` outcome: declared scenarios, `#S<n>` fragments, independent
  tested and accepted counters, and the `W003` and `W004` warnings;
- conflict-preserving config merge and preservation of unknown authored fields;
- all five file-resolution modes, wikilink labels/fragments, E10 failures and W15 skips;
- index/search/in-file/scope/graph/trace/status and schema-validated JSON reports;
- the example requirement of the multi-page report, named by `report_example` in the
  temporary project's `config.yml`, and the warning of a name that cannot be shown;
- explicit exemptions, confirmed archive/supersede and preserved UUIDs/bodies;
- a requirement superseded by several others: `superseded_by` holds one path (the first
  replacement named, the main one) and `replaced_by` the IDs of the others, then the
  generated `supersedes` backlinks, a lateral `relates_to` link, and the refused cycle
  and missing replacement;
- retirement of a never-published draft, refused when unconfirmed or referenced, and
  an ID allocator that skips the retired number;
- scopes that describe themselves in `config.yml`: a title and a description, one shown apart
  under "Other areas", one left undescribed, the `W005` warning for a described scope no
  requirement has, the error for a wrong `apart`, and the same text in the JSON, Markdown and
  both HTML reports;
- the embeddable report: the page bodies and `manifest.json` written with `--html-chunks`,
  the manifest validated against `manifest_schema()`, and each body checked to exist;
- a `known_deviation` in a scope that names no standard (`W008`), then the standard named in
  `follows` and the deviation listed in the JSON and Markdown reports;
- a missing-ID failure followed by repaired validation;
- in a project of its own, a SwRS in force with no marker: the `W006` warning, the error that
  `missing_markers: error` asks for, then the two markers and a clean `lint --check`;
- the `trace_compare` outcome: in another temporary project a requirement is renumbered with
  its markers, `okfreq trace-compare` confirms under the mapping that nothing was lost, and
  then reports the one marker removed afterwards;
- the `move_requirement` outcome: in a third temporary project `okfreq move` previews, then
  moves a requirement to another scope with its markers and checks the trace; the old number is
  skipped by `okfreq new` and a document that reuses it is refused;
- the `purge_retired` outcome: in a fourth temporary project, with one superseded and one
  deprecated requirement, `okfreq purge` is refused while a marker cites one, previews, then
  deletes both, writes the mapping of each old ID to its replacement or `null`, and
  `okfreq new` gives neither number again.

Its marker fixtures demonstrate scanning, not execution of shipping software.
Its tracker reference is fictional demo data. All intentional failures and
lifecycle changes stay temporary; the checked-in requirements are preserved.
The Python CSV tests and the acceptance test (`tests/test_acceptance_export.py`)
provide actual executable behavior evidence separately.

For the live project's feature/evidence map, read
[How this project exercises okfreq](../../docs/source/explanation/project-feature-coverage.md).

## Navigation and history

After editing requirements, run `okfreq lint examples/okfreq-examples/requirements`.
It refreshes the generated navigation blocks in `tiers/index.md`, each tier and
all requirement subdirectories. Use `--check` to verify freshness without writes.
Keep authored introductions outside the markers. Record substantive changes with
IDs, rationale and validation evidence in `requirements/tiers/log.md`; that file
is authored history and is never overwritten by lint.
