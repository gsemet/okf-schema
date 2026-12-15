"""Tests for OKF 0.2 validation and API features."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from parametrization import Parametrization

from okf_schema._internal.models import Report
from okf_schema.validator import (
    _derive_trust_tier,
    _is_stale,
    _parse_stale_after,
    _validate_okf2_generated,
    _validate_okf2_lifecycle,
    _validate_okf2_sources,
    _validate_okf2_verified,
    validate_concept,
    validate_markdown_files,
)

# ---------------------------------------------------------------------------
# _derive_trust_tier
# ---------------------------------------------------------------------------


def test_derive_trust_tier_no_verified_returns_unverified() -> None:
    assert _derive_trust_tier({}) == "unverified"


def test_derive_trust_tier_empty_verified_list_returns_unverified() -> None:
    assert _derive_trust_tier({"verified": []}) == "unverified"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
def test_derive_trust_tier_human_actor_returns_human_reviewed() -> None:
    fm = {"verified": [{"by": "human:alice", "at": "2026-01-01"}]}
    assert _derive_trust_tier(fm) == "human-reviewed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
def test_derive_trust_tier_bot_actor_returns_machine_confirmed() -> None:
    fm = {"verified": [{"by": "bot:ci", "at": "2026-01-01"}]}
    assert _derive_trust_tier(fm) == "machine-confirmed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
def test_derive_trust_tier_unrecognized_actor_returns_machine_confirmed() -> None:
    fm = {"verified": [{"by": "Alice", "at": "2026-01-01"}]}
    assert _derive_trust_tier(fm) == "machine-confirmed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(
    name="producer_version", by="reference_agent/gemini-2.5-pro", expected="machine-confirmed"
)
@Parametrization.case(name="process", by="process:finance-nightly", expected="machine-confirmed")
@Parametrization.case(name="other_prefix", by="bot:okf-schema", expected="machine-confirmed")
@Parametrization.case(
    name="dotted_producer", by="langchain.agents/0.3", expected="machine-confirmed"
)
@Parametrization.case(name="unrecognized", by="alice", expected="machine-confirmed")
@Parametrization.case(name="human_without_id", by="human:", expected="machine-confirmed")
@Parametrization.case(name="human", by="human:ahormati", expected="human-reviewed")
@Parametrization.case(name="not_a_string", by=42, expected="unverified")
@Parametrization.case(name="empty", by="", expected="unverified")
def test_derive_trust_tier_actor_forms(by: object, expected: str) -> None:
    fm = {"verified": [{"by": by, "at": "2026-01-01"}]}
    assert _derive_trust_tier(fm) == expected


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
def test_derive_trust_tier_bare_mapping_producer_version_returns_machine_confirmed() -> None:
    fm = {"verified": {"by": "reference_agent/gemini-2.5-pro", "at": "2026-01-01"}}
    assert _derive_trust_tier(fm) == "machine-confirmed"


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
def test_derive_trust_tier_producer_version_and_human_returns_human_reviewed() -> None:
    fm = {
        "verified": [
            {"by": "reference_agent/gemini-2.5-pro", "at": "2026-01-01"},
            {"by": "human:alice", "at": "2026-01-01"},
        ]
    }
    assert _derive_trust_tier(fm) == "human-reviewed"


def test_derive_trust_tier_bare_mapping_normalized_to_list() -> None:
    fm = {"verified": {"by": "human:bob", "at": "2026-01-01"}}
    assert _derive_trust_tier(fm) == "human-reviewed"


def test_derive_trust_tier_mixed_machine_and_human_returns_human_reviewed() -> None:
    fm = {
        "verified": [
            {"by": "bot:ci", "at": "2026-01-01"},
            {"by": "human:alice", "at": "2026-01-01"},
        ]
    }
    assert _derive_trust_tier(fm) == "human-reviewed"


def test_derive_trust_tier_non_dict_entry_skipped() -> None:
    fm = {"verified": ["not-a-dict"]}
    assert _derive_trust_tier(fm) == "unverified"


def test_derive_trust_tier_verified_not_list_or_dict_returns_unverified() -> None:
    fm = {"verified": "invalid"}
    assert _derive_trust_tier(fm) == "unverified"


def test_derive_trust_tier_entry_without_by_skipped() -> None:
    fm = {"verified": [{"at": "2026-01-01"}]}
    assert _derive_trust_tier(fm) == "unverified"


def test_derive_trust_tier_machine_only_returns_machine_confirmed() -> None:
    fm = {
        "verified": [
            {"by": "bot:ci", "at": "2026-01-01"},
            {"by": "tool:scanner", "at": "2026-01-01"},
        ]
    }
    assert _derive_trust_tier(fm) == "machine-confirmed"


# ---------------------------------------------------------------------------
# _is_stale
# ---------------------------------------------------------------------------


def test_is_stale_no_stale_after_returns_false() -> None:
    assert _is_stale({}) is False


def test_is_stale_future_date_returns_false() -> None:
    assert _is_stale({"stale_after": "2099-12-31"}) is False


# @tests_req SwRS-OKFSCHEMA-CORE-006#S1
# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
def test_is_stale_past_date_returns_true() -> None:
    assert _is_stale({"stale_after": "2000-01-01"}) is True


def test_is_stale_invalid_date_format_returns_false() -> None:
    assert _is_stale({"stale_after": "not-a-date"}) is False


def test_is_stale_value_error_returns_false() -> None:
    # Non-ISO date that matches regex but fails fromisoformat
    assert _is_stale({"stale_after": "2026-99-99"}) is False


# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
@Parametrization.autodetect_parameters()
@Parametrization.case(name="past_z", value="2026-01-01T00:00:00Z", expected=True)
@Parametrization.case(name="past_lowercase_z", value="2026-01-01t00:00:00z", expected=True)
@Parametrization.case(name="past_offset", value="2026-01-01T00:00:00+02:00", expected=True)
@Parametrization.case(name="past_fraction", value="2026-01-01T00:00:00.5Z", expected=True)
@Parametrization.case(name="past_space_separator", value="2026-01-01 00:00:00+00:00", expected=True)
@Parametrization.case(name="future_z", value="2099-12-31T00:00:00Z", expected=False)
@Parametrization.case(name="future_offset", value="2099-12-31T00:00:00-05:00", expected=False)
@Parametrization.case(name="past_date_object", value=date(2000, 1, 1), expected=True)
@Parametrization.case(name="future_date_object", value=date(2099, 1, 1), expected=False)
@Parametrization.case(
    name="past_aware_datetime_object",
    value=datetime(2000, 1, 1, tzinfo=timezone.utc),
    expected=True,
)
@Parametrization.case(
    name="future_aware_datetime_object",
    value=datetime(2099, 1, 1, tzinfo=timezone.utc),
    expected=False,
)
@Parametrization.case(name="naive_string_not_guessed", value="2000-01-01T00:00:00", expected=False)
@Parametrization.case(name="naive_datetime_object", value=datetime(2000, 1, 1), expected=False)
def test_is_stale_datetime_forms(value: object, expected: bool) -> None:
    assert _is_stale({"stale_after": value}) is expected


# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
def test_is_stale_compares_instants_across_offsets() -> None:
    """The same wall-clock time is a different instant in each offset."""
    soon = datetime.now(timezone.utc) + timedelta(hours=1)
    ahead = soon.astimezone(timezone(timedelta(hours=14)))
    behind = (datetime.now(timezone.utc) - timedelta(hours=1)).astimezone(
        timezone(timedelta(hours=-12))
    )
    assert _is_stale({"stale_after": ahead.isoformat()}) is False
    assert _is_stale({"stale_after": behind.isoformat()}) is True


# @tests_req SwRS-OKFSCHEMA-CORE-006#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="word", value="not-a-date")
@Parametrization.case(name="bad_calendar_date", value="2026-99-99")
@Parametrization.case(name="naive_datetime", value="2026-01-01T00:00:00")
@Parametrization.case(name="number", value=20260101)
@Parametrization.case(name="boolean", value=True)
@Parametrization.case(name="list", value=["2026-01-01"])
def test_parse_stale_after_rejects_unusable_values(value: object) -> None:
    assert _parse_stale_after(value) is None


# ---------------------------------------------------------------------------
# _validate_okf2_generated
# ---------------------------------------------------------------------------


def test_validate_okf2_generated_no_generated_no_timestamp_no_finding(tmp_path: Path) -> None:
    """No generated or timestamp → no E7/W8 (W3 handles missing provenance)."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_generated(path, {}, report)
    assert report.errors == []
    assert report.warnings == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S4
