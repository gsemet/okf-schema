"""Tests of okfreq at the bundle boundary: a link leaving ``tiers/`` is refused with exit 2.

The link is a Windows junction or a symbolic link to a directory; both are refused before
anything behind them is read.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema._internal.utils import BundleBoundaryError
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    create_requirement,
    graph,
    init_requirements,
    load_requirements,
    marker_scan,
    project_requirements,
    report,
    retire_requirement,
    supersede_requirement,
    tiers_path,
    update_coverage,
    validate_requirements,
    write_json_report,
    write_markdown_report,
)
from okf_schema.okfreq.html_report import build_html_reports
from okf_schema.okfreq.navigation import lint_indexes
from tests.symlink_support import junction_or_skip, symlink_or_skip
from tests.test_okf03_boundary import REFUSAL, _snapshot

COMMON = {"project": "demo", "scope": "default", "origin": "native"}
SUFFIX = "Copy the content into the bundle, or remove the link."
HIDDEN_ID = "SwRS-default-099"
"""ID of the valid requirement that lives behind the link: no output may name it."""


def _symlink(link: Path, target: Path) -> None:
    symlink_or_skip(link, target, target_is_directory=True)


LINK_MAKERS: dict[str, Callable[[Path, Path], None]] = {
    "junction": junction_or_skip,
    "symlink": _symlink,
}


def _requirements(tmp_path: Path) -> Path:
    root = init_requirements(tmp_path)
    # A second scope, so that ``move`` has somewhere to go.
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8").replace("scopes:\n", "scopes:\n  export: {}\n")
    config.write_text(text, encoding="utf-8")
    create_requirement(
        root, "StRS", "Export", "The tool SHALL export.", user_need="Export.", **COMMON
    )
    create_requirement(
        root,
        "SwRS",
        "First",
        "The tool SHALL first.",
        derives_from=["StRS-default-001"],
        lifecycle="proposed",
        **COMMON,
    )
    update_coverage(root)
    return root


def _outside_folder(tmp_path: Path) -> Path:
    """Return a folder outside the bundle that no command may read.

    It holds a note with no frontmatter, a file that is not UTF-8 and a valid requirement.
    """
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "notes.md").write_text("# Notes\n", encoding="utf-8")
    (outside / "binary.md").write_bytes(b"\xff\xfe\x00 not UTF-8")
    (outside / "hidden.md").write_text(
        f"---\ntype: SwRS\nid: {HIDDEN_ID}\n---\n\n# Hidden\n", encoding="utf-8"
    )
    return outside


def _requirements_with_link(tmp_path: Path, kind: str = "symlink") -> tuple[Path, Path]:
    root = _requirements(tmp_path)
    link = tiers_path(root) / "swrs" / "leak"
    LINK_MAKERS[kind](link, _outside_folder(tmp_path))
    return root, link


def _remove_link(link: Path) -> None:
    """Remove a directory link and keep its target."""
    if link.is_symlink():
        link.unlink()
    else:
        link.rmdir()


def _refusal(root: Path, path: str) -> str:
    """Return the message of the refusal of the link *path*, as seen from ``tiers/``."""
    tiers = tiers_path(root.resolve())
    return f"{tiers}: {REFUSAL}: {path} (bundle: {tiers}). {SUFFIX}"


def _spy_reads(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Record every file that is read through :class:`~pathlib.Path`."""
    opened: list[Path] = []
    for name in ("read_text", "read_bytes"):
        real = getattr(Path, name)

        def spy(self: Path, *args: object, _real=real, **kwargs: object) -> object:
            opened.append(self)
            return _real(self, *args, **kwargs)

        monkeypatch.setattr(Path, name, spy)
    return opened


def _invoke(root: Path, args: list[str]):
    return CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])


NEW_REQUIREMENT = ["--description", "The tool SHALL second.", "--project", "demo"]

