"""Tests for taking over the locations of the earlier version (domain "idokep")."""

from __future__ import annotations

import datetime as dt
from types import MappingProxyType
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import (
    SOURCE_IGNORE,
    SOURCE_IMPORT,
    SOURCE_USER,
    ConfigEntry,
    ConfigEntryDisabler,
    ConfigEntryState,
    ConfigFlow,
    ConfigSubentryDataWithId,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockModule,
    MockPlatform,
    async_fire_time_changed,
    mock_config_flow,
    mock_integration,
    mock_platform,
)

from custom_components.idokep_hu.api import IdokepApiClientCommunicationError, Page
from custom_components.idokep_hu.const import CONF_TAKEOVER_FROM, DOMAIN
from custom_components.idokep_hu.observations import async_get_observation_coordinator
from custom_components.idokep_hu.takeover import (
    LEGACY_DOMAIN,
    REMOVAL_DELAY,
    async_find_legacy_entries,
    takeover_data,
)

from .conftest import load_fixture

LEGACY_ID = "01LEGACYBUDAPEST"
STATION_ID = "01LEGACYSTATION"
OURS = "https://github.com/FabianGabor/HA-Idokep"
RINYAKOK = "https://github.com/rinyakok/homeassistant_idokep"
STATION = ConfigSubentryDataWithId(
    data={"user": "kovacs", "priority": 1},
    subentry_id=STATION_ID,
    subentry_type="station",
    title="Buda (kovacs)",
    unique_id="4711",
)


class LegacyFlow(ConfigFlow):
    """The config flow of the earlier version."""


class LegacySensor(Entity):
    """The temperature sensor of the earlier version."""

    _attr_unique_id = f"{LEGACY_ID}_temperature"
    _attr_should_poll = False


@pytest.fixture(autouse=True)
async def cleanup(hass: HomeAssistant, mock_get_page: AsyncMock) -> None:
    """Serve the pages of Budapest and leave no timers behind."""
    with (
        mock_config_flow(LEGACY_DOMAIN, LegacyFlow),
        patch(
            "custom_components.idokep_hu.stations.async_get_station",
            AsyncMock(side_effect=IdokepApiClientCommunicationError("down")),
        ),
    ):
        yield
    await async_get_observation_coordinator(hass).async_shutdown()


def install_legacy(
    hass: HomeAssistant, documentation: str = OURS, *, unloads: bool = True
) -> None:
    """Install the earlier version with a sensor platform."""

    async def setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
        await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
        return True

    async def unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
        return unloads and await hass.config_entries.async_unload_platforms(
            entry, ["sensor"]
        )

    async def setup_platform(
        hass: HomeAssistant,
        entry: ConfigEntry,
        async_add_entities: AddConfigEntryEntitiesCallback,
    ) -> None:
        if entry.entry_id == LEGACY_ID:
            async_add_entities([LegacySensor()])

    mock_integration(
        hass,
        MockModule(
            LEGACY_DOMAIN,
            async_setup_entry=setup_entry,
            async_unload_entry=unload_entry,
            partial_manifest={"documentation": documentation},
        ),
        built_in=False,
    )
    mock_platform(hass, f"{LEGACY_DOMAIN}.config_flow", built_in=False)
    mock_platform(
        hass,
        f"{LEGACY_DOMAIN}.sensor",
        MockPlatform(async_setup_entry=setup_platform),
        built_in=False,
    )


def add_legacy(
    hass: HomeAssistant,
    location: str = "Budapest",
    *,
    weather: bool = True,
    **kwargs: Any,
) -> ConfigEntry:
    """Add an entry of the earlier version."""
    entry = MockConfigEntry(
        **{
            "domain": LEGACY_DOMAIN,
            "title": location,
            "unique_id": location.lower(),
            "data": {"location": location},
            **kwargs,
        }
    )
    entry.add_to_hass(hass)
    if weather:
        er.async_get(hass).async_get_or_create(
            "weather",
            LEGACY_DOMAIN,
            f"{entry.entry_id}_weather_{location.lower()}",
            config_entry=entry,
        )
    return entry


