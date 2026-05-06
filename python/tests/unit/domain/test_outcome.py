from __future__ import annotations

import pytest

from helperbot.domain.outcome import Outcome, TerminalReason


class TestOutcome:
    def test_members(self) -> None:
        assert {m.value for m in Outcome} == {
            "winner",
            "loser",
            "disconnected",
            "internal_error",
        }


class TestTerminalReason:
    @pytest.mark.parametrize(
        ("engine_string", "expected"),
        [
            ("keys", TerminalReason.KEYS),
            ("concede", TerminalReason.CONCEDE),
            ("amber after time", TerminalReason.AMBER_AFTER_TIME),
            ("keys after time", TerminalReason.KEYS_AFTER_TIME),
            ("creatures after time", TerminalReason.CREATURES_AFTER_TIME),
            ("chains after time", TerminalReason.CHAINS_AFTER_TIME),
            ("first player after time", TerminalReason.FIRST_PLAYER_AFTER_TIME),
        ],
    )
    def test_from_engine_string_matches(self, engine_string: str, expected: TerminalReason) -> None:
        assert TerminalReason.from_engine_string(engine_string) is expected

    def test_from_engine_string_none_returns_none(self) -> None:
        assert TerminalReason.from_engine_string(None) is None

    def test_from_engine_string_unknown_returns_none(self) -> None:
        assert TerminalReason.from_engine_string("supernova") is None
