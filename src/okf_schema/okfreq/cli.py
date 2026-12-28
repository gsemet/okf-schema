"""Click command-line interface for standalone requirements management.

The :func:`okfreq` command group initializes requirement bundles, creates
stakeholder and software requirements, validates their structure, scans
traceability markers, updates generated coverage fields, and writes reports.

Examples:
    Invoke the command through the installed console script::

        okfreq --help
        okfreq validate requirements --prose
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

import click

from okf_schema._internal.reading import Undecodable, decode_file, not_utf8_error
from okf_schema._internal.utils import BundleBoundaryError
from okf_schema.okfreq.core import (
    GUIDELINE_NAME,
    RequirementError,
    _MissingConfigError,
    bundle_path,
    create_requirement,
    graph,
    initialize_bundle,
    is_info_finding,
    is_warning_finding,
    lifecycle_field,
    load_config,
    load_requirements,
    marker_scan,
    merge_config,
    project_requirements,
    retire_requirement,
    supersede_requirement,
    update_coverage,
    validate_requirements,
    write_json_report,
    write_markdown_report,
    write_report_schema,
)
from okf_schema.okfreq.html_report import build_html_reports, check_targets, write_html_reports
from okf_schema.okfreq.move import UnusableMovesError, apply_move, plan_move, read_moves
from okf_schema.okfreq.purge import apply_purge, plan_purge
from okf_schema.okfreq.trace_compare import (
    TraceCompareError,
    UnknownOldIdError,
    compare_traces,
    read_mapping,
    read_trace,
)
from okf_schema.skill_cli import _register_install_skills


class _HelpCommand(click.Command):
    """Click command with the short and long help options enabled."""

    def __init__(
        self,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        """Initialize a command and add default help option names."""
        context_settings = kwargs.setdefault("context_settings", {})
        context_settings.setdefault("help_option_names", ["-h", "--help"])
        super().__init__(*args, **kwargs)


class _HelpGroup(click.Group):
    """Click group whose commands consistently accept ``-h`` and ``--help``."""

    command_class = _HelpCommand

    def invoke(self, ctx: click.Context) -> Any:
        """Render domain failures consistently for every requirements command.

        .. versionchanged:: 0.22.0
            A link under ``tiers/`` that leaves the bundle is refused with exit code 2 by
            every command that loads the requirements.
        """
        try:
            return super().invoke(ctx)
        except BundleBoundaryError as exc:
            # @implements_req SwRS-OKFSCHEMA-OKFREQ-014
            click.echo(f"Error: {_refusal(exc)}", err=True)
            raise click.exceptions.Exit(2) from exc
        except RequirementError as exc:
            raise _fail(exc) from exc


_GIVEN_FOLDER = "okfreq.folder"
"""Key of the folder the command was given, in the Click context."""


def _root(path: str) -> Path:
    """Resolve a command-line path to its requirements bundle root."""
    folder = Path(path).resolve()
    click.get_current_context().meta[_GIVEN_FOLDER] = folder
    return bundle_path(folder)


def _fail(exc: RequirementError) -> click.ClickException:
    """Convert a domain error into a Click command error."""
    message = str(exc)
    if isinstance(exc, _MissingConfigError):
        # @implements_req SwRS-OKFSCHEMA-OKFREQ-005
        message = (
            f"no config.yml in {click.get_current_context().meta[_GIVEN_FOLDER]}, nor in its "
            "requirements, .agents/requirements or .github/requirements folder"
        )
    return click.ClickException(message)


def _refusal(exc: BundleBoundaryError) -> str:
    """Return the refusal of a link leaving ``tiers/``, led by that folder."""
    return f"{exc.bundle}: {exc}"


@click.group(
    cls=_HelpGroup,
    context_settings={"help_option_names": ["-h", "--help"]},
)
def okfreq() -> None:
    """Create, validate, trace, and maintain OKF requirements."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-001


_register_install_skills(okfreq, "okfreq")


@okfreq.command("init")
@click.argument("path", default=".", type=click.Path())
@click.option(
    "--force",
    is_flag=True,
    help="Merge into a non-empty bundle and replace the installed guideline.",
)
def init(path: str, force: bool) -> None:
    """Initialize a requirements bundle below PATH.

    A new ``config.yml`` turns the wording rules on as warnings; an existing one is
    never replaced.

    .. versionchanged:: 0.22.0
        A new ``config.yml`` holds the ``wording`` rules.

    Args:
        path:
            Project or requirements-bundle path.
        force:
            Merge into a non-empty directory without replacing files, except
            ``guidelines/requirements.guidelines.md``, which is replaced by the
            packaged text. Put project rules in another file of ``guidelines/``.
    """
    try:
        root, outcome = initialize_bundle(Path(path).resolve(), force)
        click.echo(f"Created requirements bundle at {root}")
        guideline = root / "guidelines" / GUIDELINE_NAME
        click.echo(f"Guideline {outcome}: {guideline}")
    except RequirementError as exc:
        raise _fail(exc) from exc


@okfreq.group()
def new() -> None:
    """Create a native requirement."""


