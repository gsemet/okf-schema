"""CLI tests of ``okfreq generate-report --html-single`` and ``--html-site``."""

from __future__ import annotations

import json
import re
from pathlib import Path

from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema.okfreq.cli import okfreq
from tests.test_okfreq_html_report import rich_project

STAMP = re.compile(rb"\d{4}-\d\d-\d\dT[\d:.+]+")


def run(*args: object, expected: int = 0) -> str:
    result = CliRunner().invoke(okfreq, [str(arg) for arg in args])
    assert result.exit_code == expected, result.output
    return result.output


def listing(folder: Path) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_html_single_alone_writes_only_that_file(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    target = tmp_path / "deep" / "out" / "report.html"
    output = run("generate-report", root, "--html-single", target)
    assert output.strip() == f"Generated: {target}"
    assert target.read_text(encoding="utf-8").startswith("<!doctype html>")
    assert not (root.parent / "dist").exists()
    assert listing(tmp_path / "deep") == ["out/report.html"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_html_site_alone_writes_only_the_site(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    site = tmp_path / "site"
    output = run("generate-report", root, "--html-site", site)
    assert output.strip() == f"Generated: {site / 'index.html'}"
    assert "index.html" in listing(site) and "mermaid.min.js" in listing(site)
    assert not (root.parent / "dist").exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_both_html_options_and_the_other_reports_together(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    single, site, data, summary = (
        tmp_path / "a.html",
        tmp_path / "site",
        tmp_path / "r.json",
        tmp_path / "r.md",
    )
    output = run(
        "generate-report",
        root,
        "--output-json",
        data,
        "--output-summary-md",
        summary,
        "--html-single",
        single,
        "--html-site",
        site,
    )
    assert output.strip() == (
        f"Generated: {data}, {data.with_suffix('.schema.json')}, {summary}, {single}, "
        f"{site / 'index.html'}"
    )
    assert json.loads(data.read_text(encoding="utf-8"))["format_version"] == 3
    assert single.exists() and (site / "index.html").exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_without_an_output_option_the_three_files_are_written_and_no_html(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    output = run("generate-report", root)
    dist = root.parent / "dist"
    assert sorted(p.name for p in dist.iterdir()) == [
        "requirements-report.json",
        "requirements-report.md",
        "requirements-report.schema.json",
    ]
    assert "html" not in output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S8
@Parametrization.autodetect_parameters()
@Parametrization.case(name="single", options=["--html-single"], target="report.html")
@Parametrization.case(name="site", options=["--html-site"], target="site")
@Parametrization.case(name="both", options=["--html-single", "--html-site"], target="")
def test_an_unreadable_bundle_writes_nothing_and_keeps_old_html(
    tmp_path: Path, options: list[str], target: str
) -> None:
    root = rich_project(tmp_path / "p")
    old = tmp_path / "report.html"
    old.write_text("old report", encoding="utf-8")
    broken = root / "tiers" / "swrs" / "broken.md"
    broken.write_text("no frontmatter here\n", encoding="utf-8")
    args: list[object] = ["generate-report", root]
    for option in options:
        args += [option, old if option == "--html-single" else tmp_path / "site"]
    output = run(*args, expected=1)
    assert "missing or invalid mapping frontmatter" in output
    assert old.read_text(encoding="utf-8") == "old report" and not (tmp_path / "site").exists()
    assert not (root.parent / "dist").exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
def test_a_file_that_is_a_folder_and_a_folder_that_is_a_file_are_named(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("x", encoding="utf-8")
    assert f"{tmp_path / 'folder'} is a folder, not a file" in run(
        "generate-report", root, "--html-single", tmp_path / "folder", expected=1
    )
    assert f"{tmp_path / 'file'} is a file, not a folder" in run(
        "generate-report", root, "--html-site", tmp_path / "file", expected=1
    )
    assert (tmp_path / "file").read_text(encoding="utf-8") == "x"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S3
def test_running_twice_overwrites_without_warning_and_deletes_nothing(tmp_path: Path) -> None:
    root = rich_project(tmp_path / "p")
    site = tmp_path / "site"
    run("generate-report", root, "--html-site", site)
    (site / "mine.txt").write_text("keep", encoding="utf-8")
    page = site / "default" / "StRS-default-001" / "index.html"
    before = STAMP.sub(b"<time>", page.read_bytes())
    output = run("generate-report", root, "--html-site", site)
    assert (
        "warn" not in output.lower() and (site / "mine.txt").read_text(encoding="utf-8") == "keep"
    )
    assert STAMP.sub(b"<time>", page.read_bytes()) == before
