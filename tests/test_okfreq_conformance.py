"""Tests for the standard a scope follows and the known deviations of its requirements."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from click.testing import CliRunner
from jsonschema import Draft202012Validator
from parametrization import Parametrization

from okf_schema._internal.yaml import make_yaml
from okf_schema.okfreq import html_report
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import (
    init_requirements,
    project_requirements,
    report,
    report_schema,
    update_coverage,
    validate_requirements,
    write_markdown_report,
)
from okf_schema.okfreq.html_manifest import manifest_schema
from tests.scope_support import SWRS_3, scoped_bundle, write_scopes
from tests.test_okfreq_acceptance_paths import (
    STRS_1,
    STRS_2,
    SWRS_1,
    SWRS_2,
    _approve,
    _doc,
    _frontmatter,
    _set_fields,
    make_project,
)
from tests.test_okfreq_html_report import chunks_of, manifest_of, site_of

GFM = """scopes:
  default:
    source_dirs: [src]
    test_dirs: [tests]
    follows:
      name: GFM
      version: '0.29'
      url: https://github.github.com/gfm/
"""
PLAIN = """scopes:
  default: {source_dirs: [src], test_dirs: [tests]}
"""
TWO_STANDARDS = """scopes:
  beta:
    title: Beta
    source_dirs: [src]
    test_dirs: [tests]
    follows: {name: RFC 4180}
  alpha:
    title: Alpha
    apart: true
    source_dirs: [src]
    test_dirs: [tests]
    follows: {name: GFM, version: '0.29'}
  gamma:
    title: Gamma
    source_dirs: [src]
    test_dirs: [tests]
    follows: {name: YAML, version: '1.2'}
