"""Tests for the Hungarian release notes generator."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

_SPEC = importlib.util.spec_from_file_location(
    "release_notes", Path(__file__).parents[1] / "scripts" / "release_notes.py"
)
assert _SPEC is not None
assert _SPEC.loader is not None
release_notes = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(release_notes)


def test_only_changelog_lines_are_listed_once() -> None:
    """Internal commits are skipped and repeated entries are deduplicated."""
    messages = [
        "Add Copilot instructions\n\nCo-authored-by: Copilot <x@y>",
        (
            "Fix parser\n\nDetails.\n\nChangelog: Pontosabb előrejelzés.\n"
            "Co-authored-by: Copilot <x@y>"
        ),
        (
            "Squash\n\n* Fix parser\n\nChangelog:   Pontosabb előrejelzés.  \n"
            "Changelog: Új szenzor."
        ),
        "Mention Changelog: inline only",
    ]
    assert release_notes.changelog_entries(messages) == [
        "Pontosabb előrejelzés.",
        "Új szenzor.",
    ]


def test_render_beta_without_user_facing_changes() -> None:
    """A beta explains the HACS switch and says when nothing changed for users."""
    body = release_notes.render(
        "2026.12.0-beta.3",
        "2026.7.1",
        [],
        prerelease=True,
        repository="owner/repo",
    )
    assert "„Pre-release”" in body
    assert "### Változások a(z) 2026.7.1 verzió óta\n\n" in body
    assert release_notes.NO_CHANGES in body
    assert "compare/2026.7.1...2026.12.0-beta.3" in body


def test_render_first_stable_release() -> None:
    """Without a previous tag there is no compare link and no beta notice."""
    body = release_notes.render(
        "2026.12.0", "", ["Új szenzor."], prerelease=False, repository="owner/repo"
    )
    assert "- Új szenzor.\n" in body
    assert "Pre-release" not in body
    assert "compare/" not in body


def test_intro_of_the_released_commit_is_above_the_changes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the released commit has a say, and mentions in a sentence don't count."""
    head = "chore(release): x (#1)\n\nRelease-Intro:  Boldog új évet!  \n"
    earlier = "chore: y\n\nRelease-Intro: Régi.\n\nChangelog: Új szenzor."
    monkeypatch.setattr(release_notes, "head_message", lambda: head)
    monkeypatch.setattr(release_notes, "commit_messages", lambda _: [earlier, head])
    monkeypatch.setattr(sys, "argv", ["release_notes.py", "2027.1.0"])

    assert release_notes.main() == 0

    body = capsys.readouterr().out
    assert "verzióban\n\nBoldog új évet!\n\n### Változások\n\n- Új szenzor.\n" in body
    assert "Régi." not in body


def test_without_intro_the_notes_start_with_the_changes() -> None:
    """No empty paragraph remains, and an inline mention is not an intro."""
    assert release_notes.INTRO_RE.findall("Mention Release-Intro: inline") == []
    assert release_notes.INTRO_RE.findall("Release-Intro:\nx") == []
    body = release_notes.render(
        "2027.1.0", "", [], prerelease=False, repository="owner/repo"
    )
    assert "verzióban\n\n### Változások\n" in body
