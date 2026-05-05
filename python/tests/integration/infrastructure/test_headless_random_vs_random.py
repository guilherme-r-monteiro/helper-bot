from __future__ import annotations

import json
import random
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.domain.errors import GameAbortedError

from ._helpers import pick_random_action
from .conftest import DECK_FIXTURES_DIR, REPO_ROOT

if TYPE_CHECKING:
    from pathlib import Path

    from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter

ARTIFACTS_DIR = REPO_ROOT / "python" / "tests" / "integration" / "_artifacts"
SEEDS = (1, 7, 13, 42, 99)
MAX_ACTIONS = 5_000


def _load_deck(name: str) -> list[str]:
    path = DECK_FIXTURES_DIR / name
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


def _write_artifact(seed: int, lines: list[dict[str, Any]]) -> Path:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    path = ARTIFACTS_DIR / f"headless-random-vs-random-seed-{seed}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for entry in lines:
            fh.write(json.dumps(entry, separators=(",", ":")))
            fh.write("\n")
    return path


@pytest.mark.integration
@pytest.mark.parametrize("seed", SEEDS)
def test_headless_random_vs_random(
    headless_engine: HeadlessEngineAdapter,
    seed: int,
) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    rng = random.Random(seed * 31 + 7)

    started = headless_engine.start_game(deck_a, deck_b, seed=seed, game_id=f"py-rvr-{seed}")
    assert started.terminal is None
    assert started.legal_actions, "no legal actions on game start"

    artifact: list[dict[str, Any]] = [
        {"event": "game_started", "game_id": started.game_id, "state": dict(started.state)}
    ]

    legal_actions = list(started.legal_actions)
    actions_applied = 0
    terminal = None

    try:
        while terminal is None:
            assert actions_applied < MAX_ACTIONS, (
                f"exceeded MAX_ACTIONS={MAX_ACTIONS} for seed={seed}"
            )
            assert legal_actions, "no legal actions but game not terminal"

            action = pick_random_action(legal_actions, rng)
            artifact.append({"action": dict(action)})

            view = headless_engine.apply_action(started.game_id, action)
            artifact.append(
                {
                    "event": "state",
                    "state": dict(view.state),
                    "terminal": (
                        {"winner": view.terminal.winner, "reason": view.terminal.reason}
                        if view.terminal is not None
                        else None
                    ),
                }
            )

            actions_applied += 1
            legal_actions = list(view.legal_actions)
            terminal = view.terminal
    except GameAbortedError as exc:
        artifact.append({"aborted": str(exc)})
        path = _write_artifact(seed, artifact)
        pytest.fail(f"GameAbortedError for seed={seed}: {exc}; artifact={path}")
    finally:
        headless_engine.close(started.game_id)

    assert terminal is not None
    assert isinstance(terminal.winner, str)
    assert terminal.winner
    assert terminal.reason in {
        "keys",
        "concede",
        "amber after time",
        "keys after time",
        "creatures after time",
        "chains after time",
        "first player after time",
    }

    path = _write_artifact(seed, artifact)
    assert path.stat().st_size > 0
    for line in path.read_text(encoding="utf-8").splitlines():
        json.loads(line)
