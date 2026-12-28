"""Domain operations for standalone Open Knowledge Format requirements.

The module initializes requirement bundles, creates EARS (Easy Approach to
Requirements Syntax) scaffolds, validates requirement graphs and schemas,
scans implementation and test markers, and generates traceability reports.
Callers normally start with :func:`init_requirements`, then use
:func:`create_requirement`, :func:`validate_requirements`, and :func:`report`.

Examples:
    >>> from pathlib import Path
    >>> from tempfile import TemporaryDirectory
    >>> with TemporaryDirectory() as directory:
    ...     bundle = init_requirements(Path(directory) / "requirements")
    ...     bundle.is_dir()
    True
"""

from __future__ import annotations

import datetime
import difflib
import io
import json
import os
import re
import tempfile
import time
import uuid
from collections.abc import Iterable, Iterator, Mapping
from importlib.metadata import PackageNotFoundError, version
from importlib.resources import as_file, files
from pathlib import Path, PurePath
from typing import Any, cast

from jsonschema import Draft202012Validator, FormatChecker
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError
from ruamel.yaml.nodes import MappingNode, SequenceNode
from ruamel.yaml.scalarstring import LiteralScalarString

from okf_schema._internal.reading import (
    Undecodable,
    decode_file,
    not_utf8_error,
    value_problem,
)
from okf_schema._internal.supersession import (
    LIST_MARKER,
    Match,
    bundle_lookup,
    describe,
    list_message,
    schema_hint_text,
    slash_path,
)
from okf_schema._internal.utils import (
    ensure_self_contained,
    resolve_path_value,
    root_relative,
)
from okf_schema._internal.yaml import (
    dump_yaml,
    extract_frontmatter,
    make_yaml,
    newline_of,
    parse_yaml,
    rewrite_frontmatter,
)
from okf_schema.api import check_file_links
from okf_schema.file_links import _FileLinkContext
from okf_schema.okfreq.wording import (
    SCENARIO_HEADING,
    WordingError,
    read_settings,
    wording_findings,
    writes_scenario_kinds,
)
from okf_schema.projection import (
    BundleProjector,
    Derive,
    ProjectionError,
    projected_status,
    projection_problems,
    schema_projection,
)
from okf_schema.validator import _parse_stale_after, load_schema_database_with_diagnostics
from okf_schema.validator import load_schema_database as load_schema_database
from okf_schema.validator import validate_bundle as validate_okf_bundle

DEFAULT_CONFIG = """version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: false}
id_policy: scope-prefix-sequence
strs_test_coverage_mode: linked-swrs
lifecycle:
  field: req_lifecycle
markers:
  implements: '@implements_req'
  tests: '@tests_req'
  accepts: '@accepts_req'
  id_pattern: '[A-Za-z][A-Za-z0-9_-]*'
generated_fields: [derived_by, supersedes, implemented_in_files, tested_in_files,
  accepted_in_files, default_owner_email, status, verified]
retired_ids: []
wording:
  one_shall: {level: warning}
  description_length: {level: warning, max_words: 60}
  implementation_detail: {level: warning}
  title_length: {level: warning, max_characters: 70}
  title_imperative: {level: warning}
  subject: {level: warning, names: []}
  actors: {level: warning, names: []}
  sections:
    level: warning
    tiers:
      StRS: [Normative behavior, User Need]
      SwRS: [Normative behavior, Scenario, Verification notes]
  scenario_kind: {level: warning}
  use_case_diagram: {level: warning}
scopes:
  default: {source_dirs: [src], test_dirs: [tests]}
"""

LIFECYCLES = ("draft", "proposed", "approved", "deprecated", "superseded")
DEFAULT_LIFECYCLE_FIELD = "req_lifecycle"
# OKF section 5.4 status read by plain OKF consumers for each okfreq lifecycle.
STATUS_PROJECTION = {
    "draft": "draft",
    "proposed": "stable",
    "approved": "stable",
    "deprecated": "deprecated",
    "superseded": "deprecated",
}
# Lifecycles of a requirement that is no longer in force: the HTML reports count it apart and
# no report lists its known deviation. A draft is not one of them.
RETIRED_LIFECYCLES = frozenset({"superseded", "deprecated", "archived"})
# The addresses a standard can link to.
_STANDARD_URL = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)
LINK_PROJECTION_LABELS = {
    "derives_from": "Derives from",
    "derived_by": "Derived by",
    "depends_on": "Depends on",
    "superseded_by": "Superseded by",
    "replaced_by": "Replaced by",
    "supersedes": "Supersedes",
    "relates_to": "Relates to",
}
LIFECYCLE_DESCRIPTION = """Explicit, human-controlled lifecycle state.
- draft: a requirement proposal that is not implemented yet. A project whose
  requirements are delivered with the code they describe should not keep drafts
  on its default branch.
- proposed: implemented and in force, but not frozen. It may change through the
  usual plan and review, without an explicit owner agreement.
- approved: frozen by its owner. Any significant change (normative statement,
  scenarios, criteria, deprecation or supersession) needs the owner's explicit,
  justified agreement, recorded in approved_by and approved_at. An edit that only
  adds scenarios: to the frontmatter, or only adds known_deviation: and leaves the
  body intact, leaves approved_by and approved_at unchanged unless the owner gives
  a new approval; log it in tiers/log.md naming the agreement. Allowed only where
  approval_lock is true for the requirement's tier and scope.
- deprecated: no longer in force and not replaced; kept for history.
- superseded: replaced by the requirement at superseded_by (the main replacement),
  and by those in replaced_by when there are several; kept for history.
OKF consumers read the generated status mapped by x-okf-status-projection.
"""
GUIDELINE_NAME = "requirements.guidelines.md"
DEFAULT_ID_PATTERN = r"[A-Za-z][A-Za-z0-9_-]*"
SUPPORTED_GENERATED_FIELDS = frozenset(
    {
        "derived_by",
        "supersedes",
        "implemented_in_files",
        "tested_in_files",
        "accepted_in_files",
        "default_owner_email",
        "status",
        "verified",
    }
)
_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
ACCEPTANCE_PATHS_MODE = "linked-swrs-and-acceptance-paths"
STRS_TEST_COVERAGE_MODES = (
    "linked-swrs",
    "linked-swrs-and-validation-test",
    ACCEPTANCE_PATHS_MODE,
)
STRS_TEST_COVERAGE_DESCRIPTIONS = {
    "linked-swrs": (
        "An StRS is considered as covered when it is linked to at least one SwRS and "
        "every linked SwRS has at least one test marker."
    ),
    "linked-swrs-and-validation-test": (
        "An StRS is considered as covered when it is linked to at least one SwRS, every "
        "linked SwRS has at least one test marker, and at least one validation test "
        "is defined directly for the StRS."
    ),
    ACCEPTANCE_PATHS_MODE: (
        "An StRS is considered as covered when it is linked to at least one SwRS, every "
        "linked SwRS is test-covered (every declared transition has a test marker with its "
        "fragment, or at least one test marker when none is declared) or carries its own "
        "justified annotation exemption, and the StRS is accepted: every declared main path "
        "has an acceptance marker with its fragment, or at least one fragmentless acceptance "
        "marker when no path is declared; a justified whole-StRS acceptance waiver replaces "
        "acceptance without counting as acceptance. The separate tested counter follows the "
        "test markers of the StRS paths and does not change its coverage status."
    ),
}
ACCEPTANCE_PATHS_TESTS_DEFINITION = (
    "every declared transition has a test marker with its fragment, or at least one test "
    "marker when none is declared"
)
MISSING_MARKERS_LEVELS = ("warning", "error")
"""Values of ``missing_markers``: how a requirement in force without a marker is reported."""
_NOT_IN_FORCE_LIFECYCLES = frozenset({"draft", "deprecated", "superseded"})
_MISSING_MARKER_ADVICE = (
    "Put the marker beside the code or the test that already does this; never add one only "
    "to silence this finding. If no marker can apply, ask the owner for an annotation_exemption "
    "with its exemption_reason."
)
_SCENARIO_ID_PATTERN = re.compile(r"S[1-9][0-9]*")
_ACCEPTED_IN_FILES_REFUSAL: dict[str, Any] = {
    "type": "array",
    "maxItems": 0,
    "description": (
        "Never present. @accepts_req names a StRS main path; mark a SwRS test with "
        "@tests_req <SwRS-ID>#S<n>."
    ),
}
_DOCUMENTATION_URL = "https://okf-schema.readthedocs.io/en/stable"
_SCENARIOS_DOCUMENTATION = (
    f"{_DOCUMENTATION_URL}/reference/okfreq-frontmatter.html#okfreq-declared-scenarios"
)
_EXECUTION_COST_DOCUMENTATION = (
    f"{_DOCUMENTATION_URL}/explanation/okfreq-acceptance-paths.html#okfreq-execution-cost"
)

_EARS_PLACEHOLDER = "<"
_USER_NEED_PLACEHOLDER = "<stakeholder need in the stakeholder's language>"

_STRS_BODY = """## {title}

### Normative behavior

{description}

### Preserved stakeholder intent

## User Need

{user_need}

### Rationale and constraints

<!-- Record stakeholder constraints, exclusions, or decisions that shape the
     outcome. Remove this section when there are none. -->

- <known constraint, exclusion, or rationale>
"""

_STRS_MAIN_PATHS = """### Main paths

#### Path S1: <main path title>

1. <first step the stakeholder observes>
2. <next step, up to the observable outcome>

"""

_SWRS_BODY = """## {title}

### Normative behavior

{description}

### Scenario: <nominal behavior>

- GIVEN <precondition and relevant inputs>
- WHEN <trigger or action>
- THEN <single observable, verifiable outcome>

### Scenario: <boundary or failure behavior>

- GIVEN <boundary precondition or failure>
- WHEN <trigger or action>
- THEN <observable recovery, rejection, or boundary outcome>

### Verification notes

<!-- Name the verification method, evidence, and boundaries. Do not claim
     coverage until implementation and test markers exist. -->

- Method: <test, inspection, analysis, or demonstration>
- Criteria: <objective pass condition>
"""


def ears_body(
    level: str,
    description: str,
    *,
    user_need: str | None = None,
    title: str | None = None,
    acceptance_paths: bool = False,
    scenario_kinds: bool = False,
) -> str:
    """Return the EARS scaffold for a configured tier.

    .. versionchanged:: 0.22.0
        With ``scenario_kinds``, the two scenario headings of a SwRS name their kind,
        ``(nominal)`` and ``(boundary)``.

    .. versionchanged:: 0.13.0
        Use the requirement title as the first Markdown heading.

    .. versionchanged:: 0.18.0
        With ``acceptance_paths``, the scaffold declares its scenarios with
        explicit ``S<n>`` IDs: ``### Scenario S<n>:`` headings for a SwRS and a
        ``### Main paths`` section for a StRS.

    The scaffold is deliberately full of bracketed placeholders so an agent or
    author can see exactly which parts must be filled in.

    Args:
        level:
            The configured tier name, such as ``StRS`` or ``SwRS``.
        description:
            Normative EARS behavior supplied by the author.
        user_need:
            Stakeholder need for a top-tier requirement.
        title:
            Human-readable requirement title. Defaults to the description
            when called directly without a title.
        acceptance_paths:
            Write the scaffold of mode ``linked-swrs-and-acceptance-paths``.
        scenario_kinds:
            Write the kind of each scenario of a SwRS.

    Returns:
        A Markdown body template for the tier.

    Examples:
        >>> body = ears_body("SwRS", "The tool SHALL validate the bundle.")
        >>> "### Scenario:" in body
        True
    """
    if level.lower().startswith("sw"):
        body = _SWRS_BODY.format(
            title=title if title is not None else description, description=description
        )
        if acceptance_paths:
            body = body.replace("### Scenario: <nominal", "### Scenario S1: <nominal").replace(
                "### Scenario: <boundary", "### Scenario S2: <boundary"
            )
        if scenario_kinds:
            body = body.replace(": <nominal", " (nominal): <nominal").replace(
                ": <boundary", " (boundary): <boundary"
            )
        return body
    body = _STRS_BODY.format(
        title=title if title is not None else description,
        description=description,
        user_need=user_need or _USER_NEED_PLACEHOLDER,
    )
    if acceptance_paths:
        body = body.replace(
            "### Preserved stakeholder intent",
            _STRS_MAIN_PATHS + "### Preserved stakeholder intent",
            1,
        )
    return body


def body_is_unfilled(text: str) -> bool:
    """Report whether a requirement body still contains EARS placeholders.

    Args:
        text:
            The full Markdown document text.

    Returns:
        ``True`` when the body is missing, is only a stub, or still contains
        bracketed placeholders from the scaffold.

    Examples:
        >>> body_is_unfilled("---\\nid: example\\n---\\n\\nThe tool SHALL work.\\n")
        False
    """
    _, body = extract_frontmatter(text)
    stripped = body.strip()
    if not stripped or "SHALL" not in stripped:
        return True
    return bool(re.search(r"<[a-z][^>\n]{3,}>", stripped, flags=re.IGNORECASE))


class RequirementError(ValueError):
    """Raised when a requirements operation cannot be completed safely."""


class _MissingConfigError(RequirementError):
    """The bundle has no ``config.yml``; the command line words it with the folder given."""


def bundle_path(path: Path) -> Path:
    """Resolve the requirements bundle root that owns ``config.yml``.

    The bundle root holds ``config.yml``, ``guidelines/``, and generated
    reports. Requirement documents and their schema live under
    :func:`tiers_path`.

    Args:
        path:
            A project directory or an already-initialized bundle directory.

    Returns:
        The resolved bundle root, which may not exist yet.

    Examples:
        >>> bundle_path(Path("project"))
        PosixPath('project/.agents/requirements')
    """
    if (path / "config.yml").is_file():
        return path
    if (path / "tiers" / "config.yml").is_file():  # legacy config placement
        return path / "tiers"
    for candidate in (
        path / "requirements",
        path / ".agents" / "requirements",
        path / ".github" / "requirements",
    ):
        if (candidate / "config.yml").is_file():
            return candidate
    if path.name in {"requirements", "tiers"}:
        return path
    return path / ".agents" / "requirements"


def tiers_path(root: Path) -> Path:
    """Resolve the directory holding requirement documents and ``_schema/``.

    Args:
        root:
            The bundle root returned by :func:`bundle_path`.

    Returns:
        ``root / "tiers"`` for split bundles, or ``root`` for legacy flat
        bundles that keep documents beside ``config.yml``.
    """
    tiers = root / "tiers"
    if tiers.is_dir():
        return tiers
    return root


def project_path(root: Path) -> Path:
    """Resolve the project root that scope directories are relative to.

    Args:
        root:
            The bundle root returned by :func:`bundle_path`.

    Returns:
        The directory containing the project sources and tests.
    """
    if root.name == "tiers":  # legacy bundle nested under requirements/
        root = root.parent
    if root.parent.name in {".agents", ".github"}:
        return root.parent.parent
    return root.parent


