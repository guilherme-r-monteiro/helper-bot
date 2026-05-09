from __future__ import annotations

from typing import TYPE_CHECKING, Any

import torch

from helperbot.application.ports.checkpoint_store import Checkpoint, CheckpointId
from helperbot.infrastructure.adapters.disk_checkpoint_store import DiskCheckpointStore

if TYPE_CHECKING:
    from pathlib import Path


def _checkpoint(**overrides: Any) -> Checkpoint:
    base: dict[str, Any] = {
        "step": 1500,
        "model_state_dict": {"w": torch.zeros(2, 2)},
        "optimizer_state_dict": {"state": {}, "param_groups": []},
        "config_hash": "h-abc",
        "git_commit": "deadbeefcafe1234deadbeefcafe1234deadbeef",
        "seed": 42,
    }
    base.update(overrides)
    return Checkpoint(**base)


class TestDiskCheckpointStoreResumeFields:
    def test_round_trip_persists_train_step_count_and_replay_path(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        original = _checkpoint(
            train_step_count=1500,
            replay_buffer_path="replay/run-x-step-1500.replay.pt",
        )

        store.save(original, checkpoint_id=CheckpointId("run-x-step-1500"))
        loaded = store.load(CheckpointId("run-x-step-1500"))

        assert loaded.train_step_count == 1500
        assert loaded.replay_buffer_path == "replay/run-x-step-1500.replay.pt"
        assert loaded.effective_train_step_count == 1500

    def test_legacy_payload_without_new_fields_loads_with_none_defaults(
        self, tmp_path: Path
    ) -> None:
        store = DiskCheckpointStore(tmp_path)
        target = store.path_for(CheckpointId("legacy-final"))
        torch.save(
            {
                "step": 800,
                "model_state_dict": {"w": torch.zeros(2, 2)},
                "optimizer_state_dict": {"state": {}, "param_groups": []},
                "config_hash": "h-legacy",
                "git_commit": "feedfacefeedfacefeedfacefeedfacefeedface",
                "seed": 11,
            },
            target,
        )

        loaded = store.load(CheckpointId("legacy-final"))

        assert loaded.train_step_count is None
        assert loaded.replay_buffer_path is None
        assert loaded.effective_train_step_count == 800

    def test_omitting_new_fields_keeps_payload_compact(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        store.save(_checkpoint(), checkpoint_id=CheckpointId("compact"))

        payload = torch.load(store.path_for(CheckpointId("compact")), weights_only=False)

        assert "train_step_count" not in payload
        assert "replay_buffer_path" not in payload
