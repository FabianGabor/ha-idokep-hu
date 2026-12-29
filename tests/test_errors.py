"""Tests for the translated errors of the coordinators."""

from __future__ import annotations

import pytest
from aioidokep import (
    IdokepConnectionError,
    IdokepError,
    IdokepLocationNotFoundError,
    IdokepParseError,
    IdokepRateLimitError,
    IdokepStationNotFoundError,
)

from custom_components.idokep_hu.errors import update_failed

from .helpers import assert_text


@pytest.mark.parametrize("language", ["hu", "en"])
@pytest.mark.parametrize(
    ("err", "name", "key"),
    [
        (IdokepConnectionError("down"), "Budapest", "cannot_connect"),
        (IdokepRateLimitError(600), "Budapest", "rate_limited"),
        (IdokepParseError("x"), "Budapest", "parse_error"),
        (IdokepLocationNotFoundError("x"), "Budapest", "wrong_location"),
        (IdokepStationNotFoundError("x"), "Budapest", "station_not_found"),
        (IdokepConnectionError("down"), "", "cannot_connect"),
        (IdokepConnectionError("down"), None, "map_cannot_connect"),
        (IdokepRateLimitError(None), None, "map_rate_limited"),
        (IdokepParseError("x"), None, "map_parse_error"),
    ],
)
def test_every_error_has_a_text(
    err: IdokepError, name: str | None, key: str, language: str
) -> None:
    """The key exists in both languages, with exactly the given placeholders."""
    failed = update_failed(err, name)
    assert failed.translation_key == key
    assert_text(failed, language)
    assert failed.retry_after == getattr(err, "retry_after", None)
