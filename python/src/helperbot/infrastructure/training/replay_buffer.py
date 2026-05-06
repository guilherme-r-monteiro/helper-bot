from __future__ import annotations

import json
import os
from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING

from helperbot.domain.episode import EpisodeStep, step_from_wire, step_to_wire

if TYPE_CHECKING:
    import numpy as np

    from helperbot.domain.action import Action
    from helperbot.domain.state import GameState


_HEADER_KEY_VERSION = "v"
_HEADER_KEY_CAPACITY = "capacity"
_HEADER_KEY_KIND = "kind"
_HEADER_KIND = "replay_buffer"
_HEADER_VERSION = 1


@dataclass(frozen=True)
class Batch:
    states: tuple[GameState, ...]
    mcts_visits: tuple[Mapping[str, int], ...]
    actions: tuple[Action | None, ...]
    rewards: tuple[float, ...]

    def __post_init__(self) -> None:
        n = len(self.states)
        if not (len(self.mcts_visits) == len(self.actions) == len(self.rewards) == n):
            raise ValueError("Batch parallel sequences must have equal length")
        object.__setattr__(self, "states", tuple(self.states))
        object.__setattr__(self, "mcts_visits", tuple(self.mcts_visits))
        object.__setattr__(self, "actions", tuple(self.actions))
        object.__setattr__(self, "rewards", tuple(float(r) for r in self.rewards))

    def __len__(self) -> int:
        return len(self.states)


class ReplayBuffer:
    def __init__(self, capacity: int) -> None:
        if not isinstance(capacity, int) or capacity < 1:
            raise ValueError(f"capacity must be a positive int, got {capacity!r}")
        self._capacity = capacity
        self._steps: deque[EpisodeStep] = deque(maxlen=capacity)

    @property
    def capacity(self) -> int:
        return self._capacity

    def __len__(self) -> int:
        return len(self._steps)

    def __iter__(self) -> Iterator[EpisodeStep]:
        return iter(self._steps)

    def append(self, step: EpisodeStep) -> None:
        if not isinstance(step, EpisodeStep):
            raise TypeError("step must be an EpisodeStep")
        self._steps.append(step)

    def extend(self, steps: Iterable[EpisodeStep]) -> None:
        for step in steps:
            self.append(step)

    def sample(self, batch_size: int, rng: np.random.Generator) -> Batch:
        if not isinstance(batch_size, int) or batch_size < 1:
            raise ValueError(f"batch_size must be a positive int, got {batch_size!r}")
        if not self._steps:
            raise ValueError("ReplayBuffer is empty; cannot sample")
        indices = rng.integers(0, len(self._steps), size=batch_size)
        snapshot: Sequence[EpisodeStep] = tuple(self._steps)
        chosen = tuple(snapshot[int(i)] for i in indices)
        return Batch(
            states=tuple(step.state for step in chosen),
            mcts_visits=tuple(step.mcts_visits for step in chosen),
            actions=tuple(step.action for step in chosen),
            rewards=tuple(float(step.reward) for step in chosen),
        )

    def save(self, path: str | os.PathLike[str]) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="w",
            dir=target.parent,
            prefix=target.name,
            suffix=".tmp",
            delete=False,
            encoding="utf-8",
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(
                _dumps_json(
                    {
                        _HEADER_KEY_VERSION: _HEADER_VERSION,
                        _HEADER_KEY_KIND: _HEADER_KIND,
                        _HEADER_KEY_CAPACITY: self._capacity,
                    }
                )
            )
            handle.write("\n")
            for step in self._steps:
                handle.write(_dumps_json(step_to_wire(step)))
                handle.write("\n")
        os.replace(tmp_path, target)

    @classmethod
    def load(cls, path: str | os.PathLike[str]) -> ReplayBuffer:
        source = Path(path)
        with source.open("r", encoding="utf-8") as handle:
            header_line = handle.readline()
            if not header_line:
                raise ValueError(f"replay buffer file is empty: {source}")
            header = json.loads(header_line)
            if not isinstance(header, Mapping):
                raise ValueError("replay buffer header must be a JSON object")
            if header.get(_HEADER_KEY_KIND) != _HEADER_KIND:
                raise ValueError(
                    f"replay buffer header kind mismatch: {header.get(_HEADER_KEY_KIND)!r}"
                )
            if header.get(_HEADER_KEY_VERSION) != _HEADER_VERSION:
                raise ValueError(
                    f"unsupported replay buffer version: {header.get(_HEADER_KEY_VERSION)!r}"
                )
            capacity_value = header.get(_HEADER_KEY_CAPACITY)
            if not isinstance(capacity_value, int) or capacity_value < 1:
                raise ValueError(f"replay buffer header capacity invalid: {capacity_value!r}")
            buffer = cls(capacity=capacity_value)
            for line in handle:
                stripped = line.strip()
                if not stripped:
                    continue
                buffer.append(step_from_wire(json.loads(stripped)))
        return buffer


def _dumps_json(payload: object) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))
