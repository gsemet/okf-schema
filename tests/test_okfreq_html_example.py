"""The example requirement of the HTML home page: which one is shown, and how its code looks."""

from __future__ import annotations

import html
import re
from pathlib import Path

from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import DEFAULT_CONFIG
from tests.test_okfreq_acceptance_paths import (
    STRS_1,
    SWRS_1,
    SWRS_2,
    _new,
    _scenarios,
    _set_body,
    _set_fields,
    _write,
    make_project,
)
from tests.test_okfreq_html_report import IMPLEMENTS, STAMP, TESTS

NAMED = "SwRS-default-003"
FLAT = "SwRS-default-004"
EXEMPT = "SwRS-default-005"
UNWRITTEN = "SwRS-default-006"
UNTESTED = "SwRS-default-007"
BODY = """## Behaviour

### Normative behavior

The tool SHALL work.

### Scenario S1: Write it

- GIVEN a thing
- WHEN it runs
- THEN it works
"""
FLAT_BODY = "## Behaviour\n\n### Normative behavior\n\nThe tool SHALL work.\n"
CARD = re.compile(
    r'<article class="req-example">\s*<p class="req-kind">(?:<a [^>]*>)?<code>([^<]+)'
)
PRE = re.compile(r'<pre class="req-code"[^>]*><code>(.*?)</code></pre>', re.S)
LINE = re.compile(
    r'<span class="req-line( req-mark)?" data-line="(\d+)">(.*?)\n</span>'
    r'(?=<span class="req-line|\Z)',
    re.S,
)


def _code_marker(identifier: str) -> str:
    return f"# {IMPLEMENTS} {identifier}\ndef write():\n    return 1\n"


def _test_marker(identifier: str) -> str:
    return f"# {TESTS} {identifier}#S1\ndef test_write():\n    pass\n"


def _behaviour(project: Path, identifier: str, *, code: bool = True, test: bool = True) -> Path:
    """Give ``identifier`` one scenario and, as asked, its code marker and its test marker."""
    document = next(project.rglob(f"{identifier}.md"))
    _set_fields(document, scenarios=_scenarios("S1"))
    _set_body(document, BODY)
    name = identifier.lower().replace("-", "_")
    if code:
        _write(project, f"src/{name}.py", _code_marker(identifier))
    if test:
        _write(project, f"tests/test_{name}.py", _test_marker(identifier))
    return document


def example_project(tmp_path: Path) -> Path:
    """Return a bundle with two requirements the card can show and one for each reason it cannot.

    ``SWRS_1`` is the automatic choice and ``NAMED`` the other one that can be shown. ``SWRS_2`` is
    retired, ``FLAT`` has no scenario, ``EXEMPT`` is exempt from markers, ``UNWRITTEN`` has no code
    marker, ``UNTESTED`` has no test marker and ``STRS_1`` is a use case.
    """
    root = make_project(tmp_path)
    for title in ("Named", "Flat", "Exempt", "Unwritten", "Untested"):
        _new(root, "SwRS", title, [STRS_1])
    _behaviour(tmp_path, SWRS_1)
    _behaviour(tmp_path, NAMED)
    _set_fields(_behaviour(tmp_path, SWRS_2), req_lifecycle="deprecated")
    flat = _behaviour(tmp_path, FLAT)
    _set_fields(flat, scenarios=[])
    _set_body(flat, FLAT_BODY)
    _set_fields(_behaviour(tmp_path, EXEMPT), annotation_exemption=True)
    _behaviour(tmp_path, UNWRITTEN, code=False)
    _behaviour(tmp_path, UNTESTED, test=False)
    _write(tmp_path, "src/use_case.py", _code_marker(STRS_1))
    return root


def example_with_code(tmp_path: Path) -> Path:
    """Return a bundle whose example has comments, keywords, strings, numbers and names."""
    root = make_project(tmp_path)
    _behaviour(tmp_path, SWRS_1, code=False)
    _write(tmp_path, "src/write.py", f"# {IMPLEMENTS} {SWRS_1}\ndef write():\n    return 'a', 1\n")
    return root


def _name_example(root: Path, value: str) -> None:
    """Add ``report_example`` to the configuration, with ``value`` written as YAML."""
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    config.write_text(f"{text}report_example: {value}\n", encoding="utf-8")


def _report(root: Path, *options: object) -> Result:
    result = CliRunner().invoke(okfreq, ["generate-report", str(root), *map(str, options)])
    assert result.exit_code == 0, result.output
    return result


