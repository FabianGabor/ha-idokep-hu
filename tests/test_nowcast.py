"""Tests for the rain of the next hour and the forecast of the day."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from aioidokep import IdokepConnectionError, IdokepRateLimitError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.idokep_hu.binary_sensor import upcoming_rain
from custom_components.idokep_hu.const import DOMAIN

from .conftest import ENTRY_ID, Page, change, load_fixture
from .helpers import entity_id

NOW = dt.datetime(2026, 12, 18, 16, 30, tzinfo=dt.UTC)
START = int(NOW.timestamp())


def _rain(hass: HomeAssistant) -> State:
    return hass.states.get(entity_id(hass, "binary_sensor", "rain_within_hour"))


def _minutes(*intensities: int, first: int = 0) -> str:
    return json.dumps(
        {str(START + 60 * (first + i)): v for i, v in enumerate(intensities)}
    )


def _with_hole(start: int, end: int) -> str:
    """Return a dry hour without the minutes from start up to end."""
    return json.dumps(
        {str(START + 60 * i): 0 for i in range(61) if not start <= i < end}
    )


def test_upcoming_rain() -> None:
    """The running minute counts, the earlier ones don't."""
    minutes = [
        {"datetime": NOW + dt.timedelta(minutes=m), "intensity": 1}
        for m in (-2, -1, 0, 1, 61)
    ]
    assert upcoming_rain(minutes, NOW + dt.timedelta(seconds=30)) == minutes[2:4]


async def test_rain_coming(hass: HomeAssistant, setup_integration: Callable) -> None:
    """The start of the rain and every minute are attributes."""
    await setup_integration()
    state = _rain(hass)
    assert state.state == STATE_ON
    assert state.attributes["starts_at"] == "2026-12-18T16:40:00+00:00"
    assert len(state.attributes["forecast"]) == 61
    assert state.attributes["forecast"][10] == {
        "datetime": "2026-12-18T16:40:00+00:00",
        "intensity": 5,
    }


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (_minutes(*[0] * 61), STATE_OFF),
        # A few dry minutes say nothing about the rest of the hour.
        (_minutes(0, 0, 0), STATE_UNKNOWN),
        (_minutes(*[0] * 49), STATE_UNKNOWN),
        # A hole in the hour, and a forecast that only begins later.
        (_with_hole(20, 30), STATE_UNKNOWN),
        (_minutes(*[0] * 50, first=11), STATE_UNKNOWN),
        # Rain after the hour is not rain within it.
        (_minutes(*[0] * 61, 5), STATE_OFF),
        # Only past minutes say nothing about the coming hour.
        (_minutes(5, 5, first=-10), STATE_UNKNOWN),
        # Rain that is over does not count.
        (_minutes(5, *[0] * 60, first=-1), STATE_OFF),
    ],
)
async def test_without_rain(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    content: str,
    expected: str,
) -> None:
    """Dry minutes are off, no minutes are unknown."""
    pages[Page.NOWCAST] = content
    await setup_integration()
    assert _rain(hass).state == expected


@pytest.mark.parametrize(
    "error", [IdokepConnectionError("down"), IdokepRateLimitError(600)]
)
async def test_nowcast_failure(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    error: Exception,
) -> None:
    """A failure makes only the rain sensor unavailable, then it comes back."""
    pages[Page.NOWCAST] = error
    entry = await setup_integration()
    assert _rain(hass).state == STATE_UNAVAILABLE
    assert hass.states.get(entity_id(hass, "sensor", "temperature")).state != (
        STATE_UNAVAILABLE
    )
    pages[Page.NOWCAST] = _minutes(*[0] * 61)
    await entry.runtime_data.nowcast.async_refresh()
    await hass.async_block_till_done()
    assert _rain(hass).state == STATE_OFF


@pytest.mark.parametrize("latitude", [None, "x"])
async def test_without_coordinates(
    hass: HomeAssistant,
    setup_integration: Callable,
    mock_get_page: AsyncMock,
    pages: dict,
    latitude: object,
) -> None:
    """Nothing is requested for an unknown place on the map."""
    pages[Page.FORECAST] = change(pages[Page.FORECAST], latitude=latitude)
    await setup_integration()
    assert _rain(hass).state == STATE_UNAVAILABLE
    assert (Page.NOWCAST,) not in [call.args for call in mock_get_page.await_args_list]


@pytest.mark.parametrize(
    ("latitude", "longitude"), [(51.5, -0.1), (52.5, 13.4), (47.5, 25.0)]
)
async def test_outside_coverage(
    hass: HomeAssistant,
    setup_integration: Callable,
    mock_get_page: AsyncMock,
    pages: dict,
    latitude: float,
    longitude: float,
) -> None:
    """Zeros from abroad must not read as a dry hour."""
    pages[Page.FORECAST] = change(
        pages[Page.FORECAST], latitude=latitude, longitude=longitude
    )
    await setup_integration()
    assert _rain(hass).state == STATE_UNAVAILABLE
    assert (Page.NOWCAST,) not in [call.args for call in mock_get_page.await_args_list]


async def test_disabled_sensor_asks_nothing(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    setup_integration: Callable,
    mock_get_page: AsyncMock,
) -> None:
    """The rain is only downloaded for an enabled sensor."""
    er.async_get(hass).async_get_or_create(
        "binary_sensor",
        DOMAIN,
        f"{ENTRY_ID}_rain_within_hour",
        config_entry=config_entry,
        disabled_by=er.RegistryEntryDisabler.USER,
    )
    await setup_integration()
    assert (Page.NOWCAST,) not in [call.args for call in mock_get_page.await_args_list]


def _forecast_with(title: str) -> str:
    return change(
        load_fixture("forecast_budapest.json"),
        today={
            "city": "Budapest",
            "title": title,
            "text": "Eső várható. " * 30,
            "author": "Valaki",
            "updated": "ma 08:20",
            "dress_title": "Esernyő",
            "dress_image": "https://androidapi.idokep.hu/a.png",
        },
    )


async def test_day_forecast(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """The title is the state, the long text an attribute."""
    pages[Page.FORECAST] = _forecast_with("Esős nap")
    await setup_integration()
    state = hass.states.get(entity_id(hass, "sensor", "day_forecast"))
    assert state.state == "Esős nap"
    assert len(state.attributes["text"]) > 255
    assert state.attributes["dress_title"] == "Esernyő"


async def test_day_forecast_with_overlong_title(
    hass: HomeAssistant, setup_integration: Callable, pages: dict
) -> None:
    """A title that can't be a state is not shortened, only kept as attribute."""
    pages[Page.FORECAST] = _forecast_with("a" * 256)
    await setup_integration()
    state = hass.states.get(entity_id(hass, "sensor", "day_forecast"))
    assert state.state == STATE_UNKNOWN
    assert state.attributes["title"] == "a" * 256


async def test_day_forecast_missing_and_stale(
    hass: HomeAssistant,
    setup_integration: Callable,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without a text it is unknown, with an old one unavailable."""
    entry = await setup_integration()
    day = entity_id(hass, "sensor", "day_forecast")
    assert hass.states.get(day).state == STATE_UNKNOWN
    pages[Page.FORECAST] = IdokepConnectionError("down")
    freezer.tick(dt.timedelta(hours=2))
    await entry.runtime_data.coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(day).state == STATE_UNAVAILABLE
