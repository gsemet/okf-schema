"""Tests of the optional wording checks of okfreq (``wording`` in ``config.yml``)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema._internal.yaml import dump_yaml, extract_frontmatter, make_yaml
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    create_requirement,
    init_requirements,
    load_config,
    load_requirements,
    merge_config,
    report,
    validate_requirements,
)
from tests.symlink_support import junction_or_skip

REPOSITORY = Path(__file__).resolve().parents[1]
RULES = (
    "one_shall",
    "description_length",
    "implementation_detail",
    "title_length",
    "title_imperative",
    "subject",
    "actors",
    "sections",
    "scenario_kind",
    "use_case_diagram",
)
# The statement and the titles that the shipped guideline gives as examples.
STRS_TITLE = "A reader exports the selected rows"
SWRS_TITLE = "The export writes the selected rows as CSV"
STATEMENT = (
    "When a reader requests an export, the service SHALL write the selected rows as UTF-8 CSV."
)
STRS_BODY = f"""
## {STRS_TITLE}

## Normative behavior

A reader SHALL be able to export the selected rows.

## User Need

Readers reuse rows elsewhere.
"""
SWRS_BODY = f"""
## {SWRS_TITLE}

### Normative behavior

{STATEMENT}

### Scenario S1 (nominal): Rows are written

- GIVEN two selected rows
- WHEN a reader requests an export
- THEN the file holds two rows

### Verification notes

- Method: test
"""


def _project(tmp_path: Path) -> Path:
    """Return the bundle root of a new project."""
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    return root


def _set_wording(root: Path, wording: str | None) -> None:
    """Replace the ``wording`` block of ``config.yml``; ``None`` removes it."""
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    start = text.index("\nwording:") + 1 if "\nwording:" in text else text.index("scopes:\n")
    end = text.index("scopes:\n")
    config.write_text(text[:start] + (wording or "") + text[end:], encoding="utf-8")


def _rule(name: str, level: str = "warning", extra: str = "") -> str:
    """Return a ``wording`` block that lists one rule."""
    return f"wording:\n  {name}: {{level: {level}{extra}}}\n"


def _edit(path: Path, body: str | None = None, **fields: object) -> None:
    """Change frontmatter fields, and the body when one is given."""
    frontmatter, old_body = extract_frontmatter(path.read_text(encoding="utf-8"))
    data = make_yaml().load(frontmatter)
    data.update(fields)
    path.write_text(
        f"---\n{dump_yaml(data)}---\n{old_body if body is None else body}", encoding="utf-8"
    )


def _new(root: Path, level: str, title: str, description: str) -> Path:
    return create_requirement(
        root,
        level,
        title,
        description,
        project="demo",
        scope="default",
        origin="native",
        derives_from=["StRS-default-001"] if level == "SwRS" else None,
        user_need="Readers reuse rows elsewhere." if level == "StRS" else None,
        lifecycle="proposed",
    )


def _family(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Return a project whose StRS and SwRS follow every rule."""
    root = _project(tmp_path)
    strs = _new(root, "StRS", STRS_TITLE, "A reader SHALL be able to export the selected rows.")
    swrs = _new(root, "SwRS", SWRS_TITLE, STATEMENT)
    _edit(strs, STRS_BODY)
    _edit(swrs, SWRS_BODY)
    project = root.parents[1]
    for folder, keyword in (("src", "@implements_req"), ("tests", "@tests_req")):
        (project / folder).mkdir(exist_ok=True)
        (project / folder / "rows.py").write_text(
            f"# {keyword} SwRS-default-001\n", encoding="utf-8"
        )
    assert _invoke("update-coverage", root).exit_code == 0
    return root, strs, swrs


def _invoke(command: str, root: Path, *options: str) -> Result:
    result = CliRunner().invoke(okfreq, [command, str(root), *options])
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    return result


def _messages(findings: list[str]) -> list[str]:
    """Return each finding without its file path."""
    return [re.sub(r"^(W\d{3} )?.*?\.md: ", r"\1", finding) for finding in findings]


