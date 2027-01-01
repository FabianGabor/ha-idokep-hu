# Copilot instructions: Időkép Home Assistant integration

HACS custom integration (`domain: idokep_hu`) that reads the weather of Hungarian settlements from the JSON API of Időkép's Android app. It doesn't parse web pages (Home Assistant refuses integrations that do, ADR-0004). No credentials. Read [project-memory.md](project-memory.md) before non-trivial changes; it holds decisions, Időkép quirks and the change log.

## Architecture (`custom_components/idokep_hu/`)

- The API client is the package [aioidokep](https://github.com/FabianGabor/aioidokep): download, parsers, links to idokep.hu, the files of the radar and the map (with browser-like headers, others are refused), sky and condition tables, location names, errors. Fix problems of the API there, release it, then raise the pinned version in `manifest.json` and `pyproject.toml` together (and `uv.lock`).
- `models.py`: `TypedDict`s of the coordinators' data; those of the API responses are in aioidokep.
- `coordinator.py`: one `DataUpdateCoordinator` per config entry. Fetches `current_weather` every 15 min (required: temperature, sky, alert levels) and `weather` every 30 min and after the turn of the hour (hourly and daily forecast, phenomena, sun times); intervals and maximum ages live in `const.py`. A failed forecast keeps the previous hours for at most 1 h and the days for 26 h. Raises translated `UpdateFailed`; creates a Repairs issue when Időkép does not know the location.
- `client.py`: the one `IdokepClient` that everything shares; pass it to coordinators.
- `forecast.py`: `ForecastCache` holds the last forecast of a location, applies the maximum ages and keeps what Időkép drops during the day; `coordinator.py` only downloads and handles errors.
- `errors.py`: turns the errors of aioidokep into translated `UpdateFailed`s for every coordinator.
- `retry.py`: the delay after HTTP 429 (`Retry-After` between 5 minutes and a day), used by every periodic or on-demand download after the setup.
- `weather.py`, `sensor.py`, `binary_sensor.py`: subclasses of the bases in `entity.py`, `EntityDescription` + `value_fn`, `has_entity_name`, `translation_key`, `PARALLEL_UPDATES = 0`.
- `camera.py`, `radar.py`: nationwide radar image and video, downloaded on demand (at most every 5 min) and shared by all entries; the video is decoded with the `ffmpeg` integration's binary.
- `observations.py`, `geo_location.py`: observations of the Időkép map, polled every 5 min by one coordinator shared by all entries; each entry shows those in its own area (options flow, default 80 km around the home).
- `stations.py`: private weather stations, each a config subentry (`{"user": ...}` and an optional `priority`, unique ID = station ID) with its own coordinator, polled every 10 min. Entity unique IDs are `{subentry_id}_{description.key}`. The `measured_*` sensors of the location use the first station with a fresh value.
- `config_flow.py`: `user` (a menu if there is something to take over), `location`, `takeover`, `import` (its further locations) and `reconfigure` steps, and the subentry flow for stations; validates by fetching and parsing the forecast. Schemas use `probatio`, not `voluptuous`.
- `data.py`: `type IdokepConfigEntry = ConfigEntry[IdokepData]`; use `entry.runtime_data`, never `hass.data[DOMAIN]`.
- `takeover.py`: moves the entries of the earlier version (domain `idokep`, [HA-Idokep](https://github.com/FabianGabor/HA-Idokep)) with their devices and entities. Offered by the `user` step of the config flow, done at the start of `async_setup_entry`.
- `diagnostics.py`: explicit allowlist. Never add the location, URLs or raw responses.
- `quality_scale.yaml`: local HACS self-assessment only; do not claim an official Quality Scale tier.

## Commands

Python 3.14.2 or newer in the 3.14 series (CI). Install uv, then run `uv sync --locked` (`make install`). Run what CI runs before committing:

```sh
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy custom_components/idokep_hu --strict --ignore-missing-imports
uv run --locked python -m pytest --cov=custom_components.idokep_hu --cov-report=term-missing
```

`make all` runs the same (lint, typecheck, coverage; fails below 95 %). The lock targets Linux and macOS; on Windows use WSL or the devcontainer. `make` and `scripts/{setup,lint,develop}` are bash; `scripts/develop` starts a local HA with `config/configuration.yaml`. After changing dependencies, run `uv lock` and commit `uv.lock`.

CI: `ci.yml` (lint, mypy and pytest on every PR), `validate.yml` (Hassfest + HACS on PRs to `dev`, `beta` and `main`, nightly). Releases: `release.yml` („Kiadás”), called by `ci.yml` after a push to `beta` or `main`, or started by hand.

## Language rule

- **User-facing text is Hungarian**: UI and config-flow strings, entity/state/attribute names, Repairs, exception messages, user docs (`README.md`, `WEATHER_ALERTS.md`), issue templates, GitHub workflow step names. `custom_components/idokep_hu/translations/hu.json` is primary; `custom_components/idokep_hu/translations/en.json` is the fallback and must have the same keys.
- **Developer-facing text is English**: code, identifiers, comments, docstrings, log messages, commit messages, and these Copilot files.
- Repo deviation (maintainer decision): `CONTRIBUTING.md` is in Hungarian.
- Write natural Hungarian with correct accents (ő, ű) and standard meteorological terms (e.g. *zivatar*, *ónos eső*, *csapadék*, *figyelmeztetés*); no literal machine translation.

## Hard rules

- Never change entity `unique_id` formats (`{entry_id}_{description.key}`, weather `weather_unique_id()`), default entity IDs, config entry data (`{"location": ...}`, and `takeover_from` during a takeover), station subentry data or `VERSION = 1` without an `async_migrate_entry` plan.
- No blocking I/O or parsing in the event loop. No new `aiohttp.ClientSession`; use `async_get_clientsession(hass)`.
- No downloads or parsers in the integration; they belong to aioidokep.
- Do not poll more often than the intervals above; the API is unofficial and belongs to an app with ads.
- Parser failures must raise `IdokepParseError` or degrade to `None`, never publish wrong data (wrong day, wrong location).
- Never parse HTML, and never guess what the API lacks: leave it out.
- Minimum HA is `hacs.json` `homeassistant` (2026.10.0). Code must run there and on current stable; guard newer APIs (see `UpdateFailedUnreachable` fallback in `errors.py`).
- Logs: lazy `%s` formatting, warn once on failure, info once on recovery; no per-cycle INFO.
- Python 3.14 syntax such as `except TypeError, ValueError:` (PEP 758) is intentional and produced by Ruff; do not "fix" it.

## Git

- `dev` collects the work, `beta` holds the betas, `main` only stable releases. Start short-lived branches from `dev` and open every PR into `dev`, urgent fixes too. `beta` takes PRs only from `dev` and `main` only from `beta`; the „Conventional Commits” check refuses others. Retarget a Dependabot security PR to `dev`, because GitHub always opens those against the default branch, `main`.
- Merging into `dev` publishes nothing. **Merging `dev` into `beta` publishes a beta of everything collected: do it only when the maintainer wants a beta. Merging `beta` into `main` publishes a stable release: do it only with the maintainer's explicit approval of that release.**
- Releases are automatic after CI passes: a push to `beta` becomes a beta (GitHub pre-release), a push to `main` a stable release. Start the „Kiadás” workflow by hand only for a `beta` of another branch or to repeat a failed release; `stable` works only from `main`. `scripts/next_version.py` derives `YYYY.M.N` (month unpadded, Budapest time, `N` restarts monthly) or `YYYY.M.N-beta.K` from existing tags. The workflow updates `manifest.json`, `pyproject.toml`, and `uv.lock` in a release commit reachable only through the tag. Python normalizes beta versions to `YYYY.M.NbK`. Never edit the manifest version by hand; on `main` it is not authoritative. When maintaining release metadata, check the latest stable GitHub release and keep the development branch's `pyproject.toml` version aligned with at least its `YYYY.M`, using `uv version --no-sync` to update the lockfile too.
- **Conventional Commits are mandatory** for every commit subject, PR title and squash commit title: `type(optional-scope): description`, with type `build`, `chore`, `ci`, `docs`, `feat`, `fix`, `perf`, `refactor`, `revert`, `style` or `test`; `!` marks a breaking change. `scripts/check_commit_message.py` checks this in the `commit-msg` hook (enable it with `git config core.hooksPath .githooks`) and in the „Conventional Commits” workflow.
- Before merging, check that the title is valid and the „Conventional Commits” check is green. Into `dev`: bring the branch up to date with `dev` (rebase your own branch), then squash-merge, so each PR is one commit. `dev` into `beta` and `beta` into `main`: always a merge commit, never squash, otherwise the histories diverge and the next PR lists the old commits again. Both commit titles must be the PR title plus ` (#<number>)`; never pass a different one. Title these release PRs for example `chore(release): <Hungarian summary>`. Never bypass the hook with `--no-verify`.
- Commit messages: English, imperative, one logical change per commit. For a change users notice, add one line `Changelog: <Hungarian sentence for users>` to the body (several lines are allowed). `scripts/release_notes.py` lists only these lines in the Hungarian release notes. Leave it out for CI, tooling, tests and developer docs. A `Release-Intro: <Hungarian sentence>` line in the body of a release merge commit goes above that list, e.g. a greeting; it only counts in that commit.
