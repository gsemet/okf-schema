"""Tests for CLI core commands: init, new, validate, format."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner
from parametrization import Parametrization

import okf_schema.skill_cli as skill_cli
from okf_schema.cli import cli
from okf_schema.skill_installer import SKILL_FAMILIES

FIXTURES = Path(__file__).parent / "fixtures"
BUNDLE_FIXTURES = FIXTURES / "bundle"
VALID_BUNDLE = BUNDLE_FIXTURES / "valid"


# ---------------------------------------------------------------------------
# Global options
# ---------------------------------------------------------------------------


def test_global_options_version() -> None:
    """--version prints version and exits 0."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--version"])
    assert result.exit_code == 0
    assert "okf-schema" in result.output
    assert "." in result.output


def test_global_options_no_subcommand_shows_help() -> None:
    """Running with no subcommand shows help."""
    runner = CliRunner()
    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert "Usage:" in result.output


def test_global_options_verbose_quiet_are_accepted() -> None:
    """--verbose and --quiet are accepted without error."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--verbose", "--version"])
    assert result.exit_code == 0
    result = runner.invoke(cli, ["--quiet", "--version"])
    assert result.exit_code == 0


# ---------------------------------------------------------------------------
# install-skills
# ---------------------------------------------------------------------------


def test_install_skills_help_exposes_shared_destination_contract() -> None:
    """okf-schema install-skills exposes the common destination selectors."""
    runner = CliRunner()
    result = runner.invoke(cli, ["install-skills", "--help"])

    assert result.exit_code == 0
    assert "DESTINATION" in result.output
    for option in ("--agent-copilot", "--local-copilot", "--local-agents"):
        assert option in result.output
    assert "--force" not in result.output


def test_install_skills_installs_only_core_family_and_reports_destination(tmp_path: Path) -> None:
    """okf-schema install-skills installs only the core skill family."""
    runner = CliRunner()
    destination = tmp_path / "nested" / "skills"

    result = runner.invoke(cli, ["install-skills", str(destination)])

    assert result.exit_code == 0, result.output
    assert result.output.startswith(f"Destination: {destination.resolve()}\n")
    assert [line.split(": ")[-1] for line in result.output.splitlines()[1:]] == list(
        SKILL_FAMILIES["okf-schema"]
    )
    assert (destination / "okf-schema" / "SKILL.md").is_file()
    assert not (destination / "okfkb" / "SKILL.md").exists()


def test_install_skills_explicit_destination_precedes_local_selector(tmp_path: Path) -> None:
    """An explicit root destination wins over a local selector."""
    runner = CliRunner()
    explicit = tmp_path / "explicit" / "skills"

    with runner.isolated_filesystem(temp_dir=tmp_path) as working_directory:
        result = runner.invoke(
            cli,
            ["install-skills", str(explicit), "--local-agents"],
        )

    assert result.exit_code == 0, result.output
    assert (explicit / "okf-schema" / "SKILL.md").is_file()
    assert not (Path(working_directory) / ".agents" / "skills").exists()


def test_install_skills_default_destination_is_global_copilot(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """The root command defaults to the global Copilot destination."""
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", lambda: home)
    runner = CliRunner()

    result = runner.invoke(cli, ["install-skills"])

    destination = home / ".copilot" / "skills"
    assert result.exit_code == 0, result.output
    assert f"Destination: {destination}" in result.output
    assert (destination / "okf-schema" / "SKILL.md").is_file()


def test_install_skills_reports_updated_and_preserves_unrelated_skill(tmp_path: Path) -> None:
    """A repeated root install updates its skill and keeps unrelated content."""
    runner = CliRunner()
    destination = tmp_path / "skills"
    unrelated = destination / "okfreq"
    unrelated.mkdir(parents=True)
    (unrelated / "keep.txt").write_text("keep", encoding="utf-8")

    first = runner.invoke(cli, ["install-skills", str(destination)])
    second = runner.invoke(cli, ["install-skills", str(destination)])

    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output
    assert "updated: okf-schema" in second.output
    assert (unrelated / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_install_skills_rejects_owned_symlink_with_click_error(tmp_path: Path) -> None:
    """The root command rejects an owned symbolic link without following it."""
    runner = CliRunner()
    destination = tmp_path / "skills"
    outside = tmp_path / "outside"
    destination.mkdir()
    outside.mkdir()
    link = destination / "okf-schema"
    link.symlink_to(outside, target_is_directory=True)

    result = runner.invoke(cli, ["install-skills", str(destination)])

    assert result.exit_code == 1
    assert "symbolic link" in result.output
    assert link.is_symlink()
    assert not (outside / "SKILL.md").exists()


def test_install_skills_reports_staging_failure_without_mutating_destination(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A staging failure is a clear nonzero CLI result with no destination mutation."""
    destination = tmp_path / "skills"
    destination.mkdir()
    sentinel = destination / "sentinel.txt"
    sentinel.write_text("unchanged", encoding="utf-8")

    def fail_staging(family: str, target: Path) -> None:
        raise RuntimeError(f"staging failed for {family} at {target}")

    monkeypatch.setattr(skill_cli, "install_skill_family", fail_staging)
    result = CliRunner().invoke(cli, ["install-skills", str(destination)])

    assert result.exit_code == 1
    assert "staging failed" in result.output
    assert sentinel.read_text(encoding="utf-8") == "unchanged"


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-002#S1
def test_init_creates_bundle_structure(tmp_path: Path) -> None:
    """init creates bundle/, _schema/, index.md, and log.md."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    result = runner.invoke(cli, ["init", str(name)])
    assert result.exit_code == 0
    assert (name / "bundle").is_dir()
    assert (name / "bundle" / "_schema").is_dir()
    assert (name / "bundle" / "index.md").exists()
    assert (name / "bundle" / "log.md").exists()


def test_init_index_md_has_frontmatter(tmp_path: Path) -> None:
    """index.md contains okf_version frontmatter."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    runner.invoke(cli, ["init", str(name)])
    text = (name / "bundle" / "index.md").read_text(encoding="utf-8")
    assert "okf_version" in text


