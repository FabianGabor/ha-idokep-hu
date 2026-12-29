"""Base entity for Időkép."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aioidokep import normalize_location
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from slugify import slugify

from .const import ATTRIBUTION, CONF_LOCATION, DOMAIN, NAME
from .coordinator import IdokepDataUpdateCoordinator
from .website import location_page_url

if TYPE_CHECKING:
    from .data import IdokepConfigEntry


def location_unique_id(location: str) -> str:
    """Return the config entry unique_id of a location."""
    return slugify(normalize_location(location))


def weather_unique_id(entry_id: str, location: str) -> str:
    """Return the weather entity unique_id (format kept from earlier versions)."""
    return f"{entry_id}_weather_{slugify(location, separator='_') or 'unknown'}"


def location_device_info(entry: IdokepConfigEntry) -> DeviceInfo:
    """Return the service device of a location."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        # Entity IDs of new entities start with the device name.
        name=f"{NAME} {entry.data[CONF_LOCATION]}",
        manufacturer=NAME,
        model="Weather forecast",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=location_page_url(entry.data[CONF_LOCATION]),
    )


class IdokepBaseEntity(Entity):
    """What the registered entities have in common."""

    _attr_attribution = ATTRIBUTION
    _attr_has_entity_name = True


class IdokepEntity(IdokepBaseEntity, CoordinatorEntity[IdokepDataUpdateCoordinator]):
    """Base of the entities about the weather of a location."""

    def __init__(self, coordinator: IdokepDataUpdateCoordinator) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._attr_device_info = location_device_info(coordinator.config_entry)


class IdokepDescribedEntity[DescriptionT: EntityDescription](IdokepEntity):
    """An entity of a location whose unique ID is based on its description."""

    entity_description: DescriptionT

    def __init__(
        self,
        coordinator: IdokepDataUpdateCoordinator,
        entity_description: DescriptionT,
    ) -> None:
        """Initialize with the description."""
        super().__init__(coordinator)
        self.entity_description = entity_description
        self._attr_unique_id = (
            f"{coordinator.config_entry.entry_id}_{entity_description.key}"
        )
