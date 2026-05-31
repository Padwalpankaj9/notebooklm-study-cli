# Contributing

Thanks for helping improve NotebookLM Study CLI.

## Development setup

```bash
git clone https://github.com/Padwalpankaj9/notebooklm-study-cli.git
cd notebooklm-study-cli
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
pytest
```

For browser-backed commands, install Chromium once:

```bash
python -m playwright install chromium
```

## Pull requests

- Keep changes focused.
- Add or update tests for behavior changes.
- Do not commit `.runtime/`, browser state, auth data, generated outputs, or personal course material.
- Use synthetic or public-domain content for examples.

## Good first areas

- More tests around command parsing and artifact options.
- Documentation for common study workflows.
- Better error messages when NotebookLM UI flows change.
- Support for additional artifact download formats as the backend exposes them.
