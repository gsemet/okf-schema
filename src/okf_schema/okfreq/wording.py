"""Optional wording checks of okfreq requirements, one level per rule.

The settings live under the ``wording`` key of ``config.yml``. Each rule is ``off``,
``warning`` (the finding ``W007``) or ``error`` (the same text without a code); a rule
that is not listed is off. The checks read the form of a text, never its meaning.

A *top tier* (the StRS) derives from no other tier, a *derived tier* (the SwRS) does.
The statement checked is the frontmatter ``description``, never its copy in the body.

Key APIs: :func:`read_settings`, :func:`wording_findings` and :data:`SCENARIO_HEADING`,
the one pattern of a ``### Scenario`` heading.

.. versionadded:: 0.22.0
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from okf_schema._internal.yaml import extract_frontmatter

# @implements_req SwRS-OKFSCHEMA-OKFREQ-024

SCENARIO_HEADING = (
    r"Scenario(?:\s+(?P<id>S\d+))?(?:\s*\((?P<kind>[^)]*)\))?\s*:\s*(?P<title>.*?)\s*$"
)
"""Text of a scenario heading after its hashes: ``Scenario [S<n>] [(<kind>)]: <title>``."""

LEVELS = ("off", "warning", "error")
"""Values of the ``level`` of a wording rule."""

_DEFAULT_VERBS = (
    "Add", "Allow", "Change", "Create", "Delete", "Draw", "Drop", "Embed", "Ensure", "Expand",
    "Export", "Generate", "Keep", "Make", "Prevent", "Provide", "Rebuild", "Refuse", "Remove",
    "Show", "Use", "Validate", "Write",
)  # fmt: skip
_REQUIRED_KINDS = ("nominal", "boundary")

# Rule names in the order of their findings, each with the values it has and their defaults.
_RULE_VALUES: dict[str, dict[str, Any]] = {
    "one_shall": {},
    "description_length": {"max_words": 60},
    "implementation_detail": {"units": ["px", "ms"]},
    "title_length": {"max_characters": 70},
    "title_imperative": {"verbs": list(_DEFAULT_VERBS)},
    "subject": {"names": []},
    "actors": {"names": []},
    "sections": {
        "tiers": {
            "StRS": ["Normative behavior", "User Need"],
            "SwRS": ["Normative behavior", "Scenario", "Verification notes"],
        }
    },
    "scenario_kind": {"kinds": ["nominal", "boundary", "refusal", "failure"]},
    "use_case_diagram": {},
}

_SHALL = re.compile(r"\bSHALL\b")
_CODE_SPAN = re.compile(r"`[^`]+`")
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)
_SUBJECT_START = re.compile(r",|\bthen\b", re.IGNORECASE)
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")  # closing hashes are not text
_COMMENT = re.compile(r"^ {0,3}<!--")
_FENCE = re.compile(r"^\s*(`{3,}(?=[^`]*$)|~{3,})")
_SCENARIO_WORD = re.compile(r"^Scenario(?!\w)", re.IGNORECASE)
# The first parentheses before the title, which a colon opens.
_SCENARIO_KIND = re.compile(r"^[^(:]*\((?P<kind>[^)]*)\)")
_LINKS_START = "<!-- okf:links:start -->"
_LINKS_END = "<!-- okf:links:end -->"
_RETIRED_LIFECYCLES = frozenset({"deprecated", "superseded"})


class WordingError(ValueError):
    """Raised when the ``wording`` settings of ``config.yml`` cannot be used.

    .. versionadded:: 0.22.0
    """


@dataclass(frozen=True)
class _Text:
    """What the rules read in one requirement."""

    title: str
    description: str
    tier: str
    top: bool | None  # None: the tier is not configured
    headings: list[tuple[int, str, str]]  # level, text, line as written


def read_settings(value: Any, tiers: Iterable[str]) -> dict[str, dict[str, Any]]:
    """Check the ``wording`` settings and return the rules that are on.

    .. versionadded:: 0.22.0

    Args:
        value:
            The ``wording`` value of ``config.yml``; ``None`` when the key is absent or null.
        tiers:
            Names of the configured tiers, which ``wording.sections.tiers`` may name.

    Returns:
        Each rule that is not ``off``, in the order of the findings, mapped to its ``level``
        and its values, the defaults filled in. ``value`` is not modified.

    Raises:
        WordingError:
            If a rule, a level, a setting or a value is not supported.

    Examples:
        >>> read_settings({"title_length": {"level": "warning"}}, ["StRS"])
        {'title_length': {'level': 'warning', 'max_characters': 70}}
        >>> read_settings({"one_shall": {"level": "off"}}, ["StRS"])
        {}
    """
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise WordingError("invalid wording: expected a mapping of rules")
    configured = list(tiers)
    listed: dict[str, dict[str, Any]] = {}
    for name, settings in value.items():
        rule = str(name)
        if rule not in _RULE_VALUES:
            raise WordingError(
                f"unknown wording rule: {rule}; expected one of: {', '.join(_RULE_VALUES)}"
            )
        listed[rule] = _read_rule(rule, settings, configured)
    return {
        rule: listed[rule]
        for rule in _RULE_VALUES
        if rule in listed and listed[rule]["level"] != "off"
    }


def _read_rule(rule: str, settings: Any, tiers: list[str]) -> dict[str, Any]:
    """Check the settings of one listed rule and fill in its defaults."""
    allowed = ", ".join(LEVELS)
    if settings is not None and not isinstance(settings, Mapping):
        raise WordingError(f"invalid wording.{rule}: expected a mapping with a level")
    settings = settings or {}
    if settings.get("level") is None:
        raise WordingError(f"missing wording.{rule}.level; expected one of: {allowed}")
    level = str(settings["level"])
    if level not in LEVELS:
        raise WordingError(f"unsupported wording.{rule}.level: {level}; expected one of: {allowed}")
    values = _RULE_VALUES[rule]
    for key in settings:
        if key != "level" and key not in values:
            names = ", ".join(["level", *values])
            raise WordingError(f"unknown setting: wording.{rule}.{key}; expected one of: {names}")
    result: dict[str, Any] = {"level": level}
    for key, default in values.items():
        given = settings.get(key, default)
        path = f"wording.{rule}.{key}"
        if isinstance(default, int):
            if not isinstance(given, int) or isinstance(given, bool) or given < 1:
                raise WordingError(f"invalid {path}: expected a whole number above 0")
            result[key] = int(given)
        elif isinstance(default, list):
            result[key] = _texts(path, given)
        else:
            if not isinstance(given, Mapping):
                raise WordingError(f"invalid {path}: expected a mapping of tier names to lists")
            if key in settings:  # the default tiers need not all be configured
                for tier in given:
                    if str(tier) not in tiers:
                        raise WordingError(f"invalid {path}: unknown tier {tier}")
            result[key] = {
                str(tier): _texts(f"{path}.{tier}", sections) for tier, sections in given.items()
            }
    return result


def _texts(path: str, value: Any) -> list[str]:
    """Return a list of texts, or refuse the setting."""
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise WordingError(f"invalid {path}: expected a list of texts")
    return [str(item) for item in value]


def _headings(body: str) -> list[tuple[int, str, str]]:
    """Return the headings outside fenced code, HTML comments and the generated Links block."""
    found: list[tuple[int, str, str]] = []
    fence = ""
    links = False
    comment = False
    for line in body.splitlines():
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence) and set(stripped) == {fence[0]}:
                fence = ""
        elif links:
            links = stripped != _LINKS_END
        elif comment:
            comment = "-->" not in line
        elif stripped == _LINKS_START:
            links = True
        elif _COMMENT.match(line):
            comment = "-->" not in line
        elif opening := _FENCE.match(line):
            fence = opening.group(1)
        elif heading := _HEADING.match(line):
            found.append((len(heading.group(1)), " ".join(heading.group(2).split()), stripped))
    return found


def _one_shall(text: _Text, _: Mapping[str, Any]) -> str | None:
    """Report a description that does not hold exactly one ``SHALL``."""
    count = len(_SHALL.findall(text.description))
    return None if count == 1 else f"the description holds {count} SHALL, expected 1"


def _description_length(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report a description with more words than the limit."""
    words = len(text.description.split())
    limit = rule["max_words"]
    return None if words <= limit else f"{words} words, at most {limit}"


