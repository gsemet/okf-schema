"""Command-line interface for creating and maintaining OKF bundles.

The :func:`cli` Click group exposes bundle creation, validation, linting,
indexing, inspection, and knowledge-base commands. OKF means Open Knowledge
Format; commands accept filesystem paths and report failures through Click
exit codes.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path
from typing import Any

import click

from okf_schema import __version__
from okf_schema._internal.findings_output import echo_findings, echo_unreadable
from okf_schema._internal.models import BundleStats
from okf_schema._internal.reading import unreadable_file
from okf_schema._internal.utils import RESERVED_FILES, BundleBoundaryError, unreadable_findings
from okf_schema._internal.yaml import make_yaml
from okf_schema.api import (
    _resolve_concept_file,
    backlinks_bundle,
    index_bundle,
    lint_bundle,
    list_bundle,
    show_bundle,
    stats_bundle,
    validate_bundle,
    validate_markdown_files,
)
from okf_schema.okfkb.cli import kb
from okf_schema.okfkb.patterns import INIT_PATTERNS, list_patterns
from okf_schema.projection import ProjectionError
from okf_schema.skill_cli import _register_install_skills
from okf_schema.validator import OKF_BREAK_CODES


class _HelpCommand(click.Command):
    """Click command with the short and long help options enabled."""

    def __init__(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        context_settings = kwargs.setdefault("context_settings", {})
        context_settings.setdefault("help_option_names", ["-h", "--help"])
        super().__init__(*args, **kwargs)


class _HelpGroup(click.Group):
    """Click group whose commands consistently accept ``-h`` and ``--help``."""

    command_class = _HelpCommand


# Force UTF-8 output so Unicode characters (e.g. backlink arrows)
# print correctly on Windows consoles that default to cp1252.
_stdout: Any = sys.stdout
if hasattr(_stdout, "reconfigure"):
    _stdout.reconfigure(encoding="utf-8")
_stderr: Any = sys.stderr
if hasattr(_stderr, "reconfigure"):
    _stderr.reconfigure(encoding="utf-8")


@click.group(
    cls=_HelpGroup,
    invoke_without_command=True,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(version=__version__, prog_name="okf-schema")
@click.option("--verbose", "-v", count=True, help="Increase verbosity (up to 3).")
@click.option("--quiet", "-q", is_flag=True, help="Suppress non-error output.")
@click.pass_context
def cli(
    ctx: click.Context,
    verbose: int,
    quiet: bool,
) -> None:
    """Manage Open Knowledge Format bundles from the command line.

    Args:
        ctx:
            Active Click command context.
        verbose:
            Number of requested verbosity increases.
        quiet:
            Whether to suppress non-error output.

    Examples:
        okf-schema --help
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-001
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    ctx.obj["quiet"] = quiet
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


def _echo(ctx: click.Context, message: str) -> None:
    """Echo *message* unless --quiet is set."""
    if not ctx.obj.get("quiet"):
        click.echo(message)


