---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-023
uuid: 561c6e30-f319-41ed-91a5-58e8a61b804e
title: Report the standard a scope follows and its known deviations
description: When config.yml gives a scope a follows entry, okfreq SHALL report
  that standard with the known_deviation of each requirement of the scope that
  is not retired in every report format.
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
documentation_files:
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-frontmatter.md
- docs/source/reference/okfreq-report-formats.md
- docs/source/reference/okfreq-cli.md
- docs/source/how-to/okfreq-embed-report.md
- docs/source/specifications/okf-rec.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq/references/embedding.md
- skills/okfreq-setup/SKILL.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/README.md
scenarios:
- id: S1
  title: Show the standard and its deviations in every report
- id: S2
  title: Change nothing without a standard or a deviation
- id: S3
  title: Warn about a deviation in a scope without a standard
- id: S4
  title: Refuse a wrong value
- id: S5
  title: Leave retired requirements out
- id: S6
  title: Keep the text of a project as text
- id: S7
  title: Add a deviation to an approved requirement
- id: S8
  title: Teach the two fields in the shipped guidance
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/core.py
- src/okf_schema/okfreq/html_common.py
- src/okf_schema/okfreq/html_manifest.py
- src/okf_schema/okfreq/html_pages.py
- src/okf_schema/okfreq/html_single.py
tested_in_files:
- tests/test_examples.py
- tests/test_okfreq_conformance.py
- tests/test_project_contract.py
- tests/test_skill_resources.py
default_owner_email: gaetan@xeberon.net
---

## Report the standard a scope follows and its known deviations

### Normative behavior

When config.yml gives a scope a follows entry, okfreq SHALL report that standard with the known_deviation of each requirement of the scope that is not retired in every report format.

`follows` is a mapping with a `name`, and optionally a `version` and a `url`.
`known_deviation` is a field of a requirement: where its behaviour differs from that
standard, in inline Markdown. okfreq reports what the project wrote; it does not read the
standard and does not prove conformance.

### Scenario S1: Show the standard and its deviations in every report

- GIVEN a scope with `follows` that has at least one requirement, one of them with a
  `known_deviation`
- WHEN `okfreq generate-report` writes the JSON, Markdown, one-page, site and chunks reports
- THEN each report names the standard with its version, linked when `url` is given, says
  `1 known deviation`, `N known deviations` or `no known deviation`, and lists each
  deviation with the ID and the title of its requirement
- AND the JSON report holds them in `conformance`, the manifest in the `follows` and
  `known_deviations` keys of the scope, the area page in a section, the page of the
  requirement under `Known deviation from NAME VERSION`, and the one-page report and the
  Markdown summary under "Standards followed"
- AND scopes follow the order of the scopes and requirements the natural order of their IDs

### Scenario S2: Change nothing without a standard or a deviation

- GIVEN a bundle whose configuration has no `follows` and whose requirements have no
  `known_deviation`
- WHEN the reports are written
- THEN they hold no key, section, column or line about standards, and only the published
  JSON Schemas of the report and the manifest declare the new properties

### Scenario S3: Warn about a deviation in a scope without a standard

- GIVEN a requirement that is not retired, has a `known_deviation` and whose scope has no
  `follows`
- WHEN the user runs `okfreq validate` or `okfreq lint`
- THEN the command prints `W008` naming the file, the requirement and the scope, keeps its
  exit code, and adds the scopes that `config.yml` gives `follows` when they differ only by
  letter case

### Scenario S4: Refuse a wrong value

- GIVEN a `follows` that is not a mapping, has no non-empty `name`, has a `version` that is
  not a text (an unquoted number or date included) or a `url` that is not an `http(s)`
  address, or a `known_deviation` that is not a non-empty text
- WHEN the user runs `okfreq validate` or `okfreq lint`
- THEN the command reports an error that names the entry and exits 1
- AND a report written from such a bundle leaves the wrong value out

### Scenario S5: Leave retired requirements out

- GIVEN a `known_deviation` in a requirement that is `superseded`, `deprecated` or `archived`
- WHEN the reports are written
- THEN that deviation is neither listed nor counted, and it raises no `W008`

### Scenario S6: Keep the text of a project as text

- GIVEN HTML markup, a `javascript:` link or table characters in a standard name, a version,
  a title or a deviation
- WHEN the reports are written
- THEN the HTML pages and `text_html` show the markup as typed text, only `http` and `https`
  addresses become links, and the Markdown table keeps its columns

### Scenario S7: Add a deviation to an approved requirement

- GIVEN an approved requirement to which only `known_deviation` is added
- WHEN the bundle is validated
- THEN `approved_by` and `approved_at` stay valid and unchanged, and the description of the
  lifecycle field, in a new project's schema, states this exception

### Scenario S8: Teach the two fields in the shipped guidance

- GIVEN the guideline that `okfreq init` installs and the installed `okfreq` skills
- WHEN an agent reads them
- THEN they name `follows` and `known_deviation`, the skills name `W008`, and the guideline
  states that only adding a deviation keeps an approval

### Verification notes

- Method: automated tests on disposable bundles for every report format, the findings and
  their exit codes, and the installed guideline and skills.
- Criteria: `tests/test_okfreq_conformance.py`, `tests/test_okfreq_format_names.py` and
  `tests/test_skill_resources.py` pass.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