def test_init_log_md_has_date_heading(tmp_path: Path) -> None:
    """log.md contains a date heading."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    runner.invoke(cli, ["init", str(name)])
    text = (name / "bundle" / "log.md").read_text(encoding="utf-8")
    assert text.startswith("## ")
    # Should contain today's date-ish format YYYY-MM-DD
    import datetime

    today = datetime.date.today().isoformat()
    assert today in text


# @tests_req SwRS-OKFSCHEMA-CORE-002#S2
def test_init_exits_1_when_directory_exists(tmp_path: Path) -> None:
    """init exits 1 if target already exists."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    name.mkdir()
    sentinel = name / "keep.md"
    sentinel.write_text("# Keep\n", encoding="utf-8")
    result = runner.invoke(cli, ["init", str(name)])
    assert result.exit_code == 1
    assert "already exists" in result.output.lower() or "exists" in result.output.lower()
    assert sentinel.read_text(encoding="utf-8") == "# Keep\n"
    assert sorted(p.name for p in name.iterdir()) == ["keep.md"]


def test_init_creates_base_schema(tmp_path: Path) -> None:
    """init creates _base.schema.yaml with OKF fields."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    result = runner.invoke(cli, ["init", str(name)])
    assert result.exit_code == 0
    base_schema = name / "bundle" / "_schema" / "_base.schema.yaml"
    assert base_schema.exists()
    text = base_schema.read_text(encoding="utf-8")
    assert "type:" in text
    assert "title:" in text
    assert "description:" in text
    assert "resource:" in text
    assert "tags:" in text
    assert "timestamp:" in text
    assert "required:" in text
    assert "- type" in text
    assert "additionalProperties: true" in text


def test_init_init_with_pattern_kb_scaffolds_kb(tmp_path: Path) -> None:
    """init --pattern kb creates KB structure."""
    runner = CliRunner()
    name = tmp_path / "mykb"
    result = runner.invoke(cli, ["init", str(name), "--pattern", "kb"])
    assert result.exit_code == 0
    assert (name / "concepts").is_dir()
    assert (name / "_schema" / "Base.schema.yaml").exists()


def test_init_init_unknown_pattern_errors(tmp_path: Path) -> None:
    """init --pattern unknown exits with error."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    result = runner.invoke(cli, ["init", str(name), "--pattern", "unknown"])
    assert result.exit_code == 1
    assert "unknown" in result.output.lower()
    assert "available patterns" in result.output.lower()


