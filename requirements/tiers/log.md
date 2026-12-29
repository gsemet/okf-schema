# Update Log

## 2026-12-29

### A new knowledge base is up to date, and any file name can be listed

- Why: `okfkb update --check` failed right after `okfkb init`, and a file name that is not
  valid Unicode ended `okfkb update`, `okf-schema index` and one validation message in a
  `UnicodeEncodeError`.
- Changed: [SwRS-OKFSCHEMA-OKFKB-002](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-002.md) (new scenario
  S5) and [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) (new scenario
  S8). Lifecycles unchanged.
- Decision: `okfkb init --force` over concepts still leaves the indexes to the next
  `okfkb update`; only the invalid characters of a name are percent-encoded in a link.

## 2026-12-28

### The reports leave out retired requirements and read the tests of exempt ones

- Why: a use case read `missing` in the JSON and Markdown reports for a superseded
  behavior, or for an exempt one that had a test, while the HTML read the first case
  as tested; retired requirements also counted as coverage targets (CR-139).
- Changed: [SwRS-OKFSCHEMA-OKFREQ-004](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-004.md) (new
  scenarios S6 and S7) and
  [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) (S10: the
  three reports now agree). Lifecycles unchanged.
- Decision: in the two linked-SwRS modes an exempt SwRS with no test still keeps its
  use case `missing`, and `format_version` stays 3.
- Also: [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) (S7) now
  says that a file name that is not valid Unicode is printed with its escape instead of
  ending the command.

### `okfkb update --check` and `--diff` write nothing

- Why: both options wrote the indexes while saying they only reported, `--check` could exit 0
  on a knowledge base that the next run changed, and an unreadable `base.schema.yaml` was
  called missing without its cause (CR-138).
- Changed: [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) (new scenario
  S6) and [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md) (S6).
  Lifecycles unchanged.
- Decision: a pending index or rewritten link makes `--check` exit 1, as a pending lint fix
  does; a skipped index does not.
- Added: scenario S7 of SwRS-OKFSCHEMA-OKFKB-004. `okfkb` writes UTF-8 as `okf-schema`
  does: on a redirected Windows output, `--diff` of a title outside cp1252 and the
  `Superseded links` line ended in a `UnicodeEncodeError`.

### `okfreq move` and `okfreq purge` say what they did not see or rewrite

- Why: a folder outside the project was not scanned without a word, an ID in another letter
  case was left behind, a move could add a `W008` and leave a reference definition pointing
  nowhere unsaid, and a purge left lines with only a comma (CR-136).
- Changed: [SwRS-OKFSCHEMA-OKFREQ-022](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-022.md) (S1 and S3)
  and [SwRS-OKFSCHEMA-OKFREQ-025](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-025.md) (S1 and S2).
  Lifecycles unchanged.
- Decision: a reference definition is computed again where CommonMark reads one, without a
  Markdown parser at run time; one behind a tab, or indented four spaces or more after
  another definition, is listed for the user instead.

### Unreadable files and impossible dates give an error

- Why: a `.md` file that is not UTF-8, or a date such as `2026-13-45`, ended in a traceback, and
  some commands left such a file out in silence (CR-137).
- Changed: [SwRS-OKFSCHEMA-CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md) (new scenario S11),
  [SwRS-OKFSCHEMA-CORE-003](swrs/core/SwRS-OKFSCHEMA-CORE-003.md) (S6),
  [SwRS-OKFSCHEMA-CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md) (S8),
  [SwRS-OKFSCHEMA-CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md) (S6),
  [SwRS-OKFSCHEMA-CORE-008](swrs/core/SwRS-OKFSCHEMA-CORE-008.md) (S2 names the two causes),
  [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) (S5) and
  [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md) (S6). Lifecycles
  unchanged.
- Decision: a file that cannot be read is treated as a file with invalid YAML, with the same
  exit code, and no command rewrites it.
- Decision: no encoding is guessed or converted.

## 2026-12-27

### No traceback, and no error counted as a warning

- Why: a missing `config.yml`, an empty `scopes:` key or a folder of copies that could not be
  removed ended in a traceback, `config-merge` could write a configuration that no command
  reads again, and an error whose path starts with `W` was counted as a warning (CR-135).
- Changed: [SwRS-OKFSCHEMA-OKFREQ-005](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-005.md) (new scenario
  S8), [SwRS-OKFSCHEMA-OKFREQ-006](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-006.md) (new scenario S3),
  [SwRS-OKFSCHEMA-OKFREQ-022](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-022.md) (S4 and S5) and
  [SwRS-OKFSCHEMA-OKFREQ-025](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-025.md) (S4). Lifecycles
  unchanged.
- Decision: a finding is a warning by its code, never by its first letter.
- Decision: the merged configuration, not the imported file, passes the checks of loading.
- Decision: a folder of copies that stays is one warning; it never changes the result.

### Warn about four breaks of OKF 0.3

- Why: a bundle could break OKF 0.3 and pass `validate --strict` with no finding (CR-134).
- Changed: [SwRS-OKFSCHEMA-CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md) gains scenario S10
  (`W25` to `W28`) and S6 allows `W26` beside `W19`;
  [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) gains scenario S4;
  [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md) S2 names `W25`, `W26`
  and `W28`, and leaves `W27` out. Lifecycle unchanged (`proposed`).
- Decision: the four codes are warnings. They fail `okf-schema validate --strict`, and neither
  `okfkb validate` nor `okfreq` fails on them.
- Verification: `tests/test_okf03_breaks.py`, `tests/test_okf03_lint_output.py` and the examples
  of `docs/spec/okf-schema.md`.

### Purge retired requirements

- Why: a superseded or deprecated requirement could only be deleted one at a time, so a
  bundle kept growing with requirements that are no longer in force (CR-129).
- Added: [SwRS-OKFSCHEMA-OKFREQ-025](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-025.md), derived from
  StRS-OKFSCHEMA-OKFREQ-001 and related to OKFREQ-007 and OKFREQ-011: `okfreq purge`.
  Lifecycle `proposed`.
