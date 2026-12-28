# Validation Error & Warning Codes

This reference documents all validation codes returned by okf-schema's validation commands (`validate` and `validate-md`). The tool targets OKF 0.3 and still reads 0.2 and 0.1 bundles.

## Declared version

`okf_version` in the frontmatter of the root `index.md` tells which rules apply.
A YAML number (`0.3`) reads like the quoted value `"0.3"`.

| Declared version | Rules applied |
|------------------|---------------|
| `"0.3"` | OKF 0.3 |
| `"0.2"`, `"0.1"`, or none (no root `index.md`, no frontmatter, no key, an empty value) | OKF 0.3, with three differences for an older bundle (below) |
| Any other value (`"v0.2"`, `"0.2.1"`, `"1.0"`, a typo) | OKF 0.3, best effort, and the warning W24. The bundle is never refused |

The three differences for an older bundle:

1. a path in `sources[].resource` is also tried from the bundle root, and accepted there with no finding;
2. the path fields other than `sources[].resource` (`resource`, `computation`, `executor.resource`, `attester.resource`, `superseded_by`) are not checked;
3. incomplete provenance gives no new warning: W22 is not given, and an unreadable date in `verified[].at` is not part of W21.

Every other rule is the same for all bundles. An older bundle can get new warnings, a lower trust tier or a different staleness. Its version alone never gives an error.

## Retired codes

A code that starts with `E` stays an error, so each softened rule has a new `W` code. These codes are retired and are never reused:

| Retired | Rule in OKF 0.2 | Now |
|---------|-----------------|-----|
| E2 | no or empty `type` | W19: the file is not a concept |
| E5 | nested list in frontmatter | none: a list inside a list is accepted under any key |
| E6 | `log.md` not at the bundle root | none: `log.md` is accepted at any level (E3, W2, W5 and W18 apply to it) |
| E7 | `generated` without `at` | W3 |
| E9 | `verified` entry without `by` or `at` | W21 |

E1 for a file with no frontmatter, and E8 for a `sources` entry with no `resource`, also changed: see W19 and W20. A null, `""` or `[]` value counts as an absent value in every rule.

## Error Codes (E0–E11)

Errors represent conformance violations that must be fixed before the validation passes.

### E0: Invalid Bundle Path

**Severity**: Error

**Description**: The path passed to bundle validation is not a directory.

**How to Fix**: Pass the bundle directory itself, such as
`okf-schema validate --path my-bundle/bundle`.

---

(e1-unreadable-file)=
### E1: Unparseable Frontmatter or Unreadable File

**Severity**: Error

**Description**: One of three things stops the file from being read:

- a markdown file opens a frontmatter block (`---`) that contains invalid YAML,
  or frontmatter that is not a YAML mapping;
- the file is not valid UTF-8 (Latin-1, Windows-1252 and UTF-16 files, for
  example). This also applies to `index.md` and `log.md`;
- a frontmatter value is one the parser cannot read, such as the date
  `2026-13-45` or the time `2026-01-01T25:00:00`.

A file with no frontmatter at all is not an error: it is not a concept (W19). A
UTF-8 byte order mark is not an E1 by itself.

**Example** (invalid YAML):
```markdown
---
type: concept
title: [unclosed
---
```

```text
ERROR   [E1] File 'my-bundle/note.md' has unparseable YAML frontmatter
```

**Example** (a value that cannot be read):
```markdown
---
type: concept
created: 2026-13-45
---
```

```text
ERROR   [E1] File 'my-bundle/note.md' has frontmatter that cannot be read: month must be in 1..12. Fix: correct the value.
```

**Example** (not UTF-8):
```text
ERROR   [E1] File 'my-bundle/note.md' is not valid UTF-8 (line 3, byte 0xe9), so nothing in it was read. Fix: save the file as UTF-8.
```

A file that is not UTF-8 gets this finding and no other one.

**How to Fix**:

- Invalid YAML: correct the YAML so that the frontmatter is a mapping.
- A value that cannot be read: correct the value. To keep it as text, quote it
  (`created: "2026-13-45"`); a quoted value is never checked as a date.
- Not UTF-8: save the file as UTF-8 from the editor or tool that knows its
  encoding. No command guesses the encoding, converts the file or changes it.

```markdown
---
type: concept
title: My Document
description: A brief description
---

# My Document

Document content here.
```

#### Commands on a file that cannot be read

The other files are always handled, and no command writes the unreadable file.
The E1 lines go to standard error, so `--format json` output still parses.

| Command | What happens to the file | Exit code |
|---------|--------------------------|-----------|
| `validate`, `validate-md` | E1 | 1 |
| `lint` | E1; left as it is | 0 |
| `lint --check`, `lint --diff` | E1; left as it is | as the pending changes decide |
| `list` | E1; listed by its file name | 0 |
| `index` | E1; its entry is its file name | 0 |
| `stats` | E1; counted as a concept | 0 |
| `backlinks` | E1; its own links are unknown | 0 |
| `trust` on that file, value that cannot be read | E1 and `trust: unverified` | 0 |
| `trust` on that file, not UTF-8 | one `Error:` line | 2 |
| `show` | the stored bytes, no finding | 0 |
| `okfkb validate` | E1 | 1 |
| `okfkb update`, with or without `--check` or `--diff` | E1; left as it is | as the pending changes decide |
| `okfkb search`, `read`, `query` | E1; the results of the other files | 0 |
| `okfkb get` on that file | E1; no content | 1 |

