"""Tests for the standalone okfreq skill-installation command."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    create_requirement,
    init_requirements,
    validate_requirements,
)
from okf_schema.skill_installer import SKILL_FAMILIES
from tests.scope_support import write_scopes
from tests.test_okfreq_acceptance_paths import _set_fields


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
            "Export",
            "A user can export a report.",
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