# The 15 commands that load the requirements, then the same ones with their options.
OKFREQ_COMMANDS = {
    "validate": ["validate", "{r}"],
    "lint": ["lint", "{r}"],
    "index": ["index", "{r}"],
    "search": ["search", "tool", "{r}"],
    "trace": ["trace", "{r}"],
    "status": ["status", "{r}"],
    "graph": ["graph", "{r}"],
    "update-coverage": ["update-coverage", "{r}"],
    "generate-report": ["generate-report", "{r}"],
    "new-strs": ["new", "strs", "Second", *NEW_REQUIREMENT, "--path", "{r}"],
    "new-swrs": [
        "new",
        "swrs",
        "Second",
        *NEW_REQUIREMENT,
        "--derives-from",
        "StRS-default-001",
        "--path",
        "{r}",
    ],
    "archive": ["archive", "SwRS-default-001", "--path", "{r}", "--yes"],
    "retire": ["retire", "SwRS-default-002", "--path", "{r}", "--yes"],
    "supersede": ["supersede", "SwRS-default-001", "SwRS-default-002", "--path", "{r}", "--yes"],
    "move": ["move", "SwRS-default-001", "--scope", "export", "--path", "{r}"],
    "purge": ["purge", "--path", "{r}", "--yes"],
    "validate-json": ["validate", "{r}", "--json"],
    "lint-check": ["lint", "{r}", "--check"],
    "lint-diff": ["lint", "{r}", "--diff"],
    "trace-json": ["trace", "{r}", "--json"],
    "graph-json": ["graph", "{r}", "--json"],
    "update-coverage-check": ["update-coverage", "{r}", "--check"],
    "update-coverage-diff": ["update-coverage", "{r}", "--diff"],
    "generate-report-html": ["generate-report", "{r}", "--html-single", "{r}/../report.html"],
    "generate-report-json": ["generate-report", "{r}", "--output-json", "{r}/../out/report.json"],
}


def _add_draft(root: Path) -> None:
    """Add ``SwRS-default-002``, a draft that ``retire`` and ``supersede`` accept."""
    create_requirement(
        root,
        "SwRS",
        "Draft",
        "The tool SHALL draft.",
        derives_from=["StRS-default-001"],
        **COMMON,
    )


def _commands_and_links(func):
    for name, args in reversed(OKFREQ_COMMANDS.items()):
        for kind in reversed(LINK_MAKERS):
            func = Parametrization.case(name=f"{kind}-{name}", kind=kind, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


def _links(func):
    for kind in reversed(LINK_MAKERS):
        func = Parametrization.case(name=kind, kind=kind)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_commands_and_links
def test_okfreq_a_link_leaving_tiers_is_refused_reading_and_writing_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, args: list[str]
) -> None:
    """Exit 2 and the refusal alone; nothing behind the link is read, nothing is written."""
    root = _requirements(tmp_path)
    _add_draft(root)
    LINK_MAKERS[kind](tiers_path(root) / "swrs" / "leak", _outside_folder(tmp_path))
    before = _snapshot(tmp_path)
    opened = _spy_reads(monkeypatch)
    result = _invoke(root, args)
    assert result.exit_code == 2, result.output
    assert result.stderr == f"Error: {_refusal(root, 'swrs/leak')}\n"
    if "--json" in args and args[0] == "validate":
        assert json.loads(result.stdout) == {
            "errors": [_refusal(root, "swrs/leak")],
            "warnings": [],
            "infos": [],
            "requirements": 0,
        }
    else:
        assert result.stdout == ""
    assert HIDDEN_ID not in result.output
    assert [path for path in opened if "leak" in path.parts or "elsewhere" in path.parts] == []
    assert _snapshot(tmp_path) == before
    assert not (root.parent / "dist").exists()
    assert not (root.parent / "out").exists()


