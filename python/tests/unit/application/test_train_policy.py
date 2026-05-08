from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.ports.game_engine import StateView, Terminal
from helperbot.application.ports.run_recorder import RunId
from helperbot.application.usecases.train_policy import (
    TrainConfig,
    TrainPolicy,
    seed_everything,
)
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.policies._network import NetworkConfig

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from helperbot.application.ports.checkpoint_store import Checkpoint, CheckpointId
    from helperbot.application.ports.metrics_sink import MetricEvent
    from helperbot.application.ports.run_recorder import RunMetadata, RunSummary
    from helperbot.domain.action import Action


_DECK_A = ("deck-a-card",)
_DECK_B = ("deck-b-card",)


@dataclass
class _StubEngine:
    schema: EncodingSchema
    max_steps_per_game: int = 4
    games_played: int = 0
    _state_for: dict[str, dict[str, Any]] = field(default_factory=dict)
    _step_count: dict[str, int] = field(default_factory=dict)

    def start_game(
        self,
        deck_a: Sequence[str],
        deck_b: Sequence[str],
        seed: int,
        *,
        game_id: str | None = None,
    ) -> StateView:
        del deck_a, deck_b, seed
        handle = game_id or f"game-{self.games_played}"
        self.games_played += 1
        self._step_count[handle] = 0
        state = self._make_state(active="player1")
        self._state_for[handle] = state
        return StateView(
            game_id=handle,
            state=state,
            legal_actions=self._legal_actions(),
            terminal=None,
        )

    def observe(self, handle: str) -> StateView:
        state = self._state_for[handle]
        steps = self._step_count[handle]
        terminal = self._maybe_terminal(handle, steps)
        return StateView(
            game_id=handle,
            state=state,
            legal_actions=() if terminal else self._legal_actions(),
            terminal=terminal,
        )

    def apply_action(self, handle: str, action: Mapping[str, Any]) -> StateView:
        del action
        self._step_count[handle] += 1
        steps = self._step_count[handle]
        terminal = self._maybe_terminal(handle, steps)
        active = "player2" if steps % 2 == 1 else "player1"
        new_state = self._make_state(active=active, step=steps)
        self._state_for[handle] = new_state
        return StateView(
            game_id=handle,
            state=new_state,
            legal_actions=() if terminal else self._legal_actions(),
            terminal=terminal,
        )

    def close(self, handle: str) -> None:
        self._state_for.pop(handle, None)
        self._step_count.pop(handle, None)

    def _legal_actions(self) -> tuple[Mapping[str, Any], ...]:
        cards = self.schema.card_vocabulary
        return (
            {"kind": "click_card", "cardId": cards[0], "playable": True},
            {"kind": "click_card", "cardId": cards[1], "playable": True},
            {"kind": "menu_button", "text": "End Turn"},
        )

    def _maybe_terminal(self, handle: str, steps: int) -> Terminal | None:
        if steps < self.max_steps_per_game:
            return None
        winner = "player1" if (self.games_played + steps) % 2 == 0 else "player2"
        return Terminal(winner=winner, reason="test-terminal")

    def _make_state(self, *, active: str, step: int = 0) -> dict[str, Any]:
        cards = self.schema.card_vocabulary
        return {
            "activePlayer": active,
            "currentPhase": "main",
            "round": 1,
            "finished": False,
            "step": step,
            "players": [
                {
                    "name": "player1",
                    "hand": [cards[0]],
                    "deck": [cards[1]],
                    "discard": [],
                    "archives": [],
                    "in_play": [],
                    "amber": 0,
                    "chains": 0,
                    "keys": 0,
                    "handSize": 1,
                    "deckSize": 1,
                    "discardSize": 0,
                    "archivesSize": 0,
                    "inPlayCount": 0,
                },
                {
                    "name": "player2",
                    "hand": [cards[2]],
                    "deck": [cards[1]],
                    "discard": [],
                    "archives": [],
                    "in_play": [],
                    "amber": 0,
                    "chains": 0,
                    "keys": 0,
                    "handSize": 1,
                    "deckSize": 1,
                    "discardSize": 0,
                    "archivesSize": 0,
                    "inPlayCount": 0,
                },
            ],
        }


@dataclass
class _AlwaysFirstActionPolicy:
    def select_action(
        self,
        observation: object,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, None]:
        del observation, simulations
        return legal_actions[0], None


