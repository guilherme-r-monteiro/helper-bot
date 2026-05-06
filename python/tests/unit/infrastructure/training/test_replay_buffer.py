from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pytest

if TYPE_CHECKING:
    from pathlib import Path

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.episode import REWARD_DRAW, REWARD_LOSS, REWARD_WIN, EpisodeStep, Reward
from helperbot.domain.state import GameState
from helperbot.infrastructure.training.replay_buffer import Batch, ReplayBuffer


def _step(index: int, *, reward: Reward = REWARD_DRAW) -> EpisodeStep:
    state = GameState(engine_view={"step_index": index})
    action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": f"step-{index}"})
    return EpisodeStep(
        state=state,
        mcts_visits={f"act-{index}": index + 1},
        action=action,
        reward=reward,
    )


class TestConstruction:
    def test_capacity_must_be_positive(self) -> None:
        with pytest.raises(ValueError, match="capacity"):
            ReplayBuffer(capacity=0)
        with pytest.raises(ValueError, match="capacity"):
            ReplayBuffer(capacity=-1)
        with pytest.raises(ValueError, match="capacity"):
            ReplayBuffer(capacity=1.5)  # type: ignore[arg-type]

    def test_initial_buffer_is_empty(self) -> None:
        buffer = ReplayBuffer(capacity=4)
        assert len(buffer) == 0
        assert buffer.capacity == 4
        assert list(buffer) == []


class TestAppend:
    def test_append_increments_length(self) -> None:
        buffer = ReplayBuffer(capacity=4)
        buffer.append(_step(0))
        buffer.append(_step(1))
        assert len(buffer) == 2

    def test_append_rejects_non_episode_step(self) -> None:
        buffer = ReplayBuffer(capacity=4)
        with pytest.raises(TypeError):
            buffer.append("not-a-step")  # type: ignore[arg-type]

    def test_append_evicts_oldest_when_capacity_reached(self) -> None:
        buffer = ReplayBuffer(capacity=3)
        for i in range(5):
            buffer.append(_step(i))
        assert len(buffer) == 3
        retained_indices = [step.state.engine_view["step_index"] for step in buffer]
        assert retained_indices == [2, 3, 4]

    def test_extend_adds_each_step(self) -> None:
        buffer = ReplayBuffer(capacity=4)
        buffer.extend([_step(0), _step(1), _step(2)])
        assert len(buffer) == 3


class TestSample:
    def test_sample_returns_batch_of_requested_size(self) -> None:
        buffer = ReplayBuffer(capacity=4)
        for i in range(4):
            buffer.append(_step(i))
        rng = np.random.default_rng(0)
        batch = buffer.sample(batch_size=8, rng=rng)
        assert isinstance(batch, Batch)
        assert len(batch) == 8

    def test_sample_is_reproducible_for_seeded_rng(self) -> None:
        buffer = ReplayBuffer(capacity=8)
        for i in range(8):
            buffer.append(_step(i, reward=Reward(float(i))))
        first = buffer.sample(batch_size=16, rng=np.random.default_rng(123))
        second = buffer.sample(batch_size=16, rng=np.random.default_rng(123))
        assert first.rewards == second.rewards
        assert tuple(s.engine_view["step_index"] for s in first.states) == tuple(
            s.engine_view["step_index"] for s in second.states
        )

    def test_sample_pulls_only_from_current_contents(self) -> None:
        buffer = ReplayBuffer(capacity=2)
        buffer.append(_step(99))
        buffer.append(_step(100))
        rng = np.random.default_rng(7)
        batch = buffer.sample(batch_size=32, rng=rng)
        sampled_indices = {s.engine_view["step_index"] for s in batch.states}
        assert sampled_indices.issubset({99, 100})

    def test_sample_rejects_non_positive_batch_size(self) -> None:
        buffer = ReplayBuffer(capacity=2)
        buffer.append(_step(0))
        rng = np.random.default_rng(0)
        with pytest.raises(ValueError, match="batch_size"):
            buffer.sample(batch_size=0, rng=rng)

    def test_sample_on_empty_buffer_raises(self) -> None:
        buffer = ReplayBuffer(capacity=2)
        with pytest.raises(ValueError, match="empty"):
            buffer.sample(batch_size=1, rng=np.random.default_rng(0))


