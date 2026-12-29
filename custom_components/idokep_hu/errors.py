"""Translated errors of the coordinators."""

from __future__ import annotations

from aioidokep import (
    IdokepConnectionError,
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepRateLimitError,
    IdokepStationNotFoundError,
)
from homeassistant.helpers.update_coordinator import UpdateFailed

from .const import DOMAIN
from .retry import retry_after

try:  # Added in Home Assistant 2026.12
    from homeassistant.helpers.update_coordinator import (  # type: ignore[attr-defined]
        UpdateFailedUnreachable,
    )
except ImportError:  # pragma: no cover - depends on the installed HA version
    UpdateFailedUnreachable = UpdateFailed


def update_failed(err: IdokepError, name: str | None = None) -> UpdateFailed:
    """
    Return the error a coordinator raises when Időkép gave no usable answer.

    The name is that of the location or station; the map covers the whole country and
    has its own texts.
    """
    prefix = "map_" if name is None else ""
    placeholders = {} if name is None else {"location": name}
    if isinstance(err, IdokepRateLimitError):
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key=f"{prefix}rate_limited",
            translation_placeholders=placeholders,
            retry_after=retry_after(err),
        )
    if isinstance(err, IdokepConnectionError):
        unreachable: UpdateFailed = UpdateFailedUnreachable(
            translation_domain=DOMAIN,
            translation_key=f"{prefix}cannot_connect",
            translation_placeholders={**placeholders, "error": str(err)},
        )
        return unreachable
    if isinstance(err, IdokepLocationNotFoundError):
        key = "wrong_location"
    elif isinstance(err, IdokepStationNotFoundError):
        key = "station_not_found"
    else:
        key = f"{prefix}parse_error"
    return UpdateFailed(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders,
    )
