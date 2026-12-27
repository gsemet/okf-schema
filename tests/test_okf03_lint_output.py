"""Tests of the OKF 0.3 supersession warning (W23) and of what ``lint`` prints (spec 1.7, 1.8)."""

from __future__ import annotations

import re
from pathlib import Path

from click.testing import CliRunner

from okf_schema.api import index_bundle, lint_bundle, validate_bundle, validate_markdown_files
from okf_schema.cli import cli
from okf_schema.file_links import check_file_links
from okf_schema.okfkb.cli import kb

GENERATED = 'generated: {at: "2026-01-01T00:00:00Z", by: "bot/1"}\n'
INDEX = '---\nokf_version: "0.3"\n---\n\n# Bundle\n'


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _concept(extra: str = "", *, title: str = "T", description: str = "D") -> str:
    return (
        f"---\ntype: concept\ntitle: {title}\ndescription: {description}\n"
        f"{GENERATED}{extra}---\n\n# {title}\n"
    )


def _bundle(tmp_path: Path, files: dict[str, str]) -> Path:
    root = tmp_path / "bundle"
    _write(root, "index.md", INDEX)
    for relative, text in files.items():
        _write(root, relative, text)
    return root


def _codes(report: object, code: str) -> list[str]:
    findings = [*report.errors, *report.warnings, *report.infos]  # type: ignore[attr-defined]
    return [f.message for f in findings if f.code == code]


def _supersession_files() -> dict[str, str]:
    return {
        "old.md": _concept("status: deprecated\nsuperseded_by: [new-a.md, new-b]\n", title="Old"),
        "new-a.md": _concept(title="New A", description="The first new one"),
        "new-b.md": _concept(title="New B", description="The second new one"),
    }


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_list_gives_one_block_per_replacement(tmp_path: Path) -> None:
    """A list is W23: the form to write, the rule of choice and one block per item."""
    root = _bundle(tmp_path, _supersession_files())
    messages = _codes(validate_bundle(root), "W23")
    assert len(messages) == 1
    message = messages[0]
    assert "superseded_by is a list" in message
    assert "OKF 0.3 takes a single path" in message
    assert "a reader who follows a link to this document should land on" in message
    for expected in ("New A", "The first new one", "New B", "superseded_by: /new-a.md"):
        assert expected in message
    assert "replaced_by: [/new-b.md]" in message or "replaced_by: [new-b]" in message


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_blocks_pasted_into_the_file_leave_no_w23(tmp_path: Path) -> None:
    """Whichever block the message proposes, pasting it leaves no W23."""
    root = _bundle(tmp_path, _supersession_files())
    message = _codes(validate_bundle(root), "W23")[0]
    pasted: list[list[str]] = []
    for line in message.splitlines():
        line = line.strip()
        if line.startswith("superseded_by: /"):
            pasted.append([line])
        elif line.startswith("replaced_by: [") and pasted:
            pasted[-1].append(line)
    assert len(pasted) == 2
    for lines in pasted:
        _write(root, "old.md", _concept("status: deprecated\n" + "\n".join(lines) + "\n"))
        report = validate_bundle(root)
        assert _codes(report, "W23") == []
        assert report.errors == []


def _three_item_files() -> dict[str, str]:
    return {
        "old.md": _concept(
            "status: deprecated\nsuperseded_by: [new-a.md, new-b, new-c]\n", title="Old"
        ),
        "new-a.md": _concept(title="New A", description="The first new one"),
        "new-b.md": _concept(title="New B", description="The second new one"),
        "sub/new-c.md": _concept(title="New C", description="The third new one"),
    }


