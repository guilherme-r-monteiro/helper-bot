from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.ports.game_engine import StateView, Terminal
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.training._network_distribution import publish_network
from helperbot.infrastructure.training._worker import (
    WorkerEpisode,
    run_one_episode,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from helperbot.application.ports.game_engine import GameHandle


_PLAYER1 = "player1"
_PLAYER2 = "player2"
_DEPTH_LIMIT = 4
_BRANCHING = 3
_VOCAB_SIZE = 8


class _SelfPlayStubEngine:
    def __init__(self) -> None:
        self._handles: dict[str, dict[str, Any]] = {}
        self._counter = 0

    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        del deck_a, deck_b, seed
        handle = game_id or self._next_handle("game")
        self._handles[handle] = {"path": []}
        return self._make_view(handle)

    def observe(self, handle: GameHandle) -> StateView:
        return self._make_view(handle)

    def apply_action(self, handle: GameHandle, action: Mapping[str, Any]) -> StateView:
        del action
        record = self._handles[handle]
        record["path"] = [*record["path"], len(record["path"])]
        return self._make_view(handle)

    def close(self, handle: GameHandle) -> None:
        self._handles.pop(handle, None)

    def snapshot(self, handle: GameHandle) -> bytes:
        return json.dumps({"path": list(self._handles[handle]["path"])}).encode("utf-8")

    def restore(self, blob: bytes, *, new_handle: GameHandle | None = None) -> StateView:
        path = list(json.loads(blob.decode("utf-8"))["path"])
        target = new_handle or self._next_handle("restore")
        self._handles[target] = {"path": path}
        return self._make_view(target)

    def _next_handle(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{self._counter}"

    def _make_view(self, handle: GameHandle) -> StateView:
        path = self._handles[handle]["path"]
        depth = len(path)
        if depth >= _DEPTH_LIMIT:
            return StateView(
                game_id=handle,
                state=_engine_view(depth),
                legal_actions=(),
                terminal=Terminal(winner=_PLAYER1, reason="depth-limit"),
            )
        legal_actions = tuple(
            {
                "kind": "click_card",
                "player": _active_for_depth(depth),
                "cardId": f"card-{(depth + i) % _VOCAB_SIZE:03d}",
                "playable": True,
                "location": "hand",
            }
            for i in range(_BRANCHING)
        )
        return StateView(
            game_id=handle,
            state=_engine_view(depth),
            legal_actions=legal_actions,
            terminal=None,
        )


def _active_for_depth(depth: int) -> str:
    return _PLAYER1 if depth % 2 == 0 else _PLAYER2


def _engine_view(depth: int) -> Mapping[str, Any]:
    return {
        "activePlayer": _active_for_depth(depth),
        "currentPhase": "main",
        "round": 1 + depth,
        "finished": False,
        "players": [_player(_PLAYER1), _player(_PLAYER2)],
    }


def _player(name: str) -> Mapping[str, Any]:
    return {
        "name": name,
        "hand": [f"card-{i:03d}" for i in range(2)],
        "deck": [f"card-{i:03d}" for i in range(2, 4)],
        "discard": [],
        "archives": [],
        "in_play": [f"card-{4:03d}"],
        "amber": 0,
        "chains": 0,
        "keys": 0,
        "handSize": 2,
        "deckSize": 2,
        "discardSize": 0,
        "archivesSize": 0,
        "inPlayCount": 1,
    }


@pytest.fixture
def schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=tuple(CardId(f"card-{i:03d}") for i in range(_VOCAB_SIZE)),
        card_dim=12,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture
def network_config(schema: EncodingSchema) -> NetworkConfig:
    return NetworkConfig(
        card_dim=schema.card_dim,
        hidden_dim=24,
        trunk_hidden=24,
        trunk_layers=1,
    )


@pytest.fixture
def run_dir(tmp_path: Path, schema: EncodingSchema, network_config: NetworkConfig) -> Path:
    torch.manual_seed(0)
    net = PolicyValueNet(schema, network_config)
    publish_network(tmp_path, step=0, state_dict=net.state_dict(), run_id="test-run")
    return tmp_path


def test_worker_returns_episode_with_visits_at_every_step(
    run_dir: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    engine = _SelfPlayStubEngine()
    result = run_one_episode(
        engine=engine,
        schema=schema,
        network_config=network_config,
        run_dir=run_dir,
        seed=11,
        game_id="worker-test-0",
        deck_a=("card-000",),
        deck_b=("card-001",),
        simulations=8,
        c_puct=1.0,
        batch_size=1,
        device="cpu",
    )

    assert isinstance(result, WorkerEpisode)
    assert result.n_steps == _DEPTH_LIMIT
    assert result.winner_side == _PLAYER1
    assert len(result.steps) == _DEPTH_LIMIT
    assert len(result.samples) == _DEPTH_LIMIT
    for step in result.steps:
        assert step.mcts_visits, "every step should have visits"
        assert sum(step.mcts_visits.values()) == 8
    rewards = {sample.reward for sample in result.samples}
    assert rewards <= {-1.0, 1.0}, "samples must carry terminal reward, not 0.0"
    for sample in result.samples:
        assert sample.zone_indices.ndim == 2  # (n_zones, max_zone_size)
        assert sample.scalars.ndim == 1
        assert sample.action_features.ndim == 2  # (n_actions, action_feature_dim)
        assert 0 <= sample.chosen_action_index < sample.action_features.shape[0]


def test_worker_reads_published_network(
    run_dir: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    engine = _SelfPlayStubEngine()
    first = run_one_episode(
        engine=engine,
        schema=schema,
        network_config=network_config,
        run_dir=run_dir,
        seed=1,
        game_id="worker-net-a",
        deck_a=("card-000",),
        deck_b=("card-001",),
        simulations=4,
        device="cpu",
    )
    assert first.n_steps == _DEPTH_LIMIT

    torch.manual_seed(99)
    new_net = PolicyValueNet(schema, network_config)
    publish_network(run_dir, step=1, state_dict=new_net.state_dict(), run_id="test-run")

    second = run_one_episode(
        engine=_SelfPlayStubEngine(),
        schema=schema,
        network_config=network_config,
        run_dir=run_dir,
        seed=1,
        game_id="worker-net-b",
        deck_a=("card-000",),
        deck_b=("card-001",),
        simulations=4,
        device="cpu",
    )
    assert second.n_steps == _DEPTH_LIMIT


def test_worker_heuristic_teacher_mode_filters_samples_to_training_side(
    run_dir: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy  # noqa: PLC0415

    engine = _SelfPlayStubEngine()
    result = run_one_episode(
        engine=engine,
        schema=schema,
        network_config=network_config,
        run_dir=run_dir,
        seed=42,
        game_id="worker-heuristic-teacher",
        deck_a=("card-000",),
        deck_b=("card-001",),
        simulations=4,
        device="cpu",
        opponent_policy_factory=HeuristicPolicy,
        training_side=_PLAYER1,
    )

    assert isinstance(result, WorkerEpisode)
    # _DEPTH_LIMIT moves total; _PLAYER1 moves on even depths (0, 2) — 2 of 4.
    assert result.n_steps == _DEPTH_LIMIT
    assert len(result.steps) == _DEPTH_LIMIT
    assert len(result.samples) == _DEPTH_LIMIT // 2
    # Terminal winner is _PLAYER1 (depth-limit terminal hard-codes it),
    # training side is _PLAYER1, so every emitted sample must be reward = +1.0.
    rewards = {sample.reward for sample in result.samples}
    assert rewards == {1.0}


def test_worker_run_one_episode_validates_opponent_and_training_side_pairing(
    run_dir: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy  # noqa: PLC0415

    engine = _SelfPlayStubEngine()
    # Setting opponent_policy_factory without training_side must raise.
    with pytest.raises(ValueError, match="training_side"):
        run_one_episode(
            engine=engine,
            schema=schema,
            network_config=network_config,
            run_dir=run_dir,
            seed=5,
            game_id="bad-pair-1",
            deck_a=("card-000",),
            deck_b=("card-001",),
            simulations=4,
            device="cpu",
            opponent_policy_factory=HeuristicPolicy,
            training_side=None,
        )
    # Setting training_side without factory must also raise.
    with pytest.raises(ValueError, match="training_side"):
        run_one_episode(
            engine=engine,
            schema=schema,
            network_config=network_config,
            run_dir=run_dir,
            seed=5,
            game_id="bad-pair-2",
            deck_a=("card-000",),
            deck_b=("card-001",),
            simulations=4,
            device="cpu",
            opponent_policy_factory=None,
            training_side=_PLAYER1,
        )


def test_worker_raises_when_no_published_network(
    tmp_path: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    engine = _SelfPlayStubEngine()
    with pytest.raises(RuntimeError, match="current_network"):
        run_one_episode(
            engine=engine,
            schema=schema,
            network_config=network_config,
            run_dir=tmp_path,
            seed=1,
            game_id="worker-missing",
            deck_a=("card-000",),
            deck_b=("card-001",),
            simulations=4,
            device="cpu",
        )


def test_worker_validates_engine_protocol(
    run_dir: Path, schema: EncodingSchema, network_config: NetworkConfig
) -> None:
    class _NoExpand:
        def start_game(
            self, deck_a: object, deck_b: object, seed: int, *, game_id: str | None = None
        ) -> StateView:
            del deck_a, deck_b, seed, game_id
            raise NotImplementedError

        def observe(self, handle: object) -> StateView:
            del handle
            raise NotImplementedError

        def apply_action(self, handle: object, action: object) -> StateView:
            del handle, action
            raise NotImplementedError

        def close(self, handle: object) -> None:
            del handle

    with pytest.raises(TypeError, match="IExpandEngine"):
        run_one_episode(
            engine=_NoExpand(),
            schema=schema,
            network_config=network_config,
            run_dir=run_dir,
            seed=1,
            game_id="worker-noexpand",
            deck_a=("card-000",),
            deck_b=("card-001",),
            simulations=4,
            device="cpu",
        )