@dataclass
class _RecordingCheckpointStore:
    saved: list[tuple[Checkpoint, CheckpointId]] = field(default_factory=list)

    def save(self, checkpoint: Checkpoint, *, checkpoint_id: CheckpointId) -> Path:
        self.saved.append((checkpoint, checkpoint_id))
        return Path(f"/fake/{checkpoint_id}.pt")

    def load(self, checkpoint_id: CheckpointId) -> Checkpoint:
        for ckpt, cid in self.saved:
            if cid == checkpoint_id:
                return ckpt
        raise FileNotFoundError(checkpoint_id)

    def list(self) -> tuple[CheckpointId, ...]:
        return tuple(cid for _, cid in self.saved)

    def path_for(self, checkpoint_id: CheckpointId) -> Path:
        return Path(f"/fake/{checkpoint_id}.pt")


@dataclass
class _RecordingRunRecorder:
    started: list[tuple[RunMetadata, RunId | None]] = field(default_factory=list)
    finalized: list[tuple[RunId, RunSummary]] = field(default_factory=list)

    def start_run(self, metadata: RunMetadata, *, run_id: RunId | None = None) -> RunId:
        self.started.append((metadata, run_id))
        return run_id or RunId("test-run")

    def finalize(self, run_id: RunId, summary: RunSummary) -> None:
        self.finalized.append((run_id, summary))

    def path_for(self, run_id: RunId) -> Path:
        return Path(f"/fake/runs/{run_id}")


@dataclass
class _RecordingMetricsSink:
    events: list[MetricEvent] = field(default_factory=list)
    closed: bool = False

    def emit(self, event: MetricEvent) -> None:
        self.events.append(event)

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=tuple(CardId(f"card-{i:03d}") for i in range(8)),
        card_dim=16,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture
def smoke_config() -> TrainConfig:
    return TrainConfig(
        n_self_play_games=2,
        train_steps=3,
        batch_size=4,
        learning_rate=1e-3,
        value_loss_weight=0.5,
        network=NetworkConfig(card_dim=16, hidden_dim=32, trunk_hidden=48, trunk_layers=2),
    )


class TestExecuteOrchestration:
    def test_execute_runs_self_play_then_training_then_saves_checkpoint(
        self, schema: EncodingSchema, smoke_config: TrainConfig
    ) -> None:
        engine = _StubEngine(schema=schema)
        checkpoint_store = _RecordingCheckpointStore()
        run_recorder = _RecordingRunRecorder()
        metrics_sink = _RecordingMetricsSink()

        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=checkpoint_store,
            run_recorder=run_recorder,
            metrics_sink=metrics_sink,
        )

        result = use_case.execute(
            config=smoke_config,
            seed=0,
            deck_pool=(_DECK_A, _DECK_B),
            run_id=RunId("smoke-run"),
        )

        assert result.run_id == "smoke-run"
        assert result.checkpoint_id == "smoke-run-final"
        assert result.n_self_play_games == 2
        assert result.n_train_steps == 3
        assert engine.games_played == 2
        assert len(checkpoint_store.saved) == 1
        ckpt, ckpt_id = checkpoint_store.saved[0]
        assert ckpt.step == 3
        assert ckpt.seed == 0
        assert ckpt.config_hash
        assert ckpt.git_commit
        assert ckpt_id == "smoke-run-final"

    def test_metrics_emitted_for_episodes_and_train_steps(
        self, schema: EncodingSchema, smoke_config: TrainConfig
    ) -> None:
        engine = _StubEngine(schema=schema)
        metrics_sink = _RecordingMetricsSink()
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=_RecordingCheckpointStore(),
            run_recorder=_RecordingRunRecorder(),
            metrics_sink=metrics_sink,
        )
        use_case.execute(
            config=smoke_config,
            seed=0,
            deck_pool=(_DECK_A,),
            run_id=RunId("metric-run"),
        )

        episode_events = [
            event for event in metrics_sink.events if event.channel == "worker.episode_completed"
        ]
        train_events = [event for event in metrics_sink.events if event.channel == "trainer.step"]
        assert len(episode_events) == 2
        assert len(train_events) == 3
        assert metrics_sink.closed is True

    def test_run_recorder_receives_metadata_and_summary(
        self, schema: EncodingSchema, smoke_config: TrainConfig
    ) -> None:
        engine = _StubEngine(schema=schema)
        recorder = _RecordingRunRecorder()
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=_RecordingCheckpointStore(),
            run_recorder=recorder,
            metrics_sink=_RecordingMetricsSink(),
        )
        use_case.execute(
            config=smoke_config,
            seed=0,
            deck_pool=(_DECK_A,),
            run_id=RunId("recorder-run"),
        )
        assert len(recorder.started) == 1
        metadata, requested_id = recorder.started[0]
        assert requested_id == "recorder-run"
        assert metadata.seed == 0
        assert metadata.git_commit
        assert metadata.config["n_self_play_games"] == smoke_config.n_self_play_games
        assert len(recorder.finalized) == 1
        finalized_id, summary = recorder.finalized[0]
        assert finalized_id == "recorder-run"
        assert summary.total_steps == 3
        assert "final_loss" in summary.final_eval


