"""Public Python API for Open Knowledge Format (OKF) bundle management.

The functions in this module validate and format bundles, regenerate indexes,
search concepts, inspect links, and compute statistics. Paths may be supplied
as strings or :class:`pathlib.Path` objects; bundle operations resolve them to
absolute directories before use.

Examples:
    Validate an empty temporary bundle without changing the filesystem::

        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import validate_bundle
        >>> with TemporaryDirectory() as directory:
        ...     report = validate_bundle(directory)
        ...     report.is_conformant
        True
"""

from __future__ import annotations

import os
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

from okf_schema._internal.models import (
    BacklinkResult,
    BundleStats,
    ConceptDetail,
    ConceptSummary,
    Finding,
    IndexUpdate,
    Report,
    SearchResult,
)
from okf_schema._internal.utils import (
    MARKDOWN_LINK_RE,
    RESERVED_FILES,
    _is_external_link,
    collect_concept_files,
    collect_markdown_files,
    ensure_self_contained,
    get_concept_info,
    has_concept_files,
    is_broken_link,
    is_concept_file,
    path_exists,
    resolve_link,
    resolve_path_value,
)
from okf_schema._internal.yaml import (
    extract_frontmatter,
    load_frontmatter,
    parse_yaml,
    write_text_keeping_newlines,
)
from okf_schema.file_links import FileLinkDiagnostic as FileLinkDiagnostic
from okf_schema.file_links import FileLinkResult as FileLinkResult
from okf_schema.file_links import check_file_links as check_file_links
from okf_schema.file_links import inspect_file_links as inspect_file_links
from okf_schema.formatter import FormattedResult
from okf_schema.formatter import format_bundle as _format_bundle
from okf_schema.formatter import lint_bundle as _lint_bundle
from okf_schema.validator import (
    _derive_trust_tier,
    _has_unparseable_stale_after,
    _is_stale,
    load_schema_database,
    load_schema_database_with_diagnostics,
)
from okf_schema.validator import validate_bundle as _validate_bundle
from okf_schema.validator import validate_markdown_files as _validate_markdown_files

# A line that starts a list in a subdirectory index (applied to the stripped line).
_LIST_ITEM_RE = re.compile(r"(?:[-*+]|[0-9]+[.)]) ")
# Longest subdirectory summary taken from an introduction, ``...`` included.
_SUMMARY_MAX_LENGTH = 120


@dataclass
class SupersededRewrite:
    """A link in a document rewritten from a superseded target to its replacement."""

    source: str
    old_target: str
    new_target: str


@dataclass
class DeferredRewrite:
    """A superseded document whose backlinks could not be automatically rewritten."""

    superseded_doc: str
    reason: str


@dataclass
class UpdateResult:
    """Result of updating an OKF bundle (index + lint)."""

    index_updates: list[IndexUpdate]
    lint_results: list[FormattedResult]
    superseded_rewrites: list[SupersededRewrite] = field(default_factory=list)
    deferred_rewrites: list[DeferredRewrite] = field(default_factory=list)


def _resolve_bundle(bundle_path: str | Path) -> Path:
    """Resolve *bundle_path* to an absolute :class:`Path`.

    Raises:
        FileNotFoundError: When the path does not exist or is not a directory.
    """
    path = Path(bundle_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Bundle path does not exist: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"Bundle path is not a directory: {path}")
    return path


def _resolve_self_contained_bundle(bundle_path: str | Path) -> Path:
    """Resolve *bundle_path* like :func:`_resolve_bundle`, then refuse a link to the outside.

    Every command that walks a bundle starts here, before it reads anything
    else (``_schema/`` included) or writes anything.

    Raises:
        BundleBoundaryError: When a file or directory below the root has a real
            path outside the bundle. A :class:`FileNotFoundError`.
        FileNotFoundError: When the path does not exist.
        NotADirectoryError: When the path is not a directory.
    """
    bundle = _resolve_bundle(bundle_path)
    ensure_self_contained(bundle)
    return bundle


def _real_path(path: Path) -> Path:
    """Return the real path of *path*, symbolic links followed.

    :meth:`pathlib.Path.resolve` gives the same result,
    but raises ``RuntimeError`` on a link loop with Python 3.12 and older.
    This function does not raise, so such a name stays a concept that is not found.
    """
    return Path(os.path.realpath(path))


def _is_disk_path_in_bundle(bundle: Path, concept_path: str) -> bool:
    """Tell whether *concept_path* is an absolute disk path inside *bundle*.

    Only the folders above the name are resolved, never the name itself:
    a path spelled through a symbolic link to a folder is recognized,
    and a link of the bundle that points outside is left to the containment check.

    Args:
        bundle:
            Real path of the bundle directory.
        concept_path:
            Concept name as the user gave it.

    Returns:
        ``True`` when the path is absolute and one of the folders above it is the bundle.
    """
    if not Path(concept_path).is_absolute():
        return False
    lexical = Path(os.path.normpath(concept_path))
    return any(_real_path(folder) == bundle for folder in lexical.parents)


# @implements_req SwRS-OKFSCHEMA-CORE-010
def _require_inside_bundle(
    bundle: Path,
    real: Path,
    concept_path: str,
) -> None:
    """Refuse a path whose real path is not below the bundle.

    Args:
        bundle:
            Real path of the bundle directory.
        real:
            Real path of the file or name to check, symbolic links followed.
        concept_path:
            Concept name as the user gave it, for the error message.

    Raises:
        FileNotFoundError: When *real* is the bundle itself or is outside it.

    Examples:
        >>> from pathlib import Path
        >>> from okf_schema.api import _require_inside_bundle
        >>> _require_inside_bundle(Path("bundle"), Path("bundle/clock.md"), "clock")
    """
    if real == bundle or not real.is_relative_to(bundle):
        raise FileNotFoundError(
            f"Concept path is outside the bundle: {concept_path} (bundle: {bundle})"
        )


