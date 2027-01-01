"""Sensor platform for Időkép."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta
from typing import TYPE_CHECKING, Any

from aioidokep import (
    API_ALERT_LEVELS,
    API_ALERT_TYPES,
    BUDAPEST_TZ,
    CONDITIONS,
    map_condition,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    Platform,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
    UnitOfVolumetricFlux,
)
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STATION_UPDATE_INTERVAL
from .entity import IdokepBaseEntity, IdokepDescribedEntity, location_device_info
from .observations import (
    IdokepObservationCoordinator,
    async_get_observation_coordinator,
    nearby_observations,
)
from .stations import IdokepStationCoordinator, preferred_station

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import date, datetime

    from aioidokep import DailyWarning
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

    from .data import IdokepConfigEntry
    from .models import WeatherData

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class IdokepSensorEntityDescription(SensorEntityDescription):
    """Describes an Időkép sensor."""

    value_fn: Callable[[WeatherData], str | int | date | datetime | None]
    attrs_fn: Callable[[WeatherData], dict[str, Any]] | None = None
    required_key: str | None = None


# Translated by the frontend; every other state is Időkép's own text.
NO_PHENOMENON = "none"


def _today() -> date:
    return dt_util.utcnow().astimezone(BUDAPEST_TZ).date()


def _phenomena_on(data: WeatherData, days_ahead: int) -> list[DailyWarning] | None:
    """Return the phenomena of today (0) or a later day, None if not covered."""
    day = (_today() + timedelta(days=days_ahead)).isoformat()
    if day < data["daily_warnings_from"]:
        return None
    return [w for w in data["daily_warnings"] if w["date"] == day]


def _upcoming_phenomena(data: WeatherData) -> list[DailyWarning]:
    today = _today().isoformat()
    return [w for w in data["daily_warnings"] if w["date"] >= today]


def _describe(phenomena: list[DailyWarning]) -> str:
    """Return Időkép's texts, or NO_PHENOMENON for a day without any."""
    return ", ".join(dict.fromkeys(p["description"] for p in phenomena)) or (
        NO_PHENOMENON
    )


def _day_value(days_ahead: int) -> Callable[[WeatherData], str | None]:
    def value(data: WeatherData) -> str | None:
        phenomena = _phenomena_on(data, days_ahead)
        return None if phenomena is None else _describe(phenomena)

    return value


def _day_attrs(days_ahead: int) -> Callable[[WeatherData], dict[str, Any]]:
    return lambda data: {"phenomena": _phenomena_on(data, days_ahead)}


def _next_value(data: WeatherData) -> str:
    upcoming = _upcoming_phenomena(data)
    return _describe([p for p in upcoming if p["date"] == upcoming[0]["date"]])


def _next_attrs(data: WeatherData) -> dict[str, Any]:
    upcoming = _upcoming_phenomena(data)
    return {
        "date": upcoming[0]["date"] if upcoming else None,
        "phenomena": upcoming,
    }


def _get(key: str) -> Callable[[WeatherData], Any]:
    return lambda data: data.get(key)


# The longest state that Home Assistant accepts.
_MAX_STATE_LENGTH = 255


def _day_title(data: WeatherData) -> str | None:
    day = data.get("day_forecast")
    title = None if day is None else day["title"]
    # Never shortened: the words of Időkép are shown as they are or not at all.
    return None if title is None or len(title) > _MAX_STATE_LENGTH else title


def _day_text_attrs(data: WeatherData) -> dict[str, Any]:
    day = data.get("day_forecast")
    keys = ("title", "text", "author", "updated", "dress_title", "dress_image")
    return {key: None if day is None else day.get(key) for key in keys}


def _alert_level(alert_type: str) -> Callable[[WeatherData], str | None]:
    def value(data: WeatherData) -> str | None:
        levels = data["alerts"]["alert_levels"].get(alert_type)
        return None if levels is None else levels["level"]

    return value


def _alert_attrs(alert_type: str) -> Callable[[WeatherData], dict[str, Any]]:
    def attrs(data: WeatherData) -> dict[str, Any]:
        levels = data["alerts"]["alert_levels"].get(alert_type)
        return {
            "now": None if levels is None else levels["now"],
            "today": None if levels is None else levels["today"],
        }

    return attrs


