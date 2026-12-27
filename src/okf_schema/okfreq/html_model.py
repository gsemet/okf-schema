"""Model of the HTML reports: parsers, active/retired split, states, figures and source links.

The two HTML reports (``--html-single`` and ``--html-site`` of ``okfreq generate-report``) read what
:func:`okf_schema.okfreq.core.report` and :func:`okf_schema.okfreq.core.marker_scan` return, once,
and build a :class:`Model` from it. Every figure is counted from the *active* records; a
requirement whose lifecycle is ``superseded``, ``deprecated`` or ``archived`` is retired and only
shown in the site, with History on.

Terms used here: a *use case* is a requirement of tier ``StRS``, a *behaviour* one of tier ``SwRS``,
and *another tier* any other tier of ``requirements/config.yml``. A *state* is ``yes``, ``no``,
``exempt`` or ``n/a`` (``report`` computes none).

Key APIs: :func:`build_model`, :func:`parse_scenarios`, :func:`parse_main_paths`,
:func:`parse_use_case_diagram`, :func:`folder_name_problem` and :class:`SourceLinks`.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .core import (
    RETIRED_LIFECYCLES,
    RequirementError,
    _id_pattern,
    _leaf_levels,
    config_tiers,
    lifecycle_field,
    load_config,
    marker_scan,
    natural_key,
    project_path,
    report,
    scope_descriptions,
    scope_order,
)
from .wording import SCENARIO_HEADING

USE_CASE_TIER = "StRS"
BEHAVIOUR_TIER = "SwRS"
ACCEPTANCE_MODE = "linked-swrs-and-acceptance-paths"
VALIDATION_MODE = "linked-swrs-and-validation-test"

# The Studio's sixteen area colours, the only colour that means something besides the paths.
AREA_COLOURS = (
    "#c2410c", "#be185d", "#7c3aed", "#4338ca", "#1d4ed8", "#0369a1", "#0f766e", "#047857",
    "#4d7c0f", "#a16207", "#b45309", "#b91c1c", "#9333ea", "#0e7490", "#475569", "#9d174d",
)  # fmt: skip

# The one colour of every scope that config.yml shows apart; it is not among the area colours.
APART_COLOUR = "#737373"

SITE_FILES = frozenset(
    {
        "index.html",
        "viewer.css",
        "site.css",
        "viewer.js",
        "search-index.js",
        "mermaid.min.js",
        "manifest.json",
    }
)
_DEVICE_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{n}" for n in range(1, 10)),
        *(f"lpt{n}" for n in range(1, 10)),
    }
)


# ------------------------------------------------------------------------------------- text helpers
def decode_entities(text: str) -> str:
    """Decode the four entities GitHub shows as characters, in one pass."""
    table = {"lt": "<", "gt": ">", "amp": "&", "quot": '"'}
    return re.sub(r"&(lt|gt|amp|quot);", lambda match: table[match.group(1)], text)


def body_of(raw: str) -> str:
    """Return a requirement file's text cut at the generated links block."""
    return raw.split("<!-- okf:links:start -->")[0]


def folder_name_problem(name: str) -> str | None:
    """Return why ``name`` is not a plain folder name, or ``None`` when it is one.

    Args:
        name:
            A scope or a requirement ID that becomes a folder of the site.

    Returns:
        A short reason, or ``None``.

    Examples:
        >>> folder_name_problem("SwRS-X-001")
        >>> folder_name_problem("../x")
        'it holds "/" or "\\\\"'
    """
    if not name:
        return "it is empty"
    if "/" in name or "\\" in name:
        return 'it holds "/" or "\\\\"'
    if name in {".", ".."} or ".." in name:
        return 'it holds ".."'
    if name.startswith("."):
        return 'it starts with "."'
    if name.endswith((".", " ")):
        return "it ends with a dot or a space"
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        return "it holds a control character"
    if any(char in '<>:"|?*' for char in name):
        return "it holds a character that Windows refuses in a name"
    if name.split(".")[0].lower() in _DEVICE_NAMES:
        return "it is a reserved Windows device name"
    if name.lower() in SITE_FILES:
        return "it is the name of a file of the site"
    return None


# ---------------------------------------------------------------------------------------- scenarios
@dataclass
class Scenario:
    """One ``### Scenario S<n> (kind): name`` section of a requirement file."""

    id: str
    kind: str
    name: str
    steps: list[str] = field(default_factory=list)
    # Blocks in source order: ("steps", [lines]), ("table", header, rows) or ("note", text).
    blocks: list[tuple[Any, ...]] = field(default_factory=list)


