"""Tests of the OKF 0.3 rules: version policy, code table, paths, trust, dates and values."""

from __future__ import annotations

import datetime
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema import api
from okf_schema import validator as validator_module
from okf_schema._internal import utils as utils_module
from okf_schema.api import (
    backlinks_bundle,
    graph_bundle,
    index_bundle,
    lint_bundle,
    list_bundle,
    search_bundle,
    show_bundle,
    stats_bundle,
    validate_bundle,
    validate_markdown_files,
)
from okf_schema.cli import cli
from okf_schema.okfkb.cli import kb
from okf_schema.validator import (
    _derive_trust_tier,
    _is_stale,
    _parse_stale_after,
    bundle_version,
)

GENERATED = 'generated: {at: "2026-01-01T00:00:00Z", by: "bot/1"}\n'

VERSION_CASES = [
    ("no_version", None),
    ("v0_1", "0.1"),
    ("v0_2", "0.2"),
    ("v0_3", "0.3"),
    ("v0_4", "0.4"),
    ("v1_0", "1.0"),
    ("banana", "banana"),
]
OLDER = {None, "0.1", "0.2"}
UNKNOWN = {"0.4", "1.0", "banana"}


def _versions(func: Callable[..., Any]) -> Callable[..., Any]:
    """Run the test once for each of the seven declared versions."""
    for name, version in reversed(VERSION_CASES):
        func = Parametrization.case(name=name, version=version)(func)
    return Parametrization.autodetect_parameters()(func)


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _concept(extra: str = "", *, generated: str = GENERATED, title: str = "T") -> str:
    return (
        f"---\ntype: concept\ntitle: {title}\ndescription: D\n{generated}{extra}---\n\n# {title}\n"
    )


def _index(version: str | None) -> str:
    if version is None:
        return "# Bundle\n"
    return f'---\nokf_version: "{version}"\n---\n\n# Bundle\n'


def _bundle(tmp_path: Path, version: str | None, files: dict[str, str]) -> Path:
    root = tmp_path / "bundle"
    entries = [f"- [{name}]({name})\n" for name, text in files.items() if "\ntype: " in text]
    _write(root, "index.md", _index(version) + ("\n" + "".join(entries) if entries else ""))
    for relative, text in files.items():
        _write(root, relative, text)
    return root


def _codes(report: Any) -> list[str]:
    return [finding.code for finding in [*report.errors, *report.warnings, *report.infos]]


def _messages(report: Any, code: str) -> list[str]:
    return [f.message for f in [*report.errors, *report.warnings] if f.code == code]


# ---------------------------------------------------------------------------
# Version policy (1.1)
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S5
@_versions
def test_version_source_resource_from_the_bundle_root(tmp_path: Path, version: str | None) -> None:
    """A sources resource found from the bundle root is silent in older bundles, W13 otherwise."""
    root = _bundle(
        tmp_path,
        version,
        {
            "docs/paper.pdf": "x",
            "notes/n.md": _concept("sources:\n  - {id: p, resource: docs/paper.pdf}\n"),
        },
    )
    messages = _messages(validate_bundle(root), "W13")
    if version in OLDER:
        assert messages == []
    else:
        assert len(messages) == 1
        assert "/docs/paper.pdf" in messages[0]
        assert "bundle root" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S5
@_versions
def test_version_other_path_fields_are_checked_from_0_3(
    tmp_path: Path, version: str | None
) -> None:
    """The other path fields are not checked in older bundles."""
    root = _bundle(tmp_path, version, {"n.md": _concept("resource: missing/file.csv\n")})
    messages = _messages(validate_bundle(root), "W13")
    assert (messages == []) is (version in OLDER)


# @tests_req SwRS-OKFSCHEMA-CORE-001#S5
@_versions
def test_version_w22_generated_without_by(tmp_path: Path, version: str | None) -> None:
    """W22 exists in 0.3 bundles only."""
    generated = 'generated: {at: "2026-01-01T00:00:00Z"}\n'
    root = _bundle(tmp_path, version, {"n.md": _concept(generated=generated)})
    assert (_messages(validate_bundle(root), "W22") == []) is (version in OLDER)


# @tests_req SwRS-OKFSCHEMA-CORE-001#S5
@_versions
def test_version_unreadable_verified_at(tmp_path: Path, version: str | None) -> None:
    """An unreadable verified.at is W21 in 0.3 bundles only; a missing one always is."""
    unreadable = _concept('verified: [{by: "human:ann", at: "yesterday"}]\n')
    missing = _concept('verified: [{by: "human:ann"}]\n', title="M")
    root = _bundle(tmp_path, version, {"u.md": unreadable, "m.md": missing})
    report = validate_bundle(root)
    by_file = {f.path.name for f in report.warnings if f.code == "W21" and f.path}
    assert by_file == ({"m.md"} if version in OLDER else {"m.md", "u.md"})