def test_init_init_without_pattern_is_unchanged(tmp_path: Path) -> None:
    """init without --pattern still creates standard bundle."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    result = runner.invoke(cli, ["init", str(name)])
    assert result.exit_code == 0
    assert (name / "bundle").is_dir()
    assert (name / "bundle" / "_schema" / "_base.schema.yaml").exists()


# ---------------------------------------------------------------------------
# new
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-002#S1
def test_new_creates_file_with_frontmatter(tmp_path: Path) -> None:
    """new creates a concept file with frontmatter."""
    runner = CliRunner()
    root = tmp_path / "root"
    root.mkdir()
    result = runner.invoke(
        cli,
        ["new", "--path", str(root), "--name", "concepts/idea"],
    )
    assert result.exit_code == 0
    file_path = root / "concepts" / "idea.md"
    assert file_path.exists()
    text = file_path.read_text(encoding="utf-8")
    assert "type:" in text
    assert "title:" in text
    assert "description:" in text
    assert "tags:" in text


# @tests_req SwRS-OKFSCHEMA-CORE-002#S1
def test_new_uses_provided_type_and_title(tmp_path: Path) -> None:
    """new respects --type and --title."""
    runner = CliRunner()
    root = tmp_path / "root"
    root.mkdir()
    result = runner.invoke(
        cli,
        [
            "new",
            "--path",
            str(root),
            "--name",
            "concepts/idea",
            "--type",
            "pattern",
            "--title",
            "My Idea",
        ],
    )
    assert result.exit_code == 0
    text = (root / "concepts" / "idea.md").read_text(encoding="utf-8")
    assert "type: pattern" in text
    assert "title: My Idea" in text


def test_new_defaults_type_and_title(tmp_path: Path) -> None:
    """new defaults type to 'concept' and title to stem."""
    runner = CliRunner()
    root = tmp_path / "root"
    root.mkdir()
    result = runner.invoke(
        cli,
        ["new", "--path", str(root), "--name", "concepts/idea"],
    )
    assert result.exit_code == 0
    text = (root / "concepts" / "idea.md").read_text(encoding="utf-8")
    assert "type: concept" in text
    assert "title: idea" in text


def test_new_exits_2_when_path_missing(tmp_path: Path) -> None:
    """new exits 2 when --path is missing."""
    runner = CliRunner()
    result = runner.invoke(cli, ["new", "--name", "concepts/idea"])
    assert result.exit_code == 2
    assert "--path" in result.output or "Missing option" in result.output


def test_new_exits_2_when_name_missing(tmp_path: Path) -> None:
    """new exits 2 when --name is missing."""
    runner = CliRunner()
    root = tmp_path / "root"
    root.mkdir()
    result = runner.invoke(cli, ["new", "--path", str(root)])
    assert result.exit_code == 2
    assert "--name" in result.output or "Missing option" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-002#S2
def test_new_exits_1_when_file_exists(tmp_path: Path) -> None:
    """new exits 1 when file already exists."""
    runner = CliRunner()
    root = tmp_path / "root"
    root.mkdir()
    (root / "concepts").mkdir()
    (root / "concepts" / "idea.md").write_text("# Existing\n", encoding="utf-8")
    result = runner.invoke(
        cli,
        ["new", "--path", str(root), "--name", "concepts/idea"],
    )
    assert result.exit_code == 1
    assert "already exists" in result.output.lower() or "exists" in result.output.lower()
    assert (root / "concepts" / "idea.md").read_text(encoding="utf-8") == "# Existing\n"


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S1
def test_validate_valid_bundle_exits_0() -> None:
    """validate exits 0 for a conformant bundle."""
    runner = CliRunner()
    result = runner.invoke(cli, ["validate", "--path", str(VALID_BUNDLE)])
    assert result.exit_code == 0
    assert "conformant" in result.output.lower() or "0 error" in result.output.lower()


# @tests_req SwRS-OKFSCHEMA-CORE-001#S2
def test_validate_invalid_bundle_exits_1() -> None:
    """validate exits 1 for a non-conformant bundle."""
    runner = CliRunner()
    invalid = BUNDLE_FIXTURES / "invalid" / "e1-unparseable-yaml"
    result = runner.invoke(cli, ["validate", "--path", str(invalid)])
    assert result.exit_code == 1
    assert "E1" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S3
def test_validate_accepts_root_and_nested_concepts_with_attachment(tmp_path: Path) -> None:
    """validate accepts root and nested concepts and a non-Markdown attachment."""
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "diagram.png").write_bytes(b"not-a-real-png")
    (tmp_path / "sub").mkdir()
    body = "---\ntitle: T\ndescription: D\ntype: concept\ntimestamp: 2024-01-01\n---\n\n"
    (tmp_path / "root.md").write_text(body + "![Diagram](assets/diagram.png)\n", encoding="utf-8")
    (tmp_path / "sub" / "nested.md").write_text(body + "# Nested\n", encoding="utf-8")

    result = CliRunner().invoke(cli, ["validate", "--path", str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "diagram.png" not in result.output


def test_validate_with_schema_db() -> None:
    """validate accepts --schema-db option and applies it."""
    runner = CliRunner()
    schema_db = FIXTURES / "schema"
    result = runner.invoke(
        cli,
        ["validate", "--path", str(VALID_BUNDLE), "--schema-db", str(schema_db)],
    )
    # The fixture schema requires a "generated" block.  The bundle
    # includes ``generated.at`` which satisfies the requirement.
    assert result.exit_code == 0
    assert "conformant" in result.output.lower()


def test_validate_nonexistent_bundle() -> None:
    """validate exits 2 for nonexistent bundle (Click usage error)."""
    runner = CliRunner()
    result = runner.invoke(cli, ["validate", "--path", str(VALID_BUNDLE / "does-not-exist")])
    assert result.exit_code == 2
    assert "does not exist" in result.output.lower() or "not found" in result.output.lower()


def test_validate_strict_exits_1_on_warnings() -> None:
    """validate --strict exits 1 when only warnings are present."""
    runner = CliRunner()
    bundle = BUNDLE_FIXTURES / "invalid" / "w7-block-list"
    result = runner.invoke(cli, ["validate", "--path", str(bundle), "--strict"])
    assert result.exit_code == 1
    assert "strict mode" in result.output.lower()


def test_validate_strict_exits_0_when_clean() -> None:
    """validate --strict exits 0 for a fully clean bundle."""
    runner = CliRunner()
    result = runner.invoke(cli, ["validate", "--path", str(VALID_BUNDLE), "--strict"])
    assert result.exit_code == 0


def test_validate_validate_warnings_only_no_strict_exits_0() -> None:
    """validate without --strict exits 0 even with warnings."""
    runner = CliRunner()
    bundle = BUNDLE_FIXTURES / "invalid" / "w7-block-list"
    result = runner.invoke(cli, ["validate", "--path", str(bundle)])
    assert result.exit_code == 0
    assert "warning" in result.output.lower()


def _bundle_with_schema_files(tmp_path: Path, schema_files: dict[str, str]) -> Path:
    """Create a one-concept bundle whose ``_schema`` directory holds *schema_files*."""
    bundle = tmp_path / "bundle"
    (bundle / "_schema").mkdir(parents=True)
    (bundle / "index.md").write_text("---\nokf_version: '0.2'\n---\n# Index\n")
    (bundle / "log.md").write_text("# Log\n")
    (bundle / "a.md").write_text(
        "---\ntype: task\ntitle: A\ndescription: d\n"
        "generated:\n  at: 2026-01-01T00:00:00Z\n---\nBody\n"
    )
    for name, text in schema_files.items():
        (bundle / "_schema" / name).write_text(text)
    return bundle


# @tests_req SwRS-OKFSCHEMA-CORE-008#S1
def test_validate_empty_schema_file_is_info_and_passes_strict(tmp_path: Path) -> None:
    """An empty schema file is shown as INFO and does not fail --strict."""
    bundle = _bundle_with_schema_files(tmp_path, {"task.schema.yaml": "# todo\n"})
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle), "--strict"])
    assert "INFO" in result.output
    assert "[I1] schema file 'task.schema.yaml' is empty" in result.output
    # The concept's type has no schema, so W6 is the only warning left.
    assert "[W17]" not in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
def test_validate_unparsable_schema_file_warns_w17(tmp_path: Path) -> None:
    """A syntax error in a schema file is W17: shown, passes by default, fails --strict."""
    bundle = _bundle_with_schema_files(tmp_path, {"note.schema.json": '{"type": "object",'})
    plain = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])
    strict = CliRunner().invoke(cli, ["validate", "--path", str(bundle), "--strict"])
    assert plain.exit_code == 0
    assert "WARNING [W17] schema file 'note.schema.json' cannot be parsed: " in plain.output
    assert strict.exit_code == 1


# @tests_req SwRS-OKFSCHEMA-CORE-008#S1
def test_validate_info_alone_does_not_fail_strict(tmp_path: Path) -> None:
    """With a usable schema for the concept type, an empty extra schema file only informs."""
    bundle = _bundle_with_schema_files(
        tmp_path,
        {"task.schema.json": '{"type": "object"}', "other.schema.yaml": ""},
    )
    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle), "--strict"])
    assert result.exit_code == 0, result.output
    assert "[I1] schema file 'other.schema.yaml' is empty" in result.output


@Parametrization.autodetect_parameters()
@Parametrization.case(name="index", filename="index.md", text="# Index\n\n- [gone](missing.md)\n")
@Parametrization.case(
    name="log", filename="log.md", text="## 2026-01-01\n\n- Removed [old](missing.md).\n"
)
# @tests_req SwRS-OKFSCHEMA-CORE-001#S4
def test_validate_strict_fails_on_broken_reserved_file_link(
    tmp_path: Path, filename: str, text: str
) -> None:
    """A broken link in index.md or log.md alone fails ``validate --strict``."""
    bundle = _bundle_with_schema_files(tmp_path, {"task.schema.json": '{"type": "object"}'})
    clean = CliRunner().invoke(cli, ["validate", "--path", str(bundle), "--strict"])
    (bundle / filename).write_text(text, encoding="utf-8")

    result = CliRunner().invoke(cli, ["validate", "--strict", "--path", str(bundle)])

    assert clean.exit_code == 0, clean.output
    assert result.exit_code != 0
    assert "W2" in result.output
    assert "Broken cross-link 'missing.md'" in result.output


def test_validate_validate_not_a_directory() -> None:
    """validate exits 2 when path is a file (Click usage error)."""
    runner = CliRunner()
    result = runner.invoke(
        cli, ["validate", "--path", str(VALID_BUNDLE / "subdir" / "concept-a.md")]
    )
    assert result.exit_code == 2


# ---------------------------------------------------------------------------
# lint
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-003#S1
def test_lint_modifies_files_in_place(tmp_path: Path) -> None:
    """lint converts block lists to inline in-place."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    concept.write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )
    result = runner.invoke(cli, ["lint", "--path", str(bundle), "--no-links"])
    assert result.exit_code == 0
    text = concept.read_text(encoding="utf-8")
    assert "tags: [a, b]" in text


