"""
Pure parsers for the JSON API of Időkép's Android app and the map data.

This module has no Home Assistant imports so it can be tested in isolation and
executed in an executor thread.
"""

from __future__ import annotations

import datetime as dt
import html as html_lib
import json
import re
import unicodedata
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from .const import LOGGER

if TYPE_CHECKING:
    from .models import (
        Alert,
        AlertLevels,
        Alerts,
        CurrentWeather,
        DailyForecast,
        DailyWarning,
        Forecast,
        HourlyForecast,
        Observation,
        Station,
        SunTimes,
    )

BUDAPEST_TZ = ZoneInfo("Europe/Budapest")
BASE_URL = "https://www.idokep.hu"


class IdokepParseError(Exception):
    """Raised when a response does not contain the expected data."""


class IdokepLocationNotFoundError(IdokepParseError):
    """Raised when Időkép does not know the location."""


class IdokepStationNotFoundError(IdokepParseError):
    """Raised when the user has no weather station."""


CONDITION_MAP: dict[str, str] = {
    "napos": "sunny",
    "derült": "sunny",
    "borult": "cloudy",
    "erősen felhős": "cloudy",
    "közepesen felhős": "partlycloudy",
    "gyengén felhős": "partlycloudy",
    "száraz zivatar": "lightning",
    "villámlás": "lightning",
    "zivatar": "lightning-rainy",
    "zápor": "rainy",
    "szitálás": "rainy",
    "gyenge eső": "rainy",
    "eső": "rainy",
    "eső viharos széllel": "rainy",
    "köd": "fog",
    "ködös": "fog",
    "ködszitálás": "fog",
    "párás": "fog",
    "pára": "fog",
    "porvihar": "exceptional",
    "erős eső": "pouring",
    "intenzív eső": "pouring",
    "jégeső": "hail",
    "havazás": "snowy",
    "intenzív havazás": "snowy",
    "hószállingózás": "snowy",
    "hófúvás": "snowy",
    "hófúvás havazással": "snowy",
    "hózápor": "snowy",
    "hózivatar": "snowy",
    "havas eső": "snowy-rainy",
    "fagyott eső": "snowy-rainy",
    "ónos eső": "snowy-rainy",
    "szeles": "windy",
}
# The weather of the icon codes, copied from the script of Időkép's own map
# (idokepterkep.min.js, 2026-12-29). The current weather of the API is only a code.
# Nothing here is a guess: a code that Időkép doesn't list stays unknown.
SKY_TITLES: dict[str, str] = {
    "010": "derült",
    "011": "pára",
    "021": "gyengén felhős",
    "022": "közepesen felhős",
    "023": "erősen felhős",
    "030": "borult",
    "040": "ködszitálás",
    "041": "szitálás",
    "042": "gyenge eső",
    "043": "eső",
    "044": "intenzív eső",
    "050": "havas eső",
    "051": "havas eső",
    "052": "ónos eső",
    "053": "fagyott eső",
    "061": "hószállingózás",
    "062": "havazás",
    "063": "intenzív havazás",
    "064": "hófúvás",
    "065": "hófúvás",
    "080": "zápor",
    "081": "zápor",
    "082": "hózápor",
    "083": "hózápor",
    "088": "jégeső",
    "090": "zivatar",
    "091": "zivatar",
    "092": "száraz zivatar",
    "093": "jégeső",
    "095": "hózivatar",
    "099": "jégeső",
    "100": "köd",
    "101": "porvihar",
}
# Night icons and their daytime pairs, from the same script. It has no pair for 002,
# which the map's observations call "derült".
_NIGHT_SKIES: dict[str, str] = {
    "002": "010",
    "300": "100",
    "310": "010",
    "311": "011",
    "321": "021",
    "322": "022",
    "323": "023",
    "330": "030",
    "340": "040",
    "341": "041",
    "342": "042",
    "343": "043",
    "351": "051",
    "352": "052",
    "361": "061",
    "362": "062",
    "363": "063",
    "364": "064",
    "365": "065",
    "381": "081",
    "383": "083",
    "388": "088",
    "390": "090",
    "392": "092",
    "395": "095",
    "399": "099",
}
SKY_TITLES |= {night: SKY_TITLES[day] for night, day in _NIGHT_SKIES.items()}
CONDITIONS: tuple[str, ...] = tuple(sorted(set(CONDITION_MAP.values())))