def _atomic_write(path: Path, text: str) -> None:  # pragma: no cover - OS failure cleanup
    """Write text atomically in the destination directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        # Bytes, not text: a text-mode write turns "\n" into "\r\n" on Windows.
        data = text.replace("\r\n", "\n")
        if newline_of(path) == "\r\n":
            data = data.replace("\n", "\r\n")
        with os.fdopen(fd, "wb") as stream:
            stream.write(data.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                # Windows refuses a replace while a scanner briefly holds the target open.
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def init_requirements(path: Path, force: bool = False) -> Path:
    """Create a complete standalone requirements bundle.

    See :func:`initialize_bundle` for the guideline outcome.

    Args:
        path:
            A project directory or an explicit bundle directory.
        force:
            When ``True``, merge into a non-empty directory and replace the
            installed guideline with the packaged one.

    Returns:
        The created bundle root.
    """
    return initialize_bundle(path, force)[0]


def initialize_bundle(path: Path, force: bool = False) -> tuple[Path, str]:
    """Create a complete standalone requirements bundle and report the guideline outcome.

    The bundle is split: ``config.yml``, ``guidelines/``, and generated reports
    live at the bundle root, while ``_schema/`` and the configured tier folders
    live under ``tiers/``.

    Args:
        path:
            A project directory or an explicit bundle directory.
        force:
            When ``True``, merge into a non-empty directory without replacing
            existing files, except the installed guideline, which is replaced
            by the packaged text. Project rules belong in a separate file of
            ``guidelines/`` (for example ``project.guidelines.md``), which
            initialization never touches.

    Returns:
        The bundle root and the guideline outcome: ``"installed"``, ``"replaced"``,
        ``"up to date"`` or ``"kept"`` (an existing guideline without ``force``).

    Raises:
        RequirementError:
            If the target exists, is not empty, and ``force`` is
            not set.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root, outcome = initialize_bundle(Path(directory) / "requirements")
        ...     (root / "config.yml").is_file(), outcome
        (True, 'installed')
    """
    root = bundle_path(path)
    if root.exists() and any(root.iterdir()) and not force:
        raise RequirementError(f"'{root}' is not empty; use --force to merge explicitly")
    tiers = root / "tiers"
    for folder in (root / "guidelines", tiers / "_schema", tiers / "strs", tiers / "swrs"):
        folder.mkdir(parents=True, exist_ok=True)
    index = "---\nokf_version: '0.3'\nrequirements_layer: okfreq\n---\n\n# Requirements\n"

    def schema_text(level: str) -> str:
        """Return a valid generated schema for the requested level."""
        base: dict[str, Any] = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "base.schema.yaml",
            "title": "okfreq requirement base profile",
            "type": "object",
            "properties": {
                "type": {
                    "type": "string",
                    "description": "Document type; selects which tier profile applies.",
                },
                "id": {
                    "type": "string",
                    "description": "Human-readable requirement identifier, e.g. SwRS-CORE-002.",
                },
                "uuid": {
                    "type": "string",
                    "format": "uuid",
                    "description": "Stable UUIDv4 identifying this requirement across renames.",
                },
                "title": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Short present-tense name of the requirement: "
                        "no imperative, no final period."
                    ),
                },
                "description": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Full requirement statement in EARS or plain prose.",
                },
                "project": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Project code this requirement belongs to.",
                },
                "scope": {
                    "type": "string",
                    "minLength": 1,
                    "description": "Functional scope, e.g. Core, Safety, Connectivity.",
                },
                DEFAULT_LIFECYCLE_FIELD: {
                    "type": "string",
                    "enum": list(LIFECYCLES),
                    "description": LiteralScalarString(LIFECYCLE_DESCRIPTION),
                    "x-okf-status-projection": dict(STATUS_PROJECTION),
                },
                "status": {
                    "type": "string",
                    "enum": ["draft", "stable", "deprecated"],
                    "description": (
                        "Generated OKF lifecycle (OKF section 5.4), mapped from "
                        f"{DEFAULT_LIFECYCLE_FIELD} by x-okf-status-projection, so a plain "
                        "OKF consumer reads it. Never edit it by hand."
                    ),
                },
                "owner_email": {
                    "type": "string",
                    "format": "email",
                    "description": (
                        "Authored owner of this requirement. Overrides default_owner_email; "
                        "the owner approves the requirement and any change to it once "
                        "approved."
                    ),
                },
                "default_owner_email": {
                    "type": "string",
                    "format": "email",
                    "description": (
                        "Generated owner from config.yml: scopes.<scope>.tiers.<tier>."
                        "owner_email, else scopes.<scope>.owner_email, else "
                        "tiers.<tier>.owner_email. Absent when none is configured. "
                        "owner_email, when set, replaces it."
                    ),
                },
                "approved_by": {
                    "type": "string",
                    "format": "email",
                    "description": (
                        "Email of the owner who approved the current content. Required "
                        "when the lifecycle is approved; set only on the owner's explicit "
                        "agreement, never by an agent's own decision."
                    ),
                },
                "approved_at": {
                    "type": "string",
                    "format": "date-time",
                    "description": (
                        "ISO 8601 datetime with an explicit UTC offset (for example "
                        "2026-10-28T09:00:00+01:00) of the owner's approval of the current "
                        "content. Required when the lifecycle is approved; updated with "
                        "every agreed change."
                    ),
                },
                "verified": {
                    "type": "object",
                    "properties": {
                        "by": {"type": "string"},
                        "at": {"type": "string", "format": "date-time"},
                    },
                    "description": (
                        "Generated OKF trust event (OKF section 5.2): by human:<approved_by> "
                        "at approved_at, so an approved requirement reads as human-reviewed. "
                        "Never edit it by hand."
                    ),
                },
                "origin": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Where the requirement came from, e.g. native, imported, elicited."
                    ),
                },
                "tier": {
                    "type": "string",
                    "description": "Requirement tier; must match the document's directory profile.",
                },
                "known_deviation": {
                    "type": "string",
                    "minLength": 1,
                    "description": (
                        "Where the behaviour deviates from the standard its scope follows "
                        "(scopes.<scope>.follows in config.yml): the section or example "
                        "concerned, and what the product does instead, in one or two sentences "
                        "of inline Markdown. Absent when there is no known deviation."
                    ),
                },
                "derives_from": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                            "tooltip_shows_fields": ["description"],
                            "preview_shows_fields": ["description"],
                        },
                    },
                    "description": "Upstream requirement IDs this one is derived from.",
                },
                "derived_by": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                            "tooltip_shows_fields": ["description"],
                            "preview_shows_fields": ["description"],
                        },
                    },
                    "description": "Downstream requirement IDs deriving this one.",
                },
                "depends_on": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                        },
                    },
                    "description": "Other requirement IDs this one depends on.",
                },
                "superseded_by": {
                    "type": "string",
                    "x-okf-link": {
                        "resolution": "path-field",
                        "syntax": "plain",
                        "tooltip_shows_fields": ["description"],
                        "preview_shows_fields": ["description"],
                    },
                    "description": (
                        "Path of the requirement that replaces this one, the main replacement, "
                        "written from tiers/ as in /swrs/core/SwRS-EXAMPLE-CORE-002.md; "
                        "required when the lifecycle is superseded and forbidden otherwise."
                    ),
                },
                "replaced_by": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                            "tooltip_shows_fields": ["description"],
                            "preview_shows_fields": ["description"],
                        },
                    },
                    "description": (
                        "IDs of the other requirements that replace this one, besides the "
                        "main one at superseded_by; allowed only beside superseded_by."
                    ),
                },
                "supersedes": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                            "tooltip_shows_fields": ["description"],
                            "preview_shows_fields": ["description"],
                        },
                    },
                    "description": "Generated IDs of the requirements this one replaces.",
                },
                "relates_to": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "filename-stem",
                            "syntax": "plain",
                            "id_marker": "id",
                            "tooltip_shows_fields": ["description"],
                            "preview_shows_fields": ["description"],
                        },
                    },
                    "description": (
                        "Requirement IDs this one is laterally related to; carries no "
                        "derivation, supersession or coverage meaning."
                    ),
                },
                "scenarios": {
                    "type": "array",
                    "minItems": 1,
                    "description": (
                        "Authored main paths (StRS) or transition scenarios (SwRS). Each id "
                        "S<n> is stable and never reused, even after its scenario is removed. "
                        "Test markers name one with a #S<n> fragment."
                    ),
                    "items": {
                        "type": "object",
                        "required": ["id", "title"],
                        "additionalProperties": False,
                        "properties": {
                            "id": {"type": "string", "pattern": "^S[1-9][0-9]*$"},
                            "title": {"type": "string", "minLength": 1},
                        },
                    },
                },
            },
            "required": [
                "type",
                "id",
                "uuid",
                "title",
                "description",
                "project",
                "scope",
                DEFAULT_LIFECYCLE_FIELD,
                "origin",
                "tier",
            ],
            "additionalProperties": True,
        }
        base_properties = cast("dict[str, dict[str, Any]]", base["properties"])
        for name, label in LINK_PROJECTION_LABELS.items():
            prop = base_properties[name]
            annotated = prop if "x-okf-link" in prop else prop["items"]
            annotated["x-okf-link"]["link-projection"] = label
        if level == "base":
            return dump_yaml(base) + "\n"
        tier = "StRS" if level == "strs" else "SwRS"
        properties: dict[str, Any] = {
            "type": {
                "const": tier,
                "description": (
                    "Fixed document type for stakeholder requirements."
                    if tier == "StRS"
                    else "Fixed document type for software requirements."
                ),
            },
            "tier": {
                "const": tier,
                "description": (
                    "Fixed tier for stakeholder requirements."
                    if tier == "StRS"
                    else "Fixed tier for software requirements."
                ),
            },
        }
        required = ["type", "tier"]
        conditions: dict[str, Any] = {}
        if tier == "StRS":
            properties["user_need"] = {
                "type": "string",
                "minLength": 1,
                "description": "The stakeholder need this requirement formalizes.",
            }
            required.append("user_need")
            properties["acceptance_exemption"] = {
                "type": "boolean",
                "description": (
                    "Authored waiver of the acceptance condition for the whole StRS, "
                    "for a requirement that cannot be acceptance-tested automatically. "
                    "Requires acceptance_exemption_reason; it is never acceptance evidence."
                ),
            }
            properties["acceptance_exemption_reason"] = {
                "type": "string",
                "description": (
                    "Why automated acceptance is not possible for this StRS; the owner "
                    "reviews it under the project's approval rules."
                ),
            }
            for field, marker, description in (
                ("tested_in_files", "@tests_req", "Generated test paths."),
                (
                    "accepted_in_files",
                    "@accepts_req",
                    "Generated acceptance-test paths: files of @accepts_req markers that "
                    "count, in mode linked-swrs-and-acceptance-paths.",
                ),
            ):
                properties[field] = {
                    "type": "array",
                    "description": description,
                    "items": {
                        "type": "string",
                        "x-okf-link": {
                            "resolution": "project-relative",
                            "syntax": "plain",
                            "basename_marker": marker,
                            "id_marker": "id",
                            "show_line_number": True,
                        },
                    },
                }
            conditions = {
                "if": {
                    "properties": {"acceptance_exemption": {"const": True}},
                    "required": ["acceptance_exemption"],
                },
                "then": {
                    "required": ["acceptance_exemption_reason"],
                    "properties": {"acceptance_exemption_reason": {"minLength": 1}},
                },
            }
        else:
            properties["annotation_exemption"] = {
                "type": "boolean",
                "description": "True when this requirement is exempt from coverage annotations.",
            }
            required.append("annotation_exemption")
            properties["implemented_in_files"] = {
                "type": "array",
                "description": "Generated source paths.",
                "items": {
                    "type": "string",
                    "x-okf-link": {
                        "resolution": "project-relative",
                        "syntax": "plain",
                        "basename_marker": "@implements_req",
                        "id_marker": "id",
                        "show_line_number": True,
                    },
                },
            }
            properties["tested_in_files"] = {
                "type": "array",
                "description": "Generated test paths.",
                "items": {
                    "type": "string",
                    "x-okf-link": {
                        "resolution": "project-relative",
                        "syntax": "plain",
                        "basename_marker": "@tests_req",
                        "id_marker": "id",
                        "show_line_number": True,
                    },
                },
            }
            properties["accepted_in_files"] = dict(_ACCEPTED_IN_FILES_REFUSAL)
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": f"{level}.schema.yaml",
            "title": f"okfreq {level} requirement profile",
            "description": (
                "StRS records stakeholder intent and carries no implementation fields. "
                "Stakeholder test coverage is computed from linked SwRS according to "
                "configuration; in mode linked-swrs-and-acceptance-paths it also carries "
                "the generated tested_in_files and accepted_in_files."
                if tier == "StRS"
                else "SwRS defines observable software behavior and its traceability."
            ),
            "allOf": [
                {"$ref": "base.schema.yaml"},
                {"type": "object", "properties": properties, "required": required, **conditions},
            ],
        }
        return dump_yaml(schema) + "\n"

    generated_files = {
        root / "config.yml": DEFAULT_CONFIG,
        tiers / "_schema" / "base.schema.yaml": schema_text("base"),
        tiers / "_schema" / "strs.schema.yaml": schema_text("strs"),
        tiers / "_schema" / "swrs.schema.yaml": schema_text("swrs"),
        tiers / "index.md": index,
        tiers / "log.md": f"# Update Log\n\n## {datetime.date.today().isoformat()}\n",
    }
    for destination, content in generated_files.items():
        if not destination.exists():
            _atomic_write(destination, content)
    return root, _install_guideline(root, replace=force)


_OWN_MARKER_LINE = re.compile(
    r"^[ \t]*(?:(?:#|//|/\*|\*|<!--)[ \t]*)?@(?:implements|tests|accepts)_req[ \t]+"
    r"[A-Za-z][A-Za-z0-9_-]*"
    r"[ \t]*(?:-->|\*/)?[ \t]*\r?\n(?:[ \t]*\r?\n)?",
    re.MULTILINE,
)


def _strip_own_markers(text: str) -> str:
    """Remove the line-level requirement markers of okf-schema's own bundle.

    The packaged guideline is evidence for okf-schema's requirements, so it
    carries markers that must not leak into the project it is installed in.

    Args:
        text:
            The packaged guideline text.

    Returns:
        The text without marker lines (and one blank line that followed each).

    Examples:
        >>> _strip_own_markers("# T\\n\\n<!-- @implements_req SwRS-A-001 -->\\n\\nBody\\n")
        '# T\\n\\nBody\\n'
    """
    return _OWN_MARKER_LINE.sub("", text)


def _install_guideline(root: Path, replace: bool = False) -> str:
    """Copy the packaged requirements guideline into the bundle.

    .. versionchanged:: 0.23.0
        An installed guideline that is not UTF-8 raises :class:`RequirementError` and is
        left as it is, instead of raising ``UnicodeDecodeError``.

    Args:
        root:
            The bundle root.
        replace:
            Replace an existing guideline with the packaged text.

    Returns:
        ``"installed"`` when it was missing, ``"replaced"`` or ``"up to date"``
        when ``replace`` is set, and ``"kept"`` when it exists and ``replace`` is not.
    """
    destination = root / "guidelines" / GUIDELINE_NAME
    existed = destination.exists()
    if existed and not replace:
        return "kept"
    source = files("okf_schema.data.requirements").joinpath("guidelines").joinpath(GUIDELINE_NAME)
    with as_file(source) as resolved:
        text = _strip_own_markers(Path(resolved).read_text(encoding="utf-8"))
    if existed:
        installed = decode_file(destination)
        if isinstance(installed, Undecodable):
            raise RequirementError(not_utf8_error(destination, installed).message)
        if installed == text:
            return "up to date"
    _atomic_write(destination, text)
    return "replaced" if existed else "installed"


def _read_configuration(path: Path) -> dict[str, Any]:
    """Parse the configuration file *path*, refusing it in one line that says why.

    Args:
        path:
            A ``config.yml``, or a configuration to import.

    Returns:
        The parsed YAML.

    Raises:
        RequirementError:
            If the file is not UTF-8, or holds no YAML that can be read.
        OSError:
            If the file cannot be opened.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     source = Path(directory) / "config.yml"
        ...     _ = source.write_text("custom: true\\n", encoding="utf-8")
        ...     _read_configuration(source)["custom"]
        True
    """
    refusal = f"invalid configuration: {path}"
    text = decode_file(path)
    if isinstance(text, Undecodable):
        raise RequirementError(f"{refusal}: {text.cause}; save the file as UTF-8")
    data = parse_yaml(text)
    if data is None:
        problem = value_problem(text)
        raise RequirementError(f"{refusal}: {problem}; correct the value" if problem else refusal)
    return data


def load_config(root: Path) -> dict[str, Any]:
    """Load and normalize the requirements configuration.

    .. versionchanged:: 0.22.0
        Refuse an unsupported ``missing_markers``. Its default is not written into the
        returned configuration.

    .. versionchanged:: 0.22.0
        Refuse a wrong ``wording`` setting. No default of its rules is written into the
        returned configuration.

    .. versionchanged:: 0.23.0
        A missing ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    .. versionchanged:: 0.23.0
        A ``config.yml`` that is not UTF-8, or holds a value the parser cannot read, raises
        :class:`RequirementError` with that cause.

    Args:
        root:
            Bundle root containing ``config.yml``.

    Returns:
        The parsed configuration with defaults for optional settings, ``missing_markers``
        excepted: it is absent unless ``config.yml`` sets it.

    Raises:
        RequirementError:
            If there is no ``config.yml`` (the message names the file), if it is empty,
            cannot be parsed as a mapping or holds an unsupported
            ``strs_test_coverage_mode``, ``missing_markers`` or ``wording``.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     load_config(root)["id_policy"]
        'scope-prefix-sequence'
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-005
    try:
        data = _read_configuration(root / "config.yml")
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise _MissingConfigError(f"missing configuration file: {root / 'config.yml'}") from exc
    if "tiers" not in data and "levels" not in data:
        data["tiers"] = {}
    data.setdefault("scopes", {"default": {"source_dirs": ["src"], "test_dirs": ["tests"]}})
    data.setdefault("markers", {})
    data["markers"].setdefault("implements", "@implements_req")
    data["markers"].setdefault("tests", "@tests_req")
    data["markers"].setdefault("accepts", "@accepts_req")
    data["markers"].setdefault("id_pattern", DEFAULT_ID_PATTERN)
    lifecycle = data.setdefault("lifecycle", {})
    if "values" not in lifecycle:
        lifecycle.setdefault("field", DEFAULT_LIFECYCLE_FIELD)
    data.setdefault("id_policy", "scope-prefix-sequence")
    data.setdefault("generated_fields", sorted(SUPPORTED_GENERATED_FIELDS))
    data.setdefault("strs_test_coverage_mode", "linked-swrs")
    # No default for ``missing_markers`` or ``wording``: ``merge_config`` would save it and
    # then refuse an incoming value.
    _check_config(data)
    data["retired_ids"] = _retired_ids(data)
    return data


def _check_config(config: dict[str, Any]) -> None:
    """Refuse the settings no command can read; *config* is left as it is.

    ``load_config`` checks what it read and ``merge_config`` what it is about to write, so
    that a configuration once written can be loaded again.

    Raises:
        RequirementError:
            Naming the first wrong setting.
    """
    if "tiers" in config and "levels" in config:
        raise RequirementError(
            "config.yml declares both tiers and the legacy levels key; keep tiers only"
        )
    _marker_keywords(config["markers"])
    _strs_test_coverage_mode(config)
    _missing_markers_level(config)
    _wording_rules(config)
    _retired_ids(config)


def _marker_keywords(markers: Mapping[str, Any]) -> dict[str, str]:
    """Return the keyword of each marker kind, refusing two kinds that share one."""
    keywords = {
        "implements": str(markers.get("implements", "@implements_req")),
        "tests": str(markers.get("tests", "@tests_req")),
        "accepts": str(markers.get("accepts", "@accepts_req")),
    }
    seen: dict[str, str] = {}
    for kind, keyword in keywords.items():
        if keyword in seen:
            raise RequirementError(
                f"markers.{seen[keyword]} and markers.{kind} use the same keyword {keyword}"
            )
        seen[keyword] = kind
    return keywords


def _retired_ids(config: dict[str, Any]) -> list[str]:
    """Return the validated ``retired_ids`` list, empty when it is not configured."""
    value = config.get("retired_ids")
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise RequirementError("invalid retired_ids: expected a list of requirement ID strings")
    return [str(item) for item in value]


def _strs_test_coverage_mode(config: dict[str, Any]) -> str:
    """Return the configured StRS test-coverage rule."""
    mode = str(config.get("strs_test_coverage_mode", "linked-swrs"))
    if mode not in STRS_TEST_COVERAGE_MODES:
        allowed = ", ".join(STRS_TEST_COVERAGE_MODES)
        raise RequirementError(
            f"unsupported strs_test_coverage_mode: {mode}; expected one of: {allowed}"
        )
    return mode


def _missing_markers_level(config: dict[str, Any]) -> str:
    """Return how a requirement in force without a marker is reported."""
    level = str(config.get("missing_markers", "warning"))
    if level not in MISSING_MARKERS_LEVELS:
        allowed = ", ".join(MISSING_MARKERS_LEVELS)
        raise RequirementError(f"unsupported missing_markers: {level}; expected one of: {allowed}")
    return level


