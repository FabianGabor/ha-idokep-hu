"""Diagnostics support for Időkép."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from aioidokep import ALERT_LEVELS

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from datetime import datetime

    from homeassistant.core import HomeAssistant

    from .data import IdokepConfigEntry

_FORECAST_SAMPLE = 3


def _sample(items: Sequence[Mapping[str, object]]) -> dict[str, object]:
    return {"count": len(items), "first": items[:_FORECAST_SAMPLE]}


def _iso(time: datetime | None) -> str | None:
    return None if time is None else time.isoformat()


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,  # noqa: ARG001
    entry: IdokepConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a config entry (no credentials are stored)."""
    coordinator = entry.runtime_data.coordinator
    current = coordinator.data
    data: dict[str, object] = {
        "temperature": current["temperature"],
        "condition": current["condition"],
    }
    if (hours := current.get("hourly_forecast")) is not None:
        data["hourly_forecast"] = _sample(hours)
    if (days := current.get("daily_forecast")) is not None:
        data["daily_forecast"] = _sample(days)
    if (alerts := current.get("alerts")) is not None:
        data["alert_counts_by_level"] = {
            level: sum(alert["level"] == level for alert in alerts["alerts"])
            for level in ALERT_LEVELS
        }
        data["alert_levels"] = alerts["alert_levels"]
        data["alerts_complete"] = alerts["alerts_complete"]
    return {
        "entry": {"entry_id": entry.entry_id},
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": type(coordinator.last_exception).__name__
            if coordinator.last_exception
            else None,
            "update_interval": str(coordinator.update_interval),
            "parse_failures": coordinator.parse_failures,
            "forecast_failed": coordinator.forecast_failed,
            "forecast_retry_after": _iso(coordinator.forecast_retry_after),
            "forecast_fetched_at": _iso(coordinator.forecast.fetched_at),
        },
        "stations": [
            {
                "last_update_success": station.last_update_success,
                "measurements": sorted(station.data["measurements"]),
            }
            for station in entry.runtime_data.stations.values()
        ],
        "data": data,
    }
