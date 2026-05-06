from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import torch
from torch import nn

from helperbot.application.ports.checkpoint_store import (
    Checkpoint,
    CheckpointId,
    ICheckpointStore,
)
from helperbot.infrastructure.adapters.disk_checkpoint_store import (
    DiskCheckpointStore,
    load_into,
)

if TYPE_CHECKING:
    from pathlib import Path


def _build_model() -> nn.Module:
    return nn.Sequential(nn.Linear(8, 16), nn.ReLU(), nn.Linear(16, 4))


def _build_optimizer(model: nn.Module) -> torch.optim.Optimizer:
    return torch.optim.AdamW(model.parameters(), lr=1e-3)


def _build_checkpoint(
    *,
    step: int = 0,
    config_hash: str = "config-abc",
    git_commit: str = "0123456789abcdef0123456789abcdef01234567",
    seed: int = 7,
) -> Checkpoint:
    torch.manual_seed(seed)
    model = _build_model()
    optimizer = _build_optimizer(model)
    return Checkpoint(
        step=step,
        model_state_dict=model.state_dict(),
        optimizer_state_dict=optimizer.state_dict(),
        config_hash=config_hash,
        git_commit=git_commit,
        seed=seed,
    )


class TestProtocolConformance:
    def test_disk_checkpoint_store_satisfies_port(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        assert isinstance(store, ICheckpointStore)


class TestSaveLoadRoundTrip:
    def test_round_trip_preserves_all_six_required_fields(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        original = _build_checkpoint(step=42, seed=11)
        path = store.save(original, checkpoint_id=CheckpointId("step-00042"))
        assert path.exists()
        assert path == tmp_path / "step-00042.pt"

        loaded = store.load(CheckpointId("step-00042"))
        assert loaded.step == 42
        assert loaded.config_hash == "config-abc"
        assert loaded.git_commit == "0123456789abcdef0123456789abcdef01234567"
        assert loaded.seed == 11
        assert set(loaded.model_state_dict.keys()) == set(original.model_state_dict.keys())
        for key, tensor in original.model_state_dict.items():
            assert torch.equal(loaded.model_state_dict[key], tensor)
        assert "state" in loaded.optimizer_state_dict
        assert "param_groups" in loaded.optimizer_state_dict

    def test_load_into_restores_model_and_optimizer_state(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        torch.manual_seed(3)
        model_a = _build_model()
        optimizer_a = _build_optimizer(model_a)
        loss = model_a(torch.randn(2, 8)).sum()
        loss.backward()
        optimizer_a.step()

        checkpoint = Checkpoint(
            step=1,
            model_state_dict=model_a.state_dict(),
            optimizer_state_dict=optimizer_a.state_dict(),
            config_hash="hash-1",
            git_commit="0" * 40,
            seed=3,
        )
        store.save(checkpoint, checkpoint_id=CheckpointId("post-step-1"))

        torch.manual_seed(99)
        model_b = _build_model()
        optimizer_b = _build_optimizer(model_b)
        loaded = store.load(CheckpointId("post-step-1"))
        load_into(loaded, model=model_b, optimizer=optimizer_b)

        for (name_a, param_a), (name_b, param_b) in zip(
            model_a.state_dict().items(), model_b.state_dict().items(), strict=True
        ):
            assert name_a == name_b
            assert torch.equal(param_a, param_b)


class TestStrictShapeMatch:
    def test_strict_load_into_rejects_shape_mismatch(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        checkpoint = _build_checkpoint()
        store.save(checkpoint, checkpoint_id=CheckpointId("init"))

        loaded = store.load(CheckpointId("init"))
        wrong_model = nn.Sequential(nn.Linear(8, 32), nn.ReLU(), nn.Linear(32, 4))
        with pytest.raises(RuntimeError):
            load_into(loaded, model=wrong_model)


class TestAtomicWrite:
    def test_save_does_not_leave_temp_files_on_success(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        store.save(_build_checkpoint(), checkpoint_id=CheckpointId("ckpt-a"))
        leftover = list(tmp_path.glob("*.tmp"))
        assert leftover == []


class TestListing:
    def test_list_returns_only_well_formed_checkpoint_ids(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        store.save(_build_checkpoint(step=1), checkpoint_id=CheckpointId("ckpt-001"))
        store.save(_build_checkpoint(step=2), checkpoint_id=CheckpointId("ckpt-002"))
        (tmp_path / "ignore-me.txt").write_text("not a checkpoint")
        listed = list(store.list())
        assert listed == [CheckpointId("ckpt-001"), CheckpointId("ckpt-002")]


class TestPathForValidation:
    def test_path_for_rejects_invalid_id(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        with pytest.raises(ValueError, match="invalid checkpoint_id"):
            store.path_for(CheckpointId("../escape"))
        with pytest.raises(ValueError, match="invalid checkpoint_id"):
            store.path_for(CheckpointId(""))
        with pytest.raises(ValueError, match="invalid checkpoint_id"):
            store.path_for(CheckpointId("with spaces"))


class TestLoadValidation:
    def test_load_raises_when_file_missing(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        with pytest.raises(FileNotFoundError):
            store.load(CheckpointId("does-not-exist"))

    def test_load_rejects_non_dict_payload(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        path = store.path_for(CheckpointId("bad-payload"))
        torch.save([1, 2, 3], path)
        with pytest.raises(ValueError, match="must be a dict"):
            store.load(CheckpointId("bad-payload"))

    def test_load_rejects_payload_missing_required_keys(self, tmp_path: Path) -> None:
        store = DiskCheckpointStore(tmp_path)
        path = store.path_for(CheckpointId("missing-keys"))
        torch.save({"step": 0}, path)
        with pytest.raises(ValueError, match="missing keys"):
            store.load(CheckpointId("missing-keys"))


class TestCheckpointInvariants:
    def test_negative_step_rejected(self) -> None:
        with pytest.raises(ValueError, match="step"):
            Checkpoint(
                step=-1,
                model_state_dict={},
                optimizer_state_dict={},
                config_hash="h",
                git_commit="g",
                seed=0,
            )

    def test_empty_config_hash_rejected(self) -> None:
        with pytest.raises(ValueError, match="config_hash"):
            Checkpoint(
                step=0,
                model_state_dict={},
                optimizer_state_dict={},
                config_hash="",
                git_commit="g",
                seed=0,
            )

    def test_empty_git_commit_rejected(self) -> None:
        with pytest.raises(ValueError, match="git_commit"):
            Checkpoint(
                step=0,
                model_state_dict={},
                optimizer_state_dict={},
                config_hash="h",
                git_commit="",
                seed=0,
            )

    def test_non_mapping_state_dict_rejected(self) -> None:
        with pytest.raises(TypeError, match="model_state_dict"):
            Checkpoint(
                step=0,
                model_state_dict=[],  # type: ignore[arg-type]
                optimizer_state_dict={},
                config_hash="h",
                git_commit="g",
                seed=0,
            )

    def test_non_int_seed_rejected(self) -> None:
        with pytest.raises(TypeError, match="seed"):
            Checkpoint(
                step=0,
                model_state_dict={},
                optimizer_state_dict={},
                config_hash="h",
                git_commit="g",
                seed="not-an-int",  # type: ignore[arg-type]
            )
