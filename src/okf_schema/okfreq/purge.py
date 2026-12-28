"""Delete every superseded or deprecated requirement at once, and record its replacement.

.. versionadded:: 0.22.0

A purge removes the files of the requirements that are no longer in force. It is refused
while a requirement that stays, or a marker of the configured source and test directories,
still cites one of them. Each ID joins ``retired_ids``, so its number is never reused, and a
mapping file records what replaces it for ``okfreq trace-compare``.

Building and writing are kept apart:

- :func:`plan_purge` reads the project and returns every change, without writing;
- :func:`apply_purge` writes a plan, checks that no trace evidence was lost, and puts every
  file back on any failure.

A process killed from outside restores nothing; its copies stay in an ``okfreq-purge-*``
folder of the system's temporary folder, and a second purge finishes the work.

Examples:
    >>> from tempfile import TemporaryDirectory
    >>> from okf_schema.okfreq.core import init_requirements
    >>> with TemporaryDirectory() as directory:
    ...     root = init_requirements(Path(directory) / "requirements")
    ...     plan_purge(root).report
    ['No superseded or deprecated requirement to purge.']
"""

from __future__ import annotations

import os
import re
from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote

from ruamel.yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from okf_schema._internal.utils import resolve_path_value
from okf_schema._internal.yaml import extract_frontmatter
from okf_schema.okfreq.core import (
    RequirementError,
    _config_with_retired,
    _listed_ids,
    _marker_pattern,
    _scanned_directories,
    _tier_schemas,
    _with_log_entry,
    lifecycle_field,
    load_config,
    load_requirements,
    marker_scan,
    natural_key,
    project_path,
    requirement_projector,
    tiers_path,
)
from okf_schema.okfreq.move import (
    _GENERATED_RELATIONS,
    _LINE_BREAK,
    _all_or_nothing,
    _any_case,
    _apply,
    _as_scanned,
    _Change,
    _check,
    _cited,
    _counted,
    _create,
    _decode,
    _destinations,
    _Edit,
    _encode,
    _id_regex,
    _key,
    _make_folders,
    _mapping_bytes,
    _mapping_target,
    _newline,
    _not_scanned,
    _real,
    _remove,
    _Requirements,
    _scalar,
    _shown,
    _Text,
    _today,
    _universal,
    _within,
    _write,
)
from okf_schema.projection import BundleProjector, ProjectionError, _links_span

# @implements_req SwRS-OKFSCHEMA-OKFREQ-025

__all__ = [
    "PurgeFailedError",
    "PurgePlan",
    "Purged",
    "apply_purge",
    "plan_purge",
]

#: The lifecycle values that a purge deletes. ``archived`` and any other value stay.
_PURGED = ("superseded", "deprecated")

#: The blanks, line ends and comments that may stand between the parts of a flow list.
_FLOW_BLANKS = re.compile(r"(?:\s|#[^\r\n]*)*")
#: What may follow an item that ends its line: its comma and a comment.
_ITEM_LINE_END = re.compile(r"[ \t]*(,)?[ \t]*(?:#[^\r\n]*)?\r?\n")


class PurgeFailedError(RequirementError):
    """A purge that failed while writing; the message says what was put back.

    .. versionadded:: 0.22.0
    """


@dataclass(frozen=True)
class Purged:
    """One requirement to delete.

    .. versionadded:: 0.22.0

    ``replacement`` is the requirement in force at the end of the ``superseded_by`` chain,
    ``None`` when there is none. ``others`` holds the IDs of ``replaced_by`` as written.
    """

    identifier: str
    lifecycle: str
    file: Path
    replacement: str | None = None
    others: tuple[str, ...] = ()


