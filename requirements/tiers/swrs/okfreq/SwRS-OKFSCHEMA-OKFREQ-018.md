---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-018
uuid: c0e09522-4a7e-4b14-8b57-10d31465c38f
title: Write report page bodies and a manifest for another site
description: When okfreq generate-report receives --html-chunks, okfreq SHALL
  write the body of each page of the HTML site without a head, header or footer,
  with the stylesheet and script of the bodies and a manifest that carries a
  format number, the figures and, for each page, its title, description,
  breadcrumb, body file and diagram, so that another site can embed the report.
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
- docs/source/reference/okfreq-report-formats.md
- docs/source/reference/okfreq-cli.md
- docs/source/tutorials/okfreq-traceability.md
- docs/spec/okf-rec.md
agent_skill_files:
- skills/okfreq/references/embedding.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
- examples/okfreq-examples/dist/requirements-manifest.json
scenarios:
- id: S1
  title: Write the bodies, the assets and the manifest
- id: S2
  title: Describe the pages and the requirements in the manifest
- id: S3
  title: Refuse a target that cannot be written
- id: S4
  title: Keep the names of the format
- id: S5
  title: Show a frozen example
- id: S6
  title: Leave index.html out of the links of the chunks
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/cli.py
- src/okf_schema/okfreq/html_common.py
- src/okf_schema/okfreq/html_manifest.py
- src/okf_schema/okfreq/html_report.py
tested_in_files:
- tests/test_okfreq_embeddable_example.py
- tests/test_okfreq_format_names.py
- tests/test_okfreq_html_diagrams.py
- tests/test_okfreq_html_report.py
- tests/test_okfreq_manifest_contract.py
default_owner_email: gaetan@xeberon.net
---

## Write report page bodies and a manifest for another site

### Normative behavior

When okfreq generate-report receives --html-chunks, okfreq SHALL write the body of each page of the HTML site without a head, header or footer, with the stylesheet and script of the bodies and a manifest that carries a format number, the figures and, for each page, its title, description, breadcrumb, body file and diagram, so that another site can embed the report.

### Scenario S1: Write the bodies, the assets and the manifest

- GIVEN a bundle with use cases, behaviours, a diagram and a retired requirement
- WHEN `okfreq generate-report --html-chunks DIR` runs
- THEN DIR holds the body of each page of the site (one wrapper, no head, header, footer,
  script or style; a use case body holds its diagram already drawn as an SVG), `viewer.css`,
  `viewer.js`, `search-index.js` and, written last, `manifest.json`; `mermaid.min.js` and any
  JSON Schema are not written, and every link
  between bodies is relative and resolves in DIR

### Scenario S2: Describe the pages and the requirements in the manifest

- GIVEN the same bundle, with scopes that have a title and a description
- WHEN the manifest is read
- THEN it names its format and `format_version` 1, the figures of the home page (including
  the fully traceable count and percentage, exemptions, paths, scenarios, StRS test coverage,
  lifecycles, retired and known limits, with percentages to two decimals, or `null` when
  nothing is to be counted), the same figures for each scope, each page with its level, title,
  description, scope, breadcrumb, body and diagram (still the Mermaid source, not the drawing), each scope with its description as
  Markdown and as HTML, and every requirement with its scope, its path, its Markdown file,
  its source and test files, its known limits and whether it is active; it holds no body, no
  owner e-mail and no absolute path, and it is valid against `manifest_schema()`

### Scenario S3: Refuse a target that cannot be written

- GIVEN a DIR that is a file, a parent that is a file, or the same folder as `--html-site`
- WHEN `okfreq generate-report --html-chunks DIR` runs
- THEN the command names the option and the path, exits 1 and writes nothing

### Scenario S4: Keep the names of the format

- GIVEN the names of format 1 listed by an earlier release
- WHEN the code changes
- THEN every name is still produced, and one that is removed or renamed raises the format
  number instead; an addition keeps it

### Scenario S5: Show a frozen example

- GIVEN the example bundle, which has a diagram, a retired behaviour and a described scope
- WHEN the example recipe runs
- THEN `dist/requirements-manifest.json` is what the command writes, date and version
  aside, and its schema file is `manifest_schema()`

### Scenario S6: Leave index.html out of the links of the chunks

- GIVEN a bundle with scopes, requirements and a search
- WHEN `okfreq generate-report --html-chunks DIR --folder-links` runs
- THEN the links of the bodies and of `search-index.js` end with a folder instead of
  `index.html`, the manifest says `"links": "folder"` (and `"index"` without the flag, where the
  output is unchanged), `--html-site` and `--html-single` keep their links, and the flag
  without `--html-chunks` exits 1 with a message and writes nothing

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq_html_report.py` covers the bodies, the manifest and the targets
  against the library; `tests/test_okfreq_manifest_contract.py` covers the figures, the per-
  requirement files and known limits and `--folder-links`; `tests/test_okfreq_format_names.py` keeps the names of format 1;
  `tests/test_okfreq_embeddable_example.py` compares the checked-in example with the command and
  writes this repository's own report in chunks; the showcase writes the chunks in a disposable
  project and validates the manifest.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
