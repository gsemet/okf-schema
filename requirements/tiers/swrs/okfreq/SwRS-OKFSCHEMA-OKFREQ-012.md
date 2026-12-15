---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-012
uuid: 816e91ea-6877-46aa-ba48-6288f5a5db50
title: Relate requirements by supersession and association
description: When a requirement is superseded or related to others, okfreq SHALL
  record its main replacement as the path in superseded_by and the other
  replacements in an authored replaced_by list, compute the inverse supersedes
  list, accept an authored relates_to list, and reject inconsistent or cyclic
  references.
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
relates_to:
- SwRS-OKFSCHEMA-OKFREQ-007
- SwRS-OKFSCHEMA-OKFREQ-011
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
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/README.md
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/core.py
tested_in_files:
- tests/test_examples.py
- tests/test_okfreq.py
scenarios:
- id: S1
  title: Record several replacements
- id: S2
  title: Compute the inverse supersedes list
- id: S3
  title: Require a replacement for a superseded requirement
- id: S4
  title: Reject unsafe replacement references
- id: S5
  title: Reject the older superseded_by forms with the fields to write
- id: S6
  title: Relate requirements laterally
default_owner_email: gaetan@xeberon.net
---

## Relate requirements by supersession and association

### Normative behavior

When a requirement is superseded or related to others, okfreq SHALL record its main replacement as the path in `superseded_by` (OKF 0.3) and the other replacements in an authored `replaced_by` list, compute the inverse `supersedes` list from both, accept an authored `relates_to` list, and reject inconsistent or cyclic references.

### Scenario S1: Record several replacements

- GIVEN known requirements A, B and C
- WHEN `okfreq supersede A B C --yes` runs
- THEN A has `lifecycle: superseded`, `superseded_by` is the path of B from `tiers/`
  (such as `/swrs/core/SwRS-EXAMPLE-CORE-002.md`, the first replacement being the main
  one) and `replaced_by: [C]` lists the others in the order given; its body and UUID
  are unchanged, and a previous value of either field is replaced; a single
  replacement gives no `replaced_by`

### Scenario S2: Compute the inverse supersedes list

- GIVEN `supersedes` is listed in `generated_fields`
- WHEN `okfreq update-coverage` runs
- THEN B and C list A in `supersedes` (sorted), whether A names them in
  `superseded_by` or in `replaced_by`, `--check` fails while those values are stale,
  and a requirement that replaces nothing gains no `supersedes` line

### Scenario S3: Require a replacement for a superseded requirement

- GIVEN a requirement with `lifecycle: superseded` and no `superseded_by`, a
  `superseded_by` on a requirement that is not superseded, or a `replaced_by` with
  no `superseded_by`
- WHEN `okfreq validate` or `okfreq lint` runs
- THEN validation fails naming the file and the missing or misplaced field

### Scenario S4: Reject unsafe replacement references

- GIVEN a `superseded_by`, `replaced_by` or `relates_to` target that is unknown,
  repeated or the requirement itself, a supersession cycle through both fields, or a
  `replaced_by` or `relates_to` that is not a list of IDs
- WHEN `okfreq validate`, `okfreq lint` or `okfreq supersede` runs
- THEN the command fails naming the problem, and `okfreq supersede` writes nothing

### Scenario S5: Reject the older superseded_by forms with the fields to write

- GIVEN a requirement written by an earlier release with `superseded_by` as a list, or
  as one requirement ID in place of a path
- WHEN `okfreq validate` or `okfreq lint` runs
- THEN it fails with an error naming the file and giving the two fields to write: one
  path in `superseded_by` and the other items in `replaced_by`, with the path of each
  item looked up when it names a requirement of the bundle; no `I2` finding exists and
  nothing is rewritten

### Scenario S6: Relate requirements laterally

- GIVEN a requirement with `relates_to: [X]` where X exists
- WHEN validation, `okfreq graph --json` or `okfreq generate-report` runs
- THEN the link is reported as authored, no inverse is generated, it carries no
  derivation or coverage meaning, and `okfreq retire` refuses to delete X while it
  is referenced (by `relates_to`, `superseded_by` or `replaced_by`)

### Verification notes

- Method: unit and CLI tests for the path and `replaced_by` forms, the refused older
  forms, generated `supersedes`,
  validation errors, cycles, retirement and the report; the executable showcase.
- Criteria: valid relations pass, every refusal exits unsuccessfully without writes,
  and generated `supersedes` converges with `update-coverage --check`.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
- Relates to:
  - [SwRS-OKFSCHEMA-OKFREQ-007](SwRS-OKFSCHEMA-OKFREQ-007.md): Manage requirement lifecycle explicitly
  - [SwRS-OKFSCHEMA-OKFREQ-011](SwRS-OKFSCHEMA-OKFREQ-011.md): Retire a draft requirement permanently
<!-- okf:links:end -->
