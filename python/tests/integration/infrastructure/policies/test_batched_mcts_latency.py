from __future__ import annotations

import json
import shutil
import statistics
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.domain.action import action_from_wire
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence

    from helperbot.domain.action import Action


REPO_ROOT = Path(__file__).resolve().parents[5]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"
ARTIFACTS_DIR = REPO_ROOT / "python" / "tests" / "integration" / "_artifacts"

_BATCH_SIZES: tuple[int, ...] = (1, 8, 16, 32)
_SIM_COUNTS: tuple[int, ...] = (100, 400)
_TRIALS_PER_CONFIG = 5
_C_PUCT = 1.0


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


@pytest.fixture(scope="module")
def deck_a() -> list[str]:
    return _load_deck("deck-a.json")


@pytest.fixture(scope="module")
def deck_b() -> list[str]:
    return _load_deck("deck-b.json")


@pytest.fixture(scope="module")
def schema(deck_a: list[str], deck_b: list[str]) -> EncodingSchema:
    vocab = sorted({*deck_a, *deck_b})
    return EncodingSchema(
        card_vocabulary=tuple(CardId(c) for c in vocab),
        card_dim=64,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture(scope="module")
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(42)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


@pytest.fixture
def adapter(node_executable: str, bridge_script_path: Path) -> Iterator[HeadlessEngineAdapter]:
    engine = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        recycle_after_games=64,
    )
    try:
        with engine:
            yield engine
    finally:
        engine.shutdown()


def _resolve_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def _to_domain(legal_actions: Sequence[Mapping[str, Any]]) -> tuple[Action, ...]:
    return tuple(action_from_wire(dict(la)) for la in legal_actions)


@pytest.mark.slow
@pytest.mark.integration
def test_batched_mcts_latency_at_simulation_counts(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
) -> None:
    device = _resolve_device()
    started = adapter.start_game(deck_a, deck_b, seed=20260507, game_id="mcts-batched-latency")

    measurements: list[dict[str, Any]] = []
    try:
        state = GameState(engine_view=dict(started.state))
        domain_actions = _to_domain(started.legal_actions)
        if not domain_actions:
            pytest.skip("no legal actions on game start; latency test cannot run")

        for sims in _SIM_COUNTS:
            for batch_size in _BATCH_SIZES:
                trial_seconds: list[float] = []
                for _ in range(_TRIALS_PER_CONFIG):
                    policy = MctsPolicy(
                        network,
                        engine=adapter,
                        simulations=sims,
                        c_puct=_C_PUCT,
                        device=device,
                        batch_size=batch_size,
                    )
                    policy.set_active_handle(started.game_id)
                    t0 = time.perf_counter()
                    _, visits = policy.select_action(state, domain_actions)
                    elapsed = time.perf_counter() - t0
                    trial_seconds.append(elapsed)
                    if visits is not None:
                        assert sum(visits.counts.values()) == sims
                measurements.append(
                    {
                        "simulations": sims,
                        "batch_size": batch_size,
                        "trials": _TRIALS_PER_CONFIG,
                        "median_seconds": statistics.median(trial_seconds),
                        "min_seconds": min(trial_seconds),
                        "max_seconds": max(trial_seconds),
                        "device": str(device),
                    },
                )
    finally:
        adapter.close(started.game_id)

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    artifact_path = ARTIFACTS_DIR / "mcts-batched-latency.json"
    artifact_path.write_text(json.dumps(measurements, indent=2), encoding="utf-8")

    by_key: dict[tuple[int, int], float] = {
        (m["simulations"], m["batch_size"]): m["median_seconds"] for m in measurements
    }

    base_100_b1 = by_key[(100, 1)]
    base_100_b16 = by_key[(100, 16)]
    base_100_b32 = by_key[(100, 32)]
    speedup_100_b16 = base_100_b1 / base_100_b16 if base_100_b16 > 0 else float("inf")
    speedup_100_b32 = base_100_b1 / base_100_b32 if base_100_b32 > 0 else float("inf")

    assert speedup_100_b16 >= 1.5, (
        f"sims=100 wall-time ratio batch=1/batch=16 = {speedup_100_b16:.2f}x; "
        f"expected >= 1.5x on the action-replay engine path "
        f"(higher targets gated by Path B blob snapshot, see ADR-010). "
        f"measurements: {measurements}"
    )
    assert speedup_100_b32 >= speedup_100_b16, (
        f"batch=32 ({speedup_100_b32:.2f}x) should not be slower than "
        f"batch=16 ({speedup_100_b16:.2f}x); measurements: {measurements}"
    )
