"""Tests for the pure parsers."""

from __future__ import annotations

import datetime as dt
import json
import logging

import pytest

from custom_components.idokep_hu import parser
from custom_components.idokep_hu.parser import (
    CONDITIONS,
    IdokepLocationNotFoundError,
    IdokepParseError,
    canonical_location,
    location_matches,
    map_condition,
    parse_current,
    parse_forecast,
    parse_observations,
    resolved_location,
)

from .conftest import change, load_fixture


def _forecast(**changes: object) -> str:
    return change(load_fixture("forecast_budapest.json"), **changes)


def test_parse_current_fixture() -> None:
    """The code of the sky becomes the text of Időkép and a condition."""
    current = parse_current(load_fixture("current_budapest.json"))
    assert current["temperature"] == 7
    assert current["condition"] == "cloudy"
    assert current["condition_hu"] == "Erősen felhős"


@pytest.mark.parametrize(
    ("sky", "condition", "text"),
    [
        ("010", "sunny", "Derült"),
        ("310", "sunny", "Derült"),
        ("002", "sunny", "Derült"),
        ("300", "fog", "Köd"),
        ("390", "lightning-rainy", "Zivatar"),
        ("052", "snowy-rainy", "Ónos eső"),
        ("777", None, None),
        ("", None, None),
        (None, None, None),
        (10, None, None),
    ],
)
def test_sky_codes(sky: object, condition: str | None, text: str | None) -> None:
    """Night codes mean the same as by day; other codes are not guessed."""
    current = parse_current(json.dumps({"sky": sky, "temp": "-3"}))
    assert current["temperature"] == -3
    assert (current["condition"], current["condition_hu"]) == (condition, text)


