---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-004
uuid: 1440832e-5205-4760-9aac-85410670dda0
title: Report requirement health
description: The okfreq layer reports requirement hierarchy, coverage, and
  lifecycle health.
project: okf-schema
scope: okfreq
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
derives_from:
- StRS-OKFSCHEMA-OKFREQ-001
annotation_exemption: false
exemption_reason:
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/core.py
tested_in_files:
- tests/test_okfreq.py
- tests/test_okfreq_format_names.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
documentation_files:
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-frontmatter.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/README.md
scenarios:
- id: S1
  title: Generate a machine-readable report
- id: S2
  title: Report replacement and related requirements
- id: S3
  title: Report unhealthy requirements
- id: S4
  title: Carry the description of a scope in the reports
- id: S5
  title: Describe in the JSON Schema the keys another tool reads
- id: S6
  title: Leave retired requirements out of the figures and use case states
- id: S7
  title: Read the tests of an exempt requirement for its use case
default_owner_email: gaetan@xeberon.net
---

## Report requirement health

### Normative behavior

When a user requests requirement health information, `okfreq` SHALL report schema
health, hierarchy errors, implementation and test marker coverage, and lifecycle
counts as separate inspectable metrics.

### Scenario S1: Generate a machine-readable report

- GIVEN a structurally valid requirements bundle
- WHEN the user generates a JSON report
- THEN the report contains separate schema, graph, coverage, and lifecycle data
  for the current bundle

### Scenario S2: Report replacement and related requirements

- GIVEN requirements that use `superseded_by` (the path of the main replacement),
  `replaced_by` and `relates_to`
- WHEN the graph or the JSON report is produced
- THEN `okfreq graph --json` and each report record list `superseded_by` (as the ID
  of the main replacement), `replaced_by`, the computed `supersedes` and `relates_to`,
  the report states `format_version` 3, and the published JSON Schema describes them

### Scenario S3: Report unhealthy requirements

- GIVEN a bundle with a hierarchy error or missing coverage evidence
- WHEN health reporting runs
- THEN the discrepancy appears in its corresponding metric without being hidden
  by a composite score

### Scenario S4: Carry the description of a scope in the reports

- GIVEN a `config.yml` whose scopes carry a `title`, a `description` or `apart: true`
  (see `SwRS-OKFSCHEMA-OKFREQ-017`)
- WHEN the JSON and Markdown reports are produced
- THEN each described scope's entry has the keys it was given, as source text, the
  published JSON Schema describes them, `format_version` stays 3 and a scope
  described by nothing gains no key; the Markdown "By scope" table gains `Title`
  and `Description` columns only when a scope is described

### Scenario S5: Describe in the JSON Schema the keys another tool reads

- GIVEN a report written by `okfreq generate-report`
- WHEN its JSON Schema is read
- THEN it describes a requirement's `frontmatter` keys `title`, `description` and the lifecycle
  (named `req_lifecycle` by default, and not required, since a project can rename it), and
  `scan.source_and_test_directories` with each scope's `title`, `description` and `apart`;
  `format_version` stays 3 because nothing is removed or renamed, and `marker_coverage` and
  `legacy` are outside the contract

### Scenario S6: Leave retired requirements out of the figures and use case states

- GIVEN requirements whose lifecycle, read from the configured lifecycle field, is
  `superseded`, `deprecated` or `archived`
- WHEN the JSON, Markdown and HTML reports are produced, in any coverage mode
- THEN a retired requirement keeps its record in the JSON report with
  `coverage_target: false`, and is counted in no figure of `totals`,
  `stakeholder_test_coverage` or `scopes`, no list of missing implementation or tests
  and no list of exemptions, while `implemented`, `tested` and `validation_tests` of
  `marker_coverage` and `legacy.marker_coverage` are not filtered by lifecycle; a
  retired SwRS is not linked to its use case, a use case whose SwRS are all retired is
  `missing`, a retired StRS has no row in the Markdown report, and each use case in
  force has the same state in the three reports

### Scenario S7: Read the tests of an exempt requirement for its use case

- GIVEN a use case with an exempt SwRS (`annotation_exemption: true`)
- WHEN the reports are produced
- THEN in the modes `linked-swrs` and `linked-swrs-and-validation-test` the SwRS is
  `covered` for its use case when a test names it and `missing` when none does, and in
  the mode `linked-swrs-and-acceptance-paths` it stays `exempt`; it is never a
  coverage target and stays in the list of exemptions

### Verification notes

- Method: automated tests of status, graph, JSON, and Markdown report output.
- Criteria: report totals match the loaded corpus and known discrepancies appear
  in the correct categories.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
