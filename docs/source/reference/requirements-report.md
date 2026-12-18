(okfreq-requirements-report)=
# This project's requirements report

okf-schema reports on its own requirements with `okfreq`, and publishes the report twice, so
that you can read it and see how simply it fits in another site.

| Publication | Address | Look | Updated |
|---|---|---|---|
| In this documentation | <a href="../requirements-report/index.html">requirements-report/index.html</a> | the documentation's theme (Furo), following its light/dark button | with the documentation: `/en/latest/` at each merge into `main`, `/en/stable/` from the release |
| Plain site | [gsemet.github.io/okf-schema](https://gsemet.github.io/okf-schema/) | the built-in theme: white, no dark mode | at each merge into `main`, so it can show requirements that are not in a released version yet |

```{raw} html
<p><a href="../requirements-report/index.html">Open the report in this documentation</a></p>
```

Both are built from the same requirements (`requirements/` in the repository) by the same
command, `okfreq generate-report`. The plain site is `--html-site`, which writes the whole site
with its own frame. The report in this documentation is `--html-chunks`, which writes only
the page bodies and a manifest; this documentation supplies the frame. To do the same in your
own site, follow the guide [Embed the okfreq report in another site](../how-to/okfreq-embed-report.md).

## How the embedding is done

The documentation is a Sphinx project, so the host is a small Sphinx extension, and nothing
else is needed:

1. [`_ext/okfreq_report.py`](https://github.com/gsemet/okf-schema/blob/main/docs/source/_ext/okfreq_report.py)
   runs `okfreq generate-report requirements --html-chunks <folder> --require-diagrams` when an HTML build starts,
   reads `manifest.json` and stops the build on a format number it does not know. It gives
   Sphinx one page per entry of the manifest and copies the three assets next to them.
2. [`_templates/okfreq-report.html`](https://github.com/gsemet/okf-schema/blob/main/docs/source/_templates/okfreq-report.html)
   extends the theme's page: the breadcrumb of the manifest, the History checkbox and the Search
   button, with the names of the contract, then the body and the search box.
3. [`_static/okfreq-report.css`](https://github.com/gsemet/okf-schema/blob/main/docs/source/_static/okfreq-report.css)
   gives the report the theme's colours and fonts by setting the `--okfreq-*` settings from the
   theme's variables, so it follows the light/dark button, and corrects the few rules of the
   theme that reach the report.

The extension uses only what the {ref}`report formats <okfreq-report-formats>` page documents:
the command, the manifest, the control names and the class names. That page also holds a page
to copy for a site that is not built with Sphinx.

## Limits

- The report's pages are not in the sidebar tree or the search of this documentation. The report
  has its own breadcrumb and its own search; the `/` key still opens the documentation's search,
  and the Search button opens the report's.
- The diagrams are drawn when the documentation is built, in Chromium, with colours that are
  `--okfreq-diagram-*` variables, so they follow the light/dark button with no script. The
  extension passes `--require-diagrams`: a build without `okf-schema[diagrams]` and Chromium
  fails instead of publishing source text.
- The plain site stays white when the reader's system is dark.
