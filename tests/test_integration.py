"""Integration tests for okf-schema end-to-end workflows."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from okf_schema.api import (
    format_bundle,
    graph_bundle,
    index_bundle,
    search_bundle,
    stats_bundle,
    validate_bundle,
)
from okf_schema.cli import cli
from okf_schema.okfkb.cli import kb
from okf_schema.okfreq.cli import okfreq


def test_end_to_end_workflow_full_workflow(tmp_path: Path) -> None:
    """Run a complete workflow from empty to indexed bundle."""
    runner = CliRunner()
    project = tmp_path / "project"

    # 1. init
    result = runner.invoke(cli, ["init", str(project)])
    assert result.exit_code == 0
    bundle = project / "bundle"
    assert bundle.is_dir()

    # 2. new concept in a subdirectory
    result = runner.invoke(
        cli,
        [
            "new",
            "--path",
            str(bundle),
            "--name",
            "guides/getting-started",
            "--type",
            "guide",
            "--title",
            "Getting Started",
        ],
    )
    assert result.exit_code == 0
    concept = bundle / "guides" / "getting-started.md"
    assert concept.exists()

    # 3. validate (should pass)
    report = validate_bundle(bundle)
    assert report.is_conformant

    # 4. format (should be no-op for newly created concept, generated block included)
    written = concept.read_bytes()
    assert "generated:\n  by: ''\n  at: '" in concept.read_text(encoding="utf-8")
    results = format_bundle(bundle)
    assert all(not r.changed for r in results)
    assert concept.read_bytes() == written

    # 5. index
    updates = index_bundle(bundle)
    assert any(u.action in ("created", "updated") for u in updates)

    # 6. search
    results = search_bundle(bundle, "started")
    assert len(results) == 1
    assert results[0].title == "Getting Started"

    # 7. graph (no links yet)
    graph = graph_bundle(bundle)
    assert graph == {}

    # 8. stats
    stats = stats_bundle(bundle)
    assert stats.total_concepts >= 1
    assert stats.total_files >= 1


def test_end_to_end_workflow_install_skills_keeps_families_isolated(tmp_path: Path) -> None:
    """Each public installer installs only its owned skill family."""
    runner = CliRunner()
    core_destination = tmp_path / "core-skills"
    kb_destination = tmp_path / "kb-skills"
    req_destination = tmp_path / "req-skills"

    assert runner.invoke(cli, ["install-skills", str(core_destination)]).exit_code == 0
    assert runner.invoke(kb, ["install-skills", str(kb_destination)]).exit_code == 0
    assert runner.invoke(okfreq, ["install-skills", str(req_destination)]).exit_code == 0

    assert (core_destination / "okf-schema" / "SKILL.md").is_file()
    assert not (core_destination / "okfkb" / "SKILL.md").exists()
    assert (kb_destination / "okfkb" / "SKILL.md").is_file()
    assert (kb_destination / "okfkb-gardening" / "SKILL.md").is_file()
    assert not (kb_destination / "okfreq" / "SKILL.md").exists()
    assert (req_destination / "okfreq" / "SKILL.md").is_file()
    assert (req_destination / "okfreq-gardening" / "SKILL.md").is_file()
    assert (req_destination / "okfreq-setup" / "SKILL.md").is_file()
    assert not (req_destination / "okfkb" / "SKILL.md").exists()
    assert not (tmp_path / "AGENTS.md").exists()
    assert not (tmp_path / "guidelines").exists()


def test_end_to_end_workflow_cli_sequence_on_same_bundle(tmp_path: Path) -> None:
    """Multiple CLI commands on the same bundle produce consistent state."""
    runner = CliRunner()
    project = tmp_path / "project"

    # init
    result = runner.invoke(cli, ["init", str(project)])
    assert result.exit_code == 0
    bundle = project / "bundle"

    # Add concepts via CLI new
    runner.invoke(
        cli,
        ["new", "--path", str(bundle), "--name", "concepts/alpha", "--type", "concept"],
    )
    runner.invoke(
        cli,
        ["new", "--path", str(bundle), "--name", "concepts/beta", "--type", "concept"],
    )

    # index via CLI: the new concepts get their entries
    result = runner.invoke(cli, ["index", "--path", str(bundle)])
    assert result.exit_code == 0, result.output

    # validate via CLI
    result = runner.invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 0
    assert "conformant" in result.output

    # list via CLI
    result = runner.invoke(cli, ["list", "--path", str(bundle)])
    assert result.exit_code == 0
    assert "alpha" in result.output
    assert "beta" in result.output

    # stats via CLI
    result = runner.invoke(cli, ["stats", "--path", str(bundle)])
    assert result.exit_code == 0
    assert "concepts" in result.output
    assert "Health:" in result.output


# @tests_req StRS-OKFSCHEMA-CORE-002#S2
def test_end_to_end_workflow_format_then_validate_consistency(tmp_path: Path) -> None:
    """Formatting should not introduce validation errors."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text(
        '---\nokf_version: "0.1"\n---\n\n# Bundle\n',
        encoding="utf-8",
    )
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test\ntags: [[a, b], c]\n---\n\nBody.\n",
        encoding="utf-8",
    )

    # A nested list is valid OKF 0.3: no error before formatting
    report_before = validate_bundle(bundle)
    assert report_before.errors == []

    # Format
    format_bundle(bundle)

    # No error after formatting either
    report_after = validate_bundle(bundle)
    assert report_after.errors == []


