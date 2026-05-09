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
def blob_adapter(node_executable: str, bridge_script_path: Path) -> Iterator[HeadlessEngineAdapter]:
    """RED: HeadlessEngineAdapter must accept snapshot_mode='blob' constructor arg.

    Once 6-002b lands, this fixture yields an adapter whose snapshot/restore
    calls use the blob serializer instead of action-replay.
    """
    engine = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        snapshot_mode="blob",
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
def test_blob_round_trip_at_action_30(blob_adapter: HeadlessEngineAdapter) -> None:
    """RED: blob-mode snapshot/restore round-trip preserves state at depth 30."""
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 142

    summary = _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=30, handle="blob-orig-30")
    blob = blob_adapter.snapshot("blob-orig-30")

    decoded = json.loads(blob.decode("utf-8"))
    assert decoded.get("mode") == "blob", (
        f"blob_adapter.snapshot must emit a mode='blob' blob, got mode={decoded.get('mode')!r}"
    )

    restored = blob_adapter.restore(blob, new_handle="blob-restored-30")
    assert dict(restored.state) == summary["state"], (
        "blob-mode restored state does not match original after 30 actions"
    )
    restored_legal_set = {json.dumps(a, sort_keys=True) for a in restored.legal_actions}
    original_legal_set = {json.dumps(a, sort_keys=True) for a in summary["legal"]}
    assert restored_legal_set == original_legal_set, (
        "blob-mode restored legal actions differ from original"
    )


@pytest.mark.integration
@pytest.mark.slow
def test_blob_round_trip_accepts_next_legal_action(
    blob_adapter: HeadlessEngineAdapter,
) -> None:
    """RED: a blob-restored game can immediately apply its next legal action."""
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 17

    _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=15, handle="blob-mid")
    blob = blob_adapter.snapshot("blob-mid")
    restored = blob_adapter.restore(blob, new_handle="blob-mid-restored")

    assert restored.legal_actions, "blob-restored game has no legal actions but is not terminal"
    next_action = restored.legal_actions[0]
    view = blob_adapter.apply_action(restored.game_id, next_action)
    assert view.state is not None, "applying first legal action after blob restore must succeed"


@pytest.mark.integration
@pytest.mark.slow
def test_blob_double_restore_is_deterministic(blob_adapter: HeadlessEngineAdapter) -> None:
    """RED: restoring the same blob twice produces identical state and identical responses
    to subsequent identical actions."""
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 113

    _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=20, handle="blob-stoch")
    blob = blob_adapter.snapshot("blob-stoch")

    restored_a = blob_adapter.restore(blob, new_handle="blob-stoch-a")
    restored_b = blob_adapter.restore(blob, new_handle="blob-stoch-b")

    assert dict(restored_a.state) == dict(restored_b.state), (
        "two blob restores produced divergent state"
    )

    if restored_a.legal_actions:
        next_action = restored_a.legal_actions[0]
        view_a = blob_adapter.apply_action(restored_a.game_id, next_action)
        view_b = blob_adapter.apply_action(restored_b.game_id, next_action)
        assert dict(view_a.state) == dict(view_b.state), (
            "applying the same action after two blob restores produced divergent state"
        )