def _bytes(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*.*")}


TWO_SHALL = "The service SHALL write the rows and SHALL close the file."
FOUND = "SwRS-default-001 breaks wording rule one_shall: the description holds 2 SHALL, expected 1"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_key", wording=None, finding=None, code=0)
@Parametrization.case(name="no_rule", wording="wording: {}\n", finding=None, code=0)
@Parametrization.case(name="not_listed", wording=_rule("title_length"), finding=None, code=0)
@Parametrization.case(name="null", wording="wording:\n", finding=None, code=0)
@Parametrization.case(name="off", wording=_rule("one_shall", "off"), finding=None, code=0)
@Parametrization.case(name="warning", wording=_rule("one_shall"), finding=f"W007 {FOUND}", code=0)
@Parametrization.case(
    name="error",
    wording=_rule("one_shall", "error"),
    finding=f"{FOUND} (wording.one_shall.level: error)",
    code=1,
)
def test_each_level_sets_the_finding_and_the_exit_code(
    tmp_path: Path, wording: str | None, finding: str | None, code: int
) -> None:
    root, _, swrs = _family(tmp_path)
    _edit(swrs, description=TWO_SHALL)
    _set_wording(root, None)
    assert _invoke("lint", root).exit_code == 0
    _set_wording(root, wording)

    assert _messages(validate_requirements(root)) == ([finding] if finding else [])
    validated = _invoke("validate", root, "--json")
    assert validated.exit_code == code
    payload = json.loads(validated.output)
    warnings = [finding] if finding and code == 0 else []
    assert _messages(payload["warnings"]) == warnings
    assert len(payload["errors"]) == (1 if code else 0)
    assert _invoke("lint", root, "--check").exit_code == code
    index = root / "tiers" / "index.md"
    index.unlink()
    before = _bytes(root)
    linted = _invoke("lint", root)
    assert linted.exit_code == code
    assert ("W007 " in linted.output) == bool(finding and code == 0)
    assert index.exists() is (code == 0)
    if code:
        assert _bytes(root) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
def test_an_error_with_a_link_leaving_tiers_exits_two(tmp_path: Path) -> None:
    root, _, swrs = _family(tmp_path / "project")
    _set_wording(root, _rule("one_shall", "error"))
    _edit(swrs, description=TWO_SHALL)
    outside = tmp_path / "outside"
    outside.mkdir()
    junction_or_skip(root / "tiers" / "away", outside)

    for command in (["validate"], ["lint"], ["lint", "--check"]):
        result = _invoke(command[0], root, *command[1:])
        assert result.exit_code == 2, result.output
        assert "wording rule" not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="one_shall",
    rule="one_shall",
    change={"description": TWO_SHALL},
    detail="the description holds 2 SHALL, expected 1",
)
@Parametrization.case(
    name="description_length",
    rule="description_length",
    change={"description": "The service SHALL " + "write " * 69},
    detail="72 words, at most 60",
)
@Parametrization.case(
    name="implementation_detail",
    rule="implementation_detail",
    change={
        "title": "The export uses `parse()`",
        "description": "The service SHALL answer in 20 ms.",
    },
    detail="the title holds `parse()`; the description holds 20 ms",
)
@Parametrization.case(
    name="title_length",
    rule="title_length",
    change={"title": "x" * 84},
    detail="84 characters, at most 70",
)
@Parametrization.case(
    name="title_imperative",
    rule="title_imperative",
    change={"title": "Export the rows"},
    detail="the title starts with the verb Export",
)
@Parametrization.case(
    name="sections",
    rule="sections",
    change={"body": "\n## T\n\n### Scenario (nominal): a\n\n### Normative behavior\n"},
    detail='missing "Verification notes"; "Scenario" must come after "Normative behavior"',
)
@Parametrization.case(
    name="scenario_kind",
    rule="scenario_kind",
    change={
        "body": "\n### Scenario S2: Empty file\n\n### Scenario S3 (happy): Done\n"
        "\n### Scenario S4 (failure): Disk full\n"
    },
    detail='no kind in "### Scenario S2: Empty file"; '
    'unknown kind "happy" in "### Scenario S3 (happy): Done"',
)
@Parametrization.case(
    name="use_case_diagram",
    rule="use_case_diagram",
    change={"body": "\n### Use case diagram\n"},
    detail="a use case diagram belongs in the StRS",
)
def test_each_rule_is_silent_when_respected_and_names_what_breaks_it(
    tmp_path: Path, rule: str, change: dict[str, str], detail: str
) -> None:
    root, _, swrs = _family(tmp_path)
    _set_wording(root, _rule(rule))
    assert validate_requirements(root) == []

    fields: dict[str, Any] = dict(change)
    _edit(swrs, fields.pop("body", None), **fields)
    broken = f"SwRS-default-001 breaks wording rule {rule}: {detail}"
    assert _messages(validate_requirements(root)) == [f"W007 {broken}"]

    _set_wording(root, _rule(rule, "error"))
    assert _messages(validate_requirements(root)) == [f"{broken} (wording.{rule}.level: error)"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="number", heading="Scenario 1: x", problem="no kind")