def test_unknown_sky_is_logged_once(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The code is needed for extending the table."""
    monkeypatch.setattr(parser, "_unknown_skies", set())
    for _ in range(2):
        parse_current('{"sky": "888", "temp": 1}')
    assert caplog.text.count("Unknown Időkép sky code '888'") == 1


def test_every_sky_has_a_condition() -> None:
    """The table only contains texts that map to a condition."""
    assert all(map_condition(title) for title in parser.SKY_TITLES.values())


@pytest.mark.parametrize(
    ("temp", "expected"), [(9.0, 9), ("9.0", 9), (-0.5, -0.5), ("0", 0)]
)
def test_parse_decimal_temperature(temp: object, expected: float) -> None:
    """A decimal number must not make everything unavailable."""
    assert parse_current(json.dumps({"temp": temp}))["temperature"] == expected


@pytest.mark.parametrize("temp", [None, "", "x", True, 99, "-61", "nan", 10**400])
def test_parse_current_without_temperature(temp: object) -> None:
    """A missing or implausible temperature is an error."""
    with pytest.raises(IdokepParseError, match="temperature"):
        parse_current(json.dumps({"sky": "010", "temp": temp}))


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("<html>", "not valid JSON"),
        ("", "not valid JSON"),
        ("[]", "not an object"),
        ('{"error": "karbantartás"}', "karbantartás"),
    ],
)
def test_parse_invalid_response(content: str, message: str) -> None:
    """Errors come with HTTP 200."""
    for parse in (parse_current, parse_forecast):
        with pytest.raises(IdokepParseError, match=message) as error:
            parse(content)
        assert not isinstance(error.value, IdokepLocationNotFoundError)


@pytest.mark.parametrize("message", ["Nincs ilyen város!", "Nincs ilyen varos!"])
def test_unknown_location(message: str) -> None:
    """The two endpoints spell the error differently."""
    with pytest.raises(IdokepLocationNotFoundError):
        parse_current(json.dumps({"error": {"message": message}}))


def test_parse_forecast_fixture() -> None:
    """Hours, days, phenomena and sun times are read from one response."""
    forecast = parse_forecast(load_fixture("forecast_budapest.json"))
    assert forecast["location_name"] == "Budapest"
    assert forecast["short_forecast"] == "Melegfronti tünetek jelentkezhetnek"
    assert forecast["hourly_forecast"][1] == {
        "datetime": "2026-12-18T18:00:00+01:00",
        "temperature": 7,
        "condition": "cloudy",
        "precipitation_probability": 0,
        "wind_speed": 13,
        "wind_bearing": 190,
    }
    days = [day["datetime"] for day in forecast["daily_forecast"]]
    assert (days[0], days[-1], len(days)) == ("2026-12-18", "2027-01-07", 21)
    assert forecast["daily_forecast"][3] == {
        "datetime": "2026-12-21",
        "temperature": 11,
        "templow": 10,
        "condition": "rainy",
    }
    assert forecast["daily_warnings"][3] == {
        "date": "2026-12-21",
        "type": "cold_front",
        "description": "Hidegfront",
    }
    sun = forecast["sun_times"]["2026-12-18"]
    assert sun["sunset"].isoformat() == "2026-12-18T15:53:00+01:00"


def test_parse_forecast_skips_bad_values() -> None:
    """A bad value is left out, an item without a time as well."""
    hours = [
        "x",
        {"temp": "5"},
        {"time": "9" * 30, "temp": "5"},
        {
            "time": 1797609600,
            "temp": "ötven",
            "sky": "888",
            "rain_percentage": "101",
            "wind_speed": "301",
            "wind_direction": "361",
        },
        {
            "time": "1797613200",
            "sky": "030",
            "rain_percentage": 0,
            "wind_speed": "0",
            "wind_direction": "360",
        },
    ]
    forecast = parse_forecast(
        _forecast(next_hours=hours, next_days=None, forecast_text=None)
    )
    bad, calm = forecast["hourly_forecast"]
    assert set(bad.values()) == {"2026-12-18T17:00:00+01:00", None}
    assert calm == {
        "datetime": "2026-12-18T18:00:00+01:00",
        "temperature": None,
        "condition": "cloudy",
        "precipitation_probability": 0,
        "wind_speed": 0,
        "wind_bearing": 0,
    }
    assert forecast["daily_forecast"] == []
    assert forecast["short_forecast"] is None


def test_parse_forecast_repeated_hour() -> None:
    """The hour repeated when summer time ends is a different time."""
    hours = [{"time": 1792886400 + 3600 * n, "temp": n} for n in range(2)]
    forecast = parse_forecast(_forecast(next_hours=hours))["hourly_forecast"]
    assert [hour["datetime"] for hour in forecast] == [
        "2026-10-25T02:00:00+02:00",
        "2026-10-25T02:00:00+01:00",
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"next_hours": [], "next_days": {}},
        {"next_hours": None, "next_days": [{"day": "1"}]},
        {"today": None},
        {"today": {"city": " "}},
    ],
)
def test_parse_forecast_invalid(changes: dict) -> None:
    """Without a forecast or the name of the place nothing is used."""
    with pytest.raises(IdokepParseError):
        parse_forecast(_forecast(**changes))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hidegfront erős széllel", "cold_front"),
        ("Melegfront", "warm_front"),
        ("Szeles nap", "wind"),
        ("Intenzív havazás", "snow"),
        ("Köd", "fog"),
        ("Homokvihar?", "storm"),
        ("Ismeretlen", "general"),
    ],
)
def test_warning_types(text: str, expected: str) -> None:
    """Phenomena are typed by their Hungarian text."""
    days = [{"time": "1797548400", "warn_text": f" {text} "}]
    [warning] = parse_forecast(_forecast(next_days=days))["daily_warnings"]
    assert warning == {"date": "2026-12-18", "type": expected, "description": text}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Napos", "sunny"),
        ("  Erősen   felhős ", "cloudy"),
        ("ZÁPOR", "rainy"),
        ("", None),
        (None, None),
    ],
)
def test_map_condition(text: str | None, expected: str | None) -> None:
    """Hungarian texts map case and whitespace insensitively."""
    assert map_condition(text) == expected


def test_map_condition_unknown_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    """Unknown conditions return None and are only logged once."""
    parser._unknown_conditions.discard("ufo")
    with caplog.at_level(logging.WARNING):
        assert map_condition("UFO") is None
        assert map_condition("ufo") is None
    assert caplog.text.count("Unknown Időkép weather condition") == 1


def test_condition_map_values_are_valid() -> None:
    """Every mapped condition is a valid Home Assistant weather condition."""
    from homeassistant.components import weather  # noqa: PLC0415

    valid = {
        value
        for name, value in vars(weather).items()
        if name.startswith("ATTR_CONDITION_") and name != "ATTR_CONDITION_CLASS"
    }
    assert len(valid) > 10
    assert set(CONDITIONS) <= valid


@pytest.mark.parametrize(
    ("requested", "resolved", "expected"),
    [
        ("Budapest", "Budapest", True),
        ("pecs", "Pécs", True),
        ("Budapest XI. kerület", "Budapest XI. ker", True),
        ("Budapest XI. ker", "Budapest XII. ker", False),
        ("Budapest XI. kerület", "Budapest", False),
        ("Budapest", "Budapest XI. ker", False),
        ("Budapest 24. kerület", "Budapest", False),
        ("Budapest Nemletezo", "Budapest", False),
        ("Budapest", None, False),
        ("Bud", "Budapest", False),
        ("Gyor", "Budapest", False),
        ("   ", "Budapest", False),
    ],
)
def test_location_matches(
    requested: str, resolved: str | None, *, expected: bool
) -> None:
    """Different spellings match, different places don't."""
    assert location_matches(requested, resolved) is expected


@pytest.mark.parametrize(
    ("requested", "city", "expected"),
    [
        ("pecs", "Pécs", "Pécs"),
        ("XI. kerület", "Budapest", "Budapest XI. ker"),
        ("Budapest XI. ker", "Szeged", "Szeged"),
        ("Budapest 24. kerület", "Budapest", "Budapest"),
        ("Budapest", "Budapest", "Budapest"),
        ("Bugac", "Budapest", "Budapest"),
    ],
)
def test_resolved_location(requested: str, city: str, expected: str) -> None:
    """Only the districts are known under another name than the city."""
    assert resolved_location(requested, city) == expected


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Budapest XI. ker", "Budapest XI. ker"),
        ("budapest xi kerület", "Budapest XI. ker"),
        ("Budapest, XI. Ker.", "Budapest XI. ker"),
        ("Budapest 11.kerulet", "Budapest XI. ker"),
        ("XXIII. kerület", "Budapest XXIII. ker"),
        ("Budapest 1. kerület", "Budapest I. ker"),
        ("Budapest 0. kerület", "Budapest 0. kerület"),
        ("Budapest 24. kerület", "Budapest 24. kerület"),
        ("Budapest IIX. kerület", "Budapest IIX. kerület"),
        ("Budapest", "Budapest"),
        (" Kerkakutas ", "Kerkakutas"),
    ],
)
def test_canonical_location(location: str, expected: str) -> None:
    """Every spelling of a Budapest district maps to the name Időkép resolves."""
    assert canonical_location(location) == expected


