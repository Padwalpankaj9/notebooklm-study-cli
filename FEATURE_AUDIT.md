# NotebookLM Feature Audit

Last updated: May 14, 2026

This file compares the live NotebookLM web UI against the current `notebooklm-study` wrapper.

## Live NotebookLM UI confirmed during sweep

Observed in the Studio panel:

- Audio Overview
- Video Overview
- Mind Map
- Reports
- Flashcards
- Quiz
- Infographic
- Slide Deck
- Data Table

Observed elsewhere in the notebook UI:

- Analytics
- Share notebook
- Notebook settings
- Add sources
- Chat options
- Artifact download menus
- Artifact revise flows

## What the wrapper now covers

Implemented and exposed through `notebooklm-study`:

- Login and persistent local auth
- Notebook creation
- Transcript ingest from files and folders
- Source add flows for:
  - local files
  - URLs
  - copied text
  - YouTube links
  - Google Drive
  - NotebookLM research
- Source inspection:
  - list
  - get
  - source guide
  - fulltext
  - refresh
- Artifact generation:
  - Mind Map
  - Slide Deck
  - Infographic
  - Video Overview
  - Audio Overview
  - Report
  - Flashcards
  - Quiz
  - Data Table
- Artifact inspection:
  - list
  - get
  - wait
  - report suggestions
  - direct download
- Local mind map rendering:
  - JSON -> D2
  - JSON -> SVG
  - JSON -> PNG
  - Mermaid fallback
- Performance flow:
  - adds all transcript sources before waiting for processing
  - starts enabled non-mind-map artifacts before waiting and downloading
  - downloads by exact artifact ID after completion

## Artifact knob coverage

Covered through the installed backend:

- Audio:
  - format `deep-dive|brief|critique|debate`
  - length `short|default|long`
  - language
  - prompt
- Video:
  - format `explainer|brief|cinematic`
  - styles `auto|classic|whiteboard|kawaii|anime|watercolor|retro-print|heritage|paper-craft`
  - language
  - prompt
- Slide deck:
  - format `detailed|presenter`
  - length `default|short`
  - language
  - prompt
  - download `pdf|pptx`
- Report:
  - format `briefing-doc|study-guide|blog-post|custom`
  - language
  - prompt
  - append instructions
- Flashcards:
  - quantity `fewer|standard|more`
  - difficulty `easy|medium|hard`
  - prompt
  - download `json|markdown|html`
- Quiz:
  - quantity `fewer|standard|more`
  - difficulty `easy|medium|hard`
  - prompt
  - download `json|markdown|html`
- Infographic:
  - orientation `landscape|portrait|square`
  - detail `concise|standard|detailed`
  - style `auto|sketch-note|professional|bento-grid|editorial|instructional|bricks|clay|anime|kawaii|scientific`
  - language
  - prompt
- Data table:
  - language
  - prompt
- Mind map:
  - native generation
  - wrapper-side render controls:
    - engine `d2|mermaid`
    - `png`
    - `svg`

## Still not surfaced through this wrapper

These are either browser-only or present in the backend but not wrapped yet:

- Video overview `Custom` style card shown in the browser
- Individual slide revision commands
- Share notebook flows
- Analytics viewer

## Live UI details captured

Audio Overview dialog:

- formats: `Deep Dive`, `Brief`, `Critique`, `Debate`
- length: `Short`, `Default`, `Long`
- language
- freeform prompt

Video Overview dialog:

- formats: `Explainer`, `Brief`
- styles: `Auto-select`, `Custom`, `Classic`, `Whiteboard`, `Kawaii`, `Anime`, `Watercolor`, `Retro print`, `Heritage`, `Paper-craft`
- language
- freeform prompt

Infographic dialog:

- orientation: `Landscape`, `Portrait`, `Square`
- detail: `Concise`, `Standard`, `Detailed`
- styles listed above
- language
- freeform prompt

Slide Deck dialog:

- formats: `Detailed Deck`, `Presenter Slides`
- length: `Short`, `Default`
- language
- freeform prompt

Flashcards dialog:

- quantity: `Fewer`, `Standard`, `More`
- difficulty: `Easy`, `Medium`, `Hard`
- topic prompt

Quiz dialog:

- quantity: `Fewer`, `Standard`, `More`
- difficulty: `Easy`, `Medium`, `Hard`
- topic prompt

Reports dialog:

- formats: `Create Your Own`, `Briefing Doc`, `Study Guide`, `Blog Post`

Data Table dialog:

- language
- freeform prompt

Notebook settings dialog:

- conversation goal in the UI: `Default`, `Learning Guide`, `Custom`
- response length in the UI: `Default`, `Longer`, `Shorter`

The installed backend still exposes chat modes as:

- `default`
- `learning-guide`
- `concise`
- `detailed`

That mismatch is real, so agents should treat the browser UI and backend CLI as similar but not identical surfaces.

## Download findings

Live browser confirmation:

- Slide decks can be downloaded from the UI as `PDF` or `PPTX`
- The wrapper can now also download decks by artifact ID through the backend CLI
- Mind maps still download natively as JSON
- Infographics download natively as PNG
- Long paper-based deck runs can exceed a single `artifact-wait --timeout 300` window without actually failing
- Reliable agent flow for slow decks:
  - start generation
  - list artifacts
  - capture exact artifact ID
  - retry `artifact-wait` or re-check `artifact-list`
  - download by exact artifact ID

## Priority gaps if we keep expanding

Highest-value next upgrades:

- browser-backed custom video style support
- share commands
- analytics commands
- artifact revise flows

If a future task needs those browser-only controls, the right direction is a hybrid model:

- use backend CLI for stable supported flows
- fall back to Playwright for browser-only controls
