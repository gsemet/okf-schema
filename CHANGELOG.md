## Unreleased

### Fix

- **okfkb**: write nothing with `update --check` and `--diff`, and report the indexes and rewritten links
- **okfkb**: write UTF-8 output, as `okf-schema` does, instead of a `UnicodeEncodeError` on a redirected Windows output
- **okfreq**: name the cause of an unreadable base requirement schema
- **okfreq**: leave retired requirements out of the figures, lists and use case states of the JSON and Markdown reports
- **okfreq**: read an exempt SwRS with a test as `covered` for its use case in the modes `linked-swrs` and `linked-swrs-and-validation-test`

## v0.23.0 (2026-12-28)

### Feat

- **okfreq**: say what move and purge did not see or rewrite
- **validate**: warn about four breaks of OKF 0.3 that passed silently

### Fix

- report unreadable files as errors instead of a traceback
- **okfreq**: report errors as errors and end without a traceback

## v0.22.0 (2026-12-27)

### Feat

- **okfreq**: purge retired requirements without reusing their numbers
- **okfreq**: move a requirement to another scope without losing it
- **okfreq**: check requirement wording, one level per rule
- **okfreq**: report the standard a scope follows and its deviations
- **okfreq**: prove no trace evidence was lost after a renumbering
- **okfreq**: warn on a requirement in force with no marker

### Fix

- **okfreq**: leave nothing behind when a read-only file stops a move
- **okfreq**: refuse a junction that leaves the bundle, with exit 2

## v0.21.0 (2026-12-23)

### Feat

- **okfreq**: choose the example requirement and colour its excerpts

### Fix

- **okfreq**: explain any unusable example entry instead of failing

## v0.20.0 (2026-12-18)

### BREAKING CHANGE

- `okf-schema index` and `okfkb update` now overwrite text written
by hand in an index entry inside the zone. Before the first run of this version,
move such text to one of these places:
1. the `description` of the concept, for a concept entry;
2. the introduction of `<dir>/index.md`, for a subdirectory entry (when a schema
   gives the summary, change its `x-okf-summary` instead);
3. a section of your own, outside the zone, for words that belong to the index
   only.
Text outside the zone is never changed.
- Python 3.10 and 3.11 are no longer supported; Python
3.12 or later is required.
To migrate, install Python 3.12 or later, then reinstall, for example
with `uv tool install --python 3.12 --upgrade okf-schema`.
To stay on Python 3.10 or 3.11, pin `okf-schema==0.19.0`.
- a link that leaves a bundle now stops validate, lint
and the other commands with exit code 2 instead of 1; copy the content
into the bundle or remove the link. Codes E2, E5, E6, E7 and E9 are
retired for W19 to W24, so adapt scripts that match them. A
superseded_by list must become one path in superseded_by plus the
others in replaced_by (okf-schema lint explains how), and the okfreq
JSON report is now format_version 3.

### Feat

- **okfreq**: draw use case diagrams as SVG with themable colours
- **okfreq**: more manifest figures, folder links, search texts
- **okfreq**: neutral default report look, focus ring follows --okfreq-focus
- **okfreq**: white report theme and our report published twice
- **okfreq**: embed report pages in another site and restyle them
- **okfreq**: write report page bodies and a manifest for other sites
- **okfreq**: describe each scope with a title, a sentence and an order
- **index**: refresh every entry's description at each run
- **index**: keep your own text and maintain one marked zone
- **cli**: init and new write OKF 0.3 provenance
- **okfreq**: write one-page and multi-page HTML reports
- **okf**: target OKF 0.3 and keep reading 0.2 bundles

### Fix

- **okfreq**: match Studio's cream and leave no named colour in diagrams
- **docs**: stack the report search dialog above the sidebar
- **okfreq**: keep the code block and quote look in the embeddable stylesheet
- **just**: read and write the example report files as UTF-8
- **okfreq**: sort the implemented-in and tested-by file lists

## v0.19.0 (2026-11-26)

### Feat

- **cli**: print concepts as stored and add a trust command

### Fix

- **index**: write subdirectory summaries without broken links
- **validate**: count every OKF 0.2 actor form in the trust tier
- **show**: accept names without .md and stay inside the bundle

