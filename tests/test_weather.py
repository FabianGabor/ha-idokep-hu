"""Tests for the weather platform."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable

import pytest
from aioidokep import CONDITIONS
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components import weather
from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
)
from homeassistant.components.weather import (
    SERVICE_GET_FORECASTS,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.idokep_hu.const import DOMAIN
from custom_components.idokep_hu.weather import to_forecast

from .conftest import ENTRY_ID

UNIQUE_ID = f"{ENTRY_ID}_weather_budapest"


def _weather_entity_id(hass: HomeAssistant) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("weather", DOMAIN, UNIQUE_ID)
    assert entity_id is not None
    return entity_id


async def test_weather_state(hass: HomeAssistant, setup_integration: Callable) -> None:
    """The weather entity exposes current conditions and extra attributes."""
    await setup_integration()
    state = hass.states.get(_weather_entity_id(hass))

    assert state.state == "cloudy"
    assert state.attributes["temperature"] == 7
    assert state.attributes["temperature_unit"] == "°C"
    assert "precipitation" not in state.attributes
    assert state.attributes["precipitation_probability"] == 0
    assert state.attributes["short_forecast"] == "Melegfronti tünetek jelentkezhetnek"
    assert state.attributes["attribution"]
    assert state.attributes["supported_features"] == 3
    assert state.name == "Időkép Budapest"


async def test_forecasts(hass: HomeAssistant, setup_integration: Callable) -> None:
    """Daily and hourly forecasts are served through weather.get_forecasts."""
    await setup_integration()
    entity_id = _weather_entity_id(hass)
    state = hass.states.get(entity_id)

    daily = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": entity_id, "type": "daily"},
        blocking=True,
        return_response=True,
    )
    hourly = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": entity_id, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    assert len(daily[entity_id]["forecast"]) == 21
    assert len(hourly[entity_id]["forecast"]) == 37
    assert hourly[entity_id]["forecast"][0]["datetime"] == "2026-12-18T17:00:00+01:00"
    assert hourly[entity_id]["forecast"][0]["wind_bearing"] == 190
    assert all("wind_speed" in hour for hour in hourly[entity_id]["forecast"])
    assert hourly[entity_id]["forecast"][0]["wind_speed"] == 12
    assert state.attributes["wind_speed_unit"] == "km/h"
    assert daily[entity_id]["forecast"][3] == {
        "datetime": "2026-12-21",
        "temperature": 11,
        "templow": 10,
        "condition": "rainy",
    }


@pytest.mark.parametrize(("unit", "expected"), [("km/h", [36, 0]), ("m/s", [10, 0])])
async def test_wind_speed_unit(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    setup_integration: Callable,
    unit: str,
    expected: list[float],
) -> None:
    """The speed is converted from km/h, and calm is not a missing value."""
    entry = await setup_integration()
    entity_id = _weather_entity_id(hass)
    entity_registry.async_update_entity_options(
        entity_id, WEATHER_DOMAIN, {"wind_speed_unit": unit}
    )
    coordinator = entry.runtime_data.coordinator
    first, second = coordinator.data["hourly_forecast"][:2]
    hours = [{**first, "wind_speed": 36}, {**second, "wind_speed": 0}]
    coordinator.async_set_updated_data({**coordinator.data, "hourly_forecast": hours})
    await hass.async_block_till_done()
    result = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": entity_id, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    speeds = [hour["wind_speed"] for hour in result[entity_id]["forecast"]]
    assert speeds == expected


async def test_sunny_at_night_is_clear_night(
    hass: HomeAssistant,
    setup_integration: Callable,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A sunny report after sunset is shown as clear-night."""
    hass.config.latitude, hass.config.longitude = 47.5, 19.04
    freezer.move_to("2026-12-18T22:00:00+00:00")
    entry = await setup_integration()
    coordinator = entry.runtime_data.coordinator
    coordinator.async_set_updated_data({**coordinator.data, "condition": "sunny"})
    await hass.async_block_till_done()

    assert hass.states.get(_weather_entity_id(hass)).state == "clear-night"


# Sunset in the fixture is 14:53, sunrise the next day 06:27:51 (UTC).
SUNSET = dt.datetime(2026, 12, 18, 14, 53, tzinfo=dt.UTC)
SUNRISE = dt.datetime(2026, 12, 19, 6, 27, 51, tzinfo=dt.UTC)
NIGHT_ICON = "mdi:weather-night-partly-cloudy"


async def _hourly(hass: HomeAssistant) -> list[dict]:
    entity_id = _weather_entity_id(hass)
    result = await hass.services.async_call(
        WEATHER_DOMAIN,
        SERVICE_GET_FORECASTS,
        {"entity_id": entity_id, "type": "hourly"},
        blocking=True,
        return_response=True,
    )
    return result[entity_id]["forecast"]


async def _set_data(hass: HomeAssistant, entry: MockConfigEntry, **changes) -> None:  # noqa: ANN003
    coordinator = entry.runtime_data.coordinator
    data = {**coordinator.data, **changes}
    coordinator.async_set_updated_data(
        {key: value for key, value in data.items() if value is not None}
    )
    await hass.async_block_till_done()


