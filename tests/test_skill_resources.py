"""Verify that canonical agent skills are complete package resources."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import sysconfig
from importlib import resources
from pathlib import Path
from zipfile import ZipFile

import pytest
from parametrization import Parametrization

from tests.symlink_support import symlink_or_skip

_SKILL_ROOTS = (
    "okf-schema",
    "okfkb",
    "okfkb-distill",
    "okfkb-gardening",
    "okfkb-record-findings",
    "okfreq",
    "okfreq-gardening",
    "okfreq-setup",
)


def _canonical_root() -> Path:
    return Path(__file__).parents[1] / "skills"


def _relative_files(root: Path) -> set[Path]:
    return {path.relative_to(root) for path in root.rglob("*") if path.is_file()}


def _resource_root():
    return resources.files("skills")


def _link_runtime_dependencies(destination: Path) -> None:
    source = Path(sysconfig.get_paths()["purelib"])
    destination.mkdir()
    for entry in source.iterdir():
        if entry.suffix == ".pth" or entry.name.startswith("okf_schema"):
            continue
        symlink_or_skip(destination / entry.name, entry, target_is_directory=entry.is_dir())


def test_canonical_skills_are_importable_resources() -> None:
    """The canonical top-level skills directory is an importlib resource namespace."""
    actual_roots = sorted(entry.name for entry in _resource_root().iterdir() if entry.is_dir())

    assert actual_roots == sorted(_SKILL_ROOTS)


def test_each_skill_routes_all_local_references() -> None:
    """Every packaged reference is discoverable from its owning SKILL.md."""
    for skill_root in _SKILL_ROOTS:
        skill_directory = _canonical_root() / skill_root
        references_directory = skill_directory / "references"
        if not references_directory.is_dir():
            continue

        skill_text = (skill_directory / "SKILL.md").read_text(encoding="utf-8")
        for reference in sorted(references_directory.rglob("*")):
            if not reference.is_file():
                continue
            relative_reference = reference.relative_to(skill_directory).as_posix()
            link_pattern = re.compile(
                rf"\]\((?:\./)?{re.escape(relative_reference)}(?:[#?][^)]*)?\)"
            )
            assert link_pattern.search(skill_text), (
                f"{skill_root}/SKILL.md does not route {relative_reference}"
            )


def test_installable_skills_do_not_use_cross_skill_relative_links() -> None:
    """Installed skills resolve companion resources by skill name, not siblings."""
    skill_names = set(_SKILL_ROOTS)
    for skill_root in _SKILL_ROOTS:
        skill_text = (_canonical_root() / skill_root / "SKILL.md").read_text(encoding="utf-8")
        for other_skill in skill_names - {skill_root}:
            pattern = re.compile(rf"\]\((?:\.\./)+{re.escape(other_skill)}/")
            assert not pattern.search(skill_text), (
                f"{skill_root}/SKILL.md assumes {other_skill} is an installed sibling"
            )


def _build_wheel(repository_root: Path, wheel_directory: Path) -> Path:
    wheel_directory.mkdir()
    subprocess.run(
        ["uv", "build", "--offline", "--wheel", "--out-dir", str(wheel_directory)],
        cwd=repository_root,
        check=True,
        capture_output=True,
        text=True,
    )
    return next(wheel_directory.glob("*.whl"))


def test_built_wheel_contains_canonical_skill_trees_unchanged(tmp_path: Path) -> None:
    """A wheel contains exactly the canonical skill files under package resources."""
    repository_root = Path(__file__).parents[1]
    wheel_path = _build_wheel(repository_root, tmp_path / "wheel")
    resource_prefix = "okf_schema/skills/"
    canonical_files = {
        Path(skill_root) / relative_file
        for skill_root in _SKILL_ROOTS
        for relative_file in _relative_files(_canonical_root() / skill_root)
    }

    with ZipFile(wheel_path) as wheel:
        packaged_files = {
            Path(member.removeprefix(resource_prefix))
            for member in wheel.namelist()
            if member.startswith(resource_prefix)
            and not member.endswith("/")
            and member != f"{resource_prefix}__init__.py"
            and Path(member.removeprefix(resource_prefix)).parts[0] in _SKILL_ROOTS
        }
        assert {path.parts[0] for path in packaged_files} == set(_SKILL_ROOTS)
        assert packaged_files == canonical_files
        for name in ("okf-v0.3.md", "migrate-to-okf-0.3.md"):
            assert Path("okf-schema") / "references" / name in packaged_files

        for relative_file in canonical_files:
            member = f"{resource_prefix}{relative_file.as_posix()}"
            assert wheel.read(member) == (_canonical_root() / relative_file).read_bytes()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="okf_schema", skill_root="okf-schema")
@Parametrization.case(name="okfkb", skill_root="okfkb")
@Parametrization.case(name="okfreq", skill_root="okfreq")
def test_base_skills_document_cli_and_agent_skill_installation(skill_root: str) -> None:
    """Base skills explain Python tool installation separately from skill deployment."""
    required_commands = ("uv tool install okf-schema", "uv tool upgrade okf-schema")
    expected_executables = ("okf-schema", "okfkb", "okfreq")

    text = (_canonical_root() / skill_root / "SKILL.md").read_text(encoding="utf-8")
    for command in required_commands:
        assert command in text
    assert all(executable in text for executable in expected_executables)
    assert "install-skills" in text


def test_installed_wheel_commands_install_complete_families_without_source_checkout(
    tmp_path: Path,
) -> None:
    """Installed console scripts deploy packaged families and nested resources in isolation."""
    if sys.platform == "win32":
        return

    repository_root = Path(__file__).parents[1]
    wheel_directory = tmp_path / "wheel"
    subprocess.run(
        ["uv", "build", "--offline", "--wheel", "--out-dir", str(wheel_directory)],
        cwd=repository_root,
        check=True,
        capture_output=True,
        text=True,
    )
    wheel_path = next(wheel_directory.glob("*.whl"))
    environment = tmp_path / "venv"
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(environment)],
        cwd=repository_root,
        check=True,
        capture_output=True,
        text=True,
    )
    interpreter = environment / "bin" / "python"
    subprocess.run(
        ["uv", "pip", "install", "--python", str(interpreter), "--no-deps", str(wheel_path)],
        cwd=repository_root,
        check=True,
        capture_output=True,
        text=True,
    )

    runtime_dependencies = tmp_path / "runtime-dependencies"
    _link_runtime_dependencies(runtime_dependencies)
    isolated_environment = os.environ.copy()
    isolated_environment.pop("PYTHONPATH", None)
    isolated_environment["PYTHONPATH"] = str(runtime_dependencies)
    isolated_environment["PYTHONNOUSERSITE"] = "1"
    destinations = {
        "okf-schema": ("okf-schema",),
        "okfkb": ("okfkb", "okfkb-distill", "okfkb-gardening", "okfkb-record-findings"),
        "okfreq": ("okfreq", "okfreq-gardening", "okfreq-setup"),
    }
    nested_files = {
        "okf-schema": ("references/okf-v0.3.md", "references/migrate-to-okf-0.3.md"),
        "okfkb": ("references/lifecycle-and-taxonomy.md",),
        "okfreq": ("references/operations.md", "references/embedding.md"),
    }

    imported_module = subprocess.run(
        [str(interpreter), "-c", "import okf_schema; print(okf_schema.__file__)"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
        env=isolated_environment,
    )
    assert str(repository_root) not in imported_module.stdout

    for executable, skill_roots in destinations.items():
        destination = tmp_path / f"installed-{executable}"
        result = subprocess.run(
            [str(environment / "bin" / executable), "install-skills", str(destination)],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
            env=isolated_environment,
        )
        assert f"Destination: {destination}" in result.stdout
        for skill_root in skill_roots:
            skill_file = destination / skill_root / "SKILL.md"
            assert skill_file.is_file()
            assert skill_file.read_text(encoding="utf-8")
        for name in nested_files[executable]:
            nested_file = destination / skill_roots[0] / name
            assert nested_file.is_file()
            assert nested_file.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("executable", "skill_roots"),
    (
        ("okf-schema", ("okf-schema",)),
        ("okfkb", ("okfkb", "okfkb-distill", "okfkb-gardening", "okfkb-record-findings")),
        ("okfreq", ("okfreq", "okfreq-gardening")),
    ),
)
def test_source_checkout_commands_install_families(
    tmp_path: Path,
    executable: str,
    skill_roots: tuple[str, ...],
) -> None:
    """Each source-checkout console command installs its family into a temporary directory."""
    repository_root = Path(__file__).parents[1]
    destination = tmp_path / executable

    result = subprocess.run(
        ["uv", "run", "--no-sync", executable, "install-skills", str(destination)],
        cwd=repository_root,
        check=True,
        capture_output=True,
        text=True,
    )

    assert f"Destination: {destination}" in result.stdout
    for skill_root in skill_roots:
        assert (destination / skill_root / "SKILL.md").is_file()


def test_okf_schema_skill_ships_and_links_the_0_3_references(tmp_path: Path) -> None:
    """The OKF 0.3 summary and the migration guide are installed and linked from SKILL.md."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okf-schema", destination)
    skill_root = destination / "okf-schema"
    skill = (skill_root / "SKILL.md").read_text(encoding="utf-8")

    for name in ("okf-v0.3.md", "migrate-to-okf-0.3.md"):
        assert (skill_root / "references" / name).is_file()
        assert f"](references/{name})" in skill or f"](./references/{name})" in skill
    assert (
        (skill_root / "references" / "okf-v0.3.md")
        .read_text(encoding="utf-8")
        .startswith("<!-- Source:")
    )
    for name in ("okf-v0.2.md", "okf-v0.1.md"):
        assert (skill_root / "references" / name).is_file()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-008#S1