def _details(value: str, units: list[str]) -> list[str]:
    """Return the inline code and the numbers with a unit of a text, in their order."""
    found = [(match.start(), match.group()) for match in _CODE_SPAN.finditer(value)]
    spans = [match.span() for match in _CODE_SPAN.finditer(value)]
    if not found and "`" in value:
        found.append((value.index("`"), "a backtick"))
    if units:
        alternatives = "|".join(re.escape(unit) for unit in units)
        number = rf"(?<![\w.,])\d+(?:[.,]\d+)*\s*(?:{alternatives})(?!\w)"
        found.extend(
            (match.start(), match.group())
            for match in re.finditer(number, value)
            if not any(start <= match.start() < end for start, end in spans)
        )
    return [" ".join(detail.split()) for _, detail in sorted(found)]


def _implementation_detail(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report inline code, or a number with a unit, in the title or the description."""
    units = [unit for unit in rule["units"] if unit.strip()]
    parts = [
        f"the {field} holds {', '.join(found)}"
        for field, value in (("title", text.title), ("description", text.description))
        if (found := _details(value, units))
    ]
    return "; ".join(parts) or None


def _title_length(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report a title with more characters than the limit."""
    length = len(text.title)
    limit = rule["max_characters"]
    return None if length <= limit else f"{length} characters, at most {limit}"


def _title_imperative(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report a title whose first word is one of the verbs."""
    words = text.title.split()
    first = words[0].strip(".,:;!?()\"'") if words else ""
    if first.casefold() not in {verb.casefold() for verb in rule["verbs"]}:
        return None
    return f"the title starts with the verb {first}"


def _subject_form(value: str) -> str:
    """Return a subject without backticks, extra spaces and leading article."""
    return _ARTICLE.sub("", " ".join(value.replace("`", "").split()))


def _subject(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report a description whose subject, the words before ``SHALL``, is not a listed name."""
    names = rule["names"]
    shall = _SHALL.search(text.description)
    if not names or shall is None:
        return None
    before = text.description[: shall.start()]
    start = max((match.end() for match in _SUBJECT_START.finditer(before)), default=0)
    subject = _subject_form(before[start:])
    if subject.casefold() in {_subject_form(name).casefold() for name in names}:
        return None
    return f'"{subject}" is not one of: {", ".join(names)}'


def _actors(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report a top-tier title that names no actor of the list, as whole words."""
    names = [name for name in rule["names"] if name.split()]
    if text.top is not True or not names:
        return None
    for name in names:
        words = r"\s+".join(re.escape(word) for word in name.split())
        if re.search(rf"(?<!\w){words}(?!\w)", text.title, re.IGNORECASE):
            return None
    return f"the title names none of: {', '.join(names)}"


def _is_scenario(level: int, heading: str) -> bool:
    """Tell whether a heading is ``### Scenario ...``, in any letter case."""
    return level == 3 and _SCENARIO_WORD.match(heading) is not None


def _is_section(section: str, level: int, heading: str) -> bool:
    """Tell whether a heading is a mandatory section; ``Scenario`` means ``### Scenario ...``."""
    if section.casefold() == "scenario":
        return _is_scenario(level, heading)
    return 2 <= level <= 4 and heading.casefold() == " ".join(section.split()).casefold()


def _sections(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report missing mandatory sections of the tier, and sections in another order."""
    missing: list[str] = []
    misplaced: list[str] = []
    last: tuple[int, str] | None = None
    body = text.headings[1:]  # the first heading is the title
    for section in rule["tiers"].get(text.tier, []):
        position = next(
            (
                index
                for index, (level, heading, _) in enumerate(body)
                if _is_section(section, level, heading)
            ),
            None,
        )
        if position is None:
            missing.append(f'"{section}"')
        elif last is not None and position < last[0]:
            misplaced.append(f'"{section}" must come after "{last[1]}"')
        else:
            last = (position, section)
    parts = [f"missing {', '.join(missing)}"] if missing else []
    return "; ".join(parts + misplaced) or None


def _scenario_kind(text: _Text, rule: Mapping[str, Any]) -> str | None:
    """Report each scenario heading without a kind, or with a kind outside the list.

    The headings are those that stand for the ``Scenario`` section: ``### Scenario table``
    is one. The kind stands in parentheses before the title, as in
    :data:`SCENARIO_HEADING`, also when the pattern does not read the whole heading.
    """
    problems: list[str] = []
    for level, heading, line in text.headings:
        if not _is_scenario(level, heading):
            continue
        match = _SCENARIO_KIND.match(heading)
        kind = match.group("kind").strip() if match else ""
        if not kind:
            problems.append(f'no kind in "{line}"')
        elif kind not in rule["kinds"]:
            problems.append(f'unknown kind "{kind}" in "{line}"')
    return "; ".join(problems) or None


def _use_case_diagram(text: _Text, _: Mapping[str, Any]) -> str | None:
    """Report a ``### Use case diagram`` section in a derived tier."""
    if text.top is not False or not any(
        level == 3 and heading.casefold() == "use case diagram"
        for level, heading, _line in text.headings
    ):
        return None
    return "a use case diagram belongs in the StRS"


_CHECKS: dict[str, Callable[[_Text, Mapping[str, Any]], str | None]] = {
    "one_shall": _one_shall,
    "description_length": _description_length,
    "implementation_detail": _implementation_detail,
    "title_length": _title_length,
    "title_imperative": _title_imperative,
    "subject": _subject,
    "actors": _actors,
    "sections": _sections,
    "scenario_kind": _scenario_kind,
    "use_case_diagram": _use_case_diagram,
}


def writes_scenario_kinds(settings: Mapping[str, Mapping[str, Any]]) -> bool:
    """Tell whether a new SwRS scaffold names the kinds of its two scenarios.

    .. versionadded:: 0.22.0

    Args:
        settings:
            The rules that are on, as returned by :func:`read_settings`.

    Returns:
        ``True`` when ``scenario_kind`` is on and its kinds include ``nominal`` and
        ``boundary``.

    Examples:
        >>> writes_scenario_kinds(read_settings({"scenario_kind": {"level": "warning"}}, []))
        True
        >>> writes_scenario_kinds({})
        False
    """
    rule = settings.get("scenario_kind")
    return rule is not None and all(kind in rule["kinds"] for kind in _REQUIRED_KINDS)


def wording_findings(
    settings: Mapping[str, Mapping[str, Any]],
    requirements: Mapping[str, tuple[Path, Mapping[str, Any], str]],
    tiers: Mapping[str, Any],
    lifecycle_key: str,
) -> list[str]:
    """Run the rules that are on over every requirement that is not retired.

    .. versionadded:: 0.22.0

    Args:
        settings:
            The rules that are on, as returned by :func:`read_settings`.
        requirements:
            Each requirement ID mapped to its path, frontmatter and raw text.
        tiers:
            The configured tiers; one with an empty ``derives_from`` is a top tier.
        lifecycle_key:
            The frontmatter field of the lifecycle. ``deprecated`` and ``superseded``
            requirements are not checked.

    Returns:
        At most one finding per requirement and rule, in the order of ``requirements``
        then of the rules: ``W007 ...`` at level ``warning``, and the same text without a
        code, ending with the setting, at level ``error``.

    Examples:
        >>> requirement = (Path("a.md"), {"description": "The tool works."}, "")
        >>> settings = read_settings({"one_shall": {"level": "warning"}}, [])
        >>> [finding] = wording_findings(settings, {"SwRS-A": requirement}, {}, "req_lifecycle")
        >>> print(finding.replace(": the description", ":\\nthe description"))
        W007 a.md: SwRS-A breaks wording rule one_shall:
        the description holds 0 SHALL, expected 1
    """
    findings: list[str] = []
    if not settings:
        return findings
    for identifier, (file, data, raw) in requirements.items():
        if str(data.get(lifecycle_key)) in _RETIRED_LIFECYCLES:
            continue
        tier = str(data.get("type", ""))
        tier_settings = tiers.get(tier)
        text = _Text(
            title=str(data.get("title") or ""),
            description=str(data.get("description") or ""),
            tier=tier,
            top=not tier_settings.get("derives_from")
            if isinstance(tier_settings, Mapping)
            else None,
            headings=_headings(extract_frontmatter(raw)[1] or ""),
        )
        for rule, values in settings.items():
            detail = _CHECKS[rule](text, values)
            if detail is None:
                continue
            finding = f"{file}: {identifier} breaks wording rule {rule}: {detail}"
            findings.append(
                f"{finding} (wording.{rule}.level: error)"
                if values["level"] == "error"
                else f"W007 {finding}"
            )
    return findings
