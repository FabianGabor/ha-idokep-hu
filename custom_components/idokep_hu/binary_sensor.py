"""Binary sensor platform for Időkép."""

from __future__ import annotations

import datetime as dt
import itertools
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from aioidokep import ALERT_LEVELS
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .entity import IdokepBaseEntity, IdokepDescribedEntity, location_device_info
from .nowcast import IdokepNowcastCoordinator

if TYPE_CHECKING:
    from collections.abc import Callable

    from aioidokep import Alert, RainMinute
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import IdokepConfigEntry
    from .models import WeatherData

PARALLEL_UPDATES = 0

STORM_CONDITIONS = frozenset({"lightning", "lightning-rainy"})
_ONE_HOUR = dt.timedelta(hours=1)
_ONE_MINUTE = dt.timedelta(minutes=1)
# "No rain" is only claimed if the minutes reach this far ahead from now on, with no
# step between two of them longer than this.
_DRY_WINDOW = dt.timedelta(minutes=50)
_MAX_STEP = dt.timedelta(seconds=90)


def upcoming_rain(
    minutes: list[RainMinute], now: dt.datetime | None = None
) -> list[RainMinute]:
    """Return the minutes of a rain forecast from the current one for an hour."""
    now = now or dt_util.utcnow()
    return [
        minute
        for minute in minutes
        if now - _ONE_MINUTE < minute["datetime"] <= now + _ONE_HOUR
    ]


def rain_expected(
    minutes: list[RainMinute], now: dt.datetime | None = None
) -> bool | None:
    """
    Return whether rain is forecast within the next hour.

    None if that is unknown, because minutes of the hour are missing.
    """
    now = now or dt_util.utcnow()
    upcoming = upcoming_rain(minutes, now)
    if any(minute["intensity"] > 0 for minute in upcoming):
        return True
    # From the current minute on, so that a gap at the start counts as well.
    times = [now, *(minute["datetime"] for minute in upcoming)]
    covered = times[-1] >= now + _DRY_WINDOW and all(
        later - earlier <= _MAX_STEP for earlier, later in itertools.pairwise(times)
    )
    return False if covered else None


def storm_expected(data: WeatherData, now: dt.datetime | None = None) -> bool | None:
    """
    Return whether a thunderstorm is forecast for the current or next hour.

    None if that is unknown, because the weather of these hours is missing.
    """
    now = now or dt_util.utcnow()
    conditions = [
        item["condition"]
        for item in data["hourly_forecast"]
        if now - _ONE_HOUR < item["datetime"] <= now + _ONE_HOUR
    ]
    if STORM_CONDITIONS.intersection(conditions):
        return True
    return None if not conditions or None in conditions else False


def _alerts(data: WeatherData, level: str | None = None) -> list[Alert]:
    """Return the active alerts, optionally only those of a level."""
    return [
        alert
        for alert in data["alerts"]["alerts"]
        if level is None or alert["level"] == level
    ]


def _alert_count(data: WeatherData, level: str | None = None) -> int | None:
    """Return the number of alerts, None if there may be an unknown one."""
    count = len(_alerts(data, level))
    return count if count or data["alerts"]["alerts_complete"] else None


def _alert_is_on(level: str | None = None) -> Callable[[WeatherData], bool | None]:
    def is_on(data: WeatherData) -> bool | None:
        if _alerts(data, level):
            return True
        # An unknown level must not look like "no alert".
        return False if data["alerts"]["alerts_complete"] else None

    return is_on


def _all_alerts_attrs(data: WeatherData) -> dict[str, Any]:
    return {
        "alert_count": _alert_count(data),
        **{f"{level}_alerts": _alert_count(data, level) for level in ALERT_LEVELS},
        "alert_text": data["alerts"]["alert_text"],
        # Dashboards may read the icon, which the API does not have.
        "alerts": [{**alert, "icon_url": None} for alert in _alerts(data)],
    }


def _level_attrs(level: str) -> Callable[[WeatherData], dict[str, Any]]:
    def attrs(data: WeatherData) -> dict[str, Any]:
        alerts = [
            {
                "type": alert["type"],
                "description": alert["description"],
                "icon_url": None,
            }
            for alert in _alerts(data, level)
        ]
        return {"alert_count": _alert_count(data, level), "alerts": alerts}

    return attrs