`okf-schema kb` behaves as `okfkb`. `list`, `stats`, `backlinks`, `index`,
`search`, `read` and `query` read only the concepts, so they say nothing of an
`index.md` or `log.md`, except `index` on an `index.md` that is not UTF-8: it
reports E1 and counts the index as skipped. `validate`, `lint`,
`okfkb validate` and `okfkb update` report an `index.md` or `log.md` that is not
UTF-8, with the exit code they give any E1. An impossible date in the
frontmatter of the root `index.md` stays W25, and in a `log.md` or a nested
`index.md` it stays E3. `validate-md` reads its inputs only.

For `okfreq`, see {ref}`okfreq-unreadable-file`.

---

### E2: Retired

E2 (missing or empty `type`) is retired and is not reused. A file with no `type` is not a concept and gets W19.

---

### E3: Reserved File with Unexpected Frontmatter

**Severity**: Error

**Description**: A reserved file (`index.md` or `log.md`) has frontmatter when it should not.

**Rule**:
- `log.md` must NEVER have frontmatter (applies only to OKF bundle validation)
- Non-root `index.md` files must NOT have frontmatter
- Only the bundle-root `index.md` may optionally have frontmatter (with `okf_version` field)

**How to Fix**:
For `log.md`: Remove the frontmatter block and keep only dated headings.

For non-root `index.md`: Remove the `---` delimiters and frontmatter, keeping only the body content.

---

### E4: Schema Validation Failed

**Severity**: Error

**Description**: The frontmatter failed validation against the corresponding JSON Schema.

**Example**:
```
[type] 'unknown_type' is not one of the allowed values: ['concept', 'principle', 'reference']
[required_field] 'title' is a required property
```

**How to Fix**:
Examine the schema error message and adjust the frontmatter to match the schema requirements. Common issues:
- Missing required fields (check your schema for `required` list)
- Invalid enum values (must match allowed values exactly)
- Wrong data types (e.g., string when number expected)

---

### E5: Retired

E5 (nested lists in frontmatter) is retired and is not reused. A list inside a list is accepted under any key, in every bundle, and no command flattens it: an inline `[[a, b], c]` keeps its bytes. A project schema can still refuse a nested list, which gives E4.

---

### E6: Retired

E6 (`log.md` not at the bundle root) is retired and is not reused. `log.md` is accepted at any level. E3, W2, W5 and W18 apply to it.

---

### E7: Retired

E7 (`generated` block without `at`) is retired and is not reused. W3 is now the only finding for a missing `generated.at`.

---

### E8: Duplicate `sources` ID

**Severity**: Error

**Description**: Two entries of the `sources` list of one file hold the same `id`. Footnotes could not tell them apart. This rule is ours: OKF 0.3 does not state it as an error. A `sources` entry with no `resource` is a warning, W20.

**Example**:
```yaml
sources:
  - id: paper-1
    resource: "https://example.com/a.pdf"
  - id: paper-1            # same id
    resource: "https://example.com/b.pdf"
```

**How to Fix**:
Give each `sources` entry its own `id`.

---

### E9: Retired

E9 (`verified` entry without `by` or `at`) is retired and is not reused. The entry is ignored for the trust tier and gets W21.

---

### E10: File-Link Target Invalid

**Severity**: Error (only when `--check-links` is enabled)

**Description**: An `x-okf-link` annotation is malformed, an exact target is
missing, a bundle/project-relative target escapes its root, or a filename stem
does not exist or matches more than one Markdown file. The annotation is otherwise ignored by
ordinary JSON Schema validation.

**How to Fix**:
- Use one of the documented `resolution` and `syntax` values.
- Correct the exact path, or create the target file.
- Use a bundle/project-relative path that stays inside its root.
- Rename duplicate Markdown basenames or use a different relationship value.

Enable the check with `okf-schema validate --check-links` or
`okfreq validate --check-links`. A `link-projection` key in the annotation must be
a non-empty string on a `filename-stem`, `bundle-relative` or
`bundle-relative-stem` resolution.

---

### E11: Malformed Projection Annotation

**Severity**: Error (`okf-schema validate`; `okfreq validate` reports the same
problems as errors)

**Description**: A schema declares a projection that `okf-schema lint` cannot
apply: a `link-projection` label that is empty, not a string, or set on a
resolution that leaves the bundle (`document-relative`, `project-relative`); or
an `x-okf-status-projection` that is not a mapping, maps a value to something
other than `draft`, `stable` or `deprecated`, or misses a value of the property
`enum`.

```text
Schema 'note': parents: x-okf-link link-projection needs a resolution inside the bundle (bundle-relative, bundle-relative-stem, filename-stem), not project-relative
Schema 'note': state: x-okf-status-projection has no OKF status for gone
```

**How to Fix**: Remove the label from fields that point outside the bundle, and
map every lifecycle value to an OKF status.

---

## Warning Codes (W0–W28)

Warnings indicate best-practice violations or missing metadata. Validation passes with warnings unless `--strict` mode is enabled.

### W0: Standalone Path Is Not a File

