"""Explain how to migrate a ``superseded_by`` list to OKF 0.3 (W23, okfreq).

OKF 0.3 gives ``superseded_by`` one path, the main replacement of a document.
OKF-KB adds ``replaced_by``, a list of the others. A document written for 0.2
holds a list in ``superseded_by``; the tool does not choose the main item, the
agent that migrates does. This module builds the text that lets it choose:
for each item of the list, what it is, and the two fields to paste if it is
the main one.

The validator and okfreq share the text, each with its own way of finding an
item (a file in the bundle, a requirement ID).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from okf_schema._internal.utils import (
    collect_concept_files,
    path_exists,
    resolve_path_value,
    root_relative,
)
from okf_schema._internal.yaml import extract_frontmatter, load_frontmatter

#: Text every W23 message about a list starts with, so that okfreq can tell it apart.
LIST_MARKER = "superseded_by is a list"

#: The ``properties`` a project schema needs for the OKF 0.3 form.
SCHEMA_PROPERTIES = (
    "superseded_by: {type: string}\nreplaced_by: {type: array, items: {type: string}}"
)


@dataclass(frozen=True)
class Candidate:
    """A document an item of the list stands for.

    Attributes:
        path:
            The path to write in ``superseded_by``, in the ``/`` form.
        title:
            Its title, or an empty string.
        description:
            Its description, or an empty string.
        state:
            Its states, such as ``status: deprecated``, joined by commas.
    """

    path: str
    title: str = ""
    description: str = ""
    state: str = ""


@dataclass(frozen=True)
class Match:
    """What an item of the list resolved to.

    Attributes:
        candidate:
            The document found, ``None`` when there is none or several.
        problem:
            ``None`` when found, else why the item is not usable.
    """

    candidate: Candidate | None = None
    problem: str | None = None
    extras: list[str] = field(default_factory=list)


Lookup = Callable[[str], Match]


def slash_path(relative: str) -> str:
    """Return *relative* (a path from the bundle root) in the ``/`` form of a path field.

    Examples:
        >>> slash_path("a dir/b.md")
        '/a%20dir/b.md'
    """
    return "/" + quote(relative, safe="/", errors=sys.getfilesystemencodeerrors())


def describe(frontmatter: dict, path: str) -> Candidate:
    """Return the :class:`Candidate` of a document with *frontmatter*, written at *path*."""
    states = [
        f"{name}: {frontmatter[name]}"
        for name in ("status", "kb_status", "req_lifecycle")
        if frontmatter.get(name) not in (None, "")
    ]
    return Candidate(
        path=path,
        title=str(frontmatter.get("title") or ""),
        description=" ".join(str(frontmatter.get("description") or "").split()),
        state=", ".join(states),
    )


def _frontmatter_of(path: Path) -> dict:
    try:
        fm_text, _body = extract_frontmatter(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return {}
    loaded = load_frontmatter(fm_text) if fm_text is not None else None
    return dict(loaded) if isinstance(loaded, dict) else {}


def bundle_lookup(source: Path, bundle_root: Path) -> Lookup:
    """Return the lookup of the items of a list written in *source*, a file of a bundle.

    An item is tried as a path, as a path without ``.md``, then as a file name
    without ``.md`` among the concepts of the bundle.
    """
    concepts: list[Path] | None = None

    def lookup(item: str) -> Match:
        nonlocal concepts
        text = item.strip()
        names = [text] if text.lower().endswith(".md") else [text, text + ".md"]
        for name in names:
            for from_root in (False, True):
                found = resolve_path_value(name, source, bundle_root, from_root=from_root)
                if found is not None and path_exists(found) and found.is_file():
                    relative = root_relative(found, bundle_root)
                    return Match(describe(_frontmatter_of(found), slash_path(relative)))
        if "/" in text or "\\" in text:
            return Match(problem="matches no file in the bundle")
        if concepts is None:
            try:
                concepts = list(collect_concept_files(bundle_root))
            except OSError:
                concepts = []
        stem = text[:-3] if text.lower().endswith(".md") else text
        hits = [path for path in concepts if path.stem == stem]
        if len(hits) == 1:
            relative = root_relative(hits[0], bundle_root)
            return Match(describe(_frontmatter_of(hits[0]), slash_path(relative)))
        if hits:
            found_paths = [slash_path(root_relative(hit, bundle_root)) for hit in hits]
            return Match(problem="matches several files", extras=found_paths)
        return Match(problem="matches no file in the bundle")

    return lookup


def list_message(
    path: Path,
    items: list[object],
    lookup: Lookup | None,
    *,
    schema_hint: str = "",
    subject: str = "File",
    lead: str | None = None,
) -> str:
    """Return the message that tells how to replace a ``superseded_by`` list.

    Args:
        path:
            The file that holds the list.
        items:
            The items as written.
        lookup:
            Finds what an item stands for, ``None`` to look nothing up.
        schema_hint:
            Text about the project's own schema, empty when it is fine.
        subject:
            What the file is called in the message.
        lead:
            What is wrong, when it is not the list itself (an ID in place of a path).
    """
    written = [str(item) for item in items]
    shown = ", ".join(f"'{item}'" for item in written) or "no item"
    lines = [
        f"{subject} '{path}': {lead or f'{LIST_MARKER} ({shown})'}. OKF 0.3 takes a single path "
        "in superseded_by. "
        "Fix: keep one item in superseded_by, written as a path, move the others to "
        "replaced_by, and set 'status: deprecated'. "
        "The order of the old list means nothing and no item is proposed here: choose "
        "the main replacement as the one a reader who follows a link to this document "
        "should land on, because links to this document are rewritten to it."
    ]
    if lookup is None:
        lines.append(
            "Write, with the main replacement's path from the bundle root (starting "
            "with '/'): 'superseded_by: /path/to/main.md'"
            + (
                " and 'replaced_by: [" + ", ".join(written[1:]) + "]' (the other items, "
                "when the first is the main one)."
                if len(written) > 1
                else "."
            )
        )
    for index, item in enumerate(written):
        if lookup is None:
            break
        match = lookup(item)
        others = [other for j, other in enumerate(written) if j != index]
        lines.append(f"  Item [{index}] '{item}':")
        if match.candidate is None:
            reason = match.problem or "matches no file"
            lines.append(f"    {reason}; there is nothing to paste for it.")
            for extra in match.extras:
                lines.append(f"    candidate: {extra}")
            continue
        candidate = match.candidate
        lines.append(f"    title: {candidate.title or '(none)'}")
        lines.append(f"    description: {candidate.description or '(none)'}")
        lines.append(f"    state: {candidate.state or '(none)'}")
        lines.append("    if this is the main replacement, write:")
        lines.append(f"      superseded_by: {candidate.path}")
        if others:
            lines.append(f"      replaced_by: [{', '.join(others)}]")
    if schema_hint:
        lines.append(schema_hint)
    return "\n".join(lines)


def schema_hint_text(schema_file: str | None, type_name: str) -> str:
    """Return the text that tells a project to update its own schema.

    Args:
        schema_file:
            The schema file of the type, ``None`` when it is not known.
        type_name:
            The type the schema is for.
    """
    where = (
        f"the schema file '{schema_file}'" if schema_file else f"the schema of type '{type_name}'"
    )
    return (
        f"Your project's {where} declares superseded_by as a list, so it refuses the "
        "OKF 0.3 form. In its 'properties', write:\n"
        + "\n".join(f"  {line}" for line in SCHEMA_PROPERTIES.splitlines())
    )