@dataclass
class PurgePlan:
    """Every change of a purge, built by :func:`plan_purge` before anything is written.

    .. versionadded:: 0.22.0

    ``changes`` holds the new bytes of the existing files to rewrite, ``created`` those of
    the new files and ``removed`` the files to delete. ``report`` is the preview, without
    its closing line. A plan with nothing to purge holds no file at all.
    """

    root: Path
    project: Path
    purged: list[Purged] = field(default_factory=list)
    mapping_file: Path = field(default_factory=Path)
    mapping_label: str = ""
    changes: dict[Path, _Change] = field(default_factory=dict)
    created: dict[Path, _Change] = field(default_factory=dict)
    removed: list[Path] = field(default_factory=list)
    report: list[str] = field(default_factory=list)

    @property
    def mapping(self) -> dict[str, str | None]:
        """Old ID to its replacement or ``None``, in the natural order of the IDs."""
        return {item.identifier: item.replacement for item in self.purged}


_Documents = dict[str, tuple[Path, dict[str, Any], str]]


# --- what to delete -------------------------------------------------------------------------------


def _scope_name(config: dict[str, Any], requirements: _Documents, scope: str) -> str:
    """Return *scope* as ``config.yml`` writes it, else as the requirements do."""
    scopes = config.get("scopes")
    configured = [str(name) for name in scopes] if isinstance(scopes, dict) else []
    known = {name.casefold() for name in configured}
    carried = sorted(
        {str(data["scope"]) for _, data, _ in requirements.values() if data.get("scope")},
        key=natural_key,
    )
    for name in [*configured, *carried]:
        if name.casefold() == scope.casefold():
            return name
    message = f"unknown scope: {scope}; config.yml has: {', '.join(configured) or 'none'}"
    others = [name for name in carried if name.casefold() not in known]
    if others:
        message += f"; requirements also have: {', '.join(others)}"
    raise RequirementError(message)


def _replacement_of(
    identifier: str,
    requirements: _Documents,
    by_path: dict[str, str],
    retired: set[str],
    lifecycle_key: str,
    tiers: Path,
) -> tuple[str | None, str | None]:
    """Follow ``superseded_by`` to the requirement in force.

    Returns:
        ``(replacement, problem)``: the replacement is ``None`` when the chain ends on a
        deprecated or an already purged requirement, the problem when the chain is broken.
    """
    seen = [identifier]
    while True:
        current = seen[-1]
        file, data, _ = requirements[current]
        state = data.get(lifecycle_key)
        if state == "deprecated":
            return None, None
        if state != "superseded":
            return current, None
        value = data.get("superseded_by")
        target = (
            resolve_path_value(value, file, tiers)
            if isinstance(value, str) and value.strip()
            else None
        )
        following = None if target is None else by_path.get(_key(target))
        if following is None:
            # A purge that was killed: the file is gone and its ID is retired.
            gone = "" if target is None or os.path.exists(target) else target.name
            if PurePosixPath(unquote(gone)).stem in retired:
                return None, None
            return None, (
                f"{current} is superseded, but superseded_by names no requirement: "
                "correct it first (okfreq validate)."
            )
        if following in seen:
            loop = seen[seen.index(following) :]
            pivot = loop.index(min(loop, key=natural_key))
            ring = loop[pivot:] + loop[:pivot]
            return None, f"supersession cycle {' -> '.join([*ring, ring[0]])}: correct it first."
        seen.append(following)


# --- what cites it --------------------------------------------------------------------------------


