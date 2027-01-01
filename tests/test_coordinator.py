"""Tests for the data update coordinator."""

from __future__ import annotations

import datetime as dt
import json
import logging
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aioidokep import (
    IdokepConnectionError,
    IdokepRateLimitError,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.idokep_hu.const import (
    DAILY_MAX_AGE,
    DOMAIN,
    FORECAST_REFRESH_INTERVAL,
    HOURLY_MAX_AGE,
    UPDATE_INTERVAL,
)
from custom_components.idokep_hu.coordinator import (
    IdokepDataUpdateCoordinator,
    last_forecast_renewal,
    location_issue_id,
)

from .conftest import ENTRY_ID, Page, change, forecast_of, load_fixture


@pytest.fixture
async def coordinator(setup_integration: Callable) -> IdokepDataUpdateCoordinator:
    """Return the coordinator of a loaded entry."""
    entry: MockConfigEntry = await setup_integration()
    return entry.runtime_data.coordinator


def _fetched(mock: AsyncMock) -> list[Page]:
    # The rain of the next hour has a coordinator of its own.
    pages = [
        call.args[0] for call in mock.await_args_list if call.args[0] != Page.NOWCAST
    ]
    mock.reset_mock()
    return pages


async def test_forecast_cadence(
    coordinator: IdokepDataUpdateCoordinator,
    mock_get_page: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """
    The forecast is asked for every half hour, even if the timer is early.

    It is also asked for in the first cycle after Időkép renews it on the hour.
    """
    assert coordinator.update_interval == dt.timedelta(minutes=15)
    assert _fetched(mock_get_page) == [Page.CURRENT, Page.FORECAST]
    fetched = []
    # 17:45, 18:00, 18:15 (new hour), 18:30, 18:45, 19:00, 19:15 in Budapest.
    for _ in range(7):
        freezer.tick(UPDATE_INTERVAL - dt.timedelta(seconds=1))
        await coordinator.async_refresh()
        fetched.append(_fetched(mock_get_page))
    current, both = [Page.CURRENT], [Page.CURRENT, Page.FORECAST]
    assert fetched == [current, both, both, current, both, current, both]


@pytest.mark.parametrize(
    ("now", "renewed"),
    [
        ("10:05:59", "09:06"),
        ("10:06:00", "10:06"),
        ("10:59:59", "10:06"),
        ("00:03:00", "23:06"),
    ],
)
def test_last_forecast_renewal(now: str, renewed: str) -> None:
    """Időkép renews the forecast every hour, the API a few minutes later."""
    day = 29 if renewed == "23:06" else 30
    assert last_forecast_renewal(
        dt.datetime.fromisoformat(f"2026-12-30T{now}+00:00")
    ) == dt.datetime.fromisoformat(f"2026-12-{day}T{renewed}:00+00:00")


async def test_stale_forecast_items_are_dropped(
    coordinator: IdokepDataUpdateCoordinator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Cached forecasts drop past hours and days between page refreshes."""
    data = coordinator.data
    assert len(data["hourly_forecast"]) == 37
    assert data["daily_forecast"][0]["datetime"] == "2026-12-18"

    # 23:55 Budapest time: the forecast is not due yet, the day changes soon.
    freezer.move_to("2026-12-18T22:55:00+00:00")
    coordinator.forecast.fetched_at = dt.datetime.now(dt.UTC)
    coordinator.forecast.hourly_fetched_at = coordinator.forecast.daily_fetched_at = (
        dt.datetime.now(dt.UTC)
    )
    await coordinator.async_refresh()
    assert coordinator.data["hourly_forecast"][0]["datetime"] == dt.datetime(
        2026, 12, 18, 22, tzinfo=dt.UTC
    )

    freezer.move_to("2026-12-18T23:05:00+00:00")
    await coordinator.async_refresh()
    assert coordinator.data["daily_forecast"][0]["datetime"] == "2026-12-19"


async def test_failed_forecast_keeps_previous_data(
    coordinator: IdokepDataUpdateCoordinator,
    mock_get_page: AsyncMock,
    pages: dict,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing forecast keeps fresh old data, logs once and retries."""
    previous = coordinator.data["hourly_forecast"]
    pages[Page.FORECAST] = IdokepConnectionError("boom")

    for _ in range(2):
        freezer.tick(FORECAST_REFRESH_INTERVAL)
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert coordinator.data["hourly_forecast"][-1] == previous[-1]
    assert caplog.text.count("Could not update the Időkép forecast") == 1
    assert coordinator.forecast_failed

    pages[Page.FORECAST] = load_fixture("forecast_budapest.json")
    mock_get_page.reset_mock()
    freezer.tick(UPDATE_INTERVAL)
    with caplog.at_level(logging.INFO):
        await coordinator.async_refresh()
    assert Page.FORECAST in _fetched(mock_get_page)
    assert not coordinator.forecast_failed
    assert "forecast for Budapest is back" in caplog.text


async def test_rate_limited_forecast_waits_for_retry_after(
    coordinator: IdokepDataUpdateCoordinator,
    mock_get_page: AsyncMock,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A rate-limited forecast is not retried on every coordinator cycle."""
    pages[Page.FORECAST] = IdokepRateLimitError(3600)
    freezer.tick(FORECAST_REFRESH_INTERVAL)
    await coordinator.async_refresh()
    assert coordinator.forecast_retry_after == dt.datetime(
        2026, 12, 18, 18, 0, tzinfo=dt.UTC
    )
    assert Page.FORECAST in _fetched(mock_get_page)

    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert _fetched(mock_get_page) == [Page.CURRENT]

    pages[Page.FORECAST] = load_fixture("forecast_budapest.json")
    freezer.tick(dt.timedelta(minutes=45))
    await coordinator.async_refresh()
    assert Page.FORECAST in _fetched(mock_get_page)
    assert coordinator.forecast_retry_after is None


@pytest.mark.parametrize("retry_after", [None, float("nan")])
async def test_rate_limited_forecast_without_usable_retry_after(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
    retry_after: float | None,
) -> None:
    """Without a usable Retry-After the forecast waits for its own interval."""
    pages[Page.FORECAST] = IdokepRateLimitError(retry_after)
    freezer.tick(FORECAST_REFRESH_INTERVAL)
    await coordinator.async_refresh()
    assert (
        coordinator.forecast_retry_after
        == dt.datetime.now(dt.UTC) + FORECAST_REFRESH_INTERVAL
    )


async def test_expired_forecasts_are_dropped(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Each part of the forecast disappears after its own maximum age."""
    pages[Page.FORECAST] = IdokepConnectionError("down")
    freezer.tick(HOURLY_MAX_AGE)
    await coordinator.async_refresh()
    assert coordinator.data["hourly_forecast"]
    assert coordinator.data["short_forecast"]

    freezer.tick(dt.timedelta(minutes=1))
    await coordinator.async_refresh()
    assert "hourly_forecast" not in coordinator.data
    assert "short_forecast" not in coordinator.data
    assert coordinator.data["daily_forecast"]
    assert coordinator.data["sunset"]

    freezer.tick(DAILY_MAX_AGE)
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert set(coordinator.data) == {
        "temperature",
        "condition",
        "condition_hu",
        "alerts",
    }


@pytest.mark.parametrize(
    ("missing", "part", "other", "max_age"),
    [
        ("next_hours", "hourly_forecast", "daily_forecast", HOURLY_MAX_AGE),
        ("next_days", "daily_forecast", "hourly_forecast", DAILY_MAX_AGE),
    ],
)
async def test_missing_part_of_the_forecast(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    missing: str,
    part: str,
    other: str,
    max_age: dt.timedelta,
) -> None:
    """The part keeps its previous data until its own maximum age."""
    pages[Page.FORECAST] = change(pages[Page.FORECAST], **{missing: None})
    for _ in range(2):
        freezer.tick(max_age / 2)
        await coordinator.async_refresh()
        assert coordinator.data[part]
    assert coordinator.forecast_failed
    assert caplog.text.count("Could not update the Időkép forecast") == 1

    freezer.tick(dt.timedelta(minutes=1))
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert part not in coordinator.data
    assert other in coordinator.data


@pytest.mark.parametrize("missing", ["next_hours", "next_days"])
async def test_missing_part_at_the_start(
    setup_integration: Callable, pages: dict, missing: str
) -> None:
    """Without previous data the part is left out."""
    pages[Page.FORECAST] = change(pages[Page.FORECAST], **{missing: []})
    entry = await setup_integration()
    parts = {"hourly_forecast", "daily_forecast"} & set(
        entry.runtime_data.coordinator.data
    )
    assert len(parts) == 1


async def test_retry_after_of_the_forecast_survives_a_failed_cycle(
    coordinator: IdokepDataUpdateCoordinator,
    mock_get_page: AsyncMock,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The forecast is left alone although the current weather failed as well."""
    pages[Page.CURRENT] = IdokepConnectionError("down")
    pages[Page.FORECAST] = IdokepRateLimitError(7200)
    freezer.tick(FORECAST_REFRESH_INTERVAL)
    await coordinator.async_refresh()
    _fetched(mock_get_page)
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert _fetched(mock_get_page) == [Page.CURRENT]


async def test_wrong_location_is_remembered(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A failed request does not prove that the location is right again."""
    pages[Page.FORECAST] = forecast_of("Szeged")
    freezer.tick(FORECAST_REFRESH_INTERVAL)
    await coordinator.async_refresh()
    for error in (
        IdokepConnectionError("down"),
        IdokepRateLimitError(3600),
    ):
        pages[Page.FORECAST] = error
        freezer.tick(UPDATE_INTERVAL)
        await coordinator.async_refresh()
        assert coordinator.last_exception.translation_key == "wrong_location"


async def test_unexpected_forecast_error_propagates(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Programming errors in the forecast are not swallowed silently."""
    pages[Page.FORECAST] = RuntimeError("bug")
    freezer.tick(FORECAST_REFRESH_INTERVAL)
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert isinstance(coordinator.last_exception, RuntimeError)


async def test_unexpected_current_error_propagates(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Programming errors in the current weather are not masked."""
    pages[Page.CURRENT] = RuntimeError("bug")
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert isinstance(coordinator.last_exception, RuntimeError)


async def test_rate_limit(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """HTTP 429 fails the update and honours Retry-After."""
    pages[Page.CURRENT] = IdokepRateLimitError(600)
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert coordinator.last_exception.retry_after == 600
    assert coordinator.last_exception.translation_key == "rate_limited"


async def test_unreachable_then_recovers(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Connection errors make the update fail until the site is back."""
    pages[Page.CURRENT] = IdokepConnectionError("down")
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    assert coordinator.last_exception.translation_key == "cannot_connect"

    pages[Page.CURRENT] = load_fixture("current_budapest.json")
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert coordinator.last_update_success


@pytest.mark.parametrize(
    "content",
    ["<html>maintenance</html>", '{"sky": "010"}', '{"error": {"message": "?"}}'],
    ids=["no_json", "no_temperature", "other_error"],
)
async def test_parse_failures_log_once_and_recover_without_repair(
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    content: str,
) -> None:
    """Bad upstream content is logged once, without an unfixable repair."""
    pages[Page.CURRENT] = content
    issue_registry = ir.async_get(coordinator.hass)

    for attempt in range(1, 4):
        freezer.tick(UPDATE_INTERVAL)
        await coordinator.async_refresh()
        assert coordinator.parse_failures == attempt
        assert not coordinator.last_update_success
        assert not [key for key in issue_registry.issues if key[0] == DOMAIN]
    assert coordinator.last_exception.translation_key == "parse_error"
    assert caplog.text.count("Error fetching idokep_hu Budapest data") == 1

    pages[Page.CURRENT] = load_fixture("current_budapest.json")
    freezer.tick(UPDATE_INTERVAL)
    with caplog.at_level(logging.INFO):
        await coordinator.async_refresh()
    assert coordinator.parse_failures == 0
    assert coordinator.last_update_success
    assert "Fetching idokep_hu Budapest data recovered" in caplog.text


@pytest.mark.parametrize(
    ("page", "content"),
    [
        (Page.CURRENT, '{"error": {"message": "Nincs ilyen város!"}}'),
        (Page.FORECAST, '{"error": {"message": "Nincs ilyen varos!"}}'),
        (Page.FORECAST, forecast_of("Szeged")),
    ],
)
async def test_location_not_found_issue(
    issue_registry: ir.IssueRegistry,
    coordinator: IdokepDataUpdateCoordinator,
    pages: dict,
    freezer: FrozenDateTimeFactory,
    page: Page,
    content: str,
) -> None:
    """An unknown place, or the data of another one, raises a repair issue."""
    issue_key = (DOMAIN, location_issue_id(ENTRY_ID))
    assert issue_registry.async_get_issue(*issue_key) is None

    good = pages[page]
    pages[page] = content
    # The next cycle must not hide the problem.
    for minutes in (30, 15):
        freezer.tick(dt.timedelta(minutes=minutes))
        await coordinator.async_refresh()
        assert not coordinator.last_update_success
        assert coordinator.last_exception.translation_key == "wrong_location"
        issue = issue_registry.async_get_issue(*issue_key)
        assert issue is not None
        assert issue.translation_placeholders == {"location": "Budapest"}

    pages[page] = good
    freezer.tick(UPDATE_INTERVAL)
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert issue_registry.async_get_issue(*issue_key) is None


async def test_district_is_named_budapest_by_the_api(
    hass: HomeAssistant, config_entry: MockConfigEntry, setup_integration: Callable
) -> None:
    """The city in the response of a district is not another location."""
    hass.config_entries.async_update_entry(
        config_entry, data={"location": "Budapest XI. kerület"}
    )
    entry = await setup_integration()
    assert entry.runtime_data.coordinator.data["daily_forecast"]


def _evening_forecast() -> str:
    """Return the forecast without today, as Időkép sends it in the evening."""
    content = load_fixture("forecast_budapest.json")
    return change(content, next_days=json.loads(content)["next_days"][1:])


async def _write_storage(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + dt.timedelta(seconds=2))
    await hass.async_block_till_done()


async def test_today_survives_an_evening_restart(
    hass: HomeAssistant,
    setup_integration: Callable,
    config_entry: MockConfigEntry,
    pages: dict[Page, str | Exception],
    hass_storage: dict[str, Any],
) -> None:
    """The sun times and phenomena of today are restored, only for that day."""
    await setup_integration()
    await _write_storage(hass)
    before = config_entry.runtime_data.coordinator.data
    assert before["sunrise"] is not None
    assert hass_storage[f"{DOMAIN}.today.{ENTRY_ID}"]["data"]["day"] == "2026-12-18"

    pages[Page.FORECAST] = _evening_forecast()
    assert await hass.config_entries.async_reload(ENTRY_ID)
    await hass.async_block_till_done()

    after = config_entry.runtime_data.coordinator.data
    assert after["sunrise"] == before["sunrise"]
    assert after["sunset"] == before["sunset"]
    assert after["daily_warnings_from"] == "2026-12-18"
    today = [w for w in before["daily_warnings"] if w["date"] == "2026-12-18"]
    assert today
    assert [w for w in after["daily_warnings"] if w["date"] == "2026-12-18"] == today


async def test_today_of_another_day_is_ignored(
    hass: HomeAssistant,
    setup_integration: Callable,
    config_entry: MockConfigEntry,
    pages: dict[Page, str | Exception],
    hass_storage: dict[str, Any],
) -> None:
    """What was stored on an earlier day is not shown as today."""
    key = f"{DOMAIN}.today.{ENTRY_ID}"
    hass_storage[key] = {
        "version": 1,
        "key": key,
        "data": {
            "location": "Budapest",
            "day": "2026-12-17",
            "sun_times": {"sunrise": "2026-12-17T07:00:00+01:00", "sunset": None},
            "warnings": [{"date": "2026-12-18", "type": "fog", "description": "Old"}],
        },
    }
    pages[Page.FORECAST] = _evening_forecast()
    await setup_integration()

    data = config_entry.runtime_data.coordinator.data
    assert "sunrise" not in data
    assert data["daily_warnings_from"] == "2026-12-19"
    assert "Old" not in [w["description"] for w in data["daily_warnings"]]
    # Nothing is known of today, so there is nothing to replace it with.
    assert hass_storage[key]["data"]["day"] == "2026-12-17"


async def test_removing_the_entry_removes_its_storage(
    hass: HomeAssistant,
    setup_integration: Callable,
    hass_storage: dict[str, Any],
) -> None:
    """No file is left behind."""
    await setup_integration()
    await _write_storage(hass)
    assert f"{DOMAIN}.today.{ENTRY_ID}" in hass_storage

    assert await hass.config_entries.async_remove(ENTRY_ID)
    await hass.async_block_till_done()

    assert f"{DOMAIN}.today.{ENTRY_ID}" not in hass_storage


async def test_today_of_another_location_is_ignored(
    hass: HomeAssistant,
    setup_integration: Callable,
    config_entry: MockConfigEntry,
    pages: dict[Page, str | Exception],
) -> None:
    """After a reconfiguration the old place is not shown as the new one."""
    await setup_integration()
    await _write_storage(hass)

    pages[Page.FORECAST] = change(_evening_forecast(), today={"city": "Debrecen"})
    hass.config_entries.async_update_entry(config_entry, data={"location": "Debrecen"})
    assert await hass.config_entries.async_reload(ENTRY_ID)
    await hass.async_block_till_done()

    data = config_entry.runtime_data.coordinator.data
    assert "sunrise" not in data
    assert data["daily_warnings_from"] == "2026-12-19"


@pytest.mark.parametrize(
    ("version", "data"), [(1, {"day": "2026-12-18"}), (99, {"day": "2026-12-18"})]
)
async def test_unusable_storage_does_not_stop_the_setup(
    hass: HomeAssistant,
    setup_integration: Callable,
    config_entry: MockConfigEntry,
    hass_storage: dict[str, Any],
    caplog: pytest.LogCaptureFixture,
    version: int,
    data: dict[str, Any],
) -> None:
    """A wrong shape or a newer version is only logged."""
    key = f"{DOMAIN}.today.{ENTRY_ID}"
    hass_storage[key] = {"version": version, "key": key, "data": data}
    await setup_integration()

    assert config_entry.state is ConfigEntryState.LOADED
    assert "Could not load the stored data of today" in caplog.text
