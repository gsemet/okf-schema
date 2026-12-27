---
type: SwRS
id: SwRS-CORE-003
uuid: 00000000-0000-4000-8000-000000000004
title: The export writes TSV output
description: When export is requested, the service SHALL write the report as
  tab-separated output.
project: OKFREQXMP
scope: Core
req_lifecycle: superseded
status: deprecated
origin: native
tier: SwRS
derives_from:
- StRS-CORE-001
annotation_exemption: false
exemption_reason:
scenarios:
- id: S1
  title: Write tab-separated output
- id: S2
  title: Export an empty selection as TSV
superseded_by: /swrs/SwRS-CORE-001.md
derived_by: []
implemented_in_files: []
tested_in_files: []
---

## The export writes TSV output

### Normative behavior

When export is requested, the service SHALL write the report as tab-separated output.

### Scenario S1 (nominal): Write tab-separated output

- GIVEN a report containing selected rows
- WHEN TSV export is requested
- THEN the service returns tab-separated text with one record per selected row

### Scenario S2 (boundary): Export an empty selection as TSV

- GIVEN a report with no selected rows
- WHEN TSV export is requested
- THEN the service returns an empty document without failing

### Verification notes

<!-- Name the verification method, evidence, and boundaries. Do not claim
     coverage until implementation and test markers exist. -->

- Method: test
- Criteria: No test: the behaviour is retired and replaced by SwRS-CORE-001.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-CORE-001](../strs/StRS-CORE-001.md): A user exports a report
- Superseded by:
  - [SwRS-CORE-001](SwRS-CORE-001.md): The export writes CSV output
<!-- okf:links:end -->