def _register_new(level: str, name: str) -> None:
    """Register a level-specific requirement creation command."""

    @new.command(name)
    @click.argument("title")
    @click.option(
        "--description",
        required=True,
        help="Normative EARS behavior containing one observable SHALL response.",
    )
    @click.option("--project", required=True)
    @click.option("--scope", "scope_name", default="default", show_default=True)
    @click.option("--origin", default="native", show_default=True)
    @click.option("--derives-from", multiple=True)
    @click.option(
        "--user-need",
        help="Stakeholder need for StRS only; rejected for derived tiers such as SwRS.",
    )
    @click.option(
        "--lifecycle",
        type=click.Choice(["draft", "proposed"]),
        default="draft",
        show_default=True,
        help="proposed when the change also delivers the implementation; draft otherwise.",
    )
    @click.option("--path", default=".", type=click.Path())
    def create(
        title: str,
        description: str,
        project: str,
        scope_name: str,
        origin: str,
        derives_from: tuple[str, ...],
        user_need: str | None,
        lifecycle: str,
        path: str,
    ) -> None:
        """Create one requirement of the registered level.

        .. versionchanged:: 0.18.0
            In mode ``linked-swrs-and-acceptance-paths``, the scaffold declares
            ``S<n>`` scenarios and ``scenarios:`` is pre-filled from them.

        .. versionchanged:: 0.22.0
            A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

        .. versionchanged:: 0.23.0
            A folder without ``config.yml`` is refused in one line, with exit code 1, instead of
            a traceback.

        Args:
            title:
                Concise statement of the requirement's subject.
            description:
                Normative EARS behavior containing a ``SHALL`` response.
            project:
                Owning project code.
            scope_name:
                Configured scope used for allocation and marker scanning.
            origin:
                Producer or source of the requirement.
            derives_from:
                Parent requirement IDs.
            user_need:
                Stakeholder need accepted only for an StRS.
            lifecycle:
                Initial lifecycle, ``draft`` or ``proposed``.
            path:
                Project or requirements-bundle path.

        Examples:
            Create a stakeholder requirement::

                okfreq new strs "A user reads the requirement coverage" \
                    --description "The tool SHALL produce readable reports." \
                    --project example \
                    --user-need "Users need to review requirement coverage."
        """
        try:
            target = create_requirement(
                _root(path),
                level,
                title,
                description,
                project=project,
                scope=scope_name,
                origin=origin,
                derives_from=list(derives_from),
                user_need=user_need,
                lifecycle=lifecycle,
            )
            click.echo(f"Created {target}")
            if level == "StRS":
                click.echo(
                    "Complete the generated stakeholder need and constraint gaps before review."
                )
            else:
                click.echo("Complete the generated scenarios and verification gaps before review.")
        except RequirementError as exc:
            raise _fail(exc) from exc


_register_new("StRS", "strs")
_register_new("SwRS", "swrs")


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
@click.option("--json", "as_json", is_flag=True)
@click.option(
    "--prose",
    is_flag=True,
    help="Enable optional prose warnings. Does not control the wording rules.",
)
@click.option(
    "--check-links", is_flag=True, help="Check x-okf-link targets in requirement schemas."
)
@click.option(
    "--project-root",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Explicit project root for project-relative x-okf-link targets.",
)
def validate(
    path: str,
    as_json: bool,
    prose: bool,
    check_links: bool,
    project_root: str | None,
) -> None:
    """Validate requirements, configuration, and derivation graph.

    Advisory prose warnings are reported separately and never change the exit
    status; only structural errors do. The exit code is 1 for an error. A link inside
    ``tiers/`` that leaves the bundle is refused before anything is read, with exit
    code 2 and no other finding; ``--json`` then lists the refusal as the only error.

    A requirement of a leaf tier that is in force, not exempt, and without an
    implementation marker or a test marker is the warning ``W006``, or an error when
    ``config.yml`` sets ``missing_markers: error``.

    A rule of ``wording`` in ``config.yml`` that a requirement breaks is the warning
    ``W007``, or an error for a rule at level ``error``. ``--prose`` does not control these
    rules.

    .. versionchanged:: 0.23.0
        An error whose path starts with ``W`` is no longer counted as a warning.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    .. versionchanged:: 0.22.0
        Runs the wording rules and reports ``W007``, or an error for a rule at level
        ``error``. A wrong setting is refused with exit code 1.

    .. versionchanged:: 0.22.0
        Scans the markers in every mode and reports ``W006``, or an error at
        ``missing_markers: error``.

    .. versionchanged:: 0.22.0
        A Windows junction is refused like a symbolic link, and the refusal is
        reported alone, even when the requirements have other errors.

    .. versionchanged:: 0.22.0
        A wrong ``scopes.<scope>.follows`` of ``config.yml`` or a wrong
        ``known_deviation`` is an error, and a deviation in a scope that follows no
        standard is the warning ``W008``.

    .. versionchanged:: 0.20.0
        Runs the OKF 0.3 checks of ``okf-schema validate`` on ``tiers/``, prints each
        error, and exits 2 for a link that leaves the bundle. A wrong ``title``,
        ``description`` or ``apart`` of a scope is an error, and a described scope that
        no requirement has is the warning ``W005``.

    .. versionchanged:: 0.18.0
        In mode ``linked-swrs-and-acceptance-paths``, also scans the markers and
        fails on fragment errors, malformed ``scenarios:``, ``@accepts_req`` on a
        SwRS and a SwRS schema that does not refuse ``accepted_in_files``. It
        always prints ``W003`` (live StRS without ``scenarios:``) and ``W004``
        (live StRS without an acceptance test, unless justifiably waived).

    Args:
        path:
            Project or requirements-bundle path.
        as_json:
            Emit a structured JSON result.
        prose:
            Include advisory EARS prose warnings.
        check_links:
            Whether to check opt-in ``x-okf-link`` targets.
        project_root:
            Explicit root for project-relative file links.

    Examples:
        Validate a bundle and include prose diagnostics::

            okfreq validate requirements --prose
    """
    try:
        findings = validate_requirements(
            _root(path),
            prose=prose,
            check_links=check_links,
            project_root=Path(project_root) if project_root else None,
        )
    except RequirementError as exc:
        raise _fail(exc) from exc
    except BundleBoundaryError as exc:
        if as_json:
            refused = {"errors": [_refusal(exc)], "warnings": [], "infos": [], "requirements": 0}
            click.echo(json.dumps(refused, indent=2))
        raise
    warnings = [finding for finding in findings if is_warning_finding(finding)]
    infos = [finding for finding in findings if is_info_finding(finding)]
    errors = [finding for finding in findings if finding not in warnings and finding not in infos]
    result = {
        "errors": errors,
        "warnings": warnings,
        "infos": infos,
        "requirements": len(load_requirements(_root(path))),
    }
    if as_json:
        click.echo(json.dumps(result, indent=2))
    else:
        click.echo(
            f"{result['requirements']} requirements, {len(errors)} errors, {len(warnings)} warnings"
        )
        for warning in warnings:
            click.echo(warning)
        for info in infos:
            click.echo(info)
        for error in errors:
            click.echo(f"Error: {error}", err=True)
    if errors:
        raise click.exceptions.Exit(1)


