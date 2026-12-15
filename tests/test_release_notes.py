"""Tests for ``scripts/release_notes.py`` and the release files that rely on it."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from parametrization import Parametrization
from ruamel.yaml import YAML

REPOSITORY = Path(__file__).parents[1]
SCRIPT = REPOSITORY / "scripts" / "release_notes.py"
NOTES_FOLDER = "docs/releases-notes"
EXPECTED_ONE = (
    "release-notes: Expected one docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md, found "
)
VALID_NOTES = "## Bug Fixes\n- Fixed a crash. See the [docs](https://example.com/docs).\n"


def _run(arguments: list[str], cwd: Path) -> subprocess.CompletedProcess[bytes]:
    """Run the script as a subprocess in ``cwd`` and keep its raw output."""
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *arguments],
        cwd=cwd,
        capture_output=True,
        check=False,
    )


def _project_version() -> str:
    text = (REPOSITORY / "pyproject.toml").read_text(encoding="utf-8")
    found = re.search(r'(?m)^version = "([^"]+)"$', text)
    assert found is not None
    return found.group(1)


def _make_project(root: Path, version: str, folders: dict[str, bytes]) -> Path:
    """Write a ``pyproject.toml`` and dated notes folders, keyed by folder name."""
    (root / "pyproject.toml").write_text(
        f'[project]\nname = "demo"\nversion = "{version}"\n', encoding="utf-8"
    )
    for name, content in folders.items():
        folder = root / NOTES_FOLDER / name
        folder.mkdir(parents=True)
        (folder / "release-notes.md").write_bytes(content)
    return root


def _workflow(name: str) -> dict[str, Any]:
    text = (REPOSITORY / ".github" / "workflows" / name).read_text(encoding="utf-8")
    return dict(YAML(typ="safe").load(text))


def _publish_steps() -> list[dict[str, Any]]:
    return list(_workflow("publish.yml")["jobs"]["package"]["steps"])


def _step_index(steps: list[dict[str, Any]], needle: str) -> int:
    for index, step in enumerate(steps):
        if (
            needle in step.get("name", "")
            or needle in step.get("run", "")
            or needle in step.get("uses", "")
        ):
            return index
    raise AssertionError(f"no step matches {needle!r}")


def test_shipped_notes_pass_the_check():
    result = _run(["--check"], REPOSITORY)

    version = _project_version()
    assert result.returncode == 0
    assert result.stderr == b""
    line = result.stdout.decode("utf-8").strip()
    dated = rf"\d{{4}}-\d{{2}}-\d{{2}}-v{re.escape(version)}"
    assert re.fullmatch(rf"release-notes: {NOTES_FOLDER}/{dated}/release-notes\.md ok", line)
    assert (REPOSITORY / line.split()[1]).is_file()


def test_prepare_writes_exactly_the_committed_notes(tmp_path):
    output = tmp_path / "prepared.md"

    result = _run(["--prepare", f"v{_project_version()}", "--output", str(output)], REPOSITORY)

    committed = next((REPOSITORY / NOTES_FOLDER).glob(f"*-v{_project_version()}/release-notes.md"))
    assert result.returncode == 0
    assert output.read_bytes() == committed.read_bytes()
    assert b"\r" not in output.read_bytes()
    assert output.read_bytes().endswith(b"\n")


def test_publish_prepares_notes_before_building_and_publishing():
    steps = _publish_steps()

    prepare = _step_index(steps, "Prepare the reviewed release notes")

    assert prepare < _step_index(steps, "uv build")
    assert prepare < _step_index(steps, "pypa/gh-action-pypi-publish")
    assert prepare > _step_index(steps, "Verify release tag")
    assert 'scripts/release_notes.py --prepare "$RELEASE_TAG"' in steps[prepare]["run"]
    assert "continue-on-error" not in steps[prepare]
    assert "if" not in steps[prepare]


def test_publish_release_step_uses_the_prepared_notes_without_condition():
    steps = _publish_steps()

    release = steps[_step_index(steps, "softprops/action-gh-release")]
    upload = steps[_step_index(steps, "Upload validated notes")]

    assert "if" not in release
    assert release["with"]["body_path"] == "release-notes.md"
    assert "if" not in upload
    assert upload["with"]["path"] == "release-notes.md"


def test_publish_dispatch_has_the_tag_input_only():
    on = _workflow("publish.yml")["on"]

    assert "tag" in on["workflow_dispatch"]["inputs"]
    assert "release_notes" not in on["workflow_dispatch"]["inputs"]
    assert "release_notes" not in on["workflow_call"]["inputs"]


def test_manual_notes_workflow_is_gone():
    assert not (REPOSITORY / ".github" / "workflows" / "release-notes.yml").exists()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="workflows", path=".github/workflows")
@Parametrization.case(name="scripts", path="scripts")
@Parametrization.case(name="justfile", path="justfile")
@Parametrization.case(name="contributing", path="CONTRIBUTING.md")
def test_no_copilot_release_generation_remains(path):
    root = REPOSITORY / path
    files = [item for item in root.rglob("*") if item.is_file()] if root.is_dir() else [root]

    assert files
    for file in files:
        text = file.read_text(encoding="utf-8")
        assert "COPILOT_GITHUB_TOKEN" not in text, file
        assert "gh copilot" not in text, file


def test_preflight_runs_the_notes_check_after_requirements_lint():
    lines = (REPOSITORY / "justfile").read_text(encoding="utf-8").splitlines()
    start = lines.index("preflight:")
    recipe = []
    for line in lines[start + 1 :]:
        if line and not line.startswith((" ", "\t")):
            break
        recipe.append(line.strip())

    assert "just release-notes-check" in recipe
    assert recipe.index("just release-notes-check") == recipe.index("just requirements-lint") + 1
    assert "release-notes-check:" in lines
    assert "    uv run python scripts/release_notes.py --check" in lines


def test_missing_notes_are_refused(tmp_path):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.2": VALID_NOTES.encode()})

    result = _run(["--check"], root)

    assert result.returncode == 1
    assert result.stdout == b""
    assert result.stderr.decode().strip() == f"{EXPECTED_ONE}0"


def test_two_dated_folders_for_one_version_are_refused(tmp_path):
    notes = VALID_NOTES.encode()
    root = _make_project(
        tmp_path, "1.2.3", {"2026-01-01-v1.2.3": notes, "2026-01-02-v1.2.3": notes}
    )

    result = _run(["--check"], root)

    assert result.returncode == 1
    assert result.stderr.decode().strip() == f"{EXPECTED_ONE}2"


def test_notes_of_another_version_do_not_count(tmp_path):
    root = _make_project(
        tmp_path, "1.2.3", {"2026-01-01-v1.2.3": VALID_NOTES.encode(), "2026-01-02-v1.2.30": b"x"}
    )

    result = _run(["--check"], root)

    assert result.returncode == 0
    assert (
        result.stdout.decode().strip()
        == "release-notes: docs/releases-notes/2026-01-01-v1.2.3/release-notes.md ok"
    )


@Parametrization.autodetect_parameters()
@Parametrization.case(name="unknown_heading", notes="## Misc\n- Something.\n")
@Parametrization.case(name="empty_section", notes="## Bug Fixes\n## Enhancements\n- Something.\n")
@Parametrization.case(name="repeated_bullet", notes="## Bug Fixes\n- Same.\n- Same.\n")
@Parametrization.case(
    name="maintenance_mixed", notes="## Maintenance\n- Tidy.\n## Bug Fixes\n- Fixed.\n"
)
@Parametrization.case(name="bare_url", notes="## Bug Fixes\n- See https://example.com/docs.\n")
def test_invalid_notes_are_refused_with_their_path(tmp_path, notes):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": notes.encode()})

    result = _run(["--check"], root)

    assert result.returncode == 1
    assert result.stdout == b""
    message = result.stderr.decode().strip()
    assert message.startswith(
        "release-notes: docs/releases-notes/2026-01-01-v1.2.3/release-notes.md: "
    )
    assert len(message.splitlines()) == 1


def test_notes_that_are_not_utf8_are_refused(tmp_path):
    root = _make_project(
        tmp_path, "1.2.3", {"2026-01-01-v1.2.3": b"## Bug Fixes\n- \xff\xfe broken.\n"}
    )

    result = _run(["--check"], root)

    assert result.returncode == 1
    assert result.stderr.decode().strip().endswith("release-notes.md: not valid UTF-8")


@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_prefix", tag="1.2.3")
@Parametrization.case(name="two_parts", tag="v1.2")
@Parametrization.case(name="pre_release", tag="v1.2.3rc1")
@Parametrization.case(name="leading_zero", tag="v01.2.3")
def test_prepare_refuses_anything_but_a_stable_tag(tmp_path, tag):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": VALID_NOTES.encode()})

    result = _run(["--prepare", tag], root)

    assert result.returncode == 1
    assert result.stderr.decode().strip() == "release-notes: Expected a stable vX.Y.Z tag"
    assert not (root / "release-notes.md").exists()


def test_prepare_refusal_writes_no_output(tmp_path):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": b"## Misc\n- Something.\n"})
    output = root / "out" / "notes.md"
    output.parent.mkdir()

    missing = _run(["--prepare", "v9.9.9", "--output", str(output)], root)
    invalid = _run(["--prepare", "v1.2.3", "--output", str(output)], root)

    assert missing.returncode == 1
    assert invalid.returncode == 1
    assert not output.exists()


def test_prepare_defaults_to_release_notes_md(tmp_path):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": VALID_NOTES.encode()})

    result = _run(["--prepare", "v1.2.3"], root)

    assert result.returncode == 0
    assert (root / "release-notes.md").read_bytes() == VALID_NOTES.encode()


def test_prepare_keeps_non_ascii_bytes(tmp_path):
    notes = "## Enhancements\n- Résumé ✓ 日本語, \U0001f680. See [docs](https://example.com/é).\n".encode()
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": notes})
    output = root / "prepared.md"

    result = _run(["--prepare", "v1.2.3", "--output", str(output)], root)

    assert result.returncode == 0
    assert output.read_bytes() == notes


def test_prepare_writes_lf_line_endings(tmp_path):
    root = _make_project(
        tmp_path, "1.2.3", {"2026-01-01-v1.2.3": VALID_NOTES.replace("\n", "\r\n").encode()}
    )
    output = root / "prepared.md"

    result = _run(["--prepare", "v1.2.3", "--output", str(output)], root)

    assert result.returncode == 0
    assert output.read_bytes() == VALID_NOTES.encode()


@Parametrization.autodetect_parameters()
@Parametrization.case(name="none", arguments=[])
@Parametrization.case(name="both", arguments=["--check", "--prepare", "v1.2.3"])
@Parametrization.case(name="output_with_check", arguments=["--check", "--output", "x.md"])
def test_exactly_one_mode_is_required(tmp_path, arguments):
    root = _make_project(tmp_path, "1.2.3", {"2026-01-01-v1.2.3": VALID_NOTES.encode()})

    result = _run(arguments, root)

    assert result.returncode == 2
    assert result.stdout == b""
    assert not (root / "x.md").exists()


def test_unreadable_project_version_is_refused(tmp_path):
    (tmp_path / "pyproject.toml").write_text('[tool.x]\nversion = "1.2.3"\n', encoding="utf-8")

    result = _run(["--check"], tmp_path)

    assert result.returncode == 1
    assert result.stderr.decode().startswith(
        "release-notes: No readable [project] version in pyproject.toml"
    )
