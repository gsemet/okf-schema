"""Tests for the public Python API."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from parametrization import Parametrization

from okf_schema._internal.models import (
    BacklinkResult,
    BundleStats,
    ConceptDetail,
    ConceptSummary,
    IndexUpdate,
    Report,
    SearchResult,
)
from okf_schema.api import (
    _ZONE_END,
    _ZONE_START,
    _extract_introduction,
    _generic_subdir_description,
    _get_subdir_description,
    _zone_text,
    backlinks_bundle,
    format_bundle,
    graph_bundle,
    index_bundle,
    lint_bundle,
    list_bundle,
    search_bundle,
    show_bundle,
    stats_bundle,
    validate_bundle,
    validate_markdown_files,
)
from okf_schema.formatter import FormattedResult
from tests.symlink_support import symlink_or_skip

FIXTURES = Path(__file__).parent / "fixtures"
BUNDLE_FIXTURES = FIXTURES / "bundle"
VALID_BUNDLE = BUNDLE_FIXTURES / "valid"


# ---------------------------------------------------------------------------
# validate_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-001#S1
def test_validate_bundle_returns_report_for_valid_bundle() -> None:
    """Returns a conformant Report for a valid bundle."""
    report = validate_bundle(VALID_BUNDLE)
    assert isinstance(report, Report)
    assert report.is_conformant is True


# @tests_req SwRS-OKFSCHEMA-CORE-001#S2
def test_validate_bundle_returns_report_for_invalid_bundle() -> None:
    """Returns a non-conformant Report for an invalid bundle."""
    invalid = BUNDLE_FIXTURES / "invalid" / "e1-unparseable-yaml"
    report = validate_bundle(invalid)
    assert isinstance(report, Report)
    assert report.is_conformant is False
    assert any(f.code == "E1" for f in report.errors)


W2_FIX = (
    ": no such file in the bundle. "
    "Fix: point the link at an existing file of the bundle, or remove the link."
)


def test_validate_bundle_with_schema_db() -> None:
    """Loads and applies schema database when provided."""
    schema_db = FIXTURES / "schema"
    report = validate_bundle(VALID_BUNDLE, schema_db=schema_db)
    assert isinstance(report, Report)


def test_validate_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        validate_bundle(VALID_BUNDLE / "does-not-exist")


def test_validate_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        validate_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_validate_bundle_accepts_string_path() -> None:
    """Accepts str as well as Path."""
    report = validate_bundle(str(VALID_BUNDLE))
    assert isinstance(report, Report)


def test_validate_bundle_empty_bundle(tmp_path: Path) -> None:
    """Returns conformant report for empty bundle."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    report = validate_bundle(bundle)
    assert isinstance(report, Report)
    assert report.is_conformant is True


# ---------------------------------------------------------------------------
# validate_markdown_files
# ---------------------------------------------------------------------------


def test_validate_markdown_files_returns_report_for_valid_files(tmp_path: Path) -> None:
    """Returns a Report for valid markdown files."""

    # Create test file with valid frontmatter
    test_file = tmp_path / "test.md"
    test_file.write_text(
        "---\ntype: concept\ntitle: Test\n---\n\n# Test Content\n",
        encoding="utf-8",
    )

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)


def test_validate_markdown_files_single_input_pattern(tmp_path: Path) -> None:
    """Accepts single input pattern as string."""

    test_file = tmp_path / "test.md"
    test_file.write_text(
        "---\ntype: concept\ntitle: Test\n---\n\n# Test\n",
        encoding="utf-8",
    )

    report = validate_markdown_files(str(test_file))
    assert isinstance(report, Report)


def test_validate_markdown_files_multiple_input_patterns(tmp_path: Path) -> None:
    """Accepts multiple input patterns."""

    file1 = tmp_path / "file1.md"
    file1.write_text("---\ntype: concept\ntitle: Test1\n---\n\nContent\n", encoding="utf-8")
    file2 = tmp_path / "file2.md"
    file2.write_text("---\ntype: concept\ntitle: Test2\n---\n\nContent\n", encoding="utf-8")

    report = validate_markdown_files([str(file1), str(file2)])
    assert isinstance(report, Report)


def test_validate_markdown_files_glob_pattern_support(tmp_path: Path) -> None:
    """Supports glob patterns including **."""

    subdir = tmp_path / "subdir"
    subdir.mkdir()
    file1 = tmp_path / "file1.md"
    file1.write_text("---\ntype: concept\ntitle: Test1\n---\n\nContent\n", encoding="utf-8")
    file2 = subdir / "file2.md"
    file2.write_text("---\ntype: concept\ntitle: Test2\n---\n\nContent\n", encoding="utf-8")

    pattern = str(tmp_path / "**" / "*.md")
    report = validate_markdown_files([pattern], schemas_dir=None)
    assert isinstance(report, Report)


def test_validate_markdown_files_error_detection_no_frontmatter(tmp_path: Path) -> None:
    """A file with no frontmatter is not a concept: W19 and no error."""

    test_file = tmp_path / "test.md"
    test_file.write_text("# No Frontmatter\n\nContent without YAML.\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert report.errors == []
    assert [f.code for f in report.warnings] == ["W19"]


def test_validate_markdown_files_error_detection_missing_type(tmp_path: Path) -> None:
    """A file with no type is not a concept: W19 and no error."""

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert report.errors == []
    assert [f.code for f in report.warnings] == ["W19"]


def test_validate_markdown_files_no_files_found_returns_empty_report() -> None:
    """Returns empty report when no files match patterns."""

    report = validate_markdown_files(["nonexistent_dir_xyz/**/*.md"])
    assert isinstance(report, Report)
    assert len(report.errors) == 0
    assert len(report.warnings) == 0


def test_validate_markdown_files_unparseable_yaml_frontmatter(tmp_path: Path) -> None:
    """Detects unparseable YAML frontmatter (E1 error)."""

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ninvalid: [yaml: content\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert any(f.code == "E1" for f in report.errors)


def test_validate_markdown_files_missing_title_and_description_warnings(tmp_path: Path) -> None:
    """Detects missing title and description (W1 warnings)."""

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert sum(1 for f in report.warnings if f.code == "W1") >= 2


def test_validate_markdown_files_missing_timestamp_warning(tmp_path: Path) -> None:
    """Detects missing timestamp (W3 warning)."""

    test_file = tmp_path / "test.md"
    test_file.write_text(
        "---\ntype: concept\ntitle: Test\ndescription: Test\n---\n\n# Test\n",
        encoding="utf-8",
    )

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert any(f.code == "W3" for f in report.warnings)


def test_validate_markdown_files_block_style_lists_warning(tmp_path: Path) -> None:
    """Detects block-style lists (W7 warning)."""

    test_file = tmp_path / "test.md"
    test_file.write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - tag1\n  - tag2\n---\n\n# Test\n",
        encoding="utf-8",
    )

    report = validate_markdown_files([str(test_file)])
    assert isinstance(report, Report)
    assert any(f.code == "W7" for f in report.warnings)


def test_validate_markdown_files_schema_validation_error(tmp_path: Path) -> None:
    """Detects schema validation errors (E4 error)."""
    from okf_schema.api import validate_markdown_files

    # Create schemas directory with a schema requiring specific field
    schemas_dir = tmp_path / "schemas"
    schemas_dir.mkdir()
    schema_file = schemas_dir / "concept.schema.json"
    schema_text = (
        '{"type": "object", '
        '"properties": {'
        '"type": {"type": "string"}, '
        '"title": {"type": "string"}}, '
        '"required": ["type", "title"]}'
    )
    schema_file.write_text(schema_text, encoding="utf-8")

    # File with missing required title
    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)], schemas_dir=str(schemas_dir))
    assert isinstance(report, Report)
    assert any(f.code == "E4" for f in report.errors)


def test_validate_markdown_files_no_schema_warning(tmp_path: Path) -> None:
    """Detects when no schema is found for type (W6 warning)."""
    from okf_schema.api import validate_markdown_files

    # Create schemas directory
    schemas_dir = tmp_path / "schemas"
    schemas_dir.mkdir()
    schema_file = schemas_dir / "concept.schema.json"
    schema_text = (
        '{"type": "object", "properties": {"type": {"type": "string"}}, "required": ["type"]}'
    )
    schema_file.write_text(schema_text, encoding="utf-8")

    # File with unknown type
    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: unknown_type\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)], schemas_dir=str(schemas_dir))
    assert isinstance(report, Report)
    assert any(f.code == "W6" for f in report.warnings)


def test_validate_markdown_files_accepts_path_objects(tmp_path: Path) -> None:
    """Accepts Path objects as well as strings."""

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([test_file])
    assert isinstance(report, Report)


def test_validate_markdown_files_with_schemas_dir(tmp_path: Path) -> None:
    """Accepts schemas_dir parameter for schema validation."""
    from okf_schema.api import validate_markdown_files

    # Create schemas directory
    schemas_dir = tmp_path / "schemas"
    schemas_dir.mkdir()
    schema_file = schemas_dir / "concept.schema.json"
    schema_text = (
        '{"type": "object", '
        '"properties": {'
        '"type": {"type": "string"}, '
        '"title": {"type": "string"}}, '
        '"required": ["type"]}'
    )
    schema_file.write_text(schema_text, encoding="utf-8")

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    report = validate_markdown_files([str(test_file)], schemas_dir=str(schemas_dir))
    assert isinstance(report, Report)


def test_validate_markdown_files_nonexistent_schemas_dir_raises(tmp_path: Path) -> None:
    """Raises FileNotFoundError when schemas_dir does not exist."""
    from okf_schema.api import validate_markdown_files

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    nonexistent_schemas = tmp_path / "nonexistent" / "schemas"
    with pytest.raises(FileNotFoundError):
        validate_markdown_files([str(test_file)], schemas_dir=str(nonexistent_schemas))


def test_validate_markdown_files_schemas_dir_is_file_raises(tmp_path: Path) -> None:
    """Raises NotADirectoryError when schemas_dir is a file."""
    from okf_schema.api import validate_markdown_files

    test_file = tmp_path / "test.md"
    test_file.write_text("---\ntype: concept\ntitle: Test\n---\n\n# Test\n", encoding="utf-8")

    file_as_dir = tmp_path / "file.txt"
    file_as_dir.write_text("not a directory", encoding="utf-8")

    with pytest.raises(NotADirectoryError):
        validate_markdown_files([str(test_file)], schemas_dir=str(file_as_dir))


def test_validate_markdown_files_nested_glob_patterns(tmp_path: Path) -> None:
    """Handles nested directory glob patterns correctly."""
    from okf_schema.api import validate_markdown_files

    # Create nested structure
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "api").mkdir()
    (tmp_path / "docs" / "guides").mkdir()

    file1 = tmp_path / "docs" / "api" / "overview.md"
    file1.write_text("---\ntype: concept\ntitle: API\n---\n# API", encoding="utf-8")

    file2 = tmp_path / "docs" / "guides" / "tutorial.md"
    file2.write_text("---\ntype: concept\ntitle: Tutorial\n---\n# Tutorial", encoding="utf-8")

    # Use nested glob pattern
    report = validate_markdown_files([f"{tmp_path}/docs/**/*.md"])
    assert len(report.errors) == 0
    assert len(report.warnings) <= 4  # Could have W1, W3 warnings


def test_validate_markdown_files_pattern_with_no_matches(tmp_path: Path) -> None:
    """Returns empty report when pattern matches no files."""
    from okf_schema.api import validate_markdown_files

    report = validate_markdown_files([str(tmp_path / "nonexistent" / "*.md")])
    assert len(report.errors) == 0
    assert len(report.warnings) == 0


def test_validate_markdown_files_absolute_path_with_wildcard(tmp_path: Path) -> None:
    """Handles absolute paths with wildcard patterns."""
    from okf_schema.api import validate_markdown_files

    # Create files in tmp_path
    file1 = tmp_path / "test1.md"
    file1.write_text("---\ntype: concept\ntitle: Test\n---\n# Test\n", encoding="utf-8")

    file2 = tmp_path / "test2.md"
    file2.write_text(
        "---\ntype: concept\ntitle: Test\ndescription: Test\n---\n# Test\n",
        encoding="utf-8",
    )

    # Use absolute pattern with wildcard
    pattern = str(tmp_path / "test*.md")
    report = validate_markdown_files([pattern])
    assert len(report.errors) == 0


def test_validate_markdown_files_absolute_directory_path(tmp_path: Path) -> None:
    """Handles absolute directory paths with recursive glob."""
    from okf_schema.api import validate_markdown_files

    # Create nested directory structure
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "api").mkdir()

    file1 = tmp_path / "docs" / "api" / "test.md"
    file1.write_text(
        "---\ntype: concept\ntitle: Test\ndescription: Test\n---\n# Test\n",
        encoding="utf-8",
    )

    # Use absolute directory path
    report = validate_markdown_files([str(tmp_path / "docs")])
    assert len(report.errors) == 0


# ---------------------------------------------------------------------------
# format_bundle
# ---------------------------------------------------------------------------


def test_format_bundle_returns_list_of_formatted_results() -> None:
    """Returns a list of FormattedResult objects."""
    results = format_bundle(VALID_BUNDLE)
    assert isinstance(results, list)
    for result in results:
        assert isinstance(result, FormattedResult)


def test_format_bundle_check_mode_no_changes(tmp_path: Path) -> None:
    """Check mode does not modify files."""
    # Copy valid bundle to temp
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    original_mtime = (bundle / "subdir" / "concept-a.md").stat().st_mtime

    results = format_bundle(bundle, check=True)
    assert isinstance(results, list)
    # File should not be modified
    assert (bundle / "subdir" / "concept-a.md").stat().st_mtime == original_mtime


def test_format_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        format_bundle(VALID_BUNDLE / "does-not-exist")


def test_format_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        format_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_format_bundle_diff_mode(tmp_path: Path) -> None:
    """diff mode returns results with diff field."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    results = format_bundle(bundle, diff=True)
    assert isinstance(results, list)


# ---------------------------------------------------------------------------
# list_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_list_bundle_returns_sorted_concept_summaries() -> None:
    """Returns sorted list of ConceptSummary objects."""
    concepts = list_bundle(VALID_BUNDLE)
    assert isinstance(concepts, list)
    for concept in concepts:
        assert isinstance(concept, ConceptSummary)
        assert concept.path
        assert concept.type
        assert concept.title


def test_list_bundle_sorted_by_path() -> None:
    """Results are sorted by path."""
    concepts = list_bundle(VALID_BUNDLE)
    paths = [c.path for c in concepts]
    assert paths == sorted(paths)


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_list_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        list_bundle(VALID_BUNDLE / "does-not-exist")


def test_list_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        list_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_list_bundle_empty_bundle_returns_empty(tmp_path: Path) -> None:
    """Returns empty list for empty bundle."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concepts = list_bundle(bundle)
    assert concepts == []


