---
type: StRS
id: StRS-CORE-001
uuid: 00000000-0000-4000-8000-000000000001
title: A user exports a report
description: When export is requested, the reporting capability SHALL provide a
  portable report.
project: OKFREQXMP
scope: Core
req_lifecycle: proposed
status: stable
origin: native
tier: StRS
derives_from: []
user_need: Users need a portable report for offline review.
scenarios:
- id: S1
  title: Export selected rows for offline review
derived_by:
- SwRS-CORE-001
- SwRS-CORE-002
- SwRS-CORE-003
tested_in_files:
- tests/test_export.py
accepted_in_files:
- tests/test_acceptance_export.py
---

## A user exports a report

### Normative behavior

When export is requested, the reporting capability SHALL provide a portable report.

### Main paths

#### Path S1: Export selected rows for offline review

1. The user selects the rows to review and requests the export.
2. The user opens the resulting CSV report offline and finds exactly the selected rows.

### Preserved stakeholder intent

## User Need

Users need a portable report for offline review.

### Use case diagram

```mermaid
flowchart LR
  user([User]) --> select[Select rows]
  select --> export[Request the export]
  export --> report[CSV report]
```

### Rationale and constraints

<!-- Record stakeholder constraints, exclusions, or decisions that shape the
     outcome. Remove this section when there are none. -->

- The report must remain usable offline and the requirement does not prescribe a specific portable format.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derived by:
  - [SwRS-CORE-001](../swrs/SwRS-CORE-001.md): The export writes CSV output
  - [SwRS-CORE-002](../swrs/SwRS-CORE-002.md): The Rust export formats CSV rows
  - [SwRS-CORE-003](../swrs/SwRS-CORE-003.md): The export writes TSV output
<!-- okf:links:end -->
