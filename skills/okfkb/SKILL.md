---
name: okfkb
description: 'Understand, use, and maintain an opinionated OKFKB knowledge base: capture immutable empirical Findings, choose the correct knowledge layer, consolidate converged evidence into Concepts and Structures, preserve contradictions, navigate from stable knowledge to raw evidence, and route recurring maintenance to okfkb-gardening. Use when the user mentions OKFKB, knowledge lifecycle, recording durable findings, consolidating a knowledge base, promoting findings, choosing a KB document type, or maintaining an agent knowledge base.'
metadata:
  keywords: [okfkb, knowledge-base, findings, consolidation, knowledge-lifecycle, concepts, structures, principles, playbooks, agent-memory]
  url: https://github.com/gsemet/okf-schema
---

# okfkb

Use OKFKB as an external memory that separates dated empirical evidence from
stable understanding and human governance. Teach the model, identify the user's
intent, then route to the smallest appropriate workflow.

This skill explains the **opinionated knowledge lifecycle**. Use the
`okf-schema` skill for CLI syntax, schema validation, generic OKF conformance,
or implementation details of the tool itself.

## Installation

Install or upgrade the Python CLI tool with `uv`. It requires Python 3.12 or later:

```bash
uv tool install okf-schema
uv tool upgrade okf-schema
```

This tool installation exposes the `okf-schema`, `okfkb`, and `okfreq` console
commands. It is separate from installing agent skill folders: use
`okfkb install-skills` to copy the packaged `okfkb` skill family into an
agent's skills directory.

## Start with project rules

1. Resolve the agent configuration directory first: use `.agents/` when it
   exists; otherwise use `.github/`. Never prefer `.github/` when `.agents/` is
   present, and do not create both locations for the same configuration.
2. Locate the knowledge-base root. Prefer an explicit path; otherwise infer it
   from the workspace and the presence of `_schema/`, `index.md`, and tier
   directories.
3. Read the nearest `AGENTS.md` and any linked knowledge-base guidelines before
   reading or writing KB documents. Local rules and schemas are authoritative.
4. Inspect the bundle's `_schema/` files before inventing fields, statuses, or
   transitions. Preserve extension fields that the bundle already uses.
5. Author derivation provenance with canonical bundle-relative, extensionless
   `derived_from` paths. Treat `derives_to` as CLI-computed and never edit it.

## Route the intent

| Intent | Action |
|---|---|
| Understand the layers or choose a type | Read [lifecycle and taxonomy](references/lifecycle-and-taxonomy.md). |
| Preserve a new empirical discovery | Use `okfkb-record-findings`; apply [Finding quality](references/finding-quality.md). |
| Review contradictions or promote knowledge with the user | Use `okfkb-distill`; apply [consolidation judgment](references/consolidation-judgment.md). |
| Perform recurring autonomous KB upkeep | Use `okfkb-gardening`. It is explicit-invocation, zero-prompt maintenance. |
| Find existing knowledge | Apply [navigation and maintenance](references/navigation-and-maintenance.md), starting from stable tiers. |
| Validate, lint, initialize, or troubleshoot OKF structure | Use `okf-schema`. |

If a named specialized skill is unavailable, follow the corresponding reference
directly while preserving all guardrails.

## Core model

- **Findings are immutable historical evidence.** Capture what was observed,
  believed, and scoped at time $T$; never rewrite the body to make history look
  correct. Correct it with a newer Finding and lifecycle links.
- **Hypotheses and Experiments manage uncertainty.** Use them when evidence does
  not yet justify stable knowledge. They are optional when Findings already
  converge clearly.
- **Concepts and Structures are living semantic knowledge.** Promote directly
  from converged Findings or confirmed Hypotheses. Update them in place as the
  understanding improves, retain evidence links, and log material revisions.
- **Principles are human governance.** Never create, activate, edit, deprecate,
  or supersede a Principle without explicit human agreement. Evidence may
  suggest a Principle but cannot decide one.
- **Playbooks are operational knowledge.** The canonical type is `Playbook` in
  `playbooks/`; revise or supersede it as experience changes.
- **Outcomes describe intended deliverables**, not facts or procedures.
- **References preserve external sources**, not locally inferred truth.

## Why evidence links have schema metadata

A consumer should be able to navigate from a Concept to its Findings without
guessing whether a string is prose, a file path, or a filename stem. New KB
schemas use the generic `okf-schema` `x-okf-link` contract to declare that
meaning while keeping the existing arrays of strings.

For example, a Concept can record:

