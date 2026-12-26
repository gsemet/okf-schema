"""Check that no trace evidence was lost when requirements were renumbered or merged.

.. versionadded:: 0.22.0

``okfreq trace --json`` writes ``marker_counts``: for each requirement, the files and the
number of ``implements``, ``tests`` and ``accepts`` markers, and the ``#S<n>`` fragments.
A *mapping* says which old requirement ID became which new ID, ``None`` for a requirement
purged with no replacement. This module keeps reading and comparing apart:

- :func:`read_trace` returns the ``marker_counts`` of a saved trace;
- :func:`read_mapping` reads the mapping, a flat JSON or YAML file;
- :func:`compare_traces` carries every old requirement to its new ID and lists what
  differs. It takes ``marker_scan(root)["marker_counts"]`` directly, so no file is needed.

Nothing here writes a file.

Examples:
    >>> used = {"files": {"src/a.py": 1}, "fragments": {}}
    >>> unused = {"files": {}, "fragments": {}}
    >>> entry = {"implements": used, "tests": unused, "accepts": unused}
    >>> compare_traces({"OLD": entry}, {"NEW": entry}, {"OLD": "NEW"}).differences
    []
"""

from __future__ import annotations

import codecs
import json
import os
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.nodes import MappingNode, ScalarNode

from okf_schema.okfreq.core import natural_key

# @implements_req SwRS-OKFSCHEMA-OKFREQ-021

VERBS = ("implements", "tests", "accepts")

Counts = Mapping[str, Mapping[str, Mapping[str, Mapping[str, int]]]]
"""The ``marker_counts`` of a trace: ID, verb, ``files`` or ``fragments``, name, number."""

_FRAGMENT = re.compile(r"S[0-9]+")
_MAP_TAG = "tag:yaml.org,2002:map"
_STR_TAG = "tag:yaml.org,2002:str"
_NULL_TAG = "tag:yaml.org,2002:null"
# Stands for a mapping value that is neither a text nor null.
_NOT_AN_ID = object()


class TraceCompareError(ValueError):
    """A trace or a mapping that cannot be compared.

    .. versionadded:: 0.22.0
    """


class UnknownOldIdError(TraceCompareError):
    """A mapping that names an old ID absent from the trace taken before.

    .. versionadded:: 0.22.0
    """

    def __init__(self, identifier: str) -> None:
        """Name the unknown old ID in the message."""
        super().__init__(f"{identifier} is not in the before file.")


class NotAMappingError(TraceCompareError):
    """A mapping file that is not one flat mapping.

    .. versionadded:: 0.22.0
    """


@dataclass(frozen=True)
class Comparison:
    """What :func:`compare_traces` found.

    .. versionadded:: 0.22.0

    ``differences`` holds one line per difference, in the natural order of the IDs, then
    ``implements``, ``tests``, ``accepts``. ``differing`` counts the requirements that
    have a line, ``before`` and ``after`` the requirements of the two traces and
    ``mapped`` the entries of the mapping.
    """

    differences: list[str]
    differing: int
    before: int
    after: int
    mapped: int

    @property
    def summary(self) -> str:
        """The closing line of the result: ``OK: ...`` or the number of differences."""
        if self.differences:
            return (
                f"{_counted(len(self.differences), 'difference')} in "
                f"{_counted(self.differing, 'requirement')}."
            )
        return (
            f"OK: {_counted(self.before, 'requirement')} before, {self.after} after, "
            f"{self.mapped} mapped; files, marker counts and scenario fragments are the same."
        )


class _JsonObject(list):
    """A JSON object kept as its pairs, so that a key written twice is seen."""


def _counted(number: int, noun: str) -> str:
    """Return *number* followed by *noun*, plural unless the number is one."""
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _order(identifier: str) -> tuple[list[Any], str]:
    """Sort key of an ID: its natural order, then its text so that no two IDs tie."""
    try:
        return natural_key(identifier), identifier
    except ValueError:  # A number with more digits than ``int`` converts.
        return [], identifier


def _fragment_order(name: str) -> tuple[int, str, str]:
    """Sort key of an ``S<n>`` fragment by the value of *n*, however many digits it has."""
    digits = name[1:].lstrip("0")
    return len(digits), digits, name


def _read_text(path: str | os.PathLike[str]) -> str:
    """Decode a file in UTF-8, with or without mark, or in UTF-16 with its mark.

    Windows PowerShell 5.1 saves ``>`` output in UTF-16.
    """
    data = Path(path).read_bytes()
    utf16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    return data.decode("utf-16" if utf16 else "utf-8-sig")


def _unreadable(name: str, language: str, error: Exception) -> TraceCompareError:
    """Build the error of a file that cannot be parsed, its detail on one line."""
    detail = " ".join(str(error).split())
    return TraceCompareError(f"{name} cannot be read as {language}: {detail}")


