from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from helperbot.application.ports.run_recorder import (
    IRunRecorder,
    RunId,
    RunMetadata,
    RunSummary,
)
from helperbot.infrastructure.adapters.disk_run_recorder import DiskRunRecorder

if TYPE_CHECKING:
    from pathlib import Path


def _metadata(**overrides: object) -> RunMetadata:
    base = {
        "config": {"lr": 0.001, "batch_size": 64, "name": "phase-5-smoke"},
        "seed": 7,
        "git_commit": "abc123def456",
    }
    base.update(overrides)
    return RunMetadata(**base)  # type: ignore[arg-type]


def _summary(**overrides: object) -> RunSummary:
    base = {
        "total_steps": 1234,
        "final_eval": {"vs_random_winrate": 0.97},
        "extra": {"notes": "first smoke"},
    }
    base.update(overrides)
    return RunSummary(**base)  # type: ignore[arg-type]


class TestProtocolConformance:
    def test_disk_run_recorder_satisfies_port(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        assert isinstance(recorder, IRunRecorder)


class TestStartRun:
    def test_start_run_creates_directory_and_artifacts(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        run_id = recorder.start_run(_metadata())
        run_dir = recorder.path_for(run_id)
        assert run_dir.is_dir()
        assert (run_dir / "git-commit").read_text(encoding="utf-8").strip() == "abc123def456"
        assert (run_dir / "seed").read_text(encoding="utf-8").strip() == "7"
        config_payload = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        assert config_payload["batch_size"] == 64
        assert config_payload["lr"] == 0.001
        assert config_payload["name"] == "phase-5-smoke"

    def test_config_json_is_lossless_for_nested_payload(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        nested = {
            "network": {"card_dim": 24, "hidden_dim": 64},
            "decks": ["a", "b"],
            "seed_label": "smoke",
        }
        recorder.start_run(
            RunMetadata(config=nested, seed=0, git_commit="abc"),
            run_id=RunId("nested"),
        )
        loaded = json.loads(
            (recorder.path_for(RunId("nested")) / "config.json").read_text(encoding="utf-8")
        )
        assert loaded == nested

    def test_start_run_with_explicit_id_uses_it(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        chosen = RunId("phase-5-smoke-001")
        returned = recorder.start_run(_metadata(), run_id=chosen)
        assert returned == chosen
        assert (tmp_path / "phase-5-smoke-001").is_dir()

    def test_start_run_returns_unique_ids(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        ids = {recorder.start_run(_metadata()) for _ in range(5)}
        assert len(ids) == 5

    def test_start_run_rejects_existing_recorder_artifacts(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        chosen = RunId("clash")
        recorder.start_run(_metadata(), run_id=chosen)
        with pytest.raises(FileExistsError, match="recorder artifact"):
            recorder.start_run(_metadata(), run_id=chosen)

    def test_start_run_tolerates_pre_existing_run_dir_with_subdirs(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        chosen = RunId("with-subdirs")
        run_dir = recorder.path_for(chosen)
        (run_dir / "checkpoints").mkdir(parents=True)
        (run_dir / "checkpoints" / "marker.txt").write_text("present", encoding="utf-8")
        returned = recorder.start_run(_metadata(), run_id=chosen)
        assert returned == chosen
        assert (run_dir / "git-commit").exists()
        assert (run_dir / "checkpoints" / "marker.txt").read_text(encoding="utf-8") == "present"

    def test_start_run_rejects_invalid_id(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        with pytest.raises(ValueError, match="invalid run_id"):
            recorder.start_run(_metadata(), run_id=RunId("../escape"))

    def test_start_run_rejects_non_metadata(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        with pytest.raises(TypeError):
            recorder.start_run("not-metadata")  # type: ignore[arg-type]


class TestFinalize:
    def test_finalize_writes_summary_json_with_total_steps_and_eval(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        run_id = recorder.start_run(_metadata())
        recorder.finalize(run_id, _summary())
        summary_path = recorder.path_for(run_id) / "summary.json"
        payload = json.loads(summary_path.read_text(encoding="utf-8"))
        assert payload["total_steps"] == 1234
        assert payload["final_eval"] == {"vs_random_winrate": 0.97}
        assert payload["extra"] == {"notes": "first smoke"}
        assert "finalized_at" in payload

    def test_finalize_raises_when_run_dir_missing(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        with pytest.raises(FileNotFoundError):
            recorder.finalize(RunId("never-started"), _summary())

    def test_finalize_rejects_non_summary(self, tmp_path: Path) -> None:
        recorder = DiskRunRecorder(tmp_path)
        run_id = recorder.start_run(_metadata())
        with pytest.raises(TypeError):
            recorder.finalize(run_id, "not-a-summary")  # type: ignore[arg-type]


class TestInvariants:
    def test_run_metadata_rejects_non_int_seed(self) -> None:
        with pytest.raises(TypeError, match="seed"):
            RunMetadata(config={}, seed="seven", git_commit="g")  # type: ignore[arg-type]

    def test_run_metadata_rejects_empty_git_commit(self) -> None:
        with pytest.raises(ValueError, match="git_commit"):
            RunMetadata(config={}, seed=0, git_commit="")

    def test_run_metadata_rejects_non_mapping_config(self) -> None:
        with pytest.raises(TypeError, match="config"):
            RunMetadata(config=[], seed=0, git_commit="g")  # type: ignore[arg-type]

    def test_run_summary_rejects_negative_total_steps(self) -> None:
        with pytest.raises(ValueError, match="total_steps"):
            RunSummary(total_steps=-1, final_eval={}, extra={})

    def test_run_summary_rejects_non_mapping_final_eval(self) -> None:
        with pytest.raises(TypeError, match="final_eval"):
            RunSummary(total_steps=0, final_eval=[], extra={})  # type: ignore[arg-type]