def _pasted_blocks(message: str) -> list[list[str]]:
    """Return the ``superseded_by`` (and ``replaced_by``) lines of each block of *message*."""
    blocks: list[list[str]] = []
    for line in message.splitlines():
        line = line.strip()
        if line.startswith("superseded_by: /"):
            blocks.append([line])
        elif line.startswith("replaced_by: [") and blocks:
            blocks[-1].append(line)
    return blocks


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_pasting_any_of_three_blocks_the_last_included_leaves_no_w23(tmp_path: Path) -> None:
    """With three items, the block of each one, the last included, resolves the warning."""
    root = _bundle(tmp_path, _three_item_files())
    message = _codes(validate_bundle(root), "W23")[0]
    for title in ("New A", "New B", "New C"):
        assert f"title: {title}" in message
    blocks = _pasted_blocks(message)
    assert [block[0] for block in blocks] == [
        "superseded_by: /new-a.md",
        "superseded_by: /new-b.md",
        "superseded_by: /sub/new-c.md",
    ]
    assert blocks[-1][1] == "replaced_by: [new-a.md, new-b]"
    assert all(len(block) == 2 for block in blocks)
    for block in blocks:
        _write(root, "old.md", _concept("status: deprecated\n" + "\n".join(block) + "\n"))
        report = validate_bundle(root)
        assert _codes(report, "W23") == []
        assert report.errors == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_item_matching_no_file_or_several_is_shown_as_such(tmp_path: Path) -> None:
    """An item that finds nothing, or two files, has no field to paste."""
    files = {
        "old.md": _concept(
            "status: deprecated\nsuperseded_by: [ghost, twin, new-a]\n", title="Old"
        ),
        "new-a.md": _concept(title="New A"),
        "x/twin.md": _concept(title="Twin X"),
        "y/twin.md": _concept(title="Twin Y"),
    }
    root = _bundle(tmp_path, files)
    message = _codes(validate_bundle(root), "W23")[0]
    assert "Item [0] 'ghost':" in message
    assert "matches no file in the bundle; there is nothing to paste for it." in message
    assert "Item [1] 'twin':" in message
    assert "matches several files; there is nothing to paste for it." in message
    assert "candidate: /x/twin.md" in message
    assert "candidate: /y/twin.md" in message
    # Only the item that resolves has fields to paste, and they keep the others as written.
    assert _pasted_blocks(message) == [["superseded_by: /new-a.md", "replaced_by: [ghost, twin]"]]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_set_but_not_deprecated(tmp_path: Path) -> None:
    """A set ``superseded_by`` on a concept whose status is not ``deprecated`` is W23."""
    root = _bundle(tmp_path, {"set.md": _concept("superseded_by: /new.md\n"), "new.md": _concept()})
    messages = _codes(validate_bundle(root), "W23")
    assert len(messages) == 1
    assert "status" in messages[0]
    assert "deprecated" in messages[0]
    assert "status: deprecated" in messages[0]
    assert "superseded_by" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_is_silent_for_a_deprecated_concept_with_a_path(tmp_path: Path) -> None:
    """``status: deprecated`` with a single path is the OKF 0.3 form."""
    root = _bundle(
        tmp_path,
        {"old.md": _concept("status: deprecated\nsuperseded_by: /new.md\n"), "new.md": _concept()},
    )
    assert _codes(validate_bundle(root), "W23") == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_w23_list_in_validate_md_with_and_without_a_bundle_root(tmp_path: Path) -> None:
    """``validate-md`` gives W23 with the titles when a bundle root is known, else the items."""
    root = _bundle(tmp_path, _supersession_files())
    schemas = tmp_path / "schemas"
    schemas.mkdir()
    old = str(root / "old.md")

    with_root = validate_markdown_files([old], schemas, bundle_root=root)
    messages = _codes(with_root, "W23")
    assert len(messages) == 1
    assert "New A" in messages[0]
    assert "superseded_by: /new-a.md" in messages[0]

    without_root = validate_markdown_files([old], schemas)
    messages = _codes(without_root, "W23")
    assert len(messages) == 1
    assert "superseded_by is a list" in messages[0]
    assert "new-a.md" in messages[0]
    assert "new-b" in messages[0]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S12
def test_schema_that_declares_a_list_gets_a_hint_on_e4_and_w23(tmp_path: Path) -> None:
    """A project schema that still declares ``superseded_by`` as a list is named."""
    files = {
        **_supersession_files(),
        "_schema/concept.schema.yaml": (
            "type: object\nproperties:\n  superseded_by:\n    type: array\n"
            "    items: {type: string}\n"
        ),
    }
    root = _bundle(tmp_path, {**files, "set.md": _concept("superseded_by: /new-a.md\n")})
    report = validate_bundle(root)
    hint = "_schema/concept.schema.yaml"
    assert any(hint in message for message in _codes(report, "E4"))
    assert any(hint in message for message in _codes(report, "W23"))


