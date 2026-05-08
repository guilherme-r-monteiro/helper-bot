from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import torch

from helperbot.infrastructure.training._network_distribution import (
    publish_network,
    read_current_network_path,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


def _make_state(*, value: float = 0.0) -> Mapping[str, torch.Tensor]:
    return {"layer.weight": torch.tensor([value, value + 1.0])}


def test_publish_creates_symlink_pointing_at_checkpoint(tmp_path: Path) -> None:
    target = publish_network(tmp_path, step=0, state_dict=_make_state(), run_id="run-x")

    assert target.exists()
    assert target.parent.name == "checkpoints"
    assert target.name == "run-x-step-00000000.pt"

    link = tmp_path / "current_network"
    assert link.is_symlink()
    assert link.resolve() == target.resolve()


def test_read_current_network_path_returns_target(tmp_path: Path) -> None:
    target = publish_network(tmp_path, step=42, state_dict=_make_state(), run_id="r")

    resolved = read_current_network_path(tmp_path)

    assert resolved is not None
    assert resolved.resolve() == target.resolve()


def test_read_current_network_path_returns_none_when_missing(tmp_path: Path) -> None:
    assert read_current_network_path(tmp_path) is None


def test_publish_replaces_symlink_atomically(tmp_path: Path) -> None:
    first = publish_network(tmp_path, step=0, state_dict=_make_state(value=1.0), run_id="r")
    second = publish_network(tmp_path, step=1, state_dict=_make_state(value=99.0), run_id="r")

    link = tmp_path / "current_network"
    assert link.resolve() == second.resolve()
    assert first.exists(), "previous checkpoint must remain on disk for history"

    loaded = torch.load(link, weights_only=True)
    assert loaded["layer.weight"].tolist() == [99.0, 100.0]


def test_round_trip_preserves_tensor_values(tmp_path: Path) -> None:
    state = {"layer.weight": torch.tensor([3.14, 2.71])}
    publish_network(tmp_path, step=7, state_dict=state, run_id="r")

    path = read_current_network_path(tmp_path)
    assert path is not None
    loaded = torch.load(path, weights_only=True)
    assert torch.allclose(loaded["layer.weight"], state["layer.weight"])


def test_publish_rejects_negative_step(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="step"):
        publish_network(tmp_path, step=-1, state_dict=_make_state(), run_id="r")


def test_no_partial_temp_files_remain_after_publish(tmp_path: Path) -> None:
    publish_network(tmp_path, step=5, state_dict=_make_state(), run_id="r")
    publish_network(tmp_path, step=6, state_dict=_make_state(), run_id="r")

    leftover = sorted(p.name for p in (tmp_path / "checkpoints").iterdir())
    assert all(not name.startswith(".") for name in leftover), leftover
    link_dir_files = sorted(p.name for p in tmp_path.iterdir() if p.name != "checkpoints")
    assert all(not name.startswith(".") for name in link_dir_files), link_dir_files


def test_symlink_target_is_relative_to_run_dir(tmp_path: Path) -> None:
    publish_network(tmp_path, step=0, state_dict=_make_state(), run_id="r")
    link = tmp_path / "current_network"
    raw_target = os.readlink(link)
    assert not Path(raw_target).is_absolute(), (
        f"symlink target must be relative for run-dir portability, got {raw_target!r}"
    )
