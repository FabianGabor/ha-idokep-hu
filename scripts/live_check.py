"""Ask the live services of Időkép for a few places and fail if data is missing."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import sys
from typing import TYPE_CHECKING, Any

import aiohttp
from aioidokep import IdokepClient, IdokepError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioidokep import CurrentWeather, Forecast

PLACES = ("Budapest", "Győr", "Nyíregyháza")
MIN_HOURS = 24
MIN_DAYS = 10
MIN_IMAGE_SIZE = 10_000
# A short outage of Időkép or of the runner's network is not worth an email.
ATTEMPTS = 3
PAUSE = 60


def current_problems(current: CurrentWeather) -> list[str]:
    """Return what is missing from the current weather."""
    problems = []
    if current["condition"] is None:
        problems.append("no current condition")
    alerts = current["alerts"]
    if alerts is None or not alerts["alerts_complete"]:
        problems.append("incomplete alerts")
    return problems


def forecast_problems(forecast: Forecast, now: dt.datetime) -> list[str]:
    """Return what is missing from the forecast or out of date."""
    problems = []
    hours = [
        hour
        for hour in forecast["hourly_forecast"]
        if hour["temperature"] is not None and hour["condition"] is not None
    ]
    if len(hours) < MIN_HOURS:
        problems.append(f"only {len(hours)} complete hours")
    if hours and not dt.timedelta(hours=-3) <= hours[0]["datetime"] - now <= (
        dt.timedelta(hours=3)
    ):
        problems.append(f"the hourly forecast begins at {hours[0]['datetime']}")
    days = [
        day
        for day in forecast["daily_forecast"]
        if day["temperature"] is not None and day["templow"] is not None
    ]
    if len(days) < MIN_DAYS:
        problems.append(f"only {len(days)} complete days")
    return problems


async def _attempt(
    name: str, check: Callable[[], Awaitable[list[str]]], pause: float = PAUSE
) -> list[str]:
    problems: list[str] = []
    for attempt in range(ATTEMPTS):
        if attempt:
            await asyncio.sleep(pause)
        try:
            problems = await check()
        except IdokepError as err:
            problems = [f"{type(err).__name__}: {err}"]
        if not problems:
            print(f"{name}: ok")
            break
    return [f"{name}: {problem}" for problem in problems]


async def check_all(client: Any, pause: float = PAUSE) -> list[str]:
    """Return every problem of the places, the map and the radar."""

    async def current(place: str) -> list[str]:
        return current_problems(await client.get_current(place))

    async def forecast(place: str) -> list[str]:
        return forecast_problems(
            await client.get_forecast(place), dt.datetime.now(dt.UTC)
        )

    async def observations() -> list[str]:
        return [] if await client.get_observations() else ["no observations"]

    async def radar() -> list[str]:
        image = await client.get_radar_image()
        usable = image.startswith(b"\xff\xd8") and len(image) >= MIN_IMAGE_SIZE
        return [] if usable else [f"unusable image of {len(image)} bytes"]

    problems: list[str] = []
    for place in PLACES:
        problems += await _attempt(f"{place} now", lambda p=place: current(p), pause)
        problems += await _attempt(
            f"{place} forecast", lambda p=place: forecast(p), pause
        )
    problems += await _attempt("observations", observations, pause)
    problems += await _attempt("radar", radar, pause)
    return problems


async def main() -> int:
    """Run the checks; GitHub shows the problems as errors."""
    logging.basicConfig(format="%(levelname)s %(message)s")
    timeout = aiohttp.ClientTimeout(total=60)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        problems = await check_all(IdokepClient(session))
    for problem in problems:
        print(f"::error::{problem}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
