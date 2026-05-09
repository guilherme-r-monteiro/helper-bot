from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NewType, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path


CheckpointId = NewType("CheckpointId", str)


@dataclass(frozen=True)
class Checkpoint:
    step: int
    model_state_dict: Mapping[str, Any]
    optimizer_state_dict: Mapping[str, Any]
    config_hash: str
    git_commit: str
    seed: int
    train_step_count: int | None = None
    replay_buffer_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.step, int) or self.step < 0:
            raise ValueError(f"step must be a non-negative int, got {self.step!r}")
        if not isinstance(self.seed, int):
            raise TypeError("seed must be an int")
        if not isinstance(self.config_hash, str) or not self.config_hash:
            raise ValueError("config_hash must be a non-empty string")
        if not isinstance(self.git_commit, str) or not self.git_commit:
            raise ValueError("git_commit must be a non-empty string")
        if not isinstance(self.model_state_dict, Mapping):
            raise TypeError("model_state_dict must be a mapping")
        if not isinstance(self.optimizer_state_dict, Mapping):
            raise TypeError("optimizer_state_dict must be a mapping")
        if self.train_step_count is not None and (
            not isinstance(self.train_step_count, int) or self.train_step_count < 0
        ):
            count_repr = repr(self.train_step_count)
            raise ValueError(
                f"train_step_count must be a non-negative int or None, got {count_repr}",
            )
        if self.replay_buffer_path is not None and not isinstance(self.replay_buffer_path, str):
            raise TypeError("replay_buffer_path must be a string or None")

    @property
    def effective_train_step_count(self) -> int:
        return self.train_step_count if self.train_step_count is not None else self.step


class ResumeIncompatibleError(ValueError):
    def __init__(self, expected_hash: str, actual_hash: str) -> None:
        super().__init__(
            f"checkpoint config_hash {actual_hash!r} does not match current config "
            f"hash {expected_hash!r}; refusing to resume across config changes",
        )
        self.expected_hash = expected_hash
        self.actual_hash = actual_hash


@runtime_checkable
class ICheckpointStore(Protocol):
    def save(self, checkpoint: Checkpoint, *, checkpoint_id: CheckpointId) -> Path: ...

    def load(self, checkpoint_id: CheckpointId) -> Checkpoint: ...

    def list(self) -> Iterable[CheckpointId]: ...

    def path_for(self, checkpoint_id: CheckpointId) -> Path: ...