class TestPersistence:
    def test_save_then_load_round_trips_capacity_and_steps(self, tmp_path: Path) -> None:
        buffer = ReplayBuffer(capacity=5)
        for i in range(3):
            buffer.append(_step(i, reward=Reward(float(i) - 1.0)))
        path = tmp_path / "replay.jsonl"
        buffer.save(path)

        loaded = ReplayBuffer.load(path)
        assert loaded.capacity == 5
        assert len(loaded) == 3
        original_indices = [s.state.engine_view["step_index"] for s in buffer]
        loaded_indices = [s.state.engine_view["step_index"] for s in loaded]
        assert original_indices == loaded_indices
        assert tuple(s.reward for s in loaded) == tuple(s.reward for s in buffer)
        assert tuple(s.action for s in loaded) == tuple(s.action for s in buffer)
        assert tuple(s.mcts_visits for s in loaded) == tuple(s.mcts_visits for s in buffer)

    def test_save_is_atomic_via_replace(self, tmp_path: Path) -> None:
        buffer = ReplayBuffer(capacity=2)
        buffer.append(_step(0))
        path = tmp_path / "replay.jsonl"
        buffer.save(path)
        leftover = list(tmp_path.glob("*.tmp"))
        assert leftover == []

    def test_load_rejects_empty_file(self, tmp_path: Path) -> None:
        path = tmp_path / "empty.jsonl"
        path.write_text("")
        with pytest.raises(ValueError, match="empty"):
            ReplayBuffer.load(path)

    def test_load_rejects_bad_kind(self, tmp_path: Path) -> None:
        path = tmp_path / "wrong-kind.jsonl"
        path.write_text('{"v":1,"kind":"something_else","capacity":2}\n')
        with pytest.raises(ValueError, match="kind"):
            ReplayBuffer.load(path)

    def test_load_rejects_bad_version(self, tmp_path: Path) -> None:
        path = tmp_path / "wrong-version.jsonl"
        path.write_text('{"v":99,"kind":"replay_buffer","capacity":2}\n')
        with pytest.raises(ValueError, match="version"):
            ReplayBuffer.load(path)

    def test_load_rejects_non_object_header(self, tmp_path: Path) -> None:
        path = tmp_path / "bad-header.jsonl"
        path.write_text("[]\n")
        with pytest.raises(ValueError, match="JSON object"):
            ReplayBuffer.load(path)

    def test_load_rejects_invalid_capacity(self, tmp_path: Path) -> None:
        path = tmp_path / "bad-capacity.jsonl"
        path.write_text('{"v":1,"kind":"replay_buffer","capacity":-3}\n')
        with pytest.raises(ValueError, match="capacity"):
            ReplayBuffer.load(path)


class TestBatchInvariants:
    def test_batch_rejects_mismatched_lengths(self) -> None:
        with pytest.raises(ValueError, match="equal length"):
            Batch(
                states=(GameState(engine_view={}),),
                mcts_visits=(),
                actions=(None,),
                rewards=(0.0,),
            )

    def test_batch_normalises_rewards_to_floats(self) -> None:
        batch = Batch(
            states=(GameState(engine_view={}),),
            mcts_visits=({},),
            actions=(None,),
            rewards=(REWARD_WIN,),
        )
        assert batch.rewards == (1.0,)
        assert all(isinstance(r, float) for r in batch.rewards)

    def test_batch_len(self) -> None:
        batch = Batch(
            states=(GameState(engine_view={"i": 0}), GameState(engine_view={"i": 1})),
            mcts_visits=({}, {}),
            actions=(None, None),
            rewards=(REWARD_LOSS, REWARD_WIN),
        )
        assert len(batch) == 2
