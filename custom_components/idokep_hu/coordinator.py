"""DataUpdateCoordinator for Időkép."""

from __future__ import annotations

import asyncio
import datetime as dt
import math
from typing import TYPE_CHECKING, NoReturn

from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    IdokepApiClientCommunicationError,
    IdokepApiClientError,
    IdokepApiClientRateLimitError,
    Page,
)
from .const import (
    CONF_LOCATION,
    DAILY_MAX_AGE,
    DOMAIN,
    FORECAST_REFRESH_INTERVAL,
    HOURLY_MAX_AGE,
    LOGGER,
    UPDATE_INTERVAL,
)
from .models import WeatherData
from .parser import (
    BUDAPEST_TZ,
    IdokepLocationNotFoundError,
    IdokepParseError,
    location_matches,
    parse_current,
    parse_forecast,
    resolved_location,
)

try:  # Added in Home Assistant 2026.12
    from homeassistant.helpers.update_coordinator import (  # type: ignore[attr-defined]
        UpdateFailedUnreachable,
    )
except ImportError:  # pragma: no cover - depends on the installed HA version
    UpdateFailedUnreachable = UpdateFailed

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import HomeAssistant

    from .api import IdokepApiClient
    from .data import IdokepConfigEntry
    from .models import CurrentWeather, DailyWarning, Forecast, SunTimes

# The time between two cycles can be slightly shorter than the update interval.
_INTERVAL_TOLERANCE = dt.timedelta(minutes=1)
_MAX_RETRY_AFTER = dt.timedelta(days=7)


def _bounded_retry_after(value: float | None) -> float | None:
    """Return a finite, non-negative retry delay with a safe upper bound."""
    if value is None or not math.isfinite(value):
        return None
    return min(max(value, 0.0), _MAX_RETRY_AFTER.total_seconds())


def _is_fresh(
    fetched_at: dt.datetime | None, max_age: dt.timedelta, now: dt.datetime
) -> bool:
    return fetched_at is not None and now - fetched_at <= max_age


