<!-- Markdown OKF Studio's diagrams, kept as real-world samples for the okfreq drawing tests. -->

# Studio use case diagrams

One Mermaid source per StRS, from the `### Use case diagram` section, parsed by `parseUseCaseDiagram` (Studio `useCaseDiagram.ts`).

## StRS-MDOKFSTUDIO-DELIV-001

```mermaid
flowchart LR
    W[Writer] -->|installs the plugin| H[Agent host]
    H -->|resolves to the one skill folder| S[Writing skill]
    A[Coding agent] -->|reads| S
    A -->|writes| D[Markdown document]
    D -->|rendered by| P[Studio preview]
    W -->|reads| P
```

## StRS-MDOKFSTUDIO-DELIV-002

```mermaid
sequenceDiagram
    actor M as Maintainer
    participant R as Repository
    participant C as CI
    M->>R: version commit, every manifest at one version
    R->>C: heavy run on the version commit
    C-->>R: green
    C->>R: tag the version
    M->>R: reviews the release notes
    R-->>M: the version ships with its release notes
```

## StRS-MDOKFSTUDIO-DELIV-003

```mermaid
flowchart LR
    V[Reviewer] -->|opens| H[Site home]
    H --> A[Area page]
    A --> U[Use case page with its map]
    U --> B[Behaviour page]
    V -->|searches| X[Search index]
    X --> U
    X --> B
    B -.->|retired ones| Y[History]
```

## StRS-MDOKFSTUDIO-DIAG-001

```mermaid
sequenceDiagram
    actor W as Writer
    participant E as Editor
    participant P as Preview page
    participant M as Mermaid renderer
    W->>E: picks Mermaid in the palette or the slash menu
    E-->>W: starter flowchart fence
    W->>P: previews the document
    P->>M: draw the fence in the theme colours
    alt valid syntax
        M-->>P: picture sized to the content width
        P-->>W: picture
    else invalid syntax
        M-->>P: parser reason
        P-->>W: message with the reason on demand, source kept
    end
    W->>P: changes the theme
    P->>M: draw again in the new colours
```

## StRS-MDOKFSTUDIO-DIAG-002

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant G as Built-in PlantUML engine
    W->>P: previews a document with a PlantUML fence
    P->>G: draw it, with no Java and no network
    alt drawn
        G-->>P: picture in the light or dark variant
        P-->>W: picture
    else refused or failed
        G-->>P: cause
        P-->>W: message with the cause and the JAR option, source kept
    end
```

## StRS-MDOKFSTUDIO-DIAG-003

```mermaid
sequenceDiagram
    actor W as Writer
    participant S as Settings
    participant P as Preview page
    participant H as Extension host
    participant J as Java or plantuml process
    W->>S: sets useJar to true
    P->>H: diagrams to draw
    H->>J: one process per diagram, at most 2 at once
    alt result within 30 seconds
        J-->>H: SVG
        H->>P: results in document order
    else past 30 seconds or jarPath missing
        H->>P: message on the diagram
    end
    P-->>W: each diagram shows its picture or its message
```

## StRS-MDOKFSTUDIO-DIAG-004

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant H as Extension host
    participant F as Local file
    P->>H: ask for the included file
    alt allowed and no cycle
        H->>F: read
        F-->>H: file text
        H-->>P: file text
        P-->>W: assembled picture
    else refused
        H-->>P: reason
        P-->>W: message on the diagram
    end
    W->>F: changes the included file
    F-->>H: change on disk
    H->>P: draw again the diagrams that read files
```

## StRS-MDOKFSTUDIO-DIAG-005

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant F as Local data file
    participant C as Chart runtime
    W->>P: previews a Vega-Lite or Vega fence
    P->>F: read the data from the allowed folders
    alt data read
        P->>C: draw in the page colours
        C-->>P: themed picture
        P-->>W: chart
    else remote url or refused
        P-->>W: message in place of the chart
    end
    W->>P: previews an svg fence
    P-->>W: drawing rebuilt from an allow-list, in the theme colours
    W->>P: clicks the picture in edit mode
    P-->>W: the source editor opens
```

## StRS-MDOKFSTUDIO-DIAG-006

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant F as Drawing file
    W->>P: previews a document with an excalidraw fence
    P-->>W: the drawing, in the colours of the theme
    W->>P: previews a document that names a .excalidraw file
    P->>F: read the file from the allowed folders
    P-->>W: the drawing, as a link to the file
    W->>P: previews a broken scene
    P-->>W: the reason and the source of the scene
```

## StRS-MDOKFSTUDIO-DIAG-007

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant F as Diagram file
    W->>P: writes a directive or an image link to a diagram file
    P->>F: read the file from the allowed folders
    alt file read
        P-->>W: the diagram, as a figure with the chosen options
    else refused or missing
        P-->>W: one text that says why
    end
    W->>F: changes the file
    P-->>W: the figure is drawn again
    W->>P: clicks the diagram
    P-->>W: the file opens
```

## StRS-MDOKFSTUDIO-DIAG-008

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant E as draw.io viewer
    W->>P: writes a drawio fence, a directive or an image link
    P->>E: the diagram text, the page and the theme
    alt the diagram is drawn
        E-->>P: a picture with no request and nothing run
        P-->>W: the diagram, in the colours of the theme
    else the text cannot be drawn
        P-->>W: the reason, with the source below it
    end
    W->>P: changes the theme or the text
    P-->>W: the diagram is drawn again
```

## StRS-MDOKFSTUDIO-EDIT-001

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant H as Extension host
    W->>P: clicks a task checkbox
    P->>H: asks to toggle that checkbox
    alt the preview is current, no edit is open and the file is writable
        H->>H: changes only the character between the brackets, as one undo step
        H-->>P: saved
        P-->>W: the box keeps its new state and the preview refreshes once
    else an edit is open, the preview is stale or the file is read-only
        H-->>P: refused, with its reason
        P-->>W: the box returns to its previous state and the reason shows next to it
    end
```

## StRS-MDOKFSTUDIO-EDIT-002

```mermaid
stateDiagram-v2
    [*] --> Reading: new preview, any edit mode last chosen
    [*] --> Editing: reload of the same document, edit mode on
    Reading --> Editing: writer clicks Edit, layout unchanged
    Editing --> Reading: writer clicks Edit, open editor saved
```

## StRS-MDOKFSTUDIO-EDIT-003

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: clicks a rendered block in edit mode
    Preview-->>Writer: frame in place of the block, line range and keys
    Preview->>VSCode: open the lines of the block
    alt block from an included file
        VSCode->>File: reads the include directive of the edited document
    else block of the edited document
        VSCode->>File: reads the lines of the block
    end
    VSCode-->>Preview: raw Markdown of the block
    Preview-->>Writer: text box with the caret at the clicked word
    alt Done
        Writer->>Preview: Done
        Preview->>VSCode: save the text
    else Cancel
        Writer->>Preview: Cancel
        Preview-->>Writer: the rendered block comes back unchanged
    end
```