def _commands(func):
    for name, args in reversed(OKFREQ_COMMANDS.items()):
        func = Parametrization.case(name=name, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_commands
def test_okfreq_each_command_of_the_refusal_works_without_the_link(
    tmp_path: Path, args: list[str]
) -> None:
    """The control of the test above: the same command succeeds on the bundle with no link."""
    root = _requirements(tmp_path)
    _add_draft(root)
    update_coverage(root)
    assert _invoke(root, ["lint", "{r}"]).exit_code == 0
    result = _invoke(root, args)
    assert result.exit_code == 0, result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_commands_and_links
def test_okfreq_a_linked_schema_folder_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, args: list[str]
) -> None:
    """``tiers/_schema`` that leads outside is refused in the same way, and never read."""
    root = _requirements(tmp_path)
    _add_draft(root)
    schemas = tmp_path / "elsewhere"
    shutil.move(tiers_path(root) / "_schema", schemas)
    LINK_MAKERS[kind](tiers_path(root) / "_schema", schemas)
    before = _snapshot(tmp_path)
    opened = _spy_reads(monkeypatch)
    result = _invoke(root, args)
    assert result.exit_code == 2, result.output
    assert result.stderr == f"Error: {_refusal(root, '_schema')}\n"
    assert [path for path in opened if "_schema" in path.parts or "elsewhere" in path.parts] == []
    assert _snapshot(tmp_path) == before
    assert not (root.parent / "dist").exists()


def _break_first_swrs(root: Path) -> Path:
    """Remove the ``id`` of the first SwRS, so that the bundle cannot be loaded."""
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    text = swrs.read_text(encoding="utf-8")
    swrs.write_text(text.replace("id: SwRS-default-001\n", ""), encoding="utf-8")
    return swrs


def _invalidate_lifecycle(root: Path) -> None:
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("req_lifecycle: proposed", "req_lifecycle: nope"),
        encoding="utf-8",
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_links
def test_okfreq_the_refusal_is_printed_alone_and_another_error_follows_it(
    tmp_path: Path, kind: str
) -> None:
    """With another error present, only the refusal shows; without the link, the error gives 1."""
    root, link = _requirements_with_link(tmp_path, kind)
    _invalidate_lifecycle(root)
    result = _invoke(root, ["validate", "{r}"])
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output
    assert "nope" not in result.output
    _remove_link(link)
    after = _invoke(root, ["validate", "{r}"])
    assert after.exit_code == 1, after.output
    assert "nope" in after.output
    assert REFUSAL not in after.output


LOAD_ERROR_COMMANDS = {
    "validate": ["validate", "{r}"],
    "validate-json": ["validate", "{r}", "--json"],
    "lint": ["lint", "{r}"],
    "lint-check": ["lint", "{r}", "--check"],
    "lint-diff": ["lint", "{r}", "--diff"],
}