**Severity**: Warning (`validate-md` only)

**Description**: A resolved standalone input path is not a regular markdown
file. Correct or narrow the input pattern.

---

### W1: Missing Recommended Fields

**Severity**: Warning

**Description**: Recommended frontmatter fields (`title` or `description`) are missing or empty.

**Why It Matters**:
- `title`: Provides a human-readable name for the concept
- `description`: Summarizes the concept's purpose in 1–2 sentences

These fields are important for browsing and searching knowledge bases.

**How to Fix**:
Add the missing fields:
```yaml
---
type: concept
title: My Important Concept
description: A brief, one-sentence summary of what this concept is about
---
```

---

### W2: Broken Cross-Link

**Severity**: Warning (OKF bundle validation only)

**Description**: A markdown link in the body of a concept, of any `index.md`
(root and nested, frontmatter excluded) or of `log.md` points to a file that
does not exist. A directory is a valid target, and external links (`://`,
`mailto:`) are not checked.

Before the check:

- the `#...` anchor is ignored, so `page.md#part` only needs `page.md`, and an
  anchor-only link such as `#top` is never broken (the anchor itself is not
  verified);
- the path is percent-decoded, so `my%20file.md` finds `my file.md` and
  `caf%C3%A9.md` finds `café.md`.

A broken target is reported as written, encoding and anchor included.

**Example**:
```markdown
See also [related concept](../concepts/related.md) for more details.
```

If `related.md` does not exist, this triggers a W2 warning.

**How to Fix**:
Either:
1. Create the referenced file, or
2. Update the link to point to a file that exists, or
3. Remove the broken link

For a subdirectory summary in an `index.md` that an earlier version copied with
its links, run `okf-schema index`: it repairs the line.

**Compatibility note**: since 0.19.0, `index.md` and `log.md` are checked too. A
bundle with a broken link in an index, or in `log.md` (an old entry linking to a
deleted file), gets new W2 warnings, so `validate --strict` can start failing
until `okf-schema index` or a manual fix removes them. `okfkb validate` and
`okfreq validate` report them as well.

---

### W3: Missing Provenance Timestamp

**Severity**: Warning

**Description**: The frontmatter lacks `generated.at`, which records document
provenance. W3 is the only finding for a missing `generated.at`, with or without a
`generated` block. A legacy `timestamp` suppresses W3 but separately triggers W8.

**How to Fix**:
Add `generated.at` in ISO 8601 format:
```yaml
---
type: concept
title: My Concept
generated:
  at: "2024-07-06T00:00:00Z"
---
```

---

### W4: Missing index.md in Directory

**Severity**: Warning (OKF bundle validation only)

**Description**: A directory contains markdown files but no `index.md` file. The `index.md` serves as a directory listing and introduction. A directory that holds only files that are not concepts (W19) does not need one.

**How to Fix**:
Create an `index.md` file in the directory:
```markdown
---
okf_version: "0.3"
---

# Category Name

Overview of this category...

## Contents

- [Concept A](./concept-a.md)
- [Concept B](./concept-b.md)
```

---

### W5: Non-ISO 8601 Date in log.md

**Severity**: Warning (OKF bundle validation only)

**Description**: A `log.md` file has a level-2 heading that is not exactly a
valid ISO 8601 date (`YYYY-MM-DD`), for example a date followed by a topic.

**Example**:
```markdown
## July 6, 2024      # Wrong format
## 2024-07-06 (import)   # Wrong: topic in the heading

- Added new concept
```

**How to Fix**:
Use ISO 8601 format for all `log.md` headings and put a topic in a sub-heading:
```markdown
## 2024-07-06

### Import

- Added new concept
```

`okf-schema lint --check` and `okfreq lint --check` fail on `W5`.

---

### W6: No Schema Found for Type

**Severity**: Warning

**Description**: A file's `type` field does not match any schema in the schema directory, so schema validation cannot proceed.

**Why This Happens**:
- You declared `type: my_custom_type` but there is no `my_custom_type.schema.json` file
- The schema file exists but has a different name

**How to Fix**:

Option 1: Create a schema file matching your type:
```
schemas/
  my_custom_type.schema.json    # Create this file
```

Option 2: Change the `type` to match an existing schema:
```yaml
---
type: concept      # Use an existing schema
---
```

---

### W7: Block-Style Lists in Frontmatter

**Severity**: Warning

**Description**: The frontmatter uses block-style (multi-line) lists instead of inline notation. While valid, this expands the frontmatter vertically, reducing the amount of content visible to coding agents that load only the first N lines of a file.

**Example**:
```yaml
---
type: concept
tags:              # Block-style list
  - important
  - ai
  - llm
---
```

**How to Fix**:
Convert to inline notation:
```yaml
---
type: concept
tags: [important, ai, llm]    # Inline list is more compact
---
```

To automatically fix all W7 warnings in an OKF bundle, run:
```bash
okf-schema lint --path <bundle>
```

> **Note**: The `sources`, `verified`, and `parameters` list-of-mapping
> fields are **exempted** from inline-forcing by `okf-schema lint`. Their block style
> is preserved for readability, so `lint` can still print W7 for one of them: the
> message then gives the inline form to write by hand. A nested list is never
> flattened; a block list that holds lists becomes inline with the same nesting.