# @implements_req SwRS-OKFSCHEMA-CORE-005
def _resolve_concept_file(bundle_path: str | Path, concept_path: str) -> Path:
    """Return the file of a concept of a bundle, without reading it.

    :func:`show_bundle` states how *concept_path* is read.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        concept_path:
            Name from the bundle root, with or without a leading ``/``,
            or absolute disk path inside the bundle, with or without ``.md``.

    Returns:
        The concept file. Its real path is inside the bundle.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist,
            when no concept file matches, a directory included,
            or when the real path of the name or of its file is outside the bundle.
        NotADirectoryError: When *bundle_path* is not a directory.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import _resolve_concept_file
        >>> with TemporaryDirectory() as directory:
        ...     _ = (Path(directory) / "clock.md").write_text("# Clock", encoding="utf-8")
        ...     _resolve_concept_file(directory, "/clock").name
        'clock.md'
    """
    bundle = _resolve_bundle(bundle_path)
    from_root = concept_path.startswith("/") and not _is_disk_path_in_bundle(bundle, concept_path)
    # pathlib: an absolute name replaces the bundle.
    raw = bundle / (concept_path.lstrip("/") if from_root else concept_path)

    target = next((path for path in (raw, Path(f"{raw}.md")) if path.is_file()), None)
    if target is None:
        real = _real_path(raw)
        # The bundle root is a directory like another: it is not found, not outside.
        if real != bundle:
            _require_inside_bundle(bundle, real, concept_path)
        raise FileNotFoundError(f"Concept not found: {raw}")
    _require_inside_bundle(bundle, _real_path(target), concept_path)
    return target


# @implements_req SwRS-OKFSCHEMA-CORE-001
def validate_bundle(
    bundle_path: str | Path,
    schema_db: str | Path | None = None,
    *,
    check_links: bool = False,
    project_root: str | Path | None = None,
) -> Report:
    """Validate an OKF bundle.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        schema_db:
            Optional directory containing JSON or YAML schema files.
            If not provided, the ``_schema`` subdirectory inside the bundle
            is used automatically when it exists.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        project_root:
            Explicit project root for project-relative links. If unavailable,
            the containing Git root of each document is used.

    Returns:
        A :class:`Report` with all errors, warnings and informational notes.
        Schema files that yield no schema are reported as ``I1`` (empty) or
        ``W17`` (unparsable or not a mapping).

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.

    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    schemas = None
    diagnostics: list[Finding] = []
    if schema_db is not None:
        schemas, diagnostics = load_schema_database_with_diagnostics(Path(schema_db))
    elif (bundle / "_schema").is_dir():
        schemas, diagnostics = load_schema_database_with_diagnostics(bundle / "_schema")
    configured_project_root = Path(project_root).expanduser() if project_root is not None else None
    report = _validate_bundle(
        bundle,
        schemas,
        check_links=check_links,
        project_root=configured_project_root,
    )
    report.add_schema_diagnostics(diagnostics)
    return report


def validate_markdown_files(
    input_patterns: list[str] | str,
    schemas_dir: str | Path | None = None,
    *,
    check_links: bool = False,
    bundle_root: str | Path | None = None,
    project_root: str | Path | None = None,
) -> Report:
    """Validate standalone markdown files against JSON schemas.

    This is useful for validating markdown files with frontmatter that are
    not part of a full OKF bundle. Each pattern is resolved using pathlib's
    glob syntax (supports ``**`` for recursive matching).

    Args:
        input_patterns:
            One or more glob patterns (for example, ``"docs/**/*.md"``).
            Can be a single string or a list of strings. Patterns are resolved
            relative to the current working directory. Absolute paths are also
            supported.
        schemas_dir:
            Optional directory containing JSON or YAML schema files.
            If not provided, schema validation is skipped. Because no schema
            database was requested, missing-schema (W6) warnings are not emitted.
            Schema files should be named ``<type>.schema.{json|json5|yaml|yml}``.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        bundle_root:
            Optional bundle root for bundle-relative and filename-stem links.
        project_root:
            Explicit project root for project-relative links. If unavailable,
            the containing Git root of each document is used.

    Returns:
        A :class:`Report` with all errors, warnings and informational notes.
        Schema files that yield no schema are reported as ``I1`` (empty) or
        ``W17`` (unparsable or not a mapping).

    Raises:
        FileNotFoundError: When *schemas_dir* does not exist (if provided).
        NotADirectoryError: When *schemas_dir* is not a directory (if provided).
    """
    # Normalize input_patterns to list
    patterns = [input_patterns] if isinstance(input_patterns, str) else input_patterns

    # Collect all files matching any pattern
    collected_files: set[Path] = set()
    root = Path.cwd()

    for pattern in patterns:
        pattern_path = Path(pattern)

        # Handle absolute paths
        if pattern_path.is_absolute():
            # For absolute paths, check if they directly match a file
            if pattern_path.is_file() and pattern_path.suffix == ".md":
                collected_files.add(pattern_path)
            elif pattern_path.is_dir():
                # If it's a directory, glob within it
                for file_path in pattern_path.glob("**/*.md"):
                    if file_path.is_file():
                        collected_files.add(file_path)
            else:
                # Try globbing with the absolute path
                # For absolute patterns like /path/to/*.md, split into parent and pattern
                parent = pattern_path.parent
                glob_pattern = pattern_path.name
                if parent.exists() and parent.is_dir():
                    for file_path in parent.glob(glob_pattern):
                        if file_path.is_file() and file_path.suffix == ".md":
                            collected_files.add(file_path)
        else:
            # Relative paths: glob from current working directory
            for file_path in root.glob(pattern):
                if file_path.is_file() and file_path.suffix == ".md":
                    collected_files.add(file_path)

    # Load schemas if provided
    schemas = None
    diagnostics: list[Finding] = []
    if schemas_dir is not None:
        schemas_path = Path(schemas_dir).expanduser().resolve()
        if not schemas_path.exists():
            raise FileNotFoundError(f"Schemas directory does not exist: {schemas_path}")
        if not schemas_path.is_dir():
            raise NotADirectoryError(f"Schemas path is not a directory: {schemas_path}")
        schemas, diagnostics = load_schema_database_with_diagnostics(schemas_path)

    configured_bundle_root = Path(bundle_root).expanduser() if bundle_root is not None else None
    configured_project_root = Path(project_root).expanduser() if project_root is not None else None
    report = _validate_markdown_files(
        sorted(collected_files),
        schemas,
        check_links=check_links,
        bundle_root=configured_bundle_root,
        project_root=configured_project_root,
    )
    report.add_schema_diagnostics(diagnostics)
    return report


# @implements_req SwRS-OKFSCHEMA-CORE-003
def format_bundle(
    bundle_path: str | Path,
    check: bool = False,
    diff: bool = False,
) -> list[FormattedResult]:
    """Format frontmatter in all concept files of an OKF bundle.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        check:
            If ``True``, do not modify files; only report changes needed.
        diff:
            If ``True``, include unified diffs in results without modifying files.

    Returns:
        List of :class:`FormattedResult`, one per markdown file.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import format_bundle
        >>> with TemporaryDirectory() as directory:
        ...     results = format_bundle(directory, check=True)
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    return _format_bundle(bundle, check=check, diff=diff)