## StRS-MDOKFSTUDIO-EDIT-004

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: types in a block editor
    Preview->>VSCode: 400 ms after the last keystroke, smallest replacement
    VSCode->>File: autosave of the typed text
    alt save refused
        VSCode-->>Preview: reason
        Preview-->>Writer: typed text kept, reason shown
    end
    Writer->>Preview: Done, Cmd or Ctrl+Enter, or leaves the text box
    Preview->>VSCode: final save
    VSCode->>File: final text
    VSCode-->>Preview: one render after the final save
    Writer->>Preview: follows a link, Back or opens another document
    Preview->>VSCode: typed text saved first
```

## StRS-MDOKFSTUDIO-EDIT-005

```mermaid
stateDiagram-v2
    [*] --> Editor: block editor open
    Editor --> Editor: Enter continues the list marker
    Editor --> Editor: marker key wraps a selection
    Editor --> Editor: ArrowDown with a modifier or a selection stays in the text box
    Editor --> NextEditor: ArrowDown on the last line, changed text saved
    NextEditor --> [*]: editor of the next block open, caret at its start
```

## StRS-MDOKFSTUDIO-EDIT-006

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: clicks the plus button of an insert point
    Preview-->>Writer: empty insertion editor
    Writer->>Preview: types the new block
    Preview->>VSCode: insert the block
    VSCode->>File: block with one blank line before and after
    Writer->>Preview: clicks Start writing on an empty document
    Preview-->>Writer: editor of the first block
```

## StRS-MDOKFSTUDIO-EDIT-007

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: clicks an arrow, or presses Alt+ArrowUp or Alt+ArrowDown
    Preview->>VSCode: swap the block with its neighbour
    alt ranges do not match the document
        VSCode-->>Preview: refused with a reason
    else swap accepted
        VSCode->>File: replace the lines from the first block to the second
        VSCode-->>Preview: one undo step, one render
        Preview-->>Writer: block at its new place
    end
```

## StRS-MDOKFSTUDIO-EDIT-008

```mermaid
stateDiagram-v2
    [*] --> NoSelection: edit mode on, no editor open
    NoSelection --> Selected: Shift+click selects a run of blocks
    Selected --> Selected: Shift+Arrow grows or shrinks the run
    Selected --> Copied: Cmd or Ctrl+C puts the Markdown on the clipboard
    Selected --> Copied: cut also deletes the blocks
    Selected --> NoSelection: content patch clears the selection
    Copied --> Pasted: paste inserts new blocks after the selection
    Copied --> Copied: empty clipboard pastes nothing
    Pasted --> [*]
```

## StRS-MDOKFSTUDIO-EDIT-009

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: saves a block, moves, cuts or pastes blocks
    Preview->>VSCode: change with the shown revision and line ranges
    alt stale revision, ranges off, included block or other edit open
        VSCode-->>Preview: refusal with a reason
        Preview-->>Writer: reason shown, typed text and clipboard kept
    else change fits the current text
        VSCode->>File: one edit, line endings kept, one undo step
        VSCode-->>Preview: one render of the changed file
    else VS Code does not apply the edit
        VSCode-->>Preview: VS Code could not apply, with the reason
        Preview-->>Writer: reason shown, file unchanged
    end
```

## StRS-MDOKFSTUDIO-EDIT-010

```mermaid
sequenceDiagram
    actor R as Reader
    participant P as Preview page
    participant H as Host
    R->>P: selects text of the preview and presses the copy chord
    P->>P: maps each edge of the selection to a character of the source
    P-->>R: the clipboard holds the Markdown under the selection and the rendered selection as HTML
    Note over R,H: a text control, a block selection or a selection only in chrome keep the browser's copy
```

## StRS-MDOKFSTUDIO-EDIT-011

```mermaid
stateDiagram-v2
    direction LR
    state "Full: Strict, GFM, MyST buttons and charts and diagrams" as Full
    state "MyST: Strict and GFM buttons and MyST constructs" as MyST
    state "GFM: Strict buttons and GFM constructs" as GFM
    state "Strict: Markdown buttons" as Strict
    [*] --> GFM: no choice yet and no setting
    Strict --> GFM: the next set adds buttons
    GFM --> MyST: the next set adds buttons
    MyST --> Full: the next set adds buttons
    Full --> MyST: the writer picks a smaller set
    MyST --> GFM: the writer picks a smaller set
    GFM --> Strict: the writer picks a smaller set
    state "Stored for the workspace" as Stored
    Strict --> Stored: the writer picks a mode, the host validates and stores it
    GFM --> Stored: the writer picks a mode, the host validates and stores it
    MyST --> Stored: the writer picks a mode, the host validates and stores it
    Full --> Stored: the writer picks a mode, the host validates and stores it
    Stored --> [*]: the next preview starts in the stored mode
```

## StRS-MDOKFSTUDIO-EDIT-012

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Editing: the writer opens a block editor
    Editing --> Editing: a palette button is pressed, the editor stays open
    Editing --> Editing: the native file dialog opens and closes, the editor stays open
    Editing --> Popover: a picker or the slash menu opens
    Popover --> Editing: Escape closes the popover only
    Editing --> Committed: Done, Cmd or Ctrl and Enter, or leaving the editor
    Editing --> Closed: Escape cancels the editor
    Committed --> Closed
```

## StRS-MDOKFSTUDIO-EDIT-013

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview page
    participant Host as Host
    participant Dialog as Native dialog
    participant Field as Text box
    Writer->>Page: press the Image button
    Page->>Host: ask for an image file
    Host->>Dialog: open the file dialog, the editor stays open
    alt the writer picks a file
        Dialog-->>Host: the file path
        Host-->>Page: the path relative to the document
        Page->>Field: insert or replace the image reference, one undo step
    else the writer cancels
        Dialog-->>Host: nothing
        Host-->>Page: no path
        Page-->>Writer: the text is unchanged
    end
```

## StRS-MDOKFSTUDIO-EDIT-014

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview page
    participant Host as Host
    participant Field as Text box
    Writer->>Page: press the Reference button
    Page-->>Writer: the list shows Loading
    Page->>Host: ask for the targets
    Host->>Host: list the labelled targets, or scan at most 20 bibliography files of at most 2 MiB each
    alt the list has entries
        Host-->>Page: the entries, possibly cut, with a note
        Page-->>Writer: the list of targets
        Writer->>Page: pick one
        Page->>Field: write the reference or the citation
    else the list is empty or the host fails
        Host-->>Page: an empty list or an error
        Page-->>Writer: a message and no edit
    end