def _home(folder: Path) -> str:
    return (folder / "index.html").read_text(encoding="utf-8")


def _card(page: str) -> str | None:
    """Return the ID of the requirement of the example card, ``None`` without a card."""
    found = CARD.search(page)
    assert (found is None) == ('class="req-example"' not in page)
    return found.group(1) if found else None


def _warning(shown: str, reason: str, instead: str = f"{SWRS_1} instead") -> str:
    return (
        f"okfreq: report_example {shown} cannot be shown: {reason}. The report shows {instead}.\n"
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S15
@Parametrization.autodetect_parameters()
@Parametrization.case(name="site", option="--html-site")
@Parametrization.case(name="chunks", option="--html-chunks")
def test_without_the_setting_the_first_requirement_that_can_be_shown_is_taken(
    tmp_path: Path, option: str
) -> None:
    result = _report(example_project(tmp_path / "p"), option, tmp_path / "out")
    assert _card(_home(tmp_path / "out")) == SWRS_1
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S15
@Parametrization.autodetect_parameters()
@Parametrization.case(name="site", option="--html-site")
@Parametrization.case(name="chunks", option="--html-chunks")
def test_the_named_requirement_is_shown_without_a_warning(tmp_path: Path, option: str) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, NAMED)
    result = _report(root, option, tmp_path / "out")
    assert _card(_home(tmp_path / "out")) == NAMED
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S15
@Parametrization.autodetect_parameters()
@Parametrization.case(name="not_set", value="")
@Parametrization.case(name="named", value=NAMED)
def test_the_one_page_report_has_no_card_and_does_not_change_with_the_setting(
    tmp_path: Path, value: str
) -> None:
    root = example_project(tmp_path / "p")
    plain = tmp_path / "plain.html"
    _report(root, "--html-single", plain)
    if value:
        _name_example(root, value)
    result = _report(root, "--html-single", tmp_path / "report.html")
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert "req-example" not in page
    assert STAMP.sub("", page) == STAMP.sub("", plain.read_text(encoding="utf-8"))
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(name="empty_text", value='""', shown='""', reason="not_an_id")
@Parametrization.case(name="empty_value", value="", shown='""', reason="not_an_id")
@Parametrization.case(name="number", value="12", shown="12", reason="not_an_id")
@Parametrization.case(name="list", value=f"[{SWRS_1}]", shown=f'["{SWRS_1}"]', reason="not_an_id")
@Parametrization.case(
    name="unknown", value="SwRS-default-999", shown="SwRS-default-999", reason="unknown"
)
@Parametrization.case(name="retired", value=SWRS_2, shown=SWRS_2, reason="retired")
@Parametrization.case(name="no_scenario", value=FLAT, shown=FLAT, reason="no_scenario")
@Parametrization.case(name="exempt", value=EXEMPT, shown=EXEMPT, reason="exempt")
@Parametrization.case(name="no_code_marker", value=UNWRITTEN, shown=UNWRITTEN, reason="no_code")
@Parametrization.case(name="use_case", value=STRS_1, shown=STRS_1, reason="no_code")
@Parametrization.case(name="no_test_marker", value=UNTESTED, shown=UNTESTED, reason="no_test")
def test_an_entry_that_cannot_be_shown_warns_once_and_the_automatic_choice_stands(
    tmp_path: Path, value: str, shown: str, reason: str
) -> None:
    reasons = {
        "not_an_id": "the value is not a requirement ID",
        "unknown": "no requirement has this ID",
        "retired": "it is retired",
        "no_scenario": "it has no scenario",
        "exempt": "it is exempt from markers",
        "no_code": "it has no code marker",
        "no_test": "it has no test marker",
    }
    root = example_project(tmp_path / "p")
    if reason == "no_scenario":
        _set_fields(next(root.rglob(f"{STRS_1}.md")), scenarios=[])
    if value == STRS_1:
        # A real use case has main paths and no "### Scenario" section.
        assert "### Scenario" not in next(root.rglob(f"{STRS_1}.md")).read_text(encoding="utf-8")
    _name_example(root, value)
    for option in ("--html-site", "--html-chunks"):
        folder = tmp_path / option.strip("-")
        result = _report(root, option, folder)
        assert result.stderr == _warning(shown, reasons[reason])
        assert _card(_home(folder)) == SWRS_1
    result = _report(root, "--html-single", tmp_path / "report.html")
    assert result.stderr == _warning(shown, reasons[reason])
    assert (tmp_path / "report.html").exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="retired_first",
    fields={"req_lifecycle": "deprecated", "annotation_exemption": True},
    scenarios=False,
    reason="it is retired",
)
@Parametrization.case(
    name="no_scenario_before_exempt",
    fields={"annotation_exemption": True},
    scenarios=False,
    reason="it has no scenario",
)
@Parametrization.case(
    name="exempt_before_markers",
    fields={"annotation_exemption": True},
    scenarios=True,
    reason="it is exempt from markers",
)
@Parametrization.case(
    name="code_before_test",
    fields={},
    scenarios=True,
    reason="it has no code marker",
)
def test_the_first_reason_of_the_list_is_given(
    tmp_path: Path, fields: dict[str, object], scenarios: bool, reason: str
) -> None:
    root = example_project(tmp_path / "p")
    document = _new(root, "SwRS", "Bare", [STRS_1])
    identifier = document.stem
    _set_body(document, BODY if scenarios else FLAT_BODY)
    _set_fields(document, scenarios=_scenarios("S1") if scenarios else [], **fields)
    _name_example(root, identifier)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == _warning(identifier, reason)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="retired",
    fields={"req_lifecycle": "deprecated", "annotation_exemption": True},
    reason="it is retired",
)
@Parametrization.case(
    name="exempt", fields={"annotation_exemption": True}, reason="it is exempt from markers"
)
@Parametrization.case(name="active", fields={}, reason="it has no code marker")
def test_a_use_case_without_a_scenario_is_never_said_to_lack_one(
    tmp_path: Path, fields: dict[str, object], reason: str
) -> None:
    root = example_project(tmp_path / "p")
    document = _new(root, "StRS", "Bare")
    identifier = document.stem
    _set_body(document, FLAT_BODY)
    _set_fields(document, scenarios=[], **fields)
    _name_example(root, identifier)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == _warning(identifier, reason)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(name="map_with_date_keys", value="{2026-01-01: a}", shown="{...}")
