"""Tests for CLI core commands: init, new, validate, format."""

from __future__ import annotations

import datetime
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from parametrization import Parametrization

import okf_schema.skill_cli as skill_cli
from okf_schema._internal.yaml import make_yaml
from okf_schema.api import index_bundle, validate_bundle
from okf_schema.cli import cli
from okf_schema.skill_installer import SKILL_FAMILIES
from tests.symlink_support import symlink_or_skip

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
    symlink_or_skip(link, outside, target_is_directory=True)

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


def _load_base_schema(target: Path) -> dict[str, Any]:
    """Load the ``_base.schema.yaml`` that ``init`` wrote under *target*."""
    text = (target / "bundle" / "_schema" / "_base.schema.yaml").read_text(encoding="utf-8")
    return dict(make_yaml().load(text))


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
    """init creates _base.schema.yaml with the OKF 0.3 provenance fields."""
    runner = CliRunner()
    name = tmp_path / "mybundle"
    result = runner.invoke(cli, ["init", str(name)])
    assert result.exit_code == 0
    base_schema = name / "bundle" / "_schema" / "_base.schema.yaml"
    assert base_schema.exists()
    schema = _load_base_schema(name)
    properties = schema["properties"]
    for field in ("type", "title", "description", "resource", "tags", "links", "backlinks"):
        assert field in properties
    assert schema["required"] == ["type"]
    assert schema["additionalProperties"] is True


# @tests_req SwRS-OKFSCHEMA-CORE-002#S4
def test_init_base_schema_teaches_okf_0_3_provenance_not_timestamp(tmp_path: Path) -> None:
    """The scaffold schema describes the five OKF 0.3 fields and no longer ``timestamp``."""
    target = tmp_path / "mybundle"
    assert CliRunner().invoke(cli, ["init", str(target)]).exit_code == 0

    properties = _load_base_schema(target)["properties"]

    assert "timestamp" not in properties
    for field in ("generated", "verified", "status", "stale_after", "sources"):
        assert str(properties[field].get("description", "")).strip(), field
    assert set(properties["generated"]["properties"]) == {"by", "at"}
    assert all(p["type"] == "string" for p in properties["generated"]["properties"].values())
    assert properties["status"]["enum"] == ["draft", "stable", "deprecated"]
    assert "required" not in properties["generated"]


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
# init + new: OKF 0.3 provenance
# ---------------------------------------------------------------------------

_PROVENANCE_FILE = "guides/example.md"
_FULL_SET = """\
generated: {by: "human:alice", at: "2026-12-15T10:00:00Z"}
verified:
  - {by: "human:bob", at: "2026-12-16T10:00:00Z"}
status: stable
stale_after: "2027-12-15T10:00:00Z"
sources:
  - resource: https://example.com/paper
    id: paper
    title: A paper
    author: "team:docs"
    usage_count: 5000
    last_modified: "2026-05-30T00:00:00Z"
    usage_window: {from: "2026-06-01T00:00:00Z", to: "2026-06-30T00:00:00Z"}
"""
_ACCEPTED = {
    "full set of the five fields": _FULL_SET,
    "status draft": "status: draft\n",
    "status stable": "status: stable\n",
    "status deprecated": "status: deprecated\n",
    "quoted date in generated.at": 'generated: {by: "human:a", at: "2026-12-15"}\n',
    "unquoted date in generated.at": 'generated: {by: "human:a", at: 2026-12-15}\n',
    "quoted date in stale_after": 'stale_after: "2027-01-01"\n',
    "unquoted date in stale_after": "stale_after: 2027-01-01\n",
    "one mapping for verified": 'verified: {by: "human:a", at: "2026-12-15T10:00:00Z"}\n',
    "one mapping for sources": "sources: {resource: https://example.com/a}\n",
    "generated without by": 'generated: {at: "2026-12-15T10:00:00Z"}\n',
    "generated with an empty by": 'generated: {by: "", at: "2026-12-15T10:00:00Z"}\n',
    "unknown keys in the nested mappings": 'generated: {by: "a", at: "2026-12-15", extra: 1}\n',
}
_REFUSED = {
    "status outside the three values": "status: active\n",
    "a number in generated.by": 'generated: {by: 12, at: "2026-12-15T10:00:00Z"}\n',
    "by with nothing after it": 'generated:\n  by:\n  at: "2026-12-15T10:00:00Z"\n',
}