def _run_validation(
    path: str,
    *,
    prose: bool = False,
    check_links: bool = False,
    project_root: str | None = None,
) -> list[str]:
    """Run validation for commands that only need an exit status.

    Warnings are always printed because link-check warnings describe checks
    that were skipped, independently of advisory prose warnings.

    Returns:
        The warnings and informational findings.
    """
    root = _root(path)
    findings = validate_requirements(
        root,
        prose=prose,
        check_links=check_links,
        project_root=Path(project_root) if project_root else None,
    )
    notes = [
        finding for finding in findings if is_warning_finding(finding) or is_info_finding(finding)
    ]
    for finding in notes:
        click.echo(finding)
    errors = [finding for finding in findings if finding not in notes]
    if errors:
        raise click.ClickException("\n".join(errors))
    return notes


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
@click.option(
    "--prose",
    is_flag=True,
    help="Also report advisory EARS prose warnings. Does not control the wording rules.",
)
@click.option("--check", is_flag=True, help="Fail on stale indexes without writing them.")
@click.option("--diff", "show_diff", is_flag=True, help="Preview index changes without writing.")
@click.option(
    "--check-links", is_flag=True, help="Check x-okf-link targets in requirement schemas."
)
@click.option(
    "--project-root",
    type=click.Path(file_okay=False, dir_okay=True),
    default=None,
    help="Explicit project root for project-relative x-okf-link targets.",
)
def lint(
    path: str,
    prose: bool,
    check_links: bool,
    project_root: str | None,
    check: bool,
    show_diff: bool,
) -> None:
    """Validate requirements and refresh generated navigation and OKF projections.

    The findings are those of ``validate``. An error, a missing marker at
    ``missing_markers: error`` or a wording rule at level ``error`` included, stops the
    command before anything is written.

    .. versionchanged:: 0.22.0
        Reports ``W007`` for a wording rule of ``config.yml``, which ``--check`` does not
        count as a failure.

    .. versionchanged:: 0.13.0
        Refresh all requirement-directory indexes, preserving authored content.
        ``--check`` and ``--diff`` preview changes without writing.

    .. versionchanged:: 0.13.0
        Link-check warnings are emitted even when ``--prose`` is not enabled.

    .. versionchanged:: 0.17.0
        Refresh the OKF projection of each requirement (Links section, ``status``,
        ``verified``); ``--check`` also fails on a stale projection and on a
        ``log.md`` heading that is not ``## YYYY-MM-DD``, newest first (W5, W18).

    .. versionchanged:: 0.20.0
        Reports the same findings as ``validate`` for the scopes, ``W005`` included,
        which ``--check`` does not count as a failure.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle, a Windows junction included, is
        refused with exit code 2, and the refusal is reported alone.

    .. versionchanged:: 0.22.0
        Reports ``W006`` for a requirement in force without a marker, which ``--check``
        does not count as a failure; ``missing_markers: error`` makes it an error.
        Reports the same findings as ``validate`` for ``follows`` and ``known_deviation``,
        ``W008`` included, which ``--check`` does not count as a failure.

    .. versionchanged:: 0.23.0
        An error whose path starts with ``W`` is no longer counted as a warning.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
        prose:
            Print advisory EARS prose warnings before structural validation.
        check_links:
            Whether to check opt-in ``x-okf-link`` targets.
        project_root:
            Explicit root for project-relative file links.
        check:
            Exit non-zero if generated index blocks are stale, without writing.
        show_diff:
            Display the proposed index changes without writing.

    Examples:
        Refresh navigation, then verify it in CI::

            okfreq lint requirements
            okfreq lint requirements --check
    """
    from okf_schema.okfreq.navigation import lint_indexes

    if check and show_diff:
        raise click.UsageError("Use either --check or --diff, not both")
    notes = _run_validation(path, prose=prose, check_links=check_links, project_root=project_root)
    changed = lint_indexes(_root(path), check=check, show_diff=show_diff)
    click.echo(f"{len(changed)} indexes {'would change' if check or show_diff else 'updated'}")
    projected = project_requirements(_root(path), check=check, show_diff=show_diff)
    click.echo(
        f"{len(projected)} requirement OKF projections "
        f"{'would change' if check or show_diff else 'updated'}"
    )
    log_findings = [note for note in notes if note.startswith(("W5 ", "W18 "))]
    if check and (changed or projected or log_findings):
        raise click.exceptions.Exit(1)


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
def index(path: str) -> None:
    """Print stable requirement IDs.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    Args:
        path:
            Project or requirements-bundle path.
    """
    for identifier in sorted(load_requirements(_root(path))):
        click.echo(identifier)


