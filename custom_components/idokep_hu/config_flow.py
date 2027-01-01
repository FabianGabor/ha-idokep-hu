"""Config flow for Időkép."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

import probatio
from aioidokep import (
    IdokepConnectionError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepStationNotFoundError,
    location_matches,
    resolved_location,
)
from homeassistant.config_entries import (
    SOURCE_IMPORT,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlowWithReload,
    SubentryFlowResult,
)
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import callback
from homeassistant.helpers import selector

from .client import async_get_client
from .const import (
    CONF_LOCATION,
    CONF_PRIORITY,
    CONF_TAKEOVER_FROM,
    CONF_USER,
    DOMAIN,
    LOGGER,
    SUBENTRY_STATION,
)
from .entity import location_unique_id
from .observations import observation_area
from .takeover import async_find_legacy_entries, takeover_data

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .data import IdokepConfigEntry

DATA_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_LOCATION): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
        )
    }
)

STATION_SCHEMA = probatio.Schema(
    {probatio.Required(CONF_USER): selector.TextSelector()}
)
STATION_ORDER_SCHEMA = probatio.Schema(
    {
        probatio.Optional(CONF_PRIORITY): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1, max=99, step=1, mode=selector.NumberSelectorMode.BOX
            )
        )
    }
)

CONF_AREA = "area"
OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_AREA): selector.LocationSelector(
            selector.LocationSelectorConfig(radius=True, icon="mdi:map-marker-radius")
        )
    }
)


def name_from_input(text: str) -> str:
    """Return the name of a place or user, also from the address of its page."""
    text = text.strip()
    if "/" not in text:
        return text
    path = text.partition("?")[0].partition("#")[0].rstrip("/")
    return unquote(path.rpartition("/")[2]).strip()


async def async_resolve_location(hass: HomeAssistant, location: str) -> str:
    """Return the name of the location in the spelling of Időkép."""
    forecast = await async_get_client(hass).get_forecast(location)
    return resolved_location(location, forecast["location_name"])


class IdokepFlowHandler(ConfigFlow, domain=DOMAIN):
    """Config flow for Időkép."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: IdokepConfigEntry,  # noqa: ARG004
    ) -> IdokepOptionsFlow:
        """Return the options flow."""
        return IdokepOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls,
        config_entry: IdokepConfigEntry,  # noqa: ARG003
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the flows that add something to a location."""
        return {SUBENTRY_STATION: IdokepStationFlow}

    async def _async_validate(self, location: str) -> tuple[str, dict[str, str]]:
        """Return the name Időkép resolved the location to and the form errors."""
        resolved = ""
        errors: dict[str, str] = {}
        try:
            resolved = await async_resolve_location(self.hass, location)
        except IdokepConnectionError:
            errors["base"] = "cannot_connect"
        except IdokepLocationNotFoundError:
            errors[CONF_LOCATION] = "invalid_location"
        except IdokepParseError:
            errors["base"] = "cannot_read_data"
        except Exception:  # noqa: BLE001
            LOGGER.exception("Unexpected error while validating %s", location)
            errors["base"] = "unknown"
        else:
            if not location_matches(location, resolved):
                errors[CONF_LOCATION] = "invalid_location"
        return resolved, errors

    def _location_is_configured(self, location: str) -> bool:
        """Check locations whose older unique ID was based on an alias."""
        return any(
            location_matches(location, entry.data.get(CONF_LOCATION))
            for entry in self._async_current_entries()
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer the locations of the earlier version, if there are any."""
        if (
            user_input is None
            and (await async_find_legacy_entries(self.hass)).available
        ):
            return self.async_show_menu(
                step_id="user", menu_options=["takeover", "location"]
            )
        return await self.async_step_location(user_input)

    async def async_step_takeover(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Take over all locations of the earlier version."""
        legacy = await async_find_legacy_entries(self.hass)
        if not legacy.available:
            return self.async_abort(reason="nothing_to_take_over")
        locations = ", ".join(entry.title for entry in legacy.available)
        if user_input is None:
            return self.async_show_form(
                step_id="takeover",
                description_placeholders={
                    "locations": locations,
                    "skipped": ", ".join(entry.title for entry in legacy.skipped)
                    or "–",  # noqa: RUF001
                },
            )
        # A flow can only create one entry.
        first, *others = legacy.available
        for entry in others:
            self.hass.async_create_task(
                self.hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": SOURCE_IMPORT},
                    data={CONF_TAKEOVER_FROM: entry.entry_id},
                ),
                f"idokep takeover {entry.title}",
            )
        return await self._async_create_takeover_entry(first, locations)

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Take over one more location, started by the takeover step."""
        for entry in (await async_find_legacy_entries(self.hass)).available:
            if entry.entry_id == import_data[CONF_TAKEOVER_FROM]:
                return await self._async_create_takeover_entry(entry, entry.title)
        return self.async_abort(reason="nothing_to_take_over")

    async def _async_create_takeover_entry(
        self, legacy: ConfigEntry, locations: str
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(location_unique_id(legacy.data[CONF_LOCATION]))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            **takeover_data(legacy),
            description="takeover",
            description_placeholders={"locations": locations},
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a new location."""
        errors: dict[str, str] = {}
        if user_input is not None:
            location = name_from_input(user_input[CONF_LOCATION])
            await self.async_set_unique_id(location_unique_id(location))
            self._abort_if_unique_id_configured()
            if self._location_is_configured(location):
                return self.async_abort(reason="already_configured")
            resolved, errors = await self._async_validate(location)
            if not errors:
                return self.async_create_entry(
                    title=resolved,
                    data={CONF_LOCATION: resolved},
                    description_placeholders={"location": resolved},
                )
        return self.async_show_form(
            step_id="location",
            data_schema=self.add_suggested_values_to_schema(DATA_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the location of an existing entry."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            location = name_from_input(user_input[CONF_LOCATION])
            same_location = location_matches(location, entry.data.get(CONF_LOCATION))
            unique_id = (
                entry.unique_id
                if same_location and entry.unique_id
                else location_unique_id(location)
            )
            if unique_id != entry.unique_id:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                if not same_location and self._location_is_configured(location):
                    return self.async_abort(reason="already_configured")
            resolved, errors = await self._async_validate(location)
            if not errors:
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=unique_id,
                    title=resolved,
                    data_updates={CONF_LOCATION: resolved},
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                DATA_SCHEMA, user_input or dict(entry.data)
            ),
            errors=errors,
        )


class IdokepOptionsFlow(OptionsFlowWithReload):
    """Choose the area of the observations on the map."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit the centre and the radius on a map."""
        if user_input is not None:
            return self.async_create_entry(data=user_input[CONF_AREA])
        latitude, longitude, radius = observation_area(self.hass, self.config_entry)
        area = {
            CONF_LATITUDE: latitude,
            CONF_LONGITUDE: longitude,
            CONF_RADIUS: radius,
        }
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, {CONF_AREA: area}
            ),
        )