def _not_a_mapping(name: str) -> NotAMappingError:
    """Build the error of a mapping file of the wrong shape."""
    return NotAMappingError(f"{name} is not a mapping of old ID to new ID.")


def _is_readable(entry: object) -> bool:
    """Whether *entry* is the counts of one requirement, as ``marker_scan`` writes them."""
    if not isinstance(entry, dict):
        return False
    for verb in VERBS:
        slot = entry.get(verb)
        if not isinstance(slot, dict):
            return False
        for key in ("files", "fragments"):
            table = slot.get(key)
            if not isinstance(table, dict):
                return False
            # ``type``, not ``isinstance``: ``true`` is not a number of markers.
            if not all(type(number) is int and number > 0 for number in table.values()):
                return False
            if key == "fragments" and not all(_FRAGMENT.fullmatch(str(name)) for name in table):
                return False
    return True


def read_trace(path: str | os.PathLike[str]) -> Counts:
    """Return the ``marker_counts`` of a saved ``okfreq trace --json`` output.

    .. versionadded:: 0.22.0

    Args:
        path:
            The saved trace, in UTF-8 with or without mark, or in UTF-16 with its mark.

    Returns:
        The marker counts of every requirement of the bundle that was traced.

    Raises:
        TraceCompareError:
            If the file is not JSON, is not a trace, has unreadable counts, or was made by
            an older ``okfreq`` that wrote none.
    """
    name = os.fspath(path)
    try:
        trace = json.loads(_read_text(path))
    except (OSError, ValueError, RecursionError) as error:
        raise _unreadable(name, "JSON", error) from error
    not_a_trace = TraceCompareError(f'{name} is not the output of "okfreq trace --json".')
    if not isinstance(trace, dict):
        raise not_a_trace
    if "marker_counts" not in trace:
        if "implemented" in trace and "tested" in trace:
            raise TraceCompareError(
                f"{name} has no marker counts: it was made by an older okfreq. Run "
                '"okfreq trace --json" again with this version, on the same state of the project.'
            )
        raise not_a_trace
    counts = trace["marker_counts"]
    if not isinstance(counts, dict):
        raise not_a_trace
    for identifier, entry in counts.items():
        if not _is_readable(entry):
            raise TraceCompareError(f"{name} has unreadable marker counts for {identifier}.")
    return counts


def _json_pairs(path: str | os.PathLike[str], name: str) -> list[tuple[str, object]]:
    """Return the entries of a JSON mapping as written, repeated keys included."""
    try:
        document = json.loads(_read_text(path), object_pairs_hook=_JsonObject)
    except (OSError, ValueError, RecursionError) as error:
        raise _unreadable(name, "JSON", error) from error
    if not isinstance(document, _JsonObject):
        raise _not_a_mapping(name)
    return list(document)


def _yaml_pairs(path: str | os.PathLike[str], name: str) -> list[tuple[str, object]]:
    """Return the entries of a YAML mapping as written, repeated keys included.

    The document is only composed into nodes: their tags say what each scalar is, and no
    value is constructed.
    """
    try:
        document = YAML(typ="safe", pure=True).compose(_read_text(path))
    # The parser raises far more than ``YAMLError`` on hostile input (``ValueError``,
    # ``OverflowError``, ``RecursionError``), and each only means "cannot be read".
    except Exception as error:
        raise _unreadable(name, "YAML", error) from error
    if not isinstance(document, MappingNode) or document.tag != _MAP_TAG:
        raise _not_a_mapping(name)
    pairs: list[tuple[str, object]] = []
    for key, value in document.value:
        if not isinstance(key, ScalarNode) or not key.value.strip():
            raise _not_a_mapping(name)
        if key.tag != _STR_TAG:
            raise TraceCompareError(f"{name}: the ID {key.value} must be a text; put it in quotes.")
        target: object = _NOT_AN_ID
        if isinstance(value, ScalarNode) and value.tag == _STR_TAG:
            target = value.value
        elif isinstance(value, ScalarNode) and value.tag == _NULL_TAG:
            target = None
        pairs.append((key.value, target))
    return pairs


def read_mapping(path: str | os.PathLike[str]) -> dict[str, str | None]:
    """Read a mapping of old requirement ID to new ID.

    .. versionadded:: 0.22.0

    A name that ends in ``.json`` is read as JSON, any other name as YAML.

    Args:
        path:
            The mapping file, in UTF-8 with or without mark, or in UTF-16 with its mark.

    Returns:
        Each old ID and its new ID, ``None`` for a requirement purged with no replacement.

    Raises:
        TraceCompareError:
            If the file cannot be parsed, is not one flat mapping, holds a key or a value
            that is not an ID, or writes an old ID twice.
    """
    name = os.fspath(path)
    reader = _json_pairs if name.lower().endswith(".json") else _yaml_pairs
    mapping: dict[str, str | None] = {}
    for old, new in reader(path, name):
        if not old.strip():
            raise _not_a_mapping(name)
        if old in mapping:
            raise TraceCompareError(f"{name}: {old} is there twice.")
        if new is not None and not (isinstance(new, str) and new.strip()):
            raise TraceCompareError(f"{name}: {old} must map to one ID or to null.")
        mapping[old] = new
    return mapping


