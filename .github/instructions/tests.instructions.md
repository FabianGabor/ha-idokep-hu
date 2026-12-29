---
applyTo: "tests/**/*.py"
---

# Tests

- Framework: `pytest-homeassistant-custom-component` (pinned in `pyproject.toml`; it pins the HA version), `asyncio_mode = "auto"`.
- Every test runs at frozen time `2026-12-18T16:30:00+00:00` (`conftest.FROZEN_TIME`), the time of `tests/fixtures/*_budapest.json` (values Időkép showed then, in the form of the API). Date expectations depend on it.
- Never hit idokep.hu. Use `mock_get_page` and mutate the `pages` fixture per test (a `str` is served, an `Exception` is raised).
- Use `config_entry` / `setup_integration` from `conftest.py` and `tests.helpers.entity_id()` to find entities by description key.
- For parser edge cases (rollover, missing nodes) prefer small inline JSON in `test_parser.py`. Replace saved fixtures only when Időkép's API really changed, and update all expectations.
- Coverage must stay ≥ 95 % (`pyproject.toml`); keep `config_flow.py` at 100 %.
- `test_takeover.py` installs a stand-in for the earlier version (domain `idokep`). Try changes of the takeover in a real Home Assistant too, with a release of HA-Idokep next to this integration.
- Test only behaviour you change or fix; don't test constants or HA itself.