```

## StRS-MDOKFSTUDIO-EDIT-015

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: a slash at the start of a line or after a space
    Closed --> Closed: a slash inside a word
    Open --> Filtered: the writer types, matched by alias or label
    Filtered --> Open: the writer erases the filter
    Open --> Closed: Enter, Tab or a click runs the command in one edit
    Filtered --> Closed: Enter, Tab or a click runs the command in one edit
    Open --> Closed: Escape or the caret leaves, the text is kept
    Filtered --> Closed: Escape or the caret leaves, the text is kept
```

## StRS-MDOKFSTUDIO-EDIT-016

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Page paste handler
    participant Host as Host
    participant Field as Text box
    Writer->>Page: paste, or drop files from the Explorer
    alt the clipboard holds text
        Page->>Field: ordinary text paste
    else an image only
        Page->>Host: save the image
        Host-->>Page: the file image-N with its extension
        Page->>Field: a reference as a paragraph of its own
    else rich text
        Page->>Host: convert to the safe subset
        Host-->>Page: Markdown
        Page->>Field: replace the selection
    else a URL
        Page->>Field: a link, an autolink or an image
    else files dropped from the Explorer
        Page->>Field: links or images at the drop point
    end
    Note over Page,Field: one undoable edit saved with the other text
```

## StRS-MDOKFSTUDIO-EDIT-017

```mermaid
sequenceDiagram
    actor Writer
    participant Palette as Palette, slash menu or shortcut
    participant Action as Formatting action
    participant Field as Text box
    Writer->>Palette: press a button, pick a command or type a shortcut
    Palette->>Action: run on the selection or the caret
    alt the action returns an edit
        Action->>Field: one native edit, saved by the autosave
        Writer->>Field: undo
        Field-->>Writer: the text is as it was
    else the action returns nothing
        Action-->>Writer: the text is unchanged and the status line gives the reason
    end
```

## StRS-MDOKFSTUDIO-EDIT-018

```mermaid
sequenceDiagram
    actor Writer
    participant Palette as Palette or slash menu
    participant Action as GFM action
    participant Field as Text box
    Writer->>Palette: press Alert or type /alert
    Palette->>Action: run on the touched lines
    alt the caret is outside an alert
        Action->>Field: quote the lines under a note head, one edit
        Palette-->>Writer: list of alert types at the caret
        Writer->>Palette: choose a type
        Palette->>Field: the type word of the head is replaced
    else the caret is already in an alert
        Action-->>Writer: the text is unchanged
    end
```

## StRS-MDOKFSTUDIO-EDIT-019

```mermaid
sequenceDiagram
    actor Writer
    participant Palette as Palette or slash menu
    participant Action as MyST action
    participant Field as Text box
    Writer->>Palette: press Admonition or type /admonition
    Palette-->>Writer: list of admonition types
    Writer->>Palette: choose a type
    Palette->>Action: run on the touched lines
    alt the type is known
        Action->>Field: wrap the lines in a colon fence, one edit
        Writer->>Field: undo
        Field-->>Writer: the text is as it was
    else the type is missing or unknown
        Action-->>Writer: the text is unchanged
    end
```

## StRS-MDOKFSTUDIO-EMBED-001

```mermaid
sequenceDiagram
    participant Reader
    participant Studio
    participant Application
    Application->>Studio: create with the text, the mode and the files
    Studio->>Application: read the files it shows
    Reader->>Studio: edit a block, tick a box or comment
    Studio->>Application: the whole text, after each change
    Application->>Studio: a new text, a mode or a theme
    Application->>Studio: dispose
    Studio->>Application: the last text
```

## StRS-MDOKFSTUDIO-FM-001

```mermaid
sequenceDiagram
    actor Writer
    participant Doc as VS Code document
    participant Host as Host (analyse)
    participant Page as Preview
    Writer->>Doc: open a document that starts with frontmatter
    Doc->>Host: the document text
    Host->>Host: extract the block between the fences and parse the YAML
    alt the block is a valid YAML mapping
        Host->>Page: the properties table and the body
    else the YAML is invalid
        Host->>Page: one error row with the parser message and the body
    end
    Writer->>Doc: edit the text
    Doc->>Host: re-analyse 300 ms after the last change
    Host->>Page: patch the table in place, held while a field editor is open
```

## StRS-MDOKFSTUDIO-FM-002

```mermaid
stateDiagram-v2
    [*] --> Typed: the frontmatter has a string type
    Typed --> Untrusted: Restricted Mode or a standalone file
    Typed --> Searching: walk up to the nearest schema folder
    Searching --> NoFolder: no schema folder
    Searching --> NoFile: no file named by the type
    Searching --> Parsing: the schema file is found
    Parsing --> ParseError: the file cannot be parsed
    Parsing --> Compiling: relative references inlined
    Compiling --> CompileError: the schema cannot be compiled
    Compiling --> Applied: the schema applies to the frontmatter
    Untrusted --> [*]: info row
    NoFolder --> [*]: generic table
    NoFile --> [*]: info row
    ParseError --> [*]: warning row
    CompileError --> [*]: red row
    Applied --> [*]: fields follow the schema
```

## StRS-MDOKFSTUDIO-FM-003

```mermaid
sequenceDiagram
    participant Host
    participant Validator
    participant Page as Preview
    actor Writer
    Host->>Validator: the frontmatter and the schema of its type
    Validator-->>Host: the issues (JSON Schema 2020-12)
    Host->>Page: fields in schema order with their issues on their rows
    Host->>Page: the badge and the line of missing required fields
    Writer->>Page: press the badge
    Page-->>Writer: scroll to the first row with an issue and focus its value cell
```

## StRS-MDOKFSTUDIO-FM-004

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview
    participant Host
    participant Files as File system and stem index
    participant Editor as VS Code editor
    Page->>Writer: first paint with the link values pending
    Page->>Host: resolve the links about 150 ms after the render
    Host->>Files: resolve each target from its root
    Files-->>Host: found, missing, ambiguous or outside the root
    Host->>Page: the table with the status of each link
    Writer->>Page: hover or focus a link and read its tooltip
    Writer->>Page: click, or press Enter on, a link
    Page->>Host: follow the link
    alt the link resolves
        Host->>Editor: open the target
    else the link is unusable
        Host-->>Writer: a warning with the reason
    end
```

## StRS-MDOKFSTUDIO-FM-005

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview (properties table)
    participant Editor as Field editor
    participant Host
    participant Doc as VS Code document
    Writer->>Page: click a name or value cell in edit mode
    Page->>Editor: open the editor of the field type in that cell
    Writer->>Editor: type a value and press Enter
    Editor->>Host: save the field
    Host->>Host: plan the edit and check YAML, type and schema
    alt the value is accepted
        Host->>Doc: change only the lines of the field
        Doc-->>Page: the table is re-rendered in place
    else the value is refused
        Host-->>Editor: the reason is shown and the editor stays open
    end
