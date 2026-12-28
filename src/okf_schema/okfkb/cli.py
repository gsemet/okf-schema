"""Click command group for KB (knowledge-base) subcommands.

Provides the ``kb`` group and its ``init``, ``install-skills``,
``new-finding``, and ``update`` subcommands, exposed as
``okf-schema kb`` and the standalone ``okfkb`` entry point.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import click

from okf_schema._internal.findings_output import echo_findings, echo_unreadable
from okf_schema._internal.utils import (
    BundleBoundaryError,
    unreadable_findings,
    use_utf8_output,
)
from okf_schema.api import update_bundle, validate_bundle
from okf_schema.okfkb import navigate
from okf_schema.okfkb.finding import new_finding as _new_finding
from okf_schema.okfkb.install import install_kb
from okf_schema.okfkb.scaffold import scaffold_kb
from okf_schema.skill_cli import _register_install_skills
from okf_schema.skill_installer import InstallationReport
from okf_schema.validator import OKF_BREAK_CODES

NOT_A_CONCEPT_CODE = "W19"
"""Warning code that is printed by ``validate`` but never fails it."""
NON_FAILING_CODES = frozenset({NOT_A_CONCEPT_CODE}) | OKF_BREAK_CODES
"""Warning codes that ``validate`` prints and never fails on (``W19``, ``W25`` to ``W28``)."""

# The ``okfkb`` script loads this module alone: a redirected Windows output must
# still take the arrows and the titles that the commands print.
# @implements_req SwRS-OKFSCHEMA-OKFKB-004#S7
use_utf8_output()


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


@click.group(
    cls=_HelpGroup,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def kb() -> None:
    """Knowledge base management commands."""
    # @implements_req SwRS-OKFSCHEMA-OKFKB-001


@kb.command()
@click.argument("path", default=".", type=click.Path())
@click.option("--force", is_flag=True, help="Overwrite existing files.")
def init(path: str, force: bool) -> None:
    """Scaffold a new knowledge-base bundle at PATH.

    PATH defaults to the current directory when omitted.

    Args:
        path:
            Destination directory for the knowledge base.
        force:
            Whether to overwrite files that already exist.

    """
    target = Path(path)
    try:
        scaffold_kb(target, force=force)
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    click.echo(f"Created knowledge base at {target}.")


def _install_kb_family(destination: Path) -> InstallationReport:
    """Install the packaged knowledge-base family through its facade."""
    # @implements_req SwRS-OKFSCHEMA-OKFKB-002
    return install_kb(destination)


_register_install_skills(kb, "okfkb", installer=_install_kb_family)


@kb.command("new-finding")
@click.argument("path", default=".", type=click.Path())
@click.option("--title", "-t", required=True, help="Short title for the finding.")
@click.option(
    "--description",
    "-d",
    default=None,
    help="One-line summary (defaults to title when omitted).",
)
@click.option(
    "--confidence",
    "-c",
    default="low",
    type=click.Choice(["low", "medium", "high", "confirmed"]),
    show_default=True,
    help="Confidence level at the time of recording.",
)
@click.option(
    "--context",
    default="No additional context recorded.",
    show_default=True,
    help="Background and assumptions at the time of recording.",
)
@click.option(
    "--tags",
    default="",
    help="Comma-separated keyword tags.",
)
def new_finding(
    path: str,
    title: str,
    description: str | None,
    confidence: str,
    context: str,
    tags: str,
) -> None:
    """Record a new Finding in the KB bundle at PATH.

    PATH defaults to the current directory when omitted.
    Creates findings/YYYY.MM.DD-HH.MM-<slug>.md with valid OKF frontmatter.

    Args:
        path:
            Knowledge-base bundle in which to create the finding.
        title:
            Short title for the finding.
        description:
            Optional one-line summary; defaults to ``title``.
        confidence:
            Confidence level assigned to the finding.
        context:
            Background and assumptions recorded with the finding.
        tags:
            Comma-separated keyword tags.

    Examples:
        okfkb new-finding --title "Stable clock" --confidence high --tags timing

    # @implements_req SwRS-OKFSCHEMA-OKFKB-003
    """
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []
    target = Path(path)
    try:
        filepath = _new_finding(
            target,
            title,
            description=description,
            confidence=confidence,
            context=context,
            tags=tag_list,
        )
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    click.echo(f"Created {filepath}")


@kb.command()
@click.argument("path", default=".", type=click.Path())
@click.option("--check", is_flag=True, help="Check if files would change; do not modify.")
@click.option("--diff", is_flag=True, help="Show unified diff without modifying files.")
@click.option(
    "--links/--no-links",
    is_flag=True,
    default=True,
    help="Update links and backlinks frontmatter fields from markdown body.",
)
def update(
    path: str,
    check: bool,
    diff: bool,
    links: bool,
) -> None:
    """Regenerate indexes and lint frontmatter in a knowledge base.

    This is equivalent to running ``okf-schema index`` followed by
    ``okf-schema lint`` — the recommended workflow after editing
    concepts in a knowledge base. The index step rewrites only the zone between
    ``<!-- okf:index:start -->`` and ``<!-- okf:index:end -->`` of each
    ``index.md``; the rest of the file is the author's. The descriptions in the
    zone come from the concepts and replace text edited there. A warning goes to
    standard error for an index skipped because its comments do not form one
    zone, and for a list entry outside the zone whose link reaches no concept.

    It then prints every error and every warning it did not fix, the findings of
    ``okfkb validate`` without ``--check-links``. ``--check`` and ``--diff`` write
    nothing, so they print what validation reports on the files as they are. These
    findings do not change the exit code.

    ``--check`` names each index that would change (``Would index:``) and each
    file that would be linted, and exits 1 when an index would be created or
    updated, a link to a superseded concept rewritten or a file linted.
    ``--diff`` shows the unified diff of each of these changes and exits 0.

    .. versionchanged:: 0.20.0
        Print every remaining finding.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` and keeps its bytes; the other
        files are updated, instead of a traceback.

    .. versionchanged:: 0.23.1
        ``--check`` and ``--diff`` no longer write anything, and report the
        indexes and the rewritten links too.

    Args:
        path:
            Root directory of the knowledge-base bundle.
        check:
            Whether to report changes without writing them.
        diff:
            Whether to print a unified diff without writing changes.
        links:
            Whether to synchronize link metadata from Markdown bodies.

    Examples:
        okfkb update knowledge
        okfkb update knowledge --check --no-links

    # @implements_req SwRS-OKFSCHEMA-OKFKB-004
    """
    target = Path(path)
    try:
        result = update_bundle(target, check=check, diff=diff, links=links)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)

    # Report superseded-link rewrites
    if result.superseded_rewrites:
        click.echo(f"Superseded links rewritten: {len(result.superseded_rewrites)}")
        for rw in result.superseded_rewrites:
            click.echo(f"  {rw.source}: {rw.old_target} → {rw.new_target}")
    if result.deferred_rewrites:
        click.echo(
            f"Superseded links deferred (needs manual review): {len(result.deferred_rewrites)}"
        )
        for dr in result.deferred_rewrites:
            click.echo(f"  {dr.superseded_doc}: {dr.reason}", err=True)

    # Report index updates
    for index_update in result.index_updates:
        for warning in index_update.warnings:
            click.echo(f"Warning: {warning}", err=True)
    updated = sum(1 for u in result.index_updates if u.action == "updated")
    created = sum(1 for u in result.index_updates if u.action == "created")
    unchanged = sum(1 for u in result.index_updates if u.action == "unchanged")
    skipped = sum(1 for u in result.index_updates if u.action == "skipped")
    click.echo(
        f"Index: {updated} updated, {created} created, {unchanged} unchanged, {skipped} skipped"
    )

    # Report lint results
    changed = [r for r in result.lint_results if r.changed]
    indexes = [u for u in result.index_updates if u.action in ("created", "updated")]

    if diff:
        for patch in [*result.rewrite_diffs, *(u.diff for u in indexes)]:
            if patch:
                click.echo(patch)
        for r in changed:
            if r.diff:
                click.echo(r.diff)
        _echo_remaining_findings(target)
        return

    if check:
        if indexes or changed or result.superseded_rewrites:
            root = target.expanduser().resolve()
            for index_update in indexes:
                click.echo(f"Would index: {root / index_update.path}")
            for r in changed:
                click.echo(f"Would lint: {r.path}")
            _echo_remaining_findings(target)
            sys.exit(1)
        click.echo("All files are properly linted.")
        _echo_remaining_findings(target)
        return

    if changed:
        for r in changed:
            click.echo(f"Linted: {r.path}")
        click.echo(f"Linted {len(changed)} file(s).")
    else:
        click.echo("All files are already linted.")
    _echo_remaining_findings(target)


def _echo_remaining_findings(target: Path) -> None:
    """Print what ``okfkb validate`` reports on *target*, the findings an update leaves.

    Args:
        target:
            Root directory of the knowledge-base bundle.
    """
    echo_findings(validate_bundle(target))


@kb.command()
@click.argument("path", default=".", type=click.Path())
@click.option("--check-links", is_flag=True, help="Check schema-annotated file targets.")
@click.option(
    "--project-root", type=click.Path(path_type=Path), help="Root for project-relative targets."
)
def validate(
    path: str,
    check_links: bool = False,
    project_root: Path | None = None,
) -> None:
    """Validate a knowledge base with strict mode (warnings as errors).

    .. versionchanged:: 0.13.0
        Optional annotated file checks reuse the generic validation API.

    This is equivalent to running ``okf-schema validate --strict``, except that
    ``W19`` (a ``.md`` file that is not a concept) and ``W25`` to ``W28`` (a
    bundle that does not follow OKF 0.3) are printed but do not fail: only the
    other warnings count. A link leaving the bundle is refused with exit 2.

    .. versionchanged:: 0.20.0
        ``W19`` does not fail the command; a path leaving the bundle exits 2.

    .. versionchanged:: 0.23.0
        ``W25`` to ``W28`` do not fail the command; with one of them, the success
        line says how many warnings do not fail.

    Args:
        path:
            Root directory of the knowledge-base bundle to validate.
        check_links:
            Whether to check schema-annotated file targets.
        project_root:
            Explicit root for project-relative targets.

    Examples:
        okfkb validate knowledge --check-links --project-root .
    """
    target = Path(path)
    try:
        report = validate_bundle(target, check_links=check_links, project_root=project_root)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except (FileNotFoundError, NotADirectoryError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)

    if report.is_conformant and not report.warnings and not report.infos:
        click.echo("Bundle is conformant (0 errors, 0 warnings).")
        return

    echo_findings(report)

    error_count = len(report.errors)
    warning_count = len(report.warnings)
    failing_count = sum(1 for w in report.warnings if w.code not in NON_FAILING_CODES)
    if error_count:
        click.echo(
            f"\nValidation failed: {error_count} error(s), {warning_count} warning(s).",
            err=True,
        )
        sys.exit(1)
    elif failing_count:
        click.echo(
            f"\nValidation failed: {error_count} error(s), "
            f"{failing_count} warning(s) (strict mode).",
            err=True,
        )
        sys.exit(1)
    elif any(w.code in OKF_BREAK_CODES for w in report.warnings):
        click.echo(
            f"\nValidation passed (0 errors, 0 failing warnings, "
            f"{warning_count} warning(s) that do not fail)."
        )
    elif warning_count:
        click.echo(
            f"\nBundle is conformant (0 errors, 0 failing warnings, "
            f"{warning_count} not-a-concept notice(s))."
        )
    else:
        click.echo("\nBundle is conformant (0 errors, 0 warnings).")


def _node_to_dict(node: navigate.KbNode) -> dict:
    """Serialise a :class:`KbNode` to a JSON-friendly dict."""
    return {
        "path": node.path,
        "tier": node.tier,
        "type": node.type,
        "title": node.title,
        "confidence": node.confidence,
        "status": node.status,
        "tags": node.tags,
        "timestamp": node.timestamp,
    }


def _echo_unreadable_nodes(bundle: Path) -> None:
    """Print ``E1`` for each file of *bundle* that holds a node and cannot be read."""
    echo_unreadable(
        [
            finding
            for finding in unreadable_findings(bundle)
            if finding.path is not None and finding.path.relative_to(bundle).parts[0] != "_schema"
        ]
    )


def _echo_node_table(nodes: list[navigate.KbNode]) -> None:
    """Print a compact table of nodes (tier, confidence, status, title)."""
    if not nodes:
        click.echo("No matching nodes.")
        return
    for node in nodes:
        conf = node.confidence or "-"
        status = node.status or "-"
        click.echo(f"{node.tier:<11} {conf:<9} {status:<12} {node.title}")
        click.echo(f"            {node.path}")


@kb.command()
@click.argument("text")
@click.argument("path", default=".", type=click.Path())
@click.option(
    "--tier",
    "tiers",
    multiple=True,
    help="Restrict search to a tier (repeatable), e.g. --tier findings.",
)
@click.option("--limit", default=10, show_default=True, help="Maximum results.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "json", "paths"]),
    default="table",
    show_default=True,
    help="Output format.",
)
def search(
    text: str,
    path: str,
    tiers: tuple[str, ...],
    limit: int,
    output_format: str,
) -> None:
    """Ranked keyword search across the KB bundle at PATH.

    Matches TEXT against titles, tags, type, context, and body.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream; the results
        of the other files are printed.

    Args:
        text:
            Search text matched against node content and metadata.
        path:
            Root directory of the knowledge-base bundle.
        tiers:
            Optional tiers to include in the search.
        limit:
            Maximum number of results to display.
        output_format:
            Output representation: ``table``, ``json``, or ``paths``.

    Examples:
        okfkb search "clock drift" knowledge --tier finding --limit 5
    """
    target = Path(path)
    try:
        hits = navigate.search(target, text, tiers=list(tiers) or None, limit=limit)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    _echo_unreadable_nodes(target)

    if output_format == "json":
        click.echo(
            json.dumps(
                [{**_node_to_dict(h.node), "score": h.score} for h in hits],
                indent=2,
            )
        )
        return
    if output_format == "paths":
        for hit in hits:
            click.echo(hit.node.path)
        return
    _echo_node_table([h.node for h in hits])


@kb.command()
@click.argument("node_id")
@click.argument("path", default=".", type=click.Path())
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["md", "json", "frontmatter"]),
    default="md",
    show_default=True,
    help="What to print.",
)
def get(
    node_id: str,
    path: str,
    output_format: str,
) -> None:
    """Fetch a single node by id or bundle-relative path from PATH.

    .. versionchanged:: 0.23.0
        A node whose file cannot be read gives ``E1`` on the error stream, no
        content and exit 1.

    Args:
        node_id:
            Node identifier or bundle-relative path to fetch.
        path:
            Root directory of the knowledge-base bundle.
        output_format:
            Output representation: ``md``, ``json``, or ``frontmatter``.

    Examples:
        okfkb get clock-drift knowledge --format json
    """
    target = Path(path)
    try:
        node = navigate.get(target, node_id)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except navigate.UnreadableNodeError as exc:
        echo_unreadable([exc.finding])
        sys.exit(1)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)

    if output_format == "json":
        click.echo(json.dumps({**_node_to_dict(node), "body": node.body}, indent=2))
        return
    if output_format == "frontmatter":
        click.echo(json.dumps(node.frontmatter, indent=2, default=str))
        return
    click.echo(f"# {node.title}  ({node.path})\n")
    click.echo(node.body.strip())


@kb.command()
@click.argument("tier")
@click.argument("path", default=".", type=click.Path())
@click.option("--status", default=None, help="Only include nodes with this status.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["md", "frontmatter", "titles"]),
    default="md",
    show_default=True,
    help="Output format.",
)
def read(
    tier: str,
    path: str,
    status: str | None,
    output_format: str,
) -> None:
    """Read a whole stable TIER at once from the KB bundle at PATH.

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream; the other
        nodes are printed.

    Args:
        tier:
            Tier whose nodes should be displayed.
        path:
            Root directory of the knowledge-base bundle.
        status:
            Optional lifecycle status used to filter nodes.
        output_format:
            Output representation: ``md``, ``frontmatter``, or ``titles``.

    Examples:
        okfkb read concepts knowledge --status active
    """
    target = Path(path)
    try:
        nodes = navigate.read_tier(target, tier, status=status)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    _echo_unreadable_nodes(target)

    if not nodes:
        click.echo("No matching nodes.")
        return

    if output_format == "titles":
        for node in nodes:
            click.echo(f"{node.path}\t{node.title}")
        return
    if output_format == "frontmatter":
        click.echo(json.dumps([_node_to_dict(n) for n in nodes], indent=2, default=str))
        return
    for node in nodes:
        click.echo(f"# {node.title}  ({node.path})\n")
        click.echo(node.body.strip())
        click.echo("\n---\n")


@kb.command()
@click.argument("expr")
@click.argument("path", default=".", type=click.Path())
@click.option("--limit", default=None, type=int, help="Maximum results.")
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["table", "json", "paths"]),
    default="table",
    show_default=True,
    help="Output format.",
)
def query(
    expr: str,
    path: str,
    limit: int | None,
    output_format: str,
) -> None:
    """Run a structured query over the KB bundle at PATH.

    EXPR is either a filter expression (e.g.
    "type:finding confidence:>=high tag:pll") or an arrow-traversal path
    (e.g. "finding[tag=pll] -> concept -> principle").

    .. versionchanged:: 0.23.0
        A file that cannot be read gives ``E1`` on the error stream; the results
        of the other files are printed.

    Args:
        expr:
            Filter or arrow-traversal expression to evaluate.
        path:
            Root directory of the knowledge-base bundle.
        limit:
            Optional maximum number of results to display.
        output_format:
            Output representation: ``table``, ``json``, or ``paths``.

    Examples:
        okfkb query "type:finding confidence:>=high" knowledge
    """
    target = Path(path)
    try:
        nodes = navigate.query(target, expr, limit=limit)
    except BundleBoundaryError as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(2)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        click.echo(f"Error: {exc}", err=True)
        sys.exit(1)
    _echo_unreadable_nodes(target)

    if output_format == "json":
        click.echo(json.dumps([_node_to_dict(n) for n in nodes], indent=2))
        return
    if output_format == "paths":
        for node in nodes:
            click.echo(node.path)
        return
    _echo_node_table(nodes)