def test_validate_okf2_generated_missing_at_is_not_reported_here(tmp_path: Path) -> None:
    """A generated block without `at` is not an error: W3 reports the missing instant."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_generated(path, {"generated": {"by": "bot:ci"}}, report)
    assert report.errors == []
    assert report.warnings == []


def test_validate_okf2_generated_w8_timestamp_present_no_generated(tmp_path: Path) -> None:
    """W8: deprecated `timestamp` field emits W8."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_generated(path, {"timestamp": "2026-01-01"}, report)
    assert any(f.code == "W8" for f in report.warnings)


def test_validate_okf2_generated_valid_generated_no_finding(tmp_path: Path) -> None:
    """No findings when generated.at is present and well-formed."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_generated(
        path, {"generated": {"at": "2026-01-01T00:00:00Z", "by": "bot:ci"}}, report
    )
    assert report.errors == []
    assert report.warnings == []


def test_validate_okf2_generated_generated_non_dict_no_finding(tmp_path: Path) -> None:
    """Non-dict `generated` value emits nothing here (E4 handles schema errors)."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_generated(path, {"generated": "invalid"}, report)
    assert report.errors == []
    assert report.warnings == []


# ---------------------------------------------------------------------------
# _validate_okf2_sources
# ---------------------------------------------------------------------------