SENSOR_DESCRIPTIONS: tuple[IdokepSensorEntityDescription, ...] = (
    IdokepSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=_get("temperature"),
    ),
    IdokepSensorEntityDescription(
        key="condition",
        translation_key="condition",
        device_class=SensorDeviceClass.ENUM,
        options=list(CONDITIONS),
        value_fn=_get("condition"),
    ),
    IdokepSensorEntityDescription(
        key="condition_hu",
        translation_key="condition_hu",
        entity_registry_enabled_default=False,
        value_fn=_get("condition_hu"),
    ),
    IdokepSensorEntityDescription(
        key="sunrise",
        translation_key="sunrise",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_get("sunrise"),
    ),
    IdokepSensorEntityDescription(
        key="sunset",
        translation_key="sunset",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_get("sunset"),
    ),
    IdokepSensorEntityDescription(
        key="short_forecast",
        translation_key="short_forecast",
        value_fn=_get("short_forecast"),
    ),
    IdokepSensorEntityDescription(
        key="day_forecast",
        translation_key="day_forecast",
        value_fn=_day_title,
        attrs_fn=_day_text_attrs,
        required_key="day_forecast",
    ),
    *(
        IdokepSensorEntityDescription(
            key=key,
            translation_key=key,
            value_fn=_day_value(days_ahead),
            attrs_fn=_day_attrs(days_ahead),
            required_key="daily_warnings",
        )
        for days_ahead, key in enumerate(("phenomenon_today", "phenomenon_tomorrow"))
    ),
    IdokepSensorEntityDescription(
        key="next_phenomenon",
        translation_key="next_phenomenon",
        value_fn=_next_value,
        attrs_fn=_next_attrs,
        required_key="daily_warnings",
    ),
    *(
        IdokepSensorEntityDescription(
            key=f"alert_{alert_type}",
            translation_key=f"alert_{alert_type}",
            device_class=SensorDeviceClass.ENUM,
            options=list(API_ALERT_LEVELS),
            value_fn=_alert_level(alert_type),
            attrs_fn=_alert_attrs(alert_type),
            required_key="alerts",
        )
        for alert_type in API_ALERT_TYPES.values()
    ),
)


