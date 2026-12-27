uv := "uv"
uv_run := uv + " run --no-sync --"
PACKAGE_NAME := "okf_schema"

# Show this help message
help:
    @just --list

# Install all dependencies (including dev and the diagrams extra) and Chromium, which draws the use case diagrams
dev:
    {{ uv }} sync --all-groups --all-extras
    {{ uv }} run --no-sync -- playwright install chromium

update:
    rm -rf uv.lock
    {{ uv }} sync

update-guidelines:
    guidelines update

# Run the full preflight check: style-check, lint, requirements, release notes, typecheck, test, docs
preflight:
    if [ -n "${CI:-}" ]; then \
        just style-check; \
    else \
        just style; \
    fi
    just lint
    just requirements-lint
    just release-notes-check
    just changelog
    just typecheck
    just refresh-requirements-guideline
    just test
    just refresh-all-examples
    just requirements-report
    just docs

# Run tests with coverage
[group("test")]
test:
    {{ uv_run }} pytest -n 4

# Run tests in parallel with xdist
[group("test")]
test-fast:
    {{ uv_run }} pytest -n auto

# Format code with ruff
[group("format")]
style:
    {{ uv_run }} ruff format src tests examples/okfreq-examples/showcase.py docs/source/_ext/okfreq_report.py scripts/demo_clips/render.py
    {{ uv_run }} ruff check --fix src tests examples/okfreq-examples/showcase.py docs/source/_ext/okfreq_report.py scripts/demo_clips/render.py

# Check formatting without modifying files
[group("format")]
style-check:
    {{ uv_run }} ruff format --check src tests examples/okfreq-examples/showcase.py docs/source/_ext/okfreq_report.py scripts/demo_clips/render.py
    {{ uv_run }} ruff check src tests examples/okfreq-examples/showcase.py docs/source/_ext/okfreq_report.py scripts/demo_clips/render.py

# Run linters (ruff)
[group("lint")]
lint:
    {{ uv_run }} ruff check src tests examples/okfreq-examples/showcase.py docs/source/_ext/okfreq_report.py scripts/demo_clips/render.py

# Validate the repository's generated okfreq requirement layer
[group("lint")]
requirements-lint:
    {{ uv_run }} okfreq lint requirements --check --check-links --project-root .
    {{ uv_run }} okfreq update-coverage requirements --check

# Generate downloadable requirements traceability artifacts
[group("build")]
requirements-report:
    mkdir -p dist
    {{ uv_run }} okfreq generate-report requirements \
        --output-json dist/requirements-report.json \
        --output-summary-md dist/requirements-report.md \
        --html-single dist/requirements-report.html \
        --html-site dist/requirements-site

# Run type checkers (ty + mypy)
[group("typecheck")]
typecheck:
    {{ uv_run }} ty check src docs/source/_ext/okfreq_report.py
    {{ uv_run }} mypy src docs/source/_ext/okfreq_report.py

# Build Sphinx documentation (regenerates CHANGELOG first, treats warnings as errors)
[group("docs")]
docs:
    just changelog
    {{ uv_run }} sphinx-build -W -b html docs/source docs/_build/html

# Rebuild the demo clips of the README and the documentation
[group("docs")]
demo-clips:
    {{ uv_run }} python scripts/demo_clips/render.py

# Serve documentation locally
[group("docs")]
docs-serve: docs
    {{ uv_run }} python -m http.server 8000 --directory docs/_build/html

# Open documentation locally
[group("docs")]
[macos]
docs-open:
    open docs/_build/html/index.html

# Open documentation locally
[group("docs")]
[linux]
docs-open:
    xdg-open docs/_build/html/index.html

# Clean build artifacts
[group("clean")]
clean:
    find . -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
    find . -name '*.egg-info' -exec rm -rf {} + 2>/dev/null || true
    find . -name '.pytest_cache' -exec rm -rf {} + 2>/dev/null || true
    find . -name '.mypy_cache' -exec rm -rf {} + 2>/dev/null || true
    find . -name '.ruff_cache' -exec rm -rf {} + 2>/dev/null || true
    rm -rf build dist docs/_build htmlcov .coverage coverage.xml 2>/dev/null || true