def test_validate_okf2_sources_no_sources_no_findings(tmp_path: Path) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_sources(path, {}, "", tmp_path, report)
    assert report.errors == []
    assert report.warnings == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S4
def test_validate_okf2_sources_entry_missing_resource_is_w20(tmp_path: Path) -> None:
    """W20: a sources entry without `resource` is a warning, not an error."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_sources(path, {"sources": [{"id": "ref-1", "title": "X"}]}, "", tmp_path, report)
    assert report.errors == []
    assert [f.code for f in report.warnings] == ["W20"]


def test_validate_okf2_sources_valid_sources_no_e8(tmp_path: Path) -> None:
    """Valid sources entry with resource → no E8."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": [{"resource": "https://example.com/paper.pdf", "id": "ref-1"}]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert not any(f.code == "E8" for f in report.errors)


def test_validate_okf2_sources_w9_citations_heading_in_body(tmp_path: Path) -> None:
    """W9: body `# Citations` section emits W9."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    body = "Some content.\n\n# Citations\n\n- https://example.com\n"
    _validate_okf2_sources(path, {}, body, tmp_path, report)
    assert any(f.code == "W9" for f in report.warnings)


def test_validate_okf2_sources_w12_footnote_no_matching_source(tmp_path: Path) -> None:
    """W12: footnote [^ref-1] with no matching sources[].id."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    body = "This is important.[^ref-1]\n"
    fm = {"sources": [{"resource": "https://example.com/", "id": "other"}]}
    _validate_okf2_sources(path, fm, body, tmp_path, report)
    assert any(f.code == "W12" for f in report.warnings)


def test_validate_okf2_sources_no_w12_when_footnote_matched(tmp_path: Path) -> None:
    """No W12 when footnote matches a sources[].id."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    body = "This is important.[^ref-1]\n"
    fm = {"sources": [{"resource": "https://example.com/", "id": "ref-1"}]}
    _validate_okf2_sources(path, fm, body, tmp_path, report)
    assert not any(f.code == "W12" for f in report.warnings)


def test_validate_okf2_sources_w13_broken_path_resource(tmp_path: Path) -> None:
    """W13: path-form resource that doesn't exist."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": [{"resource": "docs/missing-file.pdf"}]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert any(f.code == "W13" for f in report.warnings)


