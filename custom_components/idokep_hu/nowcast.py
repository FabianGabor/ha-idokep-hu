"""Rain expected at a location in the next hour."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aioidokep import IdokepError, RainMinute
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DOMAIN,
    LOGGER,
    NOWCAST_LATITUDES,
    NOWCAST_LONGITUDES,
    NOWCAST_UPDATE_INTERVAL,
)
from .errors import update_failed

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import IdokepDataUpdateCoordinator
    from .data import IdokepConfigEntry


def _is_covered(latitude: float, longitude: float) -> bool:
    (south, north), (west, east) = NOWCAST_LATITUDES, NOWCAST_LONGITUDES
    return south <= latitude <= north and west <= longitude <= east


class IdokepNowcastCoordinator(DataUpdateCoordinator[list[RainMinute]]):
    """
    Fetch the rain of the next hour, only while an entity listens.

    The API takes coordinates, which the forecast of the location brings.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        entry: IdokepConfigEntry,
        weather: IdokepDataUpdateCoordinator,
    ) -> None:
        """Initialize without downloading anything."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} nowcast {weather.location}",
            update_interval=NOWCAST_UPDATE_INTERVAL,
        )
        self.weather = weather

    async def _async_update_data(self) -> list[RainMinute]:
        location = self.weather.location
        if (coordinates := self.weather.forecast.coordinates) is None:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="no_coordinates",
                translation_placeholders={"location": location},
            )
        if not _is_covered(*coordinates):
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="outside_coverage",
                translation_placeholders={"location": location},
            )
        try:
            return await self.weather.client.get_nowcast(*coordinates)
        except IdokepError as err:
            raise update_failed(err, location) from err
