"""Typed data of the coordinators."""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

if TYPE_CHECKING:
    import datetime as dt

    from aioidokep import Alerts, DailyForecast, DailyWarning, HourlyForecast


class WeatherData(TypedDict):
    """Data of the coordinator; keys without usable data are left out."""

    temperature: float
    condition: str | None
    condition_hu: str | None
    short_forecast: NotRequired[str | None]
    sunrise: NotRequired[dt.datetime | None]
    sunset: NotRequired[dt.datetime | None]
    hourly_forecast: NotRequired[list[HourlyForecast]]
    daily_forecast: NotRequired[list[DailyForecast]]
    daily_warnings: NotRequired[list[DailyWarning]]
    daily_warnings_from: NotRequired[str]
    alerts: NotRequired[Alerts]


class Observation(TypedDict):
    """An observation of the Időkép map."""

    observer: str
    latitude: float
    longitude: float
    observed_at: dt.datetime
    place: str
    description: str
    temperature: float | None
    icon_url: str | None


class NearbyObservation(Observation):
    """An observation with its distance in km."""

    distance: float
