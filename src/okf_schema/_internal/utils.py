"""Discover concepts and resolve links within Open Knowledge Format bundles.

The module provides Markdown traversal, frontmatter metadata extraction, and
link-graph construction for the package's validation and reporting layers.
"""

from __future__ import annotations

import contextlib
import os
import re
import sys
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from okf_schema._internal.models import ConceptInfo, Finding
from okf_schema._internal.reading import Undecodable, decode_file, unreadable_file
from okf_schema._internal.yaml import extract_frontmatter, load_frontmatter, parse_yaml
from okf_schema.projection import strip_links_section

RESERVED_FILES = {"index.md", "log.md"}
ISO8601_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MARKDOWN_LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)]+)\)")
_SURROGATE_RE = re.compile("[\ud800-\udfff]")


BOUNDARY_REFUSAL = "Concept path is outside the bundle"
"""Start of the message of :class:`BundleBoundaryError`, before ``: PATH``."""


def use_utf8_output() -> None:
    r"""Make standard output and standard error write UTF-8.

    A redirected Windows output defaults to cp1252, which cannot write an arrow or
    a CJK title. A character that UTF-8 cannot write either, the lone surrogate of
    a file name that is not valid Unicode, is written as an escape (``\udc80``)
    instead of raising :class:`UnicodeEncodeError`. A stream that cannot be
    reconfigured is left as it is.

    .. versionadded:: 0.23.1

    Examples:
        >>> use_utf8_output()
    """
    streams: tuple[Any, ...] = (sys.stdout, sys.stderr)
    for stream in streams:
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def link_target(name: str) -> str:
    r"""Return *name* as a link target that UTF-8 can write.

    Only the lone surrogates of a file name that is not valid Unicode change:
    they are percent-encoded as the file system holds them, so that
    :func:`is_broken_link` finds the file. Any other name is returned as it is.

    .. versionadded:: 0.23.2

    Args:
        name:
            File name, or path with ``/`` separators.

    Examples:
        >>> link_target("a b.md")
        'a b.md'
    """
    errors = sys.getfilesystemencodeerrors()
    return _SURROGATE_RE.sub(lambda match: quote(match.group(), errors=errors), name)


def _decode_path(path: str) -> str:
    """Percent-decode *path* as the file system decodes a name, see :func:`link_target`."""
    try:
        return unquote(path, errors=sys.getfilesystemencodeerrors())
    except UnicodeDecodeError:
        return unquote(path)


def writable_text(text: str) -> str:
    r"""Return *text* with its lone surrogates as escapes, as the commands print them.

    .. versionadded:: 0.23.2

    Args:
        text:
            Text that may hold a file name that is not valid Unicode.

    Examples:
        >>> writable_text("caf\u00e9 " + chr(0xDC80)) == "caf\u00e9 \\udc80"
        True
    """
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


class BundleBoundaryError(FileNotFoundError):
    """A bundle holds a file or directory whose real path is outside the bundle.

    .. versionadded:: 0.20.0

    The message is ``Concept path is outside the bundle: PATH (bundle: BUNDLE)``,
    where ``PATH`` is the link as seen from the bundle root. Commands print it
    after ``Error:`` and exit with code 2.

    Attributes:
        link:
            The first offending link, relative to the bundle root, with ``/``
            separators.
        bundle:
            The bundle that holds it.
    """

    def __init__(self, link: str, bundle: Path) -> None:
        self.link = link
        self.bundle = bundle
        super().__init__(
            f"{BOUNDARY_REFUSAL}: {link} (bundle: {bundle}). "
            "Copy the content into the bundle, or remove the link."
        )


def _real(path: str | Path) -> str:
    """Return the real path of *path*, normalized for comparison on any host."""
    return os.path.normcase(os.path.realpath(path))


def _is_inside(real_path: str, real_root: str) -> bool:
    """Return whether the normalized real *real_path* is *real_root* or below it."""
    if real_path == real_root:
        return True
    return real_path.startswith(real_root.rstrip(os.sep) + os.sep)


