---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-021
uuid: f7016599-b51e-4ef1-99a7-6c35f0ea8f97
title: Compare two traces under a mapping
description: When okfreq trace-compare is given two outputs of okfreq trace
  --json and a mapping of old requirement ID to new ID, okfreq SHALL report
  whether the files, the marker counts and the scenario fragments of every
  requirement are preserved under that mapping.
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
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
documentation_files:
- docs/source/reference/okfreq-cli.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/README.md
scenarios:
- id: S1
  title: Confirm preserved evidence
- id: S2
  title: Report what was lost or gained
- id: S3
  title: Refuse unusable input
- id: S4
  title: Read the files that each shell saves
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/trace_compare.py
tested_in_files:
- tests/test_examples.py
- tests/test_okfreq_trace_compare.py
default_owner_email: gaetan@xeberon.net
---

## Compare two traces under a mapping

### Normative behavior

When `okfreq trace-compare BEFORE AFTER --mapping FILE` is given two outputs of
`okfreq trace --json` and a mapping of old requirement ID to new ID or `null`,
`okfreq` SHALL report whether the files, the marker counts and the scenario
fragments of every requirement are preserved under that mapping. It SHALL read
those three files only and SHALL change no file.

The mapping is one flat mapping, read as JSON when its name ends in `.json` and as
YAML otherwise. An ID it does not name keeps its ID; the entries apply all at once.
Each requirement of BEFORE is carried to its new ID, where AFTER must hold the
union of the files of `implements`, `tests` and `accepts` markers, the sum of the
numbers of markers of each of the three, and the sum of each `#S<n>` fragment of
`tests` and `accepts` markers. An old ID may remain in the bundle once no marker
names it.

### Scenario S1: Confirm preserved evidence

- GIVEN two traces that hold the same evidence under the mapping, renamings,
  merges, swaps and purged requirements without markers included
- WHEN the user compares them
- THEN `okfreq` prints one `OK:` line with the numbers of requirements before and
  after and of mapping entries, exits 0 and writes no file

### Scenario S2: Report what was lost or gained

- GIVEN a lost or added file, a changed number of markers or of a fragment, a
  requirement that disappeared or appeared outside the mapping, a purged
  requirement that had markers, or a mapped old ID that still has markers
- WHEN the user compares the traces
- THEN `okfreq` prints one line per difference, naming the requirement, in the
  natural order of the IDs, then the number of differences, and exits 1

### Scenario S3: Refuse unusable input

- GIVEN a trace without `marker_counts` or with unreadable counts, a file that is
  not a trace or cannot be parsed, a mapping of another shape, an old ID written
  twice or absent from BEFORE, or a missing file or `--mapping` option
- WHEN the user runs the command
- THEN `okfreq` exits 2 with an `Error:` message on standard error that names the
  cause, and prints nothing on standard output

### Scenario S4: Read the files that each shell saves

- GIVEN traces and a mapping in UTF-8 with or without a byte order mark, or in
  UTF-16 with one, with any line ending
- WHEN the user compares them
- THEN the files are read the same way, and a mapping in JSON gives the result of
  the same mapping in YAML

### Verification notes

- Method: automated command tests on prepared and real traces, and the showcase.
- Criteria: every difference and refusal has its exact message and exit code;
  test results are not compared, and markers that name an unknown ID are left out.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