def _marked(
    root: Path,
    config: dict[str, Any],
    project: Path,
    identifiers: set[str],
    existing: Iterable[str],
    known: dict[str, _Text],
) -> tuple[dict[str, list[str]], list[tuple[str, int, str]], list[str]]:
    """Return the markers that name one of *identifiers*, and what the scan does not see.

    Every configured keyword counts, in source and in test folders alike. The scanned files
    join *known*, so that they are read once.

    Returns:
        ``file:line`` of the markers of each ID; then, with a case-insensitive
        ``markers.id_pattern``, the markers outside the bundle that name one in another letter
        case and are none of *existing*; then the warnings of the folders not scanned.
    """
    pattern = _marker_pattern(config)
    found: dict[str, set[tuple[str, int]]] = {}
    folded = {item.casefold() for item in identifiers} if _any_case(config) else set()
    exact = set(existing)
    respelled: list[tuple[str, int, str]] = []
    bundle = _real(root)
    warnings: list[str | None] = []
    seen: set[str] = set()
    for _, _, files, warning in _scanned_directories(config, project):
        warnings.append(warning)
        for file in files:
            real = _real(file)
            if real in seen:
                continue
            seen.add(real)
            text = _decode(file.read_bytes())
            if "\0" not in text:
                known.setdefault(real, _Text(text, [], [], file))
            view, _ = _as_scanned(text)
            for match in pattern.finditer(view):
                identifier = match["identifier"]
                blocking = identifier in identifiers
                if not blocking and (
                    identifier.casefold() not in folded
                    or identifier in exact
                    or _within(real, bundle)  # the citations of the bundle are read apart
                ):
                    continue
                name = _shown(file, project)
                line = view.count("\n", 0, match.start("identifier")) + 1
                if blocking:
                    found.setdefault(identifier, set()).add((name, line))
                else:
                    respelled.append((name, line, identifier))
    markers = {
        identifier: [f"{name}:{line}" for name, line in sorted(places)]
        for identifier, places in found.items()
    }
    return markers, respelled, _not_scanned(warnings)


def _field_at(node: Node | None, position: int) -> str:
    """Return the top-level frontmatter key whose value holds *position* of the file."""
    if isinstance(node, MappingNode):
        for key, value in node.value:
            if 3 + key.start_mark.index <= position < 3 + value.end_mark.index:
                return str(key.value)
    return "frontmatter"


def _citations(
    edits: list[_Edit], node: Node | None, view: str, body_start: int
) -> list[tuple[str, str]]:
    """Return ``(purged ID, where)`` for each place of a requirement that cites one."""
    starts = [0, *(match.end() for match in _LINE_BREAK.finditer(view))]
    found: dict[tuple[str, str], None] = {}
    for edit in sorted(edits, key=lambda item: item.start):
        if not edit.authored:
            continue
        if edit.start >= body_start:
            where = f"body, line {bisect_right(starts, edit.start)}"
        else:
            where = _field_at(node, edit.start)
        for old in edit.olds:
            found[old, where] = None
    return list(found)


# --- the requirements that stay -------------------------------------------------------------------


def _flow_item_cuts(
    flow: str, start: int, end: int, previous_end: int | None
) -> list[tuple[int, int]]:
    """Return the spans of *flow* that leave with the item at ``flow[start:end]``."""
    following = _FLOW_BLANKS.match(flow, end)
    assert following is not None  # it matches the empty text too
    comma = following.end() if flow.startswith(",", following.end()) else None
    line = flow.rfind("\n", 0, start) + 1
    line_end = _ITEM_LINE_END.match(flow, end)
    leading = flow[line:start].strip()
    if line_end and not leading and (comma is None or line_end[1]):
        # Alone on its line: the line leaves, as in a block list.
        return [(line, line_end.end())]
    if line_end and leading == ",":
        # Alone with a leading comma: the line leaves too, so that no comma stays alone.
        rest = _FLOW_BLANKS.match(flow, line_end.end())
        assert rest is not None  # it matches the empty text too
        if not line_end[1] or flow.startswith("]", rest.end()):
            return [(line, line_end.end())]
        # It ends with a comma too: the leading one then separates what follows, so blank
        # lines leave with the item.
        return [(start, len(flow) - len(flow[line_end.end() :].lstrip()))]
    if comma is None:
        if previous_end is not None:
            blanks = _FLOW_BLANKS.match(flow, previous_end)
            assert blanks is not None
            before = blanks.end()  # the comma after the previous item
            if not flow[before + 1 : start].strip(" \t"):
                return [(before, end)]
        # A comma of an earlier line stays, as a trailing comma.
        return [(start, end)]
    after = len(flow) - len(flow[comma + 1 :].lstrip(" \t"))
    if flow[end:comma].strip(" \t"):
        return [(start, end), (comma, after)]
    if flow[after] in "\r\n#":
        return [(len(flow[:start].rstrip(" \t")), comma + 1)]
    return [(start, after)]


