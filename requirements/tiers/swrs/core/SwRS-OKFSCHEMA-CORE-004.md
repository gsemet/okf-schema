---
type: SwRS
id: SwRS-OKFSCHEMA-CORE-004
uuid: 7ed42a5c-3866-4cad-9428-4a91173736d2
title: Maintain indexes and superseded links
description: When bundle maintenance is requested, okf-schema SHALL regenerate
  deterministic indexes for the concepts of the bundle only, and rewrite links to
  a deprecated concept to the path in its superseded_by field, while reporting
  deferred rewrites.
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
- src/okf_schema/api.py
- src/okf_schema/cli.py
tested_in_files:
- tests/test_api.py
- tests/test_kb_cli.py
- tests/test_okf03_rules.py
owner: okf-schema maintainers
verification_method: test
verification_criteria: Focused regression tests and the complete project
  preflight pass.
scenarios:
- id: S1
  title: Regenerate deterministic indexes
- id: S2
  title: Defer an unsafe superseded-link rewrite
- id: S3
  title: Write subdirectory summaries valid from the parent index
- id: S4
  title: Rewrite links to the single replacement path
- id: S5
  title: Leave files that are not concepts out of the indexes
default_owner_email: gaetan@xeberon.net
---

## Maintain indexes and superseded links

### Normative behavior

When bundle maintenance is requested, okf-schema SHALL regenerate deterministic indexes for the concepts of the bundle only, and rewrite links to a deprecated concept to the path in its `superseded_by` field (OKF 0.3), while reporting deferred rewrites. It SHALL NOT use `replaced_by` to rewrite a link, and SHALL NOT list a file that is not a concept.

### Scenario S1: Regenerate deterministic indexes

- GIVEN a bundle whose concepts or directory descriptions changed
- WHEN index or update maintenance runs
- THEN affected indexes are regenerated in deterministic order while preserved
  index frontmatter and authored descriptions remain intact

### Scenario S2: Defer an unsafe superseded-link rewrite

- GIVEN a link targets a deprecated concept whose `superseded_by` path does not
  resolve to a file of the bundle
- WHEN bundle update runs
- THEN the link remains unchanged and the result reports why its rewrite was
  deferred

### Scenario S3: Write subdirectory summaries valid from the parent index

- GIVEN a subdirectory index with or without an introduction, and a parent index
  entry for that subdirectory that is missing, generic or damaged, with no schema
  summary applying
- WHEN index runs
- THEN the summary is the whole introduction before the first list, on one line,
  with its relative links rewritten to work from the parent index and cut at 120
  characters without splitting a link, or the generic sentence (also when the cut
  leaves nothing); other authored summaries are kept as written, whether the entry
  links `tables/`, `./tables/` or `./tables`; once every subdirectory index
  exists, a second run changes nothing

### Scenario S4: Rewrite links to the single replacement path

- GIVEN a concept with `status: deprecated` and `superseded_by: /path/new.md`,
  another with `replaced_by` alone, and a deprecated concept with neither field,
  each linked from the body of other concepts
- WHEN bundle update runs, or `--check` or `--diff` is used
- THEN each link to the first concept now points at the path of its replacement,
  a path starting with `/` resolving from the bundle root; links to the other two
  stay as written, nothing is reported for them, and `--check` and `--diff` write
  nothing

### Scenario S5: Leave files that are not concepts out of the indexes

- GIVEN a bundle with a Markdown file that is not a concept (a `README.md` or a file
  with no `type`) beside its concepts
- WHEN `index` or `update` runs
- THEN the indexes list the concepts only, in deterministic order, and a second run
  changes nothing

### Verification notes

- Method: API and CLI tests over indexed bundles and supersession fixtures.
- Criteria: repeated maintenance is idempotent, links are rewritten to the single
  `superseded_by` path only, unresolved replacements are reported without data loss,
  and files that are not concepts are never indexed.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-CORE-002](../../strs/core/StRS-OKFSCHEMA-CORE-002.md): Maintain and inspect OKF bundles
<!-- okf:links:end -->
