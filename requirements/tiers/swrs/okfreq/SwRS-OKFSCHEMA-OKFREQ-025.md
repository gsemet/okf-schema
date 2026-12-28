---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-025
uuid: c374b78c-2d42-4637-8cbb-9a1f16ec56df
title: Purge retired requirements
description: When okfreq purge is run with --yes, okfreq SHALL delete every
  superseded or deprecated requirement of the chosen scopes that no staying
  requirement and no marker cites, retire their IDs, record what replaces each
  one, and leave the project unchanged on any refusal or failure.
project: okf-schema
scope: okfreq
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
derives_from:
- StRS-OKFSCHEMA-OKFREQ-001
relates_to:
- SwRS-OKFSCHEMA-OKFREQ-007
- SwRS-OKFSCHEMA-OKFREQ-011
annotation_exemption: false
exemption_reason:
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project preflight
  pass.
documentation_files:
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-frontmatter.md
- docs/source/explanation/okfreq-choices.md
- docs/source/how-to/okfreq-build-requirement-base.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
- src/okf_schema/data/requirements/guidelines/requirements.guidelines.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/README.md
scenarios:
- id: S1
  title: Preview a purge
- id: S2
  title: Purge the retired requirements
- id: S3
  title: Refuse a purge
- id: S4
  title: Leave the project whole on a failure
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/move.py
- src/okf_schema/okfreq/purge.py
tested_in_files:
- tests/test_examples.py
- tests/test_okfreq_purge.py
default_owner_email: gaetan@xeberon.net
---

## Purge retired requirements

### Normative behavior

When `okfreq purge --yes` is run, `okfreq` SHALL delete every superseded or deprecated
requirement of the chosen scopes, add its ID to `retired_ids`, and record in a mapping
file the requirement in force that replaces it or `null`. While a requirement that stays
or a marker of the configured source and test directories cites one of them, `okfreq`
SHALL refuse and change no file.

A requirement cites another through a relation field, any other frontmatter text, its body
with or without `#S<n>`, or a link to the file. The generated `derived_by`, `supersedes`
and Links section, `external_id`, `external_url` and web addresses cite nothing, and IDs
in other files of the project are listed, not changed. The replacement is the end of the
`superseded_by` chain; `replaced_by` is shown, never followed. Draft, proposed, approved,
archived and project-defined lifecycles are never purged.

### Scenario S1: Preview a purge

- GIVEN a project with superseded and deprecated requirements that nothing cites
- WHEN the user runs `okfreq purge` without `--yes`
- THEN `okfreq` writes no file, exits 0 and prints each requirement to delete with its
  replacement and file, the requirements whose generated fields change and the IDs cited
  elsewhere
- AND with nothing to purge it prints one line that says so, with or without `--yes`
- AND when a folder of the source or test directories is an absolute path outside the
  project, the report says once, with or without `--yes`, that it is not scanned, without
  its path
- AND with a case-insensitive `markers.id_pattern`, a marker or another mention that names a
  requirement to delete in another letter case is listed and does not block the purge

### Scenario S2: Purge the retired requirements

- GIVEN a purge that would be accepted, for every scope or for one with `--scope`
- WHEN the user runs it with `--yes`
- THEN the files are deleted, the IDs are in `retired_ids` and never given again, the
  requirements that stay lose only the purged IDs from their generated fields, one log
  entry and a mapping file record the purge, and the trace check finds nothing lost
- AND a list written with leading commas gets no line that holds only a comma

### Scenario S3: Refuse a purge

- GIVEN a citation or a marker of a requirement to delete, an unknown scope, a broken or
  circular `superseded_by` chain, an existing mapping file or a file outside the project
- WHEN the user runs the command, with or without `--yes`
- THEN `okfreq` names every problem on standard error and changes no file, with exit code 1

### Scenario S4: Leave the project whole on a failure

- GIVEN a write or a deletion that fails, a trace check that finds a difference or an
  interruption with Ctrl-C while the purge writes
- WHEN the command stops
- THEN every file has its former content and the message gives the reason and that nothing
  was changed
- AND a file that cannot be put back is named with the copy that holds its former content
- AND when the folder of copies cannot be removed once the project is whole, after a success
  or a failure, the result and the exit code are kept and one warning on standard error names
  the folder
- AND after a killed process, a second purge finishes the work

### Verification notes

- Method: automated command tests on prepared projects, fault injection at each write,
  and the showcase.
- Criteria: previews and refusals leave every byte unchanged; a completed purge passes
  `okfreq validate`, `update-coverage --check` and `lint --check` once the generated
  fields are refreshed. A process killed from outside restores nothing.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
- Relates to:
  - [SwRS-OKFSCHEMA-OKFREQ-007](SwRS-OKFSCHEMA-OKFREQ-007.md): Manage requirement lifecycle explicitly
  - [SwRS-OKFSCHEMA-OKFREQ-011](SwRS-OKFSCHEMA-OKFREQ-011.md): Retire a draft requirement permanently
<!-- okf:links:end -->
