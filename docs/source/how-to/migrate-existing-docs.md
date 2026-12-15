# Migrate Existing Documentation

Convert an existing documentation folder into a validated OKF bundle.

## 1. Scaffold the bundle structure

```bash
okf-schema init my-okf-docs
```

## 2. Move markdown files into namespaced folders

OKF-Schema requires concepts to live in subdirectories. Reorganize:

```text
# Before
my-docs/
  README.md
  setup.md
  api.md

# After
my-okf-docs/bundle/
  playbooks/
    setup.md
  reference/
    api.md
```

## 3. Add frontmatter to each concept

Every `.md` file needs YAML frontmatter with at least a `type` field:

```markdown
---
type: guide
title: Setup Guide
description: How to install and configure the project.
tags: [setup, installation]
generated:
  by: human:alice
  at: "2026-12-15T10:00:00Z"
---

# Setup Guide

...existing content...
```

`generated` records who wrote the document (`by`, an actor such as `human:<id>` or
`<producer>/<version>`) and when it last changed in a meaningful way (`at`).
Without it, `validate` reports W3 (no `generated.at`) or W22 (no `generated.by`).

Use a script to bulk-add frontmatter:

```bash
for f in my-okf-docs/bundle/**/*.md; do
  if ! grep -q "^---" "$f"; then
    echo -e "---\ntype: concept\n---\n\n$(cat "$f")" > "$f"
  fi
done
```

## 4. Write schemas for your types

Create `_schema/guide.schema.yaml`, `_schema/reference.schema.yaml`, etc.
See [Write a Custom Schema](write-custom-schema.md) for details.

## 5. Validate and iterate

```bash
okf-schema validate --path my-okf-docs/bundle
```

Fix errors, add missing fields, and repeat until the bundle is conformant.

## 6. Generate index files

```bash
okf-schema index --path my-okf-docs/bundle
```

This creates a missing `index.md` in every directory and keeps the text of the ones
you already have: it only adds or updates a block between `<!-- okf:index:start -->`
and `<!-- okf:index:end -->`, giving you a navigable table of contents. Entries you
wrote that reach no concept are reported as warnings and kept.

The entries inside the block follow your concepts at each run: the text of an
entry is the `description` of the concept, or the introduction of the
subdirectory's `index.md`, and words you edited in an entry are replaced. If an
existing index holds hand-written text in its entries, move it **before** the first
run, to one of these places:

1. the `description` of the concept, for a concept entry;
2. the introduction of `<dir>/index.md`, for a subdirectory entry (when a schema
   gives the summary, change its `x-okf-summary` instead);
3. a section of your own, outside the block, for words that belong to the index
   only.

## See also

- [Write a Custom Schema](write-custom-schema) — defining schemas for your migrated types.
- [Bootstrap a Knowledge Base](bootstrap-knowledge-base) — starting fresh with the opinionated KB layout.
- [Validate in CI](validate-in-ci) — keeping the migrated bundle clean over time.
- [Getting Started](../tutorials/getting-started) — broader tutorial on OKF bundle creation.
