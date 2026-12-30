"""Weather platform for Időkép."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any

from aioidokep import BUDAPEST_TZ
from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_SUNNY,
    ATTR_FORECAST_IS_DAYTIME,
    Forecast,
    SingleCoordinatorWeatherEntity,
)
from homeassistant.components.weather.const import WeatherEntityFeature
from homeassistant.const import (
    SUN_EVENT_SUNRISE,
    SUN_EVENT_SUNSET,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import callback
from homeassistant.helpers import sun
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.util import dt as dt_util

from .const import CONF_LOCATION
from .coordinator import IdokepDataUpdateCoordinator
from .entity import IdokepEntity, weather_unique_id

if TYPE_CHECKING:
    from collections.abc import Sequence

    from aioidokep import DailyForecast, HourlyForecast
    from homeassistant.core import CALLBACK_TYPE, HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import IdokepConfigEntry

PARALLEL_UPDATES = 0

_FORECAST_KEYS: dict[str, str] = {
    "temperature": "native_temperature",
    "templow": "native_templow",
    "condition": "condition",
    "precipitation_probability": "precipitation_probability",
    "wind_speed": "native_wind_speed",
    "wind_bearing": "wind_bearing",
}


def to_forecast(
    items: Sequence[HourlyForecast | DailyForecast] | None,
) -> list[Forecast] | None:
    """Convert parsed forecast items to Home Assistant forecasts."""
    if not items:
        return None
    forecasts: list[Forecast] = []
    for item in items:
        time = item["datetime"]
        if isinstance(time, dt.datetime):
            time = time.astimezone(BUDAPEST_TZ).isoformat()
        forecast = Forecast(datetime=time)
        for key, target in _FORECAST_KEYS.items():
            if (value := item.get(key)) is not None:
                forecast[target] = value  # type: ignore[literal-required]
        forecasts.append(forecast)
    return forecasts


def _at_night(condition: str | None) -> str | None:
    """Return the condition after sunset: Időkép says "derült" day and night."""
    return (
        ATTR_CONDITION_CLEAR_NIGHT if condition == ATTR_CONDITION_SUNNY else condition
    )


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: IdokepConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the weather entity."""
    async_add_entities([IdokepWeatherEntity(entry.runtime_data.coordinator)])


class IdokepWeatherEntity(
    IdokepEntity, SingleCoordinatorWeatherEntity[IdokepDataUpdateCoordinator]
):
    """Időkép weather entity: the main entity of the device."""

    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_supported_features = (
        WeatherEntityFeature.FORECAST_DAILY | WeatherEntityFeature.FORECAST_HOURLY
    )
    _unrecorded_attributes = frozenset({"short_forecast"})

    def __init__(self, coordinator: IdokepDataUpdateCoordinator) -> None:
        """Initialize the weather entity."""
        super().__init__(coordinator)
        location: str = coordinator.config_entry.data[CONF_LOCATION]
        self._attr_unique_id = weather_unique_id(
            coordinator.config_entry.entry_id, location
        )
        self._cancel_sun_update: CALLBACK_TYPE | None = None

    async def async_added_to_hass(self) -> None:
        """Follow the sun as well, not only the coordinator."""
        await super().async_added_to_hass()
        self.async_on_remove(self._stop_sun_update)
        self._schedule_sun_update()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Write the state; the times of the sun may be new."""
        self._schedule_sun_update()
        super()._handle_coordinator_update()

    @callback
    def _stop_sun_update(self) -> None:
        if self._cancel_sun_update is not None:
            self._cancel_sun_update()
            self._cancel_sun_update = None

    @callback
    def _schedule_sun_update(self) -> None:
        """
        Write the state at the next sunrise or sunset.

        The coordinator tells nothing while the weather stays the same.
        """
        self._stop_sun_update()
        now = dt_util.utcnow()
        changes = [
            sun.get_astral_event_next(self.hass, event, now)
            for event in (SUN_EVENT_SUNRISE, SUN_EVENT_SUNSET)
        ]
        for times in self.coordinator.data.get("sun_times", {}).values():
            changes += [
                time
                for time in (times["sunrise"], times["sunset"])
                if time is not None and time > now
            ]
        self._cancel_sun_update = async_track_point_in_utc_time(
            self.hass, self._handle_sun_change, min(changes)
        )

    @callback
    def _handle_sun_change(self, _now: dt.datetime) -> None:
        self._cancel_sun_update = None
        self._schedule_sun_update()
        self.async_write_ha_state()

    def _is_daytime(self, time: dt.datetime) -> bool:
        """Whether the sun is up at the location, or at home if that is unknown."""
        day = time.astimezone(BUDAPEST_TZ).date().isoformat()
        times = self.coordinator.data.get("sun_times", {}).get(day)
        if times and times["sunrise"] is not None and times["sunset"] is not None:
            return times["sunrise"] <= time < times["sunset"]
        return sun.is_up(self.hass, time)

    @property
    def native_temperature(self) -> float | None:
        """Return the current temperature."""
        return self.coordinator.data["temperature"]

    @property
    def condition(self) -> str | None:
        """Return the current condition."""
        condition = self.coordinator.data["condition"]
        return condition if self._is_daytime(dt_util.utcnow()) else _at_night(condition)

    @property
    def icon(self) -> str | None:
        """Return a moon behind the clouds at night: that has no own condition."""
        if self.condition == ATTR_CONDITION_PARTLYCLOUDY and not self._is_daytime(
            dt_util.utcnow()
        ):
            return "mdi:weather-night-partly-cloudy"
        return super().icon

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra attributes kept for backwards compatibility."""
        data = self.coordinator.data
        return {
            "precipitation_probability": self._next_hour_probability(),
            "short_forecast": data.get("short_forecast"),
        }

    def _next_hour_probability(self) -> int | None:
        cutoff = dt_util.utcnow() - dt.timedelta(hours=1)
        for item in self.coordinator.data.get("hourly_forecast") or []:
            if item["datetime"] > cutoff:
                return item["precipitation_probability"]
        return None

    @callback
    def _async_forecast_hourly(self) -> list[Forecast] | None:
        """Return the hourly forecast."""
        hours = self.coordinator.data.get("hourly_forecast") or []
        forecasts = to_forecast(hours)
        for hour, forecast in zip(hours, forecasts or [], strict=True):
            daytime = self._is_daytime(hour["datetime"])
            # Home Assistant draws a moon behind the clouds by this.
            forecast[ATTR_FORECAST_IS_DAYTIME] = daytime
            if not daytime and "condition" in forecast:
                forecast["condition"] = _at_night(forecast["condition"])
        return forecasts

    @callback
    def _async_forecast_daily(self) -> list[Forecast] | None:
        """Return the daily forecast."""
        return to_forecast(self.coordinator.data.get("daily_forecast"))