def test_end_to_end_workflow_index_regenerates_all_indices(tmp_path: Path) -> None:
    """index_bundle creates index.md in every directory with markdown."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    sub = bundle / "sub"
    sub.mkdir()
    (sub / "concept.md").write_text(
        "---\ntype: concept\ntitle: Sub Concept\n---\n\nBody.\n",
        encoding="utf-8",
    )

    updates = index_bundle(bundle)
    actions = {u.action for u in updates}
    assert "created" in actions
    # Both root and sub should have index.md
    assert (bundle / "index.md").exists()
    assert (sub / "index.md").exists()


def test_end_to_end_workflow_graph_with_cross_references(tmp_path: Path) -> None:
    """graph_bundle correctly maps cross-references between concepts."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntype: concept\ntitle: A\n---\n\nLink to [B](b.md).\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntype: concept\ntitle: B\n---\n\nLink to [A](a.md).\n",
        encoding="utf-8",
    )

    graph = graph_bundle(bundle)
    assert "a.md" in graph
    assert "b.md" in graph
    assert "b.md" in graph["a.md"]
    assert "a.md" in graph["b.md"]


def test_end_to_end_workflow_search_across_multiple_fields(tmp_path: Path) -> None:
    """search_bundle finds matches in title, description, type, and tags."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "c1.md").write_text(
        "---\ntype: guide\ntitle: Alpha Guide\n"
        "description: Learn alpha\ntags: [tutorial]\n---\n\nBody.\n",
        encoding="utf-8",
    )
    (bundle / "c2.md").write_text(
        "---\ntype: reference\ntitle: Beta Ref\n"
        "description: Beta details\ntags: [alpha]\n---\n\nBody.\n",
        encoding="utf-8",
    )

    # Search by title
    assert len(search_bundle(bundle, "alpha")) == 2
    # Search by type
    assert len(search_bundle(bundle, "guide")) == 1
    # Search by tag
    assert len(search_bundle(bundle, "tutorial")) == 1
    # Search by description
    assert len(search_bundle(bundle, "details")) == 1


def test_end_to_end_workflow_stats_computes_all_metrics(tmp_path: Path) -> None:
    """stats_bundle returns accurate counts for a known bundle."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text("# Index\n", encoding="utf-8")
    (bundle / "a.md").write_text(
        "---\ntype: concept\ntitle: A\ntags: [x]\n---\n\n[broken](missing.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntype: concept\ntitle: B\ntags: [x, y]\n---\n\nBody.\n",
        encoding="utf-8",
    )

    stats = stats_bundle(bundle)
    assert stats.total_files == 3
    assert stats.total_concepts == 2
    # index.md is reserved and skipped for frontmatter counting
    assert stats.files_without_frontmatter == 0
    assert stats.total_links == 1


