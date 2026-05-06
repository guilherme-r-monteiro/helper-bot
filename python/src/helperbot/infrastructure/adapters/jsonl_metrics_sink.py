from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.metrics_sink import MetricEvent

if TYPE_CHECKING:
    from collections.abc import Mapping

_DEFAULT_ROTATE_BYTES = 100 * 1024 * 1024


class JsonlMetricsSink:
    def __init__(
        self,
        path: str | os.PathLike[str],
        *,
        rotate_bytes: int = _DEFAULT_ROTATE_BYTES,
    ) -> None:
        if not isinstance(rotate_bytes, int) or rotate_bytes < 1:
            raise ValueError(f"rotate_bytes must be a positive int, got {rotate_bytes!r}")
        self._base_path = Path(path)
        self._base_path.parent.mkdir(parents=True, exist_ok=True)
        self._rotate_bytes = rotate_bytes
        self._lock = threading.Lock()
        self._closed = False
        self._handle = self._base_path.open("a", encoding="utf-8")

    @property
    def base_path(self) -> Path:
        return self._base_path

    @property
    def rotate_bytes(self) -> int:
        return self._rotate_bytes

    def emit(self, event: MetricEvent) -> None:
        if not isinstance(event, MetricEvent):
            raise TypeError("event must be a MetricEvent")
        line = _serialize_event(event)
        with self._lock:
            if self._closed:
                raise RuntimeError("JsonlMetricsSink is closed")
            self._handle.write(line)
            self._handle.write("\n")
            self._handle.flush()
            if self._handle.tell() >= self._rotate_bytes:
                self._rotate_locked()

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._handle.close()
            self._closed = True

    def __enter__(self) -> JsonlMetricsSink:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _rotate_locked(self) -> None:
        self._handle.close()
        rotated_path = self._next_rotation_path()
        os.replace(self._base_path, rotated_path)
        self._handle = self._base_path.open("a", encoding="utf-8")

    def _next_rotation_path(self) -> Path:
        index = 1
        while True:
            candidate = self._base_path.with_suffix(self._base_path.suffix + f".{index}")
            if not candidate.exists():
                return candidate
            index += 1


def _serialize_event(event: MetricEvent) -> str:
    payload: Mapping[str, Any] = {
        "channel": event.channel,
        "step": event.step,
        "fields": dict(event.fields),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))
