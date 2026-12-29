---
type: SwRS
id: SwRS-OKFSCHEMA-OKFKB-004
uuid: c40f80b8-ba49-4ee6-998a-6791b4fe67da
title: Navigate knowledge-base evidence
description: The okfkb layer searches, reads, queries, and updates
  knowledge-base evidence.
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
- src/okf_schema/api.py
- src/okf_schema/okfkb/cli.py
- src/okf_schema/okfkb/navigate.py
tested_in_files:
- tests/test_kb_navigate.py
- tests/test_kb_update_dry_run.py
- tests/test_okf03_breaks.py
- tests/test_shipped_files.py
- tests/test_tutorial_okfkb.py
- tests/test_unreadable_files.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
documentation_files:
- docs/source/tutorials/okfkb-workflow.md
- docs/source/explanation/okfkb-choices.md
- docs/source/reference/kb-commands.md
agent_skill_files:
- skills/okfkb/SKILL.md
- skills/okfkb/references/lifecycle-and-taxonomy.md
- skills/okfkb/references/navigation-and-maintenance.md
example_files:
- docs/source/tutorials/okfkb-workflow.md
scenarios:
- id: S1
  title: Locate matching knowledge
- id: S2
  title: Query an absent target
- id: S3
  title: Print files that are not concepts without failing
- id: S4
  title: Print the breaks of OKF 0.3 without failing
- id: S5
  title: Navigate a knowledge base with a file that cannot be read
- id: S6
  title: Check or diff an update without writing
- id: S7
  title: Write UTF-8 to a redirected output
- id: S8
  title: Update a knowledge base with a name that is not valid Unicode
default_owner_email: gaetan@xeberon.net
---

## Navigate knowledge-base evidence

### Normative behavior

When a user navigates an `okfkb` bundle, the CLI SHALL expose deterministic
search, read, query, backlink, and managed-update operations over the bundle's
knowledge and evidence.

### Scenario S1: Locate matching knowledge

- GIVEN a bundle containing indexed knowledge documents
- WHEN the user searches or queries for a matching term or relationship
- THEN the CLI returns the matching documents in a stable, inspectable form

### Scenario S2: Query an absent target

- GIVEN a query that matches no known document or relationship
- WHEN the navigation command runs
- THEN the CLI reports an empty or not-found result without modifying the bundle

### Scenario S3: Print files that are not concepts without failing

- GIVEN a knowledge base that holds a Markdown annex with no frontmatter
- WHEN the user runs `okfkb validate`
- THEN the annex is reported as `W19`, the command exits 0 and the annex is left out
  of the indexes and relations; links to a deprecated document are rewritten by
  `okfkb update` to its `superseded_by` path, never to `replaced_by`

### Scenario S4: Print the breaks of OKF 0.3 without failing

- GIVEN a knowledge base with a warning among W25, W26, W27 and W28
- WHEN the user runs `okfkb validate` or `okfkb update`
- THEN the warning is printed and does not fail the command; the success line of
  `validate` counts the warnings that do not fail; any other warning, `W19` apart, fails
  `validate` and is counted alone; `update` exits as before

### Scenario S5: Navigate a knowledge base with a file that cannot be read

- GIVEN a knowledge base with a concept that is not UTF-8 or holds a value that cannot be read
- WHEN the user runs `okfkb search`, `read`, `query` or `get`, or `okfkb validate`
- THEN `search`, `read` and `query` print `E1` on standard error, give the results of the other
  files and exit 0; `get` on that file prints `E1` and no content and exits 1, and `get` on
  another file says nothing of it; `validate` reports `E1` and exits 1

### Scenario S6: Check or diff an update without writing

- GIVEN a knowledge base with a missing, stale or damaged index, or a link to a superseded
  concept
- WHEN the user runs `okfkb update` with `--check`, `--diff` or both, or calls
  `update_bundle` with `check` or `diff`
- THEN no file or folder is created, changed or removed; the index actions and warnings are
  those of the real run; `--check` names each index and file that would change and exits 1
  when an index, a link or a lint fix is pending, a skipped index apart, else 0, as after a
  real run that leaves no superseded chain; `--diff` shows the diff of each change and
  exits 0

### Scenario S7: Write UTF-8 to a redirected output

- GIVEN a knowledge base whose text holds characters that the default encoding of the
  output cannot write, an arrow or a CJK title on a redirected Windows output
- WHEN the user runs an `okfkb` command, as `okfkb` or as `okf-schema kb`
- THEN standard output and standard error are written as UTF-8 and the command exits as it
  does on a UTF-8 terminal
- AND a file name that is not valid Unicode is printed with its escape, on either output,
  instead of ending the command with an encoding error

### Scenario S8: Update a knowledge base with a name that is not valid Unicode

- GIVEN a knowledge base with a file or folder whose name is not valid Unicode
- WHEN the user runs `okfkb update`, `okf-schema index` or a validation
- THEN each `index.md` is written as UTF-8 and lists it, its name escaped in the text and
  percent-encoded in the link, and the link check finds the file
- AND a link rewritten to a superseding document of such a name, or a path that a finding
  suggests, is percent-encoded the same way

### Verification notes

- Method: automated navigation tests over a fixed multi-layer bundle.
- Criteria: expected documents and backlinks are returned consistently, and
  read-only navigation leaves the bundle unchanged.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFKB-001](../../strs/okfkb/StRS-OKFSCHEMA-OKFKB-001.md): Maintain trustworthy engineering knowledge
<!-- okf:links:end -->
