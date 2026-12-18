"""Tests of the additions of the report contract: figures, files, retired notes and links.

The embeddable report's manifest gives a host what the pages show: the figures of the home page
(overall and per scope, two decimals), the files and known limits of each requirement, and the
choice of links that leave out ``index.html``. The bodies carry the file of a retired requirement
and the classes a host selects. The manifest stays format 1: every addition is a key.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from okf_schema.okfreq import html_model, html_report
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import RequirementError, init_requirements
from okf_schema.okfreq.html_common import page_link
from okf_schema.okfreq.html_manifest import MANIFEST_VERSION, manifest_schema, percent_value
from okf_schema.okfreq.html_model import build_model
from okf_schema.okfreq.html_pages import known_limit
from tests.scope_support import scoped_bundle
from tests.test_okfreq_acceptance_paths import STRS_1, STRS_2, SWRS_1, SWRS_2, _set_fields
from tests.test_okfreq_html_report import (
    _make,
    _marker_files,
    _retire,
    all_pages,
    chunks_of,
    manifest_of,
)

SWRS_3 = "SwRS-default-003"
LIMIT = "Large files are slow."


def _bundle(tmp_path: Path) -> Path:
    """Return a bundle of three scopes: an exemption, paths, scenarios, a known limit, retired ones.

    ``alpha`` holds StRS-1 (two scenarios) and SwRS-1 (marked in code and tests, one known limit),
    ``beta`` holds StRS-2, SwRS-3 and a retired SwRS, ``gamma`` holds SwRS-2 (exempt) and a retired
    StRS.
    """
    root = scoped_bundle(tmp_path)
    _marker_files(tmp_path)
    swrs_1 = next(root.rglob(f"{SWRS_1}.md"))
    swrs_1.write_text(
        swrs_1.read_text(encoding="utf-8") + f"\n- Known issue: {LIMIT}\n", encoding="utf-8"
    )
    _set_fields(
        next(root.rglob(f"{SWRS_2}.md")),
        annotation_exemption=True,
        exemption_reason="declarative",
    )
    _retire(
        _make(root, "SwRS", "Old one", [STRS_2], scope="beta"), "superseded", superseded_by=SWRS_3
    )
    _retire(_make(root, "StRS", "Old need", scope="gamma"), "deprecated")
    return root


def _scope_figures(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {scope["id"]: scope["figures"] for scope in manifest["scopes"]}


def _expected(stats: Any, model: html_model.Model, active_strs: int) -> dict[str, Any]:
    """Return the figures of ``stats``, written out from its counts."""
    targets = stats.targets
    return {
        "coverage_targets": targets,
        "implemented": stats.implemented,
        "tested": stats.tested,
        "implemented_percent": percent_value(stats.implemented, targets),
        "tested_percent": percent_value(stats.tested, targets),
        "fully_traceable": stats.fully_traceable,
        "fully_traceable_percent": percent_value(stats.fully_traceable, targets),
        "exemptions": stats.exemptions,
        "paths": {
            "total": stats.paths_total,
            "tested": stats.paths_tested,
            "accepted": stats.paths_accepted,
        },
        "scenarios": {"total": stats.scenarios_total, "tested": stats.scenarios_tested},
        "stakeholder_test_coverage": {
            "mode": model.mode,
            "covered": stats.strs_covered,
            "total": active_strs,
            "percent": percent_value(stats.strs_covered, active_strs),
        },
        "known_issues": stats.known_issues,
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_figures_equal_the_counts_of_the_model_overall_and_per_scope(
    tmp_path: Path,
) -> None:
    root = _bundle(tmp_path)
    model = build_model(root)
    manifest = manifest_of(chunks_of(root))
    stats = model.stats
    figures = manifest["figures"]
    expected = _expected(stats, model, stats.active_strs)
    assert {key: figures[key] for key in expected} == expected
    assert figures["lifecycles"] == dict(sorted(stats.lifecycles.items()))
    assert figures["retired"] == {
        "total": stats.retired_total,
        "by_lifecycle": {k: dict(v) for k, v in sorted(stats.retired.items())},
    }
    assert (figures["exemptions"], figures["known_issues"]) == (1, 1)
    assert figures["retired"] == {
        "total": 2,
        "by_lifecycle": {"deprecated": {"StRS": 1}, "superseded": {"SwRS": 1}},
    }
    assert figures["scenarios"]["total"] == 4 and figures["paths"]["total"] == 2
    per_scope = _scope_figures(manifest)
    assert list(per_scope) == [area.id for area in model.areas]
    for scope, scope_figures in per_scope.items():
        counted = stats.every_scope[scope]
        expected = _expected(counted, model, counted.strs)
        assert {key: scope_figures[key] for key in expected} == expected, scope
        assert scope_figures["active_requirements"] == {
            tier: sum(1 for r in model.active if r.scope == scope and r.tier == tier)
            for tier in model.tiers
        }
        assert set(scope_figures) == set(figures), scope
    # a scope's retired requirements are its own; the sum of the scopes is the whole
    assert per_scope["beta"]["retired"]["by_lifecycle"] == {"superseded": {"SwRS": 1}}
    assert per_scope["gamma"]["retired"]["by_lifecycle"] == {"deprecated": {"StRS": 1}}
    assert per_scope["alpha"]["retired"] == {"total": 0, "by_lifecycle": {}}
    assert per_scope["alpha"]["known_issues"] == 1 and per_scope["gamma"]["exemptions"] == 1
    for key in ("coverage_targets", "implemented", "tested", "fully_traceable", "known_issues"):
        assert sum(f[key] for f in per_scope.values()) == figures[key], key
    Draft202012Validator(manifest_schema()).validate(manifest)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_percentages_of_the_manifest_have_two_decimals_and_the_pages_keep_one(
    tmp_path: Path,
) -> None:
    assert percent_value(1, 3) == 33.33 and percent_value(2, 3) == 66.67
    assert percent_value(0, 0) is None and percent_value(3, 3) == 100
    root = scoped_bundle(tmp_path)  # three behaviours, one of them marked in the code
    _marker_files(tmp_path)
    files = chunks_of(root)
    figures = manifest_of(files)["figures"]
    assert figures["coverage_targets"] == 3 and figures["implemented"] == 1
    assert figures["implemented_percent"] == 33.33
    assert figures["fully_traceable_percent"] is not None
    assert "33.3%" in files["index.html"].decode("utf-8")
    assert "33.33%" not in files["index.html"].decode("utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_a_scope_or_a_report_with_no_target_gives_null_percentages(tmp_path: Path) -> None:
    # beta holds a use case and no behaviour: it has no coverage target
    root = scoped_bundle(
        tmp_path,
        assign={STRS_1: "alpha", STRS_2: "beta", SWRS_1: "alpha", SWRS_2: "alpha", SWRS_3: "alpha"},
    )
    manifest = manifest_of(chunks_of(root))
    beta = _scope_figures(manifest)["beta"]
    assert beta["coverage_targets"] == 0
    for key in ("implemented_percent", "tested_percent", "fully_traceable_percent"):
        assert beta[key] is None, key
    assert beta["stakeholder_test_coverage"]["total"] == 1
    bare = init_requirements(tmp_path / "bare")
    assert isinstance(bare, Path)
    empty = manifest_of(chunks_of(bare))
    figures = empty["figures"]
    assert figures["coverage_targets"] == 0
    assert figures["implemented_percent"] is None and figures["fully_traceable_percent"] is None
    assert figures["stakeholder_test_coverage"]["percent"] is None
    Draft202012Validator(manifest_schema()).validate(empty)


def _listed(page: str, heading: str) -> list[str]:
    """Return the files a body lists under ``heading`` ("Implemented in", "Tested by")."""
    block = re.search(rf"<h2>{heading} <small>.*?</h2>(.*?)</section>", page, re.DOTALL)
    assert block is not None, heading
    return [
        re.sub(r"<[^>]+>", "", item).strip() for item in re.findall(r"<li>(.*?)</li>", block[1])
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_each_requirement_of_the_manifest_gives_its_file_its_files_and_its_known_limits(
    tmp_path: Path,
) -> None:
    root = _bundle(tmp_path)
    files = chunks_of(root)
    manifest = manifest_of(files)
    model = build_model(root)
    listed = manifest["requirements"]
    assert set(listed) == {r.id for r in [*model.active, *model.retired]}
    for req in [*model.active, *model.retired]:
        entry = listed[req.id]
        assert entry["file"] == req.file.replace("\\", "/") and "\\" not in entry["file"]
        assert not Path(entry["file"]).is_absolute() and (tmp_path / entry["file"]).is_file()
        assert entry["file"].endswith(f"{req.id}.md")
        assert entry["implemented_in_files"] == sorted(req.implemented_in)
        assert entry["tested_in_files"] == sorted(req.tested_in)
        assert entry["known_issues"] == [known_limit(i) for i in req.known_issues]
    behaviour = files[f"alpha/{SWRS_1}/index.html"].decode("utf-8")
    assert (
        listed[SWRS_1]["implemented_in_files"]
        == ["src/m.py"]
        == _listed(behaviour, "Implemented in")
    )
    assert (
        listed[SWRS_1]["tested_in_files"] == ["tests/test_m.py"] == _listed(behaviour, "Tested by")
    )
    assert listed[SWRS_1]["known_issues"] == [LIMIT]
    known = re.search(r'class="known".*?</details>', behaviour, re.DOTALL)
    assert known is not None and "Known limits (1)" in known[0]
    assert re.findall(r"<li>(.*?)</li>", known[0]) == [LIMIT]
    # the evidence of a use case is per path on its page: its lists are empty
    assert listed[STRS_1]["implemented_in_files"] == [] == listed[STRS_1]["tested_in_files"]
    assert listed[SWRS_3]["known_issues"] == []
    # a retired requirement has a file and no page
    retired = [r for r in model.retired if r.tier == "SwRS"][0]
    assert listed[retired.id]["path"] is None and listed[retired.id]["file"].endswith(".md")
    total = sum(len(entry["known_issues"]) for entry in listed.values() if entry["active"])
    assert manifest["figures"]["known_issues"] == total == 1
    Draft202012Validator(manifest_schema()).validate(manifest)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_stays_format_1_and_the_schema_describes_the_new_keys(
    tmp_path: Path,
) -> None:
    manifest = manifest_of(chunks_of(_bundle(tmp_path)))
    assert manifest["format_version"] == MANIFEST_VERSION == 1
    schema = manifest_schema()
    assert schema["properties"]["figures"] == {"$ref": "#/$defs/figures"}
    scope_item = schema["properties"]["scopes"]["items"]
    assert scope_item["properties"]["figures"] == {"$ref": "#/$defs/figures"}
    assert "figures" in scope_item["required"] and "links" in schema["required"]
    required = schema["properties"]["requirements"]["additionalProperties"]["required"]
    assert {"file", "implemented_in_files", "tested_in_files", "known_issues"} <= set(required)
    assert schema["properties"]["links"]["enum"] == ["index", "folder"]
    broken = {**manifest, "links": "other"}
    assert list(Draft202012Validator(schema).iter_errors(broken))


STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.+]+")


def _steady(files: dict[str, bytes]) -> dict[str, str]:
    """Return the text of every file without the generation date, which differs run to run."""
    return {name: STAMP.sub("", data.decode("utf-8")) for name, data in files.items()}


def _page_of(files: dict[str, bytes], name: str) -> str:
    return files[name].decode("utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
def test_a_retired_requirement_shows_its_file_as_a_link_with_a_github_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _bundle(tmp_path)
    answers = {
        ("remote", "get-url", "origin"): "git@github.com:me/proj.git",
        ("rev-parse", "HEAD"): "b" * 40,
        ("rev-parse", "--show-prefix"): "",
    }
    monkeypatch.setattr(html_model, "_git", lambda _project, *args: answers.get(args))
    files = chunks_of(root)
    model = build_model(root)
    retired = next(r for r in model.retired if r.tier == "SwRS")
    folder, name = retired.file.rsplit("/", 1)
    link = f"https://github.com/me/proj/blob/{'b' * 40}/{retired.file}"
    note = f'<a class="src" href="{link}"><span class="dir">{folder}/</span>{name}</a>'
    found = [text for page, text in all_pages(files).items() if note in text]
    assert found, "no page shows the retired file as a link"
    assert "Markdown file" not in "".join(all_pages(files).values())
    # the retired use case on its scope page
    strs = next(r for r in model.retired if r.tier == "StRS")
    assert f"/{strs.file}" in _page_of(files, "gamma/index.html")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
def test_a_retired_requirement_shows_its_file_as_plain_text_with_no_remote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _bundle(tmp_path)
    monkeypatch.setattr(html_model, "_git", lambda _project, *args: None)
    files = chunks_of(root)
    model = build_model(root)
    for req in model.retired:
        folder, name = req.file.rsplit("/", 1)
        note = f'<span class="src"><span class="dir">{folder}/</span>{name}</span>'
        pages = [text for text in all_pages(files).values() if note in text]
        assert pages, req.id
    for text in all_pages(files).values():
        assert '<a class="src"' not in text and "github.com" not in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
def test_the_hint_under_paths_and_the_scope_identifier_have_classes(tmp_path: Path) -> None:
    files = chunks_of(_bundle(tmp_path))
    use_case = _page_of(files, f"alpha/{STRS_1}/index.html")
    assert re.search(r'<h2>Paths <small>\d+</small></h2>\s*<p class="hint paths-hint">', use_case)
    scope = _page_of(files, "beta/index.html")
    assert '<code class="scope-id">beta</code>' in scope
    assert 'Area <code class="scope-id">beta</code>' in scope


# --------------------------------------------------------------------------------- --folder-links
def _folder_chunks(root: Path) -> dict[str, bytes]:
    reports = html_report.build_html_reports(
        root, single=False, site=False, chunks=True, folder_links=True
    )
    assert reports.chunks is not None
    return reports.chunks


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S6
def test_page_links_leave_out_index_html_with_the_folder_flag() -> None:
    assert page_link("core/SwRS-A-1", "core/SwRS-A-2") == "../SwRS-A-2/index.html"
    assert page_link("core/SwRS-A-1", "core/SwRS-A-2", folder=True) == "../SwRS-A-2/"
    assert page_link("core/SwRS-A-1", "", folder=True) == "../../"
    assert page_link("", "core/SwRS-A-1", folder=True) == "core/SwRS-A-1/"
    assert page_link("core", "core", folder=True) == "./"
    assert page_link("", "", folder=True) == "./"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S6
def test_folder_links_leave_every_link_of_the_bodies_and_the_search_without_index_html(
    tmp_path: Path,
) -> None:
    root = _bundle(tmp_path)
    files = _folder_chunks(root)
    manifest = manifest_of(files)
    assert manifest["links"] == "folder"
    folders = {name.rsplit("/", 1)[0] if "/" in name else "" for name in files}
    count = 0
    for name, text in all_pages(files).items():
        for target in re.findall(r'href="([^"]+)"', text):
            if target.startswith(("http://", "https://", "#")):
                continue
            assert not target.endswith("index.html"), (name, target)
            joined = posixpath.normpath(posixpath.join(posixpath.dirname(name), target))
            joined = "" if joined == "." else joined
            assert joined in folders, f"{name} links to {target}, which is no body folder"
            count += 1
    assert count > 10
    search = files["search-index.js"].decode("utf-8")
    assert "index.html" not in search
    for target in re.findall(r'"h":"([^"]*)"', search):
        assert target.endswith("/") and target.rstrip("/") in folders, target
    # the body files and the breadcrumb targets of the manifest are unchanged
    assert all(page["body"].endswith("index.html") for page in manifest["pages"])
    for page in manifest["pages"]:
        assert page["body"] in files


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S6
def test_without_the_flag_the_chunks_keep_their_links_and_the_manifest_says_index(
    tmp_path: Path,
) -> None:
    root = _bundle(tmp_path)
    files = chunks_of(root)
    assert manifest_of(files)["links"] == "index"
    assert 'href="../' in files[f"alpha/{SWRS_1}/index.html"].decode("utf-8")
    assert "index.html" in files["search-index.js"].decode("utf-8")
    again = html_report.build_html_reports(
        root, single=False, site=False, chunks=True, folder_links=False
    ).chunks
    assert again is not None
    assert _steady(again) == _steady(files)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S6
def test_the_site_and_the_single_page_keep_index_html_when_chunks_use_folder_links(
    tmp_path: Path,
) -> None:
    root = _bundle(tmp_path)
    plain = html_report.build_html_reports(root, single=True, site=True, chunks=True)
    folder = html_report.build_html_reports(
        root, single=True, site=True, chunks=True, folder_links=True
    )
    assert plain.site is not None and folder.site is not None
    assert plain.chunks is not None and folder.chunks is not None
    assert _steady(folder.site) == _steady(plain.site)
    assert folder.single is not None and plain.single is not None
    assert STAMP.sub("", folder.single.decode("utf-8")) == STAMP.sub(
        "", plain.single.decode("utf-8")
    )
    for name, data in folder.site.items():
        if name.endswith(".html") and name != "index.html":
            assert "index.html" in data.decode("utf-8"), name
    assert manifest_of(plain.chunks)["links"] == "index"
    assert manifest_of(folder.chunks)["links"] == "folder"
    assert folder.chunks != plain.chunks


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S6
def test_folder_links_without_chunks_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    root = _bundle(tmp_path / "bundle")
    out = tmp_path / "out"
    with pytest.raises(RequirementError) as caught:
        html_report.build_html_reports(root, single=True, site=True, folder_links=True)
    assert "--folder-links" in str(caught.value) and "--html-chunks" in str(caught.value)
    result = CliRunner().invoke(
        okfreq, ["generate-report", str(root), "--html-site", str(out), "--folder-links"]
    )
    assert result.exit_code == 1
    assert "--folder-links" in result.output and "--html-chunks" in result.output
    assert not out.exists()
    done = CliRunner().invoke(
        okfreq,
        ["generate-report", str(root), "--html-chunks", str(out), "--folder-links"],
    )
    assert done.exit_code == 0, done.output
    assert manifest_of({"manifest.json": (out / "manifest.json").read_bytes()})["links"] == "folder"
    assert (out / "alpha" / SWRS_1 / "index.html").is_file()
