"""
Take over the locations of this integration's earlier version (domain "idokep").

The new config entry remembers the old one until the takeover is finished, and every
setup moves whatever still belongs to the old entry. So a takeover interrupted at any
point continues at the next start.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import (
    ConfigEntryDisabler,
    ConfigSubentryDataWithId,
    OperationNotAllowed,
)
from homeassistant.core import HassJob, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.typing import UNDEFINED
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import CONF_LOCATION, CONF_TAKEOVER_FROM, DOMAIN, LOGGER
from .entity import location_unique_id
from .parser import location_matches

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

LEGACY_DOMAIN = "idokep"
# Another integration (rinyakok/homeassistant_idokep) uses the same domain.
_LEGACY_DOCUMENTATION = "https://github.com/fabiangabor/ha-idokep"
# Home Assistant writes the registries to the disk up to 3 minutes after a change, but
# the config entries within a second. The old entry has to outlive that, otherwise a
# crash in between would leave entities that belong to no entry.
REMOVAL_DELAY = dt.timedelta(minutes=5)
# Entities of the 2026.12.1 betas that later versions removed.
_OBSOLETE_KEYS = ("daily_warning_today", "daily_warning_tomorrow", "next_daily_warning")


@dataclass(slots=True)
class LegacyEntries:
    """The entries of the earlier version."""

    available: list[ConfigEntry] = field(default_factory=list)
    # Disabled, or the location is already configured here.
    skipped: list[ConfigEntry] = field(default_factory=list)


async def _async_legacy_documentation(hass: HomeAssistant) -> str | None:
    """Return the home page of the installed "idokep" integration, if there is one."""
    try:
        integration = await async_get_integration(hass, LEGACY_DOMAIN)
    except IntegrationNotFound:
        return None
    return (integration.documentation or "").rstrip("/").lower()


def _has_our_data(entry: ConfigEntry) -> bool:
    location = entry.data.get(CONF_LOCATION)
    return (
        entry.version == 1
        and set(entry.data) == {CONF_LOCATION}
        and isinstance(location, str)
        and bool(location_unique_id(location))
    )


def _has_our_weather_entity(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return any(
        entity.unique_id.startswith(f"{entry.entry_id}_weather_")
        for entity in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
    )


async def async_find_legacy_entries(hass: HomeAssistant) -> LegacyEntries:
    """Return the entries that can be taken over, and those that can't."""
    found = LegacyEntries()
    entries = [
        entry
        for entry in hass.config_entries.async_entries(LEGACY_DOMAIN)
        if _has_our_data(entry)
    ]
    documentation = await _async_legacy_documentation(hass)
    if documentation is None:
        # Already uninstalled, so only the entities tell whose entry it is.
        entries = [entry for entry in entries if _has_our_weather_entity(hass, entry)]
    elif documentation != _LEGACY_DOCUMENTATION:
        return found

    configured = hass.config_entries.async_entries(DOMAIN)
    in_progress = {entry.data.get(CONF_TAKEOVER_FROM) for entry in configured}
    locations: list[str] = [entry.data[CONF_LOCATION] for entry in configured]
    for entry in entries:
        if entry.entry_id in in_progress:
            continue
        location = entry.data[CONF_LOCATION]
        if entry.disabled_by or any(
            location_matches(location, other) for other in locations
        ):
            found.skipped.append(entry)
        else:
            found.available.append(entry)
            locations.append(location)
    return found


def takeover_data(legacy: ConfigEntry) -> dict[str, Any]:
    """Return the config flow result that continues an old entry."""
    return {
        "title": legacy.title,
        "data": {**legacy.data, CONF_TAKEOVER_FROM: legacy.entry_id},
        "options": dict(legacy.options),
        # The same IDs, because the entities of the stations are based on them.
        "subentries": [
            ConfigSubentryDataWithId(
                data=dict(subentry.data),
                subentry_id=subentry.subentry_id,
                subentry_type=subentry.subentry_type,
                title=subentry.title,
                unique_id=subentry.unique_id,
            )
            for subentry in legacy.subentries.values()
        ],
    }


