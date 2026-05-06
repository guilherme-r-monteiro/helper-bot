from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.application.ports.game_engine import (
    GameHandle,
    IGameEngine,
    StateView,
    Terminal,
)
from helperbot.application.usecases.evaluate_bot import EvaluateBot
from helperbot.domain._statistics import wilson_score_interval

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.policy import MctsVisits
    from helperbot.domain.state import GameState


@dataclass(frozen=True)
class GameScript:
    steps: int
    winner: str | None
    activeplayer_sequence: tuple[str, ...] = ("player1", "player2")


@dataclass
class CannedEngine:
    scripts: list[GameScript]
    started: list[tuple[tuple[str, ...], tuple[str, ...], int, str]] = field(default_factory=list)
    closed: list[str] = field(default_factory=list)
    _next_script: int = 0
    _state: dict[str, dict[str, Any]] = field(default_factory=dict)

    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        script = self.scripts[self._next_script]
        self._next_script += 1
        handle = game_id or f"g-{seed}"
        self.started.append((tuple(deck_a), tuple(deck_b), seed, handle))
        self._state[handle] = {"script": script, "step": 0}
        return StateView(
            game_id=handle,
            state={"activePlayer": script.activeplayer_sequence[0], "step": 0},
            legal_actions=({"kind": "menu_button", "arg": "noop"},),
            terminal=None,
        )

    def observe(self, handle: GameHandle) -> StateView:
        raise NotImplementedError

    def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
        del action
        st = self._state[handle]
        st["step"] += 1
        script: GameScript = st["script"]
        if st["step"] >= script.steps:
            return StateView(
                game_id=handle,
                state={"activePlayer": "player1", "step": st["step"]},
                legal_actions=(),
                terminal=Terminal(winner=script.winner, reason="keys"),
            )
        next_active = script.activeplayer_sequence[st["step"] % len(script.activeplayer_sequence)]
        return StateView(
            game_id=handle,
            state={"activePlayer": next_active, "step": st["step"]},
            legal_actions=({"kind": "menu_button", "arg": "noop"},),
            terminal=None,
        )

    def close(self, handle: GameHandle) -> None:
        self.closed.append(handle)
        self._state.pop(handle, None)


class _RecordingPolicy:
    def __init__(self, label: str) -> None:
        self.label = label
        self.calls = 0
        self.observed_active_players: list[str | None] = []

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        del simulations
        self.calls += 1
        active = observation.engine_view.get("activePlayer")
        self.observed_active_players.append(active if isinstance(active, str) else None)
        return legal_actions[0], None


def _engine_with_winners(winners: Sequence[str | None], steps: int = 3) -> CannedEngine:
    return CannedEngine(scripts=[GameScript(steps=steps, winner=w) for w in winners])


