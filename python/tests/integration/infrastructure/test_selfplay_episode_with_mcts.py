from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.ports.game_engine import StateView, Terminal
from helperbot.application.ports.run_recorder import RunId
from helperbot.application.usecases.train_policy import TrainPolicy
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.policy import MctsVisits
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

    from helperbot.application.ports.checkpoint_store import Checkpoint, CheckpointId
    from helperbot.application.ports.game_engine import GameHandle
    from helperbot.application.ports.metrics_sink import MetricEvent
    from helperbot.application.ports.run_recorder import RunMetadata, RunSummary


_PLAYER1 = "player1"
_PLAYER2 = "player2"
_SIMULATIONS = 8
_DEPTH_LIMIT = 6
_BRANCHING = 3
_VOCAB_SIZE = 12


class _SelfPlayStubEngine:
    def __init__(self, *, branching: int = _BRANCHING, depth_limit: int = _DEPTH_LIMIT) -> None:
        self._branching = branching
        self._depth_limit = depth_limit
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

    def apply_action(
        self,
        handle: GameHandle,
        action: Mapping[str, Any],
    ) -> StateView:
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
        terminal: Terminal | None
        legal_actions: tuple[Mapping[str, Any], ...]
        if depth >= self._depth_limit:
            terminal = Terminal(winner=_PLAYER1, reason="depth-limit")
            legal_actions = ()
        else:
            terminal = None
            legal_actions = tuple(
                {
                    "kind": "click_card",
                    "player": _active_for_depth(depth),
                    "cardId": f"card-{(depth + i) % _VOCAB_SIZE:03d}",
                    "playable": True,
                    "location": "hand",
                }
                for i in range(self._branching)
            )
        return StateView(
            game_id=handle,
            state=_engine_view(depth),
            legal_actions=legal_actions,
            terminal=terminal,
        )


def _active_for_depth(depth: int) -> str:
    return _PLAYER1 if depth % 2 == 0 else _PLAYER2


def _engine_view(depth: int) -> Mapping[str, Any]:
    return {
        "activePlayer": _active_for_depth(depth),
        "currentPhase": "main",
        "round": 1 + depth,
        "finished": False,
        "players": [
            _player_view(_PLAYER1),
            _player_view(_PLAYER2),
        ],
    }


def _player_view(name: str) -> Mapping[str, Any]:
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


class _NullCheckpointStore:
    def save(self, checkpoint: Checkpoint, *, checkpoint_id: CheckpointId) -> Path:
        del checkpoint
        return Path("/dev/null") / str(checkpoint_id)

    def load(self, checkpoint_id: CheckpointId) -> Checkpoint:
        del checkpoint_id
        raise NotImplementedError

    def list(self) -> Iterable[CheckpointId]:
        return ()

    def path_for(self, checkpoint_id: CheckpointId) -> Path:
        return Path("/dev/null") / str(checkpoint_id)


class _NullRunRecorder:
    def start_run(self, metadata: RunMetadata, *, run_id: RunId | None = None) -> RunId:
        del metadata
        return run_id or RunId("test-run")

    def finalize(self, run_id: RunId, summary: RunSummary) -> None:
        del run_id, summary

    def append_metric(self, run_id: RunId, event: MetricEvent) -> None:
        del run_id, event

    def path_for(self, run_id: RunId) -> Path:
        return Path("/dev/null") / str(run_id)


class _NullMetricsSink:
    def emit(self, event: MetricEvent) -> None:
        del event

    def close(self) -> None:
        return None


@pytest.fixture
def schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=tuple(CardId(f"card-{i:03d}") for i in range(_VOCAB_SIZE)),
        card_dim=16,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(0)
    return PolicyValueNet(
        schema,
        NetworkConfig(card_dim=schema.card_dim, hidden_dim=32, trunk_hidden=32, trunk_layers=1),
    )


@pytest.fixture
def stub_engine() -> _SelfPlayStubEngine:
    return _SelfPlayStubEngine()


def _make_train_policy(
    engine: _SelfPlayStubEngine,
    schema: EncodingSchema,
    *,
    data_collector: object,
) -> TrainPolicy:
    return TrainPolicy(
        engine=engine,
        schema=schema,
        data_collector=data_collector,  # type: ignore[arg-type]
        checkpoint_store=_NullCheckpointStore(),
        run_recorder=_NullRunRecorder(),
        metrics_sink=_NullMetricsSink(),
    )


def test_mcts_self_play_records_visits_for_every_step(
    stub_engine: _SelfPlayStubEngine,
    schema: EncodingSchema,
    network: PolicyValueNet,
) -> None:
    policy = MctsPolicy(
        network,
        engine=stub_engine,
        simulations=_SIMULATIONS,
        c_puct=1.0,
        device="cpu",
    )
    train_policy = _make_train_policy(stub_engine, schema, data_collector=policy)

    samples, winner_side, steps = train_policy._play_one_game(
        net=network,
        deck_a=("card-000",),
        deck_b=("card-001",),
        seed=7,
        game_id="mcts-selfplay-0",
    )

    assert steps == _DEPTH_LIMIT
    assert winner_side == _PLAYER1
    assert len(samples) == _DEPTH_LIMIT
    for sample in samples:
        assert isinstance(sample.mcts_visits, MctsVisits)
        total_visits = sum(sample.mcts_visits.counts.values())
        assert total_visits == _SIMULATIONS
        assert set(sample.mcts_visits.counts.keys()) == set(range(_BRANCHING))


def test_random_self_play_records_no_visits(
    stub_engine: _SelfPlayStubEngine,
    schema: EncodingSchema,
    network: PolicyValueNet,
) -> None:
    del network
    policy = RandomPolicy.from_seed(13)
    train_policy = _make_train_policy(stub_engine, schema, data_collector=policy)

    train_net = PolicyValueNet(
        schema,
        NetworkConfig(card_dim=schema.card_dim, hidden_dim=32, trunk_hidden=32, trunk_layers=1),
    )
    samples, _, steps = train_policy._play_one_game(
        net=train_net,
        deck_a=("card-000",),
        deck_b=("card-001",),
        seed=21,
        game_id="random-selfplay-0",
    )

    assert steps == _DEPTH_LIMIT
    assert len(samples) == _DEPTH_LIMIT
    for sample in samples:
        assert sample.mcts_visits is None
