---
description: "Update the test dependencies safely"
agent: agent
---

Update `${input:package:pytest-cov}` to `${input:version}`.

1. Check the PyPI release: public source tag, build provenance/attestations, wheels for Python 3.14 on Linux x86-64 and ARM64 (glibc and musl), license.
2. Update the pin in `pyproject.toml`. The integration has no runtime requirements; don't add one without the maintainer. Run `uv lock` and commit the updated `uv.lock`.
3. Don't add or pin packages that Home Assistant itself pins (e.g. `beautifulsoup4` via the Scrape integration); that causes install conflicts.
4. Run the full check from `.github/copilot-instructions.md`.
5. List what you could not verify.
