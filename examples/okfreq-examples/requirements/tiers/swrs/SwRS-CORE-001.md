---
type: SwRS
id: SwRS-CORE-001
uuid: 00000000-0000-4000-8000-000000000002
title: The export writes CSV output
description: When export is requested, the service SHALL write the report as CSV
  output.
project: OKFREQXMP
scope: Core
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
known_deviation: "RFC 4180, section 2: records end with LF, where the standard asks for CRLF."
derives_from:
- StRS-CORE-001
annotation_exemption: false
exemption_reason:
scenarios:
- id: S1
  title: Export selected rows
- id: S2
  title: Export an empty selection
derived_by: []
supersedes:
- SwRS-CORE-003
implemented_in_files:
- src/export.py
tested_in_files:
- tests/test_export.py
---

## The export writes CSV output

### Normative behavior

When export is requested, the service SHALL write the report as CSV output.

### Scenario S1 (nominal): Export selected rows

- GIVEN a report containing selected rows
- WHEN CSV export is requested
- THEN the service returns UTF-8 CSV with one record per selected row, each ended by LF

### Scenario S2 (boundary): Export an empty selection

- GIVEN a report with no selected rows
- WHEN CSV export is requested
- THEN the service returns an empty CSV document without failing

### Verification notes

<!-- Name the verification method, evidence, and boundaries. Do not claim
     coverage until implementation and test markers exist. -->

- Method: test
- Criteria: Automated tests compare exact CSV output for populated and empty inputs.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-CORE-001](../strs/StRS-CORE-001.md): A user exports a report
- Supersedes:
  - [SwRS-CORE-003](SwRS-CORE-003.md): The export writes TSV output
<!-- okf:links:end -->