# @tests_req SwRS-OKFSCHEMA-CORE-006#S11
def test_path_field_resolution_checks_the_path_from_the_bundle_root(tmp_path: Path) -> None:
    """A ``path-field`` link resolves ``/`` from the bundle root and reports a missing file."""
    root = _bundle(tmp_path, {"sub/old.md": _concept(), "new.md": _concept()})
    schema = {
        "properties": {
            "superseded_by": {
                "type": "string",
                "x-okf-link": {"resolution": "path-field", "syntax": "plain"},
            }
        }
    }
    document = root / "sub" / "old.md"
    found = check_file_links({"superseded_by": "/new.md"}, schema, document, bundle_root=root)
    assert found == []
    relative = check_file_links({"superseded_by": "../new.md"}, schema, document, bundle_root=root)
    assert relative == []
    missing = check_file_links({"superseded_by": "/gone.md"}, schema, document, bundle_root=root)
    assert [d.code for d in missing] == ["E10"]
    assert "does not resolve to a file" in missing[0].message
    outside = check_file_links({"superseded_by": "../../x.md"}, schema, document, bundle_root=root)
    assert [d.code for d in outside] == ["E10"]
    assert "not a path inside the bundle" in outside[0].message


# ---------------------------------------------------------------------------
# 1.8 What lint tells
# ---------------------------------------------------------------------------


def _messy_bundle(tmp_path: Path) -> Path:
    """A bundle that lint changes and still leaves findings in."""
    return _bundle(
        tmp_path,
        {
            "a.md": (
                "---\ntype: concept\ntitle: A\n"
                f"{GENERATED}tags:\n  - x\n  - y\n"
                "sources:\n  - id: s1\n    resource: https://example.com/a\n---\n\n"
                "[gone](missing.md) and a note[^zz].\n"
            ),
            "b.md": "---\ntype: concept\ntitle: B\ndescription: D\n---\n\n# B\n",
            "sub/c.md": _concept(title="C"),
        },
    )


def _finding_lines(output: str) -> list[str]:
    return sorted(line.strip() for line in output.splitlines() if "[" in line and "]" in line)


def _codes_in(output: str) -> set[str]:
    return set(re.findall(r"\[((?:E|W|I)\d+)\]", output))


# @tests_req SwRS-OKFSCHEMA-CORE-003#S5
def test_lint_prints_the_findings_validate_reports_on_the_result(tmp_path: Path) -> None:
    """After lint, the findings printed are those of ``validate`` without options."""
    root = _messy_bundle(tmp_path)
    runner = CliRunner()
    linted = runner.invoke(cli, ["lint", "--path", str(root)])
    assert linted.exit_code == 0
    validated = runner.invoke(cli, ["validate", "--path", str(root)])
    printed = _finding_lines(linted.output)
    reported = _finding_lines(validated.output)
    assert printed == reported
    assert {"W1", "W2", "W4", "W7", "W12"} <= _codes_in(linted.output)
    assert "block-style lists" in linted.output
    assert "Linted: " in linted.output


# @tests_req SwRS-OKFSCHEMA-CORE-003#S5
def test_lint_check_and_diff_write_nothing_and_print_what_validate_reports(
    tmp_path: Path,
) -> None:
    """``--check`` and ``--diff`` print the findings of the files as they are."""
    root = _messy_bundle(tmp_path)
    before = (root / "a.md").read_text(encoding="utf-8")
    runner = CliRunner()
    validated = runner.invoke(cli, ["validate", "--path", str(root)])
    checked = runner.invoke(cli, ["lint", "--path", str(root), "--check"])
    assert checked.exit_code == 1
    assert "Would lint: " in checked.output
    assert (root / "a.md").read_text(encoding="utf-8") == before
    assert _finding_lines(validated.output) == [
        line for line in _finding_lines(checked.output) if not line.startswith("Would lint")
    ]
    diffed = runner.invoke(cli, ["lint", "--path", str(root), "--diff"])
    assert diffed.exit_code == 0
    assert (root / "a.md").read_text(encoding="utf-8") == before
    assert "W2" in diffed.output
    assert "-tags:" in diffed.output or "+tags: [x, y]" in diffed.output


