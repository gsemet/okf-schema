"""Validate Open Knowledge Format (OKF) bundles and standalone documents.

Implements conformance error (E1, E3, E4, E8, E11) and best-practice warning
(W1-W28) rules for OKF 0.3, still reading bundles written for 0.2 and 0.1.
:func:`validate_bundle` is the main entry point for a bundle;
:func:`validate_markdown_files` validates documents without bundle-level rules.
Both apply one shared rule set to each document.

Version policy: the ``okf_version`` of the root ``index.md`` selects three
differences (path resolution of ``sources[].resource``, the other path fields,
and incomplete provenance). An unknown value gets the 0.3 rules and W24.

Codes of OKF 0.3 (E2, E5, E6, E7 and E9 are retired):
  E1  – Frontmatter that cannot be parsed
  E8  – Two `sources` entries of one file share the same `id`
  W3  – No `generated.at` and no `timestamp`
  W8  – Deprecated `timestamp` field; use `generated.at` instead
  W9  – Deprecated body `# Citations` section; use `sources` frontmatter
  W10 – `verified[].by` actor in no OKF 0.3 form (`<producer>/<version>`, `<prefix>:<identifier>`)
  W11 – File is stale (`stale_after` date or instant has passed, in UTC)
  W12 – Footnote `[^id]` with no matching `sources[].id`
  W13 – A path field does not resolve to an existing file
  W14 – Invalid authored OKFKB derivation or stale computed `derives_to`
  W16 – `stale_after` cannot be read, so the concept is not considered fresh
  W18 – `log.md` date heading repeated or not newest first
  W19 – The file is not a concept (no frontmatter, or no `type`)
  W20 – `sources` entry with no `resource`, ignored
  W21 – `verified` entry with no `by` or `at` (or an unreadable `at`), ignored
  W22 – `generated` with no `by` or an unreadable `at` (0.3 bundles)
  W23 – `superseded_by` is a list, or is set without `status: deprecated`
  W24 – The declared `okf_version` is not a known version
  W25 – The frontmatter of the root `index.md` cannot be read
  W26 – A line that opens or closes the frontmatter is not exactly `---`
  W27 – An `index.md` has no section of links
  W28 – A `log.md` has entries and no date heading

W25 to W28 report a bundle that does not follow OKF 0.3 (:data:`OKF_BREAK_CODES`).

Schema projection annotations (see :mod:`okf_schema.projection`):
  E11 – Malformed `link-projection` or `x-okf-status-projection` annotation

Schema loading diagnostics (see :func:`load_schema_database_with_diagnostics`):
  I1  – Informational: schema file is empty (type stays without schema)
  W17 – Schema file cannot be parsed or is not a mapping (type stays without schema)

Examples:
    >>> from tempfile import TemporaryDirectory
    >>> from pathlib import Path
    >>> from okf_schema.validator import validate_bundle
    >>> with TemporaryDirectory() as directory:
    ...     report = validate_bundle(Path(directory))
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import pyjson5
from jsonschema import Draft202012Validator
from ruamel.yaml.error import YAMLError

from okf_schema._internal.markdown import has_section_of_links, outline
from okf_schema._internal.models import Finding, Report
from okf_schema._internal.reading import (
    Undecodable,
    decode_file,
    frontmatter_error,
    not_utf8_error,
)
from okf_schema._internal.supersession import (
    bundle_lookup,
    list_message,
    schema_hint_text,
)
from okf_schema._internal.utils import (
    ISO8601_DATE_RE,
    RESERVED_FILES,
    collect_markdown_files,
    ensure_self_contained,
    find_broken_links,
    has_type,
    is_concept_file,
    path_exists,
    resolve_path_value,
    root_relative,
)
from okf_schema._internal.yaml import extract_frontmatter, load_frontmatter, make_yaml, parse_yaml
from okf_schema.file_links import _FileLinkContext, check_file_links
from okf_schema.okfkb.derivations import (
    build_derivation_graph,
    content_document_paths,
    supports_derivation_graph,
)
from okf_schema.projection import projection_problems

# Matches OKF 0.3 actor strings (spec section 7): <producer>/<version> such as
# reference_agent/gemini-2.5-pro, human:<id>, process:<id>, and any <prefix>:<identifier>.
_ACTOR_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9._-]*[:/].+$")
# Matches Markdown footnote references [^id] in body text
_FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\]")
# Matches Markdown footnote definitions [^id]: ...
_FOOTNOTE_DEF_RE = re.compile(r"^\[\^([^\]]+)\]:", re.MULTILINE)
# Matches body-level # Citations heading
_CITATIONS_HEADING_RE = re.compile(r"^#{1,6}\s+Citations\s*$", re.MULTILINE | re.IGNORECASE)
# A line such as ``okf_version: "0.3"``: what follows the ``---`` of a frontmatter block
_KEY_LINE_RE = re.compile(r"[^\s#\[{<>-][^:]*:(?:[ \t]|$)")

#: Codes of a bundle that does not follow OKF 0.3 and that fail only a strict run.
#:
#: .. versionadded:: 0.23.0
OKF_BREAK_CODES: frozenset[str] = frozenset({"W25", "W26", "W27", "W28"})


def _resolve_ref(
    ref_path: str,
    schema_db: Path,
    y: Any,
) -> dict | None:
    """Load a schema fragment referenced by *ref_path*.

    The *ref_path* is resolved relative to *schema_db*.  Supported
    extensions are ``.json``, ``.json5``, ``.yaml``, and ``.yml``.
    If *ref_path* has no recognised extension, each extension is tried
    in turn (``.json``, ``.json5``, ``.yaml``, ``.yml``) until a file
    is found and parsed successfully.

    Args:
        ref_path:
            Relative path to the referenced schema file.
        schema_db:
            Base directory for relative resolution.
        y:
            Configured ``ruamel.yaml`` instance.

    Returns:
        The loaded schema dict, or ``None`` if the file cannot be read
        or parsed.
    """
    target = schema_db / ref_path
    candidates = [target]
    if not any(ref_path.endswith(ext) for ext in (".json", ".json5", ".yaml", ".yml")):
        candidates.extend(target.with_suffix(ext) for ext in (".json", ".json5", ".yaml", ".yml"))

    for candidate in candidates:
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        name = candidate.name
        try:
            if name.endswith(".json"):
                return cast(dict, json.loads(text))
            if name.endswith(".json5"):
                return cast(dict, pyjson5.loads(text))
            if name.endswith(".yaml") or name.endswith(".yml"):
                data = y.load(text)
                if isinstance(data, dict):
                    return dict(data)
        except (pyjson5.Json5DecoderException, YAMLError, ValueError):
            continue
    return None


def _resolve_refs_in_schema(
    schema: dict,
    schema_db: Path,
    y: Any,
) -> dict:
    """Recursively inline all ``$ref`` references inside *schema*.

    When a ``$ref`` appears alongside other keys, the referenced dict is
    merged with the remaining keys (siblings override the referenced
    content).

    Args:
        schema:
            Schema dictionary potentially containing ``$ref`` keys.
        schema_db:
            Base directory for relative path resolution.
        y:
            Configured ``ruamel.yaml`` instance.

    Returns:
        A new dict with all ``$ref`` nodes replaced by the loaded
        referenced content.
    """
    ref_value = schema.get("$ref")
    if isinstance(ref_value, str):
        resolved = _resolve_ref(ref_value, schema_db, y)
        if resolved is not None:
            base = _resolve_refs_in_schema(resolved, schema_db, y)
            # Merge remaining keys on top of the referenced content
            merged = dict(base)
            for key, value in schema.items():
                if key == "$ref":
                    continue
                if isinstance(value, dict) and key in merged and isinstance(merged[key], dict):
                    merged[key] = {**merged[key], **_resolve_refs_in_schema(value, schema_db, y)}
                else:
                    merged[key] = (
                        _resolve_refs_in_schema(value, schema_db, y)
                        if isinstance(value, dict)
                        else value
                    )
            return merged

    result: dict = {}
    for key, value in schema.items():
        if isinstance(value, dict):
            result[key] = _resolve_refs_in_schema(value, schema_db, y)
        elif isinstance(value, list):
            result[key] = [
                _resolve_refs_in_schema(item, schema_db, y) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            result[key] = value
    return result


def _load_schema_file(path: Path, y: Any) -> tuple[str, dict | None, Finding | None] | None:
    """Parse one schema file.

    Returns:
        ``None`` when *path* is not a schema file; otherwise ``(type, schema,
        diagnostic)`` where *schema* is ``None`` if the file produced no schema.
    """
    name = path.name
    for suffix in (".schema.json", ".schema.json5", ".schema.yaml", ".schema.yml"):
        if name.endswith(suffix):
            type_key = name[: -len(suffix)]
            break
    else:
        return None

    def unparsable(reason: str) -> tuple[str, None, Finding]:
        message = f"schema file '{name}' cannot be parsed: {reason}"
        return type_key, None, Finding("W17", message, path)

    try:
        decoded = decode_file(path)
        if isinstance(decoded, Undecodable):
            return unparsable(decoded.cause)
        text = decoded.removeprefix("\ufeff")
        if suffix == ".schema.json":
            data = json.loads(text) if text.strip() else None
        elif suffix == ".schema.json5":
            data = pyjson5.loads(text) if text.strip() else None
        else:
            data = y.load(text)
    except pyjson5.Json5DecoderException as exc:
        reason = str(exc.args[0]) if exc.args else str(exc)
        if reason.startswith("No JSON data found"):  # JSON5 holding only comments
            return type_key, None, Finding("I1", f"schema file '{name}' is empty", path)
        return unparsable(" ".join(reason.split()))
    except (YAMLError, OSError, ValueError) as exc:
        return unparsable(" ".join(str(exc).split()))
    if data is None:
        return type_key, None, Finding("I1", f"schema file '{name}' is empty", path)
    if not isinstance(data, dict):
        return unparsable(f"top-level value must be a mapping, got {type(data).__name__}")
    return type_key, dict(data), None


# @implements_req SwRS-OKFSCHEMA-CORE-008
def load_schema_database_with_diagnostics(
    schema_db: Path,
) -> tuple[dict[str, dict], list[Finding]]:
    """Load schema files and report every file that produced no schema.

    Behaves like :func:`load_schema_database` but also returns diagnostics, so
    that a type left without schema is never silent. The contract is the same
    for ``.schema.json``, ``.schema.json5``, ``.schema.yaml`` and
    ``.schema.yml``:

    * An empty file, a whitespace-only file, or a JSON5 or YAML file holding only
      comments yields ``I1`` (informational): ``schema file '<name>' is empty``.
      It never fails validation, not even with ``--strict``.
    * A file that cannot be parsed (JSON, JSON5 or YAML syntax error, or an
      unreadable file) or whose top-level value is not a mapping yields warning
      ``W17``: ``schema file '<name>' cannot be parsed: <parser error>``.

    In both cases the type stays without schema. Each diagnostic carries the
    schema file path. Diagnostics are sorted by file name.

    Args:
        schema_db:
            Directory containing schema files.

    Returns:
        A pair of the type-to-schema mapping and the list of diagnostics, as
        :class:`~okf_schema._internal.models.Finding` records with code
        ``I1`` or ``W17``.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.validator import load_schema_database_with_diagnostics
        >>> with TemporaryDirectory() as directory:
        ...     schema_dir = Path(directory)
        ...     _ = (schema_dir / "task.schema.yaml").write_text("# todo")
        ...     schemas, diagnostics = load_schema_database_with_diagnostics(schema_dir)
        ...     schemas, [(d.code, d.message) for d in diagnostics]
        ({}, [('I1', "schema file 'task.schema.yaml' is empty")])
    """
    schemas: dict[str, dict] = {}
    diagnostics: list[Finding] = []
    if not schema_db.is_dir():
        return schemas, diagnostics

    y = make_yaml()
    for path in sorted(schema_db.iterdir()):
        if not path.is_file():
            continue
        loaded = _load_schema_file(path, y)
        if loaded is None:
            continue
        type_key, raw_schema, diagnostic = loaded
        if diagnostic is not None:
            diagnostics.append(diagnostic)
        if raw_schema is not None:
            schemas[type_key] = _resolve_refs_in_schema(raw_schema, schema_db, y)

    return schemas, diagnostics


def load_schema_database(schema_db: Path) -> dict[str, dict]:
    """Load all JSON/YAML schema files from *schema_db* into a type→schema map.

    Files are expected to be named ``<type>.schema.json``,
    ``<type>.schema.json5``, ``<type>.schema.yaml`` or ``<type>.schema.yml``.
    The *type* key is the stem before ``.schema``.

    ``$ref`` references to external files are resolved relative to
    *schema_db* and inlined into the loaded schema.

    Empty, unparsable and non-mapping files are skipped silently. Use
    :func:`load_schema_database_with_diagnostics` to learn why a type has no
    schema.

    Args:
        schema_db:
            Directory containing schema files.

    Returns:
        Mapping from type name to schema dict.

    Examples:
        >>> import json
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema.validator import load_schema_database
        >>> with TemporaryDirectory() as directory:
        ...     schema_dir = Path(directory)
        ...     schema_file = schema_dir / "concept.schema.json"
        ...     _ = schema_file.write_text(json.dumps({"type": "object"}))
        ...     sorted(load_schema_database(schema_dir))
        ['concept']
    """
    return load_schema_database_with_diagnostics(schema_db)[0]


def validate_against_schema(
    frontmatter: dict,
    schema: dict,
    type_name: str,
) -> list[str]:
    """Validate *frontmatter* against *schema*.

    Args:
        frontmatter:
            Parsed YAML frontmatter dictionary.
        schema:
            JSON Schema dictionary.
        type_name:
            Type name for error messages.

    Returns:
        List of human-readable validation error strings.

    Examples:
        >>> schema = {"type": "object", "required": ["type"]}
        >>> validate_against_schema({"type": "concept"}, schema, "concept")
        []
    """
    errors: list[str] = []
    try:
        validator = Draft202012Validator(schema)
        for err in validator.iter_errors(frontmatter):
            errors.append(_schema_error_text(err, type_name))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"Schema validator error for type '{type_name}': {exc}")
    return errors


def _shown(value: object, limit: int = 80) -> str:
    """Return *value* as short text for a message, cut at *limit* characters."""
    text = repr(value)
    return text if len(text) <= limit else f"{text[: limit - 3]}..."


def _schema_error_text(err: Any, type_name: str) -> str:
    """Return the text of one schema error: field, value found, rule and the change.

    Args:
        err:
            A ``jsonschema`` validation error.
        type_name:
            The schema's type name, named in the rule.

    Returns:
        ``[field] <message>. Found: <value>. Rule (schema '<type>'): ... Fix: ...``.

    Examples:
        >>> from jsonschema import Draft202012Validator
        >>> schema = {"type": "object", "properties": {"n": {"type": "integer"}}}
        >>> error = next(Draft202012Validator(schema).iter_errors({"n": "x"}))
        >>> _schema_error_text(error, "Note")
        "[n] 'x' is not of type 'integer'. Found: 'x'. Rule (schema 'Note'): type is 'integer'. Fix: write 'n' as 'integer'."
    """  # noqa: E501
    field_path = "/".join(str(p) for p in err.path)
    rule = f"Rule (schema '{type_name}'): {err.validator} is {_shown(err.validator_value)}."
    if err.validator == "required" and not err.path:
        missing = str(err.message).split("'")[1] if "'" in str(err.message) else "<field>"
        return (
            f"[{missing}] {err.message}. Found: no '{missing}' key. {rule} "
            f"Fix: add '{missing}: <value>' to the frontmatter."
        )
    label = field_path or "<root>"
    found = _shown(err.instance)
    fixes = {
        "type": f"write '{label}' as {_shown(err.validator_value)}",
        "enum": f"set '{label}' to one of {_shown(err.validator_value, 200)}",
        "const": f"set '{label}' to {_shown(err.validator_value)}",
        "pattern": f"write '{label}' so that it matches the pattern {_shown(err.validator_value)}",
        "required": f"add the missing key to '{label}'",
        "additionalProperties": (
            f"remove the key that '{type_name}' does not declare from '{label}'"
        ),
    }
    fix = fixes.get(
        str(err.validator),
        f"change '{label}' so that it satisfies {err.validator} {_shown(err.validator_value)}",
    )
    return f"[{label}] {err.message}. Found: {found}. {rule} Fix: {fix}."


_OFFSET_NO_COLON_RE = re.compile(r"([+-]\d{2})(\d{2})$")

#: The OKF versions this tool knows. Any other declared value gets W24.
KNOWN_VERSIONS: tuple[str, ...] = ("0.1", "0.2", "0.3")
_OLDER_VERSIONS: frozenset[str] = frozenset({"0.1", "0.2"})
_CURRENT_VERSION = "0.3"


def _utcnow() -> datetime:
    """Return the current instant in UTC (the clock that staleness uses)."""
    return datetime.now(UTC)


def _is_absent(value: object) -> bool:
    """Return whether *value* counts as absent: null, ``""`` or ``[]`` (OKF 0.3 §11.2)."""
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    return isinstance(value, list) and not value


def _as_list(value: object) -> list[Any]:
    """Return *value* as a list: absent gives ``[]``, a single item a list of one."""
    if _is_absent(value):
        return []
    if isinstance(value, list):
        return value
    return [value]


def _parse_instant(value: object) -> datetime | None:
    """Parse a date or date-time into an aware UTC instant.

    Accepts an ISO 8601 date-time with an offset (``Z`` or ``±HH:MM``) and a date
    alone, which means the start of that day in UTC. Quoted text and native YAML
    values read the same. A date-time without an offset names a different instant
    in every time zone, so it is rejected rather than guessed.

    Args:
        value:
            Raw frontmatter value.

    Returns:
        The instant in UTC, or ``None`` when the value cannot be read.

    Examples:
        >>> _parse_instant("2026-06-15").isoformat()
        '2026-06-15T00:00:00+00:00'
        >>> _parse_instant("2026-06-15T10:00:00+02:00").isoformat()
        '2026-06-15T08:00:00+00:00'
        >>> _parse_instant("2026-06-15T10:00:00") is None
        True
    """
    try:
        if isinstance(value, datetime):
            if value.tzinfo is None or value.utcoffset() is None:
                return None
            return value.astimezone(UTC)
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day, tzinfo=UTC)
        if not isinstance(value, str):
            return None
        text = value.strip()
        if not text:
            return None
        if ISO8601_DATE_RE.match(text):
            day = date.fromisoformat(text)
            return datetime(day.year, day.month, day.day, tzinfo=UTC)
        if text[-1:] in ("Z", "z"):
            text = text[:-1] + "+00:00"
        text = _OFFSET_NO_COLON_RE.sub(r"\1:\2", text)
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def _parse_stale_after(value: object) -> datetime | None:
    """Parse a ``stale_after`` value into an aware UTC instant.

    .. versionchanged:: 0.20.0
        A date alone is the start of that day in UTC, so the result is always a
        timezone-aware :class:`~datetime.datetime`, never a bare date.

    Args:
        value:
            Raw ``stale_after`` frontmatter value.

    Returns:
        The instant in UTC, or ``None`` when the value cannot be interpreted.
    """
    return _parse_instant(value)


def _is_stale(frontmatter: dict, now: datetime | None = None) -> bool:
    """Return ``True`` when the ``stale_after`` instant has been reached.

    The comparison is done in UTC and does not depend on the time zone of the
    machine. Absent, null, empty and unreadable values are never stale; use
    :func:`_has_unparseable_stale_after` to detect the unreadable ones.

    Args:
        frontmatter:
            Parsed frontmatter mapping.
        now:
            Instant to compare with; defaults to the current time.
    """
    stale_after = frontmatter.get("stale_after")
    if _is_absent(stale_after):
        return False
    parsed = _parse_stale_after(stale_after)
    if parsed is None:
        return False
    return (now or _utcnow()) >= parsed


def _has_unparseable_stale_after(frontmatter: dict) -> bool:
    """Return ``True`` when ``stale_after`` is set but cannot be interpreted."""
    stale_after = frontmatter.get("stale_after")
    if _is_absent(stale_after):
        return False
    return _parse_stale_after(stale_after) is None


# @implements_req SwRS-OKFSCHEMA-CORE-006
def _derive_trust_tier(frontmatter: dict) -> str:
    """Derive the OKF 0.3 trust tier from the current ``verified`` events (§5.3).

    .. versionchanged:: 0.20.0
        Only current events count. An event is current when it has ``by`` and a
        readable ``at``, and its ``at`` is not earlier than ``generated.at``.
        With no ``generated``, or a ``generated`` with no ``at``, every complete
        event is current. When ``generated.at`` cannot be read, no event is
        current.

    A current event whose ``by`` is ``human:`` followed by an identifier makes
    the concept ``"human-reviewed"``. Any other current actor, well formed or
    not (W10), makes it ``"machine-confirmed"``. A bare mapping in ``verified``
    reads as a list of one event.

    Args:
        frontmatter:
            Parsed frontmatter mapping.

    Returns:
        ``"unverified"``, ``"machine-confirmed"``, or ``"human-reviewed"``.

    Examples:
        >>> _derive_trust_tier({"verified": [{"by": "human:ana", "at": "2026-01-01"}]})
        'human-reviewed'
        >>> _derive_trust_tier(
        ...     {
        ...         "generated": {"at": "2026-02-01"},
        ...         "verified": [{"by": "human:ana", "at": "2026-01-01"}],
        ...     }
        ... )
        'unverified'
    """
    generated = frontmatter.get("generated")
    generated_at: datetime | None = None
    if isinstance(generated, dict) and not _is_absent(generated.get("at")):
        generated_at = _parse_instant(generated.get("at"))
        if generated_at is None:
            return "unverified"  # an unreadable date can only lower the tier

    has_machine = False
    for entry in _as_list(frontmatter.get("verified")):
        if not isinstance(entry, dict):
            continue
        by = entry.get("by")
        if not isinstance(by, str) or not by:
            continue
        at = _parse_instant(entry.get("at"))
        if at is None or (generated_at is not None and at < generated_at):
            continue
        if by.startswith("human:") and by != "human:":
            return "human-reviewed"
        has_machine = True

    return "machine-confirmed" if has_machine else "unverified"


def bundle_version(bundle_root: Path | None) -> str | None:
    """Return the ``okf_version`` declared by the root ``index.md`` of a bundle.

    .. versionadded:: 0.20.0

    A YAML number (``0.3``) reads like the quoted value (``"0.3"``).

    .. versionchanged:: 0.23.0
        A value that cannot be read, such as the date ``2026-13-45``, gives
        ``None`` instead of a ``ValueError``.

    Args:
        bundle_root:
            Bundle root directory, or ``None``.

    Returns:
        The declared version as text, or ``None`` when there is no root
        ``index.md``, no frontmatter, no key, or an empty value.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     _ = (Path(directory) / "index.md").write_text("---\nokf_version: 0.3\n---\n")
        ...     bundle_version(Path(directory))
        '0.3'
    """
    if bundle_root is None:
        return None
    try:
        text = (bundle_root / "index.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    fm_text, _body = extract_frontmatter(text)
    if fm_text is None:
        return None
    frontmatter = load_frontmatter(fm_text)
    if frontmatter is None:
        return None
    value = frontmatter.get("okf_version")
    if _is_absent(value):
        return None
    return str(value).strip()


def _is_older_bundle(version: str | None) -> bool:
    """Return whether *version* is a bundle written for OKF 0.1 or 0.2, or none."""
    return version is None or version in _OLDER_VERSIONS


def _w24(index_path: Path, version: str) -> Finding:
    """Build the W24 finding for the unknown declared *version*."""
    known = ", ".join(f'"{item}"' for item in KNOWN_VERSIONS)
    return Finding(
        "W24",
        f"File '{index_path}' declares okf_version '{version}', which is not a version "
        f"this tool knows (known versions: {known}). The OKF {_CURRENT_VERSION} rules "
        f"were applied. Fix: write 'okf_version: \"{_CURRENT_VERSION}\"' in the "
        "frontmatter of the root index.md, or the older version the bundle was "
        "written for.",
        index_path,
    )


def _starts_frontmatter(text: str) -> bool:
    """Return whether *text* starts a frontmatter block, closed or never closed.

    A first line ``---`` that no line closes starts a block only when a ``key:``
    line follows it: alone it is a horizontal rule.
    """
    if extract_frontmatter(text)[0] is not None:
        return True
    lines = text.split("\n")
    first = next((line for line in lines[1:] if line.strip()), "")
    return lines[0].rstrip() == "---" and _KEY_LINE_RE.match(first) is not None


def _unreadable_frontmatter(text: str) -> tuple[str, str] | None:
    """Return why the frontmatter of the root ``index.md`` cannot be read, and the fix.

    Args:
        text:
            Text of the root ``index.md``.

    Returns:
        The cause and the fix, or ``None`` when the file has no frontmatter or
        one that reads as a mapping (an empty block included).

    Examples:
        >>> _unreadable_frontmatter("---\\n- a list\\n---\\n")[0]
        'it is a list, not a mapping'
        >>> _unreadable_frontmatter("---\\n\\n# Contents\\n") is None
        True
    """
    if text.startswith("\ufeff"):
        if not _starts_frontmatter(text[1:]):
            return None
        return (
            "a byte order mark stands before the first '---'",
            "save the file as UTF-8 without it",
        )
    fm_text, _body = extract_frontmatter(text)
    if fm_text is None:
        if not _starts_frontmatter(text):
            return None
        return "the block is never closed", "add a line '---' after the last key"
    try:
        data = make_yaml().load(fm_text)
    except YAMLError as exc:
        problem = " ".join(str(getattr(exc, "problem", None) or exc).split()).rstrip(".")
        # ``fm_text`` starts at the end of the first line, so line 0 is line 1 of the file.
        mark = getattr(exc, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark is not None else ""
        return f"invalid YAML{where}: {problem}", "correct the YAML at that line"
    except ValueError as exc:
        return f"a value cannot be read: {exc}", "correct the value"
    if data is None or isinstance(data, dict):
        return None
    if isinstance(data, list):
        found = "a list"
    else:
        found = "a text" if isinstance(data, str) else "a single value"
    return (
        f"it is {found}, not a mapping",
        "write 'key: value' lines, such as 'okf_version: \"0.3\"'",
    )


def _report_root_index(report: Report, bundle_root: Path | None, version: str | None) -> None:
    """Add W25 or W24 on the root ``index.md`` of *bundle_root*.

    W25 when its frontmatter cannot be read, W24 when it declares the unknown
    *version*. They never come together: an unreadable block declares nothing.
    """
    if bundle_root is None:
        return
    index_path = bundle_root / "index.md"
    try:
        text = index_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return
    unreadable = _unreadable_frontmatter(text)
    if unreadable is not None:
        cause, fix = unreadable
        report.add_warning(
            "W25",
            f"File '{index_path}' has frontmatter that cannot be read: {cause}. "
            f"Its keys, 'okf_version' included, are ignored. Fix: {fix}.",
            index_path,
        )
    if version is not None and version not in KNOWN_VERSIONS:
        finding = _w24(index_path, version)
        report.add_warning(finding.code, finding.message, finding.path)


def _check_delimiters(path: Path, text: str, report: Report) -> None:
    """Add one W26 per line that opens or closes the frontmatter and is not ``---``."""
    fm_text, _body = extract_frontmatter(text)
    if fm_text is None:
        return
    lines = text.split("\n")
    # ``fm_text`` starts on the first line and ends before the closing one.
    for number, verb in ((0, "opens"), (fm_text.count("\n") + 1, "closes")):
        line = lines[number]
        if line == "---":
            continue
        shown = line if len(line) <= 40 else f"{line[:37]}..."
        message = (
            f"File '{path}' line {number + 1} is '{shown}' and {verb} the frontmatter. "
            "OKF 0.3 takes only a line that is exactly '---'. "
            "Fix: write '---' alone on that line."
        )
        if verb == "closes":
            message += (
                " Everything below it is read as the body: if the frontmatter goes on, "
                "remove the line."
            )
        report.add_warning("W26", message, path)


def _validate_okf2_generated(
    path: Path,
    frontmatter: dict,
    report: Report,
    version: str | None = _CURRENT_VERSION,
) -> None:
    """Validate the OKF 0.3 ``generated`` block (W8, W22).

    W8 — Deprecated ``timestamp`` field present instead of ``generated.at``.
    W22 — (0.3 bundles only) ``generated`` with no ``by``, or an ``at`` that cannot
    be read. A missing ``at`` is never reported here: W3 reports it.
    """
    generated = frontmatter.get("generated")
    timestamp = frontmatter.get("timestamp")

    if not _is_absent(generated):
        if isinstance(generated, dict) and not _is_older_bundle(version):
            problems: list[str] = []
            if _is_absent(generated.get("by")):
                problems.append("it has no 'by'")
            at = generated.get("at")
            if not _is_absent(at) and _parse_instant(at) is None:
                problems.append(f"its 'at' value '{at}' cannot be read")
            if problems:
                report.add_warning(
                    "W22",
                    f"File '{path}': the 'generated' block is incomplete: "
                    f"{' and '.join(problems)}. "
                    "Fix: set 'generated.by' to the producer, such as "
                    "'<producer>/<version>', and 'generated.at' to an ISO 8601 date-time "
                    "with an offset such as '2026-06-15T00:00:00Z' (a date alone is "
                    "the start of that day in UTC).",
                    path,
                )
        # `generated` present but not a mapping: handled by schema validation (E4)
    elif not _is_absent(timestamp):
        report.add_warning(
            "W8",
            f"File '{path}' uses deprecated 'timestamp' field. "
            "Migrate to 'generated.at'. "
            "Fix: okf-schema lint --path <bundle>",
            path,
        )


def _path_field_findings(
    path: Path,
    field: str,
    value: object,
    bundle_root: Path,
    *,
    older: bool,
    is_source_resource: bool,
) -> list[Finding]:
    """Check one path field with the shared resolver (W13).

    Args:
        path:
            File that holds the field.
        field:
            Name of the field, as shown in the message.
        value:
            Value found. Only text is checked.
        bundle_root:
            Bundle root, which ``/`` paths start from.
        older:
            Whether the bundle is older than 0.3, where ``sources[].resource`` is
            also tried from the bundle root and accepted silently.
        is_source_resource:
            The field is ``sources[].resource``: a scope descriptor (no ``/``, no
            ``.``) is left unreported, and in an older bundle a path found from the
            bundle root is accepted with no finding.
    """
    if not isinstance(value, str) or not value.strip():
        return []
    if is_source_resource and "/" not in value and "\\" not in value and "." not in value:
        return []
    target = resolve_path_value(value, path, bundle_root)
    if target is None:
        return []  # a URL, or a path that leaves the bundle: never looked for
    if path_exists(target):
        return []
    directory = bundle_root if value.startswith("/") else path.parent
    if not value.startswith("/"):
        from_root = resolve_path_value(value, path, bundle_root, from_root=True)
        if from_root is not None and path_exists(from_root):
            if older and is_source_resource:
                return []  # OKF 0.2 resolved sources[].resource from the bundle root
            slash_form = "/" + quote(root_relative(from_root, bundle_root), safe="/")
            return [
                Finding(
                    "W13",
                    f"File '{path}': {field} '{value}' does not exist from the directory "
                    f"'{directory}', but it exists from the bundle root. "
                    f"Fix: write the path from the bundle root as '{slash_form}'.",
                    path,
                )
            ]
    return [
        Finding(
            "W13",
            f"File '{path}': {field} '{value}' does not resolve to an existing file "
            f"(looked for it from the directory '{directory}'). "
            "Fix: correct the path (a path starting with '/' is from the bundle root), "
            "or use a full URL.",
            path,
        )
    ]


def _validate_okf2_sources(
    path: Path,
    frontmatter: dict,
    body: str,
    bundle_root: Path,
    report: Report,
    version: str | None = _CURRENT_VERSION,
) -> None:
    """Validate the ``sources`` block and footnote integrity (W9, W12, W13, W20, E8)."""
    sources = frontmatter.get("sources")

    # W9 — deprecated body # Citations section
    if _CITATIONS_HEADING_RE.search(body):
        report.add_warning(
            "W9",
            f"File '{path}' has a deprecated '# Citations' body section. "
            "Migrate to 'sources' frontmatter with markdown footnotes. "
            "Fix: move citations to 'sources:' frontmatter entries and use [^id] footnotes.",
            path,
        )

    sources_list = _as_list(sources)
    older = _is_older_bundle(version)

    valid_ids: set[str] = set()
    first_index: dict[str, int] = {}
    reported_duplicates: set[str] = set()
    for i, entry in enumerate(sources_list):
        if not isinstance(entry, dict):
            continue

        # E8 — two entries of one file with the same id
        entry_id = entry.get("id")
        if not _is_absent(entry_id):
            key = str(entry_id)
            valid_ids.add(key)
            if key in first_index and key not in reported_duplicates:
                reported_duplicates.add(key)
                report.add_error(
                    "E8",
                    f"File '{path}': sources entries [{first_index[key]}] and [{i}] have "
                    f"the same id '{key}'. Fix: give each sources entry its own 'id'.",
                    path,
                )
            first_index.setdefault(key, i)

        # W20 — an entry with no resource is ignored
        resource = entry.get("resource")
        if _is_absent(resource):
            report.add_warning(
                "W20",
                f"File '{path}': sources entry [{i}] has no 'resource' and is ignored. "
                "Fix: add 'resource: <URI-or-path>' to the entry, or remove it.",
                path,
            )
            continue

        # W13 — a path-form resource that does not exist
        for finding in _path_field_findings(
            path,
            f"sources[{i}].resource",
            resource,
            bundle_root,
            older=older,
            is_source_resource=True,
        ):
            report.add_warning(finding.code, finding.message, path)

    # W12 — footnote reference [^id] with no matching sources[].id
    for ref_id in sorted(set(_FOOTNOTE_REF_RE.findall(body))):
        if ref_id not in valid_ids:
            report.add_warning(
                "W12",
                f"File '{path}': footnote reference '[^{ref_id}]' has no matching "
                f"sources entry with id '{ref_id}'. "
                f"Fix: add a sources entry with 'id: {ref_id}' or remove the footnote.",
                path,
            )


def _validate_okf3_path_fields(
    path: Path,
    frontmatter: dict,
    bundle_root: Path,
    report: Report,
    version: str | None = _CURRENT_VERSION,
) -> None:
    """Check the path fields other than ``sources[].resource`` (W13, 0.3 bundles only)."""
    if _is_older_bundle(version):
        return
    fields: list[tuple[str, object]] = [
        ("resource", frontmatter.get("resource")),
        ("computation", frontmatter.get("computation")),
        ("superseded_by", frontmatter.get("superseded_by")),
    ]
    for owner in ("executor", "attester"):
        for item in _as_list(frontmatter.get(owner)):
            if isinstance(item, dict):
                fields.append((f"{owner}.resource", item.get("resource")))
    for field, value in fields:
        for finding in _path_field_findings(
            path, field, value, bundle_root, older=False, is_source_resource=False
        ):
            report.add_warning(finding.code, finding.message, path)


def _declares_list_superseded_by(schema: object) -> bool:
    """Return whether *schema* (``allOf`` included) declares ``superseded_by`` as a list."""
    if not isinstance(schema, dict):
        return False
    properties = schema.get("properties")
    if isinstance(properties, dict):
        declared = properties.get("superseded_by")
        if isinstance(declared, dict) and declared.get("type") == "array":
            return True
    parts = schema.get("allOf")
    return isinstance(parts, list) and any(_declares_list_superseded_by(part) for part in parts)


def _schema_file_of(root: Path) -> str | None:
    """Return the file of ``_schema/`` in *root* that declares ``superseded_by`` as a list."""
    schema_dir = root / "_schema"
    if not schema_dir.is_dir():
        return None
    y = make_yaml()
    for candidate in sorted(schema_dir.iterdir()):
        loaded = _load_schema_file(candidate, y)
        if loaded is not None and _declares_list_superseded_by(loaded[1]):
            return f"_schema/{candidate.name}"
    return None


def _supersession_schema_hint(type_name: str, schema: dict | None, root: Path) -> str:
    """Return the text for a project schema that declares ``superseded_by`` as a list."""
    if not _declares_list_superseded_by(schema):
        return ""
    return schema_hint_text(_schema_file_of(root), type_name)


def _validate_supersession(
    path: Path,
    frontmatter: dict,
    report: Report,
    *,
    root: Path,
    bundle_root: Path | None,
    schema_hint: str,
) -> None:
    """Check ``superseded_by`` against ``status`` (W23, both cases).

    W23 — ``superseded_by`` is a list: OKF 0.3 takes a single path, and the message
    gives what is needed to choose the main replacement. W23 — ``superseded_by`` is
    set and ``status`` is not ``deprecated``.
    """
    value = frontmatter.get("superseded_by")
    if _is_absent(value):
        return
    if isinstance(value, list):
        lookup = bundle_lookup(path, root) if bundle_root is not None else None
        report.add_warning(
            "W23",
            list_message(path, list(value), lookup, schema_hint=schema_hint),
            path,
        )
    if str(frontmatter.get("status", "")).strip().lower() != "deprecated":
        report.add_warning(
            "W23",
            f"File '{path}': superseded_by is set but status is "
            f"'{frontmatter.get('status', '')}', not 'deprecated'. "
            "Fix: add 'status: deprecated' to the frontmatter, or remove superseded_by "
            "if this concept is not replaced.",
            path,
        )


# @implements_req SwRS-OKFSCHEMA-CORE-006
def _validate_okf2_verified(
    path: Path,
    frontmatter: dict,
    report: Report,
    version: str | None = _CURRENT_VERSION,
) -> None:
    """Validate the ``verified`` block (W10, W21).

    W21 — an entry with no ``by`` or no ``at`` (in a 0.3 bundle, also an ``at`` that
    cannot be read). The event is ignored for the trust tier.
    W10 — a ``by`` value that is in no known actor form.
    """
    for i, entry in enumerate(_as_list(frontmatter.get("verified"))):
        if not isinstance(entry, dict):
            continue

        by = entry.get("by")
        at = entry.get("at")

        problems: list[str] = []
        if _is_absent(by):
            problems.append("it has no 'by'")
        if _is_absent(at):
            problems.append("it has no 'at'")
        elif not _is_older_bundle(version) and _parse_instant(at) is None:
            problems.append(f"its 'at' value '{at}' cannot be read")
        if problems:
            report.add_warning(
                "W21",
                f"File '{path}': verified entry [{i}] is incomplete: {' and '.join(problems)}, "
                "so it is ignored for the trust tier. "
                "Fix: write 'by: <actor>' (such as 'human:<id>') and 'at: <ISO 8601 "
                "date-time with an offset>' (a date alone is the start of that day in UTC).",
                path,
            )

        if not _is_absent(by) and (not isinstance(by, str) or not _ACTOR_RE.match(by)):
            report.add_warning(
                "W10",
                f"File '{path}': verified entry [{i}] has malformed 'by' value '{by}'. "
                "OKF 0.3 actors are '<producer>/<version>' "
                "(e.g. 'reference_agent/gemini-2.5-pro'), "
                "'human:<id>', 'team:<id>' or 'process:<id>'; "
                "any '<prefix>:<identifier>' is also accepted. "
                "Only a 'human:<id>' actor makes the concept human-reviewed. "
                f"Fix: correct the 'by' value in verified entry [{i}].",
                path,
            )


def _validate_okf2_lifecycle(
    path: Path,
    frontmatter: dict,
    report: Report,
) -> None:
    """Validate the lifecycle field ``stale_after`` (W11, W16).

    W11 — ``stale_after`` (a date or an ISO 8601 date-time with an offset) has been
    reached, in UTC.
    W16 — ``stale_after`` cannot be read, so the concept is not considered fresh.
    """
    stale_after = frontmatter.get("stale_after")
    if _has_unparseable_stale_after(frontmatter):
        report.add_warning(
            "W16",
            f"File '{path}' has an unreadable stale_after value '{stale_after}'; "
            "the concept is not considered fresh. "
            "Fix: use an ISO 8601 date-time with an offset such as "
            "'2026-12-31T00:00:00Z' (a date alone 'YYYY-MM-DD' is the start of that "
            "day in UTC).",
            path,
        )
    elif _is_stale(frontmatter):
        report.add_warning(
            "W11",
            f"File '{path}' is stale: stale_after '{stale_after}' has passed. "
            "Fix: update content and set a new 'stale_after' value, or remove the field.",
            path,
        )


#: Keys whose block lists ``lint`` leaves as written; W7 gives the inline form for them.
_LEFT_BLOCK_KEYS = frozenset({"sources", "verified", "parameters"})


def _block_list_keys(fm_text: str) -> list[str]:
    """Return the top-level keys whose value is a block-style (multi-line) list.

    Uses ruamel.yaml to detect ``flow_style()`` on CommentedSeq objects.
    Block-style lists expand the frontmatter vertically, which reduces
    the amount of content visible to coding agents that load only the
    first *n* lines of a file.

    Block-style *mappings* (dicts) are exempt, as ``generated`` is naturally
    block-mapped.

    Args:
        fm_text:
            Raw YAML frontmatter text without ``---`` delimiters.

    Returns:
        The keys, in file order; empty when the text is invalid or has none.

    Examples:
        >>> _block_list_keys("\ntags:\n  - a\nkind: [x]\n")
        ['tags']
    """
    from ruamel.yaml.comments import CommentedSeq

    y = make_yaml()
    try:
        data = y.load(fm_text)
    except Exception:  # noqa: BLE001
        return []
    if not isinstance(data, dict):
        return []

    return [
        str(key)
        for key, value in data.items()
        if isinstance(value, CommentedSeq)
        and hasattr(value, "fa")
        and hasattr(value.fa, "flow_style")
        and value.fa.flow_style() is False
    ]


def _has_block_lists(fm_text: str) -> bool:
    """Check if frontmatter contains block-style (multi-line) lists.

    Args:
        fm_text:
            Raw YAML frontmatter text without ``---`` delimiters.

    Returns:
        ``True`` when at least one *list* uses block style.
    """
    return bool(_block_list_keys(fm_text))


def _inline_form(fm_text: str, key: str) -> str:
    """Return ``key: <inline list>`` for the value of *key*, as one line of YAML.

    Examples:
        >>> _inline_form("\nsources:\n  - id: a\n    resource: b\n", "sources")
        'sources: [{id: a, resource: b}]'
    """
    import io

    data = make_yaml().load(fm_text)
    out = io.StringIO()
    yaml = make_yaml()
    yaml.default_flow_style = True
    yaml.width = 10**6
    yaml.dump({key: data[key]}, out)
    return out.getvalue().strip()


def _block_list_message(path: Path, fm_text: str, keys: list[str]) -> str:
    """Return the W7 text for the block lists *keys* of *path*."""
    fixable = [key for key in keys if key not in _LEFT_BLOCK_KEYS]
    by_hand = [key for key in keys if key in _LEFT_BLOCK_KEYS]
    parts = [
        f"File '{path}' has block-style lists in frontmatter "
        f"({', '.join(repr(key) for key in keys)})."
    ]
    if fixable:
        names = ", ".join(repr(key) for key in fixable)
        parts.append(
            f"Fix for {names}: write each inline (e.g. 'tags: [a, b]'), "
            "or run 'okf-schema lint --path <bundle>' to do it."
        )
    for key in by_hand:
        parts.append(
            f"'lint' leaves '{key}' as it is. Fix for '{key}': replace the block with this "
            f"inline form, written by hand: {_inline_form(fm_text, key)}"
        )
    return " ".join(parts)


def _check_broken_links(
    body: str,
    path: Path,
    report: Report,
    bundle_root: Path,
) -> None:
    """Add one W2 warning per broken link of *body*, the body of *path*.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema._internal.models import Report
        >>> report = Report()
        >>> with TemporaryDirectory() as directory:
        ...     root = Path(directory)
        ...     body = "[top](#top) [gone](missing.md#part)"
        ...     _check_broken_links(body, root / "index.md", report, root)
        >>> [finding.message.split("'")[1] for finding in report.warnings]
        ['missing.md#part']
    """
    for target in find_broken_links(body, path, bundle_root):
        report.add_warning(
            "W2",
            f"Broken cross-link '{target}' in '{path}': no such file in the bundle. "
            "Fix: point the link at an existing file of the bundle, or remove the link.",
            path,
        )


def _validate_document(
    path: Path,
    text: str,
    report: Report,
    *,
    root: Path,
    schemas: dict[str, dict] | None,
    check_links: bool,
    project_root: Path | None,
    link_context: _FileLinkContext | None,
    version: str | None,
    bundle_root: Path | None,
    body_links: bool,
) -> None:
    """Apply the one shared rule set of ``validate`` and ``validate-md`` to a document.

    Both entry points read the file and call this function, so a rule is written
    once. The rule set is the OKF 0.3 one; *version* only selects the three
    differences that older bundles keep (path resolution of
    ``sources[].resource``, no check of the other path fields, no W22 and no
    unreadable-date W21).

    Args:
        path:
            Markdown document.
        text:
            Its text.
        report:
            Report to append findings to.
        root:
            Directory that ``/`` paths start from: the bundle root, or the folder of
            a standalone file.
        schemas:
            Optional schema database mapping type to schema.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        project_root:
            Explicit project root for project-relative links.
        link_context:
            Shared cache of the file-link checker.
        version:
            Version declared by the bundle, ``None`` when none.
        bundle_root:
            Bundle root for ``x-okf-link`` checks, or ``None``.
        body_links:
            Report broken links of the body (W2); a bundle does, standalone files
            do not.
    """
    fm_text, body = extract_frontmatter(text)

    # W26 — before every early return: it explains a W19 or an E1
    _check_delimiters(path, text, report)

    # W19 — no frontmatter: the file is not a concept
    if fm_text is None:
        report.add_warning("W19", _not_a_concept_message(path, "no YAML frontmatter"), path)
        return

    # E1 — parseable frontmatter
    frontmatter = load_frontmatter(fm_text)
    if frontmatter is None:
        report.errors.append(frontmatter_error(path, fm_text))
        return

    # W19 — no type: the file is not a concept
    if not has_type(frontmatter):
        report.add_warning(
            "W19",
            _not_a_concept_message(path, "frontmatter but no 'type' field"),
            path,
        )
        return

    type_str = str(frontmatter["type"]).strip()
    schema_hint = _supersession_schema_hint(
        type_str, schemas.get(type_str) if schemas is not None else None, root
    )
    # Schema validation (E4 / W6)
    if schemas is not None:
        if type_str in schemas:
            schema_errors = validate_against_schema(frontmatter, schemas[type_str], type_str)
            for err_msg in schema_errors:
                if err_msg.startswith(("[superseded_by]", "[replaced_by]")) and schema_hint:
                    err_msg = f"{err_msg} {schema_hint}"
                report.add_error(
                    "E4",
                    f"Schema validation failed for '{path}': {err_msg}",
                    path,
                )
            if check_links:
                for diagnostic in check_file_links(
                    frontmatter,
                    schemas[type_str],
                    path,
                    bundle_root=bundle_root,
                    project_root=project_root,
                    _context=link_context,
                ):
                    add_finding = (
                        report.add_error if diagnostic.severity == "error" else report.add_warning
                    )
                    add_finding(diagnostic.code, diagnostic.message, path)
        else:
            report.add_warning(
                "W6",
                f"No schema found for type '{type_str}' in '{path}'. "
                f"Fix: add '{type_str}.schema.yaml' to the bundle's '_schema/' directory, "
                f"or change 'type' in '{path.name}' to a type that has a schema.",
                path,
            )

    # W7 — block-style (multi-line) lists in frontmatter
    block_keys = _block_list_keys(fm_text)
    if block_keys:
        report.add_warning("W7", _block_list_message(path, fm_text, block_keys), path)

    # W1 — missing recommended fields
    for field_name in ("title", "description"):
        if field_name not in frontmatter or not frontmatter[field_name]:
            report.add_warning(
                "W1",
                f"Missing recommended field '{field_name}' in '{path}'. "
                f"Fix: add '{field_name}: <text>' to the frontmatter.",
                path,
            )

    # W3 — missing provenance timestamp (accepts either generated.at or legacy timestamp)
    generated = frontmatter.get("generated")
    has_generated_at = isinstance(generated, dict) and not _is_absent(generated.get("at"))
    has_timestamp = not _is_absent(frontmatter.get("timestamp"))
    if not has_generated_at and not has_timestamp:
        report.add_warning(
            "W3",
            f"No provenance timestamp in '{path}'. "
            "Add 'generated.at: <ISO-8601-datetime>' to the frontmatter.",
            path,
        )

    # W2 — broken cross-links
    if body_links:
        _check_broken_links(body, path, report, root)

    _validate_okf2_generated(path, frontmatter, report, version)
    _validate_okf2_sources(path, frontmatter, body, root, report, version)
    _validate_okf3_path_fields(path, frontmatter, root, report, version)
    _validate_okf2_verified(path, frontmatter, report, version)
    _validate_okf2_lifecycle(path, frontmatter, report)
    _validate_supersession(
        path,
        frontmatter,
        report,
        root=root,
        bundle_root=bundle_root,
        schema_hint=schema_hint,
    )


def _not_a_concept_message(path: Path, missing: str) -> str:
    """Return the W19 message of *path*, which has *missing* (a ``no ...`` phrase)."""
    return (
        f"File '{path}' is not a concept: it has {missing}. "
        "It is left out of the bundle's relations (list, search, graph, backlinks, "
        "indexes). Fix: add frontmatter with a 'type' field to make it a concept."
    )


# @implements_req SwRS-OKFSCHEMA-CORE-006
def validate_concept(
    path: Path,
    report: Report,
    bundle_root: Path,
    schemas: dict[str, dict] | None,
    *,
    check_links: bool = False,
    project_root: Path | None = None,
    _link_context: _FileLinkContext | None = None,
    _version: str | None | bool = False,
) -> None:
    r"""Validate a single non-reserved ``.md`` file of a bundle.

    .. versionchanged:: 0.20.0
        A file with no frontmatter, or no ``type``, gives W19 alone: it is not a
        concept. Nested lists, a sources entry with no ``resource``, and an
        incomplete ``verified`` entry are no longer errors (W20, W21).

    Checks E1, E4, E8, W1, W2, W3, W6-W13, W16, W19-W23, W26. The rules are the
    ones :func:`validate_markdown_files` applies.

    .. versionchanged:: 0.23.0
        A line that opens or closes the frontmatter and is not exactly ``---``
        gives W26. A file that is not UTF-8 gives E1 alone, and a value that
        cannot be read gives E1, instead of raising.

    Args:
        path:
            Path to the concept markdown file.
        report:
            Report to append findings to.
        bundle_root:
            Root directory of the OKF bundle.
        schemas:
            Optional schema database mapping type to schema.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        project_root:
            Explicit project root for project-relative links.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from pathlib import Path
        >>> from okf_schema._internal.models import Finding, Report
        >>> with TemporaryDirectory() as directory:
        ...     path = Path(directory) / "concept.md"
        ...     _ = path.write_text("---\ntype: concept\n---\n")
        ...     report = Report()
        ...     validate_concept(path, report, Path(directory), schemas=None)
    """
    version = bundle_version(bundle_root) if _version is False else cast("str | None", _version)
    text = decode_file(path)
    if isinstance(text, Undecodable):
        report.errors.append(not_utf8_error(path, text))
        return
    _validate_document(
        path,
        text,
        report,
        root=bundle_root,
        schemas=schemas,
        check_links=check_links,
        project_root=project_root,
        link_context=_link_context,
        version=version,
        bundle_root=bundle_root,
        body_links=True,
    )


def validate_index(
    path: Path,
    report: Report,
    bundle_root: Path,
    *,
    _holds_concept: bool | None = None,
) -> None:
    r"""Validate an ``index.md`` file.

    .. versionchanged:: 0.19.0
        Broken links in the body are reported (W2).

    .. versionchanged:: 0.23.0
        The root index gets W26, and an index with no section of links gets W27
        when its folder holds a concept. A file that is not UTF-8 gives E1 alone
        instead of raising ``UnicodeDecodeError``.

    Checks E3 (non-root index.md must NOT have frontmatter), W2 (broken
    cross-links in the body, frontmatter excluded), W26 (root index only: a
    frontmatter line that is not exactly ``---``) and W27 (no heading with a
    link below it, although a concept is in the folder or below).

    Args:
        path:
            Path to the ``index.md`` file.
        report:
            Report to append findings to.
        bundle_root:
            Root directory of the OKF bundle.
        _holds_concept:
            Internal. Whether a concept is in the folder of the index or below it,
            when the caller knows it already; ``None`` to look for one.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from pathlib import Path
        >>> from okf_schema._internal.models import Finding, Report
        >>> with TemporaryDirectory() as directory:
        ...     path = Path(directory) / "index.md"
        ...     _ = path.write_text("# Index\n")
        ...     report = Report()
        ...     validate_index(path, report, Path(directory))
    """
    text = decode_file(path)
    if isinstance(text, Undecodable):
        report.errors.append(not_utf8_error(path, text))
        return
    fm_text, body = extract_frontmatter(text)

    # Bundle-root index.md MAY have frontmatter with okf_version
    is_root = path.parent.resolve() == bundle_root.resolve()
    if fm_text is not None and not is_root:
        report.add_error(
            "E3",
            f"Reserved file '{path}' has unexpected frontmatter "
            "(only bundle-root index.md may have frontmatter)",
            path,
        )
    if is_root:
        _check_delimiters(path, text, report)

    _check_broken_links(body, path, report, bundle_root)

    if _holds_concept is None:
        folder = path.parent.resolve()
        _holds_concept = any(
            concept.resolve().is_relative_to(folder) and is_concept_file(concept)
            for concept in collect_markdown_files(bundle_root)
        )
    if _holds_concept and not has_section_of_links(_body_of(text)):
        report.add_warning(
            "W27",
            f"File '{path}' has no section of links: OKF 0.3 groups the entries of an index "
            "under a heading. Fix: write a heading such as '# Contents' and list the links "
            "below it. 'okf-schema index' or 'okfkb update' writes the list; when the file "
            "holds text with no heading, add the heading by hand above the list.",
            path,
        )


def _body_of(text: str) -> str:
    """Return the body of *text* as a Markdown reader sees it: no byte order mark, no block."""
    return extract_frontmatter(text.removeprefix("\ufeff"))[1]


def _heading_date(heading: str) -> date | None:
    """Return the date of a *heading* that is exactly a valid ``YYYY-MM-DD``, else ``None``."""
    if not ISO8601_DATE_RE.match(heading):
        return None
    try:
        return date.fromisoformat(heading)
    except ValueError:
        return None


def log_heading_findings(path: Path) -> list[Finding]:
    """Check the date headings of a ``log.md`` file (W5, W18).

    OKF section 9 groups log entries under ``## YYYY-MM-DD`` headings, newest
    first. A topic belongs in a ``### Topic`` sub-heading.

    .. versionadded:: 0.17.0

    Args:
        path:
            Path to the ``log.md`` file.

    Returns:
        ``W5`` for a level-2 heading that is not exactly a valid ``YYYY-MM-DD``
        date, ``W18`` for a date repeated or out of newest-first order.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     log = Path(directory) / "log.md"
        ...     _ = log.write_text("## 2026-01-01\\n\\n## 2026-02-01 (topic)\\n")
        ...     [finding.code for finding in log_heading_findings(log)]
        ['W5']
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-009
    findings: list[Finding] = []
    previous: date | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("## "):
            continue
        heading = line[3:]
        current = _heading_date(heading)
        if current is None:
            findings.append(
                Finding(
                    "W5",
                    f"log.md '{path}' date heading '{heading}' is not exactly ISO 8601 "
                    "'YYYY-MM-DD'. Fix: keep the date alone and put a topic in a "
                    "'### Topic' sub-heading.",
                    path,
                )
            )
            continue
        if previous is not None and current >= previous:
            problem = "repeats" if current == previous else "is newer than"
            findings.append(
                Finding(
                    "W18",
                    f"log.md '{path}' date heading '{heading}' {problem} the heading "
                    f"'{previous.isoformat()}' above it. Fix: keep one heading per date, "
                    "newest first.",
                    path,
                )
            )
            continue
        previous = current
    return findings


