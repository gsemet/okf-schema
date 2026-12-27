"""Helpers shared by the HTML report modules: escaping, plurals, scenario dots, relative links.

Every link of the site is relative to the folder of the page that holds it and ends in
``index.html``, so the site opens from disk as well as from a web server. The page bodies written
by ``--html-chunks --folder-links`` leave ``index.html`` out, for a host served by a web server.
"""

from __future__ import annotations

import html
import posixpath
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from .core import deviation_count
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


# @implements_req SwRS-OKFSCHEMA-OKFREQ-018
def page_link(from_dir: str, to_dir: str, folder: bool = False) -> str:
    """Return the relative link from the page in ``from_dir`` to the page in ``to_dir``.

    Args:
        from_dir:
            The site folder of the page that holds the link; ``""`` is the home page.
        to_dir:
            The site folder of the page it points to.
        folder:
            Leave ``index.html`` out, so that the link names the folder (``--folder-links``).

    Returns:
        The link, ending in ``index.html`` or, with ``folder``, in ``/``.

    Examples:
        >>> page_link("core/SwRS-A-1", "")
        '../../index.html'
        >>> page_link("core", "core/SwRS-A-1")
        'SwRS-A-1/index.html'
        >>> page_link("core/SwRS-A-1", "", folder=True)
        '../../'
        >>> page_link("core", "core/SwRS-A-1", folder=True)
        'SwRS-A-1/'
        >>> page_link("core", "core", folder=True)
        './'
    """
    rel = posixpath.relpath(to_dir or ".", from_dir or ".")
    if folder:
        return "./" if rel == "." else f"{_quoted(rel)}/"
    return "index.html" if rel == "." else f"{_quoted(rel)}/index.html"


def asset_link(from_dir: str, name: str) -> str:
    """Return the relative link from the page in ``from_dir`` to a file at the root of the site."""
    return posixpath.relpath(name, from_dir or ".")


# @implements_req SwRS-OKFSCHEMA-OKFREQ-018
def link_to(model: Model, from_dir: str, to_dir: str) -> str:
    """Return :func:`page_link` as the run asked: with or without ``index.html``."""
    return page_link(from_dir, to_dir, model.folder_links)


def req_link(model: Model, from_dir: str, identifier: str) -> str | None:
    """Return the link to the page of an active requirement, or ``None`` when the ID has none."""
    req = model.by_id.get(identifier)
    if req is None or not req.active:
        return None
    return link_to(model, from_dir, req_dir(req))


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


