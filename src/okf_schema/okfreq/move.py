"""Move requirements to another scope, keeping their UUID, text and approval.

.. versionadded:: 0.22.0

A move gives a requirement the next ID of its target scope. Everything okfreq reads follows:
relation fields, ``superseded_by``, citations and links in requirement files, and the markers
of the configured source and test directories. The old ID joins ``retired_ids``, the change
log names both IDs and a mapping file records them for ``okfreq trace-compare``.

Building and writing are kept apart:

- :func:`read_moves` reads the bulk file, requirement ID to scope name;
- :func:`plan_move` reads the project and returns every change, without writing;
- :func:`apply_move` writes a plan, checks that no trace evidence was lost, and puts every
  file back on any failure.

A process killed from outside restores nothing; its copies stay in an ``okfreq-move-*``
folder of the system's temporary folder.

Examples:
    >>> from tempfile import TemporaryDirectory
    >>> from okf_schema.okfreq.core import create_requirement, init_requirements
    >>> with TemporaryDirectory() as directory:
    ...     root = init_requirements(Path(directory) / "requirements")
    ...     _ = create_requirement(
    ...         root, "StRS", "Export", "The tool SHALL export.", project="demo",
    ...         scope="default", origin="native",
    ...     )
    ...     config = root / "config.yml"
    ...     _ = config.write_text(config.read_text().replace(
    ...         "scopes:\\n", "scopes:\\n  export: {}\\n"))
    ...     plan = plan_move(root, [("StRS-default-001", "export")])
    ...     [(move.old, move.new) for move in plan.moves]
    [('StRS-default-001', 'StRS-export-001')]
"""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
from bisect import bisect_left, bisect_right, insort
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import accumulate
from pathlib import Path, PurePosixPath
from typing import Any, Protocol
from urllib.parse import quote, unquote

import click
from ruamel.yaml import YAML
from ruamel.yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from okf_schema._internal.supersession import slash_path
from okf_schema._internal.utils import root_relative
from okf_schema._internal.yaml import extract_frontmatter, make_yaml
from okf_schema.file_links import _FileLinkContext, inspect_file_links
from okf_schema.okfreq.core import (
    _OUTSIDE,
    RequirementError,
    _allocate,
    _config_with_retired,
    _deviation_findings,
    _find_scope,
    _id_pattern,
    _id_stem,
    _marker_pattern,
    _read_standards,
    _scanned_directories,
    _tier_schemas,
    _with_log_entry,
    config_tiers,
    lifecycle_field,
    load_config,
    load_requirements,
    marker_scan,
    natural_key,
    owner_policy,
    project_path,
    requirement_projector,
    tiers_path,
)
from okf_schema.okfreq.trace_compare import (
    NotAMappingError,
    TraceCompareError,
    _json_pairs,
    _read_text,
    _unreadable,
    _yaml_pairs,
    compare_traces,
)
from okf_schema.projection import ProjectionError, _links_span

# @implements_req SwRS-OKFSCHEMA-OKFREQ-022

__all__ = [
    "Move",
    "MoveFailedError",
    "MovePlan",
    "UnusableMovesError",
    "apply_move",
    "plan_move",
    "read_moves",
]