# ---------------------------------------------------------------------------
# init
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("name")
@click.option("--pattern", default=None, help="Init pattern to use (e.g. 'kb').")
@click.pass_context
def init(
    ctx: click.Context,
    name: str,
    pattern: str | None,
) -> None:
    """Create a new OKF bundle directory structure.

    .. versionchanged:: 0.20.0
        The ``_base.schema.yaml`` it writes describes the OKF 0.3 provenance
        fields ``generated``, ``verified``, ``status``, ``stale_after`` and
        ``sources``, in place of the superseded ``timestamp``. ``status`` is
        limited to ``draft``, ``stable`` and ``deprecated``. A bundle that
        already exists keeps its own schema.

    Args:
        ctx:
            Active Click command context.
        name:
            Destination directory for the new bundle.
        pattern:
            Optional registered initialization pattern.

    Examples:
        okf-schema init notes
        okf-schema init knowledge --pattern kb
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-002
    if pattern is not None:
        if pattern not in INIT_PATTERNS:
            available = ", ".join(list_patterns()) or "none"
            click.echo(
                f"Error: Unknown pattern '{pattern}'. Available patterns: {available}.",
                err=True,
            )
            ctx.exit(1)
            return
        INIT_PATTERNS[pattern](Path(name), False)
        _echo(ctx, f"Created OKF bundle '{name}' using pattern '{pattern}'.")
        return

    path = Path(name)
    if path.exists():
        click.echo(f"Error: '{name}' already exists.", err=True)
        ctx.exit(1)

    bundle_dir = path / "bundle"
    schema_dir = bundle_dir / "_schema"
    bundle_dir.mkdir(parents=True)
    schema_dir.mkdir(parents=True)

    index_path = bundle_dir / "index.md"
    index_path.write_text('---\nokf_version: "0.3"\n---\n\n', encoding="utf-8")

    log_path = bundle_dir / "log.md"
    today = datetime.date.today().isoformat()
    log_path.write_text(f"## {today}\n\n", encoding="utf-8")

    base_schema_path = schema_dir / "_base.schema.yaml"
    base_schema_path.write_text(
        '$schema: "https://json-schema.org/draft/2020-12/schema"\n'
        "type: object\n"
        "properties:\n"
        "  type:\n"
        "    type: string\n"
        "    description: >-\n"
        "      A short string identifying the kind of concept.\n"
        "      Consumers use this for routing, filtering, and presentation.\n"
        "  title:\n"
        "    type: string\n"
        "    description: >-\n"
        "      Human-readable display name. If omitted, consumers MAY\n"
        "      derive a title from the filename.\n"
        "  description:\n"
        "    type: string\n"
        "    description: >-\n"
        "      A single sentence summarizing the concept. Used by\n"
        "      index.md generators, search snippets, and previews.\n"
        "  resource:\n"
        "    type: string\n"
        "    description: >-\n"
        "      A URI that uniquely identifies the underlying asset the\n"
        "      concept describes. Absent for concepts that describe\n"
        "      abstract ideas rather than physical resources.\n"
        "  tags:\n"
        "    type: array\n"
        "    items:\n"
        "      type: string\n"
        "    description: >-\n"
        "      A YAML list of short strings for cross-cutting\n"
        "      categorization.\n"
        "  generated:\n"
        "    type: object\n"
        "    properties:\n"
        "      by:\n"
        "        type: string\n"
        "        description: >-\n"
        "          Who or what wrote the content: an actor such as\n"
        "          ``<producer>/<version>`` or ``<scheme>:<id>``, for\n"
        "          example ``human:<id>``. OKF 0.3 requires it; this schema\n"
        "          does not, and ``okf-schema validate`` reports W22 when\n"
        "          it is missing or empty.\n"
        "      at:\n"
        "        type: string\n"
        "        description: >-\n"
        "          When the content last changed in a meaningful way: an\n"
        "          RFC 3339 date-time such as ``2026-12-15T10:00:00Z``, or a\n"
        "          date.\n"
        "    description: >-\n"
        "      Provenance of the content: who or what wrote it (``by``) and\n"
        "      when it last changed in a meaningful way (``at``).\n"
        "      ``okf-schema new`` writes ``at`` and leaves ``by`` empty for\n"
        "      the author to fill in. Unknown keys are accepted.\n"
        "  verified:\n"
        "    description: >-\n"
        "      Who confirmed the content, and when: a list of mappings with\n"
        "      ``by`` (an actor) and ``at`` (a date-time), or one such\n"
        "      mapping. An event without both is never current (W21).\n"
        "    anyOf:\n"
        "      - type: array\n"
        "        items:\n"
        "          type: object\n"
        "          properties:\n"
        "            by: {type: string}\n"
        "            at: {type: string}\n"
        "      - type: object\n"
        "        properties:\n"
        "          by: {type: string}\n"
        "          at: {type: string}\n"
        "  status:\n"
        "    type: string\n"
        "    enum: [draft, stable, deprecated]\n"
        "    description: >-\n"
        "      Where the concept is in its life: ``draft`` (still being\n"
        "      written), ``stable`` (ready to rely on) or ``deprecated``\n"
        "      (kept for history, not to be used). Any other value is\n"
        "      refused here; widen this list in your own file if your\n"
        "      project needs more values.\n"
        "  stale_after:\n"
        "    type: string\n"
        "    description: >-\n"
        "      When the content must be checked again: an RFC 3339\n"
        "      date-time or a date. Leave it out when unknown.\n"
        "  sources:\n"
        "    description: >-\n"
        "      What the concept was derived from: a list of mappings, or\n"
        "      one such mapping. OKF 0.3 requires ``resource`` in each\n"
        "      entry: a URL, a path in the bundle, or a description of a\n"
        "      scope. The other keys are optional: ``id``, ``title``,\n"
        "      ``author`` (an actor), ``usage_count``, ``last_modified``\n"
        "      (a date-time) and ``usage_window`` (``from`` and ``to``).\n"
        "    anyOf:\n"
        "      - type: array\n"
        "        items:\n"
        "          type: object\n"
        "          properties:\n"
        "            resource: {type: string}\n"
        "            id: {type: string}\n"
        "            title: {type: string}\n"
        "            author: {type: string}\n"
        "            usage_count: {type: integer}\n"
        "            last_modified: {type: string}\n"
        "            usage_window:\n"
        "              type: object\n"
        "              properties:\n"
        "                from: {type: string}\n"
        "                to: {type: string}\n"
        "      - type: object\n"
        "        properties:\n"
        "          resource: {type: string}\n"
        "          id: {type: string}\n"
        "          title: {type: string}\n"
        "          author: {type: string}\n"
        "          usage_count: {type: integer}\n"
        "          last_modified: {type: string}\n"
        "          usage_window:\n"
        "            type: object\n"
        "            properties:\n"
        "              from: {type: string}\n"
        "              to: {type: string}\n"
        "  links:\n"
        "    type: array\n"
        "    items:\n"
        "      type: string\n"
        "      x-okf-link: {resolution: bundle-relative, syntax: plain}\n"
        "    description: >-\n"
        "      Bundle-relative paths of concepts this file links to.\n"
        "      Automatically maintained by ``okf-schema lint --links``.\n"
        "  backlinks:\n"
        "    type: array\n"
        "    items:\n"
        "      type: string\n"
        "      x-okf-link: {resolution: bundle-relative, syntax: plain}\n"
        "    description: >-\n"
        "      Bundle-relative paths of concepts that link to this file.\n"
        "      Automatically maintained by ``okf-schema lint --links``.\n"
        "required:\n"
        "  - type\n"
        "additionalProperties: true\n",
        encoding="utf-8",
    )

    _echo(ctx, f"Created OKF bundle '{name}'.")


# ---------------------------------------------------------------------------
# new
# ---------------------------------------------------------------------------


@cli.command()
@click.option("--path", "root_path", required=True, help="Root directory for the new concept.")
@click.option("--name", required=True, help="Relative path of the concept (without .md).")
@click.option("--type", "concept_type", default="concept", help="Concept type.")
@click.option("--title", "concept_title", default=None, help="Concept title.")
@click.pass_context
def new(
    ctx: click.Context,
    root_path: str,
    name: str,
    concept_type: str,
    concept_title: str | None,
) -> None:
    """Create a new OKF concept file with a frontmatter template.

    .. versionchanged:: 0.20.0
        The frontmatter ends with a ``generated`` block: ``at`` is the current
        UTC time and ``by`` is an empty string for the author to fill in. A
        warning on standard error reminds the author, and it is kept by
        ``--quiet``. The exit code stays 0.

    Args:
        ctx:
            Active Click command context.
        root_path:
            Root directory in which to create the concept.
        name:
            Concept path relative to ``root_path``, without the ``.md`` suffix.
        concept_type:
            Frontmatter type assigned to the concept.
        concept_title:
            Optional display title; defaults to the final path component.

    Examples:
        okf-schema new --path bundle/concepts --name clock --title "Clock"
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-002
    root = Path(root_path)
    file_path = root / f"{name}.md"

    if file_path.exists():
        click.echo(f"Error: '{file_path}' already exists.", err=True)
        ctx.exit(1)

    file_path.parent.mkdir(parents=True, exist_ok=True)

    title = concept_title if concept_title is not None else Path(name).name

    y = make_yaml()
    data = {
        "type": concept_type,
        "title": title,
        "description": "",
        "tags": [],
        "generated": {
            "by": "",
            "at": datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    }
    import io

    buf = io.StringIO()
    y.dump(data, buf)
    fm = buf.getvalue().rstrip("\n")
    content = f"---\n{fm}\n---\n\n"

    file_path.write_text(content, encoding="utf-8")
    _echo(ctx, f"Created concept '{file_path}'.")
    # Printed under --quiet too: validate and lint keep their warnings there as well.
    click.echo(
        f"Warning: 'generated.by' is empty in '{file_path}'. "
        "Set it to the author, such as 'human:<id>' or '<producer>/<version>'.",
        err=True,
    )


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.option(
    "--schema-db",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default=None,
    help="Override the built-in _schema directory inside the bundle.",
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Treat warnings as errors (exit 1 if any warning is present).",
)
@click.option(
    "--check-links",
    is_flag=True,
    default=False,
    help="Check x-okf-link targets in loaded schemas.",
)
@click.option(
    "--project-root",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Explicit project root for project-relative x-okf-link targets.",
)
@click.pass_context
def validate(
    ctx: click.Context,
    bundle_path: str,
    schema_db: str | None,
    strict: bool,
    check_links: bool,
    project_root: str | None,
) -> None:
    """Validate an OKF bundle.

    .. versionchanged:: 0.23.0
        ``W25`` to ``W28`` report a bundle that does not follow OKF 0.3; with no
        error and no ``--strict``, the last line then says so.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to validate.
        schema_db:
            Optional directory containing schemas that override the bundle schemas.
        strict:
            Whether warnings should cause validation to fail.
        check_links:
            Whether to check opt-in ``x-okf-link`` targets.
        project_root:
            Explicit root for project-relative file links.

    Examples:
        okf-schema validate --path bundle
        okf-schema validate --path bundle --strict
        okf-schema validate --path bundle --check-links --project-root project
    """
    try:
        report = validate_bundle(
            bundle_path,
            schema_db=schema_db,
            check_links=check_links,
            project_root=project_root,
        )
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)

    if report.is_conformant and not report.warnings and not report.infos:
        _echo(ctx, "Bundle is conformant (0 errors, 0 warnings).")
        ctx.exit(0)

    echo_findings(report, header=lambda text: _echo(ctx, text), unnamed="<bundle>")

    error_count = len(report.errors)
    warning_count = len(report.warnings)
    if error_count:
        click.echo(
            f"\nValidation failed: {error_count} error(s), {warning_count} warning(s).",
            err=True,
        )
        ctx.exit(1)
    elif strict and warning_count:
        msg = (
            f"\nValidation failed: {error_count} error(s), "
            f"{warning_count} warning(s) (strict mode)."
        )
        click.echo(msg, err=True)
        ctx.exit(1)
    elif any(warning.code in OKF_BREAK_CODES for warning in report.warnings):
        _echo(
            ctx,
            f"\nNo errors, but the bundle does not follow OKF 0.3 ({warning_count} warning(s)).",
        )
        ctx.exit(0)
    else:
        _echo(ctx, f"\nBundle is conformant ({warning_count} warning(s)).")
        ctx.exit(0)


