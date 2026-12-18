---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-020
uuid: 0143706b-e15c-497d-93b7-5686ff0c8912
title: Draw use case diagrams at generation
description: When okfreq generate-report writes a report of a bundle whose use
  cases carry a Mermaid diagram, okfreq SHALL draw each diagram as an SVG at
  generation, with its colours as themable CSS variables, so that every report
  shows the drawing without a script in the reader's browser.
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
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-report-formats.md
- docs/source/reference/requirements-report.md
- docs/source/how-to/okfreq-embed-report.md
- docs/source/installation.md
agent_skill_files:
- skills/okfreq/references/embedding.md
- skills/okfreq/references/operations.md
- skills/okfreq/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/dist/requirements-use-case-diagram.svg
scenarios:
- id: S1
  title: Draw the three kinds of diagram
- id: S2
  title: Take every colour from a variable
- id: S3
  title: Draw the same SVG from the same source
- id: S4
  title: Give the drawing a role and a text alternative
- id: S5
  title: Keep the source when no browser is available
- id: S6
  title: Fail instead of warning when drawings are required
- id: S7
  title: Stop when Mermaid refuses a diagram
- id: S8
  title: Keep hostile text as text
- id: S9
  title: Show the drawings on the one-page report
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/html_diagrams.py
tested_in_files:
- tests/test_docs_okfreq_report.py
- tests/test_okfreq_html_diagrams.py
default_owner_email: gaetan@xeberon.net
---

## Draw use case diagrams at generation

### Normative behavior

When okfreq generate-report writes a report of a bundle whose use cases carry a Mermaid diagram, okfreq SHALL draw each diagram as an SVG at generation, with its colours as themable CSS variables, so that every report shows the drawing without a script in the reader's browser.

### Scenario S1: Draw the three kinds of diagram

- GIVEN a bundle whose use cases carry a sequence, a state and a flowchart diagram (with a database shape, a decision, labelled and dotted links)
- WHEN `okfreq generate-report` writes the site, the chunks and the one-page report and a drawing is available
- THEN each use case body holds one `svg` element with `role="img"` in a `figure` of class `ucd`, no `pre` block of class `mermaid`, and `--html-site` writes no `mermaid.min.js` while `--html-chunks` never does

### Scenario S2: Take every colour from a variable

- GIVEN any drawn diagram, and a page that sets or leaves out the seven `--okfreq-diagram-*` settings (fill, text, border, line, alt, note, and sticky for the note of a sequence diagram, which Mermaid draws yellow whatever the other colours and which falls back to the note setting)
- WHEN the drawing is read
- THEN every colour is `var(--okfreq-diagram-{name}, var(--okfreq-{fallback}, {default}))` with the default of `viewer.css`, no literal colour is left (no hex, rgb or hsl value and no CSS named colour other than `none`, `transparent` and `currentColor`, in a style block or an attribute), and setting the seven settings alone recolours a figure, light or dark; with Studio's cream on the six main settings and `#fff5ad` on the sticky one, a drawing differs from Studio's own drawing (its eight theme variables only) by at most 1% of its pixels

### Scenario S3: Draw the same SVG from the same source

- GIVEN the same Mermaid source and requirement ID
- WHEN it is drawn twice, in any order, with other diagrams
- THEN the SVG is the same bytes (checked on Linux against the checked-in example, and in structure elsewhere) and every id starts with `ucd-{ID}`

### Scenario S4: Give the drawing a role and a text alternative

- GIVEN a source with `accTitle` and `accDescr`, and one without
- WHEN they are drawn
- THEN both roots have `role="img"`; the first keeps Mermaid's `title` and `desc` and gets no `aria-label`, the second gets `aria-label="Use case diagram of {ID}: {title}"`

### Scenario S5: Keep the source when no browser is available

- GIVEN `playwright` that cannot be imported, or a Chromium that does not start
- WHEN the report is written without `--require-diagrams`
- THEN one warning is printed on standard error, the run succeeds, the bodies keep the Mermaid source, and the site keeps `pre` block of class `mermaid`, `mermaid.min.js` and the loader so that the reader's browser draws; a bundle without a diagram starts no browser and prints nothing

### Scenario S6: Fail instead of warning when drawings are required

- GIVEN the same missing browser
- WHEN `--require-diagrams` is given
- THEN the run stops with exit code 1 and `okfreq: --require-diagrams: {the warning text}`, and nothing is written; with a browser the option changes nothing

### Scenario S7: Stop when Mermaid refuses a diagram

- GIVEN a diagram that Mermaid refuses, such as `flowchart LR` followed by `a -->`
- WHEN the report is generated
- THEN the run stops with exit code 1 and `Cannot draw the use case diagram of {ID} ({file}): {Mermaid's message}`, and nothing is written

### Scenario S8: Keep hostile text as text

- GIVEN a label that holds a `script` tag, a `b` tag and `&`
- WHEN it is drawn
- THEN no `script` element comes from the drawing and the text around it is read as written

### Scenario S9: Show the drawings on the one-page report

- GIVEN a bundle with drawn use case diagrams
- WHEN `--html-single` runs
- THEN a section *Use case diagrams* follows the table of requirements, with one figure per use case under its ID and title, in the order of the table; a bundle without a diagram has no section; the page still has no script and no external resource

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq_html_diagrams.py` draws in a real headless Chromium (marker
  `chromium`; `just dev` installs it), reads every colour of the 104 diagrams of Markdown OKF
  Studio, compares the cream look made of variables alone with Studio's own drawing (at most 1%
  of pixels), and replaces the import or the launch of Playwright to check the missing-browser
  cases. The byte comparison with the checked-in example is made on Linux only; elsewhere the
  structure is compared. Whether Read the Docs can run Chromium is known after its first build.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
