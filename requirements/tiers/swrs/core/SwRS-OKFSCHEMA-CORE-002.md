---
type: SwRS
id: SwRS-OKFSCHEMA-CORE-002
uuid: b2e69880-facf-4ee7-bb06-6bdeb27804af
title: Create bundles and concepts
description: When a user initializes a bundle or creates a concept, okf-schema
  SHALL create the requested structure and metadata without overwriting an
  existing target.
project: okf-schema
scope: core
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
derives_from:
- StRS-OKFSCHEMA-CORE-002
annotation_exemption: false
exemption_reason:
derived_by: []
implemented_in_files:
- src/okf_schema/cli.py
tested_in_files:
- tests/test_cli_core.py
- tests/test_okf03_rules.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
scenarios:
- id: S1
  title: Initialize and author content
- id: S2
  title: Reject an existing target
- id: S3
  title: Declare the targeted OKF version
- id: S4
  title: Offer the OKF 0.3 provenance fields in the starter schema
- id: S5
  title: Record the provenance of a new concept and remind the author
default_owner_email: gaetan@xeberon.net
---

## Create bundles and concepts

### Normative behavior

When a user initializes a bundle or creates a concept, okf-schema SHALL create the requested structure and metadata without overwriting an existing target.

### Scenario S1: Initialize and author content

- GIVEN a target path that does not contain the requested bundle or concept
- WHEN the user runs `okf-schema init` or `okf-schema new`
- THEN the CLI creates valid bundle metadata or a concept document with the
  requested type, title, and relative location

### Scenario S2: Reject an existing target

- GIVEN the destination bundle or concept already exists
- WHEN the same creation command is requested without an explicit supported
  overwrite mode
- THEN the command exits unsuccessfully and preserves the existing target

### Scenario S3: Declare the targeted OKF version

- GIVEN an empty target for `okf-schema init`
- WHEN the command creates the bundle
- THEN the root `index.md` declares `okf_version: "0.3"`

### Scenario S4: Offer the OKF 0.3 provenance fields in the starter schema

- GIVEN an empty target for `okf-schema init`
- WHEN the command creates the bundle
- THEN `_schema/_base.schema.yaml` describes `generated` (with `by` and `at`),
  `verified`, `status`, `stale_after` and `sources`, each with a description, and
  no longer describes the superseded `timestamp`
- AND no key inside these fields is required, a missing or empty `generated.by`, a
  date without a time and a single mapping in place of a list are accepted, and
  only `status` is limited to `draft`, `stable` and `deprecated`, so that another
  value is an error for the types whose schema refers to the base schema

### Scenario S5: Record the provenance of a new concept and remind the author

- GIVEN a path where `okf-schema new` can create a concept, in a bundle of any
  declared version
- WHEN the user runs the command
- THEN the concept has a `generated` block whose `at` is the current UTC time as
  `YYYY-MM-DDTHH:MM:SSZ` and whose `by` is the empty string, never a name
- AND the command exits 0 and prints one warning on standard error, with the
  path, that `generated.by` is empty, which `--quiet` keeps, and which a refusal
  of an existing file does not print
- AND `okf-schema validate` reports W22 for the file in a 0.3 bundle, and no W3,
  until `by` is set

### Verification notes

- Method: CLI tests in temporary directories.
- Criteria: created bundles validate, requested metadata is present, and existing
  targets remain byte-for-byte unchanged after rejection.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-CORE-002](../../strs/core/StRS-OKFSCHEMA-CORE-002.md): Maintain and inspect OKF bundles
<!-- okf:links:end -->