def _wording_rules(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the wording rules that are on, refusing a wrong setting."""
    try:
        return read_settings(config.get("wording"), [str(tier) for tier in config_tiers(config)])
    except WordingError as exc:
        raise RequirementError(str(exc)) from exc


def _id_pattern(config: dict[str, Any]) -> re.Pattern[str]:
    """Compile the configured requirement-ID pattern."""
    value = str(config.get("markers", {}).get("id_pattern", DEFAULT_ID_PATTERN))
    try:
        return re.compile(value)
    except re.error as exc:
        raise RequirementError(f"invalid markers.id_pattern: {exc}") from exc


def config_tiers(config: dict[str, Any]) -> dict[str, Any]:
    """Return the configured tiers, read from ``tiers`` or the legacy ``levels`` key.

    .. versionadded:: 0.16.0

    Args:
        config:
            A configuration returned by :func:`load_config`.

    Returns:
        Tier names mapped to their settings; empty when none is configured.

    Examples:
        >>> config_tiers({"levels": {"StRS": {"folder": "strs"}}})
        {'StRS': {'folder': 'strs'}}
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    tiers = config.get("tiers", config.get("levels", {}))
    return tiers if isinstance(tiers, dict) else {}


def lifecycle_field(config: dict[str, Any]) -> str:
    """Return the frontmatter field that holds the lifecycle state.

    .. versionadded:: 0.16.0

    Args:
        config:
            A configuration returned by :func:`load_config`.

    Returns:
        ``lifecycle.field`` from the configuration, ``"req_lifecycle"`` by default.

    .. versionchanged:: 0.17.0
        The default field is ``req_lifecycle``, distinct from the OKF ``status``.

    Examples:
        >>> lifecycle_field({"lifecycle": {"field": "state"}})
        'state'
    """
    lifecycle = config.get("lifecycle", {})
    if isinstance(lifecycle, dict):
        return str(lifecycle.get("field", DEFAULT_LIFECYCLE_FIELD))
    return DEFAULT_LIFECYCLE_FIELD


def lifecycle_values(root: Path, config: dict[str, Any]) -> list[str]:
    """Return the accepted lifecycle values.

    The values come from the ``enum`` of the lifecycle field in
    ``tiers/_schema/base.schema.yaml``. A legacy ``lifecycle.values`` list in
    ``config.yml`` still takes precedence. Without either, the built-in values apply.

    .. versionadded:: 0.16.0

    Args:
        root:
            The bundle root.
        config:
            A configuration returned by :func:`load_config`.

    Returns:
        The accepted lifecycle values.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     lifecycle_values(root, load_config(root))
        ['draft', 'proposed', 'approved', 'deprecated', 'superseded']
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    lifecycle = config.get("lifecycle", {})
    if isinstance(lifecycle, dict) and isinstance(lifecycle.get("values"), list):
        return [str(value) for value in lifecycle["values"]]
    schema_file = tiers_path(root) / "_schema" / "base.schema.yaml"
    if schema_file.is_file():
        # A schema that cannot be read gives no values here; validation reports it (W17).
        text = decode_file(schema_file)
        schema = None if isinstance(text, Undecodable) else parse_yaml(text)
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        field = properties.get(lifecycle_field(config)) if isinstance(properties, dict) else None
        if isinstance(field, dict) and isinstance(field.get("enum"), list):
            return [str(value) for value in field["enum"]]
    return list(LIFECYCLES)


def owner_policy(config: dict[str, Any], tier: str, scope: str) -> tuple[bool, str | None]:
    """Resolve the approval lock and the default owner of a tier in a scope.

    ``scopes.<scope>.tiers.<tier>`` wins over ``scopes.<scope>`` (owner only),
    which wins over ``tiers.<tier>``. A ``null`` ``approval_lock`` counts as
    unset. Without ``approval_lock`` anywhere, a top tier (no ``derives_from``)
    is lockable and a derived tier is not. An unknown scope uses the tier settings.

    .. versionadded:: 0.16.0

    Args:
        config:
            A configuration returned by :func:`load_config`.
        tier:
            Requirement tier, such as ``StRS``.
        scope:
            Requirement scope, matched case-insensitively.

    Returns:
        Whether ``approved`` is allowed, and the default owner email or ``None``.

    Examples:
        >>> config = {
        ...     "tiers": {"SwRS": {"derives_from": ["StRS"], "owner_email": "a@x.org"}},
        ...     "scopes": {"ui": {"tiers": {"SwRS": {"approval_lock": True}}}},
        ... }
        >>> owner_policy(config, "SwRS", "UI")
        (True, 'a@x.org')
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    tier_config = config_tiers(config).get(tier)
    tier_config = tier_config if isinstance(tier_config, dict) else {}
    scope_config: dict[str, Any] = {}
    scopes = config.get("scopes", {})
    if isinstance(scopes, dict):
        for name, value in scopes.items():
            if str(name).casefold() == scope.casefold() and isinstance(value, dict):
                scope_config = value
                break
    scope_tiers = scope_config.get("tiers", {})
    scope_tier = scope_tiers.get(tier) if isinstance(scope_tiers, dict) else None
    scope_tier = scope_tier if isinstance(scope_tier, dict) else {}
    # An absent or null approval_lock is unset: fall back to the broader setting.
    lock = scope_tier.get("approval_lock")
    if lock is None:
        lock = tier_config.get("approval_lock")
    if lock is None:
        lock = not tier_config.get("derives_from")
    owner = (
        scope_tier.get("owner_email")
        or scope_config.get("owner_email")
        or tier_config.get("owner_email")
    )
    return lock is True, str(owner) if owner else None


def natural_key(value: str) -> list[Any]:
    """Return a sort key that orders the numbers inside an ID by value (``-9`` before ``-10``).

    .. versionchanged:: 0.20.0
        Moved here from ``html_model``, which still exports it, so that the
        scope order and ``W005`` share it.

    Examples:
        >>> sorted(["a-10", "a-9"], key=natural_key)
        ['a-9', 'a-10']
    """
    return [
        (0, int(part), "") if part.isdigit() else (1, 0, part)
        for part in re.split(r"(\d+)", value.lower())
        if part
    ]


def _scope_text(value: Any) -> str | None:
    """Return a title or a description as text, or ``None`` when it is not a non-empty text."""
    return str(value).strip() if isinstance(value, str) and value.strip() else None


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def scope_descriptions(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the title, description and apart flag of each described scope, in file order.

    A scope is *described* when ``config.yml`` gives it a ``title``, a ``description`` or
    ``apart: true``. A value that is not allowed (an empty title, ``apart: "yes"``) counts as
    absent here; :func:`validate_requirements` reports it. Names are compared exactly, letter
    case included, so ``payments`` and ``Payments`` are two scopes.

    .. versionadded:: 0.20.0

    Args:
        config:
            The configuration returned by :func:`load_config`.

    Returns:
        A mapping of scope name to the keys it has among ``title`` and ``description``
        (plain text) and ``apart`` (a boolean); scopes that are not described are left out.

    Examples:
        >>> scope_descriptions({"scopes": {"a": {"title": "A", "apart": False}, "b": {}}})
        {'a': {'title': 'A', 'apart': False}}
        >>> scope_descriptions({"scopes": {"a": {"title": " "}}})
        {}
    """
    scopes = config.get("scopes", {})
    described: dict[str, dict[str, Any]] = {}
    for name, value in scopes.items() if isinstance(scopes, dict) else []:
        if not isinstance(value, dict):
            continue
        keys: dict[str, Any] = {}
        for key in ("title", "description"):
            text = _scope_text(value.get(key))
            if text is not None:
                keys[key] = text
        if isinstance(value.get("apart"), bool):
            keys["apart"] = value["apart"]
        if "title" in keys or "description" in keys or keys.get("apart") is True:
            described[str(name)] = keys
    return described


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def scope_order(config: dict[str, Any], scopes: Iterable[str]) -> list[str]:
    """Return the scopes in the order every report shows them.

    The described scopes come first, in the order of ``config.yml``; then the configured scopes
    that are not described, in the order of the file; then the others, in natural order.

    .. versionadded:: 0.20.0

    Args:
        config:
            The configuration returned by :func:`load_config`.
        scopes:
            The scopes to order; a configured scope that is not among them is left out.

    Returns:
        The ordered scope names.

    Examples:
        >>> config = {"scopes": {"b": {}, "a": {"title": "A"}}}
        >>> scope_order(config, ["a", "b", "c10", "c9"])
        ['a', 'b', 'c9', 'c10']
    """
    wanted = {str(scope) for scope in scopes}
    configured = config.get("scopes", {})
    names = [str(name) for name in (configured if isinstance(configured, dict) else {})]
    described = scope_descriptions(config)
    first = [name for name in described if name in wanted]
    second = [name for name in names if name in wanted and name not in described]
    rest = sorted(wanted - set(first) - set(second), key=lambda name: (natural_key(name), name))
    return [*first, *second, *rest]


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def _scope_description_findings(
    config: dict[str, Any], requirements: Mapping[str, tuple[Path, dict[str, Any], str]]
) -> list[str]:
    """Return the errors in scope titles, descriptions and ``apart``, and the ``W005`` warnings.

    A wrong value is an error whether or not the bundle has requirements. ``W005`` names a
    described scope that no requirement has, and is silent while the bundle has no requirement.
    """
    findings: list[str] = []
    scopes = config.get("scopes", {})
    for name, value in scopes.items() if isinstance(scopes, dict) else []:
        if not isinstance(value, dict):
            continue
        for key in ("title", "description"):
            if value.get(key) is not None and _scope_text(value[key]) is None:
                findings.append(f"config.yml: scopes.{name}.{key} must be a non-empty text")
        if value.get("apart") is not None and not isinstance(value["apart"], bool):
            findings.append(f"config.yml: scopes.{name}.apart must be true or false")
    if not requirements:
        return findings
    used = {str(data.get("scope", "")) for _, data, _ in requirements.values()}
    for name in scope_descriptions(config):
        if name in used:
            continue
        near = sorted(
            (u for u in used if u != name and u.casefold() == name.casefold()),
            key=lambda other: (natural_key(other), other),
        )
        hint = f"; requirements use {', '.join(near)}: correct the letter case" if near else ""
        findings.append(
            f"W005 config.yml: scopes.{name} is described but no requirement has this scope{hint}"
        )
    return findings


def _one_line(text: str) -> str:
    """Return ``text`` on one line: each line break, with the spaces around it, is one space."""
    return re.sub(r"\s*[\r\n]+\s*", " ", text.strip())


def _plain_text(value: Any) -> str | None:
    """Return a non-empty text with single spaces, or ``None`` for anything else."""
    return " ".join(value.split()) if isinstance(value, str) and value.strip() else None


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _read_standards(root: Path) -> tuple[dict[str, dict[str, str]], dict[str, list[str]]]:
    """Read the ``follows`` of each scope from ``config.yml``.

    The file is read without :func:`load_config`, which turns dates into text: an
    unquoted ``version`` is refused instead of being shown as YAML changed it.

    Args:
        root:
            Bundle root whose ``config.yml`` :func:`load_config` has accepted.

    Returns:
        The standard of each scope with a usable ``follows.name`` (``name``, then
        ``version`` and ``url`` when they are usable), and the errors of each scope
        whose ``follows`` is wrong.
    """
    raw = make_yaml().load((root / "config.yml").read_text(encoding="utf-8"))
    scopes = raw.get("scopes") if isinstance(raw, dict) else None
    standards: dict[str, dict[str, str]] = {}
    findings: dict[str, list[str]] = {}
    for key, value in scopes.items() if isinstance(scopes, dict) else []:
        follows = value.get("follows") if isinstance(value, dict) else None
        if follows is None:
            continue
        scope = str(key)
        at = f"config.yml: scopes.{scope}.follows"
        if not isinstance(follows, dict):
            findings[scope] = [
                f"{at} must be a mapping with a name, and optionally a version and a url"
            ]
            continue
        problems: list[str] = []
        standard: dict[str, str] = {}
        name = _plain_text(follows.get("name"))
        if name is None:
            problems.append(f"{at}.name must be a non-empty text")
        else:
            standard["name"] = name
        if follows.get("version") is not None:
            number = _plain_text(follows["version"])
            if number is None:
                problems.append(
                    f"{at}.version must be a non-empty text; put it between quotes, as in '0.29'"
                )
            else:
                standard["version"] = number
        url = follows.get("url")
        if url is not None:
            if isinstance(url, str) and _STANDARD_URL.fullmatch(url.strip()):
                standard["url"] = url.strip()
            else:
                problems.append(f"{at}.url must be an http:// or https:// address")
        if name is not None:
            standards[scope] = standard
        if problems:
            findings[scope] = problems
    return standards, findings


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _known_deviation(data: Mapping[str, Any], text: str) -> str | None:
    """Return the ``known_deviation`` of a requirement on one line.

    Args:
        data:
            The frontmatter as :func:`load_requirements` returned it.
        text:
            The whole requirement file, read again to tell a text from an unquoted
            date, which *data* already holds as text.

    Returns:
        ``None`` when the field is absent or is not a non-empty text.
    """
    value = data.get("known_deviation")
    if not isinstance(value, str) or not value.strip():
        return None
    frontmatter, _ = extract_frontmatter(text)
    written = make_yaml().load(frontmatter or "")["known_deviation"]
    return _one_line(value) if isinstance(written, str) else None


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _deviation_findings(
    file: PurePath,
    identifier: str,
    data: Mapping[str, Any],
    text: str,
    lifecycle_key: str,
    followed: set[str],
) -> list[str]:
    """Return the error of a wrong ``known_deviation`` and the ``W008`` warning.

    ``W008`` names a deviation whose scope is not among *followed*, the scopes that
    ``config.yml`` gives a ``follows``: a wrong ``follows`` has its own error. It is
    silent for a retired requirement.
    """
    if "known_deviation" not in data:
        return []
    findings: list[str] = []
    if _known_deviation(data, text) is None:
        findings.append(f"{file}: known_deviation must be a non-empty text")
    scope = str(data.get("scope") or "")
    if not scope or scope in followed or str(data.get(lifecycle_key)) in RETIRED_LIFECYCLES:
        return findings
    near = sorted(
        (other for other in followed if other.casefold() == scope.casefold()),
        key=lambda other: (natural_key(other), other),
    )
    hint = (
        f" config.yml gives follows to {', '.join(near)}: correct the letter case." if near else ""
    )
    findings.append(
        f"W008 {file}: {identifier} has a known_deviation, but its scope {scope} follows no "
        f"standard. Name the standard in scopes.{scope}.follows of config.yml, or remove the "
        f"field.{hint}"
    )
    return findings


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _conformance(
    root: Path,
    config: dict[str, Any],
    requirements: Mapping[str, tuple[Path, dict[str, Any], str]],
) -> list[dict[str, Any]]:
    """Return, for each scope that follows a standard, the standard and its known deviations.

    A scope needs at least one requirement, a retired one included, to be listed; the
    deviations of retired requirements are left out. Scopes are in :func:`scope_order`,
    requirements in the natural order of their IDs.
    """
    standards, _ = _read_standards(root)
    lifecycle_key = lifecycle_field(config)
    members: dict[str, list[str]] = {}
    for identifier, (_, data, _) in requirements.items():
        members.setdefault(str(data.get("scope", "")), []).append(identifier)
    entries: list[dict[str, Any]] = []
    for scope in scope_order(config, [name for name in standards if name in members]):
        deviations: list[dict[str, str]] = []
        for identifier in sorted(members[scope], key=lambda item: (natural_key(item), item)):
            _, data, text = requirements[identifier]
            if str(data.get(lifecycle_key)) in RETIRED_LIFECYCLES:
                continue
            deviation = _known_deviation(data, text)
            if deviation is None:
                continue
            title = _plain_text(str(data.get("title") or "")) or identifier
            deviations.append({"id": identifier, "title": title, "text": deviation})
        entries.append({"scope": scope, **standards[scope], "known_deviations": deviations})
    return entries


def deviation_count(count: int) -> str:
    """Return the words of the reports for ``count`` known deviations.

    .. versionadded:: 0.22.0

    Examples:
        >>> [deviation_count(n) for n in (0, 1, 2)]
        ['no known deviation', '1 known deviation', '2 known deviations']
    """
    if count == 0:
        return "no known deviation"
    return f"{count} known deviation{'' if count == 1 else 's'}"


def _ownership_config_findings(config: dict[str, Any]) -> list[str]:
    """Return configuration errors in ``approval_lock`` and ``owner_email`` settings."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    findings: list[str] = []
    places: list[tuple[str, Any]] = [
        (f"tiers.{name}", value) for name, value in config_tiers(config).items()
    ]
    scopes = config.get("scopes", {})
    for name, value in scopes.items() if isinstance(scopes, dict) else []:
        if not isinstance(value, dict):
            continue
        places.append((f"scopes.{name}", {"owner_email": value.get("owner_email")}))
        scope_tiers = value.get("tiers", {})
        for tier, tier_value in scope_tiers.items() if isinstance(scope_tiers, dict) else []:
            places.append((f"scopes.{name}.tiers.{tier}", tier_value))
    for path, value in places:
        if not isinstance(value, dict):
            continue
        lock = value.get("approval_lock")
        if lock is not None and not isinstance(lock, bool):
            findings.append(f"config.yml: {path}.approval_lock must be true or false")
        owner = value.get("owner_email")
        if owner is not None and not _EMAIL_PATTERN.fullmatch(str(owner)):
            findings.append(f"config.yml: {path}.owner_email is not an email address")
    return findings


def _approval_findings(
    file: Path, data: dict[str, Any], config: dict[str, Any], field: str
) -> list[str]:
    """Check that an approved requirement is lockable and records its approval."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    if data.get(field) != "approved":
        return []
    tier = str(data.get("tier") or data.get("type") or "")
    scope = str(data.get("scope") or "")
    lock, default_owner = owner_policy(config, tier, scope)
    owner = data.get("owner_email") or default_owner
    findings: list[str] = []
    if not lock:
        findings.append(
            f"{file}: lifecycle approved is not allowed for tier {tier} in scope {scope} "
            "(approval_lock is false). Keep it proposed, or ask the owner to set "
            "approval_lock: true for this tier or scope in config.yml."
        )
    missing = [name for name in ("approved_by", "approved_at") if not data.get(name)]
    if missing:
        findings.append(
            f"{file}: lifecycle approved requires {' and '.join(missing)}. Only the "
            f"requirement owner ({owner or 'owner_email or default_owner_email'}) approves "
            "a requirement or a change to an approved one; a coding agent never decides it "
            "alone. If the owner agreed, for example during planning, set approved_by to "
            "the owner's email and approved_at to the current date and time with its UTC "
            "offset (for example 2026-10-28T09:00:00+01:00), then request the owner's "
            "review of this file on the pull or merge request (for example through "
            "CODEOWNERS). Otherwise restore the previous lifecycle and content."
        )
    elif _approval_instant(data.get("approved_at")) is None:
        findings.append(
            f"{file}: approved_at must be an ISO 8601 datetime with an explicit UTC offset, "
            "for example 2026-10-28T09:00:00+01:00"
        )
    return findings


def _approval_instant(value: Any) -> datetime.datetime | None:
    """Return the approval instant, or ``None`` unless it is a datetime with an offset."""
    if isinstance(value, datetime.date) and not isinstance(value, datetime.datetime):
        return None
    if isinstance(value, str) and "T" not in value.upper():
        return None
    parsed = _parse_stale_after(value)
    return parsed if isinstance(parsed, datetime.datetime) else None


def _verified_update(data: CommentedMap) -> dict[str, tuple[Any, str | None]]:
    """Return the generated OKF ``verified`` event of the owner approval, if any."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    by, at = data.get("approved_by"), data.get("approved_at")
    if not by or _approval_instant(at) is None:
        return {"verified": (None, None)}
    event = CommentedMap()
    event["by"] = f"human:{by}"
    # A copy keeps the authored form of the instant without a YAML alias;
    # ruamel's replace() keeps the offset that deepcopy drops.
    event["at"] = at.replace() if isinstance(at, datetime.datetime) else str(at)
    return {"verified": (event, "approved_at")}


def _tier_schemas(root: Path) -> dict[str, dict[str, Any]]:
    """Return the tier schemas keyed by case-folded type, each composed with the base."""
    schemas = {
        name.casefold(): schema
        for name, schema in load_schema_database(tiers_path(root) / "_schema").items()
    }
    base = schemas.pop("base", None) or schemas.pop("base.schema", None)
    composed: dict[str, dict[str, Any]] = {}
    for name, schema in schemas.items():
        data = dict(schema)
        if base is not None:
            data["allOf"] = [base, *data.get("allOf", [])[1:]]
        composed[name] = data
    return composed


class _RequirementProjector(BundleProjector):
    """Project requirements onto OKF ``status``, ``verified`` and Links sections."""

    def __init__(self, root: Path, config: dict[str, Any]) -> None:
        generated = {str(name) for name in config.get("generated_fields", [])}
        super().__init__(tiers_path(root), _tier_schemas(root), status="status" in generated)
        self.verified = "verified" in generated

    def project(
        self,
        path: Path,
        text: str,
        *,
        updates: Mapping[str, tuple[Any, str | None]] | None = None,
        derive: Derive | None = None,
    ) -> str:
        """Project one requirement; ``verified`` follows the owner approval."""
        if derive is None and self.verified:
            derive = _verified_update
        return super().project(path, text, updates=updates, derive=derive)


def requirement_projector(root: Path, config: dict[str, Any] | None = None) -> BundleProjector:
    """Return the OKF projector of a requirements bundle.

    The projections come from the annotations of ``tiers/_schema/``: a Links
    section per ``link-projection``, ``status`` per ``x-okf-status-projection``
    when ``status`` is a generated field, and ``verified`` from ``approved_by``
    and ``approved_at`` when ``verified`` is a generated field.

    .. versionadded:: 0.17.0

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            The bundle root.
        config:
            A configuration returned by :func:`load_config`; loaded when omitted.

    Returns:
        A projector whose ``project(path, text)`` returns the projected text.
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    return _RequirementProjector(root, config if config is not None else load_config(root))


def _projected(root: Path, file: Path, text: str) -> str:
    """Return *text* projected for OKF consumers, as a domain error on malformed sections."""
    try:
        return requirement_projector(root).project(file, text)
    except ProjectionError as exc:
        raise RequirementError(f"{file}: {exc}") from exc


def project_requirements(
    root: Path,
    *,
    check: bool = False,
    show_diff: bool = False,
) -> list[Path]:
    """Refresh the OKF projection of every requirement.

    .. versionadded:: 0.17.0

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            The bundle root.
        check:
            Report stale requirements without writing.
        show_diff:
            Print unified diffs without writing.

    Returns:
        Requirement paths that changed or would change.

    Raises:
        RequirementError:
            If a requirement holds an incomplete or repeated generated Links section.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     project_requirements(init_requirements(Path(directory) / "requirements"))
        []
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    requirements = load_requirements(root)
    projector = requirement_projector(root)
    changed: list[Path] = []
    for file, _, text in sorted(requirements.values(), key=lambda item: item[0]):
        try:
            rendered = projector.project(file, text)
        except ProjectionError as exc:
            raise RequirementError(f"{file}: {exc}") from exc
        if rendered == text:
            continue
        changed.append(file)
        if show_diff:
            print(
                "".join(
                    difflib.unified_diff(
                        text.splitlines(True),
                        rendered.splitlines(True),
                        fromfile=str(file),
                        tofile=str(file),
                    )
                )
            )
        elif not check:
            _atomic_write(file, rendered)
    return changed


def _leaf_levels(config: dict[str, Any]) -> set[str]:
    """Return configured tiers that are not parents of another tier."""
    levels = config_tiers(config)
    if not isinstance(levels, dict):
        return set()
    parent_levels = {
        str(parent)
        for value in levels.values()
        if isinstance(value, dict)
        for parent in value.get("derives_from") or []
    }
    return {str(level) for level in levels} - parent_levels


def _rename_legacy_levels(config: dict[str, Any]) -> None:
    """Rename a legacy top-level ``levels`` key to ``tiers`` in place, keeping its position."""
    if "levels" not in config or "tiers" in config:
        return
    position = list(config).index("levels")
    value = config.pop("levels")
    if isinstance(config, CommentedMap):  # keeps the key position and its comments
        config.insert(position, "tiers", value)
    else:
        config["tiers"] = value


# @implements_req SwRS-OKFSCHEMA-OKFREQ-006
def merge_config(root: Path, source: Path) -> list[str]:
    """Merge a configuration while preserving unknown keys.

    Existing values take precedence over conflicting imported values. A legacy
    ``levels`` key is renamed ``tiers`` on both sides before merging. When the
    destination names its ``lifecycle.field``, an imported legacy
    ``lifecycle.values`` list is not imported and is reported as a conflict.

    .. versionchanged:: 0.16.0
        Normalize ``levels`` to ``tiers`` and refuse a legacy lifecycle values list.

    .. versionchanged:: 0.23.0
        Check the merged configuration as :func:`load_config` does, before writing it.

    Args:
        root:
            Bundle root containing the destination ``config.yml``.
        source:
            YAML configuration file to import.

    Returns:
        Dotted paths of settings whose imported values conflicted with
        existing values.

    Raises:
        RequirementError:
            If the imported configuration cannot be parsed or declares both
            ``tiers`` and ``levels``, or if the merged configuration holds a setting
            :func:`load_config` refuses; the message names *source* and nothing is written.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     location = Path(directory)
        ...     root = init_requirements(location / "requirements")
        ...     source = location / "import.yml"
        ...     _ = source.write_text("custom: true\\n", encoding="utf-8")
        ...     merge_config(root, source)
        []
    """
    current = load_config(root)
    imported = _read_configuration(source)
    if "tiers" in imported and "levels" in imported:
        raise RequirementError(
            f"{source} declares both tiers and the legacy levels key; keep tiers only"
        )
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-013
    _rename_legacy_levels(current)
    _rename_legacy_levels(imported)
    conflicts: list[str] = []
    current_lifecycle = current.get("lifecycle")
    imported_lifecycle = imported.get("lifecycle")
    if (
        isinstance(current_lifecycle, dict)
        and "field" in current_lifecycle
        and "values" not in current_lifecycle
        and isinstance(imported_lifecycle, dict)
        and "values" in imported_lifecycle
    ):
        # The destination takes its values from the schema enum: a legacy list
        # would silently override it, so it is reported instead of imported.
        imported_lifecycle.pop("values")
        conflicts.append("lifecycle.values")

    def merge(
        destination: dict[str, Any],
        incoming: dict[str, Any],
        prefix: str = "",
    ) -> None:
        """Merge nested mappings and collect conflicting dotted paths.

        Args:
            destination:
                Mapping updated with non-conflicting values.
            incoming:
                Mapping whose values are imported.
            prefix:
                Dotted parent path used for conflict diagnostics.
        """
        for key, value in incoming.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if not prefix and key == "retired_ids" and isinstance(value, list):
                # A retired number is retired for good: union, never a conflict.
                incoming_ids = _retired_ids({"retired_ids": value})
                kept = _retired_ids(destination)
                destination[key] = kept + [item for item in incoming_ids if item not in kept]
            elif (
                key not in destination
            ):  # pragma: no branch - both merge outcomes are covered by callers
                destination[key] = value
            elif isinstance(destination[key], dict) and isinstance(value, dict):
                merge(destination[key], value, name)
            elif destination[key] != value:
                conflicts.append(name)

    # The merged configuration, not the source alone: a wording rule may name a tier that
    # only the destination has.
    try:
        merge(current, imported)
        _check_config(current)
    except RequirementError as exc:
        raise RequirementError(f"{source}: {exc}") from exc
    _atomic_write(root / "config.yml", dump_yaml(current))
    return conflicts


_WAYS_OUT = (
    ". Every .md file under tiers/ is a requirement. Restore the requirement's frontmatter "
    "(a mapping with its id), or, if the file is an annex, move it outside tiers/"
)
"""Tail of the error for a ``.md`` under ``tiers/`` that is not a requirement."""


def load_requirements(root: Path) -> dict[str, tuple[Path, dict[str, Any], str]]:
    """Load requirement Markdown documents keyed by stable ID.

    .. versionchanged:: 0.13.0
        Reject every discovered requirement with absent or malformed mapping
        frontmatter or a missing string ID instead of omitting it from reports.

    .. versionchanged:: 0.22.0
        Refuse a link under ``tiers/`` that leaves the bundle, a Windows junction included,
        before any file is listed or opened.

    .. versionchanged:: 0.23.0
        A document that is not UTF-8, or whose frontmatter holds a value the parser cannot
        read, raises :class:`RequirementError` with that cause.

    Args:
        root:
            The bundle root returned by :func:`bundle_path`.

    Returns:
        A mapping of requirement ID to its path, frontmatter, and raw text.

    Raises:
        RequirementError:
            If a document cannot be indexed safely or two documents declare
            the same ID. Reserved index/log and schema/guideline files are excluded.
        BundleBoundaryError:
            If a file or directory under ``tiers/``, ``_schema/`` included, has a real path
            outside ``tiers/`` (see :func:`~okf_schema._internal.utils.ensure_self_contained`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     load_requirements(root)
        {}
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    ensure_self_contained(tiers_path(root))
    result: dict[str, tuple[Path, dict[str, Any], str]] = {}
    for file in sorted(tiers_path(root).glob("**/*.md")):
        if (
            file.name in {"index.md", "log.md"}
            or "_schema" in file.relative_to(tiers_path(root)).parts
        ):
            continue
        if "guidelines" in file.relative_to(tiers_path(root)).parts:
            continue
        refusal = f"{file}: missing or invalid mapping frontmatter"
        text = decode_file(file)
        if isinstance(text, Undecodable):
            raise RequirementError(f"{refusal}: {text.cause}; save the file as UTF-8{_WAYS_OUT}")
        frontmatter, _ = extract_frontmatter(text)
        data = parse_yaml(frontmatter) if frontmatter is not None else None
        if not isinstance(data, dict):
            problem = value_problem(frontmatter) if frontmatter is not None else None
            cause = f": {problem}; correct the value" if problem else ""
            raise RequirementError(f"{refusal}{cause}{_WAYS_OUT}")
        identifier = data.get("id")
        if not isinstance(identifier, str) or not identifier.strip():
            raise RequirementError(f"{file}: missing or invalid requirement ID{_WAYS_OUT}")
        if identifier in result:
            raise RequirementError(f"duplicate requirement ID: {identifier}")
        result[identifier] = (file, data, text)
    return result


def _next_number(prefix: str, scope_token: str, identifiers: Iterable[str]) -> int:
    """Return one more than the highest number used for ``prefix`` and ``scope_token``.

    Args:
        prefix:
            Level prefix of the IDs, such as ``SwRS-PROJECT``.
        scope_token:
            Scope token of the IDs, such as ``CORE``.
        identifiers:
            Existing and retired requirement IDs; unrelated IDs are ignored.

    Returns:
        ``1`` when no ID matches, otherwise the highest matching number plus one.

    Examples:
        >>> _next_number("SwRS", "CORE", ["SwRS-CORE-001", "SwRS-CORE-140", "SwRS-API-900"])
        141
    """
    pattern = re.compile(rf"{re.escape(prefix)}-{re.escape(scope_token)}-(\d+)")
    numbers = [int(m.group(1)) for item in identifiers if (m := pattern.fullmatch(item))]
    return max(numbers, default=0) + 1


def _find_scope(config: dict[str, Any], scope: str) -> tuple[str, dict[str, Any]] | None:
    """Return the configured name and settings of *scope*, matched without regard to case."""
    scopes = config.get("scopes", {})
    if isinstance(scopes, dict):
        for name, value in scopes.items():
            if str(name).casefold() == scope.casefold():
                return str(name), value if isinstance(value, dict) else {}
    return None


def _id_stem(
    level: str,
    level_config: Mapping[str, Any],
    scope_name: str,
    scope_config: Mapping[str, Any],
) -> tuple[str, str]:
    """Return the tier prefix and the scope token that the IDs of a tier in a scope start with."""
    return str(level_config.get("prefix", level)), str(scope_config.get("id_token", scope_name))


def _allocate(
    root: Path,
    level: str,
    level_config: Mapping[str, Any],
    scope_name: str,
    scope_config: Mapping[str, Any],
    identifiers: Iterable[str],
) -> tuple[str, Path]:
    """Return the next ID of a tier in a scope and the file that holds it.

    *identifiers* are the IDs already used: existing, retired and already given.
    """
    prefix, token = _id_stem(level, level_config, scope_name, scope_config)
    identifier = f"{prefix}-{token}-{_next_number(prefix, token, identifiers):03d}"
    folder = tiers_path(root) / str(level_config.get("folder", level.lower()))
    if scope_config.get("folder"):
        folder /= str(scope_config["folder"])
    return identifier, folder / f"{identifier}.md"


def create_requirement(
    root: Path,
    level: str,
    title: str,
    description: str,
    *,
    project: str,
    scope: str,
    origin: str,
    derives_from: list[str] | None = None,
    user_need: str | None = None,
    lifecycle: str = "draft",
) -> Path:
    """Create a native requirement using configured tier and ID rules.

    .. versionchanged:: 0.14.0
        The number is one more than the highest number ever used in the tier
        prefix and scope, counting existing requirements and ``retired_ids``.
        A deleted requirement's number is never handed out again.

    .. versionchanged:: 0.16.0
        Accept ``lifecycle`` to create a ``proposed`` requirement delivered with
        its implementation.

    The document body is an EARS scaffold for the tier, so the author or agent
    can see which parts still need to be written.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            The bundle root.
        level:
            A configured tier name, such as ``StRS`` or ``SwRS``.
        title:
            Concise statement of the requirement's subject.
        description:
            The requirement statement recorded in frontmatter.
        project:
            Owning project code.
        scope:
            Scope used for allocation and scan mapping.
        origin:
            ``native`` for locally authored requirements.
        derives_from:
            Parent requirement IDs, required for derived tiers.
        user_need:
            Optional stakeholder need, recorded for top tiers. When
            omitted, the StRS scaffold retains an explicit placeholder instead
            of inventing or duplicating stakeholder intent.
        lifecycle:
            Initial lifecycle, ``draft`` (default) or ``proposed``.

    Returns:
        The created requirement path.

    Raises:
        RequirementError:
            If the tier is unconfigured, a parent is unknown or
            of the wrong tier, a required parent is missing, or the allocated
            ID would collide.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    .. versionchanged:: 0.18.0
        In mode ``linked-swrs-and-acceptance-paths``, the scaffold declares explicit
        ``S<n>`` scenarios and ``scenarios:`` is pre-filled from its headings.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.22.0
        Where the wording rule ``scenario_kind`` is on and its ``kinds`` include
        ``nominal`` and ``boundary``, the two scenarios of a new SwRS name these kinds.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     created = create_requirement(
        ...         root,
        ...         "StRS",
        ...         "Readable reports",
        ...         "The tool SHALL produce readable reports.",
        ...         project="example",
        ...         scope="default",
        ...         origin="native",
        ...         user_need="Users need to review requirement coverage.",
        ...     )
        ...     created.name
        'StRS-default-001.md'
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-002
    config = load_config(root)
    if lifecycle not in ("draft", "proposed"):
        raise RequirementError(f"a new requirement starts as draft or proposed, not {lifecycle}")
    if config.get("id_policy") != "scope-prefix-sequence":
        raise RequirementError(f"unsupported id_policy: {config.get('id_policy')}")
    level_config = config_tiers(config).get(level)
    if not isinstance(level_config, dict):
        raise RequirementError(f"tier is not configured: {level}")
    scope_name, scope_config = _find_scope(config, scope) or (scope, {})
    parent = derives_from or []
    existing = load_requirements(root)
    configured_parents = level_config.get("derives_from", [])
    if configured_parents and not parent:
        raise RequirementError(f"native {level} requires at least one derives_from ID")
    for parent_id in parent:
        if parent_id not in existing:
            raise RequirementError(f"unknown derives_from target: {parent_id}")
        parent_type = existing[parent_id][1].get("type")
        if configured_parents and parent_type not in configured_parents:
            raise RequirementError(f"{level} cannot derive from {parent_type}")
    identifier, target = _allocate(
        root, level, level_config, scope_name, scope_config, [*existing, *config["retired_ids"]]
    )
    data: dict[str, Any] = {
        "type": level,
        "id": identifier,
        "uuid": str(uuid.uuid4()),
        "title": title,
        "description": description,
        "project": project,
        "scope": scope_name,
        lifecycle_field(config): lifecycle,
        "origin": origin,
        "tier": level,
        "derives_from": parent,
    }
    if configured_parents:
        if user_need is not None:
            raise RequirementError(f"{level} does not accept user_need")
        # Derived tiers carry annotation coverage, so record exemption intent.
        data["annotation_exemption"] = False
        data["exemption_reason"] = None
    else:
        data["user_need"] = user_need or _USER_NEED_PLACEHOLDER
    if target.exists() or identifier in existing:
        raise RequirementError(f"requirement ID collision: {identifier}")
    acceptance_paths = _acceptance_mode(config) and level in ("StRS", "SwRS")
    body = ears_body(
        level,
        description,
        user_need=user_need,
        title=title,
        acceptance_paths=acceptance_paths,
        scenario_kinds=writes_scenario_kinds(_wording_rules(config)),
    )
    if acceptance_paths:
        data["scenarios"] = _scenarios_from_headings(_scenario_headings(body))
    text = f"---\n{dump_yaml(data)}---\n\n{body}"
    _atomic_write(target, _projected(root, target, text))
    return target


def _with_log_entry(text: str | None, today: str, entry: list[str]) -> str:
    """Return the change log *text* with the lines of *entry* under the heading of *today*.

    Every former line keeps its exact bytes. ``None`` stands for a log that does not exist.
    """
    lines = ("# Update Log\n" if text is None else text).splitlines(keepends=True)
    bare = [line.rstrip("\r\n") for line in lines]
    newline = "\r\n" if text and "\r\n" in text else "\r" if text and "\r" in text else "\n"
    heading = f"## {today}"
    if heading in bare:
        start = bare.index(heading) + 1
        end = next((i for i in range(start, len(bare)) if bare[i].startswith("## ")), len(bare))
        while end > start and not bare[end - 1].strip():
            end -= 1
        block = ["", *entry] if end == start else list(entry)
    else:
        end = next((i for i, line in enumerate(bare) if line.startswith("## ")), len(bare))
        block = [heading, "", *entry]
        if end < len(bare):
            block.append("")
        elif bare and bare[-1].strip():
            block.insert(0, "")
    if end == len(lines) and lines and lines[-1] == bare[-1]:
        lines[-1] += newline
    lines[end:end] = [line + newline for line in block]
    return "".join(lines)


# @implements_req SwRS-OKFSCHEMA-OKFREQ-014
def _refuse_non_utf8(path: Path) -> str:
    """Return the text of the reserved file *path*, refusing one that is not UTF-8.

    Args:
        path:
            An ``index.md`` or ``log.md``.

    Returns:
        Its text.

    Raises:
        RequirementError:
            If the file is not UTF-8; the line is its ``E1`` finding.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     log = Path(directory) / "log.md"
        ...     _ = log.write_bytes(b"# Update Log")
        ...     _refuse_non_utf8(log)
        '# Update Log'
    """
    text = decode_file(path)
    if isinstance(text, Undecodable):
        finding = not_utf8_error(path, text)
        raise RequirementError(f"{finding.code} {finding.path}: {finding.message}")
    return text


def _log_retirement(
    root: Path, text: str | None, identifier: str, title: str, reason: str | None
) -> None:
    """Append a retirement entry under today's date to the tier ``log.md``, which reads *text*."""
    log = tiers_path(root) / "log.md"
    today = datetime.date.today().isoformat()
    entry = f"- Retired {identifier} ({title}); the number is never reused."
    if reason:
        entry += f" Reason: {reason}"
    _atomic_write(log, _with_log_entry(text, today, [entry]))


def _config_with_retired(root: Path, identifiers: Iterable[str]) -> str | None:
    """Return ``config.yml`` with *identifiers* added to ``retired_ids``, ``None`` if unchanged."""
    config_file = root / "config.yml"
    yaml = make_yaml()
    text = config_file.read_text(encoding="utf-8")
    config = yaml.load(text)
    if not isinstance(config, dict):
        raise RequirementError(f"invalid configuration: {config_file}")
    retired = _retired_ids(config)
    added = [identifier for identifier in identifiers if identifier not in retired]
    if not added:
        return None
    # A text insertion leaves every other line as written. A dump folds long values again,
    # so it is only the fallback for a layout the insertion cannot extend.
    inserted = _with_retired_text(text, added)
    if inserted is not None:
        return inserted
    if "retired_ids" in config and config["retired_ids"] is not None:
        config["retired_ids"].extend(added)
    else:
        config["retired_ids"] = added
    buffer = io.StringIO()
    yaml.dump(config, buffer)
    return buffer.getvalue()


def _with_retired_text(text: str, added: list[str]) -> str | None:
    """Return *text* with *added* inserted in ``retired_ids``, ``None`` when it cannot be done."""
    reader = YAML(typ="safe", pure=True)
    root = reader.compose(text)
    if not isinstance(root, MappingNode):
        return None
    block = "".join(f"- {identifier}\n" for identifier in added)
    flow = ", ".join(added)
    ended = text if text.endswith("\n") else f"{text}\n"
    entry = next((pair for pair in root.value if pair[0].value == "retired_ids"), None)
    if entry is None:
        result = f"{ended}retired_ids:\n{block}"
    else:
        key, value = entry
        if isinstance(value, SequenceNode) and value.flow_style:
            if value.value:
                at, items = value.value[-1].end_mark.index, f", {flow}"
            else:
                at, items = value.end_mark.index - 1, flow
            result = text[:at] + items + text[at:]
        elif isinstance(value, SequenceNode):
            last = value.value[-1].start_mark.index
            indent = text[text.rfind("\n", 0, last) + 1 : last].partition("-")[0]
            end = value.value[-1].end_mark.index
            # A block scalar item ends after its line break, any other one before it.
            at = end if ended[end - 1] == "\n" else ended.index("\n", end) + 1
            lines = "".join(f"{indent}{line}" for line in block.splitlines(keepends=True))
            result = ended[:at] + lines + ended[at:]
        else:  # no value, or an explicit null
            colon = re.compile(r"(?:\s|#[^\n]*\n)*:").match(text, key.end_mark.index)
            if colon is None:  # ``? retired_ids`` alone
                return None
            at = colon.end()
            rest = re.sub(r"\A[ \t]*(?:~|null|Null|NULL)?", "", text[at:])
            gap = " " if rest.startswith("#") else ""
            result = f"{text[:at]} [{flow}]{gap}{rest}"
    try:
        expected = reader.load(text)
        expected["retired_ids"] = [*(expected.get("retired_ids") or []), *added]
        return result if reader.load(result) == expected else None
    except YAMLError:
        return None


def retire_requirement(root: Path, identifier: str, *, reason: str | None = None) -> Path:
    """Delete a never-published draft requirement and retire its ID for good.

    The ID is added to ``retired_ids`` in ``config.yml`` before the file is
    removed, so a failure never leaves a number free for reuse. An entry is
    appended to ``tiers/log.md``. Published requirements are retired with
    ``archive`` or ``supersede`` instead, which keep the document.

    .. versionadded:: 0.14.0

    .. versionchanged:: 0.18.0
        An ``@accepts_req`` marker naming the ID also blocks the retirement.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    .. versionchanged:: 0.23.0
        A ``tiers/log.md`` that is not UTF-8 raises :class:`RequirementError` before
        anything is written.

    Args:
        root:
            The bundle root.
        identifier:
            ID of the requirement to delete.
        reason:
            Optional explanation recorded in the change log.

    Returns:
        The path of the deleted requirement document.

    Raises:
        RequirementError:
            If the ID is unknown, the requirement is not a ``draft``, another
            requirement derives from, depends on, relates to or is superseded by it, or a
            source or test marker (``@implements_req``, ``@tests_req`` or
            ``@accepts_req``) still references it. Nothing is changed.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     stakeholder = create_requirement(
        ...         root, "StRS", "Draft", "The tool SHALL work.", project="p",
        ...         scope="default", origin="native",
        ...     )
        ...     retire_requirement(root, "StRS-default-001") == stakeholder
        ...     load_config(root)["retired_ids"]
        True
        ['StRS-default-001']
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-011
    requirements = load_requirements(root)
    if identifier not in requirements:
        raise RequirementError(f"unknown requirement: {identifier}")
    file, data, _ = requirements[identifier]
    field = lifecycle_field(load_config(root))
    if data.get(field) != "draft":
        raise RequirementError(
            f"{identifier} is {data.get(field)}, not draft; "
            "use archive or supersede to retire a published requirement"
        )
    replacements = _replacement_ids(root, requirements)
    references = sorted(
        other
        for other, (_, other_data, _) in requirements.items()
        if other != identifier
        and (
            identifier in (other_data.get("derives_from") or [])
            or identifier in (other_data.get("depends_on") or [])
            or identifier in _listed_ids(other_data.get("relates_to"))
            or identifier in replacements[other]
        )
    )
    if references:
        raise RequirementError(f"cannot retire {identifier}: referenced by {', '.join(references)}")
    markers = marker_scan(root)
    marked = sorted(
        {
            location
            for kind in ("implemented", "tested", "validation_tests", "accepted")
            for location in markers[kind].get(identifier, [])
        }
    )
    if marked:
        raise RequirementError(
            f"cannot retire {identifier}: referenced by markers in {', '.join(marked)}"
        )
    settings = _config_with_retired(root, [identifier])
    # Read before the first write: a log that cannot be read refuses the whole retirement.
    log = tiers_path(root) / "log.md"
    logged = _refuse_non_utf8(log) if log.is_file() else None
    if settings is not None:
        _atomic_write(root / "config.yml", settings)
    file.unlink()
    _log_retirement(root, logged, identifier, str(data.get("title", "")), reason)
    return file


def supersede_requirement(root: Path, target: str, replacements: list[str]) -> Path:
    """Mark ``target`` superseded by one or more replacement requirements.

    Sets ``lifecycle: superseded``. The first replacement is the main one: its path
    from ``tiers/`` goes to ``superseded_by``, and the others, in the order given,
    go to ``replaced_by``. Any previous value of both fields is replaced, so
    ``replaced_by`` is removed when there is one replacement. The body, UUID and
    other metadata are preserved. Nothing is written when a check fails.

    .. versionadded:: 0.15.0

    .. versionchanged:: 0.20.0
        ``superseded_by`` is the path of the first replacement and ``replaced_by``
        lists the others.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            The bundle root.
        target:
            ID of the requirement to supersede.
        replacements:
            IDs of the requirements that replace it. The first is the main one.

    Returns:
        The path of the updated requirement document.

    Raises:
        RequirementError:
            If the target or a replacement is unknown, a replacement is the
            target itself or is listed twice, no replacement is given, or the
            replacements would make the supersession cyclic.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     supersede_requirement(root, "StRS-default-001", [])
        Traceback (most recent call last):
        ...
        okf_schema.okfreq.core.RequirementError: unknown requirement: StRS-default-001
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-007
    requirements = load_requirements(root)
    if target not in requirements:
        raise RequirementError(f"unknown requirement: {target}")
    if not replacements:
        raise RequirementError("supersede needs at least one replacement requirement")
    for replacement in replacements:
        if replacement not in requirements:
            raise RequirementError(f"unknown replacement requirement: {replacement}")
        if replacement == target:
            raise RequirementError("a requirement cannot supersede itself")
    if len(set(replacements)) != len(replacements):
        raise RequirementError("duplicate replacement requirement")
    edges = {
        identifier: [item for item in ids if item in requirements]
        for identifier, ids in _replacement_ids(root, requirements).items()
    }
    edges[target] = list(replacements)
    for cycle in _supersession_cycles(edges):
        if target in cycle:
            raise RequirementError(f"the supersession would form a cycle: {' -> '.join(cycle)}")
    file, _, text = requirements[target]
    field = lifecycle_field(load_config(root))
    main_path = slash_path(root_relative(requirements[replacements[0]][0], tiers_path(root)))
    rendered = _render_frontmatter(
        text,
        {
            field: "superseded",
            "superseded_by": main_path,
            "replaced_by": list(replacements[1:]) or None,
        },
    )
    _atomic_write(file, _projected(root, file, rendered))
    return file


def _render_frontmatter(text: str, updates: dict[str, Any]) -> str:
    """Update selected generated fields, writing again only the keys that change.

    Every other frontmatter line and the whole body keep their exact bytes. A value
    of ``None`` removes the key. *text* itself is returned when nothing changes.
    """
    frontmatter, _ = extract_frontmatter(text)
    if frontmatter is None:
        raise RequirementError("requirement has no frontmatter")
    yaml = make_yaml()
    data = yaml.load(frontmatter)
    if not isinstance(data, dict):
        raise RequirementError("requirement frontmatter is not a mapping")
    before = yaml.load(frontmatter)
    for key, value in updates.items():
        if value is None:
            data.pop(key, None)
        elif key not in data or data[key] != value:
            data[key] = value
    return rewrite_frontmatter(text, frontmatter, before, data, yaml)


def _marker_pattern(config: dict[str, Any]) -> re.Pattern[str]:
    """Return the pattern of one marker line, for the three configured keywords.

    Its groups are ``marker``, ``identifier`` and ``fragment``.
    """
    keywords = _marker_keywords(config["markers"])
    configured_id = _id_pattern(config).pattern
    # Global flags such as ``(?i)`` may only open an expression: scope them to the identifier.
    unflagged_id = re.sub(r"^(?:\(\?[aiLmsux]+\))+", "", configured_id)
    flags = "".join(sorted(set(configured_id.removesuffix(unflagged_id)) - set("(?)")))
    embedded_id_pattern = unflagged_id.removeprefix("^").removesuffix("$")
    if flags:
        # The newline ends a verbose-mode comment before the closing parenthesis.
        end = "\n" if "x" in flags else ""
        embedded_id_pattern = f"(?{flags}:{embedded_id_pattern}{end})"
    alternatives = "|".join(re.escape(keyword) for keyword in keywords.values())
    try:
        return re.compile(
            rf"(?m)^\s*(?:(?:#|//|/\*|\*|<!--)\s*)?"
            rf"(?P<marker>{alternatives})\s+"
            rf"(?P<identifier>{embedded_id_pattern})"
            rf"(?:#(?P<fragment>S[0-9]+)(?![A-Za-z0-9_-]))?"
        )
    except re.error as exc:
        raise RequirementError(f"invalid markers.id_pattern: {exc}") from exc


# The end of the warning of a folder given as an absolute path outside the project.
_OUTSIDE = "outside the project is not scanned"


def _scanned_directories(
    config: dict[str, Any], project: Path
) -> Iterator[tuple[str, str, list[Path], str | None]]:
    """Yield the scope, kind, files and warning of every configured source or test directory.

    The kind is ``"implemented"`` for ``source_dirs`` and ``"tested"`` for ``test_dirs``.
    A directory that is not scanned, because it does not exist or is an absolute path outside
    the project, has no files and a warning that says why.
    """
    scopes = config.get("scopes")
    for scope, mapping in scopes.items() if isinstance(scopes, dict) else []:
        if not isinstance(mapping, dict):  # pragma: no branch - malformed scope is defensive input
            continue
        for kind, directories in (
            ("implemented", mapping.get("source_dirs", [])),
            ("tested", mapping.get("test_dirs", [])),
        ):
            if not isinstance(
                directories, list
            ):  # pragma: no branch - malformed scope is defensive input
                continue
            for directory in directories:
                location = project / str(directory)
                if not location.exists():
                    yield scope, kind, [], f"scope {scope}: missing directory {directory}"
                    continue
                if not location.is_relative_to(project):
                    # An absolute path. Outside the project, it would put folders of this
                    # computer into the documents and reports.
                    absolute_project = Path(os.path.abspath(project))
                    if not location.is_relative_to(absolute_project):
                        key = "source_dirs" if kind == "implemented" else "test_dirs"
                        yield scope, kind, [], f"scope {scope}: a folder of {key} {_OUTSIDE}"
                        continue
                    location = project / location.relative_to(absolute_project)
                candidates = [location] if location.is_file() else location.rglob("*")
                files_found = [
                    file
                    for file in candidates
                    if file.is_file() and "__pycache__" not in file.parts
                ]
                yield scope, kind, files_found, None


def marker_scan(
    root: Path, *, _respelled: Mapping[tuple[Path, str], str] | None = None
) -> dict[str, Any]:
    """Scan configured source and test directories for requirement markers.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            Bundle root whose scope mappings determine which files are scanned.

    Returns:
        Marker locations and diagnostics grouped by category. ``accepted`` maps each
        known ID to the files of its ``@accepts_req`` markers, and ``scenario_markers``
        lists every test or acceptance marker with its optional ``#S<n>`` fragment and
        first line. ``validation_tests`` stays the raw files of ``@tests_req`` markers
        on a stakeholder requirement. ``marker_counts``, the last key, holds one
        entry for each requirement of the bundle, in every tier: for ``implements``,
        ``tests`` and ``accepts``, ``files`` maps each file to its number of markers
        and ``fragments`` maps each ``S<n>`` to the number of markers that carry it
        (always empty for ``implements``, whose fragment is not read).

    .. versionchanged:: 0.22.0
        Add ``marker_counts``, which counts every marker, the repeated ones too.

    Raises:
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    .. versionchanged:: 0.18.0
        Read ``@accepts_req`` and the ``#S<n>`` fragment; add ``accepted`` and
        ``scenario_markers``.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.22.0
        Global flags such as ``(?i)`` in ``markers.id_pattern`` apply to the identifier. A
        folder given as an absolute path outside the project is not scanned, and
        ``warnings`` says so.

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     sorted(marker_scan(root))
        ['accepted', 'duplicates', 'implemented', 'marker_counts', 'missing_ids',
         'non_leaf', 'scenario_markers', 'tested', 'validation_tests', 'warnings']
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-003
    config = load_config(root)
    project = project_path(root)
    keywords = _marker_keywords(config["markers"])
    implements = keywords["implements"]
    tests = keywords["tests"]
    pattern = _marker_pattern(config)
    result: dict[str, Any] = {
        "implemented": {},
        "tested": {},
        "validation_tests": {},
        "accepted": {},
        "scenario_markers": [],
        # Kept for report compatibility; repeated markers are accepted, so it stays empty.
        "duplicates": [],
        "non_leaf": [],
        "missing_ids": [],
        "warnings": [],
    }
    requirements = load_requirements(root)
    leaf_levels = _leaf_levels(config)
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-003
    counts: dict[str, dict[str, dict[str, dict[str, int]]]] = {
        identifier: {
            verb: {"files": {}, "fragments": {}} for verb in ("implements", "tests", "accepts")
        }
        for identifier in requirements
    }
    result["marker_counts"] = counts
    verbs = {"implemented": "implements", "tested": "tests", "accepted": "accepts"}
    seen_markers: set[tuple[str, str, str]] = set()
    seen_scenario_markers: set[tuple[str, str, str | None, str]] = set()
    scanned_files: set[tuple[str, Path]] = set()
    for _, _kind, candidate_files, warning in _scanned_directories(config, project):
        if warning is not None:
            result["warnings"].append(warning)
            continue
        for file in candidate_files:
            scan_key = (_kind, file.resolve())
            if scan_key in scanned_files:
                continue
            scanned_files.add(scan_key)
            text = file.read_text(encoding="utf-8", errors="ignore")
            for match in pattern.finditer(text):
                marker = match.group("marker")
                identifier = match.group("identifier")
                if _respelled:
                    # A move counts a marker it is about to respell as the ID it rewrites.
                    identifier = _respelled.get((scan_key[1], identifier), identifier)
                if _kind == "implemented" and marker != implements:
                    continue
                if _kind == "tested" and marker == implements:
                    continue
                target = {implements: "implemented", tests: "tested"}.get(marker, "accepted")
                # Requirement reports use portable project-relative paths
                # regardless of the host platform.
                relative = file.relative_to(project).as_posix()
                # Counted before the repeated markers are dropped below.
                if identifier in requirements:
                    count = counts[identifier][verbs[target]]
                    count["files"][relative] = count["files"].get(relative, 0) + 1
                    fragment = match.group("fragment")
                    if fragment and target != "implemented":
                        count["fragments"][fragment] = count["fragments"].get(fragment, 0) + 1
                if target != "implemented":
                    line = text.count("\n", 0, match.start("marker")) + 1
                    scenario_key = (target, identifier, match.group("fragment"), relative)
                    if scenario_key not in seen_scenario_markers and identifier in requirements:
                        seen_scenario_markers.add(scenario_key)
                        result["scenario_markers"].append(
                            {
                                "marker": "tests" if target == "tested" else "accepts",
                                "id": identifier,
                                "fragment": match.group("fragment"),
                                "file": relative,
                                "line": line,
                            }
                        )
                occurrence = (target, identifier, relative)
                if occurrence in seen_markers:
                    # Several tests or code points in one file may carry
                    # the same ID; the file is listed once.
                    continue
                seen_markers.add(occurrence)
                if identifier not in requirements:
                    result["missing_ids"].append(identifier)
                    continue
                if target == "accepted":
                    result["accepted"].setdefault(identifier, []).append(relative)
                    continue
                requirement_type = requirements[identifier][1].get("type")
                if requirement_type not in leaf_levels:
                    if target == "tested" and requirement_type == "StRS":
                        validation_locations = result["validation_tests"].setdefault(identifier, [])
                        validation_locations.append(relative)
                        continue
                    result["non_leaf"].append(identifier)
                    continue
                locations = result[target].setdefault(identifier, [])
                locations.append(relative)
    for key in ("duplicates", "non_leaf", "missing_ids"):
        result[key] = sorted(set(result[key]))
    return result


def _acceptance_mode(config: dict[str, Any]) -> bool:
    """Return whether the bundle measures StRS acceptance paths."""
    return _strs_test_coverage_mode(config) == ACCEPTANCE_PATHS_MODE


def _scenario_ids(data: Mapping[str, Any]) -> list[str]:
    """Return the well-formed, unique scenario IDs a requirement declares, in order.

    Examples:
        >>> _scenario_ids({"scenarios": [{"id": "S1", "title": "a"}, {"id": "S1"}, "x"]})
        ['S1']
    """
    value = data.get("scenarios")
    if not isinstance(value, list):
        return []
    identifiers: list[str] = []
    for entry in value:
        if not isinstance(entry, Mapping):
            continue
        identifier = entry.get("id")
        if (
            isinstance(identifier, str)
            and _SCENARIO_ID_PATTERN.fullmatch(identifier)
            and identifier not in identifiers
        ):
            identifiers.append(identifier)
    return identifiers


def _scenario_problems(data: Mapping[str, Any]) -> list[str]:
    """Describe what is wrong with a requirement's ``scenarios:`` value, if anything."""
    if "scenarios" not in data:
        return []
    value = data["scenarios"]
    if not isinstance(value, list):
        return ["must be a list of mappings"]
    problems: list[str] = []
    seen: set[str] = set()
    for position, entry in enumerate(value, start=1):
        if not isinstance(entry, Mapping):
            problems.append(f"entry {position} is not a mapping")
            continue
        identifier = entry.get("id")
        if not isinstance(identifier, str) or not _SCENARIO_ID_PATTERN.fullmatch(identifier):
            problems.append(f"entry {position} has id {identifier!r} that is not S<n>")
        elif identifier in seen:
            problems.append(f"entry {position} repeats id {identifier}")
        else:
            seen.add(identifier)
        title = entry.get("title")
        if not isinstance(title, str) or not title.strip():
            problems.append(f"entry {position} has an empty or missing title")
    return problems


_HEADING_LINE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
_SCENARIO_TITLE = re.compile(rf"^{SCENARIO_HEADING}")
_EXPLICIT_PATH_HEADING = re.compile(r"^Path[ \t]+(S[1-9][0-9]*)[ \t]*:[ \t]*(.*)$")
_LEGACY_PATH_HEADING = re.compile(r"^Path[ \t]*[0-9]*[ \t]*:[ \t]*(.*)$")
_LINKS_BLOCK_START = "<!-- okf:links:start -->"


def _scenario_headings(text: str) -> list[tuple[str, str | None, str]]:
    """Read the scenario headings of a requirement body.

    Reads every heading under ``### Main paths`` up to the next heading of level 1
    to 3 or the generated links block, and every ``### Scenario...`` heading.

    Args:
        text:
            The requirement body (frontmatter already removed).

    Returns:
        ``(heading, explicit_id, title)`` triples in document order. ``heading`` is the
        line as written, ``explicit_id`` the ``S<n>`` of ``Path S<n>:`` or
        ``Scenario S<n>:`` headings (else ``None``), and ``title`` the text after the
        prefix, or the whole heading when it has no ``Path``/``Scenario`` prefix.

    Examples:
        >>> body = "### Main paths\\n\\n#### Path 1: Buy\\n\\n#### Path S3: Pay\\n\\n## Next\\n"
        >>> _scenario_headings(body)
        [('#### Path 1: Buy', None, 'Buy'), ('#### Path S3: Pay', 'S3', 'Pay')]
    """
    headings: list[tuple[str, str | None, str]] = []
    in_main_paths = False
    for line in text.splitlines():
        if _LINKS_BLOCK_START in line:
            in_main_paths = False
            continue
        match = _HEADING_LINE.match(line)
        if match is None:
            continue
        level = len(match.group(1))
        heading = match.group(2)
        if level == 3 and heading.casefold() == "main paths":
            in_main_paths = True
            continue
        collected = (level == 3 and heading.startswith("Scenario")) or (
            in_main_paths and level >= 4
        )
        if level <= 3:
            in_main_paths = False
        if not collected:
            continue
        headings.append((line.strip(), *_scenario_of(heading)))
    return headings


def _scenario_of(heading: str) -> tuple[str | None, str]:
    """Return the explicit ID and the title of a heading, without the scenario kind.

    Examples:
        >>> _scenario_of("Scenario S2 (failure): Empty file")
        ('S2', 'Empty file')
    """
    scenario = _SCENARIO_TITLE.match(heading)
    if scenario is not None:
        identifier = scenario.group("id")
        if identifier is None or _SCENARIO_ID_PATTERN.fullmatch(identifier):
            return identifier, scenario.group("title") or heading
    elif explicit := _EXPLICIT_PATH_HEADING.match(heading):
        return explicit.group(1), explicit.group(2).strip() or heading
    elif legacy := _LEGACY_PATH_HEADING.match(heading):
        return None, legacy.group(1).strip() or heading
    return None, heading


def _scenarios_from_headings(headings: list[tuple[str, str | None, str]]) -> list[dict[str, str]]:
    """Return ``scenarios:`` entries for headings, keeping explicit IDs and numbering the rest.

    Examples:
        >>> _scenarios_from_headings([("#### a", None, "A"), ("#### b", "S1", "B")])
        [{'id': 'S2', 'title': 'A'}, {'id': 'S1', 'title': 'B'}]
    """
    taken: set[str] = set()
    explicit: list[str | None] = []
    for _, identifier, _ in headings:
        if identifier is not None and identifier not in taken:
            taken.add(identifier)
            explicit.append(identifier)
        else:
            explicit.append(None)
    entries: list[dict[str, str]] = []
    counter = 0
    for (_, _, title), identifier in zip(headings, explicit, strict=True):
        if identifier is None:
            counter += 1
            while f"S{counter}" in taken:
                counter += 1
            identifier = f"S{counter}"
            taken.add(identifier)
        entries.append({"id": identifier, "title": title})
    return entries


def _marker_keyword(config: dict[str, Any], kind: str) -> str:
    """Return the configured keyword of a marker kind (``tests`` or ``accepts``)."""
    return _marker_keywords(config["markers"])[kind]


def _acceptance_waiver(data: Mapping[str, Any]) -> str | None:
    """Return the reason of an effective StRS acceptance waiver, or ``None``."""
    reason = data.get("acceptance_exemption_reason")
    if data.get("acceptance_exemption") is True and isinstance(reason, str) and reason.strip():
        return reason.strip()
    return None


def _scenario_evidence(
    config: dict[str, Any],
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
    scan: dict[str, Any],
) -> dict[str, Any]:
    """Decide which test and acceptance markers count in mode linked-swrs-and-acceptance-paths.

    Args:
        config:
            The loaded bundle configuration.
        requirements:
            The loaded requirements.
        scan:
            The :func:`marker_scan` result.

    Returns:
        A mapping with ``findings`` (error strings for markers that do not count) and
        ``tested``/``accepted``: requirement ID -> ``{"fragments": {S<n>: files},
        "whole": files}`` holding only counting markers.
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-015
    leaf_levels = _leaf_levels(config)
    keywords = {
        "tests": _marker_keyword(config, "tests"),
        "accepts": _marker_keyword(config, "accepts"),
    }
    findings: list[str] = []
    counted: dict[str, dict[str, dict[str, Any]]] = {"tested": {}, "accepted": {}}
    for marker in scan["scenario_markers"]:
        identifier = marker["id"]
        data = requirements[identifier][1]
        tier = data.get("type")
        kind = marker["marker"]
        if tier not in ("StRS", "SwRS"):
            continue
        if tier == "SwRS" and (kind == "accepts" or tier not in leaf_levels):
            continue
        keyword = keywords[kind]
        declared = _scenario_ids(data)
        fragment = marker["fragment"]
        where = f"{marker['file']}:{marker['line']}"
        slot = counted["tested" if kind == "tests" else "accepted"].setdefault(
            identifier, {"fragments": {}, "whole": set()}
        )
        if declared and fragment is None:
            findings.append(
                f"{where}: {keyword} {identifier} has no scenario fragment; {identifier} "
                f"declares scenarios {', '.join(declared)}: write {keyword} {identifier}#S<n> "
                "(this marker does not count)"
            )
        elif fragment is not None and fragment not in declared:
            suffix = (
                f"(declared: {', '.join(declared)})"
                if declared
                else f"({identifier} declares no scenarios:)"
            )
            findings.append(
                f"{where}: {keyword} {identifier}#{fragment} names no declared scenario of "
                f"{identifier} {suffix}"
            )
        elif fragment is None:
            slot["whole"].add(marker["file"])
        else:
            slot["fragments"].setdefault(fragment, set()).add(marker["file"])
    return {"findings": findings, **counted}


def _counting_files(slot: Mapping[str, Any] | None) -> list[str]:
    """Return the sorted files of every counting marker held by an evidence slot."""
    if not slot:
        return []
    files: set[str] = set(slot["whole"])
    for fragment_files in slot["fragments"].values():
        files |= fragment_files
    return sorted(files)


def _scenario_state(
    requirements: dict[str, tuple[Path, dict[str, Any], str]], evidence: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Return, per StRS and SwRS, the counters Rule 5 derives from the counting markers.

    Every record carries ``declared`` (scenario IDs), ``tests`` (counting ``@tests_req``
    files) and ``test_covered``. A StRS adds ``accepts``, ``paths``, ``tested`` and
    ``accepted``; a SwRS with transitions adds ``transitions``.
    """
    state: dict[str, dict[str, Any]] = {}
    for identifier, (_, data, _) in requirements.items():
        tier = data.get("type")
        if tier not in ("StRS", "SwRS"):
            continue
        declared = _scenario_ids(data)
        tested_slot = evidence["tested"].get(identifier)
        accepted_slot = evidence["accepted"].get(identifier)
        record: dict[str, Any] = {"declared": declared, "tests": _counting_files(tested_slot)}
        tested_paths = [s for s in declared if tested_slot and tested_slot["fragments"].get(s)]
        if tier == "SwRS":
            if declared:
                record["transitions"] = {
                    "tested": tested_paths,
                    "missing": [s for s in declared if s not in tested_paths],
                }
                record["test_covered"] = len(tested_paths) == len(declared)
            else:
                record["test_covered"] = bool(tested_slot and tested_slot["whole"])
        else:
            accepted_paths = [
                s for s in declared if accepted_slot and accepted_slot["fragments"].get(s)
            ]
            record["accepts"] = _counting_files(accepted_slot)
            record["paths"] = {
                "total": len(declared),
                "tested": len(tested_paths),
                "accepted": len(accepted_paths),
            }
            if declared:
                record["tested"] = len(tested_paths) == len(declared)
                record["accepted"] = len(accepted_paths) == len(declared)
            else:
                record["tested"] = bool(tested_slot and tested_slot["whole"])
                record["accepted"] = bool(accepted_slot and accepted_slot["whole"])
            record["test_covered"] = record["tested"]
        state[identifier] = record
    return state


def _is_live(data: Mapping[str, Any], lifecycle_key: str) -> bool:
    """Return whether a requirement is neither deprecated nor superseded."""
    return data.get(lifecycle_key) not in ("deprecated", "superseded")


def _scenarios_warning(identifier: str, file: Path, body: str) -> str:
    """Build the ``W003`` finding asking an agent to declare a StRS's scenarios."""
    headings = _scenario_headings(body)
    if headings:
        quoted = "; ".join(f'"{heading}"' for heading, _, _ in headings)
        found = f"Headings found in the body: {quoted}."
        entries = _scenarios_from_headings(headings)
    else:
        found = "No main-path heading was found in the body."
        entries = [{"id": "S1", "title": "<main path title>"}]
    block = dump_yaml({"scenarios": entries}).rstrip("\n")
    return (
        f"W003 {file}: {identifier} declares no scenarios:. {found} Add this block to the "
        f"frontmatter, editing the frontmatter only (on an approved requirement, log the "
        f"change in the bundle's tiers/log.md):\n{block}\n{_SCENARIOS_DOCUMENTATION}"
    )


def _acceptance_warning(config: dict[str, Any], identifier: str, file: Path) -> str:
    """Build the ``W004`` finding for a live StRS no acceptance marker counts for."""
    keyword = _marker_keyword(config, "accepts")
    return (
        f"W004 {file}: {identifier} has no acceptance test: no {keyword} marker that "
        f"counts names it. Mark the test closest to the final product that walks each main "
        f"path with {keyword} {identifier}#S<n> ({keyword} {identifier} while it declares no "
        "scenarios:). That test may be costly and run in the main-branch pipeline, beside "
        "cheaper "
        f"{_marker_keyword(config, 'tests')} tests run on every pull or merge request. See "
        f"{_EXECUTION_COST_DOCUMENTATION}"
    )


def _listed_ids(value: Any) -> list[str]:
    """Return the requirement IDs held by a relation field, tolerating legacy scalars.

    Args:
        value:
            A frontmatter value: a list of IDs, a single ID string, or anything else.

    Returns:
        The string IDs in order; a single string counts as one ID and any other
        non-list value as none. Malformed fields are reported by validation.

    Examples:
        >>> _listed_ids(["A", "B"]), _listed_ids("A"), _listed_ids(None)
        (['A', 'B'], ['A'], [])
    """
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str)]
    return []


