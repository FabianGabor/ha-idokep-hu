"""The API client that everything in the integration shares."""

from __future__ import annotations

from typing import TYPE_CHECKING

from aioidokep import IdokepClient
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.singleton import singleton

from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


@callback
@singleton(f"{DOMAIN}_client")
def async_get_client(hass: HomeAssistant) -> IdokepClient:
    """Return the client with the shared session of Home Assistant."""
    return IdokepClient(async_get_clientsession(hass))
