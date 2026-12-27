# Embed the okfreq report in another site

Use this when a site has its own head, header, footer and style, and the requirements report
must appear inside it. `okfreq generate-report --html-chunks DIR` writes the page bodies and a
manifest; the host wraps each body in its own page and restyles it. Everything an agent needs is
on this page: the steps, every name the host can rely on, recipes, the one known limit, and the
checks.

## Format numbers and the check

Two contracts have a number. The embeddable report is `format_version` of `manifest.json`
(**1**); the JSON report is `format_version` of `--output-json` (**3**).

- An addition keeps the number: the host ignores a key, a class or a setting it does not know.
- A removal or a rename raises the number, and the release notes of that version say what
  replaces it.
- A host that reads a number it does not know stops its build with
  `okfreq report manifest: format 2 is not supported by this site (supported: 1).`
  Put the check at the top of the build, before anything else.
- Select by class, never by tag or by position: how elements nest is outside the contract.

## Steps

1. Write the folder: `okfreq generate-report requirements --html-chunks chunks`. It holds
   `manifest.json` (written last), `index.html`, `<scope>/index.html`,
   `<scope>/<ID>/index.html`, `viewer.css`, `viewer.js` and `search-index.js`. It does not hold
   `mermaid.min.js` or any JSON Schema. The writer never deletes: a body left by an earlier
   run is not in the manifest, so the host never shows it. Use `--html-chunks` with a folder
   that is not the folder of `--html-single` or `--html-site`.
2. Read `manifest.json` and run the format-number check (the page to copy below does).
3. For each entry of `pages`, read the file `body` (relative to the manifest) and put it in the
   host's `<main>`. Take the host's title from `title`, the description from `description`, the
   breadcrumb from `breadcrumb` (`target` is the `path` of another page, `null` for the
   current one). Escape every value but `scopes[].description_html` and
   `scopes[].known_deviations[].text_html`, which are safe HTML.
4. Copy `viewer.css`, `viewer.js` and `search-index.js` to the host, link `viewer.css` before the
   host's own stylesheet (any order works), and load `search-index.js` then `viewer.js` as
   classic scripts at the end of the page.
5. Place the controls if the host wants History and Search (see the hooks below). Every control
   is optional.
6. Restyle with settings first, then with rules (recipes below).
7. Run the checks at the end of this page.

### Manifest keys

`manifest_format` (always `okfreq-report-manifest`; check it before the number),
`format_version`, `generated_at`, `generated_by` (`tool`, `version`), `title`, `links`
(`index`, the default, or `folder`; see "Links without `index.html`"), `figures`
(`active_requirements` by tier, `coverage_targets`, `implemented`, `tested`,
`implemented_percent`, `tested_percent`, `fully_traceable`, `fully_traceable_percent`,
`exemptions`, `paths` (`total`, `tested`, `accepted`), `scenarios` (`total`, `tested`),
`stakeholder_test_coverage` (`mode`, `covered`, `total`, `percent`), `lifecycles` (active
requirements by lifecycle), `retired` (`total` and `by_lifecycle`, the count by tier) and
`known_issues` (the sum of the lists below); every percentage has two decimals, `33.33`, and is
`null` when there is no target, where the pages show one decimal),
`assets` (`stylesheet`, `script`, `search_index`: file names relative to the manifest),
`scopes` (each `id`, `title`, `description` as inline Markdown or `null`, `description_html` as
safe HTML or `null`, `apart`, `colour`, `path`, and `figures`: the same keys as the top-level
`figures`, counted on that scope; a scope that follows a standard (`follows` in `config.yml`)
also has `follows` (`name`, and `version` and `url` when given) and `known_deviations` (each
`id`, `title`, `text` as inline Markdown and `text_html` as safe HTML; empty when there is
none), and no other scope has these two keys), `pages` (each `path`, `level` of `home`,
`scope`, `use-case`, `behaviour` or `other`, `id`, `title`, `description`, `scope`, `colour`,
`breadcrumb`, `body`, and `diagram` only on a use case that has one), and `requirements` (every
requirement by identifier, with `scope`, `path` and `active`; a retired one has `active: false`
and `path: null` because it has no page; and `file`, the project-relative path of its Markdown
file with `/`, `implemented_in_files` and `tested_in_files`, the sorted files its page lists
(empty for a use case), and `known_issues`, the lines of its "Known limits" list without the
`Known issue:` prefix). The manifest holds no body, no snippet of code, no e-mail and no
absolute path: a host that shows marker lines opens the files and cuts them itself.
The schema, `manifest_schema()` in `okf_schema.okfreq.html_manifest`, accepts unknown keys.

