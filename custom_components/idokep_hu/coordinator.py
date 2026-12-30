"""DataUpdateCoordinator for Időkép."""

from __future__ import annotations

import asyncio
import datetime as dt
from typing import TYPE_CHECKING, NoReturn

from aioidokep import (
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepRateLimitError,
    location_matches,
    resolved_location,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_LOCATION,
    DOMAIN,
    FORECAST_REFRESH_INTERVAL,
    FORECAST_RENEWAL_DELAY,
    LOGGER,
    UPDATE_INTERVAL,
)
from .errors import update_failed
from .forecast import ForecastCache
from .models import SavedToday, WeatherData
from .retry import retry_delay

if TYPE_CHECKING:
    from aioidokep import (
        CurrentWeather,
        Forecast,
        IdokepClient,
    )
    from homeassistant.core import HomeAssistant

    from .data import IdokepConfigEntry

_SAVE_DELAY = 1
# The time between two cycles can be slightly shorter than the update interval.
_INTERVAL_TOLERANCE = dt.timedelta(minutes=1)


def location_issue_id(entry_id: str) -> str:
    """Return the repair issue id for a location Időkép does not know."""
    return f"location_not_found_{entry_id}"


def last_forecast_renewal(now: dt.datetime) -> dt.datetime:
    """Return when the API last got a new forecast, once an hour."""
    hour = (now - FORECAST_RENEWAL_DELAY).replace(minute=0, second=0, microsecond=0)
    return hour + FORECAST_RENEWAL_DELAY


def today_store(hass: HomeAssistant, entry_id: str) -> Store[SavedToday]:
    """Return the storage of what Időkép drops during the day."""
    return Store(hass, 1, f"{DOMAIN}.today.{entry_id}")


class IdokepDataUpdateCoordinator(DataUpdateCoordinator[WeatherData]):
    """
    Fetch the weather of one location from the API.

    The current weather (with the alerts) is required and fetched every cycle. The
    forecast is optional: it has its own cadence and keeps its previous data for a
    while if a refresh fails.
    """

    config_entry: IdokepConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: IdokepConfigEntry,
        client: IdokepClient,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {config_entry.data[CONF_LOCATION]}",
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.client = client
        self.forecast = ForecastCache()
        self._store = today_store(hass, config_entry.entry_id)
        self._saved_today: SavedToday | None = None
        self.forecast_retry_after: dt.datetime | None = None
        self.forecast_failed = False
        self.parse_failures = 0
        self._location_error: IdokepLocationNotFoundError | None = None
        self._alerts_missing = False

    @property
    def location(self) -> str:
        """Return the configured location."""
        return str(self.config_entry.data[CONF_LOCATION])

    async def async_restore(self) -> None:
        """Load what was saved earlier today, before the first refresh."""
        try:
            if saved := await self._store.async_load():
                self.forecast.restore_today(saved, self.location, dt_util.utcnow())
                self._saved_today = saved
        # An unreadable file or one of another version must not stop the setup.
        except (
            HomeAssistantError,
            NotImplementedError,
            OSError,
            KeyError,
            TypeError,
            ValueError,
        ) as err:
            LOGGER.warning(
                "Could not load the stored data of today for %s: %s", self.location, err
            )

    def _save_today(self, now: dt.datetime) -> None:
        today = self.forecast.export_today(self.location, now)
        if today is not None and today != self._saved_today:
            self._saved_today = today
            # Written in the background, and at the latest when HA stops.
            self._store.async_delay_save(lambda: today, _SAVE_DELAY)

    def _forecast_is_due(self, now: dt.datetime) -> bool:
        if self.forecast_retry_after is not None and now < self.forecast_retry_after:
            return False
        return (
            self.forecast_failed
            or self._location_error is not None
            or self.forecast.fetched_at is None
            or self.forecast.fetched_at < last_forecast_renewal(now)
            or now - self.forecast.fetched_at
            >= FORECAST_REFRESH_INTERVAL - _INTERVAL_TOLERANCE
        )

    async def _async_fetch_forecast(self) -> Forecast:
        forecast = await self.client.get_forecast(self.location)
        city = forecast["location_name"]
        if not location_matches(self.location, resolved_location(self.location, city)):
            msg = f"Időkép returned {city} instead of {self.location}"
            raise IdokepLocationNotFoundError(msg)
        return forecast

    async def _async_update_forecast(self, now: dt.datetime) -> None:
        """Renew the forecast if it is due; a failure leaves the old one."""
        if not self._forecast_is_due(now):
            return
        try:
            forecast = await self._async_fetch_forecast()
        except IdokepLocationNotFoundError as err:
            self._location_error = err
            return
        except IdokepError as err:
            if isinstance(err, IdokepRateLimitError):
                self.forecast_retry_after = now + (
                    retry_delay(err) or FORECAST_REFRESH_INTERVAL
                )
            self._log_forecast_failure(err)
            return
        self._location_error = None
        self.forecast_retry_after = None
        if missing := self.forecast.store(forecast, now):
            self._log_forecast_failure(f"no {missing} in the response")
        elif self.forecast_failed:
            self.forecast_failed = False
            LOGGER.info("The Időkép forecast for %s is back", self.location)

    async def _async_update_data(self) -> WeatherData:
        """Fetch what is due and merge it."""
        now = dt_util.utcnow()
        # Both finish before anything is raised, so that the new forecast or its
        # Retry-After is not lost when the current weather fails.
        current, unexpected = await asyncio.gather(
            self.client.get_current(self.location),
            self._async_update_forecast(now),
            return_exceptions=True,
        )
        if unexpected is not None:
            raise unexpected
        if isinstance(current, BaseException):
            self._raise_failure(current)
        if self._location_error is not None:
            # The current weather has no name to check, so it may be wrong as well,
            # until a forecast proves the location.
            self._raise_failure(self._location_error)
        self.parse_failures = 0
        ir.async_delete_issue(
            self.hass, DOMAIN, location_issue_id(self.config_entry.entry_id)
        )
        data = self._merge(current, now)
        self._save_today(now)
        return data

    def _raise_failure(self, err: BaseException) -> NoReturn:
        if not isinstance(err, IdokepError):
            raise err
        if isinstance(err, IdokepLocationNotFoundError):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                location_issue_id(self.config_entry.entry_id),
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="location_not_found",
                translation_placeholders={"location": self.location},
            )
        elif isinstance(err, IdokepParseError):
            self.parse_failures += 1
        raise update_failed(err, self.location) from err

    def _log_forecast_failure(self, reason: BaseException | str) -> None:
        if not self.forecast_failed:
            self.forecast_failed = True
            LOGGER.warning(
                "Could not update the Időkép forecast for %s, keeping previous data: "
                "%s",
                self.location,
                reason,
            )

    def _log_missing_alerts(self, *, missing: bool) -> None:
        if missing and not self._alerts_missing:
            LOGGER.warning("The alerts of Időkép for %s are missing", self.location)
        elif self._alerts_missing and not missing:
            LOGGER.info("The alerts of Időkép for %s are back", self.location)
        self._alerts_missing = missing

    def _merge(self, current: CurrentWeather, now: dt.datetime) -> WeatherData:
        data: WeatherData = {
            "temperature": current["temperature"],
            "condition": current["condition"],
            "condition_hu": current["condition_hu"],
        }
        self._log_missing_alerts(missing=current["alerts"] is None)
        if current["alerts"] is not None:
            data["alerts"] = current["alerts"]
        self.forecast.add_to(data, now)
        return data