_EXTERNAL_FIELDS = frozenset({"external_id", "external_url"})
_GENERATED_RELATIONS = frozenset({"derived_by", "supersedes"})
_PATH_RESOLUTIONS = frozenset(
    {
        "document-relative",
        "path-field",
        "bundle-relative",
        "bundle-relative-stem",
        "project-relative",
    }
)
_WEB_ADDRESS = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^\s<>\"'`]+")
_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]+:")
# A title holds no blank line. A link or a definition ends after it; other words make it prose.
_IN_TITLE = r"(?!\n[ \t]*\r?\n)"
_TITLE = (
    rf""" (?:"(?:\\.|{_IN_TITLE}[^"\\])*"|'(?:\\.|{_IN_TITLE}[^'\\])*'"""
    rf"""|\((?:\\.|{_IN_TITLE}[^()\\])*\))"""
).strip()
_DESTINATION = r"<(?P<angle>[^<>\r\n]*)>|(?P<bare>(?:[^\s()<>]|\([^\s()]*\))+)"
_INLINE_LINK = re.compile(rf"\]\(\s*(?:{_DESTINATION})(?=(?:\s+{_TITLE})?\s*\))")
_REFERENCE_LINK = re.compile(
    r"(?m)^[ ]{0,3}\[(?!\^)(?=[^\]\r\n]*[^\]\s])[^\]\r\n]+\]:[ \t]*"
    rf"(?:{_DESTINATION})"
    rf"(?:(?:[ \t]+|[ \t]*\r?\n[ \t]*){_TITLE}(?=[ \t]*\r?$))?[ \t]*\r?$"
)
# A line that ends a block, so that a reference definition may follow it.
_BLOCK_END = re.compile(
    r" {0,3}(?:#{1,6}(?:[ \t]|$)|```|~~~|<|=+[ \t]*$|-+[ \t]*$|(?:[-*_][ \t]*){3,}$)"
)
# The parts of a reference definition as CommonMark reads it, the leading spaces of its lines
# removed. Its destinations may hold ``<``, ``>`` and nested parentheses, more than a link's here.
_LABEL = re.compile(r"\[(?!\^)(?=\s*[^\]\s])(?:\\[\s\S]|[^\[\]\\])+\]:[ \t]*(?:\n[ \t]*)?")
_ANGLE_DESTINATION = re.compile(r"<((?:\\.|[^<>\\\r\n])*)>")
_BARE_DESTINATION = re.compile(r"[^<\x00-\x20\x7f][^\x00-\x20\x7f]*")
_PARENTHESIS = re.compile(r"\\.|([()])")
_DEFINITION_END = re.compile(
    rf"(?m)(?:(?:[ \t]+|[ \t]*\r?\n[ \t]*){_TITLE}(?=[ \t]*\r?$))?[ \t]*\r?$"
)
# The blocks of CommonMark that decide where a definition can be.
_QUOTE = re.compile(r" {0,3}>[ ]?")
_LIST_ITEM = re.compile(r"( {0,3})([-+*]|(\d{1,9})[.)])( +|$)")
_THEMATIC_BREAK = re.compile(r" {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
_HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_UNDERLINE = re.compile(r" {0,3}(?:=+|-+)[ \t]*$")
_BLANK = re.compile(r"^[ \t]*$")
# How each kind of HTML block opens and ends.
_HTML_BLOCKS = (
    (
        re.compile(r"(?i) {0,3}<(?:pre|script|style|textarea)(?:[ \t>]|$)"),
        re.compile(r"(?i)</(?:pre|script|style|textarea)>"),
    ),
    (re.compile(r" {0,3}<!--"), re.compile(r"-->")),
    (re.compile(r" {0,3}<\?"), re.compile(r"\?>")),
    (re.compile(r" {0,3}<!\[CDATA\["), re.compile(r"\]\]>")),
    (re.compile(r" {0,3}<![A-Za-z]"), re.compile(r">")),
    (
        re.compile(
            r"(?i) {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|"
            r"col|colgroup|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|"
            r"frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|"
            r"nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|"
            r"th|thead|title|tr|track|ul)(?:[ \t>]|/>|$)"
        ),
        _BLANK,
    ),
)
# Any other tag alone on its line: it cannot interrupt a paragraph.
_HTML_TAG = re.compile(
    r""" {0,3}(?:<[A-Za-z][A-Za-z0-9-]*(?:\s+[A-Za-z_:][A-Za-z0-9_.:-]*"""
    r"""(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?)*\s*/?>"""
    r"""|</[A-Za-z][A-Za-z0-9-]*\s*>)[ \t]*$"""
)
# What may stand before the ``[`` of a line: spaces and the markers of quotes and lists.
_PREFIX = re.compile(r"[ \t>*+\-0-9.)]*")
# What a single word of a definition needs to be read as a path: a folder or an extension.
_PATH_LIKE = re.compile(r"[/\\]|\.[A-Za-z][A-Za-z0-9]*$|^\.")
# The escapes of YAML and of most languages that end in a letter, a digit or ``_``.
_ESCAPED = r"0abtnvfreNLP_"
_AFTER_ESCAPE = (
    rf"(?<=\\[{_ESCAPED}])|(?<=\\x[0-9A-Fa-f]{{2}})"
    r"|(?<=\\u[0-9A-Fa-f]{4})|(?<=\\U[0-9A-Fa-f]{8})"
)
# The same, but not after an escaped backslash.
_ESCAPE_BEFORE = re.compile(
    rf"(?<!\\)(?:\\\\)*\\(?:[{_ESCAPED}]|x[0-9A-Fa-f]{{2}}|u[0-9A-Fa-f]{{4}}|U[0-9A-Fa-f]{{8}})\Z"
)
# One escape of a YAML double-quoted scalar, a joined line included.
_YAML_ESCAPE = re.compile(
    r"\\(?:x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|(\r\n|\r|\n)[ \t]*|(.))"
)
_YAML_CHARACTERS = dict(zip(_ESCAPED, "\0\a\b\t\n\v\f\r\x1b\x85\u2028\u2029\xa0", strict=True))
# What ``surrogateescape`` makes of a byte that is not UTF-8.
_INVALID_BYTE = re.compile("[\udc80-\udcff]")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_INDEX_BLOCK = re.compile(r"(?s)<!-- okfreq:index:start -->.*?<!-- okfreq:index:end -->")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")
_SKIPPED_FOLDERS = frozenset({".git", ".venv", "node_modules", "__pycache__"})


class UnusableMovesError(ValueError):
    """A bulk file that cannot be read as a mapping of requirement ID to scope.

    .. versionadded:: 0.22.0
    """


class MoveFailedError(RequirementError):
    """A move that failed while writing; the message says what was put back.

    .. versionadded:: 0.22.0
    """


class _CheckFailedError(Exception):
    """The trace check found a difference after writing."""


@dataclass(frozen=True)
class Move:
    """One requirement to move.

    .. versionadded:: 0.22.0
    """

    old: str
    new: str
    title: str
    old_scope: str
    new_scope: str
    old_file: Path
    new_file: Path
    approved: bool
    old_owner: str | None
    new_owner: str | None

    @property
    def owner_change(self) -> bool:
        """Whether an approved requirement gets another owner by moving."""
        return self.approved and self.old_owner != self.new_owner


@dataclass
class _Change:
    """The planned content of one file."""

    step: str
    data: bytes


@dataclass
class MovePlan:
    """Every change of a move, built by :func:`plan_move` before anything is written.

    .. versionadded:: 0.22.0

    ``changes`` holds the new bytes of the existing files to rewrite, ``created`` the new
    files with the file whose mode each one takes, ``removed`` the files to delete and
    ``projected`` the requirements whose generated fields are projected afterwards.
    ``report`` is the preview, without its closing line.
    """

    root: Path
    project: Path
    moves: list[Move]
    mapping_file: Path
    mapping_label: str
    changes: dict[Path, _Change] = field(default_factory=dict)
    created: dict[Path, tuple[_Change, Path | None]] = field(default_factory=dict)
    removed: list[Path] = field(default_factory=list)
    projected: list[Path] = field(default_factory=list)
    report: list[str] = field(default_factory=list)
    # The markers written in another letter case that the plan rewrites: by file and by
    # spelling, the moved ID they stand for. The trace check counts them as that ID.
    respelled: dict[tuple[Path, str], str] = field(default_factory=dict)

    @property
    def mapping(self) -> dict[str, str]:
        """Old ID to new ID, in the order of the request."""
        return {move.old: move.new for move in self.moves}

    def respell(self, entry: _Scanned) -> None:
        """Record the markers of *entry* that are rewritten from another letter case."""
        real = Path(os.path.realpath(entry.file))
        self.respelled.update({(real, spelled): old for spelled, old in entry.respelled.items()})


class _Renaming(Protocol):
    """What a move or a purge plan says to the helpers they share."""

    @property
    def root(self) -> Path: ...

    @property
    def project(self) -> Path: ...

    @property
    def mapping_file(self) -> Path: ...

    @property
    def mapping(self) -> Mapping[str, str | None]: ...


@dataclass(frozen=True)
class _Edit:
    """One replacement in a text, and the old IDs it is about."""

    start: int
    end: int
    text: str
    olds: frozenset[str] = frozenset()
    authored: bool = True


def _counted(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _key(path: Path | str) -> str:
    """Return the form of a path under which two spellings of it are the same."""
    return os.path.normcase(os.path.abspath(path))


def _real(path: Path | str) -> str:
    return os.path.normcase(os.path.realpath(path))


def _within(real: str, folder: str) -> bool:
    return real == folder or real.startswith(folder.rstrip(os.sep) + os.sep)


def _shown(path: Path, project: Path) -> str:
    """Return *path* relative to the project, with ``/`` separators."""
    return Path(os.path.relpath(path, project)).as_posix()


def _today() -> str:
    return datetime.date.today().isoformat()


def _decode(data: bytes) -> str:
    """Decode any bytes, so that encoding the text again gives them back."""
    return data.decode("utf-8", "surrogateescape")


def _encode(text: str) -> bytes:
    return text.encode("utf-8", "surrogateescape")


def _newline(text: str) -> str:
    """Return the line ending of *text*: CRLF, a lone CR, or LF."""
    return "\r\n" if "\r\n" in text else "\r" if "\r" in text else "\n"


def _universal(text: str) -> str:
    """Return *text* with each lone CR as a LF, so that every position stays."""
    return re.sub(r"\r(?!\n)", "\n", text)


def _as_scanned(text: str) -> tuple[str, Sequence[int]]:
    """Return *text* as ``marker_scan`` reads it, and the position in *text* of each character.

    The scan drops the bytes that are not UTF-8 and ends a line at a lone carriage return.
    """
    if not _INVALID_BYTE.search(text):
        return _universal(text), range(len(text))
    kept = [index for index, character in enumerate(text) if not _INVALID_BYTE.match(character)]
    return _universal("".join(text[index] for index in kept)), kept


def _unescaped(text: str, start: int, end: int) -> tuple[str, list[tuple[int, int]]]:
    """Decode the double-quoted scalar at ``text[start:end]``, with the source of each character."""
    characters: list[str] = []
    spans: list[tuple[int, int]] = []
    at = start
    while at < end:
        escape = _YAML_ESCAPE.match(text, at, end)
        if escape is None:
            characters.append(text[at])
            spans.append((at, at + 1))
            at += 1
            continue
        code = escape[1] or escape[2] or escape[3]
        if code or escape[5] is not None:
            characters.append(
                chr(int(code, 16)) if code else _YAML_CHARACTERS.get(escape[5], escape[5])
            )
            spans.append(escape.span())
        at = escape.end()
    return "".join(characters), spans


def _destinations(body: str) -> Iterator[tuple[int, re.Match[str], str, bool]]:
    """Yield the links of a Markdown body that are outside code.

    Each one is ``(position, match, group, definition)``: *group* names the destination and
    *definition* says that it is a reference definition, which cannot interrupt a paragraph.
    """
    code = _code_spans(body)
    last = -2  # where the latest definition ends
    for regex in (_INLINE_LINK, _REFERENCE_LINK):
        for match in regex.finditer(body):
            start = match.start()
            if any(low <= start < high for low, high in code):
                continue
            definition = regex is _REFERENCE_LINK
            if definition:
                previous = body[body.rfind("\n", 0, max(start - 1, 0)) + 1 : start].rstrip("\r\n")
                if previous.strip() and start != last + 1 and not _BLOCK_END.match(previous):
                    continue
                last = match.end()
            yield start, match, "angle" if match["angle"] is not None else "bare", definition


def _opening_fence(line: str) -> re.Match[str] | None:
    """Return the fence that *line* opens; with a backtick after backticks it is text."""
    fence = _FENCE.match(line)
    if fence and fence[1][0] == "`" and "`" in line[fence.end() :]:
        return None
    return fence


def _interrupts(line: str) -> bool:
    """Say whether *line* ends a paragraph instead of continuing it."""
    if (
        _opening_fence(line)
        or any(regex.match(line) for regex in (_QUOTE, _HEADING, _THEMATIC_BREAK))
        or any(opening.match(line) for opening, _ in _HTML_BLOCKS)
    ):
        return True
    item = _LIST_ITEM.match(line)
    return item is not None and item.end() < len(line) and item[3] in (None, "1")


def _continued(line: str, containers: Sequence[int | None]) -> tuple[int, int]:
    """Return how many of *containers* go on in *line*, and where its own text starts.

    A container is ``None`` for a quote, and the width of its indent for a list item.
    """
    at = 0
    for count, width in enumerate(containers):
        rest = line[at:]
        if width is None:
            quote = _QUOTE.match(rest)
            if quote is None:
                return count, at
            at += quote.end()
        elif rest.strip():
            if len(rest) - len(rest.lstrip(" ")) < width:
                return count, at
            at += width
    return len(containers), at


def _goes_on(line: str, matched: int, containers: Sequence[int | None]) -> bool:
    """Say whether *line*, after *matched* of *containers*, can go on an open paragraph.

    Where a container is not matched, any list marker starts a new item. A tag alone on
    its line starts no HTML block there either: it cannot interrupt a paragraph.
    """
    if not line.strip() or _interrupts(line):
        return False
    return matched == len(containers) or not _LIST_ITEM.match(line)


def _index_at(prefix: str, column: int) -> int:
    """Return the index of what stands at *column* once the tabs of *prefix* are expanded."""
    width = 0
    for index, character in enumerate(prefix):
        if width >= column:
            return index
        width += 4 - width % 4 if character == "\t" else 1
    return len(prefix) + column - width


def _balanced(destination: str) -> bool:
    """Say whether the parentheses of *destination* that are not escaped go in pairs."""
    depth = 0
    for match in _PARENTHESIS.finditer(destination):
        if match[1]:
            depth += 1 if match[1] == "(" else -1
            if depth < 0:
                return False
    return depth == 0


def _definition(text: str, at: int) -> tuple[int, int, int] | None:
    """Read the reference definition that starts at *at* in *text*, if there is one.

    It returns where its destination starts and ends, and where the definition ends.
    """
    label = _LABEL.match(text, at)
    if label is None:
        return None
    angle = _ANGLE_DESTINATION.match(text, label.end())
    if angle is not None:
        (low, high), after = angle.span(1), angle.end()
    else:
        bare = _BARE_DESTINATION.match(text, label.end())
        if bare is None or not _balanced(bare[0]):
            return None
        low, high = bare.span()
        after = high
    end = _DEFINITION_END.match(text, after)
    return None if end is None else (low, high, end.end())


def _block_definitions(body: str) -> Iterator[tuple[int, int, int, str, bool]]:
    """Yield the reference definitions of *body*, found by following its blocks.

    They are those of CommonMark, in quotes, list items and after HTML or indented code too.
    Each one is ``(position, start, end, destination, sure)``: ``start`` and ``end`` are
    those of the destination, and *sure* is false where the place is uncertain: after a tab,
    or indented like code right after another definition.
    """
    starts = [0, *(match.end() for match in _LINE_BREAK.finditer(body))]
    line_ends: list[int] = []  # where each line ends, its line break left out
    # The blocks are followed with the tabs of each prefix expanded, as CommonMark reads
    # them. Only the columns come from these lines: texts and positions are those of *body*.
    lines: list[str] = []
    prefixes: list[str] = []
    for low, high in zip(starts, [*starts[1:], len(body)], strict=True):
        line = body[low:high].rstrip("\r\n")
        prefix = _PREFIX.match(line)
        assert prefix is not None  # it matches the empty text too
        line_ends.append(low + len(line))
        lines.append(prefix[0].expandtabs(4) + line[prefix.end() :])
        prefixes.append(prefix[0])

    # The paragraph read last for definitions, once for all those that it holds.
    joined = ""
    offsets: list[int] = []  # where each of its lines starts in *joined*
    origins: list[int] = []  # and in *body*
    first = stop = 0  # the numbers of its first line and of the line after it
    held: list[int | None] = []  # the containers it was read in
    containers: list[int | None] = []
    paragraph = prose = False  # an open paragraph, and one that holds more than definitions
    fence = ""
    closing: re.Pattern[str] | None = None  # of the open HTML block
    skipped = 0
    empty = False  # the innermost list item holds nothing yet
    for index, line in enumerate(lines):
        if skipped:
            skipped -= 1
            continue
        matched, at = _continued(line, containers)
        rest = line[at:]
        if empty and matched == len(containers) and not rest.strip():
            containers.pop()  # an item begins with one blank line at most
            matched -= 1
        empty = False
        if matched < len(containers):
            if not (paragraph and _goes_on(rest, matched, containers)):
                del containers[matched:]
                paragraph = prose = False
                fence, closing = "", None
            elif prose:
                continue  # a lazy line of the paragraph
        if fence:
            fenced = _FENCE.match(rest)
            if fenced and fenced[1].startswith(fence) and not rest[fenced.end() :].strip():
                fence = ""
            continue
        if closing is not None:
            if closing.search(rest):
                closing = None
            continue
        opened = False  # whether the innermost container of this line is a new list item
        while not _THEMATIC_BREAK.match(rest):
            quote = _QUOTE.match(rest)
            item = None if quote else _LIST_ITEM.match(rest)
            if quote:
                containers.append(None)
                width = quote.end()
            elif item and (not paragraph or (item.end() < len(rest) and item[3] in (None, "1"))):
                # More than four spaces after the marker are indented code of the item.
                near = len(item[4]) <= 4 and item.end() < len(rest)
                width = item.end() if near else len(item[1]) + len(item[2]) + 1
                containers.append(width)
            else:
                break
            opened = item is not None
            at += width
            rest = rest[width:]
            paragraph = prose = False
        if not rest.strip():
            paragraph = prose = False
            empty = opened
            continue
        if len(rest) - len(rest.lstrip(" ")) < 4:
            fenced = _opening_fence(rest)
            if fenced:
                fence, paragraph, prose = fenced[1], False, False
                continue
            if (
                _HEADING.match(rest)
                or _THEMATIC_BREAK.match(rest)
                or (prose and _UNDERLINE.match(rest))
            ):
                paragraph = prose = False
                continue
            ends = next((end for opening, end in _HTML_BLOCKS if opening.match(rest)), None)
            if ends is None and not paragraph and _HTML_TAG.match(rest):
                ends = _BLANK
            if ends is not None:
                paragraph = prose = False
                closing = None if ends.search(rest) else ends
                continue
        elif not paragraph:
            continue  # indented code
        if prose or not rest.lstrip().startswith("["):
            paragraph = prose = True
            continue
        if not (index < stop and containers == held):
            texts: list[str] = []
            origins = []
            for number in range(index, len(lines)):
                depth, begin = _continued(lines[number], containers) if number > index else (0, at)
                tail = lines[number][begin:]
                if number > index and not _goes_on(tail, depth, containers):
                    break
                if number > index and depth == len(containers) and _UNDERLINE.match(tail):
                    break  # it makes a heading of the lines before, or follows their definition
                column = len(lines[number]) - len(tail.lstrip(" \t"))
                origins.append(starts[number] + _index_at(prefixes[number], column))
                texts.append(body[origins[-1] : line_ends[number]])
            joined = "\n".join(texts)
            offsets = [0, *accumulate(len(text) + 1 for text in texts[:-1])]
            first, stop, held = index, index + len(texts), list(containers)
        offset, origin = offsets[index - first], origins[index - first]
        definition = _definition(joined, offset)
        if definition is None:
            paragraph = prose = True
            continue
        low, high, after = definition
        number = bisect_right(offsets, low) - 1
        start = origins[number] + low - offsets[number]
        skipped = joined.count("\n", offset, after)
        # Parsers differ on a definition indented like code right after another one.
        indented = paragraph and len(rest) - len(rest.lstrip(" ")) >= 4
        sure = not indented and "\t" not in body[starts[index] : origin]
        paragraph, prose = True, False
        yield origin, start, start + high - low, joined[low:high], sure


def _apply(text: str, edits: Iterable[_Edit]) -> str:
    for edit in sorted(edits, key=lambda item: item.start, reverse=True):
        text = text[: edit.start] + edit.text + text[edit.end :]
    return text


def _covered(start: int, end: int, spans: Iterable[tuple[int, int]]) -> bool:
    return any(low < end and start < high for low, high in spans)


def _any_case(config: dict[str, Any]) -> bool:
    """Return whether ``markers.id_pattern`` reads an ID in any letter case."""
    return bool(_id_pattern(config).flags & re.IGNORECASE)


def _id_regex(
    identifiers: Iterable[str], *, escapes: bool = False, any_case: bool = False
) -> re.Pattern[str]:
    """Match each of *identifiers* as a whole ID, the longest first.

    With *escapes*, an ID right after an escape such as ``\\n`` is a whole one too. With
    *any_case*, the letter case of an ID does not count.
    """
    choices = "|".join(re.escape(item) for item in sorted(identifiers, key=len, reverse=True))
    before = r"(?<![A-Za-z0-9_-])"
    if escapes:
        before = f"(?:{before}|{_AFTER_ESCAPE})"
    flags = "i" if any_case else ""
    return re.compile(rf"{before}(?{flags}:{choices})(?![A-Za-z0-9_-])")


# --- the bulk file --------------------------------------------------------------------------------


def read_moves(path: str | os.PathLike[str]) -> list[tuple[str, str]]:
    """Read a bulk file: a flat mapping of requirement ID to the name of the target scope.

    .. versionadded:: 0.22.0

    A name that ends in ``.json`` is read as JSON, any other name as YAML. Encodings are
    those of the mapping file of ``okfreq trace-compare``.

    Args:
        path:
            The bulk file.

    Returns:
        ``(ID, scope)`` pairs in the order of the file, none for an empty file.

    Raises:
        UnusableMovesError:
            If the file cannot be parsed, is not one flat mapping, holds a key or a value
            that is not a text, or writes an ID twice.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     bulk = Path(directory) / "moves.yml"
        ...     _ = bulk.write_text("SwRS-CORE-004: export\\n")
        ...     read_moves(bulk)
        [('SwRS-CORE-004', 'export')]
    """
    name = os.fspath(path)
    is_json = name.lower().endswith(".json")
    wrong_shape = f"{name} is not a mapping of requirement ID to scope."
    try:
        try:
            text = _read_text(path)
        except (OSError, ValueError) as error:
            raise _unreadable(name, "JSON" if is_json else "YAML", error) from error
        # An empty file is not a wrong one: it names no requirement.
        blank = ("", "---", "...")
        lines = [line.strip() for line in text.splitlines()]
        if not text.strip() or (
            not is_json and all(line in blank or line.startswith("#") for line in lines)
        ):
            return []
        pairs = (_json_pairs if is_json else _yaml_pairs)(path, name)
    except NotAMappingError as error:
        raise UnusableMovesError(wrong_shape) from error
    except TraceCompareError as error:
        raise UnusableMovesError(str(error)) from error
    moves: dict[str, str] = {}
    for identifier, scope in pairs:
        if not identifier.strip():
            raise UnusableMovesError(wrong_shape)
        if identifier in moves:
            raise UnusableMovesError(f"{name}: {identifier} is there twice.")
        if not (isinstance(scope, str) and scope.strip()):
            raise UnusableMovesError(f"{name}: {identifier} must map to the name of one scope.")
        moves[identifier] = scope
    return list(moves.items())


# --- requirement files ----------------------------------------------------------------------------


def _scalar(value: str, style: str | None) -> str:
    """Write *value* as a YAML scalar, in the quoting *style* of the one it replaces."""
    if style == '"':
        return json.dumps(value, ensure_ascii=False)
    if style != "'":
        try:
            plain = YAML(typ="safe", pure=True).load(f"key: {value}")
        except Exception:  # noqa: BLE001 - anything unreadable is quoted
            plain = None
        if plain == {"key": value}:
            return value
    return "'" + value.replace("'", "''") + "'"


def _scalars(node: Node, top: str = "") -> Iterator[tuple[str, ScalarNode]]:
    """Yield every scalar under *node* with the top-level key that holds it.

    The values of ``external_id`` and ``external_url`` belong to another system and are
    left out.
    """
    if isinstance(node, ScalarNode):
        yield top, node
    elif isinstance(node, SequenceNode):
        for item in node.value:
            yield from _scalars(item, top)
    elif isinstance(node, MappingNode):
        for key, value in node.value:
            name = key.value if isinstance(key, ScalarNode) else ""
            if name in _EXTERNAL_FIELDS:
                continue
            yield from _scalars(key, top or name)
            yield from _scalars(value, top or name)


def _node_at(node: Node | None, pointer: str) -> ScalarNode | None:
    """Return the scalar that the JSON pointer *pointer* names."""
    for token in pointer.split("/")[1:]:
        name = token.replace("~1", "/").replace("~0", "~")
        if isinstance(node, SequenceNode) and name.isdigit():
            node = node.value[int(name)] if int(name) < len(node.value) else None
        elif isinstance(node, MappingNode):
            node = next(
                (value for key, value in node.value if getattr(key, "value", None) == name), None
            )
        else:
            return None
    return node if isinstance(node, ScalarNode) else None


@dataclass
class _Requirements:
    """What rewriting one requirement file needs to know about the whole move."""

    root: Path
    project: Path
    tiers: Path
    mapping: dict[str, str]
    pattern: re.Pattern[str]
    escaped: re.Pattern[str]
    moved: dict[str, tuple[str, Path]]
    schemas: dict[str, dict[str, Any]]
    # One per plan: it lists the Markdown files of the bundle once, for every requirement.
    links: _FileLinkContext = field(default_factory=_FileLinkContext)

    def target(self, decoded: str, resolution: str, document: Path) -> Path:
        """Return the file that the path *decoded* of *document* names."""
        if resolution == "project-relative":
            base = self.project
        elif resolution.startswith("bundle-relative") or decoded.startswith("/"):
            base = self.tiers
        else:
            base = document.parent
        return Path(os.path.normpath(os.path.join(base, decoded.lstrip("/"))))

    def path_value(
        self,
        value: str,
        resolution: str,
        document: Path,
        new_document: Path,
        *,
        superseded_by: bool = False,
    ) -> tuple[str, str | None] | None:
        """Return the new form of a path value and the old ID of its moved target.

        ``None`` when the value stays as it is.
        """
        if _SCHEME.match(value) or value.startswith("//"):
            return None
        cut = min((value.find(mark) for mark in "#?" if mark in value), default=len(value))
        path, suffix = value[:cut], value[cut:]
        decoded = unquote(path)
        if not decoded:
            return None
        rooted = decoded.startswith("/")
        from_file = resolution in ("path-field", "document-relative", "link")
        stem = resolution == "bundle-relative-stem"
        target = self.target(decoded, resolution, document)
        moved = self.moved.get(_key(f"{target}.md" if stem else target))
        if moved is None and resolution == "link" and not target.suffix:
            moved = self.moved.get(_key(f"{target}.md"))
            stem = moved is not None
        relative = from_file and not rooted
        if moved is None and not (relative and new_document != document):
            return None
        new_target = moved[1] if moved else target
        if stem:
            new_target = new_target.with_suffix("")
        if superseded_by:
            # The form ``okfreq supersede`` writes: from the bundle root.
            new = slash_path(root_relative(new_target, self.tiers))
        elif resolution == "project-relative":
            new = _shown(new_target, self.project)
        elif resolution.startswith("bundle-relative") or rooted:
            new = ("/" if rooted else "") + _shown(new_target, self.tiers)
        else:
            new = _shown(new_target, new_document.parent)
            if path.endswith("/") and not new.endswith("/"):
                new += "/"
        if "%" in path:
            new = quote(new, safe="/")
        if new == path:
            return None
        return new + suffix, moved[0] if moved else None

    def frontmatter_edits(
        self,
        text: str,
        data: dict[str, Any],
        document: Path,
        new_document: Path,
    ) -> tuple[list[_Edit], list[tuple[int, int]], Node | None]:
        """Return the edits of the frontmatter, the spans handled as paths and its nodes."""
        frontmatter, _ = extract_frontmatter(text)
        assert frontmatter is not None  # load_requirements refused the file otherwise
        offset = 3
        node = YAML(typ="safe", pure=True).compose(frontmatter)
        edits: list[_Edit] = []
        paths: list[tuple[int, int]] = []
        schema = self.schemas.get(str(data.get("type", "")).casefold(), {})
        values: dict[str, tuple[str, str, str | None]] = {}
        for result in inspect_file_links(
            data,
            schema,
            document,
            bundle_root=self.tiers,
            project_root=self.project,
            _context=self.links,
        ):
            if result.resolution in _PATH_RESOLUTIONS and isinstance(result.value, str):
                values[result.value_identity] = (
                    result.value,
                    str(result.resolution),
                    result.syntax,
                )
        if isinstance(data.get("superseded_by"), str):
            syntax = values.get("/superseded_by", ("", "", "plain"))[2]
            values["/superseded_by"] = (data["superseded_by"], "path-field", syntax)
        for pointer, (value, resolution, syntax) in values.items():
            scalar = _node_at(node, pointer)
            if scalar is None:
                continue
            top = pointer.split("/")[1]
            if top in _EXTERNAL_FIELDS:
                continue
            span = (offset + scalar.start_mark.index, offset + scalar.end_mark.index)
            paths.append(span)
            prefix, target, rest = "", value, ""
            if syntax == "wikilink" and value.startswith("[[") and value.endswith("]]"):
                target, separator, label = value[2:-2].partition("|")
                prefix, rest = "[[", f"{separator}{label}]]"
            found = self.path_value(
                target.strip(),
                resolution,
                document,
                new_document,
                superseded_by=top == "superseded_by",
            )
            if found is not None:
                new, old = found
                edits.append(
                    _Edit(
                        *_replacement(text, scalar, f"{prefix}{new}{rest}"),
                        frozenset({old} if old else ()),
                        authored=top not in _GENERATED_RELATIONS,
                    )
                )
        seen: set[int] = set()
        for top, scalar in _scalars(node) if node is not None else ():
            start = offset + scalar.start_mark.index
            end = offset + scalar.end_mark.index
            # An ID is looked for in the value: an escape before it is one character.
            if scalar.style == '"':
                value, sources = _unescaped(text, start, end)
            else:
                value, sources = text[start:end], [(at, at + 1) for at in range(start, end)]
            web = [match.span() for match in _WEB_ADDRESS.finditer(value)]
            for match in self.pattern.finditer(value):
                if _covered(*match.span(), web):
                    continue
                span = sources[match.start()][0], sources[match.end() - 1][1]
                if span[0] in seen or _covered(*span, paths):
                    continue
                seen.add(span[0])
                edits.append(
                    _Edit(
                        *span,
                        self.mapping[match[0]],
                        frozenset({match[0]}),
                        authored=top not in _GENERATED_RELATIONS,
                    )
                )
        return edits, paths, node

    def body_edits(
        self,
        text: str,
        body_start: int,
        links: tuple[int, int] | None,
        document: Path,
        new_document: Path,
        unchecked: list[tuple[int, str]] | None = None,
    ) -> list[_Edit]:
        """Return the edits of the body: the destinations of its links, then the IDs.

        *unchecked* gets the position and the destination of each reference definition
        whose path should change and is left to the user.
        """
        body = text[body_start:]
        code = _code_spans(body)
        excluded = [match.span() for match in _WEB_ADDRESS.finditer(text)]
        if links is not None:
            excluded.append(links)
        edits: list[_Edit] = []
        written = [
            (position, *match.span(group), match[group], definition, True)
            for position, match, group, definition in _destinations(body)
        ]
        taken = {link[1] for link in written}
        rewritten: list[tuple[int, int]] = []  # the spans of the paths replaced, in order
        written += [
            (position, start, end, destination, True, sure)
            for position, start, end, destination, sure in _block_definitions(body)
            if start not in taken
        ]
        for position, low, high, destination, definition, sure in written:
            start, end = body_start + low, body_start + high
            # A path is written over its own destination only: any other span is listed.
            sure = sure and text[start:end] == destination
            if (
                not destination
                or destination.startswith("#")
                or _SCHEME.match(destination)
                or _covered(body_start + position, body_start + position + 1, excluded)
            ):
                continue
            decoded = unquote(re.split("[#?]", destination, maxsplit=1)[0])
            if not decoded or self.pattern.fullmatch(decoded):
                continue  # an ID and no path: the pass over the IDs replaces it
            exists = os.path.exists(self.target(decoded, "link", document))
            if definition and not (exists or _PATH_LIKE.search(decoded)):
                continue  # prose that has the shape of a definition
            found = self.path_value(destination, "link", document, new_document)
            if found is not None:
                # Where two replacements overlap, neither destination would stay whole.
                below = bisect_left(rewritten, (end,))
                sure = sure and not (below and rewritten[below - 1][1] > start)
            if not sure:
                if found is not None and unchecked is not None:
                    unchecked.append((start, destination))
                continue
            if found is not None:
                new, old = found
                edits.append(_Edit(start, end, new, frozenset({old} if old else ())))
                insort(rewritten, (start, end))
            if found is not None or exists:  # a file that stays keeps its name
                excluded.append((start, end))
        code = [(body_start + low, body_start + high) for low, high in code]
        for match in self.escaped.finditer(text, body_start):
            # Right after an escape, an ID is a whole one in code only.
            whole = self.pattern.match(text, match.start()) or (
                _covered(*match.span(), code)
                and _ESCAPE_BEFORE.search(text, max(0, match.start() - 40), match.start())
            )
            if whole and not _covered(*match.span(), excluded):
                edits.append(_Edit(*match.span(), self.mapping[match[0]], frozenset({match[0]})))
        return edits


def _replacement(text: str, node: ScalarNode, value: str) -> tuple[int, int, str]:
    """Return the span and the new source that give the scalar *node* the value *value*."""
    start, end = 3 + node.start_mark.index, 3 + node.end_mark.index
    if node.style not in ("|", ">"):
        return start, end, _scalar(value, node.style)
    # A block scalar keeps its header and its line breaks: only its content changes.
    source = text[start:end]
    at = source.find("\n") + 1
    content = source[at:].strip() if at else ""
    if not content:
        return start, end, _scalar(value, None) + source[len(source.rstrip()) :]
    first = start + source.index(content, at)
    return first, first + len(content), value


def _code_spans(body: str) -> list[tuple[int, int]]:
    """Return the spans of the fenced blocks and inline code of a Markdown body."""
    spans: list[tuple[int, int]] = []
    fence = ""
    opened = offset = 0
    for line in body.splitlines(keepends=True):
        match = _FENCE.match(line)
        if fence:
            if match and match[1].startswith(fence) and not line[match.end() :].strip():
                spans.append((opened, offset + len(line)))
                fence = ""
        elif match:
            fence, opened = match[1], offset
        else:
            spans.extend(
                (offset + code.start(), offset + code.end()) for code in _INLINE_CODE.finditer(line)
            )
        offset += len(line)
    if fence:
        spans.append((opened, offset))
    return spans


def _scope_edit(text: str, node: Node | None, scope: str, newline: str) -> _Edit:
    """Return the edit that gives the ``scope`` field its new value."""
    assert isinstance(node, MappingNode)
    for key, value in node.value:
        if getattr(key, "value", None) == "scope" and isinstance(value, ScalarNode):
            start, end, written = _replacement(text, value, scope)
            return _Edit(start, end, written if start < end else f" {written}", authored=False)
    # No scope field yet: add it before the closing line of the frontmatter.
    end = text.find("\n---", 3)
    if newline == "\r\n":
        end -= 1
    return _Edit(end, end, f"{newline}scope: {_scalar(scope, None)}", authored=False)


# --- files of the project -------------------------------------------------------------------------


def _project_files(project: Path) -> list[Path]:
    """List the files of the project folder: those git tracks or does not ignore, else all."""
    git = shutil.which("git")
    if git is not None:
        try:
            listed = subprocess.run(  # noqa: S603 - fixed arguments
                [git, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                cwd=project,
                capture_output=True,
                check=False,
            )
        except OSError:
            listed = None
        if listed is not None and listed.returncode == 0:
            names = listed.stdout.decode("utf-8", "surrogateescape").split("\0")
            return [project / name for name in sorted(set(names)) if name]
    files: list[Path] = []
    for folder, folders, names in os.walk(project):
        folders[:] = sorted(name for name in folders if name not in _SKIPPED_FOLDERS)
        files.extend(Path(folder) / name for name in sorted(names))
    return files


@dataclass
class _Text:
    """A file that the move reads: its text, the edits and the spans never listed."""

    text: str
    edits: list[_Edit]
    ignored: list[tuple[int, int]]
    path: Path


def _cited(
    plan: _Renaming,
    pattern: re.Pattern[str],
    known: dict[str, _Text],
    inputs: Iterable[Path],
    *,
    others: frozenset[str] = frozenset(),
    found: Iterable[tuple[str, int, str]] = (),
) -> list[tuple[str, int, str]]:
    """List every old ID of the project that the move or purge leaves in place.

    A text that is exactly one of *others*, the IDs of the requirements that stay as they
    are, is that requirement and is not listed. *found* holds places known already.
    """
    project, tiers = _real(plan.project), _real(tiers_path(plan.root))
    bundle = _real(plan.root)
    mappings = _real(plan.root / "mappings")
    log = _real(tiers_path(plan.root) / "log.md")
    left_out = {log, *(_real(path) for path in inputs), _real(plan.mapping_file)}
    config = _real(plan.root / "config.yml")
    cited: set[tuple[str, int, str]] = set(found)
    seen: set[str] = set()
    for file in _project_files(plan.project):
        real = _real(file)
        if real in seen or real in left_out or not file.is_file():
            continue
        seen.add(real)
        if not _within(real, project) or _within(real, mappings):
            continue
        entry = known.get(real)
        if entry is None:
            try:
                data = file.read_bytes()
            except OSError:
                continue
            if b"\x00" in data:
                continue
            entry = _Text(_decode(data), [], [], file)
        text = entry.text
        if not pattern.search(text):
            continue
        ignored = [*entry.ignored, *((edit.start, edit.end) for edit in entry.edits)]
        if _within(real, bundle):
            ignored.extend(match.span() for match in _INDEX_BLOCK.finditer(text))
        if real == config:
            ignored.extend(_retired_spans(text))
        if _within(real, tiers):
            try:
                span = _links_span(text)
            except ProjectionError:
                span = None
            if span is not None:
                ignored.append(span)
        starts = [0, *(match.end() for match in _LINE_BREAK.finditer(text))]
        shown = _shown(entry.path, plan.project)
        for match in pattern.finditer(text):
            if match[0] not in others and not _covered(*match.span(), ignored):
                cited.add((shown, bisect_right(starts, match.start()), match[0]))
    return sorted(cited, key=lambda item: (item[0], item[1], natural_key(item[2]), item[2]))


def _retired_spans(text: str) -> list[tuple[int, int]]:
    """Return the span of the ``retired_ids`` value of ``config.yml``."""
    try:
        node = YAML(typ="safe", pure=True).compose(text)
    except Exception:  # noqa: BLE001 - load_config already refused an unreadable file
        return []
    if not isinstance(node, MappingNode):
        return []
    return [
        (value.start_mark.index, value.end_mark.index)
        for key, value in node.value
        if getattr(key, "value", None) == "retired_ids"
    ]


# --- the plan -------------------------------------------------------------------------------------


def _allocate_moves(
    root: Path,
    config: dict[str, Any],
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
    requests: Sequence[tuple[str, str]],
) -> tuple[list[Move], list[str]]:
    """Return the moves that can be made, and the problems of the others."""
    moves: list[Move] = []
    problems: list[str] = []
    identifiers = [*requirements, *config["retired_ids"]]
    tiers = config_tiers(config)
    scopes = config.get("scopes")
    configured = [str(name) for name in scopes] if isinstance(scopes, dict) else []
    for identifier, scope in requests:
        found = _find_scope(config, scope)
        if identifier not in requirements:
            problems.append(f"unknown requirement: {identifier}")
        if found is None:
            names = ", ".join(configured) or "none"
            problems.append(f"unknown scope: {scope}; config.yml has: {names}")
        if identifier not in requirements or found is None:
            continue
        scope_name, scope_config = found
        file, data, _ = requirements[identifier]
        tier = str(data.get("type"))
        tier_config = tiers.get(tier)
        if not isinstance(tier_config, dict):
            problems.append(f"{identifier}: tier is not configured: {tier}")
            continue
        prefix, token = _id_stem(tier, tier_config, scope_name, scope_config)
        if re.fullmatch(rf"{re.escape(prefix)}-{re.escape(token)}-\d+", identifier):
            problems.append(f"{identifier} is already in scope {scope_name}.")
            continue
        old_scope = str(data.get("scope", ""))
        approved = data.get(lifecycle_field(config)) == "approved"
        lock, default_owner = owner_policy(config, tier, scope_name)
        if approved and not lock:
            problems.append(
                f"{identifier} is approved, and tier {tier} cannot be approved in scope "
                f"{scope_name} (approval_lock is false). Ask the owner to allow it in "
                "config.yml, or keep the requirement where it is."
            )
            continue
        new, target = _allocate(root, tier, tier_config, scope_name, scope_config, identifiers)
        if _id_pattern(config).fullmatch(new) is None:
            problems.append(
                f"{new} does not match markers.id_pattern: its markers would not be read."
            )
            continue
        if target.exists() or new in requirements:
            problems.append(f"requirement ID collision: {new}")
            continue
        identifiers.append(new)
        own = data.get("owner_email")
        old_owner = str(own) if own else owner_policy(config, tier, old_scope)[1]
        moves.append(
            Move(
                identifier,
                new,
                str(data.get("title", "")),
                old_scope,
                scope_name,
                file,
                target,
                approved,
                old_owner,
                str(own) if own else default_owner,
            )
        )
    return moves, problems


@dataclass
class _Scanned:
    """One file of the scanned folders: its text and what the move changes in it."""

    file: Path
    text: str
    edits: list[_Edit] = field(default_factory=list)
    # Each ID written in another letter case, and the moved ID it stands for.
    respelled: dict[str, str] = field(default_factory=dict)


def _not_scanned(warnings: Iterable[str | None]) -> list[str]:
    """Return, once each, the report lines of the folders outside the project."""
    return list(
        dict.fromkeys(
            f"Warning: {warning}" for warning in warnings if warning and warning.endswith(_OUTSIDE)
        )
    )


def _scan_markers(
    config: dict[str, Any],
    project: Path,
    mapping: dict[str, str],
    identifiers: Iterable[str],
) -> tuple[dict[str, _Scanned], list[str], list[str]]:
    """Read every scanned file once: its marker edits, and the new IDs already named.

    Returns the files, the problems and the warnings of the folders that are not scanned.
    With a case-insensitive ``markers.id_pattern``, a marker whose ID is a moved one in
    another letter case follows too, unless it is exactly one of *identifiers*.
    """
    pattern = _marker_pattern(config)
    new_ids = set(mapping.values())
    existing = set(identifiers)
    folded: dict[str, list[str]] = {}
    if _any_case(config):
        for old in mapping:
            folded.setdefault(old.casefold(), []).append(old)
    found: dict[str, _Scanned] = {}
    named: dict[str, set[str]] = {}
    warnings: list[str | None] = []
    for _, _, files, warning in _scanned_directories(config, project):
        warnings.append(warning)
        for file in files:
            real = _real(file)
            if real in found:
                continue
            entry = found[real] = _Scanned(file, _decode(file.read_bytes()))
            view, positions = _as_scanned(entry.text)
            for match in pattern.finditer(view):
                identifier = match["identifier"]
                if identifier in new_ids:
                    named.setdefault(identifier, set()).add(_shown(file, project))
                if identifier in mapping:
                    old, olds = identifier, frozenset[str]()
                else:
                    spelled = folded.get(identifier.casefold(), [])
                    if identifier in existing or len(spelled) != 1:
                        continue
                    old = entry.respelled[identifier] = spelled[0]
                    olds = frozenset({old})
                start, end = match.span("identifier")
                span = positions[start], positions[end - 1] + 1
                entry.edits.append(_Edit(*span, mapping[old], olds, authored=bool(olds)))
    problems = [
        f"{new} is already named by markers in {', '.join(sorted(named[new]))}: correct them first."
        for new in mapping.values()
        if new in named
    ]
    return found, problems, _not_scanned(warnings)


def _new_deviations(
    root: Path,
    project: Path,
    config: dict[str, Any],
    requirements: Mapping[str, tuple[Path, dict[str, Any], str]],
    moves: list[Move],
) -> list[str]:
    """Return the ``W008`` warnings that ``okfreq validate`` gives only after the move."""
    standards, flawed = _read_standards(root)
    followed = {*standards, *flawed}
    lifecycle_key = lifecycle_field(config)

    lines: list[str] = []
    for move in moves:
        _, data, text = requirements[move.old]
        before = _deviation_findings(move.old_file, move.old, data, text, lifecycle_key, followed)
        if any(finding.startswith("W008 ") for finding in before):
            continue  # nothing the move adds
        after = _deviation_findings(
            PurePosixPath(_shown(move.new_file, project)),
            move.new,
            {**data, "scope": move.new_scope},
            text,
            lifecycle_key,
            followed,
        )
        lines += [finding for finding in after if finding.startswith("W008 ")]
    return lines


def _log_entry(move: Move, also: list[str]) -> list[str]:
    """Return the lines of the change log entry of one move."""
    sentence = (
        f"- Moved {move.old} ({move.title}) from scope {move.old_scope} to {move.new_scope}; "
        f"it is now {move.new}{', approval kept' if move.approved else ''}."
    )
    if move.owner_change:
        sentence += (
            f" Its owner was {move.old_owner or 'no owner'} and is now "
            f"{move.new_owner or 'no owner'}."
        )
    if also:
        sentence += f" Also edited, approval kept: {', '.join(also)}."
    sentence += " The old number is never reused."
    # Wrapped at 98 columns; an ID or an address is never cut.
    lines: list[str] = []
    for word in sentence.split(" "):
        if lines and len(lines[-1]) + 1 + len(word) <= 98:
            lines[-1] += f" {word}"
        else:
            lines.append(f"  {word}" if lines else word)
    return lines


def _report(
    plan: MovePlan,
    naming: dict[str, bool],
    markers: dict[str, int],
    cited: list[tuple[str, int, str]],
    log_links: int,
    warnings: list[str],
    unchecked: list[tuple[str, int, str]],
) -> list[str]:
    lines: list[str] = []
    for move in plan.moves:
        kept = ", approval kept" if move.approved else ""
        lines.append(f"{move.old} -> {move.new} (scope {move.old_scope} -> {move.new_scope}{kept})")
        lines.append(f"  {_shown(move.old_file, plan.project)}")
        lines.append(f"  -> {_shown(move.new_file, plan.project)}")
        if move.owner_change:
            lines.append(
                f"  owner: {move.old_owner or 'no owner'} -> {move.new_owner or 'no owner'}"
            )
    lines.append(f"Requirements that name it: {len(naming)}")
    lines.extend(
        f"  {name}{' (approved, approval kept)' if naming[name] else ''}" for name in sorted(naming)
    )
    lines.append(f"Markers: {sum(markers.values())} in {_counted(len(markers), 'file')}")
    lines.extend(f"  {name}: {markers[name]}" for name in sorted(markers))
    lines.extend(warnings)
    lines.append(f"Cited elsewhere, not changed: {len(cited)}")
    lines.extend(f"  {name}:{line}: {identifier}" for name, line, identifier in cited)
    if unchecked:
        lines.append(f"Link definitions to check by hand: {len(unchecked)}")
        lines.extend(f"  {name}:{line}: {destination}" for name, line, destination in unchecked)
    if log_links:
        lines.append(
            f"tiers/log.md keeps {_counted(log_links, 'link')} to the old files; "
            "okfreq validate reports them as W2 warnings."
        )
    return lines


def _mapping_target(
    root: Path,
    mapping_file: str | os.PathLike[str] | None,
    prefix: str = "move",
) -> tuple[Path, str]:
    """Return the file the mapping goes to and the name the output gives it."""
    if mapping_file is not None:
        return Path(os.path.abspath(mapping_file)), os.fspath(mapping_file)
    today, number = _today(), 1
    while (path := root / "mappings" / f"{prefix}-{today}-{number}.yml").exists():
        number += 1
    return path, _shown(path, project_path(root))


def _mapping_bytes(path: Path, mapping: Mapping[str, str | None]) -> bytes:
    if path.name.lower().endswith(".json"):
        return (json.dumps(mapping, indent=2) + "\n").encode("utf-8")
    buffer = io.StringIO()
    make_yaml().dump(mapping, buffer)
    return buffer.getvalue().encode("utf-8")


def plan_move(
    root: Path,
    requests: Sequence[tuple[str, str]],
    *,
    source: str | None = None,
    mapping_file: str | os.PathLike[str] | None = None,
) -> MovePlan:
    """Build every change of a move, reading only.

    .. versionadded:: 0.22.0

    .. versionchanged:: 0.23.0
        An empty ``scopes:`` key is refused as an unknown scope instead of raising
        ``TypeError``.
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.
        The report says what the move does not see or rewrite: the folders outside the
        project, the reference definitions to check by hand and the ``W008`` warnings the
        move adds. With a case-insensitive ``markers.id_pattern``, markers in another letter
        case follow. More reference definitions have their path computed again.

    Args:
        root:
            The bundle root.
        requests:
            ``(requirement ID, target scope)`` pairs, in the order numbers are given.
        source:
            The bulk file the requests were read from. Its IDs are never listed as cited.
        mapping_file:
            Where to write the mapping instead of ``<root>/mappings/``.

    Returns:
        The plan, whose ``report`` is the preview.

    Raises:
        RequirementError:
            If any request is refused; the message holds every problem, one per line.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.okfreq.core import init_requirements
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     plan_move(root, [("SwRS-CORE-001", "default")])
        Traceback (most recent call last):
        ...
        okf_schema.okfreq.core.RequirementError: unknown requirement: SwRS-CORE-001
    """
    root = Path(os.path.abspath(root))
    config = load_config(root)
    if config.get("id_policy") != "scope-prefix-sequence":
        raise RequirementError(f"unsupported id_policy: {config.get('id_policy')}")
    if not requests:
        raise RequirementError(f"{source or 'the request'} names no requirement to move.")
    project, tiers = project_path(root), tiers_path(root)
    requirements = load_requirements(root)
    moves, problems = _allocate_moves(root, config, requirements, requests)
    mapping_path, mapping_label = _mapping_target(root, mapping_file)
    mapping_refusal = (
        [f"{mapping_label} already exists; choose another name."]
        if mapping_file is not None and os.path.lexists(mapping_path)
        else []
    )
    if not moves:
        raise RequirementError("\n".join([*problems, *mapping_refusal]))
    plan = MovePlan(root, project, moves, mapping_path, mapping_label)
    mapping = plan.mapping
    pattern = _id_regex(mapping)
    scanned, marker_problems, warnings = _scan_markers(config, project, mapping, requirements)
    problems += marker_problems + mapping_refusal
    context = _Requirements(
        root,
        project,
        tiers,
        mapping,
        pattern,
        _id_regex(mapping, escapes=True),
        {_key(move.old_file): (move.old, move.new_file) for move in moves},
        _tier_schemas(root),
    )
    by_id = {move.old: move for move in moves}
    known: dict[str, _Text] = {}
    markers: dict[str, int] = {}
    naming: dict[str, bool] = {}
    also: dict[str, list[str]] = {move.old: [] for move in moves}
    unchecked: list[tuple[str, int, str]] = []
    # The files to write or remove, to check that none of them leaves the project.
    written: list[Path] = []

    for identifier, (file, data, _) in requirements.items():
        move = by_id.get(identifier)
        new_file = move.new_file if move else file
        raw = file.read_bytes()
        text = _decode(raw)
        # Read with LF for a lone CR, as load_requirements did; the positions are the same.
        view = _universal(text)
        _, body = extract_frontmatter(view)
        body_start = len(view) - len(body)
        try:
            relative = _links_span(body)
        except ProjectionError as exc:
            problems.append(f"{file}: {exc}")
            continue
        links = None if relative is None else tuple(body_start + index for index in relative)
        edits, _, node = context.frontmatter_edits(view, data, file, new_file)
        by_hand: list[tuple[int, str]] = []
        edits += context.body_edits(
            view,
            body_start,
            None if links is None else (links[0], links[1]),
            file,
            new_file,
            by_hand,
        )
        if by_hand:
            starts = [0, *(match.end() for match in _LINE_BREAK.finditer(text))]
            name = _shown(new_file, project)
            unchecked += [(name, bisect_right(starts, at), value) for at, value in by_hand]
        if move:
            edits.append(_scope_edit(view, node, move.new_scope, _newline(text)))
        stale = links is not None and pattern.search(view, links[0], links[1]) is not None
        real = _real(file)
        entry = scanned.get(real)
        if entry is not None and entry.edits:
            markers[_shown(entry.file, project)] = len(entry.edits)
            # The passes above find an ID as it is written; these are written otherwise.
            edits += [edit for edit in entry.edits if edit.olds]
            plan.respell(entry)
        known[real] = _Text(text, edits, [], new_file)
        if not (move or edits or stale):
            continue
        result = _encode(_apply(text, edits))
        plan.projected.append(new_file)
        written.append(file)
        if move:
            written.append(new_file)
            plan.created[new_file] = (_Change("new", result), file)
            plan.removed.append(file)
            continue
        plan.changes[Path(os.path.realpath(file))] = _Change("requirement", result)
        cited = frozenset().union(*(edit.olds for edit in edits if edit.authored), frozenset())
        approved = data.get(lifecycle_field(config)) == "approved"
        naming[_shown(file, project)] = approved and bool(cited)
        if approved:
            for old in cited:
                also[old].append(identifier)

    config_file = root / "config.yml"
    log_file = tiers / "log.md"
    # One planned content per file: these are never rewritten as sources.
    owned = {_real(config_file), _real(log_file), *known}
    mappings = _real(root / "mappings")
    for real, entry in scanned.items():
        if not entry.edits or real in owned or _within(real, mappings):
            continue
        file, text, edits = entry.file, entry.text, entry.edits
        markers[_shown(file, project)] = len(edits)
        plan.respell(entry)
        known[real] = _Text(text, edits, [], file)
        plan.changes[Path(os.path.realpath(file))] = _Change("source", _encode(_apply(text, edits)))
        written.append(file)

    settings = _config_with_retired(root, list(mapping))
    if settings is not None:
        # Read with universal newlines, written with those of the file.
        settings = settings.replace("\n", _newline(_decode(config_file.read_bytes())))
        plan.changes[Path(os.path.realpath(config_file))] = _Change(
            "settings", settings.encode("utf-8")
        )
        written.append(config_file)

    log_text = _decode(log_file.read_bytes()) if log_file.is_file() else None
    log_links = 0
    if log_text is not None:
        for _, match, group, _ in _destinations(_universal(log_text)):
            found = context.path_value(match[group], "link", log_file, log_file)
            log_links += found is not None and found[1] is not None
    today = _today()
    new_log = log_text
    for move in moves:
        also_edited = sorted(also[move.old], key=natural_key)
        new_log = _with_log_entry(new_log, today, _log_entry(move, also_edited))
    assert new_log is not None
    log_change = _Change("log", _encode(new_log))
    if log_text is None:
        plan.created[log_file] = (log_change, None)
    else:
        plan.changes[Path(os.path.realpath(log_file))] = log_change
    written.append(log_file)
    plan.created[mapping_path] = (_Change("mapping", _mapping_bytes(mapping_path, mapping)), None)
    if mapping_file is None:
        written.append(mapping_path)

    inside = _real(project)
    problems += [
        f"{name} leaves the project; it is not changed."
        for name in sorted(
            {_shown(path, project) for path in written if not _within(_real(path), inside)}
        )
    ]
    if problems:
        raise RequirementError("\n".join(problems))
    inputs = [] if source is None else [Path(source)]
    any_case = _any_case(config)
    cited_elsewhere = _cited(
        plan,
        _id_regex(mapping, escapes=True, any_case=any_case),
        known,
        inputs,
        others=frozenset(requirements).difference(mapping),
    )
    warnings += _new_deviations(root, project, config, requirements, moves)
    plan.report = _report(
        plan, naming, markers, cited_elsewhere, log_links, warnings, sorted(unchecked)
    )
    return plan


# --- writing --------------------------------------------------------------------------------------


def _write(step: str, path: Path, data: bytes) -> None:
    """Write an existing file in place, so that its mode and the links to it stay.

    *step* names what is written: ``settings``, ``requirement``, ``source``, ``log`` or
    ``projection``.
    """
    path.write_bytes(data)


def _create(step: str, path: Path, data: bytes, created: list[Path]) -> None:
    """Create a file that does not exist: a ``new`` requirement, the ``log`` or the ``mapping``."""
    with open(path, "xb") as stream:
        created.append(path)
        stream.write(data)


def _remove(path: Path) -> None:
    """Remove the file of a moved requirement."""
    path.unlink()


def _make_writable(path: Path) -> None:
    """Clear the read-only attribute: Windows neither writes nor deletes a file that has it."""
    path.chmod(stat.S_IMODE(path.stat().st_mode) | stat.S_IWRITE)


def _delete(path: Path) -> None:
    """Delete a file the move created, even a read-only one."""
    try:
        path.unlink(missing_ok=True)
    except PermissionError:
        _make_writable(path)
        path.unlink()


def _put_back(path: Path, copy: Path) -> None:
    """Give *path* the content of its *copy* again, and its mode if it had to be unlocked."""
    if copy.is_symlink():
        if not path.is_symlink():
            shutil.copy2(copy, path, follow_symlinks=False)
    elif not os.path.lexists(path):
        shutil.copy2(copy, path)
    elif path.read_bytes() != copy.read_bytes():
        try:
            path.write_bytes(copy.read_bytes())
        except PermissionError:
            _make_writable(path)
            try:
                path.write_bytes(copy.read_bytes())
            finally:
                shutil.copymode(copy, path)


def _discard(backup: Path) -> None:
    """Remove the folder of copies. The copy of a read-only file is read-only too."""

    def unlock(function: Callable[[str], object], path: str, _: BaseException) -> None:
        # Never through a link: that would change the mode of its target.
        if not os.path.islink(path):
            with contextlib.suppress(OSError):
                _make_writable(Path(path))
                function(path)

    shutil.rmtree(backup, onexc=unlock)


def _discard_copies(backup: Path) -> None:
    """Remove the folder of copies; one that cannot be opened is unlocked first.

    It is removed once the project is whole, so what still cannot be removed changes
    neither the result nor the exit code: one warning on standard error names the folder.
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-022
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-025
    try:
        _discard(backup)
    except Exception:  # noqa: BLE001 - a folder that cannot be opened raises more than OSError
        with contextlib.suppress(Exception):
            backup.chmod(stat.S_IRWXU)
            _discard(backup)
    # ``_discard`` also ends without raising when a file stays.
    if os.path.lexists(backup):
        click.echo(f"Warning: the folder of copies could not be removed: {backup}", err=True)


def _restore(
    project: Path,
    copies: dict[Path, Path],
    created: list[Path],
    folders: list[Path],
) -> list[str]:
    """Put the project back and return what could not be, one line per file."""
    left: list[str] = []
    main = threading.current_thread() is threading.main_thread()
    # A second Ctrl-C must not stop the restoring half way.
    handler = signal.signal(signal.SIGINT, signal.SIG_IGN) if main else None
    try:
        for path in reversed(created):
            try:
                _delete(path)
            except OSError:
                left.append(f"Delete {_shown(path, project)}")
        for path, copy in copies.items():
            try:
                _put_back(path, copy)
            except OSError:
                left.append(f"Restore {_shown(path, project)} from {copy}")
        for folder in reversed(folders):
            with contextlib.suppress(OSError):
                folder.rmdir()
    finally:
        if main:
            signal.signal(signal.SIGINT, handler if handler is not None else signal.SIG_DFL)
    return left


def _make_folders(folder: Path, made: list[Path]) -> None:
    missing = []
    while not folder.exists():
        missing.append(folder)
        folder = folder.parent
    for item in reversed(missing):
        item.mkdir()
        made.append(item)


def _project_requirements(plan: MovePlan) -> None:
    """Project again the Links sections and generated fields of the touched requirements."""
    projector = requirement_projector(plan.root)
    for path in plan.projected:
        text = path.read_bytes().decode("utf-8")
        newline = _newline(text)
        plain = text.replace("\r\n", "\n").replace("\r", "\n")
        projected = projector.project(path, plain)
        if projected == plain:
            continue
        _write("projection", path, projected.replace("\n", newline).encode("utf-8"))


def _check(plan: _Renaming, before: dict[str, Any]) -> str:
    """Compare the markers with those of before; return the summary of the comparison."""
    # One entry for each requirement of the bundle.
    after = marker_scan(plan.root)["marker_counts"]
    comparison = compare_traces(before, after, plan.mapping)
    lines = list(comparison.differences)
    if lines:
        lines.append(comparison.summary)
    lines += [
        f"{old} is still a requirement of the bundle." for old in plan.mapping if old in after
    ]
    if lines:
        raise _CheckFailedError("\n".join(lines))
    return comparison.summary


def _all_or_nothing(
    project: Path,
    existing: Sequence[Path],
    write: Callable[[list[Path], list[Path]], str],
    *,
    prefix: str,
    failure: type[RequirementError],
) -> str:
    """Run *write* and put the project back when it does not end.

    Copies of the *existing* files go to a *prefix* folder of the system's temporary folder
    first. *write* appends to its two lists the files and the folders it creates. The folder
    of copies is removed once the project is whole, else *failure* names the copies.
    """
    backup = Path(tempfile.mkdtemp(prefix=prefix))
    copies: dict[Path, Path] = {}
    created: list[Path] = []
    folders: list[Path] = []
    try:
        for number, path in enumerate(existing):
            copy = backup / f"{number}-{path.name}"
            shutil.copy2(path, copy, follow_symlinks=False)
            copies[path] = copy
        result = write(created, folders)
    except BaseException as exc:
        left = _restore(project, copies, created, folders)
        if isinstance(exc, KeyboardInterrupt):
            reason = "Interrupted."
        else:
            reason = str(exc) or type(exc).__name__
        if left:
            raise failure("\n".join([reason, *left])) from exc
        _discard_copies(backup)
        raise failure(f"{reason}\nNothing was changed.") from exc
    _discard_copies(backup)
    return result


def apply_move(plan: MovePlan) -> list[str]:
    """Write a plan, check that no trace evidence was lost, and undo everything on failure.

    .. versionadded:: 0.22.0

    Copies of the files to change go to an ``okfreq-move-*`` folder of the system's
    temporary folder first. The folder is removed once the project is whole.

    .. versionchanged:: 0.23.0
        A folder of copies that cannot be removed adds one warning on standard error and
        changes neither the result nor the failure.

    Args:
        plan:
            The plan of :func:`plan_move`.

    Returns:
        The closing lines of the result: the trace check, the mapping file and what to run.

    Raises:
        MoveFailedError:
            If a write or the check fails, or the move is interrupted. Every file has its
            former content again, unless the message lists it with its copy.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.okfreq.core import create_requirement, init_requirements
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     _ = create_requirement(
        ...         root, "StRS", "Export", "The tool SHALL export.", project="demo",
        ...         scope="default", origin="native",
        ...     )
        ...     config = root / "config.yml"
        ...     _ = config.write_text(config.read_text().replace(
        ...         "scopes:\\n", "scopes:\\n  export: {}\\n"))
        ...     apply_move(plan_move(root, [("StRS-default-001", "export")]))[1]
        'Mapping: requirements/mappings/move-...-1.yml'
    """
    before = marker_scan(plan.root, _respelled=plan.respelled)["marker_counts"]

    def write(created: list[Path], folders: list[Path]) -> str:
        def changes(step: str) -> None:
            for path, change in plan.changes.items():
                if change.step == step:
                    _write(step, path, change.data)

        def creations(step: str) -> None:
            for path, (change, model) in plan.created.items():
                if change.step == step:
                    _make_folders(path.parent, folders)
                    _create(step, path, change.data, created)
                    if model is not None:
                        shutil.copymode(model, path)

        # First the retired IDs, so that no number becomes free.
        changes("settings")
        creations("new")
        changes("requirement")
        changes("source")
        for path in plan.removed:
            _remove(path)
        changes("log")
        creations("log")
        creations("mapping")
        # Last, because the projection reads the titles of the targets from the disk.
        _project_requirements(plan)
        return _check(plan, before)

    summary = _all_or_nothing(
        plan.project,
        [*plan.changes, *plan.removed],
        write,
        prefix="okfreq-move-",
        failure=MoveFailedError,
    )
    return [
        f"Moved {_counted(len(plan.moves), 'requirement')}. Trace check: {summary}",
        f"Mapping: {plan.mapping_label}",
        "Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.",
    ]
