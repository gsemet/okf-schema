---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-005
uuid: 39a0921f-40d9-4fe5-917b-a513715204d4
title: Validate requirement bundles
description: When a requirement bundle is validated, okfreq SHALL check schemas,
  identities, hierarchy links, lifecycle values, and optional EARS prose while
  keeping prose findings advisory.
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
- tests/test_file_links.py
- tests/test_okfreq.py
- tests/test_okfreq_cli.py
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
  title: Validate a conforming requirement graph
- id: S2
  title: Refuse to omit an invalid document
- id: S3
  title: Keep prose guidance advisory
- id: S4
  title: Check requirement navigation and implementation evidence
- id: S5
  title: Keep target checks explicitly opt-in
- id: S6
  title: Check the text and the use of described scopes
default_owner_email: gaetan@xeberon.net
---

## Validate requirement bundles

### Normative behavior

When a requirement bundle is validated, okfreq SHALL check schemas, identities, hierarchy links, lifecycle values, and optional EARS prose while keeping prose findings advisory.

### Scenario S1: Validate a conforming requirement graph

- GIVEN requirements that satisfy the configured schema, tiers, lifecycle, and
  parent hierarchy
- WHEN `okfreq validate` or `okfreq lint` runs
- THEN structural validation succeeds and reports the number of inspected
  requirements

### Scenario S2: Refuse to omit an invalid document

- GIVEN a non-reserved requirement with absent or malformed mapping frontmatter,
  or a missing non-empty string ID
- WHEN validation, indexing, coverage generation or reporting is requested
- THEN the operation fails with the document path instead of silently omitting
  the requirement from counts or generating a misleading report
- AND a Markdown file under `tiers/` with no frontmatter stays such an error, even though
  `okf-schema validate` only warns about it (`W19`): a requirements bundle has no
  annexes, and the message says to move the file outside `tiers/` or give it
  frontmatter

### Scenario S3: Keep prose guidance advisory

- GIVEN a structurally valid requirement with an incomplete EARS body
- WHEN validation runs with prose checks enabled
- THEN the tool reports a prose warning without changing the successful
  structural-validation exit status

### Scenario S4: Check requirement navigation and implementation evidence

- GIVEN annotated `derives_from`, `derived_by`, or `depends_on` requirement IDs with matching
  Markdown basenames, and project-relative `implemented_in_files`/`tested_in_files` paths
- WHEN `okfreq validate` or `okfreq lint` runs with `--check-links --project-root .`
- THEN the base file-link API checks targets using filename-stem and project-relative semantics
  while the requirement graph continues to validate frontmatter IDs independently

### Scenario S5: Keep target checks explicitly opt-in

- GIVEN an existing requirements bundle whose local schemas may not contain annotations
- WHEN validation runs without `--check-links`
- THEN existing schema and graph validation remains unchanged, without migrating the bundle

Missing exact files and missing or ambiguous stems report `E10`; unavailable roots or inaccessible
candidates report `W15` skips. External tracker IDs remain ordinary strings. The shared resolution
contract belongs to `SwRS-OKFSCHEMA-CORE-007`, not to a separate requirements implementation.

### Scenario S6: Check the text and the use of described scopes

- GIVEN a `config.yml` whose `scopes.NAME.title` or `description` is empty or not a text,
  or whose `apart` is not `true` or `false`, or that describes a scope no requirement has
  (see `SwRS-OKFSCHEMA-OKFREQ-017`)
- WHEN `okfreq validate` or `okfreq lint` runs
- THEN a wrong value is an error naming `config.yml: scopes.NAME.KEY` and the command
  exits 1, whether or not the bundle has requirements; a described scope that no requirement
  has is the warning `W005`, which does not change the exit code, is not a failure of
  `lint --check`, and is not reported while the bundle has no requirement

### Verification notes

- Method: unit and CLI tests for schemas, hierarchy failures, and prose warnings.
- Criteria: structural failures exit unsuccessfully, valid graphs succeed, and
  prose-only findings remain warnings.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
