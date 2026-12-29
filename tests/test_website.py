"""Tests for the files of Időkép's website."""

from __future__ import annotations

import datetime as dt
import json

import pytest
from aioidokep import CONDITIONS, IdokepConnectionError, IdokepParseError
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.idokep_hu.website import (
    async_get_bytes,
    location_page_url,
    parse_observations,
    station_page_url,
)

from .conftest import load_fixture


def test_page_urls() -> None:
    """Names are a single, percent-encoded path segment."""
    assert location_page_url("a/b") == "https://www.idokep.hu/idojaras/a%2Fb"
    assert station_page_url("a/b") == "https://www.idokep.hu/automata/a%2Fb"


async def test_get_bytes(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The website refuses everything that is not a browser."""
    url = "https://www.idokep.hu/x"
    session = async_get_clientsession(hass)
    aioclient_mock.get(url, content=b"x")
    assert await async_get_bytes(session, url) == b"x"
    assert "Mozilla" in aioclient_mock.mock_calls[0][3]["User-Agent"]
    aioclient_mock.clear_requests()
    aioclient_mock.get(url, status=403)
    with pytest.raises(IdokepConnectionError):
        await async_get_bytes(session, url)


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
