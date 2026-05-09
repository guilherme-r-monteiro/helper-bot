from __future__ import annotations

import json
import random
import shutil
import time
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

ARTIFACT_PATH = (
    REPO_ROOT / "python" / "tests" / "integration" / "_artifacts" / "blob-snapshot-latency.json"
)

DEPTHS = [0, 100, 400, 800]
TRIALS_PER_DEPTH = 30
P99_BUDGET_MS = 50.0
END_TO_END_BUDGET_P99_MS = 100.0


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
) -> None:
    started = engine.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    rng = random.Random(seed * 31 + 7)
    legal = list(started.legal_actions)
    actions_applied = 0
    while actions_applied < n:
        if not legal:
            return
        action = pick_random_action(legal, rng)
        view = engine.apply_action(handle, action)
        legal = list(view.legal_actions)
        actions_applied += 1
        if view.terminal is not None:
            return


def _percentile(samples: list[float], p: float) -> float:
    if not samples:
        return float("nan")
    sorted_samples = sorted(samples)
    idx = min(len(sorted_samples) - 1, int(len(sorted_samples) * p))
    return sorted_samples[idx]


@pytest.mark.integration
@pytest.mark.slow
def test_blob_restore_latency_under_p99_budget(blob_adapter: HeadlessEngineAdapter) -> None:
    """RED: blob-mode end-to-end snapshot/restore latency must be < 100ms p99
    at all action depths in {0, 100, 400, 800}.

    Persists a latency artifact that subsequent runs can diff.
    """
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    table: dict[str, Any] = {
        "schema": 1,
        "snapshot_mode": "blob",
        "depths": DEPTHS,
        "trials_per_depth": TRIALS_PER_DEPTH,
        "p99_budget_ms": END_TO_END_BUDGET_P99_MS,
        "results": {},
    }

    for depth in DEPTHS:
        source_handle = f"latency-source-{depth}"
        _drive_n_actions(
            blob_adapter, deck_a, deck_b, seed=200 + depth, n=depth, handle=source_handle
        )
        blob = blob_adapter.snapshot(source_handle)

        restore_samples_ms: list[float] = []
        snapshot_samples_ms: list[float] = []
        for trial in range(TRIALS_PER_DEPTH):
            t0 = time.perf_counter()
            restored = blob_adapter.restore(blob, new_handle=f"latency-restore-{depth}-{trial}")
            t1 = time.perf_counter()
            restore_samples_ms.append((t1 - t0) * 1000.0)

            t2 = time.perf_counter()
            _ = blob_adapter.snapshot(restored.game_id)
            t3 = time.perf_counter()
            snapshot_samples_ms.append((t3 - t2) * 1000.0)

            blob_adapter.close(restored.game_id)

        restore_p50 = _percentile(restore_samples_ms, 0.5)
        restore_p99 = _percentile(restore_samples_ms, 0.99)
        snapshot_p50 = _percentile(snapshot_samples_ms, 0.5)
        snapshot_p99 = _percentile(snapshot_samples_ms, 0.99)

        table["results"][str(depth)] = {
            "restore_p50_ms": restore_p50,
            "restore_p99_ms": restore_p99,
            "snapshot_p50_ms": snapshot_p50,
            "snapshot_p99_ms": snapshot_p99,
            "n_samples": len(restore_samples_ms),
        }

        assert restore_p99 < END_TO_END_BUDGET_P99_MS, (
            f"depth={depth}: blob-mode end-to-end restore p99 = {restore_p99:.2f} ms "
            f">= budget {END_TO_END_BUDGET_P99_MS} ms"
        )

    ARTIFACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT_PATH.write_text(json.dumps(table, indent=2, sort_keys=True))


@pytest.mark.integration
@pytest.mark.slow
def test_blob_restore_does_not_grow_with_depth(blob_adapter: HeadlessEngineAdapter) -> None:
    """RED: blob-mode restore p50 at depth 800 must be within 3x of restore p50 at depth 0.

    Asymptotic complexity check — under action-replay restore would grow ~linearly
    with depth (50ms at depth=0 vs 10s+ at depth=800). Blob mode should be O(state size),
    which is roughly bounded by deck and play-area sizes regardless of how the state was reached.
    """
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    p50s: dict[int, float] = {}
    for depth in (0, 800):
        source_handle = f"asymp-source-{depth}"
        _drive_n_actions(
            blob_adapter, deck_a, deck_b, seed=400 + depth, n=depth, handle=source_handle
        )
        blob = blob_adapter.snapshot(source_handle)
        samples_ms: list[float] = []
        for trial in range(20):
            t0 = time.perf_counter()
            restored = blob_adapter.restore(blob, new_handle=f"asymp-restore-{depth}-{trial}")
            t1 = time.perf_counter()
            samples_ms.append((t1 - t0) * 1000.0)
            blob_adapter.close(restored.game_id)
        p50s[depth] = _percentile(samples_ms, 0.5)

    ratio = p50s[800] / max(p50s[0], 0.1)
    assert ratio < 3.0, (
        f"blob-mode restore p50 at depth=800 ({p50s[800]:.2f} ms) is more than 3x "
        f"depth=0 ({p50s[0]:.2f} ms); restore appears to scale with action depth"
    )