def _path_key(path: Path) -> str:
    """Return the key under which a requirement file is compared with a resolved path."""
    return os.path.normcase(os.path.abspath(path))


def _replacements(
    root: Path,
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
) -> dict[str, tuple[str | None, list[str]]]:
    """Return, for each requirement, its main replacement and its other replacements.

    The main replacement is the ID of the requirement whose path ``superseded_by``
    holds, ``None`` when there is none or it names no requirement. The others are
    the IDs of ``replaced_by``.
    """
    tiers = tiers_path(root)
    by_path = {_path_key(file): identifier for identifier, (file, _, _) in requirements.items()}
    result: dict[str, tuple[str | None, list[str]]] = {}
    for identifier, (file, data, _) in requirements.items():
        main: str | None = None
        value = data.get("superseded_by")
        if isinstance(value, str) and value.strip():
            found = resolve_path_value(value, file, tiers)
            if found is not None:
                main = by_path.get(_path_key(found))
        others = data.get("replaced_by")
        result[identifier] = (main, _listed_ids(others) if isinstance(others, list) else [])
    return result


def _replacement_ids(
    root: Path,
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
) -> dict[str, list[str]]:
    """Return, for each requirement, the IDs of every replacement: the main one, then the others."""
    return {
        identifier: ([main] if main else []) + others
        for identifier, (main, others) in _replacements(root, requirements).items()
    }