def lint_bundle(
    bundle_path: str | Path,
    check: bool = False,
    diff: bool = False,
    links: bool = False,
    projection: bool = True,
) -> list[FormattedResult]:
    """Lint frontmatter in all concept files of an OKF bundle.

    Converts block-style (multi-line) lists to inline notation so that
    frontmatter stays compact.  This is important for coding agents that
    load only the first *n* lines of a file.

    .. versionchanged:: 0.17.0
        Maintain the OKF projections declared by ``_schema/`` annotations:
        a generated Links section per ``link-projection`` and ``status`` per
        ``x-okf-status-projection``.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        check:
            If ``True``, do not modify files; only report changes needed.
        diff:
            If ``True``, include unified diffs in results without modifying files.
        links:
            If ``True``, also update ``links`` and ``backlinks``
            frontmatter fields based on markdown body content.
        projection:
            If ``True``, maintain the projections declared by the bundle schemas.

    Returns:
        List of :class:`FormattedResult`, one per markdown file.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
        ProjectionError: When a generated Links section is incomplete or repeated.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import lint_bundle
        >>> with TemporaryDirectory() as directory:
        ...     results = lint_bundle(directory, check=True, links=True)
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    return _lint_bundle(bundle, check=check, diff=diff, links=links, projection=projection)


# @implements_req SwRS-OKFSCHEMA-CORE-005
def list_bundle(bundle_path: str | Path) -> list[ConceptSummary]:
    """List all concepts in an OKF bundle.

    Args:
        bundle_path:
            Path to the OKF bundle directory.

    Returns:
        Sorted list of :class:`ConceptSummary` objects. Files that are not
        concepts (no frontmatter, or no ``type``) are left out. ``stale`` is
        ``True`` once ``stale_after`` has been reached, and ``stale_malformed``
        when it cannot be read.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.

    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    results: list[ConceptSummary] = []

    for path in collect_concept_files(bundle):
        rel = path.relative_to(bundle).as_posix()
        info = get_concept_info(path)
        stale = False
        stale_malformed = False
        fm_text, _body = extract_frontmatter(path.read_text(encoding="utf-8"))
        fm = load_frontmatter(fm_text) if fm_text is not None else None
        if fm is not None:
            stale = _is_stale(fm)
            stale_malformed = _has_unparseable_stale_after(fm)
        results.append(
            ConceptSummary(
                path=rel,
                type=info.type,
                title=info.title,
                stale=stale,
                stale_malformed=stale_malformed,
            )
        )

    results.sort(key=lambda c: c.path)
    return results


# @implements_req SwRS-OKFSCHEMA-CORE-005
# @implements_req SwRS-OKFSCHEMA-CORE-006
def show_bundle(bundle_path: str | Path, concept_path: str) -> ConceptDetail:
    """Show a concept's frontmatter, body, trust tier, staleness and stored text.

    .. versionchanged:: 0.18.2
        Accept a concept name without ``.md`` or with a leading ``/``,
        report a directory as not found,
        and refuse a path or symbolic link that leaves the bundle.

    .. versionchanged:: 0.19.0
        Return ``raw``, the exact stored text of the concept file.

    *concept_path* is read with the first rule that applies:

    1. An absolute disk path with a folder above it whose real path is the bundle
       is that disk path.
    2. Otherwise, a name starting with ``/`` is read from the bundle root,
       without its leading ``/``.
    3. Otherwise, the name is joined to the bundle root,
       never to the current working directory.
       An absolute path of another place, such as a Windows drive path, replaces the root.
       On Windows, a name starting with a backslash is a path from the root of the drive.

    The concept is that exact path when it is a file, else that path followed by ``.md``.
    A directory is never a concept.
    The real path of the concept, symbolic links followed, must be inside the bundle.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        concept_path:
            Name from the bundle root, with or without a leading ``/``,
            or absolute disk path inside the bundle, with or without ``.md``.

    Returns:
        A :class:`ConceptDetail` with the parsed frontmatter dict, the body text,
        the derived trust tier and staleness,
        and ``raw``, the exact stored text of the file.
        A file without frontmatter, or with frontmatter that cannot be parsed,
        gets an empty dict.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist,
            when no concept file matches, a directory included,
            or when the real path of the name or of its file is outside the bundle.
            A file outside the bundle is not read.
        NotADirectoryError: When *bundle_path* is not a directory.
        UnicodeDecodeError: When the concept file is not valid UTF-8.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import show_bundle
        >>> with TemporaryDirectory() as directory:
        ...     _ = (Path(directory) / "clock.md").write_text("# Clock", encoding="utf-8")
        ...     show_bundle(directory, "/clock").body
        '# Clock'
    """
    target = _resolve_concept_file(bundle_path, concept_path)
    raw = target.read_bytes().decode("utf-8")
    # Parse the text a text-mode read gives (universal newlines); ``raw`` keeps the stored one.
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    fm_text, body = extract_frontmatter(text)
    frontmatter: dict = {}
    if fm_text is not None:
        parsed = parse_yaml(fm_text)
        if parsed is not None:
            frontmatter = parsed

    trust_tier = _derive_trust_tier(frontmatter)
    stale = _is_stale(frontmatter)
    stale_malformed = _has_unparseable_stale_after(frontmatter)

    return ConceptDetail(
        frontmatter=frontmatter,
        body=body,
        trust_tier=trust_tier,
        stale=stale,
        raw=raw,
        stale_malformed=stale_malformed,
    )


