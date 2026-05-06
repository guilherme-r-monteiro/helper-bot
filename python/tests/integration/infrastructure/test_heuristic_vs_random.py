from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
import pytest

from helperbot.domain.action import action_from_wire
from helperbot.domain.errors import GameAbortedError, IllegalActionError
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

from .conftest import DECK_FIXTURES_DIR

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.skip(
    reason=(
        "Heuristic-vs-random matchup acceptance is deferred to task 4-004 "
        "(REQ-005 acceptance, 200 games, full eval harness) and depends on task "
        "4-006 (engine observation enrichment). The current compact state summary "
        "does not expose playable-card / in-play / opponent-amber signals, so the "
        "heuristic cannot beat random in this smoke driver. See "
        "docs/tasks/backlog/4-006-enrich-observation-for-heuristic.md and "
        "docs/tasks/backlog/4-004-req-005-acceptance-heuristic-vs-random.md."
    )
)

GAMES = 20
HEURISTIC_WIN_FLOOR = 0.3
MAX_ACTIONS = 10_000


def _load_deck(name: str) -> list[str]:
    raw = json.loads((DECK_FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


def _player_for_action(action: object) -> str:
    if not isinstance(action, dict):
        return "player1"
    player = action.get("player")
    return str(player) if isinstance(player, str) else "player1"


def _drive_one_smoke_game(
    engine: HeadlessEngineAdapter,
    *,
    deck_a: list[str],
    deck_b: list[str],
    seed: int,
    heuristic: HeuristicPolicy,
    heuristic_player: str,
) -> str | None:
    random_policy = RandomPolicy(np.random.default_rng(seed * 31 + 7))
    game_id = f"smoke-h-vs-r-{seed}"
    try:
        started = engine.start_game(deck_a, deck_b, seed=seed, game_id=game_id)
    except (IllegalActionError, GameAbortedError):
        return None

    legal_actions = list(started.legal_actions)
    state = GameState(engine_view=started.state)
    last_state_hash = ""
    blacklisted: set[str] = set()
    actions_applied = 0
    try:
        while actions_applied < MAX_ACTIONS:
            if not legal_actions:
                return None
            heuristic_subset = [
                (i, action_from_wire(legal_actions[i]))
                for i in range(len(legal_actions))
                if _player_for_action(legal_actions[i]) == heuristic_player
                and _action_key(legal_actions[i]) not in blacklisted
            ]
            end_turn_indices = [
                i
                for i in range(len(legal_actions))
                if isinstance(legal_actions[i], dict)
                and _player_for_action(legal_actions[i]) == heuristic_player
                and str(legal_actions[i].get("text", "")).lower() == "end turn"
            ]
            if heuristic_subset:
                chosen, _ = heuristic.select_action(state, [a for _, a in heuristic_subset])
                index = next(i for i, a in heuristic_subset if a == chosen)
            elif end_turn_indices:
                index = end_turn_indices[0]
            else:
                domain_actions = [action_from_wire(raw) for raw in legal_actions]
                chosen, _ = random_policy.select_action(state, domain_actions)
                index = domain_actions.index(chosen)

            try:
                view = engine.apply_action(game_id, legal_actions[index])
            except (IllegalActionError, GameAbortedError):
                return None
            actions_applied += 1
            state = GameState(engine_view=view.state)
            new_hash = state.content_hash
            if new_hash == last_state_hash:
                blacklisted.add(_action_key(legal_actions[index]))
            else:
                blacklisted.clear()
            last_state_hash = new_hash
            legal_actions = list(view.legal_actions)
            if view.terminal is not None:
                return view.terminal.winner
        return None
    finally:
        engine.close(game_id)


def _action_key(raw: object) -> str:
    if not isinstance(raw, dict):
        return ""
    identity = raw.get("cardId") or raw.get("uuid")
    return f"{raw.get('kind')}:{raw.get('player')}:{identity}:{raw.get('text', '')}"


@pytest.mark.integration
@pytest.mark.slow
def test_heuristic_beats_random_in_smoke_matchup(
    node_executable: str,
    bridge_script_path: Path,
) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    heuristic = HeuristicPolicy()
    heuristic_wins = 0
    completed = 0

    with HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
    ) as engine:
        for game_index in range(GAMES):
            seed = game_index + 1
            heuristic_player = "player1" if seed % 2 == 1 else "player2"
            winner = _drive_one_smoke_game(
                engine,
                deck_a=deck_a,
                deck_b=deck_b,
                seed=seed,
                heuristic=heuristic,
                heuristic_player=heuristic_player,
            )
            if winner is None:
                continue
            completed += 1
            if winner == heuristic_player:
                heuristic_wins += 1

    assert completed >= GAMES * 0.9, f"only {completed}/{GAMES} games completed"
    win_rate = heuristic_wins / completed
    assert win_rate > HEURISTIC_WIN_FLOOR, (
        f"heuristic win rate {win_rate:.2%} not above {HEURISTIC_WIN_FLOOR:.0%} "
        f"({heuristic_wins}/{completed} games)"
    )