# @tests_req SwRS-OKFSCHEMA-CORE-003#S5
def test_lint_check_exit_code_ignores_warnings_it_never_failed_on(tmp_path: Path) -> None:
    """A clean file with an unfixed warning still passes ``--check``."""
    root = _bundle(tmp_path, {"a.md": _concept(), "b.md": _concept("tags: [t]\n")})
    _write(root, "sub/c.md", _concept(title="C"))
    runner = CliRunner()
    assert runner.invoke(cli, ["lint", "--path", str(root)]).exit_code == 0
    result = runner.invoke(cli, ["lint", "--path", str(root), "--check"])
    assert result.exit_code == 0
    assert "W4" in result.output
    assert "All files are properly linted." in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-003#S5
def test_okfkb_update_prints_the_findings_it_leaves(tmp_path: Path) -> None:
    """``okfkb update`` prints every error and every warning it did not fix."""
    root = _messy_bundle(tmp_path)
    index_bundle(root)
    result = CliRunner().invoke(kb, ["update", str(root)])
    assert result.exit_code == 0
    assert {"W2", "W7", "W12"} <= _codes_in(result.output)
    assert "Linted:" in result.output


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w7_on_sources_gives_the_inline_form_to_write_by_hand(tmp_path: Path) -> None:
    """W7 names ``sources`` and gives the inline form, since lint leaves the block alone."""
    root = _messy_bundle(tmp_path)
    lint_bundle(root)
    messages = _codes(validate_bundle(root), "W7")
    assert len(messages) == 1
    message = messages[0]
    assert "'sources'" in message
    assert "sources: [{id: s1, resource: 'https://example.com/a'}]" in message or (
        "sources: [{id: s1, resource: https://example.com/a}]" in message
    )
    assert "Run 'okf-schema lint" not in message.split("sources:")[0].split("Fix for 'sources'")[0]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w7_on_a_fixable_list_says_what_lint_does(tmp_path: Path) -> None:
    """For ``tags`` the message gives the inline form and names ``lint``."""
    root = _bundle(tmp_path, {"a.md": _concept("tags:\n  - x\n  - y\n")})
    message = _codes(validate_bundle(root), "W7")[0]
    assert "'tags'" in message
    assert "tags: [a, b]" in message
    assert "okf-schema lint" in message


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w12_prints_the_source_id(tmp_path: Path) -> None:
    """W12 names the footnote id, not a literal placeholder."""
    root = _bundle(tmp_path, {"a.md": _concept().replace("# T", "# T\n\nNote[^zz].")})
    message = _codes(validate_bundle(root), "W12")[0]
    assert "'[^zz]'" in message
    assert "id: zz" in message
    assert "{ref_id}" not in message


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w10_names_okf_0_3_and_lists_every_actor_form(tmp_path: Path) -> None:
    """A malformed ``by`` names the forms OKF 0.3 accepts."""
    root = _bundle(
        tmp_path,
        {"a.md": _concept("verified:\n  - by: nobody\n    at: 2026-01-01T00:00:00Z\n")},
    )
    message = _codes(validate_bundle(root), "W10")[0]
    for form in (
        "OKF 0.3",
        "<producer>/<version>",
        "'human:<id>'",
        "'team:<id>'",
        "'process:<id>'",
    ):
        assert form in message
    assert "nobody" in message


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_e4_names_the_field_the_value_the_rule_and_the_change(tmp_path: Path) -> None:
    """A schema error says what was found, which rule failed and what to write."""
    files = {
        "_schema/concept.schema.yaml": (
            "type: object\nrequired: [owner]\nproperties:\n  rank:\n    type: integer\n"
            "  kind:\n    enum: [a, b]\n"
        ),
        "a.md": _concept("rank: high\nkind: c\n"),
    }
    root = _bundle(tmp_path, files)
    messages = _codes(validate_bundle(root), "E4")
    text = "\n".join(messages)
    assert len(messages) == 3
    assert "[rank]" in text and "Found: 'high'" in text and "Fix: write 'rank' as 'integer'" in text
    assert "[kind]" in text and "Fix: set 'kind' to one of ['a', 'b']" in text
    assert "[owner]" in text and "Fix: add 'owner: <value>' to the frontmatter" in text
    assert "Rule (schema 'concept')" in text


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w1_w2_w4_w6_say_what_to_change(tmp_path: Path) -> None:
    """Each warning ends with the exact change to make."""
    root = _bundle(
        tmp_path,
        {
            "a.md": (f"---\ntype: ghost\ntitle: A\n{GENERATED}---\n\n[gone](missing.md)\n"),
            "sub/c.md": _concept(title="C"),
            "_schema/concept.schema.yaml": "type: object\n",
        },
    )
    report = validate_bundle(root)
    assert "Fix: add 'description: <text>'" in _codes(report, "W1")[0]
    assert "Fix: point the link at an existing file" in _codes(report, "W2")[0]
    assert "Fix: run 'okf-schema index --path <bundle>'" in _codes(report, "W4")[0]
    assert "ghost.schema.yaml" in _codes(report, "W6")[0]


