"""The one-page HTML report: one self-contained file, no script, no link to another file, printable.

Sections, in order: title and date, a figure of four boxes and four links with their counts, a
sentence per box, the figures per area, one line per active requirement with a sentence on the
retired ones, and a short panel on how to read the page.
"""

from __future__ import annotations

import math

from .html_common import (
    DEVIATIONS_HINT,
    description_html,
    esc,
    follows_sentence_html,
    percent,
    plural,
    ratio,
)
from .html_model import ACCEPTANCE_MODE, BEHAVIOUR_TIER, USE_CASE_TIER, VALIDATION_MODE, Model, Req

CSS = """
:root{--paper:#fafafa;--bg:#ffffff;--ink:#000000;--soft:#595959;--line:#d9d9d9;--ok:#256b3a;
--no:#9b2c2c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1000px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:34px 0 8px}
p{max-width:820px}.date,.soft{color:var(--soft)}
code{font:13px ui-monospace,Menlo,Consolas,monospace;background:#f2f2f2;padding:1px 4px;
border-radius:4px}
svg{max-width:100%;height:auto}.box{fill:var(--paper);stroke:var(--line);stroke-width:1.5}
.name{font:600 15px system-ui,sans-serif;fill:var(--ink)}
.count{font:600 14px system-ui,sans-serif;fill:var(--ok)}.note{font:13px system-ui,sans-serif;
fill:var(--soft)}
.mono{font:12px ui-monospace,Menlo,Consolas,monospace;fill:var(--ink)}
.arrow{stroke:var(--soft);stroke-width:1.6;fill:none}.head{fill:var(--soft)}
.label{font:12px system-ui,sans-serif;fill:var(--soft)}
table{border-collapse:collapse;width:100%;background:var(--paper);font-size:14px}
th,td{border:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
th{background:#f2f2f2}th .adesc{font-weight:400;color:var(--soft)}
td.n{text-align:right;white-space:nowrap}
tr.uc td{font-weight:600;background:#f5f5f5}tr.sub td:first-child{padding-left:22px}
.yes{color:var(--ok)}.no{color:var(--no);font-weight:600}.na,.exempt{color:var(--soft)}
.read{background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:6px 18px;
margin-top:30px}
.read ul{margin:6px 0;padding-left:20px}
.table-scroll{overflow-x:auto}
h3{font-size:16px;margin:22px 0 6px}
.ucd{margin:0;background:var(--paper);border:1px solid var(--line);border-radius:12px;
padding:8px 6px 4px;overflow-x:auto}
.ucd svg{max-width:100%;height:auto}
.ucd pre{margin:0;font:12.5px ui-monospace,Menlo,Consolas,monospace}
.ucd svg .node rect,.ucd svg .actor{fill:var(--okfreq-diagram-fill,var(--okfreq-bg,#ffffff));
stroke:var(--okfreq-diagram-border,var(--okfreq-line,#d9d9d9))}
.ucd svg .note{fill:var(--okfreq-diagram-sticky,
var(--okfreq-diagram-note,var(--okfreq-paper,#fafafa)));
stroke:var(--okfreq-diagram-border,var(--okfreq-line,#d9d9d9))}
.ucd svg .cluster rect{fill:var(--okfreq-diagram-note,var(--okfreq-paper,#fafafa));
stroke:var(--okfreq-diagram-border,var(--okfreq-line,#d9d9d9))}
.ucd svg .edgeLabel{background-color:var(--okfreq-diagram-alt,var(--okfreq-quote-bg,#f5f5f5));
color:var(--okfreq-diagram-text,var(--okfreq-ink,#000000))}
.ucd svg .messageLine0,.ucd svg .messageLine1,.ucd svg .flowchart-link,.ucd svg .transition{
stroke:var(--okfreq-diagram-line,var(--okfreq-soft,#595959))}
.ucd svg .messageText,.ucd svg .noteText,.ucd svg .label text{
fill:var(--okfreq-diagram-text,var(--okfreq-ink,#000000))}
@media print{body{background:#fff}main{padding:0}tr{break-inside:avoid}h2{break-after:avoid}}
"""


def _state(value: str) -> str:
    return f'<td class="{value.replace("/", "")}">{esc(value)}</td>'