@pytest.fixture
def legacy_entry(hass: HomeAssistant) -> ConfigEntry:
    """Return the Budapest entry of the earlier version, with a station."""
    return add_legacy(
        hass,
        weather=False,
        entry_id=LEGACY_ID,
        title="Otthon",
        options={"latitude": 47.5, "longitude": 19.0, "radius": 5000},
        subentries_data=[STATION],
    )


@pytest.fixture
def legacy_ids(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
) -> dict[str, str]:
    """Register devices and entities with the settings of the user."""
    main = device_registry.async_get_or_create(
        config_entry_id=LEGACY_ID,
        identifiers={(LEGACY_DOMAIN, LEGACY_ID)},
        name="Időkép Budapest",
    )
    device_registry.async_update_device(main.id, name_by_user="Időjárás")
    station = device_registry.async_get_or_create(
        config_entry_id=LEGACY_ID,
        config_subentry_id=STATION_ID,
        identifiers={(LEGACY_DOMAIN, STATION_ID)},
        name="Időkép Buda (kovacs)",
    )
    weather_device = device_registry.async_get_or_create(
        config_entry_id=LEGACY_ID,
        identifiers={(LEGACY_DOMAIN, f"{LEGACY_ID}_budapest")},
        name="Időkép weather",
    )

    def register(domain: str, key: str, object_id: str, device: dr.DeviceEntry) -> str:
        return entity_registry.async_get_or_create(
            domain,
            LEGACY_DOMAIN,
            f"{LEGACY_ID}_{key}",
            config_entry=legacy_entry,
            device_id=device.id,
            suggested_object_id=object_id,
        ).id

    ids = {
        "main": main.id,
        "station": station.id,
        "weather_device": weather_device.id,
        "weather": register(
            "weather", "weather_budapest", "idokep_budapest", weather_device
        ),
        "temperature": register("sensor", "temperature", "kinti_homerseklet", main),
        "short_forecast": register("sensor", "short_forecast", "rovid", main),
        "obsolete": register("sensor", "next_daily_warning", "veszely", main),
        "station_temperature": entity_registry.async_get_or_create(
            "sensor",
            LEGACY_DOMAIN,
            f"{STATION_ID}_temperature",
            config_entry=legacy_entry,
            config_subentry_id=STATION_ID,
            device_id=station.id,
            suggested_object_id="allomas",
        ).id,
    }
    entity_registry.async_update_entity(
        "sensor.kinti_homerseklet", name="Kinti", icon="mdi:tree"
    )
    entity_registry.async_update_entity(
        "sensor.rovid", disabled_by=er.RegistryEntryDisabler.USER
    )
    hass.config_entries.async_update_entry(legacy_entry, pref_disable_new_entities=True)
    return ids


async def take_over(hass: HomeAssistant) -> dict:
    """Click through the takeover."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["takeover", "location"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "takeover"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "takeover"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def pass_removal_delay(hass: HomeAssistant, freezer) -> None:  # noqa: ANN001
    """Wait until the old entries are removed."""
    freezer.tick(REMOVAL_DELAY + dt.timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def assert_moved(hass: HomeAssistant, ids: dict[str, str], entry: ConfigEntry) -> None:
    """Check that everything belongs to the new entry, with the user's settings."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    main = devices.async_get(ids["main"])
    assert main.identifiers == {(DOMAIN, entry.entry_id)}
    assert main.config_entry_id == entry.entry_id
    assert main.name_by_user == "Időjárás"
    station = devices.async_get(ids["station"])
    assert station.identifiers == {(DOMAIN, STATION_ID)}
    assert station.config_subentry_id == STATION_ID

    expected = {
        "weather": ("weather.idokep_budapest", "weather_budapest"),
        "temperature": ("sensor.kinti_homerseklet", "temperature"),
        "short_forecast": ("sensor.rovid", "short_forecast"),
    }
    for key, (entity_id, unique_id) in expected.items():
        entity = entities.async_get(entity_id)
        assert entity.id == ids[key]
        assert entity.platform == DOMAIN
        assert entity.config_entry_id == entry.entry_id
        assert entity.unique_id == f"{entry.entry_id}_{unique_id}"
    station_entity = entities.async_get("sensor.allomas")
    assert station_entity.id == ids["station_temperature"]
    assert station_entity.platform == DOMAIN
    assert station_entity.unique_id == f"{STATION_ID}_temperature"
    assert station_entity.config_subentry_id == STATION_ID
    assert station_entity.device_id == ids["station"]

    temperature = entities.async_get("sensor.kinti_homerseklet")
    assert (temperature.name, temperature.icon) == ("Kinti", "mdi:tree")
    assert temperature.disabled_by is None
    assert (
        entities.async_get("sensor.rovid").disabled_by is er.RegistryEntryDisabler.USER
    )