def test_parse_observations() -> None:
    """Observations keep the place and the weather, not the photo."""
    budapest, szolnok, szeged = parse_observations(
        load_fixture("observations.json").encode()
    )
    assert budapest["place"] == "Budapest XII.ker - Krisztinaváros"
    assert budapest["description"] == "gyengén felhős"
    assert budapest["temperature"] is None
    assert budapest["observed_at"] == dt.datetime.fromtimestamp(1797610000, dt.UTC)
    assert budapest["icon_url"].endswith("/assets/forecastIcons/321.svg")
    assert szolnok["description"] == "borult"
    assert szolnok["temperature"] == 4.8
    # The clear night icon only exists as a map icon.
    assert szeged["icon_url"].endswith("/images/idokep/ikon58/002.png")


def test_parse_observations_skips_unreadable_items() -> None:
    """One bad item does not hide the others."""
    items = json.loads(load_fixture("observations.json"))
    items[0]["tip"] = "borult"
    del items[1]["eszaki"]
    items[2]["ikon"] = "../x"
    items.append({**items[2], "eszaki": 200})
    result = parse_observations(json.dumps(items).encode())
    assert [item["place"] for item in result] == ["Szeged"]
    assert result[0]["icon_url"] is None


@pytest.mark.parametrize("content", [b"<html>", b"{}", b'[{"tip": "x"}]'])
def test_parse_observations_invalid(content: bytes) -> None:
    """Unusable data is an error, not an empty map."""
    with pytest.raises(IdokepParseError):
        parse_observations(content)


def _alerts(now: object, today: object, text: object = "") -> str:
    return json.dumps({"temp": 1, "alert": {"now": now, "today": today, "text": text}})


def _levels(content: str) -> dict:
    return parse_current(content)["alerts"]["alert_levels"]


def test_parse_alert_levels_fixture() -> None:
    """All types are read; those listed only for today have no current level."""
    levels = _levels(load_fixture("current_budapest.json"))
    assert set(levels) == set(parser.API_ALERT_TYPES.values())
    assert levels["fog"] == {"level": "yellow", "now": None, "today": "yellow"}
    assert levels["wind"] == {"level": "none", "now": "none", "today": "none"}