ALERT_LEVELS: tuple[str, ...] = ("yellow", "orange", "red")
ALERT_TYPE_MAP: dict[str, str] = {
    "ónos eső": "freezing_rain",
    "ónosesőre": "freezing_rain",
    "vihar": "storm",
    "zivatar": "thunderstorm",
    "szél": "wind",
    "hó": "snow",
    "havazás": "snow",
    "eső": "rain",
    "köd": "fog",
    "hőség": "heat",
    "hideg": "cold",
    "fagy": "frost",
}
# Checked before ALERT_TYPE_MAP: "Hidegfront erős széllel" is a front, not wind.
_DAILY_WARNING_TYPES: tuple[tuple[str, str], ...] = (
    ("hidegfront", "cold_front"),
    ("melegfront", "warm_front"),
    ("szeles", "wind"),
    ("havazás", "snow"),
)
# Alert types of the API and their English names (the levels are 0-3).
API_ALERT_TYPES: dict[str, str] = {
    "zivatar": "thunderstorm",
    "szel": "wind",
    "eso": "rain",
    "onoseso": "freezing_rain",
    "hofuvas": "blowing_snow",
    "ho": "snow",
    "kod": "fog",
    "fagy": "frost",
    "meleg": "heat",
}
# Időkép lists the other types only for the day.
_CURRENT_ALERT_TYPES = frozenset(
    {"thunderstorm", "wind", "rain", "freezing_rain", "blowing_snow"}
)
API_ALERT_LEVELS: tuple[str, ...] = ("none", *ALERT_LEVELS)
# For describing one of several alerts, because Időkép has one sentence for all.
_ALERT_LEVEL_NAMES = ("", "Sárga", "Narancs", "Piros")
_ALERT_NAMES: dict[str, str] = {
    "thunderstorm": "zivatar",
    "wind": "szél",
    "rain": "eső",
    "freezing_rain": "ónos eső",
    "blowing_snow": "hófúvás",
    "snow": "havazás",
    "fog": "köd",
    "frost": "fagy",
    "heat": "hőség",
}
# Station fields of the API: our name and the plausible range. The units are °C, hPa,
# degrees, m/s, %, mm/h and mm.
STATION_FIELDS: dict[str, tuple[str, float, float]] = {
    "hom": ("temperature", -60, 60),
    "p": ("pressure", 850, 1100),
    "szelirany": ("wind_bearing", 0, 360),
    "szelero": ("wind_speed", 0, 120),
    "szellokes": ("wind_gust", 0, 120),
    "rh": ("humidity", 0, 100),
    "csap1": ("precipitation_intensity", 0, 1000),
    "csap24": ("precipitation_24h", 0, 1000),
}
# Plausible limit of the hourly forecast in km/h.
_MAX_WIND_SPEED = 300
_MAX_BEARING = 360
_MAX_PERCENT = 100
# Plausible limit of a temperature in °C, in both directions.
_MAX_TEMPERATURE = 60
# Older measurements are not current any more; stations report every few minutes.
MAX_MEASUREMENT_AGE = dt.timedelta(hours=1)
_MAX_CLOCK_DRIFT = dt.timedelta(minutes=10)
_BUDAPEST_DISTRICTS: tuple[str, ...] = (
    *("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"),
    *("XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII"),
    "XXIII",
)
_BUDAPEST_DISTRICT_RE = re.compile(
    r"(?:budapest,? )?(\d{1,2}|[ivx]+)(?:\. ?| )ker(?:\.|ulet)?"
)
_OBSERVATION_RE = re.compile(
    r"(?P<description>[^<]*?)(?:,\s*(?P<temperature>-?\d+(?:[.,]\d+)?)\s*°C)?"
    r"\s*<br>(?P<place>[^<]+),\s*\d{1,2}:\d{2}\b"
)
_ICON_RE = re.compile(r"\d{3}")
# Map icon codes without a forecast icon: clear night and night fog only exist as map
# icons, the others look like a neighbouring code.
_MAP_ONLY_ICONS = frozenset({"002", "300"})
_ICON_ALIASES: dict[str, str] = {
    "044": "043",
    "050": "051",
    "080": "081",
    "082": "083",
    "091": "090",
    "093": "088",
    "364": "064",
}