async def test_takeover(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
    freezer,  # noqa: ANN001
) -> None:
    """A running entry moves with its settings, station, devices and entities."""
    install_legacy(hass)
    assert await hass.config_entries.async_setup(LEGACY_ID)
    assert hass.states.get("sensor.kinti_homerseklet").state == "unknown"

    result = await take_over(hass)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["description"] == "takeover"
    assert result["description_placeholders"] == {"locations": "Otthon"}
    entry: ConfigEntry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.title == "Otthon"
    assert entry.unique_id == "budapest"
    assert entry.options == legacy_entry.options
    assert entry.pref_disable_new_entities
    assert entry.subentries == legacy_entry.subentries
    assert_moved(hass, legacy_ids, entry)
    assert hass.states.get("sensor.kinti_homerseklet").state == "7"
    # The weather entity of very old versions joins the device of the location.
    weather = entity_registry.async_get("weather.idokep_budapest")
    assert weather.device_id == legacy_ids["main"]

    # The old entry stays until the registries are certainly saved.
    assert legacy_entry.state is ConfigEntryState.NOT_LOADED
    assert legacy_entry.disabled_by is ConfigEntryDisabler.USER
    assert entry.data == {"location": "Budapest", CONF_TAKEOVER_FROM: LEGACY_ID}

    await pass_removal_delay(hass, freezer)

    assert not hass.config_entries.async_entries(LEGACY_DOMAIN)
    assert entry.data == {"location": "Budapest"}
    assert entry.state is ConfigEntryState.LOADED
    assert_moved(hass, legacy_ids, entry)
    assert device_registry.async_get(legacy_ids["weather_device"]) is None
    assert entity_registry.async_get("sensor.veszely") is None

    # The menu is gone: there is nothing left to take over.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["step_id"] == "location"


async def test_takeover_of_several_locations(
    hass: HomeAssistant,
    pages: dict,
    freezer,  # noqa: ANN001
) -> None:
    """All locations are taken over in one step, except those that can't be."""
    install_legacy(hass)
    add_legacy(hass)
    add_legacy(hass, "Szeged")
    disabled = add_legacy(hass, "Pécs", disabled_by=ConfigEntryDisabler.USER)
    duplicate = add_legacy(hass, "szeged")
    configured = add_legacy(hass, "Győr")
    MockConfigEntry(domain=DOMAIN, data={"location": "Gyor"}).add_to_hass(hass)

    assert await async_setup_component(hass, LEGACY_DOMAIN, {})
    found = await async_find_legacy_entries(hass)
    assert [entry.title for entry in found.available] == ["Budapest", "Szeged"]
    assert found.skipped == [disabled, duplicate, configured]

    # Szeged can't be set up, because the pages are of Budapest: it is retried.
    result = await take_over(hass)
    assert result["description_placeholders"] == {"locations": "Budapest, Szeged"}
    states = {
        entry.data["location"]: entry.state
        for entry in hass.config_entries.async_entries(DOMAIN)
    }
    assert states == {
        "Gyor": ConfigEntryState.SETUP_RETRY,
        "Budapest": ConfigEntryState.LOADED,
        "Szeged": ConfigEntryState.SETUP_RETRY,
    }

    await pass_removal_delay(hass, freezer)
    remaining = hass.config_entries.async_entries(LEGACY_DOMAIN)
    assert [entry.title for entry in remaining] == ["Szeged", "Pécs", "szeged", "Győr"]

    pages[Page.CURRENT] = load_fixture("current_budapest.html").replace(
        "<title>Budapest", "<title>Szeged"
    )
    [szeged] = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.title == "Szeged"
    ]
    assert await hass.config_entries.async_reload(szeged.entry_id)
    await pass_removal_delay(hass, freezer)
    assert hass.config_entries.async_entries(LEGACY_DOMAIN) == [
        disabled,
        duplicate,
        configured,
    ]
    assert szeged.data == {"location": "Szeged"}