```

## StRS-MDOKFSTUDIO-FM-006

```mermaid
sequenceDiagram
    actor Writer
    participant Menu as Field action menu
    participant Host
    participant Doc as VS Code document
    Writer->>Menu: open a field editor and choose Add field
    Menu-->>Writer: the missing schema fields, or a custom key
    Writer->>Menu: pick a schema field or type a custom key
    Menu->>Host: add the field
    Host->>Doc: insert one line where the row appears
    Doc-->>Writer: the table is re-rendered and the editor of the new field opens
    opt Remove field
        Writer->>Menu: choose Remove field
        Note over Menu: disabled when the schema requires the field
        Menu->>Host: remove the field
        Host->>Doc: delete exactly the lines of the field
    end
```

## StRS-MDOKFSTUDIO-FM-007

```mermaid
stateDiagram-v2
    [*] --> Open: the writer opens a field editor
    Open --> Saving: the writer saves the value
    Saving --> Saved: only the lines of the field change
    Saving --> Refused: the reason is shown and the typed text is kept
    Refused --> Open: the writer corrects the value
    Open --> Flushed: the writer navigates away and the text is written as typed
    Saved --> [*]
    Flushed --> [*]
```

## StRS-MDOKFSTUDIO-GFM-001

```mermaid
sequenceDiagram
    actor R as Reader
    participant P as Preview page
    R->>P: opens a document with a fenced code block or a diff block
    alt a code block in a supported language
        P-->>R: the code in the Dark+ colours, or Light+ when the dark code background is off
    else an unknown or absent language
        P-->>R: the code as plain monospace text
    end
    opt two lines or more, with the line numbers setting on
        P-->>R: the lines are numbered
    end
    opt a diff or patch block
        P-->>R: added and deleted lines marked in a full-width panel, markers kept
    end
```

## StRS-MDOKFSTUDIO-GFM-002

```mermaid
sequenceDiagram
    actor R as Reader
    participant P as Preview page
    participant H as Extension host
    R->>P: points at or tabs to a code block
    alt a block being edited or a diagram source
        P-->>R: no Copy code button
    else any other code block
        P-->>R: the Copy code button at its top-right corner
        R->>P: clicks Copy code, or presses Enter or Space on it
        P->>H: asks to copy the exact code of the block
        alt the host writes the clipboard
            H-->>P: copied
            P-->>R: the button reads Copied
        else the request is too large or the clipboard fails
            H-->>P: refused, with its reason
            P-->>R: the button shows the reason, never Copied
        end
    end
```

## StRS-MDOKFSTUDIO-GFM-003

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes GitHub Flavored Markdown, in an LF or a CRLF file
    alt a bare http(s) or www address in prose
        P-->>W: a link, trailing punctuation kept outside
    else an address in code, in a link or with another scheme
        P-->>W: plain text
    end
    opt strikethrough or a pipe table
        P-->>W: struck text and the table with its column alignment, as on GitHub
    end
    opt unsafe HTML or an unsafe link scheme
        P-->>W: dropped, never rendered
    end
```

## StRS-MDOKFSTUDIO-MDEXT-001

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a legacy bold alert marker or a coloured span, in an LF or a CRLF file
    opt a block quote that starts with a bold Note, Important or Warning marker
        P-->>W: an admonition of that type
    end
    opt a coloured span
        P-->>W: the text with its colour, only if the colour is safe
    end
```

## StRS-MDOKFSTUDIO-MDEXT-002

```mermaid
sequenceDiagram
    actor R as Reviewer
    participant P as Preview page
    participant H as Extension host
    participant F as Markdown file
    R->>P: clicks an option, or presses Space or Enter on it
    P->>P: show the option selected at once
    P->>H: choice with the options of the group
    alt an edit is open, the preview is stale or the file is read-only
        H-->>P: refusal with its reason
        P-->>R: the previous choice comes back, the reason shows
    else
        H->>F: (x) on the option, ( ) on the previous one, one undo step
        H->>P: re-render
        P-->>R: the chosen option keeps the focus
    end
```

## StRS-MDOKFSTUDIO-MYST-001

```mermaid
sequenceDiagram
    actor R as Reader
    participant P as Preview page
    R->>P: opens a document with a MyST code directive
    P-->>R: the code with its start line and emphasized lines
    opt a file name or a caption option
        P-->>R: the file name or caption above the code
    end
```

## StRS-MDOKFSTUDIO-MYST-002

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a citation, a bibliography or an unknown directive
    P-->>W: an inert, muted placeholder with its name, arguments and body
    P-->>W: a warning for a directive, and the render stays successful
    W->>P: writes a directive or fence the parser cannot build
    P-->>W: its raw source lines as a code block, and the rest of the document
```

## StRS-MDOKFSTUDIO-MYST-003

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes inline, display or aligned maths, with no network
    alt a formula KaTeX can parse
        P-->>W: the formula typeset with the bundled KaTeX
    else an invalid formula
        P-->>W: the formula source, readable and marked as an error
    end
```

## StRS-MDOKFSTUDIO-MYST-004

```mermaid
sequenceDiagram
    actor A as Sphinx author
    participant P as Preview page
    participant H as Extension host
    A->>P: opens a document that uses MyST syntax
    H->>H: reads the nearest conf.py as text, never running it
    alt conf.py does not enable an extension the document uses
        H-->>P: one warning per missing extension, at its first use
        P-->>A: a one-line banner with the count, Open Problems and Close
        opt a trusted workspace
            H-->>A: the warnings in the Problems view
        end
        A->>P: clicks Open Problems
        P->>H: asks to open the Problems view
        H-->>A: the Problems view opens
    else the enabled extensions are not certain
        P-->>A: no warning
    end
```

## StRS-MDOKFSTUDIO-MYST-005

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant H as Extension host
    W->>P: writes a label and a reference role to it
    P-->>W: a faint anchor icon at the label target
    P-->>W: an in-page link that shows the target text or the given text
    W->>P: in edit mode, clicks the anchor icon and types a new name
    P->>H: asks to rename the label
    alt the label is still on its line and no edit is open
        H->>H: changes only the label text, as one undo step
        H-->>P: renamed, with the count of references that still use the old name
        P-->>W: the new name and the count
    else a stale, malformed or blocked rename
        H-->>P: refused, with its reason
        P-->>W: the reason, and the document is unchanged
    end
```

## StRS-MDOKFSTUDIO-MYST-006

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a table of contents directive
    loop each document it names
        alt the document exists
            P-->>W: a link labelled by its title, first heading or file name
        else the document is missing
            P-->>W: warned text without a link
        end
    end
