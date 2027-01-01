"""The Időkép integration."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import Platform
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from .client import async_get_client
from .const import CONF_LOCATION, DOMAIN, LOGGER
from .coordinator import (
    IdokepDataUpdateCoordinator,
    location_issue_id,
    today_store,
)
from .data import IdokepData
from .entity import weather_unique_id
from .nowcast import IdokepNowcastCoordinator
from .observations import async_get_observation_coordinator
from .stations import async_reload_on_station_change, create_station_coordinators
from .takeover import async_take_over, async_undo_takeover

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import IdokepConfigEntry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CAMERA,
    Platform.GEO_LOCATION,
    Platform.SENSOR,
    Platform.WEATHER,
]


async def async_setup_entry(hass: HomeAssistant, entry: IdokepConfigEntry) -> bool:
    """Set up Időkép from a config entry."""
    await async_take_over(hass, entry)
    client = async_get_client(hass)
    coordinator = IdokepDataUpdateCoordinator(hass, entry, client)
    await coordinator.async_restore()
    await coordinator.async_config_entry_first_refresh()
    stations = create_station_coordinators(hass, entry, client)
    nowcast = IdokepNowcastCoordinator(hass, entry, coordinator)
    entry.runtime_data = IdokepData(
        coordinator=coordinator, stations=stations, nowcast=nowcast
    )
    entry.async_on_unload(async_reload_on_station_change(hass, entry))

    _async_migrate_weather_unique_id(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Not awaited: the map is optional and must not delay or fail the setup.
    # Not tied to the entry either, because other entries share the download.
    hass.async_create_background_task(
        async_get_observation_coordinator(hass).async_request_refresh(),
        "idokep observations",
    )
    # Optional as well.
    entry.async_create_background_task(hass, nowcast.async_refresh(), "idokep nowcast")
    # Stations are optional too; their entities appear with the first measurements.
    for station in stations.values():
        entry.async_create_background_task(
            hass, station.async_refresh(), f"idokep station {station.subentry.title}"
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: IdokepConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: IdokepConfigEntry) -> None:
    """Clean up when an entry is removed."""
    ir.async_delete_issue(hass, DOMAIN, location_issue_id(entry.entry_id))
    await today_store(hass, entry.entry_id).async_remove()
    await async_undo_takeover(hass, entry)


def _async_migrate_weather_unique_id(
    hass: HomeAssistant, entry: IdokepConfigEntry
) -> None:
    """Keep the weather entity when the location was reconfigured."""
    registry = er.async_get(hass)
    expected = weather_unique_id(entry.entry_id, entry.data[CONF_LOCATION])
    prefix = f"{entry.entry_id}_weather_"
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            reg_entry.domain == Platform.WEATHER
            and reg_entry.unique_id.startswith(prefix)
            and reg_entry.unique_id != expected
            and not registry.async_get_entity_id(Platform.WEATHER, DOMAIN, expected)
        ):
            LOGGER.debug("Migrating %s unique_id to %s", reg_entry.entity_id, expected)
            registry.async_update_entity(reg_entry.entity_id, new_unique_id=expected)
