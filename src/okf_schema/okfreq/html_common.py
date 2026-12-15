"""Helpers shared by the HTML report modules: escaping, plurals, scenario dots, relative links.

Every link of the site is relative to the folder of the page that holds it and ends in
``index.html``, so the site opens from disk as well as from a web server.
"""

from __future__ import annotations

import html
import posixpath
from urllib.parse import quote

from .html_model import Model, Req, Scenario, Transition

_KIND_CLASS = {"nominal": "nom", "boundary": "bnd", "refusal": "ref", "failure": "ref"}


def esc(value: object) -> str:
    """Escape text for an HTML text node or a double-quoted attribute (also valid in SVG).

    Examples:
        >>> esc('<b a="1">&')
        '&lt;b a=&quot;1&quot;&gt;&amp;'
    """
    return html.escape(str(value), quote=True)


def kind_class(kind: str) -> str:
    """Return the CSS class of a scenario kind (``nom``, ``bnd`` or ``ref``)."""
    return _KIND_CLASS.get(kind, "nom")


def plural(count: int, word: str) -> str:
    """Return ``count`` and ``word``, with an ``s`` unless the count is one.

    Examples:
        >>> plural(2, "test")
        '2 tests'
    """
    return f"{count} {word}{'' if count == 1 else 's'}"


def tests_phrase(count: int) -> str:
    """Return the count of tests as a short phrase."""
    return plural(count, "test")


def scenario_dots(scenarios: list[Scenario]) -> str:
    """Return one coloured dot per scenario."""
    dots = "".join(
        f'<i class="{kind_class(s.kind)}" title="{esc((s.id + " ") if s.id else "")}{esc(s.kind)}: '
        f'{esc(s.name)}"></i>'
        for s in scenarios
    )
    return f'<span class="dots">{dots}</span>'


def scenarios_of(model: Model, via: Transition) -> list[Scenario]:
    """Return the scenarios of a cited behaviour that a transition covers.

    All of them when the transition names no kind.
    """
    req = model.by_id.get(via.id)
    return [s for s in (req.scenarios if req else []) if not via.kind or s.kind == via.kind]


def area_dir(scope: str) -> str:
    """Return the site folder of an area."""
    return scope


def req_dir(req: Req) -> str:
    """Return the site folder of the page of a requirement."""
    return f"{req.scope}/{req.id}"


def _quoted(path: str) -> str:
    return "/".join(quote(part, safe="") for part in path.split("/"))


def page_link(from_dir: str, to_dir: str) -> str:
    """Return the relative link from the page in ``from_dir`` to the page in ``to_dir``.

    Examples:
        >>> page_link("core/SwRS-A-1", "")
        '../../index.html'
        >>> page_link("core", "core/SwRS-A-1")
        'SwRS-A-1/index.html'
    """
    rel = posixpath.relpath(to_dir or ".", from_dir or ".")
    return "index.html" if rel == "." else f"{_quoted(rel)}/index.html"


def asset_link(from_dir: str, name: str) -> str:
    """Return the relative link from the page in ``from_dir`` to a file at the root of the site."""
    return posixpath.relpath(name, from_dir or ".")


def req_link(model: Model, from_dir: str, identifier: str) -> str | None:
    """Return the link to the page of an active requirement, or ``None`` when the ID has none."""
    req = model.by_id.get(identifier)
    return page_link(from_dir, req_dir(req)) if req is not None and req.active else None


def percent(part: int, whole: int) -> str:
    """Return ``part`` of ``whole`` as a percentage, or ``n/a`` when ``whole`` is zero.

    Examples:
        >>> percent(1, 3)
        '33.3%'
        >>> percent(0, 0)
        'n/a'
    """
    if whole == 0:
        return "n/a"
    value = part / whole * 100
    return f"{value:.0f}%" if value == int(value) else f"{value:.1f}%"


def ratio(part: int, whole: int) -> str:
    """Return ``part/whole``, or ``n/a`` when ``whole`` is zero."""
    return "n/a" if whole == 0 else f"{part}/{whole}"
