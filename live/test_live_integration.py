"""Set up the integration with the live services, as a user's Home Assistant would."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Generator
from unittest.mock import patch

import aiohttp
import pytest
import pytest_socket
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component import plugins
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.idokep_hu.const import CONF_LOCATION, DOMAIN

PLACES = ("Budapest", "Győr", "Nyíregyháza", "Budapest XII. ker")
MIN_HOURS = 24
MIN_DAYS = 10


@pytest.fixture(autouse=True)
async def live_network(socket_enabled: None) -> AsyncGenerator[None]:
    """Let the integration reach the internet, which the test plugin forbids."""
    pytest_socket._remove_restrictions()
    # Home Assistant's own session resolves names with a mock in tests.
    connector = aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver())
    async with aiohttp.ClientSession(connector=connector) as session:
        with (
            patch("socket.getaddrinfo", plugins._real_getaddrinfo),
            patch(
                "custom_components.idokep_hu.client.async_get_clientsession",
                return_value=session,
            ),
        ):
            yield


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading the custom integration."""


@pytest.fixture(autouse=True)
def mock_ffmpeg_version() -> Generator[None]:
    """Set up the ffmpeg integration without the ffmpeg binary."""
    with patch(
        "homeassistant.components.ffmpeg.FFVersion.get_version", return_value="7.1"
    ):
        yield


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Home Assistant debounces refreshes with timers that outlive the test."""
    return True


@pytest.mark.parametrize("place", PLACES)
async def test_place(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, place: str
) -> None:
    """The entry loads, the weather has a forecast and the integration logs no error."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_LOCATION: place}, title=place)
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    # The written forecast of the day and the rain of the next hour.
    assert entry.runtime_data.coordinator.data["day_forecast"] is not None
    nowcast = entry.runtime_data.nowcast
    await nowcast.async_refresh()
    assert nowcast.last_update_success
    assert nowcast.data
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    weather = next(item.entity_id for item in entities if item.domain == "weather")
    state = hass.states.get(weather)
    assert state.state not in ("unknown", "unavailable")
    assert state.attributes["temperature"] is not None
    for forecast_type, minimum in (("hourly", MIN_HOURS), ("daily", MIN_DAYS)):
        response = await hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": weather, "type": forecast_type},
            blocking=True,
            return_response=True,
        )
        assert len(response[weather]["forecast"]) >= minimum, forecast_type

    errors = [
        record.getMessage()
        for record in caplog.records
        if record.levelno >= logging.ERROR
        and record.name.startswith(("custom_components.idokep_hu", "aioidokep"))
    ]
    assert not errors
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