async def test_takeover_after_uninstalling(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    freezer,  # noqa: ANN001
) -> None:
    """The files of the earlier version are not needed."""
    unknown = add_legacy(hass, "Szeged", weather=False)
    result = await take_over(hass)
    assert result["description_placeholders"] == {"locations": "Otthon"}
    assert_moved(hass, legacy_ids, result["result"])
    await pass_removal_delay(hass, freezer)
    # Without its weather entity it is unclear which integration it belongs to.
    assert hass.config_entries.async_entries(LEGACY_DOMAIN) == [unknown]


@pytest.mark.parametrize(
    ("documentation", "entry_kwargs"),
    [
        pytest.param(RINYAKOK, {}, id="other_integration"),
        pytest.param(
            OURS, {"data": {"location": "Budapest", "mode": 1}}, id="other_data"
        ),
        pytest.param(OURS, {"data": {"city": "Budapest"}}, id="no_location"),
        pytest.param(OURS, {"data": {"location": 5}}, id="not_text"),
        pytest.param(OURS, {"data": {"location": " "}}, id="blank"),
        pytest.param(OURS, {"version": 2}, id="other_version"),
        pytest.param(OURS, {"source": SOURCE_IGNORE, "data": {}}, id="ignored"),
    ],
)
async def test_foreign_entries_are_left_alone(
    hass: HomeAssistant, documentation: str, entry_kwargs: dict
) -> None:
    """The other "idokep" integration's entries are not offered."""
    install_legacy(hass, documentation)
    entry = add_legacy(hass, **entry_kwargs)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "location"
    assert hass.config_entries.async_entries(LEGACY_DOMAIN) == [entry]
    assert entry.disabled_by is None


async def test_nothing_left_when_submitted(hass: HomeAssistant) -> None:
    """The old entry can disappear while the dialog is open."""
    install_legacy(hass)
    entry = add_legacy(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "takeover"}
    )
    assert result["description_placeholders"]["skipped"] == "–"  # noqa: RUF001
    await hass.config_entries.async_remove(entry.entry_id)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "nothing_to_take_over"

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data={CONF_TAKEOVER_FROM: entry.entry_id},
    )
    assert result["reason"] == "nothing_to_take_over"


def add_unfinished(hass: HomeAssistant, legacy: ConfigEntry) -> MockConfigEntry:
    """Add the new entry as it is after the config flow, before its first setup."""
    data = takeover_data(legacy)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=data["title"],
        data=data["data"],
        options=data["options"],
        subentries_data=data["subentries"],
        unique_id="budapest",
    )
    entry.add_to_hass(hass)
    return entry


async def test_retry_until_the_old_entry_unloads(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
) -> None:
    """Nothing is moved while the earlier version still uses the entities."""
    install_legacy(hass, unloads=False)
    assert await hass.config_entries.async_setup(LEGACY_ID)
    entry = add_unfinished(hass, legacy_entry)

    # The first attempt fails to unload it, for the second its state is final.
    for _ in range(2):
        await hass.config_entries.async_setup(entry.entry_id)
        assert entry.state is ConfigEntryState.SETUP_RETRY
        assert entry.error_reason_translation_key == "takeover_not_unloaded"
        assert legacy_entry.state is ConfigEntryState.FAILED_UNLOAD
        assert legacy_entry.disabled_by is None
        await hass.config_entries.async_unload(entry.entry_id)
    temperature = entity_registry.async_get("sensor.kinti_homerseklet")
    assert temperature.platform == LEGACY_DOMAIN
    assert not (await async_find_legacy_entries(hass)).available

    # After a restart nothing is loaded.
    legacy_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    hass.states.async_remove("sensor.kinti_homerseklet")
    with patch("homeassistant.helpers.entity.entity_sources", return_value={}):
        await hass.config_entries.async_setup(entry.entry_id)
    assert_moved(hass, legacy_ids, entry)