def _flow_edits(text: str, node: SequenceNode, gone: list[int]) -> list[_Edit]:
    """Return the deletions that take the items *gone* out of the flow list *node*.

    Nothing is written again: the layout, the comments and the line ends of the rest stay.
    """
    offset = 3 + node.start_mark.index
    flow = text[offset : 3 + node.end_mark.index]
    spans = [
        (3 + item.start_mark.index - offset, 3 + item.end_mark.index - offset)
        for item in node.value
    ]
    kept = list(range(len(flow)))  # the positions that stay
    rest = flow
    # From the last item: a cut never moves what stands before the item.
    for index in reversed(gone):
        previous_end = spans[index - 1][1] if index else None
        for low, high in sorted(_flow_item_cuts(rest, *spans[index], previous_end), reverse=True):
            del kept[low:high]
            rest = rest[:low] + rest[high:]
    if len(gone) == len(spans) and "#" not in rest:
        return [_Edit(offset, offset + len(flow), "[]", authored=False)]
    staying = set(kept)
    at = 0
    for line in flow.splitlines(keepends=True):
        positions = range(at, at + len(line))
        at += len(line)
        # A line that a cut left blank leaves too.
        if line.strip() and not any(flow[i].strip() for i in positions if i in staying):
            staying.difference_update(positions)
    edits: list[_Edit] = []
    at = 0
    for position in [*sorted(staying), len(flow)]:
        if position > at:
            edits.append(_Edit(offset + at, offset + position, "", authored=False))
        at = position + 1
    return edits


def _list_edits(text: str, node: Node | None, identifiers: set[str]) -> list[_Edit]:
    """Return the edits that take *identifiers* out of ``derived_by`` and ``supersedes``.

    An emptied list stays ``[]``; the rest keeps the way it is written, comments included.
    """

    def gone(item: Node) -> bool:
        return isinstance(item, ScalarNode) and item.value in identifiers

    edits: list[_Edit] = []
    if not isinstance(node, MappingNode):
        return edits
    for key, value in node.value:
        if getattr(key, "value", None) not in _GENERATED_RELATIONS:
            continue
        start, end = 3 + value.start_mark.index, 3 + value.end_mark.index
        if not isinstance(value, SequenceNode):
            if gone(value):
                edits.append(_Edit(start, end, "[]", authored=False))
            continue
        kept = [item for item in value.value if not gone(item)]
        if len(kept) == len(value.value):
            continue
        if value.flow_style:
            positions = [index for index, item in enumerate(value.value) if gone(item)]
            edits += _flow_edits(text, value, positions)
            continue
        if not kept:
            after_colon = text.index(":", 3 + key.end_mark.index) + 1
            edits.append(_Edit(after_colon, after_colon, " []", authored=False))
        for item in value.value:
            if gone(item):
                dash = text.rfind("-", 0, 3 + item.start_mark.index)
                line = text.rfind("\n", 0, dash) + 1
                after = text.find("\n", 3 + item.end_mark.index) + 1
                edits.append(_Edit(line, after, "", authored=False))
    return edits


def _with_links_of(projector: BundleProjector, file: Path, text: str) -> str:
    """Return *text* with its generated Links section written again, and nothing else."""
    newline = _newline(text)
    plain = _universal(text).replace("\r\n", "\n")
    _, projected = extract_frontmatter(projector.project(file, plain))
    span = _links_span(projected)
    block = "" if span is None else projected[span[0] : span[1]].replace("\n", newline)
    _, body = extract_frontmatter(_universal(text))
    body_start = len(text) - len(body)
    current = _links_span(body)
    assert current is not None  # the caller checked
    head = text[: body_start + current[0]]
    tail = text[body_start + current[1] :]
    if block:
        return head + block + tail
    rest = tail.lstrip("\r\n")
    return head.rstrip("\r\n") + newline + (newline + rest if rest else "")


# --- the plan -------------------------------------------------------------------------------------


