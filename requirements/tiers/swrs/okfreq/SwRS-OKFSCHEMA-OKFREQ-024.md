---
type: SwRS
id: SwRS-OKFSCHEMA-OKFREQ-024
uuid: 0c8a88a8-8d60-4cd4-9fa2-15e0ad143c38
title: okfreq checks requirement wording, one level per rule
description: When the configuration of a bundle turns a wording rule on, okfreq
  SHALL report each requirement that breaks the rule, at the level set for that
  rule.
project: okf-schema
scope: okfreq
req_lifecycle: proposed
status: stable
origin: native
tier: SwRS
derives_from:
- StRS-OKFSCHEMA-OKFREQ-001
annotation_exemption: false
exemption_reason:
documentation_files:
- docs/source/reference/okfreq-configuration.md
- docs/source/reference/okfreq-cli.md
- docs/source/reference/okfreq-frontmatter.md
- docs/source/how-to/okfreq-build-requirement-base.md
- docs/spec/okf-rec.md
agent_skill_files:
- skills/okfreq/SKILL.md
- skills/okfreq/references/operations.md
- skills/okfreq-gardening/SKILL.md
- skills/okfreq-setup/SKILL.md
example_files:
- examples/okfreq-examples/showcase.py
scenarios:
- id: S1
  title: Leave a bundle without the setting unchanged
- id: S2
  title: Report each broken rule at its level
- id: S3
  title: Refuse a wrong setting
- id: S4
  title: Turn the rules on in a new project
- id: S5
  title: Wait for the list of names
- id: S6
  title: Leave retired requirements out
- id: S7
  title: Write the scenario kinds in a new requirement
derived_by: []
implemented_in_files:
- src/okf_schema/okfreq/wording.py
tested_in_files:
- tests/test_okfreq_wording.py
- tests/test_project_contract.py
default_owner_email: gaetan@xeberon.net
---

## okfreq checks requirement wording, one level per rule

### Normative behavior

When the configuration of a bundle turns a wording rule on, okfreq SHALL report each requirement that breaks the rule, at the level set for that rule.

### Scenario S1: Leave a bundle without the setting unchanged

- GIVEN a bundle whose `config.yml` has no `wording` key, a null one, or one where every rule
  is `off` or not listed
- WHEN `okfreq validate`, `lint`, `new`, `init --force` or `config-merge` runs
- THEN the findings, the exit code, the new requirement and `config.yml` are those of a bundle
  without wording rules, and no `wording` key is written

### Scenario S2: Report each broken rule at its level

- GIVEN a rule at `warning` or `error` and a requirement that is not retired and breaks it
- WHEN `okfreq validate` or `okfreq lint` runs, with or without `--prose`
- THEN one finding per requirement and rule names the file, the requirement, the rule and what
  is wrong. At `warning` it starts with `W007` and leaves the exit code alone. At `error` it has
  no code, ends with its setting such as `(wording.one_shall.level: error)`, gives exit 1, and `lint` writes nothing

| Rule | Reports |
|---|---|
| `one_shall` | a `description` that does not hold exactly one `SHALL` in capitals |
| `description_length` | a `description` of more words than `max_words` (60) |
| `implementation_detail` | inline code, or a number with a unit of `units` (`px`, `ms`), in the title or the `description` |
| `title_length` | a title of more characters than `max_characters` (70) |
| `title_imperative` | a title whose first word is one of `verbs` |
| `subject` | a subject before `SHALL` that is not one of `names` |
| `actors` | a StRS title that names none of `names` |
| `sections` | a mandatory heading of `tiers` that is missing or out of order, the title heading, fenced code, HTML comments and the generated Links block not counting |
| `scenario_kind` | a level-3 heading whose first word is `Scenario`, letter case ignored, with no kind in parentheses before its title, or a kind that is not one of `kinds` |
| `use_case_diagram` | a `### Use case diagram` section in a SwRS |

### Scenario S3: Refuse a wrong setting

- GIVEN a `wording` block with an unknown rule, level or setting, a missing level, a limit that
  is not a whole number above 0, a value that is not a list of texts, or an unknown tier
- WHEN a command reads the configuration
- THEN it stops with exit 1 and a message that names the setting and what is expected, without
  a traceback

### Scenario S4: Turn the rules on in a new project

- GIVEN an empty folder
- WHEN `okfreq init` creates a bundle
- THEN `config.yml` lists the ten rules as `warning` with their default values, and the example
  requirements of the installed guideline give no finding
- AND `init --force` on an existing bundle leaves its `config.yml` as it is, and `config-merge`
  adds the rules of an imported file and reports a rule that has another level as a conflict

### Scenario S5: Wait for the list of names

- GIVEN `subject` or `actors` turned on with an empty `names`
- WHEN the bundle is validated
- THEN the rule reports nothing; with names it reports the subject or the title that names none

### Scenario S6: Leave retired requirements out

- GIVEN requirements that are `draft`, `proposed`, `approved`, `deprecated` and `superseded`
  and break a rule
- WHEN the bundle is validated
- THEN the `draft`, `proposed` and `approved` ones are reported and the `deprecated` and
  `superseded` ones are not

### Scenario S7: Write the scenario kinds in a new requirement

- GIVEN `scenario_kind` turned on with kinds that include `nominal` and `boundary`
- WHEN `okfreq new swrs` writes a requirement
- THEN its two scenario headings carry `(nominal)` and `(boundary)`, the titles in `scenarios:`
  carry no kind, and the HTML report shows the kinds; with the rule off the text written is the
  one of a bundle without the rule

### Verification notes

- Method: test
- Criteria: `tests/test_okfreq_wording.py` walks each scenario through the public commands and
  functions, including the exact message of every finding and wrong setting. The rules read the
  form of a text, not its meaning, so no test judges whether a text is a good requirement. The
  verbs are English and `SHALL` is the only keyword read.

<!-- okf:links:start -->
### Links

<!-- Generated from the frontmatter relations; edit them instead. -->

- Derives from:
  - [StRS-OKFSCHEMA-OKFREQ-001](../../strs/okfreq/StRS-OKFSCHEMA-OKFREQ-001.md): Maintain auditable software requirements
<!-- okf:links:end -->