def test_list_bundle_non_stale_concept_has_stale_false() -> None:
    """OKF 0.2: fresh concept has stale=False."""
    concepts = list_bundle(VALID_BUNDLE)
    assert all(not c.stale for c in concepts)


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
def test_list_bundle_stale_concept_has_stale_true(tmp_path: Path) -> None:
    """OKF 0.2: concept with past stale_after has stale=True."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "things"
    subdir.mkdir()
    (subdir / "stale.md").write_text(
        "---\ntype: concept\ntitle: Stale\ndescription: Old\n"
        'stale_after: "2000-01-01"\n---\n\n# Stale\n',
        encoding="utf-8",
    )
    concepts = list_bundle(bundle)
    assert any(c.stale for c in concepts)


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
def test_list_bundle_datetime_stale_after_has_stale_true(tmp_path: Path) -> None:
    """OKF 0.2: a past ISO 8601 datetime with UTC offset marks the concept stale."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: concept\ntitle: Old\ndescription: Old\n"
        "stale_after: 2026-01-01T00:00:00Z\n---\n\n# Old\n",
        encoding="utf-8",
    )
    concepts = list_bundle(bundle)
    assert [c.stale for c in concepts] == [True]


# ---------------------------------------------------------------------------
# show_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_show_bundle_returns_concept_detail() -> None:
    """Returns ConceptDetail with frontmatter and body."""
    detail = show_bundle(VALID_BUNDLE, "subdir/concept-a.md")
    assert isinstance(detail, ConceptDetail)
    assert isinstance(detail.frontmatter, dict)
    assert "title" in detail.frontmatter
    assert isinstance(detail.body, str)
    assert "# Concept A" in detail.body


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_show_bundle_invalid_concept_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent concept path."""
    with pytest.raises(FileNotFoundError):
        show_bundle(VALID_BUNDLE, "does-not-exist.md")


def test_show_bundle_nonexistent_bundle_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        show_bundle(VALID_BUNDLE / "missing", "concept.md")


def test_show_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when bundle path is a file."""
    with pytest.raises(NotADirectoryError):
        show_bundle(VALID_BUNDLE / "subdir" / "concept-a.md", "concept.md")


def test_show_bundle_concept_without_frontmatter(tmp_path: Path) -> None:
    """Returns empty frontmatter for concept without frontmatter."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "no-fm.md").write_text("# No Frontmatter\n\nBody.\n", encoding="utf-8")
    detail = show_bundle(bundle, "no-fm.md")
    assert detail.frontmatter == {}
    assert "# No Frontmatter" in detail.body
    assert detail.raw == (bundle / "no-fm.md").read_bytes().decode("utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-005#S5
def test_show_bundle_raw_holds_the_stored_text(tmp_path: Path) -> None:
    """``raw`` keeps flow style, comments and unquoted values, beside the parsed fields."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    concept = bundle / "c.md"
    concept.write_bytes(
        b"---\ntitle: T  # keep\ntags: [a, b]\nstale_after: 2999-01-01T00:00:00Z\n---\n\n# T\n"
    )

    detail = show_bundle(bundle, "c.md")

    assert detail.raw == concept.read_bytes().decode("utf-8")
    assert detail.frontmatter == {
        "title": "T",
        "tags": ["a", "b"],
        "stale_after": "2999-01-01T00:00:00+00:00",
    }
    assert detail.body == "\n# T\n"


# @tests_req SwRS-OKFSCHEMA-CORE-005#S5
def test_show_bundle_raw_keeps_crlf_line_endings(tmp_path: Path) -> None:
    """``raw`` keeps CRLF, while the parsed fields read it as a text file does."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "c.md").write_bytes(b"---\r\ntitle: T\r\n---\r\nBody\r\n")

    detail = show_bundle(bundle, "c.md")

    assert detail.raw == "---\r\ntitle: T\r\n---\r\nBody\r\n"
    assert detail.frontmatter == {"title": "T"}
    assert detail.body == "Body\n"


# @tests_req SwRS-OKFSCHEMA-CORE-005#S5
def test_show_bundle_returns_the_stored_text_of_invalid_yaml(tmp_path: Path) -> None:
    """Invalid YAML does not raise: the frontmatter is empty and ``raw`` is complete."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "c.md").write_bytes(b"---\ntitle: [unclosed\n---\nBody\n")

    detail = show_bundle(bundle, "c.md")

    assert detail.frontmatter == {}
    assert detail.raw == "---\ntitle: [unclosed\n---\nBody\n"


# @tests_req SwRS-OKFSCHEMA-CORE-005#S5
def test_show_bundle_refuses_a_file_that_is_not_utf8(tmp_path: Path) -> None:
    """The API result holds text only, so a file that is not valid UTF-8 raises."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "c.md").write_bytes(b"---\ntitle: caf\xe9\n---\nBody\n")

    with pytest.raises(UnicodeDecodeError):
        show_bundle(bundle, "c.md")


def test_show_bundle_trust_tier_unverified_for_new_concept(tmp_path: Path) -> None:
    """OKF 0.2: unverified concept has trust_tier='unverified'."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "things"
    subdir.mkdir()
    (subdir / "c.md").write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n---\n\n# T\n",
        encoding="utf-8",
    )
    detail = show_bundle(bundle, "things/c.md")
    assert detail.trust_tier == "unverified"
    assert detail.stale is False


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
def test_show_bundle_trust_tier_human_reviewed(tmp_path: Path) -> None:
    """OKF 0.2: human-verified concept has trust_tier='human-reviewed'."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "things"
    subdir.mkdir()
    (subdir / "c.md").write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        "verified:\n  - by: human:alice\n    at: '2026-01-01'\n---\n\n# T\n",
        encoding="utf-8",
    )
    detail = show_bundle(bundle, "things/c.md")
    assert detail.trust_tier == "human-reviewed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
def test_show_bundle_trust_tier_producer_version_actor(tmp_path: Path) -> None:
    """OKF 0.2: a `<producer>/<version>` verification gives trust_tier='machine-confirmed'."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "things"
    subdir.mkdir()
    (subdir / "c.md").write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        "verified:\n  - by: reference_agent/gemini-2.5-pro\n    at: '2026-01-01'\n---\n\n# T\n",
        encoding="utf-8",
    )
    detail = show_bundle(bundle, "things/c.md")
    assert detail.trust_tier == "machine-confirmed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
def test_show_bundle_stale_concept_detected(tmp_path: Path) -> None:
    """OKF 0.2: concept with past stale_after is stale=True."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "things"
    subdir.mkdir()
    (subdir / "c.md").write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\nstale_after: '2000-01-01'\n---\n\n# T\n",
        encoding="utf-8",
    )
    detail = show_bundle(bundle, "things/c.md")
    assert detail.stale is True


# ---------------------------------------------------------------------------
# show_bundle: name resolution and containment
# ---------------------------------------------------------------------------


def _write_concept(path: Path, title: str) -> Path:
    """Write a small concept whose title identifies the file that was read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\ntype: concept\ntitle: {title}\n---\n\n# {title}\n", encoding="utf-8")
    return path


def _make_show_bundle(parent: Path) -> Path:
    """Create ``parent/bundle`` holding the concept ``concept-a.md``."""
    bundle = parent / "bundle"
    _write_concept(bundle / "concept-a.md", "Concept A")
    return bundle


@pytest.fixture
def read_paths(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Record every file read, as text or as bytes, while the test runs."""
    paths: list[Path] = []
    original_read_text = Path.read_text
    original_read_bytes = Path.read_bytes

    def recording_read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        paths.append(self)
        return original_read_text(self, *args, **kwargs)

    def recording_read_bytes(self: Path) -> bytes:
        paths.append(self)
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_text", recording_read_text)
    monkeypatch.setattr(Path, "read_bytes", recording_read_bytes)
    return paths


# @tests_req SwRS-OKFSCHEMA-CORE-005#S3
def test_show_bundle_resolves_a_name_without_extension(tmp_path: Path) -> None:
    """``api/health-check`` shows ``api/health-check.md``."""
    bundle = tmp_path / "bundle"
    _write_concept(bundle / "api" / "health-check.md", "Health check")

    detail = show_bundle(bundle, "api/health-check")

    assert detail.frontmatter["title"] == "Health check"
    assert detail == show_bundle(bundle, "api/health-check.md")


# @tests_req SwRS-OKFSCHEMA-CORE-005#S3
def test_show_bundle_prefers_the_exact_file_over_the_markdown_one(tmp_path: Path) -> None:
    """When both ``notes`` and ``notes.md`` exist, ``notes`` reads the exact file."""
    bundle = tmp_path / "bundle"
    _write_concept(bundle / "notes", "Extensionless")
    _write_concept(bundle / "notes.md", "Markdown")

    assert show_bundle(bundle, "notes").frontmatter["title"] == "Extensionless"


# @tests_req SwRS-OKFSCHEMA-CORE-005#S3
def test_show_bundle_reads_the_markdown_file_beside_a_directory(tmp_path: Path) -> None:
    """With ``api/`` and ``api.md``, ``api`` reads ``api.md``."""
    bundle = tmp_path / "bundle"
    _write_concept(bundle / "api" / "health-check.md", "Health check")
    _write_concept(bundle / "api.md", "API")

    assert show_bundle(bundle, "api").frontmatter["title"] == "API"


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_show_bundle_directory_without_concept_is_not_found(tmp_path: Path) -> None:
    """A directory with no matching ``.md`` file is reported as not found."""
    bundle = tmp_path / "bundle"
    _write_concept(bundle / "api" / "health-check.md", "Health check")

    with pytest.raises(FileNotFoundError, match="Concept not found"):
        show_bundle(bundle, "api")


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="dot", name_of_root=".")
@Parametrization.case(name="slash", name_of_root="/")
def test_show_bundle_root_is_not_found(tmp_path: Path, name_of_root: str) -> None:
    """The bundle root is a directory, so it is reported as not found."""
    bundle = _make_show_bundle(tmp_path)

    with pytest.raises(FileNotFoundError, match="Concept not found"):
        show_bundle(bundle, name_of_root)


# @tests_req SwRS-OKFSCHEMA-CORE-010#S1
def test_show_bundle_root_with_a_file_beside_it_is_outside(
    tmp_path: Path, read_paths: list[Path]
) -> None:
    """``.`` names ``<bundle>.md`` beside the bundle, which is refused without being read."""
    bundle = _make_show_bundle(tmp_path)
    _write_concept(tmp_path / "bundle.md", "Beside")

    with pytest.raises(FileNotFoundError, match="outside the bundle"):
        show_bundle(bundle, ".")

    assert read_paths == []


# @tests_req SwRS-OKFSCHEMA-CORE-010#S1
@Parametrization.autodetect_parameters()
@Parametrization.case(name="with_extension", concept_path="../outside.md")
@Parametrization.case(name="without_extension", concept_path="../outside")
@Parametrization.case(name="nothing_there", concept_path="../missing")
def test_show_bundle_refuses_a_path_leaving_the_bundle(
    tmp_path: Path, read_paths: list[Path], concept_path: str
) -> None:
    """A ``..`` path leaving the bundle is refused, whether or not a file exists there."""
    bundle = _make_show_bundle(tmp_path)
    _write_concept(tmp_path / "outside.md", "Outside")

    with pytest.raises(FileNotFoundError, match="outside the bundle"):
        show_bundle(bundle, concept_path)

    assert read_paths == []


# @tests_req SwRS-OKFSCHEMA-CORE-010#S1
# @tests_req SwRS-OKFSCHEMA-CORE-010#S3
# @tests_req SwRS-OKFSCHEMA-CORE-005#S4
def test_show_bundle_absolute_disk_path_is_accepted_inside_only(
    tmp_path: Path, read_paths: list[Path]
) -> None:
    """An absolute disk path is shown inside the bundle and never read outside it."""
    bundle = _make_show_bundle(tmp_path)
    outside = _write_concept(tmp_path / "outside.md", "Outside")

    assert show_bundle(bundle, str(bundle / "concept-a.md")) == show_bundle(bundle, "concept-a.md")
    read_paths.clear()

    # A POSIX absolute path starts with "/", so outside the bundle it is read from the root.
    expected = "outside the bundle" if os.name == "nt" else "Concept not found"
    with pytest.raises(FileNotFoundError, match=expected):
        show_bundle(bundle, str(outside))

    assert read_paths == []


# @tests_req SwRS-OKFSCHEMA-CORE-010#S2
# @tests_req SwRS-OKFSCHEMA-CORE-010#S3
def test_show_bundle_accepts_a_disk_path_spelled_through_a_symlinked_folder(
    tmp_path: Path, read_paths: list[Path]
) -> None:
    """The link form and the real form of the bundle path are recognized as the same bundle."""
    real = tmp_path / "real"
    bundle = _make_show_bundle(real)
    alias = tmp_path / "alias"
    symlink_or_skip(alias, real, target_is_directory=True)
    expected = show_bundle(bundle, "concept-a.md")
    linked_name = str(alias / "bundle" / "concept-a.md")

    assert show_bundle(alias / "bundle", linked_name) == expected
    assert show_bundle(bundle, linked_name) == expected
    assert show_bundle(alias / "bundle", str(bundle / "concept-a.md")) == expected

    symlink_or_skip(bundle / "leak.md", _write_concept(tmp_path / "outside.md", "Outside"))
    read_paths.clear()
    with pytest.raises(FileNotFoundError, match="outside the bundle"):
        show_bundle(bundle, str(alias / "bundle" / "leak.md"))

    assert read_paths == []


# @tests_req SwRS-OKFSCHEMA-CORE-005#S4
def test_show_bundle_reads_a_leading_slash_name_from_the_bundle_root(tmp_path: Path) -> None:
    """A leading ``/`` starts from the bundle root, never from the root of the disk."""
    bundle = _make_show_bundle(tmp_path)
    _write_concept(bundle / "etc" / "notes.md", "Notes")
    expected = show_bundle(bundle, "concept-a.md")

    assert show_bundle(bundle, "/concept-a") == expected
    assert show_bundle(bundle, "/concept-a.md") == expected
    assert show_bundle(bundle, "/etc/notes").frontmatter["title"] == "Notes"
    with pytest.raises(FileNotFoundError, match="Concept not found"):
        show_bundle(bundle, "/etc/passwd")


# @tests_req SwRS-OKFSCHEMA-CORE-010#S1
# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_show_bundle_keeps_the_host_meaning_of_a_leading_backslash(tmp_path: Path) -> None:
    """A leading backslash is a drive-rooted path on Windows and an ordinary name elsewhere."""
    bundle = _make_show_bundle(tmp_path)

    expected = "outside the bundle" if os.name == "nt" else "Concept not found"
    with pytest.raises(FileNotFoundError, match=expected):
        show_bundle(bundle, "\\concept-a")


# @tests_req SwRS-OKFSCHEMA-CORE-010#S3
def test_show_bundle_accepts_parent_references_staying_inside(tmp_path: Path) -> None:
    """``sub/../concept-a.md`` stays inside the bundle and is shown."""
    bundle = _make_show_bundle(tmp_path)
    (bundle / "sub").mkdir()

    assert show_bundle(bundle, "sub/../concept-a.md") == show_bundle(bundle, "concept-a.md")


# @tests_req SwRS-OKFSCHEMA-CORE-010#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="linked_file", concept_path="leak.md")
@Parametrization.case(name="linked_file_without_extension", concept_path="leak")
@Parametrization.case(name="linked_directory", concept_path="away/outside.md")
@Parametrization.case(name="linked_directory_itself", concept_path="away")
def test_show_bundle_refuses_a_symlink_leaving_the_bundle(
    tmp_path: Path, read_paths: list[Path], concept_path: str
) -> None:
    """A linked file or a linked directory pointing outside is refused without being read."""
    bundle = _make_show_bundle(tmp_path)
    outside = _write_concept(tmp_path / "elsewhere" / "outside.md", "Outside")
    symlink_or_skip(bundle / "leak.md", outside)
    symlink_or_skip(bundle / "away", outside.parent, target_is_directory=True)

    with pytest.raises(FileNotFoundError, match="outside the bundle"):
        show_bundle(bundle, concept_path)

    assert read_paths == []


# @tests_req SwRS-OKFSCHEMA-CORE-010#S3
def test_show_bundle_follows_a_symlink_staying_inside_the_bundle(tmp_path: Path) -> None:
    """A link inside the bundle whose target is inside shows the concept."""
    bundle = _make_show_bundle(tmp_path)
    symlink_or_skip(bundle / "alias.md", bundle / "concept-a.md")

    assert show_bundle(bundle, "alias") == show_bundle(bundle, "concept-a.md")


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_show_bundle_reports_a_symlink_loop_as_not_found(tmp_path: Path) -> None:
    """A link that loops names no file: not found, on every supported Python version."""
    bundle = _make_show_bundle(tmp_path)
    symlink_or_skip(bundle / "loop", bundle / "loop")

    with pytest.raises(FileNotFoundError, match="Concept not found"):
        show_bundle(bundle, "loop")


# ---------------------------------------------------------------------------
# index_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-004#S1
def test_index_bundle_returns_index_updates(tmp_path: Path) -> None:
    """Returns list of IndexUpdate objects."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    updates = index_bundle(bundle)
    assert isinstance(updates, list)
    for update in updates:
        assert isinstance(update, IndexUpdate)
        assert update.action in ("created", "updated", "unchanged")


def test_index_bundle_creates_missing_index(tmp_path: Path) -> None:
    """Creates missing index.md files."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    # Remove a subdir index
    (bundle / "subdir" / "index.md").unlink()
    assert not (bundle / "subdir" / "index.md").exists()

    updates = index_bundle(bundle)
    assert any(u.action in ("created", "updated") and "subdir" in u.path for u in updates)
    assert (bundle / "subdir" / "index.md").exists()


# @tests_req SwRS-OKFSCHEMA-CORE-004#S1
def test_index_bundle_preserves_root_frontmatter(tmp_path: Path) -> None:
    """Preserves frontmatter in bundle-root index.md."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "okf_version" in content


def test_index_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        index_bundle(VALID_BUNDLE / "does-not-exist")


def test_index_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        index_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_index_bundle_empty_directory_skipped(tmp_path: Path) -> None:
    """Empty subdirectories without markdown are skipped."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "empty_subdir").mkdir()
    (bundle / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n",
        encoding="utf-8",
    )
    updates = index_bundle(bundle)
    # Only root index should be created/updated
    assert any(u.path == "index.md" for u in updates)
    # No index in empty_subdir
    assert not any("empty_subdir" in u.path for u in updates)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S1
def test_index_bundle_unchanged_when_content_identical(tmp_path: Path) -> None:
    """Marks index as unchanged when content is already up-to-date."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n",
        encoding="utf-8",
    )
    # First run creates the index
    updates1 = index_bundle(bundle)
    created = [u for u in updates1 if u.path == "index.md"]
    assert len(created) == 1
    assert created[0].action == "created"
    # Second run with identical content should report unchanged
    updates2 = index_bundle(bundle)
    unchanged = [u for u in updates2 if u.path == "index.md"]
    assert len(unchanged) == 1
    assert unchanged[0].action == "unchanged"