def _box(x: int, y: int, name: str, count: str, lines: list[str]) -> str:
    notes = "".join(
        f'<text class="note" x="{x + 14}" y="{y + 68 + i * 17}">{esc(t)}</text>'
        for i, t in enumerate(lines)
    )
    return (
        f'<rect class="box" x="{x}" y="{y}" width="200" height="120" rx="10"/>'
        f'<text class="name" x="{x + 14}" y="{y + 27}">{esc(name)}</text>'
        f'<text class="count" x="{x + 14}" y="{y + 48}">{esc(count)}</text>{notes}'
    )


def _angle(x1: int, y1: int, x2: int, y2: int) -> float:
    return round(math.degrees(math.atan2(y2 - y1, x2 - x1)), 1)


def _link(
    points: list[tuple[int, int]], name: str, count: str, lx: int, ly: int, anchor: str
) -> str:
    """Draw a link through ``points``, its arrow head at the last one, named and counted."""
    path = " ".join(f"{'M' if i == 0 else 'L'}{x} {y}" for i, (x, y) in enumerate(points))
    (x1, y1), (x2, y2) = points[-2], points[-1]
    return (
        f'<path class="arrow" d="{path}"/>'
        f'<path class="head" d="M{x2} {y2} l-9 -5 v10 z" '
        f'transform="rotate({_angle(x1, y1, x2, y2)} {x2} {y2})"/>'
        f'<text class="label" text-anchor="{anchor}" x="{lx}" y="{ly}">{esc(name)}</text>'
        f'<text class="label" text-anchor="{anchor}" x="{lx}" y="{ly + 16}">{esc(count)}</text>'
    )


def _of(part: int, whole: int) -> str:
    return f"{part} of {whole}"


def _figure(model: Model) -> str:
    k = model.keywords
    s = model.stats
    boxes = (
        _box(
            20,
            20,
            "Use cases (StRS)",
            f"{s.active_strs} active",
            ["What a person does", "and gets, from start", "to end."],
        )
        + _box(
            380,
            20,
            "Behaviours (SwRS)",
            f"{s.active_swrs} active",
            ["One rule, with its", "scenarios, small enough", "to test alone."],
        )
        + _box(
            740,
            20,
            "Code",
            plural(s.code_files, "file"),
            [f"carries {k['implements']}", "next to the source", "that produces it."],
        )
        + _box(
            380,
            200,
            "Tests",
            plural(s.test_files, "file"),
            [f"carry {k['tests']}", f"and {k['accepts']}", "for the paths."],
        )
    )
    links = (
        _link(
            [(378, 80), (222, 80)],
            "derives from",
            _of(s.derive_count, s.active_swrs),
            300,
            50,
            "middle",
        )
        + _link(
            [(738, 80), (582, 80)], "implements", _of(s.implemented, s.targets), 660, 50, "middle"
        )
        + _link([(480, 198), (480, 142)], "tests", _of(s.tested, s.targets), 492, 164, "start")
        + _link(
            [(378, 262), (120, 262), (120, 142)],
            "tests",
            _of(s.strs_with_tests, s.active_strs),
            250,
            226,
            "middle",
        )
    )
    return (
        '<svg viewBox="0 0 960 340" role="img" aria-labelledby="fig-title fig-desc">'
        '<title id="fig-title">How a use case reaches its code and its tests</title>'
        '<desc id="fig-desc">'
        f"{plural(s.active_strs, 'use case')} and {plural(s.active_swrs, 'behaviour')}. "
        f"Behaviours derive from use cases: {_of(s.derive_count, s.active_swrs)}. "
        f"Code implements behaviours: {_of(s.implemented, s.targets)}. "
        f"Tests test behaviours: {_of(s.tested, s.targets)}. "
        f"Tests test use cases: {_of(s.strs_with_tests, s.active_strs)}."
        "</desc>" + boxes + links + "</svg>"
    )


def _row(req: Req, cls: str = "", note: str = "") -> str:
    attr = f' class="{cls}"' if cls else ""
    extra = f' <span class="soft">{esc(note)}</span>' if note else ""
    return (
        f'<tr id="{esc(req.id)}"{attr}><td><code>{esc(req.id)}</code></td>'
        f"<td>{esc(req.title)}{extra}</td>{_state(req.implemented)}{_state(req.tested)}</tr>"
    )


def _first_use_case(model: Model, req: Req) -> str | None:
    """Return the ID of the first active use case that ``req`` derives from, if any."""
    return next(
        (
            p
            for p in req.derives_from
            if p in model.by_id and model.by_id[p].active and model.by_id[p].tier == USE_CASE_TIER
        ),
        None,
    )


