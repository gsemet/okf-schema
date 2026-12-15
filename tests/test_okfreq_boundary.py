"""Tests of okfreq at the bundle boundary: a link leaving ``tiers/`` is reported with exit 2."""

from __future__ import annotations

import os
from pathlib import Path

from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    create_requirement,
    init_requirements,
    load_requirements,
    tiers_path,
    update_coverage,
    validate_requirements,
)
from tests.test_okf03_boundary import REFUSAL, _make_link, _snapshot


def _requirements(tmp_path: Path) -> Path:
    root = init_requirements(tmp_path)
    common = {"project": "demo", "scope": "default", "origin": "native"}
    create_requirement(
        root, "StRS", "Export", "The tool SHALL export.", user_need="Export.", **common
    )
    create_requirement(
        root,
        "SwRS",
        "First",
        "The tool SHALL first.",
        derives_from=["StRS-default-001"],
        lifecycle="proposed",
        **common,
    )
    update_coverage(root)
    return root


def _requirements_with_link(tmp_path: Path) -> tuple[Path, Path]:
    root = _requirements(tmp_path)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "notes.md").write_text("# Notes\n", encoding="utf-8")
    link = tiers_path(root) / "swrs" / "leak"
    _make_link(link, outside)
    return root, link


OKFREQ_COMMANDS = {
    "validate": ["validate", "{r}"],
    "validate-json": ["validate", "{r}", "--json"],
    "lint": ["lint", "{r}"],
    "lint-check": ["lint", "{r}", "--check"],
    "lint-diff": ["lint", "{r}", "--diff"],
}


def _okfreq_commands(func):
    for name, args in reversed(OKFREQ_COMMANDS.items()):
        func = Parametrization.case(name=name, args=args)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_okfreq_commands
def test_okfreq_a_link_leaving_tiers_exits_2_and_writes_nothing(
    tmp_path: Path, args: list[str]
) -> None:
    """validate and lint report the refusal with exit 2, even with no other error."""
    root, _ = _requirements_with_link(tmp_path)
    before = _snapshot(tiers_path(root))
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output
    assert "Traceback" not in result.output
    assert _snapshot(tiers_path(root)) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_exit_2_wins_over_another_error(tmp_path: Path) -> None:
    """With another error present, the reported refusal still gives exit 2."""
    root, _ = _requirements_with_link(tmp_path)
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("req_lifecycle: proposed", "req_lifecycle: nope")
    )
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 2, result.output
    assert f"{REFUSAL}:" in result.output
    assert "nope" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_without_the_link_another_error_exits_1(tmp_path: Path) -> None:
    """Remove the link: the other error is an ordinary exit 1."""
    root, link = _requirements_with_link(tmp_path)
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("req_lifecycle: proposed", "req_lifecycle: nope")
    )
    if link.is_symlink():
        link.unlink()
    else:
        os.rmdir(link)  # a junction is removed without touching its target
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1
    assert REFUSAL not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_status_and_generate_report_count_the_refusal_and_keep_their_exit(
    tmp_path: Path,
) -> None:
    """status and generate-report count the refusal as an error; their exit code is unchanged."""
    root, _ = _requirements_with_link(tmp_path)
    runner = CliRunner()
    status = runner.invoke(okfreq, ["status", str(root)])
    assert status.exit_code == 0, status.output
    assert '"errors": 1' in status.output
    report = runner.invoke(
        okfreq, ["generate-report", str(root), "--output-summary-md", str(tmp_path / "report.md")]
    )
    assert report.exit_code == 0, report.output
    html = runner.invoke(
        okfreq, ["generate-report", str(root), "--html-single", str(tmp_path / "report.html")]
    )
    assert html.exit_code == 0, html.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_still_loads_requirements_through_a_link_to_the_requirement_folder(
    tmp_path: Path,
) -> None:
    """Requirements load as before: ``index`` does not scan for the boundary."""
    root, _ = _requirements_with_link(tmp_path)
    assert load_requirements(root)
    assert CliRunner().invoke(okfreq, ["index", str(root)]).exit_code == 0
    assert any(REFUSAL in f for f in validate_requirements(root))


# ---------------------------------------------------------------------------
# A requirement that cannot be loaded, with and without the link
# ---------------------------------------------------------------------------


def _break_first_swrs(root: Path) -> Path:
    """Remove the ``id`` of the first SwRS, so that the bundle cannot be loaded."""
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    text = swrs.read_text(encoding="utf-8")
    swrs.write_text(text.replace("id: SwRS-default-001\n", ""), encoding="utf-8")
    return swrs


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_okfreq_commands
def test_okfreq_a_requirement_that_cannot_be_loaded_gives_1_with_the_link(
    tmp_path: Path, args: list[str]
) -> None:
    """The load error stops okfreq before its OKF checks: exit 1, the link is not reported."""
    root, _ = _requirements_with_link(tmp_path)
    _break_first_swrs(root)
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
    assert result.exit_code == 1, result.output
    assert "missing or invalid requirement ID" in result.output
    assert REFUSAL not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
@_okfreq_commands
def test_okfreq_a_requirement_that_cannot_be_loaded_gives_1_without_the_link(
    tmp_path: Path, args: list[str]
) -> None:
    """The same load error, with no link at all, is also exit 1."""
    root = _requirements(tmp_path)
    _break_first_swrs(root)
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
    assert result.exit_code == 1, result.output
    assert "missing or invalid requirement ID" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S4
def test_okfreq_a_requirement_file_that_is_a_link_to_the_outside_is_still_loaded(
    tmp_path: Path,
) -> None:
    """``okfreq trace`` reads a requirement file that is a link to the outside, as before."""
    root = _requirements(tmp_path)
    swrs = next((tiers_path(root) / "swrs").glob("SwRS-*.md"))
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    moved = elsewhere / swrs.name
    moved.write_bytes(swrs.read_bytes())
    swrs.unlink()
    try:
        swrs.symlink_to(moved)
    except (OSError, NotImplementedError):
        import pytest

        pytest.skip("file links cannot be created on this host")
    assert "SwRS-default-001" in load_requirements(root)
    result = CliRunner().invoke(okfreq, ["trace", str(root)])
    assert result.exit_code == 0, result.output
    assert "implemented:" in result.output
    # validate reports the refusal for that link, but trace does not stop
    validated = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert validated.exit_code == 2, validated.output
    assert f"{REFUSAL}:" in validated.output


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
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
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
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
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
    result = CliRunner().invoke(okfreq, [a.replace("{r}", str(root)) for a in args])
    assert result.exit_code == 1, result.output
    _assert_names_file_and_both_ways_out(result.output, swrs.name)