# Regenerate CHANGELOG.md from conventional commits
[group("build")]
changelog:
    {{ uv_run }} cz changelog

# Build package distributions
[group("build")]
build:
    {{ uv }} build

# Reinstall this repository's requirements guideline from the shipped source
[group("build")]
refresh-requirements-guideline:
    {{ uv_run }} okfreq init requirements --force

[group("build")]
refresh-all-examples:
    just refresh-okf-schema-example
    just refresh-okfkb-example
    just refresh-okfreq-examples

[group("build")]
refresh-okf-schema-example:
    {{ uv_run }} okf-schema index --path examples/ai-llm-knowledge-base
    {{ uv_run }} okf-schema lint --path examples/ai-llm-knowledge-base
    {{ uv_run }} okf-schema validate --path examples/ai-llm-knowledge-base --strict
    {{ uv_run }} okf-schema stats --path examples/ai-llm-knowledge-base
    {{ uv_run }} okf-schema list --path examples/ai-llm-knowledge-base
    {{ uv_run }} okf-schema backlinks --path examples/ai-llm-knowledge-base papers/attention-is-all-you-need papers/toolformer

[group("build")]
refresh-okfkb-example:
    {{ uv_run }} okfkb update examples/okfkb-hw-knowledge-base/
    {{ uv_run }} okfkb validate examples/okfkb-hw-knowledge-base/
    {{ uv_run }} okf-schema validate --strict --path examples/okfkb-hw-knowledge-base/