class IdokepStationFlow(ConfigSubentryFlow):
    """Add the weather station of an Időkép user, or change its place in the order."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Ask for the user name and check that it has a station."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user = name_from_input(user_input[CONF_USER])
            try:
                station = await async_get_client(self.hass).get_station(user)
            except IdokepConnectionError:
                errors["base"] = "cannot_connect"
            except IdokepStationNotFoundError:
                errors[CONF_USER] = "station_not_found"
            except IdokepParseError:
                errors["base"] = "cannot_read_data"
            except Exception:  # noqa: BLE001
                LOGGER.exception("Unexpected error while validating station %s", user)
                errors["base"] = "unknown"
            else:
                station_id = station["station_id"]
                if any(
                    subentry.unique_id == station_id
                    for subentry in self._get_entry().subentries.values()
                ):
                    return self.async_abort(reason="already_configured")
                place = station["place"]
                return self.async_create_entry(
                    title=f"{place} ({user})" if place else user,
                    data={CONF_USER: user},
                    unique_id=station_id,
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(STATION_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Set which station is preferred for the common sensors."""
        subentry = self._get_reconfigure_subentry()
        if user_input is not None:
            data = {CONF_USER: subentry.data[CONF_USER]}
            if (priority := user_input.get(CONF_PRIORITY)) is not None:
                data[CONF_PRIORITY] = int(priority)
            return self.async_update_and_abort(self._get_entry(), subentry, data=data)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STATION_ORDER_SCHEMA, subentry.data
            ),
            description_placeholders={"station": subentry.title},
        )
