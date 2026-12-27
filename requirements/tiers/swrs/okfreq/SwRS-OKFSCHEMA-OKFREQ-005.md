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
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/core.py
tested_in_files:
- tests/test_examples.py
- tests/test_file_links.py
- tests/test_okfreq.py
- tests/test_okfreq_cli.py
- tests/test_project_contract.py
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
- id: S7
  title: Report a requirement in force with a missing marker
- id: S8
  title: Tell a warning by its code and name a missing configuration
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

### Scenario S7: Report a requirement in force with a missing marker

- GIVEN a requirement of a leaf tier whose lifecycle is not `draft`, `deprecated` or
  `superseded` and whose `annotation_exemption` is not `true`, with no implementation marker in
  the `source_dirs` or no test marker in the `test_dirs`
- WHEN `okfreq validate` or `okfreq lint` runs, in any StRS test-coverage mode
- THEN one finding names its file, its ID and the missing marker or markers with the configured
  keywords: the warning `W006`, which does not change the exit code, when `missing_markers` of
  `config.yml` is absent or `warning`; an error without that code, ending in
  `(missing_markers: error)`, which exits 1 and writes nothing, when it is `error`
- AND any other value of `missing_markers` is refused when the configuration is read, a link
  that leaves `tiers/` still exits 2, and neither the JSON report nor `okfreq trace` changes
  when the setting is absent

### Scenario S8: Tell a warning by its code and name a missing configuration

- GIVEN a finding that starts with neither a warning code (`W`, digits and a space) nor an
  informational one, such as an error whose path starts with `W`
- WHEN `okfreq validate`, `lint`, `status` or the JSON report counts the findings
- THEN it counts as an error, and `validate` and `lint` exit 1
- AND GIVEN a folder where no `config.yml` is found, WHEN a command that reads it runs
  (`validate`, `lint`, `trace`, `status`, `scope`, `update-coverage`, `generate-report`,
  `move`, `purge`, `new`, `config-merge`, `import`, and `archive`, `retire` or `supersede` on
  an existing requirement), THEN one line on standard error names that folder and the places
  searched, the exit code is 1, standard output is empty and nothing is created
- AND `index`, `search` and `graph`, which read no configuration, still answer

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
