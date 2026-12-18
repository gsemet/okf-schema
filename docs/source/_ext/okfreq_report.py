"""Sphinx extension that publishes an okfreq requirements report inside the documentation.

This is an example of a host site for ``okfreq generate-report --html-chunks``. It uses only
the documented contract (``docs/source/reference/okfreq-report-formats.md``): the command, the
manifest and the names of the controls. It does not import okfreq. For an HTML build it runs
the command, reads ``manifest.json``, gives Sphinx one page per manifest entry through the
``html-collect-pages`` event, and copies the three assets next to those pages.

The configuration value ``okfreq_report_bundle`` is the requirements folder to report on.
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
import weakref
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sphinx.application import Sphinx
from sphinx.errors import ExtensionError

SUPPORTED_FORMAT = 1
MANIFEST_FORMAT = "okfreq-report-manifest"
REPORT_DIR = "requirements-report"
TEMPLATE = "okfreq-report.html"

# The manifest each running build has read, kept here and not in the pickled environment.
_MANIFESTS: weakref.WeakKeyDictionary[Sphinx, dict[str, Any]] = weakref.WeakKeyDictionary()


def run_okfreq(bundle: Path, folder: Path) -> None:
    """Run ``okfreq generate-report <bundle> --html-chunks <folder> --require-diagrams``.

    The option makes a build without ``okf-schema[diagrams]`` and Chromium fail with okfreq's
    own error, instead of publishing the Mermaid source where a drawing is expected.

    Args:
        bundle: The requirements folder to report on.
        folder: The folder that receives the manifest, the bodies and the assets.

    Raises:
        ExtensionError: When the command is missing or fails; its error is in the message.
    """
    command = shutil.which("okfreq", path=str(Path(sys.executable).parent)) or shutil.which(
        "okfreq"
    )
    if command is None:
        raise ExtensionError(
            "okfreq report: the command okfreq is not installed in this environment."
        )
    result = subprocess.run(
        [
            command,
            "generate-report",
            str(bundle),
            "--html-chunks",
            str(folder),
            "--require-diagrams",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        error = (result.stderr or result.stdout).strip()
        raise ExtensionError(f"okfreq report: okfreq generate-report failed: {error}")


def read_manifest(folder: Path) -> dict[str, Any]:
    """Read ``manifest.json`` and stop the build when its format is not supported.

    Args:
        folder: The folder the command wrote.

    Returns:
        The manifest.

    Raises:
        ExtensionError: When the format or its number is not the supported one.
    """
    manifest: dict[str, Any] = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (
        manifest.get("manifest_format") != MANIFEST_FORMAT
        or manifest.get("format_version") != SUPPORTED_FORMAT
    ):
        raise ExtensionError(
            f"okfreq report manifest: format {manifest.get('format_version')} "
            f"is not supported by this site (supported: {SUPPORTED_FORMAT})."
        )
    return manifest


def _chunks_folder(app: Sphinx) -> Path:
    return Path(app.outdir).parent / "okfreq-report-chunks"


def build_chunks(app: Sphinx) -> None:
    """Generate the report and keep its manifest, for an HTML build only."""
    if app.builder.name != "html":
        return
    bundle = app.config.okfreq_report_bundle
    if not bundle:
        return
    folder = _chunks_folder(app)
    shutil.rmtree(folder, ignore_errors=True)
    run_okfreq(Path(bundle), folder)
    _MANIFESTS[app] = read_manifest(folder)


def collect_pages(app: Sphinx) -> Iterator[tuple[str, dict[str, Any], str]]:
    """Give Sphinx one page per manifest entry, at ``requirements-report/<path>/index.html``."""
    manifest = _MANIFESTS.get(app)
    if manifest is None or app.builder.name != "html":
        return
    folder = _chunks_folder(app)
    for page in manifest["pages"]:
        path = page["path"]
        depth = len(path.split("/")) if path else 0
        root = "../" * depth
        crumbs = [
            {
                "text": crumb["text"],
                "href": None
                if crumb["target"] is None
                else f"{root}{crumb['target'] + '/' if crumb['target'] else ''}index.html",
            }
            for crumb in page["breadcrumb"]
        ]
        title = html.escape(page["title"])
        description = html.escape(page["description"] or "", quote=True)
        context = {
            "title": title,
            "metatags": f'<meta name="description" content="{description}">',
            "body": (folder / page["body"]).read_text(encoding="utf-8"),
            "okfreq_crumbs": crumbs,
            "okfreq_report_dir": REPORT_DIR,
            "okfreq_assets": manifest["assets"],
        }
        yield (f"{REPORT_DIR}/{path + '/' if path else ''}index", context, TEMPLATE)


def copy_assets(app: Sphinx, exception: Exception | None) -> None:
    """Copy the stylesheet, the script and the search data next to the report's pages."""
    manifest = _MANIFESTS.get(app)
    if exception is not None or manifest is None or app.builder.name != "html":
        return
    target = Path(app.outdir) / REPORT_DIR
    target.mkdir(parents=True, exist_ok=True)
    for name in manifest["assets"].values():
        shutil.copy(_chunks_folder(app) / name, target / name)


def setup(app: Sphinx) -> dict[str, Any]:
    """Register the configuration value and the three events."""
    app.add_config_value("okfreq_report_bundle", "", "env")
    app.connect("builder-inited", build_chunks)
    app.connect("html-collect-pages", collect_pages)
    app.connect("build-finished", copy_assets)
    return {"version": "1", "parallel_read_safe": True, "parallel_write_safe": True}
