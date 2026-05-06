from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from helperbot.domain._statistics import wilson_score_interval
from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.evaluation import EvaluationReport, SideBreakdown, WilsonInterval
from helperbot.domain.state import GameState

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.application.ports.game_engine import IGameEngine
    from helperbot.domain.policy import Policy


_PLAYER1_NAME = "player1"
_PLAYER2_NAME = "player2"
_MAX_STEPS_PER_GAME = 5_000


@dataclass(frozen=True)
class _GameResult:
    winner_side: str | None
    steps: int
    a_was_first: bool


@dataclass(frozen=True)
class EvaluateBot:
    engine: IGameEngine

    def execute(
        self,
        *,
        player_a: Policy,
        player_b: Policy,
        n_games: int,
        deck_pool: Sequence[Sequence[str]],
        seed: int,
    ) -> EvaluationReport:
        if n_games < 0:
            raise ValueError("n_games must be >= 0")
        if len(deck_pool) < 1:
            raise ValueError("deck_pool must contain at least one deck")
        rng = random.Random(seed)

        results: list[_GameResult] = []
        for game_index in range(n_games):
            a_was_first = game_index % 2 == 0
            game_seed = rng.randrange(1 << 31)
            deck_for_a, deck_for_b = _select_deck_pair(deck_pool, rng)
            results.append(
                self._play_one_game(
                    player_a=player_a,
                    player_b=player_b,
                    a_was_first=a_was_first,
                    deck_for_a=deck_for_a,
                    deck_for_b=deck_for_b,
                    seed=game_seed,
                    game_id=f"eval-{seed}-{game_index}",
                )
            )

        return _build_report(results)

    def _play_one_game(
        self,
        *,
        player_a: Policy,
        player_b: Policy,
        a_was_first: bool,
        deck_for_a: Sequence[str],
        deck_for_b: Sequence[str],
        seed: int,
        game_id: str,
    ) -> _GameResult:
        if a_was_first:
            engine_first_deck, engine_second_deck = deck_for_a, deck_for_b
            policy_for: dict[str, Policy] = {
                _PLAYER1_NAME: player_a,
                _PLAYER2_NAME: player_b,
            }
            a_engine_name = _PLAYER1_NAME
        else:
            engine_first_deck, engine_second_deck = deck_for_b, deck_for_a
            policy_for = {
                _PLAYER1_NAME: player_b,
                _PLAYER2_NAME: player_a,
            }
            a_engine_name = _PLAYER2_NAME

        view = self.engine.start_game(
            engine_first_deck,
            engine_second_deck,
            seed,
            game_id=game_id,
        )
        steps = 0
        last_state_hash = ""
        blacklisted: set[str] = set()
        try:
            while view.terminal is None and steps < _MAX_STEPS_PER_GAME:
                if not view.legal_actions:
                    break
                active_name = view.state.get("activePlayer")
                if not isinstance(active_name, str) or active_name not in policy_for:
                    break
                policy = policy_for[active_name]
                state = GameState(engine_view=view.state)
                candidates = tuple(
                    (la, action_from_wire(la))
                    for la in view.legal_actions
                    if _action_key(la) not in blacklisted
                )
                if not candidates:
                    break
                action, _visits = policy.select_action(state, tuple(a for _, a in candidates))
                wire = action_to_wire(action)
                view = self.engine.apply_action(view.game_id, wire)
                steps += 1
                new_hash = state_hash_of(view.state)
                if new_hash == last_state_hash:
                    blacklisted.add(_action_key(wire))
                else:
                    blacklisted.clear()
                last_state_hash = new_hash
        finally:
            self.engine.close(view.game_id)

        winner_side = _winner_side(view.terminal, a_engine_name=a_engine_name)
        return _GameResult(winner_side=winner_side, steps=steps, a_was_first=a_was_first)


def _action_key(wire: Mapping[str, Any]) -> str:
    if not isinstance(wire, Mapping):
        return ""
    parts = (
        str(wire.get("kind", "")),
        str(wire.get("player", "")),
        str(wire.get("cardId") or wire.get("uuid") or ""),
        str(wire.get("text", "")),
        str(wire.get("arg", "")),
    )
    return "|".join(parts)


def state_hash_of(state: Mapping[str, Any]) -> str:
    return GameState(engine_view=state).content_hash


def _select_deck_pair(
    deck_pool: Sequence[Sequence[str]],
    rng: random.Random,
) -> tuple[Sequence[str], Sequence[str]]:
    if len(deck_pool) == 1:
        return deck_pool[0], deck_pool[0]
    first_idx = rng.randrange(len(deck_pool))
    second_idx = rng.randrange(len(deck_pool) - 1)
    if second_idx >= first_idx:
        second_idx += 1
    return deck_pool[first_idx], deck_pool[second_idx]


def _winner_side(terminal: object, *, a_engine_name: str) -> str | None:
    winner = getattr(terminal, "winner", None) if terminal is not None else None
    if winner is None:
        return None
    return "a" if winner == a_engine_name else "b"


def _build_report(results: Sequence[_GameResult]) -> EvaluationReport:
    n_games = len(results)
    wins_a = sum(1 for r in results if r.winner_side == "a")
    wins_b = sum(1 for r in results if r.winner_side == "b")
    draws = sum(1 for r in results if r.winner_side is None)
    total_steps = sum(r.steps for r in results)

    a_first_results = tuple(r for r in results if r.a_was_first)
    a_second_results = tuple(r for r in results if not r.a_was_first)
    a_first_breakdown = _side_breakdown_for_a(a_first_results)
    a_second_breakdown = _side_breakdown_for_a(a_second_results)
    lower, upper = wilson_score_interval(wins_a, n_games)

    return EvaluationReport(
        n_games=n_games,
        wins_a=wins_a,
        wins_b=wins_b,
        draws=draws,
        total_steps=total_steps,
        ci_95=WilsonInterval(lower=lower, upper=upper),
        a_first=a_first_breakdown,
        a_second=a_second_breakdown,
    )


def _side_breakdown_for_a(results: Sequence[_GameResult]) -> SideBreakdown:
    wins = sum(1 for r in results if r.winner_side == "a")
    losses = sum(1 for r in results if r.winner_side == "b")
    draws = sum(1 for r in results if r.winner_side is None)
    return SideBreakdown(n_games=len(results), wins=wins, losses=losses, draws=draws)
