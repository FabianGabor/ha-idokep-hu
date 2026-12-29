"""The website of Időkép: links, and the ready-made files of the radar and the map."""

from __future__ import annotations

import datetime as dt
import html as html_lib
import json
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from aioidokep import IdokepParseError, canonical_location, request

if TYPE_CHECKING:
    from collections.abc import Mapping

    import aiohttp

    from .models import Observation

BASE_URL = "https://www.idokep.hu"
# The files are refused without a browser's user agent. The API needs no such thing.
_HEADERS: Mapping[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "hu-HU,hu;q=0.9,en-US;q=0.8,en;q=0.7",
}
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


def location_page_url(location: str) -> str:
    """Return the web page of a location, only for the user to open."""
    return f"{BASE_URL}/idojaras/{quote(canonical_location(location), safe='')}"


def station_page_url(user: str) -> str:
    """Return the web page of a user's weather station."""
    return f"{BASE_URL}/automata/{quote(user, safe='')}"


async def async_get_bytes(session: aiohttp.ClientSession, url: str) -> bytes:
    """Return a binary file or raise IdokepConnectionError."""
    async with request(session, url, headers=_HEADERS) as response:
        return await response.read()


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
