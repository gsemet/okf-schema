---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-016
uuid: 61d97bee-2d01-496f-9893-b81920f44b3a
title: Write HTML reports of the requirements
description: When okfreq generate-report receives --html-single or --html-site,
  okfreq SHALL write a self-contained one-page HTML report, or a multi-page HTML
  site with one page per area, use case and behaviour, built from the active
  requirements and the live markers, both on a white page that stays white in a
  dark system, without changing any other output.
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
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-report-formats.md
- docs/source/reference/requirements-report.md
- docs/source/tutorials/okfreq-traceability.md
- README.md
agent_skill_files:
- skills/okfreq/references/embedding.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
scenarios:
- id: S1
  title: Write the one-page report
- id: S2
  title: Write the multi-page site
- id: S3
  title: Update an existing site folder
- id: S4
  title: Keep retired requirements out of the figures
- id: S5
  title: Show other tiers and steps with no behaviour
- id: S6
  title: Escape the text of the requirements
- id: S7
  title: Report an empty bundle
- id: S8
  title: Write nothing from an unreadable bundle
- id: S9
  title: Refuse a target that cannot be written
- id: S10
  title: Read tested state like the coverage mode
- id: S11
  title: Name the areas by their title and description
- id: S12
  title: Build the site pages from the same bodies as the embeddable report
- id: S13
  title: Write the HTML reports on a white page, light only
- id: S14
  title: Draw the map with rounded numbers and no underline
- id: S15
  title: Show the example requirement the project chooses
- id: S16
  title: Warn when the chosen example cannot be shown
- id: S17
  title: Show the excerpts of the example as numbered and coloured code
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/html_manifest.py
- src/okf_schema/okfreq/html_metro.py
- src/okf_schema/okfreq/html_model.py
- src/okf_schema/okfreq/html_pages.py
- src/okf_schema/okfreq/html_report.py
- src/okf_schema/okfreq/html_single.py
tested_in_files:
- tests/test_acceptance_okfreq.py
- tests/test_okfreq_html_cli.py
- tests/test_okfreq_html_example.py
- tests/test_okfreq_html_example_colours.py
- tests/test_okfreq_html_metro.py
- tests/test_okfreq_html_report.py
- tests/test_okfreq_html_stylesheet.py
- tests/test_okfreq_manifest_contract.py
default_owner_email: gaetan@xeberon.net
---

## Write HTML reports of the requirements

### Normative behavior

When okfreq generate-report receives --html-single or --html-site, okfreq SHALL write a self-contained one-page HTML report, or a multi-page HTML site with one page per area, use case and behaviour, built from the active requirements and the live markers, both on a white page that stays white in a dark system, without changing any other output.

### Scenario S1: Write the one-page report

- GIVEN a bundle with use cases, behaviours, markers and a retired requirement
- WHEN `okfreq generate-report --html-single FILE` runs
- THEN FILE is one self-contained page, with no script and no link to another
  file, holding the figure with its counts and its four named links, a sentence per
  box, the figures per area, one line per active requirement (a use case followed by
  its behaviours, each behaviour once), a sentence on the retired ones and a short
  panel on how to read the page, and no JSON or Markdown report is written

### Scenario S2: Write the multi-page site

- GIVEN a bundle whose use cases carry main paths, some citing behaviours and some
  not, and one use case with a `### Use case diagram` fence
- WHEN `okfreq generate-report --html-site DIR` runs
- THEN DIR holds `index.html`, one page per area, use case and behaviour, the
  stylesheet, the script, the search data and, only for a diagram that okfreq could not draw (no browser: see
  SwRS-OKFSCHEMA-OKFREQ-020), `mermaid.min.js`; every link is relative, ends in `index.html` and reaches a file
  the run wrote

### Scenario S3: Update an existing site folder

- GIVEN a DIR from an earlier run, a file of another origin in it, and a
  requirement that has since gone
- WHEN `okfreq generate-report --html-site DIR` runs again
- THEN the files of the site are overwritten without a warning, the foreign file and
  the page of the gone requirement stay byte for byte, and no new page links to it

### Scenario S4: Keep retired requirements out of the figures

- GIVEN requirements that are deprecated, superseded or withdrawn
- WHEN either HTML report is written
- THEN they are counted by lifecycle in a retired table, shown only behind the
  History button, listed in the search with their replacement, and never counted in
  the implemented, tested or covered figures; where one is shown, it names its requirement
  file, as a link when the project has a GitHub origin and as plain text otherwise

### Scenario S5: Show other tiers and steps with no behaviour

- GIVEN a tier besides StRS and SwRS, and a main path whose step cites no behaviour
- WHEN `okfreq generate-report --html-site DIR` runs
- THEN the other tier has pages, a list on its area page, a line on the home page
  and a place in the search, and the step is drawn as a plain line joined to its
  neighbours that Play still walks

### Scenario S6: Escape the text of the requirements

- GIVEN titles, scopes, state names and file names holding markup and quotes
- WHEN either HTML report is written
- THEN the markup is shown as text, in HTML, in the figures and in the search data,
  and the output holds no owner e-mail and no absolute path

### Scenario S7: Report an empty bundle

- GIVEN a bundle with no requirement
- WHEN either HTML report is written
- THEN the pages exist, every figure reads `0` or `n/a`, and no figure divides by
  zero

### Scenario S8: Write nothing from an unreadable bundle

- GIVEN a bundle that `report` cannot read, and an earlier HTML file
- WHEN `okfreq generate-report` runs with an HTML option
- THEN the command prints the usual error, exits 1, writes no HTML and leaves the
  earlier file as it was

### Scenario S9: Refuse a target that cannot be written

- GIVEN a FILE that is a folder, a DIR that is a file, or a scope or ID that is not a
  plain folder name