def _load_error_commands(func):
    for name, args in reversed(LOAD_ERROR_COMMANDS.items()):
        for kind in reversed(LINK_MAKERS):
            func = Parametrization.case(name=f"{kind}-{name}", kind=kind, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_load_error_commands
def test_okfreq_a_requirement_that_cannot_be_loaded_does_not_hide_the_refusal(
    tmp_path: Path, kind: str, args: list[str]
) -> None:
    """With both, exit 2 and the refusal; once the link is removed, exit 1 for the load error."""
    root, link = _requirements_with_link(tmp_path, kind)
    _break_first_swrs(root)
    result = _invoke(root, args)
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output
    assert "missing or invalid requirement ID" not in result.output
    _remove_link(link)
    after = _invoke(root, args)
    assert after.exit_code == 1, after.output
    assert "missing or invalid requirement ID" in after.output
    assert REFUSAL not in after.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_links
def test_okfreq_command_line_errors_keep_their_place(tmp_path: Path, kind: str) -> None:
    """A wrong command line is reported as such, link or not."""
    root, _ = _requirements_with_link(tmp_path, kind)
    both = _invoke(root, ["lint", "{r}", "--check", "--diff"])
    assert both.exit_code == 2, both.output
    assert "Use either --check or --diff, not both" in both.output
    assert REFUSAL not in both.output
    for args in (
        ["archive", "SwRS-default-001", "--path", "{r}"],
        ["retire", "SwRS-default-001", "--path", "{r}"],
        ["supersede", "SwRS-default-001", "StRS-default-001", "--path", "{r}"],
    ):
        result = _invoke(root, args)
        assert result.exit_code == 1, result.output
        assert "--yes" in result.output
        assert REFUSAL not in result.output


API_CALLS: dict[str, Callable[[Path], object]] = {
    "load_requirements": load_requirements,
    "validate_requirements": validate_requirements,
    "graph": graph,
    "marker_scan": marker_scan,
    "update_coverage": update_coverage,
    "project_requirements": project_requirements,
    "lint_indexes": lint_indexes,
    "report": report,
    "create_requirement": lambda root: create_requirement(
        root, "StRS", "Second", "The tool SHALL second.", user_need="Second.", **COMMON
    ),
    "retire_requirement": lambda root: retire_requirement(root, "SwRS-default-001"),
    "supersede_requirement": lambda root: supersede_requirement(
        root, "SwRS-default-001", ["StRS-default-001"]
    ),
    "write_json_report": lambda root: write_json_report(root, root / "report.json"),
    "write_markdown_report": lambda root: write_markdown_report(root, root / "report.md"),
    "build_html_reports": lambda root: build_html_reports(root, single=True, site=False),
}


def _api_calls_and_links(func):
    for name, call in reversed(API_CALLS.items()):
        for kind in reversed(LINK_MAKERS):
            func = Parametrization.case(name=f"{kind}-{name}", kind=kind, call=call)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_api_calls_and_links
def test_okfreq_the_api_raises_the_boundary_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, call: Callable[[Path], object]
) -> None:
    """The functions that load requirements raise, having read and written nothing behind."""
    root, _ = _requirements_with_link(tmp_path, kind)
    before = _snapshot(tmp_path)
    opened = _spy_reads(monkeypatch)
    with pytest.raises(BundleBoundaryError, match=REFUSAL) as caught:
        call(root)
    assert caught.value.link == "swrs/leak"
    assert caught.value.bundle == tiers_path(root)
    assert [path for path in opened if "leak" in path.parts or "elsewhere" in path.parts] == []
    assert _snapshot(tmp_path) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_a_requirement_file_that_is_a_link_to_the_outside_is_refused(
    tmp_path: Path,
) -> None:
    """A file link gets the same refusal as a directory link."""
    root = _requirements(tmp_path)
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    moved = elsewhere / swrs.name
    moved.write_bytes(swrs.read_bytes())
    swrs.unlink()
    symlink_or_skip(swrs, moved)
    with pytest.raises(BundleBoundaryError):
        load_requirements(root)
    for command in ("validate", "trace", "index"):
        result = _invoke(root, [command, "{r}"])
        assert result.exit_code == 2, result.output
        assert result.stderr == f"Error: {_refusal(root, f'swrs/{swrs.name}')}\n"


# ---------------------------------------------------------------------------
# A link that stays inside the bundle keeps its behaviour
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_links
def test_okfreq_a_link_to_another_folder_of_tiers_is_not_refused(tmp_path: Path, kind: str) -> None:
    """A junction is walked, so its requirements are seen twice; a symbolic link is not walked."""
    root = _requirements(tmp_path)
    commands = ("validate", "index", "trace")
    without = {command: _invoke(root, [command, "{r}"]) for command in commands}
    LINK_MAKERS[kind](tiers_path(root) / "alias", tiers_path(root) / "swrs")
    for command in commands:
        result = _invoke(root, [command, "{r}"])
        assert REFUSAL not in result.output
        if kind == "junction":
            assert result.exit_code == 1, result.output
            assert result.output == "Error: duplicate requirement ID: SwRS-default-001\n"
        else:
            assert result.exit_code == without[command].exit_code == 0, result.output
            assert result.output == without[command].output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="junction-root", kind="junction", linked="root")
