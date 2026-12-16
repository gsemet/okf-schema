"""The checked-in embeddable report example, and this repository's own report in chunks."""

from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from jsonschema import Draft202012Validator

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.html_manifest import manifest_schema

REPOSITORY = Path(__file__).parents[1]
EXAMPLE = REPOSITORY / "examples" / "okfreq-examples"


def _write_chunks(bundle: Path, folder: Path) -> dict[str, Any]:
    result = CliRunner().invoke(
        okfreq, ["generate-report", str(bundle), "--html-chunks", str(folder)]
    )
    assert result.exit_code == 0, result.output
    return dict(json.loads((folder / "manifest.json").read_text(encoding="utf-8")))


def _without_run(manifest: dict[str, Any]) -> dict[str, Any]:
    """Return a manifest without the two values that change at each run."""
    kept = json.loads(json.dumps(manifest))
    kept.pop("generated_at")
    kept["generated_by"].pop("version")
    return kept


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S5
def test_the_checked_in_manifest_is_what_the_command_writes_from_the_example(
    tmp_path: Path,
) -> None:
    written = _write_chunks(EXAMPLE / "requirements", tmp_path / "chunks")
    frozen = json.loads(
        (EXAMPLE / "dist" / "requirements-manifest.json").read_text(encoding="utf-8")
    )
    assert _without_run(frozen) == _without_run(written)
    assert frozen["generated_at"] == "2026-09-01T00:00:00+00:00"
    assert frozen["generated_by"]["version"] == "0.0.0-example"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S5
def test_the_checked_in_manifest_schema_is_the_schema_of_the_code() -> None:
    frozen = json.loads(
        (EXAMPLE / "dist" / "requirements-manifest.schema.json").read_text(encoding="utf-8")
    )
    assert frozen == manifest_schema()


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S5
def test_the_checked_in_manifest_shows_a_diagram_a_retired_requirement_and_both_descriptions() -> (
    None
):
    manifest = json.loads(
        (EXAMPLE / "dist" / "requirements-manifest.json").read_text(encoding="utf-8")
    )
    Draft202012Validator(manifest_schema()).validate(manifest)
    assert any(page.get("diagram") for page in manifest["pages"])
    retired = [i for i, r in manifest["requirements"].items() if not r["active"]]
    assert retired and all(manifest["requirements"][i]["path"] is None for i in retired)
    described = [s for s in manifest["scopes"] if s["description"] and s["description_html"]]
    assert described
    assert any("*" in s["description"] and "<em>" in s["description_html"] for s in described)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
# @tests_req SwRS-OKFSCHEMA-OKFREQ-018#S1
def test_this_repository_report_in_chunks_is_valid_and_its_links_resolve(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "chunks"
    manifest = _write_chunks(REPOSITORY / "requirements", folder)
    Draft202012Validator(manifest_schema()).validate(manifest)
    assert manifest["format_version"] == 1
    written = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert {page["body"] for page in manifest["pages"]} <= written
    assert written - {page["body"] for page in manifest["pages"]} == {
        "manifest.json",
        *manifest["assets"].values(),
    }
    for page in manifest["pages"]:
        text = (folder / page["body"]).read_text(encoding="utf-8")
        assert text.startswith('<div class="okfreq-report')
        assert text.count("<h1") == 1
        assert not re.search(r"<(?:html|head|body|main|header|footer|script|style|link)\b", text)
        for target in re.findall(r'href="([^"]+)"', text):
            if target.startswith(("http://", "https://", "#")):
                continue
            joined = posixpath.normpath(
                posixpath.join(posixpath.dirname(page["body"]), target.split("#")[0])
            )
            assert joined in written, f"{page['body']} links to {target}"
        ids = re.findall(r'\sid="([^"]+)"', text)
        assert len(ids) == len(set(ids))
        for hook in ("history", "search", "q", "results"):
            assert hook not in ids
