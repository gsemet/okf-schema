r"""Format YAML frontmatter in Open Knowledge Format (OKF) bundles.

Formatting preserves comments and quoting through ``ruamel.yaml`` and rewrites only
the lines of the top-level keys it changes; every other line keeps its exact bytes.
Nested lists are never flattened. Linting additionally uses compact flow-style lists
and can synchronize ``links`` and ``backlinks`` from markdown bodies.

Examples:
    >>> from okf_schema.formatter import lint_frontmatter
    >>> lint_frontmatter("---\ntype: concept\ntags:\n  - python\n---\nBody\n")
    '---\ntype: concept\ntags: [python]\n---\nBody\n'
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.error import YAMLError

from okf_schema._internal.reading import Undecodable, decode_file
from okf_schema._internal.utils import (
    RESERVED_FILES,
    build_link_graph,
    collect_markdown_files,
    ensure_self_contained,
    is_concept_file,
)
from okf_schema._internal.yaml import (
    extract_frontmatter,
    make_yaml,
    rewrite_frontmatter,
    write_text_keeping_newlines,
)
from okf_schema.okfkb.derivations import (
    DERIVATION_COMMENT,
    build_derivation_graph,
    document_id,
    supports_derivation_graph,
)
from okf_schema.projection import BundleProjector
from okf_schema.validator import load_schema_database


@dataclass
class FormattedResult:
    """Result of formatting a single file."""

    path: Path
    changed: bool
    diff: str | None = None


def _load_round_trip(y: YAML, fm_text: str) -> Any:
    """Load *fm_text* in round-trip mode, ``None`` when it cannot be read.

    A file whose frontmatter cannot be parsed is left untouched; ``validate`` and
    ``lint`` report it as E1.
    """
    try:
        return y.load(fm_text)
    except (YAMLError, ValueError):
        return None


def _migrate_legacy_timestamp(data: dict) -> bool:
    """Move a legacy ``timestamp`` into ``generated.at`` when safe."""
    if "timestamp" not in data:
        return False
    generated = data.get("generated")
    if "generated" in data and not isinstance(generated, dict):
        return False

    key_index = list(data).index("timestamp")
    timestamp = data.pop("timestamp")
    if isinstance(generated, dict):
        generated.setdefault("at", timestamp)
    elif isinstance(data, CommentedMap):
        data.insert(key_index, "generated", {"at": timestamp})
    else:  # defensive fallback for alternate YAML loaders
        data["generated"] = {"at": timestamp}
    return True


def format_frontmatter(text: str) -> str | None:
    r"""Extract frontmatter and move a legacy ``timestamp`` into ``generated.at``.

    Uses ``ruamel.yaml`` round-trip mode and writes again only the lines of the
    keys it changes; every other line keeps its exact bytes. Nested lists are not
    flattened.

    .. versionchanged:: 0.20.0
        Nested lists are no longer flattened, and unchanged lines keep their bytes.

    Args:
        text:
            Full markdown file content.

    Returns:
        The full text, or ``None`` when no frontmatter block is present.

    Examples:
        >>> from okf_schema.formatter import format_frontmatter
        >>> text = "---\ntags: [[a, b], c]\ntimestamp: 2026-01-01\n---\nBody\n"
        >>> format_frontmatter(text).splitlines()[1:4]
        ['tags: [[a, b], c]', 'generated:', '  at: 2026-01-01']
    """
    fm_text, _ = extract_frontmatter(text)
    if fm_text is None:
        return None

    y = make_yaml()
    data = _load_round_trip(y, fm_text)
    if data is None or not isinstance(data, dict):
        return text
    before = y.load(fm_text)

    # Migrate deprecated OKF 0.1 provenance without inventing an actor. Keep
    # the value and key position stable so the rewrite remains mechanical.
    _migrate_legacy_timestamp(data)
    return rewrite_frontmatter(text, fm_text, before, data, y)


def _fix_whitespace(text: str) -> str:
    """Strip trailing whitespace and ensure exactly one final newline."""
    lines = [line.rstrip() for line in text.splitlines()]
    return "\n".join(lines) + "\n"


def lint_frontmatter(text: str) -> str | None:
    r"""Make block lists inline, move a legacy ``timestamp`` and strip trailing spaces.

    Uses ``ruamel.yaml`` round-trip mode and writes again only the lines of the
    keys it changes, so quotes, spacing, comments and key order stay as written.
    A list that is already inline is not touched, and nested lists are never
    flattened: a block list that holds lists becomes inline with the same nesting.
    This keeps frontmatter compact, which is important for coding agents that load
    only the first *n* lines of a file.

    The list-of-mapping fields (``sources``, ``verified``, ``parameters``) are
    exempted from inline-forcing so that their block style is preserved for
    readability.

    .. versionchanged:: 0.20.0
        Nested lists are no longer flattened, and unchanged lines keep their bytes.

    Args:
        text:
            Full markdown file content.

    Returns:
        The full text with inline lists, or ``None`` when no frontmatter block is
        present.

    Examples:
        >>> from okf_schema.formatter import lint_frontmatter
        >>> text = "---\ntags:\n  - alpha\n  - beta\n---\nBody\n"
        >>> linted = lint_frontmatter(text)
        >>> linted.splitlines()[1]
        'tags: [alpha, beta]'
    """
    # These list-of-mapping fields stay block-style for readability.
    _list_of_mapping_fields = frozenset({"sources", "verified", "parameters"})

    fm_text, _ = extract_frontmatter(text)
    if fm_text is None:
        return None

    y = make_yaml()
    data = _load_round_trip(y, fm_text)
    if data is None or not isinstance(data, dict):
        return text
    before = y.load(fm_text)

    # Migrate deprecated OKF 0.1 provenance without inventing an actor. Keep
    # the value and key position stable so the rewrite remains mechanical.
    _migrate_legacy_timestamp(data)

    for key in list(data.keys()):
        value = data[key]
        if key in _list_of_mapping_fields:
            continue
        # Only set flow style on lists (CommentedSeq), not on block-mapped dicts
        if (
            isinstance(value, CommentedSeq)
            and hasattr(value, "fa")
            and hasattr(value.fa, "set_flow_style")
            and value.fa.flow_style() is False
        ):
            value.fa.set_flow_style()

    return _fix_whitespace(rewrite_frontmatter(text, fm_text, before, data, y))


def _update_frontmatter_links(
    text: str,
    outgoing: list[str],
    incoming: list[str],
) -> str | None:
    """Update frontmatter with ``links`` and ``backlinks`` fields.

    Injects or updates the ``links`` (outgoing) and ``backlinks``
    (incoming) fields in the frontmatter based on the provided lists.
    Empty lists are still written so that the frontmatter accurately
    reflects the current state.

    Args:
        text:
            Full markdown file content.
        outgoing:
            List of bundle-relative paths this concept links to.
        incoming:
            List of bundle-relative paths that link to this concept.

    Returns:
        The full text with updated link fields, or ``None`` when no
        frontmatter block is present.
    """
    fm_text, body = extract_frontmatter(text)
    if fm_text is None:
        return None

    y = make_yaml()
    data = _load_round_trip(y, fm_text)
    if data is None or not isinstance(data, dict):
        return text
    before = y.load(fm_text)

    # Update links (outgoing)
    existing_links = data.get("links")
    if existing_links != outgoing:
        links_seq = CommentedSeq(outgoing)
        links_seq.fa.set_flow_style()
        data["links"] = links_seq

    # Update backlinks (incoming)
    existing_backlinks = data.get("backlinks")
    if existing_backlinks != incoming:
        backlinks_seq = CommentedSeq(incoming)
        backlinks_seq.fa.set_flow_style()
        data["backlinks"] = backlinks_seq

    return _fix_whitespace(rewrite_frontmatter(text, fm_text, before, data, y))


# @implements_req SwRS-OKFSCHEMA-OKFKB-006
def _update_frontmatter_derivations(
    text: str,
    expected: list[str],
) -> str | None:
    """Materialize computed ``derives_to`` values and their ownership comment."""
    fm_text, body = extract_frontmatter(text)
    if fm_text is None:
        return None

    y = make_yaml()
    data = _load_round_trip(y, fm_text)
    if data is None or not isinstance(data, CommentedMap):
        return text
    before = y.load(fm_text)

    has_ownership_comment = f"# {DERIVATION_COMMENT}\nderives_to:" in fm_text
    derives_to = CommentedSeq(expected)
    derives_to.fa.set_flow_style()
    if "derives_to" in data:
        data["derives_to"] = derives_to
    else:
        insert_at = list(data).index("derived_from") + 1 if "derived_from" in data else len(data)
        data.insert(insert_at, "derives_to", derives_to)
    if not has_ownership_comment:
        data.yaml_set_comment_before_after_key("derives_to", before=DERIVATION_COMMENT)

    force = () if has_ownership_comment else ("derives_to",)
    return _fix_whitespace(rewrite_frontmatter(text, fm_text, before, data, y, force=force))


def format_file(
    path: Path,
    check: bool = False,
    diff: bool = False,
) -> bool:
    r"""Format a single OKF concept file.

    Args:
        path:
            Path to the markdown file.
        check:
            If ``True``, do not modify the file; only report whether
            changes would be needed.
        diff:
            If ``True``, do not modify the file; only report whether
            changes would be needed (the actual diff is produced by
            :func:`format_bundle`).

    Returns:
        ``True`` if the file needed formatting changes.

    .. versionchanged:: 0.23.0
        A file that is not UTF-8, or that holds a value that cannot be read, is
        left as it is and gives ``False``.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from pathlib import Path
        >>> with TemporaryDirectory() as directory:
        ...     path = Path(directory) / "concept.md"
        ...     _ = path.write_text("Body\n")
        ...     format_file(path, check=True, diff=False)
        False
    """
    text = decode_file(path)
    if isinstance(text, Undecodable):
        return False
    result = format_frontmatter(text)
    if result is None or result == text:
        return False

    if not check and not diff:
        write_text_keeping_newlines(path, result)

    return True


# @implements_req SwRS-OKFSCHEMA-CORE-003
def format_bundle(
    bundle: Path,
    check: bool = False,
    diff: bool = False,
) -> list[FormattedResult]:
    """Format all concept files in an OKF bundle.

    Args:
        bundle:
            Root directory of the OKF bundle.
        check:
            If ``True``, do not modify any files.
        diff:
            If ``True``, include a unified diff string in each
            :class:`FormattedResult` without modifying files.

    Returns:
        A list of results, one per markdown file found in the bundle.

    .. versionchanged:: 0.23.0
        A file that is not UTF-8, or that holds a value that cannot be read, is
        given as not changed instead of raising.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from pathlib import Path
        >>> with TemporaryDirectory() as directory:
        ...     format_bundle(Path(directory), check=True, diff=True)
        []
    """
    ensure_self_contained(bundle)
    results: list[FormattedResult] = []
    for path in collect_markdown_files(bundle):
        if path.name not in RESERVED_FILES and not is_concept_file(path):
            results.append(FormattedResult(path=path, changed=False))  # not a concept
            continue
        text = decode_file(path)
        if isinstance(text, Undecodable):
            results.append(FormattedResult(path=path, changed=False))
            continue
        original = text
        formatted = format_frontmatter(text)

        if formatted is None or formatted == original:
            results.append(FormattedResult(path=path, changed=False))
            continue

        diff_str: str | None = None
        if diff:
            diff_str = "".join(
                difflib.unified_diff(
                    original.splitlines(keepends=True),
                    formatted.splitlines(keepends=True),
                    fromfile=str(path),
                    tofile=str(path),
                )
            )

        if not check and not diff:
            write_text_keeping_newlines(path, formatted)

        results.append(FormattedResult(path=path, changed=True, diff=diff_str))

    return results


def lint_bundle(
    bundle: Path,
    check: bool = False,
    diff: bool = False,
    links: bool = False,
    projection: bool = True,
) -> list[FormattedResult]:
    """Lint all concept files in an OKF bundle (convert block lists to inline).

    .. versionchanged:: 0.17.0
        Apply the projections declared by the bundle schemas (``link-projection``
        Links sections and ``x-okf-status-projection`` status) unless
        *projection* is ``False``. The ``links`` body scan skips the generated
        Links section.

    .. versionchanged:: 0.23.0
        A file that is not UTF-8, or that holds a value that cannot be read, is
        left as written and given as not changed instead of raising. The other
        files are linted without it.

    Args:
        bundle:
            Root directory of the OKF bundle.
        check:
            If ``True``, do not modify any files.
        diff:
            If ``True``, include a unified diff string in each
            :class:`FormattedResult` without modifying files.
        links:
            If ``True``, also update ``links`` and ``backlinks``
            frontmatter fields based on markdown body content.
        projection:
            If ``True``, maintain the OKF projections declared in ``_schema/``.

    Returns:
        A list of results, one per markdown file found in the bundle.

    Raises:
        ProjectionError:
            If a document holds an incomplete or repeated generated Links section.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from pathlib import Path
        >>> with TemporaryDirectory() as directory:
        ...     lint_bundle(Path(directory), check=True, diff=False, links=True)
        []
    """
    ensure_self_contained(bundle)
    # Pre-compute managed graphs when links mode is enabled.
    outgoing_graph: dict[str, list[str]] = {}
    incoming_graph: dict[str, list[str]] = {}
    derivation_graph: dict[str, list[str]] | None = None
    if links:
        outgoing_graph, incoming_graph = build_link_graph(bundle)
    if supports_derivation_graph(bundle):
        derivation_graph = build_derivation_graph(bundle).derives_to
    projector = (
        BundleProjector(bundle, load_schema_database(bundle / "_schema"))
        if projection and (bundle / "_schema").is_dir()
        else None
    )

    results: list[FormattedResult] = []
    for path in collect_markdown_files(bundle):
        if path.name not in RESERVED_FILES and not is_concept_file(path):
            results.append(FormattedResult(path=path, changed=False))  # not a concept
            continue
        text = decode_file(path)
        if isinstance(text, Undecodable):
            results.append(FormattedResult(path=path, changed=False))
            continue
        original = text
        linted = lint_frontmatter(text)

        # Apply link updates if requested
        if links and linted is not None:
            rel = path.relative_to(bundle).as_posix()
            outgoing = outgoing_graph.get(rel, [])
            incoming = incoming_graph.get(rel, [])
            link_updated = _update_frontmatter_links(linted, outgoing, incoming)
            if link_updated is not None:
                linted = link_updated

            if derivation_graph is not None and path.name not in {"index.md", "log.md"}:
                identifier = document_id(path, bundle)
                derivation_updated = _update_frontmatter_derivations(
                    linted, derivation_graph.get(identifier, [])
                )
                if derivation_updated is not None:
                    linted = derivation_updated

        if (
            projector is not None
            and linted is not None
            and path.name not in RESERVED_FILES
            and "_schema" not in path.relative_to(bundle).parts
        ):
            linted = projector.project(path, linted)

        if linted is None or linted == original:
            results.append(FormattedResult(path=path, changed=False))
            continue

        diff_str: str | None = None
        if diff:
            diff_str = "".join(
                difflib.unified_diff(
                    original.splitlines(keepends=True),
                    linted.splitlines(keepends=True),
                    fromfile=str(path),
                    tofile=str(path),
                )
            )

        if not check and not diff:
            write_text_keeping_newlines(path, linted)

        results.append(FormattedResult(path=path, changed=True, diff=diff_str))

    return results