@Parametrization.case(name="junction-tiers", kind="junction", linked="tiers")
@Parametrization.case(name="symlink-root", kind="symlink", linked="root")
@Parametrization.case(name="symlink-tiers", kind="symlink", linked="tiers")
def test_okfreq_a_bundle_reached_through_a_link_works(
    tmp_path: Path, kind: str, linked: str
) -> None:
    """Only a link below ``tiers/`` counts: the bundle root and ``tiers/`` may be links."""
    root = _requirements(tmp_path)
    folder = root if linked == "root" else tiers_path(root)
    moved = tmp_path / "moved"
    folder.rename(moved)
    LINK_MAKERS[kind](folder, moved)
    for command in ("validate", "index"):
        result = _invoke(root, [command, "{r}"])
        assert result.exit_code == 0, result.output
    assert load_requirements(root)


# ---------------------------------------------------------------------------
# A requirement that cannot be loaded, without any link
# ---------------------------------------------------------------------------


def _okfreq_load_commands(func):
    for name, args in reversed(LOAD_ERROR_COMMANDS.items()):
        func = Parametrization.case(name=name, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_okfreq_load_commands
def test_okfreq_a_requirement_that_cannot_be_loaded_gives_1_without_the_link(
    tmp_path: Path, args: list[str]
) -> None:
    """The load error, with no link at all, is exit 1."""
    root = _requirements(tmp_path)
    _break_first_swrs(root)
    result = _invoke(root, args)
    assert result.exit_code == 1, result.output
    assert "missing or invalid requirement ID" in result.output


# ---------------------------------------------------------------------------
# An annex under tiers/ stays an error, for every command that loads tiers/
# ---------------------------------------------------------------------------

ANNEX_COMMANDS = {
    "validate": ["validate", "{r}"],
    "trace": ["trace", "{r}"],
    "update-coverage": ["update-coverage", "{r}"],
}


def _annex_commands(func):
    for name, args in reversed(ANNEX_COMMANDS.items()):
        func = Parametrization.case(name=name, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


def _assert_names_file_and_both_ways_out(output: str, name: str) -> None:
    assert name in output
    assert "Restore the requirement's frontmatter" in output
    assert "move it outside tiers/" in output
    assert "Traceback" not in output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S5
@_annex_commands
def test_okfreq_an_annex_with_no_frontmatter_is_an_error_for_each_command(
    tmp_path: Path, args: list[str]
) -> None:
    """The error names the file and both ways out, for validate, trace and update-coverage."""
    root = _requirements(tmp_path)
    (tiers_path(root) / "swrs" / "NOTES.md").write_text("# Notes\n", encoding="utf-8")
    result = _invoke(root, args)
    assert result.exit_code == 1, result.output
    _assert_names_file_and_both_ways_out(result.output, "NOTES.md")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S5
@_annex_commands
def test_okfreq_a_requirement_whose_frontmatter_is_removed_is_an_error_for_each_command(
    tmp_path: Path, args: list[str]
) -> None:
    """A requirement that loses its frontmatter does not silently drop out of coverage."""
    root = _requirements(tmp_path)
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    text = swrs.read_text(encoding="utf-8")
    swrs.write_text(text.split("---\n", 2)[2], encoding="utf-8")
    result = _invoke(root, args)
    assert result.exit_code == 1, result.output
    _assert_names_file_and_both_ways_out(result.output, swrs.name)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S5
@_annex_commands
def test_okfreq_a_requirement_with_no_id_is_an_error_for_each_command(
    tmp_path: Path, args: list[str]
) -> None:
    """Frontmatter with no ``id`` is the same error, naming the file and both ways out."""
    root = _requirements(tmp_path)
    swrs = _break_first_swrs(root)
    result = _invoke(root, args)
    assert result.exit_code == 1, result.output
    _assert_names_file_and_both_ways_out(result.output, swrs.name)