"""
NESTED = "A list item indented by one space stays in the parent paragraph."


def _bundle(tmp_path: Path, scopes_yaml: str = GFM, deviation: str | None = NESTED) -> Path:
    """Return the four-requirement bundle, with one deviation on ``SWRS_1``."""
    root = make_project(tmp_path)
    write_scopes(root, scopes_yaml)
    if deviation is not None:
        _set_fields(_doc(root, SWRS_1), title="Nested lists", known_deviation=deviation)
    return root


def _markdown(root: Path, tmp_path: Path) -> str:
    destination = tmp_path / "summary.md"
    write_markdown_report(root, destination)
    return destination.read_text(encoding="utf-8")


def _single(root: Path) -> str:
    reports = html_report.build_html_reports(root, single=True, site=False)
    assert reports.single is not None
    return reports.single.decode("utf-8")


def _page(files: dict[str, bytes], folder: str) -> str:
    return files[f"{folder}/index.html"].decode("utf-8")


def _text(html: str) -> str:
    """Return the text of an HTML fragment, without its tags."""
    return re.sub(r"<[^>]+>", "", html)


def _w008(findings: list[str]) -> list[str]:
    return [item for item in findings if item.startswith("W008 ")]


def _errors(findings: list[str]) -> list[str]:
    return [item for item in findings if not re.match(r"[WI]\d+ ", item)]


def _check_contracts(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate the JSON report and the manifest against their published schemas."""
    data = report(root)
    Draft202012Validator(report_schema()).validate(data)
    manifest = manifest_of(chunks_of(root))
    Draft202012Validator(manifest_schema()).validate(manifest)
    assert (data["format_version"], manifest["format_version"]) == (3, 1)
    return data, manifest


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_every_report_shows_the_standard_and_its_deviation(tmp_path: Path) -> None:
    root = _bundle(tmp_path)
    sentence = "Follows GFM 0.29: 1 known deviation"
    link = '<a href="https://github.github.com/gfm/" rel="noopener noreferrer">GFM</a> 0.29'

    markdown = _markdown(root, tmp_path)
    assert (
        "## Standards followed\n\n### default\n\n"
        "Follows [GFM](https://github.github.com/gfm/) 0.29: 1 known deviation\n\n"
        f"- {SWRS_1} Nested lists: {NESTED}\n"
    ) in markdown
    assert markdown.index("## By scope") < markdown.index("## Standards followed")

    data, manifest = _check_contracts(root)
    assert data["conformance"] == [
        {
            "scope": "default",
            "name": "GFM",
            "version": "0.29",
            "url": "https://github.github.com/gfm/",
            "known_deviations": [{"id": SWRS_1, "title": "Nested lists", "text": NESTED}],
        }
    ]
    [scope] = manifest["scopes"]
    assert scope["follows"] == {
        "name": "GFM",
        "version": "0.29",
        "url": "https://github.github.com/gfm/",
    }
    assert scope["known_deviations"] == [
        {"id": SWRS_1, "title": "Nested lists", "text": NESTED, "text_html": NESTED}
    ]

    for files in (site_of(root), chunks_of(root)):
        area = _page(files, "default")
        assert f"<h2>Follows {link}: 1 known deviation</h2>" in area
        assert area.index("linked to code and tests</p>") < area.index("<h2>Follows")
        assert area.index("<h2>Follows") < area.index("<h2>Use cases</h2>")
        assert f'href="{SWRS_1}/index.html">{SWRS_1}</a>' in area
        assert NESTED in area
        assert "okfreq does not check conformance." in area
        page = _page(files, f"default/{SWRS_1}")
        assert f"<strong>Known deviation from {link}</strong></p><p>{NESTED}</p>" in page
        assert "Known deviation" not in _page(files, f"default/{SWRS_2}")

    single = _single(root)
    section = single.split("<h2>Standards followed</h2>")[1].split("<h2>")[0]
    assert sentence in _text(section)
    assert f'<a href="#{SWRS_1}"><code>{SWRS_1}</code></a> <b>Nested lists</b>: {NESTED}' in section
    assert 'href="https://github.github.com/gfm/"' in section
    assert single.index(">Every active requirement<") < single.index(">Standards followed<")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_scopes_follow_their_own_standard_in_scope_order(tmp_path: Path) -> None:
    root = scoped_bundle(tmp_path, TWO_STANDARDS)
    _set_fields(_doc(root, STRS_1), known_deviation="Only the need deviates.")
    _set_fields(_doc(root, SWRS_3), known_deviation="Second.")
    _set_fields(_doc(root, STRS_2), known_deviation="First.")

    data, manifest = _check_contracts(root)
    found = [
        (entry["scope"], entry["name"], [item["id"] for item in entry["known_deviations"]])
        for entry in data["conformance"]
    ]
    assert found == [
        ("beta", "RFC 4180", [STRS_2, SWRS_3]),
        ("alpha", "GFM", [STRS_1]),
        ("gamma", "YAML", []),
    ]
    assert [scope["id"] for scope in manifest["scopes"] if "follows" in scope] == [
        "beta",
        "alpha",
        "gamma",
    ]
    markdown = _markdown(root, tmp_path)
    for sentence in (
        "Follows RFC 4180: 2 known deviations",
        "Follows GFM 0.29: 1 known deviation",
        "Follows YAML 1.2: no known deviation",
    ):
        assert sentence in markdown
        assert sentence in _text(_single(root))
    assert markdown.index("### Beta") < markdown.index("### Alpha") < markdown.index("### Gamma")
    files = site_of(root)
    gamma = _page(files, "gamma")
    assert "<h2>Follows YAML 1.2: no known deviation</h2>" in gamma
    assert "okfreq does not check conformance." in gamma
    assert "Only the need deviates." in _page(files, f"alpha/{STRS_1}")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_deviations_are_in_the_natural_order_of_their_ids(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    write_scopes(root, GFM)
    # As texts, and as created, "-10" comes before "-2".
    for old, new in ((SWRS_1, "SwRS-default-10"), (SWRS_2, "SwRS-default-2")):
        document = _doc(root, old)
        _set_fields(document, id=new, known_deviation=NESTED)
        document.rename(document.with_name(f"{new}.md"))
    expected = ["SwRS-default-2", "SwRS-default-10"]

    data, manifest = _check_contracts(root)
    assert [item["id"] for item in data["conformance"][0]["known_deviations"]] == expected
    assert [item["id"] for item in manifest["scopes"][0]["known_deviations"]] == expected
    assert re.findall(r"(?m)^- (SwRS-default-\d+) ", _markdown(root, tmp_path)) == expected


@Parametrization.autodetect_parameters()
@Parametrization.case(name="name", follows="{name: GFM}", sentence="Follows GFM: ")
@Parametrization.case(
    name="version", follows="{name: GFM, version: '0.29'}", sentence="Follows GFM 0.29: "
)
@Parametrization.case(
    name="all",
    follows="{name: GFM, version: '0.29', url: 'https://example.org/a_(b)'}",
    sentence="Follows [GFM](<https://example.org/a_(b)>) 0.29: ",
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_version_and_url_are_optional(tmp_path: Path, follows: str, sentence: str) -> None:
    root = _bundle(tmp_path, f"{PLAIN.rstrip()[:-1]}, follows: {follows}}}\n")
    assert not _errors(validate_requirements(root))
    assert f"{sentence}1 known deviation" in _markdown(root, tmp_path)
    data, manifest = _check_contracts(root)
    given = set(make_yaml().load(follows))
    assert set(data["conformance"][0]) == {"scope", "known_deviations"} | given
    assert set(manifest["scopes"][0]["follows"]) == given


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S2
def test_nothing_is_added_without_a_standard_or_a_deviation(tmp_path: Path) -> None:
    root = _bundle(tmp_path, PLAIN, None)
    data, manifest = _check_contracts(root)
    assert "conformance" not in data
    assert not {"follows", "known_deviations"} & set(manifest["scopes"][0])
    outputs = [_markdown(root, tmp_path), _single(root)]
    outputs += [data.decode("utf-8") for name, data in site_of(root).items() if ".html" in name]
    for output in outputs:
        assert "Standards followed" not in output
        assert "Known deviation" not in output
        assert "<h2>Follows" not in output
    assert not _w008(validate_requirements(root))


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S3
def test_a_deviation_without_a_standard_is_a_warning(tmp_path: Path) -> None:
    root = _bundle(tmp_path, PLAIN)
    expected = (
        f"W008 {_doc(root, SWRS_1)}: {SWRS_1} has a known_deviation, but its scope default "
        "follows no standard. Name the standard in scopes.default.follows of config.yml, or "
        "remove the field."
    )
    runner = CliRunner()
    assert _w008(validate_requirements(root)) == [expected]
    result = runner.invoke(okfreq, ["validate", str(root), "--json"])
    assert result.exit_code == 0, result.output
    assert expected in json.loads(result.output)["warnings"]
    for command in (["validate"], ["lint"], ["lint", "--check"]):
        result = runner.invoke(okfreq, [*command, str(root)])
        assert result.exit_code == 0, result.output
        assert expected in result.output
    assert "conformance" not in report(root)
    assert NESTED not in _markdown(root, tmp_path) + _single(root)
    assert NESTED not in _page(site_of(root), f"default/{SWRS_1}")


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S3
def test_the_warning_names_a_scope_that_differs_by_letter_case(tmp_path: Path) -> None:
    root = _bundle(tmp_path, GFM.replace("  default:", "  Default:") + PLAIN.split("\n", 1)[1])
    [warning] = _w008(validate_requirements(root))
    assert warning.endswith(
        "or remove the field. config.yml gives follows to Default: correct the letter case."
    )


@Parametrization.autodetect_parameters()
@Parametrization.case(name="deprecated", lifecycle="deprecated", listed=False)
@Parametrization.case(name="superseded", lifecycle="superseded", listed=False)
@Parametrization.case(name="archived", lifecycle="archived", listed=False)
@Parametrization.case(name="draft", lifecycle="draft", listed=True)
@Parametrization.case(name="approved", lifecycle="approved", listed=True)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S5
def test_retired_requirements_are_left_out(tmp_path: Path, lifecycle: str, listed: bool) -> None:
    root = _bundle(tmp_path)
    document = _doc(root, SWRS_1)
    text = document.read_text(encoding="utf-8")
    # Written as is: "archived" is a lifecycle a project adds, which the helpers do not know.
    text, count = re.subn(r"(?m)^req_lifecycle: .*$", f"req_lifecycle: {lifecycle}", text)
    assert count == 1
    document.write_text(text, encoding="utf-8")
    [entry] = report(root)["conformance"]
    assert [item["id"] for item in entry["known_deviations"]] == ([SWRS_1] if listed else [])
    count = "1 known deviation" if listed else "no known deviation"
    assert count in _markdown(root, tmp_path)
    assert (NESTED in _single(root)) is listed
    write_scopes(root, PLAIN)
    assert bool(_w008(validate_requirements(root))) is listed


def _config_errors(at: str) -> dict[str, str]:
    prefix = f"config.yml: scopes.default.{at}"
    return {
        "mapping": f"{prefix} must be a mapping with a name, and optionally a version and a url",
        "name": f"{prefix}.name must be a non-empty text",
        "version": f"{prefix}.version must be a non-empty text; "
        "put it between quotes, as in '0.29'",
        "url": f"{prefix}.url must be an http:// or https:// address",
    }


@Parametrization.autodetect_parameters()
@Parametrization.case(name="text", follows="GFM", wrong="mapping", shown=None)
@Parametrization.case(name="list", follows="[GFM]", wrong="mapping", shown=None)
@Parametrization.case(name="no_name", follows="{version: '0.29'}", wrong="name", shown=None)
@Parametrization.case(name="empty_name", follows="{name: '  '}", wrong="name", shown=None)
@Parametrization.case(name="number_name", follows="{name: 7}", wrong="name", shown=None)
@Parametrization.case(
    name="number", follows="{name: GFM, version: 0.29}", wrong="version", shown={"name"}
)
@Parametrization.case(
    name="date", follows="{name: GFM, version: 2005-10-01}", wrong="version", shown={"name"}
)
@Parametrization.case(
    name="empty_version", follows="{name: GFM, version: ''}", wrong="version", shown={"name"}
)
@Parametrization.case(
    name="ftp", follows="{name: GFM, url: 'ftp://example.org'}", wrong="url", shown={"name"}
)
@Parametrization.case(
    name="script", follows="{name: GFM, url: 'javascript:alert(1)'}", wrong="url", shown={"name"}
)
@Parametrization.case(
    name="space", follows="{name: GFM, url: 'https://a b'}", wrong="url", shown={"name"}
)
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S4
def test_a_wrong_follows_is_an_error_and_is_not_shown(
    tmp_path: Path, follows: str, wrong: str, shown: set[str] | None
) -> None:
    scopes = f"{PLAIN.rstrip()[:-1]}, follows: {follows}}}\n"
    expected = _config_errors("follows")[wrong]

    empty = init_requirements(tmp_path / "empty")
    assert isinstance(empty, Path)
    write_scopes(empty, scopes)
    assert _errors(validate_requirements(empty)) == [expected]

    root = _bundle(tmp_path / "full", scopes)
    findings = validate_requirements(root)
    assert _errors(findings) == [expected]
    assert not _w008(findings)

    runner = CliRunner()
    for command in (["validate"], ["lint"]):
        result = runner.invoke(okfreq, [*command, str(root)])
        assert result.exit_code == 1, result.output
        assert expected in result.output + result.stderr
    result = runner.invoke(okfreq, ["scope", str(root)])
    assert result.exit_code == 0, result.output
    outputs = [tmp_path / name for name in ("report.json", "summary.md", "one.html")]
    options = ("--output-json", "--output-summary-md", "--html-single")
    arguments = [part for pair in zip(options, map(str, outputs), strict=True) for part in pair]
    result = runner.invoke(okfreq, ["generate-report", str(root), *arguments])
    assert result.exception is None or isinstance(result.exception, SystemExit), result.output
    data, _ = _check_contracts(root)
    if shown is None:
        assert "conformance" not in data
    else:
        assert set(data["conformance"][0]) == {"scope", "known_deviations"} | shown


@Parametrization.autodetect_parameters()
@Parametrization.case(name="null", value="null")
@Parametrization.case(name="empty", value="''")
@Parametrization.case(name="blank", value="'   '")
@Parametrization.case(name="number", value="3")
@Parametrization.case(name="date", value="2005-10-01")
@Parametrization.case(name="list", value="[a]")
# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S4
def test_a_wrong_known_deviation_is_an_error_and_is_not_listed(tmp_path: Path, value: str) -> None:
    root = _bundle(tmp_path, deviation=None)
    document = _doc(root, SWRS_1)
    text = document.read_text(encoding="utf-8")
    document.write_text(
        text.replace("---\n", f"---\nknown_deviation: {value}\n", 1), encoding="utf-8"
    )
    findings = validate_requirements(root)
    assert f"{document}: known_deviation must be a non-empty text" in findings
    assert report(root)["conformance"][0]["known_deviations"] == []
    assert "no known deviation" in _markdown(root, tmp_path)
    _single(root)
    site_of(root)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S6
def test_the_text_of_a_project_is_converted_safely(tmp_path: Path) -> None:
    deviation = "<script>alert(1)</script> [x](javascript:alert(2)) `a|b`\nand *this*."
    scopes = GFM.replace("name: GFM", "name: '<b>G*'")
    root = _bundle(tmp_path, scopes, deviation)

    data, manifest = _check_contracts(root)
    one_line = deviation.replace("\n", " ")
    assert data["conformance"][0]["known_deviations"][0]["text"] == one_line
    converted = manifest["scopes"][0]["known_deviations"][0]["text_html"]
    assert "<code>a|b</code>" in converted
    assert "<em>this</em>" in converted

    markdown = _markdown(root, tmp_path)
    [bullet] = [line for line in markdown.splitlines() if line.startswith(f"- {SWRS_1} ")]
    assert bullet.endswith(one_line)
    assert "Follows [\\<b\\>G\\*]" in markdown

    files = {**site_of(root), "one.html": _single(root).encode("utf-8")}
    shown = [
        files[name].decode("utf-8")
        for name in ("one.html", "default/index.html", f"default/{SWRS_1}/index.html")
    ]
    for html in [*shown, converted]:
        assert "<script>alert" not in html
        assert 'href="javascript:' not in html
        assert "<b>G*" not in html
        assert "<code>a|b</code>" in html
        assert "<em>this</em>" in html
    assert "&lt;b&gt;G*" in shown[0]


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S1
def test_the_base_schema_declares_the_field_and_older_projects_accept_it(tmp_path: Path) -> None:
    root = _bundle(tmp_path)
    schema = root / "tiers" / "_schema" / "base.schema.yaml"
    loaded = make_yaml().load(schema.read_text(encoding="utf-8"))
    assert loaded["properties"]["known_deviation"]["type"] == "string"
    assert "known_deviation" not in _frontmatter(_doc(root, SWRS_2))
    del loaded["properties"]["known_deviation"]
    with schema.open("w", encoding="utf-8") as stream:
        make_yaml().dump(loaded, stream)
    assert not _errors(validate_requirements(root))
    assert NESTED in _markdown(root, tmp_path)


# @tests_req SwRS-OKFSCHEMA-OKFREQ-023#S7
def test_adding_a_deviation_keeps_an_approval(tmp_path: Path) -> None:
    root = _bundle(tmp_path, deviation=None)
    document = _doc(root, STRS_1)
    _approve(document)
    update_coverage(root)
    project_requirements(root)
    before = _frontmatter(document)
    findings = validate_requirements(root)
    assert before["verified"]

    _set_fields(document, known_deviation=NESTED)
    assert update_coverage(root, check=True) == []
    assert project_requirements(root, check=True) == []
    assert validate_requirements(root) == findings
    after = _frontmatter(document)
    assert after.pop("known_deviation") == NESTED
    assert after == before

    schema = root / "tiers" / "_schema" / "base.schema.yaml"
    lifecycle = make_yaml().load(schema.read_text(encoding="utf-8"))["properties"]["req_lifecycle"]
    assert (
        "An edit that only adds scenarios: to the frontmatter, or only adds known_deviation: "
        "and leaves the body intact, leaves approved_by and approved_at unchanged"
    ) in " ".join(lifecycle["description"].split())