def test_validate_okf2_sources_no_w13_for_url_resource(tmp_path: Path) -> None:
    """W13 not emitted for URL-form resources."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": [{"resource": "https://example.com/paper.pdf"}]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert not any(f.code == "W13" for f in report.warnings)


def test_validate_okf2_sources_no_w13_for_scope_descriptor(tmp_path: Path) -> None:
    """W13 not emitted for scope descriptors (no path separators or extension)."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": [{"resource": "myproject"}]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert not any(f.code == "W13" for f in report.warnings)


def test_validate_okf2_sources_no_w13_for_existing_path_resource(tmp_path: Path) -> None:
    """W13 not emitted when path-form resource resolves to an existing file."""
    path = tmp_path / "f.md"
    path.touch()
    existing = tmp_path / "existing.pdf"
    existing.write_bytes(b"fake pdf")
    report = Report()
    fm = {"sources": [{"resource": "existing.pdf"}]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert not any(f.code == "W13" for f in report.warnings)


def test_validate_okf2_sources_bare_dict_sources_normalized(tmp_path: Path) -> None:
    """Bare dict `sources` (not list) is treated as single-element list."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": {"resource": "https://example.com/"}}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    assert not any(f.code == "E8" for f in report.errors)


def test_validate_okf2_sources_non_dict_entry_skipped(tmp_path: Path) -> None:
    """Non-dict entries in sources list are skipped without error."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {"sources": ["not-a-dict"]}
    _validate_okf2_sources(path, fm, "", tmp_path, report)
    # No crash, no E8 for non-dict entries
    assert not any(f.code == "E8" for f in report.errors)


def test_validate_okf2_sources_sources_not_list_or_dict(tmp_path: Path) -> None:
    """sources with invalid type (string) is skipped gracefully."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_sources(path, {"sources": "invalid"}, "", tmp_path, report)
    assert report.errors == []


# ---------------------------------------------------------------------------
# _validate_okf2_verified
# ---------------------------------------------------------------------------


def test_validate_okf2_verified_no_verified_no_findings(tmp_path: Path) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {}, report)
    assert report.errors == []
    assert report.warnings == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S4
def test_validate_okf2_verified_missing_by_is_w21(tmp_path: Path) -> None:
    """W21: a verified entry without `by` is a warning, not an error."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": [{"at": "2026-01-01"}]}, report)
    assert report.errors == []
    assert [f.code for f in report.warnings] == ["W21"]


def test_validate_okf2_verified_missing_at_is_w21(tmp_path: Path) -> None:
    """W21: a verified entry without `at` is a warning, not an error."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": [{"by": "human:alice"}]}, report)
    assert report.errors == []
    assert [f.code for f in report.warnings] == ["W21"]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="capitalized_name", by="Alice")
@Parametrization.case(name="bare_name", by="alice")
@Parametrization.case(name="not_a_string", by=42)
@Parametrization.case(name="human_without_id", by="human:")
def test_validate_okf2_verified_w10_malformed_actor(tmp_path: Path, by: object) -> None:
    """W10: verified entry has a `by` value in no OKF 0.2 actor form."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": [{"by": by, "at": "2026-01-01"}]}, report)
    assert [f.code for f in report.warnings] == ["W10"]
    assert report.errors == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
@Parametrization.autodetect_parameters()
@Parametrization.case(name="producer_version", by="reference_agent/gemini-2.5-pro")
@Parametrization.case(name="process", by="process:nightly-check")
@Parametrization.case(name="human", by="human:alice")
@Parametrization.case(name="other_prefix", by="bot:okf-schema")
@Parametrization.case(name="dotted_producer", by="langchain.agents/0.3")
@Parametrization.case(name="dotted_prefix", by="acme.ci:nightly")
def test_validate_okf2_verified_accepts_okf02_actor_forms(tmp_path: Path, by: str) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": [{"by": by, "at": "2026-01-01"}]}, report)
    assert report.errors == []
    assert report.warnings == []