```yaml
derived_from:
   - findings/2026.10.05-cache-run
links:
   - structures/cache.md
```

The shared KB base schema annotates `derived_from` and generated `derives_to`
items as `bundle-relative-stem`/`plain`: the evidence resolves precisely to
`<knowledge>/findings/2026.10.05-cache-run.md`. It annotates `links` and
`backlinks` items as `bundle-relative`/`plain`: the structure resolves to the
exact `<knowledge>/structures/cache.md` file. After `okfkb update`, the Finding's
generated `derives_to` can point back to the Concept using an extensionless
bundle path. These annotations guide navigation, not promotion or evidence quality.

Use `okfkb validate knowledge --check-links` to check these targets through the
base API. The KB command is strict, so both invalid-target `E10` errors and
skipped-check `W15` warnings fail validation. Custom project-relative evidence
fields can use `--project-root .`; use the `okf-schema` skill for the full
annotation contract and parser API.

`okfkb validate` prints `W19` (a `.md` file with no frontmatter or no `type`, such as an
annex or a `README.md`) without failing: the file is not a concept. It prints `W25` to
`W28` without failing too: the bundle does not follow OKF 0.3 (unreadable root
`index.md` frontmatter, a frontmatter line that is not exactly `---`, an `index.md` with
no section of links, a `log.md` with no date heading). Fix them all the same; `okfkb
update` writes the index entries. Supersession in
OKF 0.3: `superseded_by` is **one path** to the main replacement (with `status:
deprecated` and `kb_status: superseded`) and `replaced_by` lists the other
replacements. A list in `superseded_by` gives `W23` (it shows how to split it);
`E4` on `superseded_by` or `replaced_by` means the project's own `_schema/` still
declares the old list: run `okfkb init` in an empty folder and copy those properties
into the project's schemas. Never use `okfkb init --force` for this: it overwrites
`index.md` and `log.md`. A link that leaves the bundle (`_schema/` included) is refused
with exit code 2.

A `.md` file that is not UTF-8, or whose frontmatter holds a value that cannot be read
(the date `2026-13-45`), gives `E1` with the cause and the fix. Save the file as UTF-8,
or correct the value; do not rewrite it from a guess of its encoding. No command changes
such a file. A Finding that cannot be read is reported to the user before you repair it.

| Command | Result | Exit code |
|---|---|---|
| `okfkb validate` | `E1`, the others checked | 1 |
| `okfkb update`, `--check`, `--diff` | `E1`, the others updated | by the pending changes |
| `okfkb search`, `read`, `query` | `E1` on stderr, the results of the others | 0 |
| `okfkb get` on that file | `E1`, no content | 1 |

A `_schema/Base.schema.yaml` that cannot be read gives `W17`: the derivations are not
computed and `derives_to` is left as written.

Run `okfkb update <knowledge> --check` to see what an update would do: it has no effect
on the files. It names each index (`Would index:`) and each file (`Would lint:`) that
would change, and exits 1 when an index, a link to a superseded concept or a lint fix
is pending; a skipped index is not a change. `--diff` writes nothing either, shows the
diff of each change and exits 0.

Do not migrate existing bundles or overwrite local schemas to add annotations.
New scaffolds include the metadata; existing values and normal validation stay
unchanged. Continue authoring `derived_from` and leave `derives_to` generated.

## Capture durable discoveries proactively

At the end of meaningful debugging, investigation, or verification work, assess
whether the result is non-trivial, empirical, useful to a future agent, and not
already captured. If it clearly is, route to `okfkb-record-findings` without
waiting for a separate user request. Do not record routine code facts that are
cheaper to rediscover from source or existing documentation.

## Universal guardrails

1. Never edit or delete a Finding's body or claim after creation.
2. Never silently erase disagreement. Link contradictions and supersession in
   both directions using fields allowed by the local schemas.
3. Never promote merely because several files repeat the same unsupported
   assertion. Judge evidence quality, independence, scope, and reuse value.
4. Never turn an empirical pattern into a normative Principle automatically.
5. Do not bulk-load the KB. Read stable tiers first, query narrowly, and descend
   to Findings only when evidence is needed.
6. After mutations, run the validation/lint/index commands prescribed by the
   project's `AGENTS.md` or linked guidelines. Repair failures and report any
   unresolved errors honestly.

## Completion

Summarize what was learned or changed, cite affected KB paths, state validation
results, and list unresolved contradictions or proposed Principles. Do not
create a separate report artifact unless the project rules require one.
