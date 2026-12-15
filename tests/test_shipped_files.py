"""Checks on the files the package ships, read from the head under test, not from copies."""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from okf_schema._internal.yaml import make_yaml
from okf_schema.api import validate_bundle
from okf_schema.okfkb.cli import kb
from okf_schema.okfreq.core import init_requirements

REPOSITORY = Path(__file__).parents[1]
KB_SCHEMA_NAMES = (
    "Base",
    "Concept",
    "Experiment",
    "Finding",
    "Hypothesis",
    "Outcome",
    "Playbook",
    "Principle",
    "Reference",
    "Structure",
)


def _shipped_kb_schema(name: str) -> dict[str, Any]:
    package = resources.files("okf_schema.data.kb")
    text = (package / "_schema" / f"{name}.schema.yaml").read_text(encoding="utf-8")
    return dict(make_yaml().load(text))


def _own_properties(schema: dict[str, Any]) -> dict[str, Any]:
    """Properties a type schema adds to the base one."""
    for part in schema.get("allOf", []):
        if "properties" in part:
            return dict(part["properties"])
    return dict(schema.get("properties", {}))


# @tests_req SwRS-OKFSCHEMA-OKFKB-002#S4
@pytest.mark.parametrize("name", ["Experiment", "Finding", "Playbook"])
def test_shipped_kb_schemas_declare_one_path_and_a_list_of_replacements(name: str) -> None:
    """`superseded_by` is a string and `replaced_by` a list of strings, in each type with them."""
    properties = _own_properties(_shipped_kb_schema(name))

    assert properties["superseded_by"]["type"] == "string"
    assert properties["replaced_by"]["type"] == "array"
    assert properties["replaced_by"]["items"] == {"type": "string"}


# @tests_req SwRS-OKFSCHEMA-OKFKB-002#S4
def test_shipped_base_schema_does_not_require_by_or_at() -> None:
    """The schema asks for neither `by` nor `at`: a missing one is a warning, never E4."""
    properties = _shipped_kb_schema("Base")["properties"]

    assert "required" not in properties["generated"]
    verified = properties["verified"]["oneOf"]
    assert len(verified) == 2
    assert all("required" not in option for option in verified)
    assert all("required" not in option.get("items", {}) for option in verified)


# @tests_req SwRS-OKFSCHEMA-OKFKB-002#S4
def test_shipped_schemas_give_no_e4_for_an_entry_with_no_by_or_at(tmp_path: Path) -> None:
    """A `verified` or `generated` entry without `by` or `at` is W21 or W22, not E4."""
    bundle = tmp_path / "knowledge"
    assert CliRunner().invoke(kb, ["init", str(bundle)]).exit_code == 0
    (bundle / "findings" / "incomplete.md").write_text(
        "---\ntype: Finding\ntitle: Incomplete\ndescription: An entry with no by or at\n"
        "confidence: high\ncontext: Seen once\ngenerated: {at: '2026-01-01T00:00:00Z'}\n"
        "verified:\n  - method: peer-review\n---\n\n# Incomplete\n",
        encoding="utf-8",
    )

    report = validate_bundle(bundle)

    assert [f for f in report.errors if f.code == "E4"] == []
    assert {"W21", "W22"} <= {f.code for f in report.warnings}


# @tests_req SwRS-OKFSCHEMA-OKFKB-002#S4
def test_shipped_schemas_accept_one_path_with_the_others_in_replaced_by(tmp_path: Path) -> None:
    """The documented form validates with no error and no supersession finding."""
    bundle = tmp_path / "knowledge"
    assert CliRunner().invoke(kb, ["init", str(bundle)]).exit_code == 0
    stem = "type: Finding\ndescription: A Finding\nconfidence: high\ncontext: Seen once\n"
    (bundle / "findings" / "old.md").write_text(
        f"---\n{stem}title: Old\nstatus: deprecated\nkb_status: superseded\n"
        "superseded_by: /findings/new-a.md\nreplaced_by: [new-b]\n---\n\n# Old\n",
        encoding="utf-8",
    )
    for name in ("new-a", "new-b"):
        (bundle / "findings" / f"{name}.md").write_text(
            f"---\n{stem}title: {name}\n---\n\n# {name}\n", encoding="utf-8"
        )

    report = validate_bundle(bundle)

    assert [f for f in report.errors if f.code == "E4"] == []
    assert [f for f in report.warnings if f.code in {"W13", "W23"}] == []


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S3
def test_okfkb_validate_prints_an_annex_and_does_not_fail(tmp_path: Path) -> None:
    """A Markdown file with no frontmatter is W19, printed, with exit code 0."""
    bundle = tmp_path / "knowledge"
    runner = CliRunner()
    assert runner.invoke(kb, ["init", str(bundle)]).exit_code == 0
    (bundle / "notes.md").write_text("# Annex\n\nNo frontmatter.\n", encoding="utf-8")

    result = runner.invoke(kb, ["validate", str(bundle)])

    assert result.exit_code == 0, result.output
    assert "W19" in result.output
    assert "notes.md" in result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-001#S3
def test_okfreq_init_writes_the_same_two_types(tmp_path: Path) -> None:
    """The base schema of a new requirements bundle has a string path and a list of IDs."""
    bundle = init_requirements(tmp_path)
    schema = dict(
        make_yaml().load(
            (bundle / "tiers" / "_schema" / "base.schema.yaml").read_text(encoding="utf-8")
        )
    )
    properties = schema["properties"]

    assert properties["superseded_by"]["type"] == "string"
    assert properties["superseded_by"]["x-okf-link"]["resolution"] == "path-field"
    assert properties["superseded_by"]["x-okf-link"]["link-projection"] == "Superseded by"
    assert properties["replaced_by"]["type"] == "array"
    assert properties["replaced_by"]["items"]["type"] == "string"
    assert properties["replaced_by"]["items"]["x-okf-link"]["resolution"] == "filename-stem"
    assert properties["replaced_by"]["items"]["x-okf-link"]["link-projection"] == "Replaced by"


