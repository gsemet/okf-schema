---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-002
uuid: 748d8368-376f-4e23-8f20-ff1d47620135
title: Author and validate requirements
description: The okfreq layer creates, validates, and manages requirement
  documents and lifecycle.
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
- src/okf_schema/data/requirements/guidelines/requirements.guidelines.md
- src/okf_schema/okfreq/core.py
tested_in_files:
- tests/test_okfreq.py
- tests/test_skill_resources.py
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
  title: Create a stakeholder requirement
- id: S2
  title: Create a software requirement
- id: S3
  title: Identify a requirement when reading its body
- id: S4
  title: Never reuse a requirement number
- id: S5
  title: Guide the form of a requirement
default_owner_email: gaetan@xeberon.net
---

## Author and validate requirements

### Normative behavior

When a user creates a native requirement, `okfreq` SHALL allocate a collision-safe
configured ID and UUID, validate its hierarchy, and write the tier-specific StRS
or SwRS authoring format without changing existing requirements. The number of an
ID that `okfreq move` retired or gave counts like any other.

### Scenario S1: Create a stakeholder requirement

- GIVEN a configured StRS level and scope
- WHEN the user runs `okfreq new strs` with normative behavior and stakeholder
  need
- THEN the CLI creates an StRS document containing an EARS expression, preserved
  user need, and a prompted rationale-and-constraints section
- AND when stakeholder need is omitted, the document retains a visible authoring
  placeholder instead of duplicating or inventing stakeholder intent

### Scenario S2: Create a software requirement

- GIVEN a configured SwRS level and a valid StRS parent
- WHEN the user runs `okfreq new swrs` with normative behavior and the parent ID
- THEN the CLI creates an SwRS document containing the parent link, normative EARS
  behavior, nominal and boundary scenarios, and verification prompts
- AND the CLI rejects a stakeholder `user_need` supplied to the SwRS tier

### Scenario S3: Identify a requirement when reading its body

- GIVEN a requirement title supplied during StRS or SwRS creation
- WHEN the scaffold is generated
- THEN the first Markdown heading repeats the frontmatter title verbatim,
  rather than using a generic EARS label

### Scenario S4: Never reuse a requirement number

- GIVEN requirements of a level and scope whose highest number is N, or a retired ID
  with a higher number recorded in `retired_ids`
- WHEN a requirement file is deleted or moved to another scope and the user runs
  `okfreq new` for that level and scope
- THEN the new ID uses one more than the highest number among existing and retired IDs,
  so a number freed by deletion is never handed out again

### Scenario S5: Guide the form of a requirement

- GIVEN the guideline that `okfreq init` installs
- WHEN an author reads it before writing or editing a requirement
- THEN it states the form of a requirement for each tier: title, statement, user
  need and rationale
- AND it states what a scope is and how to treat a published standard that the
  product relies on

### Verification notes

- Method: automated creation tests for both tiers, hierarchy failures, and ID
  allocation collisions and allocation after a deletion.
- Criteria: each created document validates, StRS and SwRS bodies use distinct
  formats, missing StRS intent remains explicit, tier-inappropriate fields are
  rejected, and failed creation leaves existing documents unchanged.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
