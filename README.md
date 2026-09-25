# NotebookLM Study CLI

NotebookLM Study CLI turns transcript folders and study sources into repeatable
NotebookLM workflows. It can create notebooks, ingest sources in batches,
generate study artifacts, and download the results into a local output folder.

The project wraps `notebooklm-py` with a practical command surface for students,
teachers, and self-learners who want the same study bundle workflow to run the
same way every time.

## Features

- Batch transcript ingest from files or folders.
- Source add flows for files, URLs, pasted text, YouTube links, Google Drive,
  and NotebookLM research.
- Artifact generation for mind maps, slide decks, reports, flashcards, quizzes,
  infographics, audio overviews, video overviews, and data tables.
- Download helpers for generated artifacts.
- Local mind map rendering from NotebookLM JSON into D2, SVG, PNG, or Mermaid.
- Reusable presets for course review and book deck workflows.
- Project-local wrapper mode that keeps browser state and auth under
  `.runtime/` by default.

## Install

Requires UV. The repository pins Python 3.13 and creates its project-local
environment automatically on first use.

```bash
git clone https://github.com/Padwalpankaj9/notebooklm-study-cli.git
cd notebooklm-study-cli
uv sync
uv run playwright install chromium
```

You can run the installed command:

```bash
notebooklm-study --help
```

Or use the repo-local wrapper:

```bash
./notebooklm-study --help
```

The wrapper asks UV to repair the environment from `uv.lock` before every run,
then imports this project directly from its source directory. It does not
depend on editable-install `.pth` files, so macOS hidden file flags cannot make
the command disappear.

## First Login

```bash
./notebooklm-study login
```

The wrapper stores NotebookLM and Playwright runtime state in `.runtime/`.
That folder is intentionally ignored by git.

Check the isolated profile and authentication at any time:

```bash
./notebooklm-study doctor --json
```

## Quick Start

Create a study bundle from a transcript folder:

```bash
./notebooklm-study run "CS7641 Unit 1" \
  --transcript-dir demo-inputs/learning-demo \
  --output-dir ./out/cs7641-unit-1 \
  --report \
  --report-format study-guide \
  --flashcards \
  --quiz \
  --deck-format presenter \
  --deck-length short \
  --deck-download-format pdf \
  --video-style whiteboard \
  --video-format explainer \
  --json
```

Use staged commands when you want faster feedback:

```bash
./notebooklm-study ingest "Course Unit 1" \
  --transcript-dir demo-inputs/learning-demo \
  --json

./notebooklm-study generate \
  --notebook <notebook-id> \
  --output-dir ./out/course-unit-1 \
  --mind-map \
  --slide-deck \
  --json
```

Inspect artifact options:

```bash
./notebooklm-study artifact-knobs --json
```

List built-in presets:

```bash
./notebooklm-study preset list --json
```

## Mind Map Rendering

If D2 is installed, downloaded NotebookLM mind map JSON can be rendered into
visual files:

```bash
brew install d2
./notebooklm-study render-mind-map path/to/mind-map.json --png --svg
```

Mermaid output is also available when D2 is not installed:

```bash
./notebooklm-study render-mind-map path/to/mind-map.json --engine mermaid
```

## Demo Content

`demo-inputs/learning-demo/` contains synthetic lecture notes that are safe to
use for local smoke tests and examples. Generated outputs should stay outside
git, usually under `./out/` or `.runtime/`.

## Development

```bash
uv sync
uv run python -m pytest
```

The test suite covers local preset logic, command option handling, source
collection, artifact workflow orchestration, and launching from outside the
repository. Browser-backed NotebookLM flows are integration behavior and may
require live login.

## Safety Notes

- Do not commit `.runtime/`; it can contain browser auth state and private study
  material.
- Use public-domain or synthetic material in examples and issues.
- NotebookLM UI behavior can change, so browser-backed commands may need
  maintenance as the upstream service evolves.

## License

MIT
