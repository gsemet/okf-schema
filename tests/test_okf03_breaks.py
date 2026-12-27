"""Tests of the four breaks of OKF 0.3 that are warnings: W25, W26, W27 and W28."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema.cli import cli
from okf_schema.okfreq.cli import okfreq

ROOT = Path(__file__).resolve().parent.parent
BREAKS = ("W25", "W26", "W27", "W28")
FINDING = re.compile(r"^\s*(?:ERROR|WARNING|INFO)\s+\[([EWI]\d+)\]", flags=re.MULTILINE)
OKFREQ_FINDING = re.compile(r"^(W\d+|E\d+) ", flags=re.MULTILINE)
ROOT_FM = '---\nokf_version: "0.3"\n---\n'
LINKS = "\n# Contents\n\n- [A](a.md)\n"
CONCEPT = (
    "---\ntype: concept\ntitle: A\ndescription: D\n"
    'generated: {at: "2026-01-01T00:00:00Z", by: "bot/1"}\n---\n\n# A\n'
)
#: Frontmatter that cannot be read: the text, a part of the cause and a part of the fix.
UNREADABLE = {
    "invalid-yaml": (ROOT_FM[:-4] + "bad: [unclosed\n---\n", "line ", "correct the YAML"),
    "duplicate-key": (ROOT_FM[:-4] + 'okf_version: "0.3"\n---\n', "line 3", "correct the YAML"),
    "list": ("---\n- a\n---\n", "a list, not a mapping", "key: value"),
    "text": ("---\njust some text\n---\n", "not a mapping", "key: value"),
    "no-such-date": (ROOT_FM[:-4] + "updated: 2026-13-45\n---\n", "month", "correct the value"),
    "never-closed": (ROOT_FM[:-4] + "\n", "never closed", "add a line '---'"),
    "byte-order-mark": ("\ufeff" + ROOT_FM, "byte order mark", "without"),
}


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="")
    return path


def _bundle(tmp_path: Path, files: dict[str, str]) -> Path:
    """Write a bundle with one concept, a good root index and then *files*."""
    root = tmp_path / "bundle"
    for relative, text in {"index.md": ROOT_FM + LINKS, "a.md": CONCEPT, **files}.items():
        _write(root, relative, text)
    return root


def _run(*args: object) -> Result:
    result = CliRunner().invoke(cli, [str(arg) for arg in args])
    assert "Traceback" not in result.output, result.output
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    return result


def _validate(root: Path, *options: str) -> Result:
    return _run("validate", "--path", root, *options)


def _codes(output: str) -> list[str]:
    return sorted(FINDING.findall(output))


def _lines(output: str, code: str) -> list[str]:
    return [line for line in output.splitlines() if f"[{code}]" in line]


def _cases(cases: dict[str, dict[str, object]]):
    """Parametrize a test with one named case for each item of *cases*."""

    def decorate(func):
        for name, values in reversed(cases.items()):
            func = Parametrization.case(name=name, **values)(func)
        return Parametrization.autodetect_parameters()(func)

    return decorate


# ---------------------------------------------------------------------------
# W25: unreadable frontmatter of the root index.md
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        name: {"text": text, "cause": cause, "fix": fix}
        for name, (text, cause, fix) in UNREADABLE.items()
    }
)
def test_w25_names_the_cause_and_the_fix(tmp_path: Path, text: str, cause: str, fix: str) -> None:
    """Each unreadable root frontmatter is one W25, which only ``--strict`` fails on."""
    root = _bundle(tmp_path, {"index.md": text + LINKS})
    result = _validate(root)
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == ["W25"], result.output
    message = _lines(result.output, "W25")[0]
    assert "index.md' has frontmatter that cannot be read: " in message
    assert cause in message
    assert "are ignored. Fix: " in message and fix in message.split("Fix: ")[1]
    assert _validate(root, "--strict").exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "empty-block": {"text": "---\n---\n"},
        "comments-only": {"text": "---\n# nothing yet\n---\n"},
        "rule-only": {"text": "---\n\nA rule starts this index.\n"},
        "readable": {"text": ROOT_FM},
    }
)
def test_w25_is_silent_for_frontmatter_that_is_read_or_absent(tmp_path: Path, text: str) -> None:
    """An empty block, a block of comments and a leading rule give nothing."""
    root = _bundle(tmp_path, {"index.md": text + LINKS})
    assert _codes(_validate(root).output) == []


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_w25_comes_once_from_validate_md_and_never_with_w24(tmp_path: Path) -> None:
    """``validate-md --bundle-root`` gives W25 once; an unreadable version gives no W24."""
    text = '---\nokf_version: "9.9"\nbad: [unclosed\n---\n'
    root = _bundle(tmp_path, {"index.md": text + LINKS, "b.md": CONCEPT})
    _write(root, "_schema/concept.schema.yaml", "type: object\n")
    result = _run(
        "validate-md",
        *("--input", root / "a.md", "--input", root / "b.md"),
        *("--schemas-dir", root / "_schema", "--bundle-root", root),
    )
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == ["W25"], result.output
    assert _codes(_validate(root).output) == ["W25"]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "validate": {"args": ["validate", "--path"], "prints": True},
        "lint": {"args": ["lint", "--path"], "prints": True},
        "index": {"args": ["index", "--path"], "prints": False},
        "list": {"args": ["list", "--path"], "prints": False},
        "okfkb-validate": {"args": ["kb", "validate"], "prints": True},
        "okfkb-update": {"args": ["kb", "update"], "prints": True},
    }
)
def test_a_date_that_does_not_exist_gives_no_traceback(
    tmp_path: Path, args: list[str], prints: bool
) -> None:
    """``2026-13-45`` in the root index stops no command."""
    root = tmp_path / "kb"
    _run("kb", "init", root)
    _write(root, "index.md", ROOT_FM[:-4] + "updated: 2026-13-45\n---\n\n# knowledge\n")
    result = _run(*args, root)
    assert result.exit_code == 0, result.output
    if prints:
        assert "W25" in _codes(result.output), result.output


# ---------------------------------------------------------------------------
# W26: a frontmatter line that is not exactly ---
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "closing-four-dashes": {
            "text": CONCEPT.replace("\n---\n", "\n----\n"),
            "number": 6,
            "quoted": "----",
            "side": "closes",
        },
        "closing-trailing-space": {
            "text": CONCEPT.replace("\n---\n", "\n--- \n"),
            "number": 6,
            "quoted": "--- ",
            "side": "closes",
        },
        "opening-trailing-space": {
            "text": "--- " + CONCEPT[3:],
            "number": 1,
            "quoted": "--- ",
            "side": "opens",
        },
        "long-line": {
            "text": CONCEPT.replace("\n---\n", "\n---" + "x" * 60 + "\n"),
            "number": 6,
            "quoted": "---" + "x" * 34 + "...",
            "side": "closes",
        },
    }
)
def test_w26_names_the_line_that_is_not_exactly_three_dashes(
    tmp_path: Path, text: str, number: int, quoted: str, side: str
) -> None:
    """The line number, the line as written and the fix are in the message."""
    root = _bundle(tmp_path, {"a.md": text})
    result = _validate(root)
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == ["W26"], result.output
    message = _lines(result.output, "W26")[0]
    assert f"a.md' line {number} is '{quoted}' and {side} the frontmatter." in message
    assert "Fix: write '---' alone on that line." in message
    assert ("Everything below it is read as the body" in message) == (side == "closes")
    assert _validate(root, "--strict").exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_w26_comes_with_w19_and_from_validate_md(tmp_path: Path) -> None:
    """A ``type`` below a ``----`` line is not read, and W26 says why."""
    text = "---\ntitle: N\n----\ntype: concept\n---\n\n# N\n"
    root = _bundle(tmp_path, {"n.md": text})
    assert _codes(_validate(root).output) == ["W19", "W26"]
    _write(root, "_schema/concept.schema.yaml", "type: object\n")
    result = _run("validate-md", "--input", root / "n.md", "--schemas-dir", root / "_schema")
    assert _codes(result.output) == ["W19", "W26"], result.output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_w26_on_the_root_index_and_not_on_a_nested_one_or_crlf(tmp_path: Path) -> None:
    """The root index gets W26; a nested index keeps E3 alone; CRLF ``---`` is exact."""
    root = _bundle(
        tmp_path,
        {
            "index.md": ROOT_FM[:-4] + "----\n" + LINKS,
            "a.md": CONCEPT.replace("\n", "\r\n"),
        },
    )
    result = _validate(root)
    assert _codes(result.output) == ["W26"], result.output
    assert "index.md' line 3 is '----' and closes" in result.output

    _write(root, "index.md", ROOT_FM + LINKS + "- [S](sub/b.md)\n")
    _write(root, "sub/b.md", CONCEPT)
    _write(root, "sub/index.md", "---\ntitle: x\n----\n\n# Contents\n\n- [B](b.md)\n")
    assert _codes(_validate(root).output) == ["E3"]


# ---------------------------------------------------------------------------
# W27: an index.md with no section of links
# ---------------------------------------------------------------------------

NO_SECTION = {
    "empty": "",
    "prose": "Some words about the folder.\n",
    "list-without-heading": "- [A](a.md)\n",
    "heading-without-link": "# Contents\n\nNothing yet.\n",
    "link-in-code": "# Contents\n\n```\n[A](a.md)\n```\n",
    "link-in-code-span": "# Contents\n\nWrite `[A](a.md)`.\n",
    "link-in-comment": "# Contents\n\n<!-- [A](a.md) -->\n",
    "heading-in-comment": "<!--\n# Contents\n-->\n- [A](a.md)\n",
    "image-only": "# Contents\n\n![A](a.png)\n",
    "rule-is-no-heading": "- item\n---\n- [A](a.md)\n",
}
SECTION = {
    "inline": "# Contents\n\n- [A](a.md)\n",
    "deep-heading": "###### Contents\n- [A](a.md)\n",
    "setext-equals": "Contents\n===\n\n- [A](a.md)\n",
    "setext-dashes": "Contents\n---\n\n- [A](a.md)\n",
    "reference": "# Contents\n\n- [A][ref]\n\n[ref]: a.md\n",
    "autolink": "# Contents\n\n<https://example.com/a>\n",
    "html": '# Contents\n\n<a href="a.md">A</a>\n',
}


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases({name: {"body": body} for name, body in NO_SECTION.items()})
def test_w27_on_an_index_without_a_section_of_links(tmp_path: Path, body: str) -> None:
    """The warning comes at the root and in a folder below it."""
    root = _bundle(
        tmp_path, {"index.md": ROOT_FM + "\n" + body, "sub/b.md": CONCEPT, "sub/index.md": body}
    )
    result = _validate(root)
    assert result.exit_code == 0, result.output
    messages = _lines(result.output, "W27")
    assert len(messages) == 2, result.output
    assert all("has no section of links" in m and "Fix: write a heading" in m for m in messages)
    assert _validate(root, "--strict").exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases({name: {"body": body} for name, body in SECTION.items()})
def test_w27_is_silent_when_a_link_stands_below_a_heading(tmp_path: Path, body: str) -> None:
    """Every form of heading and of link counts."""
    root = _bundle(tmp_path, {"index.md": ROOT_FM + "\n" + body})
    assert "W27" not in _codes(_validate(root).output)


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_w27_is_silent_for_a_folder_with_nothing_to_list(tmp_path: Path) -> None:
    """A folder with no concept at any depth needs no section of links."""
    root = tmp_path / "bundle"
    _write(root, "index.md", ROOT_FM)
    _write(root, "notes/index.md", "# Notes\n")
    _write(root, "notes/deep/index.md", "")
    _write(root, "notes/deep/annex.md", "# Annex\n")
    assert _codes(_validate(root).output) == ["W19"]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_w27_ends_once_a_heading_stands_above_the_list_that_index_writes(tmp_path: Path) -> None:
    """``index`` adds no heading to a text, so the heading is added by hand."""
    root = _bundle(tmp_path, {"index.md": ROOT_FM + "\nSome words.\n"})
    _run("index", "--path", root)
    assert "W27" in _codes(_validate(root).output)
    text = (root / "index.md").read_text(encoding="utf-8")
    _write(root, "index.md", text.replace("Some words.\n", "Some words.\n\n# Contents\n"))
    assert "W27" not in _codes(_validate(root).output)


# ---------------------------------------------------------------------------
# W28: a log.md with entries and no date heading
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "prose": {"text": "We changed things.\n", "codes": ["W28"]},
        "month-name": {"text": "# July 6\n\n- entry\n", "codes": ["W28"]},
        "month-name-deep": {"text": "### July 6\n\n- entry\n", "codes": ["W28"]},
        "date-in-comment": {"text": "<!-- ## 2026-07-06 -->\n- entry\n", "codes": ["W28"]},
        "empty": {"text": "", "codes": []},
        "title-only": {"text": "# Update Log\n", "codes": []},
        "deep-date": {"text": "### 2026-07-06\n\n- entry\n", "codes": []},
        "indented-date": {"text": "   # 2026-07-06\n\n- entry\n", "codes": []},
        "underlined-date": {"text": "2026-07-06\n---\n\n- entry\n", "codes": []},
        "bad-date-heading": {"text": "## July 6\n\n- entry\n", "codes": ["W5"]},
    }
)
def test_w28_on_a_log_with_entries_and_no_date_heading(
    tmp_path: Path, text: str, codes: list[str]
) -> None:
    """W28 comes for entries that no date heading groups, and never beside W5."""
    root = _bundle(tmp_path, {"log.md": text})
    result = _validate(root)
    assert _codes(result.output) == codes, result.output
    if codes == ["W28"]:
        message = _lines(result.output, "W28")[0]
        assert "log.md' has entries and no date heading." in message
        assert "Fix: put each entry under a heading '## YYYY-MM-DD'." in message
        assert _validate(root, "--strict").exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "level-1": {"heading": "# July 6"},
        "level-3": {"heading": "### July 6"},
        "underlined": {"heading": "July 6\n---"},
        "indented": {"heading": "  ## July 6"},
    }
)
def test_another_date_form_beside_a_date_heading_passes_strict(
    tmp_path: Path, heading: str
) -> None:
    """A known limit: in a log with a date heading, other date forms are not checked."""
    log = f"# Update Log\n\n## 2026-07-07\n\n- new\n\n{heading}\n\n- old\n"
    root = _bundle(tmp_path, {"log.md": log})
    result = _validate(root, "--strict")
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == [], result.output


# ---------------------------------------------------------------------------
# The commands
# ---------------------------------------------------------------------------

#: One case of each of the four codes, in files that ``lint`` has nothing to change in.
ONLY_BREAKS = {
    "index.md": "---\n- a\n---\n" + LINKS,
    "a.md": CONCEPT.replace("\n---\n", "\n----\n"),
    "sub/b.md": CONCEPT,
    "sub/index.md": "Only prose.\n",
    "log.md": "We changed things.\n",
}


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        "validate": {"args": ["validate", "--path", "{b}"], "code": 0},
        "validate-strict": {"args": ["validate", "--strict", "--path", "{b}"], "code": 1},
        "lint": {"args": ["lint", "--path", "{b}"], "code": 0},
        "lint-diff": {"args": ["lint", "--diff", "--path", "{b}"], "code": 0},
        "lint-check": {"args": ["lint", "--check", "--path", "{b}"], "code": 0},
    }
)
def test_the_exit_code_of_a_command_with_only_the_new_codes(
    tmp_path: Path, args: list[str], code: int
) -> None:
    """Only ``--strict`` fails on the four codes, and every command prints them."""
    root = _bundle(tmp_path, ONLY_BREAKS)
    _run("lint", "--path", root)
    result = _run(*[arg.replace("{b}", str(root)) for arg in args])
    assert result.exit_code == code, result.output
    assert sorted(set(_codes(result.output))) == list(BREAKS), result.output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_validate_md_fails_on_the_new_codes_only_with_strict(tmp_path: Path) -> None:
    """``validate-md`` keeps its last line."""
    root = _bundle(tmp_path, ONLY_BREAKS)
    _write(root, "_schema/concept.schema.yaml", "type: object\n")
    args = ["validate-md", "--input", root / "a.md", "--schemas-dir", root / "_schema"]
    args += ["--bundle-root", root]
    result = _run(*args)
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == ["W25", "W26"]
    assert "Validation passed: 2 warning(s)." in result.output
    assert _run(*args, "--strict").exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_lint_prints_the_text_of_validate_and_rewrites_nothing_for_them(tmp_path: Path) -> None:
    """The unreadable frontmatter, the prose and the ``----`` line stay as they were."""
    root = _bundle(tmp_path, ONLY_BREAKS)
    names = ("index.md", "sub/index.md", "log.md")
    before = {name: (root / name).read_bytes() for name in names}
    linted = _run("lint", "--path", root).output
    validated = _validate(root).output
    for code in BREAKS:
        assert _lines(linted, code) == _lines(validated, code) != [], linted
    assert {name: (root / name).read_bytes() for name in names} == before
    assert "\n----\n\n# A\n" in (root / "a.md").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_the_last_line_of_validate_does_not_say_conformant(tmp_path: Path) -> None:
    """The line changes with a new code only, and ``--strict`` keeps its own."""
    root = _bundle(tmp_path, {"log.md": "Prose.\n"})
    last = _validate(root).output.strip().splitlines()[-1]
    assert last == "No errors, but the bundle does not follow OKF 0.3 (1 warning(s))."
    assert "does not follow" not in _validate(root, "--strict").output
    _write(root, "log.md", "")
    _write(root, "annex.md", "# Annex\n")
    assert "Bundle is conformant (1 warning(s))." in _validate(root).output


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S4
@_cases({"okfkb": {"args": ["kb", "validate"]}})
def test_okfkb_validate_prints_the_new_codes_and_does_not_fail(
    tmp_path: Path, args: list[str]
) -> None:
    """Like W19, the four codes do not fail; any other warning does, and is counted alone."""
    root = tmp_path / "kb"
    _run("kb", "init", root)
    clean = _run(*args, root)
    assert clean.exit_code == 0 and "do not fail" not in clean.output, clean.output

    _write(root, "annex.md", "# Annex\n")
    annex_only = _run(*args, root)
    assert annex_only.exit_code == 0, annex_only.output
    assert (
        "Bundle is conformant (0 errors, 0 failing warnings, 1 not-a-concept notice(s))."
        in annex_only.output
    ), annex_only.output

    _write(root, "log.md", "Prose.\n")
    _write(root, "index.md", "---\n- a\n---\n\n# knowledge\n")
    result = _run(*args, root)
    assert result.exit_code == 0, result.output
    assert _codes(result.output) == ["W19", "W25", "W28"], result.output
    assert (
        "Validation passed (0 errors, 0 failing warnings, 3 warning(s) that do not fail)."
        in result.output
    )
    updated = _run("kb", "update", root)
    assert updated.exit_code == 0, updated.output
    assert {"W25", "W28"} <= set(_codes(updated.output)), updated.output

    _write(
        root,
        "concepts/broken.md",
        CONCEPT.replace("type: concept", "type: Concept") + "\n[gone](missing.md)\n",
    )
    failed = _run(*args, root)
    assert failed.exit_code == 1, failed.output
    failing = [code for code in _codes(failed.output) if code not in {"W19", *BREAKS}]
    assert failing and f"{len(failing)} warning(s)" in failed.output, failed.output


def _okfreq(*args: object) -> Result:
    result = CliRunner().invoke(okfreq, [str(arg) for arg in args])
    assert result.exit_code == 0, f"{result.output}{result.exception!r}"
    return result


def _requirements(tmp_path: Path) -> Path:
    """Make a new requirements bundle with one stakeholder requirement."""
    root = tmp_path / "requirements"
    _okfreq("init", root)
    _okfreq(
        *("new", "strs", "A first need"),
        *("--description", "The user SHALL see it.", "--user-need", "See it."),
        *("--project", "demo", "--path", root),
    )
    return root


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S2
def test_okfreq_reports_w25_w26_and_w28_and_leaves_w27_out(tmp_path: Path) -> None:
    """A new requirement gives no W27; the three others are printed and fail nothing."""
    root = _requirements(tmp_path)
    assert "W27" in _codes(_validate(root / "tiers").output)
    for args in (["validate"], ["lint", "--check"], ["lint"]):
        output = CliRunner().invoke(okfreq, [*args, str(root)]).output
        assert "W27" not in output, output
    assert "W27" not in _codes(_validate(root / "tiers").output)

    index = root / "tiers" / "index.md"
    text = index.read_text(encoding="utf-8")
    _write(root, "tiers/index.md", text.replace("\n---\n", "\n----\n", 1))
    _write(root, "tiers/log.md", "Prose.\n")
    for args in (["validate"], ["lint", "--check"], ["lint"]):
        found = set(OKFREQ_FINDING.findall(_okfreq(*args, root).output))
        assert found == {"W26", "W28"}, found

    _write(root, "tiers/index.md", "---\nokf_version: 2026-13-45\n---\n\n# Requirements\n")
    for args in (["validate"], ["lint", "--check"], ["lint"]):
        result = CliRunner().invoke(okfreq, [*args, str(root)])
        assert "Traceback" not in result.output, result.output
        found = set(OKFREQ_FINDING.findall(result.output))
        assert found == {"W25", "W28"}, f"{result.output}{result.exception!r}"


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@pytest.mark.usefixtures("tmp_path")
def test_a_bundle_made_by_init_gets_none_of_the_four_codes(tmp_path: Path) -> None:
    """``okf-schema init``, ``okfkb init`` and ``okfreq init`` start clean."""
    _run("init", tmp_path / "plain")
    _run("kb", "init", tmp_path / "kb")
    _okfreq("init", tmp_path / "requirements")
    results = [
        _validate(tmp_path / "plain" / "bundle"),
        _validate(tmp_path / "kb"),
        _validate(tmp_path / "requirements" / "tiers"),
        _run("kb", "validate", tmp_path / "kb"),
    ]
    for result in results:
        assert not set(_codes(result.output)) & set(BREAKS), result.output
    assert not set(OKFREQ_FINDING.findall(_okfreq("validate", tmp_path / "requirements").output))


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
@_cases(
    {
        name: {"bundle": name}
        for name in (
            "requirements/tiers",
            "examples/ai-llm-knowledge-base",
            "examples/okfkb-hw-knowledge-base",
            "examples/okfreq-examples/requirements/tiers",
        )
    }
)
def test_a_shipped_bundle_gets_none_of_the_four_codes(bundle: str) -> None:
    """The bundles and examples of this repository stay clean."""
    result = _validate(ROOT / bundle)
    assert result.exit_code == 0, result.output
    assert not set(_codes(result.output)) & set(BREAKS), result.output