---

### W8: Deprecated `timestamp` Field

**Severity**: Warning (migration from an older bundle)

**Description**: The frontmatter uses the deprecated OKF 0.1 `timestamp` field instead
of the `generated.at` field.

**Example**:
```yaml
timestamp: "2026-08-10T14:00:00Z"   # deprecated
```

**How to Fix**:
Replace `timestamp` with a `generated` block:
```yaml
generated:
  at: "2026-08-10T14:00:00Z"
  by: "human:alice"
```

Fix: `okf-schema lint --path <bundle>`. Lint preserves the legacy value as
`generated.at`; it does not invent a `generated.by` actor.

Stable code: `W8`

---

### W9: Deprecated Body `# Citations` Section

**Severity**: Warning (migration from an older bundle)

**Description**: The document body contains a `# Citations` heading. Since OKF 0.2,
citations belong in the `sources` frontmatter field, with markdown footnotes.

**How to Fix**:
1. Add a `sources:` frontmatter list with entries having `resource` and optional `id`.
2. Reference sources in the body using footnote syntax `[^id]`.
3. Remove the body `# Citations` section.

```yaml
sources:
  - id: ref-1
    resource: "https://example.com/paper.pdf"
    title: "Example Paper"
```

```markdown
This claim is supported by the literature.[^ref-1]
```

Fix: Manually migrate citations to `sources:` frontmatter and `[^id]` footnotes.

Stable code: `W9`

---

### W10: Unrecognized Actor String in `verified[].by`

**Severity**: Warning

**Description**: A `verified` entry's `by` is in none of the OKF 0.3 actor forms
(spec section 7): `<producer>/<version>` for agents and tools
(`reference_agent/gemini-2.5-pro`), `human:<id>` for a person, `team:<id>` for a
team, `process:<id>` for an automated process. okf-schema also accepts any
`<prefix>:<identifier>` (`bot:okf-schema`). A dot is allowed in the producer and the
prefix (`langchain.agents/0.3`). The warning does not change the trust tier: a
current entry whose `by` is `human:<id>` makes the concept human-reviewed, and any
other non-empty actor, warned or not, makes it machine-confirmed. To be read as
human-reviewed, the actor must be `human:` followed by an identifier: `human:`
alone counts as machine-confirmed and is warned W10.

**Example**:
```yaml
verified:
  - by: "Alice"     # no recognized form: counts as machine-confirmed
    at: "2026-08-10"
```

**How to Fix**:
Write the actor in a recognized form, `human:<id>` for a person or
`<producer>/<version>` for an agent:
```yaml
verified:
  - by: "human:alice"
    at: "2026-08-10"
  - by: "reference_agent/gemini-2.5-pro"
    at: "2026-08-10"
```

Stable code: `W10`

---

### W11: Stale File

**Severity**: Warning

**Description**: The `stale_after` instant has been reached, meaning the
document may contain outdated information. `stale_after` is an ISO 8601 datetime
with an explicit UTC offset (`Z` or `±HH:MM`), or a date alone, which means the
start of that day in UTC. The concept is stale when the current instant, in UTC, is
at or after it, so the result does not depend on the time zone of the machine.
Unquoted YAML timestamps are handled the same way as quoted strings. An empty or
null `stale_after` is the same as none. A value that cannot be interpreted is
reported as W16 instead.

**Example**:
```yaml
stale_after: 2025-01-01T00:00:00Z   # past instant → W11
stale_after: "2025-01-01"           # past date (start of the day, UTC) → W11
```

**How to Fix**:
Either update the content and set a new `stale_after` value, or remove the field:
```yaml
stale_after: 2027-01-01T00:00:00Z   # updated future instant
```

Stable code: `W11`

---

### W12: Unmatched Footnote Reference

**Severity**: Warning

**Description**: A body footnote reference `[^id]` has no corresponding entry in the
`sources` frontmatter list with a matching `id`. The message prints the source id.

**Example**:
```markdown
See the paper.[^ref-1]
```
Without a `sources` entry having `id: ref-1`.

**How to Fix**:
Add the corresponding `sources` entry:
```yaml
sources:
  - id: ref-1
    resource: "https://example.com/paper.pdf"
```

Stable code: `W12`

---

### W13: Path Field Does Not Resolve

**Severity**: Warning

**Description**: A path field names a file that does not exist. One resolver serves
every path field:

- a value with a URI scheme is a URL and is not checked on disk;
- a value that starts with `/` resolves from the bundle root;
- any other path resolves from the directory of the file that holds it;
- percent-encoding is decoded and a `#fragment` is ignored;
- a path that leaves the bundle, symbolic links followed, is external: it is never
  read or tested on disk, and no missing file is reported.

| Field | Checked in |
|-------|------------|
| `sources[].resource` | every bundle. In an older bundle a path is also tried from the bundle root, and accepted there with no finding |
| `resource`, `computation`, `executor.resource`, `attester.resource`, `superseded_by` | OKF 0.3 bundles only |

A `sources[].resource` that is a scope descriptor rather than a path is not
reported. The message names the field, the value and the directory it was resolved
from. When the file exists from the bundle root, it gives the `/` form to write.
Path fields are not graph edges: `graph`, `backlinks` and the `links` and
`backlinks` written by `lint` keep using Markdown links of the body only.