# ---------------------------------------------------------------------------
# validate-md
# ---------------------------------------------------------------------------


@cli.command("validate-md")
@click.option(
    "--input",
    "input_patterns",
    multiple=True,
    required=True,
    help="Glob pattern(s) for markdown files to validate (e.g., '**/*.md'). "
    "Supports ** for recursive matching. Can be specified multiple times.",
)
@click.option(
    "--schemas-dir",
    required=True,
    help="Directory containing JSON/YAML schema files (named <type>.schema.{json|json5|yaml|yml}).",
)
@click.option(
    "--strict",
    is_flag=True,
    default=False,
    help="Treat warnings as errors (exit 1 if any warning is present).",
)
@click.option(
    "--check-links",
    is_flag=True,
    default=False,
    help="Check x-okf-link targets in loaded schemas.",
)
@click.option(
    "--bundle-root",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Bundle root for bundle-relative and filename-stem targets.",
)
@click.option(
    "--project-root",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Explicit project root for project-relative x-okf-link targets.",
)
@click.pass_context
def validate_md(
    ctx: click.Context,
    input_patterns: tuple[str, ...],
    schemas_dir: str,
    strict: bool,
    check_links: bool,
    bundle_root: str | None,
    project_root: str | None,
) -> None:
    """Validate standalone markdown files against JSON schemas.

    Validates one or more markdown files with frontmatter against provided schemas.
    This is useful for validating markdown outside of a full OKF bundle.

    Args:
        ctx:
            Active Click command context.
        input_patterns:
            Glob patterns selecting Markdown files to validate.
        schemas_dir:
            Directory containing the JSON or YAML schemas.
        strict:
            Whether warnings should cause validation to fail.
        check_links:
            Whether to check opt-in ``x-okf-link`` targets.
        bundle_root:
            Bundle root for bundle-relative and filename-stem file links.
        project_root:
            Explicit root for project-relative file links.

    Examples:
        okf-schema validate-md --input 'notes/**/*.md' --schemas-dir ./schemas
        okf-schema validate-md --input '*.md' --input 'docs/**/*.md' --schemas-dir ./schemas
        okf-schema validate-md --input '*.md' --schemas-dir ./schemas --check-links
    """
    try:
        report = validate_markdown_files(
            list(input_patterns),
            schemas_dir,
            check_links=check_links,
            bundle_root=bundle_root,
            project_root=project_root,
        )
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)

    if report.is_conformant and not report.warnings and not report.infos:
        _echo(ctx, "All files validated successfully (0 errors, 0 warnings).")
        ctx.exit(0)

    echo_findings(report, header=lambda text: _echo(ctx, text), unnamed="<unknown>")

    error_count = len(report.errors)
    warning_count = len(report.warnings)
    if error_count:
        click.echo(
            f"\nValidation failed: {error_count} error(s), {warning_count} warning(s).",
            err=True,
        )
        ctx.exit(1)
    elif strict and warning_count:
        msg = (
            f"\nValidation failed: {error_count} error(s), "
            f"{warning_count} warning(s) (strict mode)."
        )
        click.echo(msg, err=True)
        ctx.exit(1)
    else:
        _echo(ctx, f"\nValidation passed: {warning_count} warning(s).")
        ctx.exit(0)