def location_issue_id(entry_id: str) -> str:
    """Return the repair issue id for a location Időkép does not know."""
    return f"location_not_found_{entry_id}"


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
        client: IdokepApiClient,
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
        self.forecast: Forecast | None = None
        self.forecast_fetched_at: dt.datetime | None = None
        # When the parts of the forecast were last present in a response.
        self.hourly_fetched_at: dt.datetime | None = None
        self.daily_fetched_at: dt.datetime | None = None
        self.forecast_retry_after: dt.datetime | None = None
        self.forecast_failed = False
        self.parse_failures = 0
        self._location_error: IdokepLocationNotFoundError | None = None
        self._alerts_missing = False
        self._last_warnings: list[DailyWarning] = []
        self._last_warnings_from: str | None = None
        self._last_sun_times: tuple[str, SunTimes] | None = None

    @property
    def location(self) -> str:
        """Return the configured location."""
        return str(self.config_entry.data[CONF_LOCATION])

    def _forecast_is_due(self, now: dt.datetime) -> bool:
        if self.forecast_retry_after is not None and now < self.forecast_retry_after:
            return False
        return (
            self.forecast_failed
            or self._location_error is not None
            or self.forecast_fetched_at is None
            or now - self.forecast_fetched_at
            >= FORECAST_REFRESH_INTERVAL - _INTERVAL_TOLERANCE
        )

    async def _async_fetch[T](self, page: Page, parse: Callable[[str], T]) -> T:
        content = await self.client.async_get_page(page)
        try:
            return await self.hass.async_add_executor_job(parse, content)
        except IdokepParseError:
            raise
        except Exception as err:
            # Unexpected content makes the parser fail in unforeseen ways.
            msg = f"Unexpected {page} content: {err!r}"
            raise IdokepParseError(msg) from err

    async def _async_fetch_forecast(self) -> Forecast:
        forecast = await self._async_fetch(Page.FORECAST, parse_forecast)
        city = forecast["location_name"]
        if not location_matches(self.location, resolved_location(self.location, city)):
            msg = f"Időkép returned {city} instead of {self.location}"
            raise IdokepLocationNotFoundError(msg)
        return forecast

    async def _async_update_data(self) -> WeatherData:
        """Fetch what is due and merge it."""
        now = dt_util.utcnow()
        due = self._forecast_is_due(now)
        current, forecast = await asyncio.gather(
            self._async_fetch(Page.CURRENT, parse_current),
            self._async_fetch_forecast() if due else asyncio.sleep(0),
            return_exceptions=True,
        )
        if isinstance(forecast, IdokepLocationNotFoundError):
            self._location_error = forecast
        elif forecast is not None:
            # Before anything is raised, so that a Retry-After is not forgotten.
            self._store_forecast(forecast, now)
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
        return self._merge(current, now)

    def _raise_failure(self, err: BaseException) -> NoReturn:
        placeholders = {"location": self.location}
        if isinstance(err, IdokepApiClientRateLimitError):
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                translation_placeholders=placeholders,
                retry_after=_bounded_retry_after(err.retry_after),
            ) from err
        if isinstance(err, IdokepApiClientCommunicationError):
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={**placeholders, "error": str(err)},
            ) from err
        if isinstance(err, IdokepLocationNotFoundError):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                location_issue_id(self.config_entry.entry_id),
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="location_not_found",
                translation_placeholders=placeholders,
            )
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="wrong_location",
                translation_placeholders=placeholders,
            ) from err
        if isinstance(err, IdokepParseError):
            self.parse_failures += 1
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="parse_error",
                translation_placeholders=placeholders,
            ) from err
        raise err

    def _store_forecast(
        self, result: Forecast | BaseException, now: dt.datetime
    ) -> None:
        if not isinstance(result, BaseException):
            self._location_error = None
            missing = self._store_parts(result, now)
            self.forecast_fetched_at = now
            self.forecast_retry_after = None
            if missing:
                self._log_forecast_failure(f"no {missing} in the response")
            elif self.forecast_failed:
                self.forecast_failed = False
                LOGGER.info("The Időkép forecast for %s is back", self.location)
            return
        if not isinstance(result, IdokepApiClientError | IdokepParseError):
            raise result
        if isinstance(result, IdokepApiClientRateLimitError):
            delay = _bounded_retry_after(result.retry_after)
            self.forecast_retry_after = now + (
                FORECAST_REFRESH_INTERVAL
                if delay is None
                else dt.timedelta(seconds=delay)
            )
        self._log_forecast_failure(result)

    def _store_parts(self, new: Forecast, now: dt.datetime) -> str | None:
        """Store the forecast with the old one of a missing part; return its name."""
        missing = None
        if new["hourly_forecast"]:
            self.hourly_fetched_at = now
        else:
            missing = "hours"
            if self.forecast is not None:
                new["hourly_forecast"] = self.forecast["hourly_forecast"]
        if new["daily_forecast"]:
            self.daily_fetched_at = now
        else:
            missing = "days"
            if self.forecast is not None:
                new["daily_forecast"] = self.forecast["daily_forecast"]
                new["daily_warnings"] = self.forecast["daily_warnings"]
                new["sun_times"] = self.forecast["sun_times"]
        self.forecast = new
        return missing

    def _log_forecast_failure(self, reason: BaseException | str) -> None:
        if not self.forecast_failed:
            self.forecast_failed = True
            LOGGER.warning(
                "Could not update the Időkép forecast for %s, keeping previous data: "
                "%s",
                self.location,
                reason,
            )

    def _keep_todays_warnings(self, data: WeatherData, today: str) -> None:
        """Carry today's warnings over once Időkép drops today in the evening."""
        first_day = data["daily_warnings_from"]
        known_from = self._last_warnings_from
        if first_day > today and known_from is not None and known_from <= today:
            data["daily_warnings"] = [
                *(w for w in self._last_warnings if w["date"] == today),
                *data["daily_warnings"],
            ]
            data["daily_warnings_from"] = today
        self._last_warnings = data["daily_warnings"]
        self._last_warnings_from = data["daily_warnings_from"]

    def _todays_sun_times(self, forecast: Forecast, today: str) -> SunTimes | None:
        """Return sunrise and sunset, also after Időkép dropped today."""
        if (times := forecast["sun_times"].get(today)) is not None:
            self._last_sun_times = (today, times)
            return times
        if self._last_sun_times is not None and self._last_sun_times[0] == today:
            return self._last_sun_times[1]
        return None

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
        if (forecast := self.forecast) is None:
            return data
        if _is_fresh(self.forecast_fetched_at, HOURLY_MAX_AGE, now):
            data["short_forecast"] = forecast["short_forecast"]
        if _is_fresh(self.hourly_fetched_at, HOURLY_MAX_AGE, now):
            cutoff = now - dt.timedelta(hours=1)
            data["hourly_forecast"] = [
                item
                for item in forecast["hourly_forecast"]
                if dt.datetime.fromisoformat(item["datetime"]) > cutoff
            ]
        if _is_fresh(self.daily_fetched_at, DAILY_MAX_AGE, now):
            today = now.astimezone(BUDAPEST_TZ).date().isoformat()
            if times := self._todays_sun_times(forecast, today):
                data["sunrise"] = times["sunrise"]
                data["sunset"] = times["sunset"]
            daily = forecast["daily_forecast"]
            data["daily_forecast"] = [
                item for item in daily if item["datetime"] >= today
            ]
            data["daily_warnings"] = forecast["daily_warnings"]
            data["daily_warnings_from"] = daily[0]["datetime"]
            self._keep_todays_warnings(data, today)
        return data