```

## StRS-MDOKFSTUDIO-MYST-007

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes an admonition or a pair of context tags
    alt an admonition of a named kind, a version admonition or a Quarto callout
        P-->>W: a panel with the title, accent colour, badge and Markdown body of its kind
    else an admonition inside another, or a dropdown
        P-->>W: the inner panel inside its parent, the dropdown collapsed under its title
    else a context tag alone on its line with its closing tag
        P-->>W: a panel titled with the tag around the Markdown between the tags
    else an unpaired or non-context tag
        P-->>W: the tag stays visible as text
    end
```

## StRS-MDOKFSTUDIO-MYST-008

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a grid of cards, a card or a tab set
    alt a grid
        P-->>W: the items in the columns of its argument, chosen by the pane width
    else a card, in a grid or alone
        P-->>W: its header, title, body and footer, in that order
    else a tab set
        P-->>W: a tab bar with the tab titles and the panel of the selected tab
        W->>P: clicks a tab, or presses an arrow, Home or End on it
        P-->>W: only the panel of that tab, and the tabs of the same sync key selected
    end
```

## StRS-MDOKFSTUDIO-MYST-009

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a figure, a table directive or a raw HTML table
    alt a figure
        P-->>W: the image, alt text, caption and id, with the width and alignment of the source
    else a list-table, csv-table or table directive
        P-->>W: an ordinary table with its caption, header rows, widths and alignment
    else a raw HTML table
        P-->>W: a table rebuilt from the allowed tags and attributes, active content removed
    end
```

## StRS-MDOKFSTUDIO-MYST-010

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    W->>P: writes a definition list or an inline role
    alt a term followed by definition lines
        P-->>W: a definition list
    else a sub, sup, abbr or kbd role
        P-->>W: subscript, superscript, an abbreviation with its expansion as title, or a key
    else a doc or download role
        P-->>W: a plain link to the written target
    else a numref role
        P-->>W: an inert placeholder, never a numbered link
    end
```

## StRS-MDOKFSTUDIO-PREVIEW-001

```mermaid
sequenceDiagram
    actor W as Writer
    participant E as VS Code editor
    participant H as Extension host
    participant P as Preview page
    W->>E: types in the Markdown file
    E->>H: the buffer changes
    H->>H: cancel the older render and render the unsaved text
    H->>P: sanitized update
    P->>P: patch the changed blocks
    P-->>W: the preview shows the blocks
    Note over E,P: another tool, an undo or a redo changes the text
    E->>H: the text changes
    H->>P: update
    P-->>W: the changed blocks glow briefly
```

## StRS-MDOKFSTUDIO-PREVIEW-002

```mermaid
sequenceDiagram
    actor W as Writer
    participant H as Extension host
    participant F as Included file
    participant P as Preview page
    W->>H: writes an include directive in the document
    H->>F: read the included Markdown file
    alt supported form, inside the allowed root, no cycle
        F-->>H: Markdown text
        H->>P: included blocks in place of the directive
    else refused or unsupported
        H->>P: a placeholder in place of the directive
    end
    P-->>W: shows the included content in place
    W->>F: edits the content in its own file
```

## StRS-MDOKFSTUDIO-PREVIEW-003

```mermaid
stateDiagram-v2
    [*] --> Rendering
    Rendering --> GoodPage: render succeeds
    Rendering --> ErrorPage: first render fails
    Rendering --> StalePage: a later render fails
    GoodPage --> Rendering: new edit
    StalePage --> Rendering: new edit
    ErrorPage --> Rendering: new edit
    GoodPage: Good page
    StalePage: Last good page stays, diagnostics listed
    ErrorPage: Error page with the failure message
```

## StRS-MDOKFSTUDIO-PREVIEW-004

```mermaid
stateDiagram-v2
    [*] --> Rendered
    Rendered --> Measured: each block is measured
    Measured --> Scrolling: a table wider than the box
    Measured --> AsIs: a table that fits
    Measured --> Wrapped: a long word or a long URL
    Scrolling: Scrolls in its own box with shaded edges
    AsIs: Left as it is
    Wrapped: The text wraps
    Scrolling --> NoOverflow
    AsIs --> NoOverflow
    Wrapped --> NoOverflow
    NoOverflow: No sideways scroll of the page, within 1 px
    NoOverflow --> [*]
```

## StRS-MDOKFSTUDIO-PREVIEW-005

```mermaid
stateDiagram-v2
    [*] --> Margin: nothing stored
    Margin --> Auto: the Width button
    Auto --> Full: the Width button
    Full --> Margin: the Width button
    Margin: Blocks stay in the text column
    Auto: Wide blocks break out of the column
    Full: No column limit and a small gutter
    Margin --> Margin: the maxContentWidth setting changed
    Auto --> Auto: the maxContentWidth setting changed
    Full --> Full: the maxContentWidth setting changed
    note right of Margin: reopening the preview starts from the stored mode
```

## StRS-MDOKFSTUDIO-PREVIEW-006

```mermaid
sequenceDiagram
    participant Page as Page runtime
    participant Measure as Clearance measure
    participant CSS as Page style
    Page->>Measure: the page opens, or a resize, a font load, a toolbar collapse or a width mode change
    loop until the layout is quiet
        Measure->>Measure: read the rectangles of the toolbar, the column and the first control
        Measure->>Page: publish the first clearance, the first inset and the toolbar bottom
    end
    Page->>CSS: the published values
    CSS->>CSS: move the first control down or narrow it out of the toolbar's way
```

## StRS-MDOKFSTUDIO-PREVIEW-007

```mermaid
stateDiagram-v2
    [*] --> Cream: no theme chosen yet
    Current --> Dark: the Theme button
    Dark --> White: the Theme button
    White --> Cream: the Theme button
    Cream --> Current: the Theme button
    Current: Follows the VS Code theme
    Dark: Paints the page, toolbar, heading band and notes
    White: Paints the page, toolbar, heading band and notes
    Cream: Paints the page, toolbar, heading band and notes
    note right of Current: the redraw waits while a block editor is open
```

## StRS-MDOKFSTUDIO-PREVIEW-008

```mermaid
sequenceDiagram
    actor Reader
    participant Page as Preview page
    participant Host as Host
    participant Store as Workspace state
    Reader->>Page: press the Theme button
    Page->>Host: the chosen mode
    alt a known mode
        Host->>Store: store the mode
    else an unknown mode
        Host-->>Page: dropped, the stored mode stays
    end
    Reader->>Page: reopen the preview
    Page->>Host: ready
    Host-->>Page: the stored workspace mode, else the saved panel mode, else Cream
