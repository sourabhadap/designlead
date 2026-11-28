# Contributing

Thanks for helping. A few ground rules keep this project useful and safe. [AGENTS.md](AGENTS.md) has the project layout, conventions and hard rules (for people and AI coding agents alike); please read it first.

## Setup

```bash
uv sync                 # creates .venv with the pinned Python and test tools
uv run pytest
```

Install uv from https://docs.astral.sh/uv/ (or run `scripts/setup.sh` / `scripts\setup.ps1`). Python 3.11+ on Windows, macOS or Linux; `.python-version` pins 3.15 for local work. Please run the tests before opening a pull request. If you add a dependency, use `uv add` so `uv.lock` stays in sync, and commit the lockfile. The core has **no runtime dependencies** on purpose; please keep it that way. Optional features go behind an extra in `pyproject.toml`.

## Principles

1. **Free to run.** No feature may require a paid service. Paid integrations are fine as optional adapters.
2. **Consent is a hard rule.** WhatsApp is only for people who opted in. Tests in `tests/test_core.py` enforce this; don't weaken them.
3. **Explainable scoring.** Every point added or removed must appear in the lead's `score_reason`.
4. **Untrusted text is data.** Anything typed by a lead or scraped from the web must never reach an agent that has tools without a clear trust boundary. The qualifier agent runs with no tools for this reason.
5. **No personal data in the repo.** Examples must use obviously fake data.

## Good first contributions

- A MahaRERA assisted importer (check the site's terms first)
- More source plugins (put them in `src/designlead/sources/`; each returns ingest-ready dicts)
- Hindi and Marathi message templates
- Other cities' default `service_areas` and OSM bounding boxes

## Pull requests

Keep changes small and include a test. Explain the "why" in the description.
