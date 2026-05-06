from __future__ import annotations

import json
import random
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from tests.integration.infrastructure._helpers import pick_random_action

if TYPE_CHECKING:
    from collections.abc import Iterator


REPO_ROOT = Path(__file__).resolve().parents[5]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"


def _load_deck(name: str) -> list[str]:
    raw = json.loads((DECK_FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


@pytest.fixture(scope="module")
def bridge_script_path() -> Path:
    if not BRIDGE_SCRIPT.exists():
        pytest.skip(f"engine-bridge.js not found at {BRIDGE_SCRIPT}")
    return BRIDGE_SCRIPT


@pytest.fixture(scope="module")
def node_executable() -> str:
    node_path = shutil.which("node")
    if node_path is None:
        pytest.skip("node executable not found in PATH")
    return node_path


@pytest.fixture
def adapter(node_executable: str, bridge_script_path: Path) -> Iterator[HeadlessEngineAdapter]:
    engine = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
    )
    try:
        with engine:
            yield engine
    finally:
        engine.shutdown()


def _drive_n_actions(
    engine: HeadlessEngineAdapter,
    deck_a: list[str],
    deck_b: list[str],
    *,
    seed: int,
    n: int,
    handle: str,
) -> dict[str, Any]:
    started = engine.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    rng = random.Random(seed * 31 + 7)
    legal = list(started.legal_actions)
    last_state: dict[str, Any] = dict(started.state)
    actions_applied = 0

    while actions_applied < n:
        if not legal:
            pytest.fail(f"no legal actions at step {actions_applied} for seed={seed}")
        action = pick_random_action(legal, rng)
        view = engine.apply_action(handle, action)
        last_state = dict(view.state)
        legal = list(view.legal_actions)
        actions_applied += 1
        if view.terminal is not None:
            break

    return {"state": last_state, "legal": legal}


@pytest.mark.integration
@pytest.mark.slow
def test_thirty_turn_round_trip(adapter: HeadlessEngineAdapter) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 42

    summary = _drive_n_actions(adapter, deck_a, deck_b, seed=seed, n=30, handle="orig-30")
    blob = adapter.snapshot("orig-30")

    restored = adapter.restore(blob, new_handle="restored-30")

    assert dict(restored.state) == summary["state"], (
        "restored state does not match original after 30 actions"
    )

    restored_legal_set = {json.dumps(a, sort_keys=True) for a in restored.legal_actions}
    original_legal_set = {json.dumps(a, sort_keys=True) for a in summary["legal"]}
    assert restored_legal_set == original_legal_set, "restored legal actions differ from original"


@pytest.mark.integration
@pytest.mark.slow
def test_mid_turn_snapshot_accepts_next_legal_action(adapter: HeadlessEngineAdapter) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 7

    _drive_n_actions(adapter, deck_a, deck_b, seed=seed, n=15, handle="orig-mid")
    blob = adapter.snapshot("orig-mid")
    restored = adapter.restore(blob, new_handle="restored-mid")

    assert restored.legal_actions, "restored game has no legal actions but is not terminal"
    next_action = restored.legal_actions[0]
    view = adapter.apply_action(restored.game_id, next_action)
    assert view.state is not None


@pytest.mark.integration
@pytest.mark.slow
def test_stochastic_resolution_is_deterministic(adapter: HeadlessEngineAdapter) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 13

    _drive_n_actions(adapter, deck_a, deck_b, seed=seed, n=20, handle="orig-stoch")
    blob = adapter.snapshot("orig-stoch")

    restored_a = adapter.restore(blob, new_handle="restored-stoch-a")
    restored_b = adapter.restore(blob, new_handle="restored-stoch-b")

    assert dict(restored_a.state) == dict(restored_b.state), (
        "two restores from the same blob produced divergent state"
    )

    if restored_a.legal_actions:
        next_action = restored_a.legal_actions[0]
        view_a = adapter.apply_action(restored_a.game_id, next_action)
        view_b = adapter.apply_action(restored_b.game_id, next_action)
        assert dict(view_a.state) == dict(view_b.state), (
            "applying the same action after restore produced divergent state"
        )
