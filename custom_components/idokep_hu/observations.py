"""Weather observations shown on the Időkép map (idokep.hu/idokep)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from aioidokep import IdokepError, Observation
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE, CONF_RADIUS
from homeassistant.core import callback
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.singleton import singleton
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from homeassistant.util.location import distance

from .client import async_get_client
from .const import (
    DEFAULT_OBSERVATION_RADIUS,
    DOMAIN,
    LOGGER,
    OBSERVATION_UPDATE_INTERVAL,
)
from .errors import update_failed

if TYPE_CHECKING:
    from aioidokep import IdokepClient
    from homeassistant.core import HomeAssistant

    from .data import IdokepConfigEntry
    from .models import NearbyObservation


# The map lists about the last hour. Older items mean that the file is stuck.
_MAX_AGE = dt.timedelta(hours=2)


class IdokepObservationCoordinator(DataUpdateCoordinator[list[Observation]]):
    """
    Fetch the nationwide observations, shared by all config entries.

    It only polls while an entity listens to it.
    """

    def __init__(self, hass: HomeAssistant, client: IdokepClient) -> None:
        """Initialize without downloading anything."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=None,
            name=f"{DOMAIN} observations",
            update_interval=OBSERVATION_UPDATE_INTERVAL,
            always_update=False,
            # In the background, so a slow download can't hold up the startup.
            request_refresh_debouncer=Debouncer(
                hass, LOGGER, cooldown=10, immediate=True, background=True
            ),
        )
        self.client = client
        self.data = []

    async def _async_update_data(self) -> list[Observation]:
        try:
            observations = await self.client.get_observations()
        except IdokepError as err:
            raise update_failed(err) from err
        oldest = dt_util.utcnow() - _MAX_AGE
        return [item for item in observations if item["observed_at"] >= oldest]


@callback
@singleton(f"{DOMAIN}_observations")
def async_get_observation_coordinator(
    hass: HomeAssistant,
) -> IdokepObservationCoordinator:
    """Return the coordinator shared by all config entries."""
    return IdokepObservationCoordinator(hass, async_get_client(hass))


def observation_area(
    hass: HomeAssistant, entry: IdokepConfigEntry
) -> tuple[float, float, float]:
    """Return latitude, longitude and radius (m), by default around the home."""
    return (
        entry.options.get(CONF_LATITUDE, hass.config.latitude),
        entry.options.get(CONF_LONGITUDE, hass.config.longitude),
        entry.options.get(CONF_RADIUS, DEFAULT_OBSERVATION_RADIUS),
    )


def nearby_observations(
    hass: HomeAssistant, entry: IdokepConfigEntry, observations: list[Observation]
) -> list[NearbyObservation]:
    """Return the observations in the entry's area with their distance, sorted."""
    latitude, longitude, radius = observation_area(hass, entry)
    nearby: list[NearbyObservation] = [
        {**item, "distance": round(meters / 1000, 1)}
        for item in observations
        if (
            meters := distance(latitude, longitude, item["latitude"], item["longitude"])
        )
        is not None
        and meters <= radius
    ]
    return sorted(nearby, key=lambda item: item["distance"])
