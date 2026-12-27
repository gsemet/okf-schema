"""Build and write the HTML reports of ``okfreq generate-report``.

They are ``--html-single``, ``--html-site`` and ``--html-chunks``.

The reports are built whole in memory from one model before anything is written, so a bundle
that cannot be read leaves every earlier file as it was. The site and chunks writers overwrite
their own files, create missing folders and never delete: a file they do not own stays, and
nothing links to a page of a requirement that is gone. The chunks writer writes
``manifest.json`` last, so a body left by an earlier run is not in the manifest.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, replace
from importlib import resources
from pathlib import Path

import click

from .core import RequirementError
from .html_diagrams import draw_diagrams
from .html_manifest import MANIFEST_NAME, body_path, build_manifest
from .html_model import Model, build_model
from .html_pages import Site, body, build_site_pages, search_script
from .html_single import render_single

_ASSETS = ("viewer.css", "viewer.js")
_SITE_ASSETS = ("site.css",)
_REPLACE_TRIES = 5


@dataclass
class HtmlReports:
    """The HTML reports of one run, built and not yet written."""

    single: bytes | None = None
    site: dict[str, bytes] | None = None
    chunks: dict[str, bytes] | None = None


def _asset(name: str) -> bytes:
    return (resources.files("okf_schema.okfreq") / "html_assets" / name).read_bytes()


def _site_from_model(model: Model, site: Site) -> dict[str, bytes]:
    """Return the files of the site by path under its folder: pages, assets, search data."""
    files = {
        f"{folder}/index.html" if folder else "index.html": text.encode("utf-8")
        for folder, text in site.pages.items()
    }
    for name in (*_ASSETS, *_SITE_ASSETS):
        files[name] = _asset(name)
    files["search-index.js"] = search_script(model).encode("utf-8")
    if site.needs_mermaid:
        files["mermaid.min.js"] = _asset("mermaid.min.js")
    return files


def _chunks_from_model(model: Model) -> dict[str, bytes]:
    """Return the files of the chunks folder by path: bodies, assets, search data, manifest.

    The manifest is the last entry, so the writer writes it last. Neither ``mermaid.min.js`` nor
    the manifest's schema is part of it. The pages are built here, with the links the model asks
    for, so that a run that also writes the site leaves the site's links as they are.
    """
    site = build_site_pages(model)
    files = {body_path(page.dir): body(page).encode("utf-8") + b"\n" for page in site.page_list}
    for name in _ASSETS:
        files[name] = _asset(name)
    files["search-index.js"] = search_script(model).encode("utf-8")
    manifest = build_manifest(model, site.page_list)
    files[MANIFEST_NAME] = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
    return files


# @implements_req SwRS-OKFSCHEMA-OKFREQ-016
# @implements_req SwRS-OKFSCHEMA-OKFREQ-018
def build_html_reports(
    root: Path,
    *,
    single: bool,
    site: bool,
    chunks: bool = False,
    folder_links: bool = False,
    require_diagrams: bool = False,
) -> HtmlReports:
    """Build the requested HTML reports in memory, from one model.

    .. versionadded:: 0.20.0
    .. versionchanged:: 0.21.0
        Prints one warning on standard error when ``report_example`` of ``config.yml`` cannot
        be shown.
    .. versionchanged:: 0.22.0
        A link under ``tiers/`` that leaves the bundle raises
        :class:`~okf_schema._internal.utils.BundleBoundaryError` before anything behind it
        is read.

    .. versionchanged:: 0.23.0
        A bundle without ``config.yml`` raises :class:`RequirementError` instead of
        ``FileNotFoundError``.

    Args:
        root:
            Bundle root.
        single:
            Build the one-page report.
        site:
            Build the multi-page site.
        chunks:
            Build the page bodies and their manifest.
        folder_links:
            Leave ``index.html`` out of the links of the chunks' bodies and ``search-index.js``;
            the site and the single page keep theirs.
        require_diagrams:
            Fail instead of warning when the use case diagrams cannot be drawn: the extra
            ``okf-schema[diagrams]`` or Chromium is missing.

    Returns:
        The reports; each is ``None`` when it was not asked for.

    Raises:
        RequirementError:
            If the bundle cannot be read or a scope or an ID is not a plain folder name, or
            ``folder_links`` is set without ``chunks``, Mermaid refuses a diagram, or
            ``require_diagrams`` is set and the diagrams cannot be drawn.
        BundleBoundaryError:
            If a link under ``tiers/`` leaves the bundle (see :func:`load_requirements`).
    """
    if folder_links and not chunks:
        raise RequirementError(
            "--folder-links needs --html-chunks: it sets the links of the chunks."
        )
    if not (single or site or chunks):
        return HtmlReports()
    model = build_model(root)
    # @implements_req SwRS-OKFSCHEMA-OKFREQ-016#S16
    if model.example_warning:
        click.echo(model.example_warning, err=True)
    model = replace(model, drawn=draw_diagrams(model, require=require_diagrams))
    pages = build_site_pages(model) if site else None
    return HtmlReports(
        single=render_single(model).encode("utf-8") if single else None,
        site=_site_from_model(model, pages) if site and pages else None,
        chunks=_chunks_from_model(replace(model, folder_links=folder_links)) if chunks else None,
    )


def _check_folder(option: str, needs: str, folder: Path, files: dict[str, bytes] | None) -> None:
    if folder.exists() and not folder.is_dir():
        raise RequirementError(f"{option}: {folder} is a file, not a folder.")
    for name in files or {}:
        target = folder / name
        if target.is_dir():
            raise RequirementError(f"{option}: {target} is a folder, but {needs} a file there.")
        for parent in target.parents:
            if parent == folder:
                break
            if parent.exists() and not parent.is_dir():
                raise RequirementError(f"{option}: {parent} is a file, but {needs} a folder there.")


def check_targets(
    single: Path | None,
    site: Path | None,
    reports: HtmlReports,
    chunks: Path | None = None,
) -> None:
    """Refuse a FILE that is a folder, a DIR that is a file, or a file landing on a folder.

    .. versionchanged:: 0.20.0
        Checks the folder of ``--html-chunks`` with the option's own name.

    The site and the chunks cannot share a folder, since both write ``index.html``.

    Raises:
        RequirementError:
            Naming the path that cannot be written.
    """
    if single is not None and single.is_dir():
        raise RequirementError(f"--html-single: {single} is a folder, not a file.")
    if site is not None and chunks is not None and site.resolve() == chunks.resolve():
        raise RequirementError(
            f"--html-site and --html-chunks need two different folders: {chunks}."
        )
    if site is not None:
        _check_folder("--html-site", "the site needs", site, reports.site)
    if chunks is not None:
        _check_folder("--html-chunks", "the pages need", chunks, reports.chunks)


def write_bytes(path: Path, data: bytes) -> None:
    """Write ``data`` to ``path`` byte for byte, through a temporary file of the same folder.

    Creates the missing parents; retries the final rename when the system refuses it for a moment.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(_REPLACE_TRIES):
            try:
                os.replace(name, path)
                return
            except PermissionError:
                if attempt == _REPLACE_TRIES - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    finally:
        if os.path.exists(name):
            os.unlink(name)


def write_html_reports(
    reports: HtmlReports,
    single: Path | None,
    site: Path | None,
    chunks: Path | None = None,
) -> list[Path]:
    """Write the built reports and return the files to announce.

    They are the single file, the site's home page and the manifest of the chunks, which is
    written after every body.

    Raises:
        RequirementError:
            If a file cannot be written; the message names it.
    """
    written: list[Path] = []
    try:
        if single is not None and reports.single is not None:
            write_bytes(single, reports.single)
            written.append(single)
        if site is not None and reports.site is not None:
            for name, data in reports.site.items():
                write_bytes(site / name, data)
            written.append(site / "index.html")
        if chunks is not None and reports.chunks is not None:
            for name, data in reports.chunks.items():
                write_bytes(chunks / name, data)
            written.append(chunks / MANIFEST_NAME)
    except OSError as error:
        raise RequirementError(f"Cannot write the HTML report: {error}") from error
    return written


__all__ = [
    "HtmlReports",
    "build_html_reports",
    "check_targets",
    "write_bytes",
    "write_html_reports",
]
