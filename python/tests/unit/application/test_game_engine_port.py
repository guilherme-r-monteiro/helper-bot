from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.application.ports.game_engine import (
    GameHandle,
    IGameEngine,
    StateView,
    Terminal,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


class _FakeEngine:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        self.calls.append(("start_game", (tuple(deck_a), tuple(deck_b), seed, game_id)))
        return StateView(
            game_id=game_id or f"game-{seed}",
            state={},
            legal_actions=(),
            terminal=None,
        )

    def observe(self, handle: GameHandle) -> StateView:
        self.calls.append(("observe", (handle,)))
        return StateView(game_id=handle, state={}, legal_actions=(), terminal=None)

    def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
        self.calls.append(("apply_action", (handle, dict(action))))
        return StateView(game_id=handle, state={}, legal_actions=(), terminal=None)

    def close(self, handle: GameHandle) -> None:
        self.calls.append(("close", (handle,)))


class _PartialEngine:
    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        return StateView(game_id="x", state={}, legal_actions=(), terminal=None)


class TestIGameEngineProtocol:
    def test_runtime_checkable(self) -> None:
        assert isinstance(_FakeEngine(), IGameEngine)

    def test_partial_implementation_rejected(self) -> None:
        assert not isinstance(_PartialEngine(), IGameEngine)

    def test_start_game_returns_state_view(self) -> None:
        engine: IGameEngine = _FakeEngine()
        result = engine.start_game(["anger"], ["foggify"], seed=7)
        assert isinstance(result, StateView)
        assert result.game_id == "game-7"
        assert result.terminal is None

    def test_terminal_is_frozen(self) -> None:
        terminal = Terminal(winner="player1", reason="keys")
        with pytest.raises(dataclasses.FrozenInstanceError):
            terminal.winner = "player2"  # type: ignore[misc]

    def test_state_view_is_frozen(self) -> None:
        view = StateView(game_id="g", state={}, legal_actions=(), terminal=None)
        with pytest.raises(dataclasses.FrozenInstanceError):
            view.game_id = "h"  # type: ignore[misc]