# @tests_req SwRS-OKFSCHEMA-CORE-001#S5
@_versions
def test_version_w24_once_for_an_unknown_version(tmp_path: Path, version: str | None) -> None:
    """W24 is reported once, on the root index.md, for an unknown version only."""
    root = _bundle(tmp_path, version, {"a.md": _concept(), "b.md": _concept(title="B")})
    report = validate_bundle(root)
    w24 = [f for f in report.warnings if f.code == "W24"]
    if version not in UNKNOWN:
        assert w24 == []
        return
    assert len(w24) == 1
    assert w24[0].path == root / "index.md"
    message = w24[0].message
    assert f"'{version}'" in message
    assert '"0.1", "0.2", "0.3"' in message
    assert "OKF 0.3 rules were applied" in message
    assert 'okf_version: "0.3"' in message
    assert report.errors == []


@pytest.mark.parametrize("value", ["0.3", "0.2"])
def test_version_unquoted_number_reads_like_the_quoted_value(tmp_path: Path, value: str) -> None:
    """``okf_version: 0.3`` is the version 0.3: no W24."""
    root = tmp_path / "bundle"
    _write(root, "index.md", f"---\nokf_version: {value}\n---\n\n# Bundle\n")
    assert bundle_version(root) == value
    assert "W24" not in _codes(validate_bundle(root))


def test_version_unknown_gives_only_a_warning_to_validate_and_fails_strict(tmp_path: Path) -> None:
    """W24 alone: validate exits 0, validate --strict exits 1."""
    root = _bundle(tmp_path, "0.4", {"a.md": _concept()})
    runner = CliRunner()
    plain = runner.invoke(cli, ["validate", "--path", str(root)])
    strict = runner.invoke(cli, ["validate", "--path", str(root), "--strict"])
    assert plain.exit_code == 0, plain.output
    assert "W24" in plain.output
    assert strict.exit_code == 1


def test_version_validate_md_reads_the_version_of_the_bundle_root(tmp_path: Path) -> None:
    """validate-md reads the version from --bundle-root, W24 once; with none, older rules."""
    root = _bundle(tmp_path, "0.4", {})
    a = _write(root, "a.md", _concept(generated='generated: {at: "2026-01-01T00:00:00Z"}\n'))
    b = _write(root, "b.md", _concept(generated='generated: {at: "2026-01-01T00:00:00Z"}\n'))
    with_root = validate_markdown_files([a, b], bundle_root=root)
    assert _codes(with_root).count("W24") == 1
    assert _codes(with_root).count("W22") == 2
    without = validate_markdown_files([a, b])
    assert "W24" not in _codes(without)
    assert "W22" not in _codes(without)


# ---------------------------------------------------------------------------
# Code table (1.2), through validate and validate-md
# ---------------------------------------------------------------------------


def _validate_one(via: str, tmp_path: Path, text: str) -> Any:
    """Validate one document through ``validate`` (bundle) or ``validate-md`` (file)."""
    root = _bundle(tmp_path, "0.3", {})
    path = _write(root, "doc.md", text)
    if via == "validate":
        return validate_bundle(root)
    return validate_markdown_files([path], bundle_root=root)


def _doc_codes(report: Any) -> list[str]:
    return sorted(
        {f.code for f in [*report.errors, *report.warnings] if f.path and f.path.name == "doc.md"}
    )


# @tests_req SwRS-OKFSCHEMA-CORE-001#S8
@Parametrization.autodetect_parameters()
@Parametrization.case(name="validate", via="validate")
@Parametrization.case(name="validate_md", via="validate-md")
@Parametrization.case(name="validate_md_no_root", via="validate-md-alone")
def test_codes_one_rule_set_for_both_commands(tmp_path: Path, via: str) -> None:
    """Both commands give the same codes for the same document."""
    documents = {
        "no frontmatter": ("# Title\n", ["W19"]),
        "no type": ("---\ntitle: T\n---\n", ["W19"]),
        "empty type": ('---\ntype: ""\ntitle: T\n---\n', ["W19"]),
        "null type": ("---\ntype:\ntitle: T\n---\n", ["W19"]),
        "unparseable": ("---\ntitle: : bad:\n---\n", ["E1"]),
        "not a mapping": ("---\n- a\n- b\n---\n", ["E1"]),
        "nested list": (_concept("tags: [[a, b], c]\n"), []),
        "missing resource": (_concept("sources: [{id: s, title: X}]\n"), ["W20"]),
        "null resource": (_concept("sources: [{id: s, resource: }]\n"), ["W20"]),
        "empty resource": (_concept('sources: [{id: s, resource: ""}]\n'), ["W20"]),
        "duplicate id": (
            _concept(
                "sources: [{id: s, resource: 'https://a.example'}, {id: s, resource: 'https://b.example'}]\n"
            ),
            ["E8"],
        ),
        "verified no by": (_concept('verified: [{at: "2026-02-01"}]\n'), ["W21"]),
        "verified no at": (_concept('verified: [{by: "human:a"}]\n'), ["W21"]),
        "verified null at": (_concept('verified: [{by: "human:a", at: }]\n'), ["W21"]),
        "generated no at": (_concept(generated="generated: {by: bot/1}\n"), ["W3"]),
        "generated empty list": (_concept(generated="generated: []\n"), ["W3"]),
        "generated no by": (_concept(generated='generated: {at: "2026-01-01"}\n'), ["W22"]),
        "generated bad at": (_concept(generated="generated: {at: nope, by: bot/1}\n"), ["W22"]),
    }
    for name, (text, expected) in documents.items():
        case = tmp_path / name.replace(" ", "_")
        case.mkdir()
        if via == "validate-md-alone":
            path = _write(case, "doc.md", text)
            report = validate_markdown_files([path])
            got = sorted({f.code for f in [*report.errors, *report.warnings]})
            # no bundle: the older rules apply, so the 0.3-only warning W22 is not given
            assert got == [c for c in expected if c != "W22"], name
        else:
            got = _doc_codes(_validate_one(via, case, text))
            assert got == expected, name


