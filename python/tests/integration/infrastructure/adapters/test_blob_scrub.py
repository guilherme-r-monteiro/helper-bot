from __future__ import annotations

import json
import random
import shutil
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies._determinization import (
    make_seeded_rng,
    sample_determinization,
)
from helperbot.infrastructure.policies._determinization_bridge import (
    constraints_from_observed_facts,
    determinization_to_wire,
    extract_observed_facts,
)
from tests.integration.infrastructure._helpers import pick_random_action

if TYPE_CHECKING:
    from collections.abc import Iterator


REPO_ROOT = Path(__file__).resolve().parents[5]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"
LATENCY_TRIALS = 25
LATENCY_P99_BUDGET_MS = 100.0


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
) -> dict[str, Any]:
    started = engine.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    rng = random.Random(seed * 31 + 7)
    legal = list(started.legal_actions)
    last_state: dict[str, Any] = dict(started.state)
    actions_applied = 0

    while actions_applied < n:
        if not legal:
            return {"state": last_state, "legal": legal, "applied": actions_applied}
        action = pick_random_action(legal, rng)
        view = engine.apply_action(handle, action)
        last_state = dict(view.state)
        legal = list(view.legal_actions)
        actions_applied += 1
        if view.terminal is not None:
            break

    return {"state": last_state, "legal": legal, "applied": actions_applied}


@pytest.mark.integration
@pytest.mark.slow
def test_identity_scrub_preserves_visible_state(blob_adapter: HeadlessEngineAdapter) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 211
    _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=40, handle="scrub-id-src")
    blob = blob_adapter.snapshot("scrub-id-src")
    facts = extract_observed_facts(json.loads(blob))

    det_wire = {
        "players": [
            {"hand": list(p["hand"]["cardIds"]), "deck": list(p["deck"]["cardIds"])}
            for p in facts["players"]
        ]
    }
    scrubbed = blob_adapter.scrub_snapshot(blob, det_wire)
    facts_after = extract_observed_facts(json.loads(scrubbed))
    for before, after in zip(facts["players"], facts_after["players"], strict=True):
        assert after["hand"]["cardIds"] == before["hand"]["cardIds"]
        assert after["deck"]["cardIds"] == before["deck"]["cardIds"]
        assert after["inPlay"]["cardIds"] == before["inPlay"]["cardIds"]
        assert after["discard"]["cardIds"] == before["discard"]["cardIds"]


@pytest.mark.integration
@pytest.mark.slow
def test_sampled_scrub_round_trip_runs_25_actions(
    blob_adapter: HeadlessEngineAdapter,
) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 313
    _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=50, handle="scrub-sample-src")
    blob = blob_adapter.snapshot("scrub-sample-src")
    facts = extract_observed_facts(json.loads(blob))

    constraints = constraints_from_observed_facts(facts, perspective_player_index=0)
    determinization = sample_determinization(constraints, make_seeded_rng(7777))
    det_wire = determinization_to_wire(determinization)
    scrubbed_blob = blob_adapter.scrub_snapshot(blob, det_wire)

    facts_after = extract_observed_facts(json.loads(scrubbed_blob))
    expected_p1_hand_multiset = sorted(det_wire["players"][1]["hand"])
    actual_p1_hand_multiset = sorted(facts_after["players"][1]["hand"]["cardIds"])
    assert actual_p1_hand_multiset == expected_p1_hand_multiset

    restored = blob_adapter.restore(scrubbed_blob, new_handle="scrub-sample-restored")
    rng = random.Random(seed * 13 + 5)
    legal = list(restored.legal_actions)
    actions = 0
    while actions < 25:
        if not legal:
            break
        action = pick_random_action(legal, rng)
        view = blob_adapter.apply_action("scrub-sample-restored", action)
        actions += 1
        legal = list(view.legal_actions)
        if view.terminal is not None:
            break
    assert actions > 0


@pytest.mark.integration
@pytest.mark.slow
def test_scrub_snapshot_p99_under_100ms(blob_adapter: HeadlessEngineAdapter) -> None:
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    seed = 419
    _drive_n_actions(blob_adapter, deck_a, deck_b, seed=seed, n=60, handle="scrub-perf-src")
    blob = blob_adapter.snapshot("scrub-perf-src")
    facts = extract_observed_facts(json.loads(blob))
    constraints = constraints_from_observed_facts(facts, perspective_player_index=0)

    samples_ms: list[float] = []
    for trial in range(LATENCY_TRIALS):
        det = sample_determinization(constraints, make_seeded_rng(1000 + trial))
        wire = determinization_to_wire(det)
        t0 = time.perf_counter()
        blob_adapter.scrub_snapshot(blob, wire)
        samples_ms.append((time.perf_counter() - t0) * 1000.0)

    samples_ms.sort()
    p99 = samples_ms[int(0.99 * (len(samples_ms) - 1))]
    assert p99 < LATENCY_P99_BUDGET_MS, (
        f"scrub_snapshot p99 {p99:.2f}ms exceeded {LATENCY_P99_BUDGET_MS}ms budget; "
        f"samples (ms): min={samples_ms[0]:.2f}, median={samples_ms[len(samples_ms) // 2]:.2f}, "
        f"max={samples_ms[-1]:.2f}"
    )