async def test_the_state_follows_the_sun_without_new_data(
    hass: HomeAssistant,
    setup_integration: Callable,
    freezer: FrozenDateTimeFactory,
) -> None:
    """At sunset and sunrise the state changes even if the weather is the same."""
    freezer.move_to(SUNSET - dt.timedelta(minutes=1))
    entry = await setup_integration()
    coordinator = entry.runtime_data.coordinator
    coordinator.update_interval = None
    await _set_data(hass, entry, condition="sunny")
    entity_id = _weather_entity_id(hass)
    assert hass.states.get(entity_id).state == "sunny"

    for time, state in ((SUNSET, "clear-night"), (SUNRISE, "sunny")):
        # The sun of the home rises and sets at another time, which changes nothing.
        freezer.move_to(time - dt.timedelta(seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state != state
        freezer.move_to(time + dt.timedelta(seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == state


async def test_clouds_have_a_moon_at_night(
    hass: HomeAssistant,
    setup_integration: Callable,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The state has no night version of a partly cloudy sky, so the icon tells it."""
    entry = await setup_integration()
    entity_id = _weather_entity_id(hass)
    await _set_data(hass, entry, condition="partlycloudy")
    state = hass.states.get(entity_id)
    assert (state.state, state.attributes["icon"]) == ("partlycloudy", NIGHT_ICON)

    await _set_data(hass, entry, condition="cloudy")
    assert "icon" not in hass.states.get(entity_id).attributes

    freezer.move_to("2026-12-19T11:00:00+00:00")
    await _set_data(hass, entry, condition="partlycloudy")
    assert "icon" not in hass.states.get(entity_id).attributes


async def test_hourly_forecast_at_night(
    hass: HomeAssistant, setup_integration: Callable
) -> None:
    """A clear hour is clear-night after sunset, and every hour tells if it is day."""
    entry = await setup_integration()
    conditions = ["sunny", "partlycloudy", "cloudy", None]
    hours = [
        {**hour, "condition": conditions[index % 4]}
        for index, hour in enumerate(
            entry.runtime_data.coordinator.data["hourly_forecast"]
        )
    ]
    await _set_data(hass, entry, hourly_forecast=hours)
    result = {hour["datetime"][8:13]: hour for hour in await _hourly(hass)}

    assert result["18T17"]["condition"] == "clear-night"
    assert result["18T18"]["condition"] == "partlycloudy"
    assert result["18T19"]["condition"] == "cloudy"
    assert result["18T20"].get("condition") is None
    assert result["19T13"]["condition"] == "sunny"
    # Sunrise is at 7:27 and sunset at 15:53.
    days = [time for time, hour in result.items() if hour["is_daytime"]]
    assert days == [f"19T{hour:02}" for hour in range(8, 16)]


@pytest.mark.parametrize(
    "sun_times",
    [None, {"2026-12-19": {"sunrise": None, "sunset": None}}],
)
async def test_night_by_the_sun_of_the_home(
    hass: HomeAssistant, setup_integration: Callable, sun_times: dict | None
) -> None:
    """Without the times of the location the sun of the home decides."""
    hass.config.latitude, hass.config.longitude = 47.5, 19.04
    entry = await setup_integration()
    hours = [
        {**hour, "condition": "sunny"}
        for hour in entry.runtime_data.coordinator.data["hourly_forecast"]
    ]
    await _set_data(hass, entry, hourly_forecast=hours, sun_times=sun_times)
    result = {hour["datetime"][8:13]: hour for hour in await _hourly(hass)}
    assert result["19T03"]["condition"] == "clear-night"
    assert result["19T12"]["condition"] == "sunny"


async def test_no_hourly_forecast(
    hass: HomeAssistant, setup_integration: Callable
) -> None:
    """A missing hourly forecast stays missing."""
    entry = await setup_integration()
    await _set_data(hass, entry, hourly_forecast=None)
    assert not await _hourly(hass)


def test_to_forecast_drops_missing_values() -> None:
    """None values are omitted, empty lists become None."""
    assert to_forecast([]) is None
    assert to_forecast(
        [{"datetime": "2026-12-18", "temperature": 1, "condition": None}]
    ) == [{"datetime": "2026-12-18", "native_temperature": 1}]


def test_to_forecast_in_the_repeated_hour() -> None:
    """The hour that repeats in October keeps its two different offsets."""
    hours = [
        {"datetime": dt.datetime(2026, 10, 25, hour, tzinfo=dt.UTC)}
        for hour in range(3)
    ]
    assert to_forecast(hours) == [
        {"datetime": "2026-10-25T02:00:00+02:00"},
        {"datetime": "2026-10-25T02:00:00+01:00"},
        {"datetime": "2026-10-25T03:00:00+01:00"},
    ]


def test_condition_map_values_are_valid() -> None:
    """Every mapped condition is a valid Home Assistant weather condition."""
    valid = {
        value
        for name, value in vars(weather).items()
        if name.startswith("ATTR_CONDITION_") and name != "ATTR_CONDITION_CLASS"
    }
    assert len(valid) > 10
    assert set(CONDITIONS) <= valid
