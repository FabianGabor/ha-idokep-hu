---
applyTo: "custom_components/idokep_hu/translations/*.json"
---

# Translation files

- There is no `strings.json`; edit `hu.json` and `en.json` directly. Every change lands in both files with identical keys.
- Write Hungarian (`hu.json`) first and natively; English is the fallback.
- Hassfest rejects URLs in translation strings. Use plain names like "idokep.hu"; put links in `README.md`.
- Keep placeholders (`{location}`, `{error}`, `{station_id}`, `{locations}`, `{skipped}`) identical in both languages and in sync with the placeholders in `errors.py`, `coordinator.py`, `stations.py`, `config_flow.py` and `takeover.py`.
- `entity.sensor.condition.state` must cover every value of `aioidokep.CONDITIONS`.
- New `translation_key`s in code need entries under `entity`, `exceptions` or `issues`; new entities also need an icon in `icons.json`.
- Match the existing style: informal address (tegezés) and `a(z) {placeholder}` before placeholders.