[group("build")]
refresh-okfreq-examples:
    {{ uv_run }} python examples/okfreq-examples/showcase.py
    # Rebuild fixtures while retaining their authored change history.
    {{ uv_run }} python -c 'import shutil; from pathlib import Path; root=Path("examples/okfreq-examples/requirements"); parents=[root, root/"tiers"]; keep={root/"tiers", root/"tiers/log.md"}; entries=[p for parent in parents if parent.is_dir() for p in parent.iterdir() if p not in keep]; [(shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()) for p in entries]'
    {{ uv_run }} okfreq init --force examples/okfreq-examples/requirements/
    {{ uv_run }} python -c 'from pathlib import Path; p=Path("examples/okfreq-examples/requirements/config.yml"); t=p.read_text(encoding="utf-8"); core="  Core:\n    title: Report export\n    description: Selecting rows and writing them as a *CSV* report for offline review.\n    follows:\n      name: RFC 4180\n      version: \"October 2005\"\n      url: https://www.rfc-editor.org/rfc/rfc4180\n    id_token: CORE\n    source_dirs: [src]\n    test_dirs: [tests]"; t=t.replace("  default: {source_dirs: [src], test_dirs: [tests]}", core); assert core in t and "    title: Report export\n" in t; t=t.replace("strs_test_coverage_mode: linked-swrs\n", "strs_test_coverage_mode: linked-swrs-and-acceptance-paths\n"); assert "strs_test_coverage_mode: linked-swrs-and-acceptance-paths" in t; p.write_text(t, encoding="utf-8")'
    test -f examples/okfreq-examples/requirements/tiers/strs/StRS-CORE-001.md || \
        {{ uv_run }} okfreq new strs "A user exports a report" --path examples/okfreq-examples/ \
            --scope Core --lifecycle proposed \
            --description "When export is requested, the reporting capability SHALL provide a portable report." \
            --user-need "Users need a portable report for offline review." \
            --project OKFREQXMP
    test -f examples/okfreq-examples/requirements/tiers/swrs/SwRS-CORE-001.md || \
        {{ uv_run }} okfreq new swrs "The export writes CSV output" --path examples/okfreq-examples/ \
            --scope Core --lifecycle proposed \
            --description "When export is requested, the service SHALL write the report as CSV output." \
            --project OKFREQXMP \
            --derives-from "StRS-CORE-001"
    test -f examples/okfreq-examples/requirements/tiers/swrs/SwRS-CORE-002.md || \
        {{ uv_run }} okfreq new swrs "The Rust export formats CSV rows" --path examples/okfreq-examples/ \
            --scope Core --lifecycle proposed \
            --description "When Rust export is requested, the service SHALL return the selected row as a newline-terminated CSV record." \
            --project OKFREQXMP \
            --derives-from "StRS-CORE-001"
    test -f examples/okfreq-examples/requirements/tiers/swrs/SwRS-CORE-003.md || \
        {{ uv_run }} okfreq new swrs "The export writes TSV output" --path examples/okfreq-examples/ \
            --scope Core --lifecycle proposed \
            --description "When export is requested, the service SHALL write the report as tab-separated output." \
            --project OKFREQXMP \
            --derives-from "StRS-CORE-001"
    {{ uv_run }} python -c 'from pathlib import Path; root=Path("examples/okfreq-examples/requirements/tiers"); p=root/"strs/StRS-CORE-001.md"; t=p.read_text(encoding="utf-8"); t=t.replace("<known constraint, exclusion, or rationale>", "The report must remain usable offline and the requirement does not prescribe a specific portable format.").replace("<main path title>", "Export selected rows for offline review").replace("<first step the stakeholder observes>", "The user selects the rows to review and requests the export.").replace("<next step, up to the observable outcome>", "The user opens the resulting CSV report offline and finds exactly the selected rows."); p.write_text(t, encoding="utf-8"); p=root/"swrs/SwRS-CORE-001.md"; t=p.read_text(encoding="utf-8"); t=t.replace("tier: SwRS\n", "tier: SwRS\nknown_deviation: \"RFC 4180, section 2: records end with LF, where the standard asks for CRLF.\"\n", 1).replace("<nominal behavior>", "Export selected rows").replace("<precondition and relevant inputs>", "a report containing selected rows").replace("<trigger or action>", "CSV export is requested", 1).replace("<single observable, verifiable outcome>", "the service returns UTF-8 CSV with one record per selected row, each ended by LF").replace("<boundary or failure behavior>", "Export an empty selection").replace("<boundary precondition or failure>", "a report with no selected rows").replace("<trigger or action>", "CSV export is requested", 1).replace("<observable recovery, rejection, or boundary outcome>", "the service returns an empty CSV document without failing").replace("<test, inspection, analysis, or demonstration>", "test").replace("<objective pass condition>", "Automated tests compare exact CSV output for populated and empty inputs."); p.write_text(t, encoding="utf-8")'
    {{ uv_run }} python -c 'from pathlib import Path; p=Path("examples/okfreq-examples/requirements/tiers/swrs/SwRS-CORE-002.md"); t=p.read_text(encoding="utf-8"); t=t.replace("<nominal behavior>", "Return a Rust CSV row").replace("<precondition and relevant inputs>", "a Rust report row with two fields").replace("<trigger or action>", "Rust CSV export is requested", 1).replace("<single observable, verifiable outcome>", "the service returns the fields as one newline-terminated CSV record").replace("<boundary or failure behavior>", "Export an empty Rust row").replace("<boundary precondition or failure>", "a Rust report row with two empty fields").replace("<trigger or action>", "Rust CSV export is requested", 1).replace("<observable recovery, rejection, or boundary outcome>", "the service returns a newline-terminated empty CSV record without failing").replace("<test, inspection, analysis, or demonstration>", "test").replace("<objective pass condition>", "The Rust test compares exact output for populated and empty rows."); p.write_text(t, encoding="utf-8")'
    {{ uv_run }} python -c 'import re; from pathlib import Path; root=Path("examples/okfreq-examples/requirements/tiers"); p=root/"strs/StRS-CORE-001.md"; t=p.read_text(encoding="utf-8"); t=re.sub(r"(?m)^uuid: .+$", "uuid: 00000000-0000-4000-8000-000000000001", t, count=1); p.write_text(t, encoding="utf-8"); p=root/"swrs/SwRS-CORE-001.md"; t=p.read_text(encoding="utf-8"); t=re.sub(r"(?m)^uuid: .+$", "uuid: 00000000-0000-4000-8000-000000000002", t, count=1); p.write_text(t, encoding="utf-8"); p=root/"swrs/SwRS-CORE-002.md"; t=p.read_text(encoding="utf-8"); t=re.sub(r"(?m)^uuid: .+$", "uuid: 00000000-0000-4000-8000-000000000003", t, count=1); p.write_text(t, encoding="utf-8")'
    # The third behaviour only exists to be retired: the manifest then shows a retired requirement.
    {{ uv_run }} python -c 'import re; from pathlib import Path; root=Path("examples/okfreq-examples/requirements/tiers"); p=root/"swrs/SwRS-CORE-003.md"; t=p.read_text(encoding="utf-8"); t=t.replace("<nominal behavior>", "Write tab-separated output").replace("<precondition and relevant inputs>", "a report containing selected rows").replace("<trigger or action>", "TSV export is requested", 1).replace("<single observable, verifiable outcome>", "the service returns tab-separated text with one record per selected row").replace("<boundary or failure behavior>", "Export an empty selection as TSV").replace("<boundary precondition or failure>", "a report with no selected rows").replace("<trigger or action>", "TSV export is requested", 1).replace("<observable recovery, rejection, or boundary outcome>", "the service returns an empty document without failing").replace("<test, inspection, analysis, or demonstration>", "test").replace("<objective pass condition>", "No test: the behaviour is retired and replaced by SwRS-CORE-001."); t=re.sub(r"(?m)^uuid: .+$", "uuid: 00000000-0000-4000-8000-000000000004", t, count=1); p.write_text(t, encoding="utf-8")'
    {{ uv_run }} okfreq supersede SwRS-CORE-003 SwRS-CORE-001 --yes --path examples/okfreq-examples/
    # A diagram section on the use case, so that the manifest shows a diagram.
    {{ uv_run }} python -c 'from pathlib import Path; p=Path("examples/okfreq-examples/requirements/tiers/strs/StRS-CORE-001.md"); t=p.read_text(encoding="utf-8"); diagram="### Use case diagram\n\n```mermaid\nflowchart LR\n  user([User]) --> select[Select rows]\n  select --> export[Request the export]\n  export --> report[CSV report]\n```\n\n"; assert "### Rationale and constraints" in t; p.write_text(t.replace("### Rationale and constraints", diagram + "### Rationale and constraints", 1), encoding="utf-8")'
    {{ uv_run }} pytest -q -o addopts='' -p no:cacheprovider examples/okfreq-examples/tests
    {{ uv_run }} okfreq trace examples/okfreq-examples/ --json
    {{ uv_run }} okfreq update-coverage examples/okfreq-examples/
    {{ uv_run }} okfreq update-coverage examples/okfreq-examples/ --check
    {{ uv_run }} okfreq validate examples/okfreq-examples/ --prose \
        --check-links --project-root examples/okfreq-examples
    {{ uv_run }} okfreq lint examples/okfreq-examples/ --prose \
        --check-links --project-root examples/okfreq-examples
    mkdir -p examples/okfreq-examples/dist
    {{ uv_run }} okfreq generate-report examples/okfreq-examples/ \
        --output-json examples/okfreq-examples/dist/requirements-report.json \
        --output-summary-md examples/okfreq-examples/dist/requirements-report.md
    {{ uv_run }} python -c 'import json; import re; from pathlib import Path; fixed_date="2026-09-01T00:00:00+00:00"; report_path=Path("examples/okfreq-examples/dist/requirements-report.json"); report=json.loads(report_path.read_text(encoding="utf-8")); report.pop("bundle_path", None); scan=report.get("scan", {}); scan.pop("project_root", None); report["generated_at"]=fixed_date; report["generated_by"]["version"]="0.0.0-example"; report_path.write_text(json.dumps(report, indent=2) + chr(10), encoding="utf-8"); markdown_path=Path("examples/okfreq-examples/dist/requirements-report.md"); markdown=markdown_path.read_text(encoding="utf-8"); markdown, count=re.subn(r"(?m)^Generated: .*$", "Generated: " + fixed_date, markdown, count=1); assert count == 1; markdown_path.write_text(markdown, encoding="utf-8")'
    # The embeddable report: write the chunks to a temporary folder and keep only the manifest and its schema.
    {{ uv_run }} python -c 'import json, tempfile; from pathlib import Path; from click.testing import CliRunner; from okf_schema.okfreq.cli import okfreq; from okf_schema.okfreq.html_manifest import manifest_schema; fixed_date="2026-09-01T00:00:00+00:00"; dist=Path("examples/okfreq-examples/dist"); tmp=tempfile.TemporaryDirectory(); chunks=Path(tmp.name)/"chunks"; result=CliRunner().invoke(okfreq, ["generate-report", "examples/okfreq-examples/", "--html-chunks", str(chunks)]); assert result.exit_code == 0, result.output; manifest=json.loads((chunks/"manifest.json").read_text(encoding="utf-8")); manifest["generated_at"]=fixed_date; manifest["generated_by"]["version"]="0.0.0-example"; import re, sys; page=next(chunks.rglob("StRS-CORE-001/index.html")).read_text(encoding="utf-8"); svg=re.search(r"<figure class=\"ucd\">(<svg.*?</svg>)</figure>", page, re.S); assert svg, "no drawn use case diagram: install okf-schema[diagrams] and playwright install chromium"; (dist/"requirements-use-case-diagram.svg").write_text(svg.group(1) + chr(10), encoding="utf-8"); sys.stderr.write("" if sys.platform.startswith("linux") else "requirements-use-case-diagram.svg is byte-exact on Linux only: do not commit the one written on this system.\n"); (dist/"requirements-manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8"); (dist/"requirements-manifest.schema.json").write_text(json.dumps(manifest_schema(), indent=2) + chr(10), encoding="utf-8"); tmp.cleanup()'

