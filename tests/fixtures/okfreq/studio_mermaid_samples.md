<!-- Markdown OKF Studio's diagrams, kept as real-world samples for the okfreq drawing tests. -->

## StRS-MDOKFSTUDIO-EDIT-011 (1040 chars)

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

## StRS-MDOKFSTUDIO-PREVIEW-004 (505 chars)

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

## StRS-MDOKFSTUDIO-TRUST-007 (184 chars)

```mermaid
flowchart LR
    U[Writer] -->|writes and previews| E[Extension]
    E --> L[Everything stays on the machine]
    E -.->|no data collected, no network call of its own| X[Outside world]
```

## largest sequenceDiagram: StRS-MDOKFSTUDIO-EDIT-016 (834 chars)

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

## largest flowchart: StRS-MDOKFSTUDIO-WORK-001 (333 chars)

```mermaid
flowchart LR
    W([Writer]) -->|Open Preview to Side: command, Explorer, title button, key| P[Preview panel]
    W -->|Open With: Markdown OKF Schema Studio tab| P
    R([Reader]) -->|opens several previews, one per file| P
    B[VS Code built-in preview] -.->|keeps working beside it| P
    P -->|file refused: message, no panel| W
```