- Decision: a purge is refused while a requirement that stays or a marker cites a retired
  one; it never corrects a citation for the user.
- Decision: the mapping holds the end of the `superseded_by` chain, and `replaced_by` is
  shown only.
- Limit: the purged text stays only in version control, and a killed process restores
  nothing; a second purge finishes it.

### Optional wording checks, one level for each rule

- Why: the shipped guideline says how a requirement is written, and no command checked it
  (CR-130).
- Added: [SwRS-OKFSCHEMA-OKFREQ-024](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-024.md), derived from
  StRS-OKFSCHEMA-OKFREQ-001: the `wording` setting, the finding `W007`, the level `error` and
  the scenario kinds. Lifecycle `proposed`. It was numbered 021 by `okfreq new` and renumbered
  to 024, because 021, 022 and 023 are taken by other changes of the batch.
- Decision: a rule that is not listed is off, so an existing project has no new finding; a new
  project has the ten rules as warnings.
- Decision: this repository turns on only `implementation_detail`, `title_length`, `sections`
  and `use_case_diagram`, the rules its bundle meets. A rule is added when the bundle meets it.
  No existing requirement is rewritten.
- Limit: the rules read the form of a text, never its meaning; the verbs are English and
  `SHALL` is the only keyword read.

### The standard a scope follows, and its known deviations

- Why: a project that implements a published standard had nowhere to name it and to list
  where it differs, so a reader of the reports could not tell (CR-131).
- Added: [SwRS-OKFSCHEMA-OKFREQ-023](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-023.md):
  `scopes.<scope>.follows` in `config.yml`, the `known_deviation` field, the warning `W008`
  and the standard in every report format. It was numbered 021 by `okfreq new` and renumbered
  to 023, because 021 and 022 are taken by changes not merged yet.
- Declared: the scope `core` follows OKF 0.3. Only `known_deviation` was added to
  [CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md),
  [CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md),
  [CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md),
  [CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md) and
  [CORE-010](swrs/core/SwRS-OKFSCHEMA-CORE-010.md), from the differences that
  `okf-schema-vs-spec.md` already lists. Their bodies, scenarios, ID, UUID and lifecycle are
  unchanged.
- Decision: the report states what the project wrote and does not prove conformance. Only
  adding a `known_deviation` keeps an approval; changing or removing one does not.

## 2026-12-26

### Move a requirement to another scope

- Why: an ID holds its scope, so reorganising scopes meant `okfreq new` and
  `okfreq supersede` for each requirement, which left a retired file behind every time.
- Added: [SwRS-OKFSCHEMA-OKFREQ-022](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-022.md), proposed,
  for `okfreq move`.
- Amended: [SwRS-OKFSCHEMA-OKFREQ-002](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-002.md) and
  [SwRS-OKFSCHEMA-OKFREQ-011](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-011.md): the number of a
  moved ID counts and is never given again.
- Decision: a moved requirement keeps its approval, because only its number changes, and
  nothing stays at the old ID but `retired_ids` and the mapping file. There is no
  forwarding requirement.
- Decision: `okfreq move` is the only way to change an ID. The packaged guideline and
  skills say so; the default configuration and the schemas are unchanged.
- Also: `okfreq retire` now shares the `config.yml` write, which adds the ID to
  `retired_ids` and leaves every other line as written, without folding long values again.
- Verification: `tests/test_okfreq_move.py`, the `move_requirement` outcome of the
  showcase and `just preflight`.

### Compare two traces after renumbering or merging requirements

- Why: moving requirements to other scopes or merging them rewrites markers, and nothing
  showed that no file, marker or scenario fragment was lost. `okfreq trace --json` listed
  a file once however many markers it held.
- Added: [SwRS-OKFSCHEMA-OKFREQ-021](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-021.md), proposed,
  for `okfreq trace-compare` and its mapping file.
- Amended: [SwRS-OKFSCHEMA-OKFREQ-003](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-003.md) adds S4,
  the `marker_counts` key of `trace --json`.
- Decision: an old ID may stay in the bundle once no marker names it, since a superseded
  requirement is kept; a mapping that names an old ID absent from the before trace is
  unusable input, so that a typing error cannot pass for a comparison.
- Decision: the check is run when requirements are renumbered. It is not an authoring rule,
  so the packaged guideline and the default configuration are unchanged.
- Verification: `tests/test_okfreq_trace_compare.py`, the `trace_compare` outcome of the
  showcase and `just preflight`.

### A requirement in force with a missing marker is reported, and a meaning audit

- Why: `okfreq validate` passed a bundle where an approved or proposed SwRS had no
  implementation or no test marker, and the gardening skill did not say how to judge what no
  command can decide (CR-127).
- Amended: [SwRS-OKFSCHEMA-OKFREQ-005](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-005.md) adds S7: the
  finding `W006` and the `missing_markers` setting. ID, UUID and lifecycle are unchanged.
- Amended: [SwRS-OKFSCHEMA-OKFREQ-008](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-008.md) adds S5, the
  meaning audit of the gardening skill, and lists its reference in `agent_skill_files`.
- Decision: the level is `warning` by default, so an existing project keeps exit 0. This
  repository sets `missing_markers: error` in its own `config.yml`.
- Decision: there is no level that hides the finding and no setting per scope or tier; an
  `annotation_exemption` is the way out for one requirement.
- Decision: a scope folder given as an absolute path outside the project is not scanned, and
  no such path is written into a requirement; the warning of `okfreq trace` names no path.
- Limit: a marker shows a link, not that a test passes. The audit is guidance for an agent; no
  test measures what it finds.

### A link that leaves tiers/ is refused by every okfreq command that loads the requirements

- Why: a Windows junction under `tiers/` that leads outside was entered by the loader, and
  every command failed with exit 1 and a frontmatter error on a file the project does not own.
  A symbolic link was refused by `validate` and `lint` only (CR-123).
