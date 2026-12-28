"""Tests for the standalone okfreq requirements layer."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from parametrization import Parametrization

from okf_schema._internal.yaml import dump_yaml, extract_frontmatter, make_yaml
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    STATUS_PROJECTION,
    RequirementError,
    bundle_path,
    create_requirement,
    graph,
    init_requirements,
    lifecycle_values,
    load_config,
    load_requirements,
    marker_scan,
    merge_config,
    owner_policy,
    project_path,
    report,
    retire_requirement,
    supersede_requirement,
    tiers_path,
    update_coverage,
    validate_requirements,
    write_markdown_report,
)
from okf_schema.projection import strip_links_section
from tests.scope_support import write_markers
from tests.test_okfreq_html_report import _make, _retire, states


def make_bundle(tmp_path: Path) -> Path:
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    return root


def add_requirements(root: Path) -> tuple[Path, Path]:
    strs = create_requirement(
        root,
        "StRS",
        "Report export",
        "A user SHALL be able to export a report.",
        project="demo",
        scope="default",
        origin="native",
    )
    swrs = create_requirement(
        root,
        "SwRS",
        "CSV output",
        "The service SHALL write CSV output.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=["StRS-default-001"],
    )
    return strs, swrs


def test_init_and_new_requirements(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    strs, swrs = add_requirements(root)
    assert strs.name == "StRS-default-001.md"
    assert swrs.name == "SwRS-default-001.md"
    assert validate_requirements(root) == []
    assert graph(root)["derived_by"]["StRS-default-001"] == ["SwRS-default-001"]
    assert load_config(root)["tiers"]["SwRS"]["prefix"] == "SwRS"
    assert load_config(root)["strs_test_coverage_mode"] == "linked-swrs"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S3
def test_new_requirement_bodies_use_distinct_tier_templates(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    stakeholder_behavior = "The reporting capability SHALL let users export a report."
    user_need = "Users need a portable report for offline review."
    strs = create_requirement(
        root,
        "StRS",
        "Export reports",
        stakeholder_behavior,
        project="demo",
        scope="default",
        origin="native",
        user_need=user_need,
    )
    software_behavior = (
        "When export is requested, the service SHALL write the report as CSV output."
    )
    swrs = create_requirement(
        root,
        "SwRS",
        "Write CSV output",
        software_behavior,
        project="demo",
        scope="default",
        origin="native",
        derives_from=["StRS-default-001"],
    )

    strs_text = strs.read_text(encoding="utf-8")
    swrs_text = swrs.read_text(encoding="utf-8")
    assert "\n## Export reports\n" in strs_text
    assert "\n## Write CSV output\n" in swrs_text
    assert stakeholder_behavior in strs_text
    assert "## User Need\n\n" + user_need in strs_text
    assert "### Rationale and constraints" in strs_text
    assert "### Scenario:" not in strs_text
    assert "### Verification notes" not in strs_text
    assert software_behavior in swrs_text
    assert "### Scenario (nominal): <nominal behavior>" in swrs_text
    assert "### Scenario (boundary): <boundary or failure behavior>" in swrs_text
    assert "### Verification notes" in swrs_text
    assert "## User Need" not in swrs_text
    assert "### Rationale and constraints" not in swrs_text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S1
def test_strs_keeps_missing_user_need_explicit(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    requirement = create_requirement(
        root,
        "StRS",
        "Export reports",
        "The reporting capability SHALL let users export a report.",
        project="demo",
        scope="default",
        origin="native",
    )

    text = requirement.read_text(encoding="utf-8")
    placeholder = "<stakeholder need in the stakeholder's language>"
    assert f"user_need: {placeholder}" in text
    assert f"## User Need\n\n{placeholder}" in text
    assert any(finding.startswith("W002 ") for finding in validate_requirements(root, prose=True))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S2
def test_swrs_requires_parent_and_invalid_level(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    with pytest.raises(RequirementError, match="derives_from"):
        create_requirement(
            root,
            "SwRS",
            "Write",
            "The service writes output.",
            project="demo",
            scope="default",
            origin="native",
        )
    with pytest.raises(RequirementError, match="not configured"):
        create_requirement(
            root,
            "Foo",
            "Nope",
            "A valid description.",
            project="demo",
            scope="default",
            origin="native",
        )
    parent = create_requirement(
        root,
        "StRS",
        "Export reports",
        "The reporting capability SHALL let users export a report.",
        project="demo",
        scope="default",
        origin="native",
        user_need="Users need a portable report.",
    )
    with pytest.raises(RequirementError, match="SwRS does not accept user_need"):
        create_requirement(
            root,
            "SwRS",
            "Write CSV",
            "When export is requested, the service SHALL write CSV output.",
            project="demo",
            scope="default",
            origin="native",
            derives_from=[parent.stem],
            user_need="This field belongs only on StRS.",
        )


def test_preserves_body_and_updates_only_generated_coverage(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    requirement, _ = add_requirements(root)
    original = requirement.read_text(encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "export.py").write_text(
        "# @implements_req StRS-default-001\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_export.py").write_text(
        "# @tests_req StRS-default-001\n", encoding="utf-8"
    )
    assert marker_scan(root)["missing_ids"] == []
    assert update_coverage(root)
    content = requirement.read_text(encoding="utf-8")
    assert "implemented_in_files" not in content
    swrs_content = (tiers_path(root) / "swrs" / "SwRS-default-001.md").read_text(encoding="utf-8")
    assert "implemented_in_files" in swrs_content
    assert "A user SHALL be able to export a report." in content
    assert update_coverage(root) == []
    requirement.write_text(original, encoding="utf-8")
    assert update_coverage(root, check=True)
    assert requirement.read_text(encoding="utf-8") == original
    assert update_coverage(root, show_diff=True)


def test_validation_reports_structural_and_graph_errors(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    requirement, _ = add_requirements(root)
    content = requirement.read_text(encoding="utf-8").replace("uuid:", "uuid: bad-")
    requirement.write_text(content, encoding="utf-8")
    errors = validate_requirements(root, prose=True)
    assert any("invalid UUID" in error for error in errors)
    swrs = tiers_path(root) / "swrs" / "SwRS-default-001.md"
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("StRS-default-001", "missing"), encoding="utf-8"
    )
    assert any("unknown derives_from" in error for error in validate_requirements(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S2
def test_marker_scan_warns_for_missing_scope_dirs_and_unknown_ids(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "x.py").write_text("# @implements_req Unknown-1\n", encoding="utf-8")
    result = marker_scan(root)
    assert result["missing_ids"] == ["Unknown-1"]
    assert any("missing directory" in warning for warning in result["warnings"])


def test_marker_scan_handles_scope_files(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text(
        "# @implements_req SwRS-okfkb-001\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_feature.py").write_text(
        "# @tests_req SwRS-okfkb-001\n", encoding="utf-8"
    )
    config = (root / "config.yml").read_text(encoding="utf-8")
    config = config.replace(
        "default: {source_dirs: [src], test_dirs: [tests]}",
        "okfkb: {source_dirs: [src/feature.py], test_dirs: [tests/test_feature.py]}",
    )
    (root / "config.yml").write_text(config, encoding="utf-8")

    result = marker_scan(root)

    assert result["implemented"] == {}
    assert result["tested"] == {}
    assert result["missing_ids"] == ["SwRS-okfkb-001"]


def test_marker_scan_ignores_markers_inside_source_strings_and_cache_files(
    tmp_path: Path,
) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    source = tmp_path / "src"
    source.mkdir()
    (source / "feature.py").write_text(
        'message = "# @implements_req Unknown-1"\n# @implements_req SwRS-OKFSCHEMA-OKFREQ-001\n',
        encoding="utf-8",
    )
    cache = source / "__pycache__"
    cache.mkdir()
    (cache / "feature.pyc").write_bytes(b"# @implements_req Unknown-2")
    result = marker_scan(root)

    assert result["implemented"] == {}
    assert "Unknown-1" not in result["missing_ids"]
    assert "SwRS-OKFSCHEMA-OKFREQ-001" in result["missing_ids"]
    assert "Unknown-2" not in result["missing_ids"]


# @tests_req StRS-OKFSCHEMA-OKFREQ-001#S3
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S1
def test_report_and_cli_surface(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    assert report(root)["totals"]["requirements"] == 2
    assert {"schema_health", "structural_traceability", "marker_coverage", "lifecycle"} <= set(
        report(root)["legacy"]
    )
    runner = CliRunner()
    commands = (
        "init",
        "new",
        "validate",
        "lint",
        "index",
        "trace",
        "status",
        "scope",
        "update-coverage",
        "archive",
        "supersede",
        "graph",
        "generate-report",
        "search",
    )
    result = runner.invoke(okfreq, ["--help"])
    assert result.exit_code == 0
    for command in commands:
        assert command in result.output
    for command in ("index", "trace", "status", "scope", "graph"):
        result = runner.invoke(okfreq, [command, str(root)])
        assert result.exit_code == 0, result.output
    assert (
        runner.invoke(okfreq, ["search", "Export", str(root)]).output.strip() == "StRS-default-001"
    )
    assert runner.invoke(okfreq, ["validate", str(root), "--json"]).exit_code == 0
    assert runner.invoke(okfreq, ["lint", str(root)]).exit_code == 0
    file_path = tiers_path(root) / "strs" / "StRS-default-001.md"
    assert runner.invoke(okfreq, ["in-file", str(file_path)]).exit_code == 0
    assert runner.invoke(okfreq, ["generate-report", str(root)]).exit_code == 0
    output = tmp_path / "report.json"
    assert (
        runner.invoke(
            okfreq, ["generate-report", str(root), "--output-json", str(output)]
        ).exit_code
        == 0
    )
    assert json.loads(output.read_text(encoding="utf-8"))["totals"]["requirements"] == 2
    schema = tmp_path / "report.schema.json"
    assert schema.is_file()
    schema_data = json.loads(schema.read_text(encoding="utf-8"))
    assert schema_data["$defs"]["requirement"]["properties"]["text"]["type"] == "string"
    assert "bundle_path" not in schema_data["required"]
    assert "bundle_path" not in schema_data["properties"]
    markdown = tmp_path / "report.md"
    assert (
        runner.invoke(
            okfreq,
            ["generate-report", str(root), "--output-summary-md", str(markdown)],
        ).exit_code
        == 0
    )
    assert "Requirements report" in markdown.read_text(encoding="utf-8")
    single = tmp_path / "report.html"
    site = tmp_path / "site"
    html = runner.invoke(
        okfreq,
        ["generate-report", str(root), "--html-single", str(single), "--html-site", str(site)],
    )
    assert html.exit_code == 0, html.output
    assert "StRS-default-001" in single.read_text(encoding="utf-8")
    assert (site / "index.html").is_file()


def test_report_defines_marker_coverage_and_preserves_requirement_text(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, swrs = add_requirements(root)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "export.py").write_text(
        "# @implements_req SwRS-default-001\n", encoding="utf-8"
    )
    (tmp_path / "tests" / "test_export.py").write_text(
        "# @tests_req SwRS-default-001\n", encoding="utf-8"
    )

    result = report(root)
    assert "bundle_path" not in result
    assert "project_root" not in result["scan"]
    assert result["totals"]["source_coverage_percent"] == 100.0
    assert result["totals"]["test_coverage_percent"] == 100.0
    assert result["totals"]["combined_coverage_percent"] == 100.0
    record = next(item for item in result["requirements"] if item["id"] == swrs.stem)
    assert "The service SHALL write CSV output." in record["text"]
    assert record["tests"]["status"] == "covered"
    assert record["execution"]["status"] == "not_collected"

    destination = tmp_path / "summary.md"
    write_markdown_report(root, destination)
    summary = destination.read_text(encoding="utf-8")
    assert "Combined traceability: 100.0%" in summary
    assert "## By stakeholder requirement" in summary
    assert "| Scope | Tier | ID | Name | Tests |" in summary
    assert "| default | StRS | StRS-default-001 | Report export | ✅ covered |" in summary
    assert (
        "*Note: current configuration is that an StRS is considered as covered when it "
        "is linked to at least one SwRS and every linked SwRS has at least one test "
        "marker.*"
    ) in summary
    assert "### StRS test coverage" not in summary
    assert "## By software requirement" in summary
    assert "| Scope | Tier | ID | Name | Source | Tests |" in summary
    assert "| default | SwRS | SwRS-default-001 | CSV output | ✅ covered | ✅ covered |" in summary
    assert "Execution" not in summary


def test_report_computes_configured_stakeholder_test_coverage(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    strs, first_swrs = add_requirements(root)
    second_swrs = create_requirement(
        root,
        "SwRS",
        "Format",
        "The service SHALL format the exported report.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=[strs.stem],
    )
    source = tmp_path / "src"
    tests = tmp_path / "tests"
    source.mkdir()
    tests.mkdir()
    for requirement in (first_swrs, second_swrs):
        (source / f"{requirement.stem}.py").write_text(
            f"# @implements_req {requirement.stem}\n", encoding="utf-8"
        )
        (tests / f"test_{requirement.stem}.py").write_text(
            f"# @tests_req {requirement.stem}\n", encoding="utf-8"
        )

    data = report(root)
    stakeholder = next(item for item in data["requirements"] if item["id"] == strs.stem)
    assert stakeholder["implementation"] == {"status": "not_applicable", "files": [], "count": 0}
    assert stakeholder["tests"]["status"] == "covered"
    assert stakeholder["stakeholder_test_coverage"]["linked_swrs"] == [
        {"id": first_swrs.stem, "status": "covered"},
        {"id": second_swrs.stem, "status": "covered"},
    ]
    assert data["stakeholder_test_coverage"] == {
        "mode": "linked-swrs",
        "requirements": 1,
        "covered": 1,
        "coverage_percent": 100.0,
    }

    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "strs_test_coverage_mode: linked-swrs",
            "strs_test_coverage_mode: linked-swrs-and-validation-test",
        ),
        encoding="utf-8",
    )
    strict_data = report(root)
    strict_stakeholder = next(
        item for item in strict_data["requirements"] if item["id"] == strs.stem
    )
    assert strict_stakeholder["tests"]["status"] == "missing"
    assert strict_stakeholder["stakeholder_test_coverage"]["validation_tests"] == {
        "status": "missing",
        "files": [],
        "count": 0,
    }

    (tests / "test_stakeholder_validation.py").write_text(
        f"# @tests_req {strs.stem}\n", encoding="utf-8"
    )
    covered_data = report(root)
    covered_stakeholder = next(
        item for item in covered_data["requirements"] if item["id"] == strs.stem
    )
    assert covered_stakeholder["tests"]["status"] == "covered"
    assert marker_scan(root)["validation_tests"][strs.stem] == [
        "tests/test_stakeholder_validation.py"
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S1
def test_cli_lifecycle_and_new(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    runner = CliRunner()
    assert runner.invoke(okfreq, ["init", str(project)]).exit_code == 0
    strs_result = runner.invoke(
        okfreq,
        [
            "new",
            "strs",
            "Export",
            "--description",
            "When export is requested, the reporting capability SHALL provide a report.",
            "--user-need",
            "Users need a portable report for offline review.",
            "--project",
            "demo",
            "--path",
            str(project),
        ],
    )
    assert strs_result.exit_code == 0
    assert "stakeholder need and constraint gaps" in strs_result.output
    swrs_result = runner.invoke(
        okfreq,
        [
            "new",
            "swrs",
            "Write",
            "--description",
            "When export is requested, the service SHALL write CSV output.",
            "--project",
            "demo",
            "--derives-from",
            "StRS-default-001",
            "--path",
            str(project),
        ],
    )
    assert swrs_result.exit_code == 0
    assert "scenarios and verification gaps" in swrs_result.output
    root = project / ".agents" / "requirements"
    assert (
        runner.invoke(okfreq, ["archive", "StRS-default-001", "--path", str(root)]).exit_code != 0
    )
    assert (
        runner.invoke(
            okfreq, ["archive", "StRS-default-001", "--path", str(root), "--yes"]
        ).exit_code
        == 0
    )
    assert (
        runner.invoke(
            okfreq,
            ["supersede", "SwRS-default-001", "StRS-default-001", "--path", str(root), "--yes"],
        ).exit_code
        == 0
    )
    assert "deprecated" in (tiers_path(root) / "strs" / "StRS-default-001.md").read_text(
        encoding="utf-8"
    )


def test_init_refuses_non_empty_and_preserves_config(tmp_path: Path) -> None:
    root = tmp_path / ".agents" / "requirements"
    root.mkdir(parents=True)
    (root / "config.yml").write_text("version: 99\n", encoding="utf-8")
    with pytest.raises(RequirementError, match="not empty"):
        init_requirements(tmp_path)
    init_requirements(tmp_path, force=True)
    assert "version: 99" in (root / "config.yml").read_text(encoding="utf-8")


def test_legacy_config_under_tiers_resolves_to_tiers(tmp_path: Path) -> None:
    tiers = tmp_path / "requirements" / "tiers"
    tiers.mkdir(parents=True)
    (tiers / "config.yml").write_text("version: 1\n", encoding="utf-8")

    assert bundle_path(tmp_path / "requirements") == tiers
    assert tiers_path(tiers) == tiers


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S1
def test_split_bundle_layout_is_resolved_from_the_project_root(tmp_path: Path) -> None:
    root = tmp_path / "requirements"
    (root / "tiers").mkdir(parents=True)
    (root / "config.yml").write_text("version: 1\n", encoding="utf-8")

    assert bundle_path(tmp_path) == root
    assert tiers_path(root) == root / "tiers"


def test_init_creates_split_layout_with_guideline(tmp_path: Path) -> None:
    root = init_requirements(tmp_path)

    assert (root / "config.yml").is_file()
    assert (root / "guidelines" / "requirements.guidelines.md").is_file()
    assert (root / "tiers" / "_schema" / "base.schema.yaml").is_file()
    assert (root / "tiers" / "_schema" / "strs.schema.yaml").is_file()
    assert (root / "tiers" / "_schema" / "swrs.schema.yaml").is_file()
    assert (root / "tiers" / "index.md").is_file()
    assert (root / "tiers" / "log.md").is_file()
    assert (root / "tiers" / "strs").is_dir()
    assert (root / "tiers" / "swrs").is_dir()
    assert not (root / "strs").exists()

    base_schema = (root / "tiers" / "_schema" / "base.schema.yaml").read_text(encoding="utf-8")
    strs_schema = (root / "tiers" / "_schema" / "strs.schema.yaml").read_text(encoding="utf-8")
    swrs_schema = (root / "tiers" / "_schema" / "swrs.schema.yaml").read_text(encoding="utf-8")
    assert "description: Document type; selects which tier profile applies." in base_schema
    assert "description: Upstream requirement IDs this one is derived from." in base_schema
    assert "x-okf-link:" in base_schema
    assert "tooltip_shows_fields:" in base_schema
    assert "preview_shows_fields:" in base_schema
    assert "description: The stakeholder need this requirement formalizes." in strs_schema
    assert "description: Generated source paths." in swrs_schema
    assert "x-okf-link:" in swrs_schema
    assert "show_line_number: true" in swrs_schema
    title = make_yaml().load(base_schema)["properties"]["title"]
    assert title["description"] == (
        "Short present-tense name of the requirement: no imperative, no final period."
    )

    guideline = (root / "guidelines" / "requirements.guidelines.md").read_text(encoding="utf-8")
    assert "## Generated navigation metadata" in guideline
    assert "x-okf-link" in guideline
    assert "The same requirement ID may appear more than once in a file" in guideline


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S4
def test_init_force_replaces_only_the_installed_guideline(tmp_path: Path) -> None:
    """`init` keeps an edited guideline; `init --force` replaces it and spares project files."""
    root = tmp_path / "requirements"
    runner = CliRunner()
    first = runner.invoke(okfreq, ["init", str(root)])
    assert first.exit_code == 0
    assert "Guideline installed:" in first.output
    guideline = root / "guidelines" / "requirements.guidelines.md"
    shipped = guideline.read_text(encoding="utf-8")
    project = root / "guidelines" / "project.guidelines.md"
    project.write_text("Project rules\n", encoding="utf-8")
    config = root / "config.yml"
    config.write_text(config.read_text(encoding="utf-8") + "# local\n", encoding="utf-8")

    guideline.write_text("edited\n", encoding="utf-8")
    assert runner.invoke(okfreq, ["init", str(root)]).exit_code != 0
    assert guideline.read_text(encoding="utf-8") == "edited\n"

    replaced = runner.invoke(okfreq, ["init", str(root), "--force"])
    assert replaced.exit_code == 0
    assert "Guideline replaced:" in replaced.output
    assert guideline.read_text(encoding="utf-8") == shipped
    assert project.read_text(encoding="utf-8") == "Project rules\n"
    assert config.read_text(encoding="utf-8").endswith("# local\n")

    again = runner.invoke(okfreq, ["init", str(root), "--force"])
    assert "Guideline up to date:" in again.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S4
def test_init_without_force_never_overwrites_the_guideline(tmp_path: Path) -> None:
    """Without --force the initializer reports an existing guideline as kept."""
    from okf_schema.okfreq.core import _install_guideline, initialize_bundle

    root = tmp_path / "requirements"
    initialize_bundle(root)
    guideline = root / "guidelines" / "requirements.guidelines.md"
    guideline.write_text("edited\n", encoding="utf-8")
    assert initialize_bundle(root, force=True)[1] == "replaced"
    guideline.write_text("edited\n", encoding="utf-8")
    assert _install_guideline(root) == "kept"
    assert guideline.read_text(encoding="utf-8") == "edited\n"


def test_installed_guideline_carries_no_okf_schema_marker(tmp_path: Path) -> None:
    """The packaged guideline is evidence for okf-schema; the installed copy has no marker."""
    from okf_schema.okfreq.core import GUIDELINE_NAME

    shipped = (
        Path(__file__).parents[1] / "src/okf_schema/data/requirements/guidelines" / GUIDELINE_NAME
    ).read_text(encoding="utf-8")
    assert "<!-- @implements_req SwRS-OKFSCHEMA-OKFREQ-002 -->" in shipped
    root = tmp_path / "requirements"
    init_requirements(root)
    for forced in (False, True):
        if forced:
            init_requirements(root, force=True)
        installed = (root / "guidelines" / GUIDELINE_NAME).read_text(encoding="utf-8")
        assert "SwRS-OKFSCHEMA" not in installed
        assert installed.startswith(shipped.split("<!--", 1)[0])
        assert "`@implements_req <ID>`" in installed


def test_guidelines_are_not_loaded_as_requirements(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)

    assert set(load_requirements(root)) == {"StRS-default-001", "SwRS-default-001"}


def test_missing_schema_is_reported_explicitly(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    (root / "tiers" / "_schema" / "base.schema.yaml").unlink()

    with pytest.raises(RequirementError, match="missing requirement schema"):
        validate_requirements(root)


def test_invalid_config_and_missing_parent_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "requirements"
    root.mkdir()
    (root / "config.yml").write_text("[invalid", encoding="utf-8")
    with pytest.raises(RequirementError, match="invalid configuration"):
        load_config(root)
    valid = make_bundle(tmp_path / "other")
    requirement = tiers_path(valid) / "strs" / "broken.md"
    requirement.write_text("---\ntype: StRS\nid: broken\n---\n", encoding="utf-8")
    assert validate_requirements(valid)


def test_invalid_stakeholder_test_coverage_mode_is_rejected(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "strs_test_coverage_mode: linked-swrs",
            "strs_test_coverage_mode: unsupported",
        ),
        encoding="utf-8",
    )

    with pytest.raises(RequirementError, match="unsupported strs_test_coverage_mode"):
        load_config(root)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S2
def test_custom_markers_and_missing_directories(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8")
        .replace("@implements_req", "@impl")
        .replace("@tests_req", "@verify"),
        encoding="utf-8",
    )
    create_requirement(
        root,
        "StRS",
        "Export",
        "A user can export a report.",
        project="demo",
        scope="default",
        origin="native",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "x.py").write_text(
        "# @impl StRS-default-001\n# @verify Unknown\n", encoding="utf-8"
    )
    result = marker_scan(root)
    assert result["implemented"] == {}
    assert result["non_leaf"] == ["StRS-default-001"]
    assert result["missing_ids"] == []
    assert result["warnings"]


def test_marker_scan_handles_non_mapping_and_non_list_scopes(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "default: {source_dirs: [src], test_dirs: [tests]}",
            "default: bad\n  other: {source_dirs: bad, test_dirs: bad}",
        ),
        encoding="utf-8",
    )
    assert marker_scan(root)["warnings"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S3
def test_marker_scan_reports_non_leaf_and_accepts_repeated_markers(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    create_requirement(
        root,
        "StRS",
        "Export",
        "A user can export a report.",
        project="demo",
        scope="default",
        origin="native",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    marker = "@implements_req StRS-default-001\n"
    (tmp_path / "src" / "a.py").write_text(marker, encoding="utf-8")
    (tmp_path / "src" / "b.py").write_text(marker, encoding="utf-8")
    result = marker_scan(root)
    # The same ID in two distinct files is legitimate multi-file coverage.
    assert result["duplicates"] == []
    assert result["implemented"] == {}
    assert result["non_leaf"] == ["StRS-default-001"]

    (tmp_path / "src" / "a.py").write_text(marker * 2, encoding="utf-8")
    repeated = marker_scan(root)
    assert repeated["duplicates"] == []
    assert repeated["non_leaf"] == ["StRS-default-001"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S1
def test_marker_scan_uses_configured_id_pattern(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, requirement = add_requirements(root)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("[A-Za-z][A-Za-z0-9_-]*", "SwRS-[A-Za-z0-9_-]+"),
        encoding="utf-8",
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "src" / "feature.py").write_text(
        f"# @implements_req {requirement.stem}\n", encoding="utf-8"
    )

    assert marker_scan(root)["implemented"][requirement.stem] == ["src/feature.py"]


def test_report_exempts_leaf_requirement_with_reason(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, requirement = add_requirements(root)
    text = requirement.read_text(encoding="utf-8").replace(
        "annotation_exemption: false\nexemption_reason:",
        "annotation_exemption: true\nexemption_reason: Generated code is verified externally",
    )
    requirement.write_text(text, encoding="utf-8")

    coverage = report(root)["marker_coverage"]

    assert coverage["missing_implementation"] == []
    assert coverage["missing_tests"] == []
    assert coverage["exemptions"] == [
        {"id": requirement.stem, "reason": "Generated code is verified externally"}
    ]


def test_validation_rejects_exemption_without_reason(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, requirement = add_requirements(root)
    requirement.write_text(
        requirement.read_text(encoding="utf-8").replace(
            "annotation_exemption: false", "annotation_exemption: true"
        ),
        encoding="utf-8",
    )

    assert any("requires exemption_reason" in error for error in validate_requirements(root))


def test_schema_requires_non_empty_exemption_reason(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, swrs = add_requirements(root)
    content = swrs.read_text(encoding="utf-8").replace(
        "annotation_exemption: false\nexemption_reason:",
        "annotation_exemption: true\nexemption_reason:",
    )
    swrs.write_text(content, encoding="utf-8")

    assert any("exemption_reason" in error for error in validate_requirements(root))


def test_update_coverage_rejects_unknown_generated_field(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "generated_fields: [derived_by, supersedes, implemented_in_files, tested_in_files,\n"
            "  accepted_in_files, default_owner_email, status, verified]",
            "generated_fields: [unknown]",
        ),
        encoding="utf-8",
    )

    with pytest.raises(RequirementError, match="unsupported generated_fields"):
        update_coverage(root)


def test_unsupported_id_policy_is_rejected(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "id_policy: scope-prefix-sequence", "id_policy: random"
        ),
        encoding="utf-8",
    )

    with pytest.raises(RequirementError, match="unsupported id_policy"):
        create_requirement(
            root,
            "StRS",
            "Export",
            "The reporting capability SHALL export a report.",
            project="demo",
            scope="default",
            origin="native",
        )


def test_missing_frontmatter_and_missing_graph_target(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    plain = tiers_path(root) / "strs" / "plain.md"
    plain.write_text("plain body", encoding="utf-8")
    assert "strs" in str(plain)
    with pytest.raises(RequirementError, match="plain.md"):
        load_requirements(root)
    plain.unlink()
    create_requirement(
        root,
        "StRS",
        "Report export",
        "A user SHALL be able to export a report.",
        project="demo",
        scope="default",
        origin="native",
    )
    swrs = create_requirement(
        root,
        "SwRS",
        "CSV output",
        "The service SHALL write CSV output.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=["StRS-default-001"],
    )
    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("StRS-default-001", "missing"), encoding="utf-8"
    )
    result = graph(root)
    assert result["errors"]


def test_generated_field_rendering_rejects_bad_documents(tmp_path: Path) -> None:
    from okf_schema.okfreq.core import _render_frontmatter

    with pytest.raises(RequirementError, match="no frontmatter"):
        _render_frontmatter("body", {})
    with pytest.raises(RequirementError, match="not a mapping"):
        _render_frontmatter("---\n- list\n---\nbody", {})
    root = make_bundle(tmp_path / "empty")
    assert update_coverage(root) == []


def test_id_allocation_skips_existing_numbers(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    create_requirement(
        root,
        "StRS",
        "One",
        "A first useful requirement.",
        project="demo",
        scope="default",
        origin="native",
    )
    create_requirement(
        root,
        "StRS",
        "Two",
        "A second useful requirement.",
        project="demo",
        scope="default",
        origin="native",
    )
    assert (
        create_requirement(
            root,
            "StRS",
            "Three",
            "A third useful requirement.",
            project="demo",
            scope="default",
            origin="native",
        ).name
        == "StRS-default-003.md"
    )


def test_cli_error_and_preview_paths(tmp_path: Path) -> None:
    runner = CliRunner()
    assert runner.invoke(okfreq, ["init", str(tmp_path)]).exit_code == 0
    root = tmp_path / ".agents" / "requirements"
    assert (
        runner.invoke(
            okfreq,
            [
                "new",
                "swrs",
                "Write",
                "--description",
                "A service writes output.",
                "--project",
                "demo",
                "--path",
                str(root),
            ],
        ).exit_code
        != 0
    )
    assert (
        runner.invoke(okfreq, ["archive", "missing", "--path", str(root), "--yes"]).exit_code != 0
    )
    assert (
        runner.invoke(
            okfreq, ["supersede", "missing", "replacement", "--path", str(root), "--yes"]
        ).exit_code
        != 0
    )
    assert runner.invoke(okfreq, ["archive", "missing", "--path", str(root)]).exit_code != 0
    assert (
        runner.invoke(
            okfreq, ["supersede", "missing", "replacement", "--path", str(root)]
        ).exit_code
        != 0
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S2
def test_supersede_rejects_unknown_replacement_without_writing(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, requirement = add_requirements(root)
    before = requirement.read_text(encoding="utf-8")

    result = CliRunner().invoke(
        okfreq,
        ["supersede", requirement.stem, "missing", "--path", str(root), "--yes"],
    )

    assert result.exit_code != 0
    assert "unknown replacement requirement" in result.output
    assert requirement.read_text(encoding="utf-8") == before


def test_cli_validation_and_graph_failures(tmp_path: Path) -> None:
    runner = CliRunner()
    root = make_bundle(tmp_path)
    invalid = tiers_path(root) / "strs" / "invalid.md"
    invalid.write_text("---\ntype: StRS\nid: bad\n---\n", encoding="utf-8")
    result = runner.invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1
    assert runner.invoke(okfreq, ["validate", str(root), "--json"]).exit_code == 1
    assert runner.invoke(okfreq, ["lint", str(root)]).exit_code == 1
    assert runner.invoke(okfreq, ["graph", str(root)]).exit_code == 0
    assert runner.invoke(okfreq, ["graph", str(root), "--json"]).exit_code == 0
    assert runner.invoke(okfreq, ["update-coverage", str(root), "--check"]).exit_code == 1
    assert runner.invoke(okfreq, ["update-coverage", str(root), "--diff"]).exit_code == 0
    assert runner.invoke(okfreq, ["init", str(root)]).exit_code != 0
    assert (
        runner.invoke(okfreq, ["archive", "missing", "--path", str(root), "--yes"]).exit_code != 0
    )
    assert (
        runner.invoke(
            okfreq, ["supersede", "missing", "replacement", "--path", str(root), "--yes"]
        ).exit_code
        != 0
    )

    broken = tiers_path(root) / "swrs" / "broken.md"
    broken.write_text(
        "---\n"
        "type: SwRS\n"
        "id: SwRS-default-001\n"
        "uuid: 00000000-0000-0000-0000-000000000001\n"
        "title: Broken\n"
        "description: A broken requirement.\n"
        "project: demo\n"
        "scope: default\n"
        "req_lifecycle: draft\n"
        "origin: native\n"
        "tier: SwRS\n"
        "derives_from: [unknown]\n"
        "---\n",
        encoding="utf-8",
    )
    assert runner.invoke(okfreq, ["graph", str(root)]).exit_code == 1
    (root / "config.yml").write_text("[broken", encoding="utf-8")
    assert runner.invoke(okfreq, ["validate", str(root)]).exit_code != 0


def test_custom_level_and_scope_config(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    text = """version: 1
levels:
  StRS: {folder: stakeholder, prefix: Stake, derives_from: []}
  SwRS: {folder: swrs, prefix: SwRS, derives_from: [StRS]}