def _table_cells(line: str) -> list[str]:
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|") and not inner.endswith("\\|"):
        inner = inner[:-1]
    return [
        decode_entities(cell.strip().replace("\\|", "|")) for cell in re.split(r"(?<!\\)\|", inner)
    ]


_SCENARIO_HEADING = re.compile(rf"^###\s+{SCENARIO_HEADING}")
_STEP = re.compile(r"^\s*-\s+((?:GIVEN|WHEN|THEN|AND)\b.*?)\s*$")


def parse_scenarios(raw: str) -> list[Scenario]:
    """Read the ``### Scenario`` sections: steps, tables and notes in source order.

    The steps are GIVEN, WHEN, THEN and AND.

    Args:
        raw:
            The text of a requirement file.

    Returns:
        The scenarios, with the four basic entities decoded.

    Examples:
        >>> parse_scenarios("### Scenario S1 (nominal): ok\\n- GIVEN a\\n- THEN b\\n")[0].steps
        ['GIVEN a', 'THEN b']
    """
    scenarios: list[Scenario] = []
    current: Scenario | None = None
    last: str | None = None  # what an indented line continues: "step", "note" or nothing
    prose = False
    table = False
    for line in body_of(raw).split("\n"):
        heading = _SCENARIO_HEADING.match(line)
        if heading:
            current = Scenario(
                heading.group(1) or "",
                (heading.group(2) or "").strip() or "nominal",
                heading.group(3),
            )
            scenarios.append(current)
            last, prose, table = None, False, False
            continue
        if re.match(r"^#{1,3}\s", line):
            current = None
            continue
        if current is None:
            continue
        blocks = current.blocks
        tail = blocks[-1] if blocks else None
        if re.match(r"^\s*\|", line):
            cells = _table_cells(line)
            if table and tail is not None and tail[0] == "table":
                if not (not tail[2] and all(re.fullmatch(r":?-+:?", cell) for cell in cells)):
                    tail[2].append(cells)
            else:
                table = True
                blocks.append(("table", cells, []))
            last, prose = None, False
            continue
        table = False
        step = _STEP.match(line)
        if step:
            text = decode_entities(step.group(1))
            current.steps.append(text)
            if tail is not None and tail[0] == "steps":
                tail[1].append(text)
            else:
                blocks.append(("steps", [text]))
            last, prose = "step", False
            continue
        if re.match(r"^\s{2,}\S", line) and last:
            more = decode_entities(line.strip())
            if last == "step" and tail is not None and tail[0] == "steps":
                tail[1][-1] += f" {more}"
                current.steps[-1] += f" {more}"
            elif last == "note" and tail is not None and tail[0] == "note":
                blocks[-1] = ("note", f"{tail[1]} {more}")
            continue
        if not line.strip():
            prose = False
            continue
        bullet = re.match(r"^\s*[-*]\s+(.*?)\s*$", line)
        if bullet:
            blocks.append(("note", decode_entities(bullet.group(1))))
            last, prose = "note", False
        elif prose and tail is not None and tail[0] == "note":
            blocks[-1] = ("note", f"{tail[1]} {decode_entities(line.strip())}")
        else:
            blocks.append(("note", decode_entities(line.strip())))
            last, prose = "note", True
    return scenarios


def parse_known_issues(raw: str) -> list[str]:
    """Return the ``- Known issue:`` lines of a requirement file, without their dash."""
    return [
        re.sub(r"^\s*-\s+", "", line).strip()
        for line in re.findall(r"(?m)^\s*-\s+Known issue:.*$", raw)
    ]


# --------------------------------------------------------------------------------------- main paths
@dataclass
class Transition:
    """A behaviour cited by a step: the way to the next state, or another outcome at the state."""

    id: str
    label: str
    kind: str | None = None


@dataclass
class PathStep:
    """A state of a main path, the behaviour that leads out of it, and its other outcomes."""

    state: str
    via: Transition | None = None
    options: list[Transition] = field(default_factory=list)


@dataclass
class MainPath:
    """One ``#### Path S<n>: title`` of the ``### Main paths`` section."""

    id: str
    title: str
    steps: list[PathStep] = field(default_factory=list)


_MAIN_HEADING = re.compile(r"^###\s+Main paths\s*$", re.M)
_PATH_HEADING = re.compile(r"^####\s+Path(?:\s+(S\d+))?\s*\d*\s*:?\s*(.*?)\s*$")
_STATE = re.compile(r"^\d+\.\s+(.*?)\s*$")


