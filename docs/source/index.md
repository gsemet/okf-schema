# okf-schema

[![GitHub](https://img.shields.io/badge/GitHub-okf--schema-181717?logo=github)](https://github.com/gsemet/okf-schema)

**okf-schema** is a CLI tool and Python library for bringing structure and validation to
[OKF (Open Knowledge Format) bundles](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md).

OKF is a markdown-based knowledge format where each concept is a markdown file with YAML
frontmatter. This package provides validation against JSONSchema, formatting while preserving
comments, and bundle management utilities.
See the official OKF
[spec](https://github.com/GoogleCloudPlatform/knowledge-catalog/blob/main/okf/SPEC.md).

OKF-Schema is highly opinionated: it enforces a stricter model than the spec, and it is not
guaranteed that every valid OKF bundle will pass `okf-schema` validation.

The project has three clearly separated layers:

1. 📚 generic `okf-schema` tooling for any OKF bundle
2. 🧠 the `okfkb` knowledge-base subset for maturing engineering knowledge
3. 📐 the `okfreq` requirements subset for requirement traceability

`okf-schema` checks many of the rules of OKF 0.3, not all of them. See
[OKF-Schema vs. OKF Spec](reference/okf-schema-vs-spec) for details.

Links to source code: [gsemet/okf-schema](https://github.com/gsemet/okf-schema)

::::{grid} 1 1 2 2
:gutter: 3

:::{grid-item-card} 📦 Installation
:link: installation
:link-type: doc

How to install `okf-schema`.
:::

:::{grid-item-card} 🚀 Getting Started
:link: tutorials/getting-started
:link-type: doc

Create your first bundle and learn the core workflow in under 10 minutes.
:::

:::{grid-item-card} 🕸️ Tutorials
:link: tutorials/index
:link-type: doc

Build a fictional data-platform knowledge base, see how cross-links form a
navigable graph, and query it from the CLI and Python API.
:::

:::{grid-item-card} 📖 How-To Guides
:link: how-to/index
:link-type: doc

Task-oriented recipes: validate in CI, write custom schemas,
migrate existing docs, and more.
:::

:::{grid-item-card} 📚 Reference
:link: reference/index
:link-type: doc

Complete API and CLI documentation.
Look up commands, functions, and data models.
:::

:::{grid-item-card} 💡 Design Principles
:link: explanation/index
:link-type: doc

Understand the design philosophy behind OKF-Schema
and how it relates to the OKF specification.
:::

:::{grid-item-card} 📜 Specifications
:link: specifications/index
:link-type: doc

OKF-schema, OKF-KB and OKF-REC explained: why each format exists, how it is laid out and
what the rules look like on real files.
:::

:::{grid-item-card} 🧠 Opinionated Knowledge Base
:link: tutorials/okfkb-workflow
:link-type: doc

Record observations, distinguish them from explanations and plans, then
maintain a navigable evidence trail with people and coding agents.
:::

:::{grid-item-card} 🔎 Our requirements report
:link: reference/requirements-report
:link-type: doc

Read okf-schema's own requirements report, in this documentation and as a plain white site,
and see how simply it fits in another site.
:::

:::{grid-item-card} 📐 Requirements Traceability
:link: tutorials/okfreq-traceability
:link-type: doc

Learn how the separate `okfreq` requirements subset models StRS/SwRS
derivation, lifecycle, implementation markers, and coverage.
::

::::

```{toctree}
:maxdepth: 2
:hidden:

Installation <installation>
Tutorials <tutorials/index>
How-To <how-to/index>
Reference <reference/index>
Explanations <explanation/index>
Specifications <specifications/index>
Changelog <changelog>
```
