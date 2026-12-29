"""Typed weather data shared by the parsers, the coordinator and the entities."""

from __future__ import annotations

from typing import TYPE_CHECKING, NotRequired, TypedDict

if TYPE_CHECKING:
    import datetime as dt


class HourlyForecast(TypedDict):
    """Forecast of one hour."""

    datetime: str
    temperature: float | None
    condition: str | None
    precipitation_probability: int | None
    wind_speed: int | None
    wind_bearing: int | None


class DailyForecast(TypedDict):
    """Forecast of one day; the datetime is the date in Hungary."""

    datetime: str
    temperature: float | None
    templow: float | None
    condition: str | None


class DailyWarning(TypedDict):
    """A phenomenon expected on a day, e.g. fog or a cold front."""

    date: str
    type: str
    description: str


class SunTimes(TypedDict):
    """Sunrise and sunset of a day."""

    sunrise: dt.datetime | None
    sunset: dt.datetime | None


class AlertLevels(TypedDict):
    """Levels of an alert type; None is unknown, "none" is no alert."""

    level: str | None
    now: str | None
    today: str | None


class LevelAlert(TypedDict):
    """An active alert without its level."""

    type: str
    description: str
    # Always None since the API is the source; kept because dashboards may read it.
    icon_url: str | None


class Alert(LevelAlert):
    """An active alert."""

    level: str


class Alerts(TypedDict):
    """Everything the API tells about the alerts."""

    alert_levels: dict[str, AlertLevels]
    alerts: list[Alert]
    # The sentence of Időkép about all alerts together.
    alert_text: str | None
    # False if a level is missing or unreadable, so "no alert" can't be claimed.
    alerts_complete: bool


class CurrentWeather(TypedDict):
    """Response of /current_weather/."""

    temperature: float
    condition: str | None
    condition_hu: str | None
    alerts: Alerts | None


class Forecast(TypedDict):
    """Response of /weather/; an empty list means that the part is missing."""

    location_name: str
    short_forecast: str | None
    hourly_forecast: list[HourlyForecast]
    daily_forecast: list[DailyForecast]
    daily_warnings: list[DailyWarning]
    # By date (ISO).
    sun_times: dict[str, SunTimes]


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


class StationIdentity(TypedDict):
    """Identity of a weather station."""

    station_id: str
    place: str


class StationData(TypedDict):
    """Measurements of a weather station."""

    measured_at: dt.datetime | None
    measurements: dict[str, float]
    times: dict[str, dt.datetime]


class Station(StationIdentity, StationData):
    """Response of /station_measurements/."""