@Parametrization.case(name="id_without_colon", heading="Scenario S1 x", problem="no kind")
@Parametrization.case(name="dash", heading="Scenario - x", problem="no kind")
@Parametrization.case(name="word_only", heading="Scenario table", problem="no kind")
@Parametrization.case(name="lower_case", heading="scenario: x", problem="no kind")
@Parametrization.case(name="in_the_title", heading="Scenario S1: a (nominal)", problem="no kind")
@Parametrization.case(name="empty", heading="Scenario (): x", problem="no kind")
@Parametrization.case(
    name="unknown", heading="Scenario 2 (happy): x", problem='unknown kind "happy"'
)
@Parametrization.case(name="listed_after_number", heading="Scenario 1 (nominal): x", problem=None)
@Parametrization.case(name="listed_without_colon", heading="Scenario S1 (failure) x", problem=None)
@Parametrization.case(name="listed_upper_case", heading="SCENARIO (boundary): x", problem=None)
def test_every_scenario_heading_names_a_listed_kind(
    tmp_path: Path, heading: str, problem: str | None
) -> None:
    root, _, swrs = _family(tmp_path)
    _set_wording(
        root, "wording:\n  sections: {level: warning}\n  scenario_kind: {level: warning}\n"
    )
    _edit(swrs, SWRS_BODY.replace("### Scenario S1 (nominal): Rows are written", f"### {heading}"))

    # The heading also stands for the Scenario section, so `sections` reports nothing.
    finding = f"W007 SwRS-default-001 breaks wording rule scenario_kind: {problem}"
    expected = [f'{finding} in "### {heading}"'] if problem else []
    assert _messages(validate_requirements(root)) == expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
def test_findings_follow_the_requirements_then_the_rules(tmp_path: Path) -> None:
    root, strs, swrs = _family(tmp_path)
    _set_wording(
        root, "wording:\n  title_imperative: {level: warning}\n  one_shall: {level: warning}\n"
    )
    _edit(strs, title="Export rows", description="Rows are exported.")
    _edit(swrs, title="Write rows", description="Rows are written.")

    found = [message.split(":")[0].split() for message in _messages(validate_requirements(root))]

    assert [(words[1], words[-1]) for words in found] == [
        ("StRS-default-001", "one_shall"),
        ("StRS-default-001", "title_imperative"),
        ("SwRS-default-001", "one_shall"),
        ("SwRS-default-001", "title_imperative"),
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="words_at_limit", rule="description_length", words=60, characters=1)
@Parametrization.case(name="words_over", rule="description_length", words=61, characters=1)
@Parametrization.case(name="title_at_limit", rule="title_length", words=1, characters=70)
@Parametrization.case(name="title_over", rule="title_length", words=1, characters=71)
def test_a_limit_is_the_last_value_accepted(
    tmp_path: Path, rule: str, words: int, characters: int
) -> None:
    root, _, swrs = _family(tmp_path)
    _set_wording(root, _rule(rule))
    # A long description is folded over several lines in the frontmatter.
    _edit(swrs, title="x" * characters, description=" ".join(["rows"] * words))

    assert len(validate_requirements(root)) == (1 if words > 60 or characters > 70 else 0)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