def _supersession_reverse(
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
    replacements: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Return, for each requirement, the sorted IDs of those it replaces (``supersedes``).

    Both ``superseded_by`` and ``replaced_by`` count, as *replacements* holds them.
    """
    reverse: dict[str, list[str]] = {identifier: [] for identifier in requirements}
    for identifier in requirements:
        for replacement in dict.fromkeys(replacements[identifier]):
            if replacement in reverse and replacement != identifier:
                reverse[replacement].append(identifier)
    return {identifier: sorted(values) for identifier, values in reverse.items()}


def _supersession_cycles(edges: dict[str, list[str]]) -> list[list[str]]:
    """Return each cycle of the supersession graph once, as a closed ID path.

    Args:
        edges:
            Mapping of requirement ID to the IDs replacing it.

    Returns:
        Cycles such as ``["A", "B", "A"]``, rotated to start at their smallest ID.

    Examples:
        >>> _supersession_cycles({"A": ["B"], "B": ["A"], "C": ["A"]})
        [['A', 'B', 'A']]
    """
    cycles: dict[tuple[str, ...], list[str]] = {}
    done: set[str] = set()

    def visit(node: str, stack: list[str]) -> None:
        """Depth-first walk recording back edges as cycles."""
        if node in stack:
            loop = stack[stack.index(node) :]
            pivot = loop.index(min(loop))
            ring = loop[pivot:] + loop[:pivot]
            cycles.setdefault(tuple(ring), [*ring, ring[0]])
            return
        if node in done:
            return
        stack.append(node)
        for following in edges.get(node, []):
            if following in edges:
                visit(following, stack)
        stack.pop()
        done.add(node)

    for start in sorted(edges):
        visit(start, [])
    return [cycles[key] for key in sorted(cycles)]


def _requirement_lookup(
    root: Path,
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
    file: Path,
) -> Any:
    """Return the lookup of the items of a ``superseded_by`` list of *file*.

    An item is a requirement ID, else it is looked up as a path in ``tiers/``.
    """
    tiers = tiers_path(root)
    by_path = bundle_lookup(file, tiers)

    def lookup(item: str) -> Match:
        if item in requirements:
            found_file, data, _ = requirements[item]
            return Match(describe(data, slash_path(root_relative(found_file, tiers))))
        return by_path(item)

    return lookup


def _schema_hint(root: Path) -> str:
    """Return the text for a ``tiers/_schema`` that still declares ``superseded_by`` as a list."""
    schema_dir = tiers_path(root) / "_schema"
    for candidate in sorted(schema_dir.glob("*.schema.y*ml")):
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        data = parse_yaml(text)
        declared = (data or {}).get("properties", {}).get("superseded_by")
        if isinstance(declared, dict) and declared.get("type") == "array":
            return schema_hint_text(f"_schema/{candidate.name}", "requirement")
    return ""


def _relation_findings(
    requirements: dict[str, tuple[Path, dict[str, Any], str]],
    lifecycle_key: str = "lifecycle",
    root: Path | None = None,
) -> list[str]:
    """Check ``superseded_by``, ``replaced_by`` and ``relates_to`` authoring rules.

    ``superseded_by`` is the path of the main replacement; ``replaced_by`` lists the
    IDs of the others. A list, or an ID in place of the path, is an error with the
    text of the first case of W23.

    Returns:
        Error findings (no code prefix).
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-012
    findings: list[str] = []
    edges: dict[str, list[str]] = {}
    replacements = _replacements(root, requirements) if root is not None else {}
    hint = _schema_hint(root) if root is not None else ""
    for identifier, (file, data, _) in requirements.items():
        value = data.get("relates_to")
        if value is not None and not (
            isinstance(value, list) and all(isinstance(item, str) for item in value)
        ):
            findings.append(f"{file}: relates_to must be a list of requirement IDs")
        ids = _listed_ids(value)
        findings.extend(
            f"{file}: relates_to must not reference the requirement itself"
            for target in ids
            if target == identifier
        )
        findings.extend(
            f"{file}: duplicate relates_to target {target}"
            for target in sorted({item for item in ids if ids.count(item) > 1})
        )

        main_value = data.get("superseded_by")
        has_main = not (
            main_value is None
            or (isinstance(main_value, (str, list)) and not main_value)
            or (isinstance(main_value, str) and not main_value.strip())
        )
        if has_main:
            if root is not None and isinstance(main_value, list):
                findings.append(
                    list_message(
                        file,
                        list(main_value),
                        _requirement_lookup(root, requirements, file),
                        schema_hint=hint,
                        subject="Requirement",
                    )
                )
            elif root is not None and isinstance(main_value, str) and main_value in requirements:
                findings.append(
                    list_message(
                        file,
                        [main_value],
                        _requirement_lookup(root, requirements, file),
                        schema_hint=hint,
                        subject="Requirement",
                        lead=f"superseded_by is the ID '{main_value}', not a path",
                    )
                )
            elif not isinstance(main_value, str):
                findings.append(f"{file}: superseded_by must be the path of one requirement")
        others = data.get("replaced_by")
        if others is not None and not (
            isinstance(others, list) and all(isinstance(item, str) for item in others)
        ):
            findings.append(f"{file}: replaced_by must be a list of requirement IDs")
        main, listed = replacements.get(identifier, (None, _listed_ids(others)))
        everything = ([main] if main else []) + listed
        findings.extend(
            f"{file}: a requirement must not be replaced by itself ({target})"
            for target in dict.fromkeys(everything)
            if target == identifier
        )
        findings.extend(
            f"{file}: duplicate replacement {target}"
            for target in sorted({item for item in everything if everything.count(item) > 1})
        )
        edges[identifier] = [
            target
            for target in dict.fromkeys(everything)
            if target in requirements and target != identifier
        ]
        lifecycle = data.get(lifecycle_key)
        if lifecycle == "superseded" and not has_main:
            findings.append(
                f"{file}: lifecycle superseded requires superseded_by, "
                "the path of the main replacement, such as /swrs/core/SwRS-EXAMPLE-CORE-002.md"
            )
        if lifecycle != "superseded" and has_main:
            findings.append(f"{file}: superseded_by is only valid when lifecycle is superseded")
        if others and not has_main:
            findings.append(f"{file}: replaced_by is only valid beside superseded_by")
    for cycle in _supersession_cycles(edges):
        findings.append(
            f"{requirements[cycle[0]][0]}: supersession cycle {' -> '.join(cycle)} "
            "(superseded_by and replaced_by)"
        )
    return findings


def graph(root: Path) -> dict[str, Any]:
    """Return authored and computed reverse derivation and supersession edges.

    .. versionchanged:: 0.15.0
        Also return ``superseded_by``, the computed ``supersedes`` and ``relates_to``.

    .. versionchanged:: 0.20.0
        ``superseded_by`` is one ID (``None`` when there is none), the requirement at
        the path of the field, and ``replaced_by`` lists the IDs of the others;
        ``supersedes`` covers both.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    Args:
        root:
            Bundle root containing the requirement documents.

    Returns:
        Authored parent edges (``derives_from``), computed child edges
        (``derived_by``), the main replacement (``superseded_by``), the other
        replacements (``replaced_by``), their computed inverse (``supersedes``),
        authored lateral links (``relates_to``) and graph errors, including unknown
        ``derives_from``, ``superseded_by``, ``replaced_by`` or ``relates_to``
        targets.

    Raises:
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     graph(root)["errors"]
        []
    """
    requirements = load_requirements(root)
    reverse: dict[str, list[str]] = {identifier: [] for identifier in requirements}
    errors: list[str] = []
    for identifier, (file, data, _) in requirements.items():
        for parent in data.get("derives_from", []) or []:
            if parent not in requirements:
                errors.append(f"{file}: unknown derives_from target {parent}")
            else:
                reverse[parent].append(identifier)
    replacements = _replacements(root, requirements)
    for identifier, (file, data, _) in requirements.items():
        for target in _listed_ids(data.get("relates_to")):
            if target not in requirements:
                errors.append(f"{file}: unknown relates_to target {target}")
        for target in replacements[identifier][1]:
            if target not in requirements:
                errors.append(f"{file}: unknown replaced_by target {target}")
        value = data.get("superseded_by")
        if (
            isinstance(value, str)
            and value.strip()
            and value not in requirements
            and replacements[identifier][0] is None
        ):
            errors.append(f"{file}: unknown superseded_by target {value}")
    every = {
        identifier: ([main] if main else []) + others
        for identifier, (main, others) in replacements.items()
    }
    return {
        "derives_from": {
            identifier: data[1].get("derives_from", []) or []
            for identifier, data in requirements.items()
        },
        "derived_by": {identifier: sorted(values) for identifier, values in reverse.items()},
        "superseded_by": {identifier: main for identifier, (main, _) in replacements.items()},
        "replaced_by": {identifier: others for identifier, (_, others) in replacements.items()},
        "supersedes": _supersession_reverse(requirements, every),
        "relates_to": {
            identifier: _listed_ids(data[1].get("relates_to"))
            for identifier, data in requirements.items()
        },
        "errors": errors,
    }


def is_warning_finding(finding: str) -> bool:
    """Return whether a :func:`validate_requirements` finding is a warning.

    A warning is told by its code: ``W``, digits and a space at the start. The first letter
    alone would also take an error whose path starts with ``W``.

    .. versionadded:: 0.23.0

    Args:
        finding:
            One finding string returned by :func:`validate_requirements`.

    Returns:
        ``True`` for ``W<number>`` findings.

    Examples:
        >>> is_warning_finding("W17 a.schema.yaml: cannot be parsed")
        True
        >>> is_warning_finding("Web/tests/test_x.py:3: marker does not count")
        False
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-005
    return re.match(r"W\d+ ", finding) is not None


def is_info_finding(finding: str) -> bool:
    """Return whether a :func:`validate_requirements` finding is informational.

    Args:
        finding:
            One finding string returned by :func:`validate_requirements`.

    Returns:
        ``True`` for ``I<number>`` findings, which never fail validation.

    Examples:
        >>> is_info_finding("I1 a.schema.yaml: schema file 'a.schema.yaml' is empty")
        True
        >>> is_info_finding("W17 a.schema.yaml: cannot be parsed")
        False
    """
    return re.match(r"I\d+ ", finding) is not None


# @implements_req SwRS-OKFSCHEMA-OKFREQ-005
def validate_requirements(
    root: Path,
    prose: bool = False,
    *,
    check_links: bool = False,
    project_root: Path | None = None,
) -> list[str]:
    """Run deterministic structural and graph checks.

    .. versionchanged:: 0.20.0
       Also checks the ``title``, ``description`` and ``apart`` of each scope and reports
       ``W005`` for a described scope that no requirement has.

    .. versionchanged:: 0.22.0
       A link under ``tiers/`` that leaves the bundle raises
       :class:`~okf_schema._internal.utils.BundleBoundaryError` instead of being returned as
       a finding. Checks the ``follows`` of each scope and each ``known_deviation``, and
       reports ``W008`` for a deviation in a scope that follows no standard.

    .. versionchanged:: 0.22.0
       Scans the markers in every mode and reports each requirement of a leaf tier that is
       in force, not exempt, and without an implementation marker or a test marker: ``W006``,
       or an error without a code when ``missing_markers`` is ``error``.

    .. versionchanged:: 0.22.0
       Runs the wording rules that ``wording`` of ``config.yml`` turns on: ``W007``, or an
       error without a code for a rule at level ``error``. ``prose`` does not control them.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    .. versionchanged:: 0.23.0
        An ``index.md`` or ``log.md`` under ``tiers/`` that is not UTF-8 raises
        :class:`RequirementError` with its ``E1`` finding.

    Args:
        root:
            The bundle root.
        prose:
            When ``True``, also emit advisory ``W`` prose warnings. Advisory
            findings never make structural validation fail on their own.
        check_links:
            Enable opt-in ``x-okf-link`` target checking.
        project_root:
            Explicit project root for project-relative links. If unavailable,
            the containing Git root of each requirement document is used.

    Returns:
        A list of findings. Structural errors have no ``W`` or ``I`` code
        prefix. Schema files that yield no schema are reported as ``W17``
        (unparsable or not a mapping) or ``I1`` (empty, informational). A requirement
        without a marker is ``W006``, or an error at ``missing_markers: error``. A wording
        rule that a requirement breaks is ``W007``, or an error at its level ``error``.

    Raises:
        RequirementError:
            If the bundle cannot be read: a requirement or a required schema is unusable.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     validate_requirements(root)
        []
    """
    config = load_config(root)
    requirements = load_requirements(root)
    # lint, status and the report read these: refuse before any of them writes.
    for reserved in sorted(tiers_path(root).glob("**/*.md")):
        if reserved.name in {"index.md", "log.md"} and reserved.is_file():
            _refuse_non_utf8(reserved)
    errors: list[str] = _ownership_config_findings(config)
    errors.extend(_scope_description_findings(config, requirements))
    standards, flawed_standards = _read_standards(root)
    errors.extend(finding for found in flawed_standards.values() for finding in found)
    followed = {*standards, *flawed_standards}
    lifecycle_key = lifecycle_field(config)
    accepted_lifecycles = lifecycle_values(root, config)
    fields = (
        "type",
        "id",
        "uuid",
        "title",
        "description",
        "project",
        "scope",
        lifecycle_field(config),
        "origin",
        "tier",
    )
    schemas_dir = tiers_path(root) / "_schema"
    base_schema = schemas_dir / "base.schema.yaml"
    if not base_schema.is_file():
        raise RequirementError(f"missing requirement schema: {base_schema}")
    schemas, schema_diagnostics = load_schema_database_with_diagnostics(schemas_dir)
    schema_findings = [f"{item.code} {item.path}: {item.message}" for item in schema_diagnostics]
    normalized_schemas = {name.casefold(): schema for name, schema in schemas.items()}
    acceptance_mode = _acceptance_mode(config)
    for level in ("StRS", "SwRS"):
        if level.casefold() not in normalized_schemas:
            problems = "; ".join(schema_findings)
            raise RequirementError(
                f"missing requirement schema for type {level}: {schemas_dir}"
                + (f" ({problems})" if problems else "")
            )
    errors.extend(schema_findings)
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    reported: set[str] = set()
    for name, schema in sorted(schemas.items()):
        for problem in projection_problems(schema):
            if problem not in reported:
                reported.add(problem)
                errors.append(f"{schemas_dir / name}: {problem}")
    projections: dict[str, Any] = {}
    link_context = _FileLinkContext()
    retired = set(config["retired_ids"])
    # One scan per validation: the missing markers and the acceptance paths share it.
    scan: dict[str, Any] = {}
    try:
        scan = marker_scan(root)
    except RequirementError:
        # A configuration the scan cannot use must not fail a project that did not ask for
        # the check. The third mode and the level ``error`` cannot do without the scan.
        if acceptance_mode or _missing_markers_level(config) == "error":
            raise
    evidence: dict[str, Any] = {}
    accepted_markers: dict[str, list[dict[str, Any]]] = {}
    if acceptance_mode:
        evidence = _scenario_evidence(config, requirements, scan)
        errors.extend(evidence["findings"])
        for marker in scan["scenario_markers"]:
            if marker["marker"] == "accepts":
                accepted_markers.setdefault(marker["id"], []).append(marker)
        errors.extend(_swrs_schema_refusal_findings(schemas_dir, normalized_schemas))
    for identifier, (file, data, text) in requirements.items():
        if prose and body_is_unfilled(text):
            errors.append(f"W002 {file}: body has no filled EARS expression")
        level = str(data.get("type", ""))
        if level.casefold() not in normalized_schemas:
            errors.append(f"{file}: no schema configured for type {level}")
        else:
            schema_data = dict(normalized_schemas[level.casefold()])
            base = normalized_schemas.get("base") or normalized_schemas.get("base.schema")
            if base is None:
                # The file is there, so it could not be read: say why.
                # @implements_req SwRS-OKFSCHEMA-OKFREQ-014#S6
                cause = "; ".join(
                    f"{item.code} {item.path}: {item.message}"
                    for item in schema_diagnostics
                    if item.code == "W17" and item.path == base_schema
                )
                raise RequirementError(
                    f"missing requirement schema: {base_schema}" + (f" ({cause})" if cause else "")
                )
            schema_data["allOf"] = [base, *schema_data.get("allOf", [])[1:]]
            validator = Draft202012Validator(schema_data, format_checker=FormatChecker())
            checked = data
            marker_files = sorted({m["file"] for m in accepted_markers.get(identifier, [])})
            if acceptance_mode and marker_files:
                checked = {**data, "accepted_in_files": marker_files}
            for error in validator.iter_errors(checked):
                if checked is not data and list(error.absolute_path) == ["accepted_in_files"]:
                    keyword = _marker_keyword(config, "accepts")
                    description = error.schema.get("description", error.message)
                    errors.extend(
                        f"{m['file']}:{m['line']}: {keyword} {identifier}: {description}"
                        for m in accepted_markers[identifier]
                    )
                else:
                    message = error.message
                    if list(error.absolute_path)[:1] in (["superseded_by"], ["replaced_by"]):
                        hint = _schema_hint(root)
                        if hint:
                            message = f"{message}. {hint}"
                    errors.append(f"{file}: {message}")
            projection = projections.setdefault(level, schema_projection(schema_data))
            if projection.status_field not in (None, "status"):
                expected = projected_status(data, projection)
                if "status" in data and data["status"] != expected:
                    errors.append(
                        f"{file}: status {data.get('status')} does not match "
                        f"{projection.status_field} {data.get(projection.status_field)} "
                        f"(expected {expected}); run okfreq update-coverage"
                    )
            if check_links:
                for diagnostic in check_file_links(
                    data,
                    schema_data,
                    file,
                    bundle_root=tiers_path(root),
                    project_root=project_root,
                    _context=link_context,
                ):
                    errors.append(f"{diagnostic.code} {file}: {diagnostic.message}")
        errors.extend(f"{file}: missing {field}" for field in fields if not data.get(field))
        if data.get("id") != identifier or _id_pattern(config).fullmatch(identifier) is None:
            errors.append(f"{file}: invalid ID")
        try:
            uuid.UUID(str(data.get("uuid")))
        except (ValueError, AttributeError, TypeError):
            errors.append(f"{file}: invalid UUID")
        if identifier in retired:
            errors.append(
                f"{file}: ID {identifier} is listed in retired_ids and must not be reused"
            )
        if data.get(lifecycle_key) not in accepted_lifecycles:
            errors.append(f"{file}: invalid {lifecycle_key}")
        errors.extend(_approval_findings(file, data, config, lifecycle_key))
        errors.extend(_deviation_findings(file, identifier, data, text, lifecycle_key, followed))
        if data.get("type") not in config_tiers(config):
            errors.append(f"{file}: unconfigured tier {data.get('type')}")
        if data.get("annotation_exemption") is True and not data.get("exemption_reason"):
            errors.append(f"{file}: annotation exemption requires exemption_reason")
        level_config = config_tiers(config).get(str(data.get("type")), {})
        if level_config.get("derives_from") and not data.get("derives_from"):
            errors.append(f"{file}: {data.get('type')} requires derives_from")
        for parent in data.get("derives_from", []) or []:
            if (
                parent in requirements
                and level_config.get("derives_from")
                and requirements[parent][1].get("type") not in level_config["derives_from"]
            ):
                errors.append(f"{file}: invalid parent tier")
        if prose and len(str(data.get("description", "")).split()) < 3:
            errors.append(f"W001 {file}: description is unusually short")
        if acceptance_mode and data.get("type") in ("StRS", "SwRS"):
            errors.extend(
                f"{file}: scenarios: {problem} "
                "(each entry is {id: S<n>, title: <text>}, ids unique)"
                for problem in _scenario_problems(data)
            )
            reason = data.get("acceptance_exemption_reason")
            if (
                data.get("type") == "StRS"
                and data.get("acceptance_exemption") is True
                and isinstance(reason, str)
                and not reason.strip()
            ):
                errors.append(f"{file}: acceptance_exemption_reason must not be blank")
    if acceptance_mode:
        state = _scenario_state(requirements, evidence)
        for identifier, (file, data, text) in requirements.items():
            if data.get("type") != "StRS" or not _is_live(data, lifecycle_key):
                continue
            _, body = extract_frontmatter(text)
            if not state[identifier]["declared"]:
                errors.append(_scenarios_warning(identifier, file, body or ""))
            if not state[identifier]["accepts"] and _acceptance_waiver(data) is None:
                errors.append(_acceptance_warning(config, identifier, file))
    if scan:
        errors.extend(_missing_marker_findings(config, requirements, scan, lifecycle_key))
    errors.extend(
        wording_findings(_wording_rules(config), requirements, config_tiers(config), lifecycle_key)
    )
    errors.extend(graph(root)["errors"])
    errors.extend(_relation_findings(requirements, lifecycle_key, root))
    errors.extend(_okf_findings(root))
    return errors


def _missing_marker_findings(
    config: dict[str, Any],
    requirements: Mapping[str, tuple[Path, dict[str, Any], str]],
    scan: Mapping[str, Any],
    lifecycle_key: str,
) -> list[str]:
    """Report each leaf requirement in force that lacks an implementation or a test marker.

    One marker of each kind is enough, whatever the StRS test-coverage mode. The finding is
    ``W006``, or an error without a code when ``missing_markers`` is ``error``.
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-005
    leaf_levels = _leaf_levels(config)
    keywords = _marker_keywords(config["markers"])
    as_error = _missing_markers_level(config) == "error"
    findings: list[str] = []
    for identifier, (file, data, _) in requirements.items():
        if (
            data.get("type") not in leaf_levels
            or str(data.get(lifecycle_key)) in _NOT_IN_FORCE_LIFECYCLES
            or data.get("annotation_exemption") is True
        ):
            continue
        missing: list[str] = []
        if identifier not in scan["implemented"]:
            missing.append(
                f"no implementation marker ({keywords['implements']}) in the source_dirs"
            )
        if identifier not in scan["tested"]:
            missing.append(f"no test marker ({keywords['tests']}) in the test_dirs")
        if not missing:
            continue
        text = (
            f"{file}: {identifier} has {' and '.join(missing)} of config.yml. "
            f"{_MISSING_MARKER_ADVICE}"
        )
        findings.append(f"{text} (missing_markers: error)" if as_error else f"W006 {text}")
    return findings


# okf-schema checks that requirement bundles cover otherwise: provenance is recorded
# by verified, relation lists stay in block style, and okfreq lint owns the indexes
# (lint --check reports a missing or stale one; W27, an index with no section of
# links, is left out as W4 is).
_OKF_IGNORED_CODES = frozenset({"W3", "W4", "W7", "W27"})


def _swrs_schema_refusal_findings(
    schemas_dir: Path, normalized_schemas: dict[str, dict[str, Any]]
) -> list[str]:
    """Check that the composed SwRS schema refuses ``accepted_in_files`` (Q48)."""
    base = normalized_schemas.get("base") or normalized_schemas.get("base.schema")
    swrs = normalized_schemas.get("swrs")
    if base is None or swrs is None:
        return []
    composed = dict(swrs)
    composed["allOf"] = [base, *swrs.get("allOf", [])[1:]]
    validator = Draft202012Validator(composed, format_checker=FormatChecker())
    refused = any(
        list(error.absolute_path) == ["accepted_in_files"]
        for error in validator.iter_errors({"accepted_in_files": ["x"]})
    )
    if refused:
        return []
    path = schemas_dir / "swrs.schema.yaml"
    declaration = dump_yaml({"accepted_in_files": _ACCEPTED_IN_FILES_REFUSAL}).rstrip("\n")
    return [
        f"{path}: accepted_in_files is not refused; mode {ACCEPTANCE_PATHS_MODE} needs the "
        "okf-schema 0.18.0 declaration: update the bundle schema by adding under "
        f"properties:\n{declaration}"
    ]


def _okf_findings(root: Path) -> list[str]:
    """Run the base OKF checks of ``okf-schema validate`` on the tiers folder."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
    report = validate_okf_bundle(tiers_path(root))
    return [
        f"{finding.code} {finding.path}: {finding.message}"
        for finding in [*report.errors, *report.warnings, *report.infos]
        if finding.code not in _OKF_IGNORED_CODES
        # okfreq reports a list in superseded_by itself, as an error with the same text
        and not (finding.code == "W23" and LIST_MARKER in finding.message)
    ]


def update_coverage(
    root: Path,
    *,
    check: bool = False,
    show_diff: bool = False,
) -> list[str]:
    """Update generated coverage fields atomically or preview their changes.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            Bundle root containing requirements and scan configuration.
        check:
            When ``True``, report changed paths without writing them.
        show_diff:
            When ``True``, print unified diffs without writing them.

    Returns:
        Paths of requirement documents that changed or would change.

    Raises:
        RequirementError:
            If ``generated_fields`` is malformed or contains unsupported
            field names.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    .. versionchanged:: 0.15.0
        Also maintains ``supersedes``, the inverse of ``superseded_by``, when it
        is listed in ``generated_fields``.

    .. versionchanged:: 0.17.0
        Also maintains the OKF projection: ``status`` and ``verified`` when they
        are listed in ``generated_fields``, and the generated Links section of
        every field whose schema carries a ``link-projection``.

    .. versionchanged:: 0.18.0
        In mode ``linked-swrs-and-acceptance-paths``, writes ``tested_in_files`` and
        ``accepted_in_files`` on a StRS from its counting markers, and lists only
        counting ``@tests_req`` files on a SwRS. In the other modes it removes
        both fields from a StRS.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    Examples:
        >>> from pathlib import Path
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     update_coverage(root, check=True)
        []
    """
    requirements = load_requirements(root)
    config = load_config(root)
    scan = marker_scan(root)
    acceptance_mode = _acceptance_mode(config)
    state = (
        _scenario_state(requirements, _scenario_evidence(config, requirements, scan))
        if acceptance_mode
        else {}
    )
    configured_fields = config.get("generated_fields", [])
    if not isinstance(configured_fields, list):
        raise RequirementError("generated_fields must be a list")
    unsupported = set(map(str, configured_fields)) - SUPPORTED_GENERATED_FIELDS
    if unsupported:
        raise RequirementError(f"unsupported generated_fields: {', '.join(sorted(unsupported))}")
    reverse: dict[str, list[str]] = {identifier: [] for identifier in requirements}
    for _, (_, data, _) in requirements.items():
        for parent in data.get("derives_from", []) or []:
            if parent in reverse:
                reverse[parent].append(str(data.get("id")))
    supersedes = _supersession_reverse(requirements, _replacement_ids(root, requirements))
    projector = requirement_projector(root, config)
    changed: list[str] = []
    for identifier, (file, _, text) in requirements.items():
        available_updates: dict[str, Any] = {"derived_by": sorted(reverse[identifier])}
        if supersedes[identifier] or "supersedes" in requirements[identifier][1]:
            # Written only where it has a value (or is already present), so a bundle
            # that never supersedes anything gains no empty ``supersedes: []`` lines.
            available_updates["supersedes"] = supersedes[identifier]
        authored = requirements[identifier][1]
        _, owner = owner_policy(
            config,
            str(authored.get("tier") or authored.get("type") or ""),
            str(authored.get("scope") or ""),
        )
        # None removes a stale value once no owner is configured any more.
        available_updates["default_owner_email"] = owner
        tier_name = str(requirements[identifier][1].get("type"))
        if tier_name == "SwRS":
            available_updates.update(
                {
                    "implemented_in_files": sorted(scan["implemented"].get(identifier, [])),
                    "tested_in_files": (
                        state[identifier]["tests"]
                        if acceptance_mode
                        else sorted(scan["tested"].get(identifier, []))
                    ),
                }
            )
        elif tier_name == "StRS" and acceptance_mode:
            available_updates.update(
                {
                    "tested_in_files": state[identifier]["tests"],
                    "accepted_in_files": state[identifier]["accepts"],
                }
            )
        updates = {
            key: available_updates[key] for key in configured_fields if key in available_updates
        }
        rendered = _render_frontmatter(text, updates)
        if str(requirements[identifier][1].get("type")) == "StRS":
            removed: dict[str, Any] = {"implemented_in_files": None}
            if not acceptance_mode:
                removed.update({"tested_in_files": None, "accepted_in_files": None})
            rendered = _render_frontmatter(rendered, removed)
        try:
            rendered = projector.project(file, rendered)
        except ProjectionError as exc:
            raise RequirementError(f"{file}: {exc}") from exc
        if rendered == text:
            continue
        changed.append(str(file))
        if show_diff:
            print(
                "".join(
                    difflib.unified_diff(
                        text.splitlines(True),
                        rendered.splitlines(True),
                        fromfile=str(file),
                        tofile=str(file),
                    )
                )
            )
        elif not check:
            _atomic_write(file, rendered)
    return changed


def _is_retired(data: Mapping[str, Any], config: dict[str, Any]) -> bool:
    """Return whether the frontmatter *data* holds a retired lifecycle."""
    return str(data.get(lifecycle_field(config))) in RETIRED_LIFECYCLES


def report(root: Path) -> dict[str, Any]:
    """Build a detailed requirements-linkage report.

    Linkage coverage is deliberately separate from test execution coverage:
    a requirement is test-covered when at least one test marker references it.
    No conclusion about whether that test ran or passed is made here.

    .. versionchanged:: 0.20.0
       The entry of a scope that ``config.yml`` describes carries the ``title``,
       ``description`` and ``apart`` it was given, as written.

    .. versionchanged:: 0.22.0
       A link under ``tiers/`` that leaves the bundle raises
       :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
       is read. ``conformance`` lists each scope that follows a standard, with its known
       deviations; the key is left out when no scope follows one.

    .. versionchanged:: 0.23.0
        An error whose path starts with ``W`` is no longer left out of ``errors``.
        An empty ``scopes:`` key gives ``{}``, not ``null``.
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    .. versionchanged:: 0.23.1
        A retired requirement (``superseded``, ``deprecated`` or ``archived``) keeps its record
        and is left out of the coverage targets, the totals, the scopes, the missing lists, the
        exemptions and ``linked_swrs``. In modes ``linked-swrs`` and
        ``linked-swrs-and-validation-test``, an exempt SwRS with a test marker is ``covered``
        for its use case.

    Args:
        root:
            Bundle root to validate and scan.

    Returns:
        A serializable report containing traceability totals, requirement
        records, diagnostics, and provenance.

    Raises:
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).

    Examples:
        >>> from tempfile import TemporaryDirectory
        >>> with TemporaryDirectory() as directory:
        ...     root = init_requirements(Path(directory) / "requirements")
        ...     report(root)["totals"]["requirements"]
        0
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-004
    requirements = load_requirements(root)
    trace = marker_scan(root)
    graph_result = graph(root)
    errors = [
        item
        for item in validate_requirements(root)
        if not is_warning_finding(item) and not is_info_finding(item)
    ]
    config = load_config(root)
    lifecycle: dict[str, int] = {}
    for _, data, _ in requirements.values():
        value = str(data.get(lifecycle_field(config), "invalid"))
        lifecycle[value] = lifecycle.get(value, 0) + 1
    leaf_levels = _leaf_levels(config)
    acceptance_mode = _acceptance_mode(config)
    in_force = {
        identifier: entry
        for identifier, entry in requirements.items()
        if not _is_retired(entry[1], config)
    }
    state: dict[str, dict[str, Any]] = {}
    counting_tests: dict[str, list[str]] = dict(trace["tested"])
    counting_acceptance: dict[str, list[str]] = {}
    if acceptance_mode:
        state = _scenario_state(requirements, _scenario_evidence(config, requirements, trace))
        counting_tests = {
            identifier: record["tests"]
            for identifier, record in state.items()
            if requirements[identifier][1].get("type") == "SwRS" and record["tests"]
        }
        counting_tests.update(
            {
                identifier: files
                for identifier, files in trace["tested"].items()
                if identifier not in state
            }
        )
        counting_acceptance = {
            identifier: record["accepts"]
            for identifier, record in state.items()
            if "accepts" in record and record["accepts"]
        }

    def test_covered(identifier: str) -> bool:
        """Return whether the leaf requirement counts as covered by tests."""
        if acceptance_mode and identifier in state:
            return bool(state[identifier]["test_covered"])
        return identifier in trace["tested"]

    missing_implementation: list[str] = []
    missing_tests: list[str] = []
    exemptions: list[dict[str, str]] = []
    for identifier, (_, data, _) in in_force.items():
        if data.get("type") not in leaf_levels:
            continue
        if data.get("annotation_exemption") is True:
            exemptions.append({"id": identifier, "reason": str(data.get("exemption_reason") or "")})
            continue
        if identifier not in trace["implemented"]:
            missing_implementation.append(identifier)
        if not test_covered(identifier):
            missing_tests.append(identifier)
    coverage_targets = {
        identifier: (file, data, text)
        for identifier, (file, data, text) in in_force.items()
        if data.get("type") in leaf_levels and data.get("annotation_exemption") is not True
    }
    implemented = set(trace["implemented"]) & set(coverage_targets)
    tested = {identifier for identifier in coverage_targets if test_covered(identifier)}
    fully_traceable = implemented & tested
    strs_test_coverage_mode = _strs_test_coverage_mode(config)
    stakeholder_coverage: dict[str, dict[str, Any]] = {}
    for identifier, (_, data, _) in requirements.items():
        if data.get("type") != "StRS":
            continue
        linked_swrs = sorted(
            child
            for child in graph_result["derived_by"].get(identifier, [])
            if child in in_force and in_force[child][1].get("type") == "SwRS"
        )
        if acceptance_mode:
            stakeholder_coverage[identifier] = _acceptance_stakeholder_coverage(
                identifier,
                data,
                state[identifier],
                [(child, requirements[child][1]) for child in linked_swrs],
                tested,
            )
            continue
        # An exempt SwRS is no coverage target, so ``tested`` does not hold it: ask its markers.
        linked_swrs_report = [
            {"id": child, "status": "covered" if test_covered(child) else "missing"}
            for child in linked_swrs
        ]
        validation_files = trace["validation_tests"].get(identifier, [])
        linked_swrs_covered = bool(linked_swrs) and all(map(test_covered, linked_swrs))
        validation_defined = bool(validation_files)
        covered = linked_swrs_covered and (
            strs_test_coverage_mode == "linked-swrs" or validation_defined
        )
        stakeholder_coverage[identifier] = {
            "status": "covered" if covered else "missing",
            "mode": strs_test_coverage_mode,
            "linked_swrs": linked_swrs_report,
            "validation_tests": {
                "status": "defined" if validation_defined else "missing",
                "files": validation_files,
                "count": len(validation_files),
            },
        }

    # A retired StRS keeps its block for its record, and is in no total.
    counted_coverage = [
        coverage for identifier, coverage in stakeholder_coverage.items() if identifier in in_force
    ]
    stakeholder_total = len(counted_coverage)
    stakeholder_covered = sum(coverage["status"] == "covered" for coverage in counted_coverage)

    def percentage(count: int, total: int) -> float:
        """Return a percentage rounded to two decimal places."""
        return round((count / total) * 100, 2) if total else 100.0

    requirement_records: list[dict[str, Any]] = []
    for identifier, (file, data, text) in sorted(requirements.items()):
        source_links = trace["implemented"].get(identifier, [])
        test_links = counting_tests.get(identifier, [])
        coverage_target = identifier in coverage_targets
        stakeholder_details = stakeholder_coverage.get(identifier)
        implementation = {
            "status": "not_applicable"
            if stakeholder_details
            else ("covered" if source_links else "missing"),
            "files": [] if stakeholder_details else source_links,
            "count": 0 if stakeholder_details else len(source_links),
        }
        tests = {
            "status": stakeholder_details["status"]
            if stakeholder_details
            else ("covered" if test_covered(identifier) else "missing"),
            "files": (
                stakeholder_details["validation_tests"]["files"]
                if stakeholder_details
                else test_links
            ),
            "count": (
                stakeholder_details["validation_tests"]["count"]
                if stakeholder_details
                else len(test_links)
            ),
        }
        record: dict[str, Any] = {
            "id": identifier,
            "path": file.relative_to(project_path(root)).as_posix(),
            "text": text,
            "frontmatter": data,
            "scope": data.get("scope"),
            "tier": data.get("tier", data.get("type")),
            "derives_from": data.get("derives_from", []) or [],
            "superseded_by": graph_result["superseded_by"][identifier],
            "replaced_by": graph_result["replaced_by"][identifier],
            "supersedes": graph_result["supersedes"][identifier],
            "relates_to": graph_result["relates_to"][identifier],
            "coverage_target": coverage_target,
            "implementation": implementation,
            "tests": tests,
            "execution": {"status": "not_collected", "results": []},
            "diagnostics": {
                "exempted": data.get("annotation_exemption") is True,
                "errors": [error for error in errors if identifier in error],
            },
        }
        if stakeholder_details:
            record["stakeholder_test_coverage"] = stakeholder_details
        if acceptance_mode and "transitions" in state.get(identifier, {}):
            record["transitions"] = state[identifier]["transitions"]
        requirement_records.append(record)

    scopes: dict[str, dict[str, Any]] = {}
    configured_scopes = config.get("scopes", {})
    described_scopes = scope_descriptions(config)
    for identifier, (_, data, _) in coverage_targets.items():
        scope_name = str(data.get("scope", ""))
        scope_report = scopes.setdefault(
            scope_name,
            {"requirements": 0, "implemented": 0, "tested": 0, "fully_traceable": 0},
        )
        scope_report["requirements"] += 1
        scope_report["implemented"] += identifier in implemented
        scope_report["tested"] += identifier in tested
        scope_report["fully_traceable"] += identifier in fully_traceable
        scope_report["configured"] = (
            isinstance(configured_scopes, dict) and scope_name in configured_scopes
        )
        scope_report.update(described_scopes.get(scope_name, {}))
    for values in scopes.values():
        total = values["requirements"]
        values["source_coverage_percent"] = percentage(values["implemented"], total)
        values["test_coverage_percent"] = percentage(values["tested"], total)
        values["combined_coverage_percent"] = percentage(values["fully_traceable"], total)

    conformance = _conformance(root, config, requirements)
    total = len(coverage_targets)
    try:
        package_version = version("okf-schema")
    except PackageNotFoundError:
        package_version = "unknown"
    detailed = {
        "report_format": "okfreq-requirements-report",
        "format_version": 3,
        "generated_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "generated_by": {
            "tool": "okfreq",
            "version": package_version,
            "command": "okfreq generate-report",
        },
        "scan": {
            # An empty ``scopes:`` key is no scope, not ``null``.
            "source_and_test_directories": config.get("scopes") or {},
        },
        "execution_evidence": {
            "status": "not_collected",
            "result_files": [],
            "description": "Only linked test markers were scanned.",
        },
        "coverage_definition": {
            "population": (
                "configured leaf requirements without annotation exemptions; retired "
                "requirements (superseded, deprecated, archived) are left out"
            ),
            "source": "at least one @implements_req marker for each SwRS coverage target",
            "tests": (
                ACCEPTANCE_PATHS_TESTS_DEFINITION
                if acceptance_mode
                else "at least one @tests_req marker for each SwRS coverage target"
            ),
            "combined": "at least one source marker and one test marker",
            "stakeholder_tests": STRS_TEST_COVERAGE_DESCRIPTIONS[strs_test_coverage_mode],
            "stakeholder_test_coverage_mode": strs_test_coverage_mode,
        },
        "totals": {
            "requirements": len(in_force),
            "coverage_target_requirements": total,
            "implemented": len(implemented),
            "tested": len(tested),
            "fully_traceable": len(fully_traceable),
            "source_coverage_percent": percentage(len(implemented), total),
            "test_coverage_percent": percentage(len(tested), total),
            "combined_coverage_percent": percentage(len(fully_traceable), total),
        },
        "stakeholder_test_coverage": {
            "mode": strs_test_coverage_mode,
            "requirements": stakeholder_total,
            "covered": stakeholder_covered,
            "coverage_percent": percentage(stakeholder_covered, stakeholder_total),
            **(
                {
                    "paths": {
                        key: sum(coverage["paths"][key] for coverage in counted_coverage)
                        for key in ("total", "tested", "accepted")
                    }
                }
                if acceptance_mode
                else {}
            ),
        },
        "scopes": scopes,
        **({"conformance": conformance} if conformance else {}),
        "requirements": requirement_records,
        # Keep the original aggregate section stable for callers that consumed
        # the pre-v1 report while exposing the richer v1 fields above.
        "marker_coverage": {
            "implemented": len(trace["implemented"]),
            "tested": len(counting_tests),
            "missing_ids": trace["missing_ids"],
            "duplicates": trace["duplicates"],
            "non_leaf": trace["non_leaf"],
            "warnings": trace["warnings"],
            "missing_implementation": sorted(missing_implementation),
            "missing_tests": sorted(missing_tests),
            "validation_tests": (
                counting_acceptance if acceptance_mode else trace["validation_tests"]
            ),
            "exemptions": exemptions,
        },
        "legacy": {
            "provenance": {
                "generator": "okfreq",
                "command": "okfreq generate-report",
                "config_version": config.get("version"),
                "sources": ["config.yml", "tiers/"],
            },
            "schema_health": {"requirements": len(requirements), "errors": len(errors)},
            "structural_traceability": {"graph_errors": len(graph_result["errors"])},
            "marker_coverage": {
                "implemented": len(trace["implemented"]),
                "tested": len(counting_tests),
                "missing_ids": trace["missing_ids"],
                "duplicates": trace["duplicates"],
                "non_leaf": trace["non_leaf"],
                "warnings": trace["warnings"],
                "missing_implementation": sorted(missing_implementation),
                "missing_tests": sorted(missing_tests),
                "validation_tests": (
                    counting_acceptance if acceptance_mode else trace["validation_tests"]
                ),
                "exemptions": exemptions,
            },
            "lifecycle": lifecycle,
            "errors": errors,
        },
    }
    return detailed


