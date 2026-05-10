from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import torch

from helperbot.domain.action import action_from_wire
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy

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


@pytest.fixture(scope="module")
def decks() -> tuple[list[str], list[str]]:
    return _load_deck("deck-a.json"), _load_deck("deck-b.json")


@pytest.fixture(scope="module")
def schema(decks: tuple[list[str], list[str]]) -> EncodingSchema:
    deck_a, deck_b = decks
    vocab = sorted({*deck_a, *deck_b})
    return EncodingSchema(
        card_vocabulary=tuple(CardId(c) for c in vocab),
        card_dim=64,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture(scope="module")
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(2026_05_10)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


def _make_adapter(
    node_executable: str,
    bridge_script_path: Path,
    *,
    snapshot_mode: str,
) -> HeadlessEngineAdapter:
    return HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        snapshot_mode=snapshot_mode,
    )


def _run_select_action(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
    *,
    seed: int,
    handle: str,
    simulations: int,
) -> tuple[dict[int, int], int]:
    view = adapter.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    policy = MctsPolicy(
        network,
        engine=adapter,
        simulations=simulations,
        c_puct=1.5,
        device=torch.device("cpu"),
    )
    policy.set_active_handle(handle)
    legal = tuple(action_from_wire(dict(la)) for la in view.legal_actions)
    observation = GameState(engine_view=dict(view.state))
    _, visits = policy.select_action(observation, legal)
    counts = dict(visits.counts) if visits is not None else {}
    adapter.close(handle)
    return counts, len(legal)


@pytest.mark.integration
def test_mcts_handle_mode_matches_blob_mode_visits(
    node_executable: str,
    bridge_script_path: Path,
    network: PolicyValueNet,
    decks: tuple[list[str], list[str]],
) -> None:
    deck_a, deck_b = decks
    seed = 31337
    sims = 12

    blob_adapter = _make_adapter(node_executable, bridge_script_path, snapshot_mode="blob")
    handle_adapter = _make_adapter(node_executable, bridge_script_path, snapshot_mode="handle")

    try:
        with blob_adapter:
            blob_visits, blob_legal_len = _run_select_action(
                blob_adapter,
                network,
                deck_a,
                deck_b,
                seed=seed,
                handle="blob-mode",
                simulations=sims,
            )
        with handle_adapter:
            handle_visits, handle_legal_len = _run_select_action(
                handle_adapter,
                network,
                deck_a,
                deck_b,
                seed=seed,
                handle="handle-mode",
                simulations=sims,
            )
    finally:
        blob_adapter.shutdown()
        handle_adapter.shutdown()

    assert handle_legal_len == blob_legal_len
    assert handle_visits == blob_visits


@pytest.mark.integration
def test_mcts_handle_mode_releases_snapshot_cache(
    node_executable: str,
    bridge_script_path: Path,
    network: PolicyValueNet,
    decks: tuple[list[str], list[str]],
) -> None:
    deck_a, deck_b = decks

    adapter = _make_adapter(node_executable, bridge_script_path, snapshot_mode="handle")
    try:
        with adapter:
            view = adapter.start_game(deck_a, deck_b, seed=1234, game_id="release-test")
            blob = adapter.snapshot("release-test")
            assert blob, "expected non-empty snapshot bytes"
            decoded = json.loads(blob.decode("utf-8"))
            assert decoded["mode"] == "ref"
            adapter.release_snapshot(blob)
            # After release, attempting to restore should now fail because the
            # handle is gone from the bridge's cache.
            from helperbot.domain.errors import GameAbortedError  # noqa: PLC0415

            with pytest.raises(GameAbortedError):
                adapter.restore(blob, new_handle="post-release")
            adapter.close("release-test")
            _ = view
    finally:
        adapter.shutdown()
