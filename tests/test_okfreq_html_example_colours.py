"""The colours of the example's excerpts as a real browser renders them, host by host.

The hosts are okfreq's own site, a page of another site that embeds the generated chunks with the
shipped ``viewer.css``, and this project's documentation (Sphinx and the installed Furo theme with
``okfreq-report.css``), light and dark. Every colour is read from a headless Chromium
(marker ``chromium``; ``just dev`` installs it).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from tests.test_docs_okfreq_report import _build, _project
from tests.test_okfreq_html_example import _report, example_with_code
from tests.test_okfreq_html_stylesheet import CODE_COLOURS, CODE_DEFAULTS, _luminance

pytestmark = pytest.mark.chromium

TEXTS = (*CODE_COLOURS, "line", "other")
SURFACES = ("card", "mark")
# What the excerpts of the home page look like once every rule of the page has been applied.
READ = """() => {
  const colour = (element, pseudo) => getComputedStyle(element, pseudo).color;
  const behind = (element) => {
    for (let node = element; node; node = node.parentElement) {
      const background = getComputedStyle(node).backgroundColor;
      if (background !== "rgba(0, 0, 0, 0)") return background;
    }
    return "rgb(255, 255, 255)";
  };
  const seen = {};
  const add = (name, value) => (seen[name] ||= new Set()).add(value);
  for (const pre of document.querySelectorAll(".okfreq-report pre.req-code")) {
    for (const line of pre.querySelectorAll(".req-line")) {
      const style = getComputedStyle(line);
      add("other", colour(line));
      add("line", colour(line, "::before"));
      add("numbers", getComputedStyle(line, "::before").content === "none" ? "hidden" : "shown");
      if (line.classList.contains("req-mark")) {
        add("mark", behind(line));
        add("bar", `${style.borderLeftWidth} ${style.borderLeftStyle} ${style.borderLeftColor}`);
      } else {
        add("card", behind(line));
      }
      for (const run of line.querySelectorAll("span")) {
        const name = run.className.replace("req-", "");
        add(name, colour(run));
        add(`${name}-style`, getComputedStyle(run).fontStyle);
      }
    }
  }
  return Object.fromEntries(Object.entries(seen).map(([name, values]) => [name, [...values]]));
}"""
# Rules of a host on bare elements, which the report has to withstand.
HOST_STYLE = (
    "body{font-family:Georgia,serif;color:#402000;background:#ffffff}"
    "pre{color:#ff0000;background:#000000}code{color:#008000}span{color:#800080}"
)
HOST_VALUES = {
    "comment": "#5b3a00",
    "keyword": "#6a0dad",
    "string": "#005f5f",
    "number": "#8b0000",
    "name": "#00308f",
    "line": "#444444",
    "mark": "#fff2b3",
}


def _hex(value: str) -> str:
    """Return the ``rgb(r, g, b)`` a browser computed as ``#rrggbb``."""
    found = re.fullmatch(r"rgb\((\d+), (\d+), (\d+)\)", value)
    assert found, f"not an opaque colour: {value}"
    return "#" + "".join(f"{int(channel):02x}" for channel in found.groups())


def _look(seen: dict[str, list[str]]) -> dict[str, str]:
    """Return one value for each part of the excerpts, the same on every line that has it."""
    missing = {*TEXTS, *SURFACES, "bar"} - set(seen)
    assert not missing, f"the excerpts do not show {sorted(missing)}"
    assert all(len(values) == 1 for values in seen.values()), seen
    look = {name: values[0] for name, values in seen.items()}
    for name in (*TEXTS, *SURFACES):
        look[name] = _hex(look[name])
    return look


def _readable(look: dict[str, str]) -> None:
    """Check 4.5:1 for every text of an excerpt on both backgrounds, and a visible marker line."""
    for name in TEXTS:
        for surface in SURFACES:
            high, low = sorted(
                (_luminance(look[name]), _luminance(look[surface])),
                reverse=True,
            )
            assert (high + 0.05) / (low + 0.05) >= 4.5, (name, surface, look[name], look[surface])
    assert look["mark"] != look["card"]
    assert look["bar"].startswith("3px solid ")
    assert look["numbers"] == "shown"
    assert look["comment-style"] == "italic"


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    """Start one headless Chromium for the module."""
    from playwright.sync_api import Error, sync_playwright

    with sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch()
        except Error as error:
            pytest.fail(f"Chromium cannot start ({error}): run `just dev` to install it.")
        yield chromium
        chromium.close()


