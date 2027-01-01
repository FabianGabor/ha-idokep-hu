"""Custom types for Időkép."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry

if TYPE_CHECKING:
    from .coordinator import IdokepDataUpdateCoordinator
    from .nowcast import IdokepNowcastCoordinator
    from .stations import IdokepStationCoordinator


@dataclass(slots=True)
class IdokepData:
    """Runtime data for an Időkép config entry."""

    coordinator: IdokepDataUpdateCoordinator
    stations: dict[str, IdokepStationCoordinator]
    nowcast: IdokepNowcastCoordinator


type IdokepConfigEntry = ConfigEntry[IdokepData]