@okfreq.command()
@click.argument("query")
@click.argument("path", default=".", type=click.Path())
def search(query: str, path: str) -> None:
    """Search requirement IDs, titles, and descriptions.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    Args:
        query:
            Case-insensitive text to find.
        path:
            Project or requirements-bundle path.
    """
    query_lower = query.casefold()
    for identifier, (_, data, _) in load_requirements(_root(path)).items():
        haystack = " ".join(str(data.get(key, "")) for key in ("id", "title", "description"))
        if query_lower in haystack.casefold():
            click.echo(identifier)


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
@click.option("--json", "as_json", is_flag=True)
def trace(path: str, as_json: bool) -> None:
    """Scan configured source and test directories for markers.

    .. versionchanged:: 0.22.0
        ``--json`` gains ``marker_counts``, the last key: the number of markers of each
        verb, file and fragment, for every requirement. ``trace-compare`` reads it.

    .. versionchanged:: 0.18.0
        Also reads ``@accepts_req`` and the ``#S<n>`` fragment of test markers; the
        summary gains ``accepted: N`` and ``--json`` gains ``accepted`` and
        ``scenario_markers``.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    .. versionchanged:: 0.23.0
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
        as_json:
            Emit marker locations and diagnostics as JSON.
    """
    result = marker_scan(_root(path))
    summary = (
        f"implemented: {len(result['implemented'])}; "
        f"tested: {len(result['tested'])}; "
        f"accepted: {len(result['accepted'])}; "
        f"missing IDs: {len(result['missing_ids'])}"
    )
    click.echo(json.dumps(result, indent=2) if as_json else summary)


def _portable(text: str, stream: Literal["stdout", "stderr"]) -> str:
    """Return *text* on one line that the encoding of *stream* can write, escaped if need be.

    A redirected Windows output is often cp1252, which has no character for many paths.
    ``errors=None`` makes Click return the stream that ``echo`` writes to; with its
    ``strict`` default it may wrap a redirected output anew, in UTF-8.
    """
    encoding = click.get_text_stream(stream, errors=None).encoding or "utf-8"
    line = "\\n".join(text.splitlines())
    return line.encode(encoding, "backslashreplace").decode(encoding)


class _UnusableInput(click.ClickException):
    """Input that cannot be read: exit code 2, never mistaken for differences or a refusal."""

    exit_code = 2

    def __init__(self, message: str) -> None:
        """Keep the message on one line that standard error can write."""
        super().__init__(_portable(message, "stderr"))


# @implements_req SwRS-OKFSCHEMA-OKFREQ-021
@okfreq.command("trace-compare")
@click.argument("before", type=click.Path(exists=True, dir_okay=False))
@click.argument("after", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--mapping",
    "mapping_file",
    required=True,
    type=click.Path(exists=True, dir_okay=False),
    help="JSON (.json) or YAML file of old requirement ID to new ID, or null.",
)
def trace_compare(
    before: str,
    after: str,
    mapping_file: str,
) -> None:
    """Check that two `okfreq trace --json` outputs hold the same evidence.

    .. versionadded:: 0.22.0

    BEFORE and AFTER are the saved traces; the mapping says which old requirement ID
    became which new ID. Exit code 0 when the files, marker counts and scenario
    fragments are the same, 1 when there are differences, 2 for unusable input.
    Only the three files are read, and no file is written.

    Args:
        before:
            Trace saved before the requirements were renumbered or merged.
        after:
            Trace saved afterwards.
        mapping_file:
            Mapping of old ID to new ID.

    Examples:
        Compare after a renumbering::

            okfreq trace-compare before.json after.json --mapping mapping.yml
    """
    try:
        result = compare_traces(read_trace(before), read_trace(after), read_mapping(mapping_file))
    except UnknownOldIdError as exc:
        raise _UnusableInput(f"{mapping_file}: {exc}") from exc
    except TraceCompareError as exc:
        raise _UnusableInput(str(exc)) from exc
    for line in result.differences:
        click.echo(_portable(line, "stdout"))
    click.echo(result.summary)
    if result.differences:
        raise click.exceptions.Exit(1)