### What a body is

One HTML fragment in one `<div class="okfreq-report">` wrapper that also carries the class of
the scope colour. It has no doctype, `html`, `head`, `body`, `main`, `header`, `footer`,
breadcrumb, `script`, `style` or `link`; the page's `<h1>` is in it once. Retired requirements
are in the bodies, hidden until History is on. Links between pages are relative and end in
`index.html`, so the tree works at any address (with `--folder-links` they end in the folder:
see "Links without `index.html`"). The numbers of the map are rounded half up (200.5 is written
201, a whole value has no decimal point). No appearance is in an inline style; the map's
minimum width is the custom property `--okfreq-map-width`. The Play buttons carry `hidden` and
the script removes it. A use case with a diagram has one `<figure class="ucd">` holding an
`<svg role="img">` (or, without a browser at generation, a `<pre class="mermaid">` with the source).
The source is also given as `diagram` in the manifest.

### Links without `index.html`

`okfreq generate-report requirements --html-chunks chunks --folder-links` leaves `index.html`
out of every link of the bodies and of `search-index.js`: `../SwRS-A-2/` instead of
`../SwRS-A-2/index.html`, `../../` instead of `../../index.html`, `./` for the same page, for a
host a web server serves. It is valid only with `--html-chunks` (alone it is refused, exit 1,
nothing written). The body files stay `index.html`, `--html-site` and `--html-single` do not
change, and the manifest says `"links": "folder"` (`"index"` by default).

## Every name the host can rely on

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
  another language. A missing or empty attribute gives the default; the script writes them as
  text, never as HTML.
- The field `#q` shows the focus ring (`--okfreq-focus`) for a keyboard user. The browser's clear
  button stays; a host that does not want it hides it with a rule of its own (see the recipes).

## Class names

Each class a body can contain is listed with what it marks, including those without a style of
their own. The classes of the report's own site frame (`top`, `crumbs`, `hist` and so on) are
not in the bodies and not in the contract. Select by class, and nest your selectors under
`.okfreq-report` (see the recipes).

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
| `req-code` | the `<pre>` of one code excerpt of the example card: a region that scrolls sideways and can take the focus |
| `req-line`, `req-mark` | one line of an excerpt, which shows the number of `data-line`; with `req-mark`, the line that holds the marker |
| `req-comment`, `req-keyword`, `req-string`, `req-number`, `req-name` | in an excerpt: a comment, a keyword, a string, a number, and the name of a function, a class or a decorator |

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

### Default look and values