def _mapping_content(path: Path, purged: list[Purged]) -> bytes:
    """Return the mapping file: JSON, or YAML that names the other replacements in comments."""
    if path.name.lower().endswith(".json"):
        return _mapping_bytes(path, {item.identifier: item.replacement for item in purged})
    lines = []
    for item in purged:
        value = "null" if item.replacement is None else _scalar(item.replacement, None)
        others = " ".join(", ".join(item.others).split())
        comment = f"  # also replaced by {others}" if others else ""
        lines.append(f"{_scalar(item.identifier, None)}: {value}{comment}\n")
    return "".join(lines).encode("utf-8")


def _totals(purged: list[Purged]) -> str:
    counts = {state: sum(item.lifecycle == state for item in purged) for state in _PURGED}
    return f"{counts['superseded']} superseded, {counts['deprecated']} deprecated"


def _report(
    plan: PurgePlan,
    where: str,
    changed: list[str],
    cited: list[tuple[str, int, str]],
    log_links: int,
    warnings: list[str],
) -> list[str]:
    lines = [
        f"To purge: {_counted(len(plan.purged), 'requirement')} ({_totals(plan.purged)}), {where}"
    ]
    for item in plan.purged:
        if item.lifecycle == "deprecated":
            state = "deprecated, no replacement"
        else:
            now = f"now {item.replacement}" if item.replacement else "no replacement in force"
            state = f"superseded, {now}"
            if item.others:
                state += f", also replaced by {', '.join(item.others)}"
        lines.append(f"  {item.identifier} ({state}): {_shown(item.file, plan.project)}")
    lines.append(f"Requirements whose generated fields change: {len(changed)}")
    lines.extend(f"  {name}" for name in sorted(changed, key=natural_key))
    lines.extend(warnings)
    lines.append(f"Cited elsewhere, not changed: {len(cited)}")
    lines.extend(f"  {name}:{line}: {identifier}" for name, line, identifier in cited)
    if log_links:
        lines.append(
            f"tiers/log.md keeps {_counted(log_links, 'link')} to the old files; "
            "okfreq validate reports them as W2 warnings."
        )
    return lines