def _group(model: Model, scope: str) -> str:
    """Return the rows of an area: each use case, its behaviours, then the others.

    A behaviour appears once, under its first active use case. When that use case is in another
    area, or when it has none, the behaviour comes after the use cases of its own area, with the
    IDs it derives from.
    """
    rows: list[str] = []
    seen: set[str] = set()
    for uc in (r for r in model.active if r.tier == USE_CASE_TIER and r.scope == scope):
        rows.append(_row(uc, "uc"))
        for b in model.behaviours_of(uc.id):
            if b.scope == scope and _first_use_case(model, b) == uc.id:
                rows.append(_row(b, "sub"))
                seen.add(b.id)
    loose = [
        r
        for r in model.active
        if r.tier == BEHAVIOUR_TIER and r.scope == scope and r.id not in seen
    ]
    for b in loose:
        parents = [p for p in b.derives_from if p in model.by_id and model.by_id[p].active]
        rows.append(_row(b, note=f"derives from {', '.join(parents)}" if parents else ""))
    for tier in (t for t in model.tiers if t not in (USE_CASE_TIER, BEHAVIOUR_TIER)):
        rows.extend(_row(r) for r in model.active if r.tier == tier and r.scope == scope)
    return "".join(rows)


def _diagrams_section(model: Model) -> str:
    """Return the "Use case diagrams" section, or nothing when no use case has a diagram.

    One figure per active use case, in the order of the table above, each under a heading with the
    use case's ID and title. A diagram that could not be drawn shows its Mermaid source as text.
    """
    figures = []
    for area in model.areas:
        for uc in (r for r in model.active if r.tier == USE_CASE_TIER and r.scope == area.id):
            if uc.diagram is None:
                continue
            drawn = model.drawn.get(uc.id)
            content = drawn if drawn is not None else f"<pre>{esc(uc.diagram)}</pre>"
            figures.append(
                f"<h3><code>{esc(uc.id)}</code> {esc(uc.title)}</h3>\n"
                f'<figure class="ucd">{content}</figure>\n'
            )
    return "<h2>Use case diagrams</h2>\n" + "".join(figures) if figures else ""


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _standards_section(model: Model) -> str:
    """Return the "Standards followed" section, or nothing when no scope follows a standard."""
    scopes = []
    for area in model.areas:
        if area.standard is None:
            continue
        lines = "".join(
            f'<li><a href="#{esc(item["id"])}"><code>{esc(item["id"])}</code></a> '
            f"<b>{esc(item['title'])}</b>: {description_html(item['text'])}</li>"
            for item in area.standard["known_deviations"]
        )
        scopes.append(
            f"<h3>{esc(area.title)}</h3>\n<p>{follows_sentence_html(area.standard)}</p>\n"
            + (f"<ul>{lines}</ul>\n" if lines else "")
            + f'<p class="soft">{esc(DEVIATIONS_HINT)}</p>\n'
        )
    return "<h2>Standards followed</h2>\n" + "".join(scopes) if scopes else ""