def _total(slot: Mapping[str, Mapping[str, int]]) -> int:
    """Return the number of markers of one verb."""
    return sum(slot["files"].values())


def _expected(before: Counts, olds: list[str], verb: str, key: str) -> Counter[str]:
    """Add up the ``files`` or ``fragments`` of *verb* over the requirements *olds*."""
    result: Counter[str] = Counter()
    for old in olds:
        result.update(before[old][verb][key])
    return result


def _verb_differences(
    before: Counts,
    olds: list[str],
    after: Mapping[str, Mapping[str, Mapping[str, int]]],
    verb: str,
) -> list[str]:
    """List how one verb of a new requirement differs from what is carried to it."""
    files = _expected(before, olds, verb, "files")
    found = after[verb]["files"]
    lines = [f"{verb}: file lost: {file}" for file in sorted(files.keys() - found.keys())]
    lines += [f"{verb}: file added: {file}" for file in sorted(found.keys() - files.keys())]
    if files.total() != _total(after[verb]):
        lines.append(
            f"{verb}: {_counted(files.total(), 'marker')} before, {_total(after[verb])} after"
        )
    # The fragment of an implementation marker is not read.
    if verb != "implements":
        fragments = _expected(before, olds, verb, "fragments")
        kept = after[verb]["fragments"]
        for fragment in sorted(fragments.keys() | kept.keys(), key=_fragment_order):
            if fragments[fragment] != kept.get(fragment, 0):
                lines.append(
                    f"{verb} #{fragment}: {_counted(fragments[fragment], 'marker')} before, "
                    f"{kept.get(fragment, 0)} after"
                )
    return lines


def compare_traces(
    before: Counts,
    after: Counts,
    mapping: Mapping[str, str | None],
) -> Comparison:
    """Compare the marker counts of two traces under a mapping of old ID to new ID.

    .. versionadded:: 0.22.0

    Every requirement of *before* is carried to its new ID; an ID the mapping does not name
    keeps its ID, and the entries apply all at once, not in a chain. For each new ID, the
    files are the union and the numbers of markers the sum of what is carried to it, and
    *after* must hold the same: a gain is a difference as much as a loss.

    Args:
        before:
            Marker counts taken before the change.
        after:
            Marker counts taken after the change.
        mapping:
            Old ID to new ID, ``None`` for a requirement purged with no replacement.

    Returns:
        The differences, none when nothing was lost or gained.

    Raises:
        UnknownOldIdError:
            If the mapping names an old ID that *before* does not hold.

    Examples:
        >>> none = {"files": {}, "fragments": {}}
        >>> entry = {"implements": none, "tests": none, "accepts": none}
        >>> compare_traces({"A-1": entry}, {}, {}).differences
        ['A-1: disappeared, and the mapping does not name it']
    """
    sources: dict[str, list[str]] = {}
    found: dict[str, list[str]] = {}

    def report(identifier: str, line: str) -> None:
        found.setdefault(identifier, []).append(line)

    for old, new in mapping.items():
        if old not in before:
            raise UnknownOldIdError(old)
        if new is None:
            numbers = {verb: _total(before[old][verb]) for verb in VERBS}
            had = sum(numbers.values())
            if had:
                detail = ", ".join(f"{verb} {number}" for verb, number in numbers.items() if number)
                report(
                    old,
                    f"{old}: mapped to null but had {_counted(had, 'marker')} ({detail})",
                )
    for old in before:
        new = mapping.get(old, old)
        if new is not None:
            sources.setdefault(new, []).append(old)

    # IDs of the after trace to which nothing is carried.
    for identifier, entry in after.items():
        if identifier in sources:
            continue
        if identifier not in mapping:
            report(identifier, f"{identifier}: appeared, and the mapping does not name it")
            continue
        left = sum(_total(entry[verb]) for verb in VERBS)
        if left:
            target = mapping[identifier]
            report(
                identifier,
                f"{identifier}: mapped to {'null' if target is None else target} "
                f"but still has {_counted(left, 'marker')}",
            )

    for new, olds in sources.items():
        label = new
        if any(old != new for old in olds):
            label = f"{new} (from {', '.join(sorted(olds, key=_order))})"
        if new not in after:
            if olds == [new] and new not in mapping:
                report(new, f"{new}: disappeared, and the mapping does not name it")
            else:
                report(new, f"{label}: not in the after file")
            continue
        for verb in VERBS:
            for line in _verb_differences(before, olds, after[new], verb):
                report(new, f"{label}: {line}")

    return Comparison(
        differences=[
            line for identifier in sorted(found, key=_order) for line in found[identifier]
        ],
        differing=len(found),
        before=len(before),
        after=len(after),
        mapped=len(mapping),
    )
