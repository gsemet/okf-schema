# How to Validate Standalone Markdown Files

This guide shows how to use the `validate-md` command to validate individual markdown files or collections of files against JSON schemas, without requiring a full OKF bundle.

## Quick Start

Validate all markdown files in a directory against schemas:

```bash
okf-schema validate-md \
  --input 'docs/**/*.md' \
  --schemas-dir ./schemas
```

## Common Use Cases

### Validate a Single File

```bash
okf-schema validate-md \
  --input 'notes/my-document.md' \
  --schemas-dir ./schemas
```

**Expected output** (success):
```
All files validated successfully (0 errors, 0 warnings).
```

**Expected output** (with warnings):
```
notes/my-document.md
  WARNING [W1] Missing recommended field 'title' in 'notes/my-document.md'
  WARNING [W3] No provenance timestamp in 'notes/my-document.md'. Add 'generated.at: <ISO-8601-datetime>' to the frontmatter.

Validation passed: 2 warning(s).
```

### Validate Multiple Patterns

Combine patterns using multiple `--input` flags:

```bash
okf-schema validate-md \
  --input '*.md' \
  --input 'docs/**/*.md' \
  --input 'notes/**/*.md' \
  --schemas-dir ./schemas
```

This validates all `.md` files in the current directory, plus all markdown files under `docs/` and `notes/` recursively.

### Validate with Strict Mode

Enable strict mode to treat warnings as errors:

```bash
okf-schema validate-md \
  --input 'docs/**/*.md' \
  --schemas-dir ./schemas \
  --strict
```

With `--strict`:
- Exit code is 1 if warnings are found (in addition to errors)
- Useful for CI/CD pipelines where best practices must be enforced

**Without `--strict`** (default):
- Exit code is 0 as long as no errors exist (warnings are allowed)

## Schema Setup

The `--schemas-dir` directory should contain schema files named `<type>.schema.{json|json5|yaml|yml}`.

### Example Schema Structure

```
schemas/
  concept.schema.json        # Schema for type: concept
  principle.schema.json      # Schema for type: principle
  reference.schema.yaml      # Schema for type: reference
  _base.schema.json          # (optional) Base schema with $ref
```

### Example Schema File

**`schemas/concept.schema.json`**:
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "type": "object",
  "properties": {
    "type": { "enum": ["concept"] },
    "title": { "type": "string" },
    "description": { "type": "string" },
    "category": { "enum": ["AI", "Engineering", "Process"] },
    "tags": { "type": "array", "items": { "type": "string" } }
  },
  "required": ["type", "title", "description"]
}
```

### Referencing Other Schemas

You can use `$ref` to reference other schema files:

**`schemas/concept.schema.json`**:
```json
{
  "$ref": "_base.schema.json",
  "properties": {
    "category": { "enum": ["AI", "Engineering", "Process"] }
  },
  "required": ["category"]
}
```

The `$ref` path is resolved relative to the schemas directory.

## File Format Requirements

Each markdown file must have YAML frontmatter:

```markdown
---
type: concept
title: My Concept
description: A brief description
---

# My Concept

The document content goes here.
```

### Frontmatter Rules

- Must start with `---` on line 1
- Contains YAML key-value pairs
- Must end with `---` before the document body
- Must have a `type` field (to match a schema). A file with no frontmatter, or with no `type`, is not a concept: it gets the warning `W19` and no other check runs on it, apart from `W26` for a frontmatter line that is not exactly `---`

### Minimal Structurally Valid File

```markdown
---
type: concept
title: My Concept
---

Content here.
```

This passes structural checks but still reports W1 for a missing
`description` and W3 for missing `generated.at`.

## Validation Checks

The `validate-md` command checks the following (unless noted as bundle-only):

| Code | Check | Example Fix |
|------|-------|-------------|
| **E1** | The file is UTF-8; frontmatter, when present, is valid YAML, a mapping, with values that can be read. An `index.md` or `log.md` input that is not UTF-8 gets it too | Save the file as UTF-8, correct the value, or fix the YAML |
| **E4** | Frontmatter matches the schema | Match schema requirements |
| **E8** | Source IDs are unique | Give every `sources[]` item a distinct `id` |
| **W25** | With `--bundle-root`: the frontmatter of the root `index.md` can be read | Follow the fix of the message |
| **W26** | The lines that open and close the frontmatter are exactly `---` | Write `---` alone on that line |
| **W19** | The file is a concept: it has frontmatter with a non-empty `type` | Add `type: concept`, or leave an annex as it is |
| **W20** | Every `sources[]` entry has a `resource` | Add `resource:`, or remove the entry |
| **W21** | Every `verified[]` entry has `by` and a readable `at` | Use `by: human:<id>` and an ISO 8601 `at` |
| **W22** | `generated` has `by` and a readable `at` (0.3 bundle only) | Use `generated: {at: ..., by: ...}` |
| **W23** | `superseded_by` is one path, with `status: deprecated` | Keep one path; move the others to `replaced_by` |
| **W1** | Recommended fields (`title`, `description`) are present | Add `title:` and `description:` |
| **W3** | Provenance timestamp is present | Add `generated: {at: "2024-07-06T00:00:00Z"}` |
| **W6** | Schema exists for the `type` value | Create or use an existing schema |
| **W7** | Lists use inline notation, not block style | Use `tags: [a, b]` not `tags:\n  - a\n  - b` |
| **W8** | Legacy `timestamp` is absent | Run bundle lint or migrate it to `generated.at` |
| **W9** | Legacy `# Citations` section is absent | Use `sources` and footnotes |
| **W10** | Verification actors use an OKF 0.3 form | Use `<producer>/<version>`, `human:<id>`, `team:<id>` or `process:<id>` |
| **W11** | Content is not stale | Refresh or revise `stale_after` (ISO 8601 datetime with offset, e.g. `2026-12-31T00:00:00Z`) |
| **W16** | `stale_after` is parseable | Use a datetime with a UTC offset, or a bare date |
| **W12** | Footnotes match source IDs | Add the corresponding `sources[].id` |
| **W13** | Path fields resolve (`sources[].resource` everywhere; `resource`, `computation`, `executor.resource`, `attester.resource`, `superseded_by` in a 0.3 bundle) | Correct the path; `/` starts from the bundle root, any other path from the file's directory |
| **W17** | Every file in `--schemas-dir` parses as a mapping | Fix the syntax of the named schema file |
| **I1** (info) | Schema files are not empty; never fails, even with `--strict` | Fill or delete the named schema file |