# @implements_req SwRS-OKFSCHEMA-OKFREQ-022
@okfreq.command("move")
@click.argument("identifier", required=False, metavar="[ID]")
@click.option("--scope", help="Target scope of ID, as named in config.yml.")
@click.option(
    "--from",
    "moves_file",
    type=click.Path(exists=True, dir_okay=False),
    help="JSON (.json) or YAML file of requirement ID to target scope.",
)
@click.option(
    "--mapping",
    "mapping_file",
    type=click.Path(dir_okay=False),
    help="Write the old-to-new ID mapping there instead of <bundle>/mappings/.",
)
@click.option("--path", default=".", type=click.Path())
@click.option("--yes", is_flag=True, help="Write the changes; without it, only preview them.")
def move(
    identifier: str | None,
    scope: str | None,
    moves_file: str | None,
    mapping_file: str | None,
    path: str,
    yes: bool,
) -> None:
    """Move requirement ID, or those of a file, to another scope.

    .. versionadded:: 0.22.0

    Each requirement gets the next ID of its target scope and keeps its UUID, text,
    lifecycle and approval. Relations, citations, links and markers follow, the old ID is
    retired and the trace is checked. Without --yes, the changes are only previewed. Exit
    code 0 for a preview or a completed move, 1 for a refusal or a failure, 2 for a usage
    error or an unusable --from file.

    .. versionchanged:: 0.23.0
        An empty ``scopes:`` key is refused as an unknown scope instead of a traceback.
        A folder of copies that cannot be removed adds one warning and changes no result.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        identifier:
            ID of the one requirement to move, with --scope.
        scope:
            Its target scope.
        moves_file:
            Bulk mode: a mapping of requirement ID to target scope.
        mapping_file:
            Where to write the old-to-new ID mapping.
        path:
            Project or bundle folder.
        yes:
            Write the changes.

    Examples:
        Preview, then move one requirement::

            okfreq move SwRS-DEMO-CORE-004 --scope export
            okfreq move SwRS-DEMO-CORE-004 --scope export --yes
    """
    if moves_file is not None:
        if identifier is not None or scope is not None:
            raise click.UsageError("--from takes neither ID nor --scope.")
        try:
            requests = read_moves(moves_file)
        except UnusableMovesError as exc:
            raise _UnusableInput(str(exc)) from exc
    elif identifier is not None and scope is not None:
        requests = [(identifier, scope)]
    else:
        raise click.UsageError("Give ID with --scope, or --from FILE.")
    plan = plan_move(_root(path), requests, source=moves_file, mapping_file=mapping_file)
    closing = apply_move(plan) if yes else ["Nothing was written. Pass --yes to apply."]
    for line in [*plan.report, *closing]:
        click.echo(_portable(line, "stdout"))


# @implements_req SwRS-OKFSCHEMA-OKFREQ-025
@okfreq.command("purge")
@click.option("--scope", help="Purge this scope only; without it, every scope.")
@click.option(
    "--mapping",
    "mapping_file",
    type=click.Path(dir_okay=False),
    help="Write the old-to-new ID mapping there instead of <bundle>/mappings/.",
)
@click.option("--path", default=".", type=click.Path())
@click.option("--yes", is_flag=True, help="Delete the files; without it, only preview.")
def purge(
    scope: str | None,
    mapping_file: str | None,
    path: str,
    yes: bool,
) -> None:
    """Delete every superseded or deprecated requirement, and map each to its replacement.

    .. versionadded:: 0.22.0

    Refused while a requirement that stays, or a source or test marker, cites one of
    them; every refusal is printed at once. Each ID joins retired_ids, a mapping file
    records the replacement in force, and the trace is checked. Archived requirements stay.
    Without --yes, the changes are only previewed. Exit code 0 for a preview, a completed
    purge or nothing to purge, 1 for a refusal or a failure.

    .. versionchanged:: 0.23.0
        A folder of copies that cannot be removed adds one warning and changes no result.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        scope:
            The one scope to purge; every scope without it.
        mapping_file:
            Where to write the old-to-new ID mapping.
        path:
            Project or bundle folder.
        yes:
            Delete the files.

    Examples:
        Preview, then purge one scope::

            okfreq purge --scope core
            okfreq purge --scope core --yes
    """
    plan = plan_purge(_root(path), scope=scope, mapping_file=mapping_file)
    closing: list[str] = []
    if plan.purged:
        closing = apply_purge(plan) if yes else ["Nothing was written. Pass --yes to purge."]
    for line in [*plan.report, *closing]:
        click.echo(_portable(line, "stdout"))


@okfreq.command("in-file")
@click.argument("file", type=click.Path(exists=True))
def in_file(file: str) -> None:
    """Show a requirement file.

    .. versionchanged:: 0.23.0
        A file that is not UTF-8 is refused in one line, instead of a traceback.

    Args:
        file:
            Existing requirement-document path.
    """
    text = decode_file(Path(file))
    if isinstance(text, Undecodable):
        raise click.ClickException(not_utf8_error(Path(file), text).message)
    click.echo(text)


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
def status(path: str) -> None:
    """Print lifecycle counts and health.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2,
        instead of being counted as an error.

    .. versionchanged:: 0.23.0
        ``errors`` counts an error whose path starts with ``W``.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
    """
    root = _root(path)
    requirements = load_requirements(root)
    lifecycle: dict[str, int] = {}
    field = lifecycle_field(load_config(root))
    for _, data, _ in requirements.values():
        value = str(data.get(field, "invalid"))
        lifecycle[value] = lifecycle.get(value, 0) + 1
    click.echo(
        json.dumps(
            {
                "requirements": len(requirements),
                "lifecycle": lifecycle,
                "errors": len(
                    [
                        f
                        for f in validate_requirements(root)
                        if not is_warning_finding(f) and not is_info_finding(f)
                    ]
                ),
            },
            indent=2,
        )
    )