def test_index_bundle_index_bundle_accepts_string_path(tmp_path: Path) -> None:
    """Accepts str as well as Path."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    updates = index_bundle(str(bundle))
    assert isinstance(updates, list)
    for update in updates:
        assert isinstance(update, IndexUpdate)


def test_index_bundle_subdir_description_from_index_body(tmp_path: Path) -> None:
    """Extracts subdirectory description from its index.md body."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "subdir"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n",
        encoding="utf-8",
    )
    (subdir / "index.md").write_text(
        "# Subdir\n\nIntro line.\n\n- [C](concept.md) — desc\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "Intro line." in content


def test_index_bundle_subdir_description_oserror(tmp_path: Path) -> None:
    """Falls back to default description when index.md cannot be read."""
    from okf_schema.api import _get_subdir_description

    subdir = tmp_path / "subdir"
    subdir.mkdir()
    # A directory named index.md cannot be read as a file, on every host.
    (subdir / "index.md").mkdir()

    desc = _get_subdir_description(subdir)

    assert desc == _generic_subdir_description("subdir")
    assert desc == "Auto-generated index for concepts in `subdir`."


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_zone_text_of_an_empty_folder_holds_the_sentence(tmp_path: Path) -> None:
    """The zone of a folder with nothing to list holds the placeholder sentence."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    zone = _zone_text(bundle, {})
    assert zone.splitlines()[0] == _ZONE_START
    assert zone.splitlines()[-1] == _ZONE_END
    assert "No concepts or subdirectories found." in zone


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_extract_introduction_stops_at_the_start_of_the_zone() -> None:
    """The content of an empty zone is never taken for an introduction."""
    body = f"# Title\n\nIntro paragraph.\n\n{_ZONE_START}\nNo concepts or subdirectories found.\n"
    assert _extract_introduction(body) == "Intro paragraph."


def test_index_bundle_schema_aware_subdir_heading(tmp_path: Path) -> None:
    """Subdirectory index uses schema title as heading."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    (schema_dir / "myconcept.schema.json").write_text(
        '{"title": "MyConcept", "x-okf-summary": "Short summary."}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    subdir_index = subdir / "index.md"
    content = subdir_index.read_text(encoding="utf-8")
    assert "# MyConcept" in content


def test_index_bundle_schema_aware_subdir_intro(tmp_path: Path) -> None:
    """Subdirectory index includes schema description as intro."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    (schema_dir / "myconcept.schema.json").write_text(
        '{"title": "MyConcept", "description": "Full description here.",'
        ' "x-okf-summary": "Short summary."}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    subdir_index = subdir / "index.md"
    content = subdir_index.read_text(encoding="utf-8")
    assert "Full description here." in content


def test_index_bundle_schema_aware_root_descriptions(tmp_path: Path) -> None:
    """Root index uses x-okf-summary for folder descriptions."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    (schema_dir / "myconcept.schema.json").write_text(
        '{"title": "MyConcept", "x-okf-summary": "Short summary."}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "Short summary." in content
    assert "Auto-generated index" not in content


def test_index_bundle_schema_aware_fallback_to_description(tmp_path: Path) -> None:
    """When x-okf-summary is missing, falls back to description."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    (schema_dir / "myconcept.schema.json").write_text(
        '{"title": "MyConcept", "description": "Fallback description."}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "Fallback description." in content


def test_index_bundle_mixed_types_use_generic_fallback(tmp_path: Path) -> None:
    """Mixed-type folders keep generic fallback."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    (schema_dir / "typea.schema.json").write_text(
        '{"title": "TypeA", "x-okf-summary": "Summary A."}',
        encoding="utf-8",
    )
    (schema_dir / "typeb.schema.json").write_text(
        '{"title": "TypeB", "x-okf-summary": "Summary B."}',
        encoding="utf-8",
    )
    subdir = bundle / "mixed"
    subdir.mkdir()
    (subdir / "a.md").write_text(
        "---\ntitle: A\ntype: typea\n---\n\n# A\n",
        encoding="utf-8",
    )
    (subdir / "b.md").write_text(
        "---\ntitle: B\ntype: typeb\n---\n\n# B\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "Auto-generated index for concepts in `mixed`." in content


def test_index_bundle_no_schema_info_preserves_existing(tmp_path: Path) -> None:
    """When no schema info available, existing custom text is preserved."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    # Create existing index with custom intro
    (subdir / "index.md").write_text(
        "# concepts\n\nCustom intro text.\n\n- [C](concept.md) — desc\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    subdir_index = subdir / "index.md"
    content = subdir_index.read_text(encoding="utf-8")
    assert "Custom intro text." in content


def test_index_bundle_schema_aware_long_description_truncated(tmp_path: Path) -> None:
    """Long descriptions are truncated to 120 characters."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    long_desc = "A" * 150
    (schema_dir / "myconcept.schema.json").write_text(
        f'{{"title": "MyConcept", "description": "{long_desc}"}}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    root_index = bundle / "index.md"
    content = root_index.read_text(encoding="utf-8")
    assert "A" * 117 + "..." in content
    assert "A" * 118 not in content


def test_index_bundle_schema_aware_subdir_long_description_full(tmp_path: Path) -> None:
    """Subdirectory index keeps full schema description (not truncated)."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    long_desc = "B" * 150
    (schema_dir / "myconcept.schema.json").write_text(
        f'{{"title": "MyConcept", "description": "{long_desc}"}}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    index_bundle(bundle)
    subdir_index = subdir / "index.md"
    content = subdir_index.read_text(encoding="utf-8")
    assert "B" * 150 in content


def test_index_bundle_get_subdir_description_truncates_long_desc(tmp_path: Path) -> None:
    """_get_subdir_description truncates descriptions over 120 chars."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema_dir = bundle / "_schema"
    schema_dir.mkdir()
    long_desc = "C" * 150
    (schema_dir / "myconcept.schema.json").write_text(
        f'{{"title": "MyConcept", "description": "{long_desc}"}}',
        encoding="utf-8",
    )
    subdir = bundle / "concepts"
    subdir.mkdir()
    (subdir / "concept.md").write_text(
        "---\ntitle: C\ntype: myconcept\n---\n\n# C\n",
        encoding="utf-8",
    )
    schema_info = {"myconcept": {"description": long_desc}}
    result = _get_subdir_description(subdir, schema_info)
    assert result == "C" * 117 + "..."


# ---------------------------------------------------------------------------
# index_bundle: subdirectory summaries
# ---------------------------------------------------------------------------

_API_GENERIC = "Auto-generated index for concepts in `api`."
_LIST_ONLY_INDEX = "# api\n\n- [Health Check](health-check.md)  [API Endpoint]\n"


def _write(root: Path, relative: str, text: str) -> Path:
    """Write *text* to *relative* under *root*, creating parent folders."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _concept(concept_type: str = "concept", body: str = "") -> str:
    """Return a minimal concept document."""
    return f"---\ntype: {concept_type}\ntitle: T\n---\n\n# T\n\n{body}\n"


def _api_bundle(tmp_path: Path, api_index: str = _LIST_ONLY_INDEX) -> Path:
    """Create a bundle with one concept in ``api/`` and its subdirectory index."""
    bundle = tmp_path / "bundle"
    _write(bundle, "api/health-check.md", _concept("API Endpoint"))
    _write(bundle, "api/index.md", api_index)
    return bundle


def _in_zone(*entries: str) -> str:
    """Return a root index whose zone holds *entries*."""
    body = "".join(f"{entry}\n" for entry in entries)
    return f"# bundle\n\n{_ZONE_START}\n{body}{_ZONE_END}\n"


def _lines(path: Path) -> list[str]:
    """Return the lines of a UTF-8 file."""
    return path.read_text(encoding="utf-8").splitlines()


def _actions(bundle: Path) -> set[str]:
    """Run ``index_bundle`` and return the set of actions it reports."""
    return {update.action for update in index_bundle(bundle)}


def _broken_link_warnings(bundle: Path) -> list[str]:
    """Return the W2 messages of a bundle validation."""
    return [f.message for f in validate_bundle(bundle).warnings if f.code == "W2"]


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_issue_57_damaged_root_line_gets_generic_summary(tmp_path: Path) -> None:
    """The line copied from a list-only subdirectory index is repaired and then stable."""
    bundle = _api_bundle(tmp_path)
    _write(
        bundle,
        "index.md",
        _in_zone("- [api](./api/) — [Health Check](health-check.md)  [API Endpoint]"),
    )

    index_bundle(bundle)

    assert f"- [api](./api/) — {_API_GENERIC}" in _lines(bundle / "index.md")
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_fresh_bundle_never_copies_a_list_entry(tmp_path: Path) -> None:
    """Without a root summary, a list-only subdirectory index gives the generic sentence."""
    bundle = _api_bundle(tmp_path)

    index_bundle(bundle)

    content = (bundle / "index.md").read_text(encoding="utf-8")
    assert f"- [api](./api/) — {_API_GENERIC}" in content.splitlines()
    assert "health-check.md" not in content


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="relative_and_parent_links",
    intro="See [guide](guide.md#setup) and [up](../README.md).",
    summary="See [guide](api/guide.md#setup) and [up](README.md).",
)
@Parametrization.case(
    name="anchor_only_link",
    intro="Back to [top](#top).",
    summary="Back to [top](api/index.md#top).",
)
@Parametrization.case(
    name="percent_encoded_link",
    intro="Read [f](my%20file.md).",
    summary="Read [f](api/my%20file.md).",
)
@Parametrization.case(
    name="external_and_bundle_rooted_links",
    intro="[w](https://example.com/a#b) [m](mailto:a@example.com) [r](/api/guide.md)",
    summary="[w](https://example.com/a#b) [m](mailto:a@example.com) [r](/api/guide.md)",
)
@Parametrization.case(
    name="image_link",
    intro="![logo](./guide.md) first.",
    summary="![logo](api/guide.md) first.",
)
def test_index_bundle_rewrites_introduction_links(tmp_path: Path, intro: str, summary: str) -> None:
    """Links of the introduction are rewritten to work from the parent index."""
    bundle = _api_bundle(tmp_path, f"# api\n\n{intro}\n\n- [Guide](guide.md)\n")
    _write(bundle, "api/guide.md", _concept())
    _write(bundle, "api/my file.md", _concept())
    _write(bundle, "README.md", _concept())

    index_bundle(bundle)

    assert f"- [api](./api/) — {summary}" in _lines(bundle / "index.md")
    assert _broken_link_warnings(bundle) == []


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_rewrites_links_relative_to_a_nested_parent(tmp_path: Path) -> None:
    """For ``a/b/index.md`` the links are rewritten relative to ``a/``."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a/x.md", _concept())
    _write(bundle, "a/b/c.md", _concept())
    _write(
        bundle,
        "a/b/index.md",
        "# b\n\nSee [c](c.md), [up](../x.md) and [top](#top).\n\n- [C](c.md)\n",
    )

    index_bundle(bundle)

    expected = "- [b](./b/) — See [c](b/c.md), [up](x.md) and [top](b/index.md#top)."
    assert expected in _lines(bundle / "a" / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="plain_link", written="[Health Check](health-check.md)")
@Parametrization.case(name="image_link", written="![Health Check](health-check.md) trailing")
@Parametrization.case(name="anchored_link", written="[Health Check](health-check.md#part)")
def test_index_bundle_recomputes_a_damaged_summary(tmp_path: Path, written: str) -> None:
    """A leading link broken from the parent but valid from the subdirectory is repaired."""
    bundle = _api_bundle(tmp_path, "# api\n\nHealth endpoints.\n\n- [H](health-check.md)\n")
    _write(bundle, "index.md", _in_zone(f"- [api](./api/) — {written}"))

    index_bundle(bundle)

    assert "- [api](./api/) — Health endpoints." in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_recomputes_damaged_schema_folder_summary(tmp_path: Path) -> None:
    """The ``_schema`` line of the issue is repaired when the entry exists."""
    bundle = tmp_path / "bundle"
    _write(bundle, "concept.md", _concept())
    _write(bundle, "_schema/_base.schema.yaml", "type: object\n")
    _write(bundle, "_schema/index.md", "# _schema\n\n- [base](_base.schema.yaml)\n")
    _write(
        bundle,
        "index.md",
        _in_zone("- [_schema](./_schema/) — [_base.schema.yaml](_base.schema.yaml)"),
    )

    index_bundle(bundle)

    expected = "- [_schema](./_schema/) — Auto-generated index for concepts in `_schema`."
    assert expected in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_drops_entry_of_a_folder_without_markdown(tmp_path: Path) -> None:
    """A subdirectory holding only YAML schemas gets no entry."""
    bundle = tmp_path / "bundle"
    _write(bundle, "concept.md", _concept())
    _write(bundle, "_schema/_base.schema.yaml", "type: object\n")
    _write(
        bundle,
        "index.md",
        _in_zone("- [_schema](./_schema/) — [_base.schema.yaml](_base.schema.yaml)"),
    )

    index_bundle(bundle)

    assert "_schema" not in (bundle / "index.md").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_recomputes_the_generic_summary(tmp_path: Path) -> None:
    """An introduction added later replaces the generic sentence."""
    bundle = _api_bundle(tmp_path)
    index_bundle(bundle)
    assert f"- [api](./api/) — {_API_GENERIC}" in _lines(bundle / "index.md")
    _write(bundle, "api/index.md", "# api\n\nHealth endpoints.\n\n- [H](health-check.md)\n")

    index_bundle(bundle)

    assert "- [api](./api/) — Health endpoints." in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="heading_before_list", api_index="# api\n\n## Section\n\n- [C](c.md)\n")