- Amended: [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md) S4, its
  title and its steps. ID, UUID and lifecycle are unchanged.
- Amended: [SwRS-OKFSCHEMA-CORE-010](swrs/core/SwRS-OKFSCHEMA-CORE-010.md), Boundaries: it
  said that only `okfreq validate` and `lint` report the refusal and still load `tiers/`.
  Every `okfreq` command that loads the requirements now refuses before reading them.
  Scenarios, ID, UUID and lifecycle are unchanged.
- Decision: the check of `okf-schema` is reused before any file is listed, so a symbolic link
  to a file is refused too, the refusal is printed alone, and the Python API raises
  `BundleBoundaryError`. `status` and `generate-report` no longer exit 0 with such a link.
  Dot names keep their behaviour.

### Form of a requirement, scopes and standards in the shared guideline

- Why: the guideline said little about what a good requirement looks like. A large project had
  statements with several SHALLs, implementation details in titles, scopes that copied its test
  groups and requirements that specified only additions to a standard without saying so (CR-126).
- Amended: [SwRS-OKFSCHEMA-OKFREQ-002](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-002.md) adds S5: the
  installed guideline states the form of a requirement per tier, what a scope is and how to treat
  a standard.
- Decision: the guideline gives no word or character limit and describes no check or field that
  does not exist. It guides new and edited requirements; existing ones stay valid.