@pytest.mark.parametrize(
    ("now", "today", "expected"),
    [
        (1, 3, {"level": "red", "now": "yellow", "today": "red"}),
        (2, 0, {"level": "orange", "now": "orange", "today": "none"}),
        ("1", "2", {"level": "orange", "now": "yellow", "today": "orange"}),
        # Unreadable levels must not look like "no alert".
        (0, 4, {"level": None, "now": "none", "today": None}),
        (0, None, {"level": None, "now": "none", "today": None}),
        (2, "magas", {"level": "orange", "now": "orange", "today": None}),
        (-1, 0, {"level": None, "now": None, "today": "none"}),
        (4, 0, {"level": None, "now": None, "today": "none"}),
        (True, 1, {"level": "yellow", "now": None, "today": "yellow"}),
        (1.5, 1, {"level": "yellow", "now": None, "today": "yellow"}),
    ],
)
def test_parse_alert_levels_combines_periods(
    now: object, today: object, expected: dict
) -> None:
    """The higher level counts; unreadable levels are unknown."""
    content = _alerts(
        [{"type": "szel", "level": now}], [{"type": "szel", "level": today}]
    )
    assert _levels(content) == {"wind": expected}


@pytest.mark.parametrize("now", [None, [], [{"type": "ho", "level": 0}]])
def test_parse_alert_levels_without_current_level(now: object) -> None:
    """Only types that never have a current level are "none" without it."""
    today = [{"type": "szel", "level": 0}, {"type": "kod", "level": 0}]
    levels = _levels(_alerts(now, today))
    assert levels["wind"]["level"] is None
    assert levels["fog"]["level"] == "none"


def test_parse_alert_levels_skips_odd_entries(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Odd entries are skipped, unknown types are logged once, duplicates merged."""
    monkeypatch.setattr(parser, "_unknown_alert_types", set())
    content = _alerts(
        None,
        [
            "x",
            {"level": 1},
            {"type": ["szel"], "level": 1},
            {"type": "homokvihar", "level": 3},
            {"type": "homokvihar", "level": 3},
            {"type": "eso", "level": 2},
            {"type": "eso", "level": 1},
        ],
    )
    alerts = parse_current(content)["alerts"]
    assert alerts["alert_levels"] == {
        "rain": {"level": "orange", "now": None, "today": "orange"}
    }
    # An alert of an unknown type is still an alert.
    assert [(a["level"], a["type"], a["description"]) for a in alerts["alerts"]] == [
        ("red", "general", "Piros figyelmeztetés"),
        ("orange", "rain", "Narancs figyelmeztetés: eső"),
    ]
    assert not alerts["alerts_complete"]
    assert caplog.text.count("homokvihar") == 1


def test_alert_does_not_make_a_missing_level_known() -> None:
    """The current level may be higher than the known one of the day."""
    today = [{"type": code, "level": 0} for code in parser.API_ALERT_TYPES]
    now = today[:5]
    windy = [*today, {"type": "szel", "level": 1}]
    without_wind = [item for item in now if item["type"] != "szel"]
    assert parse_current(_alerts(now, windy))["alerts"]["alerts_complete"]
    assert not parse_current(_alerts(without_wind, windy))["alerts"]["alerts_complete"]


def test_alert_text_describes_a_single_alert() -> None:
    """The sentence of Időkép is about all alerts, so it is only used for one."""
    today = [{"type": code, "level": 0} for code in parser.API_ALERT_TYPES]
    now = today[:5]
    calm = parse_current(_alerts(now, today, " "))["alerts"]
    assert calm["alerts"] == []
    assert calm["alert_text"] is None
    assert calm["alerts_complete"]

    # The same type now and today is one alert.
    windy = [{"type": "szel", "level": 2}]
    one = parse_current(_alerts(now + windy, today + windy, "Vihar  jön"))["alerts"]
    assert [a["description"] for a in one["alerts"]] == ["Vihar jön"]
    unnamed = parse_current(_alerts(now + windy, today, None))["alerts"]
    assert [a["description"] for a in unnamed["alerts"]] == [
        "Narancs figyelmeztetés: szél"
    ]


@pytest.mark.parametrize(
    "alert",
    [None, [], {}, {"now": [], "today": []}, {"today": [{"type": "szel"}]}],
)
def test_parse_current_without_alerts(alert: object) -> None:
    """Without any usable level the alerts are missing, not calm."""
    assert parse_current(json.dumps({"temp": 1, "alert": alert}))["alerts"] is None
