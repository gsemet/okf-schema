---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-003
uuid: ff977cf5-5530-4373-a9d1-63f73394395a
title: Trace requirements to source and tests
description: The okfreq layer records implementation and test markers and
  computes coverage.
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
- tests/test_okfreq_trace_compare.py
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
  title: Resolve valid markers
- id: S2
  title: Encounter suspect markers
- id: S3
  title: Accept repeated markers in one file
- id: S4
  title: Count the markers of each requirement
default_owner_email: gaetan@xeberon.net
---

## Trace requirements to source and tests

### Normative behavior

When traceability is scanned or refreshed, `okfreq` SHALL derive implementation
and test coverage from configured source markers while preserving authored
requirement fields and Markdown bodies.

### Scenario S1: Resolve valid markers

- GIVEN configured source and test locations containing markers for known SwRS
  identities
- WHEN the user runs trace or coverage update
- THEN each marker is associated with its source-relative file and the generated
  coverage fields reflect those associations

### Scenario S2: Encounter suspect markers

- GIVEN a marker for an unknown ID or a marker on a non-leaf requirement
- WHEN traceability is scanned
- THEN `okfreq` reports the discrepancy separately without treating it as valid
  coverage evidence

### Scenario S3: Accept repeated markers in one file

- GIVEN a test file with several tests, each preceded by a marker for the same SwRS
  identity
- WHEN the user runs trace or coverage update
- THEN every marker is accepted without a diagnostic and the file is listed once
  in the generated coverage fields
- AND the `duplicates` key of the reports remains present and empty

### Scenario S4: Count the markers of each requirement

- GIVEN requirements with repeated markers, markers with and without a scenario
  fragment, and requirements with none
- WHEN the user runs `okfreq trace --json`
- THEN its last key, `marker_counts`, holds for every requirement of the bundle the
  number of `implements`, `tests` and `accepts` markers by file and, for tests and
  acceptance, by fragment, every marker counted
- AND the other keys and the summary line are unchanged

### Verification notes

- Method: automated marker-scan and generated-update tests.
- Criteria: valid multi-file coverage is retained, suspect references are
  classified correctly, and only configured generated fields change during an
  update.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
