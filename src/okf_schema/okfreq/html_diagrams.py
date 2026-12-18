"""Draw the use case diagrams of a model as SVG, once, when a report is generated.

Mermaid lays a diagram out by measuring text, so it needs a browser. This module starts one
headless Chromium for the whole run, through the optional extra ``okf-schema[diagrams]``
(Python Playwright), and only when at least one active use case has a diagram. It loads the
packaged ``html_assets/mermaid.min.js`` into a blank page: no network and no file URL.

Every colour of a drawing is a CSS custom property with a neutral default, so a host restyles it
by setting variables only. Mermaid does colour arithmetic on its theme variables, which a
``var()`` would break, so each colour role gets a unique *sentinel* colour in ``themeVariables``
and the drawn SVG is rewritten afterwards: each sentinel becomes exactly the variable of its
role, with the neutral default as the last fallback.

Key API: :func:`draw_diagrams` returns the SVG of each diagram by requirement ID; it warns, or
fails with ``require=True``, when no browser is available.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib import resources
from typing import Any

import click

from .core import RequirementError
from .css_colours import KEPT_NAMES, NAMED_COLOURS, closest
from .html_common import esc
from .html_model import Model

#: Printed once per run when diagrams are left as Mermaid source.
NO_BROWSER_TEXT = (
    "the use case diagrams are left as Mermaid source: install okf-schema[diagrams] and run "
    '"playwright install chromium" to draw them.'
)

FONT_FAMILY = 'system-ui,-apple-system,"Segoe UI",Roboto,sans-serif'

#: The six main variables of a drawing: name, the existing ``--okfreq-*`` setting it falls back to,
#: and the neutral default of that setting (its value in ``viewer.css``).
DIAGRAM_VARIABLES: dict[str, tuple[str, str]] = {
    "fill": ("bg", "#ffffff"),
    "text": ("ink", "#000000"),
    "border": ("line", "#d9d9d9"),
    "line": ("soft", "#595959"),
    "alt": ("quote-bg", "#f5f5f5"),
    "note": ("paper", "#fafafa"),
}

#: The Mermaid theme variables that carry a colour, by the variable of the drawing that sets
#: them. Every one of them is set, so Mermaid derives none of the colours the three kinds read.
ROLES: dict[str, tuple[str, ...]] = {
    "fill": (
        "primaryColor",
        "mainBkg",
        "nodeBkg",
        "actorBkg",
        "labelBoxBkgColor",
        "stateBkg",
        "labelBackgroundColor",
        "compositeTitleBackground",
        "personBkg",
        "sequenceNumberColor",
    ),
    "text": (
        "primaryTextColor",
        "secondaryTextColor",
        "tertiaryTextColor",
        "textColor",
        "nodeTextColor",
        "actorTextColor",
        "signalTextColor",
        "signalColor",
        "labelTextColor",
        "loopTextColor",
        "noteTextColor",
        "transitionLabelColor",
        "stateLabelColor",
        "titleColor",
        "errorTextColor",
        "scaleLabelColor",
    ),
    "border": (
        "primaryBorderColor",
        "secondaryBorderColor",
        "tertiaryBorderColor",
        "nodeBorder",
        "actorBorder",
        "actorLineColor",
        "labelBoxBorderColor",
        "noteBorderColor",
        "clusterBorder",
        "border2",
        "compositeBorder",
        "innerEndBackground",
        "activationBorderColor",
        "flowContainerStroke",
        "personBorder",
    ),
    "line": (
        "lineColor",
        "arrowheadColor",
        "defaultLinkColor",
        "transitionColor",
        "specialStateColor",
    ),
    "alt": (
        "secondaryColor",
        "edgeLabelBackground",
        "activationBkgColor",
    ),
    "note": (
        "tertiaryColor",
        "clusterBkg",
        "compositeBackground",
        "altBackground",
        "rectBkgColor",
        "errorBkgColor",
        "sectionBkgColor",
    ),
    "sticky": ("noteBkgColor",),
}


def _sentinels() -> dict[str, str]:
    """Return the sentinel hex colour of each theme variable of :data:`ROLES`, all different."""
    result: dict[str, str] = {}
    index = 0
    for names in ROLES.values():
        for name in names:
            result[name] = (
                f"#{0xA0 + index:02x}{0x5C + index * 3 % 160:02x}{0x17 + index * 7 % 200:02x}"
            )
            index += 1
    return result


SENTINELS = _sentinels()

#: The colour of the soft shadow under a node: one more sentinel, taken by the border variable.
SHADOW_SENTINEL = "#fe01fd"
assert SHADOW_SENTINEL not in SENTINELS.values()


def variable_expression(group: str) -> str:
    """Return the CSS value that stands for a variable of the drawing, with its fallbacks.

    The six main variables fall back to an existing ``--okfreq-*`` setting; the seventh,
    ``sticky`` (the background of a note in a sequence diagram, which Mermaid draws yellow
    whatever the other colours), falls back to the ``note`` variable.

    Examples:
        >>> variable_expression("fill")
        'var(--okfreq-diagram-fill, var(--okfreq-bg, #ffffff))'
        >>> variable_expression("sticky")
        'var(--okfreq-diagram-sticky, var(--okfreq-diagram-note, var(--okfreq-paper, #fafafa)))'
    """
    if group == "sticky":
        return f"var(--okfreq-diagram-sticky, {variable_expression('note')})"
    fallback, default = DIAGRAM_VARIABLES[group]
    return f"var(--okfreq-diagram-{group}, var(--okfreq-{fallback}, {default}))"


#: Colours that Mermaid writes as constants, whatever the theme (default attributes that its
#: own style rules override, and parts that are never shown), by the variable that takes them.
CONSTANTS: dict[str, str] = {
    "#000000": "text",
    "#eaeaea": "fill",
    "#ffffff": "fill",
    "#666666": "border",
    "#999999": "border",
    "#edf2ae": "note",
    "#e0e0e0": "note",
}


def _replacements() -> dict[str, str]:
    group_of = {name: group for group, names in ROLES.items() for name in names}
    result = {CONSTANT: variable_expression(group) for CONSTANT, group in CONSTANTS.items()}
    result.update(
        {SENTINELS[name].lower(): variable_expression(group_of[name]) for name in SENTINELS}
    )
    result[SHADOW_SENTINEL] = variable_expression("border")
    return result


_REPLACEMENTS = _replacements()
_COLOUR = re.compile(
    r"#(?P<hex>[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-zA-Z])"
    r"|rgba?\(\s*(?P<r>\d+(?:\.\d+)?)\s*[, ]\s*(?P<g>\d+(?:\.\d+)?)\s*[, ]\s*(?P<b>\d+(?:\.\d+)?)"
    r"\s*(?:[,/]\s*(?P<a>[\d.]+%?)\s*)?\)"
)


def _swap(match: re.Match[str]) -> str:
    hex_value = match.group("hex")
    if hex_value is not None:
        if len(hex_value) == 3:
            hex_value = "".join(c * 2 for c in hex_value)
        return _REPLACEMENTS.get("#" + hex_value.lower(), match.group(0))
    channels = [round(float(match.group(c))) for c in ("r", "g", "b")]
    if any(c > 255 for c in channels):
        return match.group(0)
    found = _REPLACEMENTS.get("#" + "".join(f"{c:02x}" for c in channels))
    if found is None:
        return match.group(0)
    alpha = match.group("a")
    if alpha is None:
        return found
    opacity = float(alpha.rstrip("%")) / (100 if alpha.endswith("%") else 1)
    if opacity >= 1:
        return found
    return f"color-mix(in srgb, {found} {round(opacity * 100)}%, transparent)"


#: The properties whose value holds a colour, in a style block, a ``style`` attribute or as an
#: attribute (``fill="red"``): what follows the name is the value, up to ``;``, ``}`` or the quote.
_DECLARATION = re.compile(
    r"(?<![\w-])(?P<head>(?:fill|stroke|color|stop-color|flood-color|lighting-color"
    r"|background(?:-color)?|border(?:-(?:top|right|bottom|left))?(?:-color)?"
    r"|outline(?:-color)?|text-decoration(?:-color)?|caret-color|box-shadow|text-shadow|filter)"
    r"(?:=\"|\s*:\s*))(?P<value>[^;}\"{]*)"
)
_WORD = re.compile(r"(?<![\w#.-])[A-Za-z]+(?![\w(-])")
_MARKUP = re.compile(r"<style\b[^>]*>.*?</style>|<[^>]+>", re.S)
_DEFAULTS = {
    group: (int(default[1:3], 16), int(default[3:5], 16), int(default[5:7], 16))
    for group, (_, default) in DIAGRAM_VARIABLES.items()
}
_NAMED_GROUP = {name: closest(name, _DEFAULTS) for name in NAMED_COLOURS}


def _word(match: re.Match[str]) -> str:
    word = match.group(0).lower()
    if word in KEPT_NAMES or word not in _NAMED_GROUP:
        return match.group(0)
    return variable_expression(_NAMED_GROUP[word])


def _named(match: re.Match[str]) -> str:
    return match.group("head") + _WORD.sub(_word, match.group("value"))


def _named_in_markup(match: re.Match[str]) -> str:
    return _DECLARATION.sub(_named, match.group(0))


# @implements_req SwRS-OKFSCHEMA-OKFREQ-020
def map_sentinels(svg: str) -> str:
    """Replace every sentinel colour of a drawn SVG by the variable of its role.

    The sentinel is found in the ``<style>`` block and in attributes, spelled ``#rrggbb``,
    ``#rgb`` or ``rgb(...)``, in any case. A CSS named colour (``black``, ``white`` in a few
    marker attributes, ``red`` in the style of a state diagram) in a colour property becomes the
    variable whose neutral default is the closest to it; ``none``, ``transparent`` and
    ``currentColor`` stay. No other colour is left in the result.
    """
    return _MARKUP.sub(_named_in_markup, _COLOUR.sub(_swap, svg))


def _theme_variables() -> dict[str, str]:
    theme = {
        "background": "transparent",
        "fontFamily": FONT_FAMILY,
        "dropShadow": f"drop-shadow(1px 2px 2px {SHADOW_SENTINEL})",
    }
    theme.update(SENTINELS)
    return theme


_RENDER = """async ({id, text, theme}) => {
  // Mermaid's rough look draws its outlines with Math.random: a fixed sequence makes a drawing
  // depend on its source alone.
  let seed = 0x2545f491;
  Math.random = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  mermaid.initialize({startOnLoad: false, securityLevel: "strict", theme: "base",
                      themeVariables: theme, suppressErrorRendering: true});
  await document.fonts.ready;
  try {
    const drawn = await mermaid.render(id, text);
    return {id: id, svg: drawn.svg};
  } catch (error) {
    return {id: id, error: String((error && error.message) || error)};
  }
}"""


class BrowserUnavailableError(Exception):
    """Raised when Python Playwright or Chromium cannot be used."""


@contextmanager
def _browser() -> Iterator[Callable[[str, str], dict[str, str]]]:
    """Yield a function that draws one diagram in a headless Chromium started for the run.

    Each diagram is drawn in a page of its own, so that Mermaid's counters start again and a
    drawing depends on its source alone, not on the diagrams drawn before it.

    Raises:
        BrowserUnavailableError:
            If ``playwright`` cannot be imported or Chromium does not start.
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise BrowserUnavailableError(str(error)) from error
    try:
        manager = sync_playwright().start()
    except Exception as error:  # noqa: BLE001 - any start failure means "no browser"
        raise BrowserUnavailableError(str(error)) from error
    try:
        try:
            browser = manager.chromium.launch()
        except Exception as error:  # noqa: BLE001
            raise BrowserUnavailableError(str(error)) from error
        script = (
            resources.files("okf_schema.okfreq") / "html_assets" / "mermaid.min.js"
        ).read_text(encoding="utf-8")

        def draw(identifier: str, text: str) -> dict[str, str]:
            page = browser.new_page()
            try:
                page.set_content("<!doctype html><html><body></body></html>")
                page.add_script_tag(content=script)
                result: dict[str, str] = page.evaluate(
                    _RENDER, {"id": identifier, "text": text, "theme": _theme_variables()}
                )
                return result
            finally:
                page.close()

        try:
            yield draw
        finally:
            browser.close()
    finally:
        manager.stop()