_unknown_conditions: set[str] = set()
_unknown_alert_types: set[str] = set()
_unknown_skies: set[str] = set()


def map_condition(text: str | None) -> str | None:
    """Map an Időkép (Hungarian) condition text to a Home Assistant condition."""
    if not text:
        return None
    key = " ".join(text.split()).lower()
    if (condition := CONDITION_MAP.get(key)) is not None:
        return condition
    if key not in _unknown_conditions:
        _unknown_conditions.add(key)
        LOGGER.warning(
            "Unknown Időkép weather condition %r, please report it at "
            "https://github.com/FabianGabor/ha-idokep-hu/issues",
            text,
        )
    return None


def _fold(text: str) -> str:
    """Return the text without accents, case and repeated whitespace."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


def canonical_location(text: str) -> str:
    """
    Return the place name in the form Időkép resolves.

    Budapest districts have their own data, but only under "Budapest XI. ker"; any
    other spelling (e.g. "Budapest XI. kerület") is unknown.
    """
    if match := _BUDAPEST_DISTRICT_RE.fullmatch(_fold(text)):
        number = match.group(1).upper()
        if number.isdecimal() and 1 <= int(number) <= len(_BUDAPEST_DISTRICTS):
            number = _BUDAPEST_DISTRICTS[int(number) - 1]
        if number in _BUDAPEST_DISTRICTS:
            return f"Budapest {number}. ker"
    return text.strip()


def normalize_location(text: str) -> str:
    """Normalize a place name for comparison."""
    return _fold(canonical_location(text))


def location_matches(requested: str, resolved: str | None) -> bool:
    """Return True if both names mean the same place."""
    req = normalize_location(requested)
    return bool(req and resolved and req == normalize_location(resolved))


def resolved_location(requested: str, city: str) -> str:
    """
    Return the name of the place the API served for the request.

    For a district the API returns the district's own data, but "Budapest" as its
    name. That is not a fallback: an unknown place is an error in the API.
    """
    canonical = canonical_location(requested)
    districts = {f"Budapest {number}. ker" for number in _BUDAPEST_DISTRICTS}
    if canonical in districts and _fold(city) == "budapest":
        return canonical
    return city


def _warning_type(description: str) -> str:
    lowered = description.lower()
    for hungarian, english in _DAILY_WARNING_TYPES:
        if hungarian in lowered:
            return english
    return _alert_type(description)


def _alert_type(description: str) -> str:
    lowered = description.lower()
    for hungarian, english in ALERT_TYPE_MAP.items():
        if hungarian in lowered:
            return english
    return "general"


def _parse_api(content: str) -> dict[str, Any]:
    """Return the JSON object of an API response; errors come with HTTP 200."""
    try:
        payload = json.loads(content)
    except ValueError as err:
        msg = "The API response is not valid JSON"
        raise IdokepParseError(msg) from err
    if not isinstance(payload, dict):
        msg = "The API response is not an object"
        raise IdokepParseError(msg)
    if (error := payload.get("error")) is not None:
        message = error.get("message") if isinstance(error, dict) else error
        msg = f"The API returned an error: {message}"
        # "Nincs ilyen város!", also without accents.
        if _fold(str(message)).startswith("nincs ilyen varos"):
            raise IdokepLocationNotFoundError(msg)
        raise IdokepParseError(msg)
    return payload


def _int_value(value: Any) -> int | None:
    """Return an integer the API sent as a number or as a string."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _int_between(value: Any, low: int, high: int) -> int | None:
    number = _int_value(value)
    return number if number is not None and low <= number <= high else None