def test_a_project_limit_replaces_the_default(tmp_path: Path) -> None:
    root, _, _ = _family(tmp_path)
    _set_wording(
        root,
        "wording:\n  description_length: {level: warning, max_words: 3}\n"
        "  title_length: {level: warning, max_characters: 10}\n"
        "  title_imperative: {level: warning, verbs: [A]}\n",
    )

    messages = _messages(validate_requirements(root))

    assert "W007 SwRS-default-001 breaks wording rule title_length: 42 characters, at most 10" in (
        messages
    )
    assert any(m.endswith("description_length: 16 words, at most 3") for m in messages)
    assert [m for m in messages if "title_imperative" in m] == [
        "W007 StRS-default-001 breaks wording rule title_imperative: "
        "the title starts with the verb A"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="shall_not_counts_once",
    rule=_rule("one_shall"),
    change={"description": "The service SHALL NOT write rows."},
    findings=0,
)
@Parametrization.case(
    name="article_and_case_ignored",
    rule=_rule("subject", extra=", names: ['Service', 'Reader']"),
    change={"description": "If it fails, then the `service` SHALL stop."},
    findings=0,
)
@Parametrization.case(
    name="no_shall_no_subject",
    rule=_rule("subject", extra=", names: [service, reader]"),
    change={"description": "The tool stops."},
    findings=0,
)
@Parametrization.case(
    name="third_person_title",
    rule=_rule("title_imperative"),
    change={"title": "The export writes the rows"},
    findings=0,
)
@Parametrization.case(
    name="unit_without_space",
    rule=_rule("implementation_detail"),
    change={"description": "The service SHALL answer in 20ms."},
    findings=1,
)
@Parametrization.case(
    name="version_number",
    rule=_rule("implementation_detail"),
    change={"description": "The service SHALL meet WCAG 2.2 in pxx mode."},
    findings=0,
)
@Parametrization.case(
    name="heading_in_fenced_code",
    rule=_rule("scenario_kind"),
    change={"body": "\n```\n### Scenario: not one\n```\n"},
    findings=0,
)
@Parametrization.case(
    name="section_only_in_fenced_code",
    rule=_rule("sections"),
    change={"body": SWRS_BODY.replace("### Verification notes", "~~~\n## Verification notes\n~~~")},
    findings=1,
)
@Parametrization.case(
    name="heading_in_links_block",
    rule=_rule("use_case_diagram"),
    change={"body": "\n<!-- okf:links:start -->\n### Use case diagram\n<!-- okf:links:end -->\n"},
    findings=0,
)
@Parametrization.case(
    name="mermaid_outside_use_case_diagram",
    rule=_rule("use_case_diagram"),
    change={"body": "\n### States\n\n```mermaid\nflowchart LR\n```\n"},
    findings=0,
)
@Parametrization.case(
    name="section_level_and_case_ignored",
    rule=_rule("sections"),
    change={
        "body": "\n## T\n\n#### NORMATIVE BEHAVIOR\n\n## Note\n\n### Scenario: a\n"
        "\n## verification notes\n"
    },
    findings=0,
)
@Parametrization.case(
    name="only_level_three_scenario_headings_need_a_kind",
    rule=_rule("scenario_kind"),
    change={"body": "\n## Scenarios\n\n### Scenarios\n\n## Scenario: a\n\n#### Scenario: b\n"},
    findings=0,
)
@Parametrization.case(
    name="heading_in_html_comment",
    rule=_rule("scenario_kind"),
    change={"body": "\n<!-- kept for later\n### Scenario: hidden\n-->\n"},
    findings=0,
)
@Parametrization.case(
    name="heading_after_a_closed_comment",
    rule=_rule("scenario_kind"),
    change={"body": "\n<!-- one line -->\n<!--\ntwo\n-->\n### Scenario: shown\n"},
    findings=1,
)
@Parametrization.case(
    name="heading_after_a_comment_closed_on_its_line",
    rule=_rule("scenario_kind"),
    change={"body": "\n<!-- a --> x <!-- b\n### Scenario: shown\n"},
    findings=1,
)
@Parametrization.case(
    name="heading_after_the_line_that_closes_a_comment",
    rule=_rule("scenario_kind"),
    change={"body": "\n<!--\na --> x <!-- b\n### Scenario: shown\n"},
    findings=1,
)
@Parametrization.case(
    name="section_only_in_html_comment",
    rule=_rule("sections"),
    change={
        "body": SWRS_BODY.replace("### Verification notes", "<!--\n### Verification notes\n-->")
    },
    findings=1,
)
@Parametrization.case(
    name="closed_heading",
    rule=_rule("sections"),
    change={"body": SWRS_BODY.replace("### Verification notes", "### Verification notes ###")},
    findings=0,
)
@Parametrization.case(
    name="tier_not_listed",
    rule=_rule("sections", extra=", tiers: {StRS: [User Need]}"),
    change={"body": "\n## T\n"},
    findings=0,
)
def test_the_details_of_each_check(
    tmp_path: Path, rule: str, change: dict[str, str], findings: int
) -> None:
    root, _, swrs = _family(tmp_path)
    _set_wording(root, rule)
    fields: dict[str, Any] = dict(change)
    _edit(swrs, fields.pop("body", None), **fields)

    assert len(validate_requirements(root)) == findings, validate_requirements(root)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="subject",
    rule="subject",
    names="[reporting capability, reader]",
    detail='SwRS-default-001 breaks wording rule subject: "service" is not one of: '
    "reporting capability, reader",
)
@Parametrization.case(
    name="actors",
    rule="actors",
    names="[writer, admin]",
    detail="StRS-default-001 breaks wording rule actors: the title names none of: writer, admin",
)
def test_a_rule_waits_for_its_list_of_names(
    tmp_path: Path, rule: str, names: str, detail: str
) -> None:
    root, _, _ = _family(tmp_path)
    for level in ("warning", "error"):
        _set_wording(root, _rule(rule, level, ", names: []"))
        assert validate_requirements(root) == []

    _set_wording(root, _rule(rule, extra=f", names: {names}"))
    assert _messages(validate_requirements(root)) == [f"W007 {detail}"]
    _set_wording(root, _rule(rule, "error", f", names: {names}"))
    assert _messages(validate_requirements(root)) == [f"{detail} (wording.{rule}.level: error)"]

    _set_wording(root, _rule(rule, extra=", names: [service, reader]"))
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="draft", lifecycle="draft", checked=True)
@Parametrization.case(name="proposed", lifecycle="proposed", checked=True)
@Parametrization.case(name="approved", lifecycle="approved", checked=True)
@Parametrization.case(name="deprecated", lifecycle="deprecated", checked=False)
@Parametrization.case(name="superseded", lifecycle="superseded", checked=False)
def test_retired_requirements_are_left_out(tmp_path: Path, lifecycle: str, checked: bool) -> None:
    root, _, swrs = _family(tmp_path)
    _set_wording(root, _rule("one_shall"))
    _edit(swrs, description=TWO_SHALL, req_lifecycle=lifecycle)

    findings = validate_requirements(root)

    assert any("wording rule one_shall" in finding for finding in findings) is checked


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="level",
    wording=_rule("one_shall", "strict"),
    message="unsupported wording.one_shall.level: strict; expected one of: off, warning, error",
)
@Parametrization.case(
    name="no_level",
    wording="wording:\n  one_shall: {}\n",
    message="missing wording.one_shall.level; expected one of: off, warning, error",
)
@Parametrization.case(
    name="rule",
    wording=_rule("one_shal"),
    message=f"unknown wording rule: one_shal; expected one of: {', '.join(RULES)}",
)
@Parametrization.case(
    name="setting",
    wording=_rule("one_shall", extra=", max: 1"),
    message="unknown setting: wording.one_shall.max; expected one of: level",
)
@Parametrization.case(
    name="limit",
    wording=_rule("description_length", extra=", max_words: 0"),
    message="invalid wording.description_length.max_words: expected a whole number above 0",
)
@Parametrization.case(
    name="boolean_limit",
    wording=_rule("title_length", extra=", max_characters: true"),
    message="invalid wording.title_length.max_characters: expected a whole number above 0",
)
@Parametrization.case(
    name="list",
    wording=_rule("subject", extra=", names: service"),
    message="invalid wording.subject.names: expected a list of texts",
)
@Parametrization.case(
    name="tier",
    wording=_rule("sections", extra=", tiers: {SyRS: [Purpose]}"),
    message="invalid wording.sections.tiers: unknown tier SyRS",
)
@Parametrization.case(
    name="tiers_list",
    wording=_rule("sections", extra=", tiers: [Purpose]"),
    message="invalid wording.sections.tiers: expected a mapping of tier names to lists",
)
@Parametrization.case(
    name="block_list",
    wording="wording: [one_shall]\n",
    message="invalid wording: expected a mapping of rules",
)
@Parametrization.case(
    name="rule_scalar",
    wording="wording:\n  one_shall: warning\n",
    message="invalid wording.one_shall: expected a mapping with a level",
)
def test_a_wrong_setting_is_refused(tmp_path: Path, wording: str, message: str) -> None:
    root = _project(tmp_path)
    _set_wording(root, wording)

    for command in ("validate", "lint", "trace"):
        result = _invoke(command, root)
        assert result.exit_code == 1, result.output
        assert message in result.output
        assert "Traceback" not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S4