# ── Skill Evals ──────────────────────────────────────────────────────────────

# Trigger okf-schema skill eval via Copilot-CLI
[group('eval')]
copilot-cli-eval-okf-schema:
    # Or in Copilot chat: "Please follow the instructions in skills-evals/eval.prompt.md"
    copilot --prompt skills-evals/eval.prompt.md

# Score okf-schema eval outputs and generate report
[group('eval')]
eval-okf-schema:
    bash skills-evals/eval-runner.sh
    bash skills-evals/eval-viewer.sh

# Grade all evals in the specified iteration using deterministic automated grader
[group('eval')]
eval-grade-okf-schema iteration="":
    #!/usr/bin/env bash
    set -euo pipefail
    if [ -z "{{ iteration }}" ]; then
        LATEST=$(find skills-evals/results -maxdepth 1 -type d -name 'iteration-*' | sort -V | tail -n 1)
        if [ -z "$LATEST" ]; then
            echo "❌ No iteration directories found in skills-evals/results/"
            exit 1
        fi
        echo "Using latest iteration: $(basename "$LATEST")"
        uv run -- python skills-evals/grade-eval.py --iteration "$LATEST"
    else
        uv run -- python skills-evals/grade-eval.py --iteration skills-evals/results/{{ iteration }}
    fi

# Open okf-schema eval review in browser
[group('eval')]
eval-view-okf-schema:
    bash skills-evals/eval-viewer.sh

# Check the reviewed release notes of the project version.
release-notes-check:
    uv run python scripts/release_notes.py --check

# Compute the next version and create a signed-off version commit, without tagging.
bump-version:
    uv run --group release python scripts/version.py

# Set X.Y.Z and create a signed-off version commit, without tagging.
version VERSION:
    uv run --group release python scripts/version.py "{{ VERSION }}"