def _acceptance_stakeholder_coverage(
    identifier: str,
    data: Mapping[str, Any],
    state: Mapping[str, Any],
    linked: list[tuple[str, Mapping[str, Any]]],
    tested: set[str],
) -> dict[str, Any]:
    """Build one StRS's ``stakeholder_test_coverage`` in mode linked-swrs-and-acceptance-paths."""

    def shaped(files: list[str]) -> dict[str, Any]:
        """Return a ``defined``/``missing`` evidence block."""
        return {"status": "defined" if files else "missing", "files": files, "count": len(files)}

    linked_report: list[dict[str, str]] = []
    for child, child_data in linked:
        exempt_reason = child_data.get("exemption_reason")
        if child in tested:
            status = "covered"
        elif (
            child_data.get("annotation_exemption") is True
            and isinstance(exempt_reason, str)
            and exempt_reason.strip()
        ):
            status = "exempt"
        else:
            status = "missing"
        linked_report.append({"id": child, "status": status})
    waiver = _acceptance_waiver(data)
    linked_ok = bool(linked_report) and all(
        item["status"] in ("covered", "exempt") for item in linked_report
    )
    covered = linked_ok and (bool(state["accepted"]) or waiver is not None)
    acceptance = shaped(state["accepts"])
    result: dict[str, Any] = {
        "status": "covered" if covered else "missing",
        "mode": ACCEPTANCE_PATHS_MODE,
        "linked_swrs": linked_report,
        "validation_tests": dict(acceptance),
        "paths": dict(state["paths"]),
        "tested": bool(state["tested"]),
        "accepted": bool(state["accepted"]),
        "tests": shaped(state["tests"]),
        "acceptance_tests": acceptance,
    }
    if waiver is not None:
        result["acceptance_exemption"] = {"reason": waiver}
    return result