# @tests_req SwRS-OKFSCHEMA-CORE-001#S9
def test_w16_and_w11_name_the_field_and_the_value(tmp_path: Path) -> None:
    """The date warnings name ``stale_after`` and the value found."""
    root = _bundle(
        tmp_path,
        {
            "bad.md": _concept("stale_after: someday\n"),
            "old.md": _concept("stale_after: 2001-01-01\n"),
        },
    )
    report = validate_bundle(root)
    assert "stale_after value 'someday'" in _codes(report, "W16")[0]
    assert "'2001-01-01'" in _codes(report, "W11")[0]
    assert "Fix:" in _codes(report, "W16")[0] and "Fix:" in _codes(report, "W11")[0]


# ---------------------------------------------------------------------------
# One case of every code ``validate`` gives without options
# ---------------------------------------------------------------------------

#: Every code ``validate`` can give on a bundle without options, as the bundle below holds
#: it. Left out: E0 and E11 (the bundle or a schema is unusable, no walk), W0 (a file path
#: given to ``validate-md``), W14 (a derivation graph exists only in an okfkb bundle),
#: W15 and E10 (``--check-file-links`` only) and I1 (an empty schema file).
EVERY_CODE = {
    *("E1", "E3", "E4", "E8"),
    *(f"W{n}" for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 16, 17, 18, 19)),
    *("W20", "W21", "W22", "W23", "W24", "W26", "W27", "W28"),
}

#: W25 cannot come with W24, the unknown version that ``EVERY_CODE`` holds: it has its own.
UNREADABLE_ROOT_CODES = {"W25", "W28"}

#: The codes that ``lint`` fixes, so that it does not print them once it has run.
FIXED_BY_LINT = {"W8"}


def _every_code_bundle(tmp_path: Path) -> Path:
    root = tmp_path / "every"
    _write(root, "index.md", '---\nokf_version: "0.4"\n---\n\n# Bundle\n')
    _write(root, "log.md", "---\ntitle: x\n---\n\n## 2026-01-01\n\n## 2026-01-01\n\n## Later\n")
    _write(root, "sub/index.md", "---\ntitle: wrong\n---\n\n# Sub\n")
    _write(root, "sub/ok.md", _concept(title="Ok"))
    _write(root, "sub/log.md", "Entries with no date heading.\n")  # W28
    _write(root, "w26.md", _concept().replace("\n---\n", "\n----\n"))  # W26
    _write(root, "nodex/ok.md", _concept(title="Ok"))  # W4: no index.md
    _write(root, "unparseable.md", "---\ntype: [unclosed\n---\n\n# X\n")  # E1
    _write(root, "annex.md", "# Annex\n\nNo frontmatter.\n")  # W19
    _write(root, "_schema/strict.schema.yaml", "type: object\nrequired: [must]\n")
    _write(root, "_schema/broken.schema.yaml", "a: [unclosed\n")  # W17
    _write(root, "e4.md", _concept().replace("type: concept", "type: strict"))  # E4
    _write(root, "w6.md", _concept().replace("type: concept", "type: nothing"))  # W6
    _write(
        root,
        "sources.md",
        "---\ntype: concept\ntitle: S\ndescription: D\n"
        + GENERATED
        + "sources:\n"
        + "  - id: s1\n    resource: data/none.md\n"  # W13
        + "  - id: s1\n    resource: https://example.com/b\n"  # E8
        + "  - id: s2\n"  # W20
        + "---\n\n# S\n\n# Citations\n\nA note[^zz].\n",  # W9, W12
    )
    _write(root, "w1.md", "---\ntype: concept\n" + GENERATED + "---\n\n# W1\n")
    _write(root, "w3.md", "---\ntype: concept\ntitle: W3\ndescription: D\n---\n\n# W3\n")
    _write(
        root,
        "w8.md",
        "---\ntype: concept\ntitle: W8\ndescription: D\n"
        "timestamp: 2026-01-01T00:00:00Z\n---\n\n# W8\n",
    )
    _write(
        root,
        "w22.md",
        _concept().replace(
            'generated: {at: "2026-01-01T00:00:00Z", by: "bot/1"}\n',
            'generated: {at: "2026-01-01T00:00:00Z"}\n',
        ),
    )
    _write(root, "w10.md", _concept('verified: [{by: alice, at: "2026-02-01T00:00:00Z"}]\n'))
    _write(root, "w21.md", _concept("verified: [{by: human:a}]\n"))
    _write(root, "w11.md", _concept("stale_after: 2000-01-01\n"))
    _write(root, "w16.md", _concept("stale_after: tomorrow\n"))
    _write(root, "w23.md", _concept("superseded_by: [w1.md, w3.md]\nstatus: deprecated\n"))
    _write(root, "w2.md", _concept().replace("# T", "# T\n\n[gone](missing.md)"))
    _write(root, "fixable.md", _concept("tags:\n  - a\n  - b\n"))  # lint makes it inline
    return root


