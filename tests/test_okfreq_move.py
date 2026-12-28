"""Tests of ``okfreq move``."""

from __future__ import annotations

import codecs
import datetime
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization
from ruamel.yaml import YAML

from okf_schema.okfreq import move as move_module
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    _config_with_retired,
    create_requirement,
    init_requirements,
    load_requirements,
    marker_scan,
    retire_requirement,
    update_coverage,
    validate_requirements,
)
from okf_schema.okfreq.trace_compare import Comparison, read_mapping
from tests.symlink_support import symlink_or_skip

STRS = "StRS-DEMO-CORE-001"
MOVED = "SwRS-DEMO-CORE-004"
CITER = "SwRS-DEMO-CORE-006"
NEW = "SwRS-DEMO-EXPORT-001"
OLD_FILE = f"requirements/tiers/swrs/core/{MOVED}.md"
NEW_FILE = f"requirements/tiers/swrs/export/{NEW}.md"
CITER_FILE = f"requirements/tiers/swrs/core/{CITER}.md"
STRS_FILE = f"requirements/tiers/strs/core/{STRS}.md"
EXEMPTION = "Checked by review, no code carries it."
IMPLEMENTS = "# @implements_req"
TESTS = "# @tests_req"

# ``report_example`` sits on line 31, as in the sample report of the specification.
CONFIG = """version: 1
tiers:
  StRS: {folder: strs, prefix: StRS, derives_from: [], approval_lock: true}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS], approval_lock: true}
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
# Retired IDs are never reused.
retired_ids: []
scopes:
  core: # the first scope
    folder: core
    id_token: DEMO-CORE
    owner_email: alice@example.org
    source_dirs: [src]
    test_dirs: [tests]
  export:
    folder: export
    id_token: DEMO-EXPORT
    owner_email: bob@example.org
    source_dirs: [src]
    test_dirs: [tests]
report_example: SwRS-DEMO-CORE-004
"""