- Decision: the two shipped texts that contradicted it (the `title` description of a new
  project's schema, the "Scopes" row of the `okfreq-setup` skill) and the example titles of the
  documented commands follow it.

## 2026-12-23

### Chosen example and coloured excerpts in the HTML report

- Why: the example of the home page was the first requirement that fitted, which a project
  could not change, and its code excerpts were plain text with no line numbers. A project now
  names the example with `report_example`, is told when that entry cannot be shown, and the
  excerpts are numbered, mark the marker line and are coloured by language.
- Amended: [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) adds S15 to
  S17; its S13 now allows the muted hues of the excerpts in the neutral look.
- Decision: the entry only chooses the requirement. The choice of excerpt stays the first
  marker of each kind, and an unusable entry warns rather than fails, so that a renamed or
  retired requirement does not break a documentation build.
- Decision: a use case named there is told that it has no code marker, not that it has no
  scenario: it declares main paths. A value that is not text, whatever it holds, gives the
  same warning as any other value that is not an ID.

## 2026-12-18

### Draw the use case diagrams as SVG at generation

- Why: the report loaded Mermaid in the reader's browser, so a diagram could not take the host
  site's colours and needed a script. `okfreq generate-report` now draws each use case diagram
  as an SVG with headless Chromium (extra `okf-schema[diagrams]`), with its colours as seven
  `--okfreq-diagram-*` settings (CR-121). Round 2: the sticky setting (the note of a sequence
  diagram, yellow in Mermaid whatever the theme) is the seventh, the arrows follow the text
  setting as in Mermaid, and no named colour is left in a drawing.
- New: [SwRS-OKFSCHEMA-OKFREQ-020](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-020.md), proposed, from
  StRS-OKFSCHEMA-OKFREQ-001. [StRS-OKFSCHEMA-OKFREQ-001](strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md)
  gains a use case diagram of its own paths.
- Amended: [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) S2 and S13
  (`mermaid.min.js` only for an undrawn diagram, the diagram defaults),
  [SwRS-OKFSCHEMA-OKFREQ-018](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-018.md) S1 (bodies hold the SVG;
  the manifest `diagram` stays the source) and
  [SwRS-OKFSCHEMA-OKFREQ-019](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-019.md) S1 and S5 (seven settings).
  Their IDs, UUIDs and lifecycles are unchanged, and this entry approves nothing.

### Close the gaps found in a trial of the embeddable chunks

- Why: a host (Markdown OKF Studio) that embedded the chunks needed more from the manifest and
  fewer overrides (CR-120). The manifest gains the home figures, the figures of each scope, the
  file, the source and test files and the known limits of each requirement, and a `links` key;
  `--html-chunks` gains `--folder-links`; a retired requirement shows its file; the map rounds
  half up, dashes an option pill by a rule and no longer underlines; the counts have
  `--okfreq-count`; the search texts come from two attributes; the search field keeps the focus
  ring. The manifest stays at format 1: every change is an addition.
- [SwRS-OKFSCHEMA-OKFREQ-018](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-018.md) S2 names the new
  figures and requirement keys and gains S6 (`--folder-links`),
  [SwRS-OKFSCHEMA-OKFREQ-019](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-019.md) S1, S2 and S4 name the
  count setting, the search focus ring, the pill dash and the search attributes, and
  [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) S4 names the file of a
  retired requirement and S14 the numbers and the underline of the map. Their IDs, UUIDs and
  lifecycles are unchanged, and this entry approves nothing.

## 2026-12-17

### Make the report's default look neutral and teach how to embed it

- Why: a host such as Markdown OKF Studio had to override warm defaults with class rules to get
  its own look (CR-119; Q33, Q36, Q37, Q38, Q39). The default look is now neutral, with no warm
  tint: black text, `#333333` links and focus, a dark grey path 1 and a neutral apart grey. The
  focus ring now reads `--okfreq-focus`, and a host sets variables only. A how-to guide teaches
  the whole embedding.
- [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) S13 states the neutral
  defaults and the focus ring, [SwRS-OKFSCHEMA-OKFREQ-017](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-017.md)
  S2 the new apart grey, and [SwRS-OKFSCHEMA-OKFREQ-019](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-019.md)
  lists the guide and says that variables alone are enough. Their IDs, UUIDs and lifecycles are
  unchanged, and this entry approves nothing.

### Write the HTML reports on a white page, and publish this repository's report

- Why: the HTML reports used a cream page and a reader of the documentation site met a
  different look from the one of the site around it (CR-118). The reports are now white and
  light only, and this repository's own requirements report is published twice: inside the
  documentation site, in the site's frame, and as the plain `--html-site` pages on GitHub
  Pages.
- [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) gains S13 (the
  reports are written on a white page that stays white in a dark system). Its ID, UUID,
  lifecycle and approval are unchanged, and this entry approves nothing.

## 2026-12-16

### Write report page bodies another site can embed and restyle

- Why: a site with its own head, header, footer and style could not show the requirements
  report without copying its HTML (CR-117). `okfreq generate-report --html-chunks DIR` now
  writes the page bodies, the stylesheet, the script and a manifest with a format number, and
  the stylesheet is confined to the report, so a host can restyle it.
- [SwRS-OKFSCHEMA-OKFREQ-018](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-018.md) (the bodies and the
  manifest) and [SwRS-OKFSCHEMA-OKFREQ-019](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-019.md) (what a
  host can customise) are new, proposed and not approved by this entry.
- [SwRS-OKFSCHEMA-OKFREQ-004](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-004.md) gains S5 (the keys the
  JSON Schema now describes; the number stays 3) and
  [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) gains S12 (the site
  pages hold the same bodies). Their IDs, UUIDs, descriptions and lifecycles are unchanged.

### Describe the scopes of a requirement bundle

- Why: a project could not say, in `config.yml`, what each of its scopes is, so the
  reports showed bare identifiers in an order nobody chose (CR-116). A scope can now carry a
  `title`, a `description` and `apart`, and the reports use them.
- [SwRS-OKFSCHEMA-OKFREQ-017](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-017.md) is new, proposed and
  not approved by this entry.
- [SwRS-OKFSCHEMA-OKFREQ-004](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-004.md) gains S4 (the keys of
  the JSON report and the columns of the Markdown report),
  [SwRS-OKFSCHEMA-OKFREQ-005](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-005.md) gains S6 (`W005` and the
  three errors) and [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) gains
  S11 (the HTML reports). Their IDs, UUIDs, descriptions and lifecycles are unchanged.
- `requirements/config.yml` describes `core`, `okfkb` and `okfreq`.

## 2026-12-15

### Refresh the descriptions of index entries at each run

- Why: `index` kept the description already written in an entry, so a changed
  `description` or introduction never reached the index (CR-114). The entries of the
  zone now follow the concepts and the introductions at each run.
- [SwRS-OKFSCHEMA-CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md) scenario S1 no longer says
  that written descriptions remain intact; S3 applies to every parent entry and no
  longer keeps other authored summaries as written (it replaces the rule of CR 57 that
  kept them); S7 is new. ID, UUID and description are unchanged; the lifecycle is
  unchanged and none is approved by this entry.

### Keep authored text in `okf-schema index`

- Why: `index` rewrote the whole `index.md` and dropped the sections an author had written
  (CR-113). It now maintains one marked zone and leaves the rest of the file alone.
- [SwRS-OKFSCHEMA-CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md) words the zone in its
  normative sentence and scenarios S1, S3 and S5, and adds S6 (text outside the zone stays,
  warnings for entries that reach no concept, indexes skipped when the comments do not form
  one zone). ID, UUID and description are unchanged; the lifecycle is unchanged and none is
  approved by this entry.
- `tests/test_cli_remaining.py` joins its `tested_in_files`.

### Name the public specifications as documentation

- Why: three public specifications and their human pages now describe the contracts of
  these requirements (CR-108). No behavior changed, so there is no new requirement and no
  new marker.
- [SwRS-OKFSCHEMA-CORE-009](swrs/core/SwRS-OKFSCHEMA-CORE-009.md) lists
  `docs/spec/okf-schema.md` and its human page, [SwRS-OKFSCHEMA-OKFKB-003](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-003.md)
  lists `docs/spec/okf-kb.md` and its page, and
  [SwRS-OKFSCHEMA-OKFREQ-008](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-008.md) lists
  `docs/spec/okf-rec.md` and its page, all under `documentation_files`.
- Lifecycles and approvals are unchanged; none is approved by this entry.

### Write HTML reports of the requirements

- Why: `okfreq generate-report` only wrote JSON and Markdown; reviewers also need a page
  they can open and a site they can browse (CR-107).
- [SwRS-OKFSCHEMA-OKFREQ-016](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-016.md) is new, derived
  from StRS-OKFSCHEMA-OKFREQ-001: `--html-single` writes one self-contained page and
  `--html-site` writes a multi-page site. Scenarios S1-S10 state the pages, the update
  of an existing folder, retired requirements kept out of the figures, other tiers,
  escaping, an empty bundle, an unreadable bundle, refused targets and the tested state.
- It stays `proposed`; none is approved. `scopes.okfreq.test_dirs` names the three new
  test files.
- Scenario S1 now says the one-page figure carries its counts and four named links, and that
  the page ends with a short reading panel (review round 2 of CR-107).

### Target OKF 0.3 and keep reading 0.2

- Why: the tool targets OKF 0.3 and must still read OKF 0.2, OKF 0.1 and unversioned
  bundles (CR-106). This is the first part: version policy, code table, files that are
  not concepts, bundle boundary, path fields, trust tier and dates.
- [SwRS-OKFSCHEMA-CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md) gained S5 (declared
  version, W24), S6 (files that are not concepts, W19), S7 (single-item and empty
  values) and S8 (one rule set for `validate` and `validate-md`).
- [SwRS-OKFSCHEMA-CORE-002](swrs/core/SwRS-OKFSCHEMA-CORE-002.md) gained S3: `init`
  declares `okf_version: "0.3"`; so do OKFKB-002 S3 and OKFREQ-001 S5.
- [SwRS-OKFSCHEMA-CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md) now names OKF 0.3;
  S2 and S3 changed for dates alone in UTC and the malformed stale marker; it gained S9
  (current verification events only), S10 (worked example, fixed clock) and S11 (path
  fields).
- [SwRS-OKFSCHEMA-CORE-010](swrs/core/SwRS-OKFSCHEMA-CORE-010.md) now covers every
  command that walks the bundle (S4); the known issue is removed.
- [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md) gained S4
  (a link leaving `tiers/` gives exit 2) and S5 (an annex under `tiers/`); S2 names
  `E3` instead of the retired `E6`.
- All stay `proposed`; none is approved. Supersession, lint output, the formatter,
  documentation and skills belong to the next parts of the change.

### Single replacement path, findings that say what to change, unchanged bytes

- Why: OKF 0.3 takes one path in `superseded_by`; findings must say how to fix them;
  a rewrite must not touch what it does not change (CR-106, second part).
- [SwRS-OKFSCHEMA-OKFREQ-012](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-012.md): `superseded_by`
  is the path of the main replacement (the first one given to `supersede`) and
  `replaced_by` lists the others; S5 (the older single ID read with `I2`) is replaced
  by the error that gives the two fields to write. OKFREQ-004 (graph and report,
  `format_version` 3), OKFREQ-007 and OKFREQ-011 (retire refuses a requirement named in
  either field) follow.
- [SwRS-OKFSCHEMA-CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md) gained S4 (links are
  rewritten to the single `superseded_by` path, never to `replaced_by`) and S5 (files
  that are not concepts are not indexed).
- [SwRS-OKFSCHEMA-CORE-003](swrs/core/SwRS-OKFSCHEMA-CORE-003.md) gained S3 (unchanged
  values keep their bytes), S4 (a nested list keeps its structure; flattening is
  removed) and S5 (`lint` prints every error and warning it leaves).
- [SwRS-OKFSCHEMA-CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md) gained S9 (each
  finding says what to change) and
  [SwRS-OKFSCHEMA-CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md) S12 (the two cases of
  W23).
- All stay `proposed`; none is approved. Documentation, skills, examples and the
  installed requirements guideline belong to the next part of the change.

### Documentation, skills, examples and the knowledge-base requirements

- Why: close CR-106 (third part): the human documentation, the packaged skills, the
  examples and the requirements must say what the tool now does.
- [SwRS-OKFSCHEMA-OKFKB-002](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-002.md) gained S4 (the
  shipped schemas declare `superseded_by` as a path and `replaced_by` as a list, and
  need neither `by` nor `at`),
  [SwRS-OKFSCHEMA-OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md) S3 (`okfkb validate`
  prints `W19` and does not fail) and
  [SwRS-OKFSCHEMA-OKFKB-005](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-005.md) S3 (a replacement
  is recorded as one main path plus `replaced_by`).
- [SwRS-OKFSCHEMA-OKFREQ-005](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-005.md) S2 now says
  that a file under `tiers/` with no frontmatter stays an error, while
  `okf-schema validate` only warns (`W19`). This repository's own `_schema/base.schema.yaml`
  and `tiers/index.md` follow `okfreq init`: `superseded_by` is a path, `replaced_by` a
  list of IDs, `okf_version: "0.3"`.
- Reviewed and left as they are, because no statement in them became untrue:
  [SwRS-OKFSCHEMA-CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md),
  [SwRS-OKFSCHEMA-CORE-009](swrs/core/SwRS-OKFSCHEMA-CORE-009.md) and
  [SwRS-OKFSCHEMA-OKFREQ-015](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-015.md).
- All stay `proposed`; none is approved.

### The starter schema and a new concept teach OKF 0.3 provenance

- Why: `okf-schema init` wrote an `okf_version: "0.3"` bundle whose `_base.schema.yaml`
  still described `timestamp`, and `okf-schema new` wrote a concept that had W3 at its
  first `validate` (CR-110).
- [SwRS-OKFSCHEMA-CORE-002](swrs/core/SwRS-OKFSCHEMA-CORE-002.md) gained S4 (the starter
  schema describes `generated`, `verified`, `status`, `stale_after` and `sources`, not
  `timestamp`; only `status` is limited, to `draft`, `stable` and `deprecated`) and S5
  (`new` writes `generated.at` now and `generated.by: ''`, and prints one warning on
  standard error that `--quiet` keeps). Its ID and UUID are unchanged and it stays
  `proposed`; none is approved.
- No validation rule changed: W22 is used as it is.
- Verification: on Windows with Python 3.13, `okfreq update-coverage --check`,
  `okfreq validate --prose --check-links` (0 errors, 0 warnings) and `okfreq lint --check
  --check-links` pass, and `okfreq trace --json` lists markers for S4 and S5. 1611 tests
  pass and 12 are skipped; the acceptance tests are skipped on Windows by their fixture,
  so the new assertions of the installed-wheel test were checked by running the same
  commands from the working tree. `just refresh-all-examples` leaves `examples/` with
  no content diff.

## 2026-11-25

### Show prints the stored file, and a trust command

- Why: `show` re-serialized the frontmatter and printed a `trust:` line inside the
  document. The trust tier moved to its own command.
- [SwRS-OKFSCHEMA-CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md) gained S5: `show`
  prints the stored file, nothing added, without validating it, in any encoding.
- [SwRS-OKFSCHEMA-CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md) gained S6 (the `trust`
  command), S7 (its refusal of a missing concept) and S8 (its refusal of a file that is
  not valid UTF-8, one error line and exit 2), `depends_on`
  SwRS-OKFSCHEMA-CORE-010 and a statement that covers inspection ("validated or
  inspected", deriving the trust tier and staleness). S2 names `trust` instead of the
  removed `show` line.
- [SwRS-OKFSCHEMA-CORE-010](swrs/core/SwRS-OKFSCHEMA-CORE-010.md) covers `trust` too.
- All three stay `proposed`; none is approved.
- Verification, on Windows with Python 3.12: `okfreq update-coverage --check`,
  `okfreq validate --prose --check-links` (0 errors, 0 warnings) and
  `okfreq lint --check --check-links` pass, and `okfreq trace --json` lists the three
  requirements as implemented and tested, with markers for the new scenarios.
  `just preflight` passes: 1185 tests pass and 12 are skipped. The acceptance tests are
  skipped on Windows by their fixture; the inspection and creation ones also pass when
  run against an installed wheel through a local harness.

### Index summaries and broken links

- Added scenario S3 to
  [SwRS-OKFSCHEMA-CORE-004](swrs/core/SwRS-OKFSCHEMA-CORE-004.md): subdirectory
  summaries written by `index` work from the parent index.
- Added scenario S4 to
  [SwRS-OKFSCHEMA-CORE-001](swrs/core/SwRS-OKFSCHEMA-CORE-001.md): W2 covers
  `index.md` and `log.md`, ignores anchors and decodes percent-encoded paths.
- [SwRS-OKFSCHEMA-CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md) S1: `stats`
  counts broken links with the same check as W2; no new scenario.
- Reason: issue 57, `index` copied the first list entry of a subdirectory index
  into the parent index, with a link broken from the bundle root that `validate`
  did not report. Decisions index-links-Q1 to Q16.
- Verification: `just preflight` on Windows (Python 3.13, symlink creation
  enabled) passed. It runs the API, CLI and validator tests linked to these
  scenarios: 1187 tests passed, 12 installed-wheel acceptance tests were skipped
  (they do not run on Windows), coverage 95.68%.

### Trust tier actor forms

- Why: OKF 0.2 sections 5.3 and 7. An actor written as `<producer>/<version>` read as
  unverified and was warned W10.
- What: [SwRS-OKFSCHEMA-CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md) gained S5. Any
  actor that is not `human:<id>` counts as machine-confirmed (`human:` alone included).
  W10 accepts `<producer>/<version>` and `<prefix>:<identifier>`, with a dot allowed in
  the producer and the prefix, and its message now prints the entry index.
- Verification: `okfreq update-coverage`, `okfreq validate --prose --check-links`
  (0 errors, 0 warnings), `okfreq lint --prose --check-links`, `okfreq trace --json`,
  `just style-check`, `just lint`, `just typecheck` and `just requirements-lint` pass.
  `just test` on Windows: 1118 passed, 14 skipped, 8 failed because the host refuses to
  create symbolic links (`WinError 1314`).

### Show a concept by name, inside the bundle

- Added [SwRS-OKFSCHEMA-CORE-010](swrs/core/SwRS-OKFSCHEMA-CORE-010.md) (S1 to S3) as
  the shared "stay inside the bundle" rule: a concept path whose real path, symbolic
  links followed, is outside the bundle is refused without being read. It is applied to
  `show` only so far, and its known issue names the commands that still follow outside
  links.
- [SwRS-OKFSCHEMA-CORE-005](swrs/core/SwRS-OKFSCHEMA-CORE-005.md) gained S3 (a name
  resolves without `.md`) and S4 (a leading `/` reads from the bundle root, OKF 0.2
  section 6.1), a widened S2 that includes a directory, and `depends_on`
  SwRS-OKFSCHEMA-CORE-010.
- Reason: `show` read files outside the bundle and refused names without `.md`.
- Both stay `proposed`; neither is approved.
- Verification, on Windows with Python 3.12: `okfreq update-coverage --check`,
  `okfreq validate --prose --check-links` and `okfreq lint --check --check-links` pass,
  and `okfreq trace --json` lists both requirements as implemented and tested.
  `just preflight` stops at its test step: 1112 tests pass, 21 are skipped, and 8
  tests of other capabilities fail because this host does not permit symbolic links
  (WinError 1314). The 7 new symlink tests are skipped for that reason and the
  acceptance test of `show` is skipped on Windows. The examples, report and
  documentation steps pass when run on their own.

## 2026-11-24

### Acceptance paths

- Switched `strs_test_coverage_mode` from `linked-swrs-and-validation-test` to
  `linked-swrs-and-acceptance-paths`. `markers.accepts` is `@accepts_req` and
  `generated_fields` lists `accepted_in_files`.
- Added [SwRS-OKFSCHEMA-OKFREQ-015](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-015.md): okfreq
  reads the StRS main paths and the requirement scenarios, counts the markers that
  carry a `#S<n>` fragment into independent tested and accepted counters, warns with
  `W003` and `W004`, reports the paths and leaves the other modes unchanged.
- Updated the bundle schemas: `base.schema.yaml` gains the `scenarios` property and the
  `req_lifecycle` description states the exception for a `scenarios:`-only edit;
  `strs.schema.yaml` gains `acceptance_exemption`, `acceptance_exemption_reason`,
  `tested_in_files` and `accepted_in_files`; `swrs.schema.yaml` refuses
  `accepted_in_files`.
- Declared the acceptance paths of the five StRS (13 in all) in a `### Main paths`
  section and in `scenarios:` frontmatter, and declared `scenarios:` on the 29 other
  SwRS from their 93 `### Scenario` headings (`S1…` in order). The five StRS and
  all SwRS are `proposed`, so the body headings were aligned to
  `### Scenario S<n>: <title>` and the StRS bodies gained the `### Main paths` section.
- Declaring only `scenarios:` on an approved requirement is a frontmatter-only edit
  that keeps `approved_by` and `approved_at`; no requirement of this bundle is approved
  now, and the owner agrees to this edit by reviewing the change. The owner reviews the
  paths written in the five StRS.
- Every `@tests_req` marker in `tests/` now carries a `#S<n>` fragment on the test that
  exercises the scenario; the six direct StRS markers name the path they exercise;
  tests that exercise no scenario lost their marker. Scenarios without a test got
  new tests.
- Added the acceptance tests `tests/test_acceptance_core.py`,
  `tests/test_acceptance_okfkb.py` and `tests/test_acceptance_okfreq.py`: twelve
  `@accepts_req` tests that walk the paths against the installed wheel.
- Two justified exemptions: [StRS-OKFSCHEMA-OKFKB-001](strs/okfkb/StRS-OKFSCHEMA-OKFKB-001.md)
  carries `acceptance_exemption` because its path S3 (propose a consolidation for human
  review) is interactive, and
  [SwRS-OKFSCHEMA-OKFKB-005](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-005.md) carries
  `annotation_exemption` for the same reason.
- Verification: `okfreq update-coverage`, `okfreq validate --prose --check-links`
  (0 errors, no `W003` or `W004`), `okfreq lint`, `okfreq trace` and `just preflight`.

## 2026-10-30

### Native OKF projection

- Added [SwRS-OKFSCHEMA-CORE-009](swrs/core/SwRS-OKFSCHEMA-CORE-009.md): schemas
  declare how metadata is projected for plain OKF consumers. `x-okf-link` accepts a
  `link-projection` label (only on a resolution inside the bundle) and a property may
  carry an `x-okf-status-projection` mapping; `okf-schema lint` and `okfkb update`
  generate a delimited `### Links` body section and `status` from them, `validate`
  reports malformed annotations as `E11`, and `log.md` headings must be exactly
  `## YYYY-MM-DD`, newest first (`W5`, new `W18`; `lint --check` fails on them).
- Added [SwRS-OKFSCHEMA-OKFREQ-014](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-014.md): okfreq
  bundles stay native OKF bundles. The lifecycle key is `req_lifecycle`, mapped onto
  OKF `status`; `approved_on` is replaced by `approved_at` (ISO 8601 datetime with an
  offset), projected onto a `verified` event by a `human:` actor; relation fields
  become Links sections; `status` and `verified` are new generated fields; `validate`
  also runs the base OKF checks on the tiers folder. No backward compatibility is kept.
- Updated [SwRS-OKFSCHEMA-OKFREQ-013](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-013.md) for
  `req_lifecycle` and `approved_at`, and
  [SwRS-OKFSCHEMA-OKFKB-006](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-006.md) for the projected
  derivation links.
- This bundle renamed `lifecycle` to `req_lifecycle`, annotated its base schema and
  regenerated `status` and the Links sections of all requirements.
- Verification: `just preflight`.

## 2026-10-28

- Added [SwRS-OKFSCHEMA-OKFREQ-013](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-013.md):
  lifecycle states now have documented meanings (`draft` is a proposal not yet
  implemented, `proposed` is implemented but not frozen, `approved` is frozen by its
  owner). `config.yml` uses `tiers` instead of `levels` and names the lifecycle field
  instead of repeating its values, which now come from the base schema; both legacy
  forms are still read. Each tier states `approval_lock` (true for StRS, false for SwRS
  by default) and may name an `owner_email`; a scope overrides the owner, and
  `scopes.<scope>.tiers.<tier>` overrides both. `default_owner_email` is a new
  generated field, `owner_email` its authored override. An `approved` requirement
  needs `approved_by` and `approved_on` and a lockable tier and scope; the error
  tells a coding agent to record the owner's agreement and request the owner's
  review. `okfreq new --lifecycle proposed` creates a requirement delivered with its
  code. This bundle moved to the new configuration names, names its owner, and all
  32 requirements moved from `draft` to `proposed`: each one is implemented and
  linked. No requirement is approved: approval is the owner's decision.
- Extended [SwRS-OKFSCHEMA-OKFREQ-013](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-013.md) after
  review: `okfreq import`/`config-merge` rename `levels` to `tiers` on both sides and
  report an imported `lifecycle.values` list as a conflict when the destination names
  `lifecycle.field`; a custom lifecycle field name works in a hand-written schema; a
  `null` `approval_lock` counts as unset; a retired requirement may keep its approval
  record. [SwRS-OKFSCHEMA-OKFREQ-010](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-010.md): the
  setup skill creates requirements `proposed`, records the owner and approves
  nothing. [SwRS-OKFSCHEMA-OKFREQ-005](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-005.md) says
  tiers instead of levels (wording only).
- Verification: see the pull request for the preflight result.

## 2026-10-26

- Added [SwRS-OKFSCHEMA-OKFREQ-012](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-012.md):
  `superseded_by` is now an authored list of replacing requirements (a superseded
  requirement must have a non-empty one, any other lifecycle must not; unknown, self,
  repeated and cyclic targets are rejected; the scalar written by earlier releases is
  still read, with informational `I2`). `supersedes` is its generated inverse, kept by
  `okfreq update-coverage` through `generated_fields` and written only where it has a
  value. `relates_to` is a new authored list for lateral links, with no generated
  inverse by decision: a stored inverse doubles every edit and goes stale, and readers
  treat the link as undirected. `okfreq supersede` takes one or more replacements.
  Extended [SwRS-OKFSCHEMA-OKFREQ-007](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-007.md) and
  [SwRS-OKFSCHEMA-OKFREQ-004](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-004.md) with the
  list form and the report fields. This bundle's schema gained the three `x-okf-link`
  properties and `supersedes` joined its `generated_fields`; it supersedes nothing
  itself, so the showcase covers the lifecycle path. Retire also refuses a requirement
  referenced by `relates_to`.
- Verification: see the pull request for the preflight result.

## 2026-10-25

- Added [SwRS-OKFSCHEMA-CORE-008](swrs/core/SwRS-OKFSCHEMA-CORE-008.md): schema files
  that yield no schema are now reported instead of skipped silently. An empty or
  comment-only file is informational `I1`; a syntax error, unreadable file or
  non-mapping content is warning `W17` (`W16` is reserved elsewhere). The scenarios
  also fix that the legacy `load_schema_database` stays silent. Coverage fields were
  regenerated with `okfreq update-coverage`, which also added the new requirement to
  the derived list of StRS-OKFSCHEMA-CORE-001. Verification: see the pull request for
  the preflight result.

- Added [SwRS-OKFSCHEMA-OKFREQ-011](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-011.md)
  for the new `okfreq retire` command and extended
  [SwRS-OKFSCHEMA-OKFREQ-002](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-002.md) with a
  scenario: `okfreq new` now numbers after the highest number ever used in a
  level prefix and scope, counting the new `retired_ids` list of `config.yml`,
  so a deleted requirement's number is never allocated again. Validation rejects
  a requirement whose ID is retired, and config merge takes the union of
  `retired_ids`. The shipped baseline guideline and the okfreq skills describe
  when to retire a draft instead of deleting it; the local overlay needs no
  change because it specializes only paths, scopes and checks. This
  repository's `retired_ids` is empty: no requirement has been discarded.
- Verification: see the pull request for the preflight result.
- Added [SwRS-OKFSCHEMA-OKFREQ-010](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-010.md)
  for the new `okfreq-setup` skill, which delivers a baseline of current
  behaviour in one pull request, and added the skill to the `okfreq` scope's
  source folders. The shipped baseline guideline now states that requirements
  describe current behaviour (bugs as "Known issue"), one SwRS per observable
  behaviour with a scenario per refusal or boundary, shared rules written once,
  and IDs never reused. The local overlay needs no change: it specializes only
  paths, scopes and checks. The gardening skill gained a user-approved
  simplification phase.
- Verification: see the pull request for the preflight result.
- Extended [SwRS-OKFSCHEMA-CORE-006](swrs/core/SwRS-OKFSCHEMA-CORE-006.md)
  with two scenarios: `stale_after` is compared as an instant when it is an ISO
  8601 datetime with a UTC offset (the OKF 0.2 form; bare dates still work), and
  a value that cannot be parsed now reports the new warning W16 instead of
  silently disabling the staleness check. The ID, UUID and normative statement
  are unchanged.
- Kept a single requirements guideline: the shipped text is the only maintained copy
  and is project-independent (names, paths and commands come from the bundle's
  configuration). `okfreq init --force` now replaces the installed
  `guidelines/requirements.guidelines.md` with it (without `--force` an existing file
  is kept), strips the shipped file's own requirement marker from the installed copy
  and reports the outcome; other files of `guidelines/` are never touched. Extended
  [SwRS-OKFSCHEMA-OKFREQ-001](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-001.md) with that
  scenario. This bundle's rules moved to `guidelines/project.guidelines.md`; its
  `requirements.guidelines.md` is now init output. The okfreq skills no longer embed
  a copy and tell agents to read the installed guideline, then the project file;
  `okfreq-setup` writes project rules to `project.guidelines.md`.
- Extended [SwRS-OKFSCHEMA-OKFREQ-003](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-003.md) with
  a scenario: the same requirement ID may be marked several times in one file (for
  example beside distinct tests) and is accepted silently; the file is listed once.
  The `duplicates` key stays in the reports, always empty, for compatibility.
- Verification: see the pull request for the preflight result.

## 2026-10-19

- Consolidated the first-Finding introduction and hardware narrative into the
  [self-contained OKFKB tutorial](../../docs/source/tutorials/okfkb-workflow.md),
  including both illustrations formerly located in the design explanation.
  Kept generic OKF links as an optional separate mechanics exercise and left
  continuation pages at the old tutorial URLs. Reworked the explanation around
  role/history/provenance/governance trade-offs and corrected outdated skill
  installation instructions. The tutorial acceptance test exercises capture,
  derived evidence and navigation for
  [OKFKB-003](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-003.md) and
  [OKFKB-004](swrs/okfkb/SwRS-OKFSCHEMA-OKFKB-004.md).
  Verification: the published CLI/document snippets passed in a disposable KB,
  including generated provenance and preservation of Finding bodies. The complete
  preflight passed 849 tests with 95.39% coverage and built the documentation,
  including the old-URL continuation pages, without Sphinx warnings.
- Reworked the [traceability tutorial](../../docs/source/tutorials/okfreq-traceability.md)
  around existing-feature adoption: reviewed intent, executable CSV examples,
  agent instructions, local/CI harness targets, a subsequent contract change
  and report interpretation. Preserved the original layered-requirements SVG
  and added ownership/workflow diagrams. The tutorial-snippet acceptance test
  covers the new guidance evidence for
  [SwRS-OKFSCHEMA-OKFREQ-008](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-008.md).
  Verification: the actual tutorial snippets and task-runner recipes passed in
  a disposable project; the full preflight passed 848 tests with 95.19% coverage
  and built Sphinx successfully. Both new SVGs were rendered and inspected; the
  existing layered-requirements SVG was preserved byte-for-byte.
- Replaced the generic EARS heading in every project requirement with its
  frontmatter title, preserving the remaining content. Updated StRS/SwRS
  creation templates, human documentation and packaged agent guidance so new
  requirements follow the same reading convention. The CSV examples use their
  own frontmatter titles as well.
- Added [SwRS-OKFSCHEMA-OKFREQ-009](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-009.md)
  for generated tier/scope navigation after the missing indexes exposed a gap
  between the expected OKF workflow and the implementation. `okfreq lint` now
  refreshes delimited navigation blocks; `--check` and `--diff` preserve files.
  Authored frontmatter, introductions, the bundle-root overview and this log
  remain outside generator ownership.
- Registered the shipped requirements guideline in the repository's `AGENTS.md`.
  The local guideline now specializes that baseline with our paths, scopes and
  checks; agents must follow the same navigation and logging rules we install
  into other projects.
- Recorded the preceding validation and guidance work: expanded
  [file-link inspection](swrs/core/SwRS-OKFSCHEMA-CORE-007.md), explicit rejection
  of unindexable requirement documents, and
  [standalone operations guidance](swrs/okfreq/SwRS-OKFSCHEMA-OKFREQ-008.md).
  Enabled direct stakeholder-validation evidence and checked documentation,
  skill and example references without changing approval states.
- Verification: the focused navigation, requirement and executable-example
  tests passed (54 tests); Ruff, mypy and ty passed. The preceding complete
  preflight passed 838 tests before the navigation change. The completed
  navigation preflight passed 847 tests, type/style checks, the executable
  examples and the Sphinx documentation build. Navigation freshness is checked
  in CI and in the live-bundle acceptance test.

## 2026-08-28