def test_end_to_end_workflow_validate_with_ref_schema(tmp_path: Path) -> None:
    """Validation works when schemas use $ref to external files."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()

    base = schema_dir / "_base.schema.yaml"
    base.write_text(
        "type: object\nproperties:\n  type:\n    type: string\n"
        "  title:\n    type: string\nrequired:\n  - type\n",
        encoding="utf-8",
    )
    concept = schema_dir / "concept.schema.yaml"
    concept.write_text(
        "$ref: _base.schema.yaml\n",
        encoding="utf-8",
    )

    (bundle / "index.md").write_text(
        '---\nokf_version: "0.1"\n---\n\n# Index\n',
        encoding="utf-8",
    )
    (bundle / "guides").mkdir()
    (bundle / "guides" / "idea.md").write_text(
        "---\ntype: concept\ntitle: Idea\n---\n\nBody.\n",
        encoding="utf-8",
    )

    report = validate_bundle(bundle)
    assert report.is_conformant
    assert not any(f.code == "W6" for f in report.warnings)


# @tests_req StRS-OKFSCHEMA-CORE-001#S1
def test_end_to_end_workflow_init_creates_base_schema_and_validates(tmp_path: Path) -> None:
    """A bundle created with init validates cleanly including _base.schema.yaml."""
    runner = CliRunner()
    project = tmp_path / "project"
    result = runner.invoke(cli, ["init", str(project)])
    assert result.exit_code == 0
    bundle = project / "bundle"

    # Add a concept that matches _base.schema.yaml
    (bundle / "guides").mkdir()
    (bundle / "guides" / "intro.md").write_text(
        "---\ntype: guide\ntitle: Intro\n"
        "description: Getting started\ntags: [intro]\n"
        "timestamp: 2024-01-01T00:00:00Z\n---\n\nBody.\n",
        encoding="utf-8",
    )

    report = validate_bundle(bundle)
    assert report.is_conformant


def test_cli_integration_validate_cli_with_schema_db(tmp_path: Path, schema_db: Path) -> None:
    """CLI validate with --schema-db option works end-to-end."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text(
        '---\nokf_version: "0.1"\n---\n\n# Bundle\n\n- [Test Concept](concepts/concept.md)\n',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test Concept\n---\n\nBody.\n",
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["validate", "--path", str(bundle), "--schema-db", str(schema_db)])
    assert result.exit_code == 0
    assert "conformant" in result.output


def test_cli_integration_show_cli_output(tmp_path: Path) -> None:
    """CLI show displays frontmatter and body."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Shown\n---\n\nBody text here.\n",
        encoding="utf-8",
    )

    result = runner.invoke(cli, ["show", "--path", str(bundle), "concept.md"])
    assert result.exit_code == 0
    assert "type:" in result.output
    assert "Body text here" in result.output


def test_cli_integration_backlinks_cli_output(tmp_path: Path) -> None:
    """CLI backlinks prints one line per backlink."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "react-pattern.md").write_text(
        "---\ntype: concept\ntitle: React Pattern\n---\n\n# React Pattern\n",
        encoding="utf-8",
    )
    (bundle / "chain-of-thought.md").write_text(
        "---\ntype: paper\ntitle: Chain of Thought\n---\n\n"
        "See [React Pattern](react-pattern.md).\n",
        encoding="utf-8",
    )
    (bundle / "toolformer.md").write_text(
        "---\ntype: paper\ntitle: Toolformer\n---\n\nUses [React Pattern](react-pattern.md).\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        cli,
        ["backlinks", "--path", str(bundle), "react-pattern.md"],
    )
    assert result.exit_code == 0
    lines = [line for line in result.output.strip().split("\n") if line]
    assert len(lines) == 2
    assert "react-pattern.md ← chain-of-thought.md" in lines
    assert "react-pattern.md ← toolformer.md" in lines


def test_cli_integration_backlinks_cli_multiple_targets(tmp_path: Path) -> None:
    """CLI backlinks accepts multiple target arguments."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntype: concept\ntitle: A\n---\n\nLink to [B](b.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntype: concept\ntitle: B\n---\n\nLink to [A](a.md)\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        cli,
        ["backlinks", "--path", str(bundle), "a.md", "b.md"],
    )
    assert result.exit_code == 0
    lines = [line for line in result.output.strip().split("\n") if line]
    assert len(lines) == 2
    assert "a.md ← b.md" in lines
    assert "b.md ← a.md" in lines


def test_cli_integration_backlinks_cli_no_backlinks(tmp_path: Path) -> None:
    """CLI backlinks prints a placeholder when no backlinks exist."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "orphan.md").write_text(
        "---\ntype: concept\ntitle: Orphan\n---\n\n# Orphan\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        cli,
        ["backlinks", "--path", str(bundle), "orphan.md"],
    )
    assert result.exit_code == 0
    assert "orphan.md ← ❌" in result.output


