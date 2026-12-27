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
for the current one). Escape every value, except `scopes[].description_html` and
`scopes[].known_deviations[].text_html`, which are safe HTML. The last one is on a scope that
follows a standard, with `follows` naming it.

The manifest also holds what your own home page needs, so you do not read the bodies for it:
`figures` (the overall counts and percentages, such as `fully_traceable_percent`, `paths`,
`scenarios`, `exemptions`, `retired` and `known_issues`), the same `figures` for each entry of
`scopes[]`, and for each entry of `requirements[]` its `file` (the requirement file, as a path
relative to the project root, such as `requirements/tiers/swrs/SwRS-CORE-003.md`),
`implemented_in_files`, `tested_in_files` and `known_issues` (the known limits, as text). Percentages carry two decimals (`33.33`) and are `null` when there is nothing to
count; round them for display as your site wants. All keys are in the
[manifest reference](../reference/okfreq-report-formats.md).

A body is one fragment inside one `<div class="okfreq-report">` wrapper: no doctype, `head`,
`body`, `main`, `script`, `style` or `link`. Keep that wrapper once per page. The reference lists
[the manifest](../reference/okfreq-report-formats.md) key by key.

## 4. Load the assets

Copy `viewer.css`, `search-index.js` and `viewer.js` to your site. Link `viewer.css` (before or
after your own stylesheet: any order works), then load `search-index.js` and `viewer.js`, in that
order, as classic scripts (not modules) at the end of the page.

If your host serves a folder as its index (`/core/` rather than `/core/index.html`), generate
the chunks with `--folder-links`:

```console
okfreq generate-report requirements --html-chunks chunks --folder-links
```

The links in the bodies and in `search-index.js` then end with a folder (`core/`, `../`) and the
manifest says `"links": "folder"`. Without the flag they end with `index.html` and the manifest
says `"links": "index"`. The flag is valid only with `--html-chunks`; the site and the single page
keep their links.

## 5. Place the History and Search controls

Both are optional, and each works alone. The hooks are `#history` (a checkbox that shows the
retired requirements), `#search` (the search box, `hidden` at load, with the class
`okfreq-report`), `#search-open`, `#search-close`, `#q` and `#results`. `viewer.js` keeps the
state of History in the `localStorage` key `okfreq-history`.

`/` opens the search unless the reader types in a field. If your site uses `/` for its own search,
add `data-okfreq-slash="off"` to `#search`: the button and Escape keep working. Without the
elements there is no search and no script error. See
[the hooks](../reference/okfreq-report-formats.md) for the full table.

The two texts the search shows are English by default. To show your language, set
`data-okfreq-hint` (the text before the reader types) and `data-okfreq-nothing` (the text when
nothing matches, where `{q}` stands for the query) on `#search`:

```html
<div id="search" class="okfreq-report" hidden
     data-okfreq-hint="Type to search"
     data-okfreq-nothing="No result for {q}">
```

The search field shows the focus ring of `--okfreq-focus` like every control. To hide the clear
button that some browsers draw in a search field, add to your stylesheet:

```css
.okfreq-report.search input::-webkit-search-cancel-button {
  -webkit-appearance: none;
  appearance: none;
}
```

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
focus ring of every control of the report, whatever the scope. `--okfreq-count` (default: the
value of `--okfreq-soft`) sets the colour of the counts beside the headings.

The code excerpts of the example card are the coloured part of this neutral look: muted hues for
comments (in italics), keywords, strings and names, and a grey marker line with a bar at its left.
To recolour them, set `--okfreq-code-comment`, `--okfreq-code-keyword`, `--okfreq-code-string`,
`--okfreq-code-number`, `--okfreq-code-name`, `--okfreq-code-line` (the line numbers) or
`--okfreq-code-mark` (the background of the marker line). No class rule is needed:

