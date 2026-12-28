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
known_deviation: '§5.4: `superseded_by` holds one path. The other replacements go in `replaced_by`, a list that is our extension, and no link is rewritten to them.'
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
- tests/test_cli_remaining.py
- tests/test_kb_cli.py
- tests/test_okf03_rules.py
- tests/test_unreadable_files.py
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
- id: S6
  title: Keep the text outside the maintained zone
- id: S7
  title: Refresh the description of existing entries
- id: S8
  title: Index a folder with a file that cannot be read
default_owner_email: gaetan@xeberon.net
---

## Maintain indexes and superseded links

### Normative behavior

When bundle maintenance is requested, okf-schema SHALL maintain, in each `index.md`, one marked zone that lists the concepts of the bundle only, in deterministic order, leaving every other byte of the file unchanged, and rewrite links to a deprecated concept to the path in its `superseded_by` field (OKF 0.3), while reporting deferred rewrites. It SHALL NOT use `replaced_by` to rewrite a link, and SHALL NOT list a file that is not a concept in the zone.

### Scenario S1: Regenerate deterministic indexes

- GIVEN a bundle whose concepts or directory descriptions changed
- WHEN index or update maintenance runs
- THEN the zone of each affected index is regenerated in deterministic order, its entries
  follow the concepts and the introductions of the subdirectory indexes, and the text
  outside the zone, frontmatter included, is not changed

### Scenario S2: Defer an unsafe superseded-link rewrite

- GIVEN a link targets a deprecated concept whose `superseded_by` path does not
  resolve to a file of the bundle
- WHEN bundle update runs
- THEN the link remains unchanged and the result reports why its rewrite was
  deferred

### Scenario S3: Write subdirectory summaries valid from the parent index

- GIVEN a subdirectory index with or without an introduction, and a parent index
  entry for that subdirectory, with no schema summary applying
- WHEN index runs
- THEN the entry in the zone of the parent index has as summary the whole introduction before the first list, on one line,
  with its relative links rewritten to work from the parent index and cut at 120
  characters without splitting a link, or the generic sentence (also when the cut
  leaves nothing), whatever the summary already written and whether the entry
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
- THEN the zones list the concepts only, in deterministic order, and a second run
  changes nothing; the author may link such a file elsewhere in the index, outside
  the zone

### Scenario S6: Keep the text outside the maintained zone

- GIVEN an `index.md` with text of its own (title, introduction, sections, entries,
  any line endings), with or without the comments `<!-- okf:index:start -->` and
  `<!-- okf:index:end -->`, and concepts added or deleted
- WHEN index or update maintenance runs
- THEN the text outside the zone is kept byte for byte; the zone takes the place of
  a list generated by an earlier version (or of the sentence of an empty root index),
  or is added at the end of any other index without one; a new concept enters the
  zone and a deleted one leaves it; an entry outside the zone whose link reaches no
  concept is kept and reported with a warning on standard error; an index whose
  comments do not form one zone, or whose unclosed fenced code block hides them, is
  left untouched, counted as skipped and reported, without changing the exit code;
  a second run changes nothing

### Scenario S7: Refresh the description of existing entries

- GIVEN an index whose zone already lists a concept and a subdirectory, then the
  `description` of the concept and the introduction of the subdirectory index
  change, and text is edited by hand inside the zone, while a hand-written section
  outside the zone links the same concept and subdirectory with other words
- WHEN index or update maintenance runs
- THEN the entry of the concept shows the `description` of its frontmatter on one
  line (none when it has none), the entry of the subdirectory shows its schema
  summary, its introduction or the generic sentence, the text edited by hand in the
  zone is replaced, the bytes outside the zone are unchanged, and a second run
  changes nothing

### Scenario S8: Index a folder with a file that cannot be read

- GIVEN a concept that is not UTF-8 or holds a value that cannot be read, or an `index.md` that
  is not UTF-8
- WHEN index or update maintenance runs
- THEN `E1` names the file and the command exits as before; the concept keeps its entry, under
  the title made from its file name and with no description, until the file is corrected; the
  `index.md` is left untouched and counted as skipped, and the other indexes are maintained

### Verification notes

- Method: API, CLI and installed-product tests over indexed bundles and supersession
  fixtures.
- Criteria: repeated maintenance is idempotent, text outside the zone is never changed, links are rewritten to the single
  `superseded_by` path only, unresolved replacements are reported without data loss,
  and files that are not concepts are never indexed.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-CORE-002](../../strs/core/StRS-OKFSCHEMA-CORE-002.md): Maintain and inspect OKF bundles
<!-- okf:links:end -->