def test_installed_okfreq_skill_references_are_self_contained(tmp_path: Path) -> None:
    """Operational links remain usable when the installation has no docs/source tree."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    for document in destination.rglob("*.md"):
        for target in re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
            if "://" in target or target.startswith("#"):
                continue
            resource = (document.parent / target.split("#")[0]).resolve()
            assert resource.is_relative_to(destination.resolve())
            assert resource.is_file(), (document, target)


def test_okfreq_skills_read_the_installed_guideline_instead_of_embedding_it(
    tmp_path: Path,
) -> None:
    """The guideline has one source; the skills point to the copy `okfreq init` installs."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)

    assert not list(destination.rglob("requirements.guidelines.md"))
    for name in ("okfreq", "okfreq-gardening"):
        text = (destination / name / "SKILL.md").read_text(encoding="utf-8")
        assert "guidelines/requirements.guidelines.md" in text
        assert "okfreq init" in text
        assert "project.guidelines.md" in text
        assert "references/requirements.guidelines.md" not in text


# @tests_req SwRS-OKFSCHEMA-OKFREQ-008#S2
def test_installed_okfreq_skill_recovery_separates_errors_skips_and_gaps(tmp_path: Path) -> None:
    """The installed instructions tell an agent how to tell failures from skips and gaps."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    skill = (destination / "okfreq" / "SKILL.md").read_text(encoding="utf-8")
    operations = (destination / "okfreq" / "references" / "operations.md").read_text(
        encoding="utf-8"
    )

    assert "A skipped check is not a verified" in skill
    assert "Do not claim complete traceability" in skill
    assert "validation/tests\nfailed or did not run" in skill
    assert "For structural errors repair the indicated file" in operations
    assert "`W15` skipped checks" in operations
    assert "Execute the project's actual tests separately" in operations


# @tests_req SwRS-OKFSCHEMA-OKFREQ-010#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-010#S2
# @tests_req SwRS-OKFSCHEMA-OKFREQ-010#S3
def test_installed_okfreq_setup_skill_is_complete_and_self_contained(tmp_path: Path) -> None:
    """The setup skill ships with the okfreq family and states its stop rules and delivery."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    skill = destination / "okfreq-setup" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")

    assert text.startswith("---\nname: okfreq-setup\n")
    for required in (
        "## Stop rules",
        "okfreq init requirements",
        "okfreq-gardening",
        "Never merge",
        "requirements/guidelines/requirements.guidelines.md",
        "requirements/guidelines/project.guidelines.md",
        "--lifecycle proposed",
        "owner_email",
        "approval_lock",
        "Nothing is approved during setup",
        "already has a bundle",
        "default branch cannot be determined",
        "Never modify, stage or revert changes",
        "The product's capabilities, named as its users would name them.",
        "test groups, suites and processes are not scopes",
    ):
        assert required in text
    assert "test groups or suites if they exist" not in text
    for target in re.findall(r"\]\(([^)]+)\)", text):
        if "://" in target or target.startswith("#"):
            continue
        assert (skill.parent / target.split("#")[0]).resolve().is_file(), target


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="okfreq-skill",
    document="okfreq/SKILL.md",
    required=(
        "linked-swrs-and-acceptance-paths",
        "`scenarios:`",
        "`#S<n>` fragment",
        "@accepts_req StRS-X#S1",
        "an edit that only adds `scenarios:` to the frontmatter",
        "closest to the final product",
    ),
)
@Parametrization.case(
    name="operations-reference",
    document="okfreq/references/operations.md",
    required=(
        "linked-swrs-and-acceptance-paths",
        "accepts: '@accepts_req'",
        "`@accepts_req` on a SwRS is an error",
        "acceptance_exemption: true",
        "`W003`",
        "`W004`",
        "`@accepts_req` marker",
    ),
)
@Parametrization.case(
    name="gardening-skill",
    document="okfreq-gardening/SKILL.md",
    required=(
        "linked-swrs-and-acceptance-paths",
        "declare `scenarios:`",
        "`#S<n>` fragment",
        "`@accepts_req` over `@tests_req`",
        "`acceptance_exemption`",
    ),
)
@Parametrization.case(
    name="setup-skill",
    document="okfreq-setup/SKILL.md",
    required=(
        "linked-swrs-and-acceptance-paths",
        "`#S<n>` fragment",
        "`@accepts_req StRS-X#S<n>`",
        "acceptance waiver",
    ),
)
def test_installed_okfreq_skills_teach_the_acceptance_paths_mode(
    tmp_path: Path, document: str, required: tuple[str, ...]
) -> None:
    """Each shipped skill document carries the vocabulary of the acceptance-paths mode."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    text = " ".join((destination / document).read_text(encoding="utf-8").split())

    for phrase in required:
        assert phrase in text, phrase


def test_packaged_guideline_teaches_the_acceptance_paths_mode() -> None:
    """The guideline `okfreq init` installs states the Rule 7 exception and the waiver."""
    guideline = (
        resources.files("okf_schema") / "data/requirements/guidelines/requirements.guidelines.md"
    )
    text = " ".join(guideline.read_text(encoding="utf-8").split())

    for phrase in (
        "linked-swrs-and-acceptance-paths",
        "`#S<n>` fragment",
        "`@accepts_req StRS-X#S1`",
        "an edit that only adds `scenarios:` to",
        "`acceptance_exemption: true` with an `acceptance_exemption_reason`",
        "distinct from a SwRS `annotation_exemption`",
    ):
        assert phrase in text, phrase


# @tests_req SwRS-OKFSCHEMA-OKFREQ-002#S5
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S8
def test_packaged_guideline_teaches_scopes_form_and_standards() -> None:
    """The shipped guideline states what a scope is, the form per tier and the standards rule."""
    guideline = (
        resources.files("okf_schema") / "data/requirements/guidelines/requirements.guidelines.md"
    )
    raw = guideline.read_text(encoding="utf-8")
    headings = re.findall(r"(?m)^## (.+?)\s*$", raw)
    start = headings.index("Granularity")
    assert headings[start : start + 5] == [
        "Granularity",
        "Scopes",
        "Form of a requirement",
        "Standards the product relies on",
        "Identities",
    ]
    text = " ".join(raw.split())

    for phrase in (
        # Scopes
        "A scope is a capability of the product, named as its users would name it.",
        "It is not a test group or suite, nor a process.",
        "a new test group does not call for a new scope",
        "in a scope marked `apart: true`, never in a product scope",
        # Form of a requirement
        "written or edited from now on",
        "An older requirement stays valid and is not rewritten only for its form.",
        "A project guideline may specialise each rule",
        "Present tense, says what someone obtains",
        "Present tense, says what the software does",
        "One EARS sentence about an outcome the stakeholder observes",
        "One EARS sentence about one observable response of the software",
        "in the stakeholder's words, without a solution | None |",
        "| Rationale | `### Rationale and constraints` | No section of its own: see below |",
        "short, not an imperative",
        "no final period",
        "with exactly one `SHALL` and one named subject",
        "Use the same name for the same subject everywhere.",
        "refusals and boundaries of the same behaviour are scenarios of the SwRS",
        "A second, unrelated behaviour is another requirement",
        "no function, class, file or internal message name and no internal value",
        "It stays when it is the requirement itself",
        "its reason is the user need and the rationale of the StRS it derives from",
        "goes in the `tiers/log.md` entry that names the SwRS",
        "Do not add a rationale section to a SwRS.",
        # Standards the product relies on
        "presume that it conforms. Do not restate the standard as requirements.",
        "Name the standard, and its version, in the `follows` of the scope that relies on it",
        "not in its `description`",
        "Specify only what the product adds to the standard and where it deviates from it.",
        "List the known deviations.",
        "the section or example concerned, and what the product does instead",
        'also follows the "Known issue" rule',
        "carries the `@tests_req` marker of the requirement that specifies the addition",
        "The project guideline links the test that runs the examples of the standard.",
        "Each is written in the `known_deviation` field",
        # Editing an approved requirement
        "or only adds `known_deviation`, and leaves the body intact",
        "Changing or removing a deviation already written is not covered.",
    ):
        assert phrase in text, phrase
    assert "Studio" not in raw


@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="okfreq-skill",
    document="okfreq/SKILL.md",
    required=("`follows`", "`known_deviation`", "`W008`", "or only adds `known_deviation`"),
)
@Parametrization.case(
    name="operations-reference",
    document="okfreq/references/operations.md",
    required=(
        "follows:",
        "`known_deviation`",
        "`W008",
        "known_deviation must be a non-empty text",
        "follows.name must be a non-empty text",
        "it is not a proof of conformance",
    ),
)
@Parametrization.case(
    name="embedding-reference",
    document="okfreq/references/embedding.md",
    required=("follows", "known_deviations", "text_html"),
)
@Parametrization.case(
    name="gardening-skill",
    document="okfreq-gardening/SKILL.md",
    required=("`follows`", "`known_deviation`", "`W008`", "written as plain text"),
)
@Parametrization.case(
    name="setup-skill",
    document="okfreq-setup/SKILL.md",
    required=("`follows`", "`known_deviation`", "`W008`", "Never guess either"),
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S8
def test_installed_okfreq_skills_teach_standards_and_deviations(
    tmp_path: Path, document: str, required: tuple[str, ...]
) -> None:
    """Each shipped skill document names the fields, without the tool's own docs or code."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    text = " ".join((destination / document).read_text(encoding="utf-8").split())

    for phrase in required:
        assert phrase in text, phrase
    for target in re.findall(r"\]\(([^)]+)\)", text):
        assert not re.search(r"(^|/)(docs|src)/", target), target


