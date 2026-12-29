"""Tests of ``okfreq purge``."""

from __future__ import annotations

import json
import os
import re
import stat
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization
from ruamel.yaml import YAML

from okf_schema.okfreq import move as move_module
from okf_schema.okfreq import purge as purge_module
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import create_requirement, init_requirements, load_requirements
from okf_schema.okfreq.trace_compare import Comparison, read_mapping
from tests.symlink_support import symlink_or_skip
from tests.test_okfreq_move import CONFIG as MOVE_CONFIG
from tests.test_okfreq_move import (
    _frontmatter,
    _generate,
    _git,
    _log,
    _replace,
    _requirement,
    _snapshot,
    _text,
    _write,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = MOVE_CONFIG.replace("report_example: SwRS-DEMO-CORE-004\n", "")
CUSTOM_CONFIG = (
    CONFIG.replace("field: req_lifecycle", "field: state")
    .replace("'@implements_req'", "'@impl'")
    .replace("'@tests_req'", "'@test'")
    .replace("'@accepts_req'", "'@accept'")
)
TODAY = "2026-06-15"  # The day of every purge here: a run may cross midnight.
MAPPING = f"requirements/mappings/purge-{TODAY}-1.yml"

STRS = "StRS-DEMO-CORE-001"
OLD = "SwRS-DEMO-CORE-003"
OTHER = "SwRS-DEMO-CORE-004"
GONE = "SwRS-DEMO-CORE-005"
NEW = "SwRS-DEMO-CORE-007"
ALSO = "SwRS-DEMO-CORE-008"


def _file(identifier: str) -> str:
    tier = identifier.split("-", 1)[0].lower()
    scope = "export" if "-EXPORT-" in identifier else "core"
    return f"requirements/tiers/{tier}/{scope}/{identifier}.md"


PREVIEW = f"""To purge: 3 requirements (2 superseded, 1 deprecated), all scopes
  {OLD} (superseded, now {NEW}): {_file(OLD)}
  {OTHER} (superseded, now {NEW}, also replaced by {ALSO}): {_file(OTHER)}
  {GONE} (deprecated, no replacement): {_file(GONE)}
Requirements whose generated fields change: 3
  {_file(STRS)}
  {_file(NEW)}
  {_file(ALSO)}
Cited elsewhere, not changed: 1
  docs/export.md:12: {OLD}
Nothing was written. Pass --yes to purge.
"""


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the copies of a purge and the search for a repository inside the test folder."""
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.setattr(purge_module, "_today", lambda: TODAY)
    monkeypatch.setattr(move_module, "_today", lambda: TODAY)


def _bundle(tmp_path: Path, config: str = CONFIG) -> Path:
    """Return an empty project whose lifecycle also holds the project's own ``archived``."""
    project = tmp_path / "project"
    init_requirements(project / "requirements")
    _write(project / "requirements" / "config.yml", config)
    _write(
        project / "requirements" / "tiers" / "log.md",
        "# Update Log\n\n## 2026-01-01\n\n- Started.\n",
    )
    schema = project / "requirements" / "tiers" / "_schema" / "base.schema.yaml"
    _replace(schema, "    - superseded\n", "    - superseded\n    - archived\n")
    _replace(
        schema,
        "      superseded: deprecated\n",
        "      superseded: deprecated\n      archived: deprecated\n",
    )
    if "field: state" in config:
        schema.write_bytes(schema.read_bytes().replace(b"req_lifecycle", b"state"))
    return project


def _add(
    project: Path,
    identifier: str,
    *,
    lifecycle: str = "proposed",
    by: str | None = None,
    also: tuple[str, ...] = (),
    fields: str = "",
    body: str = "",
    scope: str | None = None,
) -> Path:
    """Write one requirement; *by* names the requirement that supersedes it."""
    if by is not None:
        lifecycle = "superseded"
        fields += f"superseded_by: /{_file(by).removeprefix('requirements/tiers/')}\n"
    if also:
        fields += "replaced_by:\n" + "".join(f"- {other}\n" for other in also)
    path = _requirement(
        project,
        identifier,
        f"Rows of {identifier[-3:]}",
        scope=scope or ("export" if "-EXPORT-" in identifier else "core"),
        lifecycle=lifecycle,
        fields=("derives_from: []\n" if identifier.startswith("StRS") else "") + fields
        if "derives_from" not in fields
        else fields,
        body=body,
        exempt=identifier.startswith("SwRS"),
    )
    config = (project / "requirements" / "config.yml").read_text(encoding="utf-8")
    if "field: state" in config:
        _replace(path, f"req_lifecycle: {lifecycle}", f"state: {lifecycle}")
    return path


def _project(tmp_path: Path, config: str = CONFIG) -> Path:
    """Return the project of the preview: two superseded, one deprecated, two in force."""
    project = _bundle(tmp_path, config)
    _add(project, STRS)
    _add(project, OLD, by=NEW)
    _add(project, OTHER, by=NEW, also=(ALSO,))
    _add(project, GONE, lifecycle="deprecated")
    _add(project, NEW, lifecycle="approved")
    _add(project, ALSO)
    _write(project / "docs" / "export.md", "# Export\n" + "\n" * 10 + f"See {OLD}.\n")
    _generate(project)
    return project


def _invoke(project: Path, *args: str) -> Result:
    return CliRunner().invoke(okfreq, ["purge", *args, "--path", str(project / "requirements")])


def _purged(project: Path, *args: str) -> Result:
    result = _invoke(project, *args, "--yes")
    assert result.exit_code == 0, result.output
    return result


def _identifiers(project: Path) -> set[str]:
    return set(load_requirements(project / "requirements"))


def _refused(project: Path, *args: str) -> list[str]:
    """Return the refusal of the preview and of --yes, which write nothing."""
    before = _snapshot(project)
    lines: list[list[str]] = []
    for extra in ((), ("--yes",)):
        result = _invoke(project, *args, *extra)
        assert result.exit_code == 1, result.output
        assert result.stdout == ""
        assert _snapshot(project) == before
        lines.append(result.stderr.removeprefix("Error: ").splitlines())
    assert lines[0] == lines[1]
    return lines[0]


def _mapping(project: Path, name: str = MAPPING) -> dict[str, str | None]:
    return read_mapping(project / name)


def _temporary(project: Path) -> list[Path]:
    return list((project.parent / "temporary").iterdir())


def _cli(*args: str) -> Result:
    return CliRunner().invoke(okfreq, list(args))


# --- preview and result ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
def test_preview_lists_everything_and_writes_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)

    result = _invoke(project)

    assert result.exit_code == 0, result.output
    assert result.stdout == PREVIEW
    assert result.stderr == ""
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_purge_reports_the_same_then_the_trace_check_and_mapping(tmp_path: Path) -> None:
    project = _project(tmp_path)

    result = _purged(project)

    count = len(_identifiers(project))
    assert result.stdout == PREVIEW.replace("Nothing was written. Pass --yes to purge.\n", "") + (
        f"Purged 3 requirements. Trace check: OK: {count + 3} requirements before, {count} "
        "after, 3 mapped; files, marker counts and scenario fragments are the same.\n"
        f"Mapping: {MAPPING}\n"
        "Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.\n"
    )
    assert _identifiers(project) == {STRS, NEW, ALSO}
    for identifier in (OLD, OTHER, GONE):
        assert not (project / _file(identifier)).exists()
    assert (project / "requirements" / "tiers" / "swrs" / "core" / "index.md").is_file()
    assert (project / MAPPING).read_text(encoding="utf-8") == (
        f"{OLD}: {NEW}\n{OTHER}: {NEW}  # also replaced by {ALSO}\n{GONE}: null\n"
    )
    assert _temporary(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_only_superseded_and_deprecated_requirements_are_purged(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    states = ("draft", "proposed", "approved", "deprecated", "archived")
    for number, lifecycle in enumerate(states, start=1):
        _add(project, f"SwRS-DEMO-CORE-{number:03d}", lifecycle=lifecycle)
    _add(project, "SwRS-DEMO-CORE-006", by="SwRS-DEMO-CORE-002")
    _generate(project)

    _purged(project)

    assert _identifiers(project) == {
        STRS,
        "SwRS-DEMO-CORE-001",
        "SwRS-DEMO-CORE-002",
        "SwRS-DEMO-CORE-003",
        "SwRS-DEMO-CORE-005",
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="as_configured", scope="export", shown="export")
@Parametrization.case(name="other_case", scope="EXPORT", shown="export")
def test_scope_purges_that_scope_only(tmp_path: Path, scope: str, shown: str) -> None:
    project = _project(tmp_path)
    exported = "SwRS-DEMO-EXPORT-001"
    _add(project, exported, lifecycle="deprecated")
    _generate(project)

    result = _purged(project, "--scope", scope)

    assert result.stdout.startswith(
        f"To purge: 1 requirement (0 superseded, 1 deprecated), scope {shown}\n"
    )
    assert _identifiers(project) == {STRS, OLD, OTHER, GONE, NEW, ALSO}
    assert f"- Purged 1 retired requirement (scope {shown}): 0 superseded, 1 deprecated." in _log(
        project
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_purged_numbers_are_never_given_again(tmp_path: Path) -> None:
    project = _project(tmp_path)
    for number in (9, 10):
        _add(project, f"SwRS-DEMO-CORE-{number:03d}", lifecycle="deprecated")
    _generate(project)

    _purged(project)

    config = _text(project, "requirements/config.yml")
    assert "# Retired IDs are never reused.\n" in config
    assert "core: # the first scope\n" in config
    retired = [OLD, OTHER, GONE, "SwRS-DEMO-CORE-009", "SwRS-DEMO-CORE-010"]
    assert f"retired_ids: [{', '.join(retired)}]\n" in config
    created = create_requirement(
        project / "requirements",
        "SwRS",
        "Next",
        "The tool SHALL go on.",
        project="DEMO",
        scope="core",
        origin="native",
        derives_from=[STRS],
    )
    assert created.stem == "SwRS-DEMO-CORE-011"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="one", count=1)
@Parametrization.case(name="several", count=12)
def test_the_log_gets_one_entry_and_keeps_its_lines(tmp_path: Path, count: int) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    for number in range(1, count + 1):
        _add(project, f"SwRS-DEMO-CORE-{number:03d}", lifecycle="deprecated")
    log = project / "requirements" / "tiers" / "log.md"
    log.write_bytes(
        f"# Update Log\r\n\r\n## {TODAY}\r\n\r\n- Earlier  today. \r\n\r\n"
        "## 2026-01-01\r\n\r\n- Started.\r\n".encode()
    )
    before = log.read_bytes().splitlines(keepends=True)

    _purged(project)

    after = log.read_bytes().splitlines(keepends=True)
    noun = "retired requirement" if count == 1 else "retired requirements"
    entry = (
        f"- Purged {count} {noun} (all scopes): 0 superseded, {count} deprecated. Their "
        f"numbers are never reused. Old ID to replacement: `{MAPPING}`.\r\n"
    ).encode()
    assert after == [*before[:5], entry, *before[5:]]


# --- the mapping ----------------------------------------------------------------------------------


def _chain_of_three(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-CORE-002")
    _add(project, "SwRS-DEMO-CORE-002", by="SwRS-DEMO-CORE-003")
    _add(project, "SwRS-DEMO-CORE-003")


def _two_olds(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-CORE-003")
    _add(project, "SwRS-DEMO-CORE-002", by="SwRS-DEMO-CORE-003")
    _add(project, "SwRS-DEMO-CORE-003")


def _direct(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-CORE-002")
    _add(project, "SwRS-DEMO-CORE-002")


def _through_another_scope(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-EXPORT-001")
    _add(project, "SwRS-DEMO-EXPORT-001", by="SwRS-DEMO-CORE-002")
    _add(project, "SwRS-DEMO-CORE-002")


def _ends_on_draft(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-CORE-002")
    _add(project, "SwRS-DEMO-CORE-002", lifecycle="draft")


def _ends_on_deprecated(project: Path) -> None:
    _add(project, "SwRS-DEMO-CORE-001", by="SwRS-DEMO-CORE-002")
    _add(project, "SwRS-DEMO-CORE-002", lifecycle="deprecated")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="direct", build=_direct, args=(), expected={1: 2})
@Parametrization.case(name="chain_of_three", build=_chain_of_three, args=(), expected={1: 3, 2: 3})
@Parametrization.case(name="two_olds", build=_two_olds, args=(), expected={1: 3, 2: 3})
@Parametrization.case(
    name="through_a_retired_requirement_of_another_scope",
    build=_through_another_scope,
    args=("--scope", "core"),
    expected={1: 2},
)
@Parametrization.case(name="chain_ending_on_draft", build=_ends_on_draft, args=(), expected={1: 2})
@Parametrization.case(
    name="chain_ending_on_deprecated", build=_ends_on_deprecated, args=(), expected={1: 0, 2: 0}
)
def test_the_mapping_names_the_requirement_in_force(
    tmp_path: Path,
    build: Callable[[Path], None],
    args: tuple[str, ...],
    expected: dict[int, int],
) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    build(project)
    _generate(project)

    _purged(project, *args)

    def name(number: int) -> str:
        return f"SwRS-DEMO-CORE-{number:03d}"

    assert _mapping(project) == {
        name(old): name(new) if new else None for old, new in expected.items()
    }
    assert set(_mapping(project)) == set(expected and map(name, expected))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_the_mapping_file_is_the_first_free_one_of_the_day(tmp_path: Path) -> None:
    project = _project(tmp_path)

    _purged(project)
    first = (project / MAPPING).read_bytes()
    _add(project, "SwRS-DEMO-CORE-009", lifecycle="deprecated")
    result = _purged(project)

    second = f"requirements/mappings/purge-{TODAY}-2.yml"
    assert f"Mapping: {second}\n" in result.stdout
    assert _mapping(project, second) == {"SwRS-DEMO-CORE-009": None}
    assert (project / MAPPING).read_bytes() == first


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="yaml", name_="kept/map.yml")
@Parametrization.case(name="json", name_="kept/map.json")
def test_mapping_option_writes_there(tmp_path: Path, name_: str) -> None:
    project = _project(tmp_path)
    target = project / name_

    result = _purged(project, "--mapping", str(target))

    assert f"Mapping: {target}\n" in result.stdout
    assert read_mapping(target) == {OLD: NEW, OTHER: NEW, GONE: None}
    assert f"Old ID to replacement: `{name_}`." in _log(project)
    assert not (project / "requirements" / "mappings").exists()
    if name_.endswith(".json"):
        assert json.loads(target.read_text(encoding="utf-8")) == {
            OLD: NEW,
            OTHER: NEW,
            GONE: None,
        }
        assert f"also replaced by {ALSO}" in result.stdout


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_mapping_option_refuses_an_existing_file(tmp_path: Path) -> None:
    project = _project(tmp_path)
    target = _write(project / "map.yml", "a: b\n")

    assert _refused(project, "--mapping", str(target)) == [
        f"{target} already exists; choose another name."
    ]


# --- citations ------------------------------------------------------------------------------------

LATER = "SwRS-DEMO-CORE-009"
RETIRED = "SwRS-DEMO-CORE-002"


def _cited_project(tmp_path: Path, *, fields: str = "", body: str = "") -> Path:
    """Return a project where one requirement in force cites a deprecated one."""
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, RETIRED, lifecycle="deprecated")
    _add(project, LATER, fields=fields, body=body)
    return project


def _line_of(project: Path, identifier: str, text: str) -> int:
    lines = _text(project, _file(identifier)).splitlines()
    return next(number for number, line in enumerate(lines, start=1) if text in line)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="depends_on", fields=f"depends_on: [{RETIRED}]\n", where="depends_on")
@Parametrization.case(name="relates_to", fields=f"relates_to: [{RETIRED}]\n", where="relates_to")
@Parametrization.case(name="replaced_by", fields=f"replaced_by: [{RETIRED}]\n", where="replaced_by")
@Parametrization.case(
    name="superseded_by",
    fields=f"superseded_by: /swrs/core/{RETIRED}.md\n",
    where="superseded_by",
)
@Parametrization.case(
    name="custom_field", fields=f"replaces_note: was {RETIRED}\n", where="replaces_note"
)
@Parametrization.case(
    name="nested_custom_field",
    fields=f"sources:\n- note: after {RETIRED}\n",
    where="sources",
)
def test_a_frontmatter_citation_blocks(tmp_path: Path, fields: str, where: str) -> None:
    project = _cited_project(tmp_path, fields=fields)

    assert _refused(project) == [
        f"cannot purge {RETIRED} (no replacement): cited by {LATER} ({where})"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_description_citation_and_a_derives_from_block(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    parent = "StRS-DEMO-CORE-002"
    _add(project, STRS)
    _add(project, parent, lifecycle="deprecated")
    path = _add(project, LATER, fields=f"derives_from: [{STRS}, {parent}]\n")
    _replace(path, "description: The tool SHALL", f"description: Unlike {parent}, the tool SHALL")

    assert _refused(project) == [
        f"cannot purge {parent} (no replacement): "
        f"cited by {LATER} (description), {LATER} (derives_from)"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="plain_id", body=f"It follows {RETIRED}.\n", found=RETIRED)
@Parametrization.case(name="with_fragment", body=f"See {RETIRED}#S2 for the rest.\n", found="#S2")
@Parametrization.case(name="in_a_code_block", body=f"```text\n{RETIRED}\n```\n", found=RETIRED)
@Parametrization.case(
    name="link_to_the_file", body=f"See [the old one]({RETIRED}.md).\n", found="the old one"
)
@Parametrization.case(
    name="reference_link_to_the_file",
    body=f"See [the old one][old].\n\n[old]: ./{RETIRED}.md\n",
    found="[old]:",
)
def test_a_body_citation_blocks(tmp_path: Path, body: str, found: str) -> None:
    project = _cited_project(tmp_path, body=body)
    line = _line_of(project, LATER, found)

    assert _refused(project) == [
        f"cannot purge {RETIRED} (no replacement): cited by {LATER} (body, line {line})"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="implements_in_source", verb="@implements_req", folder="src")
@Parametrization.case(name="tests_in_tests", verb="@tests_req", folder="tests")
@Parametrization.case(name="accepts_in_tests", verb="@accepts_req", folder="tests")
@Parametrization.case(name="tests_in_source", verb="@tests_req", folder="src")
@Parametrization.case(name="implements_in_tests", verb="@implements_req", folder="tests")
def test_a_marker_blocks(tmp_path: Path, verb: str, folder: str) -> None:
    project = _cited_project(tmp_path)
    _write(project / folder / "export.py", f"import os\n# {verb} {RETIRED}\n")

    assert _refused(project) == [
        f"cannot purge {RETIRED} (no replacement): markers in {folder}/export.py:2"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_marker_on_a_stakeholder_requirement_blocks(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    parent = "StRS-DEMO-CORE-002"
    _add(project, parent, by=STRS)
    _add(project, STRS)
    _write(project / "src" / "export.py", f"# @implements_req {parent}\n")
    _write(project / "tests" / "test_export.py", f"\n# @accepts_req {parent}#S1\n")

    assert _refused(project) == [
        f"cannot purge {parent} (now {STRS}): markers in src/export.py:1, tests/test_export.py:2"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_every_refusal_is_printed_at_once(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    for number in (1, 2, 3):
        _add(project, f"SwRS-DEMO-CORE-{number:03d}", lifecycle="deprecated")
    _add(project, LATER, body="Once SwRS-DEMO-CORE-001.\n\nStill SwRS-DEMO-CORE-001.\n")
    _write(project / "src" / "export.py", "# @implements_req SwRS-DEMO-CORE-001\n")
    _write(project / "tests" / "t.py", "# @tests_req SwRS-DEMO-CORE-002\n")
    line = _line_of(project, LATER, "Once")

    assert _refused(project) == [
        "cannot purge SwRS-DEMO-CORE-001 (no replacement): "
        f"cited by {LATER} (body, line {line}), {LATER} (body, line {line + 2})",
        "cannot purge SwRS-DEMO-CORE-001 (no replacement): markers in src/export.py:1",
        "cannot purge SwRS-DEMO-CORE-002 (no replacement): markers in tests/t.py:1",
    ]
    assert (project / _file("SwRS-DEMO-CORE-003")).is_file()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_what_does_not_block(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    one, two, longer = "SwRS-DEMO-CORE-001", "SwRS-DEMO-CORE-002", "SwRS-DEMO-CORE-0010"
    _add(project, STRS)
    # Purged requirements cite each other, and each one's lists name the other.
    _add(project, one, by=two, body=f"Then {two} came.\n")
    _add(project, two, lifecycle="deprecated", fields=f"depends_on: [{one}]\n")
    _add(project, longer)
    _add(
        project,
        LATER,
        fields=f"external_id: {two}\nexternal_url: https://example.org/{two}\n",
        body=f"See https://example.org/{two}.md and {longer}.\n",
    )
    _write(project / "docs" / "old.md", f"About {two}.\n")
    _write(project / "src" / "export.py", f"# See {two}\n# @implements_req {longer}\n")
    _generate(project)
    assert "derived_by" in _text(project, _file(STRS))

    result = _purged(project)

    assert _identifiers(project) == {STRS, longer, LATER}
    lines = result.stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("Cited elsewhere"))
    assert f"  docs/old.md:1: {two}" in lines[start:]
    assert f"  src/export.py:1: {two}" in lines[start:]
    assert not any(longer in line for line in lines)
    assert f"external_id: {two}\n" in _text(project, _file(LATER))


def _without_generated(text: str) -> str:
    """Drop the lines of ``derived_by`` and ``supersedes`` and the Links section."""
    text = re.sub(r"(?m)^(derived_by|supersedes):.*\n(- .*\n)*", "", text)
    return re.sub(r"(?s)\n*<!-- okf:links:start -->.*<!-- okf:links:end -->", "", text)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_a_requirement_that_stays_keeps_all_but_generated_fields(tmp_path: Path) -> None:
    project = _project(tmp_path)
    # One list keeps a comment, one is written on one line, one is left empty.
    _replace(project / _file(STRS), "derived_by:\n", "derived_by: # kept\n")
    _replace(
        project / _file(NEW),
        f"supersedes:\n- {OLD}\n- {OTHER}\n",
        f"supersedes: [{OLD}, {OTHER}]\n",
    )
    before = {identifier: _text(project, _file(identifier)) for identifier in (STRS, NEW, ALSO)}

    result = _purged(project)

    for identifier, old in before.items():
        assert _without_generated(_text(project, _file(identifier))) == _without_generated(old)
    assert f"derived_by: # kept\n- {NEW}\n- {ALSO}\n" in _text(project, _file(STRS))
    assert "supersedes: []\n" in _text(project, _file(NEW))
    assert "supersedes: []\n" in _text(project, _file(ALSO))
    for identifier in (STRS, NEW, ALSO):
        assert not any(old in _text(project, _file(identifier)) for old in (OLD, OTHER, GONE))
    approved = _frontmatter(project, NEW)
    assert approved["approved_by"] == "alice@example.org"
    assert str(approved["approved_at"]) == "2026-01-02T09:00:00+01:00"
    assert f"  {_file(NEW)}\n" in result.stdout
    assert NEW not in _log(project).split("Purged")[1].split("\n")[0]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_an_emptied_block_list_stays_a_list_in_a_crlf_file(tmp_path: Path) -> None:
    project = _project(tmp_path)
    path = project / _file(NEW)
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    _purged(project)

    result = path.read_bytes()
    assert b"supersedes: []\r\n" in result
    assert b"\n" not in result.replace(b"\r\n", b"")
    assert _frontmatter(project, NEW)["supersedes"] == []


# A, B and C stay; X is purged. Each pair is a list before and after the purge.
_A, _B, _C, _X, _Y = (f"SwRS-DEMO-CORE-00{number}" for number in (1, 2, 6, 3, 4))
_LISTS = {
    "block": (
        f"\n# first\n- {_A}  # a\n- {_X}  # x\n# between\n- {_B}  # b\n- {_Y}\n",
        f"\n# first\n- {_A}  # a\n# between\n- {_B}  # b\n",
    ),
    "flow_lines": (
        f" [  # head\n  {_A},  # a\n  {_X},  # x\n  # between\n  {_B},  # b\n  {_Y}\n]\n",
        f" [  # head\n  {_A},  # a\n  # between\n  {_B},  # b\n]\n",
    ),
    "flow_shared_lines": (
        f" [{_X}, {_A}, {_Y},  # a\n  {_B}, {_X},\n  {_C}, {_Y}]  # end\n",
        f" [{_A},  # a\n  {_B},\n  {_C}]  # end\n",
    ),
    "flow_one_line": (f" [{_A}, {_X}, {_B}, {_Y}]\n", f" [{_A}, {_B}]\n"),
    "flow_trailing_comma": (f" [{_X}, {_A},]\n", f" [{_A},]\n"),
    "flow_leading_commas": (
        f" [ {_X}  # x\n  , {_A}  # a\n  , {_Y}\n  ]\n",
        f" [   # x\n  {_A}  # a\n  ]\n",
    ),
    "flow_emptied": (f" [\n  {_X},  # x\n  {_Y}\n]\n", " []\n"),
    "flow_emptied_with_a_comment": (f" [\n  # kept\n  {_X}, {_Y}\n]\n", " [\n  # kept\n]\n"),
}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@pytest.mark.parametrize("newline", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
@pytest.mark.parametrize("name", list(_LISTS))
def test_only_the_purged_ids_leave_a_list(name: str, newline: str) -> None:
    before, after = (
        f"---\ntitle: T\nsupersedes:{value}status: s\n---\nBody.\n".replace("\n", newline)
        for value in _LISTS[name]
    )
    view = purge_module._universal(before)
    frontmatter, _ = purge_module.extract_frontmatter(view)
    node = YAML(typ="safe", pure=True).compose(frontmatter)

    result = purge_module._apply(before, purge_module._list_edits(view, node, {_X, _Y}))

    assert result == after
    data = YAML(typ="safe", pure=True).load(result.split("---")[1])
    assert not {_X, _Y} & set(data["supersedes"])
    assert data["status"] == "s"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_a_purge_keeps_the_comments_of_a_block_list_and_of_a_flow_list(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _replace(
        project / _file(STRS),
        f"derived_by:\n- {OLD}\n- {OTHER}\n- {GONE}\n- {NEW}\n",
        f"derived_by:\n# above\n- {OLD}\n- {OTHER}\n- {GONE}\n- {NEW}  # in force\n",
    )
    _replace(
        project / _file(NEW),
        f"supersedes:\n- {OLD}\n- {OTHER}\n",
        f"supersedes: [  # head\n  {OLD},  # old\n  # between\n  {OTHER},\n]\n",
    )

    _purged(project)

    assert f"derived_by:\n# above\n- {NEW}  # in force\n- {ALSO}\n" in _text(project, _file(STRS))
    assert "supersedes: [  # head\n  # between\n]\n" in _text(project, _file(NEW))
    assert _frontmatter(project, NEW)["supersedes"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_the_bundle_is_clean_after_a_purge(tmp_path: Path) -> None:
    project = _project(tmp_path)
    log = project / "requirements" / "tiers" / "log.md"
    log.write_bytes(log.read_bytes() + f"- Wrote [{OLD}](swrs/core/{OLD}.md).\n".encode())
    root = str(project / "requirements")
    validate = ("validate", root, "--check-links", "--project-root", str(project))
    before = _cli(*validate)
    assert before.exit_code == 0, before.output

    result = _purged(project)
    assert "tiers/log.md keeps 1 link to the old files; " in result.stdout
    _generate(project)

    for command in (validate, ("update-coverage", root, "--check"), ("lint", root, "--check")):
        checked = _cli(*command)
        assert checked.exit_code == 0, (command, checked.output)
    after = _cli(*validate)
    new = set(after.output.splitlines()) - set(before.output.splitlines())
    findings = [line for line in new if re.match(r"[EW]\d", line)]
    assert findings
    assert all(line.startswith("W2 ") and "log.md" in line for line in findings), findings


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_the_saved_traces_compare_with_the_written_mapping(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _write(project / "src" / "export.py", f"# @implements_req {NEW}\n")
    root = str(project / "requirements")
    before = _write(tmp_path / "before.json", _cli("trace", root, "--json").stdout)

    _purged(project)

    after = _write(tmp_path / "after.json", _cli("trace", root, "--json").stdout)
    compared = _cli("trace-compare", str(before), str(after), "--mapping", str(project / MAPPING))
    assert compared.exit_code == 0, compared.output


# --- other refusals -------------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="absent", value="")
@Parametrization.case(name="names_nothing", value="superseded_by: /swrs/core/SwRS-DEMO-CORE-099.md")
@Parametrization.case(name="outside_the_bundle", value="superseded_by: ../../../../x.md")
def test_a_broken_supersession_is_refused(tmp_path: Path, value: str) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, OLD, lifecycle="superseded", fields=f"{value}\n" if value else "")

    assert _refused(project) == [
        f"{OLD} is superseded, but superseded_by names no requirement: "
        "correct it first (okfreq validate)."
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_supersession_cycle_is_refused_once(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, OTHER, by=OLD)
    _add(project, OLD, by=OTHER)

    assert _refused(project) == [f"supersession cycle {OLD} -> {OTHER} -> {OLD}: correct it first."]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_file_that_leaves_the_project_is_refused(tmp_path: Path) -> None:
    project = _project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    symlink_or_skip(project / "requirements" / "mappings", outside, target_is_directory=True)

    assert _refused(project) == [f"{MAPPING} leaves the project; it is not changed."]
    assert list(outside.iterdir()) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_scope_of_requirements_only_is_known(tmp_path: Path) -> None:
    project = _project(tmp_path)
    legacy = "SwRS-DEMO-LEGACY-001"
    _add(project, legacy, lifecycle="deprecated", scope="Legacy")

    assert _refused(project, "--scope", "nothing") == [
        "unknown scope: nothing; config.yml has: core, export; requirements also have: Legacy"
    ]
    result = _purged(project, "--scope", "legacy")

    assert result.stdout.startswith(
        "To purge: 1 requirement (0 superseded, 1 deprecated), scope Legacy\n"
    )
    assert _mapping(project) == {legacy: None}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_an_unknown_scope_lists_the_configured_ones_alone(tmp_path: Path) -> None:
    project = _project(tmp_path)

    assert _refused(project, "--scope", "nothing") == [
        "unknown scope: nothing; config.yml has: core, export"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_an_empty_scopes_key_is_refused_without_a_traceback(tmp_path: Path) -> None:
    project = _project(tmp_path)
    config = project / "requirements" / "config.yml"
    head = config.read_text(encoding="utf-8").split("scopes:\n")[0]
    config.write_bytes(f"{head}scopes:\n".encode())

    refused = _invoke(project, "--scope", "nothing")

    assert refused.exit_code == 1
    assert refused.stderr == (
        "Error: unknown scope: nothing; config.yml has: none; requirements also have: core\n"
    )
    _purged(project, "--scope", "core")
    assert _identifiers(project) == {STRS, NEW, ALSO}


# --- retired requirements that stay ---------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_retired_requirement_of_another_scope_blocks(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    exported = "SwRS-DEMO-EXPORT-002"
    _add(project, STRS)
    _add(project, NEW)
    _add(project, OLD, by=NEW)
    _add(project, exported, by=OLD)
    _generate(project)

    assert _refused(project, "--scope", "core") == [
        f"cannot purge {OLD} (now {NEW}): cited by {exported} (superseded_by)"
    ]
    _purged(project, "--scope", "export")
    _purged(project, "--scope", "core")
    assert _identifiers(project) == {STRS, NEW}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_all_scopes_purge_what_one_scope_cannot(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, NEW)
    _add(project, OLD, by=NEW)
    _add(project, "SwRS-DEMO-EXPORT-002", by=OLD)
    _generate(project)

    _purged(project)

    assert _mapping(project) == {OLD: NEW, "SwRS-DEMO-EXPORT-002": NEW}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_an_archived_requirement_that_cites_blocks(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, NEW)
    _add(project, OLD, by=NEW)
    _add(project, ALSO, lifecycle="archived", fields=f"superseded_by: /swrs/core/{OLD}.md\n")

    assert _refused(project) == [f"cannot purge {OLD} (now {NEW}): cited by {ALSO} (superseded_by)"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_other_replacements_never_replace_the_chain(tmp_path: Path) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, NEW)
    _add(project, ALSO)
    _add(project, GONE, lifecycle="deprecated")
    _add(project, OLD, by=GONE, also=(ALSO, NEW))
    _generate(project)

    result = _purged(project)

    assert f"  {OLD} (superseded, no replacement in force, also replaced by {ALSO}, {NEW}): " in (
        result.stdout
    )
    assert f"{OLD}: null  # also replaced by {ALSO}, {NEW}\n" in _text(project, MAPPING)
    assert _mapping(project)[OLD] is None


# --- a purge that was killed ----------------------------------------------------------------------

A, B, C = "SwRS-DEMO-CORE-001", "SwRS-DEMO-CORE-002", "SwRS-DEMO-CORE-003"


def _killed(tmp_path: Path, *, retired: str) -> Path:
    """Return the chain A, B, C after a purge that only deleted the file of B."""
    project = _bundle(tmp_path)
    _add(project, STRS)
    _add(project, C)
    _add(project, B, by=C)
    _add(project, A, by=B)
    _generate(project)
    _replace(project / "requirements" / "config.yml", "retired_ids: []", f"retired_ids: {retired}")
    _write(project / MAPPING, f"{A}: {C}\n{B}: {C}\n")
    (project / _file(B)).unlink()
    return project


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_second_purge_finishes_a_killed_one(tmp_path: Path) -> None:
    project = _killed(tmp_path, retired=f"[{A}, {B}]")
    first = (project / MAPPING).read_bytes()

    preview = _invoke(project)
    assert f"  {A} (superseded, no replacement in force): {_file(A)}\n" in preview.stdout
    result = _purged(project)

    second = f"requirements/mappings/purge-{TODAY}-2.yml"
    assert f"Mapping: {second}\n" in result.stdout
    assert _text(project, second) == f"{A}: null\n"
    assert (project / MAPPING).read_bytes() == first
    assert _identifiers(project) == {STRS, C}
    assert f"retired_ids: [{A}, {B}]\n" in _text(project, "requirements/config.yml")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
def test_a_deleted_replacement_that_is_not_retired_is_refused(tmp_path: Path) -> None:
    project = _killed(tmp_path, retired=f"[{A}]")

    assert _refused(project) == [
        f"{A} is superseded, but superseded_by names no requirement: "
        "correct it first (okfreq validate)."
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_purge_stopped_while_deleting_is_finished_by_the_next(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    remove = purge_module._remove
    seen: list[tuple[str, bool]] = []

    def stop_at_the_second(path: Path) -> None:
        if seen:
            raise KeyboardInterrupt
        config = _text(project, "requirements/config.yml")
        seen.append((config, (project / MAPPING).is_file()))
        remove(path)

    with monkeypatch.context() as patched:
        patched.setattr(purge_module, "_remove", stop_at_the_second)
        # A killed process restores nothing.
        patched.setattr(move_module, "_restore", lambda *_: ["left as it is"])
        assert _invoke(project, "--yes").exit_code == 1

    # Both were on disk when the first file went.
    assert f"retired_ids: [{OLD}, {OTHER}, {GONE}]" in seen[0][0]
    assert seen[0][1]
    assert not (project / _file(OLD)).exists()
    assert (project / _file(OTHER)).is_file()

    _purged(project)

    assert _identifiers(project) == {STRS, NEW, ALSO}


# --- nothing to purge -----------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="preview", args=(), line="No superseded or deprecated requirement to purge."
)
@Parametrization.case(
    name="confirmed", args=("--yes",), line="No superseded or deprecated requirement to purge."
)
@Parametrization.case(
    name="one_scope",
    args=("--scope", "Export"),
    line="No superseded or deprecated requirement to purge in scope export.",
)
def test_nothing_to_purge(tmp_path: Path, args: tuple[str, ...], line: str) -> None:
    project = _bundle(tmp_path)
    _add(project, STRS)
    if "--scope" in args:
        _add(project, OLD, lifecycle="deprecated")
    _generate(project)
    before = _snapshot(project)

    result = _invoke(project, *args)

    assert result.exit_code == 0, result.output
    assert result.stdout == f"{line}\n"
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
def test_this_repository_has_nothing_to_purge() -> None:
    result = _invoke(ROOT)

    assert result.exit_code == 0, result.output
    assert result.stdout == "No superseded or deprecated requirement to purge.\n"


# --- the lifecycle field and the marker keywords --------------------------------------------------

KEYWORDS = {
    "default": (CONFIG, "@implements_req", "@tests_req", "@accepts_req"),
    "custom": (CUSTOM_CONFIG, "@impl", "@test", "@accept"),
}


def _matrix(tmp_path: Path, keywords: str, lifecycle: str) -> Path:
    project = _bundle(tmp_path, KEYWORDS[keywords][0])
    _add(project, STRS)
    _add(project, NEW)
    if lifecycle == "superseded":
        _add(project, OLD, by=NEW)
    else:
        _add(project, OLD, lifecycle=lifecycle)
    _generate(project)
    return project


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="default_superseded", keywords="default", lifecycle="superseded")
@Parametrization.case(name="default_deprecated", keywords="default", lifecycle="deprecated")
@Parametrization.case(name="custom_superseded", keywords="custom", lifecycle="superseded")
@Parametrization.case(name="custom_deprecated", keywords="custom", lifecycle="deprecated")
def test_matrix_without_marker_is_purged(tmp_path: Path, keywords: str, lifecycle: str) -> None:
    project = _matrix(tmp_path, keywords, lifecycle)

    _purged(project)

    assert _identifiers(project) == {STRS, NEW}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S3
@pytest.mark.parametrize("keywords", ["default", "custom"])
@pytest.mark.parametrize("lifecycle", ["superseded", "deprecated"])
@pytest.mark.parametrize(
    ("verb", "folder"),
    [(1, "src"), (2, "tests"), (3, "tests"), (1, "tests"), (2, "src"), (3, "src")],
    ids=[
        "implements",
        "tests",
        "accepts",
        "implements_not_counted",
        "tests_not_counted",
        "accepts_not_counted",
    ],
)
def test_matrix_with_a_marker_is_refused(
    tmp_path: Path, keywords: str, lifecycle: str, verb: int, folder: str
) -> None:
    project = _matrix(tmp_path, keywords, lifecycle)
    keyword = KEYWORDS[keywords][verb]
    _write(project / folder / "export.py", f"\n\n# {keyword} {OLD}\n")
    now = f"now {NEW}" if lifecycle == "superseded" else "no replacement"

    assert _refused(project) == [f"cannot purge {OLD} ({now}): markers in {folder}/export.py:3"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
@pytest.mark.parametrize("keywords", ["default", "custom"])
def test_matrix_archived_is_kept(tmp_path: Path, keywords: str) -> None:
    project = _matrix(tmp_path, keywords, "archived")
    before = _snapshot(project)

    result = _purged(project)

    assert result.stdout == "No superseded or deprecated requirement to purge.\n"
    assert _snapshot(project) == before


# --- all or nothing -------------------------------------------------------------------------------


def _failing(
    monkeypatch: pytest.MonkeyPatch, function: str, step: str, error: BaseException
) -> None:
    """Make *function* of the purge raise at *step*, after writing half of its file."""
    original = getattr(purge_module, function)

    def fail(name: str, path: Path, data: bytes, *rest: Any) -> None:
        if name != step:
            original(name, path, data, *rest)
            return
        original(name, path, data[: len(data) // 2], *rest)
        raise error

    monkeypatch.setattr(purge_module, function, fail)


def _assert_put_back(project: Path, before: dict[str, bytes | None], result: Result) -> None:
    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert result.stderr.endswith("\nNothing was changed.\n"), result.stderr
    assert _snapshot(project) == before
    assert _temporary(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="settings", function="_write", step="settings")
@Parametrization.case(name="mapping", function="_create", step="mapping")
@Parametrization.case(name="requirement", function="_write", step="requirement")
@Parametrization.case(name="log", function="_write", step="log")
def test_a_failing_write_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, function: str, step: str
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    _failing(monkeypatch, function, step, OSError(f"no room for the {step}"))

    result = _invoke(project, "--yes")

    _assert_put_back(project, before, result)
    assert f"Error: no room for the {step}\n" in result.stderr


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="error", error=OSError("cannot delete"), reason="cannot delete")
@Parametrization.case(name="ctrl_c", error=KeyboardInterrupt(), reason="Interrupted.")
def test_a_failing_deletion_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: BaseException, reason: str
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    remove = purge_module._remove

    def fail(path: Path) -> None:
        if path.stem == GONE:
            raise error
        remove(path)

    monkeypatch.setattr(purge_module, "_remove", fail)

    result = _invoke(project, "--yes")

    _assert_put_back(project, before, result)
    assert result.stderr == f"Error: {reason}\nNothing was changed.\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_failing_trace_check_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    different = Comparison(["a marker was lost"], 1, 6, 3, 3)
    monkeypatch.setattr(move_module, "compare_traces", lambda *_: different)

    result = _invoke(project, "--yes")

    _assert_put_back(project, before, result)
    assert "a marker was lost\n" in result.stderr


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_file_that_cannot_be_put_back_is_named_with_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    put_back = move_module._put_back

    def fail(path: Path, copy: Path) -> None:
        if path.stem == OLD:
            raise PermissionError("held")
        put_back(path, copy)

    def stop(path: Path) -> None:
        if path.stem == GONE:
            raise OSError("cannot delete")
        path.unlink()

    monkeypatch.setattr(move_module, "_put_back", fail)
    monkeypatch.setattr(purge_module, "_remove", stop)

    result = _invoke(project, "--yes")

    assert result.exit_code == 1
    lines = result.stderr.splitlines()
    assert lines[0] == "Error: cannot delete"
    (copy,) = _temporary(project)
    assert lines[1].startswith(f"Restore {_file(OLD)} from {copy}{os.sep}")
    assert Path(lines[1].split(" from ", 1)[1]).is_file()
    assert "Nothing was changed." not in result.stderr
    assert "could not be removed" not in result.stderr


def _assert_held(project: Path, before: dict[str, bytes | None]) -> None:
    result = _invoke(project, "--yes")
    _assert_put_back(project, before, result)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows locks a file that is open")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_an_open_requirement_file_changes_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)

    with open(project / _file(GONE), "rb"):
        _assert_held(project, before)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows keeps a read-only file")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_read_only_requirement_file_changes_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    held = project / _file(GONE)
    held.chmod(stat.S_IREAD)
    try:
        _assert_held(project, before)
        assert not held.stat().st_mode & stat.S_IWRITE
    finally:
        held.chmod(stat.S_IREAD | stat.S_IWRITE)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no folder permissions")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_folder_that_refuses_deletion_changes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    _add(project, "SwRS-DEMO-EXPORT-001", lifecycle="deprecated")
    _generate(project)
    before = _snapshot(project)
    folder = project / "requirements" / "tiers" / "swrs" / "export"
    if os.geteuid() == 0:  # pragma: no cover - permissions do not stop root
        remove = purge_module._remove

        def refuse(path: Path) -> None:
            if path.parent.name == "export":
                raise PermissionError(f"Permission denied: {path}")
            remove(path)

        monkeypatch.setattr(purge_module, "_remove", refuse)
    else:
        folder.chmod(stat.S_IREAD | stat.S_IEXEC)
    try:
        _assert_held(project, before)
    finally:
        folder.chmod(stat.S_IRWXU)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_copies_that_cannot_be_opened_are_no_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    discard = move_module._discard
    calls: list[Path] = []

    def fail_once(backup: Path) -> None:
        calls.append(backup)
        if len(calls) == 1:
            # What ``rmtree`` raises on Linux when it retries to open a folder.
            raise TypeError("open() missing required argument 'flags' (pos 2)")
        discard(backup)

    monkeypatch.setattr(move_module, "_discard", fail_once)

    result = _purged(project)

    assert result.stderr == ""
    assert _temporary(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="success", step=None)
@Parametrization.case(name="failure", step="requirement")
def test_a_folder_of_copies_that_stays_keeps_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, step: str | None
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)

    def cannot_remove(backup: Path) -> None:
        raise PermissionError("held")

    monkeypatch.setattr(move_module, "_discard", cannot_remove)
    if step is not None:
        _failing(monkeypatch, "_write", step, OSError("disk is full"))

    result = _invoke(project, "--yes")

    (folder,) = _temporary(project)
    warning = f"Warning: the folder of copies could not be removed: {folder}\n"
    if step is None:
        assert result.exit_code == 0, result.output
        assert result.stderr == warning
        assert "Purged 3 requirements. Trace check: " in result.stdout
        assert "Run okfreq update-coverage and okfreq lint" in result.stdout
    else:
        assert result.exit_code == 1
        assert result.stdout == ""
        assert result.stderr == f"{warning}Error: disk is full\nNothing was changed.\n"
        assert _snapshot(project) == before


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no folder permissions")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S4
def test_a_closed_folder_of_copies_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    check = purge_module._check

    def close_the_copies(plan: Any, before: dict[str, Any]) -> str:
        summary = check(plan, before)
        for folder in _temporary(project):
            folder.chmod(0)
        return summary

    monkeypatch.setattr(purge_module, "_check", close_the_copies)

    result = _purged(project)

    assert result.stderr == ""
    assert _temporary(project) == []


# --- many retired requirements --------------------------------------------------------------------

_OPENED: list[str] | None = None


def _record_opened(event: str, args: tuple[Any, ...]) -> None:
    if _OPENED is not None and event == "open" and isinstance(args[0], str | os.PathLike):
        _OPENED.append(os.path.normcase(os.path.abspath(os.fsdecode(args[0]))))


sys.addaudithook(_record_opened)


def _opened(project: Path, *args: str) -> dict[str, int]:
    """Return how many times a purge opens each file of the project."""
    global _OPENED
    _OPENED = []
    try:
        result = _invoke(project, *args)
    finally:
        opened, _OPENED = _OPENED, None
    assert result.exit_code == 0, result.output
    inside = os.path.normcase(str(project)) + os.sep
    counts: dict[str, int] = {}
    for path in opened:
        if path.startswith(inside):
            name = path.removeprefix(inside).replace(os.sep, "/")
            counts[name] = counts.get(name, 0) + 1
    return counts


def _large(tmp_path: Path, retired: int) -> Path:
    """Return 1,336 requirements, of which *retired* are superseded or deprecated."""
    project = _bundle(tmp_path)
    _add(project, STRS)
    in_force = [f"SwRS-DEMO-CORE-{number:04d}" for number in range(retired + 1, 1336)]
    for identifier in in_force:
        _add(project, identifier)
    for number in range(1, retired + 1):
        if number % 2:
            _add(project, f"SwRS-DEMO-CORE-{number:04d}", by=in_force[number % len(in_force)])
        else:
            _add(project, f"SwRS-DEMO-CORE-{number:04d}", lifecycle="deprecated")
    _write(project / "src" / "export.py", f"# @implements_req {in_force[0]}\n")
    _write(project / "docs" / "export.md", "Retired: SwRS-DEMO-CORE-0001.\n")
    return project


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_many_retired_requirements_read_each_file_as_often_as_one(tmp_path: Path) -> None:
    one = _large(tmp_path / "one", 1)
    many = _large(tmp_path / "many", 672)

    # A confirmed purge plans and writes, so one run of each counts every read.
    single, bulk = _opened(one, "--yes"), _opened(many, "--yes")

    requirement = re.compile(r"-\d{4}\.md$")
    files = [name for name in single if requirement.search(name)]
    assert len(files) == 1335
    assert {bulk[name] for name in files} <= {single[name] for name in files}
    for name in single:
        if not requirement.search(name) and not name.startswith("requirements/mappings/"):
            assert bulk.get(name) == single[name], name
    assert len(load_requirements(many / "requirements")) == 1336 - 672


# --- what a purge does not see --------------------------------------------------------------------

ANY_CASE = r"(?i)(swrs|strs)-[a-z0-9-]+-\d+"
ANY_CASE_CONFIG = CONFIG.replace("'[A-Za-z][A-Za-z0-9_-]*'", f"'{ANY_CASE}'")


def _cited(result: Result) -> list[str]:
    """Return the lines under ``Cited elsewhere``."""
    lines = result.stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("Cited elsewhere"))
    listed = []
    for line in lines[start + 1 :]:
        if not line.startswith("  "):
            break
        listed.append(line.strip())
    return listed


@Parametrization.autodetect_parameters()
@Parametrization.case(name="preview", extra=[])
@Parametrization.case(name="apply", extra=["--yes"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
def test_a_folder_outside_the_project_is_named_once(tmp_path: Path, extra: list[str]) -> None:
    folders = [(tmp_path / f"unseen-{number}").as_posix() for number in range(4)]
    config = CONFIG.replace(
        "    source_dirs: [src]\n    test_dirs: [tests]\n  export:",
        f"    source_dirs: [src, '{folders[0]}', '{folders[1]}', gone]\n"
        f"    test_dirs: [tests, '{folders[2]}', '{folders[3]}']\n  export:",
    )
    for folder in folders:
        _write(Path(folder) / "old.py", f"# @implements_req {OLD}\n")
    project = _project(tmp_path, config)
    before = _snapshot(project)

    result = _invoke(project, *extra)

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    start = lines.index("Cited elsewhere, not changed: 1")
    assert lines[start - 2 : start] == [
        "Warning: scope core: a folder of source_dirs outside the project is not scanned",
        "Warning: scope core: a folder of test_dirs outside the project is not scanned",
    ]
    assert result.stdout.count("Warning: ") == 2
    assert "unseen-" not in result.output
    if not extra:
        assert _snapshot(project) == before
    for name, data in _snapshot(project).items():
        if data != before.get(name) and data is not None and name != "requirements/config.yml":
            assert b"unseen-" not in data and b"not scanned" not in data, name


@Parametrization.autodetect_parameters()
@Parametrization.case(name="preview", extra=[])
@Parametrization.case(name="apply", extra=["--yes"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
def test_a_purged_id_in_another_letter_case_is_listed(tmp_path: Path, extra: list[str]) -> None:
    project = _project(tmp_path, ANY_CASE_CONFIG)
    files = {
        "src/export.py": f"# @implements_req {OLD.lower()}\n",
        "docs/notes.md": f"Once {OTHER.lower()}.\n",
        # A scanned file that git ignores: only the marker scan reads it.
        "src/build/gen.py": f"# @tests_req {GONE.lower()}#S1\n",
    }
    for name, text in files.items():
        _write(project / name, text)
    _write(project / ".gitignore", "build/\n")
    _git(project, "init")

    result = _invoke(project, *extra)

    assert result.exit_code == 0, result.output
    assert _cited(result) == [
        f"docs/export.md:12: {OLD}",
        f"docs/notes.md:1: {OTHER.lower()}",
        f"src/build/gen.py:1: {GONE.lower()}",
        f"src/export.py:1: {OLD.lower()}",
    ]
    for name, text in files.items():
        assert _text(project, name) == text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S1
def test_the_default_pattern_does_not_list_another_letter_case(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _write(project / "src" / "export.py", f"# @implements_req {OLD.lower()}\n")
    _write(project / "docs" / "notes.md", f"Once {OTHER.lower()}.\n")

    result = _invoke(project)

    assert result.stdout == PREVIEW


def _purged_list(before: str, newline: str) -> tuple[str, str]:
    """Return the file with the list *before* and the same file without X and Y."""
    text = f"---\ntitle: T\nsupersedes:{before}status: s\n---\nBody.\n".replace("\n", newline)
    view = purge_module._universal(text)
    frontmatter, _ = purge_module.extract_frontmatter(view)
    node = YAML(typ="safe", pure=True).compose(frontmatter)
    return text, purge_module._apply(text, purge_module._list_edits(view, node, {_X, _Y}))


# A, B and C stay; X and Y are purged. Each case is a list before and after the purge.
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="first",
    before=f" [\n  {_X}\n  , {_A}\n  , {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="middle",
    before=f" [\n  {_A}\n  , {_X}\n  , {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="middle_commented",
    before=f" [\n  {_A}  # a\n  , {_X}  # x\n  , {_B}  # b\n  ]\n",
    after=f" [\n  {_A}  # a\n  , {_B}  # b\n  ]\n",
)
@Parametrization.case(
    name="two_in_a_row",
    before=f" [\n  {_A}\n  , {_X}  # x\n  , {_Y}\n  , {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="last",
    before=f" [\n  {_A}\n  , {_B}\n  , {_X}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="last_two_commented",
    before=f" [\n  {_A}\n  , {_X}  # x\n  , {_Y}  # y\n  ]\n",
    after=f" [\n  {_A}\n  ]\n",
)
@Parametrization.case(
    name="comma_on_both_sides",
    before=f" [\n  {_A}\n  , {_X},\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="comma_on_both_sides_commented",
    before=f" [\n  {_A}\n  , {_X},  # x\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="comma_on_both_sides_last",
    before=f" [\n  {_A}\n  , {_X},  # x\n  ]\n",
    after=f" [\n  {_A}\n  ]\n",
)
@Parametrization.case(
    name="comment_line_after",
    before=f" [\n  {_A}\n  , {_X},\n  # b\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , # b\n  {_B}\n  ]\n",
)
@Parametrization.case(
    name="blank_line_after",
    before=f" [\n  {_A}\n  , {_X},\n\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="blank_lines_and_a_comment_after",
    before=f" [\n  {_A}\n  , {_X},  # x\n  \n\n  # b\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , # b\n  {_B}\n  ]\n",
)
@Parametrization.case(
    name="two_with_blank_lines_after",
    before=f" [\n  {_A}\n  , {_X},\n\n  {_Y},\n\n  {_B}\n  ]\n",
    after=f" [\n  {_A}\n  , {_B}\n  ]\n",
)
@Parametrization.case(
    name="blank_line_before_the_end",
    before=f" [\n  {_A}\n  , {_X},\n\n  ]\n",
    after=f" [\n  {_A}\n\n  ]\n",
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_a_list_with_leading_commas_keeps_no_comma_alone(before: str, after: str) -> None:
    for newline in ("\n", "\r\n", "\r"):
        _, result = _purged_list(before, newline)

        assert result == f"---\ntitle: T\nsupersedes:{after}status: s\n---\nBody.\n".replace(
            "\n", newline
        )
        data = YAML(typ="safe", pure=True).load(result.split("---")[1])
        assert data["supersedes"] == [item for item in (_A, _B, _C) if item in before]
        assert "," not in [line.strip() for line in result.splitlines()]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-025#S2
def test_a_comma_that_the_author_left_alone_stays() -> None:
    before = f" [\n  {_A}\n  ,\n  {_B}\n  , {_X}\n  ]\n"

    _, result = _purged_list(before, "\n")

    assert f"supersedes: [\n  {_A}\n  ,\n  {_B}\n  ]\n" in result