def test_a_new_project_has_the_ten_rules_as_warnings(tmp_path: Path) -> None:
    root = _project(tmp_path)
    wording = load_config(root)["wording"]

    assert list(wording) == list(RULES)
    assert {rule["level"] for rule in wording.values()} == {"warning"}
    assert (wording["description_length"]["max_words"], wording["title_length"]) == (
        60,
        {"level": "warning", "max_characters": 70},
    )
    assert wording["subject"]["names"] == [] and wording["actors"]["names"] == []
    result = _invoke("validate", root)
    assert "0 requirements, 0 errors, 0 warnings" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="linked_swrs", mode="linked-swrs")
@Parametrization.case(name="acceptance_paths", mode="linked-swrs-and-acceptance-paths")
def test_the_examples_of_the_guideline_give_no_wording_finding(tmp_path: Path, mode: str) -> None:
    root = _project(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "strs_test_coverage_mode: linked-swrs\n", f"strs_test_coverage_mode: {mode}\n"
        ),
        encoding="utf-8",
    )
    _new(root, "StRS", STRS_TITLE, "A reader SHALL be able to export the selected rows.")
    _new(root, "SwRS", SWRS_TITLE, STATEMENT)

    assert [f for f in validate_requirements(root) if "wording" in f] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S4
def test_the_installed_guideline_explains_the_rules_and_the_four_kinds(tmp_path: Path) -> None:
    root = _project(tmp_path)
    text = (root / "guidelines" / "requirements.guidelines.md").read_text(encoding="utf-8")
    words = " ".join(text.split())

    assert "`wording` block of `config.yml`" in words
    assert "`### Scenario S<n> (<kind>): <title>`" in words
    for kind in ("nominal", "boundary", "refusal", "failure"):
        assert f"`{kind}` (" in words
    assert "studio" not in words.casefold()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S1