@Parametrization.case(name="dash_list", api_index="# api\n\n- [C](c.md)\n\nAfter.\n")
@Parametrization.case(name="star_list", api_index="# api\n\n* [C](c.md)\n")
@Parametrization.case(name="plus_list", api_index="# api\n\n+ [C](c.md)\n")
@Parametrization.case(name="numbered_dot_list", api_index="# api\n\n1. [C](c.md)\n")
@Parametrization.case(name="numbered_paren_list", api_index="# api\n\n  12) [C](c.md)\n")
@Parametrization.case(name="comment_only", api_index="# api\n\n<!-- note -->\n\n- [C](c.md)\n")
@Parametrization.case(name="empty_body", api_index="---\nnote: x\n---\n")
def test_index_bundle_never_uses_a_heading_or_list_entry(tmp_path: Path, api_index: str) -> None:
    """Without text before the first list the summary is the generic sentence."""
    bundle = _api_bundle(tmp_path, api_index)

    index_bundle(bundle)

    assert f"- [api](./api/) — {_API_GENERIC}" in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="all_paragraphs_before_the_list",
    api_index=(
        "# api\n\nFirst paragraph.\nSecond line of it.\n\n"
        "Another paragraph. With two sentences.\n\n- [H](health-check.md)\n"
    ),
    summary="First paragraph. Second line of it. Another paragraph. With two sentences.",
)
@Parametrization.case(name="no_list", api_index="# api\n\nOnly text.\n", summary="Only text.")
@Parametrization.case(
    name="headings_and_comments_skipped",
    api_index="# api\n\n<!-- note -->\n  Indented text.  \n## More\nEnd.\n",
    summary="Indented text. End.",
)
def test_index_bundle_takes_the_whole_introduction(
    tmp_path: Path, api_index: str, summary: str
) -> None:
    """All the text before the first list is written on one line."""
    bundle = _api_bundle(tmp_path, api_index)

    index_bundle(bundle)

    assert f"- [api](./api/) — {summary}" in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="exactly_120_kept", intro="A" * 120, summary="A" * 120)
@Parametrization.case(
    name="plain_text_cut_and_stripped",
    intro="A" * 116 + " " + "B" * 33,
    summary="A" * 116 + "...",
)
@Parametrization.case(
    name="cut_moves_to_the_link_start",
    intro="A" * 100 + " see [guide](guide.md) and more " + "B" * 40,
    summary="A" * 100 + " see...",
)
@Parametrization.case(
    name="link_before_the_cut_kept_whole",
    intro="A" * 50 + " [guide](guide.md) " + "B" * 100,
    summary="A" * 50 + " [guide](api/guide.md) " + "B" * 44 + "...",
)
def test_index_bundle_cuts_a_long_introduction(tmp_path: Path, intro: str, summary: str) -> None:
    """The summary holds at most 120 characters and never part of a link."""
    bundle = _api_bundle(tmp_path, f"# api\n\n{intro}\n\n- [H](health-check.md)\n")

    index_bundle(bundle)

    assert len(summary) <= 120
    assert f"- [api](./api/) — {summary}" in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_writes_generic_summary_when_the_cut_leaves_nothing(tmp_path: Path) -> None:
    """A leading link covering the cut gives the generic sentence, recomputed later."""
    long_link = "[" + "g" * 130 + "](guide.md) here."
    bundle = _api_bundle(tmp_path, f"# api\n\n{long_link}\n\n- [H](health-check.md)\n")

    index_bundle(bundle)

    assert f"- [api](./api/) — {_API_GENERIC}" in _lines(bundle / "index.md")
    assert _actions(bundle) == {"unchanged"}

    _write(bundle, "api/index.md", "# api\n\nShort intro.\n\n- [H](health-check.md)\n")
    index_bundle(bundle)

    assert "- [api](./api/) — Short intro." in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
def test_index_bundle_keeps_trailing_brackets_of_an_introduction(tmp_path: Path) -> None:
    """An introduction ending with a bracketed word is stable between runs."""
    bundle = _api_bundle(tmp_path, "# api\n\nWork in progress [draft]\n\n- [H](health-check.md)\n")
    expected = "- [api](./api/) — Work in progress [draft]"

    index_bundle(bundle)
    assert expected in _lines(bundle / "index.md")

    assert _actions(bundle) == {"unchanged"}
    assert expected in _lines(bundle / "index.md")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="damaged_under_bare_slash", written="- [tables](tables/) — [C](c.md)")
@Parametrization.case(
    name="generic_under_dot_slash",
    written="- [tables](./tables) — Auto-generated index for concepts in `tables`.",
)
def test_index_bundle_recomputes_summary_under_other_spellings(
    tmp_path: Path, written: str
) -> None:
    """Damaged and generic summaries are recomputed whatever the link spelling."""
    bundle = tmp_path / "bundle"
    _write(bundle, "tables/c.md", _concept("table"))
    _write(bundle, "tables/index.md", "# tables\n\nAll the tables.\n\n- [C](c.md)\n")
    _write(bundle, "index.md", _in_zone(written))

    index_bundle(bundle)

    assert "- [tables](./tables/) — All the tables." in _lines(bundle / "index.md")


# ---------------------------------------------------------------------------
# index_bundle: the marked zone
# ---------------------------------------------------------------------------

_NOTE = "<!-- Generated by okf-schema index; write your own text outside this block. -->"
_EMPTY = "No concepts or subdirectories found."
_ENTRY_A = "- [A](a.md) — First table.  [table]"
_ENTRY_B = "- [B](b.md) — Second table.  [table]"
_GENERATED_LIST = (
    "- [A](a.md) — Old words.  [table]\n- [Gone](gone.md) — Deleted.\n- [sub](./sub/) — Sub.\n"
)


def _table(title: str, description: str) -> str:
    """Return a concept of type ``table``."""
    return f"---\ntype: table\ntitle: {title}\ndescription: {description}\n---\n\n# {title}\n"


def _zone(*entries: str, eol: str = "\n") -> str:
    """Return the zone that ``index`` writes for *entries*, without a final line break."""
    lines = [_ZONE_START, _NOTE, "", *(entries or (_EMPTY,)), "", _ZONE_END]
    return eol.join(lines)


def _tables_bundle(tmp_path: Path) -> Path:
    """Create a bundle with ``tables/a.md``, ``tables/b.md`` and ``sub/s.md``."""
    bundle = tmp_path / "bundle"
    _write(bundle, "tables/a.md", _table("A", "First table."))
    _write(bundle, "tables/b.md", _table("B", "Second table."))
    _write(bundle, "sub/s.md", _table("S", "Sub concept."))
    return bundle


def _raw(path: Path) -> bytes:
    """Return the bytes of *path*."""
    return path.read_bytes()