class TestValidation:
    def test_empty_deck_pool_rejected(
        self, schema: EncodingSchema, smoke_config: TrainConfig
    ) -> None:
        use_case = TrainPolicy(
            engine=_StubEngine(schema=schema),
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=_RecordingCheckpointStore(),
            run_recorder=_RecordingRunRecorder(),
            metrics_sink=_RecordingMetricsSink(),
        )
        with pytest.raises(ValueError, match="deck_pool"):
            use_case.execute(config=smoke_config, seed=0, deck_pool=())

    def test_train_config_rejects_non_positive_n_self_play_games(self) -> None:
        with pytest.raises(ValueError, match="n_self_play_games"):
            TrainConfig(n_self_play_games=0)

    def test_train_config_rejects_zero_train_steps(self) -> None:
        with pytest.raises(ValueError, match="train_steps"):
            TrainConfig(train_steps=0)

    def test_train_config_rejects_zero_learning_rate(self) -> None:
        with pytest.raises(ValueError, match="learning_rate"):
            TrainConfig(learning_rate=0.0)


class TestSeedEverything:
    def test_seed_everything_stable_across_calls(self) -> None:
        seed_everything(11)
        a = torch.randn(4)
        seed_everything(11)
        b = torch.randn(4)
        assert torch.equal(a, b)


class TestEvalGate:
    def test_eval_skipped_when_factory_is_none(
        self, schema: EncodingSchema, smoke_config: TrainConfig
    ) -> None:
        engine = _StubEngine(schema=schema)
        metrics_sink = _RecordingMetricsSink()
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=_RecordingCheckpointStore(),
            run_recorder=_RecordingRunRecorder(),
            metrics_sink=metrics_sink,
        )
        result = use_case.execute(config=smoke_config, seed=0, deck_pool=(_DECK_A, _DECK_B))
        assert "eval" not in result.summary.extra
        assert not any(e.channel == "eval.report" for e in metrics_sink.events)

    def test_eval_runs_and_emits_when_configured(self, schema: EncodingSchema) -> None:
        engine = _StubEngine(schema=schema)
        metrics_sink = _RecordingMetricsSink()
        config = TrainConfig(
            n_self_play_games=2,
            train_steps=2,
            batch_size=2,
            learning_rate=1e-3,
            network=NetworkConfig(card_dim=16, hidden_dim=24, trunk_hidden=24, trunk_layers=1),
            eval_games=4,
            eval_threshold=0.55,
            eval_min_games=2,
        )
        use_case = TrainPolicy(
            engine=engine,
            schema=schema,
            data_collector=_AlwaysFirstActionPolicy(),
            checkpoint_store=_RecordingCheckpointStore(),
            run_recorder=_RecordingRunRecorder(),
            metrics_sink=metrics_sink,
            eval_player_factory=lambda _net: _AlwaysFirstActionPolicy(),
            eval_opponent=_AlwaysFirstActionPolicy(),
        )
        result = use_case.execute(config=config, seed=0, deck_pool=(_DECK_A, _DECK_B))
        assert "eval" in result.summary.extra
        eval_events = [e for e in metrics_sink.events if e.channel == "eval.report"]
        assert len(eval_events) == 1
        fields = eval_events[0].fields
        assert "promoted" in fields
        assert "win_rate_a" in fields
        assert fields["games"] == 4

    def test_eval_factory_and_opponent_must_be_set_together(self, schema: EncodingSchema) -> None:
        with pytest.raises(ValueError, match="eval_player_factory"):
            TrainPolicy(
                engine=_StubEngine(schema=schema),
                schema=schema,
                data_collector=_AlwaysFirstActionPolicy(),
                checkpoint_store=_RecordingCheckpointStore(),
                run_recorder=_RecordingRunRecorder(),
                metrics_sink=_RecordingMetricsSink(),
                eval_player_factory=lambda _net: _AlwaysFirstActionPolicy(),
            )
