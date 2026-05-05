from __future__ import annotations

import pytest

from helperbot.domain.errors import (
    EncoderUnknownCardError,
    GameAbortedError,
    HelperBotError,
    IllegalActionError,
    InvalidDeckError,
)


class TestGameAbortedError:
    def test_carries_code_and_message(self) -> None:
        err = GameAbortedError("illegal-action", "boom")
        assert err.code == "illegal-action"
        assert err.message == "boom"
        assert "illegal-action" in str(err)
        assert "boom" in str(err)

    def test_message_optional(self) -> None:
        err = GameAbortedError("subprocess-died")
        assert err.code == "subprocess-died"
        assert err.message == ""
        assert str(err) == "subprocess-died"

    def test_is_helperbot_error(self) -> None:
        assert isinstance(GameAbortedError("x"), HelperBotError)


@pytest.mark.parametrize(
    "cls",
    [IllegalActionError, EncoderUnknownCardError, InvalidDeckError],
)
def test_other_domain_errors_subclass_helperbot_error(cls: type[HelperBotError]) -> None:
    err = cls("oops")
    assert isinstance(err, HelperBotError)
    assert "oops" in str(err)