**Example**:
```yaml
sources:
  - resource: "docs/missing-file.pdf"   # file does not exist
```

**How to Fix**:
Correct the path, write it from the bundle root (`/docs/file.pdf`) or from the
directory of the file, or use a full URL:
```yaml
sources:
  - resource: "https://example.com/paper.pdf"
```

Stable code: `W13`

---

### W14: Stale or Invalid OKFKB Derivation Graph

**Severity**: Warning (OKFKB bundle validation only)

**Description**: An authored `derived_from` entry is not an existing canonical
bundle-relative, extensionless document path, or the CLI-computed `derives_to`
reflection is missing or stale. Validation reports this condition without
modifying files.

**How to Fix**:

Correct invalid authored paths, then recompute managed graph fields:

```bash
okfkb update <bundle>
```

Do not edit fields below this frontmatter separator manually:

```yaml
# knowledge graph fields generated automatically — do not edit manually
derives_to: []
```

Stable code: `W14`

---

### W15: File-Link Check Skipped

**Severity**: Warning (only when `--check-links` is enabled)

**Description**: A file-link check could not be resolved because the required
bundle/project root is unavailable or filesystem access prevents inspection
of the target or matching candidate. The CLI reports the affected field and
the reason. A missing stem in an available bundle is an E10 error.

**How to Fix**:
- Supply `--bundle-root` for generic standalone `validate-md` checks when
  bundle-relative or filename-stem links are intentional.
- Supply `--project-root` for project-relative links.
- Ensure the intended Markdown target exists in the bundle.

W15 is advisory and does not fail validation unless strict mode is enabled. It
is never emitted when file-link checking is disabled.

---

### W16: Unparseable `stale_after`

**Severity**: Warning

**Description**: `stale_after` is present but is not a date or an ISO 8601
datetime with an explicit UTC offset, so the staleness check (W11) cannot run. The
concept is never presented as fresh: `okf-schema trust` prints `stale: malformed`,
`okf-schema list` prints `[STALE?]` where it prints `[STALE]` for a stale concept,
and the API gives `stale_malformed` (`stale` stays `False`). Typical causes are a
typo (`tomorrow`), a datetime without an offset such as `2026-12-31T00:00:00` (it
names a different instant in every timezone, so it is not guessed), or a non-string
value such as a number. An empty or null `stale_after` is treated as absent and does
not trigger W16.

**Example**:
```yaml
stale_after: 2026-12-31T00:00:00      # no UTC offset → W16
stale_after: tomorrow                  # not a date → W16
```

**How to Fix**:
Write the value as an ISO 8601 datetime with an offset, or remove the field:
```yaml
stale_after: 2026-12-31T00:00:00Z
```

Stable code: `W16`

---

### W17: Schema File Cannot Be Parsed

**Severity**: Warning

**Description**: A schema file in the schema directory (`_schema/` or the
directory given with `--schema-db` / `--schemas-dir`) cannot be used. The file
has a syntax error (JSON, JSON5 or YAML), is not UTF-8, holds a value the parser
cannot read (such as the date `2026-13-45`), cannot be opened, or its top-level value
is not a mapping (for example a list or a number). The type named by the file
stays **without schema**, so its documents are not checked against it and
receive `W6`. The message always carries the file name and the reason:

```text
schema file 'note.schema.json' cannot be parsed: Expecting property name enclosed in double quotes: line 2 column 1 (char 19)
schema file 'task.schema.yaml' cannot be parsed: top-level value must be a mapping, got list
schema file 'task.schema.yaml' cannot be parsed: not valid UTF-8 (line 1, byte 0xe9)
schema file 'task.schema.yaml' cannot be parsed: month must be in 1..12
```

The finding's path is the schema file. The rule is identical for
`.schema.json`, `.schema.json5`, `.schema.yaml` and `.schema.yml`.

**How to Fix**: Correct the syntax, or make the file a mapping that holds a JSON
Schema (`type: object`, `properties`, ...).

W17 fails validation only in `--strict` mode. `okfreq validate`, `status` and
`report` list it but never count it as an error.

---

### W18: log.md Dates Repeated or Out of Order

**Severity**: Warning (OKF bundle validation only)

**Description**: OKF section 9 lists log entries newest first. A date heading
repeats an earlier date or is newer than the heading above it.

**How to Fix**: Keep one `## YYYY-MM-DD` heading per date, newest first, and
append new entries to the existing section of their date.
`okf-schema lint --check` and `okfreq lint --check` fail on `W18`.

---

### W19: File Is Not a Concept

**Severity**: Warning (OKF bundle validation only)

**Description**: A `.md` file that is not reserved (`index.md`, `log.md`) has no
frontmatter, or has frontmatter with no `type`. It is not a concept: it can be an
annex, a `README.md` or an `AGENTS.md`. W19 is the only finding for the file and
no other check runs on it, apart from W26 (see below). The message says which of
the two is missing.

The file is left out of the bundle's relations: `list`, `search`, `graph`,
`backlinks`, the generated indexes, the okfkb navigation commands and the concept
counts of `stats`. `lint` and `okfkb update` never write `links`, `backlinks` or
`derives_to` in it. A concept may link to it, and the link is valid for W2. A
directory that holds only such files does not need an `index.md` (W4). `show` still
prints it.

