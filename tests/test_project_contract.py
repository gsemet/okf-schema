"""Guard the live repository's maintained requirements and traceability evidence."""

import re
from pathlib import Path
from typing import Any

from okf_schema.okfreq.core import load_config, report, update_coverage, validate_requirements
from okf_schema.okfreq.navigation import lint_indexes


def test_live_requirements_preserve_complete_real_evidence() -> None:
    """New changes must keep the actual project bundle valid, current and traceable."""
    project = Path(__file__).parents[1]
    root = project / "requirements"
    assert validate_requirements(root, prose=True, check_links=True, project_root=project) == []
    assert update_coverage(root, check=True) == []
    assert lint_indexes(root, check=True) == []
    result = report(root)
    evidence = result["marker_coverage"]
    for category in (
        "missing_ids",
        "duplicates",
        "non_leaf",
        "warnings",
        "missing_implementation",
        "missing_tests",
    ):
        assert evidence[category] == [], (category, evidence[category])
    stakeholder = result["stakeholder_test_coverage"]
    assert stakeholder["mode"] == "linked-swrs-and-acceptance-paths"
    assert stakeholder["covered"] == stakeholder["requirements"] == 5
    # Twelve of the thirteen declared paths have an acceptance test; the interactive
    # consolidation path of StRS-OKFSCHEMA-OKFKB-001 is waived with a reason.
    assert stakeholder["paths"]["total"] == 13
    assert stakeholder["paths"]["accepted"] == 12
    records = {item["id"]: item for item in result["requirements"]}
    waived = records["StRS-OKFSCHEMA-OKFKB-001"]["stakeholder_test_coverage"]
    assert waived["acceptance_exemption"]["reason"].strip()
    assert (waived["paths"]["total"], waived["paths"]["accepted"]) == (3, 2)
    for strs_id, record in records.items():
        if strs_id.startswith("StRS-") and strs_id != "StRS-OKFSCHEMA-OKFKB-001":
            paths = record["stakeholder_test_coverage"]["paths"]
            assert paths["accepted"] == paths["total"] > 0, strs_id
    assert [item["id"] for item in evidence["exemptions"]] == ["SwRS-OKFSCHEMA-OKFKB-005"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S7
def test_this_repository_refuses_a_missing_marker() -> None:
    """The project's own bundle asks for the error, not the warning."""
    root = Path(__file__).parents[1] / "requirements"

    assert load_config(root)["missing_markers"] == "error"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_live_core_scope_states_the_okf_version_and_the_differences_kept() -> None:
    """The reports of this project name OKF 0.3 and the five differences of `core`."""
    root = Path(__file__).parents[1] / "requirements"
    (core,) = report(root)["conformance"]

    assert (core["scope"], core["name"], core["version"]) == ("core", "OKF", "0.3")
    assert [deviation["id"] for deviation in core["known_deviations"]] == [
        f"SwRS-OKFSCHEMA-CORE-{number:03d}" for number in (1, 4, 5, 6, 10)
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-024#S2
def test_this_repository_turns_on_the_wording_rules_it_meets() -> None:
    """The project's own bundle has four rules, as warnings, and no other."""
    root = Path(__file__).parents[1] / "requirements"

    assert load_config(root)["wording"] == {
        rule: {"level": "warning"}
        for rule in ("implementation_detail", "title_length", "sections", "use_case_diagram")
    }


def test_repository_guideline_is_the_installed_shipped_text() -> None:
    """The repository's guideline is `okfreq init` output, never hand-maintained."""
    from okf_schema.okfreq.core import GUIDELINE_NAME, _strip_own_markers

    project = Path(__file__).parents[1]
    shipped = project / "src/okf_schema/data/requirements/guidelines" / GUIDELINE_NAME
    installed = project / "requirements/guidelines" / GUIDELINE_NAME
    assert installed.read_text(encoding="utf-8") == _strip_own_markers(
        shipped.read_text(encoding="utf-8")
    )
    assert (project / "requirements/guidelines/project.guidelines.md").is_file()


def _workflow() -> dict[str, Any]:
    """Read the CI workflow as data."""
    from ruamel.yaml import YAML

    path = Path(__file__).parents[1] / ".github/workflows/ci.yml"
    data: dict[str, Any] = YAML(typ="safe").load(path.read_text(encoding="utf-8"))
    return data


def test_the_requirements_site_is_published_only_from_main_after_preflight() -> None:
    """The Pages job runs on a push to main, needs the preflight job and nothing else."""
    jobs = _workflow()["jobs"]
    job = jobs["publish-requirements-site"]
    assert job["if"] == jobs["tag-release"]["if"]
    assert "refs/heads/main" in job["if"]
    assert job["needs"] == ["preflight"]
    assert job["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    assert "publish-requirements-site" not in jobs["tag-release"]["needs"]
    assert not any(
        "publish-requirements-site" in (other.get("needs") or [])
        for name, other in jobs.items()
        if name != "publish-requirements-site"
    )


def test_the_published_folder_is_the_folder_the_command_writes() -> None:
    """The artifact path equals the --html-site folder of the generating step."""
    steps = _workflow()["jobs"]["publish-requirements-site"]["steps"]
    commands = [step["run"] for step in steps if "run" in step]
    written = [
        command.split("--html-site")[1].split()[0]
        for command in commands
        if "--html-site" in command
    ]
    uploads = [
        step["with"]["path"] for step in steps if "upload-pages-artifact" in step.get("uses", "")
    ]
    assert written == uploads == ["dist/requirements-site"]


def test_the_style_lint_and_type_recipes_cover_the_sphinx_extension() -> None:
    """The extension that lives outside src/ is formatted, linted and typed by the recipes."""
    text = (Path(__file__).parents[1] / "justfile").read_text(encoding="utf-8")
    extension = "docs/source/_ext/okfreq_report.py"
    for recipe, tools in {
        "style": ("ruff format", "ruff check --fix"),
        "style-check": ("ruff format --check", "ruff check"),
        "lint": ("ruff check",),
        "typecheck": ("ty check", "mypy"),
    }.items():
        found = re.search(rf"^{recipe}:\n((?:[ \t]+.*\n|\n)*)", text, re.M)
        assert found, recipe
        lines = found[1].splitlines()
        for tool in tools:
            assert any(tool in line and extension in line for line in lines), (recipe, tool)