def parse_main_paths(
    text: str, id_pattern: str = r"[A-Za-z][A-Za-z0-9_-]*", known_ids: frozenset[str] = frozenset()
) -> list[MainPath]:
    """Read the ``### Main paths`` section of a use case.

    A numbered line is a state; an indented bullet ``- <ID>: label`` is the behaviour that leaves
    it, and ``- Option <ID> (kind): label`` another outcome. A state or a label written over
    several lines is read to its end, and a blank line ends it. A bullet counts as a citation only
    when its ID holds a hyphen or is a known requirement ID, so ``- Note: x`` is not one.

    Args:
        text:
            The text of the whole requirement file.
        id_pattern:
            The project's ``markers.id_pattern``, without ``^`` and ``$``.
        known_ids:
            The IDs of the requirements of the bundle.

    Returns:
        The paths that hold at least one state; empty when the section is absent.

    Examples:
        >>> text = "### Main paths\\n#### Path S1: go\\n1. start\\n  - SwRS-A-1: do it\\n2. end\\n"
        >>> parse_main_paths(text)[0].steps[0].via.id
        'SwRS-A-1'
    """
    start = _MAIN_HEADING.search(text)
    if not start:
        return []
    bullet = re.compile(
        rf"^\s+-\s+(Option\s+)?({id_pattern})(?:\s*\((nominal|boundary|refusal)\))?\s*:\s*(.*?)\s*$"
    )
    paths: list[MainPath] = []
    cont: PathStep | Transition | None = None
    for line in text[start.end() :].split("\n"):
        if re.match(r"^(?:#{1,3}\s|<!--)", line):
            break
        heading = _PATH_HEADING.match(line)
        if heading:
            paths.append(MainPath(heading.group(1) or "", heading.group(2)))
            cont = None
            continue
        if not paths:
            continue
        current = paths[-1]
        state = _STATE.match(line)
        if state:
            step = PathStep(state.group(1))
            current.steps.append(step)
            cont = step
            continue
        cited = bullet.match(line)
        last = current.steps[-1] if current.steps else None
        if cited and last is not None and (cited.group(2) in known_ids or "-" in cited.group(2)):
            transition = Transition(cited.group(2), cited.group(4), cited.group(3))
            if cited.group(1):
                last.options.append(transition)
                cont = transition
            elif last.via is None:
                last.via = transition
                cont = transition
            else:
                cont = None
            continue
        if not line.strip() or re.match(r"^\s*(?:[-*]\s|\d+\.\s)", line):
            cont = None
            continue
        if isinstance(cont, PathStep):
            cont.state = f"{cont.state} {line.strip()}"
        elif isinstance(cont, Transition):
            cont.label = f"{cont.label} {line.strip()}".strip()
    return [path for path in paths if path.steps]


def cited_ids(paths: list[MainPath]) -> list[str]:
    """Return every ID the paths cite, in order of appearance, once."""
    seen: dict[str, None] = {}
    for path in paths:
        for step in path.steps:
            if step.via:
                seen.setdefault(step.via.id)
            for option in step.options:
                seen.setdefault(option.id)
    return list(seen)


_DIAGRAM_SECTION = re.compile(r"^###\s+Use case diagram\s*$", re.M)
_DIAGRAM_FENCE = re.compile(r"^```mermaid[^\n]*\n([\s\S]*?)\n```[^\S\n]*$", re.M)


def parse_use_case_diagram(text: str) -> str | None:
    """Return the first Mermaid fence of the ``### Use case diagram`` section, or ``None``.

    The section ends at the next heading of level 1 to 3 or at an HTML comment; the text before the
    generated links block is read.

    Examples:
        >>> text = "### Use case diagram\\n```mermaid\\nflowchart LR\\n  a --> b\\n```\\n"
        >>> parse_use_case_diagram(text)
        'flowchart LR\\n  a --> b'
    """
    body = body_of(text)
    start = _DIAGRAM_SECTION.search(body)
    if not start:
        return None
    lines: list[str] = []
    fenced = False
    for line in body[start.end() :].split("\n"):
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"^(?:#{1,3}\s|<!--)", line):
            break
        lines.append(line)
    found = _DIAGRAM_FENCE.search("\n".join(lines))
    source = found.group(1).strip() if found else ""
    return source or None


# ------------------------------------------------------------------------------------- source links
_HTTPS_REMOTE = re.compile(
    r"^https?://(?:[^@/\s]+@)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$", re.I
)
_SSH_REMOTE = re.compile(
    r"^(?:ssh://)?(?:[^@/\s]+@)?github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$",
    re.I,
)


