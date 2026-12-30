"""Tests for the daily check of the live services."""

from __future__ import annotations

import datetime as dt
import importlib.util
from pathlib import Path
from typing import Any

from aioidokep import IdokepConnectionError

_SPEC = importlib.util.spec_from_file_location(
    "live_check", Path(__file__).parents[1] / "scripts" / "live_check.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
live_check = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(live_check)


def _current() -> dict[str, Any]:
    return {"condition": "sunny", "alerts": {"alerts_complete": True}}


def _forecast(begin: dt.datetime) -> dict[str, Any]:
    return {
        "hourly_forecast": [
            {
                "datetime": begin + dt.timedelta(hours=hour),
                "temperature": 1,
                "condition": "sunny",
            }
            for hour in range(30)
        ],
        "daily_forecast": [{"temperature": 3, "templow": 0}] * 20,
    }


class _Client:
    def __init__(self) -> None:
        self.calls = 0
        self.failures = 0
        self.image = b"\xff\xd8" + bytes(live_check.MIN_IMAGE_SIZE)
        self.observations: list[str] = ["one"]

    async def get_current(self, _place: str) -> dict[str, Any]:
        self.calls += 1
        if self.calls <= self.failures:
            msg = "no answer"
            raise IdokepConnectionError(msg)
        return _current()

    async def get_forecast(self, _place: str) -> dict[str, Any]:
        return _forecast(dt.datetime.now(dt.UTC))

    async def get_observations(self) -> list[str]:
        return self.observations

    async def get_radar_image(self) -> bytes:
        return self.image


def test_complete_data_has_no_problems() -> None:
    """Complete data passes."""
    now = dt.datetime.now(dt.UTC)
    assert live_check.current_problems(_current()) == []
    assert live_check.forecast_problems(_forecast(now), now) == []


def test_missing_and_stale_data() -> None:
    """Missing and old data are named."""
    now = dt.datetime.now(dt.UTC)
    assert live_check.current_problems({"condition": None, "alerts": None}) == [
        "no current condition",
        "incomplete alerts",
    ]
    empty = {"hourly_forecast": [], "daily_forecast": []}
    assert live_check.forecast_problems(empty, now) == [
        "only 0 complete hours",
        "only 0 complete days",
    ]
    stale = _forecast(now - dt.timedelta(hours=5))
    assert "begins at" in live_check.forecast_problems(stale, now)[0]


async def test_a_short_outage_is_not_a_problem() -> None:
    """A later attempt that succeeds counts."""
    client = _Client()
    client.failures = live_check.ATTEMPTS - 1
    assert await live_check.check_all(client, pause=0) == []


async def test_lasting_problems_are_reported() -> None:
    """Problems that stay are reported."""
    client = _Client()
    client.failures = live_check.ATTEMPTS
    client.observations = []
    client.image = b"<html>"
    assert await live_check.check_all(client, pause=0) == [
        "Budapest now: IdokepConnectionError: no answer",
        "observations: no observations",
        "radar: unusable image of 6 bytes",
    ]