@okfreq.command()
@click.argument("path", default=".", type=click.Path())
def scope(path: str) -> None:
    """Print configured scope mappings.

    .. versionchanged:: 0.20.0
        Prints the ``title``, ``description`` and ``apart`` of a scope that has them.

    .. versionchanged:: 0.22.0
        Prints the ``follows`` of a scope that has one.

    .. versionchanged:: 0.23.0
        Prints ``{}``, not ``null``, for an empty ``scopes:`` key.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
    """
    from okf_schema.okfreq.core import load_config

    click.echo(json.dumps(load_config(_root(path)).get("scopes") or {}, indent=2))


@okfreq.command("import")
@click.argument("source", type=click.Path(exists=True))
@click.option("--path", default=".", type=click.Path())
def import_config(source: str, path: str) -> None:
    """Import a configuration explicitly, preserving conflicts and unknown keys.

    .. versionchanged:: 0.23.0
        A wrong value that would be copied is refused with exit code 1 and ``config.yml`` is not
        written.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        source:
            Existing YAML configuration to import.
        path:
            Project or requirements-bundle path.
    """
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-006
    try:
        conflicts = merge_config(_root(path), Path(source))
    except RequirementError as exc:
        raise _fail(exc) from exc
    click.echo(f"Configuration imported; conflicts: {len(conflicts)}")
    for conflict in conflicts:
        click.echo(f"  conflict: {conflict}", err=True)


@okfreq.command("config-merge")
@click.argument("source", type=click.Path(exists=True))
@click.option("--path", default=".", type=click.Path())
def config_merge(source: str, path: str) -> None:
    """Explicitly merge SOURCE into the project configuration.

    .. versionchanged:: 0.23.0
        A wrong value that would be copied is refused with exit code 1 and ``config.yml`` is not
        written.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        source:
            Existing YAML configuration to merge.
        path:
            Project or requirements-bundle path.
    """
    try:
        conflicts = merge_config(_root(path), Path(source))
    except RequirementError as exc:
        raise _fail(exc) from exc
    click.echo(f"Configuration merged; conflicts: {len(conflicts)}")
    for conflict in conflicts:
        click.echo(f"  conflict: {conflict}", err=True)


@okfreq.command("update-coverage")
@click.argument("path", default=".", type=click.Path())
@click.option("--check", is_flag=True, help="Preview and do not write.")
@click.option("--diff", "show_diff", is_flag=True, help="Print unified diffs and do not write.")
def coverage(
    path: str,
    check: bool,
    show_diff: bool,
) -> None:
    """Explicitly update generated coverage fields.

    .. versionchanged:: 0.13.0
        ``--check`` exits non-zero when generated metadata is stale.

    .. versionchanged:: 0.18.0
        In mode ``linked-swrs-and-acceptance-paths``, writes ``tested_in_files`` and
        ``accepted_in_files`` on a StRS and lists only counting test files on a SwRS.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    .. versionchanged:: 0.23.0
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
        check:
            Preview the changed-file count without writing.
        show_diff:
            Print unified diffs without writing.

    Examples:
        Preview generated coverage changes::

            okfreq update-coverage requirements --check
    """
    changed = update_coverage(_root(path), check=check, show_diff=show_diff)
    click.echo(f"{len(changed)} files {'would change' if check or show_diff else 'updated'}")
    if check and changed:
        raise click.exceptions.Exit(1)


