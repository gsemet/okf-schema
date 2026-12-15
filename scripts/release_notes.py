"""Check or prepare the reviewed release notes committed for a version.

The notes of a version live in ``docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md``.
``--check`` validates the notes of the version in ``pyproject.toml``. ``--prepare vX.Y.Z``
validates the notes of that stable tag and copies them to a file for the GitHub release.
Run it from the repository root. It needs only the standard library.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

HEADINGS = {
    "New Features",
    "Enhancements",
    "Bug Fixes",
    "Breaking Changes",
    "Examples",
    "Documentation",
    "Maintenance",
}

NOTES_ROOT = Path("docs/releases-notes")
NOTES_NAME = "release-notes.md"
STABLE_TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")


class RefusalError(Exception):
    """A reason to refuse, printed as ``release-notes: <reason>``."""


def validate_notes(notes: str) -> None:
    """Reject malformed notes, tool traces, empty sections, and duplicated bullets."""
    sections: list[str] = []
    bullets: set[str] = set()
    section_has_content = False
    for line in notes.strip().splitlines():
        if not line.strip():
            continue
        if line.startswith("## "):
            heading = line[3:]
            if (
                heading not in HEADINGS
                or heading in sections
                or (sections and not section_has_content)
            ):
                raise ValueError("Invalid, repeated, or empty release-note section")
            sections.append(heading)
            section_has_content = False
        elif sections and line.startswith("- ") and line[2:].strip():
            if line in bullets:
                raise ValueError("Duplicate release-note bullet")
            bullets.add(line)
            section_has_content = True
        else:
            raise ValueError("Notes must contain only permitted headings and flat bullets")
    if (
        not sections
        or not section_has_content
        or ("Maintenance" in sections and len(sections) != 1)
    ):
        raise ValueError("Empty notes or maintenance mixed with user-facing changes")
    if any(
        marker in notes for marker in ("```", "<thinking>", "<function_call", "assistant.reasoning")
    ):
        raise ValueError("Notes contain fences or execution traces")
    without_links = re.sub(r"\[[^\]\n]+\]\(https://[^\s)]+\)", "", notes)
    if re.search(r"https?://", without_links):
        raise ValueError("Documentation URLs must be inline HTTPS Markdown links")


def project_version(pyproject: Path) -> str:
    """Read ``[project] version`` from a ``pyproject.toml`` file."""
    try:
        version = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["version"]
    except OSError as error:
        raise RefusalError(f"Cannot read {pyproject.as_posix()}: {error.strerror}") from error
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, KeyError, TypeError) as error:
        raise RefusalError(f"No readable [project] version in {pyproject.as_posix()}") from error
    if not isinstance(version, str) or not version:
        raise RefusalError(f"No readable [project] version in {pyproject.as_posix()}")
    return version


def notes_files(version: str) -> list[Path]:
    """List the notes files of the dated folders of one version."""
    folder = re.compile(rf"\d{{4}}-\d{{2}}-\d{{2}}-v{re.escape(version)}")
    if not NOTES_ROOT.is_dir():
        return []
    return sorted(
        path / NOTES_NAME
        for path in NOTES_ROOT.iterdir()
        if folder.fullmatch(path.name) and (path / NOTES_NAME).is_file()
    )


def read_valid_notes(version: str) -> tuple[Path, str]:
    """Find the one notes file of a version, validate it and return its LF text."""
    found = notes_files(version)
    if len(found) != 1:
        raise RefusalError(
            "Expected one docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md, "
            f"found {len(found)}"
        )
    path = found[0]
    try:
        text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
        validate_notes(text)
    except UnicodeDecodeError as error:
        raise RefusalError(f"{path.as_posix()}: not valid UTF-8") from error
    except ValueError as error:
        raise RefusalError(f"{path.as_posix()}: {error}") from error
    return path, text


def check() -> int:
    """Validate the notes of the version in ``pyproject.toml``."""
    path, _ = read_valid_notes(project_version(Path("pyproject.toml")))
    print(f"release-notes: {path.as_posix()} ok")
    return 0


def prepare(tag: str, output: Path) -> int:
    """Validate the notes of a stable tag and write them, as UTF-8 with LF, to output."""
    if not STABLE_TAG.fullmatch(tag):
        raise RefusalError("Expected a stable vX.Y.Z tag")
    _, text = read_valid_notes(tag[1:])
    output.write_bytes(text.encode("utf-8"))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run one mode and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--check", action="store_true", help="validate the notes of the project version"
    )
    modes.add_argument("--prepare", metavar="vX.Y.Z", help="validate and write the notes of a tag")
    parser.add_argument("--output", type=Path, help="file for --prepare")
    arguments = parser.parse_args(argv)
    if arguments.output is not None and arguments.prepare is None:
        parser.error("--output only applies to --prepare")
    try:
        if arguments.check:
            return check()
        return prepare(arguments.prepare, arguments.output or Path(NOTES_NAME))
    except RefusalError as refusal:
        print(f"release-notes: {refusal}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
