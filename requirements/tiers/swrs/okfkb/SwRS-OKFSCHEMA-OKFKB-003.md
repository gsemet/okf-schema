---
type: SwRS
id: SwRS-OKFSCHEMA-OKFKB-003
uuid: bcc27c4b-6b64-454b-900e-3e0e5f37d830
title: Capture immutable knowledge findings
description: The okfkb layer records one immutable empirical Finding per capture
  operation.
project: okf-schema
scope: okfkb
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
derives_from:
- StRS-OKFSCHEMA-OKFKB-001
annotation_exemption: false
exemption_reason:
derived_by: []
implemented_in_files:
- src/okf_schema/okfkb/cli.py
- src/okf_schema/okfkb/finding.py
tested_in_files:
- tests/test_kb_finding.py
- tests/test_tutorial_okfkb.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
documentation_files:
- docs/source/tutorials/okfkb-workflow.md
- docs/source/explanation/okfkb-choices.md
- docs/source/reference/kb-commands.md
- docs/spec/okf-kb.md
- docs/source/specifications/okf-kb.md
agent_skill_files:
- skills/okfkb/SKILL.md
- skills/okfkb/references/lifecycle-and-taxonomy.md
- skills/okfkb/references/navigation-and-maintenance.md
example_files:
- docs/source/tutorials/okfkb-workflow.md
scenarios:
- id: S1
  title: Record one finding
- id: S2
  title: Preserve earlier evidence
default_owner_email: gaetan@xeberon.net
---

## Capture immutable knowledge findings

### Normative behavior

When a user records an empirical observation, the `okfkb` CLI SHALL create one
new immutable Finding containing the supplied observation context and provenance.

### Scenario S1: Record one finding

- GIVEN a valid knowledge bundle and observation metadata
- WHEN the user invokes the finding-recording command once
- THEN exactly one new Finding document is created with a unique identity and the
  supplied evidence context

### Scenario S2: Preserve earlier evidence

- GIVEN a bundle containing existing Finding documents
- WHEN another observation is recorded
- THEN the existing Finding documents remain unchanged and the new observation is
  stored as a separate Finding

### Verification notes

- Method: automated tests that compare the bundle before and after captures.
- Criteria: each successful capture adds one valid Finding and does not rewrite
  existing findings.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFKB-001](../../strs/okfkb/StRS-OKFSCHEMA-OKFKB-001.md): Maintain trustworthy engineering knowledge
<!-- okf:links:end -->
