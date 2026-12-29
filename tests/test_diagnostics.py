"""Tests for diagnostics."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.idokep_hu.api import (
    IdokepApiClientCommunicationError,
    IdokepApiClientRateLimitError,
    Page,
)


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    setup_integration: Callable,
    pages: dict,
) -> None:
    """Diagnostics keep useful weather data without raw text or location clues."""
    pages[Page.CURRENT] = pages[Page.CURRENT].replace("sűrű ködre", "Budapest")
    entry = await setup_integration()

    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)

    assert result["entry"] == {"entry_id": entry.entry_id}
    assert "location_name" not in result["data"]
    assert result["coordinator"]["last_update_success"] is True
    assert result["coordinator"]["last_exception"] is None
    assert result["coordinator"]["forecast_failed"] is False
    assert result["coordinator"]["forecast_retry_after"] is None
    assert result["coordinator"]["forecast_fetched_at"] == "2026-12-18T16:30:00+00:00"
    assert result["data"]["temperature"] == 7
    assert result["data"]["hourly_forecast"]["count"] == 37
    assert len(result["data"]["daily_forecast"]["first"]) == 3
    assert result["data"]["alert_counts_by_level"] == {
        "yellow": 1,
        "orange": 0,
        "red": 0,
    }
    assert result["data"]["alert_levels"]["fog"]["today"] == "yellow"
    assert result["data"]["alerts_complete"] is True
    assert "sunrise" not in result["data"]

    pages[Page.CURRENT] = IdokepApiClientCommunicationError("private detail")
    await entry.runtime_data.coordinator.async_refresh()
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert "private detail" not in repr(result)
    assert "Budapest" not in repr(result)


async def test_diagnostics_without_optional_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    setup_integration: Callable,
    pages: dict,
) -> None:
    """Missing parts are left out."""
    pages[Page.CURRENT] = '{"temp": 7}'
    pages[Page.FORECAST] = IdokepApiClientRateLimitError(60)
    entry = await setup_integration()
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert result["data"] == {"temperature": 7, "condition": None}
    assert result["coordinator"]["forecast_fetched_at"] is None
    assert result["coordinator"]["forecast_retry_after"] == "2026-12-18T16:31:00+00:00"