def plan_purge(
    root: Path,
    *,
    scope: str | None = None,
    mapping_file: str | os.PathLike[str] | None = None,
) -> PurgePlan:
    """Build every change of a purge, reading only.

    .. versionadded:: 0.22.0

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.
        The report names the folders outside the project, which are not scanned, and with a
        case-insensitive ``markers.id_pattern`` lists the purged IDs in another letter case.
        No line with only a comma is left in a list with leading commas.

    Args:
        root:
            The bundle root.
        scope:
            Purge the requirements of this scope only; ``None`` for every scope.
        mapping_file:
            Where to write the mapping instead of ``<root>/mappings/``.

    Returns:
        The plan, whose ``report`` is the preview. With nothing to purge, the report is
        the one line that says so.

    Raises:
        RequirementError:
            If the purge is refused; the message holds every problem, one per line.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.okfreq.core import init_requirements
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     plan_purge(root, scope="ui")
        Traceback (most recent call last):
        ...
        okf_schema.okfreq.core.RequirementError: unknown scope: ui; config.yml has: default
    """
    root = Path(os.path.abspath(root))
    config = load_config(root)
    project, tiers = project_path(root), tiers_path(root)
    requirements = load_requirements(root)
    plan = PurgePlan(root, project)
    mapping_refusal = (
        [f"{os.fspath(mapping_file)} already exists; choose another name."]
        if mapping_file is not None and os.path.lexists(mapping_file)
        else []
    )
    name = None
    if scope is not None:
        try:
            name = _scope_name(config, requirements, scope)
        except RequirementError as exc:
            raise RequirementError("\n".join([str(exc), *mapping_refusal])) from exc

    lifecycle_key = lifecycle_field(config)
    selected = sorted(
        (
            identifier
            for identifier, (_, data, _) in requirements.items()
            if data.get(lifecycle_key) in _PURGED
            and (name is None or str(data.get("scope", "")).casefold() == name.casefold())
        ),
        key=natural_key,
    )
    if not selected:
        within = "" if name is None else f" in scope {name}"
        plan.report = [f"No superseded or deprecated requirement to purge{within}."]
        return plan
    plan.mapping_file, plan.mapping_label = _mapping_target(root, mapping_file, "purge")

    by_path = {_key(file): identifier for identifier, (file, _, _) in requirements.items()}
    retired = set(config["retired_ids"])
    broken: list[str] = []
    for identifier in selected:
        file, data, _ = requirements[identifier]
        replacement, problem = _replacement_of(
            identifier, requirements, by_path, retired, lifecycle_key, tiers
        )
        if problem:
            broken.append(problem)
        state = str(data.get(lifecycle_key))
        others = tuple(_listed_ids(data.get("replaced_by"))) if state == "superseded" else ()
        plan.purged.append(Purged(identifier, state, file, replacement, others))

    purged = set(selected)
    pattern = _id_regex(purged)
    known: dict[str, _Text] = {}
    markers, respelled, warnings = _marked(root, config, project, purged, requirements, known)
    # The rewriting of a move finds every citation: each purged file gets a target that no
    # text names, so that every way of writing it is an edit. Nothing is written from them.
    context = _Requirements(
        root,
        project,
        tiers,
        {identifier: identifier for identifier in purged},
        pattern,
        _id_regex(purged, escapes=True),
        {
            _key(item.file): (item.identifier, item.file.with_name(f"purged~{item.file.name}"))
            for item in plan.purged
        },
        _tier_schemas(root),
    )
    projector = requirement_projector(root, config)
    cites: dict[str, list[str]] = {}
    changed: list[str] = []
    problems: list[str] = []
    # The files to write or delete, to check that none of them leaves the project.
    written: list[Path] = []

    for identifier, (file, data, _) in sorted(
        requirements.items(), key=lambda entry: natural_key(entry[0])
    ):
        text = _decode(file.read_bytes())
        if identifier in purged:
            continue
        # Read with LF for a lone CR, as load_requirements did; the positions are the same.
        view = _universal(text)
        _, body = extract_frontmatter(view)
        body_start = len(view) - len(body)
        try:
            relative = _links_span(body)
        except ProjectionError as exc:
            problems.append(f"{file}: {exc}")
            continue
        links = None if relative is None else (body_start + relative[0], body_start + relative[1])
        edits, _, node = context.frontmatter_edits(view, data, file, file)
        edits += context.body_edits(view, body_start, links, file, file)
        for old, place in _citations(edits, node, view, body_start):
            cites.setdefault(old, []).append(f"{identifier} ({place})")
        known[_real(file)] = _Text(text, edits, [], file)

        lists = _list_edits(view, node, purged)
        stale = links is not None and pattern.search(view, links[0], links[1]) is not None
        if not (lists or stale):
            continue
        result = _apply(text, lists)
        if links is not None:
            try:
                result = _with_links_of(projector, file, result)
            except ProjectionError as exc:
                problems.append(f"{file}: {exc}")
                continue
        if result == text:
            continue
        plan.changes[Path(os.path.realpath(file))] = _Change("requirement", _encode(result))
        changed.append(_shown(file, project))
        written.append(file)

    for item in plan.purged:
        now = f"now {item.replacement}" if item.replacement else "no replacement"
        lead = f"cannot purge {item.identifier} ({now}):"
        if item.identifier in cites:
            problems.append(f"{lead} cited by {', '.join(cites[item.identifier])}")
        if item.identifier in markers:
            problems.append(f"{lead} markers in {', '.join(markers[item.identifier])}")
    problems += dict.fromkeys(broken)
    problems += mapping_refusal

    config_file = root / "config.yml"
    log_file = tiers / "log.md"
    settings = _config_with_retired(root, selected)
    if settings is not None:
        # Read with universal newlines, written with those of the file.
        settings = settings.replace("\n", _newline(_decode(config_file.read_bytes())))
        plan.changes[Path(os.path.realpath(config_file))] = _Change(
            "settings", settings.encode("utf-8")
        )
        written.append(config_file)

    plan.created[plan.mapping_file] = _Change(
        "mapping", _mapping_content(plan.mapping_file, plan.purged)
    )
    if mapping_file is None:
        written.append(plan.mapping_file)

    log_text = _decode(log_file.read_bytes()) if log_file.is_file() else None
    log_links = 0
    if log_text is not None:
        for _, match, group, _ in _destinations(_universal(log_text)):
            found = context.path_value(match[group], "link", log_file, log_file)
            log_links += found is not None and found[1] is not None
    where = "all scopes" if name is None else f"scope {name}"
    mapping_name = (
        _shown(plan.mapping_file, project)
        if _within(_real(plan.mapping_file), _real(project))
        else plan.mapping_label
    )
    entry = (
        f"- Purged {_counted(len(plan.purged), 'retired requirement')} ({where}): "
        f"{_totals(plan.purged)}. Their numbers are never reused. "
        f"Old ID to replacement: `{mapping_name}`."
    )
    log_change = _Change("log", _encode(_with_log_entry(log_text, _today(), [entry])))
    if log_text is None:
        plan.created[log_file] = log_change
    else:
        plan.changes[Path(os.path.realpath(log_file))] = log_change
    written.append(log_file)

    plan.removed = [item.file for item in plan.purged]
    written += plan.removed
    inside = _real(project)
    problems += [
        f"{shown} leaves the project; it is not changed."
        for shown in sorted(
            {_shown(path, project) for path in written if not _within(_real(path), inside)}
        )
    ]
    if problems:
        raise RequirementError("\n".join(problems))
    cited = _cited(
        plan,
        _id_regex(purged, escapes=True, any_case=_any_case(config)),
        known,
        plan.removed,
        others=frozenset(requirements).difference(purged),
        found=respelled,
    )
    plan.report = _report(plan, where, changed, cited, log_links, warnings)
    return plan


