"""Tests for the binary sensor platform."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.idokep_hu.api import IdokepApiClientCommunicationError, Page
from custom_components.idokep_hu.binary_sensor import storm_expected

from .conftest import change, load_fixture
from .helpers import entity_id

NOW = dt.datetime(2026, 12, 18, 16, 30, tzinfo=dt.UTC)


@pytest.mark.parametrize(
    ("offset", "condition", "expected"),
    [
        (dt.timedelta(minutes=30), "lightning-rainy", True),
        (dt.timedelta(minutes=-30), "lightning", True),
        (dt.timedelta(hours=1), "lightning", True),
        (dt.timedelta(hours=2), "lightning", None),
        (dt.timedelta(hours=-1), "lightning", None),
        (dt.timedelta(minutes=30), "rainy", False),
        # Unknown weather is not a quiet hour.
        (dt.timedelta(minutes=30), None, None),
    ],
)
def test_storm_expected(
    offset: dt.timedelta, condition: str | None, *, expected: bool | None
) -> None:
    """Only thunderstorms within the next hour turn the sensor on."""
    data = {
        "hourly_forecast": [
            {"datetime": (NOW + offset).isoformat(), "condition": condition}
        ]
    }
    assert storm_expected(data, NOW) is expected


def _states(hass: HomeAssistant) -> list[str]:
    return [
        hass.states.get(entity_id(hass, "binary_sensor", key)).state
        for key in ("weather_alert", "alert_yellow", "alert_orange", "alert_red")
    ]


async def _with_levels(
    entry: MockConfigEntry, pages: dict, levels: dict[str, object]
) -> None:
    payload = json.loads(load_fixture("current_budapest.json"))
    for item in payload["alert"]["today"]:
        item["level"] = levels.get(item["type"], 0)
    pages[Page.CURRENT] = json.dumps(payload)
    await entry.runtime_data.coordinator.async_refresh()
    await entry.runtime_data.coordinator.hass.async_block_till_done()


async def test_alert_sensors(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """The sensors follow the levels of the API."""
    entry = await setup_integration()
    assert _states(hass) == [STATE_ON, STATE_ON, STATE_OFF, STATE_OFF]
    alert = hass.states.get(entity_id(hass, "binary_sensor", "weather_alert"))
    assert alert.attributes["alerts"] == [
        {
            "level": "yellow",
            "type": "fog",
            "description": "Sárga figyelmezetés sűrű ködre",
            "icon_url": None,
        }
    ]

    await _with_levels(entry, pages, {"szel": 1, "meleg": 3})
    assert _states(hass) == [STATE_ON, STATE_ON, STATE_OFF, STATE_ON]
    alert = hass.states.get(alert.entity_id)
    assert alert.attributes["alert_count"] == 2
    assert alert.attributes["yellow_alerts"] == 1
    assert alert.attributes["orange_alerts"] == 0
    assert alert.attributes["red_alerts"] == 1
    assert alert.attributes["alert_text"] == "Sárga figyelmezetés sűrű ködre"
    red = hass.states.get(entity_id(hass, "binary_sensor", "alert_red"))
    assert red.attributes["alert_count"] == 1
    assert red.attributes["alerts"] == [
        {"type": "heat", "description": "Piros figyelmeztetés: hőség", "icon_url": None}
    ]

    await _with_levels(entry, pages, {})
    assert _states(hass) == [STATE_OFF] * 4


async def test_unreadable_level_is_not_no_alert(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """A known alert counts, but its absence is unknown."""
    entry = await setup_integration()
    await _with_levels(entry, pages, {"kod": "?"})
    assert _states(hass) == [STATE_UNKNOWN] * 4
    await _with_levels(entry, pages, {"kod": "?", "szel": 2})
    assert _states(hass) == [STATE_ON, STATE_UNKNOWN, STATE_ON, STATE_UNKNOWN]
    alert = hass.states.get(entity_id(hass, "binary_sensor", "weather_alert"))
    assert alert.attributes["alert_count"] == 1
    assert alert.attributes["red_alerts"] is None


async def test_connectivity_sensor(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """The connectivity sensor stays available and reports outages."""
    entry = await setup_integration()
    connectivity = entity_id(hass, "binary_sensor", "idokep_connectivity")
    assert hass.states.get(connectivity).state == STATE_ON

    pages[Page.CURRENT] = IdokepApiClientCommunicationError("down")
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(connectivity)
    assert state.state == STATE_OFF
    assert "alert_count" not in state.attributes


async def test_availability_follows_the_source(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The storm sensor needs a fresh forecast, the alerts don't."""
    pages[Page.FORECAST] = IdokepApiClientCommunicationError("down")
    entry = await setup_integration()
    storm = entity_id(hass, "binary_sensor", "storm_expected_1h")
    assert hass.states.get(storm).state == STATE_UNAVAILABLE
    assert _states(hass)[0] == STATE_ON

    pages[Page.FORECAST] = load_fixture("forecast_budapest.json")
    await entry.runtime_data.coordinator.async_refresh()
    assert hass.states.get(storm).state == STATE_OFF

    pages[Page.FORECAST] = IdokepApiClientCommunicationError("down")
    freezer.tick(dt.timedelta(hours=1, minutes=1))
    await entry.runtime_data.coordinator.async_refresh()
    assert hass.states.get(storm).state == STATE_UNAVAILABLE

    pages[Page.CURRENT] = change(pages[Page.CURRENT], alert={})
    await entry.runtime_data.coordinator.async_refresh()
    assert _states(hass) == [STATE_UNAVAILABLE] * 4