SAMPLE_REPORT = f"""{MOVED} -> {NEW} (scope core -> export, approval kept)
  {OLD_FILE}
  -> {NEW_FILE}
  owner: alice@example.org -> bob@example.org
Requirements that name it: 2
  {STRS_FILE}
  {CITER_FILE} (approved, approval kept)
Markers: 5 in 2 files
  src/export.py: 1
  tests/test_export.py: 4
Cited elsewhere, not changed: 2
  docs/export.md:12: {MOVED}
  requirements/config.yml:31: {MOVED}
"""


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the copies of a move and the search for a repository inside the test folder."""
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _replace(path: Path, old: str, new: str) -> None:
    data = path.read_bytes()
    assert old.encode() in data, old
    path.write_bytes(data.replace(old.encode(), new.encode()))


def _requirement(
    project: Path,
    identifier: str,
    title: str,
    *,
    scope: str = "core",
    lifecycle: str = "proposed",
    fields: str = "",
    body: str = "",
    exempt: bool = False,
) -> Path:
    """Write one requirement by hand, so that every byte of it is known.

    *exempt* is for a SwRS that has no marker in the project.
    """
    tier = identifier.split("-", 1)[0]
    if lifecycle == "approved":
        fields += "approved_by: alice@example.org\napproved_at: '2026-01-02T09:00:00+01:00'\n"
    if tier == "SwRS":
        if "derives_from" not in fields:
            fields += f"derives_from:\n- {STRS}\n"
        fields += f"annotation_exemption: {'true' if exempt else 'false'}\n"
        if exempt:
            fields += f"exemption_reason: {EXEMPTION}\n"
    else:
        fields += "user_need: Rows leave the tool.\n"
    text = (
        f"---\ntype: {tier}\nid: {identifier}\nuuid: {uuid.uuid4()}\ntitle: {title}\n"
        f"description: The tool SHALL {title.lower()}.\nproject: DEMO\nscope: {scope}\n"
        f"req_lifecycle: {lifecycle}\nstatus: {'draft' if lifecycle == 'draft' else 'stable'}\n"
        f"origin: native\ntier: {tier}\n{fields}---\n\n## {title}\n\n{body}"
    )
    path = project / "requirements" / "tiers" / tier.lower() / scope / f"{identifier}.md"
    return _write(path, text)


def _validate(project: Path) -> list[str]:
    return validate_requirements(project / "requirements", check_links=True, project_root=project)


def _generate(project: Path) -> None:
    """Fill the generated fields, Links sections and indexes."""
    root = str(project / "requirements")
    update_coverage(project / "requirements")
    linted = CliRunner().invoke(okfreq, ["lint", root])
    assert linted.exit_code == 0, linted.output


def _project(
    tmp_path: Path,
    *,
    config: str = CONFIG,
    moved: str = "",
    body: str = "",
    generate: bool = True,
) -> Path:
    """Return the project of the sample report: one requirement, its parent and a citer."""
    project = tmp_path / "project"
    init_requirements(project / "requirements")
    _write(project / "requirements" / "config.yml", config)
    _write(
        project / "requirements" / "tiers" / "log.md",
        "# Update Log\n\n## 2026-01-01\n\n- Started.\n",
    )
    _requirement(project, STRS, "Export data", fields="derives_from: []\n")
    _requirement(
        project,
        MOVED,
        "Export rows",
        lifecycle="approved",
        fields=f"derives_from:\n- {STRS}\n{moved}",
        body=body,
    )
    _requirement(
        project,
        CITER,
        "Count rows",
        lifecycle="approved",
        fields=f"derives_from:\n- {STRS}\n",
        body=f"It counts the rows of {MOVED}.\n",
        exempt=True,
    )
    _write(project / "src" / "export.py", f"{IMPLEMENTS} {MOVED}\ndef export():\n    pass\n")
    _write(
        project / "tests" / "test_export.py",
        f"{TESTS} {MOVED}\n{TESTS} {MOVED}#S1\n{TESTS} {MOVED}#S1\n{TESTS} {MOVED}#S2\n",
    )
    _write(project / "docs" / "export.md", "# Export\n" + "\n" * 10 + f"See {MOVED}.\n")
    if generate:
        _generate(project)
    return project


def _invoke(project: Path, *args: str) -> Result:
    return CliRunner().invoke(okfreq, ["move", *args, "--path", str(project / "requirements")])


def _move(project: Path, identifier: str = MOVED, scope: str = "export", *args: str) -> Result:
    return _invoke(project, identifier, "--scope", scope, *args)


def _moved(project: Path, identifier: str = MOVED, scope: str = "export", *args: str) -> Result:
    result = _move(project, identifier, scope, "--yes", *args)
    assert result.exit_code == 0, result.output
    return result


def _snapshot(folder: Path) -> dict[str, bytes | None]:
    """Return every file and folder under *folder*, to compare a project byte for byte."""
    return {
        path.relative_to(folder).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(folder.rglob("*"))
        if ".git" not in path.relative_to(folder).parts
    }


def _text(project: Path, name: str) -> str:
    return (project / name).read_bytes().decode("utf-8")


def _frontmatter(project: Path, identifier: str) -> dict[str, Any]:
    return load_requirements(project / "requirements")[identifier][1]


def _log(project: Path) -> str:
    return _text(project, "requirements/tiers/log.md")


def _entry(project: Path) -> str:
    """Return the log without its line breaks inside entries."""
    return _log(project).replace("\n  ", " ")


def _listed(result: Result) -> list[str]:
    """Return the lines under ``Cited elsewhere``."""
    lines = result.stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("Cited elsewhere"))
    listed = []
    for line in lines[start + 1 :]:
        if not line.startswith("  "):
            break
        listed.append(line.strip())
    return listed


def _marked(result: Result) -> list[str]:
    """Return the lines under ``Requirements that name it``."""
    lines = result.stdout.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith("Requirements that"))
    named = []
    for line in lines[start + 1 :]:
        if not line.startswith("  "):
            break
        named.append(line.strip())
    return named


# --- the preview ----------------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_preview_prints_the_report_and_writes_nothing(tmp_path: Path) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)

    result = _move(project)

    assert result.exit_code == 0, result.output
    assert result.stdout == SAMPLE_REPORT + "Nothing was written. Pass --yes to apply.\n"
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_move_prints_the_report_and_the_result(tmp_path: Path) -> None:
    project = _project(tmp_path)
    today = datetime.date.today().isoformat()

    result = _moved(project)

    assert result.stdout == SAMPLE_REPORT + (
        "Moved 1 requirement. Trace check: OK: 3 requirements before, 3 after, 1 mapped; "
        "files, marker counts and scenario fragments are the same.\n"
        f"Mapping: requirements/mappings/move-{today}-1.yml\n"
        "Run okfreq update-coverage and okfreq lint to refresh generated fields and indexes.\n"
    )
    assert not list((tmp_path / "temporary").iterdir())


# --- one requirement ------------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_moved_file_differs_only_where_it_must(tmp_path: Path) -> None:
    project = _project(tmp_path, moved="x-team: blue # the team\n", body=f"I am {MOVED}.\n")
    old = _text(project, OLD_FILE)

    _moved(project)

    assert not (project / OLD_FILE).exists()
    expected = old.replace(f"id: {MOVED}", f"id: {NEW}").replace("scope: core", "scope: export")
    expected = expected.replace(f"I am {MOVED}.", f"I am {NEW}.")
    expected = expected.replace(
        f"[{STRS}](../../strs/core/{STRS}.md)", f"[{STRS}](../../strs/core/{STRS}.md)"
    )
    assert _text(project, NEW_FILE) == expected
    assert "x-team: blue # the team" in expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_approved_requirements_keep_their_approval(tmp_path: Path) -> None:
    project = _project(tmp_path)

    _moved(project)

    for identifier in (NEW, CITER):
        data = _frontmatter(project, identifier)
        assert data["req_lifecycle"] == "approved"
        assert data["approved_by"] == "alice@example.org"
        assert str(data["approved_at"]) == "2026-01-02T09:00:00+01:00"
    _generate(project)
    assert _validate(project) == []
    assert (
        f"- Moved {MOVED} (Export rows) from scope core to export; it is now {NEW}, "
        "approval kept. Its owner was alice@example.org and is now bob@example.org. "
        f"Also edited, approval kept: {CITER}. The old number is never reused."
    ) in _entry(project)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="derives_from", field="derives_from", value=f"[{MOVED}]")
@Parametrization.case(name="depends_on", field="depends_on", value=f"['{MOVED}']")
@Parametrization.case(name="relates_to", field="relates_to", value=f'["{MOVED}"]')
@Parametrization.case(name="replaced_by", field="replaced_by", value=f"[{MOVED}]")
@Parametrization.case(name="derived_by", field="derived_by", value=f"[{MOVED}]")
@Parametrization.case(name="supersedes", field="supersedes", value=f"[{MOVED}]")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_relation_field_follows(tmp_path: Path, field: str, value: str) -> None:
    project = _project(tmp_path, generate=False)
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", fields=f"{field}: {value}\n")

    _moved(project)

    assert f"{field}: {value.replace(MOVED, NEW)}\n" in other.read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_superseded_by_path_follows(tmp_path: Path) -> None:
    project = _project(tmp_path, generate=False)
    fields = f"superseded_by: /swrs/core/{MOVED}.md\n"
    other = _requirement(
        project, "SwRS-DEMO-CORE-009", "Other", lifecycle="superseded", fields=fields
    )
    relative = _requirement(
        project,
        "SwRS-DEMO-CORE-010",
        "Another",
        lifecycle="superseded",
        fields=f"superseded_by: ./{MOVED}.md\n",
    )

    _moved(project)

    for path in (other, relative):
        assert f"superseded_by: /swrs/export/{NEW}.md\n" in path.read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_relative_superseded_by_of_a_moved_file_gets_the_slash_form(tmp_path: Path) -> None:
    project = _project(tmp_path, generate=False)
    _requirement(
        project,
        "SwRS-DEMO-CORE-009",
        "Old way",
        lifecycle="superseded",
        fields=f"superseded_by: {CITER}.md\n",
    )
    _generate(project)

    _moved(project, "SwRS-DEMO-CORE-009")

    path = project / "requirements/tiers/swrs/export" / f"{NEW}.md"
    assert f"superseded_by: /swrs/core/{CITER}.md\n" in path.read_text(encoding="utf-8")
    _generate(project)
    assert _validate(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_bodies_and_links_follow(tmp_path: Path) -> None:
    body = (
        f"Plain {MOVED}, scenario {MOVED}#S2, longer {MOVED}0 and {MOVED}-x.\n\n"
        f"```text\n{MOVED} and [link]({MOVED}.md)\n```\n\n"
        f"See https://example.org/{MOVED} too.\n\n"
        f"[relative]({MOVED}.md) [root](/swrs/core/{MOVED}.md#export-rows) "
        f"[other]({CITER}.md)\n\n[reference]: {MOVED}.md\n"
    )
    project = _project(tmp_path, generate=False)
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", body=body)

    result = _moved(project)

    text = other.read_text(encoding="utf-8")
    assert f"Plain {NEW}, scenario {NEW}#S2, longer {MOVED}0 and {MOVED}-x." in text
    assert f"```text\n{NEW} and [link]({NEW}.md)\n```" in text
    assert f"https://example.org/{MOVED} too." in text
    assert f"[relative](../export/{NEW}.md) [root](/swrs/export/{NEW}.md#export-rows) " in text
    assert f"[other]({CITER}.md)" in text
    assert f"[reference]: ../export/{NEW}.md" in text
    assert f"requirements/tiers/swrs/core/SwRS-DEMO-CORE-009.md:22: {MOVED}" not in result.stdout
    assert any(line.startswith("requirements/tiers/swrs/core/SwRS-DEMO-CORE-009.md:")
               for line in _listed(result))  # fmt: skip


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_relative_links_of_a_moved_file_still_reach_their_target(tmp_path: Path) -> None:
    body = f"[other]({CITER}.md) [doc](../../../../docs/export.md) [me]({MOVED}.md)\n"
    project = _project(tmp_path, body=body, moved="evidence: ../../../../docs/export.md\n")
    schema = project / "requirements/tiers/_schema/swrs.schema.yaml"
    _replace(
        schema,
        "    annotation_exemption:\n",
        "    evidence:\n      type: string\n      x-okf-link:\n"
        "        resolution: document-relative\n        syntax: plain\n"
        "    annotation_exemption:\n",
    )

    _moved(project)

    text = _text(project, NEW_FILE)
    assert f"[other](../core/{CITER}.md) [doc](../../../../docs/export.md) [me]({NEW}.md)" in text
    assert "evidence: ../../../../docs/export.md\n" in text
    _generate(project)
    assert _validate(project) == []


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="default", implements="@implements_req", tests="@tests_req", accepts="@accepts_req"
)
@Parametrization.case(name="custom", implements="impl:", tests="verifies:", accepts="accepts:")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_markers_follow(tmp_path: Path, implements: str, tests: str, accepts: str) -> None:
    config = (
        CONFIG.replace("'@implements_req'", f"'{implements}'")
        .replace("'@tests_req'", f"'{tests}'")
        .replace("'@accepts_req'", f"'{accepts}'")
    )
    project = _project(tmp_path, config=config, generate=False)
    lines = (
        "# {0} {id}\n  // {1} {id}#S1\n/* {2} {id} */\n<!-- {1} {id}#S1 -->\n"
        "# {0} {id}, {id}\n{1} {id}0\n"
    )
    source = _write(
        project / "src" / "export.py", lines.format(implements, tests, accepts, id=MOVED)
    )
    _write(project / "tests" / "test_export.py", f"# {tests} {MOVED}#S2\n" * 2)
    before = CliRunner().invoke(okfreq, ["trace", str(project / "requirements"), "--json"])
    (tmp_path / "before.json").write_text(before.stdout, encoding="utf-8")

    result = _moved(project)

    assert source.read_text(encoding="utf-8") == (
        f"# {implements} {NEW}\n  // {tests} {NEW}#S1\n/* {accepts} {NEW} */\n"
        f"<!-- {tests} {NEW}#S1 -->\n# {implements} {NEW}, {MOVED}\n{tests} {MOVED}0\n"
    )
    assert "Markers: 7 in 2 files" in result.stdout
    assert f"src/export.py:5: {MOVED}" in _listed(result)
    after = CliRunner().invoke(okfreq, ["trace", str(project / "requirements"), "--json"])
    (tmp_path / "after.json").write_text(after.stdout, encoding="utf-8")
    mapping = next((project / "requirements" / "mappings").iterdir())
    compared = CliRunner().invoke(
        okfreq,
        [
            "trace-compare",
            str(tmp_path / "before.json"),
            str(tmp_path / "after.json"),
            "--mapping",
            str(mapping),
        ],
    )
    assert compared.exit_code == 0, compared.output


# --- the bulk mode --------------------------------------------------------------------------------


def _bulk_project(tmp_path: Path) -> Path:
    project = _project(tmp_path, body=f"It needs {CITER} and SwRS-DEMO-EXPORT-002.\n")
    _requirement(
        project,
        "SwRS-DEMO-EXPORT-002",
        "Send rows",
        scope="export",
        fields=f"derives_from:\n- {STRS}\ndepends_on:\n- {MOVED}\n",
        body=f"It sends what {CITER} counts.\n",
        exempt=True,
    )
    _generate(project)
    return project


def _bulk(project: Path, text: str, *args: str, name: str = "moves.yml") -> Result:
    moves = _write(project / name, text)
    return _invoke(project, "--from", str(moves), *args)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S2
def test_bulk_moves_requirements_that_cite_each_other(tmp_path: Path) -> None:
    project = _bulk_project(tmp_path)

    result = _bulk(
        project,
        f"# reorganisation\n{CITER}: export\nSwRS-DEMO-EXPORT-002: CORE\n{MOVED}: export\n",
        "--yes",
    )

    assert result.exit_code == 0, result.output
    assert "Moved 3 requirements." in result.stdout
    today = datetime.date.today().isoformat()
    mapping = read_mapping(project / "requirements" / "mappings" / f"move-{today}-1.yml")
    assert mapping == {
        CITER: "SwRS-DEMO-EXPORT-003",
        "SwRS-DEMO-EXPORT-002": "SwRS-DEMO-CORE-007",
        MOVED: "SwRS-DEMO-EXPORT-004",
    }
    requirements = load_requirements(project / "requirements")
    assert sorted(requirements) == [
        STRS,
        "SwRS-DEMO-CORE-007",
        "SwRS-DEMO-EXPORT-003",
        "SwRS-DEMO-EXPORT-004",
    ]
    sent = requirements["SwRS-DEMO-CORE-007"]
    assert sent[1]["depends_on"] == ["SwRS-DEMO-EXPORT-004"]
    assert "It sends what SwRS-DEMO-EXPORT-003 counts." in sent[2]
    assert (
        "It needs SwRS-DEMO-EXPORT-003 and SwRS-DEMO-CORE-007."
        in (requirements["SwRS-DEMO-EXPORT-004"][2])
    )
    assert "moves.yml" not in "".join(_listed(result))
    assert "Also edited" not in _entry(project)
    for moved_exempt in ("SwRS-DEMO-EXPORT-003", "SwRS-DEMO-CORE-007"):
        data = requirements[moved_exempt][1]
        assert (data["annotation_exemption"], data["exemption_reason"]) == (True, EXEMPTION)
    _generate(project)
    assert _validate(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_one_bad_entry_stops_the_whole_bulk(tmp_path: Path) -> None:
    project = _bulk_project(tmp_path)
    _write(project / "moves.yml", f"{CITER}: export\nSwRS-NONE-001: export\n{MOVED}: nowhere\n")
    before = _snapshot(project)

    result = _invoke(project, "--from", str(project / "moves.yml"), "--yes")

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "unknown requirement: SwRS-NONE-001\n" in result.stderr
    assert "unknown scope: nowhere; config.yml has: core, export" in result.stderr
    assert _snapshot(project) == before


# --- numbers, retired IDs, mapping, log -----------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_number_follows_the_used_ones_and_the_old_one_is_retired(tmp_path: Path) -> None:
    config = CONFIG.replace("retired_ids: []", "retired_ids: [SwRS-DEMO-EXPORT-007] # history")
    project = _project(tmp_path, config=config)

    result = _move(project)
    assert "-> SwRS-DEMO-EXPORT-008 " in result.stdout
    _moved(project)

    text = _text(project, "requirements/config.yml")
    assert "# Retired IDs are never reused." in text
    assert "core: # the first scope" in text
    assert "SwRS-DEMO-EXPORT-007" in text and MOVED in text
    retire_requirement(project / "requirements", _draft(project, "core", CITER))
    assert _draft(project, "core", CITER) == "SwRS-DEMO-CORE-008"


def _draft(project: Path, scope: str, parent: str) -> str:
    """Create a draft SwRS with ``okfreq new`` and return its ID."""
    return create_requirement(
        project / "requirements",
        "SwRS",
        "Draft",
        "The tool SHALL draft.",
        project="DEMO",
        scope=scope,
        origin="native",
        derives_from=[STRS],
    ).stem


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_each_move_writes_its_own_mapping_file(tmp_path: Path) -> None:
    project = _project(tmp_path)
    today = datetime.date.today().isoformat()
    mappings = project / "requirements" / "mappings"

    _moved(project)
    _moved(project, CITER)

    assert read_mapping(mappings / f"move-{today}-1.yml") == {MOVED: NEW}
    assert read_mapping(mappings / f"move-{today}-2.yml") == {CITER: "SwRS-DEMO-EXPORT-002"}


@Parametrization.autodetect_parameters()
@Parametrization.case(name="json", name_of_file="map.json")
@Parametrization.case(name="yaml", name_of_file="map.txt")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_mapping_goes_where_asked(tmp_path: Path, name_of_file: str) -> None:
    project = _project(tmp_path)
    mapping = tmp_path / "elsewhere" / name_of_file

    result = _moved(project, MOVED, "export", "--mapping", str(mapping))

    assert f"Mapping: {mapping}" in result.stdout.replace("\\\\", "\\")
    assert read_mapping(mapping) == {MOVED: NEW}
    assert mapping.read_bytes().startswith(
        b"{" if name_of_file.endswith("json") else MOVED.encode()
    )
    assert not (project / "requirements" / "mappings").exists()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="heading", log="# Update Log\n\n## {today}\n\n- Before.\n")
@Parametrization.case(name="older_heading", log="# Update Log\n\n## 2026-01-01\n\n- Before.\n")
@Parametrization.case(name="crlf", log="# Update Log\r\n\r\n## {today}\r\n\r\n- Before.\r\n")
@Parametrization.case(name="no_file", log=None)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_log_gains_an_entry_and_keeps_its_lines(tmp_path: Path, log: str | None) -> None:
    project = _project(tmp_path)
    today = datetime.date.today().isoformat()
    path = project / "requirements" / "tiers" / "log.md"
    if log is None:
        path.unlink()
    else:
        _write(path, log.format(today=today))
    before = path.read_bytes().splitlines(keepends=True) if path.exists() else []

    _moved(project)

    after = path.read_bytes().splitlines(keepends=True)
    remaining = iter(after)
    assert all(line in remaining for line in before)
    text = path.read_text(encoding="utf-8")
    assert text.count(f"## {today}") == 1
    assert f"- Moved {MOVED} (Export rows)" in text.split(f"## {today}")[1].split("\n## ")[0]
    assert all(len(line) <= 100 for line in text.splitlines())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_links_of_the_log_are_counted(tmp_path: Path) -> None:
    project = _project(tmp_path)
    path = project / "requirements" / "tiers" / "log.md"
    _write(path, f"# Update Log\n\n## 2026-01-01\n\n- Added [{MOVED}](swrs/core/{MOVED}.md).\n")

    result = _moved(project)

    assert (
        "tiers/log.md keeps 1 link to the old files; okfreq validate reports them as W2 warnings."
    ) in result.stdout
    assert f"- Added [{MOVED}](swrs/core/{MOVED}.md).\n" in _log(project)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_moved_bundle_passes_the_checks(tmp_path: Path) -> None:
    project = _project(tmp_path)
    before = _validate(project)

    _moved(project)
    _generate(project)

    root = project / "requirements"
    assert _validate(project) == before == []
    assert update_coverage(root, check=True) == []
    linted = CliRunner().invoke(okfreq, ["lint", str(root), "--check"])
    assert linted.exit_code == 0, linted.output


# --- citations that are only listed ---------------------------------------------------------------


def _cited_project(folder: Path) -> Path:
    project = _project(folder, generate=False)
    _write(project / "tool.sh", f"echo {MOVED}\necho {MOVED}\n")
    _write(project / "src" / "doc.py", f'"""Implements {MOVED}."""\n')
    _write(project / "src" / "list.py", f"{IMPLEMENTS} {CITER}, {MOVED}\n")
    _write(project / "ignored" / "note.md", f"{MOVED}\n")
    _write(project / "node_modules" / "lib.js", f"{MOVED}\n")
    _write(project / "binary.dat", f"{MOVED}\0")
    _write(project / ".gitignore", "ignored/\nnode_modules/\n")
    _generate(project)
    index = project / "requirements" / "tiers" / "swrs" / "index.md"
    index.write_text(index.read_text(encoding="utf-8") + f"\nMind {MOVED}.\n", encoding="utf-8")
    return project


def _expected_citations(project: Path) -> list[str]:
    index = _text(project, "requirements/tiers/swrs/index.md")
    line = index[: index.index(f"Mind {MOVED}")].count("\n") + 1
    return [
        f"docs/export.md:12: {MOVED}",
        f"requirements/config.yml:31: {MOVED}",
        f"requirements/tiers/swrs/index.md:{line}: {MOVED}",
        f"src/doc.py:1: {MOVED}",
        f"src/list.py:1: {MOVED}",
        f"tool.sh:1: {MOVED}",
        f"tool.sh:2: {MOVED}",
    ]


def _git(folder: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True)  # noqa: S603, S607


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_citations_are_listed_and_left_with_git(tmp_path: Path) -> None:
    project = _cited_project(tmp_path)
    _git(project, "init")
    others = {name: (project / name).read_bytes() for name in ("tool.sh", "src/doc.py")}

    result = _moved(project)

    assert _listed(result) == _expected_citations(project)
    assert {name: (project / name).read_bytes() for name in others} == others


@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_repository", case="no repository")
@Parametrization.case(name="no_git", case="no git")
@Parametrization.case(name="failing_git", case="failing git")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_citations_are_listed_without_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    project = _cited_project(tmp_path)
    if case == "no git":
        monkeypatch.setattr(move_module.shutil, "which", lambda name: None)
    elif case == "failing git":
        _write(project / ".git", "gitdir: nowhere\n")

    result = _move(project)

    assert result.exit_code == 0, result.output
    expected = _expected_citations(project)
    # Without git nothing says that a folder is ignored.
    assert _listed(result) == sorted([*expected, f"ignored/note.md:1: {MOVED}"])


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_citations_stop_at_the_project_folder(tmp_path: Path) -> None:
    repository = tmp_path / "repository"
    project = _project(repository)
    _write(repository / "outside.md", f"{MOVED}\n")
    _git(repository, "init")

    result = _move(project)

    assert _listed(result) == [
        f"docs/export.md:12: {MOVED}",
        f"requirements/config.yml:31: {MOVED}",
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_text_fields_follow_but_external_ones(tmp_path: Path) -> None:
    fields = (
        f"exemption_reason: covered by {MOVED}\nx-notes: ['see {MOVED}#S1', \"{MOVED}\"]\n"
        f"x-map: {{{MOVED}: {MOVED}}}\nexternal_id: {MOVED}\n"
        f"external_url: https://tracker.example.org/{MOVED}\n"
    )
    project = _project(tmp_path, generate=False)
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", fields=fields)
    _replace(other, "description: The tool SHALL other.", f"description: 'Like {MOVED}.'")

    _moved(project)

    text = other.read_text(encoding="utf-8")
    assert f"description: 'Like {NEW}.'" in text
    assert f"exemption_reason: covered by {NEW}\n" in text
    assert f"x-notes: ['see {NEW}#S1', \"{NEW}\"]\n" in text
    assert f"x-map: {{{NEW}: {NEW}}}\n" in text
    assert f"external_id: {MOVED}\n" in text
    assert f"external_url: https://tracker.example.org/{MOVED}\n" in text


@Parametrization.autodetect_parameters()
@Parametrization.case(name="hand_edited_scope", config=CONFIG, scope="export")
@Parametrization.case(
    name="new_id_token",
    config=CONFIG.replace("id_token: DEMO-CORE", "id_token: DEMO-KERNEL"),
    scope="core",
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_an_id_without_the_token_of_its_scope_gets_a_number(
    tmp_path: Path, config: str, scope: str
) -> None:
    project = _project(tmp_path, config=config, generate=False)
    if scope == "export":
        _replace(project / OLD_FILE, "scope: core", "scope: export")

    result = _moved(project, MOVED, scope)

    token = "DEMO-EXPORT" if scope == "export" else "DEMO-KERNEL"
    assert f"{MOVED} -> SwRS-{token}-001 " in result.stdout


# --- owners and approved citers -------------------------------------------------------------------


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="own_owner", own="carol@example.org", lifecycle="approved", config=CONFIG, owners=None
)
@Parametrization.case(
    name="same_owner",
    own=None,
    lifecycle="approved",
    config=CONFIG.replace("bob@example.org", "alice@example.org"),
    owners=None,
)
@Parametrization.case(
    name="not_approved", own=None, lifecycle="proposed", config=CONFIG, owners=None
)
@Parametrization.case(
    name="no_former_owner",
    own=None,
    lifecycle="approved",
    config=CONFIG.replace("    owner_email: alice@example.org\n", ""),
    owners=("no owner", "bob@example.org"),
)
@Parametrization.case(
    name="no_new_owner",
    own=None,
    lifecycle="approved",
    config=CONFIG.replace("    owner_email: bob@example.org\n", ""),
    owners=("alice@example.org", "no owner"),
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_owner_is_named_only_when_it_changes_under_approval(
    tmp_path: Path,
    own: str | None,
    lifecycle: str,
    config: str,
    owners: tuple[str, str] | None,
) -> None:
    project = _project(tmp_path, config=config, generate=False)
    if own:
        _replace(project / OLD_FILE, "tier: SwRS\n", f"tier: SwRS\nowner_email: {own}\n")
    if lifecycle != "approved":
        _replace(project / OLD_FILE, "req_lifecycle: approved", f"req_lifecycle: {lifecycle}")

    result = _moved(project)

    if owners is None:
        assert "owner:" not in result.stdout
        assert "Its owner was" not in _entry(project)
    else:
        assert f"  owner: {owners[0]} -> {owners[1]}\n" in result.stdout
        assert f"Its owner was {owners[0]} and is now {owners[1]}." in _entry(project)
    kept = f"it is now {NEW}{', approval kept' if lifecycle == 'approved' else ''}."
    assert kept in _entry(project)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="relation", fields=f"depends_on:\n- {MOVED}\n", body="", marked=True)
@Parametrization.case(name="text", fields=f"x-note: after {MOVED}\n", body="", marked=True)
@Parametrization.case(name="body", fields="", body=f"After {MOVED}.\n", marked=True)
@Parametrization.case(name="link", fields="", body=f"[it]({MOVED}.md)\n", marked=True)
@Parametrization.case(name="generated", fields=f"derived_by:\n- {MOVED}\n", body="", marked=False)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_an_approved_citer_is_marked(tmp_path: Path, fields: str, body: str, marked: bool) -> None:
    project = _project(tmp_path, generate=False)
    _requirement(
        project, "SwRS-DEMO-CORE-009", "Other", lifecycle="approved", fields=fields, body=body
    )
    _requirement(project, "SwRS-DEMO-CORE-010", "Unapproved", fields=fields, body=body)

    result = _moved(project)

    named = _marked(result)
    suffix = " (approved, approval kept)" if marked else ""
    assert f"requirements/tiers/swrs/core/SwRS-DEMO-CORE-009.md{suffix}" in named
    assert "requirements/tiers/swrs/core/SwRS-DEMO-CORE-010.md" in named
    also = _entry(project).split("Also edited, approval kept: ")[1].split(". The old")[0]
    assert also == (f"{CITER}, SwRS-DEMO-CORE-009" if marked else CITER)


# --- refusals -------------------------------------------------------------------------------------


def _refusal(tmp_path: Path, case: str) -> tuple[Path, list[str], str]:
    """Prepare one refused move; return the project, the arguments and the message."""
    config = CONFIG
    if case == "not lockable":
        config = CONFIG.replace(
            "    id_token: DEMO-EXPORT\n",
            "    id_token: DEMO-EXPORT\n    tiers: {SwRS: {approval_lock: false}}\n",
        )
    if case == "id pattern":
        config = CONFIG.replace("'[A-Za-z][A-Za-z0-9_-]*'", "'[A-Za-z]+-DEMO-CORE-[0-9]+'")
    project = _project(tmp_path, config=config)
    args = [MOVED, "--scope", "export"]
    if case == "unknown id":
        return project, ["SwRS-NONE-001", "--scope", "export"], "unknown requirement: SwRS-NONE-001"
    if case == "unknown scope":
        message = "unknown scope: ui; config.yml has: core, export"
        return project, [MOVED, "--scope", "ui"], message
    if case == "already there":
        return project, [MOVED, "--scope", "Core"], f"{MOVED} is already in scope core."
    if case == "not lockable":
        message = (
            f"{MOVED} is approved, and tier SwRS cannot be approved in scope export "
            "(approval_lock is false). Ask the owner to allow it in config.yml, or keep the "
            "requirement where it is."
        )
        return project, args, message
    if case == "id pattern":
        message = f"{NEW} does not match markers.id_pattern: its markers would not be read."
        return project, args, message
    if case == "marker":
        _write(project / "src" / "a.py", f"{IMPLEMENTS} {NEW}\n")
        _write(project / "tests" / "b.py", f"{TESTS} {NEW}\n")
        message = f"{NEW} is already named by markers in src/a.py, tests/b.py: correct them first."
        return project, args, message
    if case == "target file":
        # A file of another requirement sits where the new one would go.
        other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", scope="export")
        other.rename(other.with_name(f"{NEW}.md"))
        return project, args, f"requirement ID collision: {NEW}"
    if case == "mapping":
        mapping = _write(tmp_path / "map.yml", "{}\n")
        message = f"{mapping} already exists; choose another name."
        return project, [*args, "--mapping", str(mapping)], message
    moves = _write(project / "moves.yml", "{}\n" if case == "empty mapping" else "")
    return project, ["--from", str(moves)], f"{moves} names no requirement to move."


@Parametrization.autodetect_parameters()
@Parametrization.case(name="unknown_id", case="unknown id")
@Parametrization.case(name="unknown_scope", case="unknown scope")
@Parametrization.case(name="already_there", case="already there")
@Parametrization.case(name="not_lockable", case="not lockable")
@Parametrization.case(name="id_pattern", case="id pattern")
@Parametrization.case(name="marker", case="marker")
@Parametrization.case(name="target_file", case="target file")
@Parametrization.case(name="mapping", case="mapping")
@Parametrization.case(name="empty_mapping", case="empty mapping")
@Parametrization.case(name="empty_file", case="empty file")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_refusal(tmp_path: Path, case: str) -> None:
    project, args, message = _refusal(tmp_path, case)
    before = _snapshot(project)

    for extra in ([], ["--yes"]):
        result = _invoke(project, *args, *extra)

        assert result.exit_code == 1, result.output
        assert result.stdout == ""
        assert message in result.stderr.replace("\\\\", "\\")
        assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_a_file_outside_the_project_is_not_changed(tmp_path: Path) -> None:
    project = _project(tmp_path)
    outside = _write(tmp_path / "shared" / "shared.py", f"{IMPLEMENTS} {MOVED}\n")
    symlink_or_skip(project / "src" / "shared.py", outside)
    before = _snapshot(project)

    for extra in ([], ["--yes"]):
        result = _move(project, MOVED, "export", *extra)

        assert result.exit_code == 1, result.output
        assert "src/shared.py leaves the project; it is not changed." in result.stderr
        assert _snapshot(project) == before


@Parametrization.autodetect_parameters()
@Parametrization.case(name="neither", args=[])
@Parametrization.case(name="id_only", args=[MOVED])
@Parametrization.case(name="scope_only", args=["--scope", "export"])
@Parametrization.case(name="id_and_from", args=[MOVED, "--from", "moves.yml"])
@Parametrization.case(name="scope_and_from", args=["--scope", "export", "--from", "moves.yml"])
@Parametrization.case(name="missing_file", args=["--from", "none.yml"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_usage_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, args: list[str]) -> None:
    project = _project(tmp_path, generate=False)
    _write(project / "moves.yml", f"{MOVED}: export\n")
    monkeypatch.chdir(project)
    before = _snapshot(project)

    result = _invoke(project, *args, "--yes")

    assert result.exit_code == 2, result.output
    assert result.stdout == ""
    assert _snapshot(project) == before


_UNREADABLE_JSON = "cannot be read as JSON: "
_UNREADABLE_YAML = "cannot be read as YAML: "
_SHAPE = "is not a mapping of requirement ID to scope."
_VALUE = f": {MOVED} must map to the name of one scope."
_TWICE = f": {MOVED} is there twice."


@Parametrization.autodetect_parameters()
@Parametrization.case(name="broken_json", name_="m.json", data=b"{", message=_UNREADABLE_JSON)
@Parametrization.case(name="broken_yaml", name_="m.yml", data=b"a: [", message=_UNREADABLE_YAML)
@Parametrization.case(
    name="bytes_json", name_="m.json", data=b"\xff\xfe\x00", message=_UNREADABLE_JSON
)
@Parametrization.case(name="bytes_yaml", name_="m.yml", data=b"a: \xff", message=_UNREADABLE_YAML)
@Parametrization.case(name="list_json", name_="m.json", data=b"[1]", message=_SHAPE)
@Parametrization.case(name="list_yaml", name_="m.yml", data=b"- a\n", message=_SHAPE)
@Parametrization.case(name="text_json", name_="m.json", data=b'"a"', message=_SHAPE)
@Parametrization.case(name="text_yaml", name_="m.yml", data=b"a\n", message=_SHAPE)
@Parametrization.case(name="null_json", name_="m.json", data=b"null", message=_SHAPE)
@Parametrization.case(name="documents", name_="m.yml", data=b"a: b\n---\nc: d\n", message="")
@Parametrization.case(
    name="null_value_json", name_="m.json", data=f'{{"{MOVED}": null}}'.encode(), message=_VALUE
)
@Parametrization.case(
    name="null_value_yaml", name_="m.yml", data=f"{MOVED}:\n".encode(), message=_VALUE
)
@Parametrization.case(
    name="number_json", name_="m.json", data=f'{{"{MOVED}": 1}}'.encode(), message=_VALUE
)
@Parametrization.case(
    name="list_value_yaml", name_="m.yml", data=f"{MOVED}: [export]\n".encode(), message=_VALUE
)
@Parametrization.case(
    name="nested_json",
    name_="m.json",
    data=f'{{"{MOVED}": {{"a": "b"}}}}'.encode(),
    message=_VALUE,
)
@Parametrization.case(
    name="number_key",
    name_="m.yml",
    data=b"1: export\n",
    message=": the ID 1 must be a text; put it in quotes.",
)
@Parametrization.case(
    name="twice_json",
    name_="m.json",
    data=f'{{"{MOVED}": "export", "{MOVED}": "export"}}'.encode(),
    message=_TWICE,
)
@Parametrization.case(
    name="twice_yaml",
    name_="m.yml",
    data=f"{MOVED}: export\n{MOVED}: core\n".encode(),
    message=_TWICE,
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_unusable_bulk_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name_: str, data: bytes, message: str
) -> None:
    project = _project(tmp_path, generate=False)
    (project / name_).write_bytes(data)
    monkeypatch.chdir(project)
    before = _snapshot(project)

    for extra in ([], ["--yes"]):
        result = _invoke(project, "--from", name_, *extra)

        assert result.exit_code == 2, result.output
        assert result.stdout == ""
        errors = result.stderr.splitlines()
        assert len(errors) == 1, result.stderr
        assert errors[0].startswith(f"Error: {name_}")
        assert message in errors[0]
        assert "Traceback" not in result.stderr
        assert _snapshot(project) == before


# --- all or nothing -------------------------------------------------------------------------------


def _failing(
    monkeypatch: pytest.MonkeyPatch,
    function: str,
    step: str | None,
    error: BaseException,
) -> None:
    """Make one writing function of the move fail, at one step, after doing its work."""
    original: Callable[..., None] = getattr(move_module, function)

    def fail(*args: Any) -> None:
        original(*args)
        if step is None or args[0] == step:
            raise error

    monkeypatch.setattr(move_module, function, fail)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="settings", function="_write", step="settings")
@Parametrization.case(name="new_file", function="_create", step="new")
@Parametrization.case(name="other_requirement", function="_write", step="requirement")
@Parametrization.case(name="source", function="_write", step="source")
@Parametrization.case(name="removal", function="_remove", step=None)
@Parametrization.case(name="log", function="_write", step="log")
@Parametrization.case(name="mapping", function="_create", step="mapping")
@Parametrization.case(name="projection", function="_write", step="projection")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_failed_write_leaves_the_project_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, function: str, step: str | None
) -> None:
    project = _project(tmp_path)
    if step == "projection":
        # A citer whose Links section names the moved requirement is projected again.
        _requirement(project, "SwRS-DEMO-CORE-009", "Other", fields=f"depends_on:\n- {MOVED}\n")
        _generate(project)
    before = _snapshot(project)
    _failing(monkeypatch, function, step, OSError("disk is full"))

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert result.stdout == ""
    assert "disk is full\nNothing was changed.\n" in result.stderr
    assert _snapshot(project) == before
    assert not list((tmp_path / "temporary").iterdir())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_an_interrupted_move_leaves_the_project_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    _failing(monkeypatch, "_write", "source", KeyboardInterrupt())

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Interrupted.\nNothing was changed.\n" in result.stderr
    assert _snapshot(project) == before
    assert not list((tmp_path / "temporary").iterdir())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_failed_trace_check_leaves_the_project_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    original = move_module._write

    def lose_a_marker(step: str, path: Path, data: bytes) -> None:
        if path.name == "export.py":
            data = b""
        original(step, path, data)

    monkeypatch.setattr(move_module, "_write", lose_a_marker)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert f"{MOVED}" in result.stderr and "src/export.py" in result.stderr
    assert "Nothing was changed." in result.stderr
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_an_old_id_still_in_the_bundle_fails_the_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    old = (project / OLD_FILE).read_bytes()

    def keep(path: Path) -> None:
        # A copy of its own: the same UUID twice would stop the check before this message.
        path.write_bytes(old.replace(b"uuid: ", b"x-former-uuid: ").replace(
            b"\ntitle:", f"\nuuid: {uuid.uuid4()}\ntitle:".encode()
        ))  # fmt: skip

    monkeypatch.setattr(move_module, "_remove", keep)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert f"{MOVED} is still a requirement of the bundle.\n" in result.stderr
    assert "Nothing was changed." in result.stderr
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_difference_of_the_comparison_is_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    monkeypatch.setattr(
        move_module,
        "compare_traces",
        lambda *args: Comparison(["SwRS-X-001: one difference"], 1, 1, 1, 1),
    )

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert (
        "SwRS-X-001: one difference\n1 difference in 1 requirement.\nNothing was changed."
        in result.stderr
    )
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_file_that_cannot_be_put_back_is_named_with_its_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    original = move_module._put_back

    def refuse(path: Path, copy: Path) -> None:
        if path.name == "export.py":
            raise PermissionError("locked")
        original(path, copy)

    monkeypatch.setattr(move_module, "_put_back", refuse)
    _failing(monkeypatch, "_write", "log", OSError("disk is full"))

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Nothing was changed." not in result.stderr
    # These copies are kept on purpose: the folder is not one that could not be removed.
    assert "could not be removed" not in result.stderr
    line = next(line for line in result.stderr.splitlines() if line.startswith("Restore "))
    assert line.startswith("Restore src/export.py from ")
    copy = Path(line.removeprefix("Restore src/export.py from ").replace("\\\\", "\\"))
    assert copy.read_bytes() == before["src/export.py"]
    after = _snapshot(project)
    assert {name for name in {*before, *after} if before.get(name) != after.get(name)} == {
        "src/export.py"
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_created_file_that_cannot_be_deleted_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    original = Path.unlink

    def refuse(path: Path, missing_ok: bool = False) -> None:
        if path.name == f"{NEW}.md":
            raise PermissionError("locked")
        original(path, missing_ok=missing_ok)

    _failing(monkeypatch, "_write", "source", OSError("disk is full"))
    monkeypatch.setattr(Path, "unlink", refuse)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert f"Delete {NEW_FILE}\n" in result.stderr
    assert (project / OLD_FILE).is_file()


# --- read-only files ------------------------------------------------------------------------------


def _read_only(path: Path) -> None:
    """Make *path* read-only for real: ``attrib +R`` on Windows, no write permission elsewhere."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("root writes a read-only file")
    path.chmod(stat.S_IMODE(path.stat().st_mode) & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _modes(folder: Path) -> dict[str, int]:
    return {
        path.relative_to(folder).as_posix(): stat.S_IMODE(path.stat().st_mode)
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


@Parametrization.autodetect_parameters()
@Parametrization.case(name="source", locked="src/export.py")
@Parametrization.case(name="settings", locked="requirements/config.yml")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_read_only_file_leaves_the_project_unchanged(tmp_path: Path, locked: str) -> None:
    project = _project(tmp_path)
    _read_only(project / locked)
    before, modes = _snapshot(project), _modes(project)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Nothing was changed.\n" in result.stderr
    assert _snapshot(project) == before
    assert _modes(project) == modes
    assert not list((tmp_path / "temporary").iterdir())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_read_only_moved_requirement(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _read_only(project / OLD_FILE)
    before, modes = _snapshot(project), _modes(project)

    result = _move(project, MOVED, "export", "--yes")

    if sys.platform == "win32":  # Windows refuses to delete a read-only file
        assert result.exit_code == 1, result.output
        assert "Nothing was changed.\n" in result.stderr
        assert _snapshot(project) == before
        assert _modes(project) == modes
    else:
        assert result.exit_code == 0, result.output
        assert not (project / OLD_FILE).exists()
        assert _modes(project)[NEW_FILE] == modes[OLD_FILE]
    assert not list((tmp_path / "temporary").iterdir())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_removed_read_only_file_comes_back_read_only(tmp_path: Path) -> None:
    """Windows stops at the removal; elsewhere the log stops the move after it."""
    project = _project(tmp_path)
    _read_only(project / OLD_FILE)
    _read_only(project / "requirements" / "tiers" / "log.md")
    before, modes = _snapshot(project), _modes(project)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Nothing was changed.\n" in result.stderr
    assert _snapshot(project) == before
    assert _modes(project) == modes
    assert not list((tmp_path / "temporary").iterdir())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_the_rollback_restores_and_deletes_read_only_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Files the move wrote and created turn read-only, then its next write is refused."""
    project = _project(tmp_path)
    before, modes = _snapshot(project), _modes(project)
    log = project / "requirements" / "tiers" / "log.md"
    original = move_module._write

    def lock(step: str, path: Path, data: bytes) -> None:
        original(step, path, data)
        if path.name == "export.py":
            for locked in (path, project / NEW_FILE, log):
                _read_only(locked)

    monkeypatch.setattr(move_module, "_write", lock)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Nothing was changed.\n" in result.stderr
    assert _snapshot(project) == before
    log.chmod(modes["requirements/tiers/log.md"])  # locked here, never written by the move
    assert _modes(project) == modes
    assert not list((tmp_path / "temporary").iterdir())


# --- what a source file keeps ---------------------------------------------------------------------


@Parametrization.autodetect_parameters()
@Parametrization.case(name="lf", data=b"# {m} {id}\nx = 1\n")
@Parametrization.case(name="crlf", data=b"# {m} {id}\r\nx = 1\r\n")
@Parametrization.case(name="mixed", data=b"x = 0\r\n# {m} {id}\n# {m} {id}\rx = 1\r\n")
@Parametrization.case(name="bom", data=codecs.BOM_UTF8 + b"# head\r\n# {m} {id}\r\nx = 1")
@Parametrization.case(name="not_utf8", data=b"# caf\xe9\n# {m} {id} caf\xe9\n")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_source_file_keeps_its_bytes(tmp_path: Path, data: bytes) -> None:
    project = _project(tmp_path, generate=False)
    data = data.replace(b"{m}", b"@implements_req")
    source = project / "src" / "export.py"
    source.write_bytes(data.replace(b"{id}", MOVED.encode()))

    _moved(project)

    assert source.read_bytes() == data.replace(b"{id}", NEW.encode())


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_requirement_files_keep_their_line_endings(tmp_path: Path) -> None:
    project = _project(tmp_path)
    for path in (project / "requirements").rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))

    _moved(project)

    for name in (NEW_FILE, CITER_FILE, STRS_FILE, "requirements/config.yml"):
        data = (project / name).read_bytes()
        assert data.count(b"\n") == data.count(b"\r\n"), name
    log = (project / "requirements" / "tiers" / "log.md").read_bytes()
    assert log.count(b"\n") == log.count(b"\r\n")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no executable bit")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_source_file_keeps_its_mode(tmp_path: Path) -> None:
    project = _project(tmp_path)
    source = project / "src" / "export.py"
    source.chmod(0o755)

    _moved(project)

    assert stat.S_IMODE(source.stat().st_mode) == 0o755


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_linked_source_file_stays_a_link(tmp_path: Path) -> None:
    project = _project(tmp_path, generate=False)
    target = _write(project / "lib" / "shared.py", f"{IMPLEMENTS} {MOVED}\n")
    link = project / "src" / "shared.py"
    symlink_or_skip(link, target)

    result = _moved(project)

    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == f"{IMPLEMENTS} {NEW}\n"
    assert "shared.py" not in "".join(_listed(result))


def test_marker_scan_reads_the_fixture(tmp_path: Path) -> None:
    """The fixture holds the five markers of the sample report."""
    counts = marker_scan(_project(tmp_path) / "requirements")["marker_counts"]
    assert shutil.which("git") is not None
    assert set(counts[MOVED]["tests"]["files"]) == {"tests/test_export.py"}
    assert json.dumps(counts)
    assert os.sep


@Parametrization.autodetect_parameters()
@Parametrization.case(name="preview", extra=[])
@Parametrization.case(name="apply", extra=["--yes"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_a_link_leaving_the_bundle_is_refused_with_2(tmp_path: Path, extra: list[str]) -> None:
    project = _project(tmp_path)
    outside = _write(tmp_path / "outside" / "note.md", "Outside.\n")
    symlink_or_skip(project / "requirements" / "tiers" / "note.md", outside)
    before = _snapshot(project)

    result = _move(project, MOVED, "export", *extra)

    assert result.exit_code == 2, result.output
    assert "Concept path is outside the bundle" in result.stderr
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_an_unsupported_id_policy_is_refused_with_1(tmp_path: Path) -> None:
    project = _project(tmp_path)
    _replace(
        project / "requirements" / "config.yml",
        "id_policy: scope-prefix-sequence",
        "id_policy: random",
    )
    before = _snapshot(project)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "Error: unsupported id_policy: random" in result.stderr
    assert _snapshot(project) == before


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="flow",
    before="retired_ids: [A-1] # history\n",
    after="retired_ids: [A-1, B-1, B-2] # history\n",
)
@Parametrization.case(
    name="flow_over_lines",
    before="retired_ids: [\n  A-1,\n]\n",
    after="retired_ids: [\n  A-1, B-1, B-2,\n]\n",
)
@Parametrization.case(name="empty", before="retired_ids: []\n", after="retired_ids: [B-1, B-2]\n")
@Parametrization.case(
    name="block",
    before="retired_ids:\n  - A-1 # first\nafter: true\n",
    after="retired_ids:\n  - A-1 # first\n  - B-1\n  - B-2\nafter: true\n",
)
@Parametrization.case(name="null", before="retired_ids: null\n", after="retired_ids: [B-1, B-2]\n")
@Parametrization.case(
    name="no_value",
    before="retired_ids: # none yet\n",
    after="retired_ids: [B-1, B-2] # none yet\n",
)
@Parametrization.case(name="no_key", before="", after="retired_ids:\n- B-1\n- B-2\n")
def test_retiring_ids_keeps_every_other_line_of_the_config(
    tmp_path: Path, before: str, after: str
) -> None:
    """``config.yml`` gains the IDs; long values and flow lists are not folded again.

    @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
    """
    head = (
        "# owners\n"
        "tiers: {SwRS: {folder: swrs, prefix: SwRS-DEMO, derives_from: [StRS], "
        "approval_lock: false, owner_email: owner@example.invalid}}\n"
        f"description: '{'long ' * 30}text'\n"
    )
    (tmp_path / "config.yml").write_text(head + before, encoding="utf-8")

    assert _config_with_retired(tmp_path, ["B-1", "B-2"]) == head + after


# --- prose, escapes and layouts that look like something else ------------------------------------

ENDINGS = {"lf": "\n", "crlf": "\r\n", "cr": "\r"}


def _end_lines_with(project: Path, ending: str) -> None:
    """Give every file of the bundle the line ending *ending*."""
    for path in (project / "requirements").rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\n", ending.encode()))


@Parametrization.autodetect_parameters()
@Parametrization.case(name="lf", ending="lf")
@Parametrization.case(name="crlf", ending="crlf")
@Parametrization.case(name="cr_only", ending="cr")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_prose_that_looks_like_a_link_is_not_one(tmp_path: Path, ending: str) -> None:
    prose = (
        "[Note]: values are rounded\n\n"
        "[TODO]: {id} needs review\n\n"
        "[Done]: {id}\n\n"
        "[Seen]: <{id}> by the team\n\n"
        "[Status]: deprecated\n\n"
        "[Version]: 1.0\n\n"
        '[Quote]: "nothing to link"\n\n'
        "[Open]: notes.md are still missing\n\n"
        "A paragraph that runs on\n[See]: docs/later.md\n\n"
        "[Ask](the owner of {id}) first, or [{id}]({id}).\n\n"
        "```text\n[Log]: started {id}\n```\n\n"
        "    [Code]: indented {id}\n"
    )
    project = _project(tmp_path, body=prose.format(id=MOVED))
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", body=prose.format(id=MOVED))
    _end_lines_with(project, ENDINGS[ending])

    _moved(project)

    expected = prose.format(id=NEW).replace("\n", ENDINGS[ending]).encode()
    assert expected in (project / NEW_FILE).read_bytes()
    assert expected in other.read_bytes()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="lf", ending="lf")
@Parametrization.case(name="crlf", ending="crlf")
@Parametrization.case(name="cr_only", ending="cr")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_every_kind_of_link_of_a_moved_file_is_computed_again(tmp_path: Path, ending: str) -> None:
    links = (
        "## Links of mine\n[a]: {to}{c}.md \"A title\"\n[b]: <{to}{c}.md> 'B'\n"
        "[c]:\t{to}{c}.md\n  (C on its own line)\n[d]: {to}missing.md\n"
        "[e]: {to}LICENCE\n\n[f](<{to}{c}.md> \"F\") [g]({to}{c}.md 'G') [h]({to}gone)\n"
    )
    project = _project(tmp_path, body=links.format(to="", c=CITER))
    _write(project / "requirements/tiers/swrs/core/LICENCE", "Free.\n")
    _end_lines_with(project, ENDINGS[ending])

    _moved(project)

    expected = links.format(to="../core/", c=CITER).replace("\n", ENDINGS[ending])
    assert expected.encode() in (project / NEW_FILE).read_bytes()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_link_to_a_file_that_stays_keeps_its_name(tmp_path: Path) -> None:
    picture = f"../../../../docs/{MOVED}.png"
    body = f"![shot]({picture}) and ![lost](../../../../docs/lost/{MOVED}.png)\n"
    project = _project(tmp_path, generate=False)
    _write(project / "docs" / f"{MOVED}.png", "image")
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", body=body)

    result = _moved(project)

    text = other.read_text(encoding="utf-8")
    assert f"![shot]({picture})" in text
    assert f"![lost](../../../../docs/lost/{NEW}.png)" in text
    assert f"requirements/tiers/swrs/core/SwRS-DEMO-CORE-009.md:20: {MOVED}" in _listed(result)


# Every escape of a YAML double-quoted scalar that ends in a letter, a digit or ``_``.
ESCAPES = [rf"\{mark}" for mark in "0abtnvfreNLP_"] + [r"\x0A", r"\u000a", r"\U0000000a"]


@Parametrization.autodetect_parameters()
@Parametrization.case(name="lf", ending="lf")
@Parametrization.case(name="cr_only", ending="cr")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_an_id_after_a_yaml_escape_is_whole(tmp_path: Path, ending: str) -> None:
    fields = "".join(f'x-{index}: "a{mark}{{id}}{mark}"\n' for index, mark in enumerate(ESCAPES))
    fields += 'x-hex: "\\x20{id}"\nx-url: "https://example.org/a\\n{id}"\n'
    # An escaped backslash, a joined line and an escaped digit make a longer word.
    kept = f'y-1: "a\\\\n{MOVED}"\ny-2: "a\\\n  {MOVED}"\ny-3: "{MOVED}\\x30"\n'
    project = _project(tmp_path, generate=False)
    other = _requirement(
        project, "SwRS-DEMO-CORE-009", "Other", fields=fields.format(id=MOVED) + kept
    )
    _end_lines_with(project, ENDINGS[ending])

    result = _moved(project)

    data = other.read_bytes()
    assert fields.format(id=NEW).replace("\n", ENDINGS[ending]).encode() in data
    assert kept.replace("\n", ENDINGS[ending]).encode() in data
    assert any("SwRS-DEMO-CORE-009.md" in line for line in _marked(result))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_an_id_after_an_escape_in_code_follows_and_elsewhere_is_listed(tmp_path: Path) -> None:
    code = '```python\nprint("\\n{id}\\t{id}", "\\u000a{id}")\n```\n\nOr `"\\r{id}"`.\n'
    kept = f"`C:\\\\n{MOVED}` and a\\n{MOVED} in prose.\n"
    project = _project(tmp_path, generate=False)
    other = _requirement(project, "SwRS-DEMO-CORE-009", "Other", body=code.format(id=MOVED) + kept)
    script = f'echo "\\t{MOVED}"\necho "\\x0a{MOVED}"\necho x{MOVED}\n'
    _write(project / "tool.sh", script)

    result = _moved(project)

    assert code.format(id=NEW) + kept in other.read_text(encoding="utf-8")
    listed = _listed(result)
    assert [line for line in listed if line.startswith("tool.sh")] == [
        f"tool.sh:1: {MOVED}",
        f"tool.sh:2: {MOVED}",
    ]
    assert sum("SwRS-DEMO-CORE-009.md" in line for line in listed) == 1


@Parametrization.autodetect_parameters()
@Parametrization.case(name="folded_stripped", header=">-")
@Parametrization.case(name="literal_stripped", header="|-")
@Parametrization.case(name="indented", header="|2-")
@Parametrization.case(name="commented", header=">- # where it went")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_path_in_a_block_scalar_follows(tmp_path: Path, header: str) -> None:
    project = _project(tmp_path, generate=False)
    fields = f"superseded_by: {header}\n  /swrs/core/{MOVED}.md\nx-after: true\n"
    citer = _requirement(
        project, "SwRS-DEMO-CORE-009", "Other", lifecycle="superseded", fields=fields
    )
    moved = _requirement(
        project,
        "SwRS-DEMO-CORE-010",
        "Another",
        lifecycle="superseded",
        fields=f"superseded_by: {header}\n  {CITER}.md\n",
    )
    _replace(moved, "scope: core\n", f"scope: {header}\n  core\n")
    _generate(project)

    _moved(project)
    _moved(project, "SwRS-DEMO-CORE-010")

    expected = f"superseded_by: {header}\n  /swrs/export/{NEW}.md\nx-after: true\n"
    assert expected in citer.read_text(encoding="utf-8")
    text = _text(project, "requirements/tiers/swrs/export/SwRS-DEMO-EXPORT-002.md")
    assert f"scope: {header}\n  export\n" in text
    assert f"superseded_by: {header}\n  /swrs/core/{CITER}.md\n" in text
    _generate(project)
    assert _validate(project) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_bundle_with_cr_only_line_endings_moves(tmp_path: Path) -> None:
    project = _project(tmp_path, body=f"I am {MOVED}.\n")
    _replace(project / STRS_FILE, "description:", "x-note: kept\ndescription:")
    _replace(project / OLD_FILE, "scope: core\n", "")
    _end_lines_with(project, "\r")

    _moved(project)

    assert f"I am {NEW}.".encode() in (project / NEW_FILE).read_bytes()
    assert b"\rscope: export\r---\r" in (project / NEW_FILE).read_bytes()
    for name in (NEW_FILE, CITER_FILE, STRS_FILE, "requirements/config.yml"):
        assert b"\n" not in (project / name).read_bytes(), name
    assert b"\n" not in (project / "requirements/tiers/log.md").read_bytes()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="before_the_marker", data=b"\xff{comment} {m} {id}\n")
@Parametrization.case(name="alone_before", data=b"\xe9{m} {id}#S1\n")
@Parametrization.case(name="after_the_comment", data=b"{comment} \x80 {m} {id}\r\n")
@Parametrization.case(name="after_the_keyword", data=b"{comment} {m} \xc3{id}\n")
@Parametrization.case(name="before_the_scenario", data=b"{comment} {m} {id}\xfe#S1\n")
@Parametrization.case(name="at_the_line_end", data=b"x = 1 \xe2\x82\r{comment} {m} {id}\r")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_marker_next_to_a_byte_that_is_not_utf8_follows(tmp_path: Path, data: bytes) -> None:
    project = _project(tmp_path, generate=False)
    data = data.replace(b"{comment}", b"#").replace(b"{m}", b"@tests_req")
    source = project / "tests" / "test_bytes.py"
    source.write_bytes(data.replace(b"{id}", MOVED.encode()))

    result = _moved(project)

    assert source.read_bytes() == data.replace(b"{id}", NEW.encode())
    assert "tests/test_bytes.py: 1" in result.stdout


@Parametrization.autodetect_parameters()
@Parametrization.case(name="literal_at_the_end", value="retired_ids:\n  - |-\n    A-1")
@Parametrization.case(name="literal_with_a_break", value="retired_ids:\n  - |-\n    A-1\n")
@Parametrization.case(name="kept_at_the_end", value="retired_ids:\n  - |+\n    A-1")
@Parametrization.case(name="folded_before_a_key", value="retired_ids:\n  - >-\n    A-1\nz: 1\n")
@Parametrization.case(name="kept_before_a_key", value="retired_ids:\n- |+\n  A-1\n\nz: 1\n")
@Parametrization.case(name="key_without_colon", value="? retired_ids\n")
@Parametrization.case(name="key_without_colon_then_key", value="? retired_ids\nz: 1\n")
@Parametrization.case(name="complex_key", value="? retired_ids\n: [A-1]\n")
@Parametrization.case(name="alias", value="x: &r [A-1]\nretired_ids: *r\n")
@Parametrization.case(name="tagged_null", value="retired_ids: !!null ''\n")
@Parametrization.case(name="document_end", value="z: 1\n...\n")
def test_retiring_ids_reads_every_shape_of_the_list(tmp_path: Path, value: str) -> None:
    """Every shape gains the IDs, and every other setting keeps its value.

    @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
    """
    reader = YAML(typ="safe", pure=True)
    (tmp_path / "config.yml").write_text("tiers: {}\n" + value, encoding="utf-8")
    expected = reader.load("tiers: {}\n" + value)
    former = [item.rstrip("\n") for item in expected.get("retired_ids") or []]

    result = _config_with_retired(tmp_path, ["B-1", "B-2"])

    assert result is not None
    loaded = reader.load(result)
    assert [item.rstrip("\n") for item in loaded.pop("retired_ids")] == [*former, "B-1", "B-2"]
    expected.pop("retired_ids", None)
    # "x" is the list that an alias shares with "retired_ids": it gains the IDs too.
    loaded.pop("x", None)
    expected.pop("x", None)
    assert loaded == expected


# --- empty scopes and the folder of copies -------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S4
def test_an_empty_scopes_key_is_refused_without_a_traceback(tmp_path: Path) -> None:
    project = _project(tmp_path)
    config = project / "requirements" / "config.yml"
    head, tail = CONFIG.split("scopes:\n", 1)
    _write(config, f"{head}scopes:\nreport_example:{tail.split('report_example:', 1)[1]}")
    before = _snapshot(project)

    result = _move(project, MOVED, "export")

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == "Error: unknown scope: export; config.yml has: none\n"
    assert _snapshot(project) == before


def _cannot_remove(backup: Path) -> None:
    raise PermissionError("held")


def _leaves(backup: Path) -> None:
    """End without raising and remove nothing, as ``rmtree`` does when its retry fails."""


def _copies_warning(tmp_path: Path) -> str:
    (folder,) = (tmp_path / "temporary").iterdir()
    return f"Warning: the folder of copies could not be removed: {folder}\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="removal_raises", removal=_cannot_remove)
@Parametrization.case(name="removal_leaves_the_folder", removal=_leaves)
def test_a_folder_of_copies_that_stays_keeps_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, removal: Callable[[Path], None]
) -> None:
    control = _moved(_project(tmp_path / "control"))
    project = _project(tmp_path)
    monkeypatch.setattr(move_module, "_discard", removal)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 0, result.output
    assert result.stdout == control.stdout
    assert result.stderr == _copies_warning(tmp_path)
    assert (project / NEW_FILE).is_file()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_folder_of_copies_that_stays_keeps_the_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    before = _snapshot(project)
    monkeypatch.setattr(move_module, "_discard", _cannot_remove)
    _failing(monkeypatch, "_write", "requirement", OSError("disk is full"))

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1
    assert result.stdout == ""
    assert result.stderr == (
        f"{_copies_warning(tmp_path)}Error: disk is full\nNothing was changed.\n"
    )
    assert _snapshot(project) == before


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no folder permissions")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_closed_folder_of_copies_is_removed_without_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    check = move_module._check

    def close_the_copies(plan: Any, before: dict[str, Any]) -> str:
        summary = check(plan, before)
        for folder in (tmp_path / "temporary").iterdir():
            folder.chmod(0)
        return summary

    monkeypatch.setattr(move_module, "_check", close_the_copies)

    result = _moved(project)

    assert result.stderr == ""
    assert not list((tmp_path / "temporary").iterdir())


# --- what a move does not see or rewrite ----------------------------------------------------------

ANY_CASE = r"(?i)(swrs|strs)-[a-z0-9-]+-\d+"
LOWER = MOVED.lower()


def _outside(scope: str, key: str) -> str:
    return f"Warning: scope {scope}: a folder of {key} outside the project is not scanned"


def _by_hand(result: Result) -> list[str]:
    """Return the lines under ``Link definitions to check by hand``, checking their count."""
    lines = result.stdout.splitlines()
    for index, line in enumerate(lines):
        if line.startswith("Link definitions to check by hand: "):
            listed = []
            for entry in lines[index + 1 :]:
                if not entry.startswith("  "):
                    break
                listed.append(entry.strip())
            assert line == f"Link definitions to check by hand: {len(listed)}"
            return listed
    return []


def _any_case_project(tmp_path: Path) -> Path:
    """Return the sample project with an ``id_pattern`` that reads IDs in any letter case."""
    config = CONFIG.replace("'[A-Za-z][A-Za-z0-9_-]*'", f"'{ANY_CASE}'")
    assert config != CONFIG
    return _project(tmp_path, config=config)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="preview", extra=[])
@Parametrization.case(name="apply", extra=["--yes"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_a_folder_outside_the_project_is_named_once(tmp_path: Path, extra: list[str]) -> None:
    folders = [(tmp_path / f"unseen-{number}").as_posix() for number in range(4)]
    config = CONFIG.replace(
        "    source_dirs: [src]\n    test_dirs: [tests]\n  export:",
        f"    source_dirs: [src, '{folders[0]}', '{folders[1]}', gone]\n"
        f"    test_dirs: [tests, '{folders[2]}', '{folders[3]}']\n  export:",
    )
    for folder in folders:
        _write(Path(folder) / "old.py", f"{IMPLEMENTS} {MOVED}\n")
    project = _project(tmp_path, config=config)
    before = _snapshot(project)

    result = _move(project, MOVED, "export", *extra)

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    start = lines.index("Markers: 5 in 2 files")
    assert lines[start + 3 : start + 6] == [
        _outside("core", "source_dirs"),
        _outside("core", "test_dirs"),
        "Cited elsewhere, not changed: 2",
    ]
    assert result.stdout.count("Warning: ") == 2
    assert "unseen-" not in result.output
    after = _snapshot(project)
    # config.yml names the folders already: only its retired IDs differ.
    settings = before.pop("requirements/config.yml")
    assert settings is not None
    written = after.pop("requirements/config.yml")
    if extra:
        settings = settings.replace(b"retired_ids: []", f"retired_ids: [{MOVED}]".encode())
    assert written == settings
    for name, data in after.items():
        if data != before.get(name):
            assert data is None or (b"unseen-" not in data and b"not scanned" not in data), name
    for folder in folders:
        assert (Path(folder) / "old.py").read_text(encoding="utf-8").endswith(f"{MOVED}\n")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_marker_in_another_letter_case_follows(tmp_path: Path) -> None:
    project = _any_case_project(tmp_path)
    tests = project / "tests" / "test_export.py"
    tests.write_bytes(tests.read_bytes() + f"{TESTS} {LOWER}#S1  # kept\r\n".encode())
    _write(project / "docs" / "notes.md", f"# Notes\n\nSee {LOWER}.\n")
    _replace(project / CITER_FILE, f"rows of {MOVED}.\n", f"rows of {MOVED}.\nAlso {LOWER}.\n")
    markers = tests.read_bytes()
    citer = _text(project, CITER_FILE)
    line = citer.split("\n").index(f"Also {LOWER}.") + 1

    preview = _move(project)
    result = _moved(project)

    for output in (preview, result):
        assert "Markers: 6 in 2 files\n  src/export.py: 1\n  tests/test_export.py: 5\n" in (
            output.stdout
        )
        assert f"{CITER_FILE}:{line}: {LOWER}" in _listed(output)
        assert f"docs/notes.md:3: {LOWER}" in _listed(output)
    assert "Trace check: " in result.stdout
    assert tests.read_bytes() == markers.replace(MOVED.encode(), NEW.encode()).replace(
        LOWER.encode(), NEW.encode()
    )
    assert f"Also {LOWER}.\n" in _text(project, CITER_FILE)
    assert _text(project, "docs/notes.md") == f"# Notes\n\nSee {LOWER}.\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_an_id_that_names_another_requirement_exactly_is_that_one(tmp_path: Path) -> None:
    project = _any_case_project(tmp_path)
    # Another scope folder: some file systems do not tell the two file names apart.
    _requirement(project, LOWER, "Twin rows", scope="export", exempt=True)
    tests = project / "tests" / "test_export.py"
    tests.write_bytes(tests.read_bytes() + f"{TESTS} {LOWER}\n".encode())
    _write(project / "docs" / "notes.md", f"See {LOWER}.\n")

    result = _moved(project)

    assert "Markers: 5 in 2 files\n" in result.stdout
    assert f"{TESTS} {LOWER}\n" in _text(project, "tests/test_export.py")
    assert not [entry for entry in _listed(result) if entry.endswith(LOWER)]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S5
def test_a_lost_marker_fails_the_check_with_markers_of_another_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _any_case_project(tmp_path)
    tests = project / "tests" / "test_export.py"
    tests.write_bytes(tests.read_bytes() + f"{TESTS} {LOWER}#S3\n".encode())
    before = _snapshot(project)
    original = move_module._write

    def lose_a_marker(step: str, path: Path, data: bytes) -> None:
        if path.name == "export.py":
            data = b""
        original(step, path, data)

    monkeypatch.setattr(move_module, "_write", lose_a_marker)

    result = _move(project, MOVED, "export", "--yes")

    assert result.exit_code == 1, result.output
    assert "src/export.py" in result.stderr
    assert "Nothing was changed." in result.stderr
    assert _snapshot(project) == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_the_default_pattern_keeps_the_letter_case_apart(tmp_path: Path) -> None:
    project = _project(tmp_path)
    tests = project / "tests" / "test_export.py"
    tests.write_bytes(tests.read_bytes() + f"{TESTS} {LOWER}\n".encode())
    _write(project / "docs" / "notes.md", f"See {LOWER}.\n")

    result = _moved(project)

    assert "Markers: 5 in 2 files\n" in result.stdout
    assert f"{TESTS} {LOWER}\n" in _text(project, "tests/test_export.py")
    assert not [entry for entry in _listed(result) if LOWER in entry]


def _followed(project: Path, scope: str) -> None:
    _replace(
        project / "requirements" / "config.yml",
        f"    folder: {scope}\n",
        f"    folder: {scope}\n    follows: {{name: DO-178C}}\n",
    )


DEVIATION = "known_deviation: Rows are not reviewed.\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_a_w008_that_the_move_adds_is_announced(tmp_path: Path) -> None:
    project = _project(tmp_path, moved=DEVIATION)
    _followed(project, "core")
    assert not [line for line in _validate(project) if line.startswith("W008 ")]

    preview = _move(project)
    result = _moved(project)

    found = [line for line in _validate(project) if line.startswith("W008 ")]
    assert len(found) == 1
    for output in (preview, result):
        lines = output.stdout.splitlines()
        (warning,) = [line for line in lines if line.startswith("W008 ")]
        assert warning.startswith(f"W008 {NEW_FILE}: {NEW} has a known_deviation")
        assert warning.split(".md: ")[1] == found[0].split(".md: ")[1]
        assert lines[lines.index(warning) + 1] == "Cited elsewhere, not changed: 2"


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="target_follows", followed=["core", "export"], moved=DEVIATION, retired=False
)
@Parametrization.case(name="source_followed_none", followed=[], moved=DEVIATION, retired=False)
@Parametrization.case(name="retired", followed=["core"], moved=DEVIATION, retired=True)
@Parametrization.case(name="no_deviation", followed=["core"], moved="", retired=False)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_a_move_that_adds_no_w008_announces_none(
    tmp_path: Path, followed: list[str], moved: str, retired: bool
) -> None:
    project = _project(tmp_path, moved=moved)
    for scope in followed:
        _followed(project, scope)
    if retired:
        _replace(project / OLD_FILE, "req_lifecycle: approved", "req_lifecycle: deprecated")

    preview = _move(project)
    result = _moved(project)

    assert "W008" not in preview.output + result.output


@Parametrization.autodetect_parameters()
@Parametrization.case(name="next_line", place="[a]:\n{to}\n", listed=False)
@Parametrization.case(name="in_a_quote", place="> [a]: {to}\n", listed=False)
@Parametrization.case(name="on_a_list_marker", place="- [a]: {to}\n", listed=False)
@Parametrization.case(name="in_a_list_item", place="- item\n\n    [a]: {to}\n", listed=False)
@Parametrization.case(name="after_a_comment", place="<!--\nnote\n-->\n[a]: {to}\n", listed=False)
@Parametrization.case(name="after_indented_code", place="    code\n[a]: {to}\n", listed=False)
@Parametrization.case(
    name="after_one_of_these", place="- [w]: https://x.org\n[a]: {to}\n", listed=False
)
@Parametrization.case(name="after_a_tab", place=">\t[a]: {to}\n", listed=True)
@Parametrization.case(
    name="indented_after_another", place="[w]: https://x.org\n    [a]: {to}\n", listed=True
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_definition_in_an_unusual_place_is_computed_or_listed(
    tmp_path: Path, place: str, listed: bool
) -> None:
    """A path is computed again, but after a tab or indented after another definition."""
    # A link of the moved file to a file that stays, and a link to the moved file.
    out = f"{CITER}.md"
    into = f"{MOVED}.md"
    project = _project(tmp_path, body=place.format(to=out))
    citer = project / CITER_FILE
    citer.write_bytes(citer.read_bytes() + b"\n" + place.format(to=into).encode())
    lines = {
        NEW_FILE: _text(project, OLD_FILE).split("\n").index(_line_with(place, out)) + 1,
        CITER_FILE: _text(project, CITER_FILE).split("\n").index(_line_with(place, into)) + 1,
    }

    preview = _move(project)
    result = _moved(project)

    if listed:
        expected = sorted(
            [f"{NEW_FILE}:{lines[NEW_FILE]}: {out}", f"{CITER_FILE}:{lines[CITER_FILE]}: {into}"]
        )
        assert _by_hand(preview) == _by_hand(result) == expected
        return
    assert "Link definitions" not in preview.output + result.output
    outward = f"../core/{CITER}.md"
    inward = f"../export/{NEW}.md"
    assert place.format(to=outward) in _text(project, NEW_FILE)
    assert place.format(to=inward) in _text(project, CITER_FILE)
    assert ((project / NEW_FILE).parent / outward).is_file()
    assert (citer.parent / inward).is_file()


def _line_with(place: str, destination: str) -> str:
    return next(line for line in place.format(to=destination).split("\n") if destination in line)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="in_a_label", place="[a\tb]: {to}\n", listed=False)
@Parametrization.case(name="on_a_later_label_line", place="[a\n2.\tb]: {to}\nAfter\n", listed=False)
@Parametrization.case(name="indented_label_line", place="[a\n\tb]: {to}\nAfter\n", listed=False)
@Parametrization.case(name="indented_destination", place="[a]:\n\t{to}\nAfter\n", listed=False)
@Parametrization.case(name="after_the_colon", place="[a]:\t{to}\t'T'\n", listed=False)
@Parametrization.case(name="quoted_label_line", place="> [a\n>\t2.\tb]: {to}\n", listed=False)
@Parametrization.case(name="quoted_destination", place="> [a]:\n>\t{to}\n", listed=False)
@Parametrization.case(name="listed_label_line", place="- [a\n\t2.\tb]: {to}\n", listed=False)
@Parametrization.case(name="listed_destination", place="1. [a]:\n\t{to}\n", listed=False)
@Parametrization.case(name="before_a_quote", place=">\t[a]: {to}\n", listed=True)
@Parametrization.case(name="before_a_list_item", place="-\t[a]: {to}\n", listed=True)
@Parametrization.case(name="before_the_definition", place="- item\n\n\t[a]: {to}\n", listed=True)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_tab_never_shifts_what_a_move_writes(tmp_path: Path, place: str, listed: bool) -> None:
    """Each file holds its old text, with the path computed again or listed, in every ending."""
    out = f"{CITER}.md"
    outward = f"../core/{CITER}.md"
    for ending in ENDINGS.values():
        project = _project(
            tmp_path / str(len(ending)) / str(ord(ending[0])), body=place.format(to=out)
        )
        _end_lines_with(project, ending)

        result = _moved(project)

        kept = place.format(to=out if listed else outward)
        assert kept.replace("\n", ending).encode() in (project / NEW_FILE).read_bytes()
        if listed:
            (entry,) = _by_hand(result)
            assert entry.endswith(f": {out}")
        else:
            assert "Link definitions" not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_span_that_is_not_the_destination_is_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = f"> [a]: {CITER}.md\n"
    project = _project(tmp_path, body=body)
    found = move_module._block_definitions

    def shifted(text: str) -> Iterator[tuple[int, int, int, str, bool]]:
        for position, start, end, destination, sure in found(text):
            yield position, start + 1, end + 1, destination, sure

    monkeypatch.setattr(move_module, "_block_definitions", shifted)

    result = _moved(project)

    assert body in _text(project, NEW_FILE)
    (entry,) = _by_hand(result)
    assert entry.endswith(f": {CITER}.md")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_link_inside_a_destination_is_rewritten_alone(tmp_path: Path) -> None:
    project = _project(tmp_path, body=f"> [a]: x/]({CITER}.md)\n")

    result = _moved(project)

    assert f"> [a]: x/](../core/{CITER}.md)\n" in _text(project, NEW_FILE)
    (entry,) = _by_hand(result)
    assert entry.endswith(f": x/]({CITER}.md)")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_contiguous_definitions_are_read_once(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    followed = move_module._continued

    def counted(line: str, containers: Sequence[int | None]) -> tuple[int, int]:
        calls.append(line)
        return followed(line, containers)

    monkeypatch.setattr(move_module, "_continued", counted)
    body = "".join(f"[a{number}]: x{number}.md\n" for number in range(500))

    definitions = list(move_module._block_definitions(body))

    assert [destination for *_, destination, _ in definitions] == [
        f"x{number}.md" for number in range(500)
    ]
    assert len(calls) <= 3 * len(definitions)  # once to follow the blocks, once to read


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="brackets_in_a_quote", first="> [u]: https://x.org/<id>\n> ", listed=False
)
@Parametrization.case(
    name="brackets_on_a_list_marker", first="- [u]: https://x.org/<id>\n  ", listed=False
)
@Parametrization.case(
    name="brackets_at_the_margin", first="[u]: https://x.org/<id>\n", listed=False
)
@Parametrization.case(
    name="parentheses_in_a_quote", first="> [u]: https://x.org/a(b(c))\n> ", listed=False
)
@Parametrization.case(
    name="parentheses_on_a_list_marker", first="- [u]: https://x.org/a(b(c))\n  ", listed=False
)
@Parametrization.case(
    name="parentheses_at_the_margin", first="[u]: https://x.org/a(b(c))\n", listed=False
)
@Parametrization.case(
    name="brackets_before_a_tab", first="> [u]: https://x.org/<id>\n>\t", listed=True
)
@Parametrization.case(
    name="parentheses_before_an_indent", first="[u]: https://x.org/a(b(c))\n    ", listed=True
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_a_definition_does_not_hide_the_one_after_it(
    tmp_path: Path, first: str, listed: bool
) -> None:
    project = _project(tmp_path, body=f"{first}[a]: {CITER}.md\n")

    result = _moved(project)

    if listed:
        (entry,) = _by_hand(result)
        assert entry.startswith(f"{NEW_FILE}:")
        assert entry.endswith(f": {CITER}.md")
    else:
        assert f"{first}[a]: ../core/{CITER}.md\n" in _text(project, NEW_FILE)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_indented_code_after_an_empty_item_keeps_its_path(tmp_path: Path) -> None:
    body = f"-\n\n    [a]: ../core/{CITER}.md\n"
    project = _project(tmp_path, body=body)

    result = _moved(project)

    assert "Link definitions" not in result.output
    assert body in _text(project, NEW_FILE)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S3
def test_text_that_stays_text_is_not_listed(tmp_path: Path) -> None:
    prose = (
        "> [Note]: values are rounded\n\n"
        "- [Status]: deprecated\n\n"
        f"Running paragraph\n> quoted\n[See]: docs/later.md\n{CITER}.md\n\n"
        f"```\n> [a]: {CITER}.md\n```\n\n"
        f"- item\n\n  ```\n  [b]: {CITER}.md\n  ```\n\n"
        f"Text `[c]:\n{CITER}.md` here.\n"
    )
    project = _project(tmp_path, body=prose)

    result = _move(project)

    assert result.exit_code == 0, result.output
    assert "Link definitions" not in result.output


@Parametrization.autodetect_parameters()
@Parametrization.case(name="two_quotes", body="> > [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="quote_in_a_list", body="1. > [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="quote_next_line", body="> [a]:\n> x.md 'T'\n", found=["x.md"])
@Parametrization.case(name="lazy_next_line", body="> [a]:\nx.md\n", found=["x.md"])
@Parametrization.case(name="angle", body="- [a]: <my x.md>\n", found=["my x.md"])
@Parametrization.case(name="after_a_heading", body="# H\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="after_a_setext_heading", body="H\n===\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="after_a_break", body="***\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="after_a_fence", body="```\ny\n```\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="fence_left_with_a_quote", body="> ```\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="html_to_a_blank", body="<div>\n\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="after_a_tag", body="<em>\n\n[a]: x.md\n", found=["x.md"])
@Parametrization.case(name="second_item", body="- one\n- [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="nested_item", body="- one\n  - [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="after_an_empty_item", body="-\n  [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="item_after_text", body="text\n- [a]: x.md\n", found=["x.md"])
@Parametrization.case(name="in_a_paragraph", body="text\n[a]: x.md\n", found=[])
@Parametrization.case(name="number_after_text", body="text\n2. [a]: x.md\n", found=[])
@Parametrization.case(name="lazy_line_of_a_quote", body="> text\n[a]: x.md\n", found=[])
@Parametrization.case(name="in_a_fence", body="~~~\n[a]: x.md\n~~~\n", found=[])
@Parametrization.case(name="in_a_quoted_fence", body="> ```\n> [a]: x.md\n", found=[])
@Parametrization.case(name="in_a_comment", body="<!--\n[a]: x.md\n-->\n", found=[])
@Parametrization.case(name="in_a_block_tag", body="<div>\n[a]: x.md\n", found=[])
@Parametrization.case(name="in_a_tag", body="<em>\n[a]: x.md\n", found=[])
@Parametrization.case(name="indented_code", body="    [a]: x.md\n", found=[])
@Parametrization.case(name="code_in_an_item", body="-\n\n      [a]: x.md\n", found=[])
@Parametrization.case(name="code_after_an_empty_item", body="-\n\n    [a]: x.md\n", found=[])
@Parametrization.case(
    name="code_after_an_empty_quoted_item", body="> -\n>\n>     [a]: x.md\n", found=[]
)
@Parametrization.case(
    name="after_an_empty_item_and_a_blank", body="-\n\n  [a]: x.md\n", found=["x.md"]
)
@Parametrization.case(
    name="after_nested_parentheses",
    body="> [u]: a(b(c)).md\n> [a]: x.md\n",
    found=["a(b(c)).md", "x.md"],
)
@Parametrization.case(
    name="after_brackets_in_a_url",
    body="- [u]: http://x/<id>\n  [a]: x.md\n",
    found=["http://x/<id>", "x.md"],
)
@Parametrization.case(name="arrow_as_destination", body="[a]:\n-->\n", found=["-->"])
@Parametrization.case(name="open_parenthesis", body="> [a]: x((y).md\n", found=[])
@Parametrization.case(name="closing_parenthesis", body="> [a]: x).md\n", found=[])
@Parametrization.case(
    name="underline_after_a_label", body="> [a]:\n> ===\n> [b]: y.md\n", found=["y.md"]
)
@Parametrization.case(name="underline_in_a_label", body="- [a\n  -\n  b]: x.md\n", found=[])
@Parametrization.case(name="footnote", body="[^a]: x.md\n", found=[])
@Parametrization.case(name="blank_label", body="[ ]: x.md\n", found=[])
@Parametrization.case(name="words_after", body="> [a]: x.md and more\n", found=[])
@Parametrization.case(name="backticks_are_no_fence", body="[a\n```a`b\n]: x.md\n", found=["x.md"])
@Parametrization.case(name="lazy_backticks", body="> [a]:\n```a`b\n", found=["```a`b"])
@Parametrization.case(name="tildes_are_a_fence", body="[a\n~~~a`b\n]: x.md\n", found=[])
@Parametrization.case(
    name="after_a_lazy_tag", body="> text\n<x-tag>\n- [a]: x.md\n", found=["x.md"]
)
@Parametrization.case(name="lazy_line_after_a_tag", body="> text\n<x-tag>\n[a]: x.md\n", found=[])
@Parametrization.case(name="tab_in_a_label", body="[a\n2.\tb]: x.md\nAfter\n", found=["x.md"])
@Parametrization.case(name="tabs_in_a_quote", body="> [a\n>\t2.\tb]:\n>\t\tx.md\n", found=["x.md"])
# @tests_req SwRS-OKFSCHEMA-OKFREQ-022#S1
def test_definitions_are_found_where_commonmark_reads_them(body: str, found: list[str]) -> None:
    for text in (body.replace("\n", ending) for ending in ENDINGS.values()):
        definitions = list(move_module._block_definitions(text))

        assert [destination for _, _, _, destination, _ in definitions] == found
        assert all(text[start:end] == value for _, start, end, value, _ in definitions)