def _bundle_after_init(tmp_path: Path, *, version: str | None = None) -> Path:
    """Run ``init`` and add a ``guide`` type whose schema refers to ``_base.schema.yaml``."""
    result = CliRunner().invoke(cli, ["init", str(tmp_path / "project")])
    assert result.exit_code == 0, result.output
    bundle = tmp_path / "project" / "bundle"
    (bundle / "_schema" / "guide.schema.yaml").write_text(
        "$ref: _base.schema.yaml\n", encoding="utf-8"
    )
    if version is not None:
        (bundle / "index.md").write_text(
            f'---\nokf_version: "{version}"\n---\n\n', encoding="utf-8"
        )
    return bundle


def _write_guide(bundle: Path, extra: str, concept_type: str = "guide") -> None:
    """Write a concept of *concept_type* whose frontmatter ends with *extra*."""
    path = bundle / _PROVENANCE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    head = f"---\ntype: {concept_type}\ntitle: Example\ndescription: An example.\n"
    path.write_text(head + extra + "---\n\nBody.\n", encoding="utf-8")


def _e4(bundle: Path) -> list[str]:
    """Return the messages of the E4 errors that ``validate`` gives for *bundle*."""
    return [f.message for f in validate_bundle(bundle).errors if f.code == "E4"]


def _frontmatter(path: Path) -> dict[str, Any]:
    """Load the frontmatter of the concept at *path*."""
    return dict(make_yaml().load(path.read_text(encoding="utf-8").split("---\n")[1]))


def _run_new(
    bundle: Path, name: str = "guides/fresh", *args: str, quiet: bool = False
) -> tuple[Any, datetime.datetime, datetime.datetime]:
    """Run ``new`` and return its result with the UTC times taken just before and after."""
    command = ["--quiet"] if quiet else []
    command += ["new", "--path", str(bundle), "--name", name, *args]
    before = datetime.datetime.now(datetime.UTC).replace(microsecond=0)
    result = CliRunner().invoke(cli, command)
    after = datetime.datetime.now(datetime.UTC)
    return result, before, after


def _provenance_cases(func: Callable[..., Any]) -> Callable[..., Any]:
    """Run the test once for each accepted and each refused form."""
    cases = [(name, extra, False) for name, extra in _ACCEPTED.items()]
    cases += [(name, extra, True) for name, extra in _REFUSED.items()]
    for name, extra, refused in reversed(cases):
        func = Parametrization.case(name=name, extra=extra, refused=refused)(func)
    return Parametrization.autodetect_parameters()(func)


# @tests_req SwRS-OKFSCHEMA-CORE-002#S4
@_provenance_cases
def test_init_base_schema_accepts_okf_0_3_forms_and_refuses_unknown_status(
    tmp_path: Path, extra: str, refused: bool
) -> None:
    """validate gives no E4 for the OKF 0.3 forms and E4 for a wrong status or a number in by."""
    bundle = _bundle_after_init(tmp_path)
    _write_guide(bundle, extra)
    assert bool(_e4(bundle)) is refused