def _put(path: Path, data: str) -> Path:
    """Write *data* as bytes, creating parent folders, so no line break is changed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8"))
    return path


def _by_path(updates: list[IndexUpdate]) -> dict[str, IndexUpdate]:
    """Return the updates keyed by index path."""
    return {update.path: update for update in updates}


def _snapshot(bundle: Path) -> dict[str, bytes]:
    """Return the bytes of every file of *bundle*."""
    return {str(p): p.read_bytes() for p in sorted(bundle.rglob("*")) if p.is_file()}


def _assert_stable(bundle: Path, skipped: frozenset[str] = frozenset()) -> None:
    """Assert that a further run changes no file and reports only ``unchanged`` or ``skipped``."""
    before = _snapshot(bundle)
    updates = index_bundle(bundle)
    assert _snapshot(bundle) == before
    for update in updates:
        assert update.action == ("skipped" if update.path in skipped else "unchanged"), update


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_keeps_the_text_of_the_two_reported_cases(tmp_path: Path) -> None:
    """The old file is the exact start of the new one, and the zone follows."""
    bundle = _tables_bundle(tmp_path)
    root = "# R\n\nIntro.\n\n## Areas\n\n* [Tables](./tables/) - mine\n\n## More\n\n* [X](x.md)\n"
    tables = "# Tables\n\nIntro.\n\n## Core\n\n* [A](./a.md) - mine\n\n## Other\n\n* [S](../sub/)\n"
    _put(bundle / "index.md", root)
    _put(bundle / "tables" / "index.md", tables)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (tables + "\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    root_after = (bundle / "index.md").read_text(encoding="utf-8")
    assert root_after.startswith(root + "\n" + _ZONE_START + "\n")
    assert root_after.count(_ZONE_START) == 1
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="lf", eol_before="\n", eol_after="\n", final=True)
@Parametrization.case(name="crlf", eol_before="\r\n", eol_after="\r\n", final=True)
@Parametrization.case(name="mixed", eol_before="\r\n", eol_after="\n", final=True)
@Parametrization.case(name="no_final_line_break", eol_before="\n", eol_after="\n", final=False)
def test_index_bundle_changes_only_the_zone_and_keeps_every_byte_around_it(
    tmp_path: Path, eol_before: str, eol_after: str, final: bool
) -> None:
    """Text, tables, comments, fences, blank lines, trailing spaces and line endings stay."""
    bundle = _tables_bundle(tmp_path)
    before_lines = [
        "---",
        "note: kept",
        "---",
        "",
        "# Mine   ",
        "",
        "",
        "Paragraph with trailing spaces.  ",
        "",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 |",
        "",
        "<!-- a comment",
        "over two lines -->",
        "",
        "```",
        _ZONE_START,
        "- [Fake](fake.md)",
        _ZONE_END,
        "```",
        "",
        "",
    ]
    before = eol_before.join(before_lines)
    after_lines = ["", "", "## After  ", "", "Text after.", "* [Mine](https://example.com) - kept"]
    after = eol_after.join(after_lines) + (eol_after if final else "")
    stale = _zone("- [Gone](gone.md) — Gone.", eol=eol_before)
    _put(bundle / "tables" / "index.md", before + stale + after)

    index_bundle(bundle)

    result = _raw(bundle / "tables" / "index.md")
    assert result.startswith(before.encode())
    assert result.endswith(after.encode())
    middle = result[len(before.encode()) : len(result) - len(after.encode())].decode()
    assert middle == _zone(_ENTRY_A, _ENTRY_B, eol=eol_before)
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_zone_follows_concepts_and_drops_hand_written_lines(tmp_path: Path) -> None:
    """A new concept is at its place; deleted ones and hand-written lines leave the zone."""
    bundle = _tables_bundle(tmp_path)
    index_bundle(bundle)
    path = bundle / "tables" / "index.md"
    text = path.read_text(encoding="utf-8")
    text = text.replace(_ZONE_END, "- [Mine](mine.md) — By hand.\n" + _ZONE_END)
    _put(path, text + "\nSee [B](b.md) and [A](a.md).\n")
    _write(bundle, "tables/aa.md", _table("AA", "Between."))
    (bundle / "tables" / "b.md").unlink()

    index_bundle(bundle)

    lines = _lines(path)
    assert lines.index(_ENTRY_A) + 1 == lines.index("- [AA](aa.md) — Between.  [table]")
    assert not any(line.startswith("- [Mine]") for line in lines)
    assert not any(line.startswith("- [B]") for line in lines)
    assert "See [B](b.md) and [A](a.md)." in lines
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_concept_linked_outside_the_zone_stays_in_it(tmp_path: Path) -> None:
    """A concept that the author links in a section of their own is still listed."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", "# Tables\n\n## Mine\n\n* [A](a.md) - mine\n")

    index_bundle(bundle)

    content = (bundle / "tables" / "index.md").read_text(encoding="utf-8")
    assert content.count("(a.md)") == 2
    assert _ENTRY_A in content
    assert "* [A](a.md) - mine" in content


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_last_concept_deleted_leaves_the_sentence(tmp_path: Path) -> None:
    """The line of the last deleted concept leaves the zone of a folder with nothing left."""
    bundle = _tables_bundle(tmp_path)
    index_bundle(bundle)
    (bundle / "tables" / "a.md").unlink()
    (bundle / "tables" / "b.md").unlink()

    updates = _by_path(index_bundle(bundle))

    assert updates["tables/index.md"].action == "updated"
    content = (bundle / "tables" / "index.md").read_text(encoding="utf-8")
    assert content.endswith(_zone() + "\n")
    assert "[A](a.md)" not in content
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="no_comment_at_all", old="# Tables\n\nMine.\n")
@Parametrization.case(name="hand_made_list", old="# Tables\n\n* [A](a.md) - mine\n")
def test_index_bundle_leaves_alone_the_index_of_a_folder_with_nothing_to_list(
    tmp_path: Path, old: str
) -> None:
    """A folder with nothing to list and no zone nor generated list is not touched."""
    bundle = _tables_bundle(tmp_path)
    (bundle / "tables" / "a.md").unlink()
    (bundle / "tables" / "b.md").unlink()
    _put(bundle / "tables" / "index.md", old)

    updates = _by_path(index_bundle(bundle))

    assert "tables/index.md" not in updates
    assert _raw(bundle / "tables" / "index.md") == old.encode()


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_replaces_the_generated_list_of_a_folder_with_nothing_left(
    tmp_path: Path,
) -> None:
    """The generated list of an emptied folder becomes a zone with the sentence."""
    bundle = _tables_bundle(tmp_path)
    (bundle / "tables" / "a.md").unlink()
    (bundle / "tables" / "b.md").unlink()
    _put(bundle / "tables" / "index.md", "# tables\n\n" + _ENTRY_A + "\n")

    index_bundle(bundle)

    assert _raw(bundle / "tables" / "index.md") == ("# tables\n\n" + _zone() + "\n").encode()
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_creates_a_missing_index_with_title_and_zone(tmp_path: Path) -> None:
    """A missing index gets the folder name as title, then the zone."""
    bundle = _tables_bundle(tmp_path)

    updates = _by_path(index_bundle(bundle))

    assert updates["tables/index.md"].action == "created"
    assert (
        _raw(bundle / "tables" / "index.md")
        == ("# tables\n\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="empty_file", old="", head="")
@Parametrization.case(name="only_blank_lines", old="\n\n", head="")
@Parametrization.case(
    name="frontmatter_as_init_writes_it",
    old='---\nokf_version: "0.3"\n---\n\n',
    head='---\nokf_version: "0.3"\n---\n\n',
)
@Parametrization.case(
    name="frontmatter_only", old="---\nnote: x\n---\n", head="---\nnote: x\n---\n\n"
)
def test_index_bundle_empty_body_gets_title_and_zone_below_the_frontmatter(
    tmp_path: Path, old: str, head: str
) -> None:
    """An empty body is written like a missing file, below the unchanged frontmatter."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (head + "# tables\n\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="title_only", old="# knowledge\n", gap="\n")
@Parametrization.case(name="title_only_without_final_break", old="# knowledge", gap="\n\n")
@Parametrization.case(name="text_without_final_break", old="# T\n\nMine.\n\nMore.", gap="\n\n")
@Parametrization.case(name="ends_with_a_blank_line", old="# T\n\nMine.\n\n", gap="")
def test_index_bundle_adds_the_zone_at_the_end_of_any_other_body(
    tmp_path: Path, old: str, gap: str
) -> None:
    """The text stays; the zone follows after one blank line."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (old + gap + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_moves_the_zone_where_the_author_put_it(tmp_path: Path) -> None:
    """The zone is updated where it stands; deleting it adds one at the end again."""
    bundle = _tables_bundle(tmp_path)
    path = bundle / "tables" / "index.md"
    _put(path, f"# T\n\n## Mine\n\n{_zone('- [Old](old.md)')}\n\n## Footer\n\nEnd.\n")

    index_bundle(bundle)

    expected = f"# T\n\n## Mine\n\n{_zone(_ENTRY_A, _ENTRY_B)}\n\n## Footer\n\nEnd.\n"
    assert _raw(path) == expected.encode()

    _put(path, "# T\n\n## Footer\n\nEnd.\n")
    index_bundle(bundle)

    assert _raw(path) == f"# T\n\n## Footer\n\nEnd.\n\n{_zone(_ENTRY_A, _ENTRY_B)}\n".encode()
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="title_and_list", before="# tables\n\n")
@Parametrization.case(name="one_paragraph", before="# tables\n\nIntro.\n\n")
@Parametrization.case(name="several_paragraphs", before="# tables\n\nOne.\nStill one.\n\nTwo.\n\n")
@Parametrization.case(
    name="frontmatter_and_title", before='---\nokf_version: "0.3"\n---\n\n# tables\n\nIntro.\n\n'
)
def test_index_bundle_zone_takes_the_place_of_a_generated_list(tmp_path: Path, before: str) -> None:
    """The bytes before a generated list stay, and the zone replaces the list."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", before + _GENERATED_LIST)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md") == (before + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_zone_replaces_the_generated_root_index(tmp_path: Path) -> None:
    """The root index that an earlier version wrote gives its list to the zone."""
    bundle = _tables_bundle(tmp_path)
    _put(
        bundle / "index.md",
        f"# {bundle.name}\n\n- [sub](./sub/) — Sub.\n- [tables](./tables/) — T.\n",
    )

    index_bundle(bundle)

    content = (bundle / "index.md").read_text(encoding="utf-8")
    assert content.startswith(f"# {bundle.name}\n\n{_ZONE_START}\n")
    assert content.count("- [") == 2
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="item_in_another_form", old="# tables\n\n* [A](a.md) - mine\n")
@Parametrization.case(name="item_over_two_lines", old="# tables\n\n- [A](a.md) — First\n  table.\n")
@Parametrization.case(name="item_without_link", old="# tables\n\n- [A](a.md) — First.\n- Nothing\n")
@Parametrization.case(
    name="heading_after_the_title", old="# tables\n\n## Core\n\n" + _GENERATED_LIST
)
@Parametrization.case(
    name="paragraph_after_the_list", old="# tables\n\n" + _GENERATED_LIST + "\nAfter.\n"
)
@Parametrization.case(name="second_list", old="# tables\n\n" + _GENERATED_LIST + "\n- [X](x.md)\n")
@Parametrization.case(name="no_title", old="Intro.\n\n" + _GENERATED_LIST)
@Parametrization.case(
    name="list_in_the_introduction", old="# tables\n\n- [X](x.md)\n\nText.\n\n" + _GENERATED_LIST
)
def test_index_bundle_keeps_the_text_when_the_list_is_not_generated(
    tmp_path: Path, old: str
) -> None:
    """One thing changed in a generated index: all the text stays, the zone follows."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (old + "\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="without_frontmatter", head="")
@Parametrization.case(name="with_frontmatter", head='---\nokf_version: "0.3"\n---\n\n')
def test_index_bundle_zone_replaces_the_sentence_of_an_empty_root_index(
    tmp_path: Path, head: str
) -> None:
    """The sentence of an empty root index is not kept; the bytes before it are."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    _put(bundle / "index.md", f"{head}# bundle\n\n{_EMPTY}\n")
    _write(bundle, "a.md", _table("A", "First table."))

    index_bundle(bundle)

    assert _raw(bundle / "index.md") == f"{head}# bundle\n\n{_zone(_ENTRY_A)}\n".encode()
    assert _EMPTY not in (bundle / "index.md").read_text(encoding="utf-8")
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_empty_root_index_keeps_the_sentence_in_its_zone(tmp_path: Path) -> None:
    """With nothing to list, the zone holds the sentence and a second run changes nothing."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    _put(bundle / "index.md", f"# bundle\n\n{_EMPTY}\n")

    index_bundle(bundle)

    assert _raw(bundle / "index.md") == f"# bundle\n\n{_zone()}\n".encode()
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="paragraph_after_it", old=f"# bundle\n\n{_EMPTY}\n\nMine.\n")
@Parametrization.case(name="text_in_its_paragraph", old=f"# bundle\n\n{_EMPTY} More.\n")
def test_index_bundle_keeps_the_text_around_the_sentence_of_the_root(
    tmp_path: Path, old: str
) -> None:
    """With other text, the root body is the author's and the zone follows."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    _write(bundle, "a.md", _table("A", "First table."))
    _put(bundle / "index.md", old)

    index_bundle(bundle)

    assert _raw(bundle / "index.md") == (old + "\n" + _zone(_ENTRY_A) + "\n").encode()


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_sentence_in_a_subfolder_is_the_authors_text(tmp_path: Path) -> None:
    """Earlier versions never wrote the sentence in a subfolder: it stays."""
    bundle = _tables_bundle(tmp_path)
    old = f"# tables\n\n{_EMPTY}\n"
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (old + "\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_new_index_takes_the_schema_and_then_keeps_its_own(tmp_path: Path) -> None:
    """The schema title and description serve a new index; later changes reach only the parent."""
    bundle = _tables_bundle(tmp_path)
    schema = bundle / "_schema" / "table.schema.json"
    first = '{"title": "Tables", "description": "All the tables.", "x-okf-summary": "Summary one."}'
    _put(schema, first)

    index_bundle(bundle)

    path = bundle / "tables" / "index.md"
    head = "# Tables\n\nAll the tables.\n\n" + _ZONE_START
    assert path.read_text(encoding="utf-8").startswith(head)
    assert "- [tables](./tables/) — Summary one." in _lines(bundle / "index.md")
    before = _raw(path)

    _put(
        schema, '{"title": "Other", "description": "Other words.", "x-okf-summary": "Summary two."}'
    )
    index_bundle(bundle)

    assert _raw(path) == before
    assert "- [tables](./tables/) — Summary two." in _lines(bundle / "index.md")
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_parent_takes_the_introduction_of_an_empty_zone(tmp_path: Path) -> None:
    """The sentence of an empty zone is never the summary of its folder."""
    bundle = tmp_path / "bundle"
    _write(bundle, "api/health.md", _concept("API Endpoint"))
    _put(bundle / "api" / "index.md", f"# api\n\nHealth endpoints.\n\n{_zone()}\n")

    index_bundle(bundle)

    assert "- [api](./api/) — Health endpoints." in _lines(bundle / "index.md")
    assert _EMPTY not in (bundle / "index.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# index_bundle: warnings
# ---------------------------------------------------------------------------


def _warning_bundle(tmp_path: Path, entry: str) -> tuple[Path, str]:
    """Create ``tables/index.md`` holding *entry* outside a zone; return the bundle and the text."""
    bundle = _tables_bundle(tmp_path)
    _write(bundle, "docs/README.md", "Not a concept.\n")
    _write(bundle, "empty/notes/README.md", "Not a concept.\n")
    _write(bundle, "tables/my file.md", "Not a concept.\n")
    text = f"# Tables\n\n{entry}\n"
    _put(bundle / "tables" / "index.md", text)
    return bundle, text


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="missing_file", entry="* [Gone](gone.md) - x", target="gone.md")
@Parametrization.case(name="missing_folder", entry="* [Gone](nowhere/) - x", target="nowhere/")
@Parametrization.case(
    name="folder_without_concept", entry="* [Gone](../empty/) - x", target="../empty/"
)
@Parametrization.case(
    name="missing_with_anchor", entry="* [Gone](gone.md#part)", target="gone.md#part"
)
@Parametrization.case(name="concept_in_the_folder", entry="* [A](./a.md) - x", target=None)
@Parametrization.case(name="concept_elsewhere", entry="* [S](../sub/s.md) - x", target=None)
@Parametrization.case(name="folder_with_a_concept", entry="* [Sub](../sub/) - x", target=None)
@Parametrization.case(name="folder_with_a_deep_concept", entry="* [Up](../) - x", target=None)
@Parametrization.case(name="web_page", entry="* [W](https://example.com/x) - x", target=None)
@Parametrization.case(name="mail_address", entry="* [M](mailto:a@example.com)", target=None)
@Parametrization.case(name="anchor_of_the_page", entry="* [Top](#top)", target=None)
@Parametrization.case(
    name="file_that_is_not_a_concept", entry="* [R](../docs/README.md)", target=None
)
@Parametrization.case(name="index_file", entry="* [I](../sub/index.md)", target=None)
@Parametrization.case(name="encoded_name", entry="* [E](my%20file.md)", target=None)
@Parametrization.case(name="anchor_ignored", entry="* [A](a.md#part)", target=None)
@Parametrization.case(name="link_in_a_paragraph", entry="See [Gone](gone.md).", target=None)
@Parametrization.case(
    name="entry_in_a_fenced_block", entry="```\n* [Gone](gone.md)\n```", target=None
)
@Parametrization.case(name="entry_in_a_comment", entry="<!--\n* [Gone](gone.md)\n-->", target=None)
def test_index_bundle_warns_for_an_entry_that_reaches_no_concept(
    tmp_path: Path, entry: str, target: str | None
) -> None:
    """One case per row of the table: the line stays, the message is in the update, at every run."""
    bundle, text = _warning_bundle(tmp_path, entry)

    first = _by_path(index_bundle(bundle))["tables/index.md"]
    second = _by_path(index_bundle(bundle))["tables/index.md"]

    assert (bundle / "tables" / "index.md").read_text(encoding="utf-8").startswith(text)
    assert second.action == "unchanged"
    expected = []
    if target is not None:
        text_of_link = entry.split("[")[1].split("]")[0]
        expected = [
            f"tables/index.md: entry '{text_of_link}' links '{target}', "
            "which reaches no concept; kept as written"
        ]
    assert first.warnings == expected
    assert second.warnings == expected


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_reads_only_the_first_link_of_an_entry(tmp_path: Path) -> None:
    """For an item with several links, only the first one is looked at."""
    bundle, _text = _warning_bundle(tmp_path, "* [A](a.md) and [Gone](gone.md)")

    assert _by_path(index_bundle(bundle))["tables/index.md"].warnings == []


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_warns_for_the_entry_of_a_deleted_concept(tmp_path: Path) -> None:
    """The example of the specification: the line leaves the zone, the hand-made entry stays."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", "# Tables\n\n* [A](./a.md) - mine\n")
    index_bundle(bundle)
    (bundle / "tables" / "a.md").unlink()

    update = _by_path(index_bundle(bundle))["tables/index.md"]

    content = (bundle / "tables" / "index.md").read_text(encoding="utf-8")
    assert "* [A](./a.md) - mine" in content
    assert _ENTRY_A not in content
    assert update.warnings == [
        "tables/index.md: entry 'A' links './a.md', which reaches no concept; kept as written"
    ]


# ---------------------------------------------------------------------------
# index_bundle: comments that do not form one zone
# ---------------------------------------------------------------------------

