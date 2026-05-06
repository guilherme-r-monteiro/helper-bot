from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

import pytest

from helperbot.application.ports.metrics_sink import IMetricsSink, MetricEvent
from helperbot.infrastructure.adapters.jsonl_metrics_sink import JsonlMetricsSink

if TYPE_CHECKING:
    from pathlib import Path


def _event(channel: str = "trainer.step", *, step: int = 0, **fields: object) -> MetricEvent:
    return MetricEvent(channel=channel, step=step, fields=dict(fields))


class TestProtocolConformance:
    def test_jsonl_metrics_sink_satisfies_port(self, tmp_path: Path) -> None:
        sink = JsonlMetricsSink(tmp_path / "metrics.jsonl")
        try:
            assert isinstance(sink, IMetricsSink)
        finally:
            sink.close()


class TestEmit:
    def test_emit_appends_one_line_per_event(self, tmp_path: Path) -> None:
        path = tmp_path / "metrics.jsonl"
        with JsonlMetricsSink(path) as sink:
            sink.emit(_event(step=1, loss=0.5))
            sink.emit(_event("worker.episode_completed", step=2, winner="a"))
            sink.emit(_event(step=3, loss=0.42))
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 3
        first = json.loads(lines[0])
        assert first == {"channel": "trainer.step", "step": 1, "fields": {"loss": 0.5}}
        assert json.loads(lines[1])["channel"] == "worker.episode_completed"

    def test_emit_after_close_raises(self, tmp_path: Path) -> None:
        sink = JsonlMetricsSink(tmp_path / "metrics.jsonl")
        sink.close()
        with pytest.raises(RuntimeError, match="closed"):
            sink.emit(_event())

    def test_emit_rejects_non_event(self, tmp_path: Path) -> None:
        with (
            JsonlMetricsSink(tmp_path / "metrics.jsonl") as sink,
            pytest.raises(TypeError),
        ):
            sink.emit("not-an-event")  # type: ignore[arg-type]

    def test_emit_drops_no_events_under_concurrent_writers(self, tmp_path: Path) -> None:
        path = tmp_path / "metrics.jsonl"
        sink = JsonlMetricsSink(path)
        try:
            total_per_thread = 50

            def emit_many(channel: str) -> None:
                for i in range(total_per_thread):
                    sink.emit(_event(channel, step=i, value=i))

            threads = [threading.Thread(target=emit_many, args=(f"ch-{j}",)) for j in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        finally:
            sink.close()
        lines = path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == total_per_thread * 4
        for line in lines:
            json.loads(line)


class TestRotation:
    def test_rotates_when_file_exceeds_threshold(self, tmp_path: Path) -> None:
        path = tmp_path / "metrics.jsonl"
        sink = JsonlMetricsSink(path, rotate_bytes=200)
        try:
            for i in range(20):
                sink.emit(_event(step=i, payload="x" * 32))
        finally:
            sink.close()
        rotated = sorted(p.name for p in tmp_path.iterdir())
        assert "metrics.jsonl" in rotated
        rolled = [name for name in rotated if name.startswith("metrics.jsonl.")]
        assert len(rolled) >= 1

    def test_rotate_bytes_must_be_positive(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="rotate_bytes"):
            JsonlMetricsSink(tmp_path / "metrics.jsonl", rotate_bytes=0)


class TestEventInvariants:
    def test_metric_event_rejects_empty_channel(self) -> None:
        with pytest.raises(ValueError, match="channel"):
            MetricEvent(channel="", step=0, fields={})

    def test_metric_event_rejects_negative_step(self) -> None:
        with pytest.raises(ValueError, match="step"):
            MetricEvent(channel="trainer.step", step=-1, fields={})

    def test_metric_event_rejects_non_mapping_fields(self) -> None:
        with pytest.raises(TypeError, match="fields"):
            MetricEvent(channel="trainer.step", step=0, fields=[])  # type: ignore[arg-type]


class TestClose:
    def test_close_is_idempotent(self, tmp_path: Path) -> None:
        sink = JsonlMetricsSink(tmp_path / "metrics.jsonl")
        sink.close()
        sink.close()