STATION_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="pressure",
        translation_key="station_pressure",
        native_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.ATMOSPHERIC_PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="humidity",
        translation_key="station_humidity",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    SensorEntityDescription(
        key="wind_bearing",
        translation_key="station_wind_bearing",
        native_unit_of_measurement=DEGREE,
        device_class=SensorDeviceClass.WIND_DIRECTION,
        state_class=SensorStateClass.MEASUREMENT_ANGLE,
        suggested_display_precision=0,
    ),
    *(
        SensorEntityDescription(
            key=key,
            translation_key=f"station_{key}",
            native_unit_of_measurement=UnitOfSpeed.METERS_PER_SECOND,
            # Shown like on Időkép's own station pages.
            suggested_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
            device_class=SensorDeviceClass.WIND_SPEED,
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=1,
        )
        for key in ("wind_speed", "wind_gust")
    ),
    SensorEntityDescription(
        key="precipitation_intensity",
        translation_key="station_precipitation_intensity",
        native_unit_of_measurement=UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR,
        device_class=SensorDeviceClass.PRECIPITATION_INTENSITY,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    SensorEntityDescription(
        key="precipitation_24h",
        translation_key="station_precipitation_24h",
        native_unit_of_measurement=UnitOfPrecipitationDepth.MILLIMETERS,
        device_class=SensorDeviceClass.PRECIPITATION,
        # A sliding 24-hour sum, so it is not a total that only grows.
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
)
# Sensors of the location: the value of the first station that has a fresh one.
MEASURED_DESCRIPTIONS: dict[str, SensorEntityDescription] = {
    description.key: replace(
        description,
        key=f"measured_{description.key}",
        translation_key=f"measured_{description.key}",
    )
    for description in STATION_DESCRIPTIONS
}
MEASURED_AT_DESCRIPTION = SensorEntityDescription(
    key="measured_at",
    translation_key="station_measured_at",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IdokepConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator = entry.runtime_data.coordinator
    async_add_entities(
        IdokepSensor(coordinator, description) for description in SENSOR_DESCRIPTIONS
    )
    async_add_entities(
        [IdokepNearestObservationSensor(async_get_observation_coordinator(hass), entry)]
    )
    for station in entry.runtime_data.stations.values():
        _async_add_station(entry, station, async_add_entities)
    _async_add_measured(hass, entry, async_add_entities)


@callback
def _async_add_station(
    entry: IdokepConfigEntry,
    station: IdokepStationCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add a sensor for each value, once the station has measured it."""
    async_add_entities(
        [IdokepStationTimeSensor(station, MEASURED_AT_DESCRIPTION)],
        config_subentry_id=station.subentry.subentry_id,
    )
    added: set[str] = set()

    @callback
    def add_new() -> None:
        new = [
            description
            for description in STATION_DESCRIPTIONS
            if description.key in station.data["measurements"]
            and description.key not in added
        ]
        added.update(description.key for description in new)
        if new:
            async_add_entities(
                [IdokepStationSensor(station, description) for description in new],
                config_subentry_id=station.subentry.subentry_id,
            )

    entry.async_on_unload(station.async_add_listener(add_new))


@callback
def _async_add_measured(
    hass: HomeAssistant,
    entry: IdokepConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the common sensors of the location when it has several stations."""
    stations = list(entry.runtime_data.stations.values())
    if len(stations) < 2:  # noqa: PLR2004
        # They would only repeat the sensors of the single station.
        registry = er.async_get(hass)
        for description in MEASURED_DESCRIPTIONS.values():
            if entity_id := registry.async_get_entity_id(
                Platform.SENSOR, DOMAIN, f"{entry.entry_id}_{description.key}"
            ):
                registry.async_remove(entity_id)
        return
    added: set[str] = set()

    @callback
    def add_new() -> None:
        new = [
            key
            for key in MEASURED_DESCRIPTIONS
            if key not in added and preferred_station(stations, key) is not None
        ]
        added.update(new)
        if new:
            async_add_entities(
                IdokepMeasuredSensor(entry, stations, key) for key in new
            )

    for station in stations:
        entry.async_on_unload(station.async_add_listener(add_new))


class IdokepSensor(IdokepDescribedEntity[IdokepSensorEntityDescription], SensorEntity):
    """Időkép sensor."""

    entity_description: IdokepSensorEntityDescription
    # Long texts would fill the database.
    _unrecorded_attributes = frozenset(
        {
            "phenomena",
            "title",
            "text",
            "author",
            "updated",
            "dress_title",
            "dress_image",
        }
    )

    @property
    def available(self) -> bool:
        """Tell missing page content apart from an empty value where it matters."""
        key = self.entity_description.required_key
        return super().available and (key is None or key in self.coordinator.data)

    @property
    def native_value(self) -> str | int | date | datetime | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the details of sensors that have any."""
        if (attrs_fn := self.entity_description.attrs_fn) is None:
            return None
        return attrs_fn(self.coordinator.data)


class IdokepNearestObservationSensor(
    IdokepBaseEntity, CoordinatorEntity[IdokepObservationCoordinator], SensorEntity
):
    """What the observer nearest to the configured point reports."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_translation_key = "nearest_observation"

    def __init__(
        self, coordinator: IdokepObservationCoordinator, entry: IdokepConfigEntry
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_options = list(CONDITIONS)
        self._attr_device_info = location_device_info(entry)
        self._attr_unique_id = f"{entry.entry_id}_nearest_observation"
        self._update_observation()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_observation()
        super()._handle_coordinator_update()

    def _update_observation(self) -> None:
        nearby = nearby_observations(
            self.coordinator.hass, self._entry, self.coordinator.data
        )
        if not nearby:
            self._attr_native_value = None
            self._attr_extra_state_attributes = {}
            return
        nearest = nearby[0]
        self._attr_native_value = map_condition(nearest["description"])
        self._attr_extra_state_attributes = {
            "place": nearest["place"],
            "distance": nearest["distance"],
            "observed_at": nearest["observed_at"].isoformat(),
            "description": nearest["description"],
            "temperature": nearest["temperature"],
        }


class IdokepStationEntity(
    IdokepBaseEntity, CoordinatorEntity[IdokepStationCoordinator], SensorEntity
):
    """Base of the sensors of a weather station."""

    def __init__(
        self,
        coordinator: IdokepStationCoordinator,
        entity_description: SensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_device_info = coordinator.device_info
        self._attr_unique_id = (
            f"{coordinator.subentry.subentry_id}_{entity_description.key}"
        )


class IdokepStationSensor(IdokepStationEntity):
    """A value measured by a weather station."""

    @property
    def available(self) -> bool:
        """Values the station has not sent lately are not available."""
        return (
            super().available
            and self.entity_description.key in self.coordinator.data["measurements"]
        )

    @property
    def native_value(self) -> float | None:
        """Return the newest measurement."""
        value: float | None = self.coordinator.data["measurements"].get(
            self.entity_description.key
        )
        return value


class IdokepStationTimeSensor(IdokepStationEntity):
    """When the station last sent something, also shown while it is offline."""

    @property
    def available(self) -> bool:
        """Return if Időkép knows any measurement of the last day."""
        return (
            self.coordinator.last_update_success
            and self.coordinator.data["measured_at"] is not None
        )

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the newest measurement."""
        measured_at: datetime | None = self.coordinator.data["measured_at"]
        return measured_at


class IdokepMeasuredSensor(IdokepBaseEntity, SensorEntity):
    """
    A value measured near the location, whichever station has it.

    The stations are asked in order, value by value, because not every station measures
    everything. One without a fresh value is skipped; a failed download alone does not
    cause a switch.
    """

    _attr_should_poll = False

    def __init__(
        self,
        entry: IdokepConfigEntry,
        stations: list[IdokepStationCoordinator],
        key: str,
    ) -> None:
        """Initialize the sensor."""
        self.entity_description = MEASURED_DESCRIPTIONS[key]
        self._key = key
        self._stations = stations
        self._attr_device_info = location_device_info(entry)
        self._attr_unique_id = f"{entry.entry_id}_{self.entity_description.key}"
        self._update()

    async def async_added_to_hass(self) -> None:
        """Follow every station."""
        await super().async_added_to_hass()
        for station in self._stations:
            self.async_on_remove(station.async_add_listener(self._handle_update))
        # Values get too old even when no station answers any more.
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._handle_update, STATION_UPDATE_INTERVAL
            )
        )

    @callback
    def _handle_update(self, _now: datetime | None = None) -> None:
        self._update()
        self.async_write_ha_state()

    @callback
    def _update(self) -> None:
        station = preferred_station(self._stations, self._key)
        self._attr_available = station is not None
        if station is not None:
            self._attr_native_value = station.fresh_value(self._key)
            self._attr_extra_state_attributes = {"station": station.subentry.title}
