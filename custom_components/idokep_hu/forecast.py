"""What is known of the forecast of a location between two downloads."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from aioidokep import BUDAPEST_TZ

from .const import DAILY_MAX_AGE, HOURLY_MAX_AGE

if TYPE_CHECKING:
    from aioidokep import DailyWarning, Forecast, SunTimes

    from .models import SavedToday, WeatherData


def _is_fresh(
    fetched_at: dt.datetime | None, max_age: dt.timedelta, now: dt.datetime
) -> bool:
    return fetched_at is not None and now - fetched_at <= max_age


def _to_text(time: dt.datetime | None) -> str | None:
    return None if time is None else time.isoformat()


def _to_time(text: str | None) -> dt.datetime | None:
    return None if text is None else dt.datetime.fromisoformat(text)


class ForecastCache:
    """
    Keep the last forecast for a while, and what Időkép drops during the day.

    The hours and the days have their own age, because a response may lack either.
    """

    def __init__(self) -> None:
        """Initialize without a forecast."""
        self.fetched_at: dt.datetime | None = None
        # When the parts of the forecast were last present in a response.
        self.hourly_fetched_at: dt.datetime | None = None
        self.daily_fetched_at: dt.datetime | None = None
        self._forecast: Forecast | None = None
        self._last_warnings: list[DailyWarning] = []
        self._last_warnings_from: str | None = None
        self._last_sun_times: tuple[str, SunTimes] | None = None

    def store(self, new: Forecast, now: dt.datetime) -> str | None:
        """Store a response, with the old data of a missing part; return its name."""
        missing = None
        old = self._forecast
        merged = new.copy()
        if new["hourly_forecast"]:
            self.hourly_fetched_at = now
        else:
            missing = "hours"
            if old is not None:
                merged["hourly_forecast"] = old["hourly_forecast"]
        if new["daily_forecast"]:
            self.daily_fetched_at = now
        else:
            missing = "days"
            if old is not None:
                merged["daily_forecast"] = old["daily_forecast"]
                merged["daily_warnings"] = old["daily_warnings"]
                merged["sun_times"] = old["sun_times"]
        self._forecast = merged
        self.fetched_at = now
        return missing

    @property
    def coordinates(self) -> tuple[float, float] | None:
        """Return latitude and longitude of the location; they don't get old."""
        if (forecast := self._forecast) is None:
            return None
        latitude, longitude = forecast["latitude"], forecast["longitude"]
        if latitude is None or longitude is None:
            return None
        return latitude, longitude

    def export_today(self, location: str, now: dt.datetime) -> SavedToday | None:
        """Return what Időkép drops in the evening, to keep it across a restart."""
        today = now.astimezone(BUDAPEST_TZ).date().isoformat()
        sun_times = None
        if self._last_sun_times is not None and self._last_sun_times[0] == today:
            times = self._last_sun_times[1]
            sun_times = {
                "sunrise": _to_text(times["sunrise"]),
                "sunset": _to_text(times["sunset"]),
            }
        warnings = None
        if self._last_warnings_from is not None and self._last_warnings_from <= today:
            warnings = [w for w in self._last_warnings if w["date"] == today]
        if sun_times is None and warnings is None:
            return None
        return {
            "location": location,
            "day": today,
            "sun_times": sun_times,
            "warnings": warnings,
        }

    def restore_today(self, saved: SavedToday, location: str, now: dt.datetime) -> None:
        """Take over what was saved earlier the same day for the same location."""
        today = now.astimezone(BUDAPEST_TZ).date().isoformat()
        if saved["day"] != today or saved["location"] != location:
            return
        if (sun_times := saved["sun_times"]) is not None:
            self._last_sun_times = (
                today,
                {
                    "sunrise": _to_time(sun_times["sunrise"]),
                    "sunset": _to_time(sun_times["sunset"]),
                },
            )
        if (warnings := saved["warnings"]) is not None:
            self._last_warnings, self._last_warnings_from = warnings, today

    def add_to(self, data: WeatherData, now: dt.datetime) -> None:
        """Add the parts that are not too old."""
        if (forecast := self._forecast) is None:
            return
        if _is_fresh(self.fetched_at, HOURLY_MAX_AGE, now):
            data["short_forecast"] = forecast["short_forecast"]
            data["day_forecast"] = forecast["day_forecast"]
        if _is_fresh(self.hourly_fetched_at, HOURLY_MAX_AGE, now):
            cutoff = now - dt.timedelta(hours=1)
            data["hourly_forecast"] = [
                item
                for item in forecast["hourly_forecast"]
                if item["datetime"] > cutoff
            ]
        if _is_fresh(self.daily_fetched_at, DAILY_MAX_AGE, now):
            self._add_days(data, forecast, now)

    def _add_days(
        self, data: WeatherData, forecast: Forecast, now: dt.datetime
    ) -> None:
        today = now.astimezone(BUDAPEST_TZ).date().isoformat()
        data["sun_times"] = forecast["sun_times"]
        if times := self._todays_sun_times(forecast, today):
            data["sunrise"] = times["sunrise"]
            data["sunset"] = times["sunset"]
            data["sun_times"] = {**forecast["sun_times"], today: times}
        days = forecast["daily_forecast"]
        data["daily_forecast"] = [day for day in days if day["datetime"] >= today]
        data["daily_warnings"], data["daily_warnings_from"] = self._keep_warnings(
            forecast["daily_warnings"], days[0]["datetime"], today
        )

    def _keep_warnings(
        self, warnings: list[DailyWarning], first_day: str, today: str
    ) -> tuple[list[DailyWarning], str]:
        """
        Return the warnings and the first day they cover.

        Today's are carried over once Időkép drops today in the evening.
        """
        known_from = self._last_warnings_from
        if first_day > today and known_from is not None and known_from <= today:
            kept = [w for w in self._last_warnings if w["date"] == today]
            warnings, first_day = [*kept, *warnings], today
        self._last_warnings, self._last_warnings_from = warnings, first_day
        return warnings, first_day

    def _todays_sun_times(self, forecast: Forecast, today: str) -> SunTimes | None:
        """Return sunrise and sunset, also after Időkép dropped today."""
        if (times := forecast["sun_times"].get(today)) is not None:
            self._last_sun_times = (today, times)
            return times
        if self._last_sun_times is not None and self._last_sun_times[0] == today:
            return self._last_sun_times[1]
        return None