W19 fails `okf-schema validate --strict`, like every warning. `okfkb validate` (and
`okf-schema kb validate`) prints it but does not fail on it, nor on `W25` to `W28`;
any other warning still fails there. `okfreq` keeps an error for a `.md` under
`tiers/` with no frontmatter or no `id`: an annex of a requirements bundle goes
outside `tiers/`.

A closing line such as `----` written above `type` ends the frontmatter there, so
the file gets W26 beside W19. An opening line that is not exactly `---` does not
by itself give W19: the block is still read, with W26, and the file gets E1
instead when that line makes the YAML unreadable, as `----` does.

**Example**:
```markdown
# Notes

This file has no frontmatter.
```

**How to Fix**:
Nothing, if the file is an annex. To make it a concept, add frontmatter with a
`type`:
```markdown
---
type: concept
title: Notes
---
```

---

### W20: Source Entry Without `resource`

**Severity**: Warning

**Description**: A `sources` entry has no `resource`. The entry is ignored.

**Example**:
```yaml
sources:
  - id: paper-1
    title: "My Paper"   # missing `resource`
```

**How to Fix**:
Add `resource: <URI-or-path>` to the entry, or remove it:
```yaml
sources:
  - id: paper-1
    resource: "https://example.com/paper.pdf"
    title: "My Paper"
```

---

### W21: Incomplete `verified` Entry

**Severity**: Warning

**Description**: A `verified` entry has no `by` or no `at`. The event is ignored for
the trust tier. In an OKF 0.3 bundle, W21 also reports an `at` that cannot be read.
A single mapping in `verified` reads as a list of one event.

**Example**:
```yaml
verified:
  - method: "peer-review"   # missing `by` and `at`
```

**How to Fix**:
Add both fields:
```yaml
verified:
  - by: "human:alice"
    at: "2026-08-10"
    method: "peer-review"
```

---

### W22: Incomplete `generated` Block

**Severity**: Warning (OKF 0.3 bundles only)

**Description**: A `generated` block has no `by`, or has an `at` that cannot be
read. W22 never reports a missing `at`: W3 does. It is not given for a bundle that
declares `"0.1"`, `"0.2"` or no version.

A usual cause is a file written by `okf-schema new`: it records `generated.at` and
leaves `generated.by` as `''` for the author to fill in, so the file has W22 until
`by` is set. `new` prints its own reminder, which also appears in bundles that do
not get W22.

**Example**:
```yaml
generated:
  at: "2026-08-10T14:00:00Z"   # missing `by`
```

**How to Fix**:
Set `generated.by` to the producer (`<producer>/<version>`, `human:<id>`) and
`generated.at` to an ISO 8601 date-time with an offset (a date alone is the start
of that day in UTC):
```yaml
generated:
  at: "2026-08-10T14:00:00Z"
  by: "human:alice"
```

---

### W23: `superseded_by` Not Used as OKF 0.3 Defines It

**Severity**: Warning (every bundle)

**Description**: OKF 0.3 defines `superseded_by` as one path to the concept that
replaces this one, written with `status: deprecated`. W23 has two cases:

- `superseded_by` is a list. The message says that OKF 0.3 takes a single path and
  that the order of the old list means nothing. It gives the rule of choice (the main
  replacement is the one a reader who follows a link to this document should land
  on, because links are rewritten to it) and one block per list item: its title,
  description and state, then the two fields to paste if this item is the main one,
  `superseded_by` with its path in the `/` form and `replaced_by` with the other
  items. An item is looked up as a path, as a path without `.md`, then as a file name
  without `.md`. An item that matches no file, or several, is shown as such and has
  no field to paste. `validate-md` without `--bundle-root` looks nothing up.
  When the project's own schema still declares `superseded_by` as a list, the message
  also names the schema file and the two properties to write in it.
- `superseded_by` is set and `status` is not `deprecated`. Add `status: deprecated`.

`replaced_by` is our own OKF-KB extension: a list of the other replacements, in the
same forms as `supersedes` and `contradicted_by`. `kb_status: superseded` is written
together with `status: deprecated`. `okfkb update` rewrites links to a deprecated
concept to its `superseded_by` path; `replaced_by` is never used for a link.

**Example**:
```yaml
status: deprecated
superseded_by: [/findings/new-a.md, /findings/new-b.md]   # a list → W23
```

**How to Fix**:
Keep one path and move the others:
```yaml
status: deprecated
superseded_by: /findings/new-a.md
replaced_by: [/findings/new-b.md]
```

---

### W24: Unknown OKF Version

**Severity**: Warning (once per bundle, on the root `index.md`)

**Description**: `okf_version` is a value this tool does not know (`"v0.2"`,
`"0.2.1"`, `"1.0"`, a typo). The known versions are `"0.1"`, `"0.2"` and `"0.3"`.
The OKF 0.3 rules were applied, best effort: the bundle is never refused. The
message gives the value found. `validate-md` reads the version from `--bundle-root`
when it is given.

**How to Fix**: Write `okf_version: "0.3"` in the frontmatter of the root
`index.md`, or the older version the bundle was written for.

---

### W25: Root Index Frontmatter Cannot Be Read

**Severity**: Warning (once per bundle, on the root `index.md`)