def _git(project: Path, *args: str) -> str | None:
    """Run ``git -C project args`` and return its trimmed output, or ``None`` on any failure."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed git arguments, no shell
            ["git", "-C", str(project), *args],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def github_repository(remote: str) -> tuple[str, str] | None:
    """Return ``(owner, repository)`` of a github.com remote address, or ``None``.

    Only these two names are taken, so a token held in the address never reaches a page.

    Examples:
        >>> github_repository("git@github.com:me/proj.git")
        ('me', 'proj')
        >>> github_repository("https://user:secret@example.org/me/proj")
    """
    for pattern in (_HTTPS_REMOTE, _SSH_REMOTE):
        found = pattern.match(remote.strip())
        if found:
            return found.group(1), found.group(2)
    return None


@dataclass
class SourceLinks:
    """Where the files of the project can be read: a GitHub blob link, or plain text (Q10)."""

    base: str | None = None
    commit: str | None = None
    prefix: str = ""

    @classmethod
    def resolve(cls, project: Path) -> SourceLinks:
        """Read ``origin``, the current commit and the folder's place in the repository."""
        remote = _git(project, "remote", "get-url", "origin")
        repository = github_repository(remote) if remote else None
        commit = _git(project, "rev-parse", "HEAD") if repository else None
        if repository is None or not commit:
            return cls()
        prefix = _git(project, "rev-parse", "--show-prefix")
        return cls(f"https://github.com/{repository[0]}/{repository[1]}", commit, prefix or "")

    def blob(self, file: str) -> str | None:
        """Return the link of a project file at the current commit, or ``None`` for plain text."""
        if self.base is None or self.commit is None:
            return None
        return f"{self.base}/blob/{self.commit}/{quote(self.prefix + file)}"

    def commit_link(self) -> tuple[str, str] | None:
        """Return ``(short commit, link)`` for the footer, or ``None``."""
        if self.base is None or self.commit is None:
            return None
        return self.commit[:8], f"{self.base}/tree/{self.commit}"


# ---------------------------------------------------------------------------------------- the model
@dataclass
class Declared:
    """A path or scenario declared in ``scenarios:``, with the files that name it."""

    id: str
    title: str
    tested_in: list[str]
    accepted_in: list[str]


@dataclass
class Req:
    """One requirement, active or retired."""

    id: str
    tier: str
    scope: str
    file: str
    title: str
    description: str
    user_need: str
    lifecycle: str
    active: bool
    derives_from: list[str]
    replaced_by: list[str]
    supersedes: list[str]
    coverage_target: bool
    exempt: bool
    exemption_reason: str
    implemented_in: list[str]
    tested_in: list[str]
    scenarios: list[Scenario]
    known_issues: list[str]
    declared: list[Declared]
    implemented: str  # yes, no, exempt or n/a
    tested: str  # yes, no, exempt or n/a
    acceptance_waiver: str | None
    diagram: str | None
    depends_on: list[str]


@dataclass
class Area:
    """A scope: a page, a colour, and counts of its active requirements.

    .. versionchanged:: 0.22.0
        ``standard`` holds the entry of ``conformance`` of :func:`~.core.report` for a
        scope that follows a standard, and ``None`` for the others.
    """

    id: str
    colour: str
    title: str = ""
    description: str = ""
    apart: bool = False
    use_cases: int = 0
    behaviours: int = 0
    targets: int = 0
    traceable: int = 0
    standard: dict[str, Any] | None = None


@dataclass
class ScopeStats:
    """The per-area line of the figures table."""

    scope: str
    strs: int = 0
    swrs: int = 0
    targets: int = 0
    implemented: int = 0
    tested: int = 0
    paths_total: int = 0
    paths_tested: int = 0
    paths_accepted: int = 0
    fully_traceable: int = 0
    exemptions: int = 0
    scenarios_total: int = 0
    scenarios_tested: int = 0
    strs_covered: int = 0
    known_issues: int = 0
    lifecycles: dict[str, int] = field(default_factory=dict)
    # lifecycle -> tier -> count, of the retired requirements of the scope
    retired: dict[str, dict[str, int]] = field(default_factory=dict)


