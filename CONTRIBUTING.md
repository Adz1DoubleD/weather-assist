# Contributing

## Set up

```bash
python -m venv .venv
.venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/pre-commit install
```

Tests mock WindQuest and CEFAS, so they need no API keys or network.

```bash
.venv/Scripts/python -m pytest
.venv/Scripts/python -m mypy src
```

## Rules

- **No host imports.** The package works on its own: no Telegram, no website code. Anything every site shows the same way (the weather cards, the day buttons, the home-page tile) lives here as HTML or data; hosts only place it on their own pages.
- **Errors go to Sentry.** Only catch an exception where there's a real fallback.
- **No secrets in the repo.** API keys and tokens come from settings or environment variables.

## Releases

Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `feat!:` for breaking changes). Merging to `main` opens a release pull request; merging that tags `vX.Y.Z`, and the tag runs the tests, builds and waits for approval before publishing to PyPI.
