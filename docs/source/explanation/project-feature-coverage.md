# How this project exercises its own requirements tool

The repository uses `okfreq` for its own requirements, rather than maintaining a
parallel spreadsheet. The bundle is `requirements/`; its source and test scans
are scoped to `core`, `okfkb`, and `okfreq`. The following map connects supported
capabilities to real usage and executable demonstrations.

| Capability | Repository usage or demonstration |
|---|---|
| Split bundle, StRS/SwRS, stable IDs and UUIDs | `requirements/config.yml` and `requirements/tiers/`; creation and preservation tests in `tests/test_okfreq.py`. |
| Scope tokens, scope folders and per-scope source/test ownership | The three repository scopes allocate uppercase ID tokens into lowercase folders and scan their actual deliverables. |
| Authored parents, generated reverse links, dependencies | Project requirements derive from stakeholder outcomes; selected SwRS declare real `depends_on` links. `update-coverage` computes reverse links. |
| Supersession, `supersedes` backlinks and `relates_to` | `SwRS-OKFSCHEMA-OKFREQ-012` covers them and declares a real `relates_to` link to the lifecycle and retire requirements; `tests/test_okfreq.py` and `tests/test_okfreq_projection.py` exercise the OKF 0.3 split (`superseded_by` as one path, the main replacement, and `replaced_by` as a list; the error for a list or an old single ID, its schema hint and the pasted block), cycles, stale backlinks, retire refusals and report `format_version` 3. The live bundle supersedes nothing, so the showcase supersedes a disposable requirement by two others and checks the generated `supersedes`. |
| Lifecycle meanings, owners and approval locks | `SwRS-OKFSCHEMA-OKFREQ-013` covers `tiers` and the legacy `levels`, lifecycle values read from the base schema, `approval_lock` and `owner_email` per tier and scope, the generated `default_owner_email` and the `approved` checks; `tests/test_okfreq.py` exercises precedence, removal, malformed settings and both refusals. The live bundle names its owner and generates `default_owner_email`, but approves nothing, because approval is the owner's decision; the showcase approves a disposable StRS and is refused on an unlockable SwRS. |
| Nominal/failure scenarios, user needs, verification criteria | StRS documents preserve needs; SwRS documents specify observable behavior and verification. Prose checks expose unfinished scaffolds. |
| Source/test evidence and generated-field ownership | Real markers in implementation and tests drive `requirements-report`; `update-coverage --check` detects drift. |
| Index zone that keeps authored text | `SwRS-OKFSCHEMA-CORE-004` (S6, S7) covers the marked zone of `okf-schema index` and the refresh of its entries from the concepts and the introductions at each run (S7); `tests/test_api.py`, `tests/test_cli_remaining.py`, `tests/test_kb_cli.py` and the acceptance path in `tests/test_acceptance_core.py` exercise the states, the warnings and the skipped files; the checked-in indexes of `examples/` hold one zone each. |
| Acceptance paths | The project uses `linked-swrs-and-acceptance-paths`: each StRS declares its main paths in `scenarios:`, and its acceptance tests, which run the installed wheel, carry `@accepts_req StRS-ID#S<n>`. Its other tests of a StRS path keep `@tests_req StRS-ID#S<n>`. The showcase compares the mode with default linked-SwRS coverage. |
| Schema-declared links and navigation hints | Relationship IDs use filename stems; generated evidence uses project-relative paths. Custom documentation/skill/example fields are also checked against real files. |
| All five resolution modes and both syntaxes | The disposable showcase resolves one manifest's local document, bundle path, extensionless path, source file and labelled wikilink. |
| Local refs, unions, conditions and stable result identities | `tests/test_file_links.py` exercises applicable branches and JSON Pointer identities, including punctuation collisions and invalid targets. |
| Config merge, custom markers, external metadata and unknown fields | The showcase uses a shipping project, custom markers, scoped IDs, a clearly fictional external tracker reference and conflict-preserving config merge. |
| Lifecycle and exemptions | The showcase requires confirmation, archives/supersedes a disposable requirement and preserves its UUID/body; an explicit exemption is reported separately. Live project requirements are not deprecated or exempted merely to demonstrate a feature. |
| Never-reused IDs and draft retirement | `okfreq new` numbers after the highest used or retired number; `SwRS-OKFSCHEMA-OKFREQ-002` and `-011` cover it, `tests/test_okfreq.py` exercises deletion, retirement, refusals and validation, and the showcase retires a disposable draft. This repository's `retired_ids` stays empty until a real draft is discarded. |
| JSON, JSON Schema, Markdown and HTML reports | `just requirements-report` emits the three data files and the two HTML reports; the showcase validates JSON against its emitted schema and writes both HTML reports into the disposable project. |
| Report pages another site can embed and restyle | `SwRS-OKFSCHEMA-OKFREQ-018` (`--html-chunks`: the bodies, the assets and the manifest, format 1) and `-019` (what a host can customise: the confined stylesheet, the `--okfreq-*` settings, the names), with `-016` S12 and `-004` S5 (the JSON Schema keys, number 3). The reference page is `docs/source/reference/okfreq-report-formats.md` and the skill guide `skills/okfreq/references/embedding.md`; `tests/test_okfreq_html_report.py`, `tests/test_okfreq_html_stylesheet.py` (rules, weights and documented names) and `tests/test_okfreq_format_names.py` (names that may only grow) cover them, `tests/test_okfreq_embeddable_example.py` compares the checked-in `examples/okfreq-examples/dist/requirements-manifest.json` with the command and writes this repository's own report in chunks, and the showcase writes and validates a manifest. Real-browser checks (Play, search, narrow screen, dark mode) are not automated here. |
| Titles, descriptions and order of scopes | `SwRS-OKFSCHEMA-OKFREQ-017` (with scenarios added to `-004`, `-005` and `-016`): `requirements/config.yml` describes `core`, `okfkb` and `okfreq`, so this repository's reports and `okfreq lint requirements --check` exercise them live; `tests/test_okfreq.py` covers the order, the JSON keys and schema and the Markdown columns, `tests/test_okfreq_cli.py` `W005`, the three errors, `scope` and `config-merge`, `tests/test_okfreq_html_report.py` every place of the HTML reports, the safe conversion of a description and the neutral colour, and `tests/test_acceptance_okfreq.py` the whole path through the installed command. The showcase describes a scope, shows one apart and leaves one undescribed in a disposable project, and the example's `config.yml` describes `Core`. |
| Generated navigation and authored history | `lint` maintains marked indexes at every tier/scope ancestor; `lint --check` detects drift. Agents maintain `requirements/tiers/log.md` under the same packaged guideline installed into other projects. |
| Single requirements guideline | One maintained text is installed by `okfreq init` (stripped of its own requirement marker) and refreshed by `okfreq init --force`; this repository keeps its rules in `project.guidelines.md`, which init never touches, the skills read the installed copy and then the project file, and the example copy is regenerated. `tests/test_okfreq.py` checks install, replace and marker stripping, `tests/test_project_contract.py` that the repository copy is init output, and `tests/test_skill_resources.py` that the skills embed none. The same requirement ID may mark several tests in one file. |
| Inspection and recovery | The showcase exercises index/search/in-file/scope/graph/trace/status, a missing-ID failure, target failure, skipped-root warning and repaired validation. |
| Knowledge-base learning path | The single OKFKB tutorial teaches document roles and both existing illustrations, then executes capture, bounded synthesis, derivation and navigation. `tests/test_tutorial_okfkb.py` checks the actual snippets and preservation of recorded Finding bodies. |
| Existing-project adoption | The traceability tutorial runs an existing CSV feature, backfills reviewed drafts, links evidence and exercises its actual task-runner recipes. `tests/test_tutorial_okfreq.py` executes the published snippets in a disposable project. |
| Schema files that yield no schema | `SwRS-OKFSCHEMA-CORE-008`: `load_schema_database_with_diagnostics` reports empty files as `I1` and unparsable or non-mapping files as `W17` for all schema formats; covered by `tests/test_validator.py`, `tests/test_api.py`, `tests/test_cli_core.py` and `tests/test_okfreq.py`. |
| OKF 0.3 lifecycle staleness (W11, W16) | SwRS-OKFSCHEMA-CORE-006 scenarios; `tests/test_okf2_compliance.py` covers bare dates, offset datetimes, YAML timestamp objects, unparseable values and the no-offset refusal; `tests/test_api.py` covers `stale` in `list_bundle` and `show_bundle`; `tests/test_cli_remaining.py` covers the `stale: true` line of `okf-schema trust`. |
| Trust tier of one concept (`okf-schema trust`) | SwRS-OKFSCHEMA-CORE-006 S6, S7 and S8; `tests/test_cli_remaining.py` covers each tier, a bare `verified` mapping, staleness, refusals and that no file changes; the installed wheel runs it in `tests/test_acceptance_core.py`. |
| OKF 0.3 trust tier and actor forms (W10) | SwRS-OKFSCHEMA-CORE-006 S1 and S5; `tests/test_okf2_compliance.py` and `tests/test_okf03_rules.py` cover each actor form for the tier (current events only, dates alone in UTC) and for W10, including an unrecognized actor counted as machine; `tests/test_api.py` covers `trust_tier` of `show_bundle`; `tests/test_cli_remaining.py` covers `validate-md --strict` on a `<producer>/<version>` actor. |
| Standalone agent distribution | `okfreq install-skills` ships the operations guide, setup skill and gardening skill; wheel tests install resources without the source checkout. |
| Native OKF projection (`status`, `verified`, Links sections, log headings) | `SwRS-OKFSCHEMA-CORE-009` and `SwRS-OKFSCHEMA-OKFREQ-014`. This bundle annotates its base schema with `x-okf-status-projection` and `link-projection`, so every requirement carries `status` and a generated Links section; it approves nothing, so no live `verified` event exists and the showcase generates one for a disposable StRS. `tests/test_projection.py` covers the generic generator, `E11`, `W5`/`W18` and the okfkb derivation links; `tests/test_okfreq_projection.py` covers okfreq commands and checks. |

