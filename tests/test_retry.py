"""Tests for the delay after Időkép limited the requests."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from aioidokep import IdokepRateLimitError
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.idokep_hu.observations import async_get_observation_coordinator
from custom_components.idokep_hu.retry import retry_after, retry_delay

from .conftest import Page

MINIMUM = 5 * 60
MAXIMUM = 24 * 60 * 60


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        (0.0, MINIMUM),
        (-5.0, MINIMUM),
        (MINIMUM - 1, MINIMUM),
        (600.0, 600),
        (MAXIMUM + 1, MAXIMUM),
        (1e18, MAXIMUM),
        (None, None),
        (float("nan"), None),
        (float("inf"), None),
    ],
)
def test_retry_limits(requested: float | None, expected: float | None) -> None:
    """The delay is never uselessly short or endless."""
    err = IdokepRateLimitError(requested)
    assert retry_after(err) == expected
    delay = retry_delay(err)
    assert (delay and delay.total_seconds()) == expected


async def test_no_immediate_retry_of_the_weather(
    hass: HomeAssistant,
    setup_integration: Callable,
    mock_get_page: AsyncMock,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Retry-After: 0 must not start a loop of requests."""
    entry = await setup_integration()
    pages[Page.CURRENT] = IdokepRateLimitError(0)
    await entry.runtime_data.coordinator.async_refresh()
    mock_get_page.reset_mock()
    for _ in range(4):
        freezer.tick(dt.timedelta(minutes=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    mock_get_page.assert_not_called()
    freezer.tick(dt.timedelta(minutes=1, seconds=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    mock_get_page.assert_called()


@pytest.mark.parametrize(("requested", "expected"), [(0, MINIMUM), (1e18, MAXIMUM)])
async def test_observations_use_the_limits(
    hass: HomeAssistant, observations: AsyncMock, requested: float, expected: float
) -> None:
    """The map follows the same limits."""
    observations.side_effect = IdokepRateLimitError(requested)
    coordinator = async_get_observation_coordinator(hass)
    await coordinator.async_refresh()
    assert coordinator.last_exception.retry_after == expected