**Description**: The root `index.md` has a frontmatter block that cannot be read, so
all its keys, `okf_version` included, are ignored. The bundle is then read as one
that declares no version. The message gives the cause:

| Cause | Example | Fix given |
|-------|---------|-----------|
| Invalid YAML, a duplicate key included (the message gives the parser problem and the line in the file) | `okf_version: "0.3` | Correct the YAML at that line |
| Not a mapping (the message says what was found) | a list, or a lone text | Write `key: value` lines, such as `okf_version: "0.3"` |
| A value that cannot be read, such as a date that does not exist | `generated_at: 2026-13-45` | Correct the value |
| The block is never closed | `---` and keys, with no second `---` | Add a line `---` after the last key |
| A byte order mark stands before the first `---` | file saved as "UTF-8 with BOM" | Save the file as UTF-8 without it |

A file with no frontmatter gets no W25, and neither does an empty block or one that
holds only comments. A file that starts with a `---` rule, with no closing line and no
`key:` line below it, has no frontmatter. W25 never comes with W24: an unreadable
block declares no version. `validate-md` gives it once when `--bundle-root` names the
bundle.

**Example** (the closing quote is missing):
```markdown
---
okf_version: "0.3
---

# Contents

- [Concept A](concept-a.md)
```

**How to Fix**: Apply the fix of the message. `validate --strict` fails on W25;
`okfkb validate` prints it and does not fail on it.

---

### W26: Frontmatter Line Is Not Exactly `---`

**Severity**: Warning (OKF bundle validation and `validate-md`, one per line)

**Description**: A line that opens or closes the frontmatter is not exactly `---`:
for example `----`, `---text`, or `---` followed by spaces or tabs. This tool accepts
some of these lines, OKF 0.3 (sections 4 and 11.1) does not. The message gives the
line number, the line (cut at 40 characters) and whether it opens or closes the
block. When it closes the block, everything below it is read as the body: if the
frontmatter goes on, remove the line. W26 can come with E1 and W19. A nested
`index.md` or a `log.md` with frontmatter gets E3 only. Lines ending in CRLF are
accepted.

**Example**:
```markdown
---
type: Note
----
```

**How to Fix**: Write `---` alone on that line. `okf-schema lint` may remove trailing
spaces after `---`; it never changes a `----` line. `validate --strict` fails on W26;
`okfkb validate` prints it and does not fail on it.

---

### W27: index.md Has No Section of Links

**Severity**: Warning (OKF bundle validation only)

**Description**: OKF section 8 groups the entries of an `index.md` under a heading.
The file has no heading (`#` to `######`, or underlined) with a link below it. An
inline link, a reference link, an autolink and an `<a href>` count; an image does
not, and neither does anything inside a fenced code block or an HTML comment. A
folder that holds no concept, directly or below, gets no W27.

**Example** (a link, but no heading):
```markdown
- [Concept A](concept-a.md)
```

**How to Fix**: Write a heading such as `# Contents` and list the links below it.
`okf-schema index` or `okfkb update` writes the list. When the file holds text with
no heading, add the heading by hand above the list. A new concept in a new bundle
gives W27 on the root `index.md` until the index is generated. `validate --strict`
fails on W27; `okfkb validate` prints it and does not fail on it; `okfreq` does not
report it.

---

### W28: log.md Has Entries and No Date Heading

**Severity**: Warning (OKF bundle validation only)

**Description**: OKF section 9 groups the entries of a `log.md` by date. The file has
entries and no heading that is exactly a valid `YYYY-MM-DD` date (at any level,
indented by up to 3 spaces, or underlined). An empty log, or one with only a title,
gets no W28. A log that gets W5 does not get W28: both have the same fix.

**Example**:
```markdown
# Log

- Added the first concept.
```

**How to Fix**: Put each entry under a heading `## YYYY-MM-DD`, newest first.
`validate --strict` fails on W28; `okfkb validate` prints it and does not fail on it.

---

## Informational Codes (I1)

Informational findings explain a situation without asking for a fix. They are
shown as `INFO`, are never counted as warnings or errors, and never fail
validation, **not even with `--strict`**.

### I1: Schema File Is Empty

**Severity**: Informational

**Description**: A schema file exists but holds no schema: the file is empty,
contains only whitespace, or (JSON5, YAML) contains only comments. Plain JSON has
no comments, so a JSON file with only a comment is a syntax error (`W17`). This is the state of
a schema file that was just created and not filled yet. The type stays **without
schema**, so its documents receive `W6`, and the file name is reported:

```text
schema file 'task.schema.yaml' is empty
```

The finding's path is the schema file. The rule is identical for
`.schema.json`, `.schema.json5`, `.schema.yaml` and `.schema.yml`.

**How to Fix**: Write the schema, or delete the file if the type should not have one.

---

### Contract for editors and other consumers

Tools built on okf-schema should show the same outcomes for the same file:

| File content | Code | Message | Type has schema |
|--------------|------|---------|-----------------|
| Empty or whitespace-only (any format), or comments only (JSON5, YAML) | `I1` (info) | `schema file '<name>' is empty` | No |
| Syntax error, not UTF-8, a value that cannot be read, or unreadable file | `W17` (warning) | `schema file '<name>' cannot be parsed: <parser error>` | No |
| Valid syntax but top-level value is not a mapping | `W17` (warning) | `schema file '<name>' cannot be parsed: top-level value must be a mapping, got <type>` | No |
| A mapping | none | none | Yes |

