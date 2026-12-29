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

from aioidokep import location_matches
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
from homeassistant.loader import IntegrationNotFound, async_get_integration

from .const import CONF_LOCATION, CONF_TAKEOVER_FROM, DOMAIN, LOGGER
from .entity import location_unique_id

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


async def _async_other_integration_installed(hass: HomeAssistant) -> bool:
    """Return whether the installed "idokep" integration is not our earlier version."""
    try:
        integration = await async_get_integration(hass, LEGACY_DOMAIN)
    except IntegrationNotFound:
        return False
    documentation = (integration.documentation or "").rstrip("/").lower()
    return documentation != _LEGACY_DOCUMENTATION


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
    if await _async_other_integration_installed(hass):
        return found
    entries = [
        entry
        for entry in hass.config_entries.async_entries(LEGACY_DOMAIN)
        if _has_our_data(entry) and _has_our_weather_entity(hass, entry)
    ]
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
    if legacy is not None:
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
    _async_move(hass, legacy_id, LEGACY_DOMAIN, entry, DOMAIN)
    if legacy is not None and legacy.disabled_by is None:
        hass.config_entries.async_update_entry(
            entry,
            pref_disable_new_entities=legacy.pref_disable_new_entities,
            pref_disable_polling=legacy.pref_disable_polling,
        )
        # A restart before the removal must not load the location twice. This also
        # saves the new entry, which Home Assistant would only do after its setup.
        await hass.config_entries.async_set_disabled_by(
            legacy_id, ConfigEntryDisabler.USER
        )

    async def finish(_now: dt.datetime) -> None:
        legacy = hass.config_entries.async_get_entry(legacy_id)
        # The user may have enabled it again, to keep using it.
        if legacy is not None and legacy.disabled_by is not None:
            await hass.config_entries.async_remove(legacy_id)
        hass.config_entries.async_update_entry(
            entry,
            data={
                key: value
                for key, value in entry.data.items()
                if key != CONF_TAKEOVER_FROM
            },
        )
        LOGGER.info("Finished taking over %s from the earlier version", entry.title)

    entry.async_on_unload(
        async_call_later(hass, REMOVAL_DELAY, HassJob(finish, cancel_on_shutdown=True))
    )


async def async_undo_takeover(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """
    Give everything back when the new entry is deleted during the takeover.

    Home Assistant deletes the devices and entities of the entry after this.
    """
    legacy_id: str | None = entry.data.get(CONF_TAKEOVER_FROM)
    if (
        legacy_id is None
        or (legacy := hass.config_entries.async_get_entry(legacy_id)) is None
    ):
        return
    _async_move(hass, entry.entry_id, DOMAIN, legacy, LEGACY_DOMAIN)
    await hass.config_entries.async_set_disabled_by(legacy_id, None)


@callback
def _async_move(
    hass: HomeAssistant,
    source_id: str,
    source_domain: str,
    target: ConfigEntry,
    target_domain: str,
) -> None:
    """
    Move what still belongs to the source entry, with all settings of the user.

    What the target already has stays where it is. The entities go first: Home
    Assistant deletes entities that are left with the old entry when their device
    moves.
    """
    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    target_devices = dr.async_entries_for_config_entry(device_registry, target.entry_id)
    taken = {
        identifier for device in target_devices for _, identifier in device.identifiers
    }
    # Source identifier: target identifier and subentry
    targets: dict[str, tuple[str, str | None]] = {
        source_id: (target.entry_id, None),
        **{
            subentry_id: (subentry_id, subentry_id) for subentry_id in target.subentries
        },
    }
    devices = {
        device.id: targets[identifier]
        for device in dr.async_entries_for_config_entry(device_registry, source_id)
        for domain, identifier in device.identifiers
        if domain == source_domain
        and identifier in targets
        and targets[identifier][0] not in taken
    }
    usable_devices = {*devices, *(device.id for device in target_devices)}
    obsolete = {f"{source_id}_{key}" for key in _OBSOLETE_KEYS}
    for entity in er.async_entries_for_config_entry(entity_registry, source_id):
        subentry_id = entity.config_subentry_id
        unique_id = entity.unique_id
        if unique_id.startswith(f"{source_id}_"):
            unique_id = unique_id.replace(source_id, target.entry_id, 1)
        if (
            entity.unique_id in obsolete
            or (subentry_id is not None and subentry_id not in target.subentries)
            # Home Assistant does not check this when the platform changes.
            or entity_registry.async_get_entity_id(
                entity.domain, target_domain, unique_id
            )
        ):
            continue
        # Only what changes: leaving a value out keeps it, passing None clears it.
        changes: dict[str, str] = {}
        if subentry_id is not None:
            changes["new_config_subentry_id"] = subentry_id
        if unique_id != entity.unique_id:
            changes["new_unique_id"] = unique_id
        entity_registry.async_update_entity_platform(
            entity.entity_id,
            target_domain,
            new_config_entry_id=target.entry_id,
            # Very old versions had a separate device for the weather entity.
            new_device_id=entity.device_id
            if entity.device_id in usable_devices
            else None,
            **changes,
        )
    for device_id, (identifier, subentry_id) in devices.items():
        device_registry.async_update_device(
            device_id,
            new_config_entry_id=target.entry_id,
            new_config_subentry_id=subentry_id,
            new_identifiers={(target_domain, identifier)},
        )