```

## StRS-MDOKFSTUDIO-PREVIEW-009

```mermaid
stateDiagram-v2
    [*] --> Zoom100: no zoom saved
    Zoom100: 100 percent
    Zoom70: 70 percent, Zoom out disabled
    Zoom200: 200 percent, Zoom in disabled
    Zoom100 --> Zoom70: Zoom out, steps of 10 points
    Zoom100 --> Zoom200: Zoom in, steps of 10 points
    Zoom70 --> Zoom100: Zoom in, steps of 10 points
    Zoom200 --> Zoom100: Zoom out, steps of 10 points
    note right of Zoom100: reopening starts from the panel zoom, else the workspace zoom, else 100
```

## StRS-MDOKFSTUDIO-PREVIEW-010

```mermaid
stateDiagram-v2
    [*] --> Expanded: initial state is the panel choice, else the workspace choice, else collapsed
    Expanded --> Collapsed: collapse
    Collapsed --> Expanded: expand
    Collapsed --> Collapsed: load hint shown once
    Expanded --> Expanded: choice stored for the workspace
```

## StRS-MDOKFSTUDIO-PREVIEW-011

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Folded: fold a section, or Fold all
    Folded --> Open: unfold, or Unfold all
    Folded --> Open: find or navigation targets inside
    Open --> Open: kept across a patch and a reload
    Folded --> Folded: kept across a patch and a reload
```

## StRS-MDOKFSTUDIO-PREVIEW-012

```mermaid
sequenceDiagram
    actor Writer
    participant Pre as Preview
    participant Host as Extension host
    participant Src as Source file
    Writer->>Pre: Cmd or Ctrl+F
    Pre-->>Writer: find bar, matches and count
    Writer->>Pre: Enter walks the matches
    Writer->>Pre: Replace all
    Pre->>Host: dry run, skipped count shown
    Host->>Src: edits the source spans in one undo step
    Note over Pre,Host: refused while a block editor is open
    Host-->>Pre: new counts
```

## StRS-MDOKFSTUDIO-PREVIEW-013

```mermaid
sequenceDiagram
    actor Reader
    participant Pre as Preview
    participant Ext as Extension
    Reader->>Pre: scrolls
    Pre->>Pre: heading path up to the depth setting
    Pre-->>Reader: band with one line per heading, shadow under it
    Reader->>Ext: changes the sticky headings setting
    Ext->>Pre: new page
```

## StRS-MDOKFSTUDIO-PREVIEW-014

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Column: open, wide pane
    Closed --> Rail: open, pane under 760 px
    Column --> Closed: close
    Rail --> Closed: close
    Column --> Column: current entry follows, click an entry, twisty
    Rail --> Rail: current entry follows, click an entry
    Column --> Column: state stored
```

## StRS-MDOKFSTUDIO-PREVIEW-015

```mermaid
sequenceDiagram
    actor Writer
    participant Pre as Preview
    participant Ext as Extension
    participant Src as Source file
    Writer->>Pre: types in a block editor
    Writer->>Pre: clicks a link
    Pre->>Ext: save flushed first
    Ext->>Src: change written
    Pre->>Ext: place recorded
    Ext->>Pre: target opened, history state pushed
    Writer->>Pre: Back or Next
    Pre-->>Writer: previous or next place
```

## StRS-MDOKFSTUDIO-PREVIEW-016

```mermaid
sequenceDiagram
    actor Reader
    participant Pre as Preview
    participant Host as Extension host
    Pre->>Host: links in view, batches of up to 64
    Host->>Host: classifies and resolves each link
    Host-->>Pre: tooltip, or warning icon
    Reader->>Pre: clicks a link
    Pre->>Host: click
    Host-->>Reader: opens it, hands it to the OS, or warns
```

## StRS-MDOKFSTUDIO-PREVIEW-017

```mermaid
sequenceDiagram
    actor Writer
    participant Ed as Text editor
    participant Ext as Extension
    participant Pre as Preview
    Writer->>Pre: pairs the preview with the editor
    Writer->>Pre: presses Anchor
    Pre->>Ext: mode stored
    Ext->>Pre: preview aligned
    Writer->>Ed: scrolls
    Ed->>Ext: cursor line, with the setting on
    Ext->>Pre: block outlined
```

## StRS-MDOKFSTUDIO-PREVIEW-018

```mermaid
sequenceDiagram
    actor Writer
    participant Pre as Preview
    participant Host as Extension host
    participant File as HTML file
    Writer->>Pre: Export
    Pre->>Pre: diagrams awaited, snapshot taken
    Host-->>Writer: link warning, cancel stops here
    Host-->>Writer: save dialog, cancel stops here
    Host->>Host: styles, theme, images and math embedded, no script
    Host->>File: one file written
```

## StRS-MDOKFSTUDIO-REVIEW-001

```mermaid
sequenceDiagram
    actor Reviewer
    participant Host
    participant Doc as Document
    participant File as Comments file
    participant Page as Preview
    Host->>Doc: read the markers and thread blocks
    Host->>File: read the comments file, when there is one
    alt the file is valid or absent
        Host->>Page: the threads of both
    else the file is not valid
        Host->>Page: the threads of the document
        Host-->>Reviewer: one warning, the file stays untouched
    end
    Page->>Page: highlight each passage and list the orphans
    Reviewer->>Page: click a highlight
    Page-->>Reviewer: the thread popover
```

## StRS-MDOKFSTUDIO-REVIEW-002

```mermaid
sequenceDiagram
    actor Reviewer
    participant Page as Preview
    participant Host
    participant Doc as Document
    Reviewer->>Page: select text and press Comment
    Page-->>Reviewer: the comment box opens
    Reviewer->>Page: Save
    Page->>Host: create the thread
    Host->>Doc: markers and thread block under the author name, one undo step
    alt accepted
        Host->>Page: post the threads again
    else refused
        Host-->>Page: the reason
        Page-->>Reviewer: the typed text stays
    end
    Reviewer->>Page: reply, resolve, reopen, delete (confirmed) or move its target
    Page->>Host: the change for that thread
    Host->>Doc: change only the ranges of that thread
```

## StRS-MDOKFSTUDIO-REVIEW-003

```mermaid
stateDiagram-v2
    [*] --> Anchored: the thread sits on its passage
    Anchored --> Anchored: edits keep the markers around the passage
    Anchored --> Shifted: edits move the lines of a comments file thread in memory
    Shifted --> Anchored: the quote is found at another place
    Anchored --> Orphaned: the markers or the quote are gone
    Orphaned --> Anchored: they come back
    Anchored --> Renamed: the document is renamed or moved
    Renamed --> Anchored: the comments file follows unless the new name is taken