- WHEN `okfreq generate-report` runs with an HTML option
- THEN the command names the path or the requirement, exits 1, and writes nothing

### Scenario S10: Read tested state like the coverage mode

- GIVEN a use case with a retired behaviour, in each coverage mode
- WHEN either HTML report is written
- THEN the use case reads tested by the rule of its mode applied to its active
  behaviours only, which can differ from the JSON and Markdown reports

### Scenario S11: Name the areas by their title and description

- GIVEN a `config.yml` that gives scopes a `title`, a `description` or `apart: true`
  (see `SwRS-OKFSCHEMA-OKFREQ-017`)
- WHEN `okfreq generate-report --html-single` or `--html-site` runs
- THEN the title stands for the identifier in the tables, headings, breadcrumbs and
  search, the description is converted from Markdown without passing markup through,
  a scope shown apart is listed under "Other areas", the page addresses stay the
  identifiers, and a bundle that describes no scope gives the pages it gave before

### Scenario S12: Build the site pages from the same bodies as the embeddable report

- GIVEN a bundle
- WHEN `okfreq generate-report --html-site DIR` runs
- THEN each page of the site holds, in its main element, exactly the body that
  `--html-chunks` writes for it (see `SwRS-OKFSCHEMA-OKFREQ-018`), the frame of the site
  (header, footer, breadcrumb) is in `site.css`, written beside `viewer.css`, and
  `--html-chunks` is a third target beside the other two

### Scenario S13: Write the HTML reports on a white page, light only

- GIVEN any bundle, and a reader whose system is light or dark
- WHEN `okfreq generate-report --html-single` or `--html-site` runs
- THEN the page and its top bar are white (`#ffffff`) and the cards very light grey, the
  site declares `color-scheme: light` so it stays white in a dark system, no colour of the
  earlier cream palette is left in the stylesheet, the frame, the diagram theme (the defaults of
  the seven `--okfreq-diagram-*` settings are these neutral values) or the one-page report, every colour used for text reaches 4.5:1 on the page, the cards and
  the code background, the counts beside headings use the secondary text colour and the pale
  grey colours only lines and separators; the default look is neutral, with no warm tint:
  apart from the muted hues of the code excerpts (S17), and
  the text is black (`#000000`), links and the focus setting are `#333333`, path 1 of the map is
  a dark neutral grey distinct from the optional-step grey, the apart colour is a neutral grey,
  and none of the earlier warm defaults (`#2b2a27`, `#a14e32`, `#b05a3c`, `#78716c`) is left in
  the stylesheet, the frame, the diagram theme or the one-page report; the focus ring is drawn
  with `--okfreq-focus`, and the rings of the `--html-site` frame's header, footer and History
  control are `#333333` too; `--html-chunks` carries the same default values, which a host's
  own setting replaces

### Scenario S14: Draw the map with rounded numbers and no underline

- GIVEN a use case map whose coordinates fall on a half, and an option step
- WHEN `okfreq generate-report --html-site DIR` runs
- THEN every number of the map is a whole number rounded half up (a half goes to the larger
  one) and none ends with `.0`, the pill of an option is dashed by the stylesheet and not by an
  attribute, and no text of the map is underlined

### Scenario S15: Show the example requirement the project chooses

- GIVEN a bundle with two or more active SwRS that have a scenario, a code marker and a test
  marker, and a `config.yml` with or without the optional `report_example`
- WHEN `okfreq generate-report --html-site DIR` or `--html-chunks DIR` runs
- THEN the example card of the home page shows the requirement `report_example` names when
  it is one of those, and the first of them when the entry is not set, with no warning in
  either case; when none exists and the entry is not set, the home page has no card;
  `--html-single` has no card and is the same with and without the entry; `okfreq init`
  writes no such entry and keeps the one a project wrote

### Scenario S16: Warn when the chosen example cannot be shown

- GIVEN a `report_example` that is not a requirement ID (which includes any value that is
  not text), or names a requirement that does not exist, is retired, is a SwRS with no
  scenario, is exempt from markers, has no code marker (which includes any tier but SwRS,
  with or without scenarios) or has no test marker
- WHEN `okfreq generate-report` runs with one or more HTML options
- THEN the command writes exactly one line to standard error, `okfreq: report_example VALUE
  cannot be shown: REASON. The report shows ID instead.`, where REASON is the first that
  holds in the order above, ends it with `The report shows no example.` when no requirement
  can be shown, shows that automatic choice on the multi-page outputs and keeps its exit
  code; a run with no HTML option does not read the entry, and `lint` and `validate` do not
  check it

### Scenario S17: Show the excerpts of the example as numbered and coloured code

- GIVEN an example requirement with a code marker and a test marker in source files
- WHEN the home page is written
- THEN each excerpt holds the line before the marker, the marker line and up to six lines
  after it, each with its line number in the file; only the marker line is highlighted, by a
  background and a bar at its left that also show in print; the code is coloured for the
  language of the file name, read over the whole file, and shown plain when the language is
  not known; the source is escaped and carries no style or script of its own, copying it
  copies no line number, its colours are `--okfreq-code-*` settings that a host replaces,
  and their defaults reach 4.5:1 on the card and on the marker line

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq_html_report.py`, `tests/test_okfreq_html_metro.py`,
  `tests/test_okfreq_html_cli.py` and `tests/test_acceptance_okfreq.py` cover every
  scenario against the library and the command, and the showcase writes both
  reports in a disposable project. `tests/test_okfreq_html_example.py` covers S15 to S17
  with `tests/test_okfreq_html_stylesheet.py` for the colour settings of S17 and
  `tests/test_okfreq_html_example_colours.py` for the colours a headless Chromium renders on the
  site, on a page embedding the chunks and in this project's documentation, light and dark.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
