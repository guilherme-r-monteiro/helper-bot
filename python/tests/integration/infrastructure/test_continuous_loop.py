from __future__ import annotations

import json
import multiprocessing as mp
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.ports.game_engine import StateView, Terminal
from helperbot.application.usecases.train_policy import (
    TrainConfig,
    TrainPolicy,
)
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.adapters.disk_checkpoint_store import DiskCheckpointStore
from helperbot.infrastructure.adapters.disk_run_recorder import DiskRunRecorder
from helperbot.infrastructure.adapters.jsonl_metrics_sink import JsonlMetricsSink
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.neural_policy import NeuralPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from helperbot.application.ports.game_engine import GameHandle
    from helperbot.domain.policy import Policy


_PLAYER1 = "player1"
_PLAYER2 = "player2"
_DEPTH_LIMIT = 4
_BRANCHING = 3
_VOCAB_SIZE = 8


class StubContinuousEngine:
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


def make_stub_engine() -> StubContinuousEngine:
    return StubContinuousEngine()


def neural_policy_factory(net: PolicyValueNet) -> Policy:
    device = next(net.parameters()).device
    return NeuralPolicy(net, device=device)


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


def test_continuous_loop_runs_workers_and_promotes(
    tmp_path: Path,
    schema: EncodingSchema,
    network_config: NetworkConfig,
) -> None:
    runs_dir = tmp_path / "runs"
    metrics_path = tmp_path / "metrics.jsonl"

    torch.manual_seed(0)
    eval_opponent = NeuralPolicy(PolicyValueNet(schema, network_config), device="cpu")

    use_case = TrainPolicy(
        engine=StubContinuousEngine(),
        schema=schema,
        checkpoint_store=DiskCheckpointStore(tmp_path / "checkpoints"),
        run_recorder=DiskRunRecorder(runs_dir),
        metrics_sink=JsonlMetricsSink(metrics_path),
        data_collector=eval_opponent,
        eval_player_factory=neural_policy_factory,
        eval_opponent=eval_opponent,
        engine_factory=make_stub_engine,
    )

    config = TrainConfig(
        n_self_play_games=1,
        train_steps=1,
        batch_size=4,
        learning_rate=1e-3,
        network=network_config,
        device="cpu",
        workers=2,
        eval_games=4,
        eval_min_games=2,
        eval_threshold=0.51,
        eval_interval_steps=2,
        replay_capacity=200,
        shutdown_timeout_seconds=15.0,
        max_total_train_steps=6,
        simulations=4,
        c_puct=1.0,
        mcts_batch_size=1,
        worker_max_games=20,
        queue_max_size=64,
        queue_get_timeout=0.05,
    )

    leftover_before = {p.name for p in mp.active_children()}

    result = use_case.execute(
        config=config,
        seed=11,
        deck_pool=(("card-000", "card-001"),),
    )

    leftover_after = {p.name for p in mp.active_children()}

    assert result.n_train_steps >= 1, "trainer should run at least one step"
    assert result.n_self_play_games >= 1, "queue should have produced at least one episode"

    extra = result.summary.extra
    assert extra.get("mode") == "continuous"
    assert extra.get("n_workers") == 2
    assert extra.get("n_promotions", 0) >= 1, (
        "first-promotion relaxed bar must fire at least once in the run"
    )
    assert extra.get("n_worker_errors", 0) == 0, (
        f"workers must not raise: {extra.get('n_worker_errors')!r}"
    )

    new_processes = leftover_after - leftover_before
    helperbot_leftover = {name for name in new_processes if name.startswith("helperbot-worker-")}
    assert not helperbot_leftover, f"orphan worker processes: {helperbot_leftover}"

    summary_path = runs_dir / result.run_id / "summary.json"
    assert summary_path.exists(), "summary.json must be written on shutdown"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["total_steps"] == result.n_train_steps

    current_link = runs_dir / result.run_id / "current_network"
    assert current_link.exists() or current_link.is_symlink(), (
        "current_network symlink must point at the latest published checkpoint"
    )

    metrics_lines = [
        json.loads(line)
        for line in metrics_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    channels = {entry["channel"] for entry in metrics_lines}
    assert "trainer.step" in channels
    assert "worker.episode_completed" in channels
    assert "eval.report" in channels
    assert "network.promoted" in channels
