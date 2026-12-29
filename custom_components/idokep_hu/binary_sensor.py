"""Binary sensor platform for Időkép."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from aioidokep import ALERT_LEVELS
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.util import dt as dt_util

from .entity import IdokepEntity

if TYPE_CHECKING:
    from collections.abc import Callable

    from aioidokep import Alert
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .coordinator import IdokepDataUpdateCoordinator
    from .data import IdokepConfigEntry
    from .models import WeatherData

PARALLEL_UPDATES = 0

STORM_CONDITIONS = frozenset({"lightning", "lightning-rainy"})
_ONE_HOUR = dt.timedelta(hours=1)


def storm_expected(data: WeatherData, now: dt.datetime | None = None) -> bool | None:
    """
    Return whether a thunderstorm is forecast for the current or next hour.

    None if that is unknown, because the weather of these hours is missing.
    """
    now = now or dt_util.utcnow()
    conditions = [
        item["condition"]
        for item in data["hourly_forecast"]
        if now - _ONE_HOUR
        < dt.datetime.fromisoformat(item["datetime"])
        <= now + _ONE_HOUR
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
    async_add_entities(entities)


class IdokepBinarySensor(IdokepEntity, BinarySensorEntity):
    """Időkép alert/forecast binary sensor."""

    entity_description: IdokepBinarySensorEntityDescription
    _unrecorded_attributes = frozenset({"alerts", "alert_text"})

    def __init__(
        self,
        coordinator: IdokepDataUpdateCoordinator,
        entity_description: BinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator)
        self.entity_description = entity_description  # type: ignore[assignment]
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        )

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


class IdokepConnectivityBinarySensor(IdokepBinarySensor):
    """Reports whether the last update from Időkép succeeded."""

    @property
    def available(self) -> bool:
        """Stay available so the outage itself is visible."""
        return True

    @property
    def is_on(self) -> bool:
        """Return True if the last update succeeded."""
        return self.coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> None:
        """No attributes."""
        return None
