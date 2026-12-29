"""Async HTTP client for Időkép (no Home Assistant imports)."""

from __future__ import annotations

import datetime as dt
import math
from contextlib import asynccontextmanager
from email.utils import parsedate_to_datetime
from enum import StrEnum
from typing import TYPE_CHECKING
from urllib.parse import quote

import aiohttp
from yarl import URL

from .parser import BASE_URL, STATION_FIELDS, canonical_location

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Mapping

API_URL = "https://androidapi.idokep.hu/api"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20, connect=10)
HTTP_TOO_MANY_REQUESTS = 429

# The files of the website (radar image, map data) are refused without a browser's
# user agent. The API needs no such thing: it gets that of Home Assistant.
_WEBSITE_HEADERS: Mapping[str, str] = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Language": "hu-HU,hu;q=0.9,en-US;q=0.8,en;q=0.7",
}


class Page(StrEnum):
    """Responses of the API of Időkép's Android app (value is the path segment)."""

    CURRENT = "current_weather"
    FORECAST = "weather"


class IdokepApiClientError(Exception):
    """Base error for the Időkép client."""


class IdokepApiClientCommunicationError(IdokepApiClientError):
    """Időkép could not be reached or returned an HTTP error."""


class IdokepApiClientRateLimitError(IdokepApiClientCommunicationError):
    """Időkép asked us to slow down (HTTP 429)."""

    def __init__(self, retry_after: float | None) -> None:
        """Initialize with the server provided Retry-After (seconds)."""
        super().__init__(f"Rate limited by idokep.hu (retry after {retry_after}s)")
        self.retry_after = retry_after


def page_url(page: Page, location: str) -> str:
    """Build the API URL for a location (percent-encoded canonical name)."""
    return f"{API_URL}/{page}/{quote(canonical_location(location), safe='')}/"


def location_page_url(location: str) -> str:
    """Return the web page of a location, only for the user to open."""
    return f"{BASE_URL}/idojaras/{quote(canonical_location(location), safe='')}"


def station_page_url(user: str) -> str:
    """Return the web page of a user's weather station."""
    return f"{BASE_URL}/automata/{quote(user, safe='')}"


def _retry_after(headers: Mapping[str, str]) -> float | None:
    value = headers.get("Retry-After", "")
    try:
        delay = float(value)
    except TypeError, ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except TypeError, ValueError, OverflowError:
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=dt.UTC)
        delay = (retry_at - dt.datetime.now(dt.UTC)).total_seconds()
    if not math.isfinite(delay):
        return None
    return max(delay, 0.0)


@asynccontextmanager
async def _get(
    session: aiohttp.ClientSession,
    url: str | URL,
    name: str,
    headers: Mapping[str, str] | None = None,
) -> AsyncGenerator[aiohttp.ClientResponse]:
    """Request a URL and map every failure to an IdokepApiClientError."""
    try:
        async with session.get(
            url, headers=headers, timeout=REQUEST_TIMEOUT
        ) as response:
            if response.status == HTTP_TOO_MANY_REQUESTS:
                raise IdokepApiClientRateLimitError(_retry_after(response.headers))
            response.raise_for_status()
            yield response
    except TimeoutError as err:
        msg = f"Timeout fetching {url}"
        raise IdokepApiClientCommunicationError(msg) from err
    except UnicodeDecodeError as err:
        msg = f"Invalid text encoding in the {name} response"
        raise IdokepApiClientCommunicationError(msg) from err
    except aiohttp.ClientError as err:
        msg = f"Error fetching {url}: {err}"
        raise IdokepApiClientCommunicationError(msg) from err


async def async_get_bytes(session: aiohttp.ClientSession, url: str) -> bytes:
    """Return a binary file or raise IdokepApiClientCommunicationError."""
    async with _get(session, url, "file", _WEBSITE_HEADERS) as response:
        return await response.read()


async def async_get_station(session: aiohttp.ClientSession, user: str) -> str:
    """Return the measurements of a user's station in the last day (JSON)."""
    # The API really expects the parameters without a question mark.
    url = (
        f"{API_URL}/station_measurements/"
        f"&user={quote(user, safe='')}&fields={','.join(STATION_FIELDS)}"
    )
    # Already encoded: yarl would turn an escaped "&" of the name into a separator.
    async with _get(session, URL(url, encoded=True), "station") as response:
        return await response.text()


class IdokepApiClient:
    """Fetch the API responses of a location using a shared aiohttp session."""

    def __init__(self, session: aiohttp.ClientSession, location: str) -> None:
        """Initialize the client for one location."""
        self._session = session
        self.location = location

    async def async_get_page(self, page: Page) -> str:
        """Return the text of a response or raise IdokepApiClientCommunicationError."""
        async with _get(self._session, page_url(page, self.location), page) as response:
            return await response.text()