@dataclass
class Stats:
    """The figures, counted from the active records."""

    active_strs: int = 0
    active_swrs: int = 0
    lifecycles: dict[str, int] = field(default_factory=dict)
    retired: dict[str, dict[str, int]] = field(default_factory=dict)
    retired_total: int = 0
    targets: int = 0
    implemented: int = 0
    tested: int = 0
    fully_traceable: int = 0
    exemptions: int = 0
    paths_total: int = 0
    paths_tested: int = 0
    paths_accepted: int = 0
    strs_covered: int = 0
    scenarios_total: int = 0
    scenarios_tested: int = 0
    code_files: int = 0
    test_files: int = 0
    derive_count: int = 0
    strs_with_tests: int = 0
    known_issues: int = 0
    scopes: list[ScopeStats] = field(default_factory=list)
    # every scope, in the order of the areas, with the retired-only ones; ``scopes`` is the part of
    # it that holds an active requirement, which the home page's table lists
    every_scope: dict[str, ScopeStats] = field(default_factory=dict)
    # tier name -> (active, targets, implemented, tested) for the tiers besides StRS and SwRS
    other_tiers: dict[str, tuple[int, int, int, int]] = field(default_factory=dict)


@dataclass
class Model:
    """Everything the pages show.

    .. versionchanged:: 0.21.0
        ``example_warning`` holds the line to print when ``report_example`` cannot be shown.
    """

    title: str
    generated_at: str
    mode: str
    keywords: dict[str, str]
    areas: list[Area]
    stats: Stats
    by_id: dict[str, Req]
    active: list[Req]
    retired: list[Req]
    paths: dict[str, list[MainPath]]
    links: SourceLinks
    tiers: list[str]
    project: Path
    example: Req | None = None
    example_warning: str = ""
    version: str = "unknown"
    folder_links: bool = False
    drawn: dict[str, str] = field(default_factory=dict)

    def area(self, scope: str) -> Area:
        """Return the area of a scope."""
        return next(area for area in self.areas if area.id == scope)

    def behaviours_of(self, use_case: str) -> list[Req]:
        """Return the active behaviours (SwRS) that derive from a use case."""
        return [r for r in self.active if r.tier == BEHAVIOUR_TIER and use_case in r.derives_from]

    def retired_behaviours_of(self, use_case: str) -> list[Req]:
        """Return the retired behaviours that derive from a use case."""
        return [r for r in self.retired if r.tier == BEHAVIOUR_TIER and use_case in r.derives_from]

    def replacements_of(self, req: Req) -> list[Req]:
        """Return the requirements that replace a retired one, in ID order."""
        ids = set(req.replaced_by)
        ids.update(other.id for other in self.by_id.values() if req.id in other.supersedes)
        return [self.by_id[i] for i in sorted(ids, key=natural_key) if i in self.by_id]


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _list(value: Any) -> list[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def use_case_tested(coverage: dict[str, Any], retired: set[str]) -> bool:
    """Decide a use case's tested state again, without its retired behaviours (Q20).

    Args:
        coverage:
            The ``stakeholder_test_coverage`` of the use case's record.
        retired:
            The IDs of the retired requirements.

    Returns:
        ``True`` when the project's coverage mode holds for the behaviours that are left.
    """
    linked = [item for item in coverage.get("linked_swrs", []) if item.get("id") not in retired]
    if not linked:
        return False
    mode = coverage.get("mode")
    if mode == ACCEPTANCE_MODE:
        return all(item.get("status") in ("covered", "exempt") for item in linked) and bool(
            coverage.get("accepted") or coverage.get("acceptance_exemption")
        )
    if not all(item.get("status") == "covered" for item in linked):
        return False
    return (
        mode != VALIDATION_MODE or coverage.get("validation_tests", {}).get("status") == "defined"
    )


def _declared(
    identifier: str, value: Any, markers: dict[str, dict[str, set[str]]]
) -> list[Declared]:
    declared: list[Declared] = []
    for item in value if isinstance(value, list) else []:
        if not isinstance(item, dict) or not _text(item.get("id")):
            continue
        seen = markers.get(f"{identifier}#{item['id']}", {})
        declared.append(
            Declared(
                str(item["id"]),
                _text(item.get("title")),
                sorted(seen.get("tests", ())),
                sorted(seen.get("accepts", ())),
            )
        )
    return declared


def _yes(flag: bool) -> str:
    return "yes" if flag else "no"


def _check_names(records: list[dict[str, Any]], retired_ids: set[str]) -> None:
    """Refuse a scope or an ID that is not a plain folder name, before anything is written."""
    seen: dict[str, str] = {}
    for record in records:
        identifier = _text(record.get("id"))
        scope = _text(record.get("scope")) or "unknown"
        names = [("scope", scope)]
        if identifier not in retired_ids:
            names.append(("ID", identifier))
        for what, name in names:
            problem = folder_name_problem(name)
            if problem:
                raise RequirementError(
                    f"requirement {identifier or '(no ID)'} cannot become a folder of the HTML "
                    f"site: "
                    f"its {what} {name!r} is not a plain folder name ({problem})"
                )
        key = f"{scope}/{identifier}".casefold()
        if identifier not in retired_ids and key in seen:
            raise RequirementError(
                f"requirements {seen[key]} and {identifier} would share one folder of the HTML "
                f"site in scope {scope}"
            )
        seen[key] = identifier


def _example_problem(req: Req) -> str | None:
    """Return why ``req`` cannot be the example of the home page, or ``None`` when it can.

    The automatic choice and the requirement named by ``report_example`` pass the same test.
    When several reasons hold, the first one below is returned.
    """
    behaviour = req.tier == BEHAVIOUR_TIER
    if not req.active:
        return "it is retired"
    # A use case declares main paths, not scenarios: what it lacks is a code marker.
    if behaviour and not req.scenarios:
        return "it has no scenario"
    if req.exempt:
        return "it is exempt from markers"
    # Code markers are read for behaviours only, so no other tier is implemented.
    if not behaviour or req.implemented != "yes":
        return "it has no code marker"
    if req.tested != "yes":
        return "it has no test marker"
    return None


def _written(value: object) -> str:
    """Return how the warning writes a value that is not a requirement ID, on one line."""
    try:
        written = json.dumps("" if value is None else value, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        # No JSON form: a map with date keys, or a number too long to write.
        if isinstance(value, dict):
            written = "{...}"
        else:
            written = "[...]" if isinstance(value, list) else "..."
    # JSON leaves the Unicode line separators as they are, and the warning is one line.
    return " ".join(written.splitlines())


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016#S15
# @implements_req SwRS-OKFSCHEMA-OKFREQ-016#S16
def _choose_example(model: Model, config: dict[str, Any]) -> tuple[Req | None, str]:
    """Return the requirement of the home page's example and the warning to print, if any.

    ``report_example`` of ``config.yml`` names it. Without the entry, or when the requirement it
    names cannot be shown, the first active requirement that can be shown is taken.

    Args:
        model:
            The model, with its requirements.
        config:
            The configuration of the bundle.

    Returns:
        The requirement, or ``None`` for no example, and the warning, empty when there is none.
    """
    automatic = next((r for r in model.active if _example_problem(r) is None), None)
    if "report_example" not in config:
        return automatic, ""
    value = config["report_example"]
    # A YAML block scalar keeps its final newline, which is not part of the ID.
    text = value.strip() if isinstance(value, str) else ""
    if text and text.isprintable():
        named = model.by_id.get(text)
        shown = text
        problem = "no requirement has this ID" if named is None else _example_problem(named)
    else:
        named = None
        shown = _written(value)
        problem = "the value is not a requirement ID"
    if problem is None:
        return named, ""
    instead = f"{automatic.id} instead" if automatic else "no example"
    return automatic, (
        f"okfreq: report_example {shown} cannot be shown: {problem}. The report shows {instead}."
    )


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
def build_model(root: Path) -> Model:
    """Build the model of the two HTML reports from ``report(root)`` and ``marker_scan(root)``.

    .. versionadded:: 0.20.0
    .. versionchanged:: 0.21.0
        ``report_example`` of ``config.yml`` names the requirement of the home page's example.
    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            Bundle root.

    Returns:
        The model; every figure counts active requirements only.

    Raises:
        RequirementError:
            If the bundle cannot be read, or a scope or an ID is not a plain folder name.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).
    """
    data = report(root)
    scan = marker_scan(root)
    config = load_config(root)
    field_name = lifecycle_field(config)
    project = project_path(root)
    id_pattern = _id_pattern(config).pattern.removeprefix("^").removesuffix("$")
    leaf = _leaf_levels(config)
    records: list[dict[str, Any]] = sorted(
        data["requirements"], key=lambda r: natural_key(_text(r["id"]))
    )
    markers: dict[str, dict[str, set[str]]] = {}
    for item in scan["scenario_markers"]:
        if item.get("fragment"):
            kind = "accepts" if item["marker"] == "accepts" else "tests"
            markers.setdefault(f"{item['id']}#{item['fragment']}", {}).setdefault(kind, set()).add(
                item["file"]
            )
    retired_ids = {
        r["id"] for r in records if _text(r["frontmatter"].get(field_name)) in RETIRED_LIFECYCLES
    }
    _check_names(records, retired_ids)
    known = frozenset(r["id"] for r in records)
    reqs: dict[str, Req] = {}
    paths: dict[str, list[MainPath]] = {}
    for record in records:
        fm = record["frontmatter"]
        identifier = record["id"]
        tier = _text(record.get("tier")) or _text(fm.get("type"))
        lifecycle = _text(fm.get(field_name)) or "unknown"
        active = identifier not in retired_ids
        is_leaf = tier in leaf
        target = bool(record["coverage_target"])
        exempt = fm.get("annotation_exemption") is True
        coverage = record.get("stakeholder_test_coverage")
        if coverage is not None:
            implemented, tested = "n/a", _yes(use_case_tested(coverage, retired_ids))
        elif not is_leaf:
            implemented = tested = "n/a"
        elif exempt:
            implemented = tested = "exempt"
        else:
            implemented = _yes(record["implementation"]["status"] == "covered")
            tested = _yes(record["tests"]["status"] == "covered")
        text = _text(record["text"])
        waiver = coverage.get("acceptance_exemption") if coverage else None
        reqs[identifier] = Req(
            id=identifier,
            tier=tier,
            scope=_text(record.get("scope")) or "unknown",
            file=_text(record["path"]),
            title=_text(fm.get("title")),
            description=_text(fm.get("description")),
            user_need=_text(fm.get("user_need")),
            lifecycle=lifecycle,
            active=active,
            derives_from=_list(record.get("derives_from")),
            replaced_by=sorted(
                {*_list([record.get("superseded_by")]), *_list(record.get("replaced_by"))},
                key=natural_key,
            ),
            supersedes=_list(record.get("supersedes")),
            coverage_target=target,
            exempt=exempt,
            exemption_reason=_text(fm.get("exemption_reason")),
            implemented_in=[]
            if coverage is not None
            else sorted(record["implementation"]["files"]),
            tested_in=[] if coverage is not None else sorted(record["tests"]["files"]),
            scenarios=parse_scenarios(text),
            known_issues=parse_known_issues(text),
            declared=_declared(identifier, fm.get("scenarios"), markers),
            implemented=implemented,
            tested=tested,
            acceptance_waiver=_text(waiver.get("reason")) if isinstance(waiver, dict) else None,
            diagram=parse_use_case_diagram(text) if active and tier == USE_CASE_TIER else None,
            depends_on=_list(fm.get("depends_on")),
        )
        if active and tier == USE_CASE_TIER:
            parsed = parse_main_paths(text, id_pattern, known)
            if parsed:
                paths[identifier] = parsed
    active_list = [r for r in reqs.values() if r.active]
    retired_list = [r for r in reqs.values() if not r.active]
    scopes = scope_order(config, {r.scope for r in reqs.values()})
    described = scope_descriptions(config)
    areas = []
    position = 0
    for scope in scopes:
        info = described.get(scope, {})
        apart = bool(info.get("apart"))
        colour = APART_COLOUR if apart else AREA_COLOURS[position % len(AREA_COLOURS)]
        position += 0 if apart else 1
        areas.append(
            Area(
                scope,
                colour,
                title=info.get("title", scope),
                description=info.get("description", ""),
                apart=apart,
            )
        )
    by_area = {a.id: a for a in areas}
    for entry in data.get("conformance", []):
        if entry["scope"] in by_area:
            by_area[entry["scope"]].standard = entry
    stats = _figures(active_list, retired_list, by_area, records, scan, config)
    named = {p for p in (_text(r["frontmatter"].get("project")) for r in records) if p}
    title = named.pop() if len(named) == 1 else project.resolve().name
    tiers = list(config_tiers(config))
    tiers += sorted({r.tier for r in reqs.values()} - set(tiers))
    model = Model(
        title=title,
        generated_at=_text(data.get("generated_at")),
        mode=str(config.get("strs_test_coverage_mode", "linked-swrs")),
        keywords={
            "implements": str(config["markers"]["implements"]),
            "tests": str(config["markers"]["tests"]),
            "accepts": str(config["markers"]["accepts"]),
        },
        areas=areas,
        stats=stats,
        by_id=reqs,
        active=active_list,
        retired=retired_list,
        paths=paths,
        links=SourceLinks.resolve(project),
        tiers=tiers,
        project=project,
        version=_text(
            data.get("generated_by", {}).get("version")
            if isinstance(data.get("generated_by"), dict)
            else ""
        )
        or "unknown",
    )
    model.example, model.example_warning = _choose_example(model, config)
    return model


def _figures(
    active: list[Req],
    retired: list[Req],
    by_area: dict[str, Area],
    records: list[dict[str, Any]],
    scan: dict[str, Any],
    config: dict[str, Any],
) -> Stats:
    """Count every figure of the reports from the active requirements."""
    stats = Stats()
    scope_stats: dict[str, ScopeStats] = {}
    every: dict[str, ScopeStats] = {name: ScopeStats(name) for name in by_area}
    for req in retired:
        row = stats.retired.setdefault(req.lifecycle, {})
        row[req.tier] = row.get(req.tier, 0) + 1
        stats.retired_total += 1
        scoped = every.setdefault(req.scope, ScopeStats(req.scope)).retired.setdefault(
            req.lifecycle, {}
        )
        scoped[req.tier] = scoped.get(req.tier, 0) + 1
    code: set[str] = set()
    tests: set[str] = set()
    strs_ids = {r.id for r in active if r.tier == USE_CASE_TIER}
    swrs_ids = {r.id for r in active if r.tier == BEHAVIOUR_TIER}
    for identifier, files in scan["implemented"].items():
        if identifier in swrs_ids:
            code.update(files)
    for kind in ("tested", "validation_tests", "accepted"):
        for identifier, files in scan[kind].items():
            if identifier in strs_ids or identifier in swrs_ids:
                tests.update(files)
    stats.code_files, stats.test_files = len(code), len(tests)
    tested_ids = {
        i
        for kind in ("tested", "validation_tests", "accepted")
        for i in scan[kind]
        if i in strs_ids
    }
    stats.strs_with_tests = len(tested_ids)
    other: dict[str, list[int]] = {}
    for req in active:
        stats.lifecycles[req.lifecycle] = stats.lifecycles.get(req.lifecycle, 0) + 1
        sc = scope_stats.setdefault(req.scope, every.setdefault(req.scope, ScopeStats(req.scope)))
        sc.lifecycles[req.lifecycle] = sc.lifecycles.get(req.lifecycle, 0) + 1
        stats.known_issues += len(req.known_issues)
        sc.known_issues += len(req.known_issues)
        area = by_area[req.scope]
        if req.tier == USE_CASE_TIER:
            stats.active_strs += 1
            sc.strs += 1
            area.use_cases += 1
            if req.tested == "yes":
                stats.strs_covered += 1
                sc.strs_covered += 1
            for path in req.declared:
                stats.paths_total += 1
                sc.paths_total += 1
                if path.tested_in:
                    stats.paths_tested += 1
                    sc.paths_tested += 1
                if path.accepted_in:
                    stats.paths_accepted += 1
                    sc.paths_accepted += 1
            continue
        if req.tier != BEHAVIOUR_TIER:
            tally = other.setdefault(req.tier, [0, 0, 0, 0])
            tally[0] += 1
            if req.coverage_target:
                tally[1] += 1
                tally[2] += req.implemented == "yes"
                tally[3] += req.tested == "yes"
            continue
        stats.active_swrs += 1
        sc.swrs += 1
        area.behaviours += 1
        stats.exemptions += req.implemented == "exempt"
        sc.exemptions += req.implemented == "exempt"
        for scenario in req.declared:
            stats.scenarios_total += 1
            sc.scenarios_total += 1
            stats.scenarios_tested += bool(scenario.tested_in)
            sc.scenarios_tested += bool(scenario.tested_in)
        if req.coverage_target:
            stats.targets += 1
            sc.targets += 1
            area.targets += 1
            if req.implemented == "yes":
                stats.implemented += 1
                sc.implemented += 1
            if req.tested == "yes":
                stats.tested += 1
                sc.tested += 1
            if req.implemented == "yes" and req.tested == "yes":
                stats.fully_traceable += 1
                sc.fully_traceable += 1
                area.traceable += 1
    stats.other_tiers = {name: (t[0], t[1], t[2], t[3]) for name, t in other.items()}
    derived = [
        r for r in active if r.tier == BEHAVIOUR_TIER and any(p in strs_ids for p in r.derives_from)
    ]
    stats.derive_count = len(derived)
    order = {name: index for index, name in enumerate(by_area)}
    stats.scopes = sorted(scope_stats.values(), key=lambda s: order.get(s.scope, 999))
    stats.every_scope = dict(sorted(every.items(), key=lambda item: order.get(item[0], 999)))
    return stats