def test_cli_integration_backlinks_cli_extensionless_target(tmp_path: Path) -> None:
    """CLI backlinks accepts targets without the .md extension."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "react-pattern.md").write_text(
        "---\ntype: concept\ntitle: React Pattern\n---\n\n# React Pattern\n",
        encoding="utf-8",
    )
    (bundle / "chain-of-thought.md").write_text(
        "---\ntype: paper\ntitle: Chain of Thought\n---\n\n"
        "See [React Pattern](react-pattern.md).\n",
        encoding="utf-8",
    )

    result = runner.invoke(
        cli,
        ["backlinks", "--path", str(bundle), "react-pattern"],
    )
    assert result.exit_code == 0
    assert "react-pattern.md ← chain-of-thought.md" in result.output


def test_cli_integration_backlinks_cli_nonexistent_bundle(tmp_path: Path) -> None:
    """CLI backlinks exits with error for nonexistent bundle."""
    runner = CliRunner()
    missing = tmp_path / "missing"

    result = runner.invoke(
        cli,
        ["backlinks", "--path", str(missing), "a.md"],
    )
    assert result.exit_code == 2
    assert "Error:" in result.output


# ---------------------------------------------------------------------------
# KB subcommand end-to-end workflow
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFKB-002#S1
def test_kb_end_to_end_workflow_kb_init_then_install(tmp_path: Path) -> None:
    """Full KB workflow: init a KB bundle, then install skills into a destination."""
    runner = CliRunner()
    kb_path = tmp_path / "mykb"
    project_path = tmp_path / "project"
    project_path.mkdir()

    # Step 1 — init a KB at kb_path
    result = runner.invoke(cli, ["kb", "init", str(kb_path)])
    assert result.exit_code == 0, f"kb init failed: {result.output}"
    assert (kb_path / "concepts").is_dir()
    assert (kb_path / "index.md").is_file()
    assert (kb_path / "log.md").is_file()

    # Step 2 — install KB skills into project_path
    result = runner.invoke(cli, ["kb", "install-skills", str(project_path)])
    assert result.exit_code == 0, f"kb install-skills failed: {result.output}"

    # Verify the complete family was deployed directly to the requested destination.
    assert (project_path / "okfkb" / "SKILL.md").is_file()
    assert (project_path / "okfkb-record-findings" / "SKILL.md").is_file()
    assert (project_path / "okfkb-distill" / "SKILL.md").is_file()
    assert (project_path / "okfkb-gardening" / "SKILL.md").is_file()
    assert "Destination:" in result.output

    # The retired guidance and project-file mutations are absent.
    assert not (project_path / "guidelines").exists()
    assert not (project_path / "AGENTS.md").exists()


# @tests_req StRS-OKFSCHEMA-OKFKB-001#S2
def test_kb_end_to_end_workflow_kb_update(tmp_path: Path) -> None:
    """okfkb update regenerates indexes and lints a knowledge base."""
    runner = CliRunner()
    kb_path = tmp_path / "mykb"

    # Step 1 — init a KB
    result = runner.invoke(cli, ["kb", "init", str(kb_path)])
    assert result.exit_code == 0, f"kb init failed: {result.output}"

    # Step 2 — add a concept with block-style tags
    concept = kb_path / "concepts" / "test.md"
    concept.parent.mkdir(parents=True, exist_ok=True)
    concept.write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )

    # Step 3 — run update
    result = runner.invoke(cli, ["kb", "update", str(kb_path)])
    assert result.exit_code == 0, f"kb update failed: {result.output}"
    assert "Index:" in result.output
    assert "Linted:" in result.output

    # Verify index was created for concepts/
    assert (kb_path / "concepts" / "index.md").is_file()

    # Verify frontmatter was linted
    text = concept.read_text(encoding="utf-8")
    assert "tags: [a, b]" in text


# @tests_req StRS-OKFSCHEMA-OKFKB-001#S2
def test_kb_end_to_end_workflow_kb_update_check_mode(tmp_path: Path) -> None:
    """okfkb update --check reports changes without modifying files."""
    runner = CliRunner()
    kb_path = tmp_path / "mykb"

    result = runner.invoke(cli, ["kb", "init", str(kb_path)])
    assert result.exit_code == 0

    concept = kb_path / "concepts" / "test.md"
    concept.parent.mkdir(parents=True, exist_ok=True)
    original = "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n"
    concept.write_text(original, encoding="utf-8")

    result = runner.invoke(cli, ["kb", "update", str(kb_path), "--check"])
    assert result.exit_code == 1, f"Expected exit 1 in check mode: {result.output}"
    assert "Would lint:" in result.output
    assert concept.read_text(encoding="utf-8") == original
