"""Typed data of the coordinators."""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

from aioidokep import Observation

if TYPE_CHECKING:
    import datetime as dt

    from aioidokep import (
        Alerts,
        DailyForecast,
        DailyWarning,
        DayForecast,
        HourlyForecast,
        SunTimes,
    )


class WeatherData(TypedDict):
    """Data of the coordinator; keys without usable data are left out."""

    temperature: float
    condition: str | None
    condition_hu: str | None
    short_forecast: NotRequired[str | None]
    day_forecast: NotRequired[DayForecast | None]
    sunrise: NotRequired[dt.datetime | None]
    sunset: NotRequired[dt.datetime | None]
    sun_times: NotRequired[dict[str, SunTimes]]
    hourly_forecast: NotRequired[list[HourlyForecast]]
    daily_forecast: NotRequired[list[DailyForecast]]
    daily_warnings: NotRequired[list[DailyWarning]]
    daily_warnings_from: NotRequired[str]
    alerts: NotRequired[Alerts]


class NearbyObservation(Observation):
    """An observation with its distance in km."""

    distance: float


class SavedToday(TypedDict):
    """What is known of today, stored to survive a restart."""

    location: str
    day: str
    sun_times: dict[str, str | None] | None
    warnings: list[DailyWarning] | None
