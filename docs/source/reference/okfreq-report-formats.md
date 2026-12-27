(okfreq-report-formats)=
# Report formats: embed the report in another site

`okfreq generate-report` can give another site the report's page bodies and a JSON manifest
that describes them, so that the site adds its own head, header and footer, and restyles
anything inside the bodies. This page is the one place that states what such a site can rely on.
It covers two contracts, each with a format number:

| Contract | Number | Where |
|---|---|---|
| Embeddable report | `format_version` of `manifest.json`, **1** | `okfreq generate-report --html-chunks DIR` |
| JSON report | `format_version` of the report, **3** | `okfreq generate-report --output-json FILE` and its JSON Schema |

The command and its options are in the [okfreq CLI reference](okfreq-cli.md). A step-by-step
use is the [traceability tutorial](../tutorials/okfreq-traceability.md), and the task guide
[Embed the okfreq report in another site](../how-to/okfreq-embed-report.md) walks one embedding
from the folder to the checks. A real host is this
documentation: it builds its [requirements report](requirements-report.md) from
`--html-chunks`, with a small Sphinx extension, a template and a stylesheet that use only the
names of this page. An agent that
customises the report for a site gets the same facts from the `okfreq` skill (reference
`embedding.md`), installed with `okfreq install-skills`.

## The format numbers

- An **addition** keeps the number. A host ignores what it does not know: an unknown key in the
  manifest, an unknown class in a body, a new colour setting.
- A **removal or a rename** raises the number, and the release notes of that version say what
  went and what replaces it.
- A host that reads a number it does not know **stops its build**, with a message such as:

  ```text
  okfreq report manifest: format 2 is not supported by this site (supported: 1).
  ```

  The check is two lines at the top of the host's build: read `manifest_format` and
  `format_version` before anything else (the page to copy shows it).
- Format 1 of the embeddable report binds from the release of okf-schema 0.20.0.
- The number of the JSON report stays 3 as long as nothing is removed or renamed in what its
  JSON Schema describes.