# @implements_req SwRS-OKFSCHEMA-CORE-004
def index_bundle(bundle_path: str | Path) -> list[IndexUpdate]:
    """Regenerate all ``index.md`` files in an OKF bundle.

    .. versionchanged:: 0.19.0
        Subdirectory summaries no longer copy a list entry of the subdirectory
        index; damaged and generic ones are recomputed, and a summary is kept
        whatever the spelling of its subdirectory link.

    For each directory containing markdown files, generates or updates an
    ``index.md`` listing child concepts and subdirectories. Preserves
    bundle-root frontmatter if present.

    The summary of a subdirectory entry comes, in this order, from:

    1. the schema ``x-okf-summary`` (else ``description``) when all concepts of
       the subdirectory share one type with a schema;
    2. the summary already written in the parent index, kept as written
       (a trailing ``[...]`` included) after ``<dir>/``, ``./<dir>/`` or
       ``./<dir>``; the line is rewritten with the ``./<dir>/`` link;
    3. the introduction of the subdirectory ``index.md``: all the text before
       its first list, headings and HTML comment lines excluded, on one line,
       with relative links rewritten to work from the parent index, cut at 120
       characters without splitting a link; else a generic sentence (also when
       the cut leaves nothing).

    A written summary is recomputed from point 3 when it is the exact generic
    sentence, or when it starts with a relative link broken from the parent
    index but valid from the subdirectory.

    Args:
        bundle_path:
            Path to the OKF bundle directory.

    Returns:
        List of :class:`IndexUpdate` records describing what changed.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    updates: list[IndexUpdate] = []

    # Load schema database if available
    schema_db_path = bundle / "_schema"
    schema_info: dict[str, dict] = {}
    if schema_db_path.is_dir():
        raw_schemas = load_schema_database(schema_db_path)
        for type_key, schema in raw_schemas.items():
            schema_info[type_key] = {
                "title": schema.get("title", ""),
                "description": schema.get("description", ""),
                "x-okf-summary": schema.get("x-okf-summary", ""),
            }

    # Collect all directories that contain concepts (a file that is not a concept
    # is in no index, and a directory that holds only such files needs none)
    dirs_with_md: set[Path] = set()
    for md_file in collect_markdown_files(bundle):
        if md_file.name in RESERVED_FILES or is_concept_file(md_file):
            dirs_with_md.add(md_file.parent)
    dirs_with_md.add(bundle)

    for dir_path in sorted(dirs_with_md):
        concepts = _get_concept_files(dir_path)
        subdirs = _get_immediate_subdirs_with_content(dir_path)

        if dir_path != bundle and not concepts and not subdirs:
            continue

        index_path = dir_path / "index.md"
        preserved_descriptions: dict[str, str] = {}
        preserved_intro: str = ""
        preserve_frontmatter: str | None = None

        if index_path.exists():
            text = index_path.read_text(encoding="utf-8")
            fm_text, _body = extract_frontmatter(text)
            if dir_path == bundle and fm_text is not None:
                preserve_frontmatter = fm_text.strip()
            parsed = _parse_existing_index(text)
            preserved_descriptions = parsed.get("descriptions", {})
            preserved_intro = parsed.get("intro", "")

        new_content = _generate_index_content(
            dir_path,
            bundle,
            preserve_frontmatter,
            preserved_descriptions,
            schema_info,
            preserved_intro,
        )

        if index_path.exists():
            old_content = index_path.read_text(encoding="utf-8")
            if old_content == new_content:
                rel = index_path.relative_to(bundle).as_posix()
                updates.append(IndexUpdate(path=rel, action="unchanged"))
                continue

        rel = index_path.relative_to(bundle).as_posix()
        action = "updated" if index_path.exists() else "created"
        write_text_keeping_newlines(index_path, new_content)
        updates.append(IndexUpdate(path=rel, action=action))

    return updates


def _rewrite_body_links(
    body: str,
    source_path: Path,
    bundle: Path,
    redirect_map: dict[Path, Path],
) -> tuple[str, list[tuple[str, str]]]:
    """Rewrite superseded link targets in a markdown body.

    For every internal link whose resolved absolute path appears in
    *redirect_map*, replaces the link target with a path relative to
    *source_path* that points to the redirect destination.

    Returns:
        Tuple of (new_body, rewrites) where *rewrites* is a list of
        ``(old_bundle_rel, new_bundle_rel)`` pairs for each link replaced.
    """
    rewrites: list[tuple[str, str]] = []
    parts: list[str] = []
    prev_end = 0

    for match in MARKDOWN_LINK_RE.finditer(body):
        link_text = match.group(1)
        link_target = match.group(2)
        resolved = resolve_link(link_target, source_path, bundle)
        if resolved is None or resolved not in redirect_map:
            parts.append(body[prev_end : match.end()])
            prev_end = match.end()
            continue

        replacement_abs = redirect_map[resolved]
        old_rel = resolved.relative_to(bundle).as_posix()
        new_rel = replacement_abs.relative_to(bundle).as_posix()

        new_target = os.path.relpath(str(replacement_abs), str(source_path.parent))
        new_target = new_target.replace(os.sep, "/")

        prefix = "!" if match.group(0).startswith("!") else ""
        new_link = f"{prefix}[{link_text}]({new_target})"

        parts.append(body[prev_end : match.start()])
        parts.append(new_link)
        prev_end = match.end()

        rewrites.append((old_rel, new_rel))

    parts.append(body[prev_end:])
    return ("".join(parts), rewrites) if rewrites else (body, [])


def rewrite_superseded_links(
    bundle_path: str | Path,
    check: bool = False,
) -> tuple[list[SupersededRewrite], list[DeferredRewrite]]:
    r"""Rewrite markdown body links pointing to superseded documents.

    Scans all documents for ``status: deprecated`` with a ``superseded_by``
    path (OKF 0.3). For each such document, every other document whose markdown
    body links to it has that link rewritten to that path. ``replaced_by`` is
    never used to rewrite a link, and a deprecated document with no
    ``superseded_by`` is simply retired: its links stay and nothing is reported.

    The ``links`` / ``backlinks`` frontmatter fields are *not* updated here;
    they are refreshed by the subsequent :func:`lint_bundle` call that
    :func:`update_bundle` performs automatically.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        check:
            If ``True``, report rewrites without modifying files.

    Returns:
        A tuple ``(rewrites, deferred)`` where *rewrites* lists performed
        replacements and *deferred* lists superseded docs whose links could
        not be automatically updated: a ``superseded_by`` that is a list (the old
        form), that names no file, or that leaves the bundle.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import rewrite_superseded_links
        >>> with TemporaryDirectory() as directory:
        ...     bundle = Path(directory)
        ...     old = "---\nstatus: deprecated\nsuperseded_by: /new.md\n---\n"
        ...     source = "---\ntype: concept\n---\nSee [old](old.md).\n"
        ...     _ = (bundle / "old.md").write_text(old)
        ...     _ = (bundle / "new.md").write_text("---\ntype: concept\n---\n")
        ...     _ = (bundle / "source.md").write_text(source)
        ...     rewrites, deferred = rewrite_superseded_links(bundle, check=True)
        ...     (len(rewrites), len(deferred))
        (1, 0)
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    redirect_map: dict[Path, Path] = {}
    deferred: list[DeferredRewrite] = []

    for path in collect_markdown_files(bundle):
        if path.name in RESERVED_FILES:
            continue
        text = path.read_text(encoding="utf-8")
        fm_text, _body = extract_frontmatter(text)
        if fm_text is None:
            continue
        fm = parse_yaml(fm_text)
        if not isinstance(fm, dict) or fm.get("status") != "deprecated":
            continue

        rel = path.relative_to(bundle).as_posix()
        superseded_by = fm.get("superseded_by")

        if superseded_by is None or superseded_by == "" or superseded_by == []:
            continue  # retired, with no replacement: its links stay

        if not isinstance(superseded_by, str):
            deferred.append(DeferredRewrite(superseded_doc=rel, reason="superseded_by_is_a_list"))
            continue

        replacement_abs = resolve_path_value(superseded_by, path, bundle)
        if replacement_abs is None:
            deferred.append(
                DeferredRewrite(
                    superseded_doc=rel,
                    reason=f"replacement_outside_bundle:{superseded_by}",
                )
            )
            continue

        if not path_exists(replacement_abs) or not replacement_abs.is_file():
            deferred.append(
                DeferredRewrite(
                    superseded_doc=rel,
                    reason=f"replacement_not_found:{superseded_by}",
                )
            )
            continue

        replacement_abs = replacement_abs.resolve()
        redirect_map[path.resolve()] = replacement_abs

    rewrites: list[SupersededRewrite] = []

    if not redirect_map:
        return rewrites, deferred

    for source_path in collect_markdown_files(bundle):
        if source_path.name in RESERVED_FILES:
            continue
        text = source_path.read_text(encoding="utf-8")
        fm_text, body = extract_frontmatter(text)

        new_body, doc_rewrites = _rewrite_body_links(
            body, source_path.resolve(), bundle.resolve(), redirect_map
        )
        if not doc_rewrites:
            continue

        source_rel = source_path.relative_to(bundle).as_posix()
        for old_rel, new_rel in doc_rewrites:
            rewrites.append(
                SupersededRewrite(source=source_rel, old_target=old_rel, new_target=new_rel)
            )

        if not check:
            # Only the body changes: the frontmatter keeps its bytes.
            new_text = text[: len(text) - len(body)] + new_body if text.endswith(body) else text
            write_text_keeping_newlines(source_path, new_text)

    return rewrites, deferred