# @tests_req SwRS-OKFSCHEMA-CORE-006#S5
def test_validate_okf2_verified_w10_message_names_entry_index(tmp_path: Path) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    fm = {
        "verified": [
            {"by": "human:alice", "at": "2026-01-01"},
            {"by": "alice", "at": "2026-01-01"},
        ]
    }
    _validate_okf2_verified(path, fm, report)
    messages = [f.message for f in report.warnings if f.code == "W10"]
    assert len(messages) == 1
    assert "verified entry [1] has malformed" in messages[0]
    assert messages[0].endswith("Fix: correct the 'by' value in verified entry [1].")
    assert "{i}" not in messages[0]


def test_validate_okf2_verified_valid_entry_no_findings(tmp_path: Path) -> None:
    """Valid verified entry → no findings."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(
        path,
        {"verified": [{"by": "human:alice", "at": "2026-01-01"}]},
        report,
    )
    assert report.errors == []
    assert report.warnings == []


def test_validate_okf2_verified_bare_dict_verified_normalized(tmp_path: Path) -> None:
    """Bare dict `verified` treated as single-element list."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": {"by": "human:alice", "at": "2026-01-01"}}, report)
    assert report.errors == []
    assert report.warnings == []


def test_validate_okf2_verified_non_dict_entry_skipped(tmp_path: Path) -> None:
    """Non-dict entries in verified list are skipped."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": ["not-a-dict"]}, report)
    assert report.errors == []


def test_validate_okf2_verified_verified_not_list_or_dict(tmp_path: Path) -> None:
    """verified with invalid type is skipped gracefully."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_verified(path, {"verified": "invalid"}, report)
    assert report.errors == []


# ---------------------------------------------------------------------------
# _validate_okf2_lifecycle
# ---------------------------------------------------------------------------


def test_validate_okf2_lifecycle_no_stale_after_no_w11(tmp_path: Path) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, {}, report)
    assert report.warnings == []


def test_validate_okf2_lifecycle_future_stale_after_no_w11(tmp_path: Path) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, {"stale_after": "2099-12-31"}, report)
    assert report.warnings == []


def test_validate_okf2_lifecycle_past_stale_after_emits_w11(tmp_path: Path) -> None:
    """W11: past stale_after date."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, {"stale_after": "2000-01-01"}, report)
    assert any(f.code == "W11" for f in report.warnings)


# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
def test_validate_okf2_lifecycle_past_datetime_stale_after_emits_w11(tmp_path: Path) -> None:
    """W11: past stale_after ISO 8601 datetime with UTC offset."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, {"stale_after": "2026-01-01T00:00:00Z"}, report)
    assert [f.code for f in report.warnings] == ["W11"]


# @tests_req SwRS-OKFSCHEMA-CORE-006#S3
@Parametrization.autodetect_parameters()
@Parametrization.case(name="typo", value="tomorrow")
@Parametrization.case(name="naive_datetime", value="2026-01-01T00:00:00")
@Parametrization.case(name="number", value=2026)
def test_validate_okf2_lifecycle_unparseable_stale_after_emits_w16(
    tmp_path: Path, value: object
) -> None:
    """W16: stale_after present but unusable, so the staleness check is not silently disabled."""
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, {"stale_after": value}, report)
    assert [f.code for f in report.warnings] == ["W16"]


@Parametrization.autodetect_parameters()
@Parametrization.case(name="absent", frontmatter={})
@Parametrization.case(name="null", frontmatter={"stale_after": None})
@Parametrization.case(name="empty", frontmatter={"stale_after": ""})
@Parametrization.case(name="valid_future", frontmatter={"stale_after": "2099-12-31T00:00:00Z"})
def test_validate_okf2_lifecycle_no_w16(tmp_path: Path, frontmatter: dict) -> None:
    path = tmp_path / "f.md"
    path.touch()
    report = Report()
    _validate_okf2_lifecycle(path, frontmatter, report)
    assert report.warnings == []


# ---------------------------------------------------------------------------
# Integration: validate_concept with OKF 0.2 fields
# ---------------------------------------------------------------------------


def test_validate_concept_okf2_generated_at_satisfies_w3(tmp_path: Path) -> None:
    """generated.at satisfies W3 (no missing-timestamp warning)."""
    path = tmp_path / "concept.md"
    path.write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        'generated:\n  at: "2026-01-01T00:00:00Z"\n  by: bot:test\n---\n'
    )
    report = Report()
    validate_concept(path, report, tmp_path, None)
    assert not any(f.code == "W3" for f in report.warnings)