_END_WARNING = (
    "{p}: skipped: '<!-- okf:index:start -->' has no end comment; "
    "add '<!-- okf:index:end -->' or remove the start"
)
_START_WARNING = (
    "{p}: skipped: '<!-- okf:index:end -->' has no start comment; "
    "add '<!-- okf:index:start -->' or remove the end"
)
_ORDER_WARNING = "{p}: skipped: the okf:index end comment comes before the start; put them in order"
_FENCE_WARNING = "{p}: skipped: a fenced code block is never closed; close it"
_MANY_WARNING = "{p}: skipped: more than one okf:index start or end comment; keep one of each"


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="only_the_start", old=f"# T\n\n{_ZONE_START}\n- [x](x.md)\n", warning=_END_WARNING
)
@Parametrization.case(
    name="only_the_end", old=f"# T\n\n- [x](x.md)\n{_ZONE_END}\n", warning=_START_WARNING
)
@Parametrization.case(
    name="end_before_start", old=f"# T\n\n{_ZONE_END}\n{_ZONE_START}\n", warning=_ORDER_WARNING
)
@Parametrization.case(
    name="start_twice",
    old=f"# T\n\n{_ZONE_START}\n{_ZONE_START}\n{_ZONE_END}\n",
    warning=_MANY_WARNING,
)
@Parametrization.case(
    name="end_twice", old=f"# T\n\n{_ZONE_START}\n{_ZONE_END}\n{_ZONE_END}\n", warning=_MANY_WARNING
)
@Parametrization.case(
    name="two_zones", old=f"# T\n\n{_zone()}\n\n{_zone()}\n", warning=_MANY_WARNING
)
@Parametrization.case(
    name="unclosed_block_and_no_comment", old="# T\n\n```\ncode\n", warning=_FENCE_WARNING
)
@Parametrization.case(name="unclosed_tilde_block", old="# T\n\n~~~\ncode\n", warning=_FENCE_WARNING)
@Parametrization.case(
    name="unclosed_block_hides_the_whole_zone",
    old=f"# T\n\n```\n{_zone()}\n",
    warning=_FENCE_WARNING,
)
@Parametrization.case(
    name="unclosed_block_hides_the_end",
    old=f"# T\n\n{_ZONE_START}\n```\ncode\n{_ZONE_END}\n",
    warning=_FENCE_WARNING,
)
@Parametrization.case(
    name="unclosed_block_hides_the_start",
    old=f"# T\n\n```\n{_ZONE_START}\ncode\n",
    warning=_FENCE_WARNING,
)
@Parametrization.case(
    name="repeated_comment_wins_over_the_block",
    old=f"# T\n\n{_ZONE_START}\n{_ZONE_START}\n```\n",
    warning=_MANY_WARNING,
)
def test_index_bundle_skips_an_index_whose_comments_do_not_form_one_zone(
    tmp_path: Path, old: str, warning: str
) -> None:
    """The file is identical byte for byte, skipped and reported; the others are updated."""
    bundle = _tables_bundle(tmp_path)
    _put(bundle / "tables" / "index.md", old)

    updates = _by_path(index_bundle(bundle))

    assert _raw(bundle / "tables" / "index.md") == old.encode()
    assert updates["tables/index.md"].action == "skipped"
    assert updates["tables/index.md"].warnings == [warning.format(p="tables/index.md")]
    assert updates["index.md"].action == "created"
    assert updates["sub/index.md"].action == "created"
    _assert_stable(bundle, skipped=frozenset({"tables/index.md"}))


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="start_only", old=f"# T\n\n{_ZONE_START}\n", skipped=True)
@Parametrization.case(
    name="hidden_end", old=f"# T\n\n{_ZONE_START}\n```\n{_ZONE_END}\n", skipped=True
)
@Parametrization.case(name="hidden_comment_only", old=f"# T\n\n```\n{_ZONE_START}\n", skipped=True)
@Parametrization.case(name="no_comment_even_in_the_block", old="# T\n\n```\ncode\n", skipped=False)
def test_index_bundle_comments_in_a_folder_with_nothing_left_to_list(
    tmp_path: Path, old: str, skipped: bool
) -> None:
    """A folder with nothing to list is skipped for its comments, or left alone without any."""
    bundle = _tables_bundle(tmp_path)
    (bundle / "tables" / "a.md").unlink()
    (bundle / "tables" / "b.md").unlink()
    _put(bundle / "tables" / "index.md", old)

    updates = _by_path(index_bundle(bundle))

    assert _raw(bundle / "tables" / "index.md") == old.encode()
    if skipped:
        assert updates["tables/index.md"].action == "skipped"
        assert len(updates["tables/index.md"].warnings) == 1
    else:
        assert "tables/index.md" not in updates


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_updates_the_zone_when_an_unclosed_block_follows_it(tmp_path: Path) -> None:
    """An unclosed block after a complete zone hides nothing that index needs."""
    bundle = _tables_bundle(tmp_path)
    tail = "\n## Example\n\n```\nnever closed\n"
    _put(bundle / "tables" / "index.md", f"# T\n\n{_zone('- [Old](old.md)')}\n{tail}")

    update = _by_path(index_bundle(bundle))["tables/index.md"]

    assert update.action == "updated"
    expected = f"# T\n\n{_zone(_ENTRY_A, _ENTRY_B)}\n{tail}"
    assert _raw(bundle / "tables" / "index.md") == expected.encode()
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_comments_in_an_example_block_are_not_a_zone(tmp_path: Path) -> None:
    """Comments shown in a fenced block, or with other text on their line, do not count."""
    bundle = _tables_bundle(tmp_path)
    old = f"# T\n\n```\n{_zone()}\n```\n\nSee {_ZONE_START} and {_ZONE_END} inline.\n"
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert (
        _raw(bundle / "tables" / "index.md")
        == (old + "\n" + _zone(_ENTRY_A, _ENTRY_B) + "\n").encode()
    )
    _assert_stable(bundle)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
def test_index_bundle_keeps_the_frontmatter_of_a_subfolder_index(tmp_path: Path) -> None:
    """Frontmatter outside the root is text outside the zone."""
    bundle = _tables_bundle(tmp_path)
    old = "---\nnote: kept\n---\n\n# Tables\n\nText.\n"
    _put(bundle / "tables" / "index.md", old)

    index_bundle(bundle)

    assert _raw(bundle / "tables" / "index.md").startswith(old.encode())


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
# @tests_req SwRS-OKFSCHEMA-CORE-004#S6
@Parametrization.autodetect_parameters()
@Parametrization.case(name="ai_llm", example="ai-llm-knowledge-base")
@Parametrization.case(name="okfkb_hw", example="okfkb-hw-knowledge-base")
def test_shipped_examples_hold_one_zone_each_and_are_stable(tmp_path: Path, example: str) -> None:
    """The indexes of the shipped examples hold one zone and no list outside it."""
    bundle = tmp_path / "bundle"
    shutil.copytree(Path(__file__).parent.parent / "examples" / example, bundle)

    updates = index_bundle(bundle)

    assert {update.action for update in updates} == {"unchanged"}
    for path in bundle.rglob("index.md"):
        text = path.read_text(encoding="utf-8")
        before, _start, rest = text.partition(_ZONE_START)
        _zone_body, _end, after = rest.partition(_ZONE_END)
        assert text.count(_ZONE_START) == text.count(_ZONE_END) == 1, path
        outside = (before + after).splitlines()
        assert not any(line.startswith(("- ", "* ")) for line in outside), path


# ---------------------------------------------------------------------------
# search_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_search_bundle_finds_by_title_substring() -> None:
    """Finds concepts by title substring (case-insensitive)."""
    results = search_bundle(VALID_BUNDLE, "concept")
    assert isinstance(results, list)
    assert len(results) > 0
    for result in results:
        assert isinstance(result, SearchResult)


def test_search_bundle_finds_by_tag_substring(tmp_path: Path) -> None:
    """Finds concepts by tag substring."""
    bundle = tmp_path / "bundle"
    shutil.copytree(VALID_BUNDLE, bundle)
    # Add a concept with tags
    concept = bundle / "tagged.md"
    concept.write_text(
        "---\ntitle: Tagged Concept\ntype: concept\ntags: [python, cli]\n---\n\n# Tagged\n",
        encoding="utf-8",
    )
    results = search_bundle(bundle, "python")
    assert any(r.title == "Tagged Concept" for r in results)


def test_search_bundle_empty_list_for_non_matching() -> None:
    """Returns empty list when no concepts match."""
    results = search_bundle(VALID_BUNDLE, "xyznonexistent")
    assert results == []


def test_search_bundle_case_insensitive() -> None:
    """Search is case-insensitive."""
    results_lower = search_bundle(VALID_BUNDLE, "concept")
    results_upper = search_bundle(VALID_BUNDLE, "CONCEPT")
    assert len(results_lower) == len(results_upper)


# @tests_req SwRS-OKFSCHEMA-CORE-005#S2
def test_search_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        search_bundle(VALID_BUNDLE / "does-not-exist", "query")


def test_search_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        search_bundle(VALID_BUNDLE / "subdir" / "concept-a.md", "query")


def test_search_bundle_skips_reserved_files(tmp_path: Path) -> None:
    """Reserved files (index.md, log.md) are not searched."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text(
        "---\ntitle: Index\ntype: index\n---\n\n# Index\n",
        encoding="utf-8",
    )
    (bundle / "concept.md").write_text(
        "---\ntitle: Concept\ntype: concept\n---\n\n# Concept\n",
        encoding="utf-8",
    )
    results = search_bundle(bundle, "concept")
    # Should only find concept.md, not index.md
    assert len(results) == 1
    assert results[0].path == "concept.md"


def test_search_bundle_skips_no_frontmatter(tmp_path: Path) -> None:
    """Files without frontmatter are skipped in search."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "no-fm.md").write_text("# No FM\n\nBody.\n", encoding="utf-8")
    results = search_bundle(bundle, "no")
    assert results == []


def test_search_bundle_skips_unparseable_frontmatter(tmp_path: Path) -> None:
    """Files with unparseable frontmatter are skipped in search."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "bad.md").write_text("---\n: bad yaml\n---\n\n# Bad\n", encoding="utf-8")
    results = search_bundle(bundle, "bad")
    assert results == []


# ---------------------------------------------------------------------------
# graph_bundle
# ---------------------------------------------------------------------------


def test_graph_bundle_returns_adjacency_dict() -> None:
    """Returns dict mapping concept paths to linked concepts."""
    graph = graph_bundle(VALID_BUNDLE)
    assert isinstance(graph, dict)


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_graph_bundle_cross_linked_concepts(tmp_path: Path) -> None:
    """Correctly maps cross-linked concepts."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\nLink to [B](b.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntitle: B\ntype: concept\n---\n\n# B\n\nLink to [A](a.md)\n",
        encoding="utf-8",
    )
    graph = graph_bundle(bundle)
    assert "a.md" in graph
    assert "b.md" in graph["a.md"]
    assert "a.md" in graph["b.md"]


def test_graph_bundle_skips_external_links(tmp_path: Path) -> None:
    """External URLs are not included in the graph."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[External](https://example.com)\n",
        encoding="utf-8",
    )
    graph = graph_bundle(bundle)
    assert graph == {} or "https://example.com" not in str(graph)


def test_graph_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        graph_bundle(VALID_BUNDLE / "does-not-exist")


def test_graph_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        graph_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_graph_bundle_skips_reserved_files(tmp_path: Path) -> None:
    """Reserved files are not included in the graph."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text(
        "---\ntitle: Index\ntype: index\n---\n\n# Index\n\n[Link](concept.md)\n",
        encoding="utf-8",
    )
    (bundle / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n", encoding="utf-8"
    )
    graph = graph_bundle(bundle)
    assert "index.md" not in graph


def test_graph_bundle_self_link_excluded(tmp_path: Path) -> None:
    """Links to self are not included in graph."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[Self](a.md)\n",
        encoding="utf-8",
    )
    graph = graph_bundle(bundle)
    assert "a.md" not in graph or "a.md" not in graph.get("a.md", [])


def test_graph_bundle_link_outside_bundle_excluded(tmp_path: Path) -> None:
    """Links outside the bundle are not included."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[Outside](/outside.md)\n",
        encoding="utf-8",
    )
    graph = graph_bundle(bundle)
    assert graph == {} or "/outside.md" not in str(graph)


# ---------------------------------------------------------------------------
# backlinks_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_backlinks_bundle_returns_backlink_results(tmp_path: Path) -> None:
    """Returns BacklinkResult records for linked concepts."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\nLink to [B](b.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntitle: B\ntype: concept\n---\n\n# B\n\nLink to [A](a.md)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["a.md"])
    assert len(results) == 1
    assert isinstance(results[0], BacklinkResult)
    assert results[0].target == "a.md"
    assert results[0].source == "b.md"


def test_backlinks_bundle_multiple_targets(tmp_path: Path) -> None:
    """Can query backlinks for multiple targets at once."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\nLink to [B](b.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntitle: B\ntype: concept\n---\n\n# B\n\nLink to [A](a.md)\n",
        encoding="utf-8",
    )
    (bundle / "c.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n\nLink to [A](a.md) and [B](b.md)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["a.md", "b.md"])
    assert len(results) == 4
    targets = [r.target for r in results]
    assert targets.count("a.md") == 2  # b.md and c.md
    assert targets.count("b.md") == 2  # a.md and c.md


def test_backlinks_bundle_no_backlinks_returns_empty(tmp_path: Path) -> None:
    """Returns empty list when no backlinks exist."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["a.md"])
    assert results == []


def test_backlinks_bundle_skips_external_links(tmp_path: Path) -> None:
    """External URLs do not produce backlinks."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[External](https://example.com)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["https://example.com"])
    assert results == []


def test_backlinks_bundle_skips_reserved_files(tmp_path: Path) -> None:
    """Reserved files are not included as backlink sources."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text(
        "---\ntitle: Index\ntype: index\n---\n\n# Index\n\n[Link](concept.md)\n",
        encoding="utf-8",
    )
    (bundle / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n", encoding="utf-8"
    )
    results = backlinks_bundle(bundle, ["concept.md"])
    assert results == []


def test_backlinks_bundle_self_link_excluded(tmp_path: Path) -> None:
    """Links to self do not produce backlinks."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[Self](a.md)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["a.md"])
    assert results == []


def test_backlinks_bundle_link_outside_bundle_excluded(tmp_path: Path) -> None:
    """Links outside the bundle do not produce backlinks."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[Outside](/outside.md)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["/outside.md"])
    assert results == []


def test_backlinks_bundle_sorted_by_target_then_source(tmp_path: Path) -> None:
    """Results are sorted by (target, source)."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\nLink to [C](c.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntitle: B\ntype: concept\n---\n\n# B\n\nLink to [C](c.md)\n",
        encoding="utf-8",
    )
    results = backlinks_bundle(bundle, ["c.md"])
    assert len(results) == 2
    assert results[0].source == "a.md"
    assert results[1].source == "b.md"