# ---------------------------------------------------------------------------
# lint
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.option("--check", is_flag=True, help="Check if files would change; do not modify.")
@click.option("--diff", is_flag=True, help="Show unified diff without modifying files.")
@click.option(
    "--links/--no-links",
    is_flag=True,
    default=True,
    help="Update links and backlinks frontmatter fields from markdown body.",
)
@click.option(
    "--link-projection/--no-link-projection",
    default=True,
    help="Generate the Links sections and status declared by schema projection annotations.",
)
@click.pass_context
def lint(
    ctx: click.Context,
    bundle_path: str,
    check: bool,
    diff: bool,
    links: bool,
    link_projection: bool,
) -> None:
    """Lint frontmatter: convert block-style lists to inline.

    Normalizes YAML frontmatter by converting block-style (multi-line) lists to
    inline notation, moving a legacy ``timestamp`` to ``generated.at`` and removing
    trailing spaces.  This keeps frontmatter compact, which is important for
    coding agents that load only the first *n* lines of a file.  ``sources``,
    ``verified`` and ``parameters`` stay in block form.

    Only the lines of the keys it changes are written again: quotes, spacing,
    comments, key order and every nested list keep their exact bytes. An inline list
    is never touched, and nested lists are never flattened.

    With ``--links/--no-links`` (default: ``--links``), also updates ``links``
    (outgoing) and ``backlinks`` (incoming) frontmatter fields
    based on internal markdown links found in each concept's body; the
    generated Links section is not scanned.

    With ``--link-projection/--no-link-projection`` (default: on), maintains the
    generated Links section of each field whose ``x-okf-link`` carries a
    ``link-projection`` label, and ``status`` from an ``x-okf-status-projection``.

    Every ``log.md`` heading must be exactly ``## YYYY-MM-DD``, newest first, one
    per date: ``W5`` and ``W18`` are printed, and ``--check`` fails on them.

    ``W25`` to ``W28`` (a bundle that does not follow OKF 0.3) are printed like the
    other findings: ``lint`` rewrites nothing for them and ``--check`` does not fail
    on them.

    After its changes, ``lint`` prints every error and every warning it did not fix:
    the same findings as ``okf-schema validate`` run without options on the bundle it
    leaves. ``--check`` and ``--diff`` write nothing, so they print what ``validate``
    reports on the files as they are. Exit codes do not change: ``--check`` fails on a
    pending change and on ``W5`` or ``W18``, and a link leaving the bundle exits 2.

    .. versionchanged:: 0.17.0
        Add ``--link-projection`` and the ``log.md`` heading check.

    .. versionchanged:: 0.20.0
        Print every remaining finding, not only ``W5`` and ``W18``; nested lists are
        no longer flattened, and unchanged lines keep their bytes.

    .. versionchanged:: 0.23.0
        Print ``W25`` to ``W28``; a root ``index.md`` with a date that does not
        exist is left as written instead of stopping the command.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to lint.
        check:
            Whether to report changes without writing them.
        diff:
            Whether to print a unified diff without writing changes.
        links:
            Whether to synchronize link metadata from Markdown bodies.
        link_projection:
            Whether to maintain the projections declared by the schemas.

    Examples:
        okf-schema lint --path bundle
        okf-schema lint --path bundle --check --no-links
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-003
    try:
        results = lint_bundle(
            bundle_path, check=check, diff=diff, links=links, projection=link_projection
        )
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)
    except ProjectionError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(1)

    changed = [r for r in results if r.changed]
    try:
        report = validate_bundle(bundle_path)
    except BundleBoundaryError as exc:  # pragma: no cover - lint_bundle refused it first
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    # The headings of ``log.md`` are the one finding that fails ``--check``.
    log_findings = [f for f in report.warnings if f.code in {"W5", "W18"}]

    if diff:
        for r in changed:
            if r.diff:
                click.echo(r.diff)
        echo_findings(report, header=lambda text: _echo(ctx, text))
        ctx.exit(0)

    if check:
        if changed:
            for r in changed:
                _echo(ctx, f"Would lint: {r.path}")
        elif not log_findings:
            _echo(ctx, "All files are properly linted.")
        echo_findings(report, header=lambda text: _echo(ctx, text))
        ctx.exit(1 if changed or log_findings else 0)

    # In-place mode
    if changed:
        for r in changed:
            _echo(ctx, f"Linted: {r.path}")
        _echo(ctx, f"Linted {len(changed)} file(s).")
    else:
        _echo(ctx, "All files are already linted.")
    echo_findings(report, header=lambda text: _echo(ctx, text))


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------


@cli.command(name="list")
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.pass_context
def list_cmd(ctx: click.Context, bundle_path: str) -> None:
    """List all concepts in an OKF bundle.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream and is listed
        by its file name.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to list.
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-005
    try:
        concepts = list_bundle(bundle_path)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)

    for concept in concepts:
        stale_marker = (
            " [STALE]" if concept.stale else (" [STALE?]" if concept.stale_malformed else "")
        )
        click.echo(f"{concept.path}  {concept.type}  {concept.title}{stale_marker}")
    echo_unreadable(unreadable_findings(Path(bundle_path)))