def test_this_repository_requirements_schema_has_the_same_two_types() -> None:
    """The hand-edited schema of this repository follows the one `okfreq init` writes."""
    path = REPOSITORY / "requirements" / "tiers" / "_schema" / "base.schema.yaml"
    properties = dict(make_yaml().load(path.read_text(encoding="utf-8")))["properties"]

    assert properties["superseded_by"]["type"] == "string"
    assert properties["superseded_by"]["x-okf-link"]["resolution"] == "path-field"
    assert properties["replaced_by"]["type"] == "array"
    assert properties["replaced_by"]["items"]["type"] == "string"
    index = (REPOSITORY / "requirements" / "tiers" / "index.md").read_text(encoding="utf-8")
    assert re.search(r"(?m)^okf_version: ['\"]0\.3['\"]$", index)


@pytest.mark.parametrize("name", KB_SCHEMA_NAMES)
def test_the_example_knowledge_base_schemas_equal_the_shipped_ones(name: str) -> None:
    """The example holds the files `okfkb init` copies, byte for byte."""
    shipped = resources.files("okf_schema.data.kb") / "_schema" / f"{name}.schema.yaml"
    example = REPOSITORY / "examples" / "okfkb-hw-knowledge-base" / "_schema"

    assert (example / f"{name}.schema.yaml").read_bytes() == shipped.read_bytes()


def test_the_example_knowledge_base_declares_the_target_version() -> None:
    """The example is an OKF 0.3 bundle; the older AI/LLM example keeps its own version."""
    examples = REPOSITORY / "examples"
    hardware = (examples / "okfkb-hw-knowledge-base" / "index.md").read_text(encoding="utf-8")
    older = (examples / "ai-llm-knowledge-base" / "index.md").read_text(encoding="utf-8")

    assert 'okf_version: "0.3"' in hardware
    assert 'okf_version: "0.1"' in older


# Files a user receives or reads about the target: the package, the skills and the docs.
_SHIPPED_TEXT_ROOTS = (
    "src/okf_schema/data",
    "skills",
    "docs/source",
    "examples/okfkb-hw-knowledge-base",
    "examples/okfreq-examples/README.md",
    "README.md",
    "AGENTS.md",
)
# These describe 0.2 and older bundles on purpose.
_OLDER_REFERENCES = {"okf-v0.1.md", "okf-v0.2.md"}
_RETIRED_CODES = ("E2", "E5", "E6", "E7", "E9", "I2")


def _shipped_text_files() -> list[Path]:
    files: list[Path] = []
    for root in _SHIPPED_TEXT_ROOTS:
        base = REPOSITORY / root
        candidates = [base] if base.is_file() else sorted(base.rglob("*"))
        files += [
            path
            for path in candidates
            if path.is_file()
            and path.suffix in {".md", ".yaml", ".yml"}
            and path.name not in _OLDER_REFERENCES
            and "_build" not in path.parts
        ]
    return files


def test_shipped_text_files_are_found() -> None:
    """The scan below is not empty for lack of files."""
    names = {path.name for path in _shipped_text_files()}

    assert {"SKILL.md", "validation-codes.md", "Base.schema.yaml", "README.md"} <= names


def test_no_shipped_file_names_0_2_as_the_target() -> None:
    """Mentions of 0.2 are about reading older bundles; none says it is current."""
    pattern = re.compile(
        r"(?i)(targets?|current|latest|implements?|supports?|creates?|declares?)"
        r"[^.\n]{0,40}\bOKF (?:v)?0\.2\b|\bOKF (?:v)?0\.2 (?:is|as) (?:the )?"
        r"(?:target|current)|okf_version: ['\"]0\.2['\"]\s*(?:#.*)?$"
    )
    offences = [
        f"{path.relative_to(REPOSITORY)}:{number}: {line.strip()}"
        for path in _shipped_text_files()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line) and not re.search(r"(?i)older|still|keeps?|0\.1", line)
    ]

    assert offences == []


def test_no_shipped_file_lists_a_retired_code_as_current() -> None:
    """A retired code appears only in a sentence that says so (or in a legacy table)."""
    row = re.compile(r"^\|\s*\*{0,2}(" + "|".join(_RETIRED_CODES) + r")\*{0,2}\s*\|")
    heading = re.compile(r"^#{2,4}\s+(" + "|".join(_RETIRED_CODES) + r")\b")
    offences: list[str] = []
    for path in _shipped_text_files():
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            if not (row.match(line) or heading.match(line)):
                continue
            context = " ".join(lines[max(0, number - 12) : number + 3]).lower()
            if not any(word in context for word in ("retired", "no longer", "legacy", "older")):
                offences.append(f"{path.relative_to(REPOSITORY)}:{number}: {line.strip()}")

    assert offences == []


def test_skills_name_no_retired_code_as_a_current_rule() -> None:
    """The skills say the retired codes are retired, never that they report a problem."""
    skills = REPOSITORY / "skills"
    offences = []
    for path in sorted(skills.rglob("*.md")):
        if path.name in _OLDER_REFERENCES or path.name == "migrate-to-okf-0.3.md":
            continue  # these name the retired codes to describe the older rules
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for code in _RETIRED_CODES:
                if re.search(rf"\b{code}\b", line) and "retired" not in line.lower():
                    offences.append(f"{path.relative_to(REPOSITORY)}:{number}: {line.strip()}")

    assert offences == []