def test_backlinks_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        backlinks_bundle(VALID_BUNDLE / "does-not-exist", ["a.md"])


def test_backlinks_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        backlinks_bundle(VALID_BUNDLE / "subdir" / "concept-a.md", ["a.md"])


# ---------------------------------------------------------------------------
# stats_bundle
# ---------------------------------------------------------------------------


def test_stats_bundle_returns_bundle_stats() -> None:
    """Returns BundleStats with correct metrics."""
    stats = stats_bundle(VALID_BUNDLE)
    assert isinstance(stats, BundleStats)
    assert stats.total_concepts >= 0
    assert stats.total_links >= 0
    assert stats.broken_links >= 0
    assert isinstance(stats.types_distribution, dict)
    assert isinstance(stats.tags_distribution, dict)
    assert stats.directories >= 0


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_stats_bundle_counts_concepts_correctly(tmp_path: Path) -> None:
    """Counts total concepts accurately."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntitle: B\ntype: pattern\n---\n\n# B\n",
        encoding="utf-8",
    )
    stats = stats_bundle(bundle)
    assert stats.total_concepts == 2
    assert stats.types_distribution == {"concept": 1, "pattern": 1}


def test_stats_bundle_counts_tags(tmp_path: Path) -> None:
    """Counts tags distribution accurately."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\ntags: [python, cli]\n---\n\n# A\n",
        encoding="utf-8",
    )
    stats = stats_bundle(bundle)
    assert stats.tags_distribution == {"python": 1, "cli": 1}


def test_stats_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    with pytest.raises(FileNotFoundError):
        stats_bundle(VALID_BUNDLE / "does-not-exist")


def test_stats_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    with pytest.raises(NotADirectoryError):
        stats_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_stats_bundle_counts_files_without_frontmatter(tmp_path: Path) -> None:
    """Counts files without frontmatter; they are not concepts."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "no-fm.md").write_text("# No FM\n\nBody.\n", encoding="utf-8")
    stats = stats_bundle(bundle)
    assert stats.total_files == 1
    assert stats.total_concepts == 0
    assert stats.files_without_frontmatter == 1


def test_stats_bundle_counts_reserved_files(tmp_path: Path) -> None:
    """Reserved files count toward total_files but not total_concepts."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.md").write_text("# Index\n", encoding="utf-8")
    (bundle / "concept.md").write_text(
        "---\ntitle: C\ntype: concept\n---\n\n# C\n", encoding="utf-8"
    )
    stats = stats_bundle(bundle)
    assert stats.total_files == 2
    assert stats.total_concepts == 1


def test_stats_bundle_counts_directories(tmp_path: Path) -> None:
    """Counts directories with markdown files."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    subdir = bundle / "subdir"
    subdir.mkdir()
    (subdir / "a.md").write_text("---\ntitle: A\ntype: concept\n---\n\n# A\n", encoding="utf-8")
    (bundle / "b.md").write_text("---\ntitle: B\ntype: concept\n---\n\n# B\n", encoding="utf-8")
    stats = stats_bundle(bundle)
    assert stats.directories == 2  # bundle root + subdir


def test_stats_bundle_counts_broken_links(tmp_path: Path) -> None:
    """Counts broken internal links."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntitle: A\ntype: concept\n---\n\n# A\n\n[Broken](missing.md)\n",
        encoding="utf-8",
    )
    stats = stats_bundle(bundle)
    assert stats.total_links == 1
    assert stats.broken_links == 1


# @tests_req SwRS-OKFSCHEMA-CORE-005#S1
def test_stats_bundle_counts_broken_links_like_w2(tmp_path: Path) -> None:
    """Anchors are ignored and paths decoded, so ``stats`` and W2 agree."""
    bundle = tmp_path / "bundle"
    for name in ("other.md", "my file.md", "café.md"):
        _write(bundle, name, _concept())
    links = (
        "[a](other.md#part) [t](#top) [b](my%20file.md) [c](caf%C3%A9.md#x) "
        "[d](missing.md#part) [e](missing%20x.md)"
    )
    source = _write(bundle, "a.md", _concept(body=links))

    stats = stats_bundle(bundle)

    assert stats.total_links == 6
    assert stats.broken_links == 2
    assert sorted(_broken_link_warnings(bundle)) == [
        f"Broken cross-link 'missing%20x.md' in '{source.resolve()}'{W2_FIX}",
        f"Broken cross-link 'missing.md#part' in '{source.resolve()}'{W2_FIX}",
    ]


def test_stats_bundle_no_tags_means_empty_distribution(tmp_path: Path) -> None:
    """Empty tags_distribution when no tags present."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text("---\ntitle: A\ntype: concept\n---\n\n# A\n", encoding="utf-8")
    stats = stats_bundle(bundle)
    assert stats.tags_distribution == {}


# ---------------------------------------------------------------------------
# lint_bundle
# ---------------------------------------------------------------------------


# @tests_req SwRS-OKFSCHEMA-CORE-003#S1
def test_lint_bundle_api_converts_block_lists(tmp_path: Path) -> None:
    """lint_bundle converts block-style lists to inline."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )
    results = lint_bundle(bundle)
    assert len(results) == 1
    assert results[0].changed is True
    text = (bundle / "concept.md").read_text(encoding="utf-8")
    assert "tags: [a, b]" in text


# @tests_req SwRS-OKFSCHEMA-CORE-003#S2
def test_lint_bundle_api_check_mode(tmp_path: Path) -> None:
    """lint_bundle with check=True does not modify files."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    original = "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n"
    (bundle / "concept.md").write_text(original, encoding="utf-8")
    results = lint_bundle(bundle, check=True)
    assert len(results) == 1
    assert results[0].changed is True
    assert (bundle / "concept.md").read_text(encoding="utf-8") == original


def test_lint_bundle_api_no_changes_when_inline(tmp_path: Path) -> None:
    """lint_bundle returns changed=False when lists are already inline."""
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test\ntags: [a, b]\n---\n\n# Test\n",
        encoding="utf-8",
    )
    results = lint_bundle(bundle)
    assert len(results) == 1
    assert results[0].changed is False


# ---------------------------------------------------------------------------
# update_bundle
# ---------------------------------------------------------------------------


def test_update_bundle_returns_update_result(tmp_path: Path) -> None:
    """update_bundle returns an UpdateResult with index and lint data."""
    from okf_schema.api import UpdateResult, update_bundle

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )
    result = update_bundle(bundle)
    assert isinstance(result, UpdateResult)
    assert len(result.index_updates) >= 1
    assert len(result.lint_results) >= 1
    assert any(r.changed for r in result.lint_results)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S1
def test_update_bundle_creates_index_and_lints(tmp_path: Path) -> None:
    """update_bundle creates index.md and lints frontmatter."""
    from okf_schema.api import update_bundle

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n",
        encoding="utf-8",
    )
    update_bundle(bundle)
    assert (bundle / "index.md").exists()
    text = (bundle / "concept.md").read_text(encoding="utf-8")
    assert "tags: [a, b]" in text


# @tests_req SwRS-OKFSCHEMA-CORE-003#S2
def test_update_bundle_check_mode_no_changes(tmp_path: Path) -> None:
    """update_bundle with check=True does not modify files."""
    from okf_schema.api import update_bundle

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    original = "---\ntype: concept\ntitle: Test\ntags:\n  - a\n  - b\n---\n\n# Test\n"
    (bundle / "concept.md").write_text(original, encoding="utf-8")
    result = update_bundle(bundle, check=True)
    assert (bundle / "concept.md").read_text(encoding="utf-8") == original
    assert result.lint_results[0].changed is True


def test_update_bundle_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    from okf_schema.api import update_bundle

    with pytest.raises(FileNotFoundError):
        update_bundle(VALID_BUNDLE / "does-not-exist")


def test_update_bundle_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    from okf_schema.api import update_bundle

    with pytest.raises(NotADirectoryError):
        update_bundle(VALID_BUNDLE / "subdir" / "concept-a.md")


# ---------------------------------------------------------------------------
# rewrite_superseded_links
# ---------------------------------------------------------------------------


def test_rewrite_superseded_links_no_superseded_docs_returns_empty(tmp_path: Path) -> None:
    """Returns empty lists when no superseded documents exist."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "a.md").write_text(
        "---\ntype: Finding\ntitle: A\nstatus: active\n---\n\n# A\n\n[B](b.md)\n",
        encoding="utf-8",
    )
    (bundle / "b.md").write_text(
        "---\ntype: Finding\ntitle: B\nstatus: active\n---\n\n# B\n",
        encoding="utf-8",
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert rewrites == []
    assert deferred == []


# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_rewrite_superseded_links_rewrites_link_to_superseded_doc(tmp_path: Path) -> None:
    """Rewrites a body link from superseded doc to its replacement."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\ntitle: Source\n---\n\n# Source\n\nSee [Old](old.md).\n",
        encoding="utf-8",
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert len(rewrites) == 1
    assert rewrites[0].source == "source.md"
    assert rewrites[0].old_target == "old.md"
    assert rewrites[0].new_target == "new.md"
    text = (bundle / "source.md").read_text(encoding="utf-8")
    assert "[Old](new.md)" in text
    assert "old.md" not in text


# @tests_req SwRS-OKFSCHEMA-CORE-004#S2
# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_rewrite_superseded_links_a_deprecated_concept_without_superseded_by_is_silent(
    tmp_path: Path,
) -> None:
    """A deprecated concept with no superseded_by is retired: links stay, nothing is reported."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\ntitle: Source\n---\n\nSee [old](old.md).\n", encoding="utf-8"
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert rewrites == []
    assert deferred == []
    assert "[old](old.md)" in (bundle / "source.md").read_text(encoding="utf-8")


# @tests_req SwRS-OKFSCHEMA-CORE-004#S2
def test_rewrite_superseded_links_defers_a_list_and_an_outside_path(tmp_path: Path) -> None:
    """A list, or a path that leaves the bundle, leaves the links and is deferred with a reason."""
    from okf_schema.api import DeferredRewrite, rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "new.md").write_text("---\ntype: Finding\n---\n", encoding="utf-8")
    (bundle / "listed.md").write_text(
        "---\ntype: Finding\nstatus: deprecated\nsuperseded_by: [new.md]\n---\n",
        encoding="utf-8",
    )
    (bundle / "outside.md").write_text(
        "---\ntype: Finding\nstatus: deprecated\nsuperseded_by: ../elsewhere.md\n---\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\n---\n\nSee [a](listed.md) and [b](outside.md).\n",
        encoding="utf-8",
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert rewrites == []
    assert all(isinstance(item, DeferredRewrite) for item in deferred)
    reasons = {item.superseded_doc: item.reason for item in deferred}
    assert reasons["listed.md"] == "superseded_by_is_a_list"
    assert reasons["outside.md"] == "replacement_outside_bundle:../elsewhere.md"
    assert "[a](listed.md) and [b](outside.md)" in (bundle / "source.md").read_text(
        encoding="utf-8"
    )


# @tests_req SwRS-OKFSCHEMA-CORE-004#S2
# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_rewrite_superseded_links_ignores_replaced_by_and_the_old_form(tmp_path: Path) -> None:
    """replaced_by never rewrites a link, and status: superseded with a list is not read."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "new.md").write_text("---\ntype: Finding\n---\n", encoding="utf-8")
    (bundle / "other.md").write_text("---\ntype: Finding\n---\n", encoding="utf-8")
    (bundle / "old.md").write_text(
        "---\ntype: Finding\nstatus: deprecated\nsuperseded_by: /new.md\n"
        "replaced_by: [other]\n---\n",
        encoding="utf-8",
    )
    (bundle / "legacy.md").write_text(
        "---\ntype: Finding\nstatus: superseded\nsuperseded_by: [new.md]\n---\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\n---\n\nSee [o](old.md) and [l](legacy.md).\n", encoding="utf-8"
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert [(r.old_target, r.new_target) for r in rewrites] == [("old.md", "new.md")]
    assert deferred == []
    text = (bundle / "source.md").read_text(encoding="utf-8")
    assert "[o](new.md)" in text and "[l](legacy.md)" in text


# @tests_req SwRS-OKFSCHEMA-CORE-004#S2
def test_rewrite_superseded_links_deferred_when_replacement_missing(tmp_path: Path) -> None:
    """Defers superseded doc when replacement path does not exist."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /nonexistent.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    rewrites, deferred = rewrite_superseded_links(bundle)
    assert rewrites == []
    assert len(deferred) == 1
    assert "replacement_not_found" in deferred[0].reason


# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_rewrite_superseded_links_check_mode_does_not_modify_files(tmp_path: Path) -> None:
    """check=True reports rewrites without modifying files."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    original = "---\ntype: Finding\ntitle: Source\n---\n\n# Source\n\nSee [Old](old.md).\n"
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(original, encoding="utf-8")
    rewrites, _ = rewrite_superseded_links(bundle, check=True)
    assert len(rewrites) == 1
    assert (bundle / "source.md").read_text(encoding="utf-8") == original


# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_rewrite_superseded_links_rewrites_link_in_subdirectory(tmp_path: Path) -> None:
    """Computes correct relative path for cross-directory links."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    findings = bundle / "findings"
    findings.mkdir()
    concepts = bundle / "concepts"
    concepts.mkdir()
    (findings / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /findings/new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (findings / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (concepts / "concept.md").write_text(
        "---\ntype: Concept\ntitle: Concept\n---\n\n# Concept\n\nSee [Old](../findings/old.md).\n",
        encoding="utf-8",
    )
    rewrites, _ = rewrite_superseded_links(bundle)
    assert len(rewrites) == 1
    text = (concepts / "concept.md").read_text(encoding="utf-8")
    assert "../findings/new.md" in text
    assert "../findings/old.md" not in text


def test_rewrite_superseded_links_nonexistent_path_raises() -> None:
    """Raises FileNotFoundError for nonexistent bundle path."""
    from okf_schema.api import rewrite_superseded_links

    with pytest.raises(FileNotFoundError):
        rewrite_superseded_links(VALID_BUNDLE / "does-not-exist")


def test_rewrite_superseded_links_not_a_directory_raises() -> None:
    """Raises NotADirectoryError when path is a file."""
    from okf_schema.api import rewrite_superseded_links

    with pytest.raises(NotADirectoryError):
        rewrite_superseded_links(VALID_BUNDLE / "subdir" / "concept-a.md")


def test_update_bundle_superseded_update_result_includes_rewrite_fields(tmp_path: Path) -> None:
    """UpdateResult has superseded_rewrites and deferred_rewrites fields."""
    from okf_schema.api import UpdateResult, update_bundle

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "concept.md").write_text(
        "---\ntype: Concept\ntitle: C\n---\n\n# C\n",
        encoding="utf-8",
    )
    result = update_bundle(bundle)
    assert isinstance(result, UpdateResult)
    assert hasattr(result, "superseded_rewrites")
    assert hasattr(result, "deferred_rewrites")
    assert isinstance(result.superseded_rewrites, list)
    assert isinstance(result.deferred_rewrites, list)


# @tests_req SwRS-OKFSCHEMA-CORE-004#S4
def test_update_bundle_superseded_update_rewrites_superseded_then_lints(tmp_path: Path) -> None:
    """update_bundle rewrites superseded links before linting."""
    from okf_schema.api import update_bundle

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\ntitle: Source\n---\n\n# Source\n\nSee [Old](old.md).\n",
        encoding="utf-8",
    )
    result = update_bundle(bundle)
    assert len(result.superseded_rewrites) == 1
    assert result.deferred_rewrites == []
    text = (bundle / "source.md").read_text(encoding="utf-8")
    assert "[Old](new.md)" in text


def test_update_bundle_superseded_rewrite_skips_reserved_files_as_source(tmp_path: Path) -> None:
    """Reserved files (index.md) are not processed as link sources."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (bundle / "index.md").write_text(
        "# Index\n\n[Old](old.md)\n",
        encoding="utf-8",
    )
    rewrites, _ = rewrite_superseded_links(bundle)
    # index.md should not have been processed as a source
    assert all(r.source != "index.md" for r in rewrites)
    index_text = (bundle / "index.md").read_text(encoding="utf-8")
    assert "old.md" in index_text  # unchanged


def test_update_bundle_superseded_rewrite_source_without_frontmatter(tmp_path: Path) -> None:
    """Source docs without frontmatter have their body links rewritten."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    # Source doc with no frontmatter but has a link
    (bundle / "source.md").write_text(
        "# Source\n\nSee [Old](old.md).\n",
        encoding="utf-8",
    )
    rewrites, _ = rewrite_superseded_links(bundle)
    assert len(rewrites) == 1
    text = (bundle / "source.md").read_text(encoding="utf-8")
    assert "[Old](new.md)" in text


def test_update_bundle_superseded_rewrite_body_with_non_matching_links(tmp_path: Path) -> None:
    """Non-superseded links in body are preserved unchanged."""
    from okf_schema.api import rewrite_superseded_links

    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "old.md").write_text(
        "---\ntype: Finding\ntitle: Old\nstatus: deprecated\n"
        "superseded_by: /new.md\n---\n\n# Old\n",
        encoding="utf-8",
    )
    (bundle / "new.md").write_text(
        "---\ntype: Finding\ntitle: New\nstatus: active\n---\n\n# New\n",
        encoding="utf-8",
    )
    (bundle / "other.md").write_text(
        "---\ntype: Finding\ntitle: Other\nstatus: active\n---\n\n# Other\n",
        encoding="utf-8",
    )
    (bundle / "source.md").write_text(
        "---\ntype: Finding\ntitle: Source\n---\n\n# Source\n"
        "\n[Old](old.md) and [Other](other.md).\n",
        encoding="utf-8",
    )
    rewrites, _ = rewrite_superseded_links(bundle)
    assert len(rewrites) == 1
    assert rewrites[0].old_target == "old.md"
    text = (bundle / "source.md").read_text(encoding="utf-8")
    assert "[Old](new.md)" in text
    assert "[Other](other.md)" in text  # preserved


