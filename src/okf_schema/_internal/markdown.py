"""Read the few Markdown structures the OKF 0.3 checks need.

Fenced code blocks, HTML comments, headings and links, with no Markdown parser:
:func:`has_section_of_links` reads an ``index.md`` (W27) and :func:`outline`
reads the headings of a ``log.md`` (W28). OKF means Open Knowledge Format.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_FENCE_OPEN_RE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
_ATX_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]+(.*))?$")
_ATX_CLOSING_RE = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
_SETEXT_RE = re.compile(r" {0,3}(?:=+|-+)[ \t]*$")
_RULE_RE = re.compile(r" {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
# A line that starts a list item or a block quote: what follows it is no setext heading.
_CONTAINER_RE = re.compile(r" {0,3}(?:>|(?:[-+*]|\d{1,9}[.)])(?:[ \t]|$))")
_DEFINITION_RE = re.compile(r" {0,3}\[(?!\^)((?:\\.|[^\[\]\\])+)\]:")
# A code span, a whole comment, or the start of a comment that goes on.
_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)|<!--.*?-->|<!--")
_INLINE_LINK_RE = re.compile(
    r"(?<![!\\])\[(?:\\.|[^\[\]\\]|\[(?:\\.|[^\[\]\\])*\])*\]\((?:[^()\n]|\([^()\n]*\))*\)"
)
_REFERENCE_RE = re.compile(r"\[((?:\\.|[^\[\]\\])*)\](?:\[((?:\\.|[^\[\]\\])*)\])?")
_OTHER_LINK_RES = (
    _INLINE_LINK_RE,
    re.compile(r"<[A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\x00-\x20<>]*>"),  # autolink
    re.compile(r"<[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+>"),  # e-mail autolink
    re.compile(r"<a\s(?:[^<>]*\s)?href\s*=", re.IGNORECASE),
)


def fence_opened_by(line: str) -> str:
    """Return the fence that *line* opens (such as ``"```"``), or ``""``.

    Examples:
        >>> fence_opened_by("~~~~ text")
        '~~~~'
        >>> fence_opened_by("```a```")
        ''
    """
    match = _FENCE_OPEN_RE.fullmatch(line)
    if match is None or (match.group(1)[0] == "`" and "`" in match.group(2)):
        return ""
    return match.group(1)


def closes_fence(line: str, fence: str) -> bool:
    """Return whether *line* closes the code block that *fence* opened.

    Examples:
        >>> closes_fence("````", "```")
        True
        >>> closes_fence("~~~", "```")
        False
    """
    stripped = line.strip()
    return (
        len(line) - len(line.lstrip(" ")) <= 3
        and bool(stripped)
        and set(stripped) == {fence[0]}
        and len(stripped) >= len(fence)
    )


def _strip_spans(line: str, *, closed_later: bool) -> tuple[str, bool]:
    """Return *line* without comments and code, and whether a comment goes on below.

    A code span becomes one backtick, so the line still holds text. A ``<!--``
    that no later line closes is plain text, unless it starts the line.
    """
    kept: list[str] = []
    position = 0
    for match in _SPAN_RE.finditer(line):
        if match.group(0) == "<!--":
            if not closed_later and line[: match.start()].strip():
                continue
            kept.append(line[position : match.start()])
            return "".join(kept), True
        kept.append(line[position : match.start()])
        kept.append("`" if match.group(1) else "")
        position = match.end()
    kept.append(line[position:])
    return "".join(kept), False


def _visible_lines(text: str) -> list[str]:
    """Return the lines of *text* with fenced code and HTML comments blanked."""
    lines = text.split("\n")
    last_close = max((number for number, line in enumerate(lines) if "-->" in line), default=-1)
    visible: list[str] = []
    fence = ""
    comment = False
    for number, line in enumerate(lines):
        if comment:
            end = line.find("-->")
            if end < 0:
                visible.append("")
                continue
            comment = False
            line = line[end + 3 :]
        elif fence:
            if closes_fence(line, fence):
                fence = ""
            visible.append("")
            continue
        else:
            fence = fence_opened_by(line)
            if fence:
                visible.append("")
                continue
        line, comment = _strip_spans(line, closed_later=number < last_close)
        visible.append(line)
    return visible


@dataclass
class Heading:
    """One heading: its text and the number of the first line below it."""

    text: str
    end: int


@dataclass
class Outline:
    """What :func:`outline` reads in a Markdown body.

    Attributes:
        lines:
            The lines, with fenced code and HTML comments blanked.
        headings:
            Every heading, ``#`` or underlined, in reading order.
        has_text:
            Whether some line holds text that is not a heading.
    """

    lines: list[str]
    headings: list[Heading]
    has_text: bool


# @implements_req SwRS-OKFSCHEMA-CORE-001
def outline(text: str) -> Outline:
    r"""Read the headings of the Markdown *text* and whether it holds other text.

    A heading is ``#`` to ``######``, or a text underlined with ``===`` or
    ``---``. A ``---`` under a list item, a quote or a blank line is a rule.
    Rules and link reference definitions are not text.

    Args:
        text:
            Markdown body, without frontmatter.

    Returns:
        The :class:`Outline` of the body.

    Examples:
        >>> read = outline("2026-07-06\n---\n\n- entry\n")
        >>> [heading.text for heading in read.headings], read.has_text
        (['2026-07-06'], True)
    """
    lines = _visible_lines(text)
    headings: list[Heading] = []
    text_lines: set[int] = set()
    paragraph: list[int] = []  # the lines of the open paragraph, which may be underlined
    in_container = False  # inside a list item or a quote, until a blank line
    for number, line in enumerate(lines):
        if not line.strip():
            paragraph, in_container = [], False
            continue
        if paragraph and _SETEXT_RE.match(line):
            title = " ".join(lines[index].strip() for index in paragraph)
            headings.append(Heading(title, number + 1))
            text_lines.difference_update(paragraph)
            paragraph = []
            continue
        atx = _ATX_RE.match(line)
        if atx:
            title = _ATX_CLOSING_RE.sub("", atx.group(1) or "").strip()
            headings.append(Heading(title, number + 1))
            paragraph, in_container = [], False
            continue
        if _RULE_RE.match(line):
            paragraph, in_container = [], False
            continue
        if _CONTAINER_RE.match(line):
            paragraph, in_container = [], True
        elif not paragraph and _DEFINITION_RE.match(line):
            continue
        elif not in_container and (paragraph or not line.startswith(("    ", "\t", "|"))):
            paragraph.append(number)
        text_lines.add(number)
    return Outline(lines, headings, bool(text_lines))


def _label(text: str) -> str:
    """Return a reference label as Markdown compares it."""
    return " ".join(text.split()).casefold()


# @implements_req SwRS-OKFSCHEMA-CORE-001
def has_section_of_links(text: str) -> bool:
    r"""Return whether *text* has a heading with at least one link somewhere below it.

    A link is an inline link, a reference link, an autolink or an HTML
    ``<a href>``. An image, and anything in code or in an HTML comment, is not.

    Args:
        text:
            Markdown body, without frontmatter.

    Returns:
        ``True`` when a link stands below the first heading.

    Examples:
        >>> has_section_of_links("# Contents\n\n- [Clock](clock.md)\n")
        True
        >>> has_section_of_links("- [Clock](clock.md)\n")
        False
    """
    read = outline(text)
    if not read.headings:
        return False
    below = [line for line in read.lines[read.headings[0].end :] if not _DEFINITION_RE.match(line)]
    joined = "\n".join(below)
    if any(pattern.search(joined) for pattern in _OTHER_LINK_RES):
        return True
    definitions = (_DEFINITION_RE.match(line) for line in read.lines)
    labels = {_label(match.group(1)) for match in definitions if match}
    for match in _REFERENCE_RE.finditer(joined):
        if match.start() and joined[match.start() - 1] in "!\\":
            continue
        if _label(match.group(2) or match.group(1)) in labels:
            return True
    return False
