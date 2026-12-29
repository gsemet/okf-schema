---
type: SwRS
id: SwRS-OKFSCHEMA-OKFKB-002
uuid: 56c42668-10b7-4119-a083-1d257fd94b0d
title: Scaffold and install knowledge bases
description: The okfkb layer scaffolds knowledge bases with type-aligned tier
  folders and installs their supporting guidance.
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
- src/okf_schema/okfkb/install.py
- src/okf_schema/okfkb/patterns.py
- src/okf_schema/okfkb/scaffold.py
- src/okf_schema/skill_installer.py
tested_in_files:
- tests/test_integration.py
- tests/test_kb_cli.py
- tests/test_kb_install.py
- tests/test_kb_scaffold.py
- tests/test_shipped_files.py
- tests/test_skill_installer.py
depends_on: []
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
scenarios:
- id: S1
  title: Scaffold a new knowledge base
- id: S2
  title: Install into existing content
- id: S3
  title: Declare the targeted OKF version
- id: S4
  title: Ship schemas that follow OKF 0.3 supersession and provenance
- id: S5
  title: Scaffold a knowledge base that is up to date
default_owner_email: gaetan@xeberon.net
---

## Scaffold and install knowledge bases

### Normative behavior

When a user initializes or installs an `okfkb` knowledge base, the CLI SHALL
create the configured bundle structure and supporting agent guidance without
overwriting existing authored files.

### Scenario S1: Scaffold a new knowledge base

- GIVEN an empty target directory
- WHEN the user initializes an `okfkb` knowledge base
- THEN the target contains the required schemas, type-aligned layer
  directories, indexes, and guidance needed for subsequent knowledge
  operations, including `playbooks/` for `Playbook` documents
  and shared `x-okf-link` annotations: `links`/`backlinks` string items use
  `bundle-relative`/`plain`, while `derived_from`/`derives_to` string items use
  `bundle-relative-stem`/`plain`

### Scenario S2: Install into existing content

- GIVEN a target containing authored files
- WHEN supporting `okfkb` guidance is installed
- THEN existing authored files remain unchanged and only missing managed assets
  are added

### Scenario S3: Declare the targeted OKF version

- GIVEN an empty target directory
- WHEN the user initializes an `okfkb` knowledge base
- THEN the root `index.md` declares `okf_version: "0.3"`

### Scenario S4: Ship schemas that follow OKF 0.3 supersession and provenance

- GIVEN the knowledge-base schemas shipped with the package
- WHEN a user scaffolds a knowledge base
- THEN `superseded_by` is declared as one path (a string) and `replaced_by` as a
  list, and `generated` and `verified` entries need neither `by` nor `at` from the
  schema, so an incomplete entry is reported as a warning and never as `E4`

### Scenario S5: Scaffold a knowledge base that is up to date

- GIVEN a target directory that holds no concept
- WHEN the user initializes an `okfkb` knowledge base, with `okfkb init` or
  `okf-schema init --pattern kb`
- THEN the root `index.md` holds its marked zone, `okfkb update --check` exits 0 and
  `okfkb update` leaves `index.md` as it is
- AND over a directory that holds concepts, with `--force`, the zone and the other indexes
  are left to the next `okfkb update`

### Verification notes

- Method: automated scaffold and installation tests in temporary directories.
- Criteria: a fresh bundle validates, and installation preserves pre-existing
  file bytes.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFKB-001](../../strs/okfkb/StRS-OKFSCHEMA-OKFKB-001.md): Maintain trustworthy engineering knowledge
<!-- okf:links:end -->