# ---------------------------------------------------------------------------
# show
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.argument("concept_path")
@click.pass_context
def show(
    ctx: click.Context,
    bundle_path: str,
    concept_path: str,
) -> None:
    """Print a concept file exactly as stored.

    .. versionchanged:: 0.18.2
        Accept a concept name without ``.md`` or with a leading ``/``,
        and refuse a path that leaves the bundle.

    .. versionchanged:: 0.19.0
        Print the stored bytes instead of a rewritten frontmatter and the body.
        The trust tier and staleness moved to ``okf-schema trust``.

    The concept name starts from the bundle root (a leading ``/`` is allowed),
    the ``.md`` extension is optional, and a path outside the bundle is refused.
    The file is not parsed or validated; nothing is added to it.
    Use ``okf-schema trust`` for its trust tier and staleness.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle containing the concept.
        concept_path:
            Name of the concept from the bundle root,
            or absolute disk path inside the bundle.

    Examples:
        okf-schema show --path bundle concepts/clock.md

        okf-schema show --path bundle concepts/clock
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-005
    try:
        target = _resolve_concept_file(bundle_path, concept_path)
    except (FileNotFoundError, NotADirectoryError) as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)

    # Bytes, not text: click.echo adds a newline, and a text stream translates "\n" on Windows.
    stdout = click.get_binary_stream("stdout")
    remaining = memoryview(target.read_bytes())
    # Unbuffered (python -u), the stream is raw: one write may take a part only, or return None.
    while remaining:
        remaining = remaining[stdout.write(remaining) or 0 :]
    stdout.flush()


# ---------------------------------------------------------------------------
# trust
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.argument("concept_path")
@click.pass_context
def trust(
    ctx: click.Context,
    bundle_path: str,
    concept_path: str,
) -> None:
    """Print a concept's trust tier and staleness.

    .. versionadded:: 0.19.0

    Prints ``trust: <tier>`` (``unverified``, ``machine-confirmed``
    or ``human-reviewed``, derived from the ``verified`` field)
    and, when ``stale_after`` has been reached, ``stale: true``. A
    ``stale_after`` that cannot be read prints ``stale: malformed``: the concept
    is not considered fresh.
    The concept is resolved as ``show`` resolves it.
    A file that is not valid UTF-8 is refused with exit 2.
    Nothing is written.

    .. versionchanged:: 0.23.0
        A concept holding a value that cannot be read gives ``E1`` on the error
        stream and ``trust: unverified``, instead of a traceback.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle containing the concept.
        concept_path:
            Name of the concept from the bundle root,
            or absolute disk path inside the bundle.

    Examples:
        okf-schema trust --path bundle concepts/clock
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-006
    try:
        target = _resolve_concept_file(bundle_path, concept_path)
        detail = show_bundle(bundle_path, concept_path)
    except (FileNotFoundError, NotADirectoryError) as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except UnicodeDecodeError:
        click.echo(f"Error: Concept file is not valid UTF-8: {target}", err=True)
        ctx.exit(2)

    if target.name not in RESERVED_FILES:
        finding = unreadable_file(target)
        if finding is not None:
            echo_unreadable([finding])

    click.echo(f"trust: {detail.trust_tier}")
    if detail.stale:
        click.echo("stale: true")
    elif detail.stale_malformed:
        click.echo("stale: malformed")