```

## StRS-MDOKFSTUDIO-REVIEW-004

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview
    participant Editor
    Page-->>Writer: gray chips for comments, green chips for threads
    Writer->>Page: click a chip
    Page-->>Writer: the comment box opens
    Writer->>Page: press the Comments button
    Page-->>Writer: gray and thread chips are hidden
    Writer->>Page: the setting turned off also turns review threads off
    Writer->>Editor: the TODO action from the palette or slash menu
    Editor-->>Writer: the line is wrapped, or unwrapped when it already is
```

## StRS-MDOKFSTUDIO-REVIEW-005

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview
    participant Host
    participant Doc as Document
    Writer->>Page: Thread in a block editor
    Page->>Doc: markers around the block and a thread block, on save
    Writer->>Page: click the thread chip
    Page-->>Writer: the thread opens
    Writer->>Page: Reply or Delete
    Page->>Host: the change
    alt an edit is open
        Host-->>Writer: save or cancel the edit first
    else
        Host->>Doc: change only the thread lines
    end
```

## StRS-MDOKFSTUDIO-REVIEW-006

```mermaid
sequenceDiagram
    actor Writer
    participant Doc as VS Code document
    participant Git as Git extension
    participant Host as Host (incoming changes)
    participant Page as Preview
    Writer->>Doc: edit the document
    Host->>Git: read the file at the last commit (at most 1 MiB)
    Git-->>Host: the text at the last commit
    Host->>Host: compare the lines with the shown text
    Host->>Page: the changed line ranges
    Page->>Page: mark the innermost changed blocks with a green change bar
    Writer->>Page: press the Diff button
    Page-->>Writer: the change bars are hidden
```

## StRS-MDOKFSTUDIO-REVIEW-007

```mermaid
sequenceDiagram
    actor Writer
    participant Page as Preview
    participant Host
    participant Git as Git extension
    Writer->>Page: press the Side-by-side button
    Page->>Host: the diff is on
    Host->>Git: read the file at the last commit
    Git-->>Host: the text at the last commit
    Host->>Page: the rendered last-commit blocks and the changed hunks
    Page->>Page: show each changed block as a card, last commit left and current right
    Page-->>Writer: removed and added words are marked
    Writer->>Page: press the button again
    Page-->>Writer: the original blocks are back
```

## StRS-MDOKFSTUDIO-REVIEW-008

```mermaid
sequenceDiagram
    actor Writer
    participant Agent
    participant Watcher as Watcher script
    participant File as Markdown file
    Writer->>Agent: start the review skill on the file
    Agent->>Watcher: wait for a change
    Writer->>File: save a comment
    Watcher-->>Agent: the change as a diff, after the delay
    Agent->>File: reply in the thread
    Agent->>Watcher: wait again
    Writer->>File: resolve the thread
```

## StRS-MDOKFSTUDIO-TABLE-001

```mermaid
sequenceDiagram
    actor Writer
    participant Cell as Cell editor
    participant VSCode as VS Code
    participant File
    Writer->>Cell: clicks a cell of a pipe table in edit mode
    Cell-->>Writer: raw Markdown of the cell, the table keeps its layout
    Writer->>Cell: types
    Cell->>VSCode: autosave of the whole table
    VSCode->>File: the table with the typed text
    Writer->>Cell: Tab moves to the next cell, the change kept
    alt Enter, Done or a click away
        Cell->>VSCode: commit of the cell
        VSCode->>File: final text of the table
    else Escape or Cancel
        Cell-->>Writer: the cell goes back to what it was
    else save refused
        VSCode-->>Cell: reason
        Cell-->>Writer: reason in the table bar, typed text kept
    end
```

## StRS-MDOKFSTUDIO-TABLE-002

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: drags a row or column handle, or presses Alt+arrow
    Preview->>VSCode: move the row or column
    alt table or state without a move
        VSCode-->>Preview: refused
    else move accepted
        VSCode->>File: one source edit, header rows kept
        Preview-->>Writer: row or column at its new position
    end
```

## StRS-MDOKFSTUDIO-TABLE-003

```mermaid
stateDiagram-v2
    [*] --> CellEditor: cell editor open
    CellEditor --> NextCell: Tab
    CellEditor --> PreviousCell: Shift+Tab
    CellEditor --> NeighbourCell: arrow key at the edge of the text
    CellEditor --> NewRow: Tab in the last cell adds a row
    NextCell --> CellEditor
    PreviousCell --> CellEditor
    NeighbourCell --> CellEditor
    NewRow --> CellEditor
```

## StRS-MDOKFSTUDIO-TABLE-004

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: clicks a cell
    Preview-->>Writer: cell editor and the table bar with the position of the cell
    Writer->>Preview: presses Row below, Row above, Col left or Row −
    alt button disabled or model refuses
        Preview-->>Writer: nothing changed
    else edit accepted
        Preview->>VSCode: save the table edit
        VSCode->>File: table with the row or column changed
    end
```

## StRS-MDOKFSTUDIO-TABLE-005

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: runs List table, Pipe table or the table bar button
    alt content would be lost, or already in the target form
        Preview-->>Writer: reason ending Nothing was changed.
    else conversion accepted
        Preview->>VSCode: convert the table
        VSCode->>File: table in the other form, one edit
    end
```

## StRS-MDOKFSTUDIO-TABLE-006

```mermaid
sequenceDiagram
    actor Writer
    participant Preview
    participant VSCode as VS Code
    participant File
    Writer->>Preview: edits one cell of a pipe table
    Preview->>VSCode: save the table
    VSCode->>File: only the line of that cell changes
    Note over File: an unchanged table gives back the original text
```

## StRS-MDOKFSTUDIO-TABLE-007

```mermaid
sequenceDiagram
    actor Writer
    participant Cell as Cell editor
    participant VSCode as VS Code
    participant File
    Writer->>Cell: selects text, presses Bold or Cmd/Ctrl+B
    Cell-->>Writer: the cell text is formatted, the row stays whole
    Writer->>Cell: presses Enter or Done
    Cell->>VSCode: save the table with the cell text
    VSCode->>File: the row of the cell changes, pipes escaped
```

## StRS-MDOKFSTUDIO-TABLE-008

```mermaid
sequenceDiagram
    actor Writer
    participant Editor as Block editor
    participant VSCode as VS Code
    participant File
    Writer->>Editor: types /tab, chooses 3 x 2 in the size grid
    Editor-->>Writer: a pipe table on its own lines, Column 1 selected
    Writer->>Editor: runs Column alignment, Center
    Editor-->>Writer: only the delimiter cell of the caret's column changes
    Writer->>Editor: saves the block
    Editor->>VSCode: save the block with the table
    VSCode->>File: the table is written after the paragraph
```

## StRS-MDOKFSTUDIO-TRUST-001

