from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from helperbot.infrastructure.cli.train_cmd import run as run_train

_REPO_ROOT = Path(__file__).resolve().parents[3].parent
_SMOKE_CONFIG = _REPO_ROOT / "python" / "configs" / "train.smoke.yaml"


def _node_available() -> bool:
    return shutil.which("node") is not None


@pytest.mark.slow
@pytest.mark.skipif(
    not _node_available(),
    reason="node binary not available; skipping live smoke run",
)
def test_smoke_train_writes_checkpoint_and_summary(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    checkpoint_dir = runs_dir / "checkpoints"
    metrics_path = runs_dir / "metrics.jsonl"

    exit_code = run_train(
        [
            "--config",
            str(_SMOKE_CONFIG),
            "--seed",
            "0",
            "--run-id",
            "smoke-0",
            "--runs-dir",
            str(runs_dir),
            "--checkpoint-dir",
            str(checkpoint_dir),
            "--metrics-path",
            str(metrics_path),
        ]
    )

    assert exit_code == 0
    assert (runs_dir / "smoke-0" / "summary.json").exists()
    assert (runs_dir / "smoke-0" / "config.yaml").exists()
    assert (runs_dir / "smoke-0" / "git-commit").exists()
    assert (runs_dir / "smoke-0" / "seed").exists()
    assert metrics_path.exists()
    checkpoints = list(checkpoint_dir.glob("*.pt"))
    assert len(checkpoints) == 1
