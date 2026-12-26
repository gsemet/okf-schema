"""Tests of ``okfreq trace-compare`` and of the ``marker_counts`` it reads."""

from __future__ import annotations

import codecs
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner, Result
from parametrization import Parametrization

from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import create_requirement, init_requirements, marker_scan

OLD_KEYS = [
    "implemented",
    "tested",
    "validation_tests",
    "accepted",
    "scenario_markers",
    "duplicates",
    "non_leaf",
    "missing_ids",
    "warnings",
]
STRS_1 = "StRS-default-001"
STRS_2 = "StRS-default-002"
SWRS_1 = "SwRS-default-001"
SWRS_2 = "SwRS-default-002"


def _verb(files: dict[str, int], fragments: dict[str, int]) -> dict[str, dict[str, int]]:
    return {"files": files, "fragments": fragments}


def _entry(
    implements: dict[str, int] | None = None,
    tests: dict[str, int] | None = None,
    accepts: dict[str, int] | None = None,
    **fragments: dict[str, int],
) -> dict[str, Any]:
    """Return the counts of one requirement; keywords give the fragments of a verb."""
    files = {"implements": implements, "tests": tests, "accepts": accepts}
    return {
        verb: _verb(found or {}, fragments.get(f"{verb}_fragments", {}))
        for verb, found in files.items()
    }


def _trace(counts: dict[str, Any]) -> dict[str, Any]:
    return {"implemented": {}, "tested": {}, "warnings": [], "marker_counts": counts}


def _save(path: Path, value: object) -> Path:
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def _invoke(*args: str) -> Result:
    return CliRunner().invoke(okfreq, ["trace-compare", *args])


def _compare(before: object, after: object, mapping: object) -> Result:
    """Save the three inputs in the current folder and compare them."""
    _save(Path("before.json"), before)
    _save(Path("after.json"), after)
    _save(Path("mapping.json"), mapping)
    return _invoke("before.json", "after.json", "--mapping", "mapping.json")