def _walk_bundle(bundle: Path) -> tuple[list[Path], list[Path]]:
    """Walk *bundle* once and return its Markdown files and its outside links.

    Any file or directory below the root whose name starts with ``.`` is left
    out first, with everything below it. An entry whose real path is outside
    the bundle is an outside link: it is recorded and never opened or entered.
    A link whose target is inside the bundle is kept when it is a file and is
    not entered when it is a directory (its target is walked where it lives).

    Args:
        bundle:
            Bundle root, as the caller wrote it.

    Returns:
        The Markdown files and the outside links, as paths below *bundle*.
    """
    files: list[Path] = []
    outside: list[Path] = []
    real_root = _real(bundle)
    stack: list[tuple[Path, str]] = [(bundle, real_root)]
    while stack:
        directory, real_directory = stack.pop()
        try:
            with os.scandir(directory) as scanned:
                entries = sorted(scanned, key=lambda entry: entry.name)
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith("."):
                continue
            expected = os.path.join(real_directory, os.path.normcase(entry.name))
            actual = _real(entry.path)
            linked = actual != expected
            if linked and not _is_inside(actual, real_root):
                outside.append(Path(entry.path))
                continue
            if entry.is_dir():
                if not linked:
                    stack.append((Path(entry.path), actual))
            elif entry.name.endswith(".md") and entry.is_file():
                files.append(Path(entry.path))
    return sorted(files), sorted(outside)


# @implements_req SwRS-OKFSCHEMA-CORE-010
def ensure_self_contained(bundle: Path) -> None:
    """Refuse a *bundle* that holds a link to something outside of it.

    .. versionadded:: 0.20.0

    Looks at every file and directory below the root, ``_schema/`` included,
    after leaving out the names that start with ``.``. The check uses real
    paths only: it never opens a target. The bundle root itself may be reached
    through a link.

    Args:
        bundle:
            Bundle root directory.

    Raises:
        BundleBoundaryError:
            When a file or directory below the root has a real path outside the
            bundle. A :class:`FileNotFoundError` subclass.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     ensure_self_contained(Path(directory))
    """
    _files, outside = _walk_bundle(bundle)
    if outside:
        link = outside[0].relative_to(bundle).as_posix()
        raise BundleBoundaryError(link, bundle)


def collect_markdown_files(bundle: Path) -> Iterable[Path]:
    """Yield every ``.md`` file under *bundle*, sorted alphabetically.

    .. versionchanged:: 0.20.0
        Files and directories below the root whose name starts with ``.`` are
        left out, and a bundle that holds a link to the outside is refused.

    Args:
        bundle:
            Directory to search recursively.

    Yields:
        Paths to regular Markdown files, concepts and reserved files alike.

    Raises:
        BundleBoundaryError:
            When a file or directory below the root has a real path outside the
            bundle (see :func:`ensure_self_contained`).
    """
    files, outside = _walk_bundle(bundle)
    if outside:
        raise BundleBoundaryError(outside[0].relative_to(bundle).as_posix(), bundle)
    yield from files


def is_concept_file(path: Path) -> bool:
    """Return whether the Markdown file *path* is a concept.

    .. versionadded:: 0.20.0

    A reserved file (``index.md``, ``log.md``) is not a concept. Any other file
    is one when its frontmatter has a non-empty ``type``. A file with no
    frontmatter, or with no ``type``, is an annex: it is left out of the
    bundle's relations. A file whose frontmatter cannot be parsed is still a
    concept, so that validation reports it.

    .. versionchanged:: 0.23.0
        A file that is not UTF-8 is a concept too, as one with invalid YAML is.

    Args:
        path:
            Markdown file to inspect.

    Returns:
        ``True`` for a concept, an unreadable file included.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     note = Path(directory) / "note.md"
        ...     _ = note.write_text("# Just a note\n")
        ...     is_concept_file(note)
        False
    """
    if path.name in RESERVED_FILES:
        return False
    try:
        text = decode_file(path)
    except OSError:
        return False
    if isinstance(text, Undecodable):
        return True
    fm_text, _body = extract_frontmatter(text)
    if fm_text is None:
        return False
    frontmatter = load_frontmatter(fm_text)
    if frontmatter is None:
        return True
    return has_type(frontmatter)


def has_type(frontmatter: dict) -> bool:
    """Return whether *frontmatter* has a non-empty ``type`` value."""
    value = frontmatter.get("type")
    return value is not None and bool(str(value).strip())


def collect_concept_files(bundle: Path) -> Iterable[Path]:
    """Yield the concept files of *bundle*, sorted, annexes and reserved files left out.

    .. versionadded:: 0.20.0

    Args:
        bundle:
            Bundle root directory.

    Yields:
        Paths of the files for which :func:`is_concept_file` is ``True``.

    Raises:
        BundleBoundaryError:
            When the bundle holds a link to the outside.
    """
    for path in collect_markdown_files(bundle):
        if is_concept_file(path):
            yield path


_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]+:")


