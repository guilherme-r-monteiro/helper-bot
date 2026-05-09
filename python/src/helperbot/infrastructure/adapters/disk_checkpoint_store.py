from __future__ import annotations

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

import torch

from helperbot.application.ports.checkpoint_store import Checkpoint, CheckpointId

if TYPE_CHECKING:
    from collections.abc import Iterable


_CHECKPOINT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_CHECKPOINT_SUFFIX = ".pt"
_REQUIRED_KEYS: tuple[str, ...] = (
    "step",
    "model_state_dict",
    "optimizer_state_dict",
    "config_hash",
    "git_commit",
    "seed",
)


class DiskCheckpointStore:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def save(self, checkpoint: Checkpoint, *, checkpoint_id: CheckpointId) -> Path:
        if not isinstance(checkpoint, Checkpoint):
            raise TypeError("checkpoint must be a Checkpoint")
        target = self.path_for(checkpoint_id)
        payload: dict[str, Any] = {
            "step": int(checkpoint.step),
            "model_state_dict": dict(checkpoint.model_state_dict),
            "optimizer_state_dict": dict(checkpoint.optimizer_state_dict),
            "config_hash": str(checkpoint.config_hash),
            "git_commit": str(checkpoint.git_commit),
            "seed": int(checkpoint.seed),
        }
        if checkpoint.train_step_count is not None:
            payload["train_step_count"] = int(checkpoint.train_step_count)
        if checkpoint.replay_buffer_path is not None:
            payload["replay_buffer_path"] = str(checkpoint.replay_buffer_path)
        with NamedTemporaryFile(
            dir=target.parent,
            prefix=target.name,
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            torch.save(payload, handle)
        os.replace(tmp_path, target)
        return target

    def load(self, checkpoint_id: CheckpointId) -> Checkpoint:
        target = self.path_for(checkpoint_id)
        if not target.exists():
            raise FileNotFoundError(f"checkpoint not found: {checkpoint_id!r}")
        payload = torch.load(target, map_location="cpu", weights_only=False)
        if not isinstance(payload, dict):
            raise ValueError("checkpoint payload must be a dict")
        missing = [key for key in _REQUIRED_KEYS if key not in payload]
        if missing:
            raise ValueError(f"checkpoint payload missing keys: {missing}")
        train_step_count_raw = payload.get("train_step_count")
        train_step_count = (
            int(train_step_count_raw) if isinstance(train_step_count_raw, int) else None
        )
        replay_buffer_path_raw = payload.get("replay_buffer_path")
        replay_buffer_path = (
            str(replay_buffer_path_raw) if isinstance(replay_buffer_path_raw, str) else None
        )
        return Checkpoint(
            step=int(payload["step"]),
            model_state_dict=payload["model_state_dict"],
            optimizer_state_dict=payload["optimizer_state_dict"],
            config_hash=str(payload["config_hash"]),
            git_commit=str(payload["git_commit"]),
            seed=int(payload["seed"]),
            train_step_count=train_step_count,
            replay_buffer_path=replay_buffer_path,
        )

    def list(self) -> Iterable[CheckpointId]:
        return tuple(
            CheckpointId(path.stem)
            for path in sorted(self._root.glob(f"*{_CHECKPOINT_SUFFIX}"))
            if _CHECKPOINT_ID_PATTERN.match(path.stem)
        )

    def path_for(self, checkpoint_id: CheckpointId) -> Path:
        if not _CHECKPOINT_ID_PATTERN.match(checkpoint_id):
            raise ValueError(f"invalid checkpoint_id {checkpoint_id!r}; must match [A-Za-z0-9_-]+")
        return self._root / f"{checkpoint_id}{_CHECKPOINT_SUFFIX}"


def load_into(
    checkpoint: Checkpoint,
    *,
    model: torch.nn.Module,
    optimizer: torch.optim.Optimizer | None = None,
) -> None:
    model.load_state_dict(checkpoint.model_state_dict, strict=True)
    if optimizer is not None:
        optimizer.load_state_dict(dict(checkpoint.optimizer_state_dict))