# ---------------------------------------------------------------------------
# index
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.pass_context
def index(ctx: click.Context, bundle_path: str) -> None:
    """Maintain the marked zone of every index.md in an OKF bundle.

    The command rewrites only what lies between the comments
    '<!-- okf:index:start -->' and '<!-- okf:index:end -->'; text outside them is
    never changed. An index without the comments gets the zone at the end
    (in place of a list that an earlier version generated). An index whose
    comments do not form one zone is skipped. The descriptions in the zone come
    from the concepts and the subdirectory introductions at each run, and
    replace text edited there. Warnings go to standard error,
    also with --quiet: a skipped index, and a list entry outside the zone whose
    link reaches no concept.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream. A concept is
        listed by its file name; an ``index.md`` that is not UTF-8 is left as it
        is and counted as skipped.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to index.
    """
    # @implements_req SwRS-OKFSCHEMA-CORE-004
    try:
        updates = index_bundle(bundle_path)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)

    for update in updates:
        for warning in update.warnings:
            click.echo(f"Warning: {warning}", err=True)
    echo_unreadable(unreadable_findings(Path(bundle_path), reserved=("index.md",)))

    updated = sum(1 for u in updates if u.action == "updated")
    created = sum(1 for u in updates if u.action == "created")
    unchanged = sum(1 for u in updates if u.action == "unchanged")
    skipped = sum(1 for u in updates if u.action == "skipped")

    _echo(ctx, f"{updated} updated, {created} created, {unchanged} unchanged, {skipped} skipped")


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