`<name>` is the file name without its directory. From Python,
`okf_schema.validator.load_schema_database_with_diagnostics` returns the same
findings as `Finding` records with `code`, `message` and `path`.

---

## Exit Codes

| Exit Code | Meaning |
|-----------|---------|
| **0** | Validation passed (no errors; warnings allowed unless `--strict` mode; informational findings never fail) |
| **1** | Validation failed (errors found, or warnings in `--strict` mode) |
| **2** | The bundle holds a link that leaves it (see below). No finding is printed, nothing is written and nothing outside the bundle is read |

### A link that leaves the bundle

`validate`, `list`, `index`, `backlinks`, `lint`, `stats` and the okfkb commands
refuse a bundle that holds a link to the outside: any file or directory below the
bundle root whose real path is outside it (a symbolic link, a Windows junction),
`_schema/` and the schema files in it included. The command prints
`Error: Concept path is outside the bundle: PATH (bundle: BUNDLE)`, where `PATH`
is the link as seen from the bundle root, and exits with code 2, whatever the
options (`--strict`, `--check` and `--diff` included). Dot names (`.venv`) and links
whose target is inside the bundle are not concerned.

**How to fix**: copy the content into the bundle, or remove the link. To share
schemas between bundles, copy them into each one, or name their directory with
`--schema-db`, which is not a link. URLs, Markdown links and path fields are not
concerned. The `okfreq` commands that load the requirements refuse a link that
leaves `tiers/` in the same way, with exit code 2 and the `tiers/` folder as the
bundle: see {ref}`okfreq-tiers-link`.

---

## Using `--strict` Mode

By default, validation passes as long as there are no errors (warnings are allowed):
```bash
okf-schema validate --path my-bundle          # Exit 0 (2 warnings, 0 errors)
```

With `--strict` mode, even warnings cause validation to fail:
```bash
okf-schema validate --path my-bundle --strict # Exit 1 (2 warnings, 0 errors)
```

Use `--strict` in CI/CD pipelines to enforce best practices.

---

## Validation Scope

### Bundle Validation (`validate`)

When validating an OKF bundle, the following checks are applied:

**All Markdown files**: E1, E4, E8, E10, W1, W2, W3, W6-W13, W16, W19-W23, W26 (a file that is not a concept gets W19 only, with W26 when a frontmatter line is not exactly `---`)
**Root `index.md`**: W24, W25, W26
**Schema directory**: W17, I1 (reported for every schema file that yields no schema)
**Reserved files**: E1 (not UTF-8), E3, W2 for `index.md` and `log.md`, W27 for `index.md`, W5, W18 and W28 for `log.md`
**Bundle structure**: W4

Non-Markdown files are not concept documents and are ignored by document
validation. They may be stored in the bundle and referenced as attachments from
Markdown concepts.

### Standalone Validation (`validate-md`)

When validating standalone markdown files without a bundle, the following checks are applied:

**All files**: E1 (an `index.md` or `log.md` input too, when it is not UTF-8), E4, E8, E10, W1, W3, W6-W13, W15, W16, W19-W23, W26
**Schema directory** (`--schemas-dir`): W17, I1

**Not applied** (bundle-specific):
- W2 (broken links require a common root for resolution)
- W4 (directory structure validation)
- W14 (OKFKB derivation graphs require a bundle and local schema)
- E3 (bundle structure rules)
- W5, W18, W28 (`log.md` rules)
- W27 (needs the folder of the `index.md`)
- W24, W25 (need the root `index.md`; given once when `--bundle-root` names a bundle that declares an unknown version, W24, or whose frontmatter cannot be read, W25)

---

## Examples

### Example 1: Fix E1 (and W19)

**Original**:
```markdown
---
title: [My Concept
---

# My Concept

Description of the concept.
```

**Problem**: Unparseable frontmatter (E1). A file with no frontmatter at all gets W19
instead: it is not a concept, and nothing else is checked.

**Fixed**:
```markdown
---
type: concept
title: My Concept
description: Description of the concept
---

# My Concept

Description of the concept.
```

---

### Example 2: Fix E4 (Schema Error)

**Schema** (`concept.schema.json`):
```json
{
  "type": "object",
  "properties": {
    "type": { "enum": ["concept"] },
    "title": { "type": "string" },
    "category": { "enum": ["AI", "Engineering", "Other"] }
  },
  "required": ["type", "title", "category"]
}
```

**File with E4 error**:
```yaml
---
type: concept
title: My Concept
category: Biology     # Not in allowed enum
---
```

**Fixed**:
```yaml
---
type: concept
title: My Concept
category: AI          # Must match allowed values
---
```

---

### Example 3: Fix W1 + W3

**Original**:
```yaml
---
type: principle
---
```

**Problems**: Missing `title` (W1), missing `description` (W1), and missing
`generated.at` (W3)

**Fixed**:
```yaml
---
type: principle
title: Keep Frontmatter Compact
description: Coding agents load the first N lines; block-style lists reduce visible content
generated:
  at: "2024-07-06T00:00:00Z"
---
```
