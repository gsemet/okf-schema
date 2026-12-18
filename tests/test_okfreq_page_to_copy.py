"""Test that the code a host is told to copy refuses a manifest of another format number.

``docs/source/reference/okfreq-report-formats.md`` and ``skills/okfreq/references/embedding.md``
each give a Python block under "The page to copy". The tests of the documentation's own
extension and of the acceptance host run their own code; this one runs the block of each document
as it is in the checkout, on chunks whose ``format_version`` is 2.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from parametrization import Parametrization

from tests.test_okfreq_html_report import chunks_of, manifest_of, rich_project

ROOT = Path(__file__).resolve().parent.parent
MESSAGE = "okfreq report manifest: format 2 is not supported by this site (supported: 1)."


def page_to_copy(document: Path) -> str:
    """Return the Python block that follows the heading "The page to copy" in ``document``."""
    text = document.read_text(encoding="utf-8")
    section = text.split("## The page to copy", 1)[1]
    block = re.search(r"```python\n(.*?)\n```", section, re.DOTALL)
    assert block is not None, f"{document} has no Python block under 'The page to copy'"
    return block[1] + "\n"


def write_chunks(folder: Path, root: Path, format_version: int) -> None:
    """Write the chunks of the bundle at ``root`` in ``folder``, with the given format number."""
    files = chunks_of(root)
    manifest = manifest_of(files)
    manifest["format_version"] = format_version
    for name, data in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="reference", document="docs/source/reference/okfreq-report-formats.md")
@Parametrization.case(name="skill", document="skills/okfreq/references/embedding.md")
def test_the_page_to_copy_refuses_a_format_2_manifest_and_writes_nothing(
    tmp_path: Path, document: str
) -> None:
    source = page_to_copy(ROOT / document)
    script = tmp_path / "script" / "build.py"
    script.parent.mkdir()
    script.write_text(source, encoding="utf-8")
    work = tmp_path / "work"
    write_chunks(work / "chunks", rich_project(tmp_path / "bundle"), 2)
    done = subprocess.run(
        [sys.executable, "-I", str(script)], cwd=work, capture_output=True, text=True, check=False
    )
    assert done.returncode == 1
    assert done.stderr.strip() == MESSAGE
    assert done.stdout == ""
    assert not (work / "public").exists()
    assert sorted(p.name for p in work.iterdir()) == ["chunks"]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-019#S5
def test_the_page_to_copy_writes_the_pages_from_a_format_1_manifest(tmp_path: Path) -> None:
    """The same block, given format 1, builds the pages: the refusal is only the format check."""
    script = tmp_path / "script" / "build.py"
    script.parent.mkdir()
    script.write_text(
        page_to_copy(ROOT / "skills/okfreq/references/embedding.md"), encoding="utf-8"
    )
    work = tmp_path / "work"
    write_chunks(work / "chunks", rich_project(tmp_path / "bundle"), 1)
    done = subprocess.run(
        [sys.executable, "-I", str(script)], cwd=work, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    assert (work / "public" / "index.html").is_file()