_ROOT = re.compile(r"<svg\b[^>]*>")
_ID = re.compile(r'(?<=[\s"\'])id="([^"]+)"')


def _make_accessible(svg: str, identifier: str, title: str, source: str) -> str:
    """Give the root ``<svg>`` ``role="img"`` and, without ``accTitle``, an ``aria-label``."""
    root = _ROOT.search(svg)
    if root is None:
        return svg
    tag = root.group(0)
    tag = re.sub(r'\s(?:role|aria-label)="[^"]*"', "", tag)
    has_title = re.search(r"^\s*accTitle\s*[:{]", source, re.M) is not None
    has_desc = re.search(r"^\s*accDescr\s*[:{]", source, re.M) is not None
    extra = ' role="img"'
    if not (has_title or has_desc):
        extra += f' aria-label="{esc(f"Use case diagram of {identifier}: {title}")}"'
    tag = tag[:-1] + extra + ">"
    return svg[: root.start()] + tag + svg[root.end() :]


def _prefix_ids(svg: str, prefix: str) -> str:
    """Prefix every ``id`` that Mermaid left bare, so two drawings never share one.

    References (``url(#x)``, ``href="#x"``, ``aria-labelledby``, ``#x`` in the style block) are
    renamed with it.
    """
    bare = [i for i in dict.fromkeys(_ID.findall(svg)) if not i.startswith(prefix)]
    for old in sorted(bare, key=len, reverse=True):
        new = f"{prefix}-{old}"
        pattern = re.escape(old)
        svg = re.sub(rf'(?<=[\s"\'])id="{pattern}"', f'id="{new}"', svg)
        svg = re.sub(rf"url\(#{pattern}\)", f"url(#{new})", svg)
        svg = re.sub(rf'(href="#){pattern}(")', rf"\g<1>{new}\g<2>", svg)
        svg = re.sub(r'((?:aria-labelledby|aria-describedby)=")([^"]*)(")', _rename(old, new), svg)
        svg = re.sub(rf"(?<![\w-])#{pattern}(?![\w-])(?=[^<>]*[{{,])", f"#{new}", svg)
    return svg