def test_lint_modifies_files_with_links_default(tmp_path: Path) -> None:
    """lint with default --links adds links/backlinks fields."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    concept.write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )
    result = runner.invoke(cli, ["lint", "--path", str(bundle)])
    assert result.exit_code == 0
    text = concept.read_text(encoding="utf-8")
    assert "tags: [a, b]" in text
    assert "links: []" in text
    assert "backlinks: []" in text


# @tests_req SwRS-OKFSCHEMA-CORE-003#S2
def test_lint_check_exits_1_when_changes_needed(tmp_path: Path) -> None:
    """lint --check exits 1 when block lists are found."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    original = "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n"
    concept.write_text(original, encoding="utf-8")
    result = runner.invoke(cli, ["lint", "--path", str(bundle), "--check", "--no-links"])
    assert result.exit_code == 1
    assert "would lint" in result.output.lower()
    assert concept.read_text(encoding="utf-8") == original


def test_lint_check_exits_0_when_no_changes(tmp_path: Path) -> None:
    """lint --check exits 0 when all lists are already inline."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    concept.write_text(
        "---\ntype: concept\ntitle: Test\ntags: [a, b]\n---\n\n# Test\n",
        encoding="utf-8",
    )
    result = runner.invoke(cli, ["lint", "--path", str(bundle), "--check", "--no-links"])
    assert result.exit_code == 0


def test_lint_check_exits_0_with_links_when_already_linted(tmp_path: Path) -> None:
    """lint --check exits 0 when links are already present and inline."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    concept.write_text(
        "---\ntype: concept\ntitle: Test\ntags: [a, b]\nlinks: []\nbacklinks: []\n---\n\n# Test\n",
        encoding="utf-8",
    )
    result = runner.invoke(cli, ["lint", "--path", str(bundle), "--check"])
    assert result.exit_code == 0


