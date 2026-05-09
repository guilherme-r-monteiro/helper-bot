from __future__ import annotations

from typing import Any

import pytest

from helperbot.application.ports.checkpoint_store import (
    Checkpoint,
    ResumeIncompatibleError,
)


def _minimal_kwargs(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "step": 0,
        "model_state_dict": {},
        "optimizer_state_dict": {},
        "config_hash": "hash-a",
        "git_commit": "deadbeef",
        "seed": 42,
    }
    base.update(overrides)
    return base


class TestCheckpointBackwardCompat:
    def test_legacy_construction_defaults_train_step_count_to_none(self) -> None:
        checkpoint = Checkpoint(**_minimal_kwargs(step=2000))
        assert checkpoint.train_step_count is None
        assert checkpoint.replay_buffer_path is None

    def test_effective_train_step_count_falls_back_to_step_when_unset(self) -> None:
        checkpoint = Checkpoint(**_minimal_kwargs(step=2000))
        assert checkpoint.effective_train_step_count == 2000

    def test_effective_train_step_count_uses_explicit_value_when_set(self) -> None:
        checkpoint = Checkpoint(**_minimal_kwargs(step=2000, train_step_count=1500))
        assert checkpoint.effective_train_step_count == 1500

    def test_replay_buffer_path_round_trips(self) -> None:
        checkpoint = Checkpoint(
            **_minimal_kwargs(replay_buffer_path="replay/run-x-step-1000.replay.pt"),
        )
        assert checkpoint.replay_buffer_path == "replay/run-x-step-1000.replay.pt"

    def test_negative_train_step_count_rejected(self) -> None:
        with pytest.raises(ValueError, match="train_step_count"):
            Checkpoint(**_minimal_kwargs(train_step_count=-1))

    def test_non_string_replay_buffer_path_rejected(self) -> None:
        with pytest.raises(TypeError, match="replay_buffer_path"):
            Checkpoint(**_minimal_kwargs(replay_buffer_path=123))


class TestResumeIncompatibleError:
    def test_carries_both_hashes(self) -> None:
        err = ResumeIncompatibleError(expected_hash="want", actual_hash="have")
        assert err.expected_hash == "want"
        assert err.actual_hash == "have"
        assert "want" in str(err)
        assert "have" in str(err)
