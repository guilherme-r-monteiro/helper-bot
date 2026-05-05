from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

GameHandle = str

LegalAction = Mapping[str, Any]
LegalActions = Sequence[LegalAction]


@dataclass(frozen=True)
class Terminal:
    winner: str | None
    reason: str | None


@dataclass(frozen=True)
class StateView:
    game_id: GameHandle
    state: Mapping[str, Any]
    legal_actions: LegalActions
    terminal: Terminal | None


@runtime_checkable
class IGameEngine(Protocol):
    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView: ...

    def observe(self, handle: GameHandle) -> StateView: ...

    def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView: ...

    def close(self, handle: GameHandle) -> None: ...
