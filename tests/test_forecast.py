"""Tests for the cached forecast."""

from __future__ import annotations

import copy
import datetime as dt

from aioidokep.weather import parse_forecast

from custom_components.idokep_hu.forecast import ForecastCache

from .conftest import FROZEN_TIME, change, load_fixture

NOW = dt.datetime.fromisoformat(FROZEN_TIME)


def test_missing_parts_come_from_the_old_forecast() -> None:
    """The response itself is not changed."""
    content = load_fixture("forecast_budapest.json")
    cache = ForecastCache()
    assert cache.store(parse_forecast(content), NOW) is None
    later = NOW + dt.timedelta(minutes=30)
    response = parse_forecast(change(content, next_days=[]))
    original = copy.deepcopy(response)
    assert cache.store(response, later) == "days"
    assert response == original
    assert (cache.fetched_at, cache.hourly_fetched_at) == (later, later)
    assert cache.daily_fetched_at == NOW
    data = {}
    cache.add_to(data, later)
    assert data["daily_forecast"]
    assert data["hourly_forecast"]


def test_empty_cache_adds_nothing() -> None:
    """Nothing is claimed before the first forecast."""
    data = {}
    ForecastCache().add_to(data, NOW)
    assert data == {}


def test_nothing_to_save_without_a_forecast() -> None:
    """There is nothing to keep before the first response."""
    assert ForecastCache().export_today("Budapest", NOW) is None


def test_today_round_trip_without_sun_times() -> None:
    """A missing sun time stays missing, the known one comes back."""
    cache = ForecastCache()
    cache.restore_today(
        {
            "location": "Budapest",
            "day": "2026-12-18",
            "sun_times": {"sunrise": None, "sunset": "2026-12-18T15:53:00+01:00"},
            "warnings": None,
        },
        "Budapest",
        NOW,
    )
    assert cache.export_today("Budapest", NOW) == {
        "location": "Budapest",
        "day": "2026-12-18",
        "sun_times": {"sunrise": None, "sunset": "2026-12-18T15:53:00+01:00"},
        "warnings": None,
    }
