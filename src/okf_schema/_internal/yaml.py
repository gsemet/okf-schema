"""Parse and serialize YAML frontmatter while preserving its presentation.

The helpers configure :mod:`ruamel.yaml` for round trips, split frontmatter
from Markdown bodies, and normalize date values for JSON Schema validation.
YAML means YAML Ain't Markup Language; OKF means Open Knowledge Format.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError


def newline_of(path: Path) -> str:
    """Return the line break a file already uses: ``"\\r\\n"`` when it holds one, else ``"\\n"``.

    .. versionadded:: 0.20.0

    Args:
        path:
            File to inspect; a missing or unreadable file uses ``"\\n"``.

    Examples:
        >>> newline_of(Path("no-such-file.md"))
        '\\n'
    """
    try:
        return "\r\n" if b"\r\n" in path.read_bytes() else "\n"
    except OSError:
        return "\n"


def write_text_keeping_newlines(path: Path, text: str) -> None:
    """Write *text* (read with ``\\n`` line breaks) to *path*, as bytes.

    .. versionadded:: 0.20.0

    A text-mode write turns ``\\n`` into ``\\r\\n`` on Windows, so a file would
    change on every line. The bytes are written as they are: ``\\n``, or ``\\r\\n``
    when the file already uses it, so a file keeps its line breaks on every system.

    Args:
        path:
            File to write.
        text:
            Text whose line breaks are ``\\n``.
    """
    data = text.replace("\r\n", "\n")
    if newline_of(path) == "\r\n":
        data = data.replace("\n", "\r\n")
    path.write_bytes(data.encode("utf-8"))


def make_yaml() -> YAML:
    """Return a configured ruamel.yaml instance for round-trip parsing.

    Configures ``preserve_quotes=True`` and ``default_flow_style=False``
    so that formatting and comments are retained during load/dump cycles.

    Returns:
        Configured round-trip YAML parser and emitter.
    """
    y = YAML()
    y.preserve_quotes = True
    y.default_flow_style = False
    return y


def _normalize_yaml_value(value: object) -> object:
    """Recursively convert YAML-native types to JSON-compatible primitives.

    ruamel.yaml parses ISO 8601 dates as ``datetime.date`` and
    ``datetime.datetime`` objects.  JSON Schema validators expect
    ``type: string`` fields to be actual strings, so we transparently
    convert them to ISO 8601 strings here.
    """
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _normalize_yaml_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalize_yaml_value(item) for item in value]
    return value


def extract_frontmatter(text: str) -> tuple[str | None, str]:
    """Extract YAML frontmatter from markdown text.

    Frontmatter is delimited by ``---`` at the start of the file and a
    closing ``---`` on its own line. Returns ``(frontmatter_yaml, body)``
    or ``(None, text)`` when no valid frontmatter block is found.

    Args:
        text:
            Complete Markdown document.

    Returns:
        YAML source and Markdown body, or ``None`` and the original text when
        no frontmatter block is present.

    Examples:
        >>> extract_frontmatter("---\\ntitle: Example\\n---\\nBody")
        ('\\ntitle: Example', 'Body')
    """
    if not text.startswith("---"):
        return None, text

    end_marker = "\n---"
    end_idx = text.find(end_marker, 3)
    if end_idx == -1:
        return None, text

    fm_text = text[3:end_idx]
    body = text[end_idx + len(end_marker) :]
    if body.startswith("\n"):
        body = body[1:]
    return fm_text, body


def parse_yaml(yaml_text: str) -> dict[str, Any] | None:
    """Parse YAML text into a plain dict.

    Uses :func:`make_yaml` for consistent configuration. Returns ``None``
    when the text is not valid YAML or does not parse to a mapping.

    .. versionchanged:: 0.23.0
        A value the parser refuses, such as the date ``2026-13-45``, gives
        ``None`` instead of a ``ValueError``.

    Date and datetime values are automatically converted to ISO 8601
    strings so that JSON Schema ``type: string`` validation works
    transparently for unquoted YAML dates.

    Args:
        yaml_text:
            YAML mapping source.

    Returns:
        Parsed plain mapping, or ``None`` for invalid YAML and non-mappings.

    Examples:
        >>> parse_yaml("title: Example")
        {'title': 'Example'}
    """
    y = make_yaml()
    try:
        data = y.load(yaml_text)
    except (YAMLError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    # ruamel.yaml returns CommentedMap — convert to plain dict
    # and normalize native datetime types to strings
    return cast(dict[str, Any], _normalize_yaml_value(dict(data)))


def load_frontmatter(yaml_text: str) -> dict[str, Any] | None:
    """Parse frontmatter text, reading an empty block as an empty mapping.

    .. versionadded:: 0.20.0

    .. versionchanged:: 0.23.0
        A value the parser refuses, such as the date ``2026-13-45``, gives
        ``None`` instead of a ``ValueError``.

    Unlike :func:`parse_yaml`, a block with no content (blank or only comments)
    is an empty mapping, not a failure: such a file has frontmatter but no
    ``type``.

    Args:
        yaml_text:
            Frontmatter source without its ``---`` delimiters.

    Returns:
        The plain mapping, ``{}`` for a block with no content, or ``None`` when
        the YAML is invalid, holds a value that cannot be read, or is not a
        mapping.

    Examples:
        >>> load_frontmatter("# only a comment")
        {}
        >>> load_frontmatter("- a list") is None
        True
    """
    y = make_yaml()
    try:
        data = y.load(yaml_text)
    except (YAMLError, ValueError):
        return None
    if data is None:
        return {}
    if not isinstance(data, dict):
        return None
    return cast(dict[str, Any], _normalize_yaml_value(dict(data)))


# @implements_req SwRS-OKFSCHEMA-CORE-003
def dump_yaml(data: dict[str, Any]) -> str:
    """Serialize a dict to a YAML string.

    Uses :func:`make_yaml` so that quotes and comments are preserved
    when round-tripping through :func:`parse_yaml`.

    Args:
        data:
            Mapping to serialize.

    Returns:
        YAML source with line-ending whitespace removed from each line.

    Examples:
        >>> dump_yaml({"title": "Example"})
        'title: Example\\n'
    """
    from io import StringIO

    y = make_yaml()
    buf = StringIO()
    y.dump(data, buf)
    return "\n".join(line.rstrip() for line in buf.getvalue().split("\n"))


def _shape(value: object) -> object:
    """Return a comparable form of *value*: its content and its list and map styles.

    Two loads of the same text have equal shapes; a changed value, or a list that
    goes from block to inline form, does not.
    """
    flow = None
    fa = getattr(value, "fa", None)
    if fa is not None and hasattr(fa, "flow_style"):
        flow = fa.flow_style()
    if isinstance(value, dict):
        return ("map", flow, tuple((str(k), _shape(v)) for k, v in value.items()))
    if isinstance(value, list):
        return ("seq", flow, tuple(_shape(item) for item in value))
    return (type(value).__name__, value)


def _is_key_line(line: str) -> bool:
    """Return whether *line* starts a top-level key of a block mapping."""
    return bool(line) and not line[0].isspace() and line[0] not in "#-" and ":" in line


def _key_of(line: str) -> str:
    """Return the key named by the top-level key *line*."""
    head = line.split(":", 1)[0].strip()
    if len(head) >= 2 and head[0] == head[-1] and head[0] in "'\"":
        return head[1:-1]
    return head


def _split_blocks(fm_text: str) -> tuple[list[tuple[str | None, list[str]]], list[str]]:
    """Split frontmatter text into top-level key blocks.

    A block holds its key line, the lines that continue it, and the comment and
    blank lines that stand before the key. Lines after the last key are the tail.

    Returns:
        The ``(key, lines)`` blocks, then the tail lines.
    """
    blocks: list[tuple[str | None, list[str]]] = []
    pending: list[str] = []
    for line in fm_text.split("\n"):
        if _is_key_line(line):
            blocks.append((_key_of(line), [*pending, line]))
            pending = []
        elif not line.strip() or line.lstrip().startswith("#") and not line[0].isspace():
            pending.append(line)
        elif blocks:
            blocks[-1][1].extend([*pending, line])
            pending = []
        else:
            pending.append(line)
    return blocks, pending


def rewrite_frontmatter(
    text: str,
    fm_text: str,
    before: Any,
    after: Any,
    yaml: YAML,
    *,
    force: tuple[str, ...] = (),
) -> str:
    """Return *text* with only the lines of the changed top-level keys written again.

    .. versionadded:: 0.20.0

    Every other frontmatter line, and the whole body, keeps its exact bytes: quotes,
    spacing, line breaks of long texts, number and date forms, comments and key
    order. A key counts as changed when its value, or the style of a list inside it,
    differs between *before* and *after*, or when it is new, removed or in *force*.
    The unit is the key: when one entry of ``sources`` changes, the whole ``sources``
    block is written again.

    Args:
        text:
            The full file, frontmatter included.
        fm_text:
            The frontmatter as :func:`extract_frontmatter` returned it.
        before:
            The mapping as loaded from *fm_text*, left untouched.
        after:
            A second load of *fm_text* that the caller changed.
        yaml:
            The round-trip emitter, from :func:`make_yaml`.
        force:
            Keys to write again even when their value is the same, as when only a
            comment changes.

    Returns:
        *text* itself when no key changed.

    Examples:
        >>> y = make_yaml()
        >>> text = "---\\ntitle:   'Kept'\\ntags:\\n- a\\n---\\nBody\\n"
        >>> fm, _ = extract_frontmatter(text)
        >>> before, after = y.load(fm), y.load(fm)
        >>> after["tags"].fa.set_flow_style()
        >>> rewrite_frontmatter(text, fm, before, after, y)
        "---\\ntitle:   'Kept'\\ntags: [a]\\n---\\nBody\\n"
    """
    from io import StringIO

    old_keys = [str(key) for key in before]
    new_keys = [str(key) for key in after]
    changed = {
        key
        for key in {*old_keys, *new_keys}
        if key in force
        or key not in old_keys
        or key not in new_keys
        or _shape(before[key]) != _shape(after[key])
    }
    if not changed and old_keys == new_keys:
        return text

    buf = StringIO()
    yaml.dump(after, buf)
    new_blocks, _ = _split_blocks(buf.getvalue().rstrip("\n"))
    lead = "\n" if fm_text.startswith("\n") else ""
    old_blocks, old_tail = _split_blocks(fm_text[len(lead) :])
    old_by_key = dict(old_blocks)
    lines: list[str] = []
    for key, new_lines in new_blocks:
        lines.extend(new_lines if key in changed or key not in old_by_key else old_by_key[key])
    lines.extend(old_tail)
    return text[:3] + lead + "\n".join(lines) + text[3 + len(fm_text) :]