def validate_log(
    path: Path,
    report: Report,
    bundle_root: Path | None = None,
) -> None:
    r"""Validate a ``log.md`` file.

    .. versionchanged:: 0.17.0
        A heading must be exactly ``YYYY-MM-DD``; W18 reports repeated and
        out-of-order dates.

    .. versionchanged:: 0.19.0
        Broken links in the body are reported (W2); new ``bundle_root``
        parameter.

    .. versionchanged:: 0.23.0
        A log with entries and no date heading gets W28. A file that is not UTF-8
        gives E1 alone instead of raising ``UnicodeDecodeError``.

    Checks E3 (no frontmatter), W5 (ISO 8601 date headings), W18
    (one heading per date, newest first), W28 (entries and no date heading, not
    given beside W5) and W2 (broken cross-links, old entries included).

    Args:
        path:
            Path to the ``log.md`` file.
        report:
            Report to append findings to.
        bundle_root:
            Root directory of the OKF bundle, used to resolve ``/``-prefixed
            links. Defaults to the folder of *path*.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> from okf_schema._internal.models import Report
        >>> with TemporaryDirectory() as directory:
        ...     log = Path(directory) / "log.md"
        ...     _ = log.write_text("## 2026-01-01\n\n- Removed [old](deleted.md).\n")
        ...     report = Report()
        ...     validate_log(log, report)
        ...     [finding.code for finding in report.warnings]
        ['W2']
    """
    text = decode_file(path)
    if isinstance(text, Undecodable):
        report.errors.append(not_utf8_error(path, text))
        return
    fm_text, body = extract_frontmatter(text)

    if fm_text is not None:
        report.add_error(
            "E3",
            f"Reserved file '{path}' has unexpected frontmatter",
            path,
        )

    findings = log_heading_findings(path)
    for finding in findings:
        report.add_warning(finding.code, finding.message, path)

    # W5 has the same correction, so W28 is not given beside it.
    if not any(finding.code == "W5" for finding in findings):
        read = outline(_body_of(text))
        if read.has_text and not any(_heading_date(heading.text) for heading in read.headings):
            report.add_warning(
                "W28",
                f"log.md '{path}' has entries and no date heading. OKF 0.3 groups them by "
                "date, newest first. Fix: put each entry under a heading '## YYYY-MM-DD'.",
                path,
            )

    _check_broken_links(body, path, report, bundle_root or path.parent)


