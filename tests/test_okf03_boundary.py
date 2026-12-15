"""Tests of the bundle boundary: a link that leaves the bundle is refused with exit 2."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema import api
from okf_schema._internal import utils as utils_module
from okf_schema.cli import cli

REFUSAL = "Concept path is outside the bundle"
CONCEPT = (
    "---\ntype: concept\ntitle: {t}\ndescription: D\n"
    "generated: {{at: '2026-01-01T00:00:00Z', by: bot/1}}\n---\n\n# {t}\n"
)


def _make_link(link: Path, target: Path) -> None:
    """Create a directory link (symlink, or junction on Windows); skip when impossible."""
    try:
        link.symlink_to(target, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if sys.platform == "win32":
        done = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],  # noqa: S607
            capture_output=True,
            check=False,
        )
        if done.returncode == 0:
            return
    pytest.skip("directory links cannot be created on this host")


def _bundle_with_link(tmp_path: Path, where: str = "") -> tuple[Path, Path]:
    """Return a bundle whose directory ``<where>/leak`` links to a folder outside it."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text(CONCEPT.format(t="Secret"), encoding="utf-8")
    bundle = tmp_path / "bundle"
    (bundle / where).mkdir(parents=True)
    (bundle / "index.md").write_text('---\nokf_version: "0.3"\n---\n\n# Bundle\n', encoding="utf-8")
    (bundle / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    _make_link(bundle / where / "leak", outside)
    return bundle, outside


def _snapshot(root: Path) -> dict[str, bytes]:
    """Return every real file under *root*, links to directories not followed."""
    files: dict[str, bytes] = {}
    for current, _dirs, names in os.walk(root, followlinks=False):
        for name in names:
            path = Path(current) / name
            files[path.relative_to(root).as_posix()] = path.read_bytes()
    return files


COMMANDS = {
    "validate": ["validate", "--path", "{b}"],
    "validate-strict": ["validate", "--path", "{b}", "--strict"],
    "list": ["list", "--path", "{b}"],
    "index": ["index", "--path", "{b}"],
    "backlinks": ["backlinks", "--path", "{b}", "a.md"],
    "lint": ["lint", "--path", "{b}"],
    "lint-check": ["lint", "--path", "{b}", "--check"],
    "lint-diff": ["lint", "--path", "{b}", "--diff"],
    "stats": ["stats", "--path", "{b}"],
    "kb-update": ["kb", "update", "{b}"],
    "kb-update-check": ["kb", "update", "{b}", "--check"],
    "kb-update-diff": ["kb", "update", "{b}", "--diff"],
    "kb-validate": ["kb", "validate", "{b}"],
    "kb-search": ["kb", "search", "secret", "{b}"],
    "kb-get": ["kb", "get", "a", "{b}"],
    "kb-read": ["kb", "read", "concept", "{b}"],
    "kb-query": ["kb", "query", "type:concept", "{b}"],
}


def _commands(func):
    for name, args in reversed(COMMANDS.items()):
        func = Parametrization.case(name=name, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@_commands
def test_boundary_every_walking_command_refuses_and_changes_nothing(
    tmp_path: Path, args: list[str]
) -> None:
    """Exit 2, the exact refusal, no traceback, nothing written, the target never listed."""
    bundle, outside = _bundle_with_link(tmp_path)
    before = _snapshot(bundle)
    outside_before = _snapshot(outside)
    result = CliRunner().invoke(cli, [a.replace("{b}", str(bundle)) for a in args])
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output
    assert "leak" in result.output
    assert f"(bundle: {bundle}" in result.output
    assert "Copy the content into the bundle, or remove the link." in result.output
    assert "Traceback" not in result.output
    assert _snapshot(bundle) == before
    assert _snapshot(outside) == outside_before


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_the_refusal_is_the_same_for_a_link_in_the_schema_folder(tmp_path: Path) -> None:
    """A link under ``_schema/`` is refused like any other."""
    bundle, _ = _bundle_with_link(tmp_path, where="_schema")
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 2
    assert f"{REFUSAL}:" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_the_api_raises_a_file_not_found_error(tmp_path: Path) -> None:
    """The refusal is a FileNotFoundError subclass naming the path and the bundle."""
    bundle, _ = _bundle_with_link(tmp_path)
    with pytest.raises(utils_module.BundleBoundaryError) as caught:
        api.list_bundle(bundle)
    assert isinstance(caught.value, FileNotFoundError)
    assert str(caught.value).startswith(f"{REFUSAL}: ")


def test_boundary_the_target_is_never_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scan decides on paths: no file behind the link is read."""
    bundle, outside = _bundle_with_link(tmp_path)
    opened: list[Path] = []
    real = Path.read_text

    def spy(self: Path, *args: object, **kwargs: object) -> str:
        opened.append(self)
        return real(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", spy)
    with pytest.raises(utils_module.BundleBoundaryError):
        api.validate_bundle(bundle)
    assert [p for p in opened if outside.name in p.parts] == []


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_a_link_to_a_folder_inside_the_bundle_works(tmp_path: Path) -> None:
    """A link whose target stays in the bundle is not refused."""
    bundle = tmp_path / "bundle"
    (bundle / "real").mkdir(parents=True)
    (bundle / "index.md").write_text('---\nokf_version: "0.3"\n---\n\n# B\n', encoding="utf-8")
    (bundle / "real" / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    _make_link(bundle / "alias", bundle / "real")
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 0, result.output


def test_boundary_commands_that_take_one_file_are_not_changed(tmp_path: Path) -> None:
    """show, trust and validate-md read one named file: no whole-bundle scan."""
    bundle, _ = _bundle_with_link(tmp_path)
    runner = CliRunner()
    assert runner.invoke(cli, ["show", "--path", str(bundle), "a"]).exit_code == 0
    assert runner.invoke(cli, ["trust", "--path", str(bundle), "a"]).exit_code == 0
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    one = runner.invoke(
        cli, ["validate-md", "--input", str(bundle / "a.md"), "--schemas-dir", str(schemas)]
    )
    assert one.exit_code == 0, one.output


# ---------------------------------------------------------------------------
# The five kinds of link, and the cases around them
# ---------------------------------------------------------------------------


def _make_file_link(link: Path, target: Path) -> None:
    """Create a symbolic link to a file; skip when the host cannot."""
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("file links cannot be created on this host")


def _linked_md_file(bundle: Path, outside: Path) -> str:
    _make_file_link(bundle / "leak.md", outside / "secret.md")
    return "leak.md"


def _linked_other_file(bundle: Path, outside: Path) -> str:
    (outside / "data.txt").write_text("data\n", encoding="utf-8")
    _make_file_link(bundle / "data.txt", outside / "data.txt")
    return "data.txt"


def _linked_dir_with_markdown(bundle: Path, outside: Path) -> str:
    _make_link(bundle / "leak", outside)
    return "leak"


def _linked_dir_without_markdown(bundle: Path, outside: Path) -> str:
    plain = outside / "plain"
    plain.mkdir()
    (plain / "data.txt").write_text("data\n", encoding="utf-8")
    _make_link(bundle / "leak", plain)
    return "leak"


def _linked_schema_dir(bundle: Path, outside: Path) -> str:
    schemas = outside / "schemas"
    schemas.mkdir()
    (schemas / "Concept.schema.yaml").write_text("type: object\n", encoding="utf-8")
    _make_link(bundle / "_schema", schemas)
    return "_schema"


def _linked_schema_file(bundle: Path, outside: Path) -> str:
    (bundle / "_schema").mkdir()
    (outside / "Concept.schema.yaml").write_text("type: object\n", encoding="utf-8")
    _make_file_link(bundle / "_schema" / "Concept.schema.yaml", outside / "Concept.schema.yaml")
    return "_schema/Concept.schema.yaml"


LINK_KINDS = {
    "markdown-file": _linked_md_file,
    "other-file": _linked_other_file,
    "dir-with-markdown": _linked_dir_with_markdown,
    "dir-without-markdown": _linked_dir_without_markdown,
    "schema-dir": _linked_schema_dir,
    "schema-file": _linked_schema_file,
}


def _bundle_with_kind(tmp_path: Path, kind: str) -> tuple[Path, Path, str]:
    """Return a bundle, its outside folder and the link of the given kind."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text(CONCEPT.format(t="Secret"), encoding="utf-8")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text('---\nokf_version: "0.3"\n---\n\n# Bundle\n', encoding="utf-8")
    (bundle / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    link = LINK_KINDS[kind](bundle, outside)
    return bundle, outside, link


def _kinds(func):
    for name in reversed(list(LINK_KINDS)):
        func = Parametrization.case(name=name, kind=name)(func)
    return Parametrization.autodetect_parameters()(func)


KIND_COMMANDS = {
    "validate": ["validate", "--path", "{b}"],
    "list": ["list", "--path", "{b}"],
    "index": ["index", "--path", "{b}"],
    "backlinks": ["backlinks", "--path", "{b}", "a.md"],
    "lint": ["lint", "--path", "{b}"],
    "stats": ["stats", "--path", "{b}"],
    "kb-update": ["kb", "update", "{b}"],
    "kb-validate": ["kb", "validate", "{b}"],
}


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@_kinds
@pytest.mark.parametrize("command", sorted(KIND_COMMANDS))
def test_boundary_each_kind_of_link_is_refused_by_each_command(
    tmp_path: Path, kind: str, command: str
) -> None:
    """A file link, a directory link, and a link in ``_schema/`` all give exit 2."""
    bundle, outside, link = _bundle_with_kind(tmp_path, kind)
    before = _snapshot(bundle)
    outside_before = _snapshot(outside)
    args = [a.replace("{b}", str(bundle)) for a in KIND_COMMANDS[command]]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 2, result.output
    assert f"Error: {REFUSAL}: " in result.output
    assert link in result.output
    assert "Traceback" not in result.output
    assert _snapshot(bundle) == before
    assert _snapshot(outside) == outside_before


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@_kinds
def test_boundary_each_kind_of_link_is_refused_by_the_api(tmp_path: Path, kind: str) -> None:
    """The API functions that walk a bundle raise the same FileNotFoundError."""
    bundle, _outside, link = _bundle_with_kind(tmp_path, kind)
    calls = {
        "validate_bundle": lambda: api.validate_bundle(bundle),
        "list_bundle": lambda: api.list_bundle(bundle),
        "graph_bundle": lambda: api.graph_bundle(bundle),
        "search_bundle": lambda: api.search_bundle(bundle, "secret"),
        "format_bundle": lambda: api.format_bundle(bundle),
        "format_bundle_check": lambda: api.format_bundle(bundle, check=True),
        "lint_bundle": lambda: api.lint_bundle(bundle),
        "index_bundle": lambda: api.index_bundle(bundle),
        "backlinks_bundle": lambda: api.backlinks_bundle(bundle, ["a.md"]),
        "stats_bundle": lambda: api.stats_bundle(bundle),
        "update_bundle": lambda: api.update_bundle(bundle),
    }
    for name, call in calls.items():
        with pytest.raises(FileNotFoundError, match=REFUSAL) as caught:
            call()
        assert isinstance(caught.value, utils_module.BundleBoundaryError), name
        assert link in str(caught.value), name
        assert f"(bundle: {bundle}" in str(caught.value), name


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@pytest.mark.parametrize(
    "func_name", ["graph_bundle", "search_bundle", "format_bundle", "list_bundle"]
)
def test_boundary_the_four_named_api_functions_refuse_a_linked_directory(
    tmp_path: Path, func_name: str
) -> None:
    """``graph_bundle``, ``search_bundle``, ``format_bundle`` and ``list_bundle`` refuse."""
    bundle, _ = _bundle_with_link(tmp_path)
    func = getattr(api, func_name)
    args = (bundle, "secret") if func_name == "search_bundle" else (bundle,)
    with pytest.raises(FileNotFoundError, match=REFUSAL):
        func(*args)


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@pytest.mark.parametrize("option", ["--strict", "--check", "--diff"])
def test_boundary_strict_check_and_diff_all_give_2(tmp_path: Path, option: str) -> None:
    """``validate --strict``, ``lint --check`` and ``lint --diff`` give 2, not 1."""
    bundle, _ = _bundle_with_link(tmp_path)
    command = "validate" if option == "--strict" else "lint"
    result = CliRunner().invoke(cli, [command, "--path", str(bundle), option])
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_a_link_under_a_dot_directory_is_not_seen(tmp_path: Path) -> None:
    """Dot names are left out first: a link named ``.venv``, or below one, is not seen."""
    bundle, outside = _bundle_with_link(tmp_path, where=".venv")
    assert (bundle / ".venv" / "leak").exists()
    runner = CliRunner()
    for args in (["validate", "--path"], ["list", "--path"], ["lint", "--path"]):
        result = runner.invoke(cli, [*args, str(bundle)])
        assert result.exit_code == 0, (args, result.output)
    assert (outside / "secret.md").read_text(encoding="utf-8").startswith("---")


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_a_dot_named_link_itself_is_not_seen(tmp_path: Path) -> None:
    """A link whose own name starts with ``.`` is left out."""
    outside = tmp_path / "outside"
    outside.mkdir()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    _make_link(bundle / ".cache", outside)
    result = CliRunner().invoke(cli, ["list", "--path", str(bundle)])
    assert result.exit_code == 0, result.output


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_the_bundle_root_reached_through_a_link_works(tmp_path: Path) -> None:
    """Only links below the root count: the root itself may be a link."""
    real = tmp_path / "real-bundle"
    real.mkdir()
    (real / "index.md").write_text('---\nokf_version: "0.3"\n---\n\n# B\n', encoding="utf-8")
    (real / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    alias = tmp_path / "alias"
    _make_link(alias, real)
    runner = CliRunner()
    for command in ("validate", "list", "stats", "lint"):
        result = runner.invoke(cli, [command, "--path", str(alias)])
        assert result.exit_code == 0, (command, result.output)
    assert api.graph_bundle(alias) == {}


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
def test_boundary_a_link_to_a_file_inside_the_bundle_works(tmp_path: Path) -> None:
    """A file link whose target is inside the bundle is not refused."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text('---\nokf_version: "0.3"\n---\n\n# B\n', encoding="utf-8")
    (bundle / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    _make_file_link(bundle / "alias.md", bundle / "a.md")
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 0, result.output


# @tests_req SwRS-OKFSCHEMA-CORE-010#S4
@pytest.mark.skipif(sys.platform != "win32", reason="junctions exist on Windows only")
def test_boundary_a_windows_junction_counts_as_a_link(tmp_path: Path) -> None:
    """A junction to a folder outside the bundle is refused like a symbolic link."""
    outside = tmp_path / "outside"
    outside.mkdir()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(CONCEPT.format(t="A"), encoding="utf-8")
    done = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(bundle / "leak"), str(outside)],  # noqa: S607
        capture_output=True,
        check=False,
    )
    if done.returncode != 0:
        pytest.skip("junctions cannot be created on this host")
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 2, result.output
    assert "leak" in result.output


# ---------------------------------------------------------------------------
# A bundle that cannot be read for another reason keeps today's exit code
# ---------------------------------------------------------------------------

# Exit codes of the commands of 0.19.0 when the API raises FileNotFoundError.
OTHER_REASON = {
    "validate": ("validate_bundle", ["validate", "--path", "{b}"], 1),
    "lint": ("lint_bundle", ["lint", "--path", "{b}"], 1),
    "list": ("list_bundle", ["list", "--path", "{b}"], 2),
    "index": ("index_bundle", ["index", "--path", "{b}"], 2),
    "stats": ("stats_bundle", ["stats", "--path", "{b}"], 2),
    "backlinks": ("backlinks_bundle", ["backlinks", "--path", "{b}", "a.md"], 2),
}


@pytest.mark.parametrize("command", sorted(OTHER_REASON))
@pytest.mark.parametrize("error", [FileNotFoundError, NotADirectoryError])
def test_boundary_an_unreadable_bundle_keeps_the_exit_code_of_today(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, error: type[OSError]
) -> None:
    """Only the refusal moves to 2: a plain FileNotFoundError keeps its old code."""
    name, args, expected = OTHER_REASON[command]

    def raise_error(*_args: object, **_kwargs: object) -> None:
        raise error("Bundle path cannot be read")

    import okf_schema.cli as cli_module

    monkeypatch.setattr(cli_module, name, raise_error)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    result = CliRunner().invoke(cli, [a.replace("{b}", str(bundle)) for a in args])
    assert result.exit_code == expected, result.output
    assert "Bundle path cannot be read" in result.output


@pytest.mark.parametrize("command", ["validate", "update"])
def test_boundary_a_missing_knowledge_base_still_exits_1(tmp_path: Path, command: str) -> None:
    """The okfkb commands exit 1 for a bundle that does not exist, as before."""
    result = CliRunner().invoke(cli, ["kb", command, str(tmp_path / "missing")])
    assert result.exit_code == 1, result.output
    assert REFUSAL not in result.output
