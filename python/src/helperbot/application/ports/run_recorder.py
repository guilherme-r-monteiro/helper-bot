from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, NewType, Protocol, runtime_checkable

if TYPE_CHECKING:
    from pathlib import Path


RunId = NewType("RunId", str)


@dataclass(frozen=True)
class RunMetadata:
    config: Mapping[str, Any]
    seed: int
    git_commit: str

    def __post_init__(self) -> None:
        if not isinstance(self.config, Mapping):
            raise TypeError("config must be a mapping")
        if not isinstance(self.seed, int):
            raise TypeError("seed must be an int")
        if not isinstance(self.git_commit, str) or not self.git_commit:
            raise ValueError("git_commit must be a non-empty string")


@dataclass(frozen=True)
class RunSummary:
    total_steps: int
    final_eval: Mapping[str, float]
    extra: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.total_steps, int) or self.total_steps < 0:
            raise ValueError(f"total_steps must be a non-negative int, got {self.total_steps!r}")
        if not isinstance(self.final_eval, Mapping):
            raise TypeError("final_eval must be a mapping")
        if not isinstance(self.extra, Mapping):
            raise TypeError("extra must be a mapping")


@runtime_checkable
class IRunRecorder(Protocol):
    def start_run(self, metadata: RunMetadata, *, run_id: RunId | None = None) -> RunId: ...

    def finalize(self, run_id: RunId, summary: RunSummary) -> None: ...

    def path_for(self, run_id: RunId) -> Path: ...
