from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class MetricEvent:
    channel: str
    step: int
    fields: Mapping[str, Any]

    def __post_init__(self) -> None:
        if not isinstance(self.channel, str) or not self.channel:
            raise ValueError("channel must be a non-empty string")
        if not isinstance(self.step, int) or self.step < 0:
            raise ValueError(f"step must be a non-negative int, got {self.step!r}")
        if not isinstance(self.fields, Mapping):
            raise TypeError("fields must be a mapping")


@runtime_checkable
class IMetricsSink(Protocol):
    def emit(self, event: MetricEvent) -> None: ...

    def close(self) -> None: ...
