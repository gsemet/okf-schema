"""``okfkb update --check`` and ``--diff`` write nothing and report what a run would do."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema._internal.utils import MARKDOWN_LINK_RE, find_broken_links
from okf_schema.api import index_bundle, update_bundle, validate_bundle
from okf_schema.cli import cli
from okf_schema.okfkb.cli import kb

ZONE_START = "<!-- okf:index:start -->"
NOTE = "---\ntype: Note\ntitle: {title}\ndescription: About {title}.\n---\n\n# {title}\n"
SCHEMA = (
    "title: Notes\n"
    "description: Every note of the team.\n"
    "type: object\n"
    "properties:\n"
    "  type: {type: string}\n"
)
OLD = "---\ntype: Note\ntitle: Old\nstatus: deprecated\nsuperseded_by: /new.md\n---\n\n# Old\n"
SOURCE = "---\ntype: Note\ntitle: Source\n---\n\nSee [old](old.md).\n"


def _note(title: str) -> str:
    return NOTE.format(title=title)


# Every bundle holds ``sub/deep.md``, so at least one index is missing.
BUNDLES: dict[str, dict[str, str | bytes]] = {
    "missing": {"a.md": _note("A")},
    "stale": {
        "a.md": _note("A"),
        "index.md": f"# kb\n\n{ZONE_START}\n\n- gone\n\n<!-- okf:index:end -->\n",
    },
    "damaged": {"a.md": _note("A"), "index.md": f"# kb\n\n{ZONE_START}\n"},
    "nested": {"_schema/Note.schema.yaml": SCHEMA, "sub/a.md": _note("A")},
    "superseded": {"old.md": OLD, "new.md": _note("New"), "source.md": SOURCE},
    "not_utf8_index": {"a.md": _note("A"), "index.md": b"# Caf\xe9\n"},
    # The entry of the child index reaches the root index that the same run creates.
    "link_to_new_index": {
        "a.md": _note("A"),
        "sub/index.md": "# sub\n\n- [Home](../index.md)\n- [Gone](../gone.md)\n",
    },
}


def _cases(function):  # noqa: ANN001, ANN202 - stacks one Parametrization case per bundle
    for name in reversed(BUNDLES):
        function = Parametrization.case(name=name, bundle=name)(function)
    return Parametrization.autodetect_parameters()(function)


def _make(root: Path, name: str) -> Path:
    bundle = root / "kb"
    files = {"sub/deep.md": _note("Deep"), **BUNDLES[name]}
    for relative, content in files.items():
        path = bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return bundle


def _snapshot(root: Path) -> dict[str, bytes | None]:
    """Return every file and folder below *root*; a folder has no bytes."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


def _update(root: Path, *options: str) -> Result:
    return CliRunner().invoke(kb, ["update", str(root), *options])