With no host rule, the report is neutral (no warm tint), white and light only: `--okfreq-bg`
`#ffffff` (page and top bar), `--okfreq-paper` `#fafafa` (cards, map, search box), `--okfreq-ink`
`#000000`, `--okfreq-soft`
`#595959` (secondary text), `--okfreq-count` `var(--okfreq-soft)` (the counts beside headings),
`--okfreq-line` `#d9d9d9`,
`--okfreq-faint` `#cccccc` (pale lines and separators, never text), `--okfreq-code-bg` `#f2f2f2`,
`--okfreq-quote-bg` `#f5f5f5`, `--okfreq-alt` `#8c8c8c`, `--okfreq-link` `#333333`, `--okfreq-focus` `#333333` (it draws the
focus ring of every control, whatever the scope, the search field included), `--okfreq-p1` `#555555` (path 1, a dark grey
distinct from the optional steps) and `--okfreq-area-apart` `#737373`. The text
colours reach 4.5:1 on the three light surfaces. The code excerpts of the example card are
coloured, as part of that look: `--okfreq-code-comment` `#57606a`, `--okfreq-code-keyword`
`#a0245a`, `--okfreq-code-string` `#14661f`, `--okfreq-code-number` `var(--okfreq-ink)`,
`--okfreq-code-name` `#1a4fa0`, `--okfreq-code-line` `var(--okfreq-soft)` and
`--okfreq-code-mark` `#ececec`; they reach 4.5:1 on a card and on the marker line. `--html-site` and `--html-single` use the same
look and have no dark mode and no option for another. A host that wants another look, a dark
theme or its own brand sets the settings it needs (see the recipes), and keeps 4.5:1 for text.
The default values are outside the format number.

Keyframe and custom property names of the report start with `okfreq-`. `--okfreq-c` and `--okfreq-pc` are internal: the stylesheet sets them from the `area-N` and `path-N` classes, so set `--okfreq-area-N` and `--okfreq-p1` to `--okfreq-p3` instead.

## Transforming the bodies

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
| the ids and keys of History and Search | once per page at most |
| the links and the tree | or links the host rewrites itself |

## Recipes

Put the host's rules in its own stylesheet. A rule that names a class wins over the delivered
rules, in either load order, with no `!important`.

### Colours

Set the settings on `.okfreq-report` (and on `#search`, which carries the class), never by
overriding each rule. Variables alone give a full look, with no class rule. A warm cream look
sets the eight background and grey settings, plus ink, link and focus, because their defaults
are neutral (black, `#333333`, `#333333`):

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
  --okfreq-focus: #a85a3a;    /* the focus ring */
  --okfreq-area-1: #0b5cad;   /* the colour of the first scope */
  --okfreq-p1: #c2410c;       /* path 1 of the map, if it should be coloured */
}
```

A theme button sets the same settings under the host's own state, for example
`[data-theme="night"] .okfreq-report { ... }`.

### Fonts

```css
.okfreq-report {
  --okfreq-serif: "Source Serif 4", Georgia, serif;
  --okfreq-sans: "Inter", system-ui, sans-serif;
  --okfreq-mono: "JetBrains Mono", ui-monospace, monospace;
}
```

The text of the map is wrapped for the default sizes; a much larger font can overflow it.

### Layout of a block

Name the class under the wrapper:

```css
.okfreq-report .brow { padding: .25rem 0; }
.okfreq-report .areas { display: grid; gap: .5rem; }
@media (max-width: 40rem) {
  .okfreq-report .areas { display: block; }
}
```

A host rule wins on narrow screens too, so a layout meant for wide screens goes in the host's
own width condition, as above, or it also applies on a narrow one.

### The search field: texts, focus ring and clear button

Change the two texts with attributes on the element `id="search"` (they are the defaults when
absent or empty); `{q}` is the query:

```html
<div class="search okfreq-report" id="search" hidden role="dialog"
     data-okfreq-hint="Tapez un mot, un identifiant ou un nom de fichier."
     data-okfreq-nothing="Aucun résultat pour « {q} ».">
```

The ring of the field follows `--okfreq-focus`; set that setting to change it. Keep the ring: it
is how a keyboard user sees the field. The native clear button of the field stays; to hide it, add
a rule of your own:

```css
.okfreq-report.search input::-webkit-search-cancel-button { -webkit-appearance: none; appearance: none; }
```

To change the colour of the counts beside headings, set `--okfreq-count` on `.okfreq-report`.

### Hiding a part

```css
.okfreq-report .hint, .okfreq-report .mapread { display: none; }
```

Do not hide `.retired` this way when History is wanted: the delivered rule that hides it while
History is off is one of the two `!important` rules.

### The host's own stylesheet instead of `viewer.css`

Leave `viewer.css` out and keep what the script needs: hide `.retired` until `#history` is
checked (`:root:not(:has(#history:checked)) .retired { display: none }`), show either
`svg.metro` or `.metro-list` by width, respect `hidden` (`[hidden] { display: none }`, also for
`#search` and `.ucd-fail`), and keep `.hit` transparent (`stroke: transparent; fill: none`).
Nothing else is needed for History, Search and Play.

