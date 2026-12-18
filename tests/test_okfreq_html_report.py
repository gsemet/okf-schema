"""Tests of the HTML reports of ``okfreq generate-report``: the model, the one page and the site."""

from __future__ import annotations

import dataclasses
import html
import json
import posixpath
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema.okfreq import html_model, html_report
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    RequirementError,
    create_requirement,
    init_requirements,
    marker_scan,
    report,
)
from okf_schema.okfreq.html_common import page_link, percent, plural, ratio
from okf_schema.okfreq.html_model import (
    SourceLinks,
    build_model,
    folder_name_problem,
    github_repository,
    parse_main_paths,
    parse_scenarios,
    use_case_tested,
)
from okf_schema.okfreq.html_pages import search_items
from tests.test_okfreq_acceptance_paths import (
    NEW_MODE,
    STRS_1,
    STRS_2,
    SWRS_1,
    SWRS_2,
    _scenarios,
    _set_body,
    _set_fields,
    _write,
    make_project,
)

STAMP = re.compile(r"\d{4}-\d\d-\d\dT[\d:.+]+")
IMPLEMENTS, TESTS, ACCEPTS = "@implements_req", "@tests_req", "@accepts_req"
REPO_ROOT = Path(__file__).resolve().parent.parent
HOSTILE = '<img src=x onerror="alert(1)"> & </script><script>alert(2)</script>'

STRS_BODY = f"""## Export

### Normative behavior

The export SHALL work.

### Use case diagram

```mermaid
flowchart LR
  A[Writer] --> B(Export <b>)
```

### Main paths

#### Path S1: Write the file

1. Ready to export
  - {SWRS_1}: Write the file
2. Written
3. Done

  - Option {SWRS_2} (refusal): Send it instead
  - Option SwRS-unknown-999: Nobody wrote this one

#### Path S2: Try again

1. Ready to export
2. Retry <b>now</b>
   over two lines
3. Ready to export

#### Path S3: Alone

1. Alone
2. Alone
3. Finished

#### Path S4: A fourth path

1. Another start
2. Done
"""


def _marker_files(project: Path) -> None:
    _write(project, "src/m.py", f"# {IMPLEMENTS} {SWRS_1}\ndef write():\n    return 1\n")
    _write(
        project,
        "tests/test_m.py",
        f"# {TESTS} {SWRS_1}#S1\ndef test_write():\n    pass\n\n# {ACCEPTS} {STRS_1}#S1\ndef "
        f"test_accept():\n    pass\n",
    )


def rich_project(tmp_path: Path) -> Path:
    """Return a bundle with a diagram, four paths, hostile text, markers and a retired one."""
    root = make_project(tmp_path)
    strs_1 = next(root.rglob(f"{STRS_1}.md"))
    swrs_1 = next(root.rglob(f"{SWRS_1}.md"))
    swrs_2 = next(root.rglob(f"{SWRS_2}.md"))
    _set_fields(
        strs_1,
        scenarios=_scenarios("S1", "S2", "S3", "S4"),
        user_need=f"As a writer, I need {HOSTILE}",
    )
    _set_fields(swrs_1, title=f"Write {HOSTILE}")
    _set_fields(swrs_2, req_lifecycle="deprecated")
    _set_body(strs_1, STRS_BODY)
    _marker_files(tmp_path)
    return root


def all_pages(files: dict[str, bytes]) -> dict[str, str]:
    return {name: data.decode("utf-8") for name, data in files.items() if name.endswith(".html")}


def site_of(root: Path) -> dict[str, bytes]:
    reports = html_report.build_html_reports(root, single=False, site=True)
    assert reports.site is not None
    return reports.site


def check_links(files: dict[str, bytes]) -> int:
    """Check every relative link of every page ends at a file of the site; return the count."""
    count = 0
    for name, text in all_pages(files).items():
        for target in re.findall(r'(?:href|src)="([^"]+)"', text):
            if target.startswith(("http://", "https://")) or target.startswith("#"):
                continue
            joined = posixpath.normpath(
                posixpath.join(posixpath.dirname(name), target.split("#")[0])
            )
            assert joined in files, f"{name} links to {target}, which is not a file of the site"
            count += 1
        ids = re.findall(r'\sid="([^"]+)"', text)
        assert len(ids) == len(set(ids)), f"{name} repeats an id"
    return count


def row_ids(single: str) -> list[str]:
    """Return the IDs of the requirement lines of the one page, in order."""
    return re.findall(r'<tr id="([^"]+)"', single)


def row_html(single: str, identifier: str) -> str:
    found = re.search(rf'<tr id="{re.escape(identifier)}"[^>]*>(.*?)</tr>', single, re.S)
    assert found is not None, identifier
    return found.group(1)


def states(single: str, identifier: str) -> tuple[str, str]:
    """Return the implemented and tested words of a requirement line of the one page."""
    cells = re.findall(r'<td class="[^"]*">([^<]*)</td>', row_html(single, identifier))
    return cells[-2], cells[-1]


