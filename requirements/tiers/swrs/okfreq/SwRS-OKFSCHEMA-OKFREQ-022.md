---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-022
uuid: 4b31a854-c1de-4bf0-8b8d-f054064306c3
title: Move a requirement to another scope
description: When okfreq move is run with --yes for one requirement or a mapping
  of requirements to scopes, okfreq SHALL give each the next ID of its target
  scope, carry every reference and marker to it, retire the old ID, and leave
  the project unchanged on any failure.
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
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
documentation_files:
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-frontmatter.md
- docs/source/explanation/okfreq-choices.md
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
  title: Move one requirement
- id: S2
  title: Move many requirements at once
- id: S3
  title: Preview a move
- id: S4
  title: Refuse a move
- id: S5
  title: Leave the project whole on a failure
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/move.py
tested_in_files:
- tests/test_okfreq_cli.py
- tests/test_okfreq_move.py
default_owner_email: gaetan@xeberon.net
---

## Move a requirement to another scope

### Normative behavior

When `okfreq move ID --scope SCOPE --yes` or `okfreq move --from FILE --yes` is run,
`okfreq` SHALL give each named requirement the next ID of its target scope, with the
tier unchanged and counting existing and retired IDs, keep its UUID, text, lifecycle
and approval, carry every reference to it, retire the old ID, and leave the project
unchanged on any failure.

The references carried are the relation fields, `superseded_by`, whole IDs in free
frontmatter text and requirement bodies, links and schema-resolved paths, and the
markers of the configured source and test directories with their `#S<n>` fragments.
`external_id`, `external_url`, web addresses and the history of `tiers/log.md` stay.
IDs found in other files of the project are listed, not changed. With a
`markers.id_pattern` that reads any letter case, a marker that names a moved ID in another
case is carried too, and any other mention in another case is listed.

### Scenario S1: Move one requirement

- GIVEN a requirement and a configured scope whose ID stem its ID does not have
- WHEN the user runs `okfreq move` with that scope and `--yes`
- THEN the requirement is in the folder of the scope under its new ID, its references
  and markers name the new ID, the old ID is in `retired_ids`, the log and a mapping
  file record both IDs, and the trace check finds nothing lost
- AND every other byte of a source or test file is kept, and an approved requirement
  stays approved by the same owner at the same time
- AND with a case-insensitive `markers.id_pattern`, a marker that names the old ID in another
  letter case gets the new ID and the trace check accepts it, any other mention in another
  case is listed as written and not changed, and a text that is exactly the ID of another
  requirement is left to that requirement

### Scenario S2: Move many requirements at once

- GIVEN a JSON or YAML mapping of requirement ID to scope, with requirements that cite
  one another
- WHEN the user moves them with `--from`
- THEN the numbers follow the order of the file, all replacements apply at once, and one
  refused entry leaves the whole project unchanged

### Scenario S3: Preview a move

- GIVEN a move that would be accepted
- WHEN the user runs it without `--yes`
- THEN `okfreq` writes no file, exits 0 and prints the new IDs and files, the
  requirements that name a moved one with the approved ones that cite it marked, the
  markers per file, the IDs cited elsewhere and a change of owner of an approved
  requirement
- AND it says, each only when there is one and again with `--yes`, that a folder of the
  source or test directories outside the project is not scanned, without its path; each
  `W008` warning that `okfreq validate` gives only after the move; and each reference
  definition whose path should change and is not computed again, with its file and line

### Scenario S4: Refuse a move

- GIVEN an unknown ID or scope, a requirement already in the scope, an approval that the
  target scope cannot hold, a new ID that markers cannot use or already name, an existing
  file in the way, a file outside the project, or a bulk file that cannot be used
- WHEN the user runs the command, with or without `--yes`
- THEN `okfreq` names every problem on standard error and changes no file, with exit code
  1 for a refusal and 2 for a usage error or an unusable bulk file
- AND with an empty `scopes:` key the unknown scope is refused in the same way, saying that
  `config.yml` has none

### Scenario S5: Leave the project whole on a failure

- GIVEN a write that fails, a trace check that finds a difference or an interruption with
  Ctrl-C while the move writes
- WHEN the command stops
- THEN every file has its former content, created files and folders are removed, and the
  message gives the reason and that nothing was changed
- AND a file that cannot be put back is named with the copy that holds its former content
- AND when the folder of copies cannot be removed once the project is whole, after a success
  or a failure, the result and the exit code are kept and one warning on standard error names
  the folder

### Verification notes

- Method: automated command tests on prepared projects, fault injection at each write,
  and the showcase.
- Criteria: previews and refusals leave every byte unchanged; a completed move passes
  `okfreq validate`, `update-coverage --check` and `lint --check` once the generated
  fields are refreshed. A process killed from outside is not covered: it restores
  nothing.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
