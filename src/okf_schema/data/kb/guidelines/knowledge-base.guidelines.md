---
applyTo: "knowledge/**/*.md"
description: "The minimal rules a coding agent must follow to maintain the OKF knowledge bundle in knowledge/."
---

# Knowledge Base Maintenance Guidelines

`knowledge/` is an [OKF](https://github.com/gsemet/okf-schema) 0.3 bundle
(`okf_version: "0.3"` in its root `index.md`). Each concept `.md` file has a
`type` in its frontmatter that maps to a schema in `_schema/`; a Markdown file
with no frontmatter or no `type` is not a concept (an annex) and only gives the
warning `W19`. The warnings `W25` to `W28` say that the bundle does not follow OKF 0.3:
fix them as their messages say, even though `okfkb validate` does not fail on them. This document is the strict minimal rule set for maintaining the
bundle correctly.

## 1. Choose the right type

| You want to record… | type | Folder | Layer | Nature |
|---------------------|------|--------|-------|--------|
| A raw observation at time T | `Finding` | `findings/` | Storage | Empirical, immutable |
| A testable idea to validate | `Hypothesis` | `hypotheses/` | Testing | Testable, mutable |
| A reusable test procedure | `Experiment` | `experiments/` | Testing | Template, run 1–2× |
| A stable idea / "what is this?" | `Concept` | `concepts/` | Semantic | Explanatory, mutable |
| How an object is composed / works | `Structure` | `structures/` | Semantic | Descriptive, mutable |
| A human-agreed standard | `Principle` | `principles/` | Governance | Normative, stable |
| A reproducible workflow | `Playbook` | `playbooks/` | Operational | Procedural, mutable |
| A planned deliverable | `Outcome` | `outcomes/` | Planning | Goal-oriented, mutable |
| External papers, lookup tables | `Reference` | `reference/` | Lookup | Lookup, immutable |

Rules of thumb:

- Document only what is **non-trivial** for coding agents. Do not paraphrase code
  or existing docs — link instead.
- Keep each file focused and concise, important information first.
- Findings are the empirical layer; Hypotheses and Experiments are the testing
  layer; Concepts and Structures are the semantic layer; Principles are the
  governance layer; Playbooks are the operational layer; Outcomes are the
  planning layer; References are the lookup layer.
- Agents dump Findings freely; stable docs are promoted deliberately by the
  `okfkb-distill` skill — never dumped ad hoc.
- Hypotheses are promoted to Concept or Structure by human decision, never
  automatically.
- Falsified Hypotheses remain in the knowledge base with `kb_status: falsified`.
- Playbooks are experienced until proven false; use `superseded_by` (the path of
  the better workflow, with `status: deprecated`) and `replaced_by` (the others)
  when a better workflow emerges.
- Outcomes track progress and may reference Playbooks for execution.

## 2. Required frontmatter

All documents (except `index.md` and `log.md`) require:

```yaml
type: <one of the types above>   # must match the const in _schema/<Type>.schema.yaml
title: Human-Readable Title       # non-empty
description: Short summary.        # non-empty
tags: [keyword]                    # optional but encouraged
generated:
  at: 2026-07-02T00:00:00Z        # ISO 8601 (YYYY-MM-DDTHH:MM:SSZ)
  by: human:alice                  # actor prefix and identifier
```

Type-specific required fields:

Authors and agents may add `derived_from` using canonical bundle-relative,
extensionless paths. `okfkb update` computes the reciprocal `derives_to` field
under `# knowledge graph fields generated automatically — do not edit manually`.
Never hand-edit `derives_to`. Because `Base.schema.yaml` labels both fields with
a `link-projection`, `okfkb update` also writes them as Markdown links in a
generated `### Links` section at the end of the body, between
`<!-- okf:links:start -->` and `<!-- okf:links:end -->`, so any OKF consumer sees
the edges. Never hand-edit that section; it is not authored content.

- **Finding**: also `generated.at`, `confidence` (`low|medium|high|confirmed`), and `context`
  (what you believed and the scope you actually tested).
- **Experiment**: also `hypothesis` and `steps`.

## 3. Finding immutability & contradictions

- A Finding's **body and claim are frozen** once written. Never reword or delete.
  The generated Links section is not part of the authored body.
- To correct a Finding, write a NEW Finding with `contradicts: [<old-id>]` or
  `supersedes: [<old-id>]`.
- The only permitted edits to an existing Finding are the lifecycle fields
  `kb_status` (`contradicted|superseded`), `status: deprecated`,
  `contradicted_by`, `superseded_by` and `replaced_by`, appended by the
  `okfkb-distill` review.
- `kb_status: superseded` is the knowledge-base state and is always written
  together with `status: deprecated`, the OKF 0.3 lifecycle state.
- `superseded_by` is **one path** (a string): the document that replaces this one,
  written from the bundle root (`/findings/new-finding.md`) or relative to the
  file. When several documents replace it, `superseded_by` holds the most
  important one (the one a reader who follows a link to the old document should
  land on, because `okfkb update` rewrites links to it) and `replaced_by` holds
  the others as a **list** of identifiers or paths. Never write a list in
  `superseded_by`: `okf-schema lint` then gives `W23` with one block per item to
  paste.
- After editing verified content, update `generated.at` (a `verified` event older
  than `generated.at` no longer counts) and expect the trust tier to drop until
  the content is verified again.
- Promotion of converged Findings into Concept/Structure/Principle is done by
  `okfkb-distill` with human confirmation — Principles are always
  agreed with humans.

## 4. Skills

- **`okfkb-record-findings`** (fast, non-interactive): dump one Finding after an
  investigation or debugging session.
- **`okfkb-distill`** (interactive, human-confirmed): detect
  contradictions, mark findings, propose Experiments, propose promotions.

## 5. Validate before commit

```bash
just knowledge-lint          # auto-format frontmatter + update the index zone (text outside it is kept)
just knowledge-validate      # 0 errors, 0 warnings required
just knowledge-lint-check    # verify no pending format changes
```

Pre-commit checklist:

- [ ] Correct `type` and folder for the information recorded.
- [ ] Required frontmatter present and valid.
- [ ] No Finding body was reworded or deleted.
- [ ] All three commands above pass (also covered by `just preflight`).

Add a dated entry to `knowledge/log.md` for significant changes. Each date heading
is exactly `## YYYY-MM-DD`, newest first, one per date; put a topic in a
`### Topic` sub-heading. Anything else triggers `W5` or `W18`, and
`okf-schema lint --check` fails on it.
