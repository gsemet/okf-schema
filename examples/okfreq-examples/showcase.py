"""Run concrete okfreq scenarios in a disposable project.

Run from the repository root with ``uv run python
examples/okfreq-examples/showcase.py``. The checked-in CSV example is preserved;
all configuration, lifecycle changes and intentional failures stay temporary.

The showcase's own ``@delivers``, ``@verifies`` and ``@accepts`` markers are
linkage fixtures that demonstrate scanning, not executed shipping software. The
checked-in example's real acceptance test, run as a separate process, is
``tests/test_acceptance_export.py``.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from click.testing import CliRunner
from jsonschema import Draft202012Validator

from okf_schema._internal.yaml import dump_yaml, extract_frontmatter, make_yaml
from okf_schema.file_links import inspect_file_links
from okf_schema.okfreq.cli import okfreq
from okf_schema.okfreq.core import load_requirements, report, report_schema
from okf_schema.okfreq.html_manifest import manifest_schema
from okf_schema.projection import LINKS_START, strip_links_section

# @implements_req SwRS-OKFSCHEMA-OKFREQ-008


def run_showcase(project: Path) -> dict[str, str]:
    """Exercise authoring, evidence, reports, navigation and recovery scenarios.

    Args:
        project:
            An empty disposable project directory owned by this example.

    Returns:
        Scenario names with their verified outcomes.
    """
    project.mkdir(parents=True, exist_ok=True)
    runner = CliRunner()
    outcomes: dict[str, str] = {}

    def command(*args: str, expected: int = 0) -> str:
        result = runner.invoke(okfreq, list(args))
        assert result.exit_code == expected, (args, result.output, result.exception)
        return result.output

    def edit(path: Path, updates: dict) -> None:
        text = path.read_text(encoding="utf-8")
        frontmatter, body = extract_frontmatter(text)
        data = make_yaml().load(frontmatter)
        for key, value in updates.items():
            if value is None:
                data.pop(key, None)
            else:
                data[key] = value
        path.write_text(f"---\n{dump_yaml(data)}---\n{body}", encoding="utf-8")

    root = project / "requirements"
    command("init", str(root))
    config_path = root / "config.yml"
    config = make_yaml().load(config_path.read_text(encoding="utf-8"))
    config["scopes"] = {
        "delivery": {
            "id_token": "DELIVERY",
            "folder": "delivery",
            "source_dirs": ["src"],
            "test_dirs": ["tests"],
        }
    }
    config["markers"]["implements"] = "@delivers"
    config["markers"]["tests"] = "@verifies"
    config["strs_test_coverage_mode"] = "linked-swrs-and-validation-test"
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    common = ["--path", str(root), "--scope", "delivery", "--project", "shipping"]
    command(
        "new",
        "strs",
        "Export shipping manifest",
        *common,
        "--description",
        "The dispatch team SHALL receive a portable shipping manifest.",
        "--user-need",
        "Dispatchers need to review shipments offline.",
    )
    parent = "StRS-DELIVERY-001"
    for title in ("Write a manifest", "Format a replacement manifest"):
        command(
            "new",
            "swrs",
            title,
            *common,
            "--description",
            "When export is requested, the service SHALL return manifest CSV.",
            "--derives-from",
            parent,
        )
    swrs = "SwRS-DELIVERY-001"
    replacement = "SwRS-DELIVERY-002"
    records = load_requirements(root)
    edit(
        records[swrs][0],
        {
            "depends_on": [replacement],
            "external_id": "DEMO-4821",
            "external_url": "https://example.com/tracker/DEMO-4821",
            "owner": "dispatch",
            "verification_method": "test",
            "verification_criteria": "The returned manifest preserves populated and empty rows.",
        },
    )
    for folder in ("src", "tests"):
        (project / folder).mkdir()
    (project / "src/manifest.py").write_text(
        f"# @delivers {swrs}\n# @delivers {replacement}\n", encoding="utf-8"
    )
    test_path = project / "tests/test_manifest.py"
    test_path.write_text(f"# @verifies {swrs}\n# @verifies {replacement}\n", encoding="utf-8")
    before = report(root)
    assert before["stakeholder_test_coverage"]["covered"] == 0
    test_path.write_text(test_path.read_text() + f"# @verifies {parent}\n", encoding="utf-8")
    assert report(root)["stakeholder_test_coverage"]["covered"] == 1
    outcomes["strict_stakeholder_coverage"] = (
        "requires linked SwRS tests and a direct validation test"
    )

    # Mode linked-swrs-and-acceptance-paths on the same project and custom markers.
    # The earlier mode and test file are restored afterwards; the declared scenarios and
    # headings may stay, since the other modes accept them.
    earlier_mode = config["strs_test_coverage_mode"]
    earlier_tests = test_path.read_text(encoding="utf-8")
    parent_path = records[parent][0]
    swrs_path = records[swrs][0]

    def stakeholder() -> dict:
        record = next(item for item in report(root)["requirements"] if item["id"] == parent)
        return record["stakeholder_test_coverage"]

    def transitions() -> dict:
        record = next(item for item in report(root)["requirements"] if item["id"] == swrs)
        return record["transitions"]

    def mark(*lines: str) -> None:
        test_path.write_text("".join(f"# @{line}\n" for line in lines), encoding="utf-8")

    parent_body = parent_path.read_text(encoding="utf-8")
    assert "### Main paths" not in parent_body
    parent_path.write_text(
        parent_body.replace(
            "### Preserved stakeholder intent",
            "### Main paths\n\n"
            "#### Path S1: Review a manifest offline\n\n"
            "1. The dispatcher exports a manifest.\n"
            "2. The dispatcher reads it without the service.\n\n"
            "#### Path S2: Review a replacement manifest\n\n"
            "1. The dispatcher exports the replacement manifest.\n"
            "2. The dispatcher compares it with the first one.\n\n"
            "### Use case diagram\n\n"
            "```mermaid\nflowchart LR\n"
            "  dispatcher([Dispatcher]) --> export[Export a manifest]\n```\n\n"
            "### Preserved stakeholder intent",
            1,
        ),
        encoding="utf-8",
    )
    swrs_body = swrs_path.read_text(encoding="utf-8")
    swrs_path.write_text(
        swrs_body.replace(
            "### Scenario (nominal): <nominal behavior>",
            "### Scenario S1 (nominal): Write a manifest",
        )
        .replace(
            "### Scenario (boundary): <boundary or failure behavior>",
            "### Scenario S2 (boundary): Write an empty manifest",
        )
        .replace("<nominal behavior>", "Write a manifest"),
        encoding="utf-8",
    )
    config["markers"]["accepts"] = "@accepts"
    config["strs_test_coverage_mode"] = "linked-swrs-and-acceptance-paths"
    config_path.write_text(dump_yaml(config), encoding="utf-8")

    # 1. An undeclared StRS gets W003 (headings and a block to paste) and W004.
    mark(f"verifies {swrs}", f"verifies {replacement}", f"verifies {parent}")
    warnings = command("validate", str(root))
    assert "W003" in warnings and "W004" in warnings
    assert f"{parent} declares no scenarios:" in warnings
    assert '"#### Path S1: Review a manifest offline"' in warnings
    assert '"#### Path S2: Review a replacement manifest"' in warnings
    assert "- id: S1\n" in warnings and "title: Review a replacement manifest" in warnings
    assert f"{parent} has no acceptance test" in warnings
    assert stakeholder()["paths"] == {"total": 0, "tested": 0, "accepted": 0}

    # 2. Once declared, a fragmentless marker is an error and does not count.
    edit(
        parent_path,
        {
            "scenarios": [
                {"id": "S1", "title": "Review a manifest offline"},
                {"id": "S2", "title": "Review a replacement manifest"},
            ]
        },
    )
    edit(
        swrs_path,
        {
            "scenarios": [
                {"id": "S1", "title": "Write a manifest"},
                {"id": "S2", "title": "Write an empty manifest"},
            ]
        },
    )
    errors = command("validate", str(root), "--json", expected=1)
    assert f"@verifies {swrs} has no scenario fragment" in errors
    assert f"@verifies {parent} has no scenario fragment" in errors
    assert f"@verifies {replacement}" not in errors
    assert stakeholder()["paths"]["tested"] == 0 and stakeholder()["tested"] is False
    assert report(root)["marker_coverage"]["tested"] == 1

    # 3. An unknown fragment is an error.
    mark(f"verifies {replacement}", f"verifies {parent}#S9")
    unknown = command("validate", str(root), "--json", expected=1)
    assert f"@verifies {parent}#S9 names no declared scenario of {parent}" in unknown

    # 4. The two StRS counters are independent.
    mark(f"verifies {replacement}", f"accepts {parent}#S1")
    assert "W004" not in command("validate", str(root))
    coverage = stakeholder()
    assert coverage["paths"] == {"total": 2, "tested": 0, "accepted": 1}
    assert coverage["tested"] is False and coverage["accepted"] is False
    mark(
        f"verifies {replacement}",
        f"accepts {parent}#S1",
        f"verifies {parent}#S1",
        f"verifies {parent}#S2",
    )
    coverage = stakeholder()
    assert coverage["paths"] == {"total": 2, "tested": 2, "accepted": 1}
    assert coverage["tested"] is True and coverage["accepted"] is False
    mark(
        f"verifies {replacement}",
        f"accepts {parent}#S1",
        f"accepts {parent}#S2",
        f"verifies {parent}#S1",
        f"verifies {parent}#S2",
    )
    coverage = stakeholder()
    assert coverage["paths"] == {"total": 2, "tested": 2, "accepted": 2}
    assert coverage["tested"] is True and coverage["accepted"] is True
    assert coverage["status"] == "missing"

    # 5. A SwRS with declared transitions is covered only when each one is marked.
    mark(
        f"verifies {replacement}",
        f"accepts {parent}#S1",
        f"accepts {parent}#S2",
        f"verifies {swrs}#S1",
    )
    assert transitions() == {"tested": ["S1"], "missing": ["S2"]}
    assert stakeholder()["status"] == "missing"
    mark(
        f"verifies {replacement}",
        f"accepts {parent}#S1",
        f"accepts {parent}#S2",
        f"verifies {swrs}#S1",
        f"verifies {swrs}#S2",
    )
    assert transitions() == {"tested": ["S1", "S2"], "missing": []}
    coverage = stakeholder()
    assert coverage["status"] == "covered" and coverage["tested"] is False
    assert {item["status"] for item in coverage["linked_swrs"]} == {"covered"}
    assert coverage["acceptance_tests"]["files"] == ["tests/test_manifest.py"]
    command("validate", str(root))

    # 6. A SwRS is not accepted: the SwRS schema refuses the marker.
    mark(f"accepts {swrs}")
    schema_error = command("validate", str(root), "--json", expected=1)
    assert f"@accepts {swrs}" in schema_error and "Never present" in schema_error

    # 7. The report validates against its emitted schema.
    mark(
        f"verifies {replacement}",
        f"accepts {parent}#S1",
        f"accepts {parent}#S2",
        f"verifies {swrs}#S1",
        f"verifies {swrs}#S2",
    )
    payload = report(root)
    assert payload["format_version"] == 3
    assert payload["stakeholder_test_coverage"]["paths"] == {"total": 2, "tested": 0, "accepted": 2}
    Draft202012Validator(report_schema()).validate(payload)
    outcomes["acceptance_paths"] = (
        "declared scenarios, #S<n> fragments, independent tested/accepted counters, W003/W004"
    )
    config["strs_test_coverage_mode"] = earlier_mode
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    test_path.write_text(earlier_tests, encoding="utf-8")
    config["strs_test_coverage_mode"] = "linked-swrs"
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    test_path.write_text(f"# @verifies {swrs}\n# @verifies {replacement}\n", encoding="utf-8")
    assert report(root)["stakeholder_test_coverage"]["covered"] == 1
    config["strs_test_coverage_mode"] = "linked-swrs-and-validation-test"
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    test_path.write_text(test_path.read_text() + f"# @verifies {parent}\n", encoding="utf-8")
    # These markers demonstrate linkage only. Actual CSV behavior is tested in
    # tests/test_export.py in the checked-in example, and its acceptance test is
    # tests/test_acceptance_export.py; this fixture claims neither.
    preserved = load_requirements(root)[swrs][1]
    command("update-coverage", str(root), "--diff")
    command("update-coverage", str(root))
    command("update-coverage", str(root), "--check")
    assert load_requirements(root)[swrs][1]["owner"] == preserved["owner"]
    command("validate", str(root), "--check-links", "--project-root", str(project))
    for operation in ("index", "status", "scope", "graph", "trace"):
        command(operation, str(root))
    assert swrs in command("search", "manifest", str(root))
    command("in-file", str(records[swrs][0]))
    outcomes["authoring_and_navigation"] = (
        "scoped IDs, dependencies and external metadata preserved"
    )
    outcomes["custom_markers_and_scopes"] = (
        "source/test markers resolve through explicit project roots"
    )

    incoming = project / "incoming.yml"
    incoming.write_text("version: 99\nproducer: demo-import\n", encoding="utf-8")
    command("config-merge", str(incoming), "--path", str(root))
    merged = make_yaml().load(config_path.read_text(encoding="utf-8"))
    assert merged["version"] == 1 and merged["producer"] == "demo-import"
    outcomes["config_merge"] = "destination conflicts retained; unknown keys imported"

    destination = project / "dist/requirements-report.json"
    destination.parent.mkdir()
    command(
        "generate-report",
        str(root),
        "--output-json",
        str(destination),
        "--output-summary-md",
        str(destination.with_suffix(".md")),
    )
    html_single = project / "dist/requirements-report.html"
    html_site = project / "dist/requirements-site"

    def html_reports() -> str:
        return command(
            "generate-report",
            str(root),
            "--html-single",
            str(html_single),
            "--html-site",
            str(html_site),
        )

    # The home page of the multi-page report shows one requirement as its example, which
    # config.yml can name. An entry that cannot be shown is a warning, not a failure.
    merged["report_example"] = "SwRS-DELIVERY-999"
    config_path.write_text(dump_yaml(merged), encoding="utf-8")
    assert "cannot be shown: no requirement has this ID" in html_reports()
    merged["report_example"] = replacement
    config_path.write_text(dump_yaml(merged), encoding="utf-8")
    assert "report_example" not in html_reports()
    home = (html_site / "index.html").read_text(encoding="utf-8")
    card = home[home.index('<article class="req-example">') :]
    assert replacement in card[: card.index("</p>")] and '<pre class="req-code"' in card
    assert "<script" not in html_single.read_text(encoding="utf-8")
    assert (html_site / "index.html").is_file()
    chunks = project / "dist/requirements-chunks"
    command("generate-report", str(root), "--html-chunks", str(chunks))
    manifest = json.loads((chunks / "manifest.json").read_text(encoding="utf-8"))
    Draft202012Validator(manifest_schema()).validate(manifest)
    assert manifest["format_version"] == 1
    for page in manifest["pages"]:
        body = chunks / page["body"]
        assert body.is_file() and body.read_text(encoding="utf-8").startswith(
            '<div class="okfreq-report'
        ), page["body"]
    assert not (chunks / "mermaid.min.js").exists()
    drawn = [
        body
        for body in (chunks / page["body"] for page in manifest["pages"])
        if '<figure class="ucd">' in body.read_text(encoding="utf-8")
    ]
    assert drawn, "the use case diagram is not drawn: install okf-schema[diagrams] and Chromium"
    for body in drawn:
        text = body.read_text(encoding="utf-8")
        svg = text[text.index("<svg") : text.index("</svg>")]
        assert ' role="img"' in svg and '<pre class="mermaid">' not in text
        bare = re.sub(r"var\((?:[^()]|\([^()]*\))*\)", "", svg)
        assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", bare), "a colour is not a variable"
    assert not any(chunks.glob("*.schema.json"))
    payload = json.loads(destination.read_text())
    schema = json.loads(destination.with_suffix(".schema.json").read_text())
    Draft202012Validator(schema).validate(payload)
    assert payload["execution_evidence"]["status"] == "not_collected"
    outcomes["reports"] = (
        "JSON validates against emitted schema; Markdown, both HTML reports and the embeddable "
        "page bodies with a valid manifest emitted; the named example requirement shown and an "
        "unusable name warned; execution unclaimed"
    )

    def link(mode: str, syntax: str = "plain") -> dict:
        return {"type": "string", "x-okf-link": {"resolution": mode, "syntax": syntax}}

    path = records[swrs][0]
    relative = path.relative_to(root).as_posix()
    schema = {
        "properties": {
            "document": link("document-relative"),
            "bundle": link("bundle-relative"),
            "stem_path": link("bundle-relative-stem"),
            "source": link("project-relative"),
            "wiki": link("filename-stem", "wikilink"),
        }
    }
    values = {
        "document": path.name,
        "bundle": relative,
        "stem_path": relative[:-3],
        "source": "src/manifest.py",
        "wiki": f"[[{parent}#User Need|Dispatch need]]",
    }
    results = inspect_file_links(values, schema, path, bundle_root=root, project_root=project)
    assert len(results) == 5 and all(r.status == "valid" for r in results)
    values["source"] = "src/missing.py"
    assert any(
        r.code == "E10"
        for r in inspect_file_links(values, schema, path, bundle_root=root, project_root=project)
    )
    unavailable = inspect_file_links({"bundle": relative}, schema, path)
    assert unavailable[0].code == "W15"
    outcomes["five_file_resolutions"] = (
        "plain/wikilink targets resolved; missing and skipped checks separated"
    )

    body_before = extract_frontmatter(path.read_text())[1]
    edit(
        path,
        {
            "annotation_exemption": True,
            "exemption_reason": "Demonstration of external verification policy.",
        },
    )
    assert any(item["id"] == swrs for item in report(root)["marker_coverage"]["exemptions"])
    command("archive", swrs, "--path", str(root), expected=1)
    command("archive", swrs, "--path", str(root), "--yes")
    assert load_requirements(root)[swrs][1]["req_lifecycle"] == "deprecated"
    assert load_requirements(root)[swrs][1]["status"] == "deprecated"
    command("supersede", swrs, replacement, "--path", str(root), "--yes")
    after = load_requirements(root)[swrs]
    assert after[1]["superseded_by"].endswith(f"/{replacement}.md")
    assert "replaced_by" not in after[1]
    assert strip_links_section(extract_frontmatter(after[2])[1]) == strip_links_section(body_before)
    assert f"- Superseded by:\n  - [{replacement}]({replacement}.md)" in after[2]
    assert after[1]["uuid"] == records[swrs][1]["uuid"]
    outcomes["exemptions_and_lifecycle"] = (
        "explicit exemption, confirmation, supersession and stable UUID/body"
    )

    draft_args = ("new", "swrs", "Discarded draft", *common, "--derives-from", parent)
    draft_args += ("--description", "When asked, the service SHALL write a draft.")
    command(*draft_args)
    draft = "SwRS-DELIVERY-003"
    command("retire", draft, "--path", str(root), expected=1)
    command("retire", replacement, "--path", str(root), "--yes", expected=1)
    command("retire", draft, "--path", str(root), "--reason", "Merged", "--yes")
    assert draft not in load_requirements(root)
    assert draft in config_path.read_text(encoding="utf-8")
    assert "SwRS-DELIVERY-004.md" in command(*draft_args)
    outcomes["retired_ids_are_never_reused"] = (
        "referenced or unconfirmed retirement refused; the retired number is skipped"
    )

    second_replacement = "SwRS-DELIVERY-004"
    command("supersede", swrs, replacement, second_replacement, "--path", str(root), "--yes")
    main_path = load_requirements(root)[swrs][1]["superseded_by"]
    assert main_path.endswith(f"/{replacement}.md")
    assert load_requirements(root)[swrs][1]["replaced_by"] == [second_replacement]
    assert "supersedes" not in load_requirements(root)[replacement][1]
    command("update-coverage", str(root), "--check", expected=1)
    command("update-coverage", str(root))
    command("update-coverage", str(root), "--check")
    for successor in (replacement, second_replacement):
        assert load_requirements(root)[successor][1]["supersedes"] == [swrs]
    edit(records[swrs][0].parent / f"{replacement}.md", {"relates_to": [second_replacement]})
    graph_result = json.loads(command("graph", str(root), "--json"))
    assert graph_result["relates_to"][replacement] == [second_replacement]
    assert graph_result["supersedes"][second_replacement] == [swrs]
    assert any(record["supersedes"] == [swrs] for record in report(root)["requirements"])
    command("supersede", replacement, swrs, "--path", str(root), "--yes", expected=1)
    unreplaced = records[swrs][0].parent / f"{second_replacement}.md"
    edit(unreplaced, {"req_lifecycle": "superseded"})
    assert "requires superseded_by" in command("validate", str(root), "--json", expected=1)
    edit(unreplaced, {"req_lifecycle": "draft"})
    command("validate", str(root))
    outcomes["supersession_and_relations"] = (
        "several replacements, generated supersedes, relates_to; cycles and gaps refused"
    )

    config = make_yaml().load(config_path.read_text(encoding="utf-8"))
    config["tiers"]["StRS"]["owner_email"] = "product-owner@example.org"
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    command("update-coverage", str(root))
    owned = records[parent][0]
    assert load_requirements(root)[parent][1]["default_owner_email"] == "product-owner@example.org"
    edit(owned, {"req_lifecycle": "approved"})
    refusal = command("validate", str(root), "--json", expected=1)
    assert "requires approved_by and approved_at" in refusal
    assert "request the owner's review" in refusal
    assert "status draft does not match req_lifecycle approved" in refusal
    edit(
        owned,
        {"approved_by": "product-owner@example.org", "approved_at": "2026-10-28T09:00:00+01:00"},
    )
    command("update-coverage", str(root))
    command("validate", str(root))
    approved = load_requirements(root)[parent]
    assert approved[1]["status"] == "stable"
    assert approved[1]["verified"] == {
        "by": "human:product-owner@example.org",
        "at": "2026-10-28T09:00:00+01:00",
    }
    assert LINKS_START in approved[2] and f"- Derived by:\n  - [{swrs}]" in approved[2]
    unlockable = records[swrs][0].parent / f"{replacement}.md"
    edit(unlockable, {"req_lifecycle": "approved", "approved_by": "a@example.org"})
    assert "approval_lock is false" in command("validate", str(root), "--json", expected=1)
    edit(unlockable, {"req_lifecycle": "proposed", "approved_by": None})
    command("update-coverage", str(root))
    command("validate", str(root))
    outcomes["ownership_and_approval"] = (
        "owner generated from the tier; approval needs the owner's recorded agreement and a lock"
    )
    outcomes["okf_projection"] = (
        "status, human verified event and Links sections generated for plain OKF consumers"
    )

    # Scopes that describe themselves: a title and a description, one shown apart, one left
    # undescribed, and one described that no requirement has yet.
    config = make_yaml().load(config_path.read_text(encoding="utf-8"))
    scopes = config["scopes"]
    scopes["delivery"]["title"] = "Delivery"
    scopes["delivery"]["description"] = "Shipping manifests, written as **CSV** for `dispatch`."
    for name, token in (("release", "RELEASE"), ("misc", "MISC"), ("ghost", "GHOST")):
        scopes[name] = {"id_token": token, "folder": name, "source_dirs": ["src"]}
        scopes[name]["test_dirs"] = ["tests"]
    scopes["release"].update(title="Release", description="The project's own release.")
    scopes["release"]["apart"] = True
    scopes["ghost"].update(title="Ghost", description="Not used by any requirement yet.")
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    for name in ("release", "misc"):
        command(
            "new",
            "swrs",
            f"Check the {name}",
            *("--path", str(root), "--scope", name, "--project", "shipping"),
            *("--description", "When asked, the service SHALL name the scope."),
            *("--derives-from", parent),
        )
    command("update-coverage", str(root))
    described = command("validate", str(root))
    assert "W005 config.yml: scopes.ghost is described but no requirement has this scope" in (
        described
    )
    assert "scopes.misc" not in described and "scopes.release" not in described
    assert "W005" in command("lint", str(root))
    assert "W005" in command("lint", str(root), "--check")  # a warning: --check still exits 0
    scope_report = project / "dist/scopes.json"
    scope_markdown = project / "dist/scopes.md"
    scope_site = project / "dist/scopes-site"
    scope_page = project / "dist/scopes.html"
    command(
        "generate-report",
        str(root),
        *("--output-json", str(scope_report), "--output-summary-md", str(scope_markdown)),
        *("--html-single", str(scope_page), "--html-site", str(scope_site)),
    )
    scope_entries = json.loads(scope_report.read_text(encoding="utf-8"))["scopes"]
    assert scope_entries["delivery"]["title"] == "Delivery"
    assert scope_entries["release"]["apart"] is True
    assert not {"title", "description", "apart"} & set(scope_entries["misc"])
    markdown_rows = scope_markdown.read_text(encoding="utf-8").split("## By scope")[1]
    assert "| Scope | Title | Description |" in markdown_rows
    assert markdown_rows.index("| delivery |") < markdown_rows.index("| release |")
    assert markdown_rows.index("| release |") < markdown_rows.index("| misc |")
    home = (scope_site / "index.html").read_text(encoding="utf-8")
    assert "<h3>Other areas</h3>" in home and "area-apart" in home
    assert "Shipping manifests, written as <strong>CSV</strong> for <code>dispatch</code>." in home
    assert '<a class="arow" href="misc/index.html">' in home
    assert "<h1>Delivery</h1>" in (scope_site / "delivery/index.html").read_text(encoding="utf-8")
    assert "<script" not in scope_page.read_text(encoding="utf-8")
    scopes["delivery"]["apart"] = "yes"
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    refusal = command("validate", str(root), expected=1)
    assert "config.yml: scopes.delivery.apart must be true or false" in refusal
    del scopes["delivery"]["apart"]
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    command("validate", str(root))
    outcomes["scope_descriptions"] = (
        "title, description and apart reach every report; W005 for an unused description"
    )

    # A standard the scope follows, and where a requirement differs from it.
    identifier, path = next(
        (key, value[0])
        for key, value in load_requirements(root).items()
        if value[1]["scope"] == "delivery"
        and value[1]["tier"] == "SwRS"
        and value[1]["req_lifecycle"] == "proposed"
    )
    edit(path, {"known_deviation": "RFC 4180, section 2: records end with LF, not CRLF."})
    assert "W008" in command("validate", str(root))  # a warning: the scope names no standard
    scopes["delivery"]["follows"] = {
        "name": "RFC 4180",
        "version": "October 2005",
        "url": "https://www.rfc-editor.org/rfc/rfc4180",
    }
    config_path.write_text(dump_yaml(config), encoding="utf-8")
    assert "W008" not in command("validate", str(root))
    command(
        "generate-report",
        str(root),
        *("--output-json", str(scope_report), "--output-summary-md", str(scope_markdown)),
    )
    (followed,) = json.loads(scope_report.read_text(encoding="utf-8"))["conformance"]
    assert [item["id"] for item in followed["known_deviations"]] == [identifier]
    assert (
        "Follows [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180) October 2005: 1 known deviation"
    ) in scope_markdown.read_text(encoding="utf-8")
    outcomes["known_deviations"] = (
        "W008 without a standard; the standard and the deviation reach the reports"
    )

    broken = root / "tiers/strs/broken.md"
    broken.write_text("---\ntype: StRS\n---\nNo ID\n", encoding="utf-8")
    assert "broken.md" in command("validate", str(root), expected=1)
    broken.unlink()
    command("lint", str(root), "--check-links", "--project-root", str(project))
    command("lint", str(root), "--check")
    assert (root / "tiers/swrs/delivery/index.md").is_file()
    assert "SwRS-DELIVERY-001.md" in (root / "tiers/swrs/delivery/index.md").read_text()
    outcomes["invalid_document_recovery"] = (
        "missing ID fails explicitly; repair restores validation"
    )

    # A SwRS in force with no marker, in a project of its own: the warning, the error
    # asked for in config.yml, then the repair.
    unmarked = project / "unmarked"
    bundle = unmarked / "requirements"
    command("init", str(bundle))
    owner = ("--path", str(bundle), "--project", "shipping")
    command(
        "new",
        "strs",
        "A packer prints a packing list",
        *owner,
        *("--description", "The dispatch team SHALL receive a packing list."),
        *("--user-need", "Packers need a list on paper."),
    )
    command(
        "new",
        "swrs",
        "The service writes a packing list",
        *owner,
        *("--lifecycle", "proposed", "--derives-from", "StRS-default-001"),
        *("--description", "When a list is requested, the service SHALL write it."),
    )
    warned = command("validate", str(bundle))
    assert "W006" in warned and "no implementation marker (@implements_req)" in warned
    settings = bundle / "config.yml"
    settings.write_text(
        settings.read_text(encoding="utf-8") + "missing_markers: error\n", encoding="utf-8"
    )
    refused = command("validate", str(bundle), expected=1)
    assert "(missing_markers: error)" in refused and "W006" not in refused
    for folder, marker in (("src", "@implements_req"), ("tests", "@tests_req")):
        (unmarked / folder).mkdir()
        (unmarked / folder / "packing.py").write_text(
            f"# {marker} SwRS-default-001\n", encoding="utf-8"
        )
    command("lint", str(bundle))
    assert "missing_markers" not in command("lint", str(bundle), "--check")
    outcomes["missing_markers"] = (
        "W006 for a SwRS with no marker; an error with missing_markers: error; clean once marked"
    )

    # A requirement renumbered with its markers, checked by comparing two traces. It gets
    # its own project, so that the only changes between the traces are the renumbering.
    renumbered = project / "renumbering"
    bundle = renumbered / "requirements"
    command("init", str(bundle))
    for folder in ("src", "tests"):
        (renumbered / folder).mkdir()
    common = ["--path", str(bundle), "--project", "shipping"]
    common += ["--description", "When export is requested, the service SHALL return CSV."]
    command("new", "strs", "Export", *common, "--user-need", "Dispatchers work offline.")
    derived = [*common, "--derives-from", "StRS-default-001"]
    command("new", "swrs", "Write the manifest", *derived)
    old, new = "SwRS-default-001", "SwRS-default-002"
    checks = renumbered / "tests/test_manifest.py"
    checks.write_text(f"# @tests_req {old}\n\n# @tests_req {old}\n", encoding="utf-8")

    def save_trace(name: str) -> str:
        saved = renumbered / name
        saved.write_text(command("trace", str(bundle), "--json"), encoding="utf-8")
        return str(saved)

    traced_before = save_trace("before.json")
    command("new", "swrs", "Write the shipping manifest", *derived)
    checks.write_text(checks.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    command("supersede", old, new, "--path", str(bundle), "--yes")
    mapping = renumbered / "mapping.yml"
    mapping.write_text(f"{old}: {new}\n", encoding="utf-8")

    def compare(expected: int = 0) -> str:
        traces = (traced_before, save_trace("after.json"))
        return command("trace-compare", *traces, "--mapping", str(mapping), expected=expected)

    assert compare().startswith("OK: 2 requirements before, 3 after, 1 mapped;")
    checks.write_text(f"# @tests_req {new}\n", encoding="utf-8")
    assert f"{new} (from {old}): tests: 2 markers before, 1 after" in compare(expected=1)
    outcomes["trace_compare"] = (
        "a renumbered requirement keeps every file and marker; a dropped marker is reported"
    )

    # A statement that holds two SHALL, in a project of its own: the warning of the wording
    # rule, the error asked for in config.yml, then the corrected text.
    bundle = project / "worded" / "requirements"
    command("init", str(bundle))
    owner = ("--path", str(bundle), "--project", "shipping")
    command(
        "new",
        "strs",
        "A packer reads a packing list",
        *owner,
        *("--description", "The dispatch team SHALL receive a packing list."),
        *("--user-need", "Packers need a list on paper."),
    )
    command(
        "new",
        "swrs",
        "The service writes a packing list",
        *owner,
        *("--derives-from", "StRS-default-001"),
        *("--description", "The service SHALL write the list and SHALL date it."),
    )
    found = "breaks wording rule one_shall: the description holds 2 SHALL, expected 1"
    warned = command("validate", str(bundle))
    assert "W007" in warned and found in warned
    settings = bundle / "config.yml"
    text = settings.read_text(encoding="utf-8")
    assert "one_shall: {level: warning}" in text
    settings.write_text(
        text.replace("one_shall: {level: warning}", "one_shall: {level: error}"), encoding="utf-8"
    )
    refused = command("validate", str(bundle), expected=1)
    assert f"{found} (wording.one_shall.level: error)" in refused and "W007" not in refused
    edit(
        load_requirements(bundle)["SwRS-default-001"][0],
        {"description": "When a list is requested, the service SHALL write it with its date."},
    )
    command("lint", str(bundle))
    assert "wording rule" not in command("lint", str(bundle), "--check")
    outcomes["wording_rules"] = (
        "W007 for two SHALL; an error with wording.one_shall.level: error; clean once reworded"
    )

    # A requirement moved to another scope: previewed, then applied with its markers.
    moving = project / "moving"
    bundle = moving / "requirements"
    command("init", str(bundle))
    for folder in ("src", "tests"):
        (moving / folder).mkdir()
    settings = bundle / "config.yml"
    config = make_yaml().load(settings.read_text(encoding="utf-8"))
    config["scopes"]["export"] = {
        "folder": "export",
        "source_dirs": ["src"],
        "test_dirs": ["tests"],
    }
    settings.write_text(dump_yaml(config), encoding="utf-8")
    common = ["--path", str(bundle), "--project", "shipping"]
    common += ["--description", "When export is requested, the service SHALL return CSV."]
    command("new", "strs", "Export", *common, "--user-need", "Dispatchers work offline.")
    derived = [*common, "--derives-from", "StRS-default-001"]
    command("new", "swrs", "Write the manifest", *derived)
    old, new = "SwRS-default-001", "SwRS-export-001"
    source = moving / "src/manifest.py"
    source.write_text(f"# @implements_req {old}\n", encoding="utf-8")
    checks = moving / "tests/test_manifest.py"
    checks.write_text(f"# @tests_req {old}\n", encoding="utf-8")
    move = ["move", old, "--scope", "export", "--path", str(bundle)]

    preview = command(*move)
    assert f"{old} -> {new} (scope default -> export)" in preview
    assert "Nothing was written. Pass --yes to apply." in preview
    assert old in load_requirements(bundle)
    assert old in source.read_text(encoding="utf-8")

    moved = command(*move, "--yes")
    assert "Trace check: OK: 2 requirements before, 2 after, 1 mapped;" in moved
    assert old not in load_requirements(bundle)
    assert source.read_text(encoding="utf-8") == f"# @implements_req {new}\n"
    assert checks.read_text(encoding="utf-8") == f"# @tests_req {new}\n"

    # The old number is retired: `new` skips it, and a document under it is refused.
    assert "SwRS-default-002.md" in command("new", "swrs", "Read the manifest", *derived)
    reused = bundle / f"tiers/swrs/{old}.md"
    text = load_requirements(bundle)[new][0].read_text(encoding="utf-8")
    reused.write_text(text.replace(f"id: {new}", f"id: {old}"), encoding="utf-8")
    refusal = f"ID {old} is listed in retired_ids and must not be reused"
    assert refusal in command("validate", str(bundle), expected=1)
    reused.unlink()
    outcomes["move_requirement"] = (
        "previewed, then moved with its markers and a trace check; the old number is not reused"
    )

    # Retired requirements purged: refused while a marker cites one, previewed, then
    # deleted with a mapping of each old ID to its replacement.
    purging = project / "purging"
    bundle = purging / "requirements"
    command("init", str(bundle))
    for folder in ("src", "tests"):
        (purging / folder).mkdir()
    common = ["--path", str(bundle), "--project", "shipping"]
    common += ["--description", "When export is requested, the service SHALL return CSV."]
    command("new", "strs", "Export", *common, "--user-need", "Dispatchers work offline.")
    derived = [*common, "--derives-from", "StRS-default-001"]
    for title in ("Write the manifest", "Write the shipping manifest", "Print the manifest"):
        command("new", "swrs", title, *derived)
    old, new, dropped = "SwRS-default-001", "SwRS-default-002", "SwRS-default-003"
    command("supersede", old, new, "--path", str(bundle), "--yes")
    command("archive", dropped, "--path", str(bundle), "--yes")
    command("update-coverage", str(bundle))
    source = purging / "src/manifest.py"
    source.write_text(f"# @implements_req {old}\n", encoding="utf-8")
    purge = ["purge", "--path", str(bundle)]

    refusal = command(*purge, expected=1)
    assert f"cannot purge {old} (now {new}): markers in src/manifest.py:1" in refusal
    source.write_text(f"# @implements_req {new}\n", encoding="utf-8")
    preview = command(*purge)
    assert "To purge: 2 requirements (1 superseded, 1 deprecated), all scopes" in preview
    assert "Nothing was written. Pass --yes to purge." in preview
    assert {old, dropped} <= set(load_requirements(bundle))

    purged = command(*purge, "--yes")
    assert "Trace check: OK:" in purged
    assert not {old, dropped} & set(load_requirements(bundle))
    (mapping,) = (bundle / "mappings").glob("purge-*.yml")
    assert make_yaml().load(mapping.read_text(encoding="utf-8")) == {old: new, dropped: None}
    command("update-coverage", str(bundle))
    command("lint", str(bundle))
    command("validate", str(bundle))
    assert "SwRS-default-004.md" in command("new", "swrs", "Read the manifest", *derived)
    outcomes["purge_retired"] = (
        "refused while a marker cites one; then purged with a mapping; no number is reused"
    )
    return outcomes


if __name__ == "__main__":
    with TemporaryDirectory(prefix="okfreq-showcase-") as directory:
        print(json.dumps(run_showcase(Path(directory)), indent=2))
