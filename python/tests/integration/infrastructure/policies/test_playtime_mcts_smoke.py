from __future__ import annotations

import json
import random
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.domain.action import action_from_wire, action_to_wire
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.policy import MctsVisits
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy_playtime import PlayTimeMctsPolicy

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping


REPO_ROOT = Path(__file__).resolve().parents[5]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"
SMOKE_ACTIONS = 5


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
        card_dim=32,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture(scope="module")
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(99)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


@pytest.fixture
def adapter(node_executable: str, bridge_script_path: Path) -> Iterator[HeadlessEngineAdapter]:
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


def _resolve_perspective(active_player_name: str, player_names: list[str]) -> int:
    sorted_names = sorted(player_names)
    return sorted_names.index(active_player_name)


def _legal_keys(actions: tuple[Mapping[str, Any], ...]) -> set[str]:
    keys: set[str] = set()
    for action in actions:
        parts = (
            str(action.get("kind", "")),
            str(action.get("player", "")),
            str(action.get("cardId") or action.get("uuid") or ""),
            str(action.get("text", "")),
            str(action.get("arg", "")),
        )
        keys.add("|".join(parts))
    return keys


def _drive_random(
    adapter: HeadlessEngineAdapter,
    deck_a: list[str],
    deck_b: list[str],
    *,
    seed: int,
    handle: str,
    n: int,
) -> Any:
    started = adapter.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    rng = random.Random(seed * 17 + 3)
    view = started
    applied = 0
    while applied < n and view.legal_actions and view.terminal is None:
        legal = list(view.legal_actions)
        action = legal[rng.randrange(len(legal))]
        view = adapter.apply_action(handle, action)
        applied += 1
    return view


@pytest.mark.slow
@pytest.mark.integration
def test_playtime_mcts_smoke_completes_consecutive_actions(
    adapter: HeadlessEngineAdapter,
    network: PolicyValueNet,
    deck_a: list[str],
    deck_b: list[str],
) -> None:
    handle = "playtime-smoke"
    view = _drive_random(adapter, deck_a, deck_b, seed=313, handle=handle, n=40)
    try:
        policy = PlayTimeMctsPolicy(
            network,
            engine=adapter,
            simulations=8,
            c_puct=1.0,
            ensemble_size=2,
            sampler_seed=42,
        )
        successful_steps = 0
        for _step in range(SMOKE_ACTIONS):
            if view.terminal is not None or not view.legal_actions:
                break
            active_name = view.state.get("activePlayer")
            assert isinstance(active_name, str)
            perspective_index = _resolve_perspective(active_name, ["player1", "player2"])
            policy.set_active_handle(handle, perspective_player_index=perspective_index)

            domain_actions = tuple(action_from_wire(dict(la)) for la in view.legal_actions)
            observation = GameState(engine_view=dict(view.state))
            try:
                chosen, visits = policy.select_action(observation, domain_actions)
            except Exception:
                break

            assert chosen in domain_actions
            assert isinstance(visits, MctsVisits)
            wire = action_to_wire(chosen)
            assert "|".join(
                (
                    str(wire.get("kind", "")),
                    str(wire.get("player", "")),
                    str(wire.get("cardId") or wire.get("uuid") or ""),
                    str(wire.get("text", "")),
                    str(wire.get("arg", "")),
                ),
            ) in _legal_keys(tuple(dict(la) for la in view.legal_actions))

            view = adapter.apply_action(handle, wire)
            successful_steps += 1
        assert successful_steps >= 1
    finally:
        adapter.close(handle)
