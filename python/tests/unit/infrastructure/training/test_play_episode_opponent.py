from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.training._worker import (
    _PLAYER1,
    _PLAYER2,
    _play_episode,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.state import GameState


@dataclass
class _FakeView:
    state: dict[str, Any]
    legal_actions: tuple[dict[str, Any], ...]
    terminal: Any | None
    game_id: str = "fake-game"


@dataclass
class _FakeTerminal:
    winner: str
    reason: str | None = None


class _FakeEngine:
    """Drives a scripted sequence of views.

    Each call to apply_action() returns the next pre-built view.
    """

    def __init__(self, views: list[_FakeView]) -> None:
        self._views = views
        self.applied: list[tuple[str, dict[str, Any]]] = []

    def apply_action(self, game_id: str, action: dict[str, Any]) -> _FakeView:
        self.applied.append((game_id, action))
        if not self._views:
            raise AssertionError("_FakeEngine exhausted")
        return self._views.pop(0)


class _FakePolicy:
    """Selects legal_actions[0] every time; records the activePlayer for each call."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.calls_for: list[str | None] = []

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, None]:
        active = observation.engine_view.get("activePlayer")
        self.calls_for.append(active if isinstance(active, str) else None)
        return legal_actions[0], None


def _wire_button(text: str) -> dict[str, Any]:
    return {
        "kind": "menu_button",
        "player": "player1",
        "arg": text,
        "uuid": None,
        "method": None,
        "text": text,
    }


def _state(active: str, step_idx: int) -> dict[str, Any]:
    return {
        "currentPhase": "main",
        "activePlayer": active,
        "round": 1,
        "step_idx": step_idx,
        "players": [
            {
                "name": _PLAYER1,
                "amber": 0,
                "chains": 0,
                "keys": 0,
                "handSize": 0,
                "deckSize": 0,
                "discardSize": 0,
                "archivesSize": 0,
                "inPlayCount": 0,
                "inPlay": [],
                "houseCardCounts": {},
                "houses": [],
                "activeHouse": None,
                "promptMenuTitle": "",
                "promptTitle": "",
                "opponentAmber": 0,
            },
            {
                "name": _PLAYER2,
                "amber": 0,
                "chains": 0,
                "keys": 0,
                "handSize": 0,
                "deckSize": 0,
                "discardSize": 0,
                "archivesSize": 0,
                "inPlayCount": 0,
                "inPlay": [],
                "houseCardCounts": {},
                "houses": [],
                "activeHouse": None,
                "promptMenuTitle": "",
                "promptTitle": "",
                "opponentAmber": 0,
            },
        ],
        "winner": None,
        "finished": False,
    }


@pytest.fixture
def schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=(CardId("ace"), CardId("two")),
        card_dim=16,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture
def net(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(0)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


def _scripted_views(
    active_sequence: list[str], terminal_after: int | None = None
) -> list[_FakeView]:
    views: list[_FakeView] = []
    legal = (_wire_button("pass"), _wire_button("end"))
    for i, active in enumerate(active_sequence):
        is_terminal = terminal_after is not None and i >= terminal_after
        views.append(
            _FakeView(
                state=_state(active, i),
                legal_actions=legal if not is_terminal else (),
                terminal=_FakeTerminal(winner=_PLAYER1) if is_terminal else None,
            )
        )
    return views


def _initial_view(active: str = _PLAYER1) -> _FakeView:
    return _FakeView(
        state=_state(active, 0),
        legal_actions=(_wire_button("pass"), _wire_button("end")),
        terminal=None,
    )


class TestSelfPlayModeUnchanged:
    def test_emits_sample_for_every_move(self, schema: EncodingSchema, net: PolicyValueNet) -> None:
        view = _initial_view(active=_PLAYER1)
        future = _scripted_views([_PLAYER2, _PLAYER1, _PLAYER2], terminal_after=2)
        engine = _FakeEngine(future)
        policy = _FakePolicy("network")
        steps, samples, n_steps, terminal = _play_episode(
            engine=engine,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
            net=net,
            schema=schema,
            view=view,
            max_steps=10,
        )
        # Loop runs until view.terminal is not None. Initial view + 3 scripted;
        # 3rd scripted has terminal set, so loop processes 3 moves total.
        assert n_steps == 3
        assert len(steps) == 3
        assert len(samples) == 3
        assert terminal is not None
        # All samples have active_side equal to whoever moved at that step.
        active_sides = [s.active_side for s in samples]
        assert active_sides == [_PLAYER1, _PLAYER2, _PLAYER1]


class TestHeuristicTeacherMode:
    def test_only_training_side_moves_emit_samples(
        self, schema: EncodingSchema, net: PolicyValueNet
    ) -> None:
        view = _initial_view(active=_PLAYER1)
        # P1 moves (training), P2 moves (opponent), P1 moves (training), terminal
        future = _scripted_views([_PLAYER2, _PLAYER1, _PLAYER2], terminal_after=2)
        engine = _FakeEngine(future)
        policy = _FakePolicy("network")
        opponent = _FakePolicy("heuristic")
        steps, samples, n_steps, terminal = _play_episode(
            engine=engine,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
            net=net,
            schema=schema,
            view=view,
            max_steps=10,
            opponent_policy=opponent,
            training_side=_PLAYER1,
        )
        # 3 moves happened total but only 2 were P1.
        assert n_steps == 3
        assert len(steps) == 3
        assert len(samples) == 2
        # Every emitted sample's active_side is the training side.
        assert all(s.active_side == _PLAYER1 for s in samples)
        # The network policy was called only on P1 moves; opponent on P2.
        assert policy.calls_for == [_PLAYER1, _PLAYER1]
        assert opponent.calls_for == [_PLAYER2]
        assert terminal is not None

    def test_training_side_alternates_to_player2(
        self, schema: EncodingSchema, net: PolicyValueNet
    ) -> None:
        view = _initial_view(active=_PLAYER1)
        future = _scripted_views([_PLAYER2, _PLAYER1], terminal_after=1)
        engine = _FakeEngine(future)
        policy = _FakePolicy("network")
        opponent = _FakePolicy("heuristic")
        _steps, samples, n_steps, _terminal = _play_episode(
            engine=engine,  # type: ignore[arg-type]
            policy=policy,  # type: ignore[arg-type]
            net=net,
            schema=schema,
            view=view,
            max_steps=10,
            opponent_policy=opponent,
            training_side=_PLAYER2,
        )
        assert n_steps == 2
        # P1 then P2 — only P2 is training side, so 1 sample.
        assert len(samples) == 1
        assert samples[0].active_side == _PLAYER2
        assert policy.calls_for == [_PLAYER2]
        assert opponent.calls_for == [_PLAYER1]