def _lines(result: Result, prefix: str) -> list[str]:
    return [line for line in result.stdout.splitlines() if line.startswith(prefix)]


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
@_cases
def test_check_and_diff_write_nothing(tmp_path: Path, bundle: str) -> None:
    root = _make(tmp_path, bundle)
    before = _snapshot(root)

    for options in (["--check"], ["--diff"], ["--check", "--diff"]):
        result = _update(root, *options)
        assert result.exception is None or isinstance(result.exception, SystemExit)
        assert _snapshot(root) == before, options
    for flags in ({"check": True}, {"diff": True}, {"check": True, "diff": True}):
        update_bundle(root, **flags)
        assert _snapshot(root) == before, flags


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
@_cases
def test_dry_run_reports_the_actions_and_warnings_of_the_real_run(
    tmp_path: Path, bundle: str
) -> None:
    root = _make(tmp_path, bundle)

    checked = update_bundle(root, check=True)
    diffed = update_bundle(root, diff=True)
    real = update_bundle(root)

    expected = [(u.path, u.action, u.warnings) for u in real.index_updates]
    for dry in (checked, diffed):
        assert [(u.path, u.action, u.warnings) for u in dry.index_updates] == expected
        assert dry.superseded_rewrites == real.superseded_rewrites
    assert _update(root, "--check").exit_code == 0


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="okfkb", group=kb, prefix=[])
@Parametrization.case(name="okf_schema_kb", group=cli, prefix=["kb"])
def test_check_names_each_index_and_exits_1_until_a_real_run(
    tmp_path: Path, group, prefix: list[str]
) -> None:
    root = _make(tmp_path, "missing")
    update = [*prefix, "update", str(root)]
    runner = CliRunner()

    checked = runner.invoke(group, [*update, "--check"])

    assert checked.exit_code == 1, checked.output
    assert "Index: 0 updated, 2 created, 0 unchanged, 0 skipped" in checked.stdout
    assert _lines(checked, "Would index: ") == [
        f"Would index: {root.resolve() / 'index.md'}",
        f"Would index: {root.resolve() / 'sub' / 'index.md'}",
    ]
    assert "properly linted" not in checked.stdout

    assert runner.invoke(group, update).exit_code == 0
    again = runner.invoke(group, [*update, "--check"])

    assert again.exit_code == 0, again.output
    assert "All files are properly linted." in again.stdout
    assert _lines(again, "Would ") == []


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
def test_check_exits_1_for_an_index_alone(tmp_path: Path) -> None:
    root = _make(tmp_path, "missing")
    assert _update(root).exit_code == 0
    index = root / "index.md"
    index.write_bytes(index.read_bytes().replace(b"About A.", b"Old words."))

    checked = _update(root, "--check")

    assert checked.exit_code == 1, checked.output
    assert _lines(checked, "Would index: ") == [f"Would index: {root.resolve() / 'index.md'}"]
    assert _lines(checked, "Would lint: ") == []


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
def test_check_exits_1_for_a_superseded_link_alone(tmp_path: Path) -> None:
    root = _make(tmp_path, "superseded")
    (root / "old.md").write_bytes(_note("Old").encode("utf-8"))
    assert _update(root, "--no-links").exit_code == 0
    old = root / "old.md"
    old.write_bytes(
        old.read_bytes().replace(
            b"type: Note\n", b"type: Note\nstatus: deprecated\nsuperseded_by: /new.md\n"
        )
    )

    checked = _update(root, "--check", "--no-links")

    assert checked.exit_code == 1, checked.output
    assert "Superseded links rewritten: 1" in checked.stdout
    assert _lines(checked, "Would ") == []
    assert "properly linted" not in checked.stdout


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
def test_check_does_not_count_a_skipped_index(tmp_path: Path) -> None:
    root = _make(tmp_path, "damaged")
    assert _update(root).exit_code == 0

    checked = _update(root, "--check")

    assert checked.exit_code == 0, checked.output
    assert "1 skipped" in checked.stdout


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
def test_diff_shows_the_indexes_and_the_rewritten_links(tmp_path: Path) -> None:
    root = _make(tmp_path, "superseded")
    (root / "source.md").write_bytes(SOURCE.rstrip("\n").encode("utf-8"))

    result = _update(root, "--diff")

    assert result.exit_code == 0, result.output
    lines = result.stdout.splitlines()
    assert "-See [old](old.md)." in lines and "+See [old](new.md)." in lines
    assert "\\ No newline at end of file" in lines
    for index in (root / "index.md", root / "sub" / "index.md"):
        assert f"+++ {index.resolve()}" in lines
    assert any(line.startswith("@@ -0,0 +1,") for line in lines)
    assert "+- [Deep](deep.md) — About Deep.  [Note]" in lines


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S6
def test_index_bundle_diff_of_a_crlf_index_has_plain_line_breaks(tmp_path: Path) -> None:
    root = _make(tmp_path, "stale")
    index = root / "index.md"
    index.write_bytes(index.read_bytes().replace(b"\n", b"\r\n"))
    before = _snapshot(root)

    updates = {update.path: update for update in index_bundle(root, diff=True)}

    assert _snapshot(root) == before
    patch = updates["index.md"].diff
    assert patch is not None and "\r" not in patch and "\n-- gone\n" in patch
    assert all(update.diff is None for update in index_bundle(root, check=True))


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="diff", args=["update", ".", "--diff"], code=0, text="Cache → 缓存")
@Parametrization.case(name="check", args=["update", ".", "--check"], code=1, text="old.md → new.md")
@Parametrization.case(name="get", args=["get", "new.md", "."], code=0, text="Cache → 缓存")
def test_okfkb_writes_utf8_to_an_output_that_cannot_hold_the_text(
    tmp_path: Path, args: list[str], code: int, text: str
) -> None:
    root = _make(tmp_path, "superseded")
    (root / "new.md").write_bytes(_note("Cache → 缓存").encode("utf-8"))

    # A process of its own: ``CliRunner`` gives UTF-8 streams, a redirected Windows output does not.
    result = subprocess.run(
        [sys.executable, "-c", "from okf_schema.okfkb.cli import kb; kb()", *args],
        cwd=root,
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
        check=False,
    )

    assert result.returncode == code, result.stderr
    assert text.encode("utf-8") in result.stdout


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S7
@Parametrization.autodetect_parameters()
# ``validate`` names the file on standard error, ``update --check`` on standard output.
@Parametrization.case(name="stderr", args=["validate", "."], content=b"---\ntitle: [\n---\n")
@Parametrization.case(name="stdout", args=["update", ".", "--check"], content=b"# A\n")
def test_okfkb_prints_a_name_that_is_not_valid_unicode(
    tmp_path: Path, args: list[str], content: bytes
) -> None:
    try:
        (tmp_path / "bad\udc80.md").write_bytes(content)
    except (OSError, UnicodeError):
        pytest.skip("this file system refuses a name that is not valid Unicode")

    result = subprocess.run(
        [sys.executable, "-c", "from okf_schema.okfkb.cli import kb; kb()", *args],
        cwd=tmp_path,
        capture_output=True,
        check=False,
    )

    assert b"Traceback" not in result.stderr, result.stderr
    assert b"bad\\udc80.md" in result.stdout + result.stderr