def update_bundle(
    bundle_path: str | Path,
    check: bool = False,
    diff: bool = False,
    links: bool = True,
) -> UpdateResult:
    """Regenerate indexes and lint frontmatter in an OKF bundle.

    Combines :func:`rewrite_superseded_links`, :func:`index_bundle`, and
    :func:`lint_bundle` into a single operation.  This is the recommended
    command for keeping a knowledge base up to date after edits.

    The superseded-link rewriting pass runs first so that the subsequent
    lint pass can update the ``links`` / ``backlinks`` frontmatter to
    reflect the rewritten targets.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        check:
            If ``True``, do not modify files; only report changes needed.
        diff:
            If ``True``, include unified diffs in results without modifying files.
        links:
            If ``True``, also update ``links`` and ``backlinks``
            frontmatter fields based on markdown body content.

    Returns:
        An :class:`UpdateResult` with index, lint, and rewrite results.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.api import update_bundle
        >>> with TemporaryDirectory() as directory:
        ...     result = update_bundle(directory, check=True, links=True)
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    superseded_rewrites, deferred_rewrites = rewrite_superseded_links(bundle, check=check)
    index_updates = index_bundle(bundle)
    lint_results = lint_bundle(bundle, check=check, diff=diff, links=links)
    return UpdateResult(
        index_updates=index_updates,
        lint_results=lint_results,
        superseded_rewrites=superseded_rewrites,
        deferred_rewrites=deferred_rewrites,
    )


def search_bundle(bundle_path: str | Path, query: str) -> list[SearchResult]:
    """Search concepts in an OKF bundle.

    Performs a case-insensitive substring search across ``title``,
    ``description``, ``type``, and ``tags`` frontmatter fields.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        query:
            Search string.

    Returns:
        Sorted list of matching :class:`SearchResult` objects.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    query_lower = query.lower()
    results: list[SearchResult] = []
    seen: set[str] = set()

    for path in collect_concept_files(bundle):
        rel = path.relative_to(bundle).as_posix()
        text = path.read_text(encoding="utf-8")
        fm_text, _body = extract_frontmatter(text)
        if fm_text is None:
            continue
        frontmatter = parse_yaml(fm_text)
        if frontmatter is None:
            continue

        fields: list[str] = []
        for key in ("title", "description", "type", "tags"):
            value = frontmatter.get(key)
            if value is None:
                continue
            if isinstance(value, list):
                fields.extend(str(v).lower() for v in value)
            else:
                fields.append(str(value).lower())

        if any(query_lower in field for field in fields) and rel not in seen:
            seen.add(rel)
            info = get_concept_info(path)
            results.append(SearchResult(path=rel, type=info.type, title=info.title))

    results.sort(key=lambda r: r.path)
    return results


