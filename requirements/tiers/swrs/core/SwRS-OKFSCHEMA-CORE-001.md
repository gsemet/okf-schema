---
type: SwRS
id: SwRS-OKFSCHEMA-CORE-001
uuid: 7778d823-a430-4cc8-948c-ae3b3e080da8
title: Validate generic OKF bundles
description: The generic okf-schema layer validates and manages ordinary OKF
  bundles.
project: okf-schema
scope: core
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
known_deviation: '§5.1: two `sources` entries with the same `id` are an error (E8). OKF does not state this rule.'
derives_from:
- StRS-OKFSCHEMA-CORE-001
annotation_exemption: false
exemption_reason:
derived_by: []
implemented_in_files:
- src/okf_schema/_internal/markdown.py
- src/okf_schema/_internal/reading.py
- src/okf_schema/_internal/utils.py
- src/okf_schema/api.py
- src/okf_schema/cli.py
- src/okf_schema/schemas/__init__.py
- src/okf_schema/validator.py
tested_in_files:
- tests/test_api.py
- tests/test_cli_core.py
- tests/test_internal.py
- tests/test_okf03_breaks.py
- tests/test_okf03_lint_output.py
- tests/test_okf03_rules.py
- tests/test_unreadable_files.py
- tests/test_validator.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
scenarios:
- id: S1
  title: Validate a conforming bundle
- id: S2
  title: Reject an invalid document
- id: S3
  title: Accept portable bundle contents
- id: S4
  title: Report broken links in index and log files
- id: S5
  title: Apply the declared OKF version
- id: S6
  title: Leave files that are not concepts out of the relations
- id: S7
  title: Accept the single-item and empty forms of a value
- id: S8
  title: Apply one rule set to every validation command
- id: S9
  title: Say what to change in every finding
- id: S10
  title: Warn about the breaks of OKF 0.3 that no other finding names
- id: S11
  title: Report a file that cannot be read
default_owner_email: gaetan@xeberon.net
---

## Validate generic OKF bundles

### Normative behavior

When a user invokes a generic `okf-schema` validation or management command, the
CLI SHALL apply the configured OKF schemas and bundle rules deterministically and
report actionable results without silently changing authored content. The tool
targets OKF 0.3 and still reads bundles of OKF 0.2, OKF 0.1 and no declared version.

### Scenario S1: Validate a conforming bundle

- GIVEN an OKF bundle whose documents satisfy their declared schemas
- WHEN the user runs the validation command
- THEN the command reports no validation errors and exits successfully

### Scenario S2: Reject an invalid document

- GIVEN an OKF document with missing or invalid required metadata
- WHEN the user runs the validation command
- THEN the command identifies the invalid document and exits unsuccessfully

### Scenario S3: Accept portable bundle contents

- GIVEN an OKF bundle containing conforming concept documents at its root or in
  subdirectories and non-Markdown files referenced as attachments
- WHEN the user runs the validation command
- THEN the concept documents are validated at either location and the
  non-Markdown attachments do not produce document validation errors

### Scenario S4: Report broken links in index and log files

- GIVEN an `index.md` and a `log.md` that each hold a broken relative link, and a
  concept that links `a.md#part` and `my%20file.md` to existing files
- WHEN the user runs the validation command
- THEN a W2 warning names the index link and the log link as written, and neither
  the anchored nor the percent-encoded link is reported

### Scenario S5: Apply the declared OKF version

- GIVEN a bundle whose root `index.md` declares `okf_version` `"0.3"`, `"0.2"`,
  `"0.1"`, no version, or a version the tool does not know (`0.4`, `1.0`, `banana`)
- WHEN the user runs `validate`, or `validate-md` with `--bundle-root`
- THEN a `0.3` bundle gets the 0.3 rules; an older bundle or one with no version
  differs in three ways only (a `sources[].resource` is also looked for from the bundle
  root without a finding, the other path fields are not checked, and W21 and W22 do
  not cover an unreadable date or a generated block without `by`); an unknown version
  gets the 0.3 rules and one W24 on the root `index.md` that names the value, the known
  versions and the suggestion `okf_version: "0.3"`; W24 alone exits 0, and exits 1 with
  `--strict`; an unquoted `okf_version: 0.3` is the version `"0.3"`

### Scenario S6: Leave files that are not concepts out of the relations

