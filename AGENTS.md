# AGENTS.md

Időkép weather integration for Home Assistant (HACS custom integration, domain `idokep_hu`). It reads the JSON API of Időkép's Android app for Hungarian locations.

- Full instructions: [.github/copilot-instructions.md](.github/copilot-instructions.md). Scoped rules: [.github/instructions/](.github/instructions/). Decisions and quirks: [.github/project-memory.md](.github/project-memory.md).
- Setup: install uv and run `uv sync --locked` (Python 3.14.2 or newer in the 3.14 series; Linux, macOS, WSL or the devcontainer).
- Check before committing:
  - `uv run --locked ruff check .` and `uv run --locked ruff format --check .`
  - `uv run --locked mypy custom_components/idokep_hu --strict --ignore-missing-imports`
  - `uv run --locked python -m pytest --cov=custom_components.idokep_hu --cov-report=term-missing` (≥ 95 % coverage)
- User-facing text (UI, translations, user docs) is Hungarian, with English fallback in `custom_components/idokep_hu/translations/en.json`. Code, comments, logs and commit messages are English; user-visible changes add a Hungarian `Changelog:` line to the commit body for the release notes.
- **Conventional Commits are mandatory** for commit subjects, PR titles and squash commit titles (`fix: ...`, `feat: ...`, `chore: ...`). Run `git config core.hooksPath .githooks` once per clone to enable the check, and read the Git section of the full instructions before committing or merging. Rebase your branch onto `dev`, then squash-merge it into `dev`.
- This is the successor of [HA-Idokep](https://github.com/FabianGabor/HA-Idokep) (domain `idokep`) and takes over its entries (`takeover.py`). The dashboard cards live in [ha-skyscape-cards](https://github.com/FabianGabor/ha-skyscape-cards) and depend on the domain, `translation_key`s, device models and attributes; update that repository when they change.
- Never change entity unique IDs, entity IDs or config entry data without a migration. Never block the event loop; parsing runs in the executor. Tests never hit the network.
- Branches: start from `dev` and open PRs into `dev`, urgent fixes too. Merging into `dev` publishes nothing. **Merging `dev` into `beta` publishes a beta of everything collected; merging `beta` into `main` publishes a stable release** (both merge commits, never squash), so do the first only when the maintainer wants a beta, and the second only with their explicit approval of that release. Never edit the manifest `version` by hand. Keep the `pyproject.toml` development version aligned with at least the latest stable release's `YYYY.M`; use `uv version --no-sync` to update it and `uv.lock` together. Tagged releases update both automatically.