# @tests_req SwRS-OKFSCHEMA-CORE-001#S8
def test_codes_retired_codes_are_never_reported(tmp_path: Path) -> None:
    """E2, E5, E6, E7 and E9 do not exist any more."""
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "a.md": "---\ntitle: T\n---\n",
            "b.md": _concept("tags: [[a], b]\n"),
            "sub/log.md": "## 2026-01-01\n\n- x\n",
            "sub/index.md": "# sub\n\n- [B](../b.md)\n",
            "c.md": _concept(generated="generated: {by: bot/1}\n", title="C"),
            "d.md": _concept("verified: [{method: x}]\n", title="D"),
        },
    )
    report = validate_bundle(root)
    assert report.errors == []
    assert not {"E2", "E5", "E6", "E7", "E9"} & set(_codes(report))


# @tests_req SwRS-OKFSCHEMA-CORE-001#S8
def test_codes_w3_for_a_concept_with_neither_generated_at_nor_timestamp(tmp_path: Path) -> None:
    """W3 is unchanged in every bundle; W22 never reports a missing at."""
    for version in (None, "0.2", "0.3"):
        case = tmp_path / str(version)
        case.mkdir()
        root = _bundle(case, version, {"n.md": _concept(generated="generated: {by: bot/1}\n")})
        codes = _codes(validate_bundle(root))
        assert codes.count("W3") == 1
        assert "W22" not in codes


# ---------------------------------------------------------------------------
# Files that are not concepts (1.3)
# ---------------------------------------------------------------------------


def _annex_bundle(tmp_path: Path) -> Path:
    return _bundle(
        tmp_path,
        "0.3",
        {
            "real.md": _concept("links: []\n") + "\nSee [the annex](notes/README.md).\n",
            "notes/README.md": "# README\n\nSee [gone](missing.md). tags: [[a]]\n",
            "annex/AGENTS.md": "---\ntitle: Agents\n---\n\n# Agents\n",
        },
    )


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_not_a_concept_gets_w19_and_no_other_check(tmp_path: Path) -> None:
    """The annex gets exactly W19, which says which part is missing; a link to it is valid."""
    root = _annex_bundle(tmp_path)
    report = validate_bundle(root)
    per_file = {f.path.name: f.code for f in report.warnings if f.path and f.code != "W24"}
    assert per_file["README.md"] == "W19"
    assert per_file["AGENTS.md"] == "W19"
    assert report.errors == []
    assert [f.path.name for f in report.warnings if f.code == "W19"] == ["AGENTS.md", "README.md"]
    messages = {f.path.name: f.message for f in report.warnings if f.code == "W19"}
    assert "no YAML frontmatter" in messages["README.md"]
    assert "no 'type' field" in messages["AGENTS.md"]
    assert "left out of the bundle's relations" in messages["README.md"]
    assert "'type'" in messages["README.md"]
    assert "W2" not in _codes(report)  # neither the annex's own broken link nor the link to it
    assert "W4" not in _codes(report)  # directories with only annexes need no index.md


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_not_a_concept_is_left_out_of_every_relation(tmp_path: Path) -> None:
    """list, search, graph, backlinks, indexes and the stats concept counts leave it out."""
    root = _annex_bundle(tmp_path)
    assert [c.path for c in list_bundle(root)] == ["real.md"]
    assert search_bundle(root, "README") == []
    graph = graph_bundle(root)
    assert "notes/README.md" not in graph
    assert all("README" not in target for targets in graph.values() for target in targets)
    assert backlinks_bundle(root, ["notes/README.md"]) == []
    stats = stats_bundle(root)
    assert stats.total_concepts == 1
    assert stats.files_without_frontmatter == 1
    index_bundle(root)
    index = (root / "index.md").read_text(encoding="utf-8")
    assert "README" not in index
    assert "AGENTS" not in index
    assert not (root / "notes" / "index.md").exists()
    assert not (root / "annex" / "index.md").exists()