@Parametrization.case(name="list_holding_itself", value="&a [*a]", shown="[null]")
@Parametrization.case(name="map_holding_itself", value="&a {k: *a}", shown='{"k": null}')
@Parametrization.case(name="huge_number", value="0x" + "f" * 5000, shown="...")
@Parametrization.case(name="map", value="{a: 1}", shown='{"a": 1}')
@Parametrization.case(name="boolean", value="true", shown="true")
def test_a_value_that_is_not_text_warns_and_the_report_is_written(
    tmp_path: Path, value: str, shown: str
) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, value)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == _warning(shown, "the value is not a requirement ID")
    assert _card(_home(tmp_path / "site")) == SWRS_1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S15
@Parametrization.autodetect_parameters()
@Parametrization.case(name="literal", style="|")
@Parametrization.case(name="folded", style=">")
def test_an_entry_written_as_a_block_is_read_without_its_last_newline(
    tmp_path: Path, style: str
) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, f"{style}\n  {NAMED}")
    result = _report(root, "--html-site", tmp_path / "site")
    assert _card(_home(tmp_path / "site")) == NAMED
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="block_unknown",
    value="|\n  SwRS-default-999",
    shown="SwRS-default-999",
    reason="no requirement has this ID",
)
@Parametrization.case(
    name="block_of_two_lines",
    value=f"|\n  {NAMED}\n  {SWRS_1}",
    shown=f'"{NAMED}\\n{SWRS_1}\\n"',
    reason="the value is not a requirement ID",
)
@Parametrization.case(
    name="unicode_line_separator",
    value='"a\\u2028b"',
    shown='"a b"',
    reason="the value is not a requirement ID",
)
def test_the_warning_is_one_line_whatever_the_entry_holds(
    tmp_path: Path, value: str, shown: str, reason: str
) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, value)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == _warning(shown, reason)
    assert len(result.stderr.splitlines()) == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