# @tests_req SwRS-OKFSCHEMA-CORE-008#S1
# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
def test_validate_bundle_reports_schema_load_diagnostics(tmp_path: Path) -> None:
    """validate_bundle surfaces I1 in ``infos`` and W17 in ``warnings`` with the file path."""
    schema_dir = tmp_path / "schemas"
    schema_dir.mkdir()
    (schema_dir / "empty.schema.yaml").write_text("")
    (schema_dir / "broken.schema.json").write_text("{")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    report = validate_bundle(bundle, schema_db=schema_dir)
    assert [(f.code, f.path) for f in report.infos] == [("I1", schema_dir / "empty.schema.yaml")]
    assert [(f.code, f.path) for f in report.warnings] == [
        ("W17", schema_dir / "broken.schema.json")
    ]
    assert report.is_conformant


# @tests_req SwRS-OKFSCHEMA-CORE-008#S1
# @tests_req SwRS-OKFSCHEMA-CORE-008#S2
def test_validate_markdown_files_reports_schema_load_diagnostics(tmp_path: Path) -> None:
    """validate_markdown_files surfaces the same diagnostics."""
    schema_dir = tmp_path / "schemas"
    schema_dir.mkdir()
    (schema_dir / "empty.schema.json5").write_text("")
    (schema_dir / "list.schema.yaml").write_text("- a\n")
    doc = tmp_path / "doc.md"
    doc.write_text("---\ntype: x\ntitle: T\ndescription: d\n---\n")
    report = validate_markdown_files(str(doc), schemas_dir=schema_dir)
    assert [f.code for f in report.infos] == ["I1"]
    assert [f.code for f in report.warnings if f.code == "W17"] == ["W17"]


# ---------------------------------------------------------------------------
# index_bundle: the entries follow the concepts and the introductions
# ---------------------------------------------------------------------------


def _described(description: str | None, concept_type: str = "table") -> str:
    """Return a concept whose frontmatter holds *description* as one plain value."""
    lines = ["---", f"type: {concept_type}", "title: A"]
    if description is not None:
        lines.append(f"description: {description}")
    return "\n".join([*lines, "---", "", "# A", ""])


def _entries(path: Path) -> list[str]:
    """Return the list entries of the file, whole lines."""
    return [line for line in _lines(path) if line.startswith(("- ", "* "))]


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
def test_index_bundle_refreshes_a_changed_description(tmp_path: Path) -> None:
    """The reported case: the new description reaches the entry, then the run is stable."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", _described("first"))
    index_bundle(bundle)
    assert _entries(bundle / "index.md") == ["- [A](a.md) — first  [table]"]

    _write(bundle, "a.md", _described("second"))
    updates = index_bundle(bundle)

    assert [(u.path, u.action) for u in updates] == [("index.md", "updated")]
    assert _entries(bundle / "index.md") == ["- [A](a.md) — second  [table]"]
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
def test_index_bundle_refreshes_a_changed_introduction(tmp_path: Path) -> None:
    """A new introduction reaches the entry of the root index and of a nested parent."""
    bundle = tmp_path / "bundle"
    _write(bundle, "sub/a.md", _described("x"))
    _write(bundle, "sub/index.md", "# sub\n\nIntro one.\n\n- [A](a.md)\n")
    _write(bundle, "p/m.md", _described("m"))
    _write(bundle, "p/q/b.md", _described("y"))
    _write(bundle, "p/q/index.md", "# q\n\nNested one.\n\n- [B](b.md)\n")
    index_bundle(bundle)
    assert "- [sub](./sub/) — Intro one." in _entries(bundle / "index.md")
    assert "- [q](./q/) — Nested one." in _entries(bundle / "p" / "index.md")

    _write(bundle, "sub/index.md", "# sub\n\nIntro two.\n\n- [A](a.md)\n")
    _write(bundle, "p/q/index.md", "# q\n\nNested two.\n\n- [B](b.md)\n")
    updates = index_bundle(bundle)

    assert "- [sub](./sub/) — Intro two." in _entries(bundle / "index.md")
    assert "- [q](./q/) — Nested two." in _entries(bundle / "p" / "index.md")
    actions = {u.path: u.action for u in updates}
    assert actions["index.md"] == "updated"
    assert actions["p/index.md"] == "updated"
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="bare_slash", link="tables/")
@Parametrization.case(name="dot_slash", link="./tables/")
@Parametrization.case(name="dot_slash_only", link="./tables")
def test_index_bundle_replaces_text_edited_in_the_zone(tmp_path: Path, link: str) -> None:
    """Words written by hand in an entry of the zone are replaced, whatever the link."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", _described("Orders, one row per order."))
    _write(bundle, "tables/c.md", _concept("table"))
    _write(bundle, "tables/index.md", "# tables\n\nTables of the sales domain.\n\n- [C](c.md)\n")
    _write(
        bundle,
        "index.md",
        _in_zone("- [A](a.md) — my own words  [table]", f"- [tables]({link}) — Old introduction."),
    )

    index_bundle(bundle)

    assert _entries(bundle / "index.md") == [
        "- [A](a.md) — Orders, one row per order.  [table]",
        "- [tables](./tables/) — Tables of the sales domain.",
    ]
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
def test_index_bundle_leaves_the_text_outside_the_zone_and_refreshes_the_zone(
    tmp_path: Path,
) -> None:
    """Own links around the zone stay as written; the zone shows the frontmatter's text."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", _described("Orders, one row per order."))
    _write(bundle, "tables/c.md", _concept("table"))
    _write(bundle, "tables/index.md", "# tables\n\nTables of the sales domain.\n\n- [C](c.md)\n")
    before = "# Mine\n\n* [A](./a.md) - mine\n* [tables](tables/) - my tables\n\n"
    after = "\n## Notes\n\n* [A](a.md) - also mine\n* [tables](./tables) - again mine\n"
    zone = _in_zone("- [A](a.md) — old  [table]", "- [tables](./tables/) — old").split("\n", 2)[2]
    _write(bundle, "index.md", before + zone.removesuffix("\n") + after)

    index_bundle(bundle)

    text = (bundle / "index.md").read_text(encoding="utf-8")
    assert text.startswith(before + _ZONE_START)
    assert text.endswith(_ZONE_END + after)
    assert "- [A](a.md) — Orders, one row per order.  [table]" in text
    assert "- [tables](./tables/) — Tables of the sales domain." in text
    assert "old" not in text
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="description_missing", frontmatter=None)
@Parametrization.case(name="description_empty", frontmatter="''")
def test_index_bundle_writes_no_description_when_the_concept_has_none(
    tmp_path: Path, frontmatter: str | None
) -> None:
    """Words in the zone, or left from a removed description, go away."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", _described(frontmatter))
    _write(bundle, "index.md", _in_zone("- [A](a.md) — left over words  [table]"))

    index_bundle(bundle)

    assert _entries(bundle / "index.md") == ["- [A](a.md)  [table]"]
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
def test_index_bundle_drops_a_description_removed_since_the_last_run(tmp_path: Path) -> None:
    """A description deleted from the concept leaves the entry at the next run."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", _described("first"))
    index_bundle(bundle)

    _write(bundle, "a.md", _described(None))
    index_bundle(bundle)

    assert _entries(bundle / "index.md") == ["- [A](a.md)  [table]"]


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(name="introduction_missing", intro=None)
@Parametrization.case(name="introduction_removed", intro="# sub\n\n- [C](c.md)\n")
def test_index_bundle_gives_the_generic_sentence_without_an_introduction(
    tmp_path: Path, intro: str | None
) -> None:
    """Words in the zone are replaced by the generic sentence when there is no introduction."""
    bundle = tmp_path / "bundle"
    _write(bundle, "sub/c.md", _concept("table"))
    if intro is not None:
        _write(bundle, "sub/index.md", intro)
    _write(bundle, "index.md", _in_zone("- [sub](./sub/) — my own words"))

    index_bundle(bundle)

    generic = "Auto-generated index for concepts in `sub`."
    assert _entries(bundle / "index.md") == [f"- [sub](./sub/) — {generic}"]


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="trailing_brackets",
    frontmatter="description: Work in progress [draft]",
    text="Work in progress [draft]",
)
@Parametrization.case(
    name="with_a_link",
    frontmatter="description: See [the guide](guide.md) first",
    text="See [the guide](guide.md) first",
)
@Parametrization.case(
    name="longer_than_120",
    frontmatter="description: " + " ".join(["word"] * 40),
    text=" ".join(["word"] * 40),
)
@Parametrization.case(
    name="literal_block_with_a_blank_line",
    frontmatter="description: |\n  Orders of the day.\n\n  One row per order.",
    text="Orders of the day. One row per order.",
)
@Parametrization.case(
    name="folded_block_with_two_paragraphs",
    frontmatter="description: >\n  Orders of the day.\n\n  One row per order.",
    text="Orders of the day.\nOne row per order.".replace("\n", " "),
)
@Parametrization.case(
    name="line_equal_to_the_zone_end",
    frontmatter=f"description: |\n  Before.\n  {_ZONE_END}\n  After.",
    text=f"Before. {_ZONE_END} After.",
)
def test_index_bundle_writes_the_whole_description_on_one_line(
    tmp_path: Path, frontmatter: str, text: str
) -> None:
    """Each description gives one whole entry line, and a second run changes nothing."""
    bundle = tmp_path / "bundle"
    _write(bundle, "a.md", f"---\ntype: table\ntitle: A\n{frontmatter}\n---\n\n# A\n")

    index_bundle(bundle)

    assert _entries(bundle / "index.md") == [f"- [A](a.md) — {text}  [table]"]
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
def test_index_bundle_schema_summary_comes_before_the_introduction(tmp_path: Path) -> None:
    """A schema summary wins; a schema without summary or description gives the introduction."""
    bundle = tmp_path / "bundle"
    _write(bundle, "_schema/t.schema.json", '{"title": "T", "x-okf-summary": "Schema words."}')
    _write(bundle, "_schema/u.schema.json", '{"title": "U"}')
    _write(bundle, "withsummary/c.md", _concept("t"))
    _write(bundle, "withsummary/index.md", "# w\n\nIntroduction.\n\n- [C](c.md)\n")
    _write(bundle, "nosummary/c.md", _concept("u"))
    _write(bundle, "nosummary/index.md", "# n\n\nIntroduction of n.\n\n- [C](c.md)\n")

    index_bundle(bundle)

    assert _entries(bundle / "index.md") == [
        "- [nosummary](./nosummary/) — Introduction of n.",
        "- [withsummary](./withsummary/) — Schema words.",
    ]
    assert _actions(bundle) == {"unchanged"}


# @tests_req SwRS-OKFSCHEMA-CORE-004#S7
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="generic_sentence", written="Auto-generated index for concepts in `api`."
)
@Parametrization.case(name="damaged_link", written="[Health Check](health-check.md)")
@Parametrization.case(name="close_to_generic", written="Auto-generated index for concepts in `api`")
@Parametrization.case(name="valid_link", written="[Readme](README.md) here")
@Parametrization.case(name="type_like_tag", written="Endpoints of the service  [API Endpoint]")
def test_index_bundle_replaces_every_written_subdirectory_summary(
    tmp_path: Path, written: str
) -> None:
    """Whatever the summary already written, the introduction takes its place."""
    bundle = _api_bundle(tmp_path, "# api\n\nHealth endpoints.\n\n- [H](health-check.md)\n")
    _write(bundle, "README.md", _concept())
    _write(bundle, "index.md", _in_zone(f"- [api](./api/) — {written}"))

    index_bundle(bundle)

    assert "- [api](./api/) — Health endpoints." in _entries(bundle / "index.md")
    assert _broken_link_warnings(bundle) == []
    assert _actions(bundle) == {"unchanged"}
