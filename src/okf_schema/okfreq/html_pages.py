"""Pages of the HTML site: shell, home, areas, use cases, behaviours, other tiers, search data.

Each page is built whole in memory as a string by :func:`build_site_pages`;
:mod:`okf_schema.okfreq.html_report` writes them. Every link is relative and ends in
``index.html``, so the site opens from disk; chunks written with ``--folder-links`` leave it out.
All text that comes from a requirement or from the project is escaped; the search data is a
script with its ``<`` escaped.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pygments.lexers import get_lexer_for_filename
from pygments.token import Comment, Keyword, Name, Number, Operator, String
from pygments.util import ClassNotFound

from .html_common import (
    DEVIATIONS_HINT,
    area_dir,
    asset_link,
    description_html,
    description_text,
    esc,
    follows_sentence_html,
    kind_class,
    link_to,
    percent,
    plural,
    ratio,
    req_dir,
    req_link,
    scenario_dots,
    standard_name_html,
    tests_phrase,
)
from .html_metro import map_summary, metro_list, metro_svg, path_class
from .html_model import (
    APART_COLOUR,
    AREA_COLOURS,
    BEHAVIOUR_TIER,
    USE_CASE_TIER,
    Area,
    Model,
    Req,
    Scenario,
    cited_ids,
)

HOME_DESCRIPTION = (
    "Requirements written down as use cases, behaviours, code and tests, each linked to the next."
)
# The groups of tokens coloured in an excerpt, each with the report's own class. The first group
# that holds a token wins, so the two parts of a preprocessor line come before the comments.
TOKEN_CLASSES = (
    (Comment.PreprocFile, "req-string"),
    (Comment.Preproc, "req-keyword"),
    (Comment, "req-comment"),
    (Keyword, "req-keyword"),
    (Operator.Word, "req-keyword"),
    (String, "req-string"),
    (Number, "req-number"),
    (Name.Function, "req-name"),
    (Name.Class, "req-name"),
    (Name.Decorator, "req-name"),
)
MERMAID_THEME = (
    '{"background":"transparent","primaryColor":"#ffffff","primaryTextColor":"#000000","primaryBord'
    'erColor":"#d9d9d9",'
    '"lineColor":"#595959","secondaryColor":"#f5f5f5","tertiaryColor":"#fafafa",'
    '"fontFamily":"system-ui,-apple-system,\\"Segoe UI\\",Roboto,sans-serif"}'
)
MERMAID_LOADER = (
    "<script>(function(){var note=document.querySelector('.ucd-fail');"
    "function fail(){if(note){note.hidden=false}}"
    "try{mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',suppressErrorRen"
    "dering:true,"
    f"themeVariables:{MERMAID_THEME}}});"
    "mermaid.run({querySelector:'.ucd .mermaid'}).catch(fail)}catch(error){fail()}})();</script>"
)
WAIVED_TAG = ' <span class="tag waived">waived</span>'
NOSCRIPT_STYLE = "#search-open{display:none}"
HISTORY_SCRIPT = (
    'try{document.getElementById("history").checked='
    'localStorage.getItem("okfreq-history")==="1"}catch(error){}'
)
_LEAD = re.compile(r"^As an? [^,]+, ")
_RULE_WORDS = re.compile(r"\bSHALL(?: NOT)?\b")
_KNOWN = re.compile(r"^Known issue:\s*")


def known_limit(issue: str) -> str:
    """Return a known-issue line as the page's "Known limits" list shows it.

    .. versionadded:: 0.20.0

    Args:
        issue:
            An item of ``Req.known_issues``: the line without its dash.

    Returns:
        The line without its ``Known issue:`` prefix.

    Examples:
        >>> known_limit("Known issue: slow on very large bundles")
        'slow on very large bundles'
    """
    return _KNOWN.sub("", issue)


@dataclass
class Page:
    """A page of the site: its folder, title, body and breadcrumbs.

    ``level``, ``identifier`` and ``name`` are what the manifest of ``--html-chunks`` says about
    the page: its level (``home``, ``scope``, ``use-case``, ``behaviour`` or ``other``), the
    requirement's identifier (``None`` on the home page and on a scope page) and its bare title.
    ``manifest_description`` is the description the manifest gives, ``None`` when there is none.
    ``diagram`` is the Mermaid source of a use case diagram.
    """

    dir: str
    title: str
    body: str
    crumbs: list[tuple[str, str | None]]
    colour: str | None = None
    mermaid: bool = False
    description: str = ""
    level: str = "home"
    identifier: str | None = None
    name: str = "Requirements"
    scope: str | None = None
    manifest_description: str | None = None
    diagram: str | None = None


@dataclass
class Site:
    """The pages of the site, by folder, and whether any page needs Mermaid.

    ``page_list`` holds the :class:`Page` objects in the order of the pages, so that the other
    outputs build on the same pages.
    """

    pages: dict[str, str] = field(default_factory=dict)
    needs_mermaid: bool = False
    page_list: list[Page] = field(default_factory=list)


def scope_class(colour: str | None) -> str:
    """Return the class of a scope colour: ``area-1`` to ``area-16``, or ``area-apart``.

    .. versionadded:: 0.20.0

    Args:
        colour:
            The colour of an :class:`~okf_schema.okfreq.html_model.Area`, or ``None``.

    Returns:
        The class, or an empty string when there is no colour or it is not one of the report's.

    Examples:
        >>> scope_class(AREA_COLOURS[2])
        'area-3'
        >>> scope_class(None)
        ''
    """
    if colour == APART_COLOUR:
        return "area-apart"
    if colour in AREA_COLOURS:
        return f"area-{AREA_COLOURS.index(colour) + 1}"
    return ""


# @implements_req SwRS-OKFSCHEMA-OKFREQ-019
def body(page: Page) -> str:
    """Return the body of a page: its wrapper, with the page's content and its ``<h1>``.

    .. versionadded:: 0.20.0

    It is what the site puts in ``<main>`` and what ``--html-chunks`` writes: the wrapper
    ``<div class="okfreq-report area-N">`` and nothing around it (no head, header, footer,
    breadcrumb, script, style or link, and not the History and Search controls).

    Args:
        page:
            The page.

    Returns:
        The HTML fragment.
    """
    classes = " ".join(("okfreq-report", scope_class(page.colour))).strip()
    return f'<div class="{classes}">{page.body}</div>'


def document(model: Model, page: Page) -> str:
    """Return the full HTML of a page: head, top bar, main, footer, search sheet and scripts."""
    crumbs = "".join(
        ('<span class="sep">/</span>' if index else "")
        + (
            f'<span aria-current="page">{esc(text)}</span>'
            if target is None
            else f'<a href="{esc(link_to(model, page.dir, target))}">{esc(text)}</a>'
        )
        for index, (text, target) in enumerate(page.crumbs)
    )
    scope = scope_class(page.colour)
    body_class = f' class="{scope}"' if scope else ""
    commit = model.links.commit_link()
    stamp = (
        f"okfreq report generated {esc(model.generated_at)}"
        if model.generated_at
        else "okfreq report"
    )
    if commit:
        stamp += f' at commit <a href="{esc(commit[1])}">{esc(commit[0])}</a>'
    mermaid = (
        f'<script src="{esc(asset_link(page.dir, "mermaid.min.js"))}"></script>{MERMAID_LOADER}'
        if page.mermaid
        else ""
    )
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{esc(page.title)} | {esc(model.title)} requirements</title>\n"
        f'<meta name="description" content="{esc(page.description or HOME_DESCRIPTION)}">\n'
        f'<link rel="stylesheet" href="{esc(asset_link(page.dir, "viewer.css"))}">\n'
        f'<link rel="stylesheet" href="{esc(asset_link(page.dir, "site.css"))}">\n'
        f"<noscript><style>{NOSCRIPT_STYLE}</style></noscript>\n</head>\n<body{body_class}>\n"
        '<header class="top"><div class="in">'
        '<input type="checkbox" id="history" class="hist" aria-label="Show retired requirements">'
        f"<script>{HISTORY_SCRIPT}</script>"
        f'<span class="site-brand">{esc(model.title)}</span>'
        f'<nav class="crumbs" aria-label="Breadcrumb">{crumbs}</nav>'
        '<label class="btn hist-label" for="history" title="Show superseded and deprecated '
        'requirements">History</label>'
        '<button class="btn" id="search-open" type="button" aria-label="Search">Search <kbd>/</kbd>'
        "</button>"
        "</div></header>\n"
        f"<main>\n{body(page)}\n</main>\n"
        f'<footer><div class="in">{stamp}</div></footer>\n'
        '<div class="search okfreq-report" id="search" hidden role="dialog" '
        'aria-label="Search the requirements">'
        '<div class="box">'
        '<div class="bar"><input id="q" type="search" placeholder="Search use cases, behaviours, '
        'files" '
        'autocomplete="off" aria-label="Search"><button class="btn" id="search-close" '
        'type="button">Close</button>'
        '</div><div id="results" class="results"></div></div></div>\n'
        f'<script src="{esc(asset_link(page.dir, "search-index.js"))}"></script>\n'
        f'<script src="{esc(asset_link(page.dir, "viewer.js"))}"></script>\n{mermaid}</body>'
        f"\n</html>\n"
    )


def _swatch(colour: str) -> str:
    return f'<span class="sw {scope_class(colour)}"></span>'


def _strip_lead(need: str) -> str:
    return _LEAD.sub("", need)


def _file_name(file: str) -> str:
    """Return a project file as the lists of code and tests write it: its folder, then its name."""
    cut = file.rfind("/") + 1
    return f'<span class="dir">{esc(file[:cut])}</span>{esc(file[cut:])}'


def _file_item(model: Model, file: str) -> str:
    inner = _file_name(file)
    link = model.links.blob(file)
    return f'<li><a href="{esc(link)}">{inner}</a></li>' if link else f"<li>{inner}</li>"


def _file_list(model: Model, files: list[str]) -> str:
    if not files:
        return '<p class="hint">None.</p>'
    return f'<ul class="files">{"".join(_file_item(model, f) for f in files)}</ul>'


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def _retired_note(model: Model, from_dir: str, req: Req) -> str:
    links = []
    for other in model.replacements_of(req):
        href = req_link(model, from_dir, other.id)
        links.append(
            f'<a href="{esc(href)}">{esc(other.id)}</a>'
            if href
            else f"<span>{esc(other.id)}</span>"
        )
    by = f"superseded by {', '.join(links)}" if links else esc(req.lifecycle)
    source = model.links.blob(req.file)
    inner = _file_name(req.file)
    file = (
        f'<a class="src" href="{esc(source)}">{inner}</a>'
        if source
        else f'<span class="src">{inner}</span>'
    )
    return f'<span class="tag">{esc(req.lifecycle)}</span> <span class="by">{by}</span> {file}'


def _brow(model: Model, from_dir: str, req: Req, on_map: set[str] | None = None) -> str:
    tag = (
        '<span class="tag">not on the map</span>'
        if on_map is not None and req.id not in on_map
        else ""
    )
    return (
        f'<a class="brow" href="{esc(req_link(model, from_dir, req.id) or "")}"><span class="id">'
        f"{esc(req.id)}</span>"
        f'<span class="t">{esc(req.title)} {tag}</span><span class="m">'
        f"{scenario_dots(req.scenarios)}</span>"
        f'<span class="m">{esc(tests_phrase(len(req.tested_in)))}</span></a>'
    )


def _retired_row(model: Model, from_dir: str, req: Req) -> str:
    return (
        f'<div class="brow retired"><span class="id">{esc(req.id)}</span><span class="t">'
        f"{esc(req.title)} "
        f'{_retired_note(model, from_dir, req)}</span><span class="m"></span><span class="m">'
        f"</span></div>"
    )


# --------------------------------------------------------------------------------------------- home
def _diagram_box(x: int, y: int, w: int, name: str, lines: list[str], marker: str = "") -> str:
    notes = "".join(
        f'<text class="note" x="{x + 16}" y="{y + 68 + i * 18}">{esc(t)}</text>'
        for i, t in enumerate(lines)
    )
    mark = f'<text class="mono" x="{x + 16}" y="{y + 46}">{esc(marker)}</text>' if marker else ""
    return (
        f'<rect class="{"box box-marker" if marker else "box"}" x="{x}" y="{y}" width="{w}" '
        f'height="128" rx="10"/>'
        f'<text class="name" x="{x + 16}" y="{y + (26 if marker else 30)}">{esc(name)}</text>'
        f"{mark}{notes}"
    )


def _how_it_works(model: Model) -> str:
    """Draw the figure of the home page: use case, behaviour, and where each marker sits."""
    k = model.keywords
    boxes = [
        _diagram_box(
            50,
            20,
            290,
            "StRS",
            ["A use case a person can", "observe from the outside", "(user need)"],
        ),
        _diagram_box(
            400,
            20,
            290,
            "SwRS",
            [
                "One behaviour with its scenarios",
                "(nominal, refusal, boundary),",
                "derived from the StRS",
            ],
        ),
        _diagram_box(
            740,
            20,
            200,
            "Code",
            ["The source that produces", "the behaviour carries the", "marker, next to it"],
            k["implements"],
        ),
        _diagram_box(
            400,
            204,
            290,
            "Test",
            ["A test of any level checks", "one scenario of the", "behaviour"],
            k["tests"],
        ),
        _diagram_box(
            50,
            204,
            290,
            "Test",
            ["A test walks a path of", "the use case", "through its behaviours"],
            k["tests"],
        ),
        _diagram_box(
            50,
            388,
            290,
            "Acceptance test",
            ["A test walks a path of the", "use case end to end", "in the real product"],
            k["accepts"],
        ),
    ]

    def up(x: int, start: int, end: int) -> str:
        return (
            f'<path class="arrow" d="M{x} {start} V{end + 12}"/>'
            f'<path class="arrow-head" d="M{x} {end} l-5 10 h10 z"/>'
        )

    arrows = (
        '<path class="arrow" d="M344 84 H390"/><path class="arrow-head" d="M398 84 l-10 -5 v10 z"/>'
        '<path class="arrow" d="M736 84 H702"/><path class="arrow-head" d="M692 84 l10 -5 v10 z"/>'
        + up(545, 200, 148)
        + up(195, 200, 148)
        + '<path class="arrow" d="M46 452 H26 V84 H38"/><path class="arrow-head" d="M48 84 l-10 -5 '
        'v10 z"/>'
    )
    cross = (
        '<rect class="box-cross" x="740" y="204" width="200" height="84" rx="10"/>'
        '<text class="note" x="756" y="232">Cross-cutting rules,</text><text class="note" x="756" '
        'y="250">written once, cited with</text>'
        '<text class="note" x="756" y="268">depends_on</text>'
        '<path class="arrow-cross" d="M736 246 H716 V124 H700"/><path class="arrow-head cross" '
        'd="M692 124 l10 -5 v10 z"/>'
    )
    return (
        '<svg viewBox="0 0 960 536" role="img" aria-labelledby="req-diagram-title '
        'req-diagram-desc">'
        '<title id="req-diagram-title">How a requirement is anchored to the code and to its '
        "tests</title>"
        '<desc id="req-diagram-desc">A use case (StRS) is refined into SwRS behaviours. '
        "Cross-cutting rules are cited by "
        "the SwRS that rely on them. Three markers say where a requirement is anchored: one in the "
        "code that produces "
        "a behaviour, one in each test, and one in the test that accepts a path of a use "
        "case.</desc>" + "".join(boxes) + arrows + cross + "</svg>"
    )


def _marker_snippet(
    model: Model, files: list[str], keyword: str, identifier: str
) -> tuple[str, int, str] | None:
    """Return the first file of ``files`` with a marker line of ``identifier``.

    The result is the file, the number of the marker line and the whole source.
    """
    wanted = re.compile(rf"^\s*(?://|#|/\*|\*|<!--)\s*{re.escape(keyword)}\s+(\S+)")
    for file in files:
        try:
            source = (model.project / file).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        for number, line in enumerate(source.split("\n"), start=1):
            found = wanted.match(line)
            if found and found.group(1).split("#")[0] == identifier:
                return file, number, source
    return None


def _coloured_lines(name: str, source: str) -> list[list[tuple[str, str]]]:
    """Split ``source`` into its lines, each a list of ``(class, text)`` runs.

    The language comes from the file ``name`` and the whole source is read, so that a line inside
    a long string or comment keeps its colour. An unknown language gives runs without a class.
    """
    lines = source.removesuffix("\n").split("\n")
    plain = [[("", line)] for line in lines]
    try:
        # Without ``stripnl=False`` the leading blank lines go and the numbers shift.
        tokens = list(get_lexer_for_filename(name, stripnl=False).get_tokens(source))
    except ClassNotFound:
        return plain
    rows: list[list[tuple[str, str]]] = [[]]
    for kind, value in tokens:
        css = next((css for group, css in TOKEN_CLASSES if kind in group), "")
        for index, piece in enumerate(value.split("\n")):
            if index:
                rows.append([])
            if piece:
                rows[-1].append((css, piece))
    # A lexer that drops or adds text would put code under the wrong numbers.
    read = ["".join(text for _, text in row) for row in rows]
    return rows[: len(lines)] if read[: len(lines)] == lines else plain


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016#S17
def _excerpt(file: str, marker: int, source: str) -> str:
    """Return the lines around line ``marker`` of ``source``, numbered and coloured.

    One line before the marker line and six after it. The numbers are in ``data-line`` and the
    stylesheet shows them, so that copying the code does not copy them.
    """
    rows = _coloured_lines(Path(file).name, source)
    lines = []
    for number in range(max(1, marker - 1), min(len(rows), marker + 6) + 1):
        code = "".join(
            f'<span class="{css}">{esc(text)}</span>' if css else esc(text)
            for css, text in rows[number - 1]
        )
        mark = " req-mark" if number == marker else ""
        lines.append(f'<span class="req-line{mark}" data-line="{number}">{code}\n</span>')
    return (
        f'<pre class="req-code" tabindex="0" role="region" aria-label="Marker in {esc(file)}">'
        f"<code>{''.join(lines)}</code></pre>"
    )


def _snippet(model: Model, kind: str, files: list[str], keyword: str, identifier: str) -> str:
    found = _marker_snippet(model, files, keyword, identifier)
    if found:
        file, line, source = found
        return f'<p class="req-kind">{kind} <code>{esc(file)}:{line}</code></p>' + _excerpt(
            file, line, source
        )
    if files:
        return (
            f'<p class="req-kind">{kind} <code>{esc(files[0])}</code></p>'
            '<p class="req-missing">The marker could not be read from this file when the report '
            "was built.</p>"
        )
    return ""


def _example(model: Model) -> str:
    ex = model.example
    if ex is None:
        return ""
    first = ex.scenarios[0]
    steps: list[str] = next((b[1] for b in first.blocks if b[0] == "steps"), [])
    scenario = (
        f'<p class="req-kind">Scenario: {esc(first.name)}</p><ul>'
        f"{''.join(f'<li>{esc(s)}</li>' for s in steps)}</ul>"
        if steps
        else ""
    )
    href = req_link(model, "", ex.id)
    ident = (
        f'<a href="{esc(href)}"><code>{esc(ex.id)}</code></a>'
        if href
        else f"<code>{esc(ex.id)}</code>"
    )
    derives = (
        f" &middot; derives from <code>{esc(', '.join(ex.derives_from))}</code>"
        if ex.derives_from
        else ""
    )
    cites = (
        f" &middot; cites {plural(len(ex.depends_on), 'cross-cutting rule')}"
        if ex.depends_on
        else ""
    )
    return (
        "<h3>A real example</h3>\n<p>This requirement is read from the report and the repository "
        "as they stand: its "
        "statement, a scenario, then the two comments that tie it to the code and to the test.</p>"
        "\n"
        f'<article class="req-example">\n<p class="req-kind">{ident}{derives}{cites}</p>\n<h4>'
        f"{esc(ex.title)}</h4>\n"
        f"<p>{esc(ex.description)}</p>\n{scenario}\n"
        + _snippet(
            model,
            "In the code, the marker next to the implementation:",
            ex.implemented_in,
            model.keywords["implements"],
            ex.id,
        )
        + _snippet(
            model,
            "In the test, the marker above the test that checks it:",
            ex.tested_in,
            model.keywords["tests"],
            ex.id,
        )
        + "</article>"
    )


def _cell(part: int, whole: int) -> str:
    return f"{part} / {whole}"


def _figures(model: Model) -> str:
    s = model.stats
    card = lambda value, label, note="": (  # noqa: E731
        f'<div class="req-stat"><strong>{esc(value)}</strong><span>{esc(label)}</span>'
        + (f"<small>{esc(note)}</small>" if note else "")
        + "</div>"
    )
    lifecycles = (
        ", ".join(f"{count} {esc(name)}" for name, count in sorted(s.lifecycles.items())) or "none"
    )
    rows = "".join(
        f'<tr><td><a href="{esc(link_to(model, "", area_dir(sc.scope)))}">'
        f"{esc(model.area(sc.scope).title)}</a></td><td>"
        f"{sc.strs}</td>"
        f"<td>{sc.swrs}</td><td>{_cell(sc.implemented, sc.targets)}</td><td>"
        f"{_cell(sc.tested, sc.targets)}</td>"
        f"<td>{_cell(sc.paths_tested, sc.paths_total)}</td><td>"
        f"{_cell(sc.paths_accepted, sc.paths_total)}</td></tr>"
        for sc in s.scopes
    )
    retired = "".join(
        f"<tr><td>{esc(name)}</td>"
        + "".join(f"<td>{row.get(tier, 0)}</td>" for tier in (USE_CASE_TIER, BEHAVIOUR_TIER))
        + "</tr>"
        for name, row in sorted(s.retired.items())
    )
    other = ""
    if s.other_tiers:
        lines = "".join(
            f"<tr><td>{esc(name)}</td><td>{active}</td><td>{esc(_state(targets, imp))}</td><td>"
            f"{esc(_state(targets, tst))}</td></tr>"
            for name, (active, targets, imp, tst) in s.other_tiers.items()
        )
        other = (
            '<h3>Other tiers</h3>\n<div class="req-table-wrap"><table class="req-table '
            'short-labels"><thead><tr>'
            f"<th>Tier</th><th>Requirements</th><th>Implemented</th><th>Tested</th></tr></thead>"
            f"<tbody>{lines}</tbody></table></div>"
        )
    return (
        "<h2>The figures</h2>\n"
        f'<p class="hint">Counts come from the <code>okfreq generate-report</code> data and cover '
        f"active requirements only "
        f"({lifecycles}); retired ones are counted below. Report generated "
        f"{esc(model.generated_at)}. A use case reads "
        "as covered when the coverage mode of the project says so (see the reference); its retired "
        "behaviours do not count.</p>\n"
        '<div class="req-stats">\n'
        + card(s.active_strs, "StRS use cases")
        + card(s.active_swrs, "SwRS behaviours")
        + card(percent(s.implemented, s.targets), f"implemented ({s.implemented} of {s.targets})")
        + card(percent(s.tested, s.targets), f"tested ({s.tested} of {s.targets})")
        + card(percent(s.fully_traceable, s.targets), f"fully traceable ({s.fully_traceable})")
        + card(s.exemptions, "SwRS with a marker exemption")
        + card(
            ratio(s.paths_tested, s.paths_total),
            "StRS paths tested",
            "Counted from the scenarios: markers of the paths each StRS declares.",
        )
        + card(
            ratio(s.paths_accepted, s.paths_total),
            "StRS paths accepted",
            "Paths with an acceptance marker.",
        )
        + card(
            f"{s.strs_covered}/{s.active_strs}",
            "StRS covered",
            "Follows the coverage mode; retired behaviours do not count.",
        )
        + card(ratio(s.scenarios_tested, s.scenarios_total), "SwRS scenarios tested")
        + "</div>\n<h3>Per area</h3>\n"
        '<div class="req-table-wrap"><table class="req-table short-labels"><thead><tr><th>Area</th>'
        "<th>StRS</th>"
        "<th>SwRS</th><th>Implemented</th><th>Tested</th><th>Paths tested</th><th>Paths "
        "accepted</th></tr></thead>"
        f"<tbody>{rows}</tbody><tfoot><tr><td>Total</td><td>{s.active_strs}</td><td>"
        f"{s.active_swrs}</td>"
        f"<td>{_cell(s.implemented, s.targets)}</td><td>{_cell(s.tested, s.targets)}</td>"
        f"<td>{_cell(s.paths_tested, s.paths_total)}</td><td>"
        f"{_cell(s.paths_accepted, s.paths_total)}</td></tr></tfoot>"
        "</table></div>\n<h3>Retired requirements</h3>\n"
        '<p class="hint">Kept for their identifiers, never counted above; the History button shows '
        "them.</p>\n"
        '<div class="req-table-wrap"><table class="req-table short-labels"><thead><tr><th>'
        "Lifecycle</th><th>StRS</th>"
        f"<th>SwRS</th></tr></thead><tbody>{retired or '<tr><td colspan=3>None</td></tr>'}</tbody>"
        f"</table></div>\n{other}"
    )


def _state(targets: int, value: int) -> str:
    return "n/a" if targets == 0 else f"{value} / {targets}"


def _area_rows(model: Model, areas: list[Area]) -> str:
    """Return the rows of a list of areas on the home page.

    A row with a description cannot be one link, because a description may hold a link: its title
    is the link. A row without a description is one link, as it always was.
    """
    rows = []
    for a in areas:
        href = esc(link_to(model, "", area_dir(a.id)))
        numbers = f'<span class="num">{a.use_cases}</span><span class="num">{a.behaviours}</span>'
        if a.description:
            rows.append(
                f'<div class="arow">{_swatch(a.colour)}<span class="name"><a href="{href}">'
                f'{esc(a.title)}</a></span><span class="desc">{description_html(a.description)}'
                f"</span>{numbers}</div>"
            )
        else:
            rows.append(
                f'<a class="arow" href="{href}">{_swatch(a.colour)}<span class="name">'
                f'{esc(a.title)}</span><span class="desc"></span>{numbers}</a>'
            )
    return "".join(rows)


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def _area_list(rows: str) -> str:
    return (
        '<div class="areas"><div class="arow head"><span></span><span class="name">Area</span>'
        '<span class="desc"></span>'
        f'<span class="num">Use cases</span><span class="num">Behaviours</span></div>{rows}</div>'
    )


def home_page(model: Model) -> Page:
    """Return the home page: layers, areas, what requirements are, an example and the figures."""
    s = model.stats
    rows = _area_rows(model, [a for a in model.areas if not a.apart])
    apart_rows = _area_rows(model, [a for a in model.areas if a.apart])
    others = "".join(
        f"<li><b>{esc(name)}</b><span>{plural(active, 'requirement')} of another tier.</span>"
        f"<code>{esc(_state(targets, imp))} implemented, {esc(_state(targets, tst))} tested</code>"
        f"</li>"
        for name, (active, targets, imp, tst) in s.other_tiers.items()
    )
    k = model.keywords
    body = (
        f'\n<h1>Requirements of {esc(model.title)}</h1>\n<p class="lead">Every feature is written '
        f"down at three levels, "
        "each one linked to the next.</p>\n"
        '<ol class="layers">\n'
        f"  <li><b>Use case</b><span>What a user does and gets, from start to end. Written for a "
        f"person.</span><code>StRS · {s.active_strs}</code></li>\n"
        f"  <li><b>Behaviour</b><span>One rule the software follows, small enough to test on its "
        f"own.</span><code>SwRS · {s.active_swrs}</code></li>\n"
        f"  <li><b>Code and tests</b><span>The files that implement each behaviour and the tests "
        f"that check it.</span><code>{esc(percent(s.fully_traceable, s.targets))} linked</code>"
        f"</li>\n"
        f"{others}</ol>\n"
        '<h2>Areas</h2>\n<p class="hint">Requirements are grouped by area; open one to read its '
        "use cases.</p>\n"
        + (_area_list(rows) if rows or not apart_rows else "")
        + (f"<h3>Other areas</h3>\n{_area_list(apart_rows)}" if apart_rows else "")
        + "\n"
        "<h2>What the requirements are</h2>\n"
        '<p class="hint">A <strong>StRS</strong> is a use case: something a person can do and see. '
        "A <strong>SwRS</strong> "
        "is one observable behaviour, written with its scenarios (given, when, then, or a table); "
        "a rule many behaviours "
        "share is written once and cited by the others. They say what the software does today, "
        "never what we would like "
        "it to do.</p>\n<h2>Why we keep them</h2>\n"
        '<p class="hint">The documented behaviour stays equal to the code, a behaviour that looks '
        "wrong is written down "
        "as a known issue, we know which test checks which behaviour, and a change is reviewed "
        "against the requirement, "
        "the code and the test together.</p>\n<h2>How it works</h2>\n"
        '<p class="hint">A use case is refined into behaviours, and each is anchored by one-line '
        "comments holding its "
        f"identifier: <code>{esc(k['implements'])}</code> where the code produces a behaviour; "
        f"<code>{esc(k['tests'])}</code> "
        "in a test of a scenario or of a path; <code>"
        + esc(k["accepts"])
        + "</code> in a test that accepts a path of "
        f'a use case.</p>\n<div class="req-diagram">{_how_it_works(model)}</div>'
        f"\n{_example(model)}\n"
        "<h3>What keeps it in sync</h3>\n"
        '<p class="hint">Running <code>okfreq validate</code> checks the files and links, <code>'
        "okfreq lint --check</code> "
        "the navigation and <code>okfreq update-coverage --check</code> the markers, so a change "
        "that moves marked code "
        "or tests moves the markers in the same commit.</p>\n" + _figures(model)
    )
    return Page(
        "",
        "Requirements",
        body,
        [("Areas", None)],
        description=HOME_DESCRIPTION,
        manifest_description=HOME_DESCRIPTION,
    )


# -------------------------------------------------------------------------------------------- areas
def _other_tier_names(model: Model) -> list[str]:
    return [t for t in model.tiers if t not in (USE_CASE_TIER, BEHAVIOUR_TIER)]


def _has_active_use_case(model: Model, req: Req) -> bool:
    return any(
        p in model.by_id and model.by_id[p].active and model.by_id[p].tier == USE_CASE_TIER
        for p in req.derives_from
    )


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _standard_section(model: Model, here: str, area: Area) -> str:
    """Return the standard of an area with its known deviations, or nothing without one."""
    if area.standard is None:
        return ""
    lines = "".join(
        f'<div class="brow"><a class="id" href="{esc(req_link(model, here, item["id"]) or "")}">'
        f'{esc(item["id"])}</a><span class="t">{esc(item["title"])}<br>'
        f'<span class="by">{description_html(item["text"])}</span></span></div>'
        for item in area.standard["known_deviations"]
    )
    return (
        f"<h2>{follows_sentence_html(area.standard)}</h2>\n"
        f'<p class="hint">{esc(DEVIATIONS_HINT)}</p>\n'
        + (f'<div class="blist">{lines}</div>\n' if lines else "")
    )


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _known_deviation(area: Area, req: Req) -> str:
    """Return the known deviation of a requirement, for its page, or nothing without one."""
    standard = area.standard
    if standard is None:
        return ""
    return "".join(
        f'\n<div class="where"><p><strong>Known deviation from {standard_name_html(standard)}'
        f"</strong></p><p>{description_html(item['text'])}</p></div>"
        for item in standard["known_deviations"]
        if item["id"] == req.id
    )


def area_page(model: Model, scope: str) -> Page:
    """Return the page of an area: its use cases as a line of stops, then the other requirements."""
    area = model.area(scope)
    here = area_dir(scope)
    items = []
    for uc in (r for r in model.active if r.tier == USE_CASE_TIER and r.scope == scope):
        count = len(model.behaviours_of(uc.id))
        items.append(
            f'<li><a class="stop" href="{esc(link_to(model, here, req_dir(uc)))}"><span class="id">'
            f"{esc(uc.id)}</span>"
            f'<span class="t">{esc(uc.title)}</span><span class="need">'
            f"{esc(_strip_lead(uc.user_need))}</span>"
            f'<span class="meta">{plural(count, "behaviour")}</span></a></li>'
        )
    for uc in (r for r in model.retired if r.tier == USE_CASE_TIER and r.scope == scope):
        items.append(
            f'<li class="retired"><div class="stop"><span class="id">{esc(uc.id)}</span><span '
            f'class="t">{esc(uc.title)}</span>'
            f'<span class="need">{_retired_note(model, here, uc)}</span></div></li>'
        )
    linked = percent(area.traceable, area.targets)
    groups = ""
    loose = [
        r
        for r in model.active
        if r.tier == BEHAVIOUR_TIER and r.scope == scope and not _has_active_use_case(model, r)
    ]
    if loose:
        groups += (
            '<h2>Behaviours outside a use case</h2>\n<div class="blist">'
            + "".join(_brow(model, here, r) for r in loose)
            + "</div>\n"
        )
    for tier in _other_tier_names(model):
        members = [r for r in model.active if r.tier == tier and r.scope == scope]
        if members:
            groups += (
                f'<h2>{esc(tier)} <small>{len(members)}</small></h2>\n<div class="blist">'
                + "".join(_brow(model, here, r) for r in members)
                + "</div>\n"
            )
    identifier = f' <code class="scope-id">{esc(scope)}</code>' if area.title != scope else ""
    sentence = (
        f'<p class="lead">{description_html(area.description)}</p>\n' if area.description else ""
    )
    body = (
        f'\n<p class="eyebrow">{_swatch(area.colour)}Area{identifier}</p>\n'
        f"<h1>{esc(area.title)}</h1>\n"
        f"{sentence}"
        f'<p class="facts"><b>{area.use_cases}</b> use cases · <b>{area.behaviours}</b> behaviours '
        f"· "
        f"<b>{esc(linked)}</b> linked to code and tests</p>\n"
        f"{_standard_section(model, here, area)}<h2>Use cases</h2>\n"
        '<p class="hint">Each stop is a use case; open one to see how it is split into '
        "behaviours.</p>\n"
        f'<ol class="line">{"".join(items)}</ol>\n{groups}'
    )
    return Page(
        here,
        f"{area.title}: use cases and behaviours",
        body,
        [("Areas", ""), (area.title, None)],
        area.colour,
        description=description_text(area.description),
        level="scope",
        name=area.title,
        scope=scope,
        manifest_description=description_text(area.description) or None,
    )


# ----------------------------------------------------------------------------------------- use case
def _declared_section(model: Model, uc: Req) -> str:
    if not uc.declared:
        return ""
    waiver = (
        f'<p><span class="tag waived">waived</span> {esc(uc.acceptance_waiver)}</p>'
        if uc.acceptance_waiver is not None
        else ""
    )
    rows = "".join(
        f'<div class="path-row"><p class="path-name"><span class="sid">{esc(d.id)}</span>'
        f"{esc(d.title)}"
        f"{WAIVED_TAG if waiver else ''}</p>"
        f'<div class="cols"><section><h3>Tested by <small>{len(d.tested_in)}</small></h3>'
        f"{_file_list(model, d.tested_in)}</section>"
        f"<section><h3>Accepted by <small>{'waived' if waiver else len(d.accepted_in)}</small></h3>"
        f"{waiver or _file_list(model, d.accepted_in)}</section></div></div>"
        for d in uc.declared
    )
    return (
        f"<h2>Paths <small>{len(uc.declared)}</small></h2>\n"
        '<p class="hint paths-hint">'
        "A path is tested by a test that walks it and accepted by a test closest "
        "to the real product. "
        "Each marker names the path by its <code>S&lt;n&gt;</code> id.</p>\n"
        f"{rows}\n"
    )


def _map_section(model: Model, here: str, paths: list) -> str:
    plays = "".join(
        f'<button class="btn play" type="button" data-play="{i}" hidden>Play path {i + 1}</button>'
        for i in range(len(paths))
    )

    def starts_shared(index: int) -> bool:
        first = paths[index].steps[0].state if paths[index].steps else None
        return any(s.state == first for e in paths[:index] for s in e.steps)

    keys = " ".join(
        f'<span><i class="lp{min(i, 2) + 1}"></i>path {esc(p.id or i + 1)}: {esc(p.title)}'
        + (f', starts at <b class="pnum {path_class(i)}">{i + 1}</b>' if starts_shared(i) else "")
        + "</span>"
        for i, p in enumerate(paths)
    )
    shares = any(
        any(s.state == o.state for e in paths[:i] for s in e.steps for o in p.steps)
        for i, p in enumerate(paths)
    )
    steps = [
        {
            f"{s.state}>{s.via.id if s.via else ''}>"
            f"{p.steps[a + 1].state if a + 1 < len(p.steps) else ''}"
            for a, s in enumerate(p.steps)
        }
        for p in paths
    ]
    shared_step = any(
        any(k in e for k in ks if not k.endswith(">>"))
        for i, ks in enumerate(steps)
        for e in steps[:i]
    )
    shared_key = ' <span><i class="lshared"></i>shared step</span>' if shared_step else ""
    ways = (
        "one <b>path</b> (the coloured line)"
        if len(paths) == 1
        else f"<b>{len(paths)} paths</b>, one per coloured line"
    )
    read = (
        f'This use case <span class="soft">(StRS)</span> is reached by {ways}. A path goes from '
        f"one <b>situation</b> "
        '(circle) to the next; a <b>step</b> that has a pill is a behaviour <span class="soft">'
        "(SwRS)</span> with its "
        f"own tests; a plain line has none "
        f"yet.{' Where paths meet, they share the circle or the step.' if shares else ''}"
    )
    return (
        '<h2>How it is split</h2>\n<div class="map">\n'
        f'  <p class="mapread">{read}</p>\n  <div class="maptools">{plays}<span class="legend">'
        f"<span>{keys}{shared_key} "
        '<span><i class="lalt"></i>other outcome</span></span><span class="legend-dots">one dot = '
        "one scenario checked: "
        '<span class="dots"><i class="nom"></i></span>nominal <span class="dots"><i class="bnd">'
        "</i></span>boundary "
        '<span class="dots"><i class="ref"></i></span>refusal</span></span></div>\n'
        f"  {metro_svg(model, paths, here)}\n  {metro_list(model, paths, here)}\n</div>\n"
        f'<p class="facts">{map_summary(model, paths)}</p>'
    )


def use_case_page(model: Model, uc: Req) -> Page:
    """Return the page of a use case: its diagram, its map, its paths and its behaviours."""
    here = req_dir(uc)
    area = model.area(uc.scope)
    paths = model.paths.get(uc.id)
    on_map = set(cited_ids(paths)) if paths else None
    if paths:
        split = _map_section(model, here, paths)
    else:
        split = (
            '<h2>How it is split</h2>\n<p class="hint">The paths of this use case are not written '
            "yet, so there is no map: "
            "its behaviours are listed below.</p>"
        )
    diagram = ""
    drawn = model.drawn.get(uc.id)
    if drawn is not None:
        diagram = f'<h2>Use case diagram</h2>\n<figure class="ucd">{drawn}</figure>\n'
    elif uc.diagram is not None:
        diagram = (
            "<h2>Use case diagram</h2>\n"
            f'<figure class="ucd"><pre class="mermaid">{esc(uc.diagram)}</pre>'
            '<p class="ucd-fail" hidden>The diagram could not be drawn; its source is shown '
            "above.</p></figure>\n"
        )
    rows = "".join(_brow(model, here, b, on_map) for b in model.behaviours_of(uc.id))
    rows += "".join(_retired_row(model, here, b) for b in model.retired_behaviours_of(uc.id))
    body = (
        f'\n<p class="eyebrow">{_swatch(area.colour)}Use case {esc(uc.id)}</p>\n<h1>'
        f"{esc(uc.title)}</h1>\n"
        f'<blockquote class="need">{esc(uc.user_need)}</blockquote>'
        f"{_known_deviation(area, uc)}\n{diagram}{split}\n"
        f'{_declared_section(model, uc)}<h2>Behaviours of this use case</h2>\n<div class="blist">'
        f"{rows}</div>\n"
    )
    return Page(
        here,
        f"Use case {uc.id}: {uc.title}",
        body,
        [("Areas", ""), (area.title, area_dir(uc.scope)), (uc.id, None)],
        area.colour,
        mermaid=uc.diagram is not None and drawn is None,
        description=uc.user_need or uc.description,
        level="use-case",
        identifier=uc.id,
        name=uc.title,
        scope=uc.scope,
        manifest_description=uc.user_need or uc.description or None,
        diagram=uc.diagram,
    )


# ---------------------------------------------------------------------------------------- behaviour
def _where(model: Model, here: str, req: Req) -> str:
    blocks = []
    for parent_id in req.derives_from:
        parent = model.by_id.get(parent_id)
        if parent is None or not parent.active:
            continue
        link = f'<a href="{esc(link_to(model, here, req_dir(parent)))}">{esc(parent.id)}</a>'
        if parent.tier != USE_CASE_TIER:
            blocks.append(
                f'<div class="where"><p>Derives from {esc(parent.tier)} {link}.</p></div>'
            )
            continue
        paths = model.paths.get(parent.id, [])
        block = None
        for number, path in enumerate(paths):
            at = next((i for i, s in enumerate(path.steps) if s.via and s.via.id == req.id), -1)
            if at >= 0:
                track = "".join(
                    f'<span class="{"cur" if j == at else ""}"><i></i>'
                    f"{'<b></b>' if j < len(path.steps) - 1 else ''}</span>"
                    for j in range(len(path.steps))
                )
                block = (
                    f'<div class="where {path_class(number)}"><div class="track">'
                    f"{track}</div><p>Step {at + 1} "
                    f"of path {number + 1} in {link}: from “{esc(path.steps[at].state)}” to "
                    f"“{esc(path.steps[at + 1].state if at + 1 < len(path.steps) else '')}”.</p>"
                    f"</div>"
                )
                break
            option = next(
                (i for i, s in enumerate(path.steps) if any(o.id == req.id for o in s.options)), -1
            )
            if option >= 0:
                block = (
                    f'<div class="where alt"><p>Another outcome at step '
                    f"{option + 1} of path {number + 1} "
                    f"in {link}, in the state “{esc(path.steps[option].state)}”.</p></div>"
                )
                break
        outside = ", outside the paths drawn on its map" if paths else ""
        blocks.append(block or f'<div class="where"><p>Part of {link}{outside}.</p></div>')
    return "\n".join(blocks)


def _scenario_columns(lines: list[str]) -> str:
    columns: dict[str, list[str]] = {"GIVEN": [], "WHEN": [], "THEN": []}
    last = "GIVEN"
    for line in lines:
        word = line.split(" ", 1)[0]
        if word in columns:
            last = word
        columns[last].append(re.sub(r"^(?:GIVEN|WHEN|THEN|AND)\s+", "", line))
    return "".join(
        f"<div><b>{key.capitalize()}</b>{'<br>'.join(esc(x) for x in values)}</div>"
        for key, values in columns.items()
    )


def _scenario_body(scenario: Scenario) -> str:
    if not scenario.blocks:
        return '<p class="hint">No text under this scenario in the source.</p>'
    out = []
    for block in scenario.blocks:
        if block[0] == "steps":
            out.append(f'<div class="gwt">{_scenario_columns(block[1])}</div>')
        elif block[0] == "note":
            out.append(f'<p class="scn-note">{esc(block[1])}</p>')
        else:
            head = "".join(f"<th>{esc(c)}</th>" for c in block[1])
            body = "".join(
                "<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row) + "</tr>" for row in block[2]
            )
            out.append(
                f'<div class="scn-table"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
                f"</table></div>"
            )
    return "".join(out)


def behaviour_page(model: Model, req: Req) -> Page:
    """Return the page of a behaviour, or of a requirement of another tier, which reads the same."""
    here = req_dir(req)
    area = model.area(req.scope)
    parents = [
        model.by_id[p] for p in req.derives_from if p in model.by_id and model.by_id[p].active
    ]
    parent = next((p for p in parents if p.tier == USE_CASE_TIER), None)
    rule = _RULE_WORDS.sub(lambda m: f"<strong>{m.group(0)}</strong>", esc(req.description))
    cards = []
    for sc in req.scenarios:
        declared = next((d for d in req.declared if sc.id and d.id == sc.id), None)
        missing = (
            ' <span class="tag missing">missing</span>'
            if declared and not declared.tested_in
            else ""
        )
        tests = (
            f'<div class="scn-tests"><b>Tested by</b>{_file_list(model, declared.tested_in)}</div>'
            if declared
            else ""
        )
        sid = f'<span class="sid">{esc(sc.id)}</span>' if sc.id else ""
        cards.append(
            f'<details class="scn"><summary>{sid}<span class="k {kind_class(sc.kind)}">'
            f"{esc(sc.kind)}</span>"
            f"{esc(sc.name)}{missing}</summary>{_scenario_body(sc)}{tests}</details>"
        )
    exempt = (
        f'<p class="exempt">Exempt from code and test '
        f"markers{': ' + esc(req.exemption_reason) if req.exemption_reason else '.'}</p>"
        if req.exempt
        else ""
    )
    known = (
        f'<details class="known"><summary>Known limits ({len(req.known_issues)})</summary><ul>'
        + "".join(f"<li>{esc(known_limit(i))}</li>" for i in req.known_issues)
        + "</ul></details>"
        if req.known_issues
        else ""
    )
    siblings = model.behaviours_of(parent.id) if parent and req.tier == BEHAVIOUR_TIER else []
    index = next((i for i, s in enumerate(siblings) if s.id == req.id), -1)
    pager = ""
    if siblings and index >= 0:
        before = siblings[index - 1] if index > 0 else None
        after = siblings[index + 1] if index + 1 < len(siblings) else None
        pager = (
            f'<nav class="pager" aria-label="Behaviours of {esc(parent.id) if parent else ""}">'
            + (
                f'<a href="{esc(link_to(model, here, req_dir(before)))}">← {esc(before.id)}: '
                f"{esc(before.title)}</a>"
                if before
                else "<span></span>"
            )
            + (
                f'<a class="next" href="{esc(link_to(model, here, req_dir(after)))}">'
                f"{esc(after.id)}: "
                f"{esc(after.title)} →</a>"
                if after
                else ""
            )
            + "</nav>"
        )
    replaced = [
        o
        for o in model.retired
        if o.tier == req.tier and any(r.id == req.id for r in model.replacements_of(o))
    ]
    replaces = (
        '<div class="retired"><h2>Replaces</h2><div class="blist">'
        + "".join(_retired_row(model, here, o) for o in replaced)
        + "</div></div>"
        if replaced
        else ""
    )
    label = "Behaviour" if req.tier == BEHAVIOUR_TIER else req.tier
    crumbs: list[tuple[str, str | None]] = [("Areas", ""), (area.title, area_dir(req.scope))]
    if parent:
        crumbs.append((parent.id, req_dir(parent)))
    crumbs.append((req.id, None))
    body = (
        f'\n<p class="eyebrow">{_swatch(area.colour)}{esc(label)} {esc(req.id)}</p>\n<h1>'
        f"{esc(req.title)}</h1>\n"
        f'<p class="rule">{rule}</p>{_known_deviation(area, req)}\n'
        f"{_where(model, here, req)}\n<h2>Scenarios <small>{len(req.scenarios)}</small></h2>\n"
        '<p class="hint">The situations the tests check; open one to read it.</p>\n'
        + ("".join(cards) or '<p class="hint">Stated as one rule, without scenarios.</p>')
        + f"\n{exempt}\n"
        f'<div class="cols">\n  <section><h2>Implemented in <small>'
        f"{len(req.implemented_in)}</small></h2>"
        f"{_file_list(model, req.implemented_in)}</section>\n  <section><h2>Tested by <small>"
        f"{len(req.tested_in)}</small>"
        f"</h2>{_file_list(model, req.tested_in)}</section>\n</div>\n{known}\n{replaces}\n{pager}\n"
    )
    return Page(
        here,
        f"{label} {req.id}: {req.title}",
        body,
        crumbs,
        area.colour,
        description=req.description,
        level="behaviour" if req.tier == BEHAVIOUR_TIER else "other",
        identifier=req.id,
        name=req.title,
        scope=req.scope,
        manifest_description=req.description or None,
    )


# ------------------------------------------------------------------------------------------- search
def _match_only(*texts: str) -> dict[str, str]:
    """Return the ``m`` key of an entry: words that find it but are not shown under it."""
    words = " ".join(dict.fromkeys(text for text in texts if text))
    return {"m": words} if words else {}


def search_items(model: Model) -> list[dict[str, object]]:
    """Return the search entries: areas, use cases, behaviours, other tiers, then files."""
    items: list[dict[str, object]] = [
        {
            "k": "Area",
            "t": a.title,
            "s": a.id,
            "h": link_to(model, "", area_dir(a.id)),
            **_match_only(description_text(a.description)),
        }
        for a in model.areas
    ]

    def folder(req_or_scope: Req | str) -> str:
        target = area_dir(req_or_scope) if isinstance(req_or_scope, str) else req_dir(req_or_scope)
        return link_to(model, "", target)

    tiers = [USE_CASE_TIER, BEHAVIOUR_TIER, *_other_tier_names(model)]
    for tier in tiers:
        kind = {USE_CASE_TIER: "Use case", BEHAVIOUR_TIER: "Behaviour"}.get(tier, tier)
        for req in [*model.active, *model.retired]:
            if req.tier != tier:
                continue
            base = f"{req.id} {req.scope}"
            title = model.area(req.scope).title
            found = _match_only(title) if title != req.scope else {}
            if req.active:
                items.append(
                    {"k": kind, "t": req.title, "s": base, "i": req.id, "h": folder(req), **found}
                )
                continue
            target = next((r for r in model.replacements_of(req) if r.active), None)
            items.append(
                {
                    "k": kind,
                    "t": req.title,
                    "s": f"{base} {req.lifecycle}",
                    "i": req.id,
                    "h": folder(target) if target else folder(req.scope),
                    "r": 1,
                    **found,
                }
            )
    files: dict[str, dict[str, object]] = {}
    counts: dict[str, int] = {}
    for req in model.active:
        if req.tier != BEHAVIOUR_TIER:
            continue
        for role, names in (("code", req.implemented_in), ("test", req.tested_in)):
            for name in names:
                counts[name] = counts.get(name, 0) + 1
                if name not in files:
                    files[name] = {"k": "File", "t": name, "s": role, "h": folder(req)}
    for name in sorted(files):
        files[name]["n"] = counts[name]
        items.append(files[name])
    return items


def search_script(model: Model) -> str:
    """Return ``search-index.js``: the search entries as a script, safe to load inside HTML."""
    text = json.dumps(search_items(model), ensure_ascii=True, separators=(",", ":"))
    text = text.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return f"window.SEARCH={text};\n"


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def build_site_pages(model: Model) -> Site:
    """Return every page of the site, keyed by its folder (``""`` is the home page)."""
    site = Site()
    pages = [home_page(model)]
    pages += [area_page(model, a.id) for a in model.areas]
    for req in model.active:
        pages.append(
            use_case_page(model, req) if req.tier == USE_CASE_TIER else behaviour_page(model, req)
        )
    for page in pages:
        site.pages[page.dir] = document(model, page)
        site.needs_mermaid = site.needs_mermaid or page.mermaid
        site.page_list.append(page)
    return site