# @tests_req SwRS-OKFSCHEMA-CORE-004#S5
def test_indexes_list_the_concepts_only_and_a_second_run_changes_nothing(tmp_path: Path) -> None:
    """index and update leave files that are not concepts out, and are stable."""
    root = _annex_bundle(tmp_path)
    update = CliRunner().invoke(kb, ["update", str(root)])
    assert update.exit_code == 0, update.output
    index = (root / "index.md").read_text(encoding="utf-8")
    assert "real.md" in index
    assert "README" not in index and "AGENTS" not in index
    before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.md")}
    again = CliRunner().invoke(kb, ["update", str(root)])
    assert again.exit_code == 0, again.output
    after = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*.md")}
    assert after == before


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_not_a_concept_is_never_written_by_lint(tmp_path: Path) -> None:
    """lint writes no links in the annex, and does not list it in a concept's links."""
    root = _annex_bundle(tmp_path)
    annex = root / "notes" / "README.md"
    agents = root / "annex" / "AGENTS.md"
    before = (annex.read_bytes(), agents.read_bytes())
    lint_bundle(root)
    assert (annex.read_bytes(), agents.read_bytes()) == before
    text = (root / "real.md").read_text(encoding="utf-8")
    assert "README" not in text.split("---")[1]


def test_not_a_concept_is_still_shown(tmp_path: Path) -> None:
    """show prints a file that is not a concept."""
    root = _annex_bundle(tmp_path)
    detail = show_bundle(root, "notes/README")
    assert "# README" in detail.body


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_not_a_concept_strict_commands(tmp_path: Path) -> None:
    """okfkb validate prints W19 and passes; okf-schema validate --strict fails on it."""
    root = _annex_bundle(tmp_path)
    runner = CliRunner()
    kb_result = runner.invoke(kb, ["validate", str(root)])
    assert kb_result.exit_code == 0, kb_result.output
    assert "W19" in kb_result.output
    cli_kb = runner.invoke(cli, ["kb", "validate", str(root)])
    assert cli_kb.exit_code == 0, cli_kb.output
    strict = runner.invoke(cli, ["validate", "--path", str(root), "--strict"])
    assert strict.exit_code == 1
    assert "W19" in strict.output
    assert runner.invoke(cli, ["validate", "--path", str(root)]).exit_code == 0


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_okfkb_validate_failure_counts_only_the_failing_warnings(tmp_path: Path) -> None:
    """Another warning still fails okfkb validate, and the message counts it alone."""
    root = _annex_bundle(tmp_path)
    _write(root, "other.md", "---\ntype: concept\ntitle: O\ndescription: D\n---\n\n# O\n")
    result = CliRunner().invoke(kb, ["validate", str(root)])
    assert result.exit_code == 1
    assert "Validation failed: 0 error(s), 1 warning(s) (strict mode)." in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S6
def test_okfkb_validate_success_line_is_unchanged_without_w19(tmp_path: Path) -> None:
    """With no W19 the success line keeps its old text; with one it counts the notice."""
    root = _bundle(tmp_path, "0.3", {"real.md": _concept()})
    clean = CliRunner().invoke(kb, ["validate", str(root)])
    assert clean.exit_code == 0, clean.output
    assert "Bundle is conformant (0 errors, 0 warnings)." in clean.output
    annexed = _annex_bundle(tmp_path / "other")
    notice = CliRunner().invoke(kb, ["validate", str(annexed)])
    assert notice.exit_code == 0, notice.output
    assert "0 errors, 0 failing warnings, 2 not-a-concept notice(s)" in notice.output


# ---------------------------------------------------------------------------
# Contents and dot names (1.3)
# ---------------------------------------------------------------------------


def test_contents_dot_names_below_the_root_are_skipped(tmp_path: Path) -> None:
    """Files and directories whose name starts with a dot are not part of the bundle."""
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "real.md": _concept(),
            ".hidden/concept.md": _concept(title="H"),
            ".draft.md": _concept(title="D"),
            "sub/.cache/c.md": "no frontmatter",
        },
    )
    found = [p.relative_to(root).as_posix() for p in utils_module.collect_markdown_files(root)]
    assert found == ["index.md", "real.md"]
    assert "W19" not in _codes(validate_bundle(root))
    assert [c.path for c in list_bundle(root)] == ["real.md"]


def test_contents_a_bundle_inside_a_dot_folder_works(tmp_path: Path) -> None:
    """The dot test applies below the bundle root: a bundle kept in a dot folder still works."""
    root = tmp_path / ".config" / "bundle"
    _write(root, "index.md", _index("0.3"))
    _write(root, "a.md", _concept())
    assert [c.path for c in list_bundle(root)] == ["a.md"]
    assert validate_bundle(root).errors == []


def test_contents_non_markdown_files_are_ignored(tmp_path: Path) -> None:
    """A non-Markdown attachment is not a document."""
    root = _bundle(tmp_path, "0.3", {"a.md": _concept(), "data.csv": "a,b\n", "x.txt": "text"})
    assert validate_bundle(root).errors == []


# ---------------------------------------------------------------------------
# Path fields (1.4)
# ---------------------------------------------------------------------------