@okfreq.command("graph")
@click.argument("path", default=".", type=click.Path())
@click.option("--json", "as_json", is_flag=True)
def graph_command(path: str, as_json: bool) -> None:
    """Show authored and computed derivation, supersession and relation links.

    The plain output lists ``derived_by`` per requirement; ``--json`` adds
    ``derives_from``, ``superseded_by`` (one ID, or ``null``), ``replaced_by``
    (a list of IDs), ``supersedes``, ``relates_to`` and the graph errors.

    .. versionchanged:: 0.15.0
        ``--json`` includes supersession and ``relates_to`` edges.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    Args:
        path:
            Project or requirements-bundle path.
        as_json:
            Include errors and both edge directions in the JSON output.
    """
    result = graph(_root(path))
    click.echo(
        json.dumps(result, indent=2) if as_json else json.dumps(result["derived_by"], indent=2)
    )
    if result["errors"]:
        raise click.exceptions.Exit(1)


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
# @implements_req SwRS-OKFSCHEMA-OKFREQ-018
@okfreq.command("generate-report")
@click.argument("path", default=".", type=click.Path())
@click.option(
    "--output-json", type=click.Path(), help="Write the detailed JSON report to this path."
)
@click.option(
    "--output-summary-md", type=click.Path(), help="Write the Markdown summary to this path."
)
@click.option(
    "--html-single",
    type=click.Path(),
    help="Write the one-page, self-contained HTML report to this file.",
)
@click.option(
    "--html-site",
    type=click.Path(),
    help="Write the multi-page HTML site to this folder (its home page is index.html).",
)
@click.option(
    "--html-chunks",
    type=click.Path(),
    help="Write the page bodies and manifest.json, for another site to embed, to this folder.",
)
@click.option(
    "--require-diagrams",
    is_flag=True,
    help="Fail instead of warning when the use case diagrams cannot be drawn "
    "(okf-schema[diagrams] and Chromium missing).",
)
@click.option(
    "--folder-links",
    is_flag=True,
    help="With --html-chunks: leave index.html out of the links of the bodies and of "
    "search-index.js (core/SwRS-A-1/ instead of core/SwRS-A-1/index.html).",
)
def generate_report(
    path: str,
    output_json: str | None,
    output_summary_md: str | None,
    html_single: str | None,
    html_site: str | None,
    html_chunks: str | None,
    folder_links: bool,
    require_diagrams: bool,
) -> None:
    """Generate JSON and Markdown traceability reports, and optional HTML reports.

    .. versionchanged:: 0.18.0
        In mode ``linked-swrs-and-acceptance-paths`` the reports add the StRS path
        counters, acceptance tests, SwRS transitions and the ``Tested``,
        ``Accepted`` and ``Missing transitions`` columns.

    .. versionchanged:: 0.20.0
        ``format_version`` is 3: ``superseded_by`` is one ID or ``null`` and
        ``replaced_by`` lists IDs. ``--html-single`` and ``--html-site`` write a
        one-page report and a multi-page site; naming either one, or the JSON or
        Markdown options, writes only the files named. A scope that ``config.yml``
        describes shows its title and description in the reports, in the order of the
        file, and a scope with ``apart: true`` is listed under "Other areas".

    .. versionchanged:: 0.20.0
        ``--html-chunks`` writes the body of each page of the site, without head, header or
        footer, with ``manifest.json``, the stylesheet, the script and the search data, for
        another site to embed. It combines with every other output; the same folder as
        ``--html-site`` is refused.

    .. versionchanged:: 0.20.0
        ``--folder-links``, valid only with ``--html-chunks``, leaves ``index.html`` out of every
        link of the bodies and of the chunks' ``search-index.js``, and the manifest says so in
        ``links``. Given alone it is refused, and nothing is written. ``--html-site`` and
        ``--html-single`` keep their links.

    .. versionchanged:: 0.20.0
        The HTML reports draw each use case diagram as inline SVG, once, with colours that are CSS
        variables, when ``okf-schema[diagrams]`` and Chromium are installed. Without them the
        diagram keeps its Mermaid source and one warning goes to standard error.
        ``--require-diagrams`` turns that warning into an error and writes nothing. Mermaid
        refusing a diagram stops the run. A bundle without a diagram needs neither.

    .. versionchanged:: 0.21.0
        ``report_example`` of ``config.yml`` names the requirement of the home page's example;
        an HTML run warns on standard error when it cannot be shown. The code excerpts of the
        example show the file's line numbers, mark the marker line and are coloured by language.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2 and
        nothing is written, instead of being counted as an error in the reports.

    .. versionchanged:: 0.22.0
        The reports state, for each scope that follows a standard, the standard and the
        known deviations of its requirements that are not retired.

    .. versionchanged:: 0.23.0
        An error whose path starts with ``W`` is reported as an error, and an empty ``scopes:``
        key
        gives ``{}``, not ``null``, in the JSON report.
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        path:
            Project or requirements-bundle path.
        output_json:
            Optional path for the detailed JSON report.
        output_summary_md:
            Optional path for the Markdown summary.
        html_single:
            Optional file for the one-page HTML report.
        html_site:
            Optional folder for the HTML site. Its own files are overwritten without
            warning; other files in it are kept.
        html_chunks:
            Optional folder for the page bodies and ``manifest.json``. Its own files are
            overwritten without warning; other files in it are kept.
        folder_links:
            Write the links of the bodies and of their ``search-index.js`` as folders, without
            ``index.html``; needs ``html_chunks``.
        require_diagrams:
            Fail with exit code 1, and write nothing, when the use case diagrams cannot be drawn.
            Without effect on the Markdown and JSON reports.

    Examples:
        Write both report formats to explicit destinations::

            okfreq generate-report requirements \
                --output-json dist/requirements.json \
                --output-summary-md dist/requirements.md

        Write the one-page report and the site::

            okfreq generate-report requirements \
                --html-single dist/report.html \
                --html-site dist/site
    """
    if folder_links and not html_chunks:
        raise click.ClickException(
            "--folder-links needs --html-chunks: it sets the links of the chunks."
        )
    root = _root(path)
    single_file = Path(html_single) if html_single else None
    site_folder = Path(html_site) if html_site else None
    chunks_folder = Path(html_chunks) if html_chunks else None
    reports = build_html_reports(
        root,
        single=single_file is not None,
        site=site_folder is not None,
        chunks=chunks_folder is not None,
        folder_links=folder_links,
        require_diagrams=require_diagrams,
    )
    check_targets(single_file, site_folder, reports, chunks_folder)
    destinations = []
    if output_json:
        json_destination = Path(output_json)
        schema_destination = json_destination.with_suffix(".schema.json")
        destinations.extend([json_destination, schema_destination])
        write_json_report(root, json_destination)
        write_report_schema(schema_destination)
    if output_summary_md:
        destinations.append(Path(output_summary_md))
        write_markdown_report(root, Path(output_summary_md))
    if not destinations and single_file is None and site_folder is None and chunks_folder is None:
        json_destination = root.parent / "dist" / "requirements-report.json"
        schema_destination = root.parent / "dist" / "requirements-report.schema.json"
        markdown_destination = root.parent / "dist" / "requirements-report.md"
        destinations = [json_destination, schema_destination, markdown_destination]
        write_json_report(root, json_destination)
        write_report_schema(schema_destination)
        write_markdown_report(root, markdown_destination)
    destinations.extend(write_html_reports(reports, single_file, site_folder, chunks_folder))
    click.echo("Generated: " + ", ".join(str(destination) for destination in destinations))