def _replaces_block(page: str) -> str:
    found = re.search(r"<h2>Replaces</h2>(.*?)</div></div>", page, re.S)
    assert found is not None
    return found.group(1)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_single_page_is_self_contained_and_complete(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    reports = html_report.build_html_reports(root, single=True, site=False)
    assert reports.site is None
    assert reports.single is not None
    text = reports.single.decode("utf-8")
    assert "<script" not in text and "<link" not in text and "http" not in text
    assert not re.search(r"<[^>]*\b(?:href|src)=", text)
    for expected in (
        "<svg",
        "By area",
        "Every active requirement",
        "How to read this page",
        STRS_1,
        SWRS_1,
    ):
        assert expected in text
    assert HOSTILE not in text and "&lt;img src=x" in text
    assert text.index(STRS_1) < text.index(SWRS_1) < text.index(STRS_2)
    assert "1 requirement is retired (1 deprecated); they are not listed or counted above." in text
    assert re.search(r"<td class=\"n/a\">n/a</td>|<td class=\"na\">n/a</td>", text)
    ids = re.findall(r'\sid="([^"]+)"', text)
    assert len(ids) == len(set(ids))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_site_has_pages_assets_and_resolving_links(tmp_path: Path) -> None:
    files = site_of(rich_project(tmp_path))
    assert {"index.html", "viewer.css", "viewer.js", "search-index.js", "mermaid.min.js"} <= set(
        files
    )
    for scope_page in (
        "default/index.html",
        f"default/{STRS_1}/index.html",
        f"default/{SWRS_1}/index.html",
    ):
        assert scope_page in files
    assert f"default/{SWRS_2}/index.html" not in files  # retired: no page
    assert check_links(files) > 25
    pages = all_pages(files)
    use_case = pages[f"default/{STRS_1}/index.html"]
    assert '<pre class="mermaid">' in use_case and "&lt;b&gt;" in use_case
    assert 'src="../../mermaid.min.js"' in use_case
    assert "mermaid.min.js" not in pages["index.html"]
    assert 'class="tr plain' in use_case  # a step with no behaviour is a plain line
    assert 'class="tr plain back' in use_case  # and so is the way back
    assert "Nobody wrote this one" in use_case  # an unknown ID stays as text, with no link
    assert re.search(r"<h2>Paths <small>4</small>", use_case)
    assert "Play path 4" in use_case
    behaviour = pages[f"default/{SWRS_1}/index.html"]
    assert "Step 1 of path 1" in behaviour and "test_m.py" in behaviour
    assert files["mermaid.min.js"].startswith(b"/*") or len(files["mermaid.min.js"]) > 1_000_000


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_site_without_a_diagram_has_no_mermaid(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    files = site_of(root)
    assert "mermaid.min.js" not in files
    assert check_links(files) > 5
    assert (
        "No requirement is retired"
        in html_report.build_html_reports(root, single=True, site=False).single.decode()
    )  # type: ignore[union-attr]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_mermaid_is_copied_byte_for_byte(tmp_path: Path) -> None:
    files = site_of(rich_project(tmp_path))
    source = REPO_ROOT / "src" / "okf_schema" / "okfreq" / "html_assets" / "mermaid.min.js"
    assert files["mermaid.min.js"] == source.read_bytes()
    out = tmp_path / "out"
    html_report.write_html_reports(html_report.HtmlReports(site=files), None, out)
    assert (out / "mermaid.min.js").read_bytes() == source.read_bytes()
    assert b"\r\n" not in (out / "index.html").read_bytes()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S3
def test_existing_site_folder_keeps_foreign_and_stale_files(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    out = tmp_path / "site"
    reports = html_report.build_html_reports(root, single=False, site=True)
    html_report.check_targets(None, out, reports)
    written = html_report.write_html_reports(reports, None, out)
    assert written == [out / "index.html"]
    foreign = out / "notes.txt"
    foreign.write_bytes(b"mine\r\n")
    stale = out / "default" / "SwRS-default-099" / "index.html"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"old page")
    (out / "viewer.css").write_text("changed", encoding="utf-8")
    again = html_report.build_html_reports(root, single=False, site=True)
    html_report.write_html_reports(again, None, out)
    assert foreign.read_bytes() == b"mine\r\n" and stale.read_bytes() == b"old page"
    assert (out / "viewer.css").read_bytes() == again.site["viewer.css"]  # type: ignore[index]
    assert "SwRS-default-099" not in "".join(all_pages(again.site or {}).values())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="deprecated", lifecycle="deprecated", extra={})
@Parametrization.case(
    name="superseded-one", lifecycle="superseded", extra={"superseded_by": SWRS_1}
)
@Parametrization.case(name="archived", lifecycle="archived", extra={})
def test_retired_requirements_are_history_only(
    tmp_path: Path, lifecycle: str, extra: dict[str, Any]
) -> None:
    root = make_project(tmp_path)
    document = next(root.rglob(f"{SWRS_2}.md"))
    if lifecycle == "archived":
        document.write_text(
            document.read_text(encoding="utf-8").replace(
                "req_lifecycle: draft", "req_lifecycle: archived"
            ),
            encoding="utf-8",
        )
    else:
        _set_fields(document, req_lifecycle=lifecycle, **extra)
    model = build_model(root)
    assert [r.id for r in model.retired] == [SWRS_2]
    assert model.stats.active_swrs == 1 and model.stats.retired == {lifecycle: {"SwRS": 1}}
    assert model.stats.targets == 1
    items = {item["i"]: item for item in search_items(model) if "i" in item}
    assert items[SWRS_2]["r"] == 1
    assert items[SWRS_2]["h"].endswith("index.html")
    files = site_of(root)
    assert f"default/{SWRS_2}/index.html" not in files
    use_case_2 = all_pages(files)[f"default/{STRS_2}/index.html"]
    assert 'class="brow retired"' in use_case_2 and lifecycle in use_case_2


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
def test_several_replacements_and_a_retired_use_case(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    extra = create_requirement(
        root,
        "SwRS",
        "Third",
        "The third SHALL work.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=[STRS_1],
    )
    del extra
    _set_fields(
        next(root.rglob(f"{SWRS_2}.md")),
        req_lifecycle="superseded",
        replaced_by=[SWRS_1, "SwRS-default-003"],
    )
    _set_fields(next(root.rglob(f"{STRS_2}.md")), req_lifecycle="deprecated")
    model = build_model(root)
    assert [r.id for r in model.replacements_of(model.by_id[SWRS_2])] == [
        SWRS_1,
        "SwRS-default-003",
    ]
    pages = all_pages(site_of(root))
    assert 'li class="retired"' in pages["default/index.html"]
    for replacement in (SWRS_1, "SwRS-default-003"):
        replaces = _replaces_block(pages[f"default/{replacement}/index.html"])
        assert SWRS_2 in replaces
        assert "superseded by" in replaces
        assert re.findall(r">(SwRS-[\w-]+)</a>", replaces) == [SWRS_1, "SwRS-default-003"]


def add_tiers(root: Path) -> None:
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    text = text.replace(
        "  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}",
        "  SyRS: {folder: syrs, prefix: SyRS, derives_from: [StRS], approval_lock: false}\n"
        "  SwRS: {folder: swrs, prefix: SwRS, derives_from: [SyRS], approval_lock: false}\n"
        "  HwRS: {folder: hwrs, prefix: HwRS, derives_from: [SwRS], approval_lock: false}",
    )
    config.write_text(text, encoding="utf-8")
    for name in ("syrs", "hwrs"):
        shutil.copy(
            root / "tiers/_schema/swrs.schema.yaml", root / f"tiers/_schema/{name}.schema.yaml"
        )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_other_tiers_have_pages_figures_and_search_entries(tmp_path: Path) -> None:
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    add_tiers(root)
    kwargs: dict[str, Any] = {"project": "demo", "scope": "default", "origin": "native"}
    create_requirement(
        root, "StRS", "Need", "The need SHALL be met.", user_need="As a user, I need it.", **kwargs
    )
    create_requirement(
        root, "SyRS", "System", "The system SHALL act.", derives_from=["StRS-default-001"], **kwargs
    )
    create_requirement(
        root, "SwRS", "Soft", "The software SHALL act.", derives_from=["SyRS-default-001"], **kwargs
    )
    create_requirement(
        root, "HwRS", "Hard", "The hardware SHALL act.", derives_from=["SwRS-default-001"], **kwargs
    )
    model = build_model(root)
    assert set(model.stats.other_tiers) == {"SyRS", "HwRS"} and model.tiers == [
        "StRS",
        "SyRS",
        "SwRS",
        "HwRS",
    ]
    assert (
        model.by_id["SwRS-default-001"].implemented == "n/a"
    )  # a tier below it makes SwRS non-leaf
    assert model.by_id["HwRS-default-001"].implemented == "no"
    files = site_of(root)
    assert check_links(files) > 8
    pages = all_pages(files)
    assert (
        "SyRS" in pages["default/index.html"] and "HwRS-default-001" in pages["default/index.html"]
    )
    assert "System" in pages["default/SyRS-default-001/index.html"]
    assert "Derives from SyRS" in pages["default/SwRS-default-001/index.html"]
    assert "other tier" in pages["index.html"]
    assert {
        "k": "HwRS",
        "t": "Hard",
        "s": "HwRS-default-001 default",
        "i": "HwRS-default-001",
        "h": "default/HwRS-default-001/index.html",
    } in search_items(model)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    page = single.decode()
    line = "<p><b>Other tiers</b>: SyRS (1 active), HwRS (1 active).</p>"
    assert line in page
    assert page.index("</svg>") < page.index(line) < page.index("<p><b>Use cases</b>")
    tests_line = next(p for p in page.split("\n") if p.startswith("<p><b>Tests</b>"))
    assert "Other tiers" not in tests_line


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_behaviour_without_a_use_case_is_listed_on_its_area_page(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    _set_fields(next(root.rglob(f"{SWRS_2}.md")), derives_from=["StRS-default-777"])
    pages = all_pages(site_of(root))
    assert "Behaviours outside a use case" in pages["default/index.html"]
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    page = single.decode()
    assert row_ids(page).count(SWRS_2) == 1
    assert "derives from" not in row_html(page, SWRS_2)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S6
def test_hostile_text_is_escaped_everywhere(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    files = site_of(root)
    for name, data in files.items():
        if name.endswith(".html"):
            text = data.decode("utf-8")
            assert "<script>alert" not in text and "<img" not in text, name
    search = files["search-index.js"].decode("utf-8")
    assert search.startswith("window.SEARCH=") and "</script>" not in search and "<" not in search
    payload = json.loads(search[len("window.SEARCH=") : -2])
    assert any(HOSTILE in item["t"] for item in payload)
    assert " " not in search


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S6
def test_nothing_private_or_absolute_in_the_output(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    _set_fields(next(root.rglob(f"{STRS_1}.md")), owner_email="secret.owner@example.org")
    reports = html_report.build_html_reports(root, single=True, site=True)
    blobs = [reports.single or b"", *(reports.site or {}).values()]
    for data in blobs:
        if data.startswith(b"/*") or len(data) > 1_000_000:
            continue
        text = data.decode("utf-8")
        assert (
            "secret.owner" not in text
            and str(tmp_path) not in text
            and str(tmp_path).replace("\\", "/") not in text
        )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S7
def test_empty_bundle_gives_pages_without_division_by_zero(tmp_path: Path) -> None:
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    reports = html_report.build_html_reports(root, single=True, site=True)
    assert reports.site is not None and reports.single is not None
    pages = all_pages(reports.site)
    assert set(pages) == {"index.html"}
    assert "n/a" in pages["index.html"] and "None" in pages["index.html"]
    assert "No requirement is retired" in reports.single.decode()
    assert check_links(reports.site) >= 0


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
def test_a_bundle_in_a_subfolder_names_its_project(tmp_path: Path) -> None:
    root = make_project(tmp_path / "inner")
    assert build_model(root).title == "demo"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
@Parametrization.autodetect_parameters()
@Parametrization.case(name="plain", name_="SwRS-X-001", ok=True)
@Parametrization.case(name="empty", name_="", ok=False)
@Parametrization.case(name="slash", name_="a/b", ok=False)
@Parametrization.case(name="backslash", name_="a\\b", ok=False)
@Parametrization.case(name="dots", name_="a..b", ok=False)
@Parametrization.case(name="parent", name_="..", ok=False)
@Parametrization.case(name="hidden", name_=".git", ok=False)
@Parametrization.case(name="trailing-dot", name_="a.", ok=False)
@Parametrization.case(name="trailing-space", name_="a ", ok=False)
@Parametrization.case(name="control", name_="a\x07b", ok=False)
@Parametrization.case(name="colon", name_="a:b", ok=False)
@Parametrization.case(name="device", name_="NUL", ok=False)
@Parametrization.case(name="device-ext", name_="com1.txt", ok=False)
@Parametrization.case(name="site-file", name_="index.html", ok=False)
@Parametrization.case(name="site-asset", name_="Viewer.CSS", ok=False)
def test_folder_names_are_checked(name_: str, ok: bool) -> None:
    assert (folder_name_problem(name_) is None) is ok


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
@Parametrization.autodetect_parameters()
@Parametrization.case(name="scope", records=[{"id": "A-1", "scope": "a/b"}], fragment="scope")
@Parametrization.case(name="id", records=[{"id": "NUL", "scope": "x"}], fragment="ID")
@Parametrization.case(
    name="case",
    records=[{"id": "A-1", "scope": "x"}, {"id": "a-1", "scope": "X"}],
    fragment="share one folder",
)
def test_bundle_names_that_cannot_be_folders_are_refused(
    records: list[dict[str, str]], fragment: str
) -> None:
    with pytest.raises(RequirementError) as caught:
        html_model._check_names(records, set())
    assert fragment in str(caught.value)
    html_model._check_names([{"id": "NUL", "scope": "x"}], {"NUL"})  # a retired ID has no page


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
def test_targets_that_cannot_be_written_are_refused(tmp_path: Path) -> None:
    reports = html_report.HtmlReports(single=b"x", site={"index.html": b"x", "a/index.html": b"x"})
    (tmp_path / "folder").mkdir()
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(RequirementError, match="is a folder, not a file"):
        html_report.check_targets(tmp_path / "folder", None, reports)
    with pytest.raises(RequirementError, match="is a file, not a folder"):
        html_report.check_targets(None, tmp_path / "file", reports)
    (tmp_path / "site" / "index.html").mkdir(parents=True)
    with pytest.raises(RequirementError, match="needs a file there"):
        html_report.check_targets(None, tmp_path / "site", reports)
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / "a").write_text("x", encoding="utf-8")
    with pytest.raises(RequirementError, match="needs a folder there"):
        html_report.check_targets(None, tmp_path / "other", reports)
    html_report.check_targets(None, None, reports)
    html_report.check_targets(tmp_path / "new.html", tmp_path / "fresh", reports)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S9
def test_write_errors_name_the_problem_and_the_temp_file_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    real = html_report.os.replace

    def flaky(source: Any, target: Any) -> None:
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError("busy")
        real(source, target)

    monkeypatch.setattr(html_report.os, "replace", flaky)
    monkeypatch.setattr(html_report.time, "sleep", lambda _s: None)
    html_report.write_bytes(tmp_path / "a" / "b.html", b"data")
    assert (tmp_path / "a" / "b.html").read_bytes() == b"data" and len(calls) == 3
    monkeypatch.setattr(
        html_report.os, "replace", lambda *_a: (_ for _ in ()).throw(PermissionError("never"))
    )
    with pytest.raises(RequirementError, match="Cannot write the HTML report"):
        html_report.write_html_reports(
            html_report.HtmlReports(single=b"x"), tmp_path / "c.html", None
        )
    assert [p.name for p in tmp_path.rglob("*.tmp")] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S10
@Parametrization.autodetect_parameters()
@Parametrization.case(name="no-linked", mode="linked-swrs", linked=[], extra={}, expected=False)
@Parametrization.case(
    name="covered", mode="linked-swrs", linked=["covered"], extra={}, expected=True
)
@Parametrization.case(
    name="exempt-is-not-covered", mode="linked-swrs", linked=["exempt"], extra={}, expected=False
)
@Parametrization.case(
    name="validation-missing",
    mode="linked-swrs-and-validation-test",
    linked=["covered"],
    extra={},
    expected=False,
)
@Parametrization.case(
    name="validation-defined",
    mode="linked-swrs-and-validation-test",
    linked=["covered"],
    extra={"validation_tests": {"status": "defined"}},
    expected=True,
)
@Parametrization.case(
    name="acceptance-missing", mode=NEW_MODE, linked=["covered", "exempt"], extra={}, expected=False
)
@Parametrization.case(
    name="accepted",
    mode=NEW_MODE,
    linked=["covered", "exempt"],
    extra={"accepted": ["t.py"]},
    expected=True,
)
@Parametrization.case(
    name="waived",
    mode=NEW_MODE,
    linked=["covered"],
    extra={"acceptance_exemption": True},
    expected=True,
)
@Parametrization.case(
    name="acceptance-uncovered",
    mode=NEW_MODE,
    linked=["missing"],
    extra={"accepted": ["t.py"]},
    expected=False,
)
def test_use_case_tested_follows_the_mode_without_retired_behaviours(
    mode: str, linked: list[str], extra: dict[str, Any], expected: bool
) -> None:
    coverage = {
        "mode": mode,
        "linked_swrs": [{"id": f"X-{i}", "status": s} for i, s in enumerate(linked)],
        **extra,
    }
    assert use_case_tested(coverage, set()) is expected
    coverage["linked_swrs"].append({"id": "X-gone", "status": "missing"})
    assert use_case_tested(coverage, {"X-gone"}) is expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S10
def test_retired_behaviour_does_not_block_the_use_case(tmp_path: Path) -> None:
    root = make_project(tmp_path, "linked-swrs")
    project = tmp_path
    _write(project, "tests/test_m.py", f"# {TESTS} {SWRS_1}\ndef test_a():\n    pass\n")
    _write(project, "src/m.py", f"# {IMPLEMENTS} {SWRS_1}\n")
    extra = create_requirement(
        root,
        "SwRS",
        "Third",
        "The third SHALL work.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=[STRS_1],
    )
    _set_fields(extra, req_lifecycle="deprecated")
    model = build_model(root)
    assert model.by_id[STRS_1].tested == "yes"
    assert model.stats.strs_covered == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="https", remote="https://github.com/o/r.git", expected=("o", "r"))
@Parametrization.case(name="https-no-suffix", remote="https://github.com/o/r", expected=("o", "r"))
@Parametrization.case(name="ssh", remote="git@github.com:o/r.git", expected=("o", "r"))
@Parametrization.case(name="token", remote="https://tok:en@github.com/o/r.git", expected=("o", "r"))
@Parametrization.case(name="other-host", remote="https://gitlab.com/o/r.git", expected=None)
@Parametrization.case(name="lookalike", remote="https://github.com.evil.org/o/r.git", expected=None)
def test_github_remotes(remote: str, expected: tuple[str, str] | None) -> None:
    assert github_repository(remote) == expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_source_links_use_the_commit_and_the_folder_of_the_project() -> None:
    links = SourceLinks("https://github.com/o/r", "a" * 40, "sub/dir/")
    assert (
        links.blob("src/a b.py") == f"https://github.com/o/r/blob/{'a' * 40}/sub/dir/src/a%20b.py"
    )
    assert links.commit_link() == ("a" * 8, f"https://github.com/o/r/tree/{'a' * 40}")
    plain = SourceLinks()
    assert plain.blob("x.py") is None and plain.commit_link() is None


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_pages_link_to_github_when_the_project_has_a_github_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = rich_project(tmp_path)
    answers = {
        ("remote", "get-url", "origin"): "git@github.com:me/proj.git",
        ("rev-parse", "HEAD"): "b" * 40,
        ("rev-parse", "--show-prefix"): "pkg/",
    }
    monkeypatch.setattr(html_model, "_git", lambda _project, *args: answers.get(args))
    pages = all_pages(site_of(root))
    behaviour = pages[f"default/{SWRS_1}/index.html"]
    assert f"https://github.com/me/proj/blob/{'b' * 40}/pkg/src/m.py" in behaviour
    assert f"https://github.com/me/proj/tree/{'b' * 40}" in behaviour


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_git_failures_fall_back_to_plain_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert html_model._git(tmp_path / "missing", "status") is None
    monkeypatch.setattr(
        html_model.subprocess, "run", lambda *_a, **_k: (_ for _ in ()).throw(OSError("no git"))
    )
    assert html_model._git(tmp_path, "status") is None
    assert SourceLinks.resolve(tmp_path) == SourceLinks()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_figures_of_this_repository_are_consistent() -> None:
    model = build_model(REPO_ROOT / "requirements")
    stats = model.stats
    assert stats.active_strs == len([r for r in model.active if r.tier == "StRS"])
    assert stats.targets == len([r for r in model.active if r.tier == "SwRS" and r.coverage_target])
    assert [a.id for a in model.areas] == ["core", "okfkb", "okfreq"]
    assert sum(s.swrs for s in stats.scopes) == stats.active_swrs
    files = site_of(REPO_ROOT / "requirements")
    assert check_links(files) > 300
    assert page_link("a/b", "") == "../../index.html"
    assert (
        percent(1, 3),
        percent(2, 2),
        percent(0, 0),
        ratio(1, 2),
        ratio(0, 0),
        plural(1, "x"),
    ) == (
        "33.3%",
        "100%",
        "n/a",
        "1/2",
        "n/a",
        "1 x",
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_main_paths_and_scenarios_are_parsed_from_the_text() -> None:
    paths = parse_main_paths(STRS_BODY, known_ids=frozenset({SWRS_1}))
    assert [p.id for p in paths] == ["S1", "S2", "S3", "S4"]
    assert paths[0].steps[0].via is not None and paths[0].steps[0].via.id == SWRS_1
    assert [o.id for o in paths[0].steps[2].options] == [SWRS_2, "SwRS-unknown-999"]
    assert paths[1].steps[1].state == "Retry <b>now</b> over two lines"
    assert parse_main_paths("no section") == []
    scenarios = parse_scenarios(
        "### Scenario S1: First\n\n- GIVEN a\n- WHEN b\n- THEN c\n\n| a | b |\n|---|---|\n| 1 | 2 "
        "|\n\nA note.\n"
    )
    assert [s.id for s in scenarios] == ["S1"] and [b[0] for b in scenarios[0].blocks] == [
        "steps",
        "table",
        "note",
    ]


# ------------------------------------------------------------------------------ prepared bundles
def _make(
    root: Path,
    level: str,
    title: str,
    parents: list[str] | None = None,
    scope: str = "default",
    **fields: Any,
) -> Path:
    """Create one requirement and return its document; ``fields`` are authored frontmatter."""
    path = create_requirement(
        root,
        level,
        title,
        f"The {title} capability SHALL work.",
        project="demo",
        scope=scope,
        origin="native",
        derives_from=parents,
    )
    if fields:
        _set_fields(path, **fields)
    return path


def _retire(path: Path, lifecycle: str, **fields: Any) -> None:
    """Put a requirement in a retired lifecycle (``archived`` has no status projection)."""
    if lifecycle == "archived":
        path.write_text(
            path.read_text(encoding="utf-8").replace(
                "req_lifecycle: draft", "req_lifecycle: archived"
            ),
            encoding="utf-8",
        )
        if fields:
            _set_fields(path, **fields)
    else:
        _set_fields(path, req_lifecycle=lifecycle, **fields)


def _invoke(*args: object, expected: int = 0) -> str:
    result = CliRunner().invoke(okfreq, [str(arg) for arg in args])
    assert result.exit_code == expected, result.output
    return result.output


def _json_status(path: Path, identifier: str) -> str:
    records = json.loads(path.read_text(encoding="utf-8"))["requirements"]
    record = next(r for r in records if r["id"] == identifier)
    return str(record["stakeholder_test_coverage"]["status"])


def _mark_both_use_cases(project: Path, mode: str) -> None:
    """Test SWRS_1 and SWRS_2, and everything else the coverage mode asks of a use case."""
    if mode == NEW_MODE:
        text = (
            f"# {TESTS} {SWRS_1}#S1\n# {TESTS} {SWRS_1}#S2\n# {TESTS} {STRS_1}#S1\n"
            f"# {TESTS} {STRS_1}#S2\n# {ACCEPTS} {STRS_1}#S1\n# {ACCEPTS} {STRS_1}#S2\n"
            f"# {TESTS} {SWRS_2}\n# {ACCEPTS} {STRS_2}\n"
        )
    else:
        text = f"# {TESTS} {SWRS_1}\n# {TESTS} {STRS_1}\n# {TESTS} {SWRS_2}\n# {TESTS} {STRS_2}\n"
    _write(project, "tests/test_modes.py", text)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S10
@Parametrization.autodetect_parameters()
@Parametrization.case(name="default-mode", mode="linked-swrs")
@Parametrization.case(name="validation-test", mode="linked-swrs-and-validation-test")
@Parametrization.case(name="acceptance-paths", mode=NEW_MODE)
def test_retired_behaviours_do_not_decide_a_use_case_in_any_mode(tmp_path: Path, mode: str) -> None:
    """A use case whose active behaviours meet the rule is tested in both HTML reports, as the
    JSON report of the same run says ``missing``; one with only retired behaviours is not."""
    root = make_project(tmp_path / "p", mode)
    project = tmp_path / "p"
    _retire(_make(root, "SwRS", "Gone", [STRS_1]), "deprecated")  # untested, retired
    _retire(next(root.rglob(f"{SWRS_2}.md")), "deprecated")  # all of STRS_2's are retired
    _mark_both_use_cases(project, mode)
    out = tmp_path / "out"
    _invoke(
        "generate-report",
        root,
        "--output-json",
        out / "r.json",
        "--output-summary-md",
        out / "r.md",
        "--html-single",
        out / "one.html",
        "--html-site",
        out / "site",
    )
    assert _json_status(out / "r.json", STRS_1) == "missing"  # the retired one is counted there
    assert _json_status(out / "r.json", STRS_2) == "covered"  # and here its tested one is
    single = (out / "one.html").read_text(encoding="utf-8")
    assert states(single, STRS_1) == ("n/a", "yes")
    assert states(single, STRS_2) == ("n/a", "no")  # nothing left to be tested
    home = (out / "site" / "index.html").read_text(encoding="utf-8")
    assert "<strong>1/2</strong><span>StRS covered</span>" in home
    model = build_model(root)
    assert [model.by_id[i].tested for i in (STRS_1, STRS_2)] == ["yes", "no"]
    assert model.stats.strs_covered == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="one-replacement", count=1)
@Parametrization.case(name="three-replacements", count=3)
def test_supersede_replacements_are_named_and_linked(tmp_path: Path, count: int) -> None:
    root = make_project(tmp_path, "linked-swrs")
    new_ids = [_make(root, "SwRS", f"Replacement {n}", [STRS_2]).stem for n in range(1, count + 1)]
    _invoke("supersede", SWRS_2, *new_ids, "--path", root, "--yes")
    frontmatter = next(root.rglob(f"{SWRS_2}.md")).read_text(encoding="utf-8")
    assert ("replaced_by" in frontmatter) is (count > 1)
    files = site_of(root)
    pages = all_pages(files)
    assert f"default/{SWRS_2}/index.html" not in files
    use_case = pages[f"default/{STRS_2}/index.html"]
    note = re.search(r"superseded by (.*?)</span>", use_case, re.S)
    assert note is not None
    assert re.findall(r'href="\.\./([^/"]+)/index.html">', note.group(1)) == new_ids
    for identifier in new_ids:
        assert f"default/{identifier}/index.html" in files
        replaces = _replaces_block(pages[f"default/{identifier}/index.html"])
        assert SWRS_2 in replaces and "superseded by" in replaces
        assert re.findall(r">(SwRS-[\w-]+)</a>", replaces) == new_ids
    assert build_model(root).stats.retired == {"superseded": {"SwRS": 1}}


def _retired_bundle(tmp_path: Path, with_retired: bool) -> Path:
    """Return a bundle, and with ``with_retired`` one retired requirement of each lifecycle."""
    root = make_project(tmp_path, "linked-swrs")
    _write(tmp_path, "src/m.py", f"# {IMPLEMENTS} {SWRS_1}\n")
    _write(tmp_path, "tests/test_m.py", f"# {TESTS} {SWRS_1}\n# {TESTS} {SWRS_2}\n")
    if with_retired:
        _retire(_make(root, "SwRS", "Old one", [STRS_1]), "superseded", superseded_by=SWRS_1)
        _retire(
            _make(root, "SwRS", "Old two", [STRS_1]),
            "deprecated",
            annotation_exemption=True,
            exemption_reason="declarative",
        )
        _retire(
            _make(root, "SwRS", "Old three", [STRS_2]),
            "archived",
            annotation_exemption=True,
            exemption_reason="declarative",
        )
        _retire(_make(root, "StRS", "Old need"), "deprecated")
    return root


def _kept_figures(model: html_model.Model) -> dict[str, Any]:
    """Return every figure of the reports that retired requirements must not change."""
    figures = dataclasses.asdict(model.stats)
    for name in ("retired", "retired_total"):
        figures.pop(name)
    # the part of a scope that counts its retired requirements is the one thing that may change
    for scope in figures.pop("scopes"):
        scope.pop("retired")
        figures.setdefault("scope_rows", []).append(scope)
    for scope in figures.pop("every_scope").values():
        scope.pop("retired")
        figures.setdefault("every_scope_rows", []).append(scope)
    figures["states"] = {r.id: (r.implemented, r.tested) for r in model.active}
    return figures


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S4
def test_retired_requirements_of_every_lifecycle_change_no_figure(tmp_path: Path) -> None:
    plain = _retired_bundle(tmp_path / "a", with_retired=False)
    retired = _retired_bundle(tmp_path / "b", with_retired=True)
    before, after = build_model(plain), build_model(retired)
    assert _kept_figures(before) == _kept_figures(after)
    assert after.stats.retired == {
        "superseded": {"SwRS": 1},
        "deprecated": {"SwRS": 1, "StRS": 1},
        "archived": {"SwRS": 1},
    }
    assert after.stats.retired_total == 4 and before.stats.retired_total == 0
    # the JSON report counts the retired requirement that has no marker exemption
    assert report(retired)["totals"] != report(plain)["totals"]
    one_page = {
        name: html_report.build_html_reports(root, single=True, site=False).single
        for name, root in (("a", plain), ("b", retired))
    }
    page_a, page_b = (one_page[k].decode() for k in ("a", "b"))  # type: ignore[union-attr]
    assert row_ids(page_a) == row_ids(page_b)
    assert [states(page_a, i) for i in row_ids(page_a)] == [
        states(page_b, i) for i in row_ids(page_b)
    ]
    for old in (r.id for r in after.retired):
        assert old not in page_b
    assert (
        "4 requirements are retired (1 archived, 2 deprecated, 1 superseded); "
        "they are not listed or counted above."
    ) in page_b
    assert "No requirement is retired" in page_a


def _figure_counts(single: str) -> tuple[list[str], list[str], list[str]]:
    """Return the four box counts, and the names and counts of the four links of the figure."""
    svg = re.search(r"<svg.*?</svg>", single, re.S)
    assert svg is not None
    boxes = re.findall(r'class="count"[^>]*>([^<]*)</text>', svg.group(0))
    labels = re.findall(r'class="label"[^>]*>([^<]*)</text>', svg.group(0))
    return boxes, labels[0::2], labels[1::2]


def _counted(root: Path) -> dict[str, int]:
    """Count the figure's numbers from the active records of ``report`` and ``marker_scan``."""
    data, scan = report(root), marker_scan(root)
    active = [r for r in data["requirements"] if r["frontmatter"]["req_lifecycle"] == "draft"]
    strs = {r["id"] for r in active if r["tier"] == "StRS"}
    swrs = [r for r in active if r["tier"] == "SwRS"]
    swrs_ids = {r["id"] for r in swrs}
    targets = [r for r in swrs if r["coverage_target"]]
    code = {f for i, files in scan["implemented"].items() if i in swrs_ids for f in files}
    tests = {
        f
        for kind in ("tested", "validation_tests", "accepted")
        for i, files in scan[kind].items()
        if i in strs | swrs_ids
        for f in files
    }
    with_tests = {
        i for kind in ("tested", "validation_tests", "accepted") for i in scan[kind] if i in strs
    }
    return {
        "strs": len(strs),
        "swrs": len(swrs),
        "derive": sum(1 for r in swrs if strs & set(r["derives_from"])),
        "targets": len(targets),
        "implemented": sum(r["implementation"]["status"] == "covered" for r in targets),
        "tested": sum(r["tests"]["status"] == "covered" for r in targets),
        "code": len(code),
        "tests": len(tests),
        "strs_with_tests": len(with_tests),
    }


def _prepared_single_page_bundle(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A bundle with retired requirements, an exempt behaviour, a loose one and two areas."""
    root = _retired_bundle(tmp_path, with_retired=True)
    other = _make(root, "StRS", "Other area need", scope="other").stem
    ids = {
        "other_use_case": other,
        "exempt": _make(
            root, "SwRS", "Exempt rule", [STRS_1], annotation_exemption=True, exemption_reason="x"
        ).stem,
        "loose": _make(
            root, "SwRS", "Loose rule", [STRS_1], derives_from=["StRS-default-777"]
        ).stem,
        "crossing": _make(root, "SwRS", "Crossing rule", [STRS_1, other], scope="other").stem,
        "own_first": _make(root, "SwRS", "Own first rule", [STRS_2, STRS_1]).stem,
    }
    return root, ids


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_diagram_counts_equal_counts_from_the_records_and_the_scan(tmp_path: Path) -> None:
    root, _ids = _prepared_single_page_bundle(tmp_path)
    counted = _counted(root)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    page = single.decode("utf-8")
    boxes, names, links = _figure_counts(page)
    assert boxes == [
        f"{counted['strs']} active",
        f"{counted['swrs']} active",
        plural(counted["code"], "file"),
        plural(counted["tests"], "file"),
    ]
    assert names == ["derives from", "implements", "tests", "tests"]
    assert links == [
        f"{counted['derive']} of {counted['swrs']}",
        f"{counted['implemented']} of {counted['targets']}",
        f"{counted['tested']} of {counted['targets']}",
        f"{counted['strs_with_tests']} of {counted['strs']}",
    ]
    total = re.search(r"<tfoot>(.*?)</tfoot>", page, re.S)
    assert total is not None
    assert re.findall(r"<th[^>]*>([^<]*)</th>", total.group(1)) == [
        "Total",
        str(counted["strs"]),
        str(counted["swrs"]),
        f"{counted['implemented']}/{counted['targets']}",
        f"{counted['tested']}/{counted['targets']}",
    ]
    description = re.search(r"<desc.*?</desc>", page, re.S)
    assert description is not None
    assert f"derive from use cases: {counted['derive']} of {counted['swrs']}" in description.group(
        0
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_single_page_lists_each_behaviour_once_under_its_first_use_case(tmp_path: Path) -> None:
    root, found = _prepared_single_page_bundle(tmp_path)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    page = single.decode("utf-8")
    ids = row_ids(page)
    assert len(ids) == len(set(ids)) == len(build_model(root).active)
    other = found["other_use_case"]
    default, elsewhere = ids[: ids.index(other)], ids[ids.index(other) :]
    # under the first active use case it derives from: STRS_2, not STRS_1
    assert found["own_first"] in default
    assert default.index(STRS_2) < default.index(found["own_first"]) < default.index(found["loose"])
    assert found["own_first"] not in default[default.index(STRS_1) : default.index(STRS_2)]
    # its first use case is in another area: after the use cases of its own area, with its IDs
    assert elsewhere[:2] == [other, found["crossing"]]
    assert found["crossing"] not in default
    assert f"derives from {STRS_1}, {other}" in row_html(page, found["crossing"])
    # a behaviour with no active use case comes after the use cases of its area
    assert "derives from" not in row_html(page, found["loose"])
    assert default.index(found["loose"]) > default.index(STRS_2)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_an_exempt_behaviour_reads_exempt_in_both_columns(tmp_path: Path) -> None:
    root, found = _prepared_single_page_bundle(tmp_path)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    assert states(single.decode("utf-8"), found["exempt"]) == ("exempt", "exempt")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
@Parametrization.autodetect_parameters()
@Parametrization.case(name="default", mode="linked-swrs", words="and every one of them is tested")
@Parametrization.case(
    name="validation",
    mode="linked-swrs-and-validation-test",
    words="a test names the use case itself",
)
@Parametrization.case(name="acceptance", mode=NEW_MODE, words="accepted by a test or waived")
def test_how_to_read_panel_says_what_each_word_means(tmp_path: Path, mode: str, words: str) -> None:
    root = make_project(tmp_path, mode)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    panel = re.search(r'<section class="read">.*?</section>', single.decode(), re.S)
    assert panel is not None
    text = re.sub(r"<[^>]+>", "", panel.group(0))
    assert len(re.findall(r"<li>", panel.group(0))) == 5
    for fragment in (
        "Each line is one requirement",
        "followed, indented, by the behaviours",
        "implemented means that a source file names the requirement in a marker",
        "tested means that a test names it in a marker",
        "does not say that the test ran or passed",
        "A use case counts as tested when",
        "retired behaviours do not count",
        "exempt means",
        "n/a means",
        words,
    ):
        assert fragment in text, fragment


# ------------------------------------------------------------------- live markers on every page
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
def test_pages_show_live_markers_not_the_stale_frontmatter_lists(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    _set_fields(
        next(root.rglob(f"{SWRS_1}.md")),
        implemented_in_files=["src/stale_code.py"],
        tested_in_files=["tests/stale_test.py"],
    )
    _set_fields(next(root.rglob(f"{STRS_1}.md")), tested_in_files=["tests/stale_test.py"])
    files = site_of(root)
    behaviour = all_pages(files)[f"default/{SWRS_1}/index.html"]
    assert "m.py" in behaviour and "test_m.py" in behaviour
    assert "stale_code.py" not in behaviour and "stale_test.py" not in behaviour
    for name, data in files.items():
        if name.endswith((".html", ".js")) and name != "mermaid.min.js":
            assert b"stale_" not in data, name
    assert "test_m.py" in files["search-index.js"].decode("utf-8")
    model = build_model(root)
    assert model.by_id[SWRS_1].implemented_in == ["src/m.py"]
    assert model.by_id[SWRS_1].tested_in == ["tests/test_m.py"]


# ------------------------------------------------------------------------------------ source links
def _answers(monkeypatch: pytest.MonkeyPatch, answers: dict[tuple[str, ...], str]) -> None:
    monkeypatch.setattr(html_model, "_git", lambda _project, *args: answers.get(args))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="other-host",
    answers={
        ("remote", "get-url", "origin"): "git@gitlab.example.org:o/r.git",
        ("rev-parse", "HEAD"): "c" * 40,
        ("rev-parse", "--show-prefix"): "",
    },
)
@Parametrization.case(
    name="github-but-no-commit-yet",
    answers={("remote", "get-url", "origin"): "https://tok:en@github.com/o/r.git"},
)
@Parametrization.case(name="no-origin", answers={("rev-parse", "HEAD"): "c" * 40})
def test_source_links_stay_plain_text_through_the_real_resolve_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answers: dict[tuple[str, ...], str]
) -> None:
    root = rich_project(tmp_path)
    _answers(monkeypatch, answers)
    assert SourceLinks.resolve(tmp_path) == SourceLinks()
    model = build_model(root)
    assert model.links == SourceLinks()
    files = site_of(root)
    pages = all_pages(files)
    behaviour = pages[f"default/{SWRS_1}/index.html"]
    assert "m.py" in behaviour
    for name, text in pages.items():
        assert "github.com" not in text and "gitlab" not in text, name
        assert "cccccccc" not in text, name
        assert '<a class="src"' not in text, name
    assert not re.search(r'<a [^>]*href="https?:', behaviour)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S2
@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_a_real_repository_on_github_with_no_commit_yet_gives_plain_text(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    for args in (["init", "-q"], ["remote", "add", "origin", "git@github.com:o/r.git"]):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)
    assert SourceLinks.resolve(tmp_path) == SourceLinks()
    pages = all_pages(site_of(root))
    assert all("github.com" not in text for text in pages.values())


# ---------------------------------------------------------------------- diagrams and map tags
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_a_diagram_mermaid_may_refuse_shows_its_text_and_the_failure_line(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    page = all_pages(site_of(root))[f"default/{STRS_1}/index.html"]
    assert '<pre class="mermaid">flowchart LR' in page
    assert "Export &lt;b&gt;" in page  # the text of the fence, escaped, is readable without script
    assert '<p class="ucd-fail" hidden>The diagram could not be drawn' in page
    assert "function fail(){if(note){note.hidden=false}}" in page
    assert ".catch(fail)" in page and "securityLevel:'strict'" in page


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S5
def test_a_behaviour_the_paths_do_not_cite_is_tagged_not_on_the_map(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    extra = _make(root, "SwRS", "Uncited", [STRS_1]).stem
    pages = all_pages(site_of(root))
    use_case = pages[f"default/{STRS_1}/index.html"]
    assert use_case.count("not on the map") == 1
    start = use_case.index(f'<span class="id">{extra}</span>')
    end = use_case.index("</a>", start)
    assert "not on the map" in use_case[start:end]
    cited = use_case.index(f'<span class="id">{SWRS_1}</span>')
    assert "not on the map" not in use_case[cited : use_case.index("</a>", cited)]
    # a use case that writes no path has no map, so nothing is "not on the map"
    assert "not on the map" not in pages[f"default/{STRS_2}/index.html"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S1
def test_file_lists_are_sorted_whatever_order_the_scan_gives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_project(tmp_path)
    for name in ("z_last", "a_first", "m_middle"):
        _write(tmp_path, f"src/{name}.py", f"# {IMPLEMENTS} {SWRS_1}\n")
        _write(tmp_path, f"tests/test_{name}.py", f"# {TESTS} {SWRS_1}#S1\n")
    expected_src = ["src/a_first.py", "src/m_middle.py", "src/z_last.py"]
    expected_tests = [f"tests/test_{n}.py" for n in ("a_first", "m_middle", "z_last")]
    real_report = html_model.report

    def reversed_report(path: Path) -> dict[str, Any]:
        data = real_report(path)
        for record in data["requirements"]:
            for key in ("implementation", "tests"):
                record[key]["files"] = sorted(record[key]["files"], reverse=True)
        return data

    monkeypatch.setattr(html_model, "report", reversed_report)
    req = build_model(root).by_id[SWRS_1]
    assert req.implemented_in == expected_src
    assert req.tested_in == expected_tests


# ---------------------------------------------------------------- scope titles and descriptions
def _scope_site(tmp_path: Path, scopes: str | None = None) -> tuple[Path, dict[str, str]]:
    from tests.scope_support import DESCRIBED, scoped_bundle

    root = scoped_bundle(tmp_path, DESCRIBED if scopes is None else scopes)
    return root, {name: data.decode("utf-8") for name, data in site_of(root).items()}


def _search_payload(files: dict[str, str]) -> list[dict[str, str]]:
    text = files["search-index.js"]
    return json.loads(text[len("window.SEARCH=") : -2])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S11
def test_site_shows_the_title_and_description_of_a_scope_where_the_area_is_named(
    tmp_path: Path,
) -> None:
    _, files = _scope_site(tmp_path)
    home, beta = files["index.html"], files["beta/index.html"]
    # Addresses stay the identifier, whatever the title.
    assert set(files) >= {"alpha/index.html", "beta/index.html", "gamma/index.html"}
    assert not any("Beta" in name for name in files)
    assert '<a href="beta/index.html">Beta *area*</a>' in home
    assert (
        "The <strong>second</strong> area, see <code>source_dirs</code> and "
        '<a href="https://example.org/beta" rel="noopener noreferrer">docs</a>.'
    ) in home
    # A scope without title keeps its identifier and an empty description cell.
    assert '<a class="arow" href="gamma/index.html">' in home and ">gamma</span>" in home
    # The area page: title as the heading, identifier beside, description under it.
    assert (
        '<p class="eyebrow"><span class="sw area-1"></span>'
        'Area <code class="scope-id">beta</code></p>'
    ) in beta
    assert "<h1>Beta *area*</h1>" in beta
    assert '<p class="lead">The <strong>second</strong> area' in beta
    assert "<title>Beta *area*: use cases and behaviours | demo requirements</title>" in beta
    assert '<meta name="description" content="The second area, see source_dirs and docs.">' in beta
    assert '<span aria-current="page">Beta *area*</span>' in beta
    # The use case and behaviour pages name the area by its title in the trail.
    assert "Beta *area*" in files["beta/StRS-default-002/index.html"]
    assert "Beta *area*" in files["beta/SwRS-default-003/index.html"]
    # An undescribed scope's page is unchanged: identifier only, no description paragraph.
    gamma = files["gamma/index.html"]
    assert "<h1>gamma</h1>" in gamma and "Area <code>" not in gamma
    assert '<p class="lead">' not in gamma


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S11
def test_apart_scopes_are_listed_after_the_others_in_grey(tmp_path: Path) -> None:
    from okf_schema.okfreq.html_model import APART_COLOUR, AREA_COLOURS

    _, files = _scope_site(tmp_path)
    home = files["index.html"].split("<h2>What the requirements are</h2>")[0]
    assert APART_COLOUR == "#737373" and APART_COLOUR not in AREA_COLOURS
    assert home.count("<h3>Other areas</h3>") == 1
    main, other = home.split("<h3>Other areas</h3>")
    assert (
        "beta/index.html" in main and "gamma/index.html" in main and "alpha/index.html" not in main
    )
    assert "alpha/index.html" in other and "beta/index.html" not in other
    assert 'class="sw area-apart"' in other
    # The grey takes none of the colours of the others.
    assert 'class="sw area-1"' in main
    assert 'class="sw area-2"' in main
    assert "area-apart" not in main
    # An apart scope stays in the tables of the other pages and in the search.
    assert '<td><a href="alpha/index.html">Alpha</a></td>' in files["index.html"]
    assert any(item["t"] == "Alpha" for item in _search_payload(files))
    # Nothing apart: no second heading.
    from tests.scope_support import BARE

    _, plain = _scope_site(tmp_path / "plain", BARE)
    assert "Other areas" not in plain["index.html"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S11
def test_a_site_with_only_apart_scopes_lists_them_once(tmp_path: Path) -> None:
    only = "scopes:\n  alpha: {apart: true}\n  beta: {apart: true}\n  gamma: {apart: true}\n"
    _, files = _scope_site(tmp_path, only)
    home = files["index.html"].split("<h2>What the requirements are</h2>")[0]
    assert home.count('class="areas"') == 1
    assert home.index("<h2>Areas</h2>") < home.index("Other areas") < home.index('class="areas"')
    assert all(f"{name}/index.html" in home for name in ("alpha", "beta", "gamma"))
    assert home.count('class="sw area-apart"') == 3


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_a_project_describing_no_scope_gets_the_pages_it_had(tmp_path: Path) -> None:
    from tests.scope_support import BARE

    _, files = _scope_site(tmp_path, BARE)
    home = files["index.html"]
    for name in ("alpha", "beta", "gamma"):
        assert f'<a class="arow" href="{name}/index.html">' in home
        page = files[f"{name}/index.html"]
        assert f"<h1>{name}</h1>" in page and '<p class="lead">' not in page
        assert "Area <code>" not in page
    assert 'class="desc"></span>' in home and "Other areas" not in home
    assert all("m" not in item or item["k"] != "Area" for item in _search_payload(files))
    # Colours are given in the order of the areas, as before.
    colours = re.findall(r'class="sw (area-[0-9a-z]+)"', home)
    assert colours[:3] == ["area-1", "area-2", "area-3"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="script", text="<script>alert(1)</script>", absent=("<script>alert",))
@Parametrization.case(
    name="tag", text="a <b>bold</b> <img src=x onerror=y>", absent=("<b>bold", "<img src=x")
)
@Parametrization.case(
    name="relative link",
    text="[x](../secret.md) [y](#top)",
    absent=('href="../secret', 'href="#top'),
)
@Parametrization.case(
    name="script link",
    text="[x](javascript:alert(1)) [m](mailto:a@b.c)",
    absent=('href="javascript', 'href="mailto'),
)
@Parametrization.case(name="image", text="![alt](https://example.org/i.png)", absent=("<img",))
@Parametrization.case(
    name="quote in link", text='[x](https://e.org/"onmouseover="y)', absent=('onmouseover="',)
)
def test_description_markup_is_converted_safely(
    tmp_path: Path, text: str, absent: tuple[str, ...]
) -> None:
    import yaml

    scopes = (
        "scopes:\n  alpha:\n    title: Alpha\n    description: "
        + yaml.safe_dump(text).strip()
        + "\n"
    )
    root, files = _scope_site(tmp_path, scopes)
    single = (html_report.build_html_reports(root, single=True, site=False).single or b"").decode()
    for name, page in (*files.items(), ("single", single)):
        if name.endswith((".js", ".css")):
            continue
        for needle in absent:
            assert needle not in page, (name, needle)
    assert "javascript:" not in files["alpha/index.html"].replace("javascript:alert(1)", "")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S4
def test_description_converter_covers_the_allowed_marks_only() -> None:
    from okf_schema.okfreq.html_common import description_html, description_text

    assert description_html("a *b* **c** `d <e>` snake_case_name _f_") == (
        "a <em>b</em> <strong>c</strong> <code>d &lt;e&gt;</code> snake_case_name <em>f</em>"
    )
    assert description_html("[a](http://x.org/p?q=1&r=2) [b](HTTPS://X.ORG)") == (
        '<a href="http://x.org/p?q=1&amp;r=2" rel="noopener noreferrer">a</a> '
        '<a href="HTTPS://X.ORG" rel="noopener noreferrer">b</a>'
    )
    assert description_html("line one\nline *two*\n") == "line one line <em>two</em>"
    assert description_html("unclosed *mark and `code") == "unclosed *mark and `code"
    assert "<a" not in description_html("[a](ftp://x.org) [b](x.html) [c]()")
    assert description_html("# not a heading\n- not a list\n> not a quote") == (
        "# not a heading - not a list &gt; not a quote"
    )
    assert description_text("a *b* **c** `d` [e](https://x.org)\nnext") == "a b c d e next"
    assert description_text("") == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S4
def test_a_title_is_plain_text_even_with_markup(tmp_path: Path) -> None:
    scopes = (
        "scopes:\n  alpha:\n    title: '<b>Alpha</b> & <script>x</script>'\n    description: d\n"
        "  beta: {}\n"
    )
    root, files = _scope_site(tmp_path, scopes)
    single = (html_report.build_html_reports(root, single=True, site=False).single or b"").decode()
    escaped = "&lt;b&gt;Alpha&lt;/b&gt; &amp; &lt;script&gt;x&lt;/script&gt;"
    assert escaped in files["index.html"] and escaped in files["alpha/index.html"]
    assert escaped in single
    for name, page in (*files.items(), ("single", single)):
        if not name.endswith((".js", ".css")):
            assert "<script>x" not in page and "<b>Alpha" not in page, name
    titles = [item["t"] for item in _search_payload(files)]
    assert "<b>Alpha</b> & <script>x</script>" in titles
    assert "<" not in files["search-index.js"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_search_finds_an_area_by_its_title_and_description(tmp_path: Path) -> None:
    _, files = _scope_site(tmp_path)
    items = {item["s"].split()[0]: item for item in _search_payload(files) if item["k"] == "Area"}
    assert items["beta"]["t"] == "Beta *area*"
    assert items["beta"]["m"] == "The second area, see source_dirs and docs."
    assert "m" not in items["gamma"]
    # A requirement is found by its scope's title, shown with its identifier.
    behaviour = next(i for i in _search_payload(files) if i.get("i") == "SwRS-default-003")
    assert behaviour["m"] == "Beta *area*" and "beta" in behaviour["s"]
    # An undescribed scope adds nothing to a requirement's entry.
    send = next(i for i in _search_payload(files) if i.get("i") == "SwRS-default-002")
    assert "m" not in send
    assert '(x.m || "")' in files["viewer.js"]
    assert "<" not in files["search-index.js"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S11
def test_single_page_shows_title_code_identifier_and_description(tmp_path: Path) -> None:
    from tests.scope_support import DESCRIBED

    root, _ = _scope_site(tmp_path)
    single = (html_report.build_html_reports(root, single=True, site=False).single or b"").decode()
    assert "<script" not in single and "<link" not in single
    assert (
        '<th colspan=4>Beta *area* <code>beta</code> <span class="adesc">'
        "The <strong>second</strong>"
    ) in single
    assert (
        '<th colspan=4>Alpha <code>alpha</code> <span class="adesc">The first area.</span></th>'
        in single
    )
    # A scope with no title keeps its identifier alone, as before.
    assert re.search(r"<th colspan=4>gamma</th>", single)
    # The order follows the file: beta, alpha, then gamma.
    assert (
        single.index("<td>Beta *area*</td>")
        < single.index("<td>Alpha</td>")
        < single.index("<td>gamma</td>")
    )
    assert DESCRIBED  # the fixture is the one the site tests read


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S11
def test_model_orders_the_areas_and_gives_them_their_text(tmp_path: Path) -> None:
    from tests.scope_support import write_scopes

    root, _ = _scope_site(tmp_path)
    model = build_model(root)
    assert [area.id for area in model.areas] == ["beta", "alpha", "gamma"]
    beta, alpha, gamma = model.areas
    assert (beta.title, beta.apart, alpha.apart, gamma.apart) == ("Beta *area*", False, True, False)
    assert gamma.title == "gamma" and gamma.description == ""
    # Only the colours of areas that are not apart are used up.
    assert [a.colour for a in model.areas] == [
        html_model.AREA_COLOURS[0],
        html_model.APART_COLOUR,
        html_model.AREA_COLOURS[1],
    ]
    # With nothing described, the order is the one a project had.
    write_scopes(root, "scopes:\n  gamma: {}\n  alpha: {}\n")
    assert [a.id for a in build_model(root).areas] == ["gamma", "alpha", "beta"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_the_pages_of_this_repository_name_their_scopes_by_title() -> None:
    config = (REPO_ROOT / "requirements" / "config.yml").read_text(encoding="utf-8")
    from ruamel.yaml import YAML

    scopes = YAML(typ="safe").load(config)["scopes"]
    assert {"core", "okfkb", "okfreq"} <= set(scopes)
    for name in ("core", "okfkb", "okfreq"):
        assert scopes[name].get("title") and scopes[name].get("description"), name
    model = build_model(REPO_ROOT / "requirements")
    titles = {area.id: area.title for area in model.areas}
    for name in ("core", "okfkb", "okfreq"):
        assert titles[name] == scopes[name]["title"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_the_site_built_from_this_repository_shows_the_titles_of_its_scopes() -> None:
    from ruamel.yaml import YAML

    config = (REPO_ROOT / "requirements" / "config.yml").read_text(encoding="utf-8")
    scopes = YAML(typ="safe").load(config)["scopes"]
    site = site_of(REPO_ROOT / "requirements")
    home = site["index.html"].decode("utf-8")
    for name in ("core", "okfkb", "okfreq"):
        title = scopes[name]["title"]
        assert title.isascii() and "&" not in title and "<" not in title
        assert title in home, name
        assert title in site[f"{name}/index.html"].decode("utf-8"), name


# --------------------------------------------------------------- the chunks: bodies and manifest
EXCLUDED_ELEMENTS = {"html", "head", "body", "main", "header", "footer", "script", "style", "link"}
HOOK_IDS = {"history", "search", "search-open", "search-close", "q", "results"}


class _Tags(HTMLParser):
    """Collect the elements, the ids and the classes of an HTML fragment."""

    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.ids: list[str] = []
        self.classes: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        for name, value in attrs:
            if name == "id" and value:
                self.ids.append(value)
            if name == "class" and value:
                self.classes.update(value.split())


def parsed(text: str) -> _Tags:
    tags = _Tags()
    tags.feed(text)
    return tags


def chunks_of(root: Path) -> dict[str, bytes]:
    reports = html_report.build_html_reports(root, single=False, site=False, chunks=True)
    assert reports.chunks is not None
    return reports.chunks


def manifest_of(files: dict[str, bytes]) -> dict[str, Any]:
    return json.loads(files["manifest.json"].decode("utf-8"))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_chunks_have_the_pages_of_the_site_and_the_manifest_last(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    files = chunks_of(root)
    site = site_of(root)
    assert {n for n in files if n.endswith(".html")} == {n for n in site if n.endswith(".html")}
    assert set(files) - set(site) == {"manifest.json"}
    assert list(files)[-1] == "manifest.json"
    assert "mermaid.min.js" not in files and not any("schema" in name for name in files)
    for name in ("viewer.css", "viewer.js"):
        assert files[name] == site[name]
    assert files["search-index.js"].startswith(b"window.SEARCH=")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_the_bodies_are_fragments_with_one_wrapper_and_one_heading(tmp_path: Path) -> None:
    root = scoped_bundle_with_diagram(tmp_path)
    for name, data in all_pages(chunks_of(root)).items():
        text = data
        assert text.startswith('<div class="okfreq-report'), name
        tags = parsed(text)
        assert not EXCLUDED_ELEMENTS & set(tags.tags), name
        assert "<!doctype" not in text.lower() and "crumbs" not in tags.classes, name
        assert tags.tags.count("h1") == 1, name
        assert not HOOK_IDS & set(tags.ids), name
        assert not {"top", "hist", "hist-label", "search", "results"} & tags.classes, name
        for button in re.findall(r"<button[^>]*data-play[^>]*>", text):
            assert " hidden" in button, name


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_the_wrapper_of_a_scope_page_carries_its_colour_class(tmp_path: Path) -> None:
    from tests.scope_support import DESCRIBED, scoped_bundle

    pages = all_pages(chunks_of(scoped_bundle(tmp_path, DESCRIBED)))
    assert pages["index.html"].startswith('<div class="okfreq-report">')
    assert pages["beta/index.html"].startswith('<div class="okfreq-report area-1">')
    assert pages["gamma/index.html"].startswith('<div class="okfreq-report area-2">')
    assert pages["alpha/index.html"].startswith('<div class="okfreq-report area-apart">')


def scoped_bundle_with_diagram(tmp_path: Path) -> Path:
    """Return the rich bundle, whose use case has a diagram and four paths."""
    return rich_project(tmp_path)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S12
def test_the_site_page_holds_exactly_the_body_of_the_chunk(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    files = chunks_of(root)
    for name, data in all_pages(site_of(root)).items():
        chunk = STAMP.sub("<time>", files[name].decode("utf-8").rstrip("\n"))
        assert f"<main>\n{chunk}\n</main>" in STAMP.sub("<time>", data), name


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_every_link_between_chunks_resolves_in_the_folder(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path))
    assert check_links(files) > 5
    for name, text in all_pages(files).items():
        for target in re.findall(r'href="([^"]+)"', text):
            assert not target.startswith("/"), f"{name} links to {target} from the root of a host"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_links_to_files_follow_the_origin_in_the_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = rich_project(tmp_path)
    plain = all_pages(chunks_of(root))[f"default/{SWRS_1}/index.html"]
    assert "github.com" not in plain and '<li><span class="dir">src/</span>m.py</li>' in plain
    answers = {
        ("remote", "get-url", "origin"): "git@github.com:me/proj.git",
        ("rev-parse", "HEAD"): "c" * 40,
        ("rev-parse", "--show-prefix"): "",
    }
    monkeypatch.setattr(html_model, "_git", lambda _project, *args: answers.get(args))
    linked = all_pages(chunks_of(root))[f"default/{SWRS_1}/index.html"]
    assert f'href="https://github.com/me/proj/blob/{"c" * 40}/src/m.py"' in linked


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_chunks_keep_retired_entries_and_show_titles_as_text(tmp_path: Path) -> None:
    files = all_pages(chunks_of(rich_project(tmp_path)))
    assert 'class="brow retired"' in files[f"default/{STRS_2}/index.html"]
    page = files[f"default/{SWRS_1}/index.html"]
    assert "<img" not in page and "&lt;img src=x" in page and "alert(2)" in page
    assert "<script" not in page


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_a_scope_cannot_be_named_manifest_json() -> None:
    assert "manifest.json" in html_model.SITE_FILES
    assert folder_name_problem("manifest.json") == "it is the name of a file of the site"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_the_manifest_is_written_after_every_other_chunk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = rich_project(tmp_path / "p")
    reports = html_report.build_html_reports(root, single=False, site=False, chunks=True)
    written: list[str] = []
    monkeypatch.setattr(html_report, "write_bytes", lambda path, data: written.append(path.name))
    result = html_report.write_html_reports(reports, None, None, tmp_path / "out")
    assert written[-1] == "manifest.json" and written.count("manifest.json") == 1
    assert result == [tmp_path / "out" / "manifest.json"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S3
def test_the_chunks_targets_are_checked_with_their_own_name(tmp_path: Path) -> None:
    reports = html_report.HtmlReports(chunks={"a/index.html": b"", "manifest.json": b""})
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(
        RequirementError, match=r"^--html-chunks: .*file is a file, not a folder\.$"
    ):
        html_report.check_targets(None, None, reports, tmp_path / "file")
    with pytest.raises(RequirementError, match="need two different folders"):
        html_report.check_targets(None, tmp_path / "x", reports, tmp_path / "x")
    html_report.check_targets(None, tmp_path / "x", reports, tmp_path / "y")


def _shown(value: float | None) -> str:
    """Show a manifest percentage as the home page does."""
    if value is None:
        return "n/a"
    return f"{value:.0f}%" if value == int(value) else f"{value:.1f}%"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="rich", kind="rich")
@Parametrization.case(name="scoped", kind="scoped")
@Parametrization.case(name="empty", kind="empty")
def test_the_manifest_is_valid_complete_and_agrees_with_the_pages(
    tmp_path: Path, kind: str
) -> None:
    from jsonschema import Draft202012Validator

    from okf_schema.okfreq.html_manifest import manifest_schema
    from tests.scope_support import DESCRIBED, scoped_bundle

    if kind == "rich":
        root = rich_project(tmp_path)
    elif kind == "scoped":
        root = scoped_bundle(tmp_path, DESCRIBED)
    else:
        root = init_requirements(tmp_path)
        assert isinstance(root, Path)
    files = chunks_of(root)
    manifest = manifest_of(files)
    Draft202012Validator.check_schema(manifest_schema())
    Draft202012Validator(manifest_schema()).validate(manifest)
    assert (
        manifest["manifest_format"] == "okfreq-report-manifest" and manifest["format_version"] == 1
    )
    bodies = [page["body"] for page in manifest["pages"]]
    assert all(body in files for body in bodies)
    assert sorted(bodies) == sorted(n for n in files if n.endswith(".html"))
    paths = {page["path"] for page in manifest["pages"]}
    assert manifest["pages"][0]["path"] == "" and manifest["pages"][0]["level"] == "home"
    for page in manifest["pages"]:
        assert page["breadcrumb"][0] == {"text": "Areas", "target": "" if page["path"] else None}
        assert page["breadcrumb"][-1]["target"] is None
        for crumb in page["breadcrumb"][:-1]:
            assert crumb["target"] in paths
    home = files["index.html"].decode("utf-8")
    shown = re.search(
        r"<strong>([^<]+)</strong><span>implemented \((\d+) of (\d+)\)</span>", home
    ) or pytest.fail("no implemented card")
    figures = manifest["figures"]
    assert (figures["implemented"], figures["coverage_targets"]) == (
        int(shown.group(2)),
        int(shown.group(3)),
    )
    assert _shown(figures["implemented_percent"]) == shown.group(1)
    tested = re.search(r"<strong>([^<]+)</strong><span>tested \((\d+) of", home)
    assert tested and _shown(figures["tested_percent"]) == tested.group(1)
    model = build_model(root)
    for tier, count in figures["active_requirements"].items():
        assert count == sum(1 for r in model.active if r.tier == tier)
    assert figures["active_requirements"]["StRS"] == model.stats.active_strs
    if kind == "empty":
        assert figures["implemented_percent"] is None and figures["tested_percent"] is None
    text = files["manifest.json"].decode("utf-8")
    assert str(tmp_path) not in text and str(tmp_path).replace("\\", "/") not in text
    assert "@" not in text.replace("@implements_req", "").replace("@tests_req", "")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_gives_each_page_its_title_identifier_and_description(tmp_path: Path) -> None:
    from tests.scope_support import DESCRIBED, scoped_bundle

    root = scoped_bundle(tmp_path, DESCRIBED)
    manifest = manifest_of(chunks_of(root))
    pages = {page["path"]: page for page in manifest["pages"]}
    from okf_schema.okfreq.html_pages import HOME_DESCRIPTION

    home = pages[""]
    assert (home["title"], home["id"], home["description"]) == (
        "Requirements",
        None,
        HOME_DESCRIPTION,
    )
    assert home["scope"] is None and home["colour"] is None
    beta, gamma = pages["beta"], pages["gamma"]
    assert (beta["level"], beta["id"], beta["title"], beta["scope"]) == (
        "scope",
        None,
        "Beta *area*",
        "beta",
    )
    assert beta["description"] == "The second area, see source_dirs and docs."
    assert gamma["title"] == "gamma" and gamma["description"] is None
    assert beta["breadcrumb"] == [
        {"text": "Areas", "target": ""},
        {"text": "Beta *area*", "target": None},
    ]
    use_case = pages[f"alpha/{STRS_1}"]
    model = build_model(root)
    req = model.by_id[STRS_1]
    assert (use_case["level"], use_case["id"], use_case["title"]) == ("use-case", STRS_1, req.title)
    assert use_case["description"] == (req.user_need or req.description or None)
    behaviour = pages[f"alpha/{SWRS_1}"]
    assert (behaviour["level"], behaviour["title"]) == ("behaviour", model.by_id[SWRS_1].title)
    assert behaviour["description"] == model.by_id[SWRS_1].description
    assert behaviour["breadcrumb"][-2:] == [
        {"text": STRS_1, "target": f"alpha/{STRS_1}"},
        {"text": SWRS_1, "target": None},
    ]
    assert behaviour["scope"] == "alpha" and behaviour["colour"] == html_model.APART_COLOUR


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_the_manifest_gives_both_forms_of_a_scope_description(tmp_path: Path) -> None:
    from tests.scope_support import DESCRIBED, scoped_bundle

    scopes = {
        s["id"]: s for s in manifest_of(chunks_of(scoped_bundle(tmp_path, DESCRIBED)))["scopes"]
    }
    beta = scopes["beta"]
    assert beta["title"] == "Beta *area*"
    assert beta["description"] == (
        "The **second** area, see `source_dirs` and [docs](https://example.org/beta)."
    )
    assert beta["description_html"] == (
        "The <strong>second</strong> area, see <code>source_dirs</code> and "
        '<a href="https://example.org/beta" rel="noopener noreferrer">docs</a>.'
    )
    assert scopes["gamma"]["description"] is None and scopes["gamma"]["description_html"] is None
    assert scopes["gamma"]["title"] == "gamma" and scopes["gamma"]["apart"] is False
    assert scopes["alpha"]["apart"] is True and scopes["alpha"]["colour"] == html_model.APART_COLOUR
    assert (
        scopes["beta"]["colour"] == html_model.AREA_COLOURS[0] and scopes["beta"]["path"] == "beta"
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_a_description_with_html_stays_source_and_becomes_text(tmp_path: Path) -> None:
    from tests.scope_support import scoped_bundle

    scopes = (
        "scopes:\n  alpha:\n    description: 'Say <script>x()</script> and <b>this</b>.'\n"
        "    source_dirs: [src]\n    test_dirs: [tests]\n"
    )
    root = scoped_bundle(
        tmp_path, scopes, {STRS_1: "alpha", SWRS_1: "alpha", STRS_2: "alpha", SWRS_2: "alpha"}
    )
    first = manifest_of(chunks_of(root))["scopes"][0]
    assert first["description"] == "Say <script>x()</script> and <b>this</b>."
    assert (
        first["description_html"]
        == "Say &lt;script&gt;x()&lt;/script&gt; and &lt;b&gt;this&lt;/b&gt;."
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_diagram_is_the_text_of_the_one_mermaid_element(tmp_path: Path) -> None:
    files = chunks_of(rich_project(tmp_path))
    manifest = manifest_of(files)
    with_diagram = [page for page in manifest["pages"] if "diagram" in page]
    assert [page["path"] for page in with_diagram] == [f"default/{STRS_1}"]
    body = files[with_diagram[0]["body"]].decode("utf-8")
    found = re.findall(r'<pre class="mermaid">(.*?)</pre>', body, re.DOTALL)
    assert len(found) == 1 and html.unescape(found[0]) == with_diagram[0]["diagram"]
    assert "Export <b>" in with_diagram[0]["diagram"] and "Export &lt;b&gt;" in found[0]
    assert all("diagram" not in page for page in manifest["pages"] if page not in with_diagram)
    assert "<pre" not in files[f"default/{STRS_2}/index.html"].decode("utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_lists_every_requirement_with_its_scope_path_and_state(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    manifest = manifest_of(chunks_of(root))
    listed = manifest["requirements"]
    data = report(root)
    assert set(listed) == {r["id"] for r in data["requirements"]}
    for record in data["requirements"]:
        entry = listed[record["id"]]
        active = record["frontmatter"].get("req_lifecycle") not in html_model.RETIRED_LIFECYCLES
        assert entry["scope"] == record["scope"] and entry["active"] is active, record["id"]
        assert entry["path"] == (f"{record['scope']}/{record['id']}" if active else None)
    assert listed[SWRS_2]["path"] is None and listed[SWRS_2]["active"] is False
    assert listed[SWRS_1]["path"] == f"default/{SWRS_1}"
    pages = {page["path"] for page in manifest["pages"]}
    assert all(entry["path"] in pages for entry in listed.values() if entry["path"])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_holds_no_owner_address_and_no_body(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    _set_fields(next(root.rglob(f"{STRS_1}.md")), owner_email="secret.owner@example.org")
    text = chunks_of(root)["manifest.json"].decode("utf-8")
    assert "secret.owner" not in text and "<div" not in text and "<h1" not in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S2
def test_the_manifest_schema_accepts_keys_it_does_not_know(tmp_path: Path) -> None:
    from jsonschema import Draft202012Validator

    from okf_schema.okfreq.html_manifest import manifest_schema

    manifest = manifest_of(chunks_of(rich_project(tmp_path)))
    manifest["added_later"] = {"x": 1}
    manifest["pages"][0]["added_later"] = True
    Draft202012Validator(manifest_schema()).validate(manifest)
    manifest["format_version"] = 2
    assert list(Draft202012Validator(manifest_schema()).iter_errors(manifest))


# -- The white theme: no cream left, white page, light only, readable text -------------------------

CREAM_VALUES = [
    "f5f1e8",
    "fbf8f1",
    "ede6da",
    "efe9dd",
    "d6cdbd",
    "cfc5b2",
    "5e5850",
    "a89d89",
    "fffdf8",
    "faf7f0",
    "f4f0e6",
    "d9d3c4",
    "6e6a60",
    "f1ecdd",
    "f6f2e6",
    "2b2a27",
    "a14e32",
    "b05a3c",
    "78716c",
    "938d89",
    "bb806b",
]
DOCS_SHEET = Path("docs/source/_static/okfreq-report.css")
TEXT_SETTINGS = ("ink", "soft", "link", "p1", "p2", "p3", "nom", "bnd", "ref", "missing")
SURFACE_SETTINGS = ("bg", "paper", "code-bg")


def _shipped(name: str) -> str:
    return (REPO_ROOT / "src" / "okf_schema" / "okfreq" / "html_assets" / name).read_text(
        encoding="utf-8"
    )


def _default_settings() -> dict[str, str]:
    """Return the default ``--okfreq-*`` values of the shipped stylesheet."""
    block = re.search(r"\{(--okfreq-bg:[^}]*)\}", _shipped("viewer.css"))
    assert block is not None
    return dict(re.findall(r"--okfreq-([\w-]+):([^;]+)", block.group(1)))


def _luminance(colour: str) -> float:
    channels = [int(colour.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _rules_declaring(sheet: str, pattern: str) -> set[str]:
    """Return the selectors of the rules of a sheet whose declarations match ``pattern``."""
    text = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    return {
        selector.strip()
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)
        if re.search(pattern, body)
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_no_cream_value_is_left_in_the_stylesheet_the_frame_the_diagram_theme_or_the_single_page(
    tmp_path: Path,
) -> None:
    from okf_schema.okfreq.html_pages import MERMAID_THEME

    root = rich_project(tmp_path)
    files = site_of(root)
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    where = {
        "viewer.css": _shipped("viewer.css"),
        "site.css": _shipped("site.css"),
        "the written viewer.css": files["viewer.css"].decode("utf-8"),
        "the written site.css": files["site.css"].decode("utf-8"),
        "the diagram theme": MERMAID_THEME,
        "the use case page": files[f"default/{STRS_1}/index.html"].decode("utf-8"),
        "the home page": files["index.html"].decode("utf-8"),
        "the one page": single.decode("utf-8"),
        "the Read the Docs stylesheet": (REPO_ROOT / DOCS_SHEET).read_text(encoding="utf-8"),
    }
    for name, text in where.items():
        found = [value for value in CREAM_VALUES if value in text.lower()]
        assert not found, (name, found)
    assert "cream" not in where["viewer.css"].lower()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_the_page_is_white_and_stays_white_in_a_dark_system(tmp_path: Path) -> None:
    root = rich_project(tmp_path)
    files = site_of(root)
    settings = _default_settings()
    assert settings["bg"] == "#ffffff" and settings["paper"] == "#fafafa"
    assert settings["code-bg"] == "#f2f2f2" and settings["quote-bg"] == "#f5f5f5"
    assert settings["line"] == "#d9d9d9" and settings["faint"] == "#cccccc"
    assert settings["soft"] == "#595959" and settings["alt"] == "#8c8c8c"
    assert settings["ink"] == "#000000"
    assert settings["link"] == "#333333" and settings["focus"] == "#333333"
    for grey in ("p1", "area-apart"):
        assert _is_grey(settings[grey]), grey
    frame = files["site.css"].decode("utf-8")
    assert re.search(r":root\{[^}]*color-scheme:light[^}]*--bg:#ffffff;--paper:#fafafa", frame)
    assert re.search(r"body\{[^}]*background:var\(--bg\)", frame)
    assert "prefers-color-scheme" not in frame + files["viewer.css"].decode("utf-8")
    assert 'href="site.css"' in files["index.html"].decode("utf-8")
    single = html_report.build_html_reports(root, single=True, site=False).single
    assert single is not None
    page = single.decode("utf-8")
    assert re.search(r"--paper:#fafafa;--bg:#ffffff", page)
    assert re.search(r"body\{[^}]*background:var\(--bg\)", page)
    assert "background:#f2f2f2" in page and "background:#f5f5f5" in page


def _is_grey(colour: str) -> bool:
    """Tell whether a ``#rrggbb`` colour has equal red, green and blue."""
    digits = colour.lstrip("#")
    return len(digits) == 6 and digits[0:2] == digits[2:4] == digits[4:6]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_the_neutral_defaults_are_greys_that_stay_readable_and_distinct() -> None:
    settings = _default_settings()
    for name in ("ink", "link", "focus", "p1", "area-apart"):
        assert _is_grey(settings[name]), name
    apart = settings["area-apart"]
    for surface in ("bg", "paper"):
        assert _contrast(apart, settings[surface]) >= 4.5, surface
    assert _contrast(settings["kt"], apart) >= 4.5
    others = ["alt", "soft", "p1"] + [f"area-{n}" for n in range(1, 17)]
    assert all(settings[name] != apart for name in others)
    for surface in ("bg", "paper", "code-bg"):
        assert _contrast(settings["p1"], settings[surface]) >= 4.5, surface
    assert settings["p1"] not in (settings["alt"], apart)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_the_focus_ring_follows_the_focus_setting_and_the_frame_ring_is_dark_grey() -> None:
    viewer, frame = _shipped("viewer.css"), _shipped("site.css")
    outline = r"(?<![\w-])outline:[^;}]*"
    ringed = _rules_declaring(viewer, outline + r"var\(--okfreq-focus\)")
    assert any(":focus-visible" in selector for selector in ringed)
    assert not _rules_declaring(viewer, outline + r"var\(--okfreq-c\)")
    text = re.sub(r"/\*.*?\*/", "", frame, flags=re.S)
    rings = {
        selector.strip(): match.group(0)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)
        if "focus-visible" in selector and (match := re.search(outline, body))
    }
    assert ".top :focus-visible,footer :focus-visible" in rings
    assert ".top:has(.hist:focus-visible) .hist-label" in rings
    for selector, ring in rings.items():
        assert "#333333" in ring, selector
    assert not re.search(r"outline:[^;}]*var\(--c\)", frame)


def _dark_blocks(sheet: str) -> list[dict[str, str]]:
    """Return the settings of the two dark blocks of the Read the Docs stylesheet."""
    text = re.sub(r"/\*.*?\*/", "", sheet, flags=re.S)
    blocks = [
        body
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text)
        if "--okfreq-p1" in body and "--okfreq-area-apart" in body
    ]
    return [dict(re.findall(r"--okfreq-([\w-]+):\s*([^;]+)", body)) for body in blocks]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_the_read_the_docs_dark_blocks_have_neutral_distinct_readable_greys() -> None:
    blocks = _dark_blocks((REPO_ROOT / DOCS_SHEET).read_text(encoding="utf-8"))
    assert len(blocks) == 2
    assert blocks[0] == blocks[1]
    for block in blocks:
        apart, p1 = block["area-apart"].strip(), block["p1"].strip()
        assert _is_grey(apart) and _is_grey(p1)
        assert apart != p1 and block["alt"].strip() not in (apart, p1)
        for surface in ("#131416", "#1a1c1e"):
            assert _contrast(apart, surface) >= 4.5, (apart, surface)
            assert _contrast(p1, surface) >= 4.5, (p1, surface)
        assert _contrast(block["kt"].strip(), apart) >= 4.5


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_the_chunks_carry_the_white_defaults_and_a_host_setting_replaces_them(
    tmp_path: Path,
) -> None:
    files = chunks_of(rich_project(tmp_path))
    sheet = files["viewer.css"].decode("utf-8")
    assert sheet == _shipped("viewer.css")
    assert "--okfreq-bg:#ffffff" in sheet
    # a host sets its own value on .okfreq-report; the delivered rule weighs less than a class
    assert re.search(
        r":where\(\.okfreq-report\):not\(x-o x-o x-o x-o x-o x-o\)\{--okfreq-bg", sheet
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_every_text_colour_reaches_4_5_to_1_on_the_three_surfaces() -> None:
    settings = _default_settings()
    for text in TEXT_SETTINGS:
        for surface in SURFACE_SETTINGS:
            ratio_ = _contrast(settings[text], settings[surface])
            assert ratio_ >= 4.5, (text, surface, round(ratio_, 2))
    for kind in ("nom", "bnd", "ref", "p1", "p2", "p3"):
        assert _contrast(settings["kt"], settings[kind]) >= 4.5, kind
    # the optional steps of the map are lines and marks: 3:1 on the surfaces they sit on
    for surface in ("bg", "paper"):
        assert _contrast(settings["alt"], settings[surface]) >= 3, surface


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S13
def test_counts_beside_headings_use_secondary_text_and_pale_grey_colours_no_text() -> None:
    viewer, frame = _shipped("viewer.css"), _shipped("site.css")
    small = [s for s in _rules_declaring(viewer, r"color:var\(--okfreq-count\)") if "h2 small" in s]
    assert small
    # the count has its own setting, which by default is the secondary text colour
    assert _default_settings()["count"] == "var(--okfreq-soft)"
    assert not list(_rules_declaring(viewer, r"(?<![\w-])color:var\(--okfreq-faint\)"))
    assert not list(_rules_declaring(viewer, r"(?<![\w-])fill:var\(--okfreq-faint\)"))
    assert _rules_declaring(frame, r"(?<![\w-])color:var\(--faint\)") == {".crumbs .sep"}
