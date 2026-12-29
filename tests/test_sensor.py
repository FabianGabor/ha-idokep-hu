"""Tests for the sensor platform."""

from __future__ import annotations

import datetime as dt
import json
import logging
from collections.abc import Callable

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.idokep_hu.api import IdokepApiClientCommunicationError, Page

from .conftest import change
from .helpers import entity_id


async def test_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    setup_integration: Callable,
) -> None:
    """Sensors expose the parsed values with proper device classes."""
    await setup_integration()

    temperature = hass.states.get(entity_id(hass, "sensor", "temperature"))
    assert temperature.state == "7"
    assert temperature.attributes["unit_of_measurement"] == "°C"
    assert temperature.attributes["device_class"] == "temperature"
    assert temperature.attributes["state_class"] == "measurement"

    condition = hass.states.get(entity_id(hass, "sensor", "condition"))
    assert condition.state == "cloudy"
    assert "sunny" in condition.attributes["options"]

    sunrise = hass.states.get(entity_id(hass, "sensor", "sunrise"))
    assert sunrise.state == "2026-12-18T06:27:00+00:00"
    assert hass.states.get(entity_id(hass, "sensor", "sunset")).state == (
        "2026-12-18T14:53:00+00:00"
    )
    assert hass.states.get(entity_id(hass, "sensor", "short_forecast")).state == (
        "Melegfronti tünetek jelentkezhetnek"
    )

    condition_hu = entity_id(hass, "sensor", "condition_hu")
    assert entity_registry.async_get(condition_hu).disabled_by is not None
    assert hass.states.get(condition_hu) is None


async def test_sensors_unavailable_when_update_fails(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
) -> None:
    """Entities become unavailable when the site cannot be reached."""
    entry = await setup_integration()
    pages[Page.CURRENT] = IdokepApiClientCommunicationError("down")
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(entity_id(hass, "sensor", "temperature"))
    assert state.state == STATE_UNAVAILABLE


async def test_phenomena(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Daily phenomena follow the calendar day and the current page."""
    entry = await setup_integration()
    today = entity_id(hass, "sensor", "phenomenon_today")
    tomorrow = entity_id(hass, "sensor", "phenomenon_tomorrow")
    upcoming = entity_id(hass, "sensor", "next_phenomenon")

    assert hass.states.get(today).state == "Köd"
    assert hass.states.get(today).attributes["phenomena"] == [
        {"date": "2026-12-18", "type": "fog", "description": "Köd"}
    ]
    assert hass.states.get(tomorrow).attributes["phenomena"][0]["type"] == "wind"
    assert hass.states.get(upcoming).state == "Köd"
    assert hass.states.get(upcoming).attributes["date"] == "2026-12-18"
    assert len(hass.states.get(upcoming).attributes["phenomena"]) == 5

    # 23:30 UTC on the 22nd is already the 23rd in Hungary.
    freezer.move_to("2026-12-22T23:30:00+00:00")
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(today).state == "none"
    assert hass.states.get(upcoming).state == "none"
    assert hass.states.get(upcoming).attributes["date"] is None

    pages[Page.FORECAST] = IdokepApiClientCommunicationError("down")
    freezer.tick(dt.timedelta(hours=27))
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(today).state == STATE_UNAVAILABLE
    assert hass.states.get(upcoming).state == STATE_UNAVAILABLE


def _without_first_day(content: str) -> str:
    """Return the forecast as Időkép may serve it in the evening."""
    return change(content, next_days=json.loads(content)["next_days"][1:])


async def test_phenomena_without_todays_column(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Today's phenomena and sun times survive the evening."""
    entry = await setup_integration()
    pages[Page.FORECAST] = _without_first_day(pages[Page.FORECAST])
    for _ in range(2):
        freezer.tick(dt.timedelta(minutes=30))
        await entry.runtime_data.coordinator.async_refresh()
        await hass.async_block_till_done()
        today = hass.states.get(entity_id(hass, "sensor", "phenomenon_today"))
        assert today.state == "Köd"
        assert today.attributes["phenomena"][0]["type"] == "fog"
        upcoming = hass.states.get(entity_id(hass, "sensor", "next_phenomenon"))
        assert upcoming.attributes["date"] == "2026-12-18"
        sunset = hass.states.get(entity_id(hass, "sensor", "sunset"))
        assert sunset.state == "2026-12-18T14:53:00+00:00"


async def test_phenomena_unknown_after_evening_start(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """Without an earlier page today is unknown, not free of phenomena."""
    pages[Page.FORECAST] = _without_first_day(pages[Page.FORECAST])
    await setup_integration()
    today = hass.states.get(entity_id(hass, "sensor", "phenomenon_today"))
    tomorrow = entity_id(hass, "sensor", "phenomenon_tomorrow")
    assert today.state == STATE_UNKNOWN
    assert hass.states.get(tomorrow).state == "Szeles nap"
    assert hass.states.get(entity_id(hass, "sensor", "sunset")).state == STATE_UNKNOWN


async def test_several_phenomena_on_one_day(
    hass: HomeAssistant, setup_integration: Callable
) -> None:
    """The state lists every phenomenon of the day once."""
    entry = await setup_integration()
    coordinator = entry.runtime_data.coordinator
    coordinator.async_set_updated_data(
        {
            **coordinator.data,
            "daily_warnings": [
                {"date": day, "type": "general", "description": description}
                for day, description in (
                    ("2026-12-19", "Hidegfront"),
                    ("2026-12-19", "Szeles nap"),
                    ("2026-12-19", "Szeles nap"),
                    ("2026-12-20", "Köd"),
                )
            ],
        }
    )
    await hass.async_block_till_done()
    for key, expected in (
        ("phenomenon_today", "none"),
        ("phenomenon_tomorrow", "Hidegfront, Szeles nap"),
        ("next_phenomenon", "Hidegfront, Szeles nap"),
    ):
        assert hass.states.get(entity_id(hass, "sensor", key)).state == expected


async def test_alert_levels(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Every alert type has a sensor with its level."""
    entry = await setup_integration()
    fog = hass.states.get(entity_id(hass, "sensor", "alert_fog"))
    assert fog.state == "yellow"
    assert fog.attributes["now"] is None
    assert fog.attributes["today"] == "yellow"
    assert fog.attributes["options"] == ["none", "yellow", "orange", "red"]
    wind = entity_id(hass, "sensor", "alert_wind")
    assert hass.states.get(wind).state == "none"

    payload = json.loads(pages[Page.CURRENT])
    payload["alert"]["now"][1]["level"] = 3
    del payload["alert"]["today"][6]
    pages[Page.CURRENT] = json.dumps(payload)
    freezer.tick(dt.timedelta(minutes=15))
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(wind).state == "red"
    assert hass.states.get(fog.entity_id).state == STATE_UNKNOWN


async def test_missing_alerts_are_unavailable(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without alerts in the response the weather is still shown."""
    content = pages[Page.CURRENT]
    pages[Page.CURRENT] = change(content, alert=None)
    entry = await setup_integration()
    fog = entity_id(hass, "sensor", "alert_fog")
    await entry.runtime_data.coordinator.async_refresh()
    assert hass.states.get(fog).state == STATE_UNAVAILABLE
    assert hass.states.get(entity_id(hass, "sensor", "temperature")).state == "7"
    assert caplog.text.count("alerts of Időkép for Budapest are missing") == 1

    pages[Page.CURRENT] = content
    with caplog.at_level(logging.INFO):
        await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(fog).state == "yellow"
    assert "alerts of Időkép for Budapest are back" in caplog.text
