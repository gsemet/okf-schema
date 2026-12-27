---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-006
uuid: f8c69276-bd43-488c-993e-11d6a965301a
title: Merge requirement configuration safely
description: When configuration is imported or merged, okfreq SHALL preserve
  existing conflicting values and unknown keys while reporting every conflict
  for review.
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
  title: Merge compatible configuration
- id: S2
  title: Preserve an existing conflicting value
- id: S3
  title: Refuse a wrong value before writing
default_owner_email: gaetan@xeberon.net
---

## Merge requirement configuration safely

### Normative behavior

When configuration is imported or merged, okfreq SHALL preserve existing conflicting values and unknown keys while reporting every conflict for review.

### Scenario S1: Merge compatible configuration

- GIVEN current and imported configurations with distinct keys
- WHEN the user imports or merges the configuration
- THEN missing keys are added and unknown producer metadata is preserved

### Scenario S2: Preserve an existing conflicting value

- GIVEN current and imported configurations assign different values to the same
  key
- WHEN the merge runs
- THEN the current value remains unchanged and the key path is reported as a
  conflict

### Scenario S3: Refuse a wrong value before writing

- GIVEN an imported configuration whose merge would leave a setting that loading the
  configuration refuses, such as an unsupported `missing_markers` or a wrong `wording` rule
- WHEN the user imports or merges it
- THEN one line names the source and the wrong setting, the exit code is 1 and `config.yml`
  keeps every byte
- AND the merged configuration is what is checked: a wording rule may name a tier that only
  the current configuration has, and a wrong value that conflicts with a current one is not
  written and is reported as a conflict

### Verification notes

- Method: core and CLI tests using compatible, conflicting, unknown, and malformed
  configuration inputs.
- Criteria: compatible keys merge, conflicts are complete and deterministic, and
  existing values are never silently overwritten.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