# @tests_req SwRS-OKFSCHEMA-OKFREQ-008#S5
def test_installed_gardening_skill_carries_the_meaning_audit(tmp_path: Path) -> None:
    """The audit of what the commands cannot decide is installed, routed and self-contained."""
    from okf_schema.skill_installer import install_skill_family

    destination = tmp_path / "agent-skills"
    install_skill_family("okfreq", destination)
    skill_root = destination / "okfreq-gardening"
    skill = (skill_root / "SKILL.md").read_text(encoding="utf-8")
    audit = (skill_root / "references" / "audit.md").read_text(encoding="utf-8")

    assert "](references/audit.md)" in skill
    assert re.findall(r"(?m)^## (\d)\. (.+?)\s*$", audit) == [
        ("1", "Marker placement"),
        ("2", "Tests against scenarios"),
        ("3", "Parent fit"),
        ("4", "StRS consistency"),
        ("5", "Missing StRS"),
        ("6", "Readability of StRS"),
        ("7", "Large bundles"),
    ]
    words = " ".join(audit.split())
    assert "The audit is **read-only**." in words
    assert "An `approved` StRS is **only reported**: its fix needs the owner." in words
    assert "synthesis" in words
    assert not re.search(r"\]\([^)]*(?:docs|src)/", audit)
    assert "studio" not in audit.lower()
    marker_line = r"(?m)^\s*(?:(?:#|//|/\*|\*|<!--)\s*)?@(?:implements|tests|accepts)_req\b"
    assert not re.search(marker_line, audit)
