---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-007
uuid: bf73d43a-746b-49f9-816f-a56a03b9c374
title: Manage requirement lifecycle explicitly
description: When a confirmed archive or supersede operation is requested,
  okfreq SHALL apply the lifecycle transition without deleting the requirement
  and SHALL reject unconfirmed or unknown targets.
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
  title: Apply a confirmed lifecycle transition
- id: S2
  title: Reject an unsafe transition
default_owner_email: gaetan@xeberon.net
---

## Manage requirement lifecycle explicitly

### Normative behavior

When a confirmed archive or supersede operation is requested, okfreq SHALL apply the lifecycle transition without deleting the requirement and SHALL reject unconfirmed or unknown targets.

### Scenario S1: Apply a confirmed lifecycle transition

- GIVEN a known requirement and explicit confirmation
- WHEN archive or supersede is requested with one or more valid replacements where
  required
- THEN `okfreq` updates the lifecycle metadata (a superseded requirement records
  its first replacement as the path in `superseded_by` and every other one in its
  `replaced_by` list) while preserving the requirement document and stable UUID

### Scenario S2: Reject an unsafe transition

- GIVEN confirmation is absent, a requirement or replacement target is unknown, or a
  replacement is the target itself, is repeated or would make the supersession
  (`superseded_by` and `replaced_by`) cyclic
- WHEN a lifecycle command is invoked
- THEN the command exits unsuccessfully and leaves every requirement unchanged

### Verification notes

- Method: CLI lifecycle tests comparing files before and after each operation.
- Criteria: confirmed valid transitions preserve content and identity, while all
  rejected transitions perform no writes.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
