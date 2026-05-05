from __future__ import annotations

import json
import os
import random
import signal
import time
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.errors import GameAbortedError
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter

from ._helpers import pick_random_action
from .conftest import DECK_FIXTURES_DIR

if TYPE_CHECKING:
    from pathlib import Path

GAMES = 500
RECYCLE_AFTER = 50
EXPECTED_RECYCLES = GAMES // RECYCLE_AFTER
MAX_INTERNAL_ERROR_RATE = 0.01
MAX_ACTIONS_PER_GAME = 5_000


def _load_deck(name: str) -> list[str]:
    raw = json.loads((DECK_FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


def _drive_one_game(
    engine: HeadlessEngineAdapter,
    deck_a: list[str],
    deck_b: list[str],
    seed: int,
) -> str:
    rng = random.Random(seed * 31 + 7)
    started = engine.start_game(deck_a, deck_b, seed=seed, game_id=f"stress-{seed}")
    legal_actions = list(started.legal_actions)
    actions_applied = 0
    try:
        while True:
            if actions_applied >= MAX_ACTIONS_PER_GAME:
                return "max-actions"
            if not legal_actions:
                return "no-legal-actions"
            action = pick_random_action(legal_actions, rng)
            view = engine.apply_action(started.game_id, action)
            actions_applied += 1
            legal_actions = list(view.legal_actions)
            if view.terminal is not None:
                return view.terminal.reason or "terminal-no-reason"
    finally:
        engine.close(started.game_id)


@pytest.mark.integration
@pytest.mark.slow
def test_500_random_games_with_recycling(
    node_executable: str,
    bridge_script_path: Path,
) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    recycle_log: list[int] = []

    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        recycle_after_games=RECYCLE_AFTER,
        on_recycle=recycle_log.append,
    )

    started_at = time.monotonic()
    internal_errors = 0
    completed = 0

    with adapter:
        for game_index in range(GAMES):
            try:
                _drive_one_game(adapter, deck_a, deck_b, seed=game_index + 1)
                completed += 1
            except GameAbortedError:
                internal_errors += 1

    elapsed = time.monotonic() - started_at

    assert completed + internal_errors == GAMES
    assert adapter.recycle_count == EXPECTED_RECYCLES
    assert len(recycle_log) == EXPECTED_RECYCLES
    error_rate = internal_errors / GAMES
    assert error_rate < MAX_INTERNAL_ERROR_RATE, (
        f"internal-error rate {error_rate:.3%} exceeds floor {MAX_INTERNAL_ERROR_RATE:.1%} "
        f"({internal_errors}/{GAMES} games); elapsed={elapsed:.1f}s"
    )


@pytest.mark.integration
def test_subprocess_kill_mid_game_recovers_on_next_start(
    node_executable: str,
    bridge_script_path: Path,
) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    recycle_log: list[int] = []

    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        recycle_after_games=999,
        on_recycle=recycle_log.append,
        frame_timeout_seconds=5.0,
    )

    with adapter:
        started = adapter.start_game(deck_a, deck_b, seed=1, game_id="kill-test")
        assert started.terminal is None

        proc = adapter._proc
        assert proc is not None
        os.kill(proc._proc.pid, signal.SIGKILL)
        time.sleep(0.2)

        action = next(iter(started.legal_actions))
        with pytest.raises(GameAbortedError):
            adapter.apply_action("kill-test", action)

        recovered = adapter.start_game(deck_a, deck_b, seed=2, game_id="recover")
        assert recovered.terminal is None
        assert adapter.recycle_count == 1
        assert recycle_log == [1]
        adapter.close("recover")