What the embeddable report's number covers: the keys of the manifest, the files and their tree,
the wrapper class, the class names of the bodies, the elements and attributes the script needs,
the names, keys and setting of History and Search, the names of the colour settings, and the
rule of the `<pre class="mermaid">` element. How elements are nested, which tag carries a class
and the default values of the stylesheet are outside the contract, except for what is listed
under [what must stay for the script](#okfreq-formats-script). Select by class, not by tag or
by position.

## The folder `--html-chunks` writes

```console
okfreq generate-report requirements --html-chunks chunks
```

| File | Content |
|---|---|
| `manifest.json` | the manifest, written last |
| `index.html` | the body of the report's home page |
| `<scope>/index.html` | the body of each scope's page |
| `<scope>/<ID>/index.html` | the body of each active requirement's page |
| `viewer.css` | the stylesheet of the bodies |
| `viewer.js`, `search-index.js` | the script (History, search, Play) and the search data |

The set of pages is exactly that of `--html-site` for the same bundle. `mermaid.min.js` (5.8 MB)
and the manifest's JSON Schema are not written; the diagrams are already drawn in the bodies. The writer overwrites its own files and never
deletes one; a body left by an earlier run is not in the manifest, so a host that reads the
manifest never shows it.

`manifest_schema()` (in `okf_schema.okfreq.html_manifest`) returns the manifest's JSON Schema.
It accepts unknown keys, since an addition keeps the number. A frozen example of the manifest and
of its schema is checked in the repository, in `examples/okfreq-examples/dist/`
(`requirements-manifest.json` and `requirements-manifest.schema.json`).

## The bodies

Each body is one HTML fragment, UTF-8: what `<main>` holds in the site, in one wrapper element,
`<div class="okfreq-report">`, that also carries the class of the page's scope colour
(`area-1` to `area-16`, or `area-apart`).

- A body has no doctype, `html`, `head`, `body`, `main`, `header`, `footer`, breadcrumb, `script`,
  `style` or `link` element. The `<h1>` of the page is in the body, once.
- The History and Search controls are not in the bodies; the host places them (see
  [History and Search](#okfreq-formats-hooks)). No body uses one of their ids.
- Retired requirements are in the bodies, hidden until History is on. They have no page of
  their own.
- The use case bodies hold the metro map as SVG, and a narrow-screen list of the same paths.
  The Play buttons carry the `hidden` attribute; `viewer.js` removes it, so that with JavaScript
  off no Play button shows, with or without `viewer.css`.
- The numbers of the map (coordinates, sizes, the width the map asks for) are rounded half up:
  a value of 200.5 is written 201, and a whole value is written without a decimal point (91,
  never 91.0). A host that draws the same map from the same figures gets the same numbers.
- A use case with a diagram has one `<figure class="ucd">` in its body. It holds the drawing as an
  `<svg role="img">`, or, when no browser was available, one `<pre class="mermaid">` with the Mermaid
  source. The source is also given as `diagram` in the manifest. See
  [diagrams](#okfreq-formats-diagrams).
- Links between pages are relative and end in `index.html`. They hold when the host keeps the
  tree at any address. No link depends on the report being at the root of the host. With
  `--folder-links` they leave out `index.html` and end in the folder (see
  [links without `index.html`](#okfreq-formats-folder-links)).
- Links to source and test files are absolute GitHub addresses at the built commit when the
  project's Git `origin` is on GitHub; otherwise the file name is plain text.
- No appearance is fixed in an inline style. A value measured for one page, the map's minimum
  width, is the custom property `--okfreq-map-width`, which `viewer.css` uses.

## The manifest

```json
{
  "manifest_format": "okfreq-report-manifest",
  "format_version": 1,
  "generated_at": "2026-12-16T10:00:00+00:00",
  "generated_by": {"tool": "okfreq", "version": "0.20.0"},
  "title": "shop",
  "figures": {
    "active_requirements": {"StRS": 4, "SwRS": 11},
    "coverage_targets": 10, "implemented": 9, "tested": 8,
    "implemented_percent": 90.0, "tested_percent": 80.0,
    "fully_traceable": 7, "fully_traceable_percent": 70.0, "exemptions": 1,
    "paths": {"total": 6, "tested": 5, "accepted": 4},
    "scenarios": {"total": 22, "tested": 20},
    "stakeholder_test_coverage": {
      "mode": "linked-swrs-and-acceptance-paths", "covered": 3, "total": 4, "percent": 75.0
    },
    "lifecycles": {"approved": 12, "draft": 3},
    "retired": {"total": 2, "by_lifecycle": {"deprecated": {"SwRS": 1}, "superseded": {"SwRS": 1}}},
    "known_issues": 2
  },
  "links": "index",
  "assets": {"stylesheet": "viewer.css", "script": "viewer.js", "search_index": "search-index.js"},
  "scopes": [
    {"id": "payments", "title": "Payments",
     "description": "Taking a payment and *refunding* it.",
     "description_html": "Taking a payment and <em>refunding</em> it.",
     "apart": false, "colour": "#1d4ed8", "path": "payments",
     "figures": {"active_requirements": {"StRS": 2, "SwRS": 5}, "coverage_targets": 5,
                 "implemented": 5, "tested": 4, "implemented_percent": 100.0,
                 "tested_percent": 80.0, "...": "the keys of the top-level figures"}}
  ],
  "pages": [
    {"path": "payments/StRS-PAY-001", "level": "use-case", "id": "StRS-PAY-001",
     "title": "Pay an order", "description": "A customer pays an order by card.",
     "scope": "payments", "colour": "#1d4ed8",
     "breadcrumb": [{"text": "Areas", "target": ""},
                    {"text": "Payments", "target": "payments"},
                    {"text": "StRS-PAY-001", "target": null}],
     "body": "payments/StRS-PAY-001/index.html",
     "diagram": "flowchart LR\n  customer --> pay"}
  ],
  "requirements": {
    "StRS-PAY-001": {"scope": "payments", "path": "payments/StRS-PAY-001", "active": true,
                     "file": "requirements/tiers/strs/payments/StRS-PAY-001.md",
                     "implemented_in_files": [], "tested_in_files": [], "known_issues": []},
    "SwRS-PAY-002": {"scope": "payments", "path": "payments/SwRS-PAY-002", "active": true,
                     "file": "requirements/tiers/swrs/payments/SwRS-PAY-002.md",
                     "implemented_in_files": ["src/pay/refund.py"],
                     "tested_in_files": ["tests/test_refund.py"],
                     "known_issues": ["A refund over 30 days old needs a manual step."]},
    "SwRS-PAY-009": {"scope": "payments", "path": null, "active": false,
                     "file": "requirements/tiers/swrs/payments/SwRS-PAY-009.md",
                     "implemented_in_files": [], "tested_in_files": [], "known_issues": []}
  }
}
```

| Key | Meaning |
|---|---|
| `manifest_format` | always `okfreq-report-manifest`; check it before the number |
| `format_version` | the number of the embeddable report, starting at 1 |
| `generated_at` | the date of the run, the same value the report's pages show |
| `generated_by` | `tool` and `version` of okfreq |
| `title` | the name of the report |
| `figures` | counted as on the report's home page, from active requirements only; `active_requirements` has one entry per tier. The keys are listed below |
| `figures.implemented_percent`, `figures.tested_percent` | the share of the coverage targets linked to code and to tests, rounded to **two decimals**; `null` when there is no target |
| `figures.fully_traceable`, `figures.fully_traceable_percent` | the coverage targets with code and tests, and their share of `coverage_targets` (two decimals; `null` when there is no target): the home page's "fully traceable" card |
| `figures.exemptions` | the behaviours exempt from code and test by a marker exemption |
| `figures.paths` | `total`, `tested` and `accepted`: the paths declared by the use cases, those a test walks and those a test closest to the real product accepts |
| `figures.scenarios` | `total` and `tested`: the scenarios the behaviours declare, and those a test covers |
| `figures.stakeholder_test_coverage` | `mode` (the project's coverage mode), `covered` (use cases covered under that mode), `total` (active use cases) and `percent` (two decimals; `null` when there is no use case) |
| `figures.lifecycles` | the number of active requirements by lifecycle value |
| `figures.retired` | `total`, and `by_lifecycle`: for each retired lifecycle, the count by tier |
| `figures.known_issues` | the number of known limits of active requirements: the sum of the `known_issues` lists below |
| `links` | `index` (the default) when the links of the bodies and of `search-index.js` end in `index.html`, `folder` when `--folder-links` left it out; see [links without `index.html`](#okfreq-formats-folder-links) |
| `assets` | `stylesheet`, `script` and `search_index`, the file names, relative to the manifest |
| `scopes` | every scope that has a page, in the order of the reports |
| `scopes[].id` | the scope's identifier |
| `scopes[].title` | the title from `config.yml`; the identifier when it gives none |
| `scopes[].description` | the inline Markdown source of `config.yml`; `null` when there is none |
| `scopes[].description_html` | the same, converted by the function the HTML reports use, safe to insert as it is; `null` when there is none |
| `scopes[].apart` | `true` for a scope set apart under "Other areas" |
| `scopes[].colour` | the scope's default colour; a host's setting replaces it (see [colour settings](#okfreq-formats-settings)) |
| `scopes[].path` | the folder of the scope's page |
| `scopes[].figures` | the same keys as `figures`, counted on that scope's active requirements (`retired`: its retired ones); percentages are `null` for a scope with no coverage target. It holds what the home page's table of scopes shows, and more |
| `scopes[].follows` | only on a scope that follows a standard: `name`, and `version` and `url` when `config.yml` gives them (see {ref}`name the standard a scope follows <okfreq-scope-standard>`) |
| `scopes[].known_deviations` | only beside `follows`: the known deviations of the scope's requirements that are not retired, in the order of their IDs, each with `id`, `title`, `text` (the inline Markdown source, on one line) and `text_html` (the same, converted like `description_html`, safe to insert as it is); empty when there is none |
| `pages` | every page, home page first |
| `pages[].path` | the page's folder, with `/`, relative to the manifest; `""` for the home page |
| `pages[].level` | `home`, `scope`, `use-case`, `behaviour`, or `other` for a requirement of another tier |
| `pages[].id` | the requirement's identifier; `null` on the home page and on a scope page |
| `pages[].title` | the title alone, without level or identifier: the requirement's title, the scope's title, or `Requirements` for the home page |
| `pages[].description` | home: the sentence the site gives its home page; scope: the `config.yml` description as plain text without its Markdown marks, `null` when there is none; use case: the user need (the description when it has none); behaviour and other tier: the requirement's description |
| `pages[].scope`, `pages[].colour` | the scope's identifier and default colour; `null` on the home page |
| `pages[].breadcrumb` | the site's breadcrumb, in order, starting with `Areas`; `text` is the label, `target` is the `path` of a page, or `null` for the current page |
| `pages[].body` | the body file, relative to the manifest |
| `pages[].diagram` | the Mermaid source of a use case diagram, unescaped; absent when the page has none |
| `requirements` | every requirement of the bundle, active or not, by identifier; a retired one has its scope, `active: false` and `path: null`, because it has no page |
| `requirements[].file` | the project-relative path of the requirement's Markdown file, with `/`; a host can link a retired requirement with it, without reading a body |
| `requirements[].implemented_in_files`, `requirements[].tested_in_files` | the project-relative files, with `/`, sorted, that the requirement's own page lists under "Implemented in" and "Tested by"; empty for a use case, whose evidence is per path on its page |
| `requirements[].known_issues` | the lines of the requirement's known limits, as its page's "Known limits (n)" list writes them, in file order, without the `Known issue:` prefix; empty when there are none |

- Four values are not plain text: `scopes[].description` and
  `scopes[].known_deviations[].text` are Markdown source, `scopes[].description_html` and
  `scopes[].known_deviations[].text_html` are HTML. Every other value is plain text, and the
  host escapes it.
- The manifest holds no body, no snippet of code, no owner e-mail and no absolute path. A host
  that shows the lines of a marker opens the files and cuts them itself.
- The percentages of the manifest have two decimals (`33.33`); the pages of the report keep one
  (`33.3%`). A host that wants a page's one decimal rounds the manifest's value itself.
- The figures can differ from the totals of the JSON report, which count differently:
  the JSON report counts retired requirements as coverage targets, and reads 100 % when there
  is no target, where the manifest reads `null`. `figures.fully_traceable_percent` is the home
  page's "fully traceable" share, which the JSON report gives as
  `totals.combined_coverage_percent`.

(okfreq-formats-folder-links)=
## Links without `index.html`

By default every link between bodies, every link of `search-index.js` and every breadcrumb
target ends in `index.html`, so that the pages open from a disk. A host served by a web server
asks for links to the folder instead:

```console
okfreq generate-report requirements --html-chunks chunks --folder-links
```

| Link from `core/SwRS-A-1` to | Default | With `--folder-links` |
|---|---|---|
| `core/SwRS-A-2` | `../SwRS-A-2/index.html` | `../SwRS-A-2/` |
| the home page | `../../index.html` | `../../` |
| the same page | `index.html` | `./` |

- `--folder-links` is valid only with `--html-chunks`. Given alone it is refused, with a message
  that names both options, exit status 1, and nothing is written.
- It changes the links of the bodies and of the chunks' `search-index.js` only. The body files
  stay `index.html` (`pages[].body` does not change), and the manifest records the choice in
  `links`: `"folder"`, where the default is `"index"`.
- `--html-site` and `--html-single` do not change, in a run that also writes chunks with the
  option: the site's links still end in `index.html`.
- The server must give the folder's `index.html` for an address that ends in `/`, as most do.

(okfreq-formats-hooks)=
## Hooks: History and Search

The host places the controls and loads `viewer.css`, then `search-index.js` and `viewer.js` as
classic scripts, from the delivered folder. These names are covered by the format number:

| Name | What it is |
|---|---|
| `#history` | a checkbox; checked shows the retired requirements |
| `#search` | the search box, `hidden` at load; give it the class `okfreq-report` so the results take the report's style |
| `#search-open`, `#search-close` | the buttons that open and close the search box |
| `#q` | the search field |
| `#results` | the element that receives the results |
| `/` | opens the search, except while the reader types in a field |
| `Escape` | closes the search |
| `data-okfreq-slash="off"` | on `#search`: the script ignores `/`, so the host's own use of `/` works; the button and Escape work as before |
| `data-okfreq-hint` | on `#search`: the text shown while the query has fewer than two characters; default `Type a word, an ID or the end of one (such as 12), or a file name.` |
| `data-okfreq-nothing` | on `#search`: the text shown when nothing matches, where `{q}` stands for the query (escaped); default `Nothing matches “{q}”.` |
| `search-index.js` | the search data; sets `window.SEARCH`, with links relative to the folder of `viewer.js` |
| `okfreq-history` | the `localStorage` key that keeps the state of History |
| `okfreq-report` | the class of the wrapper; on `#search` too |

- `viewer.js` restores the state of History at each page.
- Every control is optional. Without `#history`, retired requirements stay hidden. Without the
  search elements, or with only some of them, there is no search, `/` is left to the host, and
  there is no script error.
- `/` opens the search unless `data-okfreq-slash="off"` is on `#search`. Sphinx and many sites
  use `/` for their own search: turn it off there.
- Escape closes the search. Both keys are covered by the format number.
- `data-okfreq-hint` and `data-okfreq-nothing` change the two texts of the script, for a site in
  another language. A missing or empty attribute gives the default. The script writes the
  attribute as text, never as HTML.
- The search field `#q` shows the focus ring (`--okfreq-focus`) when a keyboard user reaches it.
  The browser's clear button of a search field stays. A host that does not want it hides it with a
  rule of its own:

  ```css
  .okfreq-report.search input::-webkit-search-cancel-button { -webkit-appearance: none; appearance: none; }
  ```

## Class names

Each class a body can contain is listed with what it marks, including those without a style of
their own. The classes of the report's own site frame (`top`, `crumbs`, `hist` and so on) are
not in the bodies and not in the contract. Select by class, and nest your selectors under
`.okfreq-report` (see [customise](#okfreq-formats-customise)).

### Wrapper, scope and path colours

| Class | What it marks |
|---|---|
| `okfreq-report` | the wrapper of every body, and the search box `#search`; the colour settings are set on it |
| `area-1`, `area-2`, `area-3`, `area-4`, `area-5`, `area-6`, `area-7`, `area-8`, `area-9`, `area-10`, `area-11`, `area-12`, `area-13`, `area-14`, `area-15`, `area-16`, `area-apart` | the scope's colour, by its position in the palette (`area-apart` for a scope set apart); on the wrapper and on the swatches |
| `sw` | the small colour swatch before a scope's name |
| `path-1`, `path-2`, `path-3` | the colour of a path of the map (the third for every later path); on the lines, the path names, the numbers, the badges and the Play dot |

### Home page

| Class | What it marks |
|---|---|
| `lead` | the introduction paragraph of the home page and the description of a scope |
| `hint` | an explanatory note |
| `paths-hint` | the note under the heading "Paths" of a use case page, with `hint` |
| `layers` | the list of the three layers |
| `areas` | the table of scopes |
| `arow` | one row of it, a link or a div with a link; with `head`, its header row |
| `head` | the header row of the scopes table |
| `name` | a name: the scope's name in a row, a box's name in the diagram |
| `desc` | the scope's description in a row |
| `num` | a count in a row |
| `req-stats`, `req-stat` | the grid of figures and one figure |
| `req-table-wrap`, `req-table`, `short-labels` | a table of counts, its scrolling wrapper, and the variant with short labels |
| `req-diagram` | the container of the "how it works" diagram |
| `box`, `box-marker`, `box-cross`, `mono`, `note`, `arrow`, `arrow-cross`, `arrow-head`, `cross` | the shapes and texts of that diagram: a box, a box with a marker name, the dashed box of cross-cutting rules, a marker name, a note, an arrow, a dashed arrow, an arrowhead, the modifier of the cross-cutting arrowhead |
| `req-example`, `req-kind`, `req-missing` | the example card, its small caption, and the message shown when a marker could not be read |
| `req-code` | the `<pre>` of one code excerpt of the example card |
| `req-line`, `req-mark` | one line of an excerpt, with its number in the file in `data-line`; `req-mark` is the line of the marker |
| `req-comment`, `req-keyword`, `req-string`, `req-number`, `req-name` | the coloured runs of an excerpt: a comment, a keyword, a string, a number, and the name of a function, a class or a decorator; other code has no class |

### Scope page and use case page

| Class | What it marks |
|---|---|
| `eyebrow` | the small line above the `<h1>`: swatch and the kind of page |
| `scope-id` | the scope's identifier, in a `<code>` of a scope page's eyebrow |
| `facts` | the line of figures under a title |
| `line` | the list of use cases of a scope, drawn as a line of stops |
| `stop` | one use case in that list (a link, or a div when retired) |
| `id` | an identifier |
| `t` | a title |
| `need` | the user need of a use case (a block quote on its own page) |
| `meta` | a count under or beside a title |
| `m` | a muted detail of a row |
| `blist` | the list of behaviours |
| `brow` | one behaviour in it (a link; a div with `retired` when retired) |
| `map` | the container of the metro map and its tools |
| `mapread` | the sentence that explains how to read the map |
| `maptools` | the Play buttons and the legend |
| `play` | a Play button (with `btn`) |
| `btn` | a button |
| `legend`, `legend-dots` | the legend of the map and the explanation of the dots |
| `lp1`, `lp2`, `lp3`, `lalt`, `lshared` | legend keys: path 1 to 3, other outcome, shared step |
| `pnum` | the number of the path that starts at a shared step |
| `dots`, `nom`, `bnd`, `ref` | the scenario dots and the kinds they show: nominal, boundary, refusal (also the colour of the scenario kind) |
| `ucd` | the figure of a use case diagram |
| `mermaid` | the `<pre>` that holds the diagram's source, only when the diagram was not drawn |
| `ucd-fail` | the message shown when the diagram could not be drawn; `hidden` until then |
| `path-row`, `path-name`, `sid`, `cols` | a declared path with its tests, its name, its path or scenario identifier, and the two columns Tested by and Accepted by |
| `files`, `dir` | a list of source or test files, and the folder part of a file name |
| `pager`, `next` | the links to the next behaviour, and the one at the right |
| `retired` | a retired requirement; hidden until History is on |
| `tag`, `waived`, `missing` | a small label, and its variants for a waived acceptance and a missing item |
| `src` | the file path of a retired requirement's Markdown file, in the form of the code and test lists (`dir` for the folder, then the name): a link (`<a>`) to the file at the built commit when the project's `origin` is on GitHub, plain text (`<span>`) otherwise |
| `by` | the note that names the replacement of a retired requirement |
| `soft` | a muted inline text |
| `code` | a monospace part of a text of the map |

### Behaviour page

| Class | What it marks |
|---|---|
| `rule` | the normative statement |
| `where` | the block that says where the behaviour sits on its use case's path; with `alt` for another outcome |
| `track`, `cur` | the little track of the steps and the current step |
| `scn` | one scenario, an expandable block |
| `k` | the kind label of a scenario |
| `gwt` | the Given, When and Then columns |
| `scn-note` | a note under a scenario |
| `scn-table` | a table in a scenario |
| `scn-tests` | the tests that cover a scenario |
| `known` | the expandable list of known limits |
| `exempt` | the reason a requirement is exempt from code and test |

### The map (SVG) and its list

| Class | What it marks |
|---|---|
| `metro` | the `<svg>` of the map |
| `metro-list` | the list shown instead of the map on a narrow screen |
| `tr` | one step between two states; carries `data-paths` and the `data-step-N` |
| `ln` | the visible line of a step; `path-N` gives its colour |
| `alt` | the line of another outcome (dashed) |
| `hit` | the transparent wide line Play follows and the pointer hits |
| `stem` | the line from a state to its other outcomes |
| `st` | a state, with its first `circle` |
| `join` | a state where several paths join |
| `plain` | a step that cites no behaviour |
| `back` | a step that goes back to an earlier state |
| `opt` | another outcome of a step |
| `end` | the end of an other outcome |
| `pill` | the box that holds a behaviour's identifier; with `opt` on its group, its outline is dashed by a rule of `viewer.css` (`.metro .opt .pill`), not by an attribute |
| `pt` | the text in the pill |
| `verb` | the caption of a step |
| `oid` | the identifier of another outcome |
| `tone` | a ring that shows a scenario kind |
| `badge` | the number badge of a path that starts at a shared step |
| `goal` | the last state of a path, and its item in the list |
| `pname` | the name of a path in the list |
| `vline` | the steps of a path in the list |
| `vstate` | a state in the list |
| `vvia` | the behaviour a step cites, in the list |
| `vopt` | another outcome, in the list |

### Set by the script

| Class | What it marks |
|---|---|
| `on` | a step or state the Play dot has reached |
| `playing` | the map while Play runs |
| `sel` | the selected search result |
| `tok` | the Play dot |
| `show` | the Play dot while it is visible |

### The search box

| Class | What it marks |
|---|---|
| `search` | the search box element (with `okfreq-report`), full screen |
| `box` | the panel of the search box (and a box of the home diagram) |
| `bar` | the line that holds the field and the close button |
| `results` | the element that receives the results |

(okfreq-formats-settings)=
## Colour settings

Every colour and font of the report is a CSS custom property with the prefix `--okfreq-`,
set on `.okfreq-report`. A host replaces one by setting it in its own rule on
`.okfreq-report`, in either load order and without `!important`. A value can follow a theme
button. `scopes[].colour` of the manifest is the default value, not the host's.

| Setting | What it sets |
|---|---|
| `--okfreq-bg` | the page background that panels and the search box sit on |
| `--okfreq-paper` | the background of cards, rows, tables and code blocks |
| `--okfreq-ink` | the text colour |
| `--okfreq-soft` | the muted text colour |
| `--okfreq-count` | the colour of the count beside a heading (`h2 small`); by default the value of `--okfreq-soft` |
| `--okfreq-line` | borders and rules |
| `--okfreq-faint` | very light lines and the grey of an unused item |
| `--okfreq-link` | links |
| `--okfreq-focus` | the focus ring |
| `--okfreq-code-bg` | the background of inline code |
| `--okfreq-quote-bg` | the background of a block quote |
| `--okfreq-code-comment`, `--okfreq-code-keyword`, `--okfreq-code-string`, `--okfreq-code-number`, `--okfreq-code-name` | in a code excerpt: a comment (in italics), a keyword, a string, a number, and the name of a function, a class or a decorator; other code takes `--okfreq-ink` |
| `--okfreq-code-line` | the line numbers of a code excerpt |
| `--okfreq-code-mark` | the background of the marker line of a code excerpt; the bar at its left takes `--okfreq-link` |
| `--okfreq-p1`, `--okfreq-p2`, `--okfreq-p3` | the colours of paths 1, 2 and 3 of the map |
| `--okfreq-nom`, `--okfreq-bnd`, `--okfreq-ref` | the colours of the nominal, boundary and refusal kinds |
| `--okfreq-alt` | the colour of another outcome on the map |
| `--okfreq-kt` | the text colour on a coloured fill |
| `--okfreq-missing` | the red of a missing link and of a diagram that failed |
| `--okfreq-shadow`, `--okfreq-shade` | the shadows |
| `--okfreq-serif`, `--okfreq-sans`, `--okfreq-mono` | the three font stacks: what is read, labels, identifiers |
| `--okfreq-map-width` | the minimum width of one map, set inline on the map by the report; used by `viewer.css` |
| `--okfreq-area-1`, `--okfreq-area-2`, `--okfreq-area-3`, `--okfreq-area-4`, `--okfreq-area-5`, `--okfreq-area-6`, `--okfreq-area-7`, `--okfreq-area-8`, `--okfreq-area-9`, `--okfreq-area-10`, `--okfreq-area-11`, `--okfreq-area-12`, `--okfreq-area-13`, `--okfreq-area-14`, `--okfreq-area-15`, `--okfreq-area-16` | the scope colours, by position in the palette |
| `--okfreq-area-apart` | the colour of the scopes set apart |
| `--okfreq-diagram-fill` | the fill of a diagram's boxes, actors and use cases; default `var(--okfreq-bg)` |
| `--okfreq-diagram-text` | the text of a diagram; default `var(--okfreq-ink)` |
| `--okfreq-diagram-border` | the outline of a diagram's boxes; default `var(--okfreq-line)` |
| `--okfreq-diagram-line` | the lines, arrows and arrowheads of a diagram; default `var(--okfreq-soft)` |
| `--okfreq-diagram-alt` | the background of an alternative block and of a label; default `var(--okfreq-quote-bg)` |
| `--okfreq-diagram-note` | the background of a group or cluster in a diagram; default `var(--okfreq-paper)` |
| `--okfreq-diagram-sticky` | the background of a note in a sequence diagram (Mermaid draws it yellow, `#fff5ad`, whatever the other colours); default `var(--okfreq-diagram-note)`, so a host that does not set it has a neutral note |

### Default values

Without a host's rule, `viewer.css` gives these values: a neutral look with no warm tint, a white
page, very light grey cards, black text, no dark mode. The code excerpts of the example card are
the coloured part of that look: muted hues, each 4.5:1 or more on the excerpt and on its marker
line. A host that wants another look sets the
variables it needs on `.okfreq-report` and nothing else, with no class rule (a cream palette, a
brand colour, or a theme button): see the guide
[Embed the okfreq report in another site](../how-to/okfreq-embed-report.md). The report's own site, `--html-site`, and the one-page
`--html-single` use the same white look and cannot be switched to another.

| Setting | Default | What it is |
|---|---|---|
| `--okfreq-bg` | `#ffffff` | the page, the top bar and the panels it carries |
| `--okfreq-paper` | `#fafafa` | cards, the map and the search box |
| `--okfreq-ink` | `#000000` | text |
| `--okfreq-soft` | `#595959` | secondary text; 4.5:1 or more on the three surfaces |
| `--okfreq-count` | `var(--okfreq-soft)` | the counts beside headings: the look is the secondary text colour until a host sets another |
| `--okfreq-line` | `#d9d9d9` | borders |
| `--okfreq-faint` | `#cccccc` | pale lines and separators only, never text |
| `--okfreq-code-bg` | `#f2f2f2` | inline code |
| `--okfreq-quote-bg` | `#f5f5f5` | block quotes |
| `--okfreq-alt` | `#8c8c8c` | optional steps of the map |
| `--okfreq-link` | `#333333` | links |
| `--okfreq-focus` | `#333333` | the focus ring of every control of the report, whatever the scope, the search field included |
| `--okfreq-p1` | `#555555` | path 1 of the map; a dark grey, distinct from the optional steps |
| `--okfreq-area-apart` | `#737373` | the scopes set apart |
| `--okfreq-code-comment` | `#57606a` | comments of a code excerpt |
| `--okfreq-code-keyword` | `#a0245a` | keywords |
| `--okfreq-code-string` | `#14661f` | strings |
| `--okfreq-code-number` | `var(--okfreq-ink)` | numbers |
| `--okfreq-code-name` | `#1a4fa0` | names of functions, classes and decorators |
| `--okfreq-code-line` | `var(--okfreq-soft)` | line numbers |
| `--okfreq-code-mark` | `#ececec` | the background of the marker line |

The scenario and scope colours, paths 2 and 3, the fonts and the spacing did not change with the
neutral defaults; the text colours reach 4.5:1 on the three light surfaces. The default values are outside the format
number: a host that cares about one sets it.

Keyframe and custom property names of the report start with `okfreq-`. `--okfreq-c` and `--okfreq-pc` are internal: the stylesheet sets them from the `area-N` and `path-N` classes, so set `--okfreq-area-N` and `--okfreq-p1` to `--okfreq-p3` instead.

(okfreq-formats-customise)=
## Customise the report

The host may restyle anything inside the bodies: fonts, sizes, spacing, borders, corners,
layout, hidden parts.

- **`viewer.css` has no effect outside the report.** Every rule applies inside an element of the
  class `okfreq-report`, or to it. It sets nothing on `:root`, `html` or `body`. The one condition
  outside the wrapper is the state of `#history`.
- **A host's rule that names a class wins.** A host rule such as `.brow { padding: 0 }` or
  `.okfreq-report .brow { padding: 0 }` wins over the delivered rules, in both load orders, on
  wide and narrow screens, on hover and in print, without `!important`. The delivered rules
  weigh less than one class and more than a host selector made of bare elements only.
- **A host's general rule does not reach the report.** A rule for bare elements that is not
  written for the report (`ul { margin: 0 }`, `nav ul li a { … }`, a reset on `*`, text
  properties on `body`) changes nothing in it, in both load orders.
- **Known limit.** A host rule on its own class or on a state, such as `.content h2` or
  `a:visited`, weighs as much as a rule written for the report, so it can still reach the
  report. A host rule with `!important` reaches it too. No stylesheet that works in any load
  order avoids this. The correction: repeat the selector with the report's class in it, with
  the value the report should have, as in `.content .okfreq-report h2 { … }` or
  `.okfreq-report a:visited { … }`.
- **Shapes of the map.** On the SVG shape elements `path`, `circle` and `rect`, a host rule on the
  bare element can still change the paint of a few parts of the map: the dash of the lines of
  other outcomes, and the width and caps of the hit lines and back arcs. Select those by class
  (`.ln`, `.hit`). The dash of the pill of another outcome is set by a rule of the report
  (`.metro .opt .pill`), so a bare `rect` rule of the host does not remove it.
- **Underline.** No text of the map is underlined, although a step that cites a behaviour is a
  link; the links outside the map keep their underline.
- **`!important` is in two rules only.** One hides the retired requirements while History is
  off; the other hides the closed search box. So `.brow { display: grid }` in a host does not
  show retired entries by accident. A host that wants neither rule leaves `viewer.css` out.
- **No appearance is in an inline style.** Colours and visibility come from classes (`area-N`,
  `area-apart`, `path-N`), so a host rule wins.
- **Fonts.** The text of the map is wrapped for the default font sizes, so a much larger font in
  the map can overflow.

### Leave `viewer.css` out

A host may bring its own stylesheet instead. It then must:

- hide `.retired` until `#history` is checked (`:root:not(:has(#history:checked)) .retired { display: none }`);
- show either `svg.metro` or `.metro-list`, by width;
- respect `hidden` (`[hidden] { display: none }`), including `#search` and `.ucd-fail`;
- keep `.hit` transparent in the map (`stroke: transparent; fill: none`).

Nothing else is needed for History, Search and Play to work; every appearance is then the host's.

(okfreq-formats-script)=
### What must stay for the script

A host may transform the HTML of a body when it builds: wrap, move, remove or add elements, add
classes, replace the diagram. For the script to work, these stay:

| Name | What it serves |
|---|---|
| `svg.metro` | the map Play walks |
| `.tr` with `data-paths` | the steps of a path; the attribute lists the paths that take it |
| `.hit` | the line the Play dot follows |
| `.st`, with its first `circle` | the states the dot reaches |
| `data-step-N` | the order of a step on path N |
| `data-play` | the Play buttons; the value is the path number |
| `.retired` | the entries History shows or hides |
| the ids and keys of [History and Search](#okfreq-formats-hooks) | once per page at most |
| the links and the tree | or links the host rewrites itself |

(okfreq-formats-diagrams)=
## Diagrams

A use case diagram is drawn when the report is generated. The body holds the drawing as an
`<svg role="img">` inside `<figure class="ucd">`, with the colours written as
`var(--okfreq-diagram-<name>, var(--okfreq-<fallback>, <default>))`, so a host recolours it with
CSS alone and no script runs in the browser. The seven `--okfreq-diagram-*` settings are in the
colour settings table; by default each follows a report colour, so a theme that sets the report
colours sets the diagrams too. The ids inside a drawing start with `ucd-<ID>-`, so two diagrams
on one page share no id. The manifest's `diagram` is still the Mermaid source.

Drawing needs Chromium: `okf-schema[diagrams]` and `playwright install chromium`. Without a
browser the report is written with the source as text (`<pre class="mermaid">`) and one warning
on standard error; `--require-diagrams` turns that into an error and writes nothing. The site
writes `mermaid.min.js` only for a diagram it could not draw; chunks never do.

The single page (`--html-single`) has a section *Use case diagrams* with every drawing, in the order
of the tables.

## The JSON report

The JSON report is a contract too: it covers what its JSON Schema describes. The schema
describes, beside the totals and the scopes, a requirement's `frontmatter` keys `title`,
`description` and the lifecycle, and the scopes as configured in `scan`
(`source_and_test_directories`, with each scope's `title`, `description` and `apart`).

When a scope follows a standard, the report also has `conformance`, a list with one entry for
each such scope that has at least one requirement, in the order of the scopes:

```json
"conformance": [
  {"scope": "markdown", "name": "GFM", "version": "0.29",
   "url": "https://github.github.com/gfm/",
   "known_deviations": [
     {"id": "SwRS-MD-014", "title": "Nested lists",
      "text": "A list item indented by one space stays in the parent paragraph."}]}
]
```

`version` and `url` are left out when `config.yml` does not give them, `known_deviations` is
empty when there is none, and the key `conformance` is left out when no scope follows a
standard. The list states what the project wrote: an empty one is not a proof of conformance.

- The lifecycle key is `req_lifecycle` by default. A project can rename it with
  `lifecycle.field` in `config.yml`, so the schema describes the default name without requiring
  it.
- `marker_coverage` and `legacy` are outside the contract: the report still writes them and
  they can change without a new number.
- The number stays 3 as long as nothing is removed or renamed.

## The page to copy

A host build that reads the manifest, checks the number, and wraps each body in the host's
page, with History and Search in its header. Run it after `okfreq generate-report ... --html-chunks chunks`.

```python
import json
import shutil
import sys
from html import escape
from pathlib import Path

SUPPORTED = 1
chunks, out = Path("chunks"), Path("public")
manifest = json.loads((chunks / "manifest.json").read_text(encoding="utf-8"))
if manifest.get("manifest_format") != "okfreq-report-manifest" or manifest.get("format_version") != SUPPORTED:
    sys.exit(
        f"okfreq report manifest: format {manifest.get('format_version')} "
        f"is not supported by this site (supported: {SUPPORTED})."
    )

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@TITLE@ | My site</title>
<meta name="description" content="@DESCRIPTION@">
<link rel="stylesheet" href="@ROOT@viewer.css">
<link rel="stylesheet" href="@ROOT@my-site.css">
</head>
<body>
<header class="site-header">
  <a href="@ROOT@index.html">My site</a>
  <nav aria-label="Breadcrumb">@CRUMBS@</nav>
  <input type="checkbox" id="history" aria-label="Show retired requirements">
  <label for="history">History</label>
  <button type="button" id="search-open">Search</button>
</header>
<main>
@BODY@
</main>
<footer class="site-footer">Requirements generated @DATE@</footer>
<div class="search okfreq-report" id="search" hidden role="dialog" aria-label="Search the requirements">
  <div class="box">
    <div class="bar">
      <input id="q" type="search" placeholder="Search" autocomplete="off" aria-label="Search">
      <button type="button" id="search-close">Close</button>
    </div>
    <div id="results" class="results"></div>
  </div>
</div>
<script src="@ROOT@search-index.js"></script>
<script src="@ROOT@viewer.js"></script>
</body>
</html>
"""
# To leave "/" to the site, add data-okfreq-slash="off" to the element with id="search".

for name in (manifest["assets"]["stylesheet"], manifest["assets"]["script"], manifest["assets"]["search_index"]):
    (out / name).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(chunks / name, out / name)

for page in manifest["pages"]:
    root = "../" * page["body"].count("/")
    crumbs = " / ".join(
        escape(c["text"]) if c["target"] is None
        else f'<a href="{root}{c["target"] + "/" if c["target"] else ""}index.html">{escape(c["text"])}</a>'
        for c in page["breadcrumb"]
    )
    html = (PAGE
        .replace("@TITLE@", escape(page["title"]))
        .replace("@DESCRIPTION@", escape(page["description"] or "", quote=True))
        .replace("@ROOT@", root)
        .replace("@CRUMBS@", crumbs)
        .replace("@DATE@", escape(manifest["generated_at"]))
        .replace("@BODY@", (chunks / page["body"]).read_text(encoding="utf-8")))
    target = out / page["body"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
```

The body goes in last, so a body's own text is never read as a placeholder. `my-site.css`
is the host's own stylesheet, loaded after `viewer.css`; whatever the order, a rule that names a
class wins.

## Check the result

Compare the pages with the manifest (every `body` exists, every page is written); follow the
links; turn History on, reload, and see it kept; open the search by its button and by `/` (or
check that `/` is left alone when turned off), follow a result and close with Escape; press Play
on a map; check a diagram's source or drawing; narrow the window below 760 px; switch dark mode;
and read the browser's console for errors.