@pytest.mark.parametrize("removed", [False, True], ids=["old_kept", "old_removed"])
@pytest.mark.parametrize("moved", ["nothing", "entities", "devices"])
async def test_interrupted_takeover_continues(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
    freezer,  # noqa: ANN001
    *,
    moved: str,
    removed: bool,
) -> None:
    """Each file on the disk can be from before or after the move."""
    install_legacy(hass)
    entry = add_unfinished(hass, legacy_entry)
    if moved == "entities":
        for key in ("temperature", "short_forecast"):
            entity_id = entity_registry.async_get_entity_id(
                "sensor", LEGACY_DOMAIN, f"{LEGACY_ID}_{key}"
            )
            entity_registry.async_update_entity_platform(
                entity_id,
                DOMAIN,
                new_config_entry_id=entry.entry_id,
                new_unique_id=f"{entry.entry_id}_{key}",
            )
    elif moved == "devices":
        # Without the event, as if only this file had been saved.
        with patch.object(type(hass.bus), "async_fire_internal"):
            device_registry.async_update_device(
                legacy_ids["main"],
                new_config_entry_id=entry.entry_id,
                new_identifiers={(DOMAIN, entry.entry_id)},
            )
            device_registry.async_update_device(
                legacy_ids["station"],
                new_config_entry_id=entry.entry_id,
                new_config_subentry_id=STATION_ID,
                new_identifiers={(DOMAIN, STATION_ID)},
            )
    if removed:
        # The file of the config entries is saved first.
        del hass.config_entries._entries[LEGACY_ID]
    else:
        await hass.config_entries.async_set_disabled_by(
            LEGACY_ID, ConfigEntryDisabler.USER
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert_moved(hass, legacy_ids, entry)
    # The registries may not be saved yet, so the link is still needed.
    assert CONF_TAKEOVER_FROM in entry.data
    assert hass.states.get("sensor.kinti_homerseklet").state == "7"

    await pass_removal_delay(hass, freezer)
    assert_moved(hass, legacy_ids, entry)
    assert entry.data == {"location": "Budapest"}
    assert not hass.config_entries.async_entries(LEGACY_DOMAIN)


async def test_old_entry_removed_by_the_user(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    freezer,  # noqa: ANN001
) -> None:
    """Deleting the old entry before the delay is over does no harm."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    await hass.config_entries.async_remove(LEGACY_ID)
    await pass_removal_delay(hass, freezer)
    assert entry.data == {"location": "Budapest"}
    assert_moved(hass, legacy_ids, entry)


async def test_reload_restarts_the_delay(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    freezer,  # noqa: ANN001
) -> None:
    """A reload in between neither removes the old entry early nor forgets it."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    freezer.tick(REMOVAL_DELAY / 2)
    assert await hass.config_entries.async_reload(entry.entry_id)
    freezer.tick(REMOVAL_DELAY / 2 + dt.timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.config_entries.async_entries(LEGACY_DOMAIN) == [legacy_entry]
    await pass_removal_delay(hass, freezer)
    assert not hass.config_entries.async_entries(LEGACY_DOMAIN)
    assert_moved(hass, legacy_ids, entry)


async def test_station_removed_during_the_takeover(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
    freezer,  # noqa: ANN001
) -> None:
    """The entities of a station that the new entry lacks go with the old entry."""
    install_legacy(hass)
    entry = add_unfinished(hass, legacy_entry)
    object.__setattr__(entry, "subentries", MappingProxyType({}))
    assert await hass.config_entries.async_setup(entry.entry_id)
    await pass_removal_delay(hass, freezer)
    assert entity_registry.async_get("sensor.allomas") is None
    assert entity_registry.async_get("sensor.kinti_homerseklet").platform == DOMAIN


async def test_new_entry_is_saved_before_the_registries(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
) -> None:
    """Without the old integration the new entry is stored in time too."""
    hass.config_entries.async_update_entry(
        legacy_entry, pref_disable_new_entities=False
    )
    entry = add_unfinished(hass, legacy_entry)
    with (
        patch.object(hass.config_entries, "_async_schedule_save") as save,
        patch(
            "custom_components.idokep_hu.IdokepDataUpdateCoordinator."
            "async_config_entry_first_refresh",
            side_effect=save.assert_called,
        ) as refresh,
    ):
        await hass.config_entries.async_setup(entry.entry_id)
    refresh.assert_called_once()
    save.assert_called()
    assert legacy_entry.disabled_by is ConfigEntryDisabler.USER


@pytest.mark.parametrize("reload", [False, True])
async def test_old_entry_enabled_again(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
    freezer,  # noqa: ANN001
    *,
    reload: bool,
) -> None:
    """What the old entry creates anew does not collide with what was moved."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    hass.config_entries.async_update_entry(
        legacy_entry, pref_disable_new_entities=False
    )
    assert await hass.config_entries.async_set_disabled_by(LEGACY_ID, None)
    device_registry.async_get_or_create(
        config_entry_id=LEGACY_ID, identifiers={(LEGACY_DOMAIN, LEGACY_ID)}
    )
    new = entity_registry.async_get_entity_id(
        "sensor", LEGACY_DOMAIN, f"{LEGACY_ID}_temperature"
    )
    assert new is not None
    if reload:
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert entity_registry.async_get(new).platform == LEGACY_DOMAIN

    await pass_removal_delay(hass, freezer)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {"location": "Budapest"}
    assert_moved(hass, legacy_ids, entry)
    # Without a reload the old entry is in use, so it is not deleted.
    assert bool(hass.config_entries.async_entries(LEGACY_DOMAIN)) is not reload


async def test_preferences_are_copied_once(
    hass: HomeAssistant, legacy_entry: ConfigEntry, legacy_ids: dict[str, str]
) -> None:
    """A change of the user on the new entry survives a reload."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    hass.config_entries.async_update_entry(entry, pref_disable_new_entities=False)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert not entry.pref_disable_new_entities


async def test_deleting_the_new_entry_undoes_the_takeover(
    hass: HomeAssistant,
    legacy_entry: ConfigEntry,
    legacy_ids: dict[str, str],
    entity_registry: er.EntityRegistry,
    device_registry: dr.DeviceRegistry,
    freezer,  # noqa: ANN001
) -> None:
    """Everything returns to the old entry, which can be taken over again."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    await hass.config_entries.async_remove(entry.entry_id)
    await pass_removal_delay(hass, freezer)

    assert legacy_entry.state is ConfigEntryState.LOADED
    assert legacy_entry.disabled_by is None
    temperature = entity_registry.async_get("sensor.kinti_homerseklet")
    assert temperature.id == legacy_ids["temperature"]
    assert temperature.unique_id == f"{LEGACY_ID}_temperature"
    assert (temperature.platform, temperature.name) == (LEGACY_DOMAIN, "Kinti")
    assert temperature.disabled_by is None
    station = entity_registry.async_get("sensor.allomas")
    assert (station.platform, station.device_id) == (
        LEGACY_DOMAIN,
        legacy_ids["station"],
    )
    main = device_registry.async_get(legacy_ids["main"])
    assert main.identifiers == {(LEGACY_DOMAIN, LEGACY_ID)}
    assert main.name_by_user == "Időjárás"

    again = (await take_over(hass))["result"]
    assert_moved(hass, legacy_ids, again)


async def test_deleting_the_new_entry_after_the_old_one(
    hass: HomeAssistant, legacy_entry: ConfigEntry, legacy_ids: dict[str, str]
) -> None:
    """There is nothing to give back to."""
    install_legacy(hass)
    entry = (await take_over(hass))["result"]
    await hass.config_entries.async_remove(LEGACY_ID)
    await hass.config_entries.async_remove(entry.entry_id)
    assert not hass.config_entries.async_entries(DOMAIN)
