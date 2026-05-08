from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

import torch

if TYPE_CHECKING:
    from collections.abc import Mapping


_CURRENT_LINK = "current_network"
_CHECKPOINTS_DIR = "checkpoints"


def publish_network(
    run_dir: Path,
    *,
    step: int,
    state_dict: Mapping[str, torch.Tensor],
    run_id: str | None = None,
) -> Path:
    if step < 0:
        raise ValueError(f"step must be >= 0, got {step!r}")
    run_dir.mkdir(parents=True, exist_ok=True)
    checkpoints_dir = run_dir / _CHECKPOINTS_DIR
    checkpoints_dir.mkdir(exist_ok=True)
    prefix = run_id or run_dir.name
    target_path = checkpoints_dir / f"{prefix}-step-{step:08d}.pt"

    with tempfile.NamedTemporaryFile(
        dir=str(checkpoints_dir),
        prefix=f".{target_path.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        torch.save(dict(state_dict), tmp_path)
        os.replace(tmp_path, target_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise

    _atomic_update_symlink(run_dir / _CURRENT_LINK, target_path)
    return target_path


def read_current_network_path(run_dir: Path) -> Path | None:
    link = run_dir / _CURRENT_LINK
    if not link.is_symlink() and not link.exists():
        return None
    if link.is_symlink():
        target = Path(os.readlink(link))
        return target if target.is_absolute() else (link.parent / target).resolve()
    return link.resolve()


def _atomic_update_symlink(link_path: Path, target_path: Path) -> None:
    relative_target = os.path.relpath(target_path, start=link_path.parent)
    tmp_link = link_path.with_name(f".{link_path.name}.{os.getpid()}.tmp")
    if tmp_link.is_symlink() or tmp_link.exists():
        tmp_link.unlink()
    os.symlink(relative_target, tmp_link)
    os.replace(tmp_link, link_path)
