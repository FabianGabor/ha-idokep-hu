---
applyTo: "custom_components/idokep_hu/parser.py"
---

# API parser

- Pure functions, no Home Assistant imports; called from the executor. Input is the text of a JSON response, output a `TypedDict` of `models.py`.
- Never parse HTML pages (ADR-0004 of Home Assistant).
- Numbers arrive as strings or numbers: read them with `_int_between` and a plausible range, texts with `_text_value`, Unix times with `_api_time` (always `BUDAPEST_TZ`, regardless of the HA timezone).
- Missing optional values → `None`; an item without a time is left out. Missing required data (current temperature, the city, both the hours and the days) → `IdokepParseError`. An unknown place → `IdokepLocationNotFoundError`.
- `SKY_TITLES` only holds codes that Időkép itself lists (source in the comment). An unknown code logs one warning and maps to `None`; don't derive it from similar codes.
- Unknown condition text logs one warning and maps to `None`. Add new texts to `CONDITION_MAP` lowercase and single-spaced.
- An unreadable alert level is `None`, never "none".
- Budapest districts exist only under `Budapest XI. ker`, which `canonical_location` produces from other spellings; the API names their city "Budapest" (`resolved_location`).
