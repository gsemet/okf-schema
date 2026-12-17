"""Configure the Sphinx and MyST documentation build for okf-schema.

The configuration enables autodoc with Google-style Napoleon docstrings,
executable doctests, and MyST colon-fence directives.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add src/ to the path so autodoc can import okf_schema
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
# The local extension that publishes this repository's requirements report
sys.path.insert(0, str(Path(__file__).resolve().parent / "_ext"))

from okf_schema import __version__

# -- Project information -----------------------------------------------------
project = "okf-schema"
copyright = "2026, Gaetan Semet"  # noqa: A001
author = "Gaetan Semet"
release = __version__
version = __version__

# -- General configuration ---------------------------------------------------
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.doctest",
    "sphinx.ext.napoleon",
    "sphinx_autodoc_typehints",
    "sphinx_design",
    "sphinx_copybutton",
    "myst_parser",
    "sphinxcontrib.mermaid",
    "okfreq_report",
]

templates_path = ["_templates"]
exclude_patterns = ["_build", "_static/*.prompt.md", "Thumbs.db", ".DS_Store"]

# The requirements the report at requirements-report/ is built from
okfreq_report_bundle = str(Path(__file__).resolve().parents[2] / "requirements")

# -- Options for HTML output -------------------------------------------------
html_theme = "furo"
html_theme_options = {
    "source_repository": "https://github.com/gsemet/okf-schema",
    "source_branch": "main",
    "source_directory": "docs/source/",
}
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_js_files = ["changelog.js"]

# -- Autodoc configuration ---------------------------------------------------
autodoc_member_order = "bysource"
autodoc_typehints = "description"

# -- Napoleon configuration --------------------------------------------------
napoleon_google_docstring = True
napoleon_numpy_docstring = False
napoleon_include_init_with_doc = True

# -- MyST configuration ------------------------------------------------------
myst_enable_extensions = ["colon_fence"]