```mermaid
flowchart LR
    T[Trusted writer] --> E[Editable document]
    R[Writer in Restricted Mode or on a standalone file] --> E
    E --> S[Edits written to the document]
    R -.->|feature that needs trust| X[Disabled with its reason]
```

## StRS-MDOKFSTUDIO-TRUST-002

```mermaid
sequenceDiagram
    actor W as Writer
    participant P as Preview page
    participant H as Extension host
    participant F as Local image
    W->>P: previews a document with a local image
    P->>H: ask for the image
    alt relative path inside the allowed roots
        H->>F: check an existing regular file
        H-->>P: address of the file
        P-->>W: image shown
    else outside the roots or not a regular file
        H-->>P: refusal with a code
        P-->>W: no image
    end
```

## StRS-MDOKFSTUDIO-TRUST-003

```mermaid
sequenceDiagram
    actor R as Reader
    participant H as Extension host
    participant S as Sanitizer
    participant P as Preview page
    R->>H: opens a document with scripts and unsafe HTML
    H->>S: raw HTML of the document
    S-->>H: scripts, frames, forms and event handlers removed
    H->>P: inert page under a strict content policy
    P-->>R: the document shows with no foreign code and no network load
```

## StRS-MDOKFSTUDIO-TRUST-004

```mermaid
sequenceDiagram
    participant P as Preview page
    participant H as Extension host
    P->>H: message
    alt registered type with a valid envelope
        H->>H: match the render or document the host holds
        H-->>P: handled, or answered as out of date
    else anything else
        H-->>P: ignored without a visible change
    end
    H->>P: content patch
    alt registered type, addressed to the page, within bounds
        P->>P: patch accepted
    else out of bounds
        P->>P: patch not accepted
    end
```

## StRS-MDOKFSTUDIO-TRUST-005

```mermaid
flowchart LR
    R[Reader] -->|reads| M[Messages of the preview]
    R -->|looks at| X[Extensions view]
    M --> S[Speak of the product, never of the build tool]
    X --> I[The Studio own icon]
```

## StRS-MDOKFSTUDIO-TRUST-006

```mermaid
flowchart LR
    M[Maintainer] -->|installs on the pinned Node.js| N[Official registry]
    N --> B[Build from pinned dependencies]
    B -->|packages| K[Extension package]
    K --> O[Bundles the preview loads]
```

## StRS-MDOKFSTUDIO-TRUST-007

```mermaid
flowchart LR
    U[Writer] -->|writes and previews| E[Extension]
    E --> L[Everything stays on the machine]
    E -.->|no data collected, no network call of its own| X[Outside world]
```

## StRS-MDOKFSTUDIO-WORK-001

```mermaid
flowchart LR
    W([Writer]) -->|Open Preview to Side: command, Explorer, title button, key| P[Preview panel]
    W -->|Open With: Markdown OKF Schema Studio tab| P
    R([Reader]) -->|opens several previews, one per file| P
    B[VS Code built-in preview] -.->|keeps working beside it| P
    P -->|file refused: message, no panel| W
```

## StRS-MDOKFSTUDIO-WORK-002

```mermaid
sequenceDiagram
    actor Writer
    participant VS as VS Code
    participant Ext as Extension
    participant Pre as Preview
    Writer->>VS: switches the active editor
    VS->>Ext: active editor changed
    Ext->>Ext: is the file eligible
    Ext->>Pre: newest following preview goes pending
    Ext->>Pre: renders the new file, sets the title
    Writer->>Pre: presses Refresh
    Ext->>Pre: renders again from the editor buffer
    Pre-->>Writer: reading place kept
```

## StRS-MDOKFSTUDIO-WORK-003

```mermaid
sequenceDiagram
    actor Writer
    participant VS as VS Code
    participant Ext as Extension
    participant Wk as Render worker
    participant Pre as Preview
    Writer->>VS: edits, or the file changes outside
    VS->>Ext: change event
    Ext->>Ext: waits for the debounce
    Ext->>Wk: render the document
    Wk-->>Ext: result, or stopped if a newer edit supersedes it
    Ext->>Pre: patch in place with a glow, or a new page
    Pre-->>Writer: ready
    Note over Ext,Pre: after the timeout the full document is rendered
```

## StRS-MDOKFSTUDIO-WORK-004

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Ready: render done
    Ready --> PendingNotice: new edit, notice shown
    PendingNotice --> Ready: render done
    PendingNotice --> Failed: render fails, last good page kept
    Failed --> Recovered: next render succeeds
    Recovered --> Ready
    Ready --> SourceMissing: file deleted or moved
    Failed --> SourceMissing: file deleted or moved
    SourceMissing --> [*]
```

## StRS-MDOKFSTUDIO-WORK-005

```mermaid
sequenceDiagram
    actor Writer
    participant Ed as Text editor
    participant Ext as Extension
    participant Pre as Preview
    Writer->>Ed: scrolls
    Ed->>Ext: first visible line
    Ext->>Pre: page scrolls to that line
    Pre-->>Ext: echo of the scroll, ignored
    Writer->>Pre: scrolls or clicks
    Pre->>Ext: top line of the preview
    Ext->>Ed: editor reveals the line
    Ext->>Pre: anchor restored after a patch
```

## StRS-MDOKFSTUDIO-WORK-006

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Serialized: window reload
    Serialized --> Restored: source file found, same place
    Serialized --> SourceMissing: source file gone
    Restored --> Open
    Open --> Open: view choices stored
    Restored --> Restored: view choices read back
```

## StRS-MDOKFSTUDIO-WORK-007

```mermaid
sequenceDiagram
    actor Reader
    participant VS as VS Code
    participant Ext as Extension manifest
    Reader->>VS: opens Settings
    VS->>Ext: reads the contributed settings
    Ext-->>VS: groups in order, with defaults and descriptions
    VS-->>Reader: lists the groups
```

## StRS-MDOKFSTUDIO-WORK-008

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Closed: preview closed, render stopped, watchers and Problems entries removed
    Closed --> [*]
    Open --> FolderRemoved: workspace folder removed, reads restricted
    FolderRemoved --> Open: folder added back
```

## StRS-MDOKFSTUDIO-WORK-009

```mermaid
flowchart LR
    R([Reader]) -->|Open as Text on a Studio tab| T[Text editor of the file]
    R -->|jumps to a line while the side preview is open| P[Side preview with the line marked]
    O[Old Studio setting for Markdown files] -->|restored once, silently| A[Editor association of VS Code]
```

## StRS-MDOKFSTUDIO-WORK-010

```mermaid
flowchart LR
    W([Writer]) -->|splits a Studio tab| P[Text on the left, Studio on the right]
    W -->|opens another Markdown file in either pane| F[Both panes follow]
    W -->|turns the Anchor button off| U[Panes scroll and navigate independently]
```