# @implements_req SwRS-OKFSCHEMA-CORE-001
def validate_bundle(
    bundle: Path,
    schemas: dict[str, dict] | None = None,
    *,
    check_links: bool = False,
    project_root: Path | None = None,
) -> Report:
    """Run the full validation suite over *bundle*.

    Orchestrates all validators and emits W4 (missing index.md) for
    directories that contain concepts but no ``index.md``. Concept
    documents may appear at the bundle root or in subdirectories, as allowed
    by OKF 0.3. Non-markdown files are ignored by document validation and may
    be kept in the bundle as attachments or other referenced resources. A
    Markdown file with no frontmatter, or no ``type``, is not a concept: it
    gets W19 alone, apart from W26. Files and directories whose name starts
    with ``.`` are left out.

    .. versionchanged:: 0.20.0
        The declared ``okf_version`` selects the rules (W24 for an unknown
        value), a file that is not a concept gives W19, and a bundle that holds a
        link to the outside is refused.

    .. versionchanged:: 0.23.0
        Four breaks of OKF 0.3 are reported: W25 (the frontmatter of the root
        ``index.md`` cannot be read), W26 (a frontmatter line that is not exactly
        ``---``), W27 (an index with no section of links) and W28 (a log with no
        date heading). A file that is not UTF-8, or that holds a value that cannot
        be read, gives E1 and the other files are validated, instead of raising.

    Args:
        bundle:
            Path to the OKF bundle directory.
        schemas:
            Optional schema database mapping type to schema.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        project_root:
            Explicit project root for project-relative links. If unavailable,
            the containing Git root of each document is used.

    Returns:
        A :class:`Report` containing all errors and warnings.

    Raises:
        BundleBoundaryError:
            When a file or directory below the root has a real path outside the
            bundle. A :class:`FileNotFoundError`.
    """
    report = Report()

    if not bundle.is_dir():
        report.add_error("E0", f"Bundle path '{bundle}' is not a directory")
        return report

    ensure_self_contained(bundle)
    version = bundle_version(bundle)
    _report_root_index(report, bundle, version)

    # Track directories that contain concepts
    dirs_with_md: set[Path] = set()
    files = list(collect_markdown_files(bundle))
    concepts = {p for p in files if p.name not in RESERVED_FILES and is_concept_file(p)}
    # Every folder that has a concept in it or below it: its index has something to list.
    holding = {folder for concept in concepts for folder in concept.parents}
    link_context = _FileLinkContext()

    # E11 — a projection annotation the generator would ignore or refuse.
    problems: dict[str, str] = {}
    for type_name, schema in sorted((schemas or {}).items()):
        for problem in projection_problems(schema):
            problems.setdefault(problem, type_name)
    for problem, type_name in problems.items():
        report.add_error("E11", f"Schema '{type_name}': {problem}")

    for path in files:
        filename = path.name

        if filename in RESERVED_FILES:
            dirs_with_md.add(path.parent)
            if filename == "index.md":
                validate_index(path, report, bundle, _holds_concept=path.parent in holding)
            elif filename == "log.md":
                validate_log(path, report, bundle)
        else:
            if path in concepts:
                dirs_with_md.add(path.parent)
            validate_concept(
                path,
                report,
                bundle,
                schemas,
                check_links=check_links,
                project_root=project_root,
                _link_context=link_context,
                _version=version,
            )

    # W14 — OKFKB computed reverse derivations are missing, stale, or based
    # on invalid authored canonical paths. Validation is deliberately read-only.
    # @implements_req SwRS-OKFSCHEMA-OKFKB-006
    if supports_derivation_graph(bundle):
        graph = build_derivation_graph(bundle)
        documents = content_document_paths(bundle)
        for invalid in graph.invalid:
            path = documents[invalid.document_id]
            report.add_warning(
                "W14",
                f"Authored derived_from value '{invalid.source_id}' in '{path}' is not "
                "an existing canonical bundle-relative extensionless document path",
                path,
            )
        for identifier, path in documents.items():
            text = decode_file(path)
            if isinstance(text, Undecodable):
                continue  # E1 is its only finding
            fm_text, _body = extract_frontmatter(text)
            frontmatter = parse_yaml(fm_text) if fm_text is not None else None
            actual = frontmatter.get("derives_to") if isinstance(frontmatter, dict) else None
            expected = graph.derives_to[identifier]
            if actual != expected:
                report.add_warning(
                    "W14",
                    f"Computed derives_to in '{path}' is stale or missing; expected "
                    f"{expected!r}. Run 'okfkb update <bundle>'.",
                    path,
                )

    # W4 — directories missing index.md
    for directory in dirs_with_md:
        if directory == bundle:
            continue  # root may or may not have index.md
        index_file = directory / "index.md"
        if not index_file.exists():
            report.add_warning(
                "W4",
                f"No 'index.md' in directory '{directory.relative_to(bundle)}'. "
                "Fix: run 'okf-schema index --path <bundle>' to create it, "
                "or add the file by hand.",
                directory,
            )

    return report