def _w13(tmp_path: Path, files: dict[str, str], extra: str, name: str = "sub/n.md") -> list[str]:
    root = _bundle(tmp_path, "0.3", {**files, name: _concept(extra)})
    return _messages(validate_bundle(root), "W13")


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_leading_slash_is_from_the_bundle_root(tmp_path: Path) -> None:
    """``/docs/a.csv`` is found from the bundle root; ``docs/a.csv`` from the file directory."""
    files = {"docs/a.csv": "x"}
    assert _w13(tmp_path / "a", files, "resource: /docs/a.csv\n") == []
    messages = _w13(tmp_path / "b", files, "resource: docs/a.csv\n")
    assert len(messages) == 1
    assert "'/docs/a.csv'" in messages[0]
    assert "from the bundle root" in messages[0]
    assert "resource" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_relative_to_the_file_directory(tmp_path: Path) -> None:
    """A path without ``/`` at the start is relative to the directory of the file."""
    assert _w13(tmp_path, {"sub/a.csv": "x"}, "computation: a.csv\n") == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_missing_file_is_w13_with_field_value_and_directory(tmp_path: Path) -> None:
    """The message names the field, the value and the directory it was looked for from."""
    messages = _w13(tmp_path, {}, "computation: nope/calc.py\n")
    assert len(messages) == 1
    assert "computation" in messages[0]
    assert "'nope/calc.py'" in messages[0]
    assert "sub" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
@Parametrization.autodetect_parameters()
@Parametrization.case(name="percent_encoded", value="my%20file.csv", present="my file.csv")
@Parametrization.case(name="fragment", value="a.csv#row-3", present="a.csv")
@Parametrization.case(name="dot_segments", value="../up/a.csv", present="up/a.csv")
def test_paths_percent_decoded_and_fragment_ignored(
    tmp_path: Path, value: str, present: str
) -> None:
    """Percent-encoding is decoded and a fragment is ignored before the lookup."""
    files = {present if "/" in present else f"sub/{present}": "x"}
    assert _w13(tmp_path, files, f"resource: '{value}'\n") == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