def _is_annex(path: Path) -> bool:
    """Return whether *path* is an existing Markdown file that is not a concept.

    Args:
        path:
            Resolved link target.

    Returns:
        ``True`` for an annex (not reserved, no ``type``); ``False`` for a
        concept, a reserved file or a target that does not exist.
    """
    if path.name in RESERVED_FILES or path.suffix != ".md":
        return False
    return path.is_file() and not is_concept_file(path)


def graph_bundle(bundle_path: str | Path) -> dict[str, list[str]]:
    """Build a concept link graph for an OKF bundle.

    Parses all internal markdown links in concept bodies and returns an
    adjacency dictionary mapping each concept's relative path to the list
    of concept paths it links to.

    Args:
        bundle_path:
            Path to the OKF bundle directory.

    Returns:
        Adjacency dict: ``{concept_path: [linked_path, ...]}``.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    graph: dict[str, list[str]] = {}
    link_re = re.compile(r"!?\[([^\]]*)\]\(([^)]+)\)")

    for path in collect_concept_files(bundle):
        rel = path.relative_to(bundle).as_posix()
        text = path.read_text(encoding="utf-8")
        _fm_text, body = extract_frontmatter(text)
        links: list[str] = []

        for _text_part, target in link_re.findall(body):
            resolved = resolve_link(target, path, bundle)
            if resolved is None:
                continue  # external link
            # Only include links to other markdown files within the bundle
            try:
                resolved_rel = resolved.relative_to(bundle).as_posix()
            except ValueError:
                continue  # link outside bundle
            if _is_annex(resolved):
                continue  # a file that is not a concept is left out of the relations
            if resolved_rel != rel and resolved_rel not in links:
                links.append(resolved_rel)

        if links:
            graph[rel] = sorted(links)

    return graph


def backlinks_bundle(
    bundle_path: str | Path,
    targets: list[str],
) -> list[BacklinkResult]:
    """Find all concepts that link to any of the given target concepts.

    For each target path, scans every concept in the bundle and returns
    a backlink record for each concept that contains an internal markdown
    link pointing to that target.  Reserved files (``index.md``,
    ``log.md``) are excluded as sources.  Self-links are ignored.

    Targets may be given with or without the ``.md`` extension.

    Args:
        bundle_path:
            Path to the OKF bundle directory.
        targets:
            List of relative concept paths to find backlinks for.

    Returns:
        Sorted list of :class:`BacklinkResult` records, one per backlink.
        Results are ordered by ``(target, source)``.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    link_re = re.compile(r"!?\[([^\]]*)\]\(([^)]+)\)")
    target_set = {t if t.endswith(".md") else f"{t}.md" for t in targets}
    results: list[BacklinkResult] = []

    for path in collect_concept_files(bundle):
        source_rel = path.relative_to(bundle).as_posix()
        text = path.read_text(encoding="utf-8")
        _fm_text, body = extract_frontmatter(text)

        for _text_part, target in link_re.findall(body):
            resolved = resolve_link(target, path, bundle)
            if resolved is None:
                continue  # external link
            try:
                resolved_rel = resolved.relative_to(bundle).as_posix()
            except ValueError:
                continue  # link outside bundle
            if resolved_rel == source_rel or _is_annex(resolved):
                continue  # self-link, or a file that is not a concept
            if resolved_rel in target_set:
                results.append(BacklinkResult(target=resolved_rel, source=source_rel))

    results.sort(key=lambda r: (r.target, r.source))
    return results


def stats_bundle(bundle_path: str | Path) -> BundleStats:
    """Compute statistics for an OKF bundle.

    .. versionchanged:: 0.19.0
        Broken links are counted with the same check as the W2 warning:
        ``#...`` anchors are ignored and paths are percent-decoded.

    Links are counted in concept bodies only (``index.md``, ``log.md`` and
    files that are not concepts are skipped). A file with no frontmatter is
    counted in ``files_without_frontmatter``; one with frontmatter but no
    ``type`` is in no concept count either. A text ``tags`` value counts as one
    tag.

    Args:
        bundle_path:
            Path to the OKF bundle directory.

    Returns:
        A :class:`BundleStats` object with file counts, link counts,
        type/tag distributions, and directory counts.

    Raises:
        FileNotFoundError: When *bundle_path* does not exist.
        NotADirectoryError: When *bundle_path* is not a directory.
    """
    bundle = _resolve_self_contained_bundle(bundle_path)
    total_files = 0
    total_concepts = 0
    files_without_frontmatter = 0
    total_size = 0
    total_links = 0
    broken_links = 0
    types_distribution: dict[str, int] = {}
    tags_distribution: dict[str, int] = {}
    dirs_with_md: set[Path] = set()

    for path in collect_markdown_files(bundle):
        total_files += 1
        total_size += path.stat().st_size
        dirs_with_md.add(path.parent)

        if path.name in RESERVED_FILES:
            continue

        text = path.read_text(encoding="utf-8")
        fm_text, body = extract_frontmatter(text)
        if fm_text is None:
            files_without_frontmatter += 1
            continue
        if not is_concept_file(path):
            continue  # frontmatter with no type: not a concept

        total_concepts += 1
        frontmatter = parse_yaml(fm_text)
        if frontmatter is not None:
            type_val = frontmatter.get("type")
            if type_val:
                type_str = str(type_val).strip()
                types_distribution[type_str] = types_distribution.get(type_str, 0) + 1

            tags = frontmatter.get("tags")
            # A text value is one tag, never split at commas.
            for tag in tags if isinstance(tags, list) else [tags]:
                if tag is None:
                    continue
                tag_str = str(tag).strip()
                if tag_str:
                    tags_distribution[tag_str] = tags_distribution.get(tag_str, 0) + 1

        # Count links
        for _text_part, target in MARKDOWN_LINK_RE.findall(body):
            total_links += 1
            if is_broken_link(target, path, bundle):
                broken_links += 1

    return BundleStats(
        total_files=total_files,
        total_concepts=total_concepts,
        files_without_frontmatter=files_without_frontmatter,
        total_size=total_size,
        total_links=total_links,
        broken_links=broken_links,
        types_distribution=types_distribution,
        tags_distribution=tags_distribution,
        directories=len(dirs_with_md),
    )