@okfreq.command()
@click.argument("target")
@click.option("--path", default=".", type=click.Path())
@click.option("--yes", is_flag=True, help="Confirm the explicit lifecycle change.")
def archive(
    target: str,
    path: str,
    yes: bool,
) -> None:
    """Mark TARGET deprecated without deleting it.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    .. versionchanged:: 0.23.0
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        target:
            Stable ID of the requirement to deprecate.
        path:
            Project or requirements-bundle path.
        yes:
            Confirm the lifecycle change.

    Examples:
        Confirm and archive one requirement::

            okfreq archive SwRS-example-001 --path requirements --yes
    """
    if not yes:
        raise click.ClickException("archive is destructive to lifecycle state; pass --yes")
    _change_lifecycle(_root(path), target, "deprecated")


@okfreq.command()
@click.argument("target")
@click.option("--path", default=".", type=click.Path())
@click.option("--reason", help="Why the draft is discarded; recorded in the change log.")
@click.option("--yes", is_flag=True, help="Confirm the deletion.")
def retire(
    target: str,
    path: str,
    reason: str | None,
    yes: bool,
) -> None:
    """Delete the never-published draft TARGET and retire its ID forever.

    The ID is recorded in ``retired_ids`` of ``config.yml`` and in the tier
    ``log.md``, so ``okfreq new`` never allocates that number again. Refused
    when TARGET is not a draft or when another requirement or a source or test
    marker (``@implements_req``, ``@tests_req`` or ``@accepts_req``) references
    it; use ``archive`` or ``supersede`` for published requirements.

    .. versionadded:: 0.14.0

    .. versionchanged:: 0.18.0
        An ``@accepts_req`` marker naming TARGET also blocks the retirement.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    .. versionchanged:: 0.23.0
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        target:
            Stable ID of the draft requirement to delete.
        path:
            Project or requirements-bundle path.
        reason:
            Optional explanation appended to the change log entry.
        yes:
            Confirm the deletion.

    Examples:
        Discard a draft that was merged into another requirement::

            okfreq retire SwRS-example-007 --path requirements \
                --reason "Merged into SwRS-example-003" --yes
    """
    if not yes:
        raise click.ClickException("retire deletes the requirement file; pass --yes")
    root = _root(path)
    retire_requirement(root, target, reason=reason)
    click.echo(f"Retired {target}; its number will not be reused")
    click.echo("Run okfreq update-coverage and okfreq lint to refresh generated fields.")


@okfreq.command()
@click.argument("target")
@click.argument("replacements", nargs=-1, required=True)
@click.option("--path", default=".", type=click.Path())
@click.option("--yes", is_flag=True)
def supersede(
    target: str,
    replacements: tuple[str, ...],
    path: str,
    yes: bool,
) -> None:
    """Mark TARGET superseded by one or more REPLACEMENTS.

    The first replacement is the main one: its path from ``tiers/`` is written to
    ``superseded_by``, and the others, in the order given, to ``replaced_by``.
    Both fields replace any previous value, so ``replaced_by`` is removed when
    there is one replacement. Sets ``lifecycle: superseded``. Refused, with
    nothing written, when an ID is unknown, a replacement is TARGET itself or is
    repeated, or the replacements would make the supersession cyclic. Run
    ``okfreq update-coverage`` afterwards to refresh ``supersedes``.

    .. versionchanged:: 0.15.0
        Accepts several replacements and writes ``superseded_by`` as a list.

    .. versionchanged:: 0.20.0
        The first replacement goes to ``superseded_by`` as a path; the others go
        to ``replaced_by`` as IDs.

    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle is refused with exit code 2.

    .. versionchanged:: 0.23.0
        A folder without ``config.yml`` is refused in one line, with exit code 1, instead of a
        traceback.

    Args:
        target:
            Stable ID of the requirement to supersede.
        replacements:
            Stable IDs of the requirements that replace it; the first is the
            main replacement.
        path:
            Project or requirements-bundle path.
        yes:
            Confirm the lifecycle change.

    Examples:
        Confirm that one requirement is replaced by two others::

            okfreq supersede SwRS-old-001 SwRS-new-001 SwRS-new-002 \
                --path requirements --yes
    """
    if not yes:
        raise click.ClickException("supersede requires explicit confirmation with --yes")
    try:
        supersede_requirement(_root(path), target, list(replacements))
    except RequirementError as exc:
        raise _fail(exc) from exc
    click.echo(f"Updated {target}")
    click.echo(f"Main replacement (superseded_by): {replacements[0]}")
    if len(replacements) > 1:
        click.echo(f"Other replacements (replaced_by): {', '.join(replacements[1:])}")
    click.echo("Run okfreq update-coverage to refresh supersedes.")


def _change_lifecycle(
    root: Path,
    target: str,
    lifecycle: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """Change one requirement's lifecycle after explicit confirmation."""
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-007
    from okf_schema.okfreq.core import _atomic_write, _projected, _render_frontmatter

    requirements = load_requirements(root)
    if target not in requirements:
        raise click.ClickException(f"unknown requirement: {target}")
    file, _, text = requirements[target]
    field = lifecycle_field(load_config(root))
    rendered = _render_frontmatter(text, {field: lifecycle, **(extra or {})})
    _atomic_write(file, _projected(root, file, rendered))
    click.echo(f"Updated {target}")