# --- writing --------------------------------------------------------------------------------------


def apply_purge(plan: PurgePlan) -> list[str]:
    """Write a plan, check that no trace evidence was lost, and undo everything on failure.

    .. versionadded:: 0.22.0

    Copies of the files to change or delete go to an ``okfreq-purge-*`` folder of the
    system's temporary folder first. The folder is removed once the project is whole.

    .. versionchanged:: 0.23.0
        A folder of copies that cannot be removed adds one warning on standard error and
        changes neither the result nor the failure.

    Args:
        plan:
            The plan of :func:`plan_purge`.

    Returns:
        The closing lines of the result: the trace check, the mapping file and what to
        run. None for a plan with nothing to purge, which writes nothing.

    Raises:
        PurgeFailedError:
            If a write, a deletion or the check fails, or the purge is interrupted. Every
            file has its former content again, unless the message lists it with its copy.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.okfreq.core import init_requirements
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     apply_purge(plan_purge(root))
        []
    """
    if not plan.purged:
        return []
    before = marker_scan(plan.root)["marker_counts"]

    def write(created: list[Path], folders: list[Path]) -> str:
        def changes(step: str) -> None:
            for path, change in plan.changes.items():
                if change.step == step:
                    _write(step, path, change.data)

        def creations(step: str) -> None:
            for path, change in plan.created.items():
                if change.step == step:
                    _make_folders(path.parent, folders)
                    _create(step, path, change.data, created)

        # The retired IDs and the mapping are on disk before any file is deleted.
        changes("settings")
        creations("mapping")
        changes("requirement")
        changes("log")
        creations("log")
        for path in plan.removed:
            _remove(path)
        return _check(plan, before)

    summary = _all_or_nothing(
        plan.project,
        [*plan.changes, *plan.removed],
        write,
        prefix="okfreq-purge-",
        failure=PurgeFailedError,
    )
    return [
        f"Purged {_counted(len(plan.purged), 'requirement')}. Trace check: {summary}",
        f"Mapping: {plan.mapping_label}",
        "Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.",
    ]
