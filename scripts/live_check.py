"""Ask the live services of Időkép for many places and fail if data is missing."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import sys
from functools import partial
from typing import TYPE_CHECKING, Any

import aiohttp
from aioidokep import IdokepClient, IdokepError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from aioidokep import CurrentWeather, Forecast

# The county seats, and districts from different parts of Budapest, which Időkép
# knows only in this spelling.
PLACES = (
    "Budapest",
    "Békéscsaba",
    "Debrecen",
    "Eger",
    "Győr",
    "Kaposvár",
    "Kecskemét",
    "Miskolc",
    "Nyíregyháza",
    "Pécs",
    "Salgótarján",
    "Szeged",
    "Székesfehérvár",
    "Szekszárd",
    "Szolnok",
    "Szombathely",
    "Tatabánya",
    "Veszprém",
    "Zalaegerszeg",
    "Budapest III. ker",
    "Budapest XII. ker",
    "Budapest XVII. ker",
    "Budapest XXI. ker",
)
MIN_HOURS = 24
MIN_DAYS = 10
MIN_IMAGE_SIZE = 10_000
# A short outage of Időkép or of the runner's network is not worth an email.
ATTEMPTS = 3
PAUSE = 60
# Few at a time to be gentle, but timeouts must not add up to that of the workflow.
MAX_PARALLEL = 4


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


async def _run(check: Callable[[], Awaitable[list[str]]]) -> list[str]:
    try:
        return await check()
    except IdokepError as err:
        return [f"{type(err).__name__}: {err}"]


async def _run_all(
    checks: dict[str, Callable[[], Awaitable[list[str]]]], pause: float
) -> list[str]:
    """Run the checks and repeat the failed ones together after a pause."""
    limit = asyncio.Semaphore(MAX_PARALLEL)

    async def limited(name: str) -> list[str]:
        async with limit:
            return await _run(checks[name])

    failed: dict[str, list[str]] = {name: [] for name in checks}
    for attempt in range(ATTEMPTS):
        if attempt:
            await asyncio.sleep(pause)
        names = list(failed)
        results = await asyncio.gather(*(limited(name) for name in names))
        failed = {}
        for name, problems in zip(names, results, strict=True):
            if problems:
                failed[name] = problems
            else:
                print(f"{name}: ok")
        if not failed:
            break
    return [
        f"{name}: {problem}"
        for name, problems in failed.items()
        for problem in problems
    ]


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

    checks: dict[str, Callable[[], Awaitable[list[str]]]] = {}
    for place in PLACES:
        checks[f"{place} now"] = partial(current, place)
        checks[f"{place} forecast"] = partial(forecast, place)
    checks["observations"] = observations
    checks["radar"] = radar
    return await _run_all(checks, pause)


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