async def async_take_over(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Move the devices and entities of the old entry to this one."""
    legacy_id: str | None = entry.data.get(CONF_TAKEOVER_FROM)
    if legacy_id is None:
        return
    legacy = hass.config_entries.async_get_entry(legacy_id)
    if legacy is None:
        _async_move_registry_entries(hass, entry, legacy_id)
        _async_finish(hass, entry)
        return

    # Loaded entities can't be moved.
    try:
        unloaded = await hass.config_entries.async_unload(legacy_id)
    except OperationNotAllowed:
        unloaded = False
    if not unloaded:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="takeover_not_unloaded",
            translation_placeholders={"location": legacy.title},
        )
    _async_move_registry_entries(hass, entry, legacy_id)
    hass.config_entries.async_update_entry(
        entry,
        pref_disable_new_entities=legacy.pref_disable_new_entities,
        pref_disable_polling=legacy.pref_disable_polling,
    )
    if await _async_legacy_documentation(hass) is not None:
        # Otherwise a restart before the removal would load the location twice.
        await hass.config_entries.async_set_disabled_by(
            legacy_id, ConfigEntryDisabler.USER
        )

    async def remove_legacy_entry(_now: dt.datetime) -> None:
        if hass.config_entries.async_get_entry(legacy_id) is not None:
            await hass.config_entries.async_remove(legacy_id)
        _async_finish(hass, entry)

    entry.async_on_unload(
        async_call_later(
            hass,
            REMOVAL_DELAY,
            HassJob(remove_legacy_entry, cancel_on_shutdown=True),
        )
    )


@callback
def _async_finish(hass: HomeAssistant, entry: ConfigEntry) -> None:
    data = {key: entry.data[key] for key in entry.data if key != CONF_TAKEOVER_FROM}
    hass.config_entries.async_update_entry(entry, data=data)
    LOGGER.info("Finished taking over %s from the earlier version", entry.title)


@callback
def _async_move_registry_entries(
    hass: HomeAssistant, entry: ConfigEntry, legacy_id: str
) -> None:
    """
    Move what still belongs to the old entry, with all settings of the user.

    The entities go first: Home Assistant deletes entities that are left with the old
    entry when their device moves.
    """
    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    # Old identifier: new identifier and subentry
    targets: dict[str, tuple[str, str | None]] = {
        legacy_id: (entry.entry_id, None),
        **{subentry_id: (subentry_id, subentry_id) for subentry_id in entry.subentries},
    }
    devices = {
        device.id: targets[identifier]
        for device in dr.async_entries_for_config_entry(device_registry, legacy_id)
        for domain, identifier in device.identifiers
        if domain == LEGACY_DOMAIN and identifier in targets
    }
    obsolete = {f"{legacy_id}_{key}" for key in _OBSOLETE_KEYS}
    for entity in er.async_entries_for_config_entry(entity_registry, legacy_id):
        subentry_id = entity.config_subentry_id
        if entity.unique_id in obsolete or (
            subentry_id is not None and subentry_id not in entry.subentries
        ):
            continue
        in_location = entity.unique_id.startswith(f"{legacy_id}_")
        entity_registry.async_update_entity_platform(
            entity.entity_id,
            DOMAIN,
            new_config_entry_id=entry.entry_id,
            new_config_subentry_id=UNDEFINED if subentry_id is None else subentry_id,
            new_unique_id=entity.unique_id.replace(legacy_id, entry.entry_id, 1)
            if in_location
            else UNDEFINED,
            # Very old versions had a separate device for the weather entity.
            new_device_id=entity.device_id if entity.device_id in devices else None,
        )
    for device_id, (identifier, subentry_id) in devices.items():
        device_registry.async_update_device(
            device_id,
            new_config_entry_id=entry.entry_id,
            new_config_subentry_id=subentry_id,
            new_identifiers={(DOMAIN, identifier)},
        )
