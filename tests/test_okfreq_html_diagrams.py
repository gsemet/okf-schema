"""Tests of the use case diagrams that ``okfreq generate-report`` draws as SVG.

Most tests draw in a real headless Chromium (marker ``chromium``; ``just dev`` installs it). The
tests of a missing browser replace the import or the launch and need none.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema.okfreq import html_diagrams
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import RequirementError
from okf_schema.okfreq.css_colours import KEPT_NAMES, NAMED_COLOURS
from okf_schema.okfreq.html_diagrams import (
    DIAGRAM_VARIABLES,
    NO_BROWSER_TEXT,
    draw_diagrams,
    map_sentinels,
    variable_expression,
)
from tests.test_okfreq_acceptance_paths import STRS_1, STRS_2, _set_body, make_project
from tests.test_okfreq_html_report import STRS_BODY, rich_project

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures" / "okfreq"
ASSETS = REPO_ROOT / "src" / "okf_schema" / "okfreq" / "html_assets"
EXAMPLE_SVG = (
    REPO_ROOT / "examples" / "okfreq-examples" / "dist" / "requirements-use-case-diagram.svg"
)
WARNING = f"okfreq: {NO_BROWSER_TEXT}"
FENCE = re.compile(r"^## (?P<head>[^\n]*)\n\n```mermaid\n(?P<source>.*?)\n```", re.M | re.S)

SEQUENCE = (
    "sequenceDiagram\n  actor U as User\n  U->>S: asks\n  S-->>U: answers\n  Note over U,S: done"
)
STATE = "stateDiagram-v2\n  [*] --> Idle\n  Idle --> Busy: start\n  Busy --> [*]"
FLOWCHART = (
    "flowchart LR\n  a[(Store)] -->|writes| b{{Check}}\n  b -.->|maybe| c([End])\n  b --> d{Ok?}"
)

NEUTRAL = {
    "#ffffff": "rgb(255, 255, 255)",
    "#f5f5f5": "rgb(245, 245, 245)",
    "#fafafa": "rgb(250, 250, 250)",
    "#d9d9d9": "rgb(217, 217, 217)",
    "#595959": "rgb(89, 89, 89)",
    "#000000": "rgb(0, 0, 0)",
}
CREAM = {
    "fill": "#fbf8f1",
    "text": "#2b2a27",
    "border": "#d6cdbd",
    "line": "#5e5850",
    "alt": "#efe9dd",
    "note": "#f5f1e8",
    # Mermaid's own note yellow, which Studio's drawing has because it sets no note colour.
    "sticky": "#fff5ad",
}
DARK = {
    "fill": "#1b1b1b",
    "text": "#eeeeee",
    "border": "#3a3a3a",
    "line": "#b0b0b0",
    "alt": "#242424",
    "note": "#2a2a2a",
    "sticky": "#3a3a2a",
}
# Studio's own eight theme variables, exactly (CR-121 02-answers.md): nothing else is set, so
# Mermaid derives the other colours (arrows from the text, notes yellow) the way Studio's does.
STUDIO_THEME = {
    "background": "transparent",
    "primaryColor": "#fbf8f1",
    "primaryTextColor": "#2b2a27",
    "primaryBorderColor": "#d6cdbd",
    "lineColor": "#5e5850",
    "secondaryColor": "#efe9dd",
    "tertiaryColor": "#f5f1e8",
    "fontFamily": 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif',
}


def _stub(identifier: str, source: str, title: str = "Title") -> Any:
    return SimpleNamespace(id=identifier, title=title, file=f"{identifier}.md", diagram=source)


def _model(*items: Any) -> Any:
    return SimpleNamespace(active=list(items))


def _studio(name: str) -> list[tuple[str, str]]:
    """Return ``(ID, Mermaid source)`` for each diagram of a Studio sample file."""
    text = (FIXTURES / name).read_text(encoding="utf-8")
    found: list[tuple[str, str]] = []
    for index, item in enumerate(FENCE.finditer(text)):
        identifier = re.search(r"(StRS-[A-Z0-9-]+)", item.group("head"))
        assert identifier is not None, item.group("head")
        name = identifier.group(1)
        found.append((name if name not in dict(found) else f"{name}-{index}", item.group("source")))
    return found


@pytest.fixture(scope="module")
def chromium() -> None:
    """Fail, with the command to run, when Chromium cannot be started."""
    try:
        draw_diagrams(_model(_stub("StRS-X-001", "flowchart LR\n  a --> b")), require=True)
    except RequirementError as error:
        pytest.fail(f"Chromium cannot start ({error}): run `just dev` to install it.")


@pytest.fixture(scope="module")
def studio_drawn(chromium: None) -> dict[str, str]:
    """Draw the 104 use case diagrams of Studio once."""
    items = _studio("studio_use_case_diagrams.md")
    drawn = draw_diagrams(_model(*(_stub(i, s) for i, s in items)), require=True)
    assert len(items) == 104 and set(drawn) == {i for i, _ in items}
    return drawn


def _project(tmp_path: Path, first: str, second: str | None = None) -> Path:
    root = rich_project(tmp_path)
    body = STRS_BODY.replace("flowchart LR\n  A[Writer] --> B(Export <b>)", first)
    _set_body(next(root.rglob(f"{STRS_1}.md")), body)
    if second is not None:
        _set_body(
            next(root.rglob(f"{STRS_2}.md")),
            f"## Share\n\n### Use case diagram\n\n```mermaid\n{second}\n```\n",
        )
    return root


def _generate(root: Path, out: Path, *extra: str) -> Any:
    return CliRunner().invoke(
        okfreq,
        [
            "generate-report",
            str(root),
            "--html-single",
            str(out / "single.html"),
            "--html-site",
            str(out / "site"),
            "--html-chunks",
            str(out / "chunks"),
            *extra,
        ],
    )


def _figures(text: str) -> list[str]:
    return re.findall(r'<figure class="ucd">(<svg.*?</svg>)</figure>', text, re.S)


_NAME = re.compile(
    r"(?<![\w#.-])(?:" + "|".join(sorted(set(NAMED_COLOURS) - KEPT_NAMES)) + r")(?![\w(-])", re.I
)
_MARKUP = re.compile(r"<style\b[^>]*>.*?</style>|<[^>]+>", re.S)


def _literal_colours(svg: str) -> list[str]:
    """Return every literal colour of a drawing: a hex, rgb or hsl value or any CSS named colour.

    Only markup is read (the style block and the tags), not the text of a label; what is inside
    a ``var()`` is the neutral default and does not count.
    """
    bare = re.sub(r"var\((?:[^()]|\([^()]*\))*\)", "", "".join(_MARKUP.findall(svg)))
    return re.findall(r"#[0-9a-fA-F]{3,8}\b|(?:rgb|hsl)a?\([^)]*\)", bare) + _NAME.findall(bare)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S2
def test_every_named_colour_in_a_style_block_or_attribute_becomes_a_variable() -> None:
    """The names Mermaid writes (``red``, ``black``) and any other are replaced, none is missed."""
    svg = (
        '<svg fill="red" stroke="none"><style>#a .x{color:red;border:1px solid NavY;'
        "fill:transparent;stroke:currentColor;filter:drop-shadow(1px 1px 2px gold)}</style>"
        '<g style="fill: white; color:black"/><text>red and white</text>'
        '<marker fill="rebeccapurple"/></svg>'
    )
    out = map_sentinels(svg)
    assert _literal_colours(out) == []
    assert "<text>red and white</text>" in out
    assert "fill:transparent" in out and "stroke:currentColor" in out and 'stroke="none"' in out
    assert 'fill="' + variable_expression("line") + '"' in out  # red: closest default is the line
    assert "fill: " + variable_expression("fill") + ";" in out
    assert _literal_colours(svg) != []
    assert {"red", "navy", "gold", "white", "black", "rebeccapurple"} <= set(NAMED_COLOURS)
    assert {"none", "transparent", "currentcolor"} == KEPT_NAMES


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S1
@Parametrization.autodetect_parameters()
@Parametrization.case(name="sequence", source=SEQUENCE)
@Parametrization.case(name="state", source=STATE)
@Parametrization.case(name="flowchart", source=FLOWCHART)
@pytest.mark.chromium
def test_each_kind_is_drawn_in_the_site_the_chunks_and_the_single_page(
    chromium: None, tmp_path: Path, source: str
) -> None:
    out = tmp_path / "out"
    result = _generate(_project(tmp_path, source), out)
    assert result.exit_code == 0, result.output
    for page in (
        out / "site" / "default" / STRS_1 / "index.html",
        out / "chunks" / "default" / STRS_1 / "index.html",
        out / "single.html",
    ):
        text = page.read_text(encoding="utf-8")
        assert len(_figures(text)) >= 1, page
        assert re.search(r'<figure class="ucd"><svg[^>]* role="img"', text), page
        assert '<pre class="mermaid">' not in text, page
    assert not (out / "site" / "mermaid.min.js").exists()
    assert not (out / "chunks" / "mermaid.min.js").exists()
    assert "mermaid.run(" not in (out / "site" / "default" / STRS_1 / "index.html").read_text(
        encoding="utf-8"
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S2
@pytest.mark.chromium
def test_studio_diagrams_all_draw_with_no_literal_colour_and_prefixed_ids(
    studio_drawn: dict[str, str],
) -> None:
    for identifier, svg in studio_drawn.items():
        assert svg.startswith("<svg") and 'role="img"' in svg.split(">")[0], identifier
        assert _literal_colours(svg) == [], identifier
        for found in re.findall(r'\sid="([^"]+)"', svg):
            assert found.startswith(f"ucd-{identifier}"), (identifier, found)
        assert "<script" not in svg


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S2
def test_every_default_of_the_drawing_is_the_value_in_viewer_css() -> None:
    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    for group in DIAGRAM_VARIABLES:
        found = re.search(
            rf"var\(--okfreq-diagram-{group}, var\(--okfreq-([\w-]+), (#\w+)\)\)",
            variable_expression(group),
        )
        assert found is not None
        name, default = found.groups()
        declared = re.search(rf"--okfreq-{name}:\s*(#\w+)", css)
        assert declared is not None and declared.group(1) == default, group


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S3
@pytest.mark.chromium
def test_the_same_source_gives_the_same_bytes_whatever_was_drawn_before(
    chromium: None, studio_drawn: dict[str, str]
) -> None:
    items = _studio("studio_mermaid_samples.md")
    first = draw_diagrams(_model(*(_stub(i, s) for i, s in items)), require=True)
    second = draw_diagrams(_model(*(_stub(i, s) for i, s in reversed(items))), require=True)
    assert first == second
    for identifier, svg in first.items():
        assert svg == studio_drawn.get(identifier, svg)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S3
@pytest.mark.chromium
def test_the_example_svg_is_what_the_command_draws(chromium: None, tmp_path: Path) -> None:
    out = tmp_path / "chunks"
    result = CliRunner().invoke(
        okfreq,
        ["generate-report", str(REPO_ROOT / "examples/okfreq-examples"), "--html-chunks", str(out)],
    )
    assert result.exit_code == 0, result.output
    body = next(out.rglob("StRS-CORE-001/index.html")).read_text(encoding="utf-8")
    drawn = _figures(body)[0]
    example = EXAMPLE_SVG.read_text(encoding="utf-8").strip()
    assert example.startswith("<svg") and 'role="img"' in example
    assert re.findall(r'\sid="([^"]+)"', example)[0] == "ucd-StRS-CORE-001"
    assert _literal_colours(example) == []
    if sys.platform.startswith("linux"):
        assert drawn.encode() == example.encode()
    else:
        kinds = lambda svg: sorted(set(re.findall(r"<(\w+)", svg)))  # noqa: E731
        assert kinds(drawn) == kinds(example)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S3
@pytest.mark.chromium
def test_ids_start_with_the_requirement_and_two_drawings_share_none(
    chromium: None, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    result = _generate(_project(tmp_path, FLOWCHART, SEQUENCE), out)
    assert result.exit_code == 0, result.output
    text = (out / "single.html").read_text(encoding="utf-8")
    ids = re.findall(r'\sid="([^"]+)"', text)
    assert len(ids) == len(set(ids))
    figures = _figures(text)
    assert len(figures) == 2
    for figure, identifier in zip(figures, (STRS_1, STRS_2), strict=True):
        assert all(
            found.startswith(f"ucd-{identifier}") for found in re.findall(r'\sid="([^"]+)"', figure)
        )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S4
@pytest.mark.chromium
def test_a_text_alternative_comes_from_the_source_or_from_the_title(chromium: None) -> None:
    own = "flowchart LR\n  accTitle: Own title\n  accDescr: Own description\n  a --> b"
    drawn = draw_diagrams(
        _model(_stub("StRS-A-001", own, "Ignored"), _stub("StRS-A-002", FLOWCHART, "Shown")),
        require=True,
    )
    with_own, without = drawn["StRS-A-001"], drawn["StRS-A-002"]
    assert (
        "<title" in with_own and "<desc" in with_own and not re.search(r"\saria-label=", with_own)
    )
    assert 'role="img"' in with_own and 'role="img"' in without
    assert 'aria-label="Use case diagram of StRS-A-002: Shown"' in without


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="not-importable", how="import")
@Parametrization.case(name="launch-fails", how="launch")
def test_without_a_browser_the_source_stays_and_one_warning_is_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    _make_unavailable(monkeypatch, how)
    out = tmp_path / "out"
    result = _generate(rich_project(tmp_path), out)
    assert result.exit_code == 0, result.output
    assert result.stderr.count(WARNING) == 1
    site = (out / "site" / "default" / STRS_1 / "index.html").read_text(encoding="utf-8")
    assert '<pre class="mermaid">' in site and "mermaid.run(" in site
    assert (out / "site" / "mermaid.min.js").is_file()
    assert '<pre class="mermaid">' in (
        out / "chunks" / "default" / STRS_1 / "index.html"
    ).read_text(encoding="utf-8")
    assert not (out / "chunks" / "mermaid.min.js").exists()
    assert "<svg" in (out / "single.html").read_text(encoding="utf-8")  # the map only
    assert not _figures((out / "single.html").read_text(encoding="utf-8"))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S5
def test_a_bundle_without_a_diagram_starts_no_browser_and_warns_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse() -> None:
        raise AssertionError("a browser was started")

    monkeypatch.setattr(html_diagrams, "_browser", refuse)
    monkeypatch.setattr("okf_schema.okfreq.html_report.draw_diagrams", draw_diagrams)
    out = tmp_path / "out"
    result = _generate(make_project(tmp_path), out, "--require-diagrams")
    assert result.exit_code == 0, result.output
    assert WARNING not in result.output and result.stderr == ""


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="not-importable", how="import")
@Parametrization.case(name="launch-fails", how="launch")
def test_require_diagrams_stops_without_a_browser_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    _make_unavailable(monkeypatch, how)
    out = tmp_path / "out"
    result = _generate(rich_project(tmp_path), out, "--require-diagrams")
    assert result.exit_code == 1
    assert f"okfreq: --require-diagrams: {NO_BROWSER_TEXT}" in result.stderr
    assert not out.exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S6
@pytest.mark.chromium
def test_require_diagrams_changes_nothing_when_a_browser_is_there(
    chromium: None, tmp_path: Path
) -> None:
    root = rich_project(tmp_path)
    plain, strict = tmp_path / "plain", tmp_path / "strict"
    assert _generate(root, plain).exit_code == 0
    assert _generate(root, strict, "--require-diagrams").exit_code == 0
    for name in ("single.html", f"site/default/{STRS_1}/index.html", "chunks/manifest.json"):
        first = (plain / name).read_text(encoding="utf-8")
        second = (strict / name).read_text(encoding="utf-8")
        assert re.sub(r'"generated_at": "[^"]+"|\d{4}-\d\d-\d\dT[\d:.+]+', "", first) == re.sub(
            r'"generated_at": "[^"]+"|\d{4}-\d\d-\d\dT[\d:.+]+', "", second
        )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S7
@pytest.mark.chromium
def test_a_diagram_mermaid_refuses_stops_the_run_with_its_message(
    chromium: None, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    result = _generate(_project(tmp_path, "flowchart LR\n  a -->"), out)
    assert result.exit_code == 1
    assert re.search(
        rf"Cannot draw the use case diagram of {STRS_1} \([^)]*{STRS_1}\.md\): \S", result.stderr
    ), result.stderr
    assert not out.exists()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S8
@pytest.mark.chromium
def test_hostile_text_in_a_label_is_not_markup_in_the_figure(chromium: None) -> None:
    source = 'flowchart LR\n  a["<script>alert(1)</script> <b>bold</b> & more"] --> b'
    svg = draw_diagrams(_model(_stub("StRS-H-001", source)), require=True)["StRS-H-001"]
    assert "<script" not in svg
    assert "bold" in svg
    assert "more" in svg  # the text around it is read as written


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
@pytest.mark.chromium
def test_the_manifest_keeps_the_source_in_format_one(chromium: None, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _generate(_project(tmp_path, FLOWCHART), out).exit_code == 0
    manifest = json.loads((out / "chunks" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["format_version"] == 1
    page = next(p for p in manifest["pages"] if p.get("diagram"))
    assert page["diagram"] == FLOWCHART
    assert "<svg" in (out / "chunks" / page["body"]).read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S9
@pytest.mark.chromium
def test_the_single_page_has_a_section_of_drawings_after_the_table(
    chromium: None, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    assert _generate(_project(tmp_path, FLOWCHART, SEQUENCE), out).exit_code == 0
    text = (out / "single.html").read_text(encoding="utf-8")
    assert "<script" not in text
    assert not re.search(r"(?:href|src)=\"https?:|url\(\s*https?:", text)
    section = text[text.index("<h2>Use case diagrams</h2>") :]
    assert text.index("Every active requirement") < text.index("<h2>Use case diagrams</h2>")
    headings = re.findall(r"<h3><code>([^<]+)</code>", section)
    assert headings == [STRS_1, STRS_2]
    assert len(_figures(section)) == 2


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S9
def test_the_single_page_has_no_section_without_a_diagram(tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert _generate(make_project(tmp_path), out).exit_code == 0
    assert "Use case diagrams" not in (out / "single.html").read_text(encoding="utf-8")


def _make_unavailable(monkeypatch: pytest.MonkeyPatch, how: str) -> None:
    """Make Python Playwright unimportable, or make Chromium fail at launch."""
    monkeypatch.setattr("okf_schema.okfreq.html_report.draw_diagrams", draw_diagrams)
    if how == "import":
        monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
        return

    class Manager:
        chromium = SimpleNamespace(launch=lambda: (_ for _ in ()).throw(OSError("no chromium")))

        def stop(self) -> None:
            return None

    monkeypatch.setattr(
        "playwright.sync_api.sync_playwright", lambda: SimpleNamespace(start=lambda: Manager())
    )


_PAGE = """<!doctype html><html><head><style>%s</style></head>
<body style="margin:0"><div class="okfreq-report" style="width:900px">%s</div></body></html>"""

_DIFF = """async ([a, b]) => {
  const load = (data) => new Promise((resolve) => {
    const image = new Image(); image.onload = () => resolve(image); image.src = data; });
  const [x, y] = [await load(a), await load(b)];
  const width = Math.max(x.width, y.width), height = Math.max(x.height, y.height);
  const read = (image) => { const c = document.createElement("canvas"); c.width = width;
    c.height = height; const g = c.getContext("2d"); g.drawImage(image, 0, 0);
    return g.getImageData(0, 0, width, height).data; };
  const [p, q] = [read(x), read(y)];
  let different = 0;
  for (let i = 0; i < p.length; i += 4) {
    const d = Math.abs(p[i] - q[i]) + Math.abs(p[i+1] - q[i+1]) + Math.abs(p[i+2] - q[i+2]);
    if (d > 24) different++;
  }
  return {different: different, total: width * height};
}"""


_BARE = ".okfreq-report .ucd{padding:0;border:0}"


def _variables(values: dict[str, str]) -> str:
    return ";".join(f"--okfreq-diagram-{name}:{value}" for name, value in values.items())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S2
@pytest.mark.chromium
def test_studios_cream_by_variables_matches_studios_own_drawing(chromium: None) -> None:
    """Draw each kind twice: with Studio's theme variables, and by okfreq with the seven variables.

    The figure sits in a frame with no padding or border in both drawings, so that only the
    drawing is compared.
    """
    from playwright.sync_api import sync_playwright

    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    script = (ASSETS / "mermaid.min.js").read_text(encoding="utf-8")
    samples = _studio("studio_mermaid_samples.md")
    picked = [
        next(s for s in samples if s[1].startswith(kind))
        for kind in ("stateDiagram", "sequenceDiagram", "flowchart")
    ]
    assert len(picked) == 3
    ours = draw_diagrams(_model(*(_stub(i, s) for i, s in picked)), require=True)
    worst = 0.0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for identifier, source in picked:
            page = browser.new_page()
            page.set_content(_PAGE % ("", ""))
            page.add_script_tag(content=script)
            studio = page.evaluate(
                """async ([id, text, theme]) => {
                  mermaid.initialize({startOnLoad: false, securityLevel: "strict", theme: "base",
                                      themeVariables: theme});
                  await document.fonts.ready;
                  return (await mermaid.render(id, text)).svg; }""",
                [f"studio-{identifier}", source, STUDIO_THEME],
            )
            page.evaluate(
                "(svg) => { document.querySelector('.okfreq-report').innerHTML = svg }", studio
            )
            first = page.locator("svg").first.screenshot()
            page.set_content(
                _PAGE
                % (
                    css + f".okfreq-report{{{_variables(CREAM)}}}" + _BARE,
                    f'<figure class="ucd">{ours[identifier]}</figure>',
                )
            )
            second = page.locator("figure svg").first.screenshot()
            result = page.evaluate(
                _DIFF,
                [
                    "data:image/png;base64," + base64.b64encode(first).decode(),
                    "data:image/png;base64," + base64.b64encode(second).decode(),
                ],
            )
            page.close()
            worst = max(worst, result["different"] / result["total"])
        browser.close()
    assert worst <= 0.01, f"{worst:.2%} of pixels differ"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-020#S2
@pytest.mark.chromium
def test_dark_values_leave_no_neutral_default_in_the_figure(chromium: None) -> None:
    from playwright.sync_api import sync_playwright

    css = (ASSETS / "viewer.css").read_text(encoding="utf-8")
    items = [(i, s) for i, s in _studio("studio_mermaid_samples.md")][:5]
    drawn = draw_diagrams(_model(*(_stub(i, s) for i, s in items)), require=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        figures = "".join(f'<figure class="ucd">{svg}</figure>' for svg in drawn.values())
        page.set_content(_PAGE % (css + f".okfreq-report{{{_variables(DARK)}}}", figures))
        seen = page.evaluate(
            """() => [...document.querySelectorAll('.ucd svg *')].flatMap((e) => {
                 const s = getComputedStyle(e);
                 return [s.fill, s.stroke]; })"""
        )
        browser.close()
    assert not set(seen) & set(NEUTRAL.values())
