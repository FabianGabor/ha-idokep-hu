---
description: "Diagnose and fix parsing after Időkép changed its API"
agent: agent
---

Időkép changed the responses of its API and parsing is broken or wrong. Location (default Budapest): ${input:location:Budapest}

1. Reproduce: fetch `https://androidapi.idokep.hu/api/current_weather/<location>/` and `/weather/<location>/` once each. Don't loop or poll.
2. Compare them with `tests/fixtures/*_budapest.json` and the parser of [aioidokep](https://github.com/FabianGabor/aioidokep). Identify the exact field that changed.
3. Write a failing test in `tests/test_parser.py` of aioidokep (inline JSON or a refreshed fixture), then fix its `parser.py` following its `AGENTS.md`.
4. If fixtures were replaced, keep the frozen time in `tests/conftest.py` consistent with their capture time and update expectations. Leave out the `license` text and the ads.
5. Compare parsed values with what idokep.hu shows (temperatures, dates, conditions) and report any mismatch.
6. Run the full check from `.github/copilot-instructions.md`. Log the change in `.github/project-memory.md`.