def _health_score(s: BundleStats) -> tuple[int, list[str]]:
    """Return a health score (0-100) and a list of issue strings."""
    score = 100
    issues: list[str] = []

    if s.broken_links:
        penalty = min(10 * s.broken_links, 30)
        score -= penalty
        issues.append(f"{s.broken_links} broken link{'s' if s.broken_links > 1 else ''}")

    if s.files_without_frontmatter:
        penalty = min(10 * s.files_without_frontmatter, 30)
        score -= penalty
        plural = "s" if s.files_without_frontmatter > 1 else ""
        issues.append(f"{s.files_without_frontmatter} file{plural} without frontmatter")

    return max(score, 0), issues


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.pass_context
def stats(ctx: click.Context, bundle_path: str) -> None:
    """Show compact statistics for an OKF bundle.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream and is
        counted as a concept.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to summarize.
    """
    try:
        s = stats_bundle(bundle_path)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)

    # Summary line
    type_count = len(s.types_distribution)
    summary = (
        f"{s.total_files} file{'s' if s.total_files != 1 else ''} · "
        f"{s.total_concepts} concept{'s' if s.total_concepts != 1 else ''} · "
        f"{type_count} type{'s' if type_count != 1 else ''} · "
        f"{s.total_size:,} bytes"
    )
    click.echo(summary)

    # Frontmatter / links line (only if there is anything to report)
    if s.files_without_frontmatter or s.total_links:
        parts: list[str] = []
        if s.files_without_frontmatter:
            parts.append(f"{s.files_without_frontmatter} without frontmatter")
        if s.total_links:
            link_summary = f"{s.total_links} link{'s' if s.total_links != 1 else ''}"
            if s.broken_links:
                link_summary += f" ({s.broken_links} broken)"
            parts.append(link_summary)
        click.echo("  " + " · ".join(parts))

    # Types (skip if empty or only one type)
    if len(s.types_distribution) > 1:
        sorted_types = sorted(s.types_distribution.items(), key=lambda x: (-x[1], x[0]))
        click.echo("  Types:")
        for name, count in sorted_types:
            click.echo(f"    {name} {count}")

    # Tags (ranked by frequency, skip if empty)
    if s.tags_distribution:
        sorted_tags = sorted(s.tags_distribution.items(), key=lambda x: (-x[1], x[0]))
        click.echo("  Tags:")
        for tag, count in sorted_tags:
            click.echo(f"    {tag} {count}")

    # Health score
    score, issues = _health_score(s)
    if issues:
        click.echo(f"  Health: {score}% — {', '.join(issues)}")
    else:
        click.echo(f"  Health: {score}% — all clear")
    echo_unreadable(unreadable_findings(Path(bundle_path)))