# @tests_req SwRS-OKFSCHEMA-CORE-002#S4
def test_init_base_schema_status_is_checked_only_for_types_that_refer_to_it(tmp_path: Path) -> None:
    """The same status gives no E4 in a type whose schema does not refer to the base schema."""
    bundle = _bundle_after_init(tmp_path)
    (bundle / "_schema" / "free.schema.yaml").write_text("type: object\n", encoding="utf-8")

    _write_guide(bundle, "status: active\n", concept_type="free")

    assert _e4(bundle) == []
    _write_guide(bundle, "status: active\n", concept_type="guide")
    assert _e4(bundle) != []


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_writes_generated_at_now_and_an_empty_by(tmp_path: Path) -> None:
    """new records the current UTC time in generated.at and leaves generated.by empty."""
    bundle = _bundle_after_init(tmp_path)

    result, before, after = _run_new(bundle)

    assert result.exit_code == 0, result.output
    generated = _frontmatter(bundle / "guides" / "fresh.md")["generated"]
    assert list(generated) == ["by", "at"]
    assert generated["by"] == ""
    assert isinstance(generated["at"], str)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", generated["at"])
    written = datetime.datetime.strptime(generated["at"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=datetime.UTC
    )
    assert before <= written <= after


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_writes_the_block_whatever_version_the_bundle_declares(tmp_path: Path) -> None:
    """new writes generated in a 0.2 bundle and under a path that is not a bundle root."""
    bundle = _bundle_after_init(tmp_path, version="0.2")
    plain = tmp_path / "plain"
    plain.mkdir()

    assert _run_new(bundle)[0].exit_code == 0
    assert _run_new(plain)[0].exit_code == 0

    for path in (bundle / "guides" / "fresh.md", plain / "guides" / "fresh.md"):
        assert _frontmatter(path)["generated"]["by"] == ""


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_then_validate_gives_w22_and_not_w3_with_no_error(tmp_path: Path) -> None:
    """A fresh concept has W22 (empty by) and no W3, with exit code 0, typed by a schema or not."""
    bundle = _bundle_after_init(tmp_path)
    assert _run_new(bundle, "guides/fresh", "--type", "guide")[0].exit_code == 0
    assert _run_new(bundle, "notes/plain")[0].exit_code == 0
    report = validate_bundle(bundle)
    codes = {
        f.code
        for f in [*report.errors, *report.warnings]
        if f.path is not None and f.path.name in {"fresh.md", "plain.md"}
    }
    assert "W22" in codes
    assert "W3" not in codes
    assert report.errors == []

    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle)])

    assert result.exit_code == 0, result.output
    assert "W22" in result.output
    assert "W3]" not in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_warns_once_on_stderr_with_the_path(tmp_path: Path) -> None:
    """new exits 0 and prints the warning once on stderr, with the path, not on stdout."""
    bundle = _bundle_after_init(tmp_path)

    result, _, _ = _run_new(bundle)

    created = bundle / "guides" / "fresh.md"
    assert result.exit_code == 0, result.output
    assert f"Created concept '{created}'." in result.stdout
    assert "Warning" not in result.stdout
    assert result.stderr.splitlines() == [
        f"Warning: 'generated.by' is empty in '{created}'. "
        "Set it to the author, such as 'human:<id>' or '<producer>/<version>'."
    ]


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_warns_in_a_bundle_that_declares_0_2_where_validate_gives_no_w22(
    tmp_path: Path,
) -> None:
    """The warning of new does not depend on the version, unlike W22."""
    bundle = _bundle_after_init(tmp_path, version="0.2")

    result, _, _ = _run_new(bundle)

    assert result.exit_code == 0, result.output
    assert "'generated.by' is empty" in result.stderr
    assert "W22" not in CliRunner().invoke(cli, ["validate", "--path", str(bundle)]).output


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_quiet_hides_the_creation_line_and_keeps_the_warning(tmp_path: Path) -> None:
    """--quiet leaves stdout empty and keeps the warning on stderr."""
    bundle = _bundle_after_init(tmp_path)

    result, _, _ = _run_new(bundle, quiet=True)

    assert result.exit_code == 0, result.output
    assert result.stdout == ""
    assert "'generated.by' is empty" in result.stderr


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_new_on_an_existing_file_exits_1_without_the_warning(tmp_path: Path) -> None:
    """The refusal of an existing file prints only its error and keeps the file."""
    bundle = _bundle_after_init(tmp_path)
    existing = bundle / "guides" / "fresh.md"
    existing.parent.mkdir()
    existing.write_text("# Existing\n", encoding="utf-8")

    result, _, _ = _run_new(bundle)

    assert result.exit_code == 1
    assert "already exists" in result.stderr
    assert "generated.by" not in result.stderr + result.stdout
    assert existing.read_text(encoding="utf-8") == "# Existing\n"


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_lint_gives_w22_for_the_new_file_as_validate_does(tmp_path: Path) -> None:
    """In a 0.3 bundle, lint reports W22 for the file that new has just written."""
    bundle = _bundle_after_init(tmp_path)
    assert _run_new(bundle)[0].exit_code == 0

    result = CliRunner().invoke(cli, ["lint", "--path", str(bundle)])

    assert "W22" in result.output
    assert "fresh.md" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-002#S5
def test_filling_by_and_description_lets_validate_strict_pass(tmp_path: Path) -> None:
    """After new, setting by and the description ends the warnings, including under --strict."""
    bundle = _bundle_after_init(tmp_path)
    assert _run_new(bundle, "guides/fresh", "--type", "guide")[0].exit_code == 0
    concept = bundle / "guides" / "fresh.md"
    text = concept.read_text(encoding="utf-8")
    assert "  by: ''\n" in text
    concept.write_text(
        text.replace("  by: ''\n", '  by: "human:example"\n').replace(
            "description: ''", "description: A fresh guide."
        ),
        encoding="utf-8",
    )
    index_bundle(bundle)

    result = CliRunner().invoke(cli, ["validate", "--path", str(bundle), "--strict"])

    assert result.exit_code == 0, result.output
    assert "W22" not in result.output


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
    (bundle / "index.md").write_text("---\nokf_version: '0.2'\n---\n# Index\n\n- [A](a.md)\n")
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
