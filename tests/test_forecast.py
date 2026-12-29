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