# ---------------------------------------------------------------------------
# backlinks
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--path",
    "bundle_path",
    required=True,
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="Root directory of the OKF bundle.",
)
@click.argument("targets", nargs=-1, required=True)
@click.pass_context
def backlinks(
    ctx: click.Context,
    bundle_path: str,
    targets: tuple[str, ...],
) -> None:
    """List all concepts that link to the given target concept(s).

    One line is printed per backlink in the form ``target ← source``.
    Multiple target paths may be provided.  The ``.md`` extension is
    optional and will be added automatically if omitted.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream; the links
        that can be read are listed.

    Args:
        ctx:
            Active Click command context.
        bundle_path:
            Root directory of the bundle to inspect.
        targets:
            Bundle-relative target paths whose backlinks should be listed.

    Examples:
        okf-schema backlinks --path bundle concepts/clock
    """
    target_list = [t if t.endswith(".md") else f"{t}.md" for t in targets]
    try:
        results = backlinks_bundle(bundle_path, target_list)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:  # pragma: no cover
        click.echo(f"Error: {exc}", err=True)
        ctx.exit(2)

    # Group backlinks by target for ordered output
    by_target: dict[str, list[str]] = {t: [] for t in target_list}
    for r in results:
        by_target[r.target].append(r.source)

    for target in target_list:
        sources = by_target[target]
        if sources:
            for source in sources:
                click.echo(f"{target} ← {source}")
        else:
            click.echo(f"{target} ← ❌")
    echo_unreadable(unreadable_findings(Path(bundle_path)))


# Register the packaged skill command and kb subcommand group.
_register_install_skills(cli, "okf-schema")
cli.add_command(kb)
