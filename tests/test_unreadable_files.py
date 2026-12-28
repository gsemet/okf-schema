"""Tests for files that cannot be read: not UTF-8, or a value the parser refuses."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema._internal.yaml import extract_frontmatter, make_yaml
from okf_schema.api import (
    format_bundle,
    index_bundle,
    lint_bundle,
    list_bundle,
    search_bundle,
    show_bundle,
    stats_bundle,
    update_bundle,
    validate_bundle,
)
from okf_schema.cli import cli
from okf_schema.okfkb.cli import kb
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import create_requirement, init_requirements

EXAMPLES = Path(__file__).parents[1] / "examples"

ROOT_INDEX = b'---\nokf_version: "0.3"\n---\n\n# Root\n'
GOOD = b"---\ntype: Concept\ndescription: d\n---\n\n# Good\n\n[bad](bad.md) [other](other.md)\n"
OTHER = b"---\ntype: Concept\ntitle: Other\ndescription: d\n---\n\n# Other\n"

NOT_UTF8 = b"---\ntype: Concept\ntitle: Caf\xe9\n---\n\n# Cafe\n\n[other](other.md)\n"
BAD_DATE = (
    b"---\ntype: Concept\ntitle: Dated\ncreated: 2026-13-45\n---\n\n# D\n\n[other](other.md)\n"
)
BAD_TIME = BAD_DATE.replace(b"2026-13-45", b"2026-01-01T25:00:00")
INVALID_YAML = b"---\ntype: [\n---\n\n# D\n\n[other](other.md)\n"
UTF16 = "---\ntype: Concept\n---\n\n# D\n".encode("utf-16")

NOT_UTF8_WORDS = "is not valid UTF-8 (line 3, byte 0xe9), so nothing in it was read. "
BAD_DATE_WORDS = "has frontmatter that cannot be read: month must be in 1..12. Fix: correct"


def make_bundle(root: Path, bad: bytes) -> Path:
    """Write a bundle of three concepts, the content of ``bad.md`` being *bad*."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "index.md").write_bytes(ROOT_INDEX)
    (root / "good.md").write_bytes(GOOD)
    (root / "other.md").write_bytes(OTHER)
    (root / "bad.md").write_bytes(bad)
    return root


