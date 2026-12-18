---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-019
uuid: ca42466e-d211-4cef-a9a9-312f89ddd801
title: Let a host site restyle the embedded report
description: When a host site embeds the bodies written by okfreq
  generate-report --html-chunks, okfreq SHALL confine the delivered stylesheet
  to the report, take its colours and fonts from named settings, document every
  class name, hook and format number it relies on, and keep a host rule that
  names a class winning over the delivered rules.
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
- docs/source/how-to/okfreq-embed-report.md
- docs/source/reference/okfreq-report-formats.md
agent_skill_files:
- skills/okfreq/references/embedding.md
example_files:
- examples/okfreq-examples/showcase.py
scenarios:
- id: S1
  title: Take colours and fonts from settings
- id: S2
  title: Keep the stylesheet inside the report and below a class
- id: S3
  title: Keep the bodies free of appearance
- id: S4
  title: Keep what the script needs
- id: S5
  title: Document every name
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/html_pages.py
tested_in_files:
- tests/test_okfreq_html_metro.py
- tests/test_okfreq_html_stylesheet.py
- tests/test_okfreq_page_to_copy.py
default_owner_email: gaetan@xeberon.net
---

## Let a host site restyle the embedded report

### Normative behavior

When a host site embeds the bodies written by okfreq generate-report --html-chunks, okfreq SHALL confine the delivered stylesheet to the report, take its colours and fonts from named settings, document every class name, hook and format number it relies on, and keep a host rule that names a class winning over the delivered rules.

### Scenario S1: Take colours and fonts from settings

- GIVEN a host that sets `--okfreq-ink` and `--okfreq-area-1` on `.okfreq-report`
- WHEN a body is shown with `viewer.css`, in either load order
- THEN the text and the first scope take the host's values, the seven `--okfreq-diagram-*`
  settings (fill, text, border, line, alt, note, sticky) recolour the drawn use case diagrams and each
  follows a report colour until set, no colour or font is written
  outside the settings, variables alone are enough for a full look with no class rule,
  `--okfreq-focus` sets the focus ring of every control, the search field included, and
  `--okfreq-count` sets the colour of the counts beside the headings

### Scenario S2: Keep the stylesheet inside the report and below a class

- GIVEN `viewer.css`
- WHEN its rules are read
- THEN each applies inside `.okfreq-report` or to it, weighs less than one class and more than
  a host selector of bare elements, `!important` is in two rules only, and the dash of an option
  pill and the reset of a path stroke are set by rules that a host rule of bare elements
  does not undo

### Scenario S3: Keep the bodies free of appearance

- GIVEN the bodies of a bundle
- WHEN they are read
- THEN none carries an inline style, but the width of a map as `--okfreq-map-width`

### Scenario S4: Keep what the script needs

- GIVEN a host that omits the History or Search controls
- WHEN `viewer.js` runs
- THEN no error occurs, it sets classes and no inline style, and `/` is left to the host when
  the search carries `data-okfreq-slash="off"`; the two texts of the search come from
  `data-okfreq-hint` and `data-okfreq-nothing` when the field carries them, and are English
  otherwise

### Scenario S5: Document every name

- GIVEN the classes, settings, hooks and attributes of format 1
- WHEN the reference page and the skill guide are read
- THEN each lists exactly them (the `--okfreq-diagram-*` settings and the classes `ucd`,
  `mermaid` and `ucd-fail` included), the known limit with its correction, and the format-number
  check, and the guide links nowhere

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq_html_stylesheet.py` reads the stylesheet, the script and the
  bodies and compares the documented names with the code; real browser checks are left to the
  verifier.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
