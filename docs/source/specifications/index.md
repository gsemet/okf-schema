# Specifications

Three formats are built on OKF 0.3, the Open Knowledge Format. Each one has a specification
that an agent can follow rule by rule, and a page here that explains the same format in plain words.

The specifications are Markdown files in the repository, under
[`docs/spec/`](https://github.com/gsemet/okf-schema/tree/main/docs/spec). They are written for
agents: every rule says who writes the field, which command checks it and what it reports when
the rule is broken. The pages in this section are for the people who work beside those agents.

| Format | Command | What it is for |
|---|---|---|
| [OKF-schema](okf-schema.md) | `okf-schema` | Checking, tidying and linking any OKF bundle |
| [OKF-KB](okf-kb.md) | `okfkb` | A knowledge base with nine document types |
| [OKF-REC](okf-rec.md) | `okfreq` | Requirements, linked to the code and tests that cover them |

OKF-KB and OKF-REC both build on OKF-schema. A knowledge base or a requirements folder is a valid
OKF-schema bundle with more rules on top.

## Where to read the rules

- [OKF-schema specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-schema.md)
- [OKF-KB specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-kb.md)
- [OKF-REC specification](https://github.com/gsemet/okf-schema/blob/main/docs/spec/okf-rec.md)
- [OKF 0.3](https://github.com/open-knowledge-format/open-knowledge-format/blob/527e81aff55992be21507e97004286789126f88c/SPEC.md),
  the format they all start from

```{toctree}
:maxdepth: 1
:hidden:

okf-schema
okf-kb
okf-rec
```