def test_an_existing_project_is_left_as_it_is(tmp_path: Path) -> None:
    root, strs, swrs = _family(tmp_path)
    _set_wording(root, None)
    for path in (strs, swrs):
        _edit(
            path,
            "\n### Use case diagram\n\n### Scenario: none\n",
            title="Export `every()` row " * 6,
            description="The tool SHALL answer in 20 ms and SHALL stop." + " word" * 60,
        )
    config = (root / "config.yml").read_bytes()

    assert _invoke("init", root.parents[1], "--force").exit_code == 0

    assert (root / "config.yml").read_bytes() == config
    assert "wording" not in load_config(root)
    assert not [f for f in validate_requirements(root) if "wording" in f]
    third = _new(root, "SwRS", "Export rows", STATEMENT)
    text = third.read_text(encoding="utf-8")
    assert "### Scenario: <nominal behavior>" in text
    assert "### Scenario: <boundary or failure behavior>" in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S4
def test_config_merge_adds_only_what_it_is_given(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _set_wording(root, None)
    source = tmp_path / "incoming.yml"
    source.write_text("id_policy: scope-prefix-sequence\n", encoding="utf-8")

    assert merge_config(root, source) == []
    assert "wording" not in load_config(root)

    source.write_text("wording:\n  one_shall: {level: off}\n", encoding="utf-8")
    assert merge_config(root, source) == []
    assert load_config(root)["wording"] == {"one_shall": {"level": "off"}}

    source.write_text("wording:\n  one_shall: {level: error}\n", encoding="utf-8")
    assert merge_config(root, source) == ["wording.one_shall.level"]
    assert load_config(root)["wording"] == {"one_shall": {"level": "off"}}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="on", wording=_rule("scenario_kind"), written=True)