def _rename(old: str, new: str) -> Any:
    def swap(match: re.Match[str]) -> str:
        words = [new if word == old else word for word in match.group(2).split()]
        return match.group(1) + " ".join(words) + match.group(3)

    return swap


# @implements_req SwRS-OKFSCHEMA-OKFREQ-020
def draw_diagrams(
    model: Model,
    *,
    require: bool = False,
) -> dict[str, str]:
    """Draw every active use case diagram of ``model``; return the SVG by requirement ID.

    .. versionadded:: 0.20.0

    One Chromium draws them all, and none starts when no use case has a diagram. Each drawing has
    ``role="img"``, a text alternative, ids that start with ``ucd-<ID>`` and colours that are
    CSS variables only.

    Args:
        model:
            The model of the report; its ``Req.diagram`` holds the Mermaid sources.
        require:
            Fail instead of warning when no browser is available (``--require-diagrams``).

    Returns:
        The SVG text by requirement ID; empty when there is no diagram or no browser.

    Raises:
        RequirementError:
            If Mermaid refuses a diagram, or no browser is available and ``require`` is set.
    """
    todo = [r for r in model.active if r.diagram is not None]
    if not todo:
        return {}
    drawn: dict[str, str] = {}
    try:
        with _browser() as draw:
            for req in todo:
                result = draw(f"ucd-{req.id}", req.diagram or "")
                if "error" in result:
                    raise RequirementError(
                        f"Cannot draw the use case diagram of {req.id} ({req.file}): "
                        f"{result['error']}"
                    )
                svg = map_sentinels(_prefix_ids(result["svg"], f"ucd-{req.id}"))
                drawn[req.id] = _make_accessible(svg, req.id, req.title, req.diagram or "")
    except BrowserUnavailableError:
        if require:
            raise RequirementError(f"okfreq: --require-diagrams: {NO_BROWSER_TEXT}") from None
        click.echo(f"okfreq: {NO_BROWSER_TEXT}", err=True)
        return {}
    return drawn


__all__ = [
    "DIAGRAM_VARIABLES",
    "NO_BROWSER_TEXT",
    "ROLES",
    "SENTINELS",
    "BrowserUnavailableError",
    "draw_diagrams",
    "map_sentinels",
    "variable_expression",
]