@pytest.fixture(autouse=True)
def _in_tmp_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run in an empty folder, so that messages name the files as they were typed."""
    monkeypatch.chdir(tmp_path)


def _write(project: Path, name: str, text: str) -> None:
    path = project / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _project(tmp_path: Path) -> Path:
    """Return a project with two requirements of each tier."""
    root = init_requirements(tmp_path)
    assert isinstance(root, Path)
    for level, title, derives_from in (
        ("StRS", "Export", None),
        ("StRS", "Share", None),
        ("SwRS", "Write", [STRS_1]),
        ("SwRS", "Send", [STRS_2]),
    ):
        create_requirement(
            root,
            level,
            title,
            f"The {title} capability SHALL work.",
            project="demo",
            scope="default",
            origin="native",
            derives_from=derives_from,
        )
    return root


def _marked_project(tmp_path: Path) -> Path:
    root = _project(tmp_path)
    _write(
        tmp_path,
        "tests/test_m.py",
        f"# @tests_req {SWRS_1}#S1\n\n# @tests_req {SWRS_1}\n# @tests_req {STRS_1}#S2\n"
        f"# @accepts_req {STRS_1}#S1\n# @tests_req NOPE-1\n",
    )
    _write(tmp_path, "tests/test_n.py", f"# @tests_req {SWRS_1}#S1\n")
    _write(
        tmp_path,
        "src/m.py",
        f"# @implements_req {SWRS_1}#S1\n\n# @implements_req {SWRS_1}\n",
    )
    return root


# --- marker_counts --------------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S4
def test_trace_counts_every_marker_of_every_requirement(tmp_path: Path) -> None:
    root = _marked_project(tmp_path)

    result = CliRunner().invoke(okfreq, ["trace", str(root), "--json"])

    assert result.exit_code == 0
    counts = json.loads(result.stdout)["marker_counts"]
    assert list(counts) == [STRS_1, STRS_2, SWRS_1, SWRS_2]
    assert counts == {
        STRS_1: _entry(
            tests={"tests/test_m.py": 1},
            accepts={"tests/test_m.py": 1},
            tests_fragments={"S2": 1},
            accepts_fragments={"S1": 1},
        ),
        STRS_2: _entry(),
        SWRS_1: _entry(
            implements={"src/m.py": 2},
            tests={"tests/test_m.py": 2, "tests/test_n.py": 1},
            tests_fragments={"S1": 2},
        ),
        SWRS_2: _entry(),
    }


# @tests_req SwRS-OKFSCHEMA-OKFREQ-003#S4
def test_marker_counts_is_the_only_new_key_and_comes_last(tmp_path: Path) -> None:
    root = _marked_project(tmp_path)

    scan = marker_scan(root)

    assert list(scan) == [*OLD_KEYS, "marker_counts"]
    assert scan["missing_ids"] == ["NOPE-1"]
    # The files are listed in the order the file system gives them, which differs by platform.
    assert sorted(scan["tested"][SWRS_1]) == ["tests/test_m.py", "tests/test_n.py"]


# --- preserved evidence ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S1
def test_renamed_and_merged_evidence_is_the_same() -> None:
    renamed = _entry(implements={"src/a.py": 1})
    first = _entry(tests={"tests/t.py": 1}, tests_fragments={"S1": 1})
    second = _entry(tests={"tests/t.py": 2, "tests/u.py": 1}, tests_fragments={"S1": 1})
    joining = _entry(accepts={"tests/a.py": 1}, accepts_fragments={"S2": 1})
    existing = _entry(implements={"src/e.py": 1})
    unmapped = _entry(implements={"src/u.py": 3})
    before = {
        "OLD-1": renamed,
        "OLD-2": first,
        "OLD-3": second,
        "OLD-4": joining,
        "KEPT-1": existing,
        "DROP-1": _entry(),
        "SAME-1": unmapped,
    }
    after = {
        "NEW-1": renamed,
        "NEW-2": _entry(tests={"tests/t.py": 3, "tests/u.py": 1}, tests_fragments={"S1": 2}),
        "KEPT-1": _entry(
            implements={"src/e.py": 1},
            accepts={"tests/a.py": 1},
            accepts_fragments={"S2": 1},
        ),
        "SAME-1": unmapped,
    }
    mapping = {
        "OLD-1": "NEW-1",
        "OLD-2": "NEW-2",
        "OLD-3": "NEW-2",
        "OLD-4": "KEPT-1",
        "DROP-1": None,
    }

    result = _compare(_trace(before), _trace(after), mapping)

    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout == (
        "OK: 7 requirements before, 4 after, 5 mapped; "
        "files, marker counts and scenario fragments are the same.\n"
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S1
@Parametrization.autodetect_parameters()
@Parametrization.case(name="swap", mapping={"A-1": "A-2", "A-2": "A-1"}, swapped=True)
@Parametrization.case(name="nothing-mapped", mapping={}, swapped=False)
def test_entries_apply_all_at_once(mapping: dict[str, str], swapped: bool) -> None:
    one, two = _entry(implements={"src/a.py": 1}), _entry(implements={"src/b.py": 2})
    after = {"A-1": two, "A-2": one} if swapped else {"A-1": one, "A-2": two}

    result = _compare(_trace({"A-1": one, "A-2": two}), _trace(after), mapping)

    assert result.exit_code == 0
    assert result.stdout.startswith(f"OK: 2 requirements before, 2 after, {len(mapping)} mapped; ")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S1
def test_markers_moved_on_a_real_project_compare_equal(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _write(tmp_path, "tests/test_m.py", f"# @tests_req {SWRS_1}\n")
    before = CliRunner().invoke(okfreq, ["trace", str(root), "--json"])
    _write(tmp_path, "tests/test_m.py", f"# @tests_req {SWRS_2}\n")
    after = CliRunner().invoke(okfreq, ["trace", str(root), "--json"])
    Path("before.json").write_bytes(before.stdout_bytes)
    Path("after.json").write_bytes(after.stdout_bytes)
    # The old requirement is still in the bundle, with no marker left.
    Path("mapping.yml").write_text(f"{SWRS_1}: {SWRS_2}\n", encoding="utf-8")

    result = _invoke("before.json", "after.json", "--mapping", "mapping.yml")

    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout == (
        "OK: 4 requirements before, 4 after, 1 mapped; "
        "files, marker counts and scenario fragments are the same.\n"
    )


# --- differences ----------------------------------------------------------------------------------

ONE = _entry(tests={"tests/a.py": 1})


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="file-lost",
    before={"A-1": _entry(tests={"tests/a.py": 1, "tests/b.py": 1})},
    after={"B-1": _entry(tests={"tests/b.py": 2})},
    mapping={"A-1": "B-1"},
    lines=["B-1 (from A-1): tests: file lost: tests/a.py"],
)
@Parametrization.case(
    name="file-added",
    before={"A-1": _entry(implements={"src/a.py": 2})},
    after={"B-1": _entry(implements={"src/a.py": 1, "src/b.py": 1})},
    mapping={"A-1": "B-1"},
    lines=["B-1 (from A-1): implements: file added: src/b.py"],
)
@Parametrization.case(
    name="repeated-marker-removed",
    before={"A-1": _entry(tests={"tests/a.py": 2, "tests/b.py": 3})},
    after={"B-1": _entry(tests={"tests/a.py": 1, "tests/b.py": 3})},
    mapping={"A-1": "B-1"},
    lines=["B-1 (from A-1): tests: 5 markers before, 4 after"],
)
@Parametrization.case(
    name="one-marker-gained",
    before={"A-1": ONE},
    after={"A-1": _entry(tests={"tests/a.py": 2})},
    mapping={},
    lines=["A-1: tests: 1 marker before, 2 after"],
)
@Parametrization.case(
    name="fragment-removed",
    before={"A-1": _entry(tests={"tests/a.py": 2}, tests_fragments={"S2": 2})},
    after={"A-1": _entry(tests={"tests/a.py": 2}, tests_fragments={"S2": 1})},
    mapping={},
    lines=["A-1: tests #S2: 2 markers before, 1 after"],
)
@Parametrization.case(
    name="fragment-moved",
    before={"A-1": _entry(accepts={"tests/a.py": 1}, accepts_fragments={"S1": 1})},
    after={"A-1": _entry(accepts={"tests/a.py": 1}, accepts_fragments={"S2": 1})},
    mapping={},
    lines=[
        "A-1: accepts #S1: 1 marker before, 0 after",
        "A-1: accepts #S2: 0 markers before, 1 after",
    ],
)
@Parametrization.case(
    name="renamed-not-in-after",
    before={"A-1": ONE},
    after={},
    mapping={"A-1": "B-1"},
    lines=["B-1 (from A-1): not in the after file"],
)
@Parametrization.case(
    name="merged-not-in-after",
    before={"A-2": ONE, "A-10": ONE},
    after={},
    mapping={"A-2": "A-10"},
    lines=["A-10 (from A-2, A-10): not in the after file"],
)
@Parametrization.case(
    name="disappeared",
    before={"A-1": ONE},
    after={},
    mapping={},
    lines=["A-1: disappeared, and the mapping does not name it"],
)
@Parametrization.case(
    name="appeared",
    before={},
    after={"B-1": ONE},
    mapping={},
    lines=["B-1: appeared, and the mapping does not name it"],
)
# A requirement with no marker is compared all the same.
@Parametrization.case(
    name="unused-disappeared-and-appeared",
    before={"A-1": _entry()},
    after={"B-1": _entry()},
    mapping={},
    lines=[
        "A-1: disappeared, and the mapping does not name it",
        "B-1: appeared, and the mapping does not name it",
    ],
)
@Parametrization.case(
    name="null-had-markers",
    before={"A-1": _entry(implements={"src/a.py": 1}, tests={"tests/a.py": 2})},
    after={},
    mapping={"A-1": None},
    lines=["A-1: mapped to null but had 3 markers (implements 1, tests 2)"],
)
@Parametrization.case(
    name="null-still-has-markers",
    before={"A-1": ONE},
    after={"A-1": ONE},
    mapping={"A-1": None},
    lines=[
        "A-1: mapped to null but had 1 marker (tests 1)",
        "A-1: mapped to null but still has 1 marker",
    ],
)
@Parametrization.case(
    name="renamed-still-has-markers",
    before={"A-1": ONE},
    after={"A-1": ONE, "B-1": ONE},
    mapping={"A-1": "B-1"},
    lines=["A-1: mapped to B-1 but still has 1 marker"],
)
@Parametrization.case(
    name="natural-order-of-ids",
    before={"A-10": ONE, "A-2": ONE},
    after={},
    mapping={},
    lines=[
        "A-2: disappeared, and the mapping does not name it",
        "A-10: disappeared, and the mapping does not name it",
    ],
)
def test_each_difference_has_its_line(
    before: dict[str, Any],
    after: dict[str, Any],
    mapping: dict[str, str | None],
    lines: list[str],
) -> None:
    result = _compare(_trace(before), _trace(after), mapping)

    assert (result.exit_code, result.stderr) == (1, "")
    *found, summary = result.stdout.splitlines()
    assert found == lines
    differing = len({line.split(":")[0].split(" (")[0] for line in lines})
    plural = "" if len(lines) == 1 else "s"
    requirements = "requirement" if differing == 1 else "requirements"
    assert summary == f"{len(lines)} difference{plural} in {differing} {requirements}."


def _run_redirected(*args: str) -> subprocess.CompletedProcess[bytes]:
    """Run the real command with the streams of an output redirected on Windows.

    ``CliRunner`` gives strict streams, which Click treats otherwise than the
    ``surrogateescape`` standard output of a real redirection.
    """
    code = "from okf_schema.okfreq.cli import okfreq; okfreq()"
    return subprocess.run(
        [sys.executable, "-c", code, "trace-compare", *args],
        env={**os.environ, "PYTHONIOENCODING": "cp1252:surrogateescape"},
        capture_output=True,
        check=False,
    )


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S2
def test_a_character_the_output_cannot_write_is_escaped() -> None:
    before = _trace({"A-1": _entry(tests={"tests/\u2192.py": 1})})
    _save(Path("before.json"), before)
    _save(Path("after.json"), _trace({"A-1": _entry()}))
    _save(Path("mapping.json"), {})

    result = _run_redirected("before.json", "after.json", "--mapping", "mapping.json")

    assert (result.returncode, result.stderr) == (1, b"")
    assert result.stdout.splitlines() == [
        b"A-1: tests: file lost: tests/\\u2192.py",
        b"A-1: tests: 1 marker before, 0 after",
        b"2 differences in 1 requirement.",
    ]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
def test_a_character_the_error_output_cannot_write_is_escaped() -> None:
    _save(Path("before.json"), _trace({"A-1": ONE}))
    _save(Path("after.json"), _trace({"A-1": ONE}))
    Path("mapping.yml").write_text("Z-\u2192: A-1\n", encoding="utf-8")

    result = _run_redirected("before.json", "after.json", "--mapping", "mapping.yml")

    assert (result.returncode, result.stdout) == (2, b"")
    assert result.stderr.splitlines() == [
        b"Error: mapping.yml: Z-\\u2192 is not in the before file."
    ]


# More digits than ``int`` converts (4300 by default).
LONG = "1" * 5000


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="fragment",
    before={"A-1": _entry(tests={"tests/a.py": 1}, tests_fragments={f"S{LONG}": 1})},
    after={"A-1": _entry(tests={"tests/a.py": 1}, tests_fragments={"S2": 1})},
    lines=[
        "A-1: tests #S2: 0 markers before, 1 after",
        f"A-1: tests #S{LONG}: 1 marker before, 0 after",
    ],
)
@Parametrization.case(
    name="id",
    before={f"A-{LONG}": ONE},
    after={},
    lines=[f"A-{LONG}: disappeared, and the mapping does not name it"],
)
def test_a_very_long_number_does_not_stop_the_comparison(
    before: dict[str, Any],
    after: dict[str, Any],
    lines: list[str],
) -> None:
    result = _compare(_trace(before), _trace(after), {})

    assert (result.exit_code, result.stderr) == (1, "")
    assert result.stdout.splitlines()[:-1] == lines


# --- unusable input -------------------------------------------------------------------------------

GOOD = json.dumps(_trace({"A-1": ONE}))
OLDER = json.dumps({"implemented": {}, "tested": {}, "warnings": []})
OLDER_MESSAGE = (
    "{name} has no marker counts: it was made by an older okfreq. Run "
    '"okfreq trace --json" again with this version, on the same state of the project.'
)


def _refused(message: str, *args: str) -> None:
    result = _invoke(*args)
    assert (result.exit_code, result.stdout) == (2, "")
    assert result.stderr == f"Error: {message}\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="before", name_of_old="before.json")
@Parametrization.case(name="after", name_of_old="after.json")
def test_a_trace_of_an_older_version_is_refused(name_of_old: str) -> None:
    for name in ("before.json", "after.json"):
        Path(name).write_text(OLDER if name == name_of_old else GOOD, encoding="utf-8")
    Path("mapping.json").write_text("{}", encoding="utf-8")

    _refused(
        OLDER_MESSAGE.format(name=name_of_old),
        "before.json",
        "after.json",
        "--mapping",
        "mapping.json",
    )


def _bad_entry(files: object, fragments: object) -> str:
    entry = _entry()
    entry["tests"] = {"files": files, "fragments": fragments}
    return json.dumps(_trace({"A-1": entry}))


NOT_A_TRACE = 'before.json is not the output of "okfreq trace --json".'
UNREADABLE = "before.json has unreadable marker counts for A-1."


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="list", text="[]", message=NOT_A_TRACE)
@Parametrization.case(name="other-object", text='{"tested": {}}', message=NOT_A_TRACE)
@Parametrization.case(name="counts-a-list", text='{"marker_counts": []}', message=NOT_A_TRACE)
@Parametrization.case(
    name="entry-a-list", text='{"marker_counts": {"A-1": []}}', message=UNREADABLE
)
@Parametrization.case(
    name="verb-missing", text='{"marker_counts": {"A-1": {}}}', message=UNREADABLE
)
@Parametrization.case(name="files-a-list", text=_bad_entry([], {}), message=UNREADABLE)
@Parametrization.case(name="count-a-bool", text=_bad_entry({"a": True}, {}), message=UNREADABLE)
@Parametrization.case(name="count-zero", text=_bad_entry({"a": 0}, {}), message=UNREADABLE)
@Parametrization.case(name="count-a-text", text=_bad_entry({"a": "1"}, {}), message=UNREADABLE)
@Parametrization.case(name="fragment", text=_bad_entry({"a": 1}, {"x": 1}), message=UNREADABLE)
def test_a_file_that_is_not_a_readable_trace_is_refused(text: str, message: str) -> None:
    Path("before.json").write_text(text, encoding="utf-8")
    Path("after.json").write_text(GOOD, encoding="utf-8")
    Path("mapping.json").write_text("{}", encoding="utf-8")

    _refused(message, "before.json", "after.json", "--mapping", "mapping.json")


def _refused_mapping(name: str, data: bytes) -> Result:
    Path("before.json").write_text(GOOD, encoding="utf-8")
    Path("after.json").write_text(GOOD, encoding="utf-8")
    Path(name).write_bytes(data)
    result = _invoke("before.json", "after.json", "--mapping", name)
    assert (result.exit_code, result.stdout) == (2, ""), result.output
    assert result.stderr.endswith("\n") and result.stderr.count("\n") == 1
    return result


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="list", file="m.yml", text="- A-1\n", error="m.yml is not a mapping of old ID to new ID."
)
@Parametrization.case(
    name="json-list",
    file="m.json",
    text='[["A-1", "B-1"]]',
    error="m.json is not a mapping of old ID to new ID.",
)
@Parametrization.case(
    name="scalar", file="m.yml", text="A-1\n", error="m.yml is not a mapping of old ID to new ID."
)
@Parametrization.case(
    name="empty-file", file="m.yml", text="", error="m.yml is not a mapping of old ID to new ID."
)
@Parametrization.case(
    name="set",
    file="m.yml",
    text="!!set {A-1}\n",
    error="m.yml is not a mapping of old ID to new ID.",
)
@Parametrization.case(
    name="list-key",
    file="m.yml",
    text="? [A-1]\n: B-1\n",
    error="m.yml is not a mapping of old ID to new ID.",
)
@Parametrization.case(
    name="empty-key",
    file="m.json",
    text='{"": "B-1"}',
    error="m.json is not a mapping of old ID to new ID.",
)
@Parametrization.case(
    name="number-key",
    file="m.yml",
    text="12: B-1\n",
    error="m.yml: the ID 12 must be a text; put it in quotes.",
)
@Parametrization.case(
    name="list-value",
    file="m.yml",
    text="A-1: [B-1, B-2]\n",
    error="m.yml: A-1 must map to one ID or to null.",
)
@Parametrization.case(
    name="number-value",
    file="m.json",
    text='{"A-1": 2}',
    error="m.json: A-1 must map to one ID or to null.",
)
@Parametrization.case(
    name="object-value",
    file="m.json",
    text='{"A-1": {"B-1": null}}',
    error="m.json: A-1 must map to one ID or to null.",
)
@Parametrization.case(
    name="empty-value",
    file="m.yml",
    text='A-1: ""\n',
    error="m.yml: A-1 must map to one ID or to null.",
)
@Parametrization.case(
    name="yaml-twice", file="m.yml", text="A-1: B\nA-1: C\n", error="m.yml: A-1 is there twice."
)
@Parametrization.case(
    name="json-twice",
    file="m.json",
    text='{"A-1": "B", "A-1": "C"}',
    error="m.json: A-1 is there twice.",
)
@Parametrization.case(
    name="unknown-old-id",
    file="m.yml",
    text="A-1: A-1\nZ-9: A-1\n",
    error="m.yml: Z-9 is not in the before file.",
)
def test_a_mapping_that_cannot_be_applied_is_refused(file: str, text: str, error: str) -> None:
    result = _refused_mapping(file, text.encode("utf-8"))

    assert result.stderr == f"Error: {error}\n"


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="json", file="m.json", data=b"{", language="JSON")
@Parametrization.case(name="json-deep", file="m.json", data=b"[" * 100_000, language="JSON")
@Parametrization.case(name="bytes", file="m.json", data=b"\x80\x81", language="JSON")
@Parametrization.case(name="yaml", file="m.yml", data=b"a: [", language="YAML")
@Parametrization.case(name="yaml-two", file="m.yml", data=b"a: b\n---\nc: d\n", language="YAML")
@Parametrization.case(name="yaml-deep", file="m.yml", data=b"[" * 5_000, language="YAML")
@Parametrization.case(name="yaml-escape", file="m.yml", data=b'a: "\\UFFFFFFFF"\n', language="YAML")
def test_a_mapping_that_cannot_be_parsed_is_refused(file: str, data: bytes, language: str) -> None:
    result = _refused_mapping(file, data)

    assert result.stderr.startswith(f"Error: {file} cannot be read as {language}: ")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
def test_a_trace_that_is_not_json_is_refused() -> None:
    Path("before.json").write_text("implemented: 3; tested: 2\n", encoding="utf-8")
    Path("after.json").write_text(GOOD, encoding="utf-8")
    Path("mapping.json").write_text("{}", encoding="utf-8")

    result = _invoke("before.json", "after.json", "--mapping", "mapping.json")

    assert (result.exit_code, result.stdout) == (2, "")
    assert result.stderr.startswith("Error: before.json cannot be read as JSON: ")
    assert result.stderr.count("\n") == 1


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="no-mapping", args=["before.json", "after.json"])
@Parametrization.case(
    name="no-file", args=["before.json", "absent.json", "--mapping", "mapping.json"]
)
def test_a_missing_option_or_file_is_a_usage_error(args: list[str]) -> None:
    Path("before.json").write_text(GOOD, encoding="utf-8")
    Path("after.json").write_text(GOOD, encoding="utf-8")
    Path("mapping.json").write_text("{}", encoding="utf-8")

    result = _invoke(*args)

    assert (result.exit_code, result.stdout) == (2, "")
    assert "Error: " in result.stderr


# --- formats and encodings ------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S4
def test_a_mapping_in_json_and_in_yaml_give_the_same_result() -> None:
    _save(Path("before.json"), _trace({"A-1": ONE, "A-2": ONE}))
    _save(Path("after.json"), _trace({"B-1": ONE}))
    Path("m.json").write_text('{"A-1": "B-1", "A-2": null}', encoding="utf-8")
    Path("m.yml").write_text("# renumbered\nA-1: B-1\nA-2:  # purged\n", encoding="utf-8")

    results = [
        _invoke("before.json", "after.json", "--mapping", name) for name in ("m.json", "m.yml")
    ]

    assert [result.exit_code for result in results] == [1, 1]
    assert results[0].stdout == results[1].stdout


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S4
@Parametrization.autodetect_parameters()
@Parametrization.case(name="git-bash-windows", bom=b"", encoding="utf-8", newline="\r\n")
@Parametrization.case(name="linux-macos-powershell-7", bom=b"", encoding="utf-8", newline="\n")
@Parametrization.case(name="utf-8-mark", bom=codecs.BOM_UTF8, encoding="utf-8", newline="\r\n")
@Parametrization.case(
    name="powershell-5", bom=codecs.BOM_UTF16_LE, encoding="utf-16-le", newline="\r\n"
)
@Parametrization.case(
    name="utf-16-big-endian", bom=codecs.BOM_UTF16_BE, encoding="utf-16-be", newline="\r\n"
)
def test_files_saved_by_each_host_are_read(bom: bytes, encoding: str, newline: str) -> None:
    def save(name: str, text: str) -> None:
        Path(name).write_bytes(bom + text.replace("\n", newline).encode(encoding))

    counts = {"A-é": _entry(tests={"tests/é.py": 1})}
    text = json.dumps(_trace(counts), indent=2, ensure_ascii=False) + "\n"
    save("before.json", text)
    save("after.json", text.replace('"A-é"', '"B-é"'))
    save("m.json", '{\n  "A-é": "B-é"\n}\n')
    save("m.yml", "A-é: B-é\n")

    for mapping in ("m.json", "m.yml"):
        result = _invoke("before.json", "after.json", "--mapping", mapping)

        assert (result.exit_code, result.stderr) == (0, ""), result.output


# @tests_req SwRS-OKFSCHEMA-OKFREQ-021#S1
def test_no_file_is_written(tmp_path: Path) -> None:
    _save(Path("before.json"), _trace({"A-1": ONE}))
    _save(Path("after.json"), _trace({"B-1": ONE}))
    Path("good.yml").write_text("A-1: B-1\n", encoding="utf-8")
    Path("differs.yml").write_text("{}\n", encoding="utf-8")
    Path("bad.yml").write_text("- A-1\n", encoding="utf-8")

    def state() -> dict[str, tuple[bytes, int]]:
        return {
            path.name: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.iterdir()
        }

    untouched = state()
    codes = [
        _invoke("before.json", "after.json", "--mapping", name).exit_code
        for name in ("good.yml", "differs.yml", "bad.yml")
    ]

    assert codes == [0, 1, 2]
    assert state() == untouched