@dataclass(frozen=True, kw_only=True)
class IdokepBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describes an Időkép binary sensor."""

    is_on_fn: Callable[[WeatherData], bool | None]
    # The sensor is unavailable without this part of the data.
    required_key: Literal["alerts", "hourly_forecast"]
    attrs_fn: Callable[[WeatherData], dict[str, Any]] | None = None


ALERT_DESCRIPTIONS: tuple[IdokepBinarySensorEntityDescription, ...] = (
    IdokepBinarySensorEntityDescription(
        key="storm_expected_1h",
        translation_key="storm_expected_1h",
        device_class=BinarySensorDeviceClass.SAFETY,
        is_on_fn=storm_expected,
        required_key="hourly_forecast",
    ),
    IdokepBinarySensorEntityDescription(
        key="weather_alert",
        translation_key="weather_alert",
        device_class=BinarySensorDeviceClass.SAFETY,
        is_on_fn=_alert_is_on(),
        attrs_fn=_all_alerts_attrs,
        required_key="alerts",
    ),
    *(
        IdokepBinarySensorEntityDescription(
            key=f"alert_{level}",
            translation_key=f"alert_{level}",
            device_class=BinarySensorDeviceClass.SAFETY,
            is_on_fn=_alert_is_on(level),
            attrs_fn=_level_attrs(level),
            required_key="alerts",
        )
        for level in ALERT_LEVELS
    ),
)

CONNECTIVITY_DESCRIPTION = BinarySensorEntityDescription(
    key="idokep_connectivity",
    translation_key="idokep_connectivity",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: IdokepConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary_sensor platform."""
    coordinator = entry.runtime_data.coordinator
    entities: list[BinarySensorEntity] = [
        IdokepConnectivityBinarySensor(coordinator, CONNECTIVITY_DESCRIPTION)
    ]
    entities.extend(
        IdokepBinarySensor(coordinator, description)
        for description in ALERT_DESCRIPTIONS
    )
    entities.append(IdokepRainBinarySensor(entry.runtime_data.nowcast, entry))
    async_add_entities(entities)


class IdokepBinarySensor(
    IdokepDescribedEntity[IdokepBinarySensorEntityDescription], BinarySensorEntity
):
    """Időkép alert/forecast binary sensor."""

    entity_description: IdokepBinarySensorEntityDescription
    _unrecorded_attributes = frozenset({"alerts", "alert_text"})

    @property
    def available(self) -> bool:
        """Don't report a state that no recent data supports."""
        return (
            super().available
            and self.entity_description.required_key in self.coordinator.data
        )

    @property
    def is_on(self) -> bool | None:
        """Return True if the condition is active, None if unknown."""
        return self.entity_description.is_on_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return alert details."""
        if (attrs_fn := self.entity_description.attrs_fn) is None:
            return None
        return attrs_fn(self.coordinator.data)


class IdokepRainBinarySensor(
    IdokepBaseEntity,
    CoordinatorEntity[IdokepNowcastCoordinator],
    BinarySensorEntity,
):
    """
    Whether it will rain at the location within an hour.

    The amounts are Időkép's own unitless scale, passed on unchanged.
    """

    _attr_translation_key = "rain_within_hour"
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(
        self, coordinator: IdokepNowcastCoordinator, entry: IdokepConfigEntry
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = location_device_info(entry)
        self._attr_unique_id = f"{entry.entry_id}_rain_within_hour"

    async def async_added_to_hass(self) -> None:
        """Download the first forecast; a disabled sensor never asks for one."""
        await super().async_added_to_hass()
        self._entry.async_create_background_task(
            self.hass, self.coordinator.async_refresh(), "idokep nowcast"
        )

    @property
    def available(self) -> bool:
        """Don't report a state without a downloaded forecast."""
        return super().available and self.coordinator.data is not None

    @property
    def is_on(self) -> bool | None:
        """Return True if rain is coming, None if that is unknown."""
        return rain_expected(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return when the rain starts and the intensity of every minute."""
        if self.coordinator.data is None:
            return None
        minutes = upcoming_rain(self.coordinator.data)
        start = next((m["datetime"] for m in minutes if m["intensity"] > 0), None)
        return {
            "starts_at": None if start is None else start.isoformat(),
            "forecast": [
                {
                    "datetime": m["datetime"].isoformat(),
                    "intensity": m["intensity"],
                }
                for m in minutes
            ],
        }


class IdokepConnectivityBinarySensor(
    IdokepDescribedEntity[BinarySensorEntityDescription], BinarySensorEntity
):
    """Reports whether the last update from Időkép succeeded."""

    entity_description: BinarySensorEntityDescription

    @property
    def available(self) -> bool:
        """Stay available so the outage itself is visible."""
        return True

    @property
    def is_on(self) -> bool:
        """Return True if the last update succeeded."""
        return self.coordinator.last_update_success
