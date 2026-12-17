---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-017
uuid: f3f12c4a-4bea-41c2-9fae-200d172ec8f8
title: Describe the scopes of a requirement bundle
description: When config.yml gives a scope a title, a description or an apart
  flag, okfreq SHALL show them in the reports, in the order of the file, and
  SHALL report a described scope that no requirement uses and a wrong value,
  leaving a project that describes no scope unchanged.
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
- docs/source/reference/okfreq-cli.md
- docs/source/how-to/okfreq-build-requirement-base.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq-setup/SKILL.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
scenarios:
- id: S1
  title: Show the title, the description and the order of a scope
- id: S2
  title: Show a scope apart from the others
- id: S3
  title: Leave a project that describes no scope unchanged
- id: S4
  title: Convert a description to HTML without passing markup through
- id: S5
  title: Warn about a described scope that no requirement has
- id: S6
  title: Refuse a wrong title, description or apart value
- id: S7
  title: Carry the description in the JSON and Markdown reports
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/core.py
- src/okf_schema/okfreq/html_common.py
- src/okf_schema/okfreq/html_pages.py
tested_in_files:
- tests/test_acceptance_okfreq.py
- tests/test_okfreq.py
- tests/test_okfreq_cli.py
- tests/test_okfreq_html_report.py
default_owner_email: gaetan@xeberon.net
---

## Describe the scopes of a requirement bundle

### Normative behavior

When config.yml gives a scope a title, a description or an apart flag, okfreq SHALL show them in the reports, in the order of the file, and SHALL report a described scope that no requirement uses and a wrong value, leaving a project that describes no scope unchanged.

### Scenario S1: Show the title, the description and the order of a scope

- GIVEN a `config.yml` whose scopes carry a `title` and a `description`, some
  scopes carrying neither, and requirements in all of them
- WHEN `okfreq generate-report` writes the one-page report and the site
- THEN the described scopes come first, in the order of the file, then the
  configured ones that are not described, then the others by natural order; the
  title stands for the identifier in the tables, headings, breadcrumbs and
  search, the description shows on the home page row and under the heading of the
  area, the page address stays the identifier, and a scope with only a
  description shows its identifier as its title

### Scenario S2: Show a scope apart from the others

- GIVEN a scope with `apart: true`
- WHEN the site and the one-page report are written
- THEN the home page lists it under "Other areas" in the neutral colour
  `#737373`, the colours of the other scopes are those they have when none is
  apart, and in every table it keeps its place in the order

### Scenario S3: Leave a project that describes no scope unchanged

- GIVEN a configuration that describes no scope, such as a fresh `okfreq init`
- WHEN `lint`, `validate` and the reports run
- THEN no finding is added, the order and the colours are the earlier ones, the
  Markdown report keeps its columns and its alphabetical order, and the JSON
  report carries no new key

### Scenario S4: Convert a description to HTML without passing markup through

- GIVEN a description with emphasis, code, `http`, `https`, relative, `mailto:`
  and `javascript:` links, raw HTML and an unclosed mark
- WHEN an HTML report is written
- THEN emphasis, code and the `http(s)` links are converted, every other link
  shows its text only, raw HTML is shown as text, a title is always plain text,
  and the meta description and the search data hold plain text

### Scenario S5: Warn about a described scope that no requirement has

- GIVEN a described scope that no requirement uses, with or without a requirement
  using the same name in another letter case
- WHEN `okfreq lint` or `okfreq validate` runs
- THEN each reports `W005` without changing the exit code, naming the other
  letter case when there is one, and reports nothing while the bundle has no
  requirement at all

### Scenario S6: Refuse a wrong title, description or apart value

- GIVEN a title or a description that is empty or not a text, or an `apart` that
  is not `true` or `false`, with or without requirements
- WHEN `okfreq lint` or `okfreq validate` runs
- THEN it exits 1 naming `config.yml: scopes.NAME.KEY`, and a report written
  from that bundle treats the value as absent

### Scenario S7: Carry the description in the JSON and Markdown reports

- GIVEN a described scope that has a coverage target
- WHEN the JSON and Markdown reports are written
- THEN the JSON scope entry has the keys it was given, as source text, with
  `format_version` still 3, and the Markdown "By scope" table gains `Title` and
  `Description` columns in the same order, the description still Markdown and
  the title escaped

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq.py`, `tests/test_okfreq_cli.py`,
  `tests/test_okfreq_html_report.py` and `tests/test_acceptance_okfreq.py` cover
  every scenario against the library and the command; the showcase and the
  example describe scopes in disposable projects; this repository describes its
  own three scopes and `okfreq lint requirements --check` reports no `W005`.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