def snapshot(root: Path) -> dict[str, bytes]:
    """Return the bytes of every file below *root*."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def each_of(
    parameter: str, values: Iterable[object], name: Callable[[object], str] = str
) -> Callable:
    """Give the decorated test one ``@Parametrization`` case for each of *values*."""

    def decorate(test: Callable) -> Callable:
        for value in reversed(list(values)):
            test = Parametrization.case(name=name(value), **{parameter: value})(test)
        return Parametrization.autodetect_parameters()(test)

    return decorate


def each_concept_fault(test: Callable) -> Callable:
    """Run the decorated test with each fault of a concept, as *bad*."""
    test = Parametrization.case(name="date", bad=BAD_DATE)(test)
    test = Parametrization.case(name="utf8", bad=NOT_UTF8)(test)
    return Parametrization.autodetect_parameters()(test)


def no_traceback(result: Result) -> bool:
    """Say whether the command ended without an exception of its own."""
    return result.exception is None or isinstance(result.exception, SystemExit)


def e1_lines(result: Result) -> list[str]:
    """Return the ``E1`` lines of the standard error."""
    return [line for line in result.stderr.splitlines() if "[E1]" in line]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
@Parametrization.autodetect_parameters()
@Parametrization.case(name="date", bad=BAD_DATE, words=BAD_DATE_WORDS)
@Parametrization.case(
    name="time",
    bad=BAD_TIME,
    words="has frontmatter that cannot be read: hour must be in 0..23",
)
@Parametrization.case(name="frontmatter_byte", bad=NOT_UTF8, words=NOT_UTF8_WORDS)
@Parametrization.case(
    name="body_byte",
    bad=b"---\ntype: Concept\n---\n\n# D\n\ncaf\xe9\n",
    words="is not valid UTF-8 (line 7, byte 0xe9)",
)
@Parametrization.case(
    name="crlf",
    bad=b"---\r\ntype: Concept\r\n---\r\n\r\ncaf\xe9\r\n",
    words="is not valid UTF-8 (line 5, byte 0xe9)",
)
@Parametrization.case(name="utf16", bad=UTF16, words="is not valid UTF-8 (line 1, byte 0xff)")
def test_validate_names_each_unreadable_file(tmp_path: Path, bad: bytes, words: str) -> None:
    root = make_bundle(tmp_path / "bundle", bad)

    result = CliRunner().invoke(cli, ["validate", "--path", str(root)])

    assert result.exit_code == 1
    assert no_traceback(result)
    (line,) = e1_lines(result)
    assert f"'{root / 'bad.md'}' {words}" in line
    # The other files are still handled: the warning of the valid file is printed.
    assert f"[W1] Missing recommended field 'title' in '{root / 'good.md'}'" in result.stderr
    assert result.stderr.count(str(root / "bad.md")) == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
def test_validate_reports_both_causes_in_one_run(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", NOT_UTF8)
    (root / "dated.md").write_bytes(BAD_DATE)

    result = CliRunner().invoke(cli, ["validate", "--path", str(root)])

    assert result.exit_code == 1
    assert no_traceback(result)
    assert len(e1_lines(result)) == 2
    assert NOT_UTF8_WORDS in result.stderr
    assert BAD_DATE_WORDS in result.stderr
    assert "[W1]" in result.stderr


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
def test_quoted_impossible_date_is_text(tmp_path: Path) -> None:
    quoted = BAD_DATE.replace(b"2026-13-45", b'"2026-13-45"')
    root = make_bundle(tmp_path / "bundle", quoted)

    result = CliRunner().invoke(cli, ["validate", "--path", str(root)])

    assert result.exit_code == 0, result.output
    assert "[E1]" not in result.stderr


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
@Parametrization.autodetect_parameters()
@Parametrization.case(name="root_index", relative="index.md")
@Parametrization.case(name="nested_index", relative="sub/index.md")
@Parametrization.case(name="log", relative="log.md")
def test_reserved_file_that_is_not_utf8(tmp_path: Path, relative: str) -> None:
    root = make_bundle(tmp_path / "bundle", OTHER)
    target = root / relative
    target.parent.mkdir(exist_ok=True)
    (target.parent / "deep.md").write_bytes(OTHER)
    target.write_bytes(b"# Caf\xe9\n")
    before = target.read_bytes()
    runner = CliRunner()

    for group, args, code in (
        (cli, ["validate", "--path", str(root)], 1),
        (cli, ["lint", "--path", str(root)], 0),
        (kb, ["validate", str(root)], 1),
        (kb, ["update", str(root)], 0),
    ):
        result = runner.invoke(group, args)

        assert result.exit_code == code, (args, result.output)
        assert no_traceback(result)
        (line,) = e1_lines(result)
        assert f"'{target}' is not valid UTF-8 (line 1, byte 0xe9)" in line
        assert target.read_bytes() == before


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
def test_validate_md_reads_only_its_inputs(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", OTHER)
    (root / "index.md").write_bytes(b"# Caf\xe9\n")
    schemas = root / "_schema"
    schemas.mkdir()
    runner = CliRunner()

    other = runner.invoke(
        cli,
        [
            "validate-md",
            "--schemas-dir",
            str(schemas),
            "--input",
            str(root / "other.md"),
            "--bundle-root",
            str(root),
        ],
    )
    index = runner.invoke(
        cli,
        ["validate-md", "--schemas-dir", str(schemas), "--input", str(root / "index.md")],
    )

    assert other.exit_code == 0, other.output
    assert "[E1]" not in other.stderr
    assert index.exit_code == 1
    assert no_traceback(index)
    assert len(e1_lines(index)) == 1


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
def test_impossible_date_in_reserved_files_keeps_its_codes(tmp_path: Path) -> None:
    front = b"---\ncreated: 2026-13-45\n---\n\n# T\n"
    root = make_bundle(tmp_path / "bundle", OTHER)
    (root / "sub").mkdir()
    (root / "sub" / "deep.md").write_bytes(OTHER)
    (root / "sub" / "index.md").write_bytes(front)
    (root / "log.md").write_bytes(front)
    runner = CliRunner()

    for args in (["validate", "--path", str(root)], ["lint", "--path", str(root)]):
        result = runner.invoke(cli, args)

        assert no_traceback(result)
        assert "[E1]" not in result.stderr
        assert result.stderr.count("[E3]") == 2, result.stderr

    (root / "index.md").write_bytes(front)
    result = runner.invoke(cli, ["validate", "--path", str(root)])

    assert "[W25]" in result.stderr
    assert "[E1]" not in result.stderr


def _schemas_dir(root: Path) -> str:
    directory = root.parent / "schemas"
    directory.mkdir(exist_ok=True)
    return str(directory)


# Every row of the table of commands: the arguments, and the exit code of the
# same file with invalid YAML, or of the command's own rule.
COMMANDS = {
    "validate": (cli, lambda root: ["validate", "--path", str(root)]),
    "validate-md": (
        cli,
        lambda root: [
            "validate-md",
            "--schemas-dir",
            _schemas_dir(root),
            "--input",
            str(root / "bad.md"),
        ],
    ),
    "lint": (cli, lambda root: ["lint", "--path", str(root)]),
    "lint --check": (cli, lambda root: ["lint", "--path", str(root), "--check"]),
    "lint --diff": (cli, lambda root: ["lint", "--path", str(root), "--diff"]),
    "list": (cli, lambda root: ["list", "--path", str(root)]),
    "index": (cli, lambda root: ["index", "--path", str(root)]),
    "stats": (cli, lambda root: ["stats", "--path", str(root)]),
    "backlinks": (cli, lambda root: ["backlinks", "--path", str(root), "other.md"]),
    "okfkb validate": (kb, lambda root: ["validate", str(root)]),
    "okfkb update": (kb, lambda root: ["update", str(root)]),
    "okfkb update --check": (kb, lambda root: ["update", str(root), "--check"]),
    "okfkb update --diff": (kb, lambda root: ["update", str(root), "--diff"]),
    "okfkb search": (kb, lambda root: ["search", "other", str(root)]),
    "okfkb search json": (kb, lambda root: ["search", "other", str(root), "--format", "json"]),
    "okfkb read": (kb, lambda root: ["read", "concepts", str(root)]),
    "okfkb query": (kb, lambda root: ["query", "type:Concept", str(root)]),
    "okfkb query json": (kb, lambda root: ["query", "type:Concept", str(root), "--format", "json"]),
    "okf-schema kb search": (cli, lambda root: ["kb", "search", "other", str(root)]),
}


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
# @tests_req SwRS-OKFSCHEMA-CORE-005#S6
# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S5
@each_of("command", COMMANDS)
@Parametrization.autodetect_parameters()
@Parametrization.case(name="utf8", bad=NOT_UTF8, words=NOT_UTF8_WORDS)
@Parametrization.case(name="date", bad=BAD_DATE, words=BAD_DATE_WORDS)
def test_each_command_reports_the_file_and_handles_the_others(
    tmp_path: Path, command: str, bad: bytes, words: str
) -> None:
    group, arguments = COMMANDS[command]
    runner = CliRunner()
    invalid = make_bundle(tmp_path / "invalid" / "bundle", INVALID_YAML)
    expected = runner.invoke(group, arguments(invalid)).exit_code
    root = make_bundle(tmp_path / "bundle", bad)

    result = runner.invoke(group, arguments(root))

    assert no_traceback(result), result.exception
    assert result.exit_code == expected
    (line,) = e1_lines(result)
    assert f"'{root / 'bad.md'}' {words}" in line
    assert "[E1]" not in result.stdout
    if "json" in command:
        json.loads(result.stdout)


# @tests_req SwRS-OKFSCHEMA-CORE-005#S6
def test_inspection_results_keep_the_other_files(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", NOT_UTF8)
    runner = CliRunner()

    listed = runner.invoke(cli, ["list", "--path", str(root)])
    stats = runner.invoke(cli, ["stats", "--path", str(root)])
    backlinks = runner.invoke(cli, ["backlinks", "--path", str(root), "other.md"])
    search = runner.invoke(kb, ["search", "other", str(root)])

    assert "bad.md" in listed.stdout and "good.md" in listed.stdout
    assert "3 concepts" in stats.stdout
    assert "good.md" in backlinks.stdout and "bad.md" not in backlinks.stdout
    assert "other.md" in search.stdout


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="okfkb", group=kb)
@Parametrization.case(name="okf_schema_kb", group=cli)
@each_concept_fault
def test_okfkb_get_refuses_an_unreadable_node(tmp_path: Path, bad: bytes, group: object) -> None:
    root = make_bundle(tmp_path / "bundle", bad)
    arguments = ["get", "bad", str(root)]
    if group is cli:
        arguments.insert(0, "kb")

    result = CliRunner().invoke(group, arguments)  # type: ignore[arg-type]

    assert result.exit_code == 1
    assert no_traceback(result)
    assert result.stdout == ""
    assert len(e1_lines(result)) == 1


# @tests_req SwRS-OKFSCHEMA-CORE-005#S6
def test_trust_of_an_unreadable_value_is_unverified(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", BAD_DATE)
    runner = CliRunner()

    dated = runner.invoke(cli, ["trust", "--path", str(root), "bad.md"])
    (root / "bad.md").write_bytes(NOT_UTF8)
    encoded = runner.invoke(cli, ["trust", "--path", str(root), "bad.md"])
    elsewhere = runner.invoke(cli, ["trust", "--path", str(root), "other.md"])

    assert dated.exit_code == 0
    assert dated.stdout == "trust: unverified\n"
    assert len(e1_lines(dated)) == 1
    assert encoded.exit_code == 2
    assert no_traceback(encoded)
    assert encoded.stderr.startswith("Error: ") and encoded.stderr.count("\n") == 1
    assert elsewhere.exit_code == 0 and elsewhere.stderr == ""


# @tests_req SwRS-OKFSCHEMA-CORE-005#S5
def test_show_prints_the_stored_bytes(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", NOT_UTF8)

    result = CliRunner().invoke(cli, ["show", "--path", str(root), "bad.md"])

    assert result.exit_code == 0
    assert result.stdout_bytes == NOT_UTF8
    assert result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
def test_byte_order_mark_keeps_its_behaviour(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "bundle", b"\xef\xbb\xbf" + OTHER)

    result = CliRunner().invoke(cli, ["validate", "--path", str(root)])

    assert no_traceback(result)
    assert "[E1]" not in result.stderr


# @tests_req SwRS-OKFSCHEMA-CORE-003#S6
@each_concept_fault
def test_maintenance_leaves_the_bytes_of_an_unreadable_file(tmp_path: Path, bad: bytes) -> None:
    root = make_bundle(tmp_path / "bundle", bad)
    log = root / "log.md"
    log.write_bytes(b"# Log\n\n## 2026-01-01\n\ncaf\xe9\n")
    runner = CliRunner()

    for flag in ("--check", "--diff"):
        before = snapshot(root)
        result = runner.invoke(cli, ["lint", "--path", str(root), flag])

        assert no_traceback(result)
        assert snapshot(root) == before

    for group, args in (
        (kb, ["update", str(root), "--check"]),
        (kb, ["update", str(root), "--diff"]),
        (cli, ["lint", "--path", str(root)]),
        (cli, ["index", "--path", str(root)]),
        (kb, ["update", str(root)]),
    ):
        result = runner.invoke(group, args)

        assert no_traceback(result)
        assert (root / "bad.md").read_bytes() == bad
        assert log.read_bytes().endswith(b"caf\xe9\n")

    # The others are linted and indexed.
    assert "other.md" in (root / "index.md").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S8
@Parametrization.autodetect_parameters()
@Parametrization.case(name="root_index", relative="index.md")
@Parametrization.case(name="nested_index", relative="sub/index.md")
def test_index_skips_an_index_that_is_not_utf8(tmp_path: Path, relative: str) -> None:
    root = make_bundle(tmp_path / "bundle", OTHER)
    (root / "sub").mkdir()
    (root / "sub" / "deep.md").write_bytes(OTHER)
    target = root / relative
    target.write_bytes(b"# Caf\xe9\n")

    for group, args in ((cli, ["index", "--path", str(root)]), (kb, ["update", str(root)])):
        result = CliRunner().invoke(group, args)

        assert result.exit_code == 0, result.output
        assert no_traceback(result)
        assert "1 skipped" in result.stdout
        assert len(e1_lines(result)) == 1
        assert target.read_bytes() == b"# Caf\xe9\n"


def backlinks_of(path: Path) -> list[str]:
    """Return the ``backlinks`` written in the frontmatter of *path*."""
    frontmatter, _body = extract_frontmatter(path.read_text(encoding="utf-8"))
    assert frontmatter is not None
    return list(make_yaml().load(frontmatter)["backlinks"])


# @tests_req SwRS-OKFSCHEMA-CORE-004#S8
def test_index_keeps_the_entry_and_restores_it_once_readable(tmp_path: Path) -> None:
    text = b"---\ntype: Concept\ntitle: Real title\ndescription: Real text\n---\n\n[o](other.md)\n"
    root = make_bundle(tmp_path / "bundle", text)
    index, other = root / "index.md", root / "other.md"
    runner = CliRunner()
    runner.invoke(cli, ["index", "--path", str(root)])
    runner.invoke(cli, ["lint", "--path", str(root)])
    assert "Real title" in index.read_text(encoding="utf-8")
    assert backlinks_of(other) == ["bad.md", "good.md"]

    (root / "bad.md").write_bytes(text.replace(b"Real text", b"Caf\xe9"))
    runner.invoke(cli, ["index", "--path", str(root)])
    runner.invoke(cli, ["lint", "--path", str(root)])
    broken = index.read_text(encoding="utf-8")

    assert "[bad](bad.md)" in broken.casefold()
    assert "Real text" not in broken
    assert backlinks_of(other) == ["good.md"]

    (root / "bad.md").write_bytes(text)
    runner.invoke(cli, ["index", "--path", str(root)])
    runner.invoke(cli, ["lint", "--path", str(root)])

    assert "Real title" in index.read_text(encoding="utf-8")
    assert "Real text" in index.read_text(encoding="utf-8")
    assert backlinks_of(other) == ["bad.md", "good.md"]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
@each_concept_fault
def test_python_functions_do_not_raise(tmp_path: Path, bad: bytes) -> None:
    root = make_bundle(tmp_path / "bundle", bad)
    (root / "log.md").write_bytes(bad)

    report = validate_bundle(root)
    list_bundle(root)
    search_bundle(root, "other")
    stats_bundle(root)
    index_bundle(root)
    formatted = format_bundle(root, check=True)
    linted = lint_bundle(root, check=True)
    update_bundle(root, check=True)

    assert any(finding.code == "E1" for finding in report.errors)
    assert (root / "bad.md").read_bytes() == bad
    assert formatted is not None and linted is not None
    if bad is NOT_UTF8:
        with pytest.raises(UnicodeDecodeError):
            show_bundle(root, "bad.md")


SHIPPED_BUNDLES = sorted(
    {index.parent for index in EXAMPLES.rglob("index.md")}
    | {tiers for tiers in EXAMPLES.rglob("tiers") if tiers.is_dir()}
    | {EXAMPLES.parent / "requirements" / "tiers"}
)


# @tests_req SwRS-OKFSCHEMA-CORE-001#S11
@each_of("bundle", SHIPPED_BUNDLES, name=lambda path: path.relative_to(EXAMPLES.parent).as_posix())
def test_shipped_bundles_give_no_unreadable_file(bundle: Path) -> None:
    report = validate_bundle(bundle)

    assert not [finding for finding in report.errors if finding.code == "E1"]


# --- schemas and configuration ------------------------------------------------

SCHEMA_FAULTS = {
    "syntax": b"type: [\n",
    "utf8": b"title: Caf\xe9\n",
    "date": b"title: T\nexamples: [2026-13-45]\n",
}
JSON_FAULTS = {"syntax": b"{", "utf8": b'{"title": "Caf\xe9"}'}


CAUSES = {"utf8": "not valid UTF-8 (line 1, byte 0xe9)", "date": "month must be in 1..12"}
DERIVING_BASE = (
    b"type: object\nproperties:\n  derived_from: {type: array}\n  derives_to: {type: array}\n"
)


def _validate_md(root: Path) -> list[str]:
    return [
        "validate-md",
        "--schemas-dir",
        str(root / "_schema"),
        "--input",
        str(root / "other.md"),
    ]


# Every command of the row of ``_schema/*.schema.*``.
SCHEMA_COMMANDS = {
    "validate": (cli, lambda root: ["validate", "--path", str(root)]),
    "validate --strict": (cli, lambda root: ["validate", "--path", str(root), "--strict"]),
    "validate-md": (cli, _validate_md),
    "validate-md --strict": (cli, lambda root: [*_validate_md(root), "--strict"]),
    "lint": (cli, lambda root: ["lint", "--path", str(root)]),
    "lint --check": (cli, lambda root: ["lint", "--path", str(root), "--check"]),
    "lint --diff": (cli, lambda root: ["lint", "--path", str(root), "--diff"]),
    "index": (cli, lambda root: ["index", "--path", str(root)]),
    "okfkb validate": (kb, lambda root: ["validate", str(root)]),
    "okfkb update": (kb, lambda root: ["update", str(root)]),
    "okfkb update --check": (kb, lambda root: ["update", str(root), "--check"]),
    "okfkb update --diff": (kb, lambda root: ["update", str(root), "--diff"]),
}


# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
@each_of("command", SCHEMA_COMMANDS)
@Parametrization.autodetect_parameters()
@Parametrization.case(name="yaml", name_="Concept.schema.yaml", faults=SCHEMA_FAULTS)
@Parametrization.case(name="yml", name_="Concept.schema.yml", faults=SCHEMA_FAULTS)
@Parametrization.case(name="json", name_="Concept.schema.json", faults=JSON_FAULTS)
@Parametrization.case(name="json5", name_="Concept.schema.json5", faults=JSON_FAULTS)
def test_unreadable_schema_is_w17_as_a_syntax_error_is(
    tmp_path: Path, command: str, name_: str, faults: dict[str, bytes]
) -> None:
    group, arguments = SCHEMA_COMMANDS[command]
    results = {}
    for fault, content in faults.items():
        root = make_bundle(tmp_path / fault / "bundle", OTHER)
        (root / "_schema").mkdir()
        (root / "_schema" / "Base.schema.yaml").write_bytes(DERIVING_BASE)
        (root / "_schema" / name_).write_bytes(content)
        results[fault] = CliRunner().invoke(group, arguments(root))

    for fault, result in results.items():
        assert no_traceback(result), result.exception
        assert result.exit_code == results["syntax"].exit_code, (fault, result.output)
        if command == "index":
            assert result.stderr == ""
        else:
            assert f"[W17] schema file '{name_}' cannot be parsed: " in result.stderr
            assert CAUSES.get(fault, "") in result.stderr


# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
@each_of("fault", SCHEMA_FAULTS)
def test_unreadable_base_schema_of_a_knowledge_base(tmp_path: Path, fault: str) -> None:
    root = make_bundle(tmp_path / "bundle", OTHER)
    (root / "good.md").write_bytes(GOOD.replace(b"type:", b"derives_to: [kept.md]\ntype:"))
    (root / "_schema").mkdir()
    (root / "_schema" / "Base.schema.yaml").write_bytes(SCHEMA_FAULTS[fault])
    runner = CliRunner()

    for args, code in ((["validate", str(root)], 1), (["update", str(root)], 0)):
        result = runner.invoke(kb, args)

        assert no_traceback(result), result.exception
        assert "[W17]" in result.stderr
        assert result.exit_code == code, result.output

    assert "derives_to" in (root / "good.md").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="syntax", content=b"type: [\n")
@Parametrization.case(name="utf8", content=b"title: Caf\xe9\n")
@Parametrization.case(name="date", content=b"x: 2026-13-45\n")
def test_unreadable_referenced_file_is_ignored(tmp_path: Path, content: bytes) -> None:
    root = make_bundle(tmp_path / "bundle", OTHER)
    (root / "_schema").mkdir()
    (root / "_schema" / "Concept.schema.yaml").write_text(
        'type: object\nproperties:\n  title:\n    $ref: "shared.yaml"\n', encoding="utf-8"
    )
    (root / "_schema" / "shared.yaml").write_bytes(content)

    result = CliRunner().invoke(cli, ["validate", "--path", str(root)])

    assert no_traceback(result), result.exception


# --- okfreq --------------------------------------------------------------------

REQUIREMENT_FAULTS = {
    "utf8": (b"title: Caf\xe9", "not valid UTF-8 (line "),
    "date": (b"created: 2026-13-45", "month must be in 1..12"),
}


def make_requirements(root: Path) -> tuple[Path, Path]:
    """Create a requirements bundle with one draft requirement."""
    bundle = init_requirements(root / "requirements")
    requirement = create_requirement(
        bundle,
        "StRS",
        "Draft",
        "The tool SHALL work.",
        project="p",
        scope="default",
        origin="native",
    )
    return bundle, requirement


def okfreq_commands(bundle: Path, work: Path) -> dict[str, list[str]]:
    """Return every ``okfreq`` command that loads the requirements."""
    path = str(bundle)
    new = ["--description", "The tool SHALL work.", "--project", "p", "--path", path]
    return {
        "new strs": ["new", "strs", "Another", *new],
        "new swrs": ["new", "swrs", "Another", *new],
        "validate": ["validate", path],
        "validate --json": ["validate", "--json", path],
        "lint": ["lint", path],
        "lint --check": ["lint", "--check", path],
        "lint --diff": ["lint", "--diff", path],
        "index": ["index", path],
        "search": ["search", "Draft", path],
        "trace": ["trace", path],
        "move": ["move", "StRS-default-001", "--scope", "default", "--path", path, "--yes"],
        "purge": ["purge", "--path", path, "--yes"],
        "status": ["status", path],
        "update-coverage": ["update-coverage", path],
        "update-coverage --check": ["update-coverage", "--check", path],
        "graph": ["graph", path],
        "generate-report": [
            "generate-report",
            path,
            "--output-json",
            str(work / "report.json"),
        ],
        "archive": ["archive", "StRS-default-001", "--path", path, "--yes"],
        "retire": ["retire", "StRS-default-001", "--path", path, "--yes"],
        "supersede": ["supersede", "StRS-default-001", "StRS-default-002", "--path", path, "--yes"],
    }


def one_error_line(result: Result) -> str:
    """Return the single ``Error:`` line of *result*, which must have no other."""
    assert result.exit_code == 1, (result.exit_code, result.output, result.exception)
    assert no_traceback(result), result.exception
    (line,) = [line for line in result.stderr.splitlines() if line.startswith("Error:")]
    assert result.stderr.strip() == line
    return line


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
@each_of("command", okfreq_commands(Path("requirements"), Path("work")))
@each_of("fault", REQUIREMENT_FAULTS)
def test_okfreq_refuses_an_unreadable_requirement(tmp_path: Path, command: str, fault: str) -> None:
    bundle, requirement = make_requirements(tmp_path)
    broken, cause = REQUIREMENT_FAULTS[fault]
    requirement.write_bytes(requirement.read_bytes().replace(b"title: Draft", broken))
    before = snapshot(tmp_path)

    result = CliRunner().invoke(okfreq, okfreq_commands(bundle, tmp_path)[command])

    line = one_error_line(result)
    assert str(requirement) in line
    assert cause in line
    assert snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="index", relative="index.md")
@Parametrization.case(name="log", relative="log.md")
@Parametrization.case(name="nested_index", relative="strs/index.md")
@each_of(
    "command", ["validate", "lint", "lint --check", "lint --diff", "status", "generate-report"]
)
def test_okfreq_refuses_a_reserved_file_that_is_not_utf8(
    tmp_path: Path, command: str, relative: str
) -> None:
    bundle, _ = make_requirements(tmp_path)
    target = bundle / "tiers" / relative
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b"# Caf\xe9\n")
    before = snapshot(tmp_path)

    result = CliRunner().invoke(okfreq, okfreq_commands(bundle, tmp_path)[command])

    line = one_error_line(result)
    assert f"E1 {target}" in line or f"E1 {target.resolve()}" in line
    assert snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
def test_okfreq_retire_reads_the_log_first(tmp_path: Path) -> None:
    bundle, requirement = make_requirements(tmp_path)
    (bundle / "tiers" / "log.md").write_bytes(b"# Update Log\n\ncaf\xe9\n")
    before = snapshot(tmp_path)

    result = CliRunner().invoke(okfreq, okfreq_commands(bundle, tmp_path)["retire"])

    assert "log.md" in one_error_line(result)
    assert requirement.is_file()
    assert snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
def test_okfreq_in_file_and_forced_init_refuse(tmp_path: Path) -> None:
    bundle, requirement = make_requirements(tmp_path)
    guideline = bundle / "guidelines" / "requirements.guidelines.md"
    guideline.write_bytes(b"# Caf\xe9\n")
    requirement.write_bytes(b"caf\xe9\n")
    before = snapshot(tmp_path)
    runner = CliRunner()

    shown = runner.invoke(okfreq, ["in-file", str(requirement)])
    forced = runner.invoke(okfreq, ["init", str(bundle), "--force"])

    assert str(requirement) in one_error_line(shown)
    assert str(guideline.name) in one_error_line(forced)
    assert snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="syntax", content=b"tiers: [\n", cause="invalid configuration: ")
@Parametrization.case(
    name="utf8", content=b"title: Caf\xe9\n", cause="not valid UTF-8 (line 1, byte 0xe9)"
)
@Parametrization.case(name="date", content=b"x: 2026-13-45\n", cause="month must be in 1..12")
def test_okfreq_refuses_an_unreadable_configuration(
    tmp_path: Path, content: bytes, cause: str
) -> None:
    bundle, _ = make_requirements(tmp_path)
    source = tmp_path / "import.yml"
    source.write_bytes(content)
    runner = CliRunner()

    for command in ("import", "config-merge"):
        line = one_error_line(runner.invoke(okfreq, [command, str(source), "--path", str(bundle)]))

        assert str(source) in line and cause in line

    (bundle / "config.yml").write_bytes(content)
    before = snapshot(tmp_path)
    line = one_error_line(runner.invoke(okfreq, ["validate", str(bundle)]))

    assert "invalid configuration: " in line and "config.yml" in line and cause in line
    assert snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
@each_of("fault", SCHEMA_FAULTS)
def test_okfreq_unreadable_schema_is_named_with_w17(tmp_path: Path, fault: str) -> None:
    bundle, _ = make_requirements(tmp_path)
    (bundle / "tiers" / "_schema" / "strs.schema.yaml").write_bytes(SCHEMA_FAULTS[fault])

    line = one_error_line(CliRunner().invoke(okfreq, ["validate", str(bundle)]))

    assert "missing requirement schema for type StRS" in line
    assert "W17" in line and "schema file 'strs.schema.yaml' cannot be parsed: " in line


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
@each_of("fault", SCHEMA_FAULTS)
def test_okfreq_unreadable_base_schema_is_refused_in_one_line(tmp_path: Path, fault: str) -> None:
    bundle, _ = make_requirements(tmp_path)
    (bundle / "tiers" / "_schema" / "base.schema.yaml").write_bytes(SCHEMA_FAULTS[fault])

    line = one_error_line(CliRunner().invoke(okfreq, ["validate", str(bundle)]))

    assert "missing requirement schema: " in line and "base.schema.yaml" in line
    assert "(W17 " in line and "schema file 'base.schema.yaml' cannot be parsed: " in line
    if fault in CAUSES:
        assert CAUSES[fault] in line


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
def test_okfreq_absent_base_schema_keeps_its_line(tmp_path: Path) -> None:
    bundle, _ = make_requirements(tmp_path)
    base_schema = bundle / "tiers" / "_schema" / "base.schema.yaml"
    base_schema.unlink()

    line = one_error_line(CliRunner().invoke(okfreq, ["validate", str(bundle)]))

    assert line.endswith(f"missing requirement schema: {base_schema.resolve()}")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S6
def test_okfreq_commands_still_work_after_the_file_is_saved_as_utf8(tmp_path: Path) -> None:
    bundle, requirement = make_requirements(tmp_path)
    text = requirement.read_text(encoding="utf-8").replace("title: Draft", "title: Café")
    requirement.write_bytes(text.encode("cp1252"))
    runner = CliRunner()
    assert runner.invoke(okfreq, ["validate", str(bundle)]).exit_code == 1

    requirement.write_text(text, encoding="utf-8")

    assert runner.invoke(okfreq, ["lint", str(bundle)]).exit_code == 0
