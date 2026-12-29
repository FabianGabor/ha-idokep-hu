"""Test helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.idokep_hu.const import DOMAIN

from .conftest import ENTRY_ID

TRANSLATIONS = Path("custom_components/idokep_hu/translations")


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    """Return the entity_id registered for an entity description key."""
    result = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{ENTRY_ID}_{key}"
    )
    assert result is not None, key
    return result


def assert_text(failed: UpdateFailed, language: str) -> None:
    """Check that the text exists and uses exactly the given placeholders."""
    texts = json.loads((TRANSLATIONS / f"{language}.json").read_text())["exceptions"]
    message = texts[failed.translation_key]["message"]
    assert set(re.findall(r"{(\w+)}", message)) == set(failed.translation_placeholders)
