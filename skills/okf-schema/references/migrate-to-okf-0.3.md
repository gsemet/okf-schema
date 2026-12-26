# Migrate a bundle to OKF 0.3

Use this guide to move a bundle that declares `okf_version: "0.2"`, `"0.1"` or nothing
to OKF 0.3. Nothing forces the move: okf-schema still reads those bundles with the
0.3 rules. Migrate when you want the extra checks (path fields that must resolve, complete `generated` blocks) and
a bundle that declares what it is.

This guide needs only the installed `okf-schema` CLI (and `okfkb` or `okfreq` for a
knowledge base or a requirements project) and the bundle. See the
[OKF v0.3 summary](okf-v0.3.md) for the rules and the
[OKF v0.2 summary](okf-v0.2.md) for what changed.

## What changes

| Area | In 0.2 | In 0.3 |
|------|--------|--------|
| Documents without frontmatter or `type` | `E1`/`E2` errors | Not concepts: `W19` warning, left out of the relations |
| `superseded_by` | Not specified (OKF-KB and okfreq used a list) | **One path** to the replacement, with `status: deprecated` |
| `verified[]` entries | `by` and `at` required (`E9`) | `by` and `at` optional in the schemas; `W21` for an entry with no `by`, no `at`, or (0.3 bundles) an unreadable `at`: the event is ignored |
| Missing `generated.at` | `E7` | `W3`; `W22` for no `by` or an unreadable `at` (0.3 bundles only) |
| Nested lists, `log.md` below the root | `E5`, `E6` | Accepted |
| Path fields (`sources[].resource`, `superseded_by`, ...) | Not checked | `W13` when a path does not resolve |
| Unknown `okf_version` | Not checked | `W24`, once |

The codes `E2`, `E5`, `E6`, `E7`, `E9` are retired. Older bundles still get the other
checks of the 0.3 rules, except `W22`, the unreadable-`at` part of `W21`, and the path
fields other than `sources[].resource`.

## Steps

1. **Back up, and run `lint` first.** Run `okf-schema lint --path <bundle>`. It rewrites
   only the frontmatter lines it changes (block lists become inline lists, a legacy
   `timestamp` becomes `generated.at`) and prints every error and warning left. Fix
   what it prints before going on. Run `okf-schema validate --path <bundle>` for the
   full list with the file for each finding.
2. **Write paths in a form the 0.3 rules resolve.** A path field (`sources[].resource`,
   `superseded_by`, ...) is either from the bundle root with a leading `/`
   (`/findings/new.md`) or relative to the directory of the file that holds it
   (`../findings/new.md`). A path that leaves the bundle is refused (`Error: Concept
   path is outside the bundle: ...`, exit code 2): copy the file into the bundle.
3. **Give `superseded_by` one path.** Search for `superseded_by` and, for every
   concept whose value is a list, or an old single identifier, keep one path (see
   "Choose the main replacement" below). `okf-schema validate` reports each of them as
   `W23` with the title, description and state of every item and the two lines to
   paste for each choice. Keep `status: deprecated` (and `kb_status: superseded` in a
   knowledge base) on the old document.
4. **Re-verify content that changed after its review.** The trust tier uses only
   `verified` events not older than `generated.at`. If a document was edited after
   its last review, and you did not check it again, leave it unverified; if you
   re-checked it, add a `verified` entry (`by`, `at`) and set `generated.at` to the
   time of the content you checked. Never write a `verified` entry for a review that
   did not happen.
5. **Add `by` and `at` only when you know them.** A `W21` on a `verified` entry means
   the actor or the date is missing; a `W22` on `generated` means `generated.by` is
   missing or `generated.at` cannot be read; an actor that does not
   follow `<producer>/<version>`, `human:<id>`, `process:<id>`, `team:<id>` or
   `<prefix>:<identifier>` gives `W10`.
6. **Declare the version.** In the root `index.md` frontmatter set
   `okf_version: "0.3"` (a string). Then run `okf-schema validate --path <bundle>`
   again: `W22` and the `W13` checks of the path fields other than `sources[].resource`
   only run once the bundle declares 0.3, so fix what they report now. Any `W24` means the value is not one of `"0.1"`, `"0.2"`, `"0.3"`.

## Choose the main replacement

When several documents replace the old one, `superseded_by` takes the replacement that
**a reader following a link to the old document should land on**, not the first item
of the list. A link to the old document is rewritten to the main one by `okfkb update`.
Put the other replacements in `replaced_by` (a list, same form as `supersedes`). The
`W23` message prints both choices for each item; copy the lines for the one you
pick, and do not pick for the user when the documents differ in kind (for example one
refines the answer and the other records a new experiment): ask which one is the
reader's entry point.

## Knowledge bases (okfkb)

The project's own `_schema/*.schema.yaml` files declare `superseded_by` as a list in
older projects, and `generated`/`verified` as requiring `by` and `at`. After step 3 an
`E4` names the schema file and the properties to write. To bring in the new schemas
without losing the project's edits:

1. Run `okfkb init` in an **empty folder** (a scratch folder outside the knowledge base).
2. Compare its `_schema/` files with the project's and copy the changed properties
   (`superseded_by` as a string path, `replaced_by` as a list of strings, `generated`
   and `verified` with no required `by`/`at`) into the project's schemas, keeping the
   project's own properties.
3. **Do not run `okfkb init --force` in the knowledge base**: it overwrites
   `index.md` and `log.md`.
4. A `.md` file that is not a concept (an annex, a `README.md`) now gets `W19`;
   `okfkb validate` prints it and does not fail.

Run `okfkb update .` afterwards: it rebuilds links, backlinks and indexes, prints the
findings, and rewrites links to a superseded document to its `superseded_by` path.

## Requirements projects (okfreq)

1. Run `okfreq init requirements` in an **empty folder** and copy the changed
   properties of its `tiers/_schema/base.schema.yaml` into the project's: `superseded_by` a
   string with the path-field link and projection "Superseded by", `replaced_by` a list
   of requirement identifiers with projection "Replaced by". `okfreq init --force`
   refreshes the guideline, not the schemas.
2. A `superseded_by` that is a list, or an old single identifier, is an error whose
   message reads as `W23` does. `okfreq supersede TARGET REPLACEMENT...` writes the first NEW as the
   main one (a `/` path from `tiers/`) and the others as `replaced_by` identifiers.
3. A markdown file under `tiers/` with no frontmatter stays an error: move annexes
   outside `tiers/`. A link that leaves `tiers/` makes every `okfreq` command that loads
   the requirements exit 2 (`validate`, `lint`, `index`, `search`, `trace`, `status`,
   `graph`, `update-coverage`, `generate-report`, `new strs`, `new swrs`, `archive`,
   `retire`, `supersede`): copy the content into `tiers/`, or remove the link. Other
   errors of `validate` and `lint` exit 1.
4. `I2` is retired: an old single-identifier `superseded_by` is no longer reported
   as an informational note, it is the error above.
5. The graph and the report use `format_version` 3, and the report schema accepts
   3 only: regenerate any saved report with `okfreq generate-report`.
6. Set `okf_version: "0.3"` in `tiers/index.md` and run `okfreq validate`,
   `okfreq lint` and `okfreq trace` to confirm.

## Check

- `okf-schema validate --path <bundle>`: no error, no `W13`, `W22`, `W23` or `W24`.
- `okfkb validate` / `okfreq validate requirements` for a knowledge base or a
  requirements project.
- `git diff` shows only the changes this guide lists. Do not commit for the user.