class TestEvaluateBotOrchestration:
    def test_runs_exactly_n_games(self) -> None:
        engine = _engine_with_winners(["player1", "player1", "player1", "player1"])
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=4,
            deck_pool=[("anger",), ("foggify",)],
            seed=42,
        )
        assert report.n_games == 4
        assert len(engine.started) == 4
        assert len(engine.closed) == 4

    def test_alternates_which_policy_plays_first(self) -> None:
        engine = _engine_with_winners(["player1", "player1", "player1", "player1"])
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=4,
            deck_pool=[("anger",), ("foggify",)],
            seed=42,
        )
        assert report.a_first.n_games == 2
        assert report.a_second.n_games == 2
        assert report.a_first.wins == 2
        assert report.a_second.wins == 0
        assert report.wins_a == 2
        assert report.wins_b == 2
        assert report.draws == 0

    def test_draws_when_no_winner(self) -> None:
        engine = _engine_with_winners([None, None, "player1"])
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=3,
            deck_pool=[("anger",)],
            seed=1,
        )
        assert report.draws == 2
        assert report.wins_a + report.wins_b == 1

    def test_average_game_length(self) -> None:
        engine = CannedEngine(
            scripts=[
                GameScript(steps=2, winner="player1"),
                GameScript(steps=4, winner="player2"),
            ]
        )
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=2,
            deck_pool=[("anger",)],
            seed=0,
        )
        assert report.total_steps == 6
        assert report.avg_game_length == 3.0

    def test_routes_active_player_to_correct_policy(self) -> None:
        script = GameScript(steps=4, winner="player1", activeplayer_sequence=("player1", "player2"))
        engine = CannedEngine(scripts=[script])
        policy_a = _RecordingPolicy("a")
        policy_b = _RecordingPolicy("b")
        EvaluateBot(engine=engine).execute(
            player_a=policy_a,
            player_b=policy_b,
            n_games=1,
            deck_pool=[("anger",)],
            seed=0,
        )
        assert policy_a.calls + policy_b.calls == 4
        assert all(active == "player1" for active in policy_a.observed_active_players)
        assert all(active == "player2" for active in policy_b.observed_active_players)

    def test_breaks_when_active_player_unknown(self) -> None:
        @dataclass
        class UnknownActiveEngine:
            closed: list[str] = field(default_factory=list)

            def start_game(
                self,
                deck_a: Sequence[str],
                deck_b: Sequence[str],
                seed: int,
                *,
                game_id: str | None = None,
            ) -> StateView:
                del deck_a, deck_b
                return StateView(
                    game_id=game_id or f"g-{seed}",
                    state={"activePlayer": "spectator"},
                    legal_actions=({"kind": "menu_button", "arg": "noop"},),
                    terminal=None,
                )

            def observe(self, handle: GameHandle) -> StateView:
                raise NotImplementedError

            def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
                raise AssertionError("apply_action should not be called when active is unknown")

            def close(self, handle: GameHandle) -> None:
                self.closed.append(handle)

        engine = UnknownActiveEngine()
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=1,
            deck_pool=[("anger",)],
            seed=0,
        )
        assert report.draws == 1
        assert engine.closed

    def test_breaks_when_legal_actions_empty_without_terminal(self) -> None:
        @dataclass
        class StuckEngine:
            calls: int = 0
            closed: list[str] = field(default_factory=list)

            def start_game(
                self,
                deck_a: Sequence[str],
                deck_b: Sequence[str],
                seed: int,
                *,
                game_id: str | None = None,
            ) -> StateView:
                del deck_a, deck_b
                return StateView(
                    game_id=game_id or f"g-{seed}",
                    state={"activePlayer": "player1"},
                    legal_actions=(),
                    terminal=None,
                )

            def observe(self, handle: GameHandle) -> StateView:
                raise NotImplementedError

            def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
                raise AssertionError("apply_action should not be called when no legal actions")

            def close(self, handle: GameHandle) -> None:
                self.closed.append(handle)

        engine = StuckEngine()
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=1,
            deck_pool=[("anger",)],
            seed=0,
        )
        assert report.n_games == 1
        assert report.draws == 1
        assert engine.closed == ["g-0"] or len(engine.closed) == 1


class TestEvaluateBotMath:
    def test_wilson_ci_matches_reference(self) -> None:
        wins_for_a = ["player1", None, None, None] + ["player2"] * 6
        engine = _engine_with_winners(wins_for_a)
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=10,
            deck_pool=[("anger",)],
            seed=0,
        )
        expected_lower, expected_upper = wilson_score_interval(report.wins_a, report.n_games)
        assert report.ci_95.lower == pytest.approx(expected_lower, abs=1e-12)
        assert report.ci_95.upper == pytest.approx(expected_upper, abs=1e-12)

    def test_zero_games_returns_empty_report(self) -> None:
        engine = CannedEngine(scripts=[])
        report = EvaluateBot(engine=engine).execute(
            player_a=_RecordingPolicy("a"),
            player_b=_RecordingPolicy("b"),
            n_games=0,
            deck_pool=[("anger",)],
            seed=0,
        )
        assert report.n_games == 0
        assert report.wins_a == 0
        assert report.win_rate_a == 0.0
        assert report.ci_95.lower == 0.0
        assert report.ci_95.upper == 1.0


class TestEvaluateBotValidation:
    def test_negative_n_games_raises(self) -> None:
        engine = CannedEngine(scripts=[])
        with pytest.raises(ValueError, match="n_games"):
            EvaluateBot(engine=engine).execute(
                player_a=_RecordingPolicy("a"),
                player_b=_RecordingPolicy("b"),
                n_games=-1,
                deck_pool=[("anger",)],
                seed=0,
            )

    def test_empty_deck_pool_raises(self) -> None:
        engine = CannedEngine(scripts=[])
        with pytest.raises(ValueError, match="deck_pool"):
            EvaluateBot(engine=engine).execute(
                player_a=_RecordingPolicy("a"),
                player_b=_RecordingPolicy("b"),
                n_games=1,
                deck_pool=[],
                seed=0,
            )

    def test_engine_satisfies_protocol(self) -> None:
        assert isinstance(CannedEngine(scripts=[]), IGameEngine)