# @implements_req SwRS-OKFSCHEMA-CORE-006
def resolve_path_value(
    value: str,
    source: Path,
    bundle_root: Path,
    *,
    from_root: bool = False,
) -> Path | None:
    """Resolve a path field of a concept to the file it names (OKF 0.3 §6.2).

    .. versionadded:: 0.20.0

    One resolver serves every path field. A value with a URI scheme is a URL. A
    value that starts with ``/`` resolves from the bundle root; any other value
    from the directory of *source* (or from the bundle root when *from_root*).
    Percent-encoding is decoded and a ``#fragment`` is ignored. A path that
    leaves the bundle, symbolic links followed, is external. The check is
    lexical first, so a path that visibly leaves the bundle never touches the
    file system.

    Args:
        value:
            Field value as written.
        source:
            File that holds the field.
        bundle_root:
            Bundle root directory.
        from_root:
            Resolve a relative value from the bundle root instead of the
            directory of *source*.

    Returns:
        The absolute path to look for, or ``None`` for a URL, an empty path, or
        a path that leaves the bundle.

    Examples:
        >>> resolve_path_value("https://example.com/x", Path("/b/a.md"), Path("/b")) is None
        True
        >>> resolve_path_value("../../x.md", Path("/b/a/c.md"), Path("/b")) is None
        True
    """
    if _URI_SCHEME_RE.match(value):
        return None
    text = _decode_path(value.partition("#")[0])
    if not text:
        return None
    root = os.path.abspath(bundle_root)
    base = root if text.startswith("/") or from_root else os.path.abspath(source.parent)
    joined = os.path.normpath(os.path.join(base, text.lstrip("/")))
    if not _is_inside(os.path.normcase(joined), os.path.normcase(root)):
        return None
    if not _is_inside(_real(joined), _real(root)):
        return None
    return Path(joined)


def path_exists(path: Path) -> bool:
    """Return whether *path* exists, ``False`` for a name no file can carry."""
    try:
        return path.exists()
    except (OSError, ValueError):
        return False


def root_relative(path: Path, bundle_root: Path) -> str:
    """Return *path* relative to *bundle_root*, with ``/`` separators."""
    return Path(os.path.relpath(path, os.path.abspath(bundle_root))).as_posix()


def _is_external_link(target: str) -> bool:
    """Return whether *target* is an external destination (URL or ``mailto:``)."""
    return "://" in target or target.startswith("mailto:")


def resolve_link(
    target: str,
    source: Path,
    bundle_root: Path,
) -> Path | None:
    """Resolve a markdown link target to an absolute path.

    Returns ``None`` for external URLs (``https://``, ``mailto:``, etc.).
    Absolute paths starting with ``/`` are resolved relative to
    *bundle_root*. Relative paths are resolved relative to *source*'s
    parent directory.

    Args:
        target:
            Link destination as written in Markdown.
        source:
            Path of the document containing the link.
        bundle_root:
            Root used to resolve slash-prefixed bundle paths.

    Returns:
        Resolved path, or ``None`` for an external destination.

    Examples:
        >>> resolve_link("concepts/clock.md", Path("/bundle/index.md"), Path("/bundle"))
        PosixPath('/bundle/concepts/clock.md')
        >>> resolve_link("https://example.com", Path("index.md"), Path(".")) is None
        True
    """
    if _is_external_link(target):
        return None

    if target.startswith("/"):
        resolved = bundle_root / target.lstrip("/")
    else:
        resolved = source.parent / target

    with contextlib.suppress(OSError):
        resolved = resolved.resolve()

    return resolved


def _link_path_for_check(target: str) -> str | None:
    """Return the path an existence check must look for, or ``None``.

    The ``#...`` anchor is removed and the remaining path is percent-decoded.
    ``None`` means the target is anchor-only: it points at its own document.
    """
    path = target.partition("#")[0]
    return _decode_path(path) if path else None