| Version policy and findings of OKF 0.3 (W19 to W24) | `SwRS-OKFSCHEMA-CORE-001`: a 0.3, 0.2, 0.1, versionless and unknown-version bundle, files that are not concepts, nested lists accepted and the retired codes; `tests/test_okf03_rules.py` and `tests/test_validator.py`. `okfkb validate` prints W19 without failing (`tests/test_kb_cli.py`). |
| A link leaving the bundle (exit code 2) | `SwRS-OKFSCHEMA-CORE-010` and `SwRS-OKFSCHEMA-OKFREQ-014`: every command that walks a bundle refuses it, `_schema/` included; `tests/test_okf03_boundary.py` for the CLI and the API, `tests/test_okfreq_boundary.py` for `okfreq validate` and `okfreq lint` (2 for the refusal, 1 for any other error). |
| What `lint` prints and what it rewrites | `SwRS-OKFSCHEMA-CORE-003`: the findings of `validate` printed by `lint` and `okfkb update`, unchanged values keeping their bytes, nested lists kept; `tests/test_okf03_lint_output.py` (one bundle with every code, lint against validate), `tests/test_formatter.py`. |
| Skills and migration guide for OKF 0.3 | `skills/okf-schema/references/okf-v0.3.md` (upstream text, source commit in its header) and `migrate-to-okf-0.3.md`, shipped in the wheel and routed from `SKILL.md`; `tests/test_skill_resources.py` checks both and that no shipped file names 0.2 as the target. |
| Public specifications of OKF-schema, OKF-KB and OKF-REC | `docs/spec/okf-schema.md`, `okf-kb.md` and `okf-rec.md` state each format as a target for agents, and `docs/source/specifications/` explains them to people. `SwRS-OKFSCHEMA-CORE-009`, `-OKFKB-003` and `-OKFREQ-008` list them as documentation. `tests/test_public_specs.py` writes every marked example to a bundle and runs the real commands, checks that each known gap is still real, compares the tables with the schemas, the code table and the configuration of a new project, runs the "Tracing in code" files through `okfreq`, and checks the links and the pinned OKF commit. |
| Starting a bundle and a concept (`init`, `new`) | `SwRS-OKFSCHEMA-CORE-002` S1 to S5: `init` writes `okf_version: "0.3"` and a `_base.schema.yaml` that describes `generated`, `verified`, `status`, `stale_after` and `sources` and no `timestamp`; `new` writes `generated.at` with the current UTC time and `generated.by: ''`, and prints a reminder on stderr that `--quiet` keeps. `tests/test_cli_core.py` runs both commands and checks what the schema accepts (E4 only for a `status` outside `draft`, `stable`, `deprecated`, or a number in `by`), the time bounds, W22 and not W3, the warning on stderr and not on stdout, `--quiet` and the existing-file refusal; `tests/test_integration.py` checks that formatting leaves the new file unchanged; `tests/test_acceptance_core.py` runs them from the installed wheel. Documented in `docs/source/reference/cli.md` and the getting-started tutorial, and in `skills/okf-schema/SKILL.md`. |

## Try the concrete scenarios

From this repository root:

```bash
uv run python examples/okfreq-examples/showcase.py
just refresh-okfreq-examples
just requirements-lint
just requirements-report
```

The showcase creates a temporary shipping-manifest project, verifies each
scenario and prints a compact list of outcomes. It leaves the checked-in CSV
example unchanged. The checked-in example separately runs Python behavior tests
and provides Rust source/test linkage; a Rust marker is not a claim that Rust
compiled or ran during the Python workflow.

Generated reports distinguish source linkage, test linkage, stakeholder test
definition and execution evidence. `execution_evidence.status: not_collected`
means exactly that; a 100% linkage figure does not assert test success or human
approval. The showcase's marker fixtures demonstrate scanning, not production
shipping behavior.

## Keeping this map accurate

Every behavior change must review runtime, human docs, standalone agent skills,
scaffold guidance, requirements, examples and verification together. Repository
contributors follow the product maintenance guideline registered in `AGENTS.md`.
Alternative policies belong in disposable examples when activating them on the
live requirements would misrepresent project decisions. Add a row or update its
evidence when a feature changes; never add fictional metadata just to populate it.