### Dark mode

Set the settings under the host's dark condition, in the host's stylesheet **after** the light
(cream) block: with equal weight, the later rule wins, so the dark condition overrides the light
settings. Set the same on `#search`, which carries the class `okfreq-report` too.

```css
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

A theme button sets the same under its own state, such as `[data-theme="dark"]`. Lighten the
path, apart and scope colours too, so they keep 4.5:1 on the dark surfaces. The excerpts of the
example card follow these settings: recolour them with the `--okfreq-code-*` settings alone, with
no rule on their classes.

### Diagrams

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

### Wrapping bodies in a frame

The host may wrap, move, remove or add elements and classes when it builds. These stay (see
"What must stay for the script"). A frame around the body is fine:

```html
<main><article class="docs-content">@BODY@</article></main>
```

Keep the `okfreq-report` wrapper inside the frame, once per page.

## The known limit and its correction

`viewer.css` has no effect outside the report: every rule applies inside `.okfreq-report` and
nothing is set on `:root`, `html` or `body`. A host rule that names a class wins, on wide and
narrow screens, on hover and in print. A host rule for bare elements that is not written for the
report (`ul { margin: 0 }`, `nav ul li a { ... }`, a reset on `*`, text properties on `body`) does
not reach it, in either load order.

The limit: a host rule on its own class or on a state, such as `.content h2` or `a:visited`,
weighs as much as a rule written for the report, so it can still reach the report. A host rule
with `!important` reaches it too. No stylesheet that works in any load order avoids this. The
correction: repeat the selector with the report's class in it, with the value the report should
have, as in `.content .okfreq-report h2 { ... }` or `.okfreq-report a:visited { ... }`.

On the SVG shape elements `path`, `circle` and `rect`, a host rule on the bare element can still
change the paint of a few parts of the map (the dash of the lines of other outcomes, the width and
caps of the hit lines and back arcs). Select those by class (`.ln`, `.hit`). The dash of the pill
of another outcome is set by a rule of the report (`.metro .opt .pill`), so a bare `rect` rule
does not remove it. No text of the map is underlined; the links outside the map keep theirs.

`!important` is in two rules only: one hides the retired requirements while History is off, the
other hides the closed search box. A host that wants neither leaves `viewer.css` out.

## The page to copy

A host build that reads the manifest, checks the number and wraps each body in the host's page,
with History and Search in its header. Run it after the `--html-chunks` command. `my-site.css`
is the host's own stylesheet, loaded after `viewer.css`. To leave `/` to the site, add
`data-okfreq-slash="off"` to the element with `id="search"`.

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

The body goes in last, so a body's own text is never read as a placeholder.

## Checks

- Pages against the manifest: every `body` exists and every page is written; no page is
  written that the manifest does not list.
- Links: follow the links between pages, and from a page to the home page.
- History: turn it on, see the retired entries, reload and see it kept (`okfreq-history`).
  Turn it off and see them hidden.
- Search: open it with its button and with `/` (or check `/` is left alone when turned off),
  type, follow a result, close with Escape. A page without the search elements has no error.
- Play: press a Play button on a use case map; the dot walks the path.
- Diagrams: the drawing shows, in the host's colours; set the seven `--okfreq-diagram-*` settings and
  check text, boxes, lines and notes on the light and the dark theme.
- Focus ring: Tab through the report; the ring has the colour of `--okfreq-focus`.
- Narrow screen: below 760 px the map becomes a list; no horizontal scroll of the page.
- Dark mode: text and the map stay readable.
- Console: no error in the browser console on any page.