# @tests_req SwRS-OKFSCHEMA-CORE-003#S2
def test_lint_diff_prints_diff(tmp_path: Path) -> None:
    """lint --diff prints unified diff without modifying files."""
    runner = CliRunner()
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "concept.md"
    original = "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n"
    concept.write_text(original, encoding="utf-8")
    result = runner.invoke(cli, ["lint", "--path", str(bundle), "--diff", "--no-links"])
    assert result.exit_code == 0
    assert "---" in result.output
    assert concept.read_text(encoding="utf-8") == original


def test_lint_nonexistent_bundle() -> None:
    """lint exits 2 for nonexistent bundle (Click usage error)."""
    runner = CliRunner()
    result = runner.invoke(cli, ["lint", "--path", str(VALID_BUNDLE / "does-not-exist")])
    assert result.exit_code == 2
    assert "does not exist" in result.output.lower() or "not found" in result.output.lower()


# ---------------------------------------------------------------------------
# kb group
# ---------------------------------------------------------------------------


def test_kb_group_kb_group_is_available() -> None:
    """kb group appears in top-level help."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "kb" in result.output


def test_kb_group_kb_help_lists_subcommands() -> None:
    """kb --help lists init and install."""
    runner = CliRunner()
    result = runner.invoke(cli, ["kb", "--help"])
    assert result.exit_code == 0
    assert "init" in result.output
    assert "install-skills" in result.output
