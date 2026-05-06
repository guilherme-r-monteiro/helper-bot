from __future__ import annotations

from enum import Enum


class Outcome(Enum):
    WINNER = "winner"
    LOSER = "loser"
    DISCONNECTED = "disconnected"
    INTERNAL_ERROR = "internal_error"


class TerminalReason(Enum):
    KEYS = "keys"
    CONCEDE = "concede"
    AMBER_AFTER_TIME = "amber after time"
    KEYS_AFTER_TIME = "keys after time"
    CREATURES_AFTER_TIME = "creatures after time"
    CHAINS_AFTER_TIME = "chains after time"
    FIRST_PLAYER_AFTER_TIME = "first player after time"

    @classmethod
    def from_engine_string(cls, value: str | None) -> TerminalReason | None:
        if value is None:
            return None
        for member in cls:
            if member.value == value:
                return member
        return None