def validate_markdown_files(
    file_paths: list[Path],
    schemas: dict[str, dict] | None = None,
    *,
    check_links: bool = False,
    bundle_root: Path | None = None,
    project_root: Path | None = None,
) -> Report:
    """Validate standalone markdown files (not part of an OKF bundle).

    .. versionchanged:: 0.20.0
        Applies the same rule set as :func:`validate_bundle` to each file (a file
        with no frontmatter, or no ``type``, gives W19). The version is read from
        *bundle_root* when it is given; W24 is reported once for an unknown one.

    .. versionchanged:: 0.23.0
        W26 applies to each file; W25 is reported once when the frontmatter of the
        root ``index.md`` of *bundle_root* cannot be read. A file that is not
        UTF-8, or that holds a value that cannot be read, gives E1 and the other
        files are validated, instead of raising.

    Validates each file using E1, E4, E8 and W1, W3, W6-W13, W16, W19-W23, W26
    rules. Bundle-specific constraints (W2, W4, W5, W27, W28) are not applied. File-link
    annotations are checked only when explicitly enabled and roots are supplied
    or can be derived from the document's containing Git repository.

    Args:
        file_paths:
            List of markdown file paths to validate.
        schemas:
            Optional schema database mapping type to schema.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        bundle_root:
            Optional bundle root for bundle-relative and filename-stem links, and
            for the declared version.
        project_root:
            Explicit project root for project-relative links. If unavailable,
            the containing Git root of each document is used.

    Returns:
        A :class:`Report` containing all errors and warnings.
    """
    report = Report()
    link_context = _FileLinkContext()
    version = bundle_version(bundle_root)
    _report_root_index(report, bundle_root, version)

    for path in sorted(file_paths):
        if not path.is_file():
            report.add_warning("W0", f"Path is not a file: {path}", path)
            continue

        text = decode_file(path)
        if isinstance(text, Undecodable):
            report.errors.append(not_utf8_error(path, text))
            continue
        _validate_document(
            path,
            text,
            report,
            # Without a bundle root, ``/`` paths start from the folder of the file.
            root=bundle_root if bundle_root is not None else path.parent,
            schemas=schemas,
            check_links=check_links,
            project_root=project_root,
            link_context=link_context,
            version=version,
            bundle_root=bundle_root,
            body_links=False,
        )

    return report
