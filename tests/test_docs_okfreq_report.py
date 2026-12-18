"""The documentation site publishes the requirements report through the documented contract.

A small Sphinx project uses the shipped extension, template and stylesheet on the example
bundle, so the checks stay independent of the size of this repository's own report.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/source"
EXAMPLE = ROOT / "examples/okfreq-examples/requirements"
CSS = SOURCE / "_static/okfreq-report.css"
FORMATS = SOURCE / "reference/okfreq-report-formats.md"
VIEWER = ROOT / "src/okf_schema/okfreq/html_assets/viewer.css"
CONTROLS = ("history", "search", "search-open", "search-close", "q", "results")
MESSAGE = "okfreq report manifest: format 2 is not supported by this site (supported: 1)."

sys.path.insert(0, str(SOURCE / "_ext"))
import okfreq_report  # noqa: E402


def _project(tmp_path: Path, bundle: Path, *, name: str = "site") -> Path:
    """Write a small Sphinx project that loads the shipped extension and return its folder."""
    project = tmp_path / name
    project.mkdir()
    (project / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(SOURCE / '_ext')!r})\n"
        "project = 'Mini'\n"
        "extensions = ['okfreq_report', 'sphinxcontrib.mermaid']\n"
        "html_theme = 'furo'\n"
        f"templates_path = [{str(SOURCE / '_templates')!r}]\n"
        f"html_static_path = [{str(SOURCE / '_static')!r}]\n"
        f"okfreq_report_bundle = {str(bundle)!r}\n",
        encoding="utf-8",
    )
    (project / "index.rst").write_text("Mini\n====\n\nAn ordinary page.\n", encoding="utf-8")
    return project


def _build(project: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "sphinx",
            "-W",
            "-b",
            "html",
            str(project),
            str(project / "_out/html"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the mini site once and return its HTML folder."""
    project = _project(tmp_path_factory.mktemp("docs"), EXAMPLE)
    result = _build(project)
    assert result.returncode == 0, result.stderr
    return project / "_out/html"


def _manifest(built: Path) -> dict[str, Any]:
    chunks = built.parent / "okfreq-report-chunks"
    return json.loads((chunks / "manifest.json").read_text(encoding="utf-8"))


def test_one_page_per_manifest_entry_and_no_other(built: Path) -> None:
    manifest = _manifest(built)
    expected = {
        (built / "requirements-report" / page["path"] / "index.html").resolve()
        for page in manifest["pages"]
    }
    found = {path.resolve() for path in (built / "requirements-report").rglob("index.html")}
    assert found == expected
    assert len(found) == len(manifest["pages"])


def test_links_and_assets_of_every_report_page_resolve(built: Path) -> None:
    folder = built / "requirements-report"
    for page in folder.rglob("index.html"):
        text = page.read_text(encoding="utf-8")
        for target in re.findall(r'(?:href|src)="([^"#:?]+)(?:#[^"]*)?"', text):
            assert (page.parent / target).exists(), (page, target)
    for name in _manifest(built)["assets"].values():
        assert (folder / name).is_file()


def test_each_page_has_one_h1_and_the_contract_controls_once(built: Path) -> None:
    for page in (built / "requirements-report").rglob("index.html"):
        text = page.read_text(encoding="utf-8")
        assert len(re.findall(r"<h1[\s>]", text)) == 1, page
        for name in CONTROLS:
            assert len(re.findall(rf'\bid="{name}"', text)) == 1, (page, name)
        assert re.search(r'<div class="search okfreq-report"[^>]*data-okfreq-slash="off"', text)


def test_an_ordinary_page_carries_nothing_of_the_report(built: Path) -> None:
    text = (built / "index.html").read_text(encoding="utf-8")
    assert "okfreq-report.css" not in text
    assert "viewer.js" not in text
    assert "viewer.css" not in text
    assert 'id="okfreq-frame"' not in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S1
def test_the_diagram_page_holds_the_drawing_and_loads_no_mermaid_script(built: Path) -> None:
    pages = [
        page
        for page in (built / "requirements-report").rglob("index.html")
        if '<figure class="ucd">' in page.read_text(encoding="utf-8")
    ]
    assert pages
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert re.search(r'<figure class="ucd"><svg[^>]* role="img"', text), page
        assert '<pre class="mermaid">' not in text, page
        assert "mermaid.min.js" not in text, page
    assert not (built / "requirements-report/mermaid.min.js").exists()