def is_broken_link(
    target: str,
    source: Path,
    bundle_root: Path,
) -> bool:
    """Return whether an internal Markdown link points at nothing on disk.

    .. versionadded:: 0.19.0

    External destinations are never broken, and neither is an anchor-only
    target such as ``#top``. Otherwise the ``#...`` anchor is ignored (it is
    not verified), the path is percent-decoded, then resolved with
    :func:`resolve_link`. Directories are accepted as valid targets.

    Args:
        target:
            Link destination as written in Markdown.
        source:
            Path of the document containing the link.
        bundle_root:
            Root used to resolve slash-prefixed bundle paths.

    Returns:
        ``True`` when the target is internal and its path does not exist.

    Examples:
        >>> is_broken_link("#top", Path("index.md"), Path("."))
        False
        >>> is_broken_link("https://example.com", Path("index.md"), Path("."))
        False
    """
    if _is_external_link(target):
        return False
    path = _link_path_for_check(target)
    if path is None:
        return False
    try:
        resolved = resolve_link(path, source, bundle_root)
    except ValueError:
        return True  # for example ``%00``: no file can carry that name
    # ``None``: only the decoded path looks external, so no such file exists.
    return resolved is None or not resolved.exists()


# @implements_req SwRS-OKFSCHEMA-CORE-001
def find_broken_links(
    body: str,
    source: Path,
    bundle_root: Path,
) -> list[str]:
    r"""Find broken internal links in markdown body text.

    .. versionchanged:: 0.19.0
        ``#...`` anchors are ignored and paths are percent-decoded before
        they are checked.

    Returns a list of link targets that do not exist on disk, each exactly as
    written (encoding and anchor included). External links are skipped.
    Directories are accepted as valid targets. See :func:`is_broken_link`.

    Args:
        body:
            Markdown body to inspect.
        source:
            Path of the document containing the body.
        bundle_root:
            Root directory of the bundle.

    Returns:
        Internal link targets, as written, whose paths do not exist.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = Path(directory)
        ...     _ = (root / "a.md").write_text("# A\n")
        ...     find_broken_links("[a](a.md#part) [b](b.md#part)", root / "index.md", root)
        ['b.md#part']
        >>> find_broken_links("[top](#top)", Path("index.md"), Path("."))
        []
        >>> find_broken_links("[web](https://example.com)", Path("index.md"), Path("."))
        []
    """
    return [
        target
        for _text, target in MARKDOWN_LINK_RE.findall(body)
        if is_broken_link(target, source, bundle_root)
    ]


def has_markdown_files(dir_path: Path) -> bool:
    """Return whether *dir_path* or any descendant contains Markdown files.

    .. versionchanged:: 0.20.0
        Files and directories whose name starts with ``.`` are left out.

    Args:
        dir_path:
            Directory to search recursively.

    Returns:
        ``True`` when a regular ``.md`` file is present.
    """
    if not dir_path.is_dir():
        return False
    return bool(_walk_bundle(dir_path)[0])


def has_concept_files(dir_path: Path) -> bool:
    """Return whether *dir_path* or any descendant has content for an index.

    .. versionadded:: 0.20.0

    Args:
        dir_path:
            Directory to search recursively.

    Returns:
        ``True`` when a concept file or a reserved file (``index.md``, ``log.md``) is
        present. A directory that holds only files that are not concepts is not.
    """
    if not dir_path.is_dir():
        return False
    return any(
        path.name in RESERVED_FILES or is_concept_file(path) for path in _walk_bundle(dir_path)[0]
    )


def unreadable_findings(bundle: Path, *, reserved: Collection[str] = ()) -> list[Finding]:
    r"""Return the ``E1`` findings of the files of *bundle* that cannot be read.

    .. versionadded:: 0.23.0

    For the commands that do not validate the bundle. A file whose frontmatter is
    invalid YAML is not reported.

    Args:
        bundle:
            Root directory of the bundle.
        reserved:
            Reserved file names whose content the command reads; they are
            reported when they are not UTF-8.

    Returns:
        One finding per unreadable file, in path order.

    Raises:
        BundleBoundaryError:
            When the bundle holds a link to the outside.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     _ = (Path(directory) / "a.md").write_bytes(b"caf\xe9\n")
        ...     [finding.code for finding in unreadable_findings(Path(directory))]
        ['E1']
    """
    findings: list[Finding] = []
    for path in collect_markdown_files(bundle):
        is_reserved = path.name in RESERVED_FILES
        if is_reserved and path.name not in reserved:
            continue
        finding = unreadable_file(path, values=not is_reserved)
        if finding is not None:
            findings.append(finding)
    return findings