def test_three_html_reports_of_one_command_give_one_warning(tmp_path: Path) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, SWRS_2)
    result = _report(
        root,
        "--html-single",
        tmp_path / "report.html",
        "--html-site",
        tmp_path / "site",
        "--html-chunks",
        tmp_path / "chunks",
    )
    assert result.stderr == _warning(SWRS_2, "it is retired")
    assert "report_example" not in result.stdout


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
def test_without_any_requirement_to_show_there_is_no_card_and_the_warning_says_so(
    tmp_path: Path,
) -> None:
    root = make_project(tmp_path / "p")
    _name_example(root, SWRS_1)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == _warning(SWRS_1, "it has no code marker", "no example")
    assert _card(_home(tmp_path / "site")) is None


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
def test_a_run_without_html_does_not_read_the_entry(tmp_path: Path) -> None:
    root = example_project(tmp_path / "p")
    _name_example(root, SWRS_2)
    result = _report(root, "--output-json", tmp_path / "report.json")
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S16
@Parametrization.autodetect_parameters()
@Parametrization.case(name="lint", command="lint")
@Parametrization.case(name="validate", command="validate")
def test_lint_and_validate_say_the_same_with_an_entry_that_cannot_be_shown(
    tmp_path: Path, command: str
) -> None:
    root = example_project(tmp_path / "p")
    runner = CliRunner()
    runner.invoke(okfreq, [command, str(root)])  # the first lint writes the navigation
    before = runner.invoke(okfreq, [command, str(root)])
    _name_example(root, "[1]")
    after = runner.invoke(okfreq, [command, str(root)])
    assert (after.exit_code, after.output) == (before.exit_code, before.output)
    assert "report_example" not in after.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S15
def test_init_writes_no_entry_and_keeps_the_one_a_project_wrote(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    assert "report_example" not in DEFAULT_CONFIG
    assert "report_example" not in (root / "config.yml").read_text(encoding="utf-8")
    _name_example(root, NAMED)
    before = (root / "config.yml").read_text(encoding="utf-8")
    result = CliRunner().invoke(okfreq, ["init", str(root), "--force"])
    assert result.exit_code == 0, result.output
    assert (root / "config.yml").read_text(encoding="utf-8") == before


def _excerpts(tmp_path: Path, source: str, name: str = "src/example.py") -> list[str]:
    """Return the excerpts of the home page when ``source`` in ``name`` holds the code marker."""
    root = make_project(tmp_path / "p")
    _behaviour(tmp_path / "p", SWRS_1, code=False)
    _write(tmp_path / "p", name, source)
    result = _report(root, "--html-site", tmp_path / "site")
    assert result.stderr == ""
    page = _home(tmp_path / "site")
    assert f"<code>{name}:" in page and f'aria-label="Marker in {name}"' in page
    return PRE.findall(page)


def _lines(excerpt: str) -> list[tuple[int, bool, str, list[tuple[str, str]]]]:
    """Return ``(number, marked, text, coloured runs)`` for each line of an excerpt."""
    found = LINE.findall(excerpt)
    assert "".join(m.group(0) for m in LINE.finditer(excerpt)) == excerpt
    return [
        (
            int(number),
            bool(mark),
            html.unescape(re.sub(r"<[^>]+>", "", code)),
            [
                (css, html.unescape(text))
                for css, text in re.findall(r'<span class="(req-[a-z]+)">(.*?)</span>', code, re.S)
            ],
        )
        for mark, number, code in found
    ]


def _classes_of(lines: list[tuple[int, bool, str, list[tuple[str, str]]]]) -> dict[str, str]:
    """Return the class of each coloured run of an excerpt, by its text."""
    return {text: css for line in lines for css, text in line[3]}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_the_numbers_are_those_of_the_file_when_it_starts_with_blank_lines(tmp_path: Path) -> None:
    source = "\n\n\nimport os\n" + _code_marker(SWRS_1)
    lines = _lines(_excerpts(tmp_path, source)[0])
    file_lines = source.split("\n")
    assert [number for number, *_ in lines] == [4, 5, 6, 7]
    assert all(text == file_lines[number - 1] for number, _, text, _ in lines)
    assert [number for number, marked, *_ in lines if marked] == [5]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_marker_on_the_first_line_starts_the_excerpt_which_stops_six_lines_after(
    tmp_path: Path,
) -> None:
    source = f"# {IMPLEMENTS} {SWRS_1}\n" + "".join(f"v{n} = {n}\n" for n in range(2, 20))
    lines = _lines(_excerpts(tmp_path, source)[0])
    assert [number for number, *_ in lines] == [1, 2, 3, 4, 5, 6, 7]
    assert [marked for _, marked, *_ in lines] == [True] + [False] * 6


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_each_excerpt_marks_one_line_the_marker_with_one_line_before(tmp_path: Path) -> None:
    source = "a = 1\nb = 2\n\n" + _code_marker(SWRS_1) + "c = 3\n" * 8
    code, test = _excerpts(tmp_path, source)
    lines = _lines(code)
    assert [number for number, *_ in lines] == list(range(3, 11))
    assert [(number, text) for number, marked, text, _ in lines if marked] == [
        (4, f"# {IMPLEMENTS} {SWRS_1}")
    ]
    assert [(number, marked) for number, marked, *_ in _lines(test)][0] == (1, True)
    assert sum(marked for _, marked, *_ in _lines(test)) == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_line_inside_a_long_string_keeps_the_colour_of_the_string(tmp_path: Path) -> None:
    source = 'TEXT = """\nfirst\nif True return 1 """\n' + _code_marker(SWRS_1)
    number, _, text, runs = _lines(_excerpts(tmp_path, source)[0])[0]
    assert (number, text) == (3, 'if True return 1 """')
    assert {css for css, _ in runs} == {"req-string"}
    assert "".join(part for _, part in runs) == text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="python",
    file="src/example.py",
    source=f"# {IMPLEMENTS} {SWRS_1}\n@cached\ndef write():\n    return 'a', 42\n",
    expected={
        f"# {IMPLEMENTS} {SWRS_1}": "req-comment",
        "@cached": "req-name",
        "def": "req-keyword",
        "write": "req-name",
        "return": "req-keyword",
        "'": "req-string",
        "a": "req-string",
        "42": "req-number",
    },
)
@Parametrization.case(
    name="rust",
    file="src/example.rs",
    source=f"// {IMPLEMENTS} {SWRS_1}\nfn write() -> u8 {{\n    42\n}}\n",
    expected={
        f"// {IMPLEMENTS} {SWRS_1}": "req-comment",
        "fn": "req-keyword",
        "write": "req-name",
        "42": "req-number",
    },
)
def test_the_language_of_the_file_name_colours_the_code(
    tmp_path: Path, file: str, source: str, expected: dict[str, str]
) -> None:
    found = _classes_of(_lines(_excerpts(tmp_path, source, file)[0]))
    assert found.items() >= expected.items()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_language_that_is_not_known_is_shown_plain_numbered_and_marked(tmp_path: Path) -> None:
    source = f"// {IMPLEMENTS} {SWRS_1}\nreturn 'a' 42\n"
    excerpt = _excerpts(tmp_path, source, "src/example.zzunknown")[0]
    lines = _lines(excerpt)
    assert [(number, marked, runs) for number, marked, _, runs in lines] == [
        (1, True, []),
        (2, False, []),
    ]
    assert [text for _, _, text, _ in lines] == source.removesuffix("\n").split("\n")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
