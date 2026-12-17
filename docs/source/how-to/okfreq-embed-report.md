(okfreq-embed-report)=
# Embed the okfreq report in another site

This guide walks one embedding from start to finish: your site has its own head, header, footer
and style, and the requirements report must appear inside it. It is a task guide. Every full list
(manifest keys, class names, colour settings, hooks) is in the
[report formats reference](../reference/okfreq-report-formats.md), which this page links to
instead of copying.

An agent gets the same steps, offline, from the `okfreq` skill (reference `embedding.md`),
installed with `okfreq install-skills`. A real host is this documentation: see the
[requirements report](../reference/requirements-report.md).

## 1. Generate the chunks

```console
okfreq generate-report requirements --html-chunks chunks
```

The folder holds `manifest.json` (written last), `index.html`, `<scope>/index.html`,
`<scope>/<ID>/index.html`, `viewer.css`, `viewer.js` and `search-index.js`. It does not hold
`mermaid.min.js` or any JSON Schema. The writer overwrites its own files and never deletes: a body
left by an earlier run is not in the manifest, so your site never shows it. Use a folder that is
not the folder of `--html-single` or `--html-site`.

## 2. Read the manifest and check the format number

Open `manifest.json` at the top of your build and check `manifest_format`
(`okfreq-report-manifest`) and `format_version` (**1**) before anything else. A number you do not
know stops the build with this message:

```text
okfreq report manifest: format 2 is not supported by this site (supported: 1).
```

- An **addition** (a key, a class, a setting) keeps the number: ignore what you do not know.
- A **removal or a rename** raises the number, and the release notes of that version say what
  replaces it.
- Default values (colours, fonts, spacing) are outside the number.

## 3. Place the pages

Read `pages[]`. For each entry, read the file named by `body` (relative to the manifest) and put
it in your page's main area. Take your page's title from `title`, its description from
`description` and its breadcrumb from `breadcrumb` (`target` is the `path` of another page, `null`
for the current one). Escape every value, except `scopes[].description_html`, which is safe HTML.

A body is one fragment inside one `<div class="okfreq-report">` wrapper: no doctype, `head`,
`body`, `main`, `script`, `style` or `link`. Keep that wrapper once per page. The reference lists
[the manifest](../reference/okfreq-report-formats.md) key by key.

## 4. Load the assets

Copy `viewer.css`, `search-index.js` and `viewer.js` to your site. Link `viewer.css` (before or
after your own stylesheet: any order works), then load `search-index.js` and `viewer.js`, in that
order, as classic scripts (not modules) at the end of the page.

## 5. Place the History and Search controls

Both are optional, and each works alone. The hooks are `#history` (a checkbox that shows the
retired requirements), `#search` (the search box, `hidden` at load, with the class
`okfreq-report`), `#search-open`, `#search-close`, `#q` and `#results`. `viewer.js` keeps the
state of History in the `localStorage` key `okfreq-history`.

`/` opens the search unless the reader types in a field. If your site uses `/` for its own search,
add `data-okfreq-slash="off"` to `#search`: the button and Escape keep working. Without the
elements there is no search and no script error. See
[the hooks](../reference/okfreq-report-formats.md) for the full table.

## 6. Restyle with variables

By default the report is neutral, with no warm tint, white and light only:

| Setting | Default | What it is |
|---|---|---|
| `--okfreq-ink` | `#000000` | text |
| `--okfreq-link` | `#333333` | links |
| `--okfreq-focus` | `#333333` | the focus ring |
| `--okfreq-p1` | `#555555` | path 1 of the map |
| `--okfreq-area-apart` | `#737373` | scopes set apart |

The other settings (backgrounds, greys, fonts, path 2 and 3, scenario kinds, scope colours) are
in [the colour settings](../reference/okfreq-report-formats.md). A brand usually sets
`--okfreq-ink`, `--okfreq-link`, `--okfreq-focus` and the backgrounds. `--okfreq-focus` sets the
focus ring of every control of the report, whatever the scope.

A full look needs variables only, set on `.okfreq-report` (and on `#search`, which carries that
class). For example, a warm cream palette:

```css
.okfreq-report {
  --okfreq-bg: #f6f1e7;
  --okfreq-paper: #fbf8f1;
  --okfreq-soft: #5d574b;
  --okfreq-line: #ddd5c3;
  --okfreq-faint: #cfc6b1;
  --okfreq-code-bg: #eee7d6;
  --okfreq-quote-bg: #f0e9d8;
  --okfreq-alt: #8a8272;
  --okfreq-ink: #2a2620;
  --okfreq-link: #9a4a2e;
  --okfreq-focus: #a85a3a;
  --okfreq-p1: #9a4a2e;       /* only if you want a coloured path 1 */
}
```

No class rule is needed. Keep 4.5:1 for text on the surfaces you choose.

## 7. Restyle with classes, when variables are not enough

A rule that names a class wins over `viewer.css` in either load order, with no `!important`:

```css
.okfreq-report .areas { display: grid; gap: .5rem; }
```

The groups of classes are listed in [the class names](../reference/okfreq-report-formats.md):
wrapper, scope and path colours; the home page; scope and use case pages; behaviour pages; the
map and its list; what the script sets; the search box. Select by class, never by tag or by
position. A host rule for bare elements does not reach the report. The known limit and its
correction are in [customise the report](../reference/okfreq-report-formats.md).

## 8. Light and dark

`viewer.css` is light only. For dark, set the same variables under your own condition, on
`.okfreq-report` and on `#search`, and place the dark block **after** the light one in your
stylesheet: on equal weight, the later rule wins.

```css
.okfreq-report, #search.okfreq-report { /* light (cream) settings, as in step 6 */ }

@media (prefers-color-scheme: dark) {
  .okfreq-report, #search.okfreq-report {
    --okfreq-bg: #111; --okfreq-paper: #1b1b1b; --okfreq-ink: #eee;
    --okfreq-soft: #aaa; --okfreq-line: #333; --okfreq-link: #8ab4f8;
    --okfreq-focus: #8ab4f8; --okfreq-code-bg: #222; --okfreq-quote-bg: #1f1f1f;
  }
}
```

A theme button sets the same settings under its own state, such as `[data-theme="dark"]`. This
documentation does so: `docs/source/_static/okfreq-report.css` maps the settings to Furo's
variables, so the report follows the light/dark button, and lightens the path, apart and scope
colours in its two dark blocks. Read it as a worked example.

## 9. Diagrams

`mermaid.min.js` is not delivered, and a use case's diagram is a `<pre class="mermaid">` holding
the Mermaid source. Either draw it at build time from `diagram` in the manifest and replace that
element with the SVG, or load a Mermaid script of your own in the page: it finds the `mermaid`
element. A host that draws nothing shows the source as text.

## 10. What to verify

- Pages against the manifest: every `body` exists, every page is written, no page is written that
  the manifest does not list.
- Links between pages, and to the home page.
- History: turn it on, see the retired entries, reload and see it kept; turn it off.
- Search: open it with its button and with `/` (or check `/` is left alone when turned off), type,
  follow a result, close with Escape.
- Play: press a Play button on a use case map; the dot walks the path.
- Diagrams: the source reads as text, or the drawing shows.
- Focus ring: Tab through the report and see your `--okfreq-focus` colour.
- Narrow screen: below 760 px the map becomes a list, with no horizontal scroll.
- Dark mode: text and the map stay readable.
- Console: no error in the browser console on any page.