lifecycle:
  values: [draft, proposed, approved, deprecated, superseded]
markers:
  implements: '@implements_req'
  tests: '@tests_req'
generated_fields: [derived_by, implemented_in_files, tested_in_files]
scopes:
    custom: {id_token: CUSTOM, folder: custom, source_dirs: [missing-src], test_dirs: bad}
"""
    config.write_text(text, encoding="utf-8")
    requirement = create_requirement(
        root,
        "StRS",
        "Custom",
        "A custom requirement exists.",
        project="demo",
        scope="custom",
        origin="imported",
    )
    assert requirement.name == "Stake-CUSTOM-001.md"
    assert requirement.parent == tiers_path(root) / "stakeholder" / "custom"
    assert load_requirements(root)["Stake-CUSTOM-001"][1]["scope"] == "custom"
    uppercase_scope = create_requirement(
        root,
        "StRS",
        "Another custom requirement",
        "Another custom requirement exists.",
        project="demo",
        scope="CUSTOM",
        origin="native",
    )
    assert uppercase_scope.name == "Stake-CUSTOM-002.md"
    assert uppercase_scope.parent == requirement.parent
    assert load_requirements(root)["Stake-CUSTOM-002"][1]["scope"] == "custom"
    result = marker_scan(root)
    assert result["warnings"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-006#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-006#S2
def test_explicit_config_merge_preserves_unknown_keys_and_reports_conflicts(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    source = tmp_path / "import.yml"
    source.write_text("version: 2\nexternal_key: preserved\n", encoding="utf-8")
    assert merge_config(root, source) == ["version"]
    config = load_config(root)
    assert config["version"] == 1
    assert config["external_key"] == "preserved"
    assert runner_config_merge(root, source) == 0
    imported = CliRunner().invoke(okfreq, ["import", str(source), "--path", str(root)])
    assert imported.exit_code == 0, imported.output


def runner_config_merge(root: Path, source: Path) -> int:
    result = CliRunner().invoke(okfreq, ["config-merge", str(source), "--path", str(root)])
    assert result.exit_code == 0, result.output
    return result.exit_code


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    first = create_requirement(
        root,
        "StRS",
        "One",
        "A first useful requirement.",
        project="demo",
        scope="default",
        origin="native",
    )
    (tiers_path(root) / "swrs" / "duplicate.md").write_text(
        first.read_text(encoding="utf-8"), encoding="utf-8"
    )
    with pytest.raises(RequirementError, match="duplicate"):
        load_requirements(root)


@Parametrization.autodetect_parameters()
@Parametrization.case("no_frontmatter", text="# Broken\n")
@Parametrization.case("bad_yaml", text="---\ntitle: [\n---\n")
@Parametrization.case("non_mapping", text="---\n- value\n---\n")
@Parametrization.case("missing_id", text="---\ntype: StRS\n---\n")
@Parametrization.case("non_string_id", text="---\nid: 42\n---\n")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S2
def test_unindexable_requirements_fail_validation_and_reporting(tmp_path: Path, text: str) -> None:
    """Invalid documents cannot disappear from validation, reports or generated updates."""
    root = make_bundle(tmp_path)
    broken = root / "tiers/strs/broken.md"
    broken.write_text(text, encoding="utf-8")
    for operation in (validate_requirements, report, update_coverage):
        with pytest.raises(RequirementError, match="broken.md"):
            operation(root)
    for command in ("validate", "lint", "status"):
        result = CliRunner().invoke(okfreq, [command, str(root)])
        assert result.exit_code != 0
        assert "broken.md" in result.output
        assert "Traceback" not in result.output
    assert broken.read_text(encoding="utf-8") == text


def test_coverage_check_detects_drift_without_writing_then_succeeds(tmp_path: Path) -> None:
    """CI can distinguish stale generated metadata from a synchronized bundle."""
    root = make_bundle(tmp_path)
    paths = add_requirements(root)
    before = {p: p.read_bytes() for p in paths}
    runner = CliRunner()
    result = runner.invoke(okfreq, ["update-coverage", str(root), "--check"])
    assert result.exit_code == 1
    assert {p: p.read_bytes() for p in paths} == before
    assert runner.invoke(okfreq, ["update-coverage", str(root), "--diff"]).exit_code == 0
    assert {p: p.read_bytes() for p in paths} == before
    assert runner.invoke(okfreq, ["update-coverage", str(root)]).exit_code == 0
    assert runner.invoke(okfreq, ["update-coverage", str(root), "--check"]).exit_code == 0


def test_overlapping_scope_paths_list_a_file_once(tmp_path: Path) -> None:
    """Scanning the same file through two scopes lists it once; repeated markers are accepted."""
    from okf_schema._internal.yaml import dump_yaml, make_yaml

    root = make_bundle(tmp_path)
    add_requirements(root)
    config = load_config(root)
    config["scopes"]["second"] = config["scopes"]["default"].copy()
    (root / "config.yml").write_text(
        dump_yaml(make_yaml().load(dump_yaml(config))), encoding="utf-8"
    )
    source = tmp_path / "src"
    tests = tmp_path / "tests"
    source.mkdir()
    tests.mkdir()
    marker = "# @implements_req SwRS-default-001\n"
    file = source / "implementation.py"
    file.write_text(marker, encoding="utf-8")
    scan = marker_scan(root)
    assert scan["implemented"]["SwRS-default-001"] == ["src/implementation.py"]
    assert scan["duplicates"] == []
    file.write_text(marker * 2, encoding="utf-8")
    repeated = marker_scan(root)
    assert repeated["duplicates"] == []
    assert repeated["implemented"]["SwRS-default-001"] == ["src/implementation.py"]


# @tests_req SwRS-OKFSCHEMA-CORE-008#S1
# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
def test_validate_reports_schema_file_diagnostics(tmp_path: Path) -> None:
    """Extra empty or broken schema files are reported without failing validation."""
    root = init_requirements(tmp_path)
    schemas = root / "tiers" / "_schema"
    (schemas / "extra.schema.yaml").write_text("# todo\n", encoding="utf-8")
    (schemas / "broken.schema.json").write_text("{", encoding="utf-8")

    findings = validate_requirements(root)
    result = CliRunner().invoke(okfreq, ["validate", str(root)])

    assert any(
        f.startswith("I1 ") and "extra.schema.yaml" in f and "is empty" in f for f in findings
    )
    assert any(f.startswith("W17 ") and "broken.schema.json" in f for f in findings)
    assert result.exit_code == 0, result.output
    assert "0 errors, 1 warnings" in result.output
    assert "I1 " in result.output


def test_missing_requirement_schema_names_the_cause(tmp_path: Path) -> None:
    """An empty required schema is explained in the error instead of vanishing."""
    root = init_requirements(tmp_path)
    (root / "tiers" / "_schema" / "swrs.schema.yaml").write_text("", encoding="utf-8")

    with pytest.raises(RequirementError, match=r"I1 .*swrs.schema.yaml.*is empty"):
        validate_requirements(root)


def test_status_and_report_do_not_count_schema_warnings_as_errors(tmp_path: Path) -> None:
    """W17 and I1 are listed by validate but are not errors in status or report."""
    root = init_requirements(tmp_path)
    (root / "tiers" / "_schema" / "broken.schema.json").write_text("{", encoding="utf-8")
    (root / "tiers" / "_schema" / "empty.schema.yaml").write_text("", encoding="utf-8")

    assert report(root)["legacy"]["schema_health"]["errors"] == 0
    assert '"errors": 0' in CliRunner().invoke(okfreq, ["status", str(root)]).output


def make_swrs(root: Path, title: str = "CSV output") -> Path:
    return create_requirement(
        root,
        "SwRS",
        title,
        "The service SHALL write CSV output.",
        project="demo",
        scope="default",
        origin="native",
        derives_from=["StRS-default-001"],
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S4
def test_new_requirement_never_reuses_a_deleted_number(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    second = make_swrs(root, "Second")
    third = make_swrs(root, "Third")
    assert third.name == "SwRS-default-003.md"
    # A gap in the middle is not refilled, and the highest number moves on.
    second.unlink()
    assert make_swrs(root, "Fourth").name == "SwRS-default-004.md"
    # Deleting the highest number without retiring it is the documented limit.
    assert load_config(root)["retired_ids"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S1
def test_retire_records_id_deletes_file_and_logs(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    draft = make_swrs(root, "Draft")
    before = (tiers_path(root) / "log.md").read_text(encoding="utf-8")

    assert retire_requirement(root, "SwRS-default-002", reason="merged into 001") == draft

    assert not draft.exists()
    assert load_config(root)["retired_ids"] == ["SwRS-default-002"]
    log = (tiers_path(root) / "log.md").read_text(encoding="utf-8")
    assert log.startswith(before.rstrip("\n"))
    assert "- Retired SwRS-default-002 (Draft); the number is never reused. Reason: merged" in log
    # The retired number was the highest, yet it is not handed out again.
    assert make_swrs(root, "Next").name == "SwRS-default-003.md"
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S1
def test_retire_appends_to_todays_log_section_and_creates_missing_log(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    make_swrs(root, "First")
    make_swrs(root, "Second")
    retire_requirement(root, "SwRS-default-002")
    retire_requirement(root, "SwRS-default-003")
    lines = (tiers_path(root) / "log.md").read_text(encoding="utf-8").splitlines()
    assert sum(line.startswith("## ") for line in lines) == 1
    assert [line for line in lines if line.startswith("- ")] == [
        "- Retired SwRS-default-002 (First); the number is never reused.",
        "- Retired SwRS-default-003 (Second); the number is never reused.",
    ]
    (tiers_path(root) / "log.md").unlink()
    make_swrs(root, "Third")
    retire_requirement(root, "SwRS-default-004")
    assert (
        (tiers_path(root) / "log.md").read_text(encoding="utf-8").startswith("# Update Log\n\n## ")
    )


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="derives_from", field="derives_from", match="referenced by SwRS-default-002"
)
@Parametrization.case(name="depends_on", field="depends_on", match="referenced by SwRS-default-002")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S2
def test_retire_refuses_a_referenced_requirement(tmp_path: Path, field: str, match: str) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    child = make_swrs(root, "Child")
    child.write_text(
        child.read_text(encoding="utf-8").replace(
            "derives_from:\n- StRS-default-001\n",
            "derives_from:\n- StRS-default-001\n"
            + (
                "- SwRS-default-001\n"
                if field == "derives_from"
                else "depends_on:\n- SwRS-default-001\n"
            ),
        ),
        encoding="utf-8",
    )
    # SwRS-default-001 is a draft with a referencing requirement.
    before = (root / "config.yml").read_text(encoding="utf-8")
    with pytest.raises(RequirementError, match=match):
        retire_requirement(root, "SwRS-default-001")
    assert (root / "config.yml").read_text(encoding="utf-8") == before
    assert "SwRS-default-001" in load_requirements(root)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S2
def test_retire_refuses_unknown_published_and_marked_requirements(tmp_path: Path) -> None:
    project = tmp_path / "project"
    root = make_bundle(project)
    add_requirements(root)
    with pytest.raises(RequirementError, match="unknown requirement"):
        retire_requirement(root, "SwRS-default-099")
    approved = tiers_path(root) / "swrs" / "SwRS-default-001.md"
    approved.write_text(
        approved.read_text(encoding="utf-8").replace(
            "req_lifecycle: draft", "req_lifecycle: approved"
        ),
        encoding="utf-8",
    )
    with pytest.raises(RequirementError, match="use archive or supersede"):
        retire_requirement(root, "SwRS-default-001")
    approved.write_text(
        approved.read_text(encoding="utf-8").replace(
            "req_lifecycle: approved", "req_lifecycle: draft"
        ),
        encoding="utf-8",
    )
    (project / "src").mkdir()
    (project / "src" / "app.py").write_text(
        "# @implements_req SwRS-default-001\n", encoding="utf-8"
    )
    with pytest.raises(RequirementError, match=r"markers in src/app\.py"):
        retire_requirement(root, "SwRS-default-001")
    assert approved.exists()
    assert load_config(root)["retired_ids"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S3
def test_validation_flags_a_requirement_with_a_retired_id(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "retired_ids: []", "retired_ids: [SwRS-default-001]"
        )
    )
    findings = validate_requirements(root)
    assert any("SwRS-default-001 is listed in retired_ids" in finding for finding in findings)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="not_a_list", value="retired_ids: SwRS-default-001")
@Parametrization.case(name="non_string_item", value="retired_ids: [1]")
def test_malformed_retired_ids_are_rejected(tmp_path: Path, value: str) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(config.read_text(encoding="utf-8").replace("retired_ids: []", value))
    with pytest.raises(RequirementError, match="invalid retired_ids"):
        load_config(root)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-006#S1
def test_scaffold_config_declares_empty_retired_ids_and_merge_unions_them(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    assert "retired_ids: []" in (root / "config.yml").read_text(encoding="utf-8")
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("retired_ids: []", "retired_ids: [A-1]")
    )
    source = tmp_path / "import.yml"
    source.write_text("retired_ids: [A-1, B-2]\ncustom: true\n", encoding="utf-8")
    assert merge_config(root, source) == []
    merged = load_config(root)
    assert merged["retired_ids"] == ["A-1", "B-2"]
    assert merged["custom"] is True


# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-011#S2
def test_cli_retire_requires_confirmation_and_reports_refusals(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    draft = make_swrs(root, "Draft")
    runner = CliRunner()
    refused = runner.invoke(okfreq, ["retire", "SwRS-default-002", "--path", str(root)])
    assert refused.exit_code != 0
    assert "pass --yes" in refused.output
    assert draft.exists()
    unknown = runner.invoke(okfreq, ["retire", "SwRS-default-099", "--path", str(root), "--yes"])
    assert unknown.exit_code != 0
    assert "unknown requirement" in unknown.output
    done = runner.invoke(
        okfreq,
        ["retire", "SwRS-default-002", "--path", str(root), "--reason", "duplicate", "--yes"],
    )
    assert done.exit_code == 0, done.output
    assert "Retired SwRS-default-002" in done.output
    assert not draft.exists()
    again = runner.invoke(
        okfreq,
        [
            "new",
            "swrs",
            "Next",
            "--description",
            "The service SHALL write.",
            "--project",
            "demo",
            "--derives-from",
            "StRS-default-001",
            "--path",
            str(root),
        ],
    )
    assert again.exit_code == 0
    assert "SwRS-default-003.md" in again.output


def test_retire_preserves_comments_and_formatting_of_an_existing_config(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    config = root / "config.yml"
    original = config.read_text(encoding="utf-8").replace("retired_ids: []\n", "")
    config.write_text("# project policy\n" + original, encoding="utf-8")
    retire_requirement(root, "SwRS-default-001")
    text = config.read_text(encoding="utf-8")
    assert text.startswith("# project policy\n" + original.rstrip("\n"))
    assert text.endswith("retired_ids:\n- SwRS-default-001\n")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S4
def test_retired_numbers_of_other_scopes_and_wide_numbers_are_handled(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace(
            "retired_ids: []", "retired_ids: [StRS-other-900, StRS-default-1200, junk]"
        ),
        encoding="utf-8",
    )
    created = create_requirement(
        root, "StRS", "Wide", "A user can export.", project="demo", scope="default", origin="native"
    )
    assert created.name == "StRS-default-1201.md"


# --- supersession and relates_to ---------------------------------------------


def make_family(tmp_path: Path) -> tuple[Path, dict[str, Path]]:
    """Return a bundle with StRS-default-001 and SwRS-default-001..003."""
    root = make_bundle(tmp_path)
    add_requirements(root)
    make_swrs(root, "Second")
    make_swrs(root, "Third")
    paths = {path.stem: path for path in (tiers_path(root) / "swrs").glob("SwRS-*.md")}
    return root, paths


def set_fields(path: Path, **updates: object) -> None:
    """Rewrite frontmatter fields of one requirement, keeping the body and its status."""
    frontmatter, body = extract_frontmatter(path.read_text(encoding="utf-8"))
    data = make_yaml().load(frontmatter)
    for key, value in updates.items():
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
    if "req_lifecycle" in updates and "status" in data:
        data["status"] = STATUS_PROJECTION.get(str(data["req_lifecycle"]), data["status"])
    path.write_text(f"---\n{dump_yaml(data)}---\n{body}", encoding="utf-8")


def frontmatter_of(path: Path) -> dict:
    return load_requirements(path.parents[2])[path.stem][1]


def swrs_path(identifier: str) -> str:
    """Return the ``superseded_by`` path of a SwRS of the family, from ``tiers/``."""
    return f"/swrs/{identifier}.md"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S1
def test_supersede_writes_the_main_replacement_as_a_path_and_the_others_as_ids(
    tmp_path: Path,
) -> None:
    root, paths = make_family(tmp_path)
    old = paths["SwRS-default-001"]
    before = extract_frontmatter(old.read_text(encoding="utf-8"))[1]
    uuid = frontmatter_of(old)["uuid"]
    result = CliRunner().invoke(
        okfreq,
        ["supersede", "SwRS-default-001", "SwRS-default-002", "SwRS-default-003"]
        + ["--path", str(root), "--yes"],
    )
    assert result.exit_code == 0, result.output
    assert "Main replacement (superseded_by): SwRS-default-002" in result.output
    assert "Other replacements (replaced_by): SwRS-default-003" in result.output
    data = frontmatter_of(old)
    assert data["req_lifecycle"] == "superseded"
    assert data["superseded_by"] == swrs_path("SwRS-default-002")
    assert data["replaced_by"] == ["SwRS-default-003"]
    assert data["uuid"] == uuid
    after = extract_frontmatter(old.read_text(encoding="utf-8"))[1]
    assert strip_links_section(after) == strip_links_section(before)
    assert "- Superseded by:\n  - [SwRS-default-002](SwRS-default-002.md)" in after
    assert "- Replaced by:\n  - [SwRS-default-003](SwRS-default-003.md)" in after
    text = old.read_text("utf-8")
    assert "superseded_by: /swrs/SwRS-default-002.md\n" in text
    assert "replaced_by:\n- SwRS-default-003\n" in text
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S1
def test_supersede_with_one_replacement_drops_replaced_by_and_any_older_value(
    tmp_path: Path,
) -> None:
    root, paths = make_family(tmp_path)
    old = paths["SwRS-default-001"]
    set_fields(
        old,
        req_lifecycle="superseded",
        superseded_by=["SwRS-default-002"],
        replaced_by=["SwRS-default-002"],
    )
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-003"])
    data = frontmatter_of(old)
    assert data["superseded_by"] == swrs_path("SwRS-default-003")
    assert "replaced_by" not in data
    assert validate_requirements(root) == []


@Parametrization.autodetect_parameters()
@Parametrization.case(name="itself", args=["SwRS-default-001"], match="cannot supersede itself")
@Parametrization.case(name="unknown", args=["SwRS-default-009"], match="unknown replacement")
@Parametrization.case(
    name="repeated",
    args=["SwRS-default-002", "SwRS-default-002"],
    match="duplicate replacement",
)
@Parametrization.case(
    name="main_twice",
    args=["SwRS-default-002", "SwRS-default-003", "SwRS-default-002"],
    match="duplicate replacement",
)
@Parametrization.case(name="none", args=[], match="at least one replacement")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S4
# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S2
def test_supersede_refuses_bad_replacements_without_writing(
    tmp_path: Path, args: list[str], match: str
) -> None:
    root, paths = make_family(tmp_path)
    before = paths["SwRS-default-001"].read_text(encoding="utf-8")
    with pytest.raises(RequirementError, match=match):
        supersede_requirement(root, "SwRS-default-001", args)
    assert paths["SwRS-default-001"].read_text(encoding="utf-8") == before


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S4
# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S2
def test_supersede_refuses_a_cycle_and_an_unknown_target(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-002"])
    supersede_requirement(root, "SwRS-default-002", ["SwRS-default-003"])
    before = paths["SwRS-default-003"].read_text(encoding="utf-8")
    with pytest.raises(RequirementError, match="cycle: SwRS-default-001 -> SwRS-default-002"):
        supersede_requirement(root, "SwRS-default-003", ["SwRS-default-001"])
    assert paths["SwRS-default-003"].read_text(encoding="utf-8") == before
    with pytest.raises(RequirementError, match="unknown requirement"):
        supersede_requirement(root, "SwRS-default-009", ["SwRS-default-001"])
    runner = CliRunner()
    result = runner.invoke(okfreq, ["supersede", "SwRS-default-003", "--path", str(root), "--yes"])
    assert result.exit_code != 0


# @tests_req SwRS-OKFSCHEMA-OKFREQ-007#S2
def test_cli_supersede_requires_a_replacement_and_confirmation(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    before = paths["SwRS-default-001"].read_text(encoding="utf-8")
    runner = CliRunner()
    assert runner.invoke(okfreq, ["supersede", "SwRS-default-001", "--path", str(root)]).exit_code
    result = runner.invoke(
        okfreq, ["supersede", "SwRS-default-001", "SwRS-default-002", "--path", str(root)]
    )
    assert result.exit_code != 0 and "--yes" in result.output
    assert paths["SwRS-default-001"].read_text(encoding="utf-8") == before


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="superseded_without_replacement",
    fields={"req_lifecycle": "superseded"},
    expected="lifecycle superseded requires superseded_by",
)
@Parametrization.case(
    name="superseded_with_an_empty_value",
    fields={"req_lifecycle": "superseded", "superseded_by": ""},
    expected="lifecycle superseded requires superseded_by",
)
@Parametrization.case(
    name="replacement_on_an_active_requirement",
    fields={"superseded_by": "/swrs/SwRS-default-002.md"},
    expected="superseded_by is only valid when lifecycle is superseded",
)
@Parametrization.case(
    name="replaced_by_without_superseded_by",
    fields={"replaced_by": ["SwRS-default-002"]},
    expected="replaced_by is only valid beside superseded_by",
)
@Parametrization.case(
    name="unknown_main_replacement",
    fields={"req_lifecycle": "superseded", "superseded_by": "/swrs/SwRS-default-009.md"},
    expected="unknown superseded_by target /swrs/SwRS-default-009.md",
)
@Parametrization.case(
    name="unknown_other_replacement",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-002.md",
        "replaced_by": ["SwRS-default-009"],
    },
    expected="unknown replaced_by target SwRS-default-009",
)
@Parametrization.case(
    name="self_replacement",
    fields={"req_lifecycle": "superseded", "superseded_by": "/swrs/SwRS-default-001.md"},
    expected="a requirement must not be replaced by itself (SwRS-default-001)",
)
@Parametrization.case(
    name="self_in_replaced_by",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-002.md",
        "replaced_by": ["SwRS-default-001"],
    },
    expected="a requirement must not be replaced by itself (SwRS-default-001)",
)
@Parametrization.case(
    name="repeated_in_replaced_by",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-002.md",
        "replaced_by": ["SwRS-default-003", "SwRS-default-003"],
    },
    expected="duplicate replacement SwRS-default-003",
)
@Parametrization.case(
    name="main_replacement_repeated_in_replaced_by",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-002.md",
        "replaced_by": ["SwRS-default-002"],
    },
    expected="duplicate replacement SwRS-default-002",
)
@Parametrization.case(
    name="replaced_by_not_a_list",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-002.md",
        "replaced_by": "SwRS-default-003",
    },
    expected="replaced_by must be a list of requirement IDs",
)
@Parametrization.case(
    name="superseded_by_not_a_path",
    fields={"req_lifecycle": "superseded", "superseded_by": {"id": "SwRS-default-002"}},
    expected="superseded_by must be the path of one requirement",
)
@Parametrization.case(
    name="relates_to_unknown",
    fields={"relates_to": ["SwRS-default-009"]},
    expected="unknown relates_to target SwRS-default-009",
)
@Parametrization.case(
    name="relates_to_self",
    fields={"relates_to": ["SwRS-default-001"]},
    expected="relates_to must not reference the requirement itself",
)
@Parametrization.case(
    name="relates_to_scalar",
    fields={"relates_to": "SwRS-default-002"},
    expected="relates_to must be a list of requirement IDs",
)
@Parametrization.case(
    name="relates_to_repeated",
    fields={"relates_to": ["SwRS-default-002", "SwRS-default-002"]},
    expected="duplicate relates_to target SwRS-default-002",
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S3
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S4
def test_validation_rejects_inconsistent_relations(
    tmp_path: Path, fields: dict, expected: str
) -> None:
    root, paths = make_family(tmp_path)
    set_fields(paths["SwRS-default-001"], **fields)
    findings = validate_requirements(root)
    assert any(expected in finding for finding in findings), findings
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1
    assert CliRunner().invoke(okfreq, ["lint", str(root)]).exit_code != 0


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S4
def test_validation_rejects_a_supersession_cycle(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    for old, new in (("001", "002"), ("002", "003"), ("003", "001")):
        set_fields(
            paths[f"SwRS-default-{old}"],
            req_lifecycle="superseded",
            superseded_by=swrs_path(f"SwRS-default-{new}"),
        )
    cycles = [f for f in validate_requirements(root) if "supersession cycle" in f]
    assert len(cycles) == 1
    assert (
        "SwRS-default-001 -> SwRS-default-002 -> SwRS-default-003 -> SwRS-default-001"
        in (cycles[0])
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S4
def test_a_cycle_through_replaced_by_is_rejected(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(
        paths["SwRS-default-001"],
        req_lifecycle="superseded",
        superseded_by=swrs_path("SwRS-default-003"),
        replaced_by=["SwRS-default-002"],
    )
    set_fields(
        paths["SwRS-default-002"],
        req_lifecycle="superseded",
        superseded_by=swrs_path("SwRS-default-001"),
    )
    cycles = [f for f in validate_requirements(root) if "supersession cycle" in f]
    assert len(cycles) == 1 and "SwRS-default-001 -> SwRS-default-002" in cycles[0]


def test_a_chain_of_replacements_is_valid(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(
        paths["SwRS-default-001"],
        req_lifecycle="superseded",
        superseded_by=swrs_path("SwRS-default-002"),
    )
    set_fields(
        paths["SwRS-default-002"],
        req_lifecycle="superseded",
        superseded_by=swrs_path("SwRS-default-003"),
    )
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_a_list_in_superseded_by_is_an_error_with_one_block_per_replacement(
    tmp_path: Path,
) -> None:
    root, paths = make_family(tmp_path)
    old = paths["SwRS-default-001"]
    set_fields(
        old, req_lifecycle="superseded", superseded_by=["SwRS-default-002", "SwRS-default-003"]
    )
    findings = [f for f in validate_requirements(root) if "superseded_by is a list" in f]
    assert len(findings) == 1, findings
    message = findings[0]
    assert str(old) in message
    assert "The order of the old list means nothing" in message
    assert "a reader who follows a link to this document" in message
    for identifier, other in (("002", "003"), ("003", "002")):
        assert f"      superseded_by: /swrs/SwRS-default-{identifier}.md" in message
        assert f"      replaced_by: [SwRS-default-{other}]" in message
    assert "req_lifecycle: draft" in message
    # W23 is not given as well, and the schema (which now refuses a list) is the other error.
    assert not any(f.startswith("W23 ") for f in validate_requirements(root))
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1 and "superseded_by is a list" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_an_id_in_superseded_by_is_an_error_with_the_same_text(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(
        paths["SwRS-default-001"], req_lifecycle="superseded", superseded_by="SwRS-default-002"
    )
    findings = validate_requirements(root)
    message = next(f for f in findings if "is the ID 'SwRS-default-002', not a path" in f)
    assert "superseded_by: /swrs/SwRS-default-002.md" in message
    assert "replaced_by:" not in message  # one item: one block, no replaced_by
    assert not any(f.startswith("W23 ") for f in findings)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_a_schema_that_declares_a_list_is_named_with_the_properties_to_write(
    tmp_path: Path,
) -> None:
    root, paths = make_family(tmp_path)
    schema_file = tiers_path(root) / "_schema" / "base.schema.yaml"
    schema = make_yaml().load(schema_file.read_text(encoding="utf-8"))
    schema["properties"]["superseded_by"] = {"type": "array", "items": {"type": "string"}}
    schema_file.write_text(dump_yaml(schema), encoding="utf-8")
    set_fields(
        paths["SwRS-default-001"], req_lifecycle="superseded", superseded_by=["SwRS-default-002"]
    )
    message = next(f for f in validate_requirements(root) if "superseded_by is a list" in f)
    assert "_schema/base.schema.yaml" in message
    assert "superseded_by: {type: string}" in message
    assert "replaced_by: {type: array, items: {type: string}}" in message


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_the_old_single_id_and_list_are_no_longer_read(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(
        paths["SwRS-default-001"], req_lifecycle="superseded", superseded_by=["SwRS-default-002"]
    )
    assert graph(root)["superseded_by"]["SwRS-default-001"] is None
    assert graph(root)["supersedes"]["SwRS-default-002"] == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S2
def test_update_coverage_generates_supersedes_and_detects_stale_values(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    update_coverage(root)
    assert all("supersedes" not in path.read_text(encoding="utf-8") for path in paths.values())
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-002", "SwRS-default-003"])
    assert update_coverage(root, check=True)
    assert update_coverage(root)
    for replacement in ("SwRS-default-002", "SwRS-default-003"):
        assert frontmatter_of(paths[replacement])["supersedes"] == ["SwRS-default-001"]
    assert "supersedes" not in frontmatter_of(paths["SwRS-default-001"])
    assert update_coverage(root, check=True) == []
    result = CliRunner().invoke(okfreq, ["update-coverage", str(root), "--check"])
    assert result.exit_code == 0
    # A hand-edited value is stale, and is repaired.
    set_fields(paths["SwRS-default-002"], supersedes=["SwRS-default-009"])
    assert update_coverage(root, check=True) == [str(paths["SwRS-default-002"])]
    update_coverage(root)
    assert frontmatter_of(paths["SwRS-default-002"])["supersedes"] == ["SwRS-default-001"]
    # Re-targeting empties the old backlink instead of dropping the field.
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-003"])
    update_coverage(root)
    assert frontmatter_of(paths["SwRS-default-002"])["supersedes"] == []
    assert frontmatter_of(paths["SwRS-default-003"])["supersedes"] == ["SwRS-default-001"]


def test_supersedes_is_not_written_when_it_is_not_a_generated_field(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    config = root / "config.yml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("derived_by, supersedes,", "derived_by,"),
        encoding="utf-8",
    )
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-002"])
    update_coverage(root)
    assert "supersedes" not in frontmatter_of(paths["SwRS-default-002"])
    assert graph(root)["supersedes"]["SwRS-default-002"] == ["SwRS-default-001"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S6
def test_graph_and_report_expose_the_new_relations(tmp_path: Path) -> None:
    from jsonschema import Draft202012Validator

    from okf_schema.okfreq.core import report_schema

    root, paths = make_family(tmp_path)
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-002", "SwRS-default-003"])
    set_fields(paths["SwRS-default-002"], relates_to=["StRS-default-001", "SwRS-default-003"])
    result = graph(root)
    assert result["errors"] == []
    assert result["superseded_by"]["SwRS-default-001"] == "SwRS-default-002"
    assert result["superseded_by"]["SwRS-default-002"] is None
    assert result["replaced_by"]["SwRS-default-001"] == ["SwRS-default-003"]
    assert result["supersedes"]["SwRS-default-003"] == ["SwRS-default-001"]
    assert result["relates_to"]["SwRS-default-002"] == ["StRS-default-001", "SwRS-default-003"]
    assert result["relates_to"]["SwRS-default-003"] == []  # authored on one side only
    cli = CliRunner().invoke(okfreq, ["graph", str(root), "--json"])
    assert json.loads(cli.output)["supersedes"]["SwRS-default-002"] == ["SwRS-default-001"]
    payload = report(root)
    Draft202012Validator(report_schema()).validate(payload)
    records = {record["id"]: record for record in payload["requirements"]}
    assert payload["format_version"] == 3
    assert records["SwRS-default-001"]["superseded_by"] == "SwRS-default-002"
    assert records["SwRS-default-001"]["replaced_by"] == ["SwRS-default-003"]
    assert records["SwRS-default-002"]["superseded_by"] is None
    assert records["SwRS-default-002"]["replaced_by"] == []
    assert records["SwRS-default-002"]["supersedes"] == ["SwRS-default-001"]
    assert records["SwRS-default-002"]["relates_to"] == ["StRS-default-001", "SwRS-default-003"]
    assert records["StRS-default-001"]["relates_to"] == []


def test_graph_reports_unknown_relation_targets(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(paths["SwRS-default-001"], relates_to=["nope"])
    assert any("unknown relates_to target nope" in e for e in graph(root)["errors"])
    assert CliRunner().invoke(okfreq, ["graph", str(root)]).exit_code == 1


@Parametrization.autodetect_parameters()
@Parametrization.case(name="relates_to", fields={"relates_to": ["SwRS-default-001"]})
@Parametrization.case(
    name="superseded_by_path",
    fields={"req_lifecycle": "superseded", "superseded_by": "/swrs/SwRS-default-001.md"},
)
@Parametrization.case(
    name="replaced_by",
    fields={
        "req_lifecycle": "superseded",
        "superseded_by": "/swrs/SwRS-default-003.md",
        "replaced_by": ["SwRS-default-001"],
    },
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S6
def test_retire_refuses_a_requirement_referenced_by_a_relation(
    tmp_path: Path, fields: dict
) -> None:
    root, paths = make_family(tmp_path)
    set_fields(paths["SwRS-default-002"], **fields)
    with pytest.raises(RequirementError, match="referenced by SwRS-default-002"):
        retire_requirement(root, "SwRS-default-001")
    assert paths["SwRS-default-001"].exists()


def test_scaffold_schema_annotates_the_relation_fields(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    base = make_yaml().load((tiers_path(root) / "_schema" / "base.schema.yaml").read_text("utf-8"))
    for field in ("replaced_by", "supersedes", "relates_to"):
        prop = base["properties"][field]
        assert prop["type"] == "array"
        assert prop["items"]["x-okf-link"]["resolution"] == "filename-stem"
    main = base["properties"]["superseded_by"]
    assert main["type"] == "string"
    assert main["x-okf-link"]["resolution"] == "path-field"
    assert main["x-okf-link"]["link-projection"] == "Superseded by"
    assert base["properties"]["replaced_by"]["items"]["x-okf-link"]["link-projection"] == (
        "Replaced by"
    )
    assert "supersedes" in load_config(root)["generated_fields"]
    assert "supersedes" in (root / "config.yml").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S3
def test_empty_superseded_by_counts_as_missing(tmp_path: Path) -> None:
    root, paths = make_family(tmp_path)
    set_fields(paths["SwRS-default-001"], req_lifecycle="superseded", superseded_by="")
    findings = validate_requirements(root)
    assert any("lifecycle superseded requires superseded_by" in f for f in findings)
    assert not any("superseded_by is a list" in f for f in findings)


def _set_fields(document: Path, **fields: object) -> None:
    """Rewrite authored frontmatter fields of one requirement document."""
    frontmatter, body = extract_frontmatter(document.read_text(encoding="utf-8"))
    assert frontmatter is not None
    data = make_yaml().load(frontmatter)
    data.update(fields)
    if "req_lifecycle" in fields and "status" in data:
        data["status"] = STATUS_PROJECTION[str(data["req_lifecycle"])]
    document.write_text(f"---\n{dump_yaml(data)}---\n{body}", encoding="utf-8")


def _edit_config(root: Path, old: str, new: str) -> None:
    config = root / "config.yml"
    text = config.read_text(encoding="utf-8")
    assert old in text
    config.write_text(text.replace(old, new), encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S4
def test_generated_config_states_tiers_lock_and_lifecycle_field(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    config = load_config(root)

    assert config["tiers"]["StRS"]["approval_lock"] is True
    assert config["tiers"]["SwRS"]["approval_lock"] is False
    assert config["lifecycle"] == {"field": "req_lifecycle"}
    assert "levels" not in config
    assert lifecycle_values(root, config) == [
        "draft",
        "proposed",
        "approved",
        "deprecated",
        "superseded",
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S4
def test_lifecycle_values_come_from_the_schema_enum_unless_legacy_values_are_set(
    tmp_path: Path,
) -> None:
    root = make_bundle(tmp_path)
    schema = tiers_path(root) / "_schema" / "base.schema.yaml"
    schema.write_text(
        schema.read_text(encoding="utf-8").replace(
            "    - superseded\n", "    - superseded\n    - retired\n"
        ),
        encoding="utf-8",
    )
    assert lifecycle_values(root, load_config(root))[-1] == "retired"

    _edit_config(root, "  field: req_lifecycle\n", "  values: [draft, proposed]\n")
    assert lifecycle_values(root, load_config(root)) == ["draft", "proposed"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S1
def test_legacy_levels_key_is_read_and_cannot_be_mixed_with_tiers(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    # Anchored to the top-level key: ``wording.sections.tiers`` is another setting.
    _edit_config(root, "\ntiers:\n", "\nlevels:\n")
    add_requirements(root)
    assert validate_requirements(root) == []

    _edit_config(root, "levels:\n", "tiers: {}\nlevels:\n")
    with pytest.raises(RequirementError, match="both tiers and the legacy levels"):
        load_config(root)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="tier_default", scope="other", expected=(False, "tier@x.org"))
@Parametrization.case(name="scope_owner", scope="ui", expected=(False, "scope@x.org"))
@Parametrization.case(name="scope_tier", scope="api", expected=(True, "api@x.org"))
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S5
def test_owner_policy_prefers_scope_tier_then_scope_then_tier(
    scope: str, expected: tuple[bool, str]
) -> None:
    config = {
        "tiers": {
            "SwRS": {"derives_from": ["StRS"], "approval_lock": False, "owner_email": "tier@x.org"}
        },
        "scopes": {
            "ui": {"owner_email": "scope@x.org"},
            "api": {
                "owner_email": "scope@x.org",
                "tiers": {"SwRS": {"approval_lock": True, "owner_email": "api@x.org"}},
            },
        },
    }

    assert owner_policy(config, "SwRS", scope) == expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S5
def test_lock_defaults_to_top_tiers_when_unset() -> None:
    config = {"tiers": {"StRS": {"derives_from": []}, "SwRS": {"derives_from": ["StRS"]}}}

    assert owner_policy(config, "StRS", "default") == (True, None)
    assert owner_policy(config, "SwRS", "default") == (False, None)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S5
def test_default_owner_email_is_generated_and_removed_with_the_config(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    strs, swrs = add_requirements(root)
    _edit_config(root, "approval_lock: true}", "approval_lock: true, owner_email: po@x.org}")

    update_coverage(root)
    assert load_requirements(root)["StRS-default-001"][1]["default_owner_email"] == "po@x.org"
    assert "default_owner_email" not in load_requirements(root)["SwRS-default-001"][1]

    _edit_config(root, ", owner_email: po@x.org}", "}")
    assert update_coverage(root) == [str(strs)]
    assert "default_owner_email" not in load_requirements(root)["StRS-default-001"][1]
    assert swrs.is_file()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S6
def test_approved_requirement_needs_the_owner_agreement_fields(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    strs, _ = add_requirements(root)
    _set_fields(strs, req_lifecycle="approved", owner_email="po@x.org")

    findings = validate_requirements(root)
    assert len(findings) == 1
    assert "requires approved_by and approved_at" in findings[0]
    assert "(po@x.org)" in findings[0]
    assert "a coding agent never decides it alone" in findings[0]
    assert "request the owner's review" in findings[0]

    _set_fields(strs, approved_by="po@x.org", approved_at="2026-10-28")
    findings = validate_requirements(root)
    assert len(findings) == 1
    assert "approved_at must be an ISO 8601 datetime" in findings[0]

    _set_fields(strs, approved_at="2026-10-28T09:00:00+01:00")
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S6
def test_approved_is_refused_where_approval_lock_is_false(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, swrs = add_requirements(root)
    write_markers(root, "SwRS-default-001")
    _set_fields(
        swrs,
        req_lifecycle="approved",
        approved_by="po@x.org",
        approved_at="2026-10-28T09:00:00+01:00",
    )

    findings = validate_requirements(root)
    assert len(findings) == 1
    assert "approval_lock is false" in findings[0]

    _edit_config(
        root,
        "  default: {source_dirs: [src], test_dirs: [tests]}",
        "  default: {source_dirs: [src], test_dirs: [tests], tiers: {SwRS: {approval_lock: true}}}",
    )
    assert validate_requirements(root) == []


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="lock", setting="approval_lock: yes-please", match="approval_lock must be true or false"
)
@Parametrization.case(
    name="owner", setting="owner_email: nobody", match="owner_email is not an email address"
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S7
def test_malformed_ownership_settings_are_reported(
    tmp_path: Path, setting: str, match: str
) -> None:
    root = make_bundle(tmp_path)
    _edit_config(root, "approval_lock: false}", f"approval_lock: false}}\n  SwRT: {{{setting}}}")

    assert any(match in finding for finding in validate_requirements(root))


def test_new_can_start_a_requirement_as_proposed(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    result = CliRunner().invoke(
        okfreq,
        [
            "new",
            "strs",
            "Export",
            "--description",
            "The tool SHALL export.",
            "--project",
            "p",
            "--lifecycle",
            "proposed",
            "--path",
            str(root),
        ],
    )

    assert result.exit_code == 0, result.output
    assert load_requirements(root)["StRS-default-001"][1]["req_lifecycle"] == "proposed"
    with pytest.raises(RequirementError, match="starts as draft or proposed"):
        create_requirement(
            root,
            "StRS",
            "X",
            "The tool SHALL x.",
            project="p",
            scope="default",
            origin="native",
            lifecycle="approved",
        )


@Parametrization.autodetect_parameters()
@Parametrization.case(name="legacy_import", destination="tiers", incoming="levels")
@Parametrization.case(name="legacy_destination", destination="levels", incoming="tiers")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S2
def test_config_merge_normalizes_legacy_levels_to_tiers(
    tmp_path: Path, destination: str, incoming: str
) -> None:
    root = make_bundle(tmp_path)
    _edit_config(root, "\ntiers:\n", f"\n{destination}:\n")
    source = tmp_path / "import.yml"
    source.write_text(
        f"{incoming}:\n  SwRT: {{folder: swrt, prefix: SwRT, derives_from: [SwRS]}}\n",
        encoding="utf-8",
    )

    assert merge_config(root, source) == []
    text = (root / "config.yml").read_text(encoding="utf-8")
    assert "levels:" not in text
    config = load_config(root)
    assert list(config["tiers"]) == ["StRS", "SwRS", "SwRT"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S2
def test_config_merge_refuses_a_legacy_lifecycle_values_list_over_a_field(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    source = tmp_path / "import.yml"
    source.write_text("lifecycle:\n  values: [draft, done]\n", encoding="utf-8")

    assert merge_config(root, source) == ["lifecycle.values"]
    assert load_config(root)["lifecycle"] == {"field": "req_lifecycle"}

    source.write_text("tiers: {}\nlevels: {}\n", encoding="utf-8")
    with pytest.raises(RequirementError, match="both tiers and the legacy levels"):
        merge_config(root, source)


@Parametrization.autodetect_parameters()
@Parametrization.case(name="case_insensitive_scope", scope="API", expected=(True, "api@x.org"))
@Parametrization.case(name="unknown_scope", scope="nowhere", expected=(False, "tier@x.org"))
@Parametrization.case(
    name="null_scope_lock_falls_back", scope="web", expected=(False, "tier@x.org")
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S5
def test_owner_policy_scope_matching_and_null_lock(scope: str, expected: tuple[bool, str]) -> None:
    config = {
        "tiers": {
            "SwRS": {"derives_from": ["StRS"], "approval_lock": False, "owner_email": "tier@x.org"}
        },
        "scopes": {
            "api": {"tiers": {"SwRS": {"approval_lock": True, "owner_email": "api@x.org"}}},
            "web": {"tiers": {"SwRS": {"approval_lock": None}}},
        },
    }

    assert owner_policy(config, "SwRS", scope) == expected


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S5
def test_null_lock_everywhere_and_custom_top_tier_default_to_lockable() -> None:
    config = {
        "tiers": {"Need": {"folder": "need", "approval_lock": None}},
        "scopes": {"default": {"tiers": {"Need": {"approval_lock": None}}}},
    }

    assert owner_policy(config, "Need", "default") == (True, None)
    assert owner_policy({"tiers": {"Goal": {"folder": "goal"}}}, "Goal", "x") == (True, None)


def test_new_rejects_an_unknown_initial_lifecycle(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    result = CliRunner().invoke(
        okfreq,
        ["new", "strs", "Export", "--description", "The tool SHALL export.", "--project", "p"]
        + ["--lifecycle", "bogus", "--path", str(root)],
    )

    assert result.exit_code != 0
    assert "Invalid value for '--lifecycle'" in result.output
    assert load_requirements(root) == {}


@Parametrization.autodetect_parameters()
@Parametrization.case(name="deprecated", lifecycle="deprecated", extra={})
@Parametrization.case(
    name="superseded",
    lifecycle="superseded",
    extra={"superseded_by": "/swrs/SwRS-default-002.md"},
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S6
def test_retired_requirement_may_keep_its_approval_record(
    tmp_path: Path, lifecycle: str, extra: dict
) -> None:
    root, paths = make_family(tmp_path)
    set_fields(
        paths["SwRS-default-001"],
        req_lifecycle=lifecycle,
        approved_by="po@x.org",
        approved_at="2026-10-28T09:00:00+01:00",
        **extra,
    )

    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-013#S3
def test_lifecycle_field_names_a_custom_frontmatter_field(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _edit_config(root, "  field: req_lifecycle\n", "  field: state\n")
    schema = tiers_path(root) / "_schema" / "base.schema.yaml"
    text = schema.read_text(encoding="utf-8")
    assert "\n  req_lifecycle:\n" in text and "\n- req_lifecycle\n" in text
    schema.write_text(
        text.replace("\n  req_lifecycle:\n", "\n  state:\n").replace(
            "\n- req_lifecycle\n", "\n- state\n"
        ),
        encoding="utf-8",
    )
    runner = CliRunner()
    for title in ("Report export", "Report import"):
        result = runner.invoke(
            okfreq,
            ["new", "strs", title, "--description", "The tool SHALL move data.", "--project", "p"]
            + ["--user-need", "Users move data.", "--lifecycle", "proposed", "--path", str(root)],
        )
        assert result.exit_code == 0, result.output
    created = load_requirements(root)["StRS-default-001"][1]
    assert (created["state"], created["status"]) == ("proposed", "stable")
    assert "req_lifecycle" not in created
    assert validate_requirements(root) == []

    supersede_requirement(root, "StRS-default-001", ["StRS-default-002"])
    archived = runner.invoke(okfreq, ["archive", "StRS-default-002", "--path", str(root), "--yes"])
    assert archived.exit_code == 0, archived.output
    requirements = load_requirements(root)
    assert requirements["StRS-default-001"][1]["state"] == "superseded"
    assert requirements["StRS-default-002"][1]["state"] == "deprecated"
    assert requirements["StRS-default-002"][1]["status"] == "deprecated"
    assert "req_lifecycle" not in requirements["StRS-default-002"][1]
    assert validate_requirements(root) == []


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S3
def test_init_scaffold_declares_navigable_references(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    schemas = tiers_path(root) / "_schema"
    base = make_yaml().load((schemas / "base.schema.yaml").read_text(encoding="utf-8"))
    swrs = make_yaml().load((schemas / "swrs.schema.yaml").read_text(encoding="utf-8"))
    for field in ("derives_from", "derived_by", "depends_on"):
        link = base["properties"][field]["items"]["x-okf-link"]
        assert (link["resolution"], link["syntax"]) == ("filename-stem", "plain")
    swrs_properties = swrs["allOf"][1]["properties"]
    for field in ("implemented_in_files", "tested_in_files"):
        link = swrs_properties[field]["items"]["x-okf-link"]
        assert (link["resolution"], link["syntax"]) == ("project-relative", "plain")
    assert "x-okf-link" not in base["properties"].get("external_id", {})


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S3
def test_report_shows_unhealthy_requirements_in_their_own_metrics(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    _, swrs = add_requirements(root)
    healthy = report(root)
    assert healthy["legacy"]["structural_traceability"]["graph_errors"] == 0
    assert healthy["marker_coverage"]["missing_tests"] == [swrs.stem]
    assert healthy["totals"]["combined_coverage_percent"] == 0.0

    swrs.write_text(
        swrs.read_text(encoding="utf-8").replace("StRS-default-001", "missing"), encoding="utf-8"
    )
    unhealthy = report(root)
    assert unhealthy["legacy"]["structural_traceability"]["graph_errors"] > 0
    assert unhealthy["marker_coverage"]["missing_tests"] == [swrs.stem]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S1
def test_validate_succeeds_on_a_conforming_graph_and_counts_requirements(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    add_requirements(root)
    runner = CliRunner()

    validated = runner.invoke(okfreq, ["validate", str(root)])
    assert validated.exit_code == 0, validated.output
    assert "2 requirements, 0 errors, 0 warnings" in validated.output
    as_json = json.loads(runner.invoke(okfreq, ["validate", str(root), "--json"]).output)
    assert as_json["requirements"] == 2
    assert as_json["errors"] == []
    assert runner.invoke(okfreq, ["lint", str(root)]).exit_code == 0


# @tests_req SwRS-OKFSCHEMA-OKFREQ-005#S3
def test_prose_warnings_never_change_the_validation_exit_status(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    create_requirement(
        root,
        "StRS",
        "Export reports",
        "The reporting capability SHALL let users export a report.",
        project="demo",
        scope="default",
        origin="native",
    )
    runner = CliRunner()

    plain = runner.invoke(okfreq, ["validate", str(root)])
    prose = runner.invoke(okfreq, ["validate", str(root), "--prose"])

    assert plain.exit_code == prose.exit_code == 0, prose.output
    assert "W002 " not in plain.output
    assert "W002 " in prose.output
    assert "0 errors" in prose.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-014#S5
def test_an_annex_under_tiers_is_an_error_that_names_both_ways_out(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    (tiers_path(root) / "swrs" / "NOTES.md").write_text("# Notes\n", encoding="utf-8")
    result = CliRunner().invoke(okfreq, ["validate", str(root)])
    assert result.exit_code == 1
    assert "NOTES.md" in result.output
    assert "Restore the requirement's frontmatter" in result.output
    assert "move it outside tiers/" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S5
def test_init_declares_okf_0_3_and_force_keeps_an_existing_version(tmp_path: Path) -> None:
    root = make_bundle(tmp_path)
    index = tiers_path(root) / "index.md"
    assert 'okf_version: "0.3"' in index.read_text(encoding="utf-8").replace("'", '"')
    index.write_text('---\nokf_version: "0.2"\n---\n\n# Mine\n', encoding="utf-8")
    result = CliRunner().invoke(okfreq, ["init", str(tmp_path), "--force"])
    assert result.exit_code == 0, result.output
    assert 'okf_version: "0.2"' in index.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Unchanged values are not rewritten (OKF 0.3 section 4)
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S1
def test_update_coverage_rewrites_only_changed_keys_and_is_stable(tmp_path: Path) -> None:
    """A hand-written quirk in one key keeps its bytes while generated keys are updated."""
    root, paths = make_family(tmp_path)
    target = paths["SwRS-default-002"]
    text = target.read_text(encoding="utf-8")
    quirky = text.replace("\ntitle: ", "\ntitle:    ", 1)
    assert quirky != text
    target.write_text(quirky, encoding="utf-8")
    update_coverage(root)
    after = target.read_text(encoding="utf-8")
    assert "\ntitle:    " in after
    assert update_coverage(root) == []
    assert target.read_text(encoding="utf-8") == after


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S1
def test_render_frontmatter_keeps_the_bytes_of_unchanged_keys() -> None:
    """Only the key that changes is written again; the body and other lines keep their bytes."""
    from okf_schema.okfreq.core import _render_frontmatter

    text = (
        "---\ntitle:   'Quoted   title'\n# a comment\ncount: 0x1F\n"
        "derived_by: [A, B]\ntail:  kept\n---\n\nBody.\n"
    )
    assert _render_frontmatter(text, {"derived_by": ["A", "B"]}) == text
    rendered = _render_frontmatter(text, {"derived_by": ["C"]})
    assert rendered == (
        "---\ntitle:   'Quoted   title'\n# a comment\ncount: 0x1F\n"
        "derived_by:\n- C\ntail:  kept\n---\n\nBody.\n"
    )
    removed = _render_frontmatter(text, {"derived_by": None})
    assert removed == (
        "---\ntitle:   'Quoted   title'\n# a comment\ncount: 0x1F\ntail:  kept\n---\n\nBody.\n"
    )


def _pasted_requirement_blocks(message: str) -> list[list[str]]:
    """Return the ``superseded_by`` (and ``replaced_by``) lines of each block of *message*."""
    blocks: list[list[str]] = []
    for line in message.splitlines():
        line = line.strip()
        if line.startswith("superseded_by: /"):
            blocks.append([line])
        elif line.startswith("replaced_by: [") and blocks:
            blocks[-1].append(line)
    return blocks


def _paste_block(path: Path, block: list[str]) -> None:
    """Write the fields of one block into a requirement, as the message tells to."""
    updates: dict[str, object] = {"req_lifecycle": "superseded"}
    for line in block:
        key, _, value = line.partition(": ")
        updates[key] = make_yaml().load(value)
    set_fields(path, superseded_by=None, replaced_by=None)
    set_fields(path, **updates)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_pasting_any_of_three_blocks_the_last_included_leaves_no_error(tmp_path: Path) -> None:
    """The error for a list of three gives one block each; pasting the last one fixes it."""
    root, paths = make_family(tmp_path)
    make_swrs(root, "Fourth")
    items = ["SwRS-default-002", "SwRS-default-003", "SwRS-default-004"]
    old = paths["SwRS-default-001"]
    set_fields(old, req_lifecycle="superseded", superseded_by=items)
    message = next(f for f in validate_requirements(root) if "superseded_by is a list" in f)
    blocks = _pasted_requirement_blocks(message)
    assert [block[0] for block in blocks] == [f"superseded_by: /swrs/{item}.md" for item in items]
    assert blocks[-1][1] == "replaced_by: [SwRS-default-002, SwRS-default-003]"
    for item in items:
        assert f"Item [{items.index(item)}] '{item}':" in message
    for block in reversed(blocks):  # the last one first
        _paste_block(old, block)
        assert validate_requirements(root) == []
        assert frontmatter_of(old)["superseded_by"] == block[0].partition(": ")[2]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_a_list_item_that_matches_no_requirement_or_several_is_shown_as_such(
    tmp_path: Path,
) -> None:
    """An item that is no requirement ID and no file, or two files, has nothing to paste."""
    root, paths = make_family(tmp_path)
    twin = tiers_path(root) / "swrs"
    for number, folder in ((11, "x"), (12, "y")):
        (twin / folder).mkdir()
        text = paths["SwRS-default-003"].read_text(encoding="utf-8")
        copy = twin / folder / "twin.md"
        copy.write_text(text, encoding="utf-8")
        set_fields(
            copy, id=f"SwRS-default-0{number}", uuid=f"{number:08d}-0000-4000-8000-000000000000"
        )
    set_fields(
        paths["SwRS-default-001"],
        req_lifecycle="superseded",
        superseded_by=["SwRS-default-099", "twin", "SwRS-default-002"],
    )
    message = next(f for f in validate_requirements(root) if "superseded_by is a list" in f)
    assert "Item [0] 'SwRS-default-099':" in message
    assert "matches no file in the bundle; there is nothing to paste for it." in message
    assert "Item [1] 'twin':" in message
    assert "matches several files; there is nothing to paste for it." in message
    assert "candidate: /swrs/x/twin.md" in message
    assert "candidate: /swrs/y/twin.md" in message
    assert _pasted_requirement_blocks(message) == [
        [
            "superseded_by: /swrs/SwRS-default-002.md",
            "replaced_by: [SwRS-default-099, twin]",
        ]
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S5
def test_applying_the_schema_change_the_error_names_removes_the_error(tmp_path: Path) -> None:
    """The properties the message gives for the schema file clear the schema error."""
    root, paths = make_family(tmp_path)
    schema_file = tiers_path(root) / "_schema" / "base.schema.yaml"
    schema = make_yaml().load(schema_file.read_text(encoding="utf-8"))
    schema["properties"]["superseded_by"] = {"type": "array", "items": {"type": "string"}}
    schema["properties"].pop("replaced_by", None)
    schema_file.write_text(dump_yaml(schema), encoding="utf-8")
    old = paths["SwRS-default-001"]
    set_fields(old, req_lifecycle="superseded", superseded_by="/swrs/SwRS-default-002.md")
    errors = validate_requirements(root)
    assert any("superseded_by" in f and "array" in f for f in errors), errors
    message = next(f for f in validate_requirements(root) if "_schema/base.schema.yaml" in f)
    lines = [line.strip() for line in message.splitlines()]
    start = next(i for i, line in enumerate(lines) if line.startswith("superseded_by: {type:"))
    applied = make_yaml().load(schema_file.read_text(encoding="utf-8"))
    for line in lines[start : start + 2]:
        key, _, value = line.partition(": ")
        applied["properties"][key] = make_yaml().load(value)
    schema_file.write_text(dump_yaml(applied), encoding="utf-8")
    assert validate_requirements(root) == []


@Parametrization.autodetect_parameters()
@Parametrization.case(name="linked_swrs_none", mode="linked-swrs", count=0)
@Parametrization.case(name="linked_swrs_one", mode="linked-swrs", count=1)
@Parametrization.case(name="linked_swrs_three", mode="linked-swrs", count=3)
@Parametrization.case(name="validation_test_none", mode="linked-swrs-and-validation-test", count=0)
@Parametrization.case(name="validation_test_one", mode="linked-swrs-and-validation-test", count=1)
@Parametrization.case(name="validation_test_three", mode="linked-swrs-and-validation-test", count=3)
@Parametrization.case(
    name="acceptance_paths_none", mode="linked-swrs-and-acceptance-paths", count=0
)
@Parametrization.case(name="acceptance_paths_one", mode="linked-swrs-and-acceptance-paths", count=1)
@Parametrization.case(
    name="acceptance_paths_three", mode="linked-swrs-and-acceptance-paths", count=3
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S6
def test_report_is_format_version_3_in_every_mode_and_the_schema_refuses_2(
    tmp_path: Path, mode: str, count: int
) -> None:
    from jsonschema import Draft202012Validator

    from okf_schema.okfreq.core import report_schema

    root, paths = make_family(tmp_path)
    make_swrs(root, "Fourth")
    _edit_config(root, "strs_test_coverage_mode: linked-swrs", f"strs_test_coverage_mode: {mode}")
    targets = ["SwRS-default-002", "SwRS-default-003", "SwRS-default-004"][:count]
    if targets:
        supersede_requirement(root, "SwRS-default-001", targets)
    payload = report(root)
    assert payload["format_version"] == 3
    assert payload["coverage_definition"]["stakeholder_test_coverage_mode"] == mode
    schema = report_schema()
    Draft202012Validator(schema).validate(payload)
    record = next(r for r in payload["requirements"] if r["id"] == "SwRS-default-001")
    assert record["superseded_by"] == (targets[0] if targets else None)
    assert record["replaced_by"] == targets[1:]
    old_version = {**payload, "format_version": 2}
    assert not Draft202012Validator(schema).is_valid(old_version)
    assert Draft202012Validator(schema).is_valid(payload)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-012#S1
def test_okfreq_writers_keep_line_feeds_and_crlf_files(tmp_path: Path) -> None:
    """A written requirement has no CRLF it did not have, and keeps the ones it had."""
    root, paths = make_family(tmp_path)
    supersede_requirement(root, "SwRS-default-001", ["SwRS-default-002"])
    assert b"\r" not in paths["SwRS-default-001"].read_bytes()
    dos = paths["SwRS-default-003"]
    dos.write_bytes(dos.read_bytes().replace(b"\n", b"\r\n"))
    set_fields_before = dos.read_bytes()
    supersede_requirement(root, "SwRS-default-003", ["SwRS-default-002"])
    written = dos.read_bytes()
    assert written != set_fields_before
    assert written.count(b"\n") == written.count(b"\r\n")


# ---------------------------------------------------------------- scope titles and descriptions
def _scoped(tmp_path: Path, scopes: str) -> Path:
    from tests.scope_support import scoped_bundle

    return scoped_bundle(tmp_path, scopes)


def _scope_rows(markdown: str) -> list[list[str]]:
    """Return the cells of the rows of the "By scope" table, header first."""
    section = markdown.split("## By scope\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in line.strip("|").split(" | ")] for line in lines]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_scope_descriptions_keep_only_the_allowed_values_in_file_order() -> None:
    from okf_schema.okfreq.core import scope_descriptions

    config = {
        "scopes": {
            "b": {"title": "  B  ", "description": "One *line*.", "apart": True},
            "a": {"title": None, "description": None, "apart": None},
            "c": {"title": "", "description": 3, "apart": "yes"},
            "d": {"apart": False},
            "e": {"apart": True},
            "f": None,
            2024: {"title": "Year"},
        }
    }
    assert scope_descriptions(config) == {
        "b": {"title": "B", "description": "One *line*.", "apart": True},
        "e": {"apart": True},
        "2024": {"title": "Year"},
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S1
def test_scope_order_is_described_then_configured_then_natural() -> None:
    from okf_schema.okfreq.core import scope_order

    config = {
        "scopes": {"z": {}, "d": {"title": "D"}, "y": {}, "b": {"description": "B"}, "ghost": {}}
    }
    scopes = ["a10", "a9", "y", "b", "d", "z", "Extra"]
    assert scope_order(config, scopes) == ["d", "b", "z", "y", "a9", "a10", "Extra"]
    # With nothing described, today's order: configured in file order, then natural order.
    plain = {"scopes": {"z": {}, "y": {}}}
    assert scope_order(plain, scopes) == ["z", "y", "a9", "a10", "b", "d", "Extra"]
    assert scope_order({}, ["b", "a"]) == ["a", "b"]
    assert scope_order({"scopes": None}, ["b", "a"]) == ["a", "b"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S7
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S4
def test_json_report_carries_the_keys_a_scope_has_as_source_text(tmp_path: Path) -> None:
    from jsonschema import Draft202012Validator

    from okf_schema.okfreq.core import report_schema
    from tests.scope_support import DESCRIBED

    root = _scoped(tmp_path, DESCRIBED)
    payload = report(root)
    assert payload["format_version"] == 3
    scopes = payload["scopes"]
    assert sorted(scopes) == ["alpha", "beta", "gamma"]
    assert scopes["beta"]["title"] == "Beta *area*"
    assert scopes["beta"]["description"] == (
        "The **second** area, see `source_dirs` and [docs](https://example.org/beta)."
    )
    assert "apart" not in scopes["beta"]
    assert (scopes["alpha"]["title"], scopes["alpha"]["apart"]) == ("Alpha", True)
    assert not {"title", "description", "apart"} & set(scopes["gamma"])
    assert scopes["gamma"]["configured"] is True
    schema = report_schema()
    Draft202012Validator(schema).validate(payload)
    properties = schema["$defs"]["scope"]["properties"]
    assert {"title", "description", "apart"} <= set(properties)
    assert not {"title", "description", "apart"} & set(schema["$defs"]["scope"]["required"])
    # A report made before this change, with none of the keys, stays valid.
    old = json.loads(json.dumps(payload))
    for entry in old["scopes"].values():
        for key in ("title", "description", "apart"):
            entry.pop(key, None)
    Draft202012Validator(schema).validate(old)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S6
def test_a_report_treats_a_wrong_scope_value_as_absent(tmp_path: Path) -> None:
    from tests.scope_support import write_scopes

    root = _scoped(tmp_path, "scopes:\n  alpha: {source_dirs: [src]}\n")
    write_scopes(root, "scopes:\n  alpha: {title: '', description: 3, apart: maybe}\n")
    payload = report(root)
    assert not {"title", "description", "apart"} & set(payload["scopes"]["alpha"])
    destination = tmp_path / "report.md"
    write_markdown_report(root, destination)
    assert "| Scope | Requirements |" in destination.read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S7
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S4
def test_markdown_report_gains_title_and_description_columns_in_the_file_order(
    tmp_path: Path,
) -> None:
    from tests.scope_support import DESCRIBED, write_scopes

    root = _scoped(tmp_path, DESCRIBED)
    destination = tmp_path / "report.md"
    write_markdown_report(root, destination)
    markdown = destination.read_text(encoding="utf-8")
    rows = _scope_rows(markdown)
    assert rows[0] == [
        "Scope",
        "Title",
        "Description",
        "Requirements",
        "Source",
        "Tests",
        "Combined",
    ]
    assert rows[1] == ["---", "---", "---", "---:", "---:", "---:", "---:"]
    assert [row[0] for row in rows[2:]] == ["beta", "alpha", "gamma"]
    # The title is plain text, escaped; the description stays Markdown as written.
    assert rows[2][1] == r"Beta \*area\*"
    assert (
        rows[2][2] == "The **second** area, see `source_dirs` and [docs](https://example.org/beta)."
    )
    assert rows[4][1:3] == ["", ""]
    # The other two tables keep the identifier a requirement carries.
    assert "| alpha | StRS | StRS-default-001 |" in markdown
    # A pipe and a line break must not break the table; markup in a title is escaped.
    write_scopes(
        root,
        "scopes:\n  alpha:\n    title: 'A | <b>&</b> #1 \\ _x_ [y]'\n"
        "    description: |\n      one | two\n      three `a|b`\n",
    )
    write_markdown_report(root, destination)
    row = next(r for r in _scope_rows(destination.read_text(encoding="utf-8")) if r[0] == "alpha")
    assert row[1] == r"A \| \<b\>\&\</b\> \#1 \\ \_x\_ \[y\]"
    assert row[2] == r"one \| two three `a\|b`"
    assert len(row) == 7


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S3
def test_markdown_report_is_unchanged_when_no_scope_is_described(tmp_path: Path) -> None:
    from tests.scope_support import BARE

    root = _scoped(tmp_path, BARE)
    destination = tmp_path / "report.md"
    write_markdown_report(root, destination)
    markdown = destination.read_text(encoding="utf-8")
    rows = _scope_rows(markdown)
    assert rows[0] == ["Scope", "Requirements", "Source", "Tests", "Combined"]
    assert [row[0] for row in rows[2:]] == ["alpha", "beta", "gamma"]
    # Alphabetical and case-sensitive, as before: capitals sort first.
    assert sorted(["b", "A", "a"]) == ["A", "a", "b"]
    payload = report(root)
    assert not any(
        {"title", "description", "apart"} & set(entry) for entry in payload["scopes"].values()
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-017#S7
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S4
def test_markdown_report_sorts_undescribed_scopes_after_the_described_ones(
    tmp_path: Path,
) -> None:
    from tests.scope_support import write_scopes

    root = _scoped(tmp_path, "scopes:\n  alpha: {source_dirs: [src]}\n")
    write_scopes(
        root,
        "scopes:\n  gamma: {source_dirs: [src]}\n  beta: {title: Beta}\n"
        "  alpha: {source_dirs: [src]}\n",
    )
    destination = tmp_path / "report.md"
    write_markdown_report(root, destination)
    rows = _scope_rows(destination.read_text(encoding="utf-8"))
    assert [row[0] for row in rows[2:]] == ["beta", "gamma", "alpha"]


# --- retired and exempt requirements in the reports ----------------------------------------------

LINKED, VALIDATION, ACCEPTANCE = (
    "linked-swrs",
    "linked-swrs-and-validation-test",
    "linked-swrs-and-acceptance-paths",
)


def _in_every_mode(function):  # noqa: ANN001, ANN202 - the three coverage modes of one test
    for name, mode in (("acceptance", ACCEPTANCE), ("validation", VALIDATION), ("linked", LINKED)):
        function = Parametrization.case(name=name, mode=mode)(function)
    return Parametrization.autodetect_parameters()(function)


def _set_mode(root: Path, mode: str) -> None:
    """Set the coverage mode once the documents exist, so that none declares scenarios."""
    _edit_config(root, "strs_test_coverage_mode: linked-swrs", f"strs_test_coverage_mode: {mode}")


def _mark(root: Path, implemented: list[str], tested: list[str], use_cases: list[str]) -> None:
    """Write one source and one test file; each use case gets a test and an acceptance marker."""
    source = project_path(root) / "src" / "m.py"
    tests = project_path(root) / "tests" / "test_m.py"
    source.parent.mkdir(exist_ok=True)
    tests.parent.mkdir(exist_ok=True)
    source.write_text("".join(f"# {'@implements_req'} {i}\n" for i in implemented), "utf-8")
    tests.write_text(
        "".join(f"# {'@tests_req'} {i}\n" for i in [*tested, *use_cases])
        + "".join(f"# {'@accepts_req'} {i}\n" for i in use_cases),
        "utf-8",
    )


def _use_case_states(root: Path, out: Path) -> dict[str, dict[str, str]]:
    """Return the state of each use case in the JSON, Markdown and one-page HTML reports."""
    result = CliRunner().invoke(
        okfreq,
        [
            "generate-report",
            str(root),
            "--output-json",
            str(out / "r.json"),
            "--output-summary-md",
            str(out / "r.md"),
            "--html-single",
            str(out / "one.html"),
        ],
    )
    assert result.exit_code == 0, result.output
    records = json.loads((out / "r.json").read_text(encoding="utf-8"))["requirements"]
    markdown = (out / "r.md").read_text(encoding="utf-8")
    single = (out / "one.html").read_text(encoding="utf-8")
    cells = [line.split("|") for line in markdown.splitlines() if line.startswith("| default |")]
    return {
        "json": {
            r["id"]: r["stakeholder_test_coverage"]["status"]
            for r in records
            if r["tier"] == "StRS" and r["frontmatter"]["req_lifecycle"] == "draft"
        },
        "markdown": {c[3].strip(): c[5].split()[-1] for c in cells if c[2].strip() == "StRS"},
        "html": {
            r["id"]: "covered" if states(single, r["id"])[1] == "yes" else "missing"
            for r in records
            if r["tier"] == "StRS" and r["frontmatter"]["req_lifecycle"] == "draft"
        },
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S6
# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S7
@_in_every_mode
def test_reports_leave_out_retired_requirements_and_read_the_tests_of_exempt_ones(
    tmp_path: Path, mode: str
) -> None:
    root = make_bundle(tmp_path / "requirements")
    replaced, all_retired, dropped, exempt_tested, exempt_untested = (
        _make(root, "StRS", title).stem
        for title in ("Replaced", "All retired", "Dropped", "Exempt tested", "Exempt untested")
    )
    live = _make(root, "SwRS", "Live", [replaced]).stem
    old = _make(root, "SwRS", "Old", [replaced])
    _retire(old, "superseded", superseded_by=live)
    gone = _make(root, "SwRS", "Gone", [replaced])
    _retire(gone, "deprecated", annotation_exemption=True, exemption_reason="declarative")
    # Its test must not cover a use case that has nothing left in force.
    past = _make(root, "SwRS", "Past", [all_retired])
    _retire(past, "deprecated")
    archived = _make(root, "SwRS", "Archived", [all_retired])
    _retire(archived, "archived")
    orphan = _make(root, "SwRS", "Orphan", [dropped]).stem
    # A declared path, so that summing a retired StRS would show in the ``paths`` totals.
    _retire(
        next(root.rglob(f"{dropped}.md")), "deprecated", scenarios=[{"id": "S1", "title": "Drop"}]
    )
    exempt = {"annotation_exemption": True, "exemption_reason": "declarative"}
    with_test = _make(root, "SwRS", "With test", [exempt_tested], **exempt).stem
    without_test = _make(root, "SwRS", "Without test", [exempt_untested], **exempt).stem
    use_cases = [replaced, all_retired, dropped, exempt_tested, exempt_untested]
    _set_mode(root, mode)
    marked = [f"{i}#S1" if i == dropped else i for i in use_cases]
    _mark(root, [live], [live, past.stem, orphan, with_test], marked)

    data = report(root)
    records = {r["id"]: r for r in data["requirements"]}
    linked = {
        i: {c["id"]: c["status"] for c in records[i]["stakeholder_test_coverage"]["linked_swrs"]}
        for i in use_cases
    }
    old_mode = mode != ACCEPTANCE
    assert linked[replaced] == {live: "covered"}
    assert linked[all_retired] == {}
    assert linked[exempt_tested] == {with_test: "covered" if old_mode else "exempt"}
    assert linked[exempt_untested] == {without_test: "missing" if old_mode else "exempt"}
    expected = {
        replaced: "covered",
        all_retired: "missing",
        exempt_tested: "covered",
        exempt_untested: "missing" if old_mode else "covered",
    }
    assert _use_case_states(root, tmp_path / "out") == {
        "json": expected,
        "markdown": expected,
        "html": expected,
    }
    covered = sum(status == "covered" for status in expected.values())
    assert data["stakeholder_test_coverage"]["requirements"] == 4
    assert data["stakeholder_test_coverage"]["covered"] == covered
    if not old_mode:
        assert data["stakeholder_test_coverage"]["paths"] == {
            key: sum(records[i]["stakeholder_test_coverage"]["paths"][key] for i in expected)
            for key in ("total", "tested", "accepted")
        }
    for identifier in (old.stem, gone.stem, past.stem, archived.stem):
        assert records[identifier]["coverage_target"] is False
    for identifier in (with_test, without_test):
        assert records[identifier]["coverage_target"] is False
    assert [e["id"] for e in data["marker_coverage"]["exemptions"]] == [with_test, without_test]
    # The retired requirement keeps its record: its lifecycle, links and files.
    assert records[past.stem]["frontmatter"]["req_lifecycle"] == "deprecated"
    assert records[past.stem]["derives_from"] == [all_retired]
    assert records[past.stem]["tests"]["files"] == ["tests/test_m.py"]
    assert "retired requirements" in data["coverage_definition"]["population"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S6
@_in_every_mode
def test_report_figures_before_and_after_a_requirement_is_superseded(
    tmp_path: Path, mode: str
) -> None:
    root = make_bundle(tmp_path / "requirements")
    use_case = _make(root, "StRS", "Export").stem
    new = _make(root, "SwRS", "New", [use_case]).stem
    old = _make(root, "SwRS", "Old", [use_case], scope="legacy").stem
    _mark(root, [new, old], [new], [use_case])
    _set_mode(root, mode)

    def figures() -> tuple[object, ...]:
        data = report(root)
        totals, markers = data["totals"], data["marker_coverage"]
        record = next(r for r in data["requirements"] if r["id"] == old)
        return (
            [totals["requirements"], totals["coverage_target_requirements"], totals["tested"]],
            totals["combined_coverage_percent"],
            sorted(data["scopes"]),
            markers["missing_implementation"],
            markers["missing_tests"],
            data["stakeholder_test_coverage"]["covered"],
            record["coverage_target"],
            record["implementation"]["files"],
        )

    assert figures() == (
        [3, 2, 1], 50.0, ["default", "legacy"], [], [old], 0, True, ["src/m.py"]
    )  # fmt: skip

    supersede_requirement(root, old, [new])

    # A scope with nothing in force is no row any more.
    assert figures() == ([2, 1, 1], 100.0, ["default"], [], [], 1, False, ["src/m.py"])
    destination = tmp_path / "report.md"
    write_markdown_report(root, destination)
    assert old not in destination.read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-004#S6
def test_report_reads_retired_from_the_configured_lifecycle_field(tmp_path: Path) -> None:
    root = make_bundle(tmp_path / "requirements")
    use_case = _make(root, "StRS", "Export").stem
    rule = _make(root, "SwRS", "Rule", [use_case])
    _set_fields(rule, state="archived")
    assert report(root)["totals"]["requirements"] == 2
    _edit_config(root, "field: req_lifecycle", "field: state")

    data = report(root)

    assert data["totals"]["requirements"] == 1
    assert data["totals"]["coverage_target_requirements"] == 0