## v0.18.1 (2026-11-25)

### Fix

- **release**: publish even when note generation fails
- **release**: allow manually authored release notes

## v0.18.0 (2026-11-25)

### Feat

- **okfreq**: measure StRS acceptance paths with declared scenarios

## v0.17.0 (2026-10-30)

### BREAKING CHANGE

- okfreq bundles use req_lifecycle and approved_at.
Migrate an existing bundle:
1. Set lifecycle.field: req_lifecycle in config.yml and rename the
   lifecycle key of every requirement to req_lifecycle.
2. Replace approved_on with approved_at, an ISO 8601 datetime with a UTC
   offset, for example 2026-10-28T09:00:00+01:00.
3. In tiers/_schema/base.schema.yaml, rename the lifecycle property,
   add its x-okf-status-projection mapping, the status and verified
   properties and a link-projection label on each relation field (copy
   them from a fresh okfreq init).
4. Add status and verified to generated_fields, then run
   okfreq update-coverage and okfreq lint.
5. Rewrite log.md headings as "## YYYY-MM-DD", newest first.

### Feat

- **okfreq**: keep requirement bundles native OKF v0.2 bundles

## v0.16.0 (2026-10-28)

### Feat

- **okfreq**: requirement owners and owner-approved lifecycle

## v0.15.1 (2026-10-27)

## v0.15.0 (2026-10-26)

### Feat

- **okfreq**: list superseding requirements and relate requirements

### Refactor

- **okfreq**: keep a single requirements guideline

## v0.14.1 (2026-10-25)

### Fix

- **release**: attach only the package files to the GitHub release

## v0.14.0 (2026-10-25)

### Feat

- **okfreq**: set up a requirements baseline from one skill

### Fix

- **okfreq**: never reuse a requirement number
- **validate**: report W11 for datetime stale_after values
- **schema**: report empty and unparsable schema files

## v0.13.0 (2026-10-19)

### Feat

- **file-links**: expose resolvable frontmatter link results
- describe and check navigable file links in OKF bundles

### Fix

- **okfreq**: keep generated evidence paths stable across platforms

## v0.12.0 (2026-09-02)

### Feat

- **skills**: install packaged agent skills by family
- **okfkb**: maintain canonical derivation links

### Fix

- rework StRS requirement coverage

## v0.11.1 (2026-08-31)

### Fix

- refactor okfreq skill with base knowledge
- remove E7 error and reorder

## v0.11.0 (2026-08-30)

### Feat

- add ofkreq and requirements traceability

### Fix

- **okf**: accept root concepts and bundle attachments

## v0.10.0 (2026-08-10)

### Feat

- **okf**: implement OKF 0.2 compliance

## v0.9.0 (2026-07-13)

### Feat

- **okfkb**: add agent-guided knowledge maintenance

## v0.8.3 (2026-07-10)

### Fix

- bad rtd docs

## v0.8.2 (2026-07-10)

### Fix

- apply readthedocs lfs fix

## v0.8.1 (2026-07-10)

## v0.8.0 (2026-07-10)

### Feat

- **okfkb**: navigation cmds, superseded-link, gardening skill

## v0.7.1 (2026-07-06)

## v0.7.0 (2026-07-06)

### Feat

- add validate-md command and restructure README with 3 use cases

## v0.6.0 (2026-07-04)

### Feat

- okfkb new-finding command
- **kb**: add okfkb CLI and knowledge-base subcommands

### Fix

- rework kb structure

## v0.5.1 (2026-07-03)

### Fix

- fix example schema $ref

## v0.5.0 (2026-07-02)

### Feat

- links and backlinks appears in frontmatters
- define x-okd-summary to contain schema one-line description

## v0.4.1 (2026-07-02)

## v0.4.0 (2026-07-02)

### Feat

- add $ref support and default base schema

### Fix

- enhance the skill

## v0.3.0 (2026-07-01)

### Feat

- backlinks command to get links TO a given concept
- check no knowledge at root folder

### Fix

- update eval campaign

## v0.2.1 (2026-06-29)

### Fix

- **stats**: one line per tag/type with proper indentation

## v0.2.0 (2026-06-29)

### Feat

- initial okf-schema implementation