def _write_or_skip(path: Path, text: str) -> None:
    """Write a file whose name is not valid Unicode, or skip where the system refuses it."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    except (OSError, UnicodeError):
        pytest.skip("this file system refuses a name that is not valid Unicode")


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S8
def test_update_lists_names_that_are_not_valid_unicode(tmp_path: Path) -> None:
    root = tmp_path / "kb"
    _write_or_skip(root / "bad\udc80.md", "---\ntype: Note\n---\n\nSee [a](a.md).\n")
    _write_or_skip(root / "dir\udc80" / "deep.md", _note("Deep"))
    _write_or_skip(root / "dir\udc80" / "index.md", "# Dir\n\nStart at [deep](deep.md).\n")
    (root / "a.md").write_bytes(_note("A").encode("utf-8"))

    update_bundle(root)

    index = (root / "index.md").read_text(encoding="utf-8")
    assert "- [Bad\\udc80](bad%" in index and "- [dir\\udc80](./dir%" in index
    links = [target for _text, target in MARKDOWN_LINK_RE.findall(index)]
    assert len(links) == 4  # the three entries and the link of the summary
    assert find_broken_links(index, root / "index.md", root) == []
    assert {update.action for update in update_bundle(root).index_updates} == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S8
def test_update_moves_a_link_to_a_name_that_is_not_valid_unicode(tmp_path: Path) -> None:
    root = tmp_path / "kb"
    _write_or_skip(root / "bad\udc80.md", _note("New"))
    (root / "old.md").write_bytes(OLD.replace("/new.md", '"/bad\\uDC80.md"').encode("utf-8"))
    source = root / "source.md"
    source.write_bytes(SOURCE.encode("utf-8"))

    update_bundle(root)

    text = source.read_text(encoding="utf-8")
    assert "See [old](bad%" in text
    assert find_broken_links(text, source, root) == []


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S8
@Parametrization.autodetect_parameters()
@Parametrization.case(name="latin_1_escape", target="caf%E9.md")
@Parametrization.case(name="missing", target="caf%C3%A9.md")
def test_a_link_with_an_escape_that_names_no_file_is_broken(tmp_path: Path, target: str) -> None:
    assert find_broken_links(f"[c]({target})", tmp_path / "a.md", tmp_path) == [target]


# @tests_req SwRS-OKFSCHEMA-OKFKB-004#S8
def test_validation_suggests_a_path_to_a_name_that_is_not_valid_unicode(tmp_path: Path) -> None:
    _write_or_skip(tmp_path / "bad\udc80.md", _note("New"))
    (tmp_path / "old.md").write_bytes(
        OLD.replace("/new.md", '["bad\\uDC80.md"]').encode("utf-8"),
    )

    messages = [finding.message for finding in validate_bundle(tmp_path).warnings]

    assert any("/bad%" in message for message in messages), messages