def _temperature(value: Any) -> float | None:
    """Return a temperature; they are whole numbers, but nothing guarantees that."""
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        number = float(value)
    except ValueError, OverflowError:
        return None
    # NaN and the infinities are never in the range.
    if not -_MAX_TEMPERATURE <= number <= _MAX_TEMPERATURE:
        return None
    return int(number) if number.is_integer() else number


def _text_value(value: Any) -> str | None:
    """Return a text with single spaces, None if there is none."""
    return (" ".join(value.split()) or None) if isinstance(value, str) else None


def _api_time(value: Any) -> dt.datetime | None:
    """Return a Unix time of the API in Hungarian time."""
    if (timestamp := _int_value(value)) is None:
        return None
    try:
        return dt.datetime.fromtimestamp(timestamp, BUDAPEST_TZ)
    except OverflowError, OSError, ValueError:
        return None


def _api_items(value: Any) -> list[dict[str, Any]]:
    """Return the objects of a list; anything else is left out."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _sky_title(item: dict[str, Any]) -> str | None:
    """Return the weather in the words of Időkép, None for an unknown code."""
    if title := _text_value(item.get("sky_title")):
        return title
    if not (code := str(item.get("sky") or "").strip()):
        return None
    if (title := SKY_TITLES.get(code)) is None and code not in _unknown_skies:
        _unknown_skies.add(code)
        LOGGER.warning(
            "Unknown Időkép sky code %r, please report it at "
            "https://github.com/FabianGabor/ha-idokep-hu/issues",
            code,
        )
    return title


def _alert_code(entry: Any) -> str | None:
    """Return the type of an alert as the API calls it, None if unreadable."""
    code = entry.get("type") if isinstance(entry, dict) else None
    if not isinstance(code, str):
        return None
    if code not in API_ALERT_TYPES and code not in _unknown_alert_types:
        _unknown_alert_types.add(code)
        LOGGER.warning(
            "Unknown Időkép alert type %r, please report it at "
            "https://github.com/FabianGabor/ha-idokep-hu/issues",
            code,
        )
    return code


def _expected_periods(alert_type: str) -> set[str]:
    """Return the periods for which Időkép gives the level of a type."""
    return {"now", "today"} if alert_type in _CURRENT_ALERT_TYPES else {"today"}


def _combined_alert_level(alert_type: str, periods: dict[str, int]) -> AlertLevels:
    names = {period: API_ALERT_LEVELS[level] for period, level in periods.items()}
    highest = max(periods.values())
    return {
        "level": API_ALERT_LEVELS[highest]
        if highest or _expected_periods(alert_type) <= set(names)
        else None,
        "now": names.get("now"),
        "today": names.get("today"),
    }


def _active_alerts(levels: dict[str, int], text: str | None) -> list[Alert]:
    """Return the alerts by the level of each type code, the most severe first."""
    active = sorted(
        ((code, level) for code, level in levels.items() if level),
        key=lambda item: -item[1],
    )
    alerts: list[Alert] = []
    for code, level in active:
        alert_type = API_ALERT_TYPES.get(code, "general")
        description = f"{_ALERT_LEVEL_NAMES[level]} figyelmeztetés"
        if name := _ALERT_NAMES.get(alert_type):
            description += f": {name}"
        if text and len(active) == 1:
            description = text
        alerts.append(
            {
                "level": API_ALERT_LEVELS[level],
                "type": alert_type,
                "description": description,
                "icon_url": None,
            }
        )
    return alerts


def _parse_alerts(alert: Any) -> Alerts | None:
    """
    Return the alerts of the API, None if there is nothing usable.

    Every type has a "now" and a "today" level. Időkép lists some types only for
    today; a level that is missing or unreadable is None, never "none". The overall
    level is the higher one, and only "none" if every expected level is known.
    """
    if not isinstance(alert, dict):
        return None
    periods: dict[str, dict[str, int]] = {}
    complete = True
    for period in ("now", "today"):
        entries = alert.get(period)
        for entry in entries if isinstance(entries, list) else []:
            code = _alert_code(entry)
            level = _int_between(entry.get("level"), 0, 3) if code else None
            if code is None or level is None:
                complete = False
                continue
            known = periods.setdefault(code, {})
            known[period] = max(level, known.get(period, 0))
    levels = {
        alert_type: _combined_alert_level(alert_type, periods[code])
        for code, alert_type in API_ALERT_TYPES.items()
        if code in periods
    }
    if not periods:
        return None
    text = _text_value(alert.get("text"))
    return {
        "alert_levels": levels,
        "alerts": _active_alerts(
            {code: max(known.values()) for code, known in periods.items()}, text
        ),
        "alert_text": text,
        "alerts_complete": complete
        and all(
            _expected_periods(alert_type) <= set(periods.get(code, ()))
            for code, alert_type in API_ALERT_TYPES.items()
        ),
    }


def parse_current(content: str) -> CurrentWeather:
    """Parse the current weather and the alerts (/current_weather/<location>/)."""
    payload = _parse_api(content)
    if (temperature := _temperature(payload.get("temp"))) is None:
        msg = "No current temperature found in the API response"
        raise IdokepParseError(msg)
    title = _sky_title(payload)
    return {
        "temperature": temperature,
        "condition": map_condition(title),
        # Written like on the website.
        "condition_hu": title[:1].upper() + title[1:] if title else None,
        "alerts": _parse_alerts(payload.get("alert")),
    }


def _parse_hour(item: dict[str, Any]) -> HourlyForecast | None:
    if (time := _api_time(item.get("time"))) is None:
        return None
    bearing = _int_between(item.get("wind_direction"), 0, _MAX_BEARING)
    return {
        "datetime": time.isoformat(),
        "temperature": _temperature(item.get("temp")),
        "condition": map_condition(_sky_title(item)),
        "precipitation_probability": _int_between(
            item.get("rain_percentage"), 0, _MAX_PERCENT
        ),
        # The API names no unit; it is km/h, see the project memory. Its "rain" is
        # not used, because it contradicts the weather of the same hour.
        "wind_speed": _int_between(item.get("wind_speed"), 0, _MAX_WIND_SPEED),
        "wind_bearing": None if bearing is None else bearing % _MAX_BEARING,
    }


def parse_forecast(content: str) -> Forecast:
    """Parse the hourly and the daily forecast (/weather/<location>/)."""
    payload = _parse_api(content)
    today = payload.get("today")
    location = _text_value(today.get("city")) if isinstance(today, dict) else None
    if location is None:
        msg = "No location found in the API response"
        raise IdokepParseError(msg)
    hourly = [
        hour
        for item in _api_items(payload.get("next_hours"))
        if (hour := _parse_hour(item)) is not None
    ]
    daily: list[DailyForecast] = []
    warnings: list[DailyWarning] = []
    sun_times: dict[str, SunTimes] = {}
    for item in _api_items(payload.get("next_days")):
        if (time := _api_time(item.get("time"))) is None:
            continue
        day = time.date().isoformat()
        daily.append(
            {
                "datetime": day,
                "temperature": _temperature(item.get("temp_max")),
                "templow": _temperature(item.get("temp_min")),
                "condition": map_condition(_sky_title(item)),
            }
        )
        sun_times[day] = {
            "sunrise": _api_time(item.get("sunrise")),
            "sunset": _api_time(item.get("sunset")),
        }
        if text := _text_value(item.get("warn_text")):
            warnings.append(
                {"date": day, "type": _warning_type(text), "description": text}
            )
    if not hourly and not daily:
        msg = "No forecast found in the API response"
        raise IdokepParseError(msg)
    text = payload.get("forecast_text")
    return {
        "location_name": location,
        "short_forecast": _text_value(text.get("front"))
        if isinstance(text, dict)
        else None,
        "hourly_forecast": hourly,
        "daily_forecast": daily,
        "daily_warnings": warnings,
        "sun_times": sun_times,
    }


def _observation_icon(code: str) -> str | None:
    if not _ICON_RE.fullmatch(code):
        return None
    if code in _MAP_ONLY_ICONS:
        return f"{BASE_URL}/images/idokep/ikon58/{code}.png"
    return f"{BASE_URL}/assets/forecastIcons/{_ICON_ALIASES.get(code, code)}.svg"


def _parse_observation(item: dict[str, Any]) -> Observation | None:
    match = _OBSERVATION_RE.match(html_lib.unescape(str(item["tip"])))
    if match is None:
        return None
    latitude, longitude = float(item["eszaki"]), float(item["keleti"])
    if not (abs(latitude) <= 90 and abs(longitude) <= 180):  # noqa: PLR2004
        return None
    description = match["description"].strip()
    temperature = match["temperature"]
    return {
        # Only used to recognize the next observation of the same observer.
        "observer": str(item["user"]),
        "latitude": latitude,
        "longitude": longitude,
        "observed_at": dt.datetime.fromtimestamp(int(item["time"]), dt.UTC),
        "place": match["place"].strip(),
        "description": description,
        "temperature": float(temperature.replace(",", ".")) if temperature else None,
        "icon_url": _observation_icon(str(item.get("ikon"))),
    }


def parse_observations(content: bytes) -> list[Observation]:
    """Parse the observations of the Időkép map, skipping unreadable ones."""
    msg = "No observations found in the map data"
    try:
        items = json.loads(content)
    except ValueError as err:
        raise IdokepParseError(msg) from err
    if not isinstance(items, list):
        raise IdokepParseError(msg)
    observations: list[Observation] = []
    for item in items:
        try:
            observation = _parse_observation(item)
        except KeyError, TypeError, ValueError, OverflowError, OSError:
            continue
        if observation is not None:
            observations.append(observation)
    if items and not observations:
        raise IdokepParseError(msg)
    return observations


def _measured_at(record: Any, now: dt.datetime) -> dt.datetime | None:
    """Return the time of a station record, None if it has no believable one."""
    timestamp = (
        _int_value(record.get("timestamp")) if isinstance(record, dict) else None
    )
    if timestamp is None:
        return None
    try:
        measured_at = dt.datetime.fromtimestamp(timestamp, dt.UTC)
    except OverflowError, OSError, ValueError:
        return None
    return measured_at if measured_at <= now + _MAX_CLOCK_DRIFT else None


def _measurement(value: Any, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    # NaN and the infinities are never in the range.
    return value if low <= value <= high else None


def parse_station(content: str, now: dt.datetime | None = None) -> Station:
    """
    Parse a user's weather station (/station_measurements/).

    A record may lack some values, so the newest one of each field is returned
    unless it is too old. "measured_at" is the time of the newest record of any age.
    """
    payload = _parse_api(content)
    station_id = payload.get("id")
    if not isinstance(station_id, int | str) or not (text := str(station_id).strip()):
        msg = "The user has no weather station"
        raise IdokepStationNotFoundError(msg)
    records = payload.get("data")
    if not isinstance(records, list):
        msg = "No measurements found in the API response"
        raise IdokepParseError(msg)
    current = now or dt.datetime.now(dt.UTC)
    dated = sorted(
        (
            (measured_at, record)
            for record in records
            if (measured_at := _measured_at(record, current)) is not None
        ),
        key=lambda item: item[0],
    )
    measurements: dict[str, float] = {}
    times: dict[str, dt.datetime] = {}
    for measured_at, record in dated:
        if current - measured_at > MAX_MEASUREMENT_AGE:
            continue
        for field, (name, low, high) in STATION_FIELDS.items():
            if (value := _measurement(record.get(field), low, high)) is not None:
                measurements[name] = value
                times[name] = measured_at
    place = payload.get("helyseg")
    return {
        "station_id": text,
        "place": place.strip() if isinstance(place, str) else "",
        "measured_at": dated[-1][0] if dated else None,
        "measurements": measurements,
        "times": times,
    }
