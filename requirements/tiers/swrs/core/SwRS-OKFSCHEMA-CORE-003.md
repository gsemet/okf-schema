---
type: SwRS
id: SwRS-OKFSCHEMA-CORE-003
uuid: f2a61c68-7d76-4d47-aef2-8b191e2ad003
title: Normalize bundle formatting
description: When formatting or linting is requested, okf-schema SHALL normalize
  supported frontmatter and Markdown while writing again only the lines it changes,
  preserving comments, semantic values, nested lists and authored content, and
  SHALL print every error and every warning it did not fix.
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
- src/okf_schema/_internal/yaml.py
- src/okf_schema/api.py
- src/okf_schema/cli.py
- src/okf_schema/formatter.py
tested_in_files:
- tests/test_api.py
- tests/test_cli_core.py
- tests/test_formatter.py
- tests/test_okf03_lint_output.py
- tests/test_unreadable_files.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
scenarios:
- id: S1
  title: Normalize supported content
- id: S2
  title: Preview without writing
- id: S3
  title: Unchanged values keep their bytes
- id: S4
  title: A nested list keeps its structure
- id: S5
  title: Lint prints what it leaves
- id: S6
  title: Leave a file that cannot be read
default_owner_email: gaetan@xeberon.net
---

## Normalize bundle formatting

### Normative behavior

When formatting or linting is requested, okf-schema SHALL normalize supported frontmatter and Markdown while writing again only the lines it changes, preserving comments, semantic values, nested lists and authored content, and SHALL print every error and every warning it did not fix.

### Scenario S1: Normalize supported content

- GIVEN a bundle containing supported but non-canonical frontmatter or whitespace
- WHEN formatting or linting is applied
- THEN the resulting document uses canonical formatting while retaining its
  semantic values, comments, links, and Markdown body

### Scenario S2: Preview without writing

- GIVEN a document that would be changed by normalization
- WHEN the operation runs in check or diff mode
- THEN the command reports the pending change and leaves the document unchanged

### Scenario S3: Unchanged values keep their bytes

- GIVEN a document whose frontmatter has quoted values, uneven spacing, folded
  long texts, number and date forms, comments and a block list
- WHEN `lint`, `okfkb update`, or `okfreq update-coverage` changes one key
- THEN only the lines of that top-level key are written again, every other
  frontmatter line keeps its exact bytes, and a second run changes nothing

### Scenario S4: A nested list keeps its structure

- GIVEN a list that holds lists, under any key including `tags`
- WHEN formatting or linting is applied
- THEN an inline list keeps its bytes, a block list becomes inline with the same
  nesting, and no list is flattened

### Scenario S5: Lint prints what it leaves

- GIVEN a bundle with errors and warnings that normalization cannot fix
- WHEN `okf-schema lint` or `okfkb update` runs, with or without `--check` or
  `--diff`
- THEN it prints every error and every warning of `validate` on the bundle it
  leaves, or on the files as they are when nothing is written, each naming the
  file, the field, the value, the rule and the change to make, and the exit codes
  do not depend on what is printed except for the refusal of a bundle (exit 2)

### Scenario S6: Leave a file that cannot be read

- GIVEN a `.md` file that is not UTF-8 or holds a value that cannot be read
- WHEN `lint` or `okfkb update` runs, with or without `--check` or `--diff`
- THEN the file keeps its bytes, the other files are normalized, `E1` names the file, and the
  exit code is the one of the same run on a file with invalid YAML

### Verification notes

- Method: formatter, API, and CLI regression tests.
- Criteria: normalized output is idempotent, preservation-sensitive content is
  retained byte for byte outside the changed keys, preview modes perform no
  writes, and the printed findings match `validate`.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-CORE-002](../../strs/core/StRS-OKFSCHEMA-CORE-002.md): Maintain and inspect OKF bundles
<!-- okf:links:end -->