# ---------------------------------------------------------------------------
# Internal helpers for index generation (adapted from index_okf.py)
# ---------------------------------------------------------------------------


def _get_concept_files(dir_path: Path) -> list[Path]:
    """Return concept ``.md`` files directly in *dir_path* (non-reserved)."""
    concepts: list[Path] = []
    for item in sorted(dir_path.iterdir()):
        if (
            item.is_file()
            and item.suffix == ".md"
            and not item.name.startswith(".")
            and is_concept_file(item)
        ):
            concepts.append(item)
    return concepts


def _get_immediate_subdirs_with_content(dir_path: Path) -> list[Path]:
    """Return immediate subdirectories that contain markdown files."""
    subdirs: list[Path] = []
    for item in sorted(dir_path.iterdir()):
        if item.is_dir() and not item.name.startswith(".") and has_concept_files(item):
            subdirs.append(item)
    return subdirs


def _generic_subdir_description(name: str) -> str:
    """Return the generic summary of the subdirectory *name*."""
    return f"Auto-generated index for concepts in `{name}`."


def _extract_introduction(body: str) -> str:
    """Return the text of an index *body* before its first list, on one line.

    Blank lines, heading lines and HTML comment lines are skipped.
    """
    intro: list[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if _LIST_ITEM_RE.match(stripped):
            break
        if stripped and not stripped.startswith(("#", "<!--")):
            intro.append(stripped)
    return " ".join(intro)


def _rewrite_summary_links(text: str, subdir_name: str) -> str:
    """Rewrite the relative links of *text* so they work from the parent index.

    *text* comes from the ``index.md`` of the subdirectory *subdir_name*.
    The rewrite is textual: it neither resolves nor percent-decodes a path.
    External and ``/``-prefixed targets are kept as written.
    """

    def rewrite(match: re.Match[str]) -> str:
        target = match.group(2)
        if _is_external_link(target) or target.startswith("/"):
            return match.group(0)
        path, hash_sign, anchor = target.partition("#")
        # An anchor-only target points at the subdirectory index itself.
        path = posixpath.normpath(f"{subdir_name}/{path or 'index.md'}")
        target_start = match.start(2) - match.start()
        return f"{match.group(0)[:target_start]}{path}{hash_sign}{anchor})"

    return MARKDOWN_LINK_RE.sub(rewrite, text)


def _cut_summary(text: str) -> str:
    """Cut *text* to 120 characters, ``...`` included, without splitting a link.

    Returns an empty string when nothing is left before the cut.
    """
    if len(text) <= _SUMMARY_MAX_LENGTH:
        return text
    cut = _SUMMARY_MAX_LENGTH - len("...")
    for match in MARKDOWN_LINK_RE.finditer(text):
        if match.start() < cut < match.end():
            cut = match.start()
            break
    kept = text[:cut].rstrip()
    return f"{kept}..." if kept else ""


def _is_damaged_summary(
    summary: str,
    parent_index: Path,
    subdir_index: Path,
    bundle_root: Path,
) -> bool:
    """Return whether *summary* was copied from the subdirectory index with its links.

    Such a summary starts with a relative link that is broken from
    *parent_index* but valid from *subdir_index*.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = Path(directory)
        ...     (root / "api").mkdir()
        ...     (root / "api" / "health-check.md").touch()
        ...     parent, subdir = root / "index.md", root / "api" / "index.md"
        ...     _is_damaged_summary("[Health Check](health-check.md)", parent, subdir, root)
        ...     _is_damaged_summary("[Health Check](api/health-check.md)", parent, subdir, root)
        True
        False
    """
    match = MARKDOWN_LINK_RE.match(summary.strip())
    if match is None:
        return False
    target = match.group(2)
    # External and anchor-only targets are never broken, and a ``/`` target resolves
    # the same from both places: only a relative path can pass both tests.
    return is_broken_link(target, parent_index, bundle_root) and not is_broken_link(
        target, subdir_index, bundle_root
    )


def _get_subdir_description(
    subdir: Path,
    schema_info: dict[str, dict] | None = None,
) -> str:
    """Extract a description for a subdirectory.

    Prefers schema ``x-okf-summary`` (or ``description`` as fallback) when
    all concepts in the subdirectory share the same type and a matching
    schema is available. Otherwise returns the introduction of the
    subdirectory's ``index.md``, with its links rewritten for the parent index
    and cut to 120 characters, or the generic sentence.
    """
    schema_info = schema_info or {}

    # Determine the dominant type in the subdirectory
    concept_files = _get_concept_files(subdir)
    types_found: set[str] = set()
    for concept in concept_files:
        info = get_concept_info(concept)
        if info.type:
            types_found.add(info.type)

    # If all concepts share a single type and we have schema info, use it
    if len(types_found) == 1:
        type_key = next(iter(types_found))
        if type_key in schema_info:
            info_map: dict[str, str] = schema_info[type_key]
            summary = info_map.get("x-okf-summary", "")
            if summary:
                return summary
            desc = info_map.get("description", "")
            if desc:
                # Truncate long descriptions
                if len(desc) > 120:
                    desc = desc[:117] + "..."
                return desc

    # Fallback: the introduction of the existing subdirectory index
    generic = _generic_subdir_description(subdir.name)
    try:
        text = (subdir / "index.md").read_text(encoding="utf-8")
        _fm_text, body = extract_frontmatter(text)
    except (OSError, UnicodeDecodeError):
        return generic

    intro = _rewrite_summary_links(_extract_introduction(body), subdir.name)
    return _cut_summary(intro) or generic


def _subdir_entry_key(target: str) -> str | None:
    """Return ``./<name>/`` when an index link *target* names a subdirectory.

    The accepted spellings are ``<name>/``, ``./<name>/`` and ``./<name>``
    (a name ending with ``.md`` is then a concept). Other targets give ``None``.
    """
    name = target.removeprefix("./").removesuffix("/")
    if not name or "/" in name:
        return None
    if target.endswith("/") or (target.startswith("./") and not name.endswith(".md")):
        return f"./{name}/"
    return None


def _parse_existing_index(text: str) -> dict:
    """Parse an existing index.md to extract preserved descriptions.

    Returns a dict with keys ``title``, ``intro``, and ``descriptions``
    (mapping link target -> description string).

    The key of a subdirectory entry (``<name>/``, ``./<name>/`` or
    ``./<name>``) is normalised to ``./<name>/`` and its description is kept as
    written, a trailing ``[...]`` included. Any other target is a key as
    written, and the trailing ``[...]`` type tag of its description is removed.
    """
    result: dict = {"title": "", "intro": "", "descriptions": {}}
    lines = text.splitlines()
    in_intro = False
    current_intro_lines: list[str] = []

    for line in lines:
        stripped = line.strip()

        if stripped.startswith("# ") and not result["title"]:
            result["title"] = stripped[2:].strip()
            in_intro = True
            continue

        if stripped.startswith("- ") or stripped.startswith("* "):
            in_intro = False
            if current_intro_lines:
                result["intro"] = "\n".join(current_intro_lines).strip()
                current_intro_lines = []

            item_text = stripped[2:].strip()
            match = re.match(r"\[([^\]]+)\]\(([^)]+)\)\s*[—\-]\s*(.+)", item_text)
            if match:
                target = match.group(2)
                desc = match.group(3).strip()
                subdir_key = _subdir_entry_key(target)
                if subdir_key is None:
                    # Strip the type tag; generation adds it again.
                    desc = re.sub(r"\s+\[[^\]]+\]\s*$", "", desc)
                result["descriptions"][subdir_key or target] = desc
            continue

        if in_intro and stripped:
            current_intro_lines.append(stripped)

    if current_intro_lines and not result["intro"]:
        result["intro"] = "\n".join(current_intro_lines).strip()

    return result


def _generate_index_content(
    dir_path: Path,
    bundle_root: Path,
    preserve_frontmatter: str | None = None,
    preserved_descriptions: dict[str, str] | None = None,
    schema_info: dict[str, dict] | None = None,
    preserved_intro: str = "",
) -> str:
    """Generate the full content for an index.md file."""
    lines: list[str] = []
    preserved = preserved_descriptions or {}
    schema_info = schema_info or {}

    if preserve_frontmatter is not None:
        lines.append("---")
        lines.append(preserve_frontmatter)
        lines.append("---")
        lines.append("")

    # Determine heading and intro for non-root directories
    heading = bundle_root.name if dir_path == bundle_root else dir_path.name
    intro = ""
    has_schema_info = False

    if dir_path != bundle_root:
        # Determine the dominant type in this directory
        concept_files = _get_concept_files(dir_path)
        types_found: set[str] = set()
        for concept in concept_files:
            info = get_concept_info(concept)
            if info.type:
                types_found.add(info.type)

        # If all concepts share a single type and we have schema info, use it
        if len(types_found) == 1:
            type_key = next(iter(types_found))
            if type_key in schema_info:
                has_schema_info = True
                schema_title = schema_info[type_key].get("title", "")
                schema_desc = schema_info[type_key].get("description", "")
                if schema_title:
                    heading = schema_title
                if schema_desc:
                    intro = schema_desc

        # If no schema info available, preserve existing intro text
        if not has_schema_info and preserved_intro:
            intro = preserved_intro

    lines.append(f"# {heading}")
    lines.append("")

    if intro:
        lines.append(intro)
        lines.append("")

    concepts = _get_concept_files(dir_path)
    subdirs = _get_immediate_subdirs_with_content(dir_path)

    if not concepts and not subdirs:
        lines.append("No concepts or subdirectories found.")
        lines.append("")
        return "\n".join(lines)

    entries: list[tuple[str, str]] = []

    for concept in concepts:
        info = get_concept_info(concept)
        rel_path = concept.name
        desc = preserved.get(rel_path, info.description)
        parts = [f"- [{info.title}]({rel_path})"]
        if desc:
            parts.append(f" — {desc}")
        if info.type:
            parts.append(f"  [{info.type}]")
        entries.append((info.title.lower(), "".join(parts)))

    for subdir in subdirs:
        subdir_rel = f"./{subdir.name}/"
        # Determine if schema info applies to this subdir
        subdir_concepts = _get_concept_files(subdir)
        subdir_types: set[str] = set()
        for sc in subdir_concepts:
            s_info = get_concept_info(sc)
            if s_info.type:
                subdir_types.add(s_info.type)

        subdir_type = next(iter(subdir_types)) if len(subdir_types) == 1 else None

        if subdir_type is not None and subdir_type in schema_info:
            # Schema info available: use it directly (replaces existing text)
            summary = schema_info[subdir_type].get("x-okf-summary", "")
            if summary:
                desc = summary
            else:
                desc = schema_info[subdir_type].get("description", "")
                if len(desc) > 120:
                    desc = desc[:117] + "..."
        else:
            written = preserved.get(subdir_rel)
            if (
                written is None
                or written == _generic_subdir_description(subdir.name)
                or _is_damaged_summary(
                    written, dir_path / "index.md", subdir / "index.md", bundle_root
                )
            ):
                desc = _get_subdir_description(subdir, schema_info)
            else:
                desc = written
        entries.append((subdir.name.lower(), f"- [{subdir.name}]({subdir_rel}) — {desc}"))

    entries.sort(key=lambda x: x[0])

    for _sort_key, line in entries:
        lines.append(line)

    lines.append("")
    return "\n".join(lines)