# ------------------------------------------------------------- a scope description, from Markdown
_PUNCTUATION = frozenset("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_LINK_TARGET = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)


def _convert(text: str, as_html: bool, links: bool = True) -> str:
    """Convert inline Markdown to HTML (``as_html``) or to its text without the marks.

    Anything the converter does not know stays text: raw HTML is escaped, never passed through.
    """

    def plain(value: str) -> str:
        return esc(value) if as_html else value

    def wrap(tag: str, inner: str) -> str:
        return f"<{tag}>{inner}</{tag}>" if as_html else inner

    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n and text[i + 1] in _PUNCTUATION:
            out.append(plain(text[i + 1]))
            i += 2
        elif c == "`":
            run = re.match(r"`+", text[i:])
            assert run is not None
            width = len(run.group())
            close = re.compile(rf"(?<!`){'`' * width}(?!`)").search(text, i + width)
            if close is None:
                out.append(plain(run.group()))
                i += width
            else:
                out.append(wrap("code", plain(text[i + width : close.start()])))
                i = close.end()
        elif c == "!" and text.startswith("![", i):
            out.append(plain("!["))  # an image is not converted, and its brackets make no link
            i += 2
        elif c == "[":
            end = _link_end(text, i)
            if end is None:
                out.append(plain(c))
                i += 1
            else:
                label_end, target, after = end
                inner = _convert(text[i + 1 : label_end], as_html, links=False)
                if links and as_html and _LINK_TARGET.fullmatch(target):
                    out.append(f'<a href="{esc(target)}" rel="noopener noreferrer">{inner}</a>')
                else:
                    out.append(inner)
                i = after
        elif c in "*_":
            width = 2 if text.startswith(c * 2, i) else 1
            mark = c * width
            mark_close = _mark_end(text, i, mark)
            if mark_close is None:
                run = re.match(rf"{re.escape(c)}+", text[i:])
                assert run is not None
                out.append(plain(run.group()))
                i += len(run.group())
            else:
                inner = _convert(text[i + width : mark_close], as_html, links)
                out.append(wrap("strong" if width == 2 else "em", inner))
                i = mark_close + width
        else:
            out.append(plain(c))
            i += 1
    return "".join(out)


def _link_end(text: str, start: int) -> tuple[int, str, int] | None:
    """Return the end of the label, the target and the end of a ``[label](target)`` at ``start``."""
    depth, i = 0, start
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        if text[i] == "[":
            depth += 1
        elif text[i] == "]":
            depth -= 1
            if depth == 0:
                break
        i += 1
    else:
        return None
    if i >= len(text) or not text.startswith("(", i + 1):
        return None
    depth, j = 0, i + 1
    while j < len(text):
        if text[j] == "(":
            depth += 1
        elif text[j] == ")":
            depth -= 1
            if depth == 0:
                break
        j += 1
    else:
        return None
    return i, text[i + 2 : j].strip(), j + 1


def _mark_end(text: str, start: int, mark: str) -> int | None:
    """Return where the emphasis opened at ``start`` with ``mark`` closes, or ``None``."""
    char, width = mark[0], len(mark)
    after = start + width
    if after >= len(text) or text[after].isspace():
        return None
    if char == "_" and start > 0 and text[start - 1].isalnum():
        return None  # an underscore inside a word, as in source_dirs, is no emphasis
    i = after
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif text[i] == "`":
            run = re.match(r"`+", text[i:])
            assert run is not None
            close = re.compile(rf"(?<!`){'`' * len(run.group())}(?!`)").search(
                text, i + len(run.group())
            )
            i = close.end() if close else i + len(run.group())
        elif text[i] == char:
            run = re.match(rf"{re.escape(char)}+", text[i:])
            assert run is not None
            size = len(run.group())
            closes = size >= width if width == 2 else size == 1
            ahead = text[i + width] if i + width < len(text) else " "
            if closes and not text[i - 1].isspace() and not (char == "_" and ahead.isalnum()):
                return i
            i += size
        else:
            i += 1
    return None


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def description_html(text: str) -> str:
    """Convert the inline Markdown of a scope description to HTML.

    Emphasis (``*a*``, ``_a_``), strong (``**a**``), code and ``http(s)`` links are converted.
    A link to any other target shows its text. Raw HTML, images, lists and headings are not
    converted: they stay text, escaped. Line breaks become spaces.

    .. versionadded:: 0.20.0

    Examples:
        >>> description_html("Pay *now*, see `source_dirs` or <b>this</b>.")
        'Pay <em>now</em>, see <code>source_dirs</code> or &lt;b&gt;this&lt;/b&gt;.'
        >>> description_html("[docs](https://example.org) [x](javascript:alert(1))")
        '<a href="https://example.org" rel="noopener noreferrer">docs</a> x'
    """
    return _convert(_one_line(text), as_html=True)


def description_text(text: str) -> str:
    """Return a scope description as plain text, without its Markdown marks.

    The result is for the places that cannot hold HTML (the page's meta description and the
    search data). It is not escaped: the caller escapes it for where it goes.

    .. versionadded:: 0.20.0

    Examples:
        >>> description_text("Pay *now*, see `source_dirs` and [docs](https://example.org).")
        'Pay now, see source_dirs and docs.'
    """
    return _convert(_one_line(text), as_html=False)


# ------------------------------------------------------------- the standard a scope follows
DEVIATIONS_HINT = "Deviations written by the project; okfreq does not check conformance."


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def standard_name_html(standard: Mapping[str, Any]) -> str:
    """Return the name of a standard, linked to its address, and its version.

    .. versionadded:: 0.22.0

    Examples:
        >>> standard_name_html({"name": "GFM", "version": "0.29"})
        'GFM 0.29'
        >>> standard_name_html({"name": "<b>", "url": "https://example.org"})
        '<a href="https://example.org" rel="noopener noreferrer">&lt;b&gt;</a>'
    """
    name = esc(standard["name"])
    if "url" in standard:
        name = f'<a href="{esc(standard["url"])}" rel="noopener noreferrer">{name}</a>'
    return f"{name} {esc(standard['version'])}" if "version" in standard else name


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def follows_sentence_html(standard: Mapping[str, Any]) -> str:
    """Return "Follows NAME VERSION: N known deviations" as HTML.

    .. versionadded:: 0.22.0

    Examples:
        >>> follows_sentence_html({"name": "GFM", "known_deviations": []})
        'Follows GFM: no known deviation'
    """
    count = deviation_count(len(standard["known_deviations"]))
    return f"Follows {standard_name_html(standard)}: {count}"


def _one_line(text: str) -> str:
    return re.sub(r"\s*[\r\n]+\s*", " ", str(text).strip())