@Parametrization.autodetect_parameters()
@Parametrization.case(name="https", value="https://example.com/a.csv")
@Parametrization.case(name="mailto", value="mailto:someone@example.com")
@Parametrization.case(name="s3", value="s3://bucket/key.csv")
def test_paths_a_url_is_never_checked(tmp_path: Path, value: str) -> None:
    """A value that starts with a URI scheme is a URL: not looked for."""
    assert _w13(tmp_path, {}, f"resource: '{value}'\n") == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_scope_descriptor_of_a_source_is_not_reported(tmp_path: Path) -> None:
    """A sources resource with no ``/`` and no ``.`` is a scope descriptor, not a path."""
    extra = "sources: [{id: s, resource: the-whole-kitchen}, {id: t, resource: no/dot}]\n"
    messages = _w13(tmp_path, {}, extra)
    assert len(messages) == 1
    assert "no/dot" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_executor_attester_and_superseded_by_are_checked(tmp_path: Path) -> None:
    """Every W13 field is read: executor.resource, attester.resource, superseded_by."""
    extra = (
        "executor: [{resource: missing/run.py}]\n"
        "attester: {resource: missing/check.py}\n"
        "superseded_by: missing/new.md\n"
    )
    joined = " ".join(_w13(tmp_path, {}, extra))
    assert "executor.resource" in joined
    assert "attester.resource" in joined
    assert "superseded_by" in joined


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_paths_leaving_the_bundle_are_external_and_never_queried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A path that leaves the bundle is not reported, and the file system is not asked."""
    queried: list[Path] = []
    real = utils_module.path_exists

    def spy(path: Path) -> bool:
        queried.append(path)
        return real(path)

    monkeypatch.setattr(validator_module, "path_exists", spy)
    outside = tmp_path / "secret.csv"
    outside.write_text("x", encoding="utf-8")
    messages = _w13(
        tmp_path / "w", {}, "resource: ../../../secret.csv\ncomputation: ../../../../x/y.py\n"
    )
    assert messages == []
    assert queried == []


# ---------------------------------------------------------------------------
# Trust tier (1.5)
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-006#S9
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="human_at_generation",
    frontmatter={
        "generated": {"at": "2026-03-01T00:00:00Z"},
        "verified": [{"by": "human:ann", "at": "2026-03-01T00:00:00Z"}],
    },
    expected="human-reviewed",
)
@Parametrization.case(
    name="human_older_than_generation",
    frontmatter={
        "generated": {"at": "2026-03-01T00:00:00Z"},
        "verified": [{"by": "human:ann", "at": "2026-02-28T23:59:59Z"}],
    },
    expected="unverified",
)
@Parametrization.case(
    name="machine_current_beside_old_human",
    frontmatter={
        "generated": {"at": "2026-03-01T00:00:00Z"},
        "verified": [
            {"by": "human:ann", "at": "2026-01-01T00:00:00Z"},
            {"by": "bot/1", "at": "2026-03-02T00:00:00Z"},
        ],
    },
    expected="machine-confirmed",
)
@Parametrization.case(
    name="no_generated_every_complete_event_counts",
    frontmatter={"verified": [{"by": "human:ann", "at": "2001-01-01"}]},
    expected="human-reviewed",
)
@Parametrization.case(
    name="no_generated_at_every_complete_event_counts",
    frontmatter={
        "generated": {"by": "bot/1"},
        "verified": [{"by": "human:ann", "at": "2001-01-01"}],
    },
    expected="human-reviewed",
)
@Parametrization.case(
    name="unreadable_generated_at_no_event_is_current",
    frontmatter={
        "generated": {"at": "last week"},
        "verified": [{"by": "human:ann", "at": "2030-01-01"}],
    },
    expected="unverified",
)
@Parametrization.case(
    name="event_without_at_is_never_current",
    frontmatter={"verified": [{"by": "human:ann"}]},
    expected="unverified",
)
@Parametrization.case(
    name="event_without_by_is_never_current",
    frontmatter={"verified": [{"at": "2030-01-01"}]},
    expected="unverified",
)
@Parametrization.case(
    name="event_with_unreadable_at_is_never_current",
    frontmatter={"verified": [{"by": "human:ann", "at": "tomorrow"}]},
    expected="unverified",
)
@Parametrization.case(
    name="bare_mapping_is_a_list_of_one",
    frontmatter={"verified": {"by": "human:ann", "at": "2026-05-05T10:00:00+02:00"}},
    expected="human-reviewed",
)
@Parametrization.case(
    name="team_actor_is_machine_confirmed",
    frontmatter={"verified": [{"by": "team:ops", "at": "2026-05-05"}]},
    expected="machine-confirmed",
)
@Parametrization.case(
    name="null_verified",
    frontmatter={"verified": None},
    expected="unverified",
)
@Parametrization.case(
    name="empty_string_verified",
    frontmatter={"verified": ""},
    expected="unverified",
)
@Parametrization.case(
    name="offsets_compare_as_instants",
    frontmatter={
        "generated": {"at": "2026-03-01T00:00:00Z"},
        "verified": [{"by": "human:ann", "at": "2026-03-01T01:00:00+02:00"}],
    },
    expected="unverified",
)
def test_trust_tier_counts_only_current_events(frontmatter: dict, expected: str) -> None:
    """Only a complete verified event not older than generated.at counts."""
    assert _derive_trust_tier(frontmatter) == expected


# @tests_req SwRS-OKFSCHEMA-CORE-006#S6
def test_trust_command_prints_the_current_tier(tmp_path: Path) -> None:
    """okf-schema trust prints the tier of the current events only."""
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "old.md": _concept('verified: [{by: "human:ann", at: "2025-12-31T23:59:59Z"}]\n'),
            "new.md": _concept('verified: [{by: "human:ann", at: "2026-01-01T00:00:00Z"}]\n'),
        },
    )
    runner = CliRunner()
    old = runner.invoke(cli, ["trust", "--path", str(root), "old.md"])
    new = runner.invoke(cli, ["trust", "--path", str(root), "new.md"])
    assert old.output == "trust: unverified\n"
    assert new.output == "trust: human-reviewed\n"


# ---------------------------------------------------------------------------
# Dates and clock (1.6)
# ---------------------------------------------------------------------------


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="utc", value="2026-06-15T00:00:00Z", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="offset", value="2026-06-15T02:00:00+02:00", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="offset_no_colon", value="2026-06-15T02:00:00+0200", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="lowercase_z", value="2026-06-15t00:00:00z", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="fraction", value="2026-06-15T00:00:00.250Z", expected="2026-06-15T00:00:00.250000+00:00"
)
@Parametrization.case(name="date_alone", value="2026-06-15", expected="2026-06-15T00:00:00+00:00")
@Parametrization.case(
    name="far_offset", value="2026-06-15T14:00:00+14:00", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="negative_offset", value="2026-06-14T13:00:00-11:00", expected="2026-06-15T00:00:00+00:00"
)
@Parametrization.case(
    name="native_datetime",
    value=datetime.datetime(2026, 6, 15, 0, 0, tzinfo=datetime.UTC),
    expected="2026-06-15T00:00:00+00:00",
)
@Parametrization.case(
    name="native_date", value=datetime.date(2026, 6, 15), expected="2026-06-15T00:00:00+00:00"
)
def test_dates_readable_forms_are_instants_in_utc(value: Any, expected: str) -> None:
    """A date-time with an offset, or a date alone (start of that day in UTC), is readable."""
    parsed = _parse_stale_after(value)
    assert parsed is not None
    assert parsed.isoformat() == expected


@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_offset", value="2026-06-15T00:00:00")
@Parametrization.case(name="text", value="soon")
@Parametrization.case(name="month_only", value="2026-06")
@Parametrization.case(name="number", value=42)
@Parametrization.case(name="naive_native_datetime", value=datetime.datetime(2026, 6, 15, 0, 0))
def test_dates_unreadable_forms(value: Any) -> None:
    """A date-time with no offset, and anything else, cannot be read."""
    assert _parse_stale_after(value) is None


def _at(monkeypatch: pytest.MonkeyPatch, instant: str) -> None:
    now = datetime.datetime.fromisoformat(instant.replace("Z", "+00:00"))
    monkeypatch.setattr(validator_module, "_utcnow", lambda: now)


# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="one_second_before", now="2026-06-14T23:59:59Z", stale=False)
@Parametrization.case(name="at_the_instant", now="2026-06-15T00:00:00Z", stale=True)
@Parametrization.case(name="after", now="2026-06-15T00:00:01Z", stale=True)
def test_dates_stale_when_now_reaches_stale_after(
    monkeypatch: pytest.MonkeyPatch, now: str, stale: bool
) -> None:
    """A concept is stale from the instant of stale_after, in UTC."""
    _at(monkeypatch, now)
    for value in (
        "2026-06-15",
        "2026-06-15T00:00:00Z",
        "2026-06-15T02:00:00+02:00",
        "2026-06-14T13:00:00-11:00",
        datetime.date(2026, 6, 15),
        datetime.datetime(2026, 6, 15, tzinfo=datetime.UTC),
    ):
        assert _is_stale({"stale_after": value}) is stale, value


def test_dates_the_machine_time_zone_does_not_change_the_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The comparison is in UTC: only the instant counts, whatever offset the date is written in."""
    _at(monkeypatch, "2026-06-15T00:00:00Z")
    results = {
        _is_stale({"stale_after": f"2026-06-15T{h:02d}:00:00{o}"})
        for h, o in ((0, "Z"), (11, "+11:00"), (14, "+14:00"), (13, "+13:00"))
    }
    assert results == {True}