- GIVEN a Markdown file with no frontmatter, or whose frontmatter has no `type`, such
  as a README, an `AGENTS.md` or a changelog kept in the bundle
- WHEN the user runs `validate`, `list`, `search`, `graph`, `backlinks`, `index`,
  `lint`, `stats` or `okfkb validate`
- THEN `validate` gives it warning W19 and no other check (so no W2, W4 or schema
  finding), except W26 for a frontmatter line that is not exactly `---`, the other
  commands leave it out of their results, `lint` and `okfkb update` leave its bytes
  unchanged and add no link to it, a concept may link to it, `show` still prints it,
  `okf-schema validate --strict` fails on W19 and `okfkb validate` prints it without
  failing

### Scenario S7: Accept the single-item and empty forms of a value

- GIVEN a `sources`, `verified` or `tags` value written as one mapping or one text
  instead of a list, or a `null`, `""` or `[]` value for an optional field
- WHEN the user runs the validation command
- THEN the single item counts as a list of one (a text `tags` is one tag, never split
  at commas), a null, empty text or empty list counts as an absent value, and a
  nested list in the frontmatter is accepted

### Scenario S8: Apply one rule set to every validation command

- GIVEN documents that are unparseable or not a mapping (E1), have no frontmatter or no
  `type` (W19), a `sources` item with no resource (W20), two `sources` items with the
  same id (E8), a `verified` event with no `by` or `at` (W21), or a `generated` block
  with no `at` (W3) or no `by` (W22)
- WHEN the user runs `validate` or `validate-md`
- THEN both commands give the same codes; E2, E5, E6, E7 and E9 are never reported

### Scenario S9: Say what to change in every finding

- GIVEN a concept that fails its schema (E4), has no `title` (W1), a broken link (W2),
  no schema file for its `type` (W6), a block list `lint` leaves alone (W7), a
  directory with no `index.md` (W4), a `sources` id that is not a `source_id` (W12) or
  an actor in no valid form (W10)
- WHEN the user runs `validate`, `validate-md`, `lint` or `okfkb update`
- THEN each finding names the field, the value found, the rule, and the change to make
  (an E4 reads `[field] message. Found: VALUE. Rule (schema 'T'): ... Fix: ...`), a W7
  on `sources`, `verified` or `parameters` gives the inline form to write by hand, and
  `lint` and `okfkb update` print every error and warning they did not fix

### Scenario S10: Warn about the breaks of OKF 0.3 that no other finding names

- GIVEN a root `index.md` whose frontmatter cannot be read (invalid YAML, a duplicate
  key, not a mapping, a date that does not exist, a block never closed, a byte order
  mark), a frontmatter line that is not exactly `---`, an `index.md` of a folder with
  concepts that has no section of links, or a `log.md` with entries and no date heading
- WHEN the user runs `validate`, `validate-md` or `lint`
- THEN each command that reads the file prints W25, W26, W27 or W28 with the fix
  (`validate-md` gives W25 once when `--bundle-root` names the bundle, and never W27 or
  W28), no command prints a traceback, W25 never comes with W24 and W28 never comes with
  W5; `validate` exits 0 for these warnings alone and 1 with `--strict`, its last line
  does not call the bundle conformant, `lint` rewrites nothing for them, and a bundle
  that `init` creates gets none

### Scenario S11: Report a file that cannot be read

- GIVEN a `.md` file that is not valid UTF-8 (a concept, an `index.md` or a `log.md`), or a
  concept whose frontmatter holds a value that cannot be read, such as the date `2026-13-45`
- WHEN the user runs `validate`, `validate-md` or `lint`, or a Python function reads the bundle
- THEN one `E1` names the file and the fix, with the line and byte of the first byte that cannot
  be decoded or the problem of the parser; a file that is not UTF-8 gets no other finding; the
  other files are still checked, no traceback is printed, no encoding is guessed, `validate`
  exits 1 and the Python functions raise neither `UnicodeDecodeError` nor `ValueError`;
  `show_bundle` keeps `UnicodeDecodeError`

### Verification notes

- Method: automated CLI and API tests using valid and invalid bundle fixtures.
- Criteria: results and exit status are deterministic, and validation leaves
  fixture content unchanged.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-CORE-001](../../strs/core/StRS-OKFSCHEMA-CORE-001.md): Validate OKF bundle structures
<!-- okf:links:end -->