@Parametrization.autodetect_parameters()
@Parametrization.case(name="known", file="src/example.js")
@Parametrization.case(name="unknown", file="src/example.zzunknown")
def test_the_source_is_escaped_and_carries_no_style_or_script_of_its_own(
    tmp_path: Path, file: str
) -> None:
    hostile = '</code></pre><script>alert(1)</script><img src=x style="a" onerror=b> &amp;'
    source = f"// {IMPLEMENTS} {SWRS_1}\n{hostile}\n"
    excerpt = _excerpts(tmp_path, source, file)[0]
    assert set(re.findall(r"<(/?\w+)", excerpt)) == {"span", "/span"}
    assert set(re.findall(r"<span ([a-z-]+)=", excerpt)) == {"class"}
    assert _lines(excerpt)[1][2] == hostile


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_the_text_of_an_excerpt_is_the_source_alone_so_a_copy_has_no_numbers(
    tmp_path: Path,
) -> None:
    source = f"# {IMPLEMENTS} {SWRS_1}\ndef write():\n\n    return 1\n"
    excerpt = _excerpts(tmp_path, source)[0]
    assert html.unescape(re.sub(r"<[^>]+>", "", excerpt)) == source


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_marker_in_a_file_that_cannot_be_read_keeps_the_sentence(tmp_path: Path) -> None:
    root = make_project(tmp_path / "p")
    _behaviour(tmp_path / "p", SWRS_1, code=False)
    source = tmp_path / "p" / "src" / "example.py"
    source.parent.mkdir(exist_ok=True)
    source.write_bytes(f"# {IMPLEMENTS} {SWRS_1}\n# \xff\n".encode("latin-1"))
    _report(root, "--html-site", tmp_path / "site")
    page = _home(tmp_path / "site")
    assert "<code>src/example.py</code>" in page
    assert "The marker could not be read from this file when the report was built." in page