def test_dates_empty_or_null_stale_after_is_none() -> None:
    """null, empty text and an empty list mean no stale_after."""
    for value in (None, "", [], "   "):
        assert _is_stale({"stale_after": value}) is False
        assert not validator_module._has_unparseable_stale_after({"stale_after": value})


# @tests_req SwRS-OKFSCHEMA-CORE-006#S3
def test_dates_unreadable_stale_after_is_shown_as_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """W16, ``[STALE?]``, ``stale: malformed`` and ``stale_malformed``; ``stale`` stays false."""
    _at(monkeypatch, "2030-01-01T00:00:00Z")
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "bad.md": _concept("stale_after: not-a-date\n"),
            "naive.md": _concept('stale_after: "2026-06-15T00:00:00"\n', title="N"),
            "late.md": _concept("stale_after: 2026-01-01\n", title="L"),
            "ok.md": _concept(title="K"),
        },
    )
    report = validate_bundle(root)
    w16 = _messages(report, "W16")
    assert len(w16) == 2
    assert all("not considered fresh" in m for m in w16)
    summaries = {c.path.removesuffix(".md"): c for c in list_bundle(root)}
    assert summaries["bad"].stale_malformed is True and summaries["bad"].stale is False
    assert summaries["naive"].stale_malformed is True
    assert summaries["late"].stale is True and summaries["late"].stale_malformed is False
    assert summaries["ok"].stale is False and summaries["ok"].stale_malformed is False
    detail = show_bundle(root, "bad")
    assert detail.stale_malformed is True and detail.stale is False
    runner = CliRunner()
    listing = runner.invoke(cli, ["list", "--path", str(root)]).output
    assert "[STALE?]" in next(line for line in listing.splitlines() if line.startswith("bad"))
    assert "[STALE]" in next(line for line in listing.splitlines() if line.startswith("late"))
    assert runner.invoke(cli, ["trust", "--path", str(root), "bad"]).output == (
        "trust: unverified\nstale: malformed\n"
    )
    assert runner.invoke(cli, ["trust", "--path", str(root), "late"]).output == (
        "trust: unverified\nstale: true\n"
    )


# ---------------------------------------------------------------------------
# Values (1.6, §11.2)
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S7
def test_values_a_single_item_is_accepted_where_a_list_is_expected(tmp_path: Path) -> None:
    """A bare mapping or text is a list of one for sources, verified and tags."""
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "n.md": _concept(
                "tags: single\nsources: {id: s, resource: 'https://example.com'}\n"
                'verified: {by: "human:ann", at: "2026-02-01"}\n'
            )
        },
    )
    report = validate_bundle(root)
    assert report.errors == []
    assert not {"W20", "W21"} & set(_codes(report))
    assert runner_trust(root, "n.md") == "trust: human-reviewed\n"


def runner_trust(root: Path, name: str) -> str:
    return CliRunner().invoke(cli, ["trust", "--path", str(root), name]).output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S7
def test_values_text_tags_is_one_tag_and_is_counted_by_stats(tmp_path: Path) -> None:
    """A text ``tags`` is a single tag: it is never split at commas."""
    root = _bundle(
        tmp_path,
        "0.3",
        {
            "a.md": _concept("tags: alpha, beta\n"),
            "b.md": _concept("tags: [alpha, beta]\n", title="B"),
        },
    )
    distribution = stats_bundle(root).tags_distribution
    assert distribution == {"alpha, beta": 1, "alpha": 1, "beta": 1}


