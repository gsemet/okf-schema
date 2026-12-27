# Create and Validate Your First OKF Bundle

In this tutorial, you will create an OKF bundle, add one document, and validate
it. An **OKF bundle** is a directory of Markdown documents whose YAML
frontmatter follows a schema.

**Time:** about 5 minutes

**Prerequisite:** Follow the [installation guide](../installation.md) to install
`okf-schema`. To work with a coding agent, also manually add the `okf-schema`
skill to your project.

```{image} ../_static/demo/okf-schema.gif
:alt: okf-schema validate reports a maturity value the schema refuses and a block-style list, lint rewrites the list and prints the remaining error, a command corrects the value, and validate reports a conformant bundle
:width: 100%
```

## Create a bundle

Run:

```bash
okf-schema init my-knowledge-base
```

The command creates the bundle and its starter schema:

```text
my-knowledge-base/
└── bundle/
    ├── index.md
    ├── log.md
    └── _schema/
        └── _base.schema.yaml
```

`index.md` lists the bundle contents. `log.md` records important changes.
Files in `_schema/` define which frontmatter fields are valid. The starter
`_base.schema.yaml` describes the common fields: `type`, `title`,
`description`, `tags`, and the OKF 0.3 provenance fields `generated`,
`verified`, `status`, `stale_after` and `sources`.

## Add one document

Each knowledge item is one Markdown file. Create a document about an API
endpoint:

```bash
okf-schema new --path my-knowledge-base/bundle \
    --name api/health-check \
    --type "API Endpoint" \
    --title "Health Check"
```

The command prints one line for the new file and a reminder:

```text
Created concept 'my-knowledge-base/bundle/api/health-check.md'.
Warning: 'generated.by' is empty in 'my-knowledge-base/bundle/api/health-check.md'. Set it to the author, such as 'human:<id>' or '<producer>/<version>'.
```

The new file contains:

```markdown
---
type: API Endpoint
title: Health Check
description: ''
tags: []
generated:
  by: ''
  at: '2026-12-15T10:00:00Z'
---
```

`generated` records who wrote the document (`by`) and when it last changed in a
meaningful way (`at`). The command fills `at` with the current UTC time, so your
value differs from the one shown. It leaves `by` empty on purpose: the tool
never guesses an author. The reminder goes to the error stream and the exit code
stays 0. `okf-schema --quiet new ...` hides the first line and keeps the
reminder.

Open `my-knowledge-base/bundle/api/health-check.md` and add a short body below
the frontmatter:

```markdown
# Health Check

`GET /health` reports whether the service is ready to receive requests.
```

Keep each document focused on one subject. It can grow later as you learn more.

Then say who wrote it. Set `by` to the author, such as `human:alice` for a
person or `<producer>/<version>` for a tool, and write a one-sentence
`description`:

```markdown
description: Reports whether the service is ready.
generated:
  by: 'human:alice'
  at: '2026-12-15T10:00:00Z'
```

You can ask a coding agent to author the content instead:

> Use the `okf-schema` skill to complete `api/health-check.md`. Describe only
> the `GET /health` endpoint, keep the document concise, and validate the bundle
> when finished.

The skill helps the agent preserve valid frontmatter and use the bundle's local
schema instead of inventing a format.

## Inspect the bundle

List the documents:

```bash
okf-schema list --path my-knowledge-base/bundle
```

Inspect the document and its frontmatter:

```bash
okf-schema show --path my-knowledge-base/bundle api/health-check
```

Refresh the generated indexes:

```bash
okf-schema index --path my-knowledge-base/bundle
```

## Validate your work

The type `API Endpoint` has no schema yet, and validation reports it (W6). Give
the type a schema that reuses the starter one. The file is named after the type:

```bash
printf '$ref: _base.schema.yaml\n' > "my-knowledge-base/bundle/_schema/API Endpoint.schema.yaml"
```

Run the validator before committing bundle changes:

```bash
okf-schema validate --path my-knowledge-base/bundle
```

With `by` and `description` filled, it prints `Bundle is conformant (0 errors, 0
warnings).` If you skipped the step that fills them, it reports W22 (`generated` has no `by`)
and W1 (empty `description`) instead; they are warnings, so the exit code stays 0.

Then normalize the frontmatter and generated link metadata:

```bash
okf-schema lint --path my-knowledge-base/bundle
```

Use strict validation when warnings should also fail the command:

```bash
okf-schema validate --path my-knowledge-base/bundle --strict
```

It passes once `by` and `description` are filled. A document that
`okf-schema new` has just written fails it until you fill `by`.

You now have a bundle containing one indexed, validated knowledge document.

## If validation fails

Read the first diagnostic and open the named file. Common causes are:

- missing `---` delimiters around YAML frontmatter;
- a missing required field such as `type` or `title`;
- invalid YAML indentation; or
- a field whose value does not match its schema.

Fix that diagnostic and run `validate` again. Later diagnostics may be effects
of the first malformed field.

## Next steps

- [Link Two Documents and Explore Backlinks](knowledge-graph.md) adds the first
  relationship to your bundle.
- [CLI Reference](../reference/cli.md) lists every command and option.
- [Write a Custom Schema](../how-to/write-custom-schema.md) explains how to
  validate project-specific document types.
- [Design Principles](../explanation/design-principles.md) explains why OKF
  favors small, connected documents.
