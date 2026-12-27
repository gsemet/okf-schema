"""Tests for the standalone okfreq skill-installation command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    create_requirement,
    init_requirements,
    load_config,
    marker_scan,
    project_path,
    validate_requirements,
)
from okf_schema.skill_installer import SKILL_FAMILIES
from tests.scope_support import write_markers, write_scopes
from tests.symlink_support import junction_or_skip
from tests.test_okfreq_acceptance_paths import (
    _edit_config,
    _new,
    _set_fields,
    _set_mode,
    make_project,
)


def test_install_skills_help_matches_shared_destination_contract() -> None:
    """okfreq install-skills exposes the common destination selectors."""
    runner = CliRunner()
    result = runner.invoke(okfreq, ["install-skills", "--help"])

    assert result.exit_code == 0
    assert "DESTINATION" in result.output
    for option in ("--agent-copilot", "--local-copilot", "--local-agents"):
        assert option in result.output
    assert "--force" not in result.output


def test_install_skills_installs_only_requirements_family(tmp_path: Path) -> None:
    """okfreq install-skills installs the base and companion requirements skills."""
    runner = CliRunner()
    destination = tmp_path / "skills"

    result = runner.invoke(okfreq, ["install-skills", str(destination)])

    assert result.exit_code == 0, result.output
    assert result.output.startswith(f"Destination: {destination.resolve()}\n")
    assert [line.split(": ")[-1] for line in result.output.splitlines()[1:]] == list(
        SKILL_FAMILIES["okfreq"]
    )
    for skill in SKILL_FAMILIES["okfreq"]:
        assert (destination / skill / "SKILL.md").is_file()
    assert not (destination / "okfkb" / "SKILL.md").exists()


def test_install_skills_local_copilot_selector_resolves_from_working_directory(
    tmp_path: Path,
) -> None:
    """The local Copilot selector uses the command working directory."""
    runner = CliRunner()

    with runner.isolated_filesystem(temp_dir=tmp_path) as working_directory:
        result = runner.invoke(okfreq, ["install-skills", "--local-copilot"])

    assert result.exit_code == 0, result.output
    assert (Path(working_directory) / ".github" / "skills" / "okfreq" / "SKILL.md").is_file()


def test_install_skills_relative_destination_resolves_from_working_directory(
    tmp_path: Path,
) -> None:
    """An explicit relative destination is resolved from the command directory."""
    runner = CliRunner()

    with runner.isolated_filesystem(temp_dir=tmp_path) as working_directory:
        result = runner.invoke(okfreq, ["install-skills", "vendor/skills"])

    destination = Path(working_directory) / "vendor" / "skills"
    assert result.exit_code == 0, result.output
    assert f"Destination: {destination}" in result.output
    assert (destination / "okfreq" / "SKILL.md").is_file()


def test_install_skills_agent_copilot_selector_matches_default(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """The explicit global selector targets the same location as the default."""
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    runner = CliRunner()

    result = runner.invoke(okfreq, ["install-skills", "--agent-copilot"])

    destination = home / ".copilot" / "skills"
    assert result.exit_code == 0, result.output
    assert (destination / "okfreq" / "SKILL.md").is_file()


# ---------------------------------------------------------------- scope titles and descriptions
def _bundle_with(tmp_path: Path, scopes: str, *, requirement_scope: str | None = None) -> Path:
    """Return a bundle whose ``scopes`` block is ``scopes``, with one requirement or none."""
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    write_scopes(root, scopes)
    if requirement_scope is not None:
        create_requirement(
            root,
            "StRS",
            "Report export",
            "A user SHALL be able to export a report.",
            project="demo",
            scope=requirement_scope,
            origin="native",
        )
    return root


def _run(*args: str, expected: int = 0) -> str:
    result = CliRunner().invoke(okfreq, list(args))
    assert result.exit_code == expected, result.output
    return result.output


W005_PLAIN = "W005 config.yml: scopes.payments is described but no requirement has this scope"
PAYMENTS = "scopes:\n  payments: {title: Payments, source_dirs: [src], test_dirs: [tests]}\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
@pytest.mark.parametrize("command", ["lint", "validate"])
def test_w005_names_a_described_scope_no_requirement_has(tmp_path: Path, command: str) -> None:
    root = _bundle_with(tmp_path, PAYMENTS, requirement_scope="billing")
    output = _run(command, str(root))
    assert f"\n{W005_PLAIN}\n" in f"\n{output}"
    assert "correct the letter case" not in output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
@pytest.mark.parametrize("command", ["lint", "validate"])
def test_w005_names_the_scope_written_in_another_letter_case(tmp_path: Path, command: str) -> None:
    root = _bundle_with(tmp_path, PAYMENTS, requirement_scope="billing")
    _set_fields(next(root.rglob("StRS-billing-001.md")), scope="Payments")
    output = _run(command, str(root))
    assert f"{W005_PLAIN}; requirements use Payments: correct the letter case" in output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_w005_lists_several_other_letter_cases_in_natural_order(tmp_path: Path) -> None:
    root = _bundle_with(tmp_path, PAYMENTS, requirement_scope="billing")
    create_requirement(
        root, "StRS", "Pay", "A user can pay.", project="demo", scope="billing", origin="native"
    )
    _set_fields(next(root.rglob("StRS-billing-001.md")), scope="PAYMENTS")
    _set_fields(next(root.rglob("StRS-billing-002.md")), scope="Payments")
    output = _run("validate", str(root))
    assert f"{W005_PLAIN}; requirements use PAYMENTS, Payments: correct the letter case" in output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
@pytest.mark.parametrize("command", ["lint", "validate"])
def test_w005_is_silent_while_the_bundle_has_no_requirement(tmp_path: Path, command: str) -> None:
    root = _bundle_with(tmp_path, PAYMENTS)
    assert "W005" not in _run(command, str(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_w005_never_fails_the_check_of_an_otherwise_clean_bundle(tmp_path: Path) -> None:
    root = _bundle_with(tmp_path, PAYMENTS, requirement_scope="billing")
    _run("lint", str(root))  # writes the navigation and the projections
    assert W005_PLAIN in _run("lint", str(root), "--check")
    assert json.loads(_run("validate", str(root), "--json"))["errors"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_w005_counts_a_requirement_of_any_lifecycle(tmp_path: Path) -> None:
    root = _bundle_with(tmp_path, PAYMENTS, requirement_scope="payments")
    _set_fields(next(root.rglob("StRS-payments-001.md")), req_lifecycle="deprecated")
    assert "W005" not in _run("validate", str(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_a_fresh_project_gets_no_new_finding_and_its_config_text_is_unchanged(
    tmp_path: Path,
) -> None:
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    text = (root / "config.yml").read_text(encoding="utf-8")
    assert "title:" not in text and "description:" not in text and "apart:" not in text
    assert validate_requirements(root) == []
    assert "0 errors, 0 warnings" in _run("validate", str(root))
    _run("lint", str(root))
    _run("lint", str(root), "--check")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_a_scope_that_is_not_described_gives_no_finding(tmp_path: Path) -> None:
    scopes = (
        "scopes:\n  payments: {source_dirs: [src], test_dirs: [tests]}\n  extra: {apart: false}\n"
    )
    for scope in (None, "billing"):
        root = _bundle_with(tmp_path / str(scope), scopes, requirement_scope=scope)
        assert [f for f in validate_requirements(root) if "scopes." in f] == []


WRONG_VALUES = [
    ("title: ''", "title", "title must be a non-empty text"),
    ("title: '   '", "title", "title must be a non-empty text"),
    ("title: 12", "title", "title must be a non-empty text"),
    ("description: ''", "description", "description must be a non-empty text"),
    ("description: [a, b]", "description", "description must be a non-empty text"),
    ("apart: yes please", "apart", "apart must be true or false"),
    ("apart: 1", "apart", "apart must be true or false"),
]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S6
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
@pytest.mark.parametrize(("entry", "key", "message"), WRONG_VALUES)
@pytest.mark.parametrize("command", ["lint", "validate"])
@pytest.mark.parametrize("with_requirement", [False, True])
def test_a_wrong_scope_value_is_an_error_with_or_without_requirements(
    tmp_path: Path, entry: str, key: str, message: str, command: str, with_requirement: bool
) -> None:
    scopes = f"scopes:\n  payments: {{{entry}, source_dirs: [src], test_dirs: [tests]}}\n"
    root = _bundle_with(
        tmp_path, scopes, requirement_scope="payments" if with_requirement else None
    )
    output = _run(command, str(root), expected=1)
    assert f"config.yml: scopes.payments.{message}" in output
    assert key in message


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S6
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_a_null_value_is_absent_and_a_wrong_value_is_not_described(tmp_path: Path) -> None:
    root = _bundle_with(
        tmp_path,
        "scopes:\n  payments: {title: null, description: null, apart: null, source_dirs: [src]}\n",
        requirement_scope="payments",
    )
    assert validate_requirements(root) == [
        f for f in validate_requirements(root) if f.startswith("W") and "W005" not in f
    ]
    other = _bundle_with(
        tmp_path / "wrong", "scopes:\n  payments: {title: ''}\n", requirement_scope="billing"
    )
    findings = validate_requirements(other)
    assert findings == ["config.yml: scopes.payments.title must be a non-empty text"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_lint_check_passes_on_this_repository_with_no_w005() -> None:
    root = Path(__file__).resolve().parent.parent / "requirements"
    output = _run("lint", str(root), "--check")
    assert "W005" not in output
    assert "W005" not in _run("validate", str(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S6
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S6
def test_a_wrong_scope_value_is_a_plain_error_not_a_boundary_one(tmp_path: Path) -> None:
    root = _bundle_with(tmp_path, "scopes:\n  payments: {apart: maybe}\n")
    assert _run("lint", str(root), expected=1).count("scopes.payments.apart") == 1
    status = json.loads(_run("status", str(root)))
    assert status["errors"] == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_scope_prints_and_config_merge_keeps_the_new_keys(tmp_path: Path) -> None:
    described = (
        "scopes:\n  payments:\n    title: Payments\n    description: Taking a *payment*.\n"
        "    apart: true\n    source_dirs: [src]\n    test_dirs: [tests]\n"
    )
    root = _bundle_with(tmp_path / "bundle", described)
    printed = json.loads(_run("scope", str(root)))
    assert printed["payments"] == {
        "title": "Payments",
        "description": "Taking a *payment*.",
        "apart": True,
        "source_dirs": ["src"],
        "test_dirs": ["tests"],
    }
    destination = init_requirements(tmp_path / "other")
    assert isinstance(destination, Path)
    source = tmp_path / "import.yml"
    source.write_text(
        "scopes:\n  payments:\n    title: Cashier\n    description: Money in.\n    apart: false\n"
        "    id_token: PAY\n  tools:\n    title: Tools\n",
        encoding="utf-8",
    )
    _run("config-merge", str(source), "--path", str(destination))
    merged = json.loads(_run("scope", str(destination)))
    assert merged["payments"] == {
        "title": "Cashier",
        "description": "Money in.",
        "apart": False,
        "id_token": "PAY",
    }
    assert merged["tools"] == {"title": "Tools"}
    # Existing values win over imported ones: merge again into the bundle that has a title.
    _run("config-merge", str(source), "--path", str(root))
    kept = json.loads(_run("scope", str(root)))["payments"]
    assert (kept["title"], kept["description"], kept["apart"], kept["id_token"]) == (
        "Payments",
        "Taking a *payment*.",
        True,
        "PAY",
    )


# ---------------------------------------------------------------- missing markers (W006)
SWRS = "SwRS-default-001"
ADVICE = (
    "Put the marker beside the code or the test that already does this; never add one only to "
    "silence this finding. If no marker can apply, ask the owner for an annotation_exemption with "
    "its exemption_reason."
)
NO_CODE = "no implementation marker (@implements_req) in the source_dirs"
NO_TEST = "no test marker (@tests_req) in the test_dirs"
MODES = ("linked-swrs", "linked-swrs-and-validation-test", "linked-swrs-and-acceptance-paths")


def _one_swrs(tmp_path: Path) -> tuple[Path, Path]:
    """Return a new project with a draft StRS and one proposed SwRS that no file names."""
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    _new(root, "StRS", "Report export")
    swrs = _new(root, "SwRS", "CSV output", ["StRS-default-001"])
    _set_fields(swrs, req_lifecycle="proposed")
    return root, swrs


def _mark(root: Path, folder: str, text: str) -> None:
    project = project_path(root)
    (project / folder).mkdir(exist_ok=True)
    (project / folder / "marked.py").write_text(text, encoding="utf-8")


def _set_level(root: Path, value: str) -> None:
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    config.write_text(f"{text}missing_markers: {value}\n", encoding="utf-8")


def _invoke(root: Path, *command: str) -> Result:
    result = CliRunner().invoke(okfreq, [command[0], str(root), *command[1:]])
    assert result.exception is None or isinstance(result.exception, SystemExit), result.exception
    return result


def _w006(findings: list[str]) -> list[str]:
    return [finding for finding in findings if finding.startswith("W006 ")]


def _files(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*.*")}


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_code", marked="tests", keyword="@tests_req", missing=NO_CODE)
@Parametrization.case(name="no_test", marked="src", keyword="@implements_req", missing=NO_TEST)
@Parametrization.case(
    name="neither", marked="src", keyword="nothing", missing=f"{NO_CODE} and {NO_TEST}"
)
def test_a_swrs_in_force_with_a_missing_marker_gets_one_w006(
    tmp_path: Path, marked: str, keyword: str, missing: str
) -> None:
    root, swrs = _one_swrs(tmp_path)
    _mark(root, marked, f"# {keyword} {SWRS}\n")

    expected = f"W006 {swrs}: {SWRS} has {missing} of config.yml. {ADVICE}"

    assert validate_requirements(root) == [expected]
    assert expected in _invoke(root, "validate").output
    assert _invoke(root, "validate").exit_code == 0
    data = json.loads(_invoke(root, "validate", "--json").output)
    assert data["warnings"] == [expected]
    assert data["errors"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="draft", fields={"req_lifecycle": "draft"})
@Parametrization.case(name="deprecated", fields={"req_lifecycle": "deprecated"})
@Parametrization.case(name="superseded", fields={"req_lifecycle": "superseded"})
@Parametrization.case(
    name="exempt", fields={"annotation_exemption": True, "exemption_reason": "Checked by hand."}
)
def test_a_swrs_that_is_not_in_force_or_is_exempt_gets_no_w006(
    tmp_path: Path, fields: dict[str, object]
) -> None:
    root, swrs = _one_swrs(tmp_path)
    _set_fields(swrs, **fields)

    assert _w006(validate_requirements(root)) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_a_stakeholder_requirement_and_a_marked_swrs_get_no_w006(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    _set_fields(next(root.rglob("StRS-default-001.md")), req_lifecycle="proposed")
    write_markers(root, SWRS)

    assert _w006(validate_requirements(root)) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="approved", lifecycle="approved")
@Parametrization.case(name="own_value", lifecycle="parked")
def test_an_approved_or_own_lifecycle_value_is_in_force(tmp_path: Path, lifecycle: str) -> None:
    root, swrs = _one_swrs(tmp_path)
    text = swrs.read_text(encoding="utf-8")
    swrs.write_text(
        text.replace("req_lifecycle: proposed", f"req_lifecycle: {lifecycle}"), encoding="utf-8"
    )

    assert len(_w006(validate_requirements(root))) == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="linked_swrs", mode=MODES[0])
@Parametrization.case(name="validation_test", mode=MODES[1])
@Parametrization.case(name="acceptance_paths", mode=MODES[2])
def test_every_coverage_mode_gives_the_same_w006(tmp_path: Path, mode: str) -> None:
    root, swrs = _one_swrs(tmp_path)
    _set_mode(root, mode)

    assert _w006(validate_requirements(root)) == [
        f"W006 {swrs}: {SWRS} has {NO_CODE} and {NO_TEST} of config.yml. {ADVICE}"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_one_tested_scenario_is_a_test_marker(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    _set_fields(next(root.rglob(f"{SWRS}.md")), req_lifecycle="proposed")
    _mark(root, "src", f"# @implements_req {SWRS}\n")
    _mark(root, "tests", f"# @tests_req {SWRS}#S1\n")

    findings = validate_requirements(root)

    assert _w006(findings) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_a_marker_with_a_wrong_fragment_keeps_its_error_and_gives_no_w006(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    _set_fields(next(root.rglob(f"{SWRS}.md")), req_lifecycle="proposed")
    _mark(root, "src", f"# @implements_req {SWRS}\n")
    _mark(root, "tests", f"# @tests_req {SWRS}#S9\n")

    findings = validate_requirements(root)

    assert any("names no declared scenario" in finding for finding in findings)
    assert _w006(findings) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="validate", command=("validate",))
@Parametrization.case(name="lint", command=("lint",))
@Parametrization.case(name="lint_check", command=("lint", "--check"))
def test_the_warning_level_never_changes_the_exit_code(
    tmp_path: Path, command: tuple[str, ...]
) -> None:
    for level in (None, "warning"):
        root, _ = _one_swrs(tmp_path / str(level))
        _invoke(root, "lint")
        if level is not None:
            _set_level(root, level)

        result = _invoke(root, *command)

        assert result.exit_code == 0, result.output
        assert f"W006 {root}" in result.output
        assert "(missing_markers: error)" not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="validate", command=("validate",))
@Parametrization.case(name="lint", command=("lint",))
@Parametrization.case(name="lint_check", command=("lint", "--check"))
def test_the_error_level_fails_and_writes_nothing(tmp_path: Path, command: tuple[str, ...]) -> None:
    root, swrs = _one_swrs(tmp_path)
    _set_level(root, "error")
    before = _files(root)

    result = _invoke(root, *command)

    assert result.exit_code == 1, result.output
    assert f"{swrs}: {SWRS} has {NO_CODE} and {NO_TEST} of config.yml. {ADVICE}" in result.output
    assert "(missing_markers: error)" in result.output
    assert "W006" not in result.output
    assert _files(root) == before
    assert json.loads(_invoke(root, "status").output)["errors"] == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="validate", command=("validate",))
@Parametrization.case(name="lint", command=("lint",))
@Parametrization.case(name="lint_check", command=("lint", "--check"))
def test_the_error_level_keeps_exit_2_for_a_link_leaving_the_tiers(
    tmp_path: Path, command: tuple[str, ...]
) -> None:
    root, _ = _one_swrs(tmp_path / "project")
    _set_level(root, "error")
    (tmp_path / "elsewhere").mkdir()
    junction_or_skip(root / "tiers" / "outside", tmp_path / "elsewhere")

    result = _invoke(root, *command)

    assert result.exit_code == 2, result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="validate", command=("validate",))
@Parametrization.case(name="lint", command=("lint",))
@Parametrization.case(name="lint_check", command=("lint", "--check"))
def test_an_unknown_level_is_refused_when_the_configuration_is_read(
    tmp_path: Path, command: tuple[str, ...]
) -> None:
    root, _ = _one_swrs(tmp_path)
    _set_level(root, "strict")

    result = _invoke(root, *command)

    assert result.exit_code == 1
    assert "unsupported missing_markers: strict; expected one of: warning, error" in result.output
    assert "Traceback" not in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_the_error_level_passes_once_every_marker_is_there(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    write_markers(root, SWRS)
    _set_level(root, "error")
    _invoke(root, "lint")

    assert _invoke(root, "validate").exit_code == 0
    assert _invoke(root, "lint", "--check").exit_code == 0


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_configured_marker_keywords_are_searched_and_named(tmp_path: Path) -> None:
    root, swrs = _one_swrs(tmp_path)
    _edit_config(root, "@implements_req", "@delivers")
    _edit_config(root, "@tests_req", "@verifies")
    _mark(root, "src", f"# @delivers {SWRS}\n")

    missing = "no test marker (@verifies) in the test_dirs"

    assert _w006(validate_requirements(root)) == [
        f"W006 {swrs}: {SWRS} has {missing} of config.yml. {ADVICE}"
    ]
    _mark(root, "tests", f"# @verifies {SWRS}\n")
    assert _w006(validate_requirements(root)) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="empty_mapping", scopes="scopes: {}\n")
@Parametrization.case(name="null", scopes="scopes:\n")
@Parametrization.case(name="list", scopes="scopes: []\n")
def test_no_usable_scope_is_not_a_traceback(tmp_path: Path, scopes: str) -> None:
    for mode in MODES:
        root, _ = _one_swrs(tmp_path / mode)
        _set_mode(root, mode)
        write_scopes(root, scopes)

        for command in ("validate", "lint"):
            _invoke(root, command)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_an_empty_derives_from_of_a_tier_is_not_a_traceback(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    _edit_config(root, "derives_from: [], approval_lock", "derives_from: , approval_lock")

    result = _invoke(root, "validate")

    assert result.exit_code == 0, result.output
    assert f"{SWRS} has {NO_CODE}" in result.output


def _set_id_pattern(root: Path, pattern: str) -> None:
    _edit_config(root, "id_pattern: '[A-Za-z][A-Za-z0-9_-]*'", f"id_pattern: '{pattern}'")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="ignore_case", pattern="(?i)^[a-z][a-z0-9_-]*$")
@Parametrization.case(name="verbose_comment", pattern="(?x)[A-Za-z][A-Za-z0-9_-]* # an ID")
def test_an_id_pattern_with_flags_is_searched(tmp_path: Path, pattern: str) -> None:
    root, swrs = _one_swrs(tmp_path)
    _set_id_pattern(root, pattern)
    _mark(root, "src", f"# @implements_req {SWRS}\n")

    assert _w006(validate_requirements(root)) == [
        f"W006 {swrs}: {SWRS} has {NO_TEST} of config.yml. {ADVICE}"
    ]
    _mark(root, "tests", f"# @tests_req {SWRS}\n")
    assert _w006(validate_requirements(root)) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_an_id_pattern_the_scan_cannot_embed(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    _set_id_pattern(root, "(?P<identifier>[A-Za-z][A-Za-z0-9_-]*)")

    result = _invoke(root, "validate")

    assert result.exit_code == 0, result.output
    assert "W006" not in result.output
    _set_level(root, "error")
    for command in ("validate", "trace"):
        refused = _invoke(root, command)
        assert refused.exit_code == 1, refused.output
        assert "invalid markers.id_pattern" in refused.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_an_absolute_folder_outside_the_project_is_not_scanned(tmp_path: Path) -> None:
    root, swrs = _one_swrs(tmp_path / "project")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "marked.py").write_text(
        f"# @implements_req {SWRS}\n# @tests_req {SWRS}\n", encoding="utf-8"
    )
    folder = f"['{outside.as_posix()}']"
    write_scopes(root, f"scopes:\n  default: {{source_dirs: {folder}, test_dirs: {folder}}}\n")

    assert _w006(validate_requirements(root)) == [
        f"W006 {swrs}: {SWRS} has {NO_CODE} and {NO_TEST} of config.yml. {ADVICE}"
    ]
    _run("update-coverage", str(root))

    assert "elsewhere" not in swrs.read_text(encoding="utf-8")
    assert json.loads(_run("trace", str(root), "--json"))["warnings"] == [
        f"scope default: a folder of {key} outside the project is not scanned"
        for key in ("source_dirs", "test_dirs")
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_an_absolute_folder_inside_the_project_is_listed_as_relative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = _one_swrs(tmp_path)
    write_markers(root, SWRS)
    project = project_path(root)
    write_scopes(
        root,
        f"scopes:\n  default: {{source_dirs: ['{(project / 'src').as_posix()}'], "
        "test_dirs: [tests]}\n",
    )
    monkeypatch.chdir(project)

    # The bundle is named by a relative path, as on the command line.
    scan = marker_scan(root.relative_to(project))

    assert scan["implemented"] == {SWRS: ["src/marked.py"]}
    assert scan["warnings"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_config_merge_brings_the_level_and_never_adds_it(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    other = tmp_path / "other.yml"
    other.write_text("producer: demo\n", encoding="utf-8")
    _run("config-merge", str(other), "--path", str(root))
    assert "missing_markers" not in (root / "config.yml").read_text(encoding="utf-8")

    other.write_text("missing_markers: error\n", encoding="utf-8")
    output = _run("config-merge", str(other), "--path", str(root))

    assert "conflicts: 0" in output
    assert load_config(root)["missing_markers"] == "error"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_a_new_project_has_no_level_and_no_finding(tmp_path: Path) -> None:
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)

    assert "missing_markers" not in (root / "config.yml").read_text(encoding="utf-8")
    assert "missing_markers" not in load_config(root)
    assert "0 errors, 0 warnings" in _run("validate", str(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_report_and_trace_do_not_change_while_the_setting_is_absent(tmp_path: Path) -> None:
    root, _ = _one_swrs(tmp_path)
    trace = _run("trace", str(root), "--json")
    report_file = tmp_path / "report.json"
    _run("generate-report", str(root), "--output-json", str(report_file))

    assert "W006" not in trace and "missing_markers" not in trace
    text = report_file.read_text(encoding="utf-8")
    assert "W006" not in text and "missing_markers" not in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_a_retired_requirement_of_the_example_gets_no_w006() -> None:
    root = Path(__file__).resolve().parents[1] / "examples/okfreq-examples/requirements"

    assert "SwRS-CORE-003" not in marker_scan(root)["implemented"]
    assert _w006(validate_requirements(root)) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="configuration", page="docs/source/reference/okfreq-configuration.md")
@Parametrization.case(name="cli", page="docs/source/reference/okfreq-cli.md")
@Parametrization.case(
    name="acceptance_paths", page="docs/source/reference/okfreq-acceptance-paths.md"
)
@Parametrization.case(name="how_to", page="docs/source/how-to/okfreq-build-requirement-base.md")
@Parametrization.case(name="specification", page="docs/spec/okf-rec.md")
@Parametrization.case(name="source_specification", page="docs/source/specifications/okf-rec.md")
@Parametrization.case(name="skill_operations", page="skills/okfreq/references/operations.md")
@Parametrization.case(
    name="guideline", page="src/okf_schema/data/requirements/guidelines/requirements.guidelines.md"
)
def test_the_pages_name_the_finding_and_the_setting(page: str) -> None:
    text = (Path(__file__).resolve().parents[1] / page).read_text(encoding="utf-8")

    assert "W006" in text and "missing_markers" in text