def test_validate_concept_okf2_timestamp_only_emits_w3_then_w8(tmp_path: Path) -> None:
    """timestamp field satisfies W3 but emits W8 (deprecated)."""
    path = tmp_path / "concept.md"
    path.write_text(
        '---\ntype: concept\ntitle: T\ndescription: D\ntimestamp: "2026-01-01T00:00:00Z"\n---\n'
    )
    report = Report()
    validate_concept(path, report, tmp_path, None)
    # W3 should NOT be present (timestamp satisfies provenance check)
    assert not any(f.code == "W3" for f in report.warnings)
    # W8 should be present (timestamp is deprecated)
    assert any(f.code == "W8" for f in report.warnings)


def test_validate_concept_okf2_neither_generated_nor_timestamp_emits_w3(tmp_path: Path) -> None:
    """Neither generated nor timestamp → W3."""
    path = tmp_path / "concept.md"
    path.write_text("---\ntype: concept\ntitle: T\ndescription: D\n---\n")
    report = Report()
    validate_concept(path, report, tmp_path, None)
    assert any(f.code == "W3" for f in report.warnings)


def test_validate_concept_okf2_generated_missing_at_gives_w3_alone(tmp_path: Path) -> None:
    """A generated block without `at` is W3 only: no error, no W22."""
    path = tmp_path / "concept.md"
    path.write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\ngenerated:\n  by: bot:test\n---\n"
    )
    report = Report()
    validate_concept(path, report, tmp_path, None)
    assert report.errors == []
    assert [f.code for f in report.warnings if f.code in {"W3", "W22"}] == ["W3"]


def test_validate_concept_okf2_stale_concept_emits_w11(tmp_path: Path) -> None:
    """W11: stale concept file."""
    path = tmp_path / "concept.md"
    path.write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        'generated:\n  at: "2026-01-01T00:00:00Z"\n'
        'stale_after: "2000-01-01"\n---\n'
    )
    report = Report()
    validate_concept(path, report, tmp_path, None)
    assert any(f.code == "W11" for f in report.warnings)


# @tests_req SwRS-OKFSCHEMA-CORE-006#S2
def test_validate_concept_okf2_unquoted_datetime_stale_after_emits_w11(tmp_path: Path) -> None:
    """W11: an unquoted YAML timestamp (parsed to a datetime) is compared as an instant."""
    path = tmp_path / "concept.md"
    path.write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        'generated:\n  at: "2026-01-01T00:00:00Z"\n'
        "stale_after: 2026-01-01T00:00:00Z\n---\n"
    )
    report = Report()
    validate_concept(path, report, tmp_path, None)
    assert [f.code for f in report.warnings if f.code in {"W11", "W16"}] == ["W11"]


# ---------------------------------------------------------------------------
# Integration: validate_markdown_files with OKF 0.2 fields
# ---------------------------------------------------------------------------


def test_validate_markdown_files_okf2_w8_via_validate_md(tmp_path: Path) -> None:
    """W8 is emitted by validate_markdown_files for deprecated timestamp."""
    path = tmp_path / "f.md"
    path.write_text(
        '---\ntype: concept\ntitle: T\ndescription: D\ntimestamp: "2026-01-01T00:00:00Z"\n---\n'
    )
    report = validate_markdown_files([path])
    assert any(f.code == "W8" for f in report.warnings)


def test_validate_markdown_files_okf2_verified_fields_validated_via_validate_md(
    tmp_path: Path,
) -> None:
    """W21 emitted by validate_markdown_files for a verified entry with no `by` and no `at`."""
    path = tmp_path / "f.md"
    path.write_text(
        "---\ntype: concept\ntitle: T\ndescription: D\n"
        'generated:\n  at: "2026-01-01T00:00:00Z"\n'
        "verified:\n  - method: peer-review\n---\n"
    )
    report = validate_markdown_files([path])
    assert report.errors == []
    assert any(f.code == "W21" for f in report.warnings)