def get_concept_info(path: Path) -> ConceptInfo:
    """Extract title, description, and type from a concept file.

    Falls back to a title derived from the file stem (replacing ``-`` and
    ``_`` with spaces, title-cased) when frontmatter is missing, incomplete or
    cannot be read.

    Args:
        path:
            Markdown concept file to inspect.

    Returns:
        Extracted concept metadata with fallback values applied.
    """
    text = decode_file(path)
    fm_text = None if isinstance(text, Undecodable) else extract_frontmatter(text)[0]

    fallback_title = path.stem.replace("-", " ").replace("_", " ").title()
    info = ConceptInfo(title=fallback_title, description="", type="")

    if fm_text is not None:
        frontmatter = parse_yaml(fm_text)
        if frontmatter is not None:
            if frontmatter.get("title"):
                info.title = str(frontmatter["title"]).strip()
            if frontmatter.get("description"):
                info.description = str(frontmatter["description"]).strip()
            if frontmatter.get("type"):
                info.type = str(frontmatter["type"]).strip()

    return info


def extract_outgoing_links(
    body: str,
    source: Path,
    bundle_root: Path,
) -> list[str]:
    """Extract internal markdown links from *body* as bundle-relative paths.

    Skips external URLs, self-links, and links that resolve outside the
    bundle. Returns sorted, deduplicated relative paths.

    Args:
        body:
            Markdown body to inspect.
        source:
            Path of the document containing the body.
        bundle_root:
            Root directory of the bundle.

    Returns:
        Sorted, deduplicated bundle-relative link paths.

    Examples:
        >>> root = Path("/bundle")
        >>> extract_outgoing_links("[Clock](clock.md)", root / "index.md", root)
        ['clock.md']
    """
    links: list[str] = []
    source_rel = source.relative_to(bundle_root).as_posix()

    for _text_part, target in MARKDOWN_LINK_RE.findall(body):
        resolved = resolve_link(target, source, bundle_root)
        if resolved is None:
            continue  # external link
        try:
            resolved_rel = resolved.relative_to(bundle_root).as_posix()
        except ValueError:
            continue  # link outside bundle
        if resolved_rel == source_rel:
            continue  # self-link
        if resolved_rel not in links:
            links.append(resolved_rel)

    links.sort()
    return links


# @implements_req SwRS-OKFSCHEMA-CORE-005
def build_link_graph(bundle: Path) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    r"""Build outgoing and incoming link graphs for an OKF bundle.

    Returns a tuple ``(outgoing, incoming)`` where:

    - *outgoing* maps each concept's relative path to the list of
      concept paths it links to.
    - *incoming* maps each concept's relative path to the list of
      concept paths that link to it.

    Reserved files (``index.md``, ``log.md``) and files that are not concepts
    (no frontmatter, or no ``type``) are excluded, as sources and as targets.

    Args:
        bundle:
            Root directory of the OKF bundle.

    Returns:
        Pair of outgoing and incoming adjacency mappings.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema._internal.utils import build_link_graph
        >>> with TemporaryDirectory() as directory:
        ...     bundle = Path(directory).resolve()
        ...     _ = (bundle / "a.md").write_text(
        ...         "---\ntype: concept\n---\n\n# A\n\n[B](b.md)\n"
        ...     )
        ...     _ = (bundle / "b.md").write_text(
        ...         "---\ntype: concept\n---\n\n# B\n\n[A](a.md)\n"
        ...     )
        ...     outgoing, incoming = build_link_graph(bundle)
        ...     outgoing == {"a.md": ["b.md"], "b.md": ["a.md"]}
        True
        >>> incoming == {"a.md": ["b.md"], "b.md": ["a.md"]}
        True
    """
    outgoing: dict[str, list[str]] = {}
    annexes: set[str] = set()

    for path in collect_markdown_files(bundle):
        if path.name in RESERVED_FILES:
            continue
        rel = path.relative_to(bundle).as_posix()
        if not is_concept_file(path):
            annexes.add(rel)  # a file that is not a concept is in no relation
            continue
        text = decode_file(path)
        if isinstance(text, Undecodable):
            continue  # its own links are unknown
        _fm_text, body = extract_frontmatter(text)
        # The generated Links section mirrors frontmatter relations, not authored links.
        links = extract_outgoing_links(strip_links_section(body), path, bundle)
        if links:
            outgoing[rel] = links

    if annexes:
        outgoing = {
            source: kept
            for source, targets in outgoing.items()
            if (kept := [target for target in targets if target not in annexes])
        }

    # Build reverse mapping (backlinks)
    incoming: dict[str, list[str]] = {}
    for source_rel, targets in outgoing.items():
        for target_rel in targets:
            if target_rel not in incoming:
                incoming[target_rel] = []
            if source_rel not in incoming[target_rel]:
                incoming[target_rel].append(source_rel)

    for target_rel in incoming:
        incoming[target_rel].sort()

    return outgoing, incoming