def _printed(output: str) -> list[str]:
    """Return the finding lines of a command output (``LEVEL [CODE] message``), sorted."""
    pattern = re.compile(r"^(ERROR|WARNING|INFO)\s+\[(?:E|W|I)\d+\]")
    return sorted(line.strip() for line in output.splitlines() if pattern.match(line))


def _unreadable_root_bundle(tmp_path: Path) -> Path:
    root = tmp_path / "unreadable"
    _write(root, "index.md", "---\n- a\n---\n\n# Bundle\n\n- [Ok](ok.md)\n")  # W25
    _write(root, "log.md", "Entries with no date heading.\n")  # W28
    _write(root, "ok.md", _concept(title="Ok"))
    return root


# @tests_req SwRS-OKFSCHEMA-CORE-001#S10
def test_lint_prints_the_findings_of_validate_for_an_unreadable_root_index(tmp_path: Path) -> None:
    """``lint`` in its three forms prints W25 as ``validate`` does."""
    runner = CliRunner()
    root = _unreadable_root_bundle(tmp_path)
    before = runner.invoke(cli, ["validate", "--path", str(root)])
    assert _codes_in(before.output) == UNREADABLE_ROOT_CODES, before.output
    for options in (["--check"], ["--diff"], []):
        linted = runner.invoke(cli, ["lint", "--path", str(root), *options])
        after = runner.invoke(cli, ["validate", "--path", str(root)])
        assert _printed(linted.output) == _printed(after.output), linted.output


# @tests_req SwRS-OKFSCHEMA-CORE-003#S5
def test_lint_prints_the_same_findings_as_validate_for_every_code(tmp_path: Path) -> None:
    """On a bundle holding every code, ``lint`` prints what ``validate`` gives after it."""
    runner = CliRunner()
    root = _every_code_bundle(tmp_path)
    before = runner.invoke(cli, ["validate", "--path", str(root)])
    assert _codes_in(before.output) >= EVERY_CODE, EVERY_CODE - _codes_in(before.output)

    # --check and --diff write nothing and print what validate reports just before.
    checked = runner.invoke(cli, ["lint", "--path", str(root), "--check"])
    assert _printed(checked.output) == _printed(before.output)
    diffed = runner.invoke(cli, ["lint", "--path", str(root), "--diff"])
    assert _printed(diffed.output) == _printed(before.output)
    assert runner.invoke(cli, ["validate", "--path", str(root)]).output == before.output

    linted = runner.invoke(cli, ["lint", "--path", str(root)])
    after = runner.invoke(cli, ["validate", "--path", str(root)])
    assert _printed(linted.output) == _printed(after.output)
    assert _codes_in(linted.output) == (EVERY_CODE - FIXED_BY_LINT)
    # Exit codes do not change: lint exits 0 whatever it prints, validate fails on errors.
    assert linted.exit_code == 0
    assert after.exit_code == 1
    assert checked.exit_code == 1  # a pending change
    assert "tags: [a, b]" in (root / "fixable.md").read_text(encoding="utf-8")