def test_a_title_with_markup_is_shown_as_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "A").mkdir()
    (tmp_path / "A/index.html").write_text("<h1>x</h1>", encoding="utf-8")
    manifest = {
        "assets": {"stylesheet": "viewer.css", "script": "viewer.js", "search_index": "s.js"},
        "pages": [
            {
                "path": "A",
                "title": "Use <b>bold</b> & more",
                "description": 'say "hi" <i>',
                "breadcrumb": [
                    {"text": "<u>Areas</u>", "target": ""},
                    {"text": "A", "target": None},
                ],
                "body": "A/index.html",
            }
        ],
    }

    class App:
        outdir = tmp_path / "out/html"

        class builder:  # noqa: N801
            name = "html"

    app: Any = App()
    monkeypatch.setitem(okfreq_report._MANIFESTS, app, manifest)
    monkeypatch.setattr(okfreq_report, "_chunks_folder", lambda _app: tmp_path)
    ((name, context, template),) = list(okfreq_report.collect_pages(app))
    assert (name, template) == ("requirements-report/A/index", "okfreq-report.html")
    assert context["title"] == "Use &lt;b&gt;bold&lt;/b&gt; &amp; more"
    assert "&quot;hi&quot; &lt;i&gt;" in context["metatags"]
    assert context["okfreq_crumbs"][0]["href"] == "../index.html"


def test_a_manifest_format_that_is_not_supported_stops_the_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(bundle: Path, folder: Path) -> None:
        folder.mkdir(parents=True)
        (folder / "manifest.json").write_text(
            json.dumps({"manifest_format": "okfreq-report-manifest", "format_version": 2}),
            encoding="utf-8",
        )

    monkeypatch.setattr(okfreq_report, "run_okfreq", fake)
    from sphinx.errors import ExtensionError

    folder = tmp_path / "chunks"
    fake(EXAMPLE, folder)
    with pytest.raises(ExtensionError) as error:
        okfreq_report.read_manifest(folder)
    assert str(error.value) == MESSAGE


def test_an_unreadable_bundle_stops_with_the_command_error(tmp_path: Path) -> None:
    project = _project(tmp_path, tmp_path / "missing")
    result = _build(project)
    assert result.returncode != 0
    assert "okfreq generate-report failed" in result.stderr
    assert "config.yml" in result.stderr


def _custom_properties(text: str) -> set[str]:
    return set(re.findall(r"(--okfreq-[a-z0-9-]+)\s*:", text))


def test_the_stylesheet_sets_only_settings_the_report_ships() -> None:
    sheet = CSS.read_text(encoding="utf-8")
    shipped = VIEWER.read_text(encoding="utf-8")
    for name in _custom_properties(sheet):
        assert re.search(rf"{re.escape(name)}\s*:", shipped), name


def test_the_stylesheet_uses_only_documented_names() -> None:
    sheet = CSS.read_text(encoding="utf-8")
    contract = FORMATS.read_text(encoding="utf-8")
    for name in _custom_properties(sheet):
        assert name in contract, name
    for name in set(re.findall(r"\.([a-z][a-z0-9-]*)", re.sub(r"\d+\.\d+", "", sheet))):
        assert name in contract or name == "okfreq-report", name


def test_the_stylesheet_never_uses_important() -> None:
    sheet = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    assert "!important" not in sheet


def test_both_dark_cases_carry_every_area_colour() -> None:
    sheet = CSS.read_text(encoding="utf-8")
    names = [f"--okfreq-area-{n}" for n in range(1, 17)] + ["--okfreq-area-apart"]
    dark = re.search(r'body\[data-theme="dark"\] \.okfreq-report\s*\{(.*?)\}', sheet, re.S)
    auto = re.search(
        r"prefers-color-scheme:\s*dark\)\s*\{\s*"
        r'body\[data-theme="auto"\] \.okfreq-report\s*\{(.*?)\}',
        sheet,
        re.S,
    )
    assert dark
    assert auto
    for block in (dark[1], auto[1]):
        for name in names:
            assert re.search(rf"{name}\s*:", block), name


def test_visited_and_hover_rules_reach_the_report() -> None:
    sheet = CSS.read_text(encoding="utf-8")
    assert ".okfreq-report a:visited" in sheet
    assert ".okfreq-report a:hover" in sheet


def test_the_search_dialog_stacks_above_furos_sidebar() -> None:
    sheet = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    rule = re.search(r"\.okfreq-report\.search\s*\{([^}]*)\}", sheet)
    assert rule
    level = re.search(r"z-index:\s*(\d+)", rule[1])
    assert level
    assert int(level[1]) > 50  # Furo: sidebar 30, overlay 20, header 10, right drawer 50


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S5
def test_the_extension_always_asks_okfreq_for_drawn_diagrams(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def fake_run(command: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen.append(command)
        return subprocess.CompletedProcess(command, 1, "", "okfreq: --require-diagrams: no browser")

    monkeypatch.setattr(okfreq_report.subprocess, "run", fake_run)
    monkeypatch.setattr(okfreq_report.shutil, "which", lambda _, path=None: "okfreq")
    from sphinx.errors import ExtensionError

    with pytest.raises(ExtensionError) as error:
        okfreq_report.run_okfreq(EXAMPLE, tmp_path / "chunks")
    assert "--require-diagrams" in seen[0]
    assert "okfreq: --require-diagrams: no browser" in str(error.value)