@Parametrization.case(name="error", wording=_rule("scenario_kind", "error"), written=True)
@Parametrization.case(name="off", wording=_rule("scenario_kind", "off"), written=False)
@Parametrization.case(
    name="other_kinds",
    wording=_rule("scenario_kind", extra=", kinds: [nominal, refusal]"),
    written=False,
)
def test_new_writes_the_kinds_only_for_the_rule(
    tmp_path: Path, wording: str, written: bool
) -> None:
    root = _project(tmp_path)
    _set_wording(root, wording)
    _new(root, "StRS", STRS_TITLE, "A reader SHALL be able to export the selected rows.")

    text = _new(root, "SwRS", SWRS_TITLE, STATEMENT).read_text(encoding="utf-8")

    nominal = "(nominal)" if written else ""
    assert f"### Scenario{' ' + nominal if nominal else ''}: <nominal behavior>" in text
    assert ("(boundary)" in text) is written


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S7
def test_the_kind_stays_out_of_the_scenario_titles_and_shows_in_the_report(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "strs_test_coverage_mode: linked-swrs\n",
            "strs_test_coverage_mode: linked-swrs-and-acceptance-paths\n",
        ),
        encoding="utf-8",
    )
    _new(root, "StRS", STRS_TITLE, "A reader SHALL be able to export the selected rows.")
    swrs = _new(root, "SwRS", SWRS_TITLE, STATEMENT)

    data = load_requirements(root)["SwRS-default-001"][1]

    assert "### Scenario S2 (boundary): <boundary or failure behavior>" in swrs.read_text(
        encoding="utf-8"
    )
    assert [item["title"] for item in data["scenarios"]] == [
        "<nominal behavior>",
        "<boundary or failure behavior>",
    ]
    assert not [f for f in validate_requirements(root) if "wording" in f]
    site = tmp_path / "site"
    assert _invoke("generate-report", root, "--html-site", str(site)).exit_code == 0
    pages = "".join(page.read_text(encoding="utf-8") for page in site.rglob("*.html"))
    assert '<span class="k bnd">boundary</span>' in pages
    assert '<span class="k nom">nominal</span>' in pages


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
def test_the_prose_option_and_the_json_report_ignore_the_rules(tmp_path: Path) -> None:
    root, _, swrs = _family(tmp_path)
    # A description of two words and no SHALL, and a body left as a placeholder.
    _edit(swrs, "\n<nominal behavior>\n", description="Rows stay.")
    _set_wording(root, None)
    without = validate_requirements(root, prose=True)
    assert [finding.split()[0] for finding in without] == ["W002", "W001"]
    plain_report = report(root)

    _set_wording(root, _rule("one_shall"))

    broken = f"W007 {FOUND.replace('holds 2 SHALL', 'holds 0 SHALL')}"
    ruled = validate_requirements(root, prose=True)
    assert [finding for finding in ruled if not finding.startswith("W007")] == without
    assert _messages(validate_requirements(root)) == [broken]
    ruled_report = report(root)
    plain_report.pop("generated_at")
    ruled_report.pop("generated_at")
    assert ruled_report == plain_report


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S4
def test_the_block_of_the_configuration_page_is_accepted(tmp_path: Path) -> None:
    page = REPOSITORY / "docs" / "source" / "reference" / "okfreq-configuration.md"
    blocks = re.findall(r"```yaml\n(wording:\n.*?)```", page.read_text(encoding="utf-8"), re.S)
    root = _project(tmp_path)

    assert blocks
    for block in blocks:
        _set_wording(root, block)
        assert _invoke("validate", root).exit_code == 0
        assert load_config(root)["wording"]
    assert list(load_config(root)["wording"]) == list(RULES)