def _tested_rule(mode: str) -> str:
    """Say in plain words when a use case counts as tested in a coverage mode."""
    if mode == ACCEPTANCE_MODE:
        return (
            "has behaviours, every one of them is tested or exempt, and every path of the use "
            "case is accepted by a test or waived"
        )
    if mode == VALIDATION_MODE:
        return (
            "has behaviours, every one of them is tested (an exempt one too), and a test names the "
            "use case itself"
        )
    return "has behaviours and every one of them is tested (an exempt one too)"


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def render_single(model: Model) -> str:
    """Return the one-page report as one self-contained HTML document.

    Args:
        model:
            The model of the report.

    Returns:
        The HTML text; it loads nothing and holds no script.
    """
    s = model.stats
    k = model.keywords
    areas = "".join(
        f'<tr><td>{esc(model.area(sc.scope).title)}</td><td class="n">{sc.strs}</td>'
        f'<td class="n">{sc.swrs}</td>'
        f'<td class="n">{esc(ratio(sc.implemented, sc.targets))}</td><td class="n">'
        f"{esc(ratio(sc.tested, sc.targets))}</td></tr>"
        for sc in s.scopes
    )
    lines = []
    for area in model.areas:
        group = _group(model, area.id)
        if group:
            heading = esc(area.title)
            if area.title != area.id:
                heading += f" <code>{esc(area.id)}</code>"
            if area.description:
                heading += f' <span class="adesc">{description_html(area.description)}</span>'
            lines.append(f"<tr><th colspan=4>{heading}</th></tr>{group}")
    others = s.other_tiers
    other_text = (
        "<p><b>Other tiers</b>: "
        + ", ".join(
            f"{esc(name)} ({others[name][0]} active)"
            for name in [
                *(t for t in model.tiers if t in others),
                *sorted(set(others) - set(model.tiers)),
            ]
        )
        + ".</p>\n"
        if others
        else ""
    )
    if s.retired_total:
        by = ", ".join(
            f"{sum(row.values())} {esc(name)}" for name, row in sorted(s.retired.items())
        )
        verb = "is" if s.retired_total == 1 else "are"
        retired = (
            f"{plural(s.retired_total, 'requirement')} {verb} retired ({by}); "
            "they are not listed or counted above."
        )
    else:
        retired = "No requirement is retired."
    stamp = f" on {esc(model.generated_at)}" if model.generated_at else ""
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>Requirements of {esc(model.title)}</title>\n<style>{CSS}</style>\n</head>\n<body>"
        f"\n<main>\n"
        f'<h1>Requirements of {esc(model.title)}</h1>\n<p class="date">Report generated{stamp}.</p>'
        f"\n"
        f"{_figure(model)}\n"
        f"{other_text}"
        f"<p><b>Use cases</b> (StRS) say what a person does and gets: {s.active_strs} active.</p>\n"
        f"<p><b>Behaviours</b> (SwRS) are the rules the software follows, each with its scenarios: "
        f"{s.active_swrs} active.</p>\n"
        f"<p><b>Code</b> carries <code>{esc(k['implements'])}</code> next to what implements a "
        f"behaviour: "
        f"{plural(s.code_files, 'file')} carry one.</p>\n"
        f"<p><b>Tests</b> carry <code>{esc(k['tests'])}</code> or <code>{esc(k['accepts'])}</code>"
        f": "
        f"{plural(s.test_files, 'file')} carry one.</p>\n"
        "<h2>By area</h2>\n"
        '<div class="table-scroll"><table><thead><tr><th>Area</th><th>Use cases</th><th>'
        "Behaviours</th>"
        f"<th>Implemented</th><th>Tested</th></tr></thead><tbody>{areas}</tbody>"
        f'<tfoot><tr><th>Total</th><th class="n">{s.active_strs}</th><th class="n">'
        f"{s.active_swrs}</th>"
        f'<th class="n">{esc(ratio(s.implemented, s.targets))}</th><th class="n">'
        f"{esc(ratio(s.tested, s.targets))}</th>"
        f"</tr></tfoot></table></div>\n"
        f'<p class="soft">Implemented {esc(percent(s.implemented, s.targets))}, tested '
        f"{esc(percent(s.tested, s.targets))}; "
        "counted over active behaviours that are coverage targets.</p>\n"
        "<h2>Every active requirement</h2>\n"
        '<div class="table-scroll"><table><thead><tr><th>ID</th><th>Title</th><th>Implemented</th>'
        "<th>Tested</th></tr></thead>"
        f"<tbody>{''.join(lines)}</tbody></table></div>\n"
        f'<p class="soft">{retired}</p>\n'
        f"{_standards_section(model)}"
        f"{_diagrams_section(model)}"
        '<section class="read"><h2>How to read this page</h2><ul>'
        "<li>Each line is one requirement; a use case is followed, indented, by the behaviours "
        "that derive from it.</li>"
        "<li><b>implemented</b> means that a source file names the requirement in a marker "
        f"(<code>{esc(k['implements'])}</code>).</li>"
        "<li><b>tested</b> means that a test names it in a marker "
        f"(<code>{esc(k['tests'])}</code>, <code>{esc(k['accepts'])}</code>); it does not say "
        "that the test ran or passed.</li>"
        f"<li>A use case counts as tested when it {esc(_tested_rule(model.mode))}. Its retired "
        "behaviours do not count, as in the JSON and Markdown reports.</li>"
        "<li><b>exempt</b> means the requirement is excused from code and test markers; "
        "<b>n/a</b> means the figure does not apply, as for the implemented state of a use "
        "case, which its behaviours carry.</li>"
        "</ul></section>\n"
        "</main>\n</body>\n</html>\n"
    )