def _render(
    browser: Any,
    page_file: Path,
    *,
    scheme: str = "light",
    theme: str | None = None,
) -> dict[str, str]:
    """Return the look of the excerpts of ``page_file``, in the given colour scheme and theme."""
    context = browser.new_context(color_scheme=scheme)
    try:
        page = context.new_page()
        page.goto(page_file.resolve().as_uri())
        if theme:
            # what Furo's light/dark button writes
            page.evaluate("theme => { document.body.dataset.theme = theme }", theme)
        return _look(page.evaluate(READ))
    finally:
        context.close()


@pytest.fixture(scope="module")
def reports(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Generate the site and the chunks of a bundle whose example has every kind of token."""
    folder = tmp_path_factory.mktemp("colours")
    root = example_with_code(folder / "project")
    _report(root, "--html-site", folder / "site", "--html-chunks", folder / "chunks")
    return folder


def _host_page(reports: Path, name: str, own_style: str = "") -> Path:
    """Write a page of another site around the generated body of the home page."""
    body = (reports / "chunks" / "index.html").read_text(encoding="utf-8")
    page = reports / "chunks" / name
    page.write_text(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Host</title>'
        f'<style>{HOST_STYLE}{own_style}</style><link rel="stylesheet" href="viewer.css">'
        f"</head><body><header>Another site</header><main>{body}</main></body></html>",
        encoding="utf-8",
    )
    return page


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_the_site_shows_the_shipped_defaults_readable(browser: Any, reports: Path) -> None:
    look = _render(browser, reports / "site" / "index.html")
    stated = {name: value for name, value in CODE_DEFAULTS.items() if value.startswith("#")}
    assert {name: look[name] for name in stated} == stated
    assert look["number"] == look["other"] == "#000000"
    assert look["line"] == "#595959"
    assert look["bar"] == "3px solid rgb(51, 51, 51)"
    _readable(look)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_page_embedding_the_chunks_looks_like_the_site(browser: Any, reports: Path) -> None:
    embedded = _render(browser, _host_page(reports, "host.html"))
    assert embedded == _render(browser, reports / "site" / "index.html")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_a_host_recolours_the_embedded_excerpts_with_variables_alone(
    browser: Any, reports: Path
) -> None:
    # the one rule of the host sets variables on the report's wrapper and names no other class
    values = "".join(f"--okfreq-code-{name}:{value};" for name, value in HOST_VALUES.items())
    own_style = f".okfreq-report{{{values}}}"
    look = _render(browser, _host_page(reports, "host-colours.html", own_style))
    shipped = _render(browser, _host_page(reports, "host.html"))
    assert set(HOST_VALUES) == set(CODE_DEFAULTS)
    assert look == {**shipped, **HOST_VALUES}


@pytest.fixture(scope="module")
def documentation(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build a documentation site with the shipped extension, template, stylesheet and theme."""
    folder = tmp_path_factory.mktemp("documentation")
    project = _project(folder, example_with_code(folder / "project"))
    result = _build(project)
    assert result.returncode == 0, result.stderr
    return project / "_out/html/requirements-report/index.html"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def test_the_documentation_sites_excerpts_stay_readable_light_and_dark(
    browser: Any, documentation: Path
) -> None:
    light = _render(browser, documentation, theme="light")
    dark = _render(browser, documentation, theme="dark")
    _readable(light)
    _readable(dark)
    # the theme really changed: a light card and a dark one
    assert _luminance(light["card"]) > 0.8 and _luminance(dark["card"]) < 0.1
    # the button on "auto" follows the system, through the stylesheet's second dark block
    assert _render(browser, documentation, scheme="dark", theme="auto") == dark
    assert _render(browser, documentation, scheme="light", theme="auto") == light