```css
.okfreq-report {
  --okfreq-code-keyword: #7a1f66;
  --okfreq-code-string: #1e5a2e;
  --okfreq-code-name: var(--okfreq-link);
}
```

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
    --okfreq-code-comment: #9ea7b3; --okfreq-code-keyword: #f28cb8;
    --okfreq-code-string: #83cc8e; --okfreq-code-name: #8ab4f8; --okfreq-code-mark: #2c3035;
  }
}
```

A theme button sets the same settings under its own state, such as `[data-theme="dark"]`. This
documentation does so: `docs/source/_static/okfreq-report.css` maps the settings to Furo's
variables, so the report follows the light/dark button, and lightens the path, apart, scope and
code excerpt colours in its two dark blocks. Read it as a worked example.

## 9. Diagrams

The diagrams are drawn when the report is generated, so a body holds `<figure class="ucd">` with
an `<svg role="img">` and no script runs in the browser. Drawing needs Chromium at generation
time: install `okf-schema[diagrams]`, run `playwright install chromium`, and add
`--require-diagrams` in a build that must fail rather than ship the Mermaid source. The colours of
a drawing are CSS variables, so the host recolours it with the same rule as the rest of the
report. Seven settings, each following a report colour (or another setting) until set:

| Setting | Follows | Colours |
|---|---|---|
| `--okfreq-diagram-fill` | `--okfreq-bg` | boxes, actors, use cases |
| `--okfreq-diagram-text` | `--okfreq-ink` | text |
| `--okfreq-diagram-border` | `--okfreq-line` | outlines of boxes |
| `--okfreq-diagram-line` | `--okfreq-soft` | lines, arrows, arrowheads |
| `--okfreq-diagram-alt` | `--okfreq-quote-bg` | alternative blocks and labels |
| `--okfreq-diagram-note` | `--okfreq-paper` | groups and clusters |
| `--okfreq-diagram-sticky` | `--okfreq-diagram-note` | the note of a sequence diagram |

A theme that sets the report colours of step 6 already recolours the diagrams. To tune them,
for instance on the cream palette of Studio:

```css
.okfreq-report {
  --okfreq-diagram-fill: #fbf8f1;
  --okfreq-diagram-text: #2a2620;
  --okfreq-diagram-border: #ddd5c3;
  --okfreq-diagram-line: #5d574b;
  --okfreq-diagram-alt: #f0e9d8;
  --okfreq-diagram-note: #f6f1e7;
  --okfreq-diagram-sticky: #fff5ad;
}
```

and in the dark block of step 8, the same seven names with dark values, for example
`--okfreq-diagram-fill: #1b1b1b; --okfreq-diagram-text: #eee; --okfreq-diagram-border: #333;
--okfreq-diagram-line: #aaa; --okfreq-diagram-alt: #1f1f1f; --okfreq-diagram-note: #222;
--okfreq-diagram-sticky: #3a3a2a;`.
Check that text, boxes, lines and notes keep 4.5:1 on both themes. Without a browser at
generation the body holds the source in `<pre class="mermaid">`, which a host may draw with a
Mermaid script of its own.

## 10. What to verify

- Pages against the manifest: every `body` exists, every page is written, no page is written that
  the manifest does not list.
- Diagrams: a drawing shows in the host's colours on the light and the dark theme.
- Links between pages, and to the home page.
- History: turn it on, see the retired entries, reload and see it kept; turn it off.
- Search: open it with its button and with `/` (or check `/` is left alone when turned off), type,
  follow a result, close with Escape.
- Play: press a Play button on a use case map; the dot walks the path.
- Diagrams: the source reads as text, or the drawing shows.
- Links: no link in a body ends with `index.html` when you generated with `--folder-links`.
- Focus ring: Tab through the report and see your `--okfreq-focus` colour.
- Narrow screen: below 760 px the map becomes a list, with no horizontal scroll.
- Dark mode: text and the map stay readable.
- Console: no error in the browser console on any page.