# @tests_req SwRS-OKFSCHEMA-CORE-001#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="null", empty="")
@Parametrization.case(name="empty_text", empty='""')
@Parametrization.case(name="empty_list", empty="[]")
def test_values_null_empty_text_and_empty_list_are_absent(tmp_path: Path, empty: str) -> None:
    """null, ``""`` and ``[]`` count as an absent value in every rule."""
    extra = (
        f"stale_after: {empty}\nverified: {empty}\nsources: {empty}\n"
        f"resource: {empty}\ncomputation: {empty}\nsuperseded_by: {empty}\n"
    )
    root = _bundle(tmp_path, "0.3", {"n.md": _concept(extra)})
    report = validate_bundle(root)
    assert report.errors == []
    assert _codes(report) == []
    assert runner_trust(root, "n.md") == "trust: unverified\n"


# ---------------------------------------------------------------------------
# Worked example: the finance concepts, with a fixed clock (Appendix A)
# ---------------------------------------------------------------------------

FINANCE_WINDOW = "stale_after: 2026-12-31T00:00:00Z\n"


def _finance(tmp_path: Path) -> Path:
    generated = 'generated: {at: "2026-06-15T00:00:00Z", by: "etl/1"}\n'
    human = 'verified: [{by: "human:claire", at: "2026-06-15T00:00:00Z"}]\n'
    machine = 'verified: [{by: "etl/1", at: "2026-06-16T00:00:00Z"}]\n'
    return _bundle(
        tmp_path,
        "0.3",
        {
            "finance/income-statement.md": _concept(
                human + FINANCE_WINDOW, generated=generated, title="IS"
            ),
            "finance/revenue.md": _concept(
                human + FINANCE_WINDOW, generated=generated, title="Rev"
            ),
            "finance/profit.md": _concept(
                machine + "stale_after: 2026-06-30T00:00:00Z\n", generated=generated, title="Profit"
            ),
        },
    )


# @tests_req SwRS-OKFSCHEMA-CORE-006#S10
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="first_instant", now="2026-06-15T00:00:00Z", fresh={"income-statement", "revenue"}
)
@Parametrization.case(
    name="middle", now="2026-09-01T12:00:00Z", fresh={"income-statement", "revenue"}
)
@Parametrization.case(
    name="one_second_before_end", now="2026-12-30T23:59:59Z", fresh={"income-statement", "revenue"}
)
@Parametrization.case(name="end_instant", now="2026-12-31T00:00:00Z", fresh=set())
@Parametrization.case(
    name="before_start", now="2026-06-14T23:59:59Z", fresh={"income-statement", "revenue"}
)
def test_worked_example_finance_trust_and_staleness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, now: str, fresh: set[str]
) -> None:
    """Income statement and revenue are human-reviewed and fresh until the end; profit is stale."""
    _at(monkeypatch, now)
    root = _finance(tmp_path)
    runner = CliRunner()
    for name in ("income-statement", "revenue"):
        output = runner.invoke(cli, ["trust", "--path", str(root), f"finance/{name}"]).output
        expected = "trust: human-reviewed\n" + ("" if name in fresh else "stale: true\n")
        assert output == expected, (name, now)
    profit = runner.invoke(cli, ["trust", "--path", str(root), "finance/profit"]).output
    profit_stale = now >= "2026-06-30T00:00:00Z"
    assert profit == "trust: machine-confirmed\n" + ("stale: true\n" if profit_stale else "")
    summaries = {c.path.removesuffix(".md"): c.stale for c in list_bundle(root)}
    assert summaries["finance/income-statement"] is (now >= "2026-12-31T00:00:00Z")
    assert summaries["finance/profit"] is profit_stale


# ---------------------------------------------------------------------------
# Initialisation and regeneration (1.10)
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-002#S3
def test_init_writes_okf_version_0_3(tmp_path: Path) -> None:
    """okf-schema init declares 0.3 in the root index.md."""
    target = tmp_path / "new"
    result = CliRunner().invoke(cli, ["init", str(target)])
    assert result.exit_code == 0, result.output
    assert bundle_version(target / "bundle") == "0.3"
    assert 'okf_version: "0.3"' in (target / "bundle" / "index.md").read_text(encoding="utf-8")


def test_index_regeneration_keeps_the_root_frontmatter(tmp_path: Path) -> None:
    """Regenerating indexes keeps the version and the other keys of the root index.md."""
    root = tmp_path / "bundle"
    _write(root, "index.md", '---\nokf_version: "0.2"\ncustom: keep-me\n---\n\n# Old\n')
    _write(root, "a.md", _concept())
    index_bundle(root)
    text = (root / "index.md").read_text(encoding="utf-8")
    assert text.startswith('---\nokf_version: "0.2"\ncustom: keep-me\n---\n')
    assert bundle_version(root) == "0.2"


def test_api_module_exposes_the_boundary_error() -> None:
    """The API raises a FileNotFoundError subclass for a link that leaves the bundle."""
    assert issubclass(utils_module.BundleBoundaryError, FileNotFoundError)
    assert api.validate_bundle is validate_bundle
