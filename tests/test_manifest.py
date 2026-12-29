"""Tests for the manifest."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_requirements_are_the_tested_ones() -> None:
    """Dependabot only raises the version in pyproject.toml."""
    manifest = json.loads(
        (ROOT / "custom_components/idokep_hu/manifest.json").read_text("utf-8")
    )
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    assert set(manifest["requirements"]) <= set(project["dependency-groups"]["dev"])