**Not checked in `validate-md`** (bundle-only):

- W2: Broken cross-links (no common bundle root)
- W4: Missing `index.md` in directories
- E3: Bundle structure rules
- W5, W18, W28 (`log.md` rules) and W27 (`index.md` sections)

### The bundle root and the version

Without `--bundle-root`, the files are treated as belonging to a bundle that declares
no version: OKF 0.3 rules apply, except the three differences of an older bundle (a
`sources[].resource` path is also tried from the bundle root, the other path fields
are not checked, and incomplete provenance gives no `W22`). With
`--bundle-root DIR`, the version is read from `DIR/index.md` (an unknown
`okf_version` gives `W24`, and a frontmatter that cannot be read gives `W25`, once),
and a path field starting with `/` resolves from `DIR`; without it, a `/` path has no
root to resolve from and is not looked up. A path that leaves the root is external and
never tested.

For full reference, see [Validation Error & Warning Codes](../reference/validation-codes).

## Interpreting Results

### Successful Validation

```bash
$ okf-schema validate-md --input 'docs/**/*.md' --schemas-dir ./schemas
All files validated successfully (0 errors, 0 warnings).
```

Exit code: **0** ✅

### Validation with Warnings

```bash
$ okf-schema validate-md --input 'docs/**/*.md' --schemas-dir ./schemas
docs/concept-a.md
  WARNING [W1] Missing recommended field 'title' in 'docs/concept-a.md'

docs/concept-b.md
  WARNING [W3] No provenance timestamp in 'docs/concept-b.md'. Add 'generated.at: <ISO-8601-datetime>' to the frontmatter.

Validation passed: 2 warning(s).
```

Exit code: **0** ✅ (warnings allowed by default)

### Validation with Errors

```bash
$ okf-schema validate-md --input 'docs/**/*.md' --schemas-dir ./schemas
docs/bad-file.md
  ERROR   [E1] File 'docs/bad-file.md' has unparseable frontmatter: ...
  ERROR   [E4] Schema validation failed for 'docs/bad-file.md': [category] 'unknown' is not one of the allowed values: ['AI', 'Engineering']

Validation failed: 2 error(s), 0 warning(s).
```

A file with no `type` is not an error: it gets `W19` and is left out of the relations.

A file that is not UTF-8, or that holds a value that cannot be read, such as the date
`2026-13-45`, gives `E1` with the cause and the fix; the other files are still checked:

```text
docs/latin.md
  ERROR   [E1] File 'docs/latin.md' is not valid UTF-8 (line 1, byte 0xe9), so nothing in it was read. Fix: save the file as UTF-8.

docs/dated.md
  ERROR   [E1] File 'docs/dated.md' has frontmatter that cannot be read: month must be in 1..12. Fix: correct the value.
```

Save the file as UTF-8 from the editor that wrote it; do not rewrite it from a guess of
its encoding. A file that Windows PowerShell 5.1 wrote with `>` is UTF-16, so it is not
UTF-8.

Exit code: **1** ❌

## CI/CD Integration

### GitHub Actions

Add to `.github/workflows/validate.yml`:

```yaml
name: Validate Markdown

on: [push, pull_request]

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install okf-schema
      - run: |
          okf-schema validate-md \
            --input 'docs/**/*.md' \
            --schemas-dir ./schemas \
            --strict
```

### GitLab CI

Add to `.gitlab-ci.yml`:

```yaml
validate:markdown:
  image: python:3.12
  script:
    - pip install okf-schema
    - okf-schema validate-md
      --input 'docs/**/*.md'
      --schemas-dir ./schemas
      --strict
```

## Troubleshooting

### "Schemas directory does not exist"

**Problem**: The `--schemas-dir` path is incorrect or doesn't exist.

**Solution**: Verify the path and ensure it contains schema files:
```bash
ls -la ./schemas/    # Check what's in the directory
okf-schema validate-md --input 'docs/**/*.md' --schemas-dir ./schemas
```

### "No schema found for type"

**Problem**: A file declares `type: mytype` but there is no `mytype.schema.json` file.

**Solution**: Either create the schema or use an existing type:
```bash
# List available schemas
ls schemas/*.schema.*

# Or check your file's type
grep "^type:" docs/my-file.md
```

### No files matched the pattern

**Problem**: The `--input` glob pattern didn't match any files.

**Solutions**:
- Check the pattern: `ls docs/**/*.md` (same pattern outside okf-schema)
- Use a simpler pattern first: `--input '*.md'`
- Verify files exist in the expected location

### Validation fails on CI/CD but passes locally

**Problem**: File paths may differ (absolute vs. relative, or working directory mismatch).

**Solution**: Use consistent working directories and relative paths:
```bash
cd /path/to/project
okf-schema validate-md --input 'docs/**/*.md' --schemas-dir ./schemas
```

---

## Next Steps

- See [Validation Error & Warning Codes](../reference/validation-codes) for details on each error/warning
- Explore [CLI Reference](../reference/cli) for all available commands