def write_json_report(root: Path, destination: Path) -> None:
    """Write a generated requirements report as JSON.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        An error whose path starts with ``W`` is reported as an error, and an empty ``scopes:``
        key
        gives ``{}``, not ``null``.
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            Bundle root to report on.
        destination:
            Output JSON path, whose parent directory must exist.

    Raises:
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).
    """
    _atomic_write(destination, json.dumps(report(root), indent=2) + "\n")


def report_schema() -> dict[str, Any]:
    """Return the JSON Schema for generated requirements reports.

    .. versionchanged:: 0.20.0
       A scope may carry the optional ``title``, ``description`` and ``apart``. The schema also
       describes the requirement's ``frontmatter`` keys ``title``, ``description`` and the default
       lifecycle key ``req_lifecycle`` (none required), and ``scan.source_and_test_directories``.
       The format number stays 3, since nothing is removed or renamed.

    .. versionchanged:: 0.22.0
       Describes the optional ``conformance`` list.

    Returns:
        A JSON Schema mapping describing the detailed report format.
    """
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://okf-schema.dev/schemas/okfreq-requirements-report.schema.json",
        "title": "okfreq Requirements Report",
        "description": "Detailed linkage report generated by okfreq generate-report.",
        "type": "object",
        "required": [
            "report_format",
            "format_version",
            "generated_at",
            "generated_by",
            "scan",
            "execution_evidence",
            "coverage_definition",
            "totals",
            "stakeholder_test_coverage",
            "scopes",
            "requirements",
        ],
        "properties": {
            "report_format": {"const": "okfreq-requirements-report"},
            "format_version": {"type": "integer", "const": 3},
            "generated_at": {"type": "string", "format": "date-time"},
            "generated_by": {
                "type": "object",
                "required": ["tool", "version", "command"],
                "properties": {
                    "tool": {"type": "string"},
                    "version": {"type": "string"},
                    "command": {"type": "string"},
                },
                "additionalProperties": False,
            },
            "scan": {
                "type": "object",
                "description": "What the run scanned.",
                "properties": {
                    "source_and_test_directories": {
                        "type": "object",
                        "description": "The scopes as configured in config.yml, by scope name.",
                        "additionalProperties": {
                            "type": "object",
                            "properties": {
                                "title": {
                                    "type": "string",
                                    "description": "The scope's title, when config.yml gives one.",
                                },
                                "description": {
                                    "type": "string",
                                    "description": "The scope's description, as inline Markdown.",
                                },
                                "apart": {
                                    "type": "boolean",
                                    "description": "True when the scope is set apart.",
                                },
                            },
                        },
                    }
                },
            },
            "execution_evidence": {
                "type": "object",
                "required": ["status", "result_files", "description"],
                "properties": {
                    "status": {"const": "not_collected"},
                    "result_files": {"type": "array", "items": {"type": "string"}},
                    "description": {"type": "string"},
                },
            },
            "coverage_definition": {
                "type": "object",
                "properties": {
                    "stakeholder_test_coverage_mode": {"enum": list(STRS_TEST_COVERAGE_MODES)},
                    "stakeholder_tests": {"type": "string"},
                },
            },
            "totals": {
                "type": "object",
                "required": [
                    "requirements",
                    "coverage_target_requirements",
                    "implemented",
                    "tested",
                    "fully_traceable",
                    "source_coverage_percent",
                    "test_coverage_percent",
                    "combined_coverage_percent",
                ],
                "properties": {
                    "requirements": {"type": "integer", "minimum": 0},
                    "coverage_target_requirements": {"type": "integer", "minimum": 0},
                    "implemented": {"type": "integer", "minimum": 0},
                    "tested": {"type": "integer", "minimum": 0},
                    "fully_traceable": {"type": "integer", "minimum": 0},
                    "source_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                    "test_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                    "combined_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                },
            },
            "stakeholder_test_coverage": {
                "type": "object",
                "required": ["mode", "requirements", "covered", "coverage_percent"],
                "properties": {
                    "mode": {"enum": list(STRS_TEST_COVERAGE_MODES)},
                    "requirements": {"type": "integer", "minimum": 0},
                    "covered": {"type": "integer", "minimum": 0},
                    "coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                    "paths": {"$ref": "#/$defs/path_counts"},
                },
            },
            "scopes": {"type": "object", "additionalProperties": {"$ref": "#/$defs/scope"}},
            "conformance": {
                "type": "array",
                "description": (
                    "Each scope that follows a standard, with its known deviations; left out "
                    "when no scope follows one."
                ),
                "items": {"$ref": "#/$defs/conformance"},
            },
            "requirements": {"type": "array", "items": {"$ref": "#/$defs/requirement"}},
        },
        "additionalProperties": True,
        "$defs": {
            "scope": {
                "type": "object",
                "required": [
                    "requirements",
                    "implemented",
                    "tested",
                    "fully_traceable",
                    "source_coverage_percent",
                    "test_coverage_percent",
                    "combined_coverage_percent",
                ],
                "properties": {
                    "requirements": {"type": "integer", "minimum": 0},
                    "implemented": {"type": "integer", "minimum": 0},
                    "tested": {"type": "integer", "minimum": 0},
                    "fully_traceable": {"type": "integer", "minimum": 0},
                    "configured": {"type": "boolean"},
                    "title": {"type": "string", "minLength": 1},
                    "description": {"type": "string", "minLength": 1},
                    "apart": {"type": "boolean"},
                    "source_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                    "test_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                    "combined_coverage_percent": {"type": "number", "minimum": 0, "maximum": 100},
                },
            },
            "conformance": {
                "type": "object",
                "required": ["scope", "name", "known_deviations"],
                "properties": {
                    "scope": {"type": "string"},
                    "name": {"type": "string", "minLength": 1},
                    "version": {"type": "string", "minLength": 1},
                    "url": {"type": "string", "minLength": 1},
                    "known_deviations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["id", "title", "text"],
                            "properties": {
                                "id": {"type": "string"},
                                "title": {"type": "string"},
                                "text": {"type": "string", "minLength": 1},
                            },
                        },
                    },
                },
            },
            "requirement": {
                "type": "object",
                "required": [
                    "id",
                    "path",
                    "text",
                    "frontmatter",
                    "scope",
                    "tier",
                    "coverage_target",
                    "implementation",
                    "tests",
                    "execution",
                    "diagnostics",
                ],
                "properties": {
                    "id": {"type": "string"},
                    "path": {"type": "string"},
                    "text": {"type": "string"},
                    "frontmatter": {
                        "type": "object",
                        "description": "The frontmatter of the requirement file.",
                        "properties": {
                            "title": {"type": "string", "description": "The requirement's title."},
                            "description": {
                                "type": "string",
                                "description": "The requirement's description.",
                            },
                            "req_lifecycle": {
                                "type": "string",
                                "description": (
                                    "The lifecycle state, under the default key name; a project "
                                    "can rename the key with lifecycle.field in config.yml, and "
                                    "the key is not required."
                                ),
                            },
                        },
                    },
                    "scope": {"type": ["string", "null"]},
                    "tier": {"type": ["string", "null"]},
                    "derives_from": {"type": "array", "items": {"type": "string"}},
                    "superseded_by": {"type": ["string", "null"]},
                    "replaced_by": {"type": "array", "items": {"type": "string"}},
                    "supersedes": {"type": "array", "items": {"type": "string"}},
                    "relates_to": {"type": "array", "items": {"type": "string"}},
                    "coverage_target": {"type": "boolean"},
                    "implementation": {"$ref": "#/$defs/linkage"},
                    "tests": {"$ref": "#/$defs/linkage"},
                    "transitions": {
                        "type": "object",
                        "required": ["tested", "missing"],
                        "properties": {
                            "tested": {"type": "array", "items": {"type": "string"}},
                            "missing": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                    "stakeholder_test_coverage": {
                        "$ref": "#/$defs/stakeholder_requirement_coverage"
                    },
                    "execution": {
                        "type": "object",
                        "required": ["status", "results"],
                        "properties": {
                            "status": {"const": "not_collected"},
                            "results": {"type": "array"},
                        },
                    },
                    "diagnostics": {"type": "object"},
                },
            },
            "linkage": {
                "type": "object",
                "required": ["status", "files", "count"],
                "properties": {
                    "status": {"enum": ["covered", "missing", "not_applicable"]},
                    "files": {"type": "array", "items": {"type": "string"}},
                    "count": {"type": "integer", "minimum": 0},
                },
            },
            "path_counts": {
                "type": "object",
                "required": ["total", "tested", "accepted"],
                "properties": {
                    "total": {"type": "integer", "minimum": 0},
                    "tested": {"type": "integer", "minimum": 0},
                    "accepted": {"type": "integer", "minimum": 0},
                },
            },
            "evidence": {
                "type": "object",
                "required": ["status", "files", "count"],
                "properties": {
                    "status": {"enum": ["defined", "missing"]},
                    "files": {"type": "array", "items": {"type": "string"}},
                    "count": {"type": "integer", "minimum": 0},
                },
            },
            "stakeholder_requirement_coverage": {
                "type": "object",
                "required": ["status", "mode", "linked_swrs", "validation_tests"],
                "properties": {
                    "status": {"enum": ["covered", "missing"]},
                    "mode": {"enum": list(STRS_TEST_COVERAGE_MODES)},
                    "linked_swrs": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["id", "status"],
                            "properties": {
                                "id": {"type": "string"},
                                "status": {"enum": ["covered", "missing", "exempt"]},
                            },
                        },
                    },
                    "validation_tests": {"$ref": "#/$defs/evidence"},
                    "paths": {"$ref": "#/$defs/path_counts"},
                    "tested": {"type": "boolean"},
                    "accepted": {"type": "boolean"},
                    "tests": {"$ref": "#/$defs/evidence"},
                    "acceptance_tests": {"$ref": "#/$defs/evidence"},
                    "acceptance_exemption": {
                        "type": "object",
                        "required": ["reason"],
                        "properties": {"reason": {"type": "string", "minLength": 1}},
                    },
                },
            },
        },
    }


