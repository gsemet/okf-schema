"""Read the files of a bundle, and say why one cannot be read.

A file cannot be read when it is not UTF-8, or when a value of its frontmatter
is one the YAML parser refuses, such as the date ``2026-13-45``. The text of
every ``E1`` finding is written here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml.error import YAMLError

from okf_schema._internal.models import Finding
from okf_schema._internal.yaml import extract_frontmatter, make_yaml

_LINE_END = re.compile(rb"\r\n|\r|\n")


@dataclass(frozen=True)
class Undecodable:
    """Where a file stops being UTF-8.

    .. versionadded:: 0.23.0

    Attributes:
        line:
            Line of the first byte that cannot be decoded, from 1.
        byte:
            That byte.

    Examples:
        >>> Undecodable(line=3, byte=0xE9).cause
        'not valid UTF-8 (line 3, byte 0xe9)'
    """

    line: int
    byte: int

    @property
    def cause(self) -> str:
        """Return the words that say what is wrong, with the line and the byte."""
        return f"not valid UTF-8 (line {self.line}, byte 0x{self.byte:02x})"


# @implements_req SwRS-OKFSCHEMA-CORE-001
def decode_file(path: Path) -> str | Undecodable:
    r"""Return the text of *path*, or where it stops being UTF-8.

    .. versionadded:: 0.23.0

    Line ends are read as :meth:`pathlib.Path.read_text` reads them: ``\r\n``
    and ``\r`` give ``\n``. A byte order mark is kept.

    Args:
        path:
            File to read.

    Returns:
        The text, or the line and byte that cannot be decoded.

    Raises:
        OSError:
            When the file cannot be opened.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     note = Path(directory) / "note.md"
        ...     _ = note.write_bytes(b"one\r\ncaf\xe9\r\n")
        ...     decode_file(note)
        Undecodable(line=2, byte=233)
    """
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return Undecodable(len(_LINE_END.findall(data, 0, exc.start)) + 1, data[exc.start])
    return text.replace("\r\n", "\n").replace("\r", "\n")


def value_problem(fm_text: str) -> str | None:
    r"""Return what the parser says of a value of *fm_text* that it cannot read.

    .. versionadded:: 0.23.0

    Args:
        fm_text:
            Frontmatter source without its ``---`` delimiters.

    Returns:
        The problem of the parser, or ``None`` when every value reads or the
        YAML is invalid for another reason.

    Examples:
        >>> value_problem("\ndate: 2026-13-45\n")
        'month must be in 1..12'
        >>> value_problem('\ndate: "2026-13-45"\n') is None
        True
    """
    try:
        make_yaml().load(fm_text)
    except ValueError as exc:
        return " ".join(str(exc).split()).rstrip(".")
    except YAMLError:
        return None
    return None


def not_utf8_error(path: Path, failure: Undecodable) -> Finding:
    """Return the ``E1`` finding of *path*, which is not UTF-8.

    .. versionadded:: 0.23.0

    Args:
        path:
            File that cannot be decoded.
        failure:
            Where it stops being UTF-8.

    Returns:
        The finding.

    Examples:
        >>> not_utf8_error(Path("a.md"), Undecodable(2, 0xE9)).message
        "File 'a.md' is not valid UTF-8 (line 2, byte 0xe9), so nothing in it was read. \
Fix: save the file as UTF-8."
    """
    return Finding(
        "E1",
        f"File '{path}' is {failure.cause}, so nothing in it was read. "
        "Fix: save the file as UTF-8.",
        path,
    )


def frontmatter_error(path: Path, fm_text: str) -> Finding:
    r"""Return the ``E1`` finding of *path*, whose frontmatter *fm_text* does not parse.

    .. versionadded:: 0.23.0

    Args:
        path:
            Markdown file.
        fm_text:
            Its frontmatter source, which does not read as a mapping.

    Returns:
        The finding: it names the problem of a value that cannot be read, and
        says the frontmatter is unparseable in every other case.

    Examples:
        >>> frontmatter_error(Path("a.md"), "\n- a list\n").message
        "File 'a.md' has unparseable YAML frontmatter"
    """
    problem = value_problem(fm_text)
    if problem is None:
        return Finding("E1", f"File '{path}' has unparseable YAML frontmatter", path)
    return Finding(
        "E1",
        f"File '{path}' has frontmatter that cannot be read: {problem}. Fix: correct the value.",
        path,
    )


def unreadable_file(path: Path, *, values: bool = True) -> Finding | None:
    r"""Return the ``E1`` finding of *path* when it cannot be read.

    .. versionadded:: 0.23.0

    Frontmatter that is invalid YAML is not reported here: this is what the
    commands that do not validate add to their output.

    Args:
        path:
            File to read.
        values:
            Also report a frontmatter value that cannot be read; off for the
            reserved files, whose frontmatter is not a concept's.

    Returns:
        The finding, or ``None``, also when the file cannot be opened.

    Examples:
        >>> unreadable_file(Path("no-such-file.md")) is None
        True
    """
    try:
        text = decode_file(path)
    except OSError:
        return None
    if isinstance(text, Undecodable):
        return not_utf8_error(path, text)
    fm_text, _body = extract_frontmatter(text)
    if not values or fm_text is None or value_problem(fm_text) is None:
        return None
    return frontmatter_error(path, fm_text)