def write_report_schema(destination: Path) -> None:
    """Write the JSON Schema describing a generated requirements report.

    Args:
        destination:
            Output JSON path, whose parent directory must exist.
    """
    _atomic_write(destination, json.dumps(report_schema(), indent=2) + "\n")


def _markdown_cell(text: object) -> str:
    """Return ``text`` as a table cell that still holds: one line, with ``|`` escaped."""
    return " ".join(str(text).split()).replace("|", "\\|")


# @implements_req SwRS-OKFSCHEMA-OKFREQ-017
def _markdown_title(text: object) -> str:
    """Return a plain-text title with the characters Markdown or HTML would read escaped."""
    return _markdown_cell(re.sub(r"([\\`*_\[\]<>&#!~])", r"\\\1", str(text)))


def _markdown_url(url: str) -> str:
    """Return ``url`` as the target of a Markdown link that it cannot break out of."""
    if not set("()\\") & set(url):
        return url
    return f"<{url.replace(chr(92), '%5C')}>"


# @implements_req SwRS-OKFSCHEMA-OKFREQ-023
def _markdown_standards(config: dict[str, Any], conformance: list[dict[str, Any]]) -> list[str]:
    """Return the lines of the "Standards followed" section, or none without a standard."""
    if not conformance:
        return []
    described = scope_descriptions(config)
    lines = ["", "## Standards followed"]
    for entry in conformance:
        name = _markdown_title(entry["name"])
        if "url" in entry:
            name = f"[{name}]({_markdown_url(entry['url'])})"
        if "version" in entry:
            name = f"{name} {_markdown_title(entry['version'])}"
        deviations = entry["known_deviations"]
        title = described.get(entry["scope"], {}).get("title", entry["scope"])
        sentence = f"Follows {name}: {deviation_count(len(deviations))}"
        lines.extend(["", f"### {_markdown_title(title)}", "", sentence])
        if deviations:
            lines.append("")
            lines.extend(
                f"- {item['id']} {_markdown_title(item['title'])}: {item['text']}"
                for item in deviations
            )
    return lines


def write_markdown_report(root: Path, destination: Path) -> None:
    """Write the concise human summary corresponding to :func:`report`.

    .. versionchanged:: 0.20.0
        When ``config.yml`` describes a scope, "By scope" gains ``Title`` and
        ``Description`` columns and follows :func:`scope_order`.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read. "Standards followed" lists the scopes that follow a standard, after
        "By scope".

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    .. versionchanged:: 0.23.1
        A retired StRS has no row under "By stakeholder requirement".

    Args:
        root:
            Bundle root to report on.
        destination:
            Output Markdown path, whose parent directory must exist.

    Raises:
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).
    """

    def status_emoji(status: str) -> str:
        """Return the compact status marker used in the Markdown summary."""
        return {"covered": "✅", "missing": "❌"}.get(status, "⚪")

    data = report(root)
    config = load_config(root)
    described = bool(scope_descriptions(config))
    totals = data["totals"]
    stakeholder_totals = data["stakeholder_test_coverage"]
    acceptance_mode = stakeholder_totals["mode"] == ACCEPTANCE_PATHS_MODE

    def count_cell(done: int, total: int, complete: bool) -> str:
        """Return ``2/3`` with a check mark when complete, or the no-paths marker."""
        if total == 0:
            return f"{'✅' if complete else '❌'} no paths"
        return f"{done}/{total} ✅" if complete else f"{done}/{total}"

    lines = [
        "# Requirements report",
        "",
        f"Generated: {data['generated_at']}",
        "",
        "## Summary",
        "",
        f"- Requirements: {totals['requirements']} "
        f"({totals['coverage_target_requirements']} coverage targets)",
        f"- SwRS source coverage: {totals['source_coverage_percent']}% "
        f"({totals['implemented']}/{totals['coverage_target_requirements']})",
        f"- SwRS test-link coverage: {totals['test_coverage_percent']}% "
        f"({totals['tested']}/{totals['coverage_target_requirements']})",
        f"- StRS test coverage: {stakeholder_totals['coverage_percent']}% "
        f"({stakeholder_totals['covered']}/{stakeholder_totals['requirements']})",
        *(
            [
                f"- StRS paths: tested {stakeholder_totals['paths']['tested']}/"
                f"{stakeholder_totals['paths']['total']}, accepted "
                f"{stakeholder_totals['paths']['accepted']}/{stakeholder_totals['paths']['total']}"
            ]
            if acceptance_mode
            else []
        ),
        f"- Combined traceability: {totals['combined_coverage_percent']}% "
        f"({totals['fully_traceable']}/{totals['coverage_target_requirements']})",
        "",
        "## By scope",
        "",
        "| Scope |" + (" Title | Description |" if described else "") + " Requirements |"
        " Source | Tests | Combined |",
        "| --- |" + (" --- | --- |" if described else "") + " ---: | ---: | ---: | ---: |",
    ]
    scope_names = scope_order(config, data["scopes"]) if described else sorted(data["scopes"])
    for scope in scope_names:
        values = data["scopes"][scope]
        detail = (
            f" {_markdown_title(values.get('title', ''))} |"
            f" {_markdown_cell(values.get('description', ''))} |"
            if described
            else ""
        )
        lines.append(
            f"| {scope} |{detail} {values['requirements']} | "
            f"{values['source_coverage_percent']}% | "
            f"{values['test_coverage_percent']}% | {values['combined_coverage_percent']}% |"
        )
    requirements = sorted(
        data["requirements"],
        key=lambda requirement: (
            str(requirement["scope"]).casefold(),
            str(requirement["tier"]).casefold(),
            requirement["id"].casefold(),
        ),
    )
    stakeholder_requirements = [
        requirement
        for requirement in requirements
        if requirement["tier"] == "StRS" and not _is_retired(requirement["frontmatter"], config)
    ]
    lines.extend(_markdown_standards(config, data.get("conformance", [])))
    lines.extend(
        [
            "",
            "## By stakeholder requirement",
            "",
            "| Scope | Tier | ID | Name | Tests |"
            + (" Tested | Accepted |" if acceptance_mode else ""),
            "| --- | --- | --- | --- | --- |" + (" --- | --- |" if acceptance_mode else ""),
        ]
    )
    for requirement in stakeholder_requirements:
        name = str(requirement["frontmatter"].get("title", requirement["id"]))
        row = (
            f"| {requirement['scope']} | {requirement['tier']} | "
            f"{requirement['id']} | {name} | "
            f"{status_emoji(requirement['tests']['status'])} {requirement['tests']['status']} |"
        )
        if acceptance_mode:
            details = requirement["stakeholder_test_coverage"]
            paths = details["paths"]
            accepted_cell = (
                "exempt"
                if "acceptance_exemption" in details
                else count_cell(paths["accepted"], paths["total"], details["accepted"])
            )
            row += (
                f" {count_cell(paths['tested'], paths['total'], details['tested'])} |"
                f" {accepted_cell} |"
            )
        lines.append(row)
    mode = stakeholder_totals["mode"]
    coverage_description = STRS_TEST_COVERAGE_DESCRIPTIONS[mode]
    coverage_sentence = coverage_description[0].lower() + coverage_description[1:]
    coverage_note = f"*Note: current configuration is that {coverage_sentence}*"
    lines.extend(
        [
            "",
            coverage_note,
            "",
            "## By software requirement",
            "",
            "| Scope | Tier | ID | Name | Source | Tests |"
            + (" Missing transitions |" if acceptance_mode else ""),
            "| --- | --- | --- | --- | --- | --- |" + (" --- |" if acceptance_mode else ""),
        ]
    )
    for requirement in (item for item in requirements if item["coverage_target"]):
        name = str(requirement["frontmatter"].get("title", requirement["id"]))
        row = (
            f"| {requirement['scope']} | {requirement['tier']} | "
            f"{requirement['id']} | {name} | "
            f"{status_emoji(requirement['implementation']['status'])} "
            f"{requirement['implementation']['status']} | "
            f"{status_emoji(requirement['tests']['status'])} {requirement['tests']['status']} |"
        )
        if acceptance_mode:
            missing = requirement.get("transitions", {}).get("missing", [])
            row += f" {', '.join(missing) if missing else '—'} |"
        lines.append(row)
    _atomic_write(destination, "\n".join(lines) + "\n")
