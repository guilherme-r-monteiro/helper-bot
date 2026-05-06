from __future__ import annotations

import json
import os
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.run_recorder import RunId, RunMetadata, RunSummary

if TYPE_CHECKING:
    from collections.abc import Mapping


_RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_RUN_ARTIFACT_FILES: tuple[str, ...] = ("git-commit", "seed", "config.json", "summary.json")


class DiskRunRecorder:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def start_run(self, metadata: RunMetadata, *, run_id: RunId | None = None) -> RunId:
        if not isinstance(metadata, RunMetadata):
            raise TypeError("metadata must be a RunMetadata")
        resolved = self._resolve_run_id(run_id)
        run_dir = self.path_for(resolved)
        for artifact in _RUN_ARTIFACT_FILES:
            if (run_dir / artifact).exists():
                raise FileExistsError(
                    f"run directory already contains recorder artifact {artifact!r}: {run_dir}"
                )
        run_dir.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(run_dir / "git-commit", metadata.git_commit + "\n")
        _atomic_write_text(run_dir / "seed", f"{metadata.seed}\n")
        _atomic_write_text(run_dir / "config.json", _to_json(metadata.config))
        return resolved

    def finalize(self, run_id: RunId, summary: RunSummary) -> None:
        if not isinstance(summary, RunSummary):
            raise TypeError("summary must be a RunSummary")
        run_dir = self.path_for(run_id)
        if not run_dir.exists():
            raise FileNotFoundError(f"run directory not found: {run_dir}")
        payload = {
            "total_steps": summary.total_steps,
            "final_eval": dict(summary.final_eval),
            "extra": dict(summary.extra),
            "finalized_at": datetime.now(UTC).isoformat(),
        }
        _atomic_write_text(
            run_dir / "summary.json",
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
        )

    def path_for(self, run_id: RunId) -> Path:
        if not _RUN_ID_PATTERN.match(run_id):
            raise ValueError(f"invalid run_id {run_id!r}; must match [A-Za-z0-9_-]+")
        return self._root / run_id

    def _resolve_run_id(self, run_id: RunId | None) -> RunId:
        if run_id is not None:
            if not _RUN_ID_PATTERN.match(run_id):
                raise ValueError(f"invalid run_id {run_id!r}; must match [A-Za-z0-9_-]+")
            return run_id
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        suffix = secrets.token_hex(4)
        return RunId(f"{timestamp}-{suffix}")


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w",
        dir=target.parent,
        prefix=target.name,
        suffix=".tmp",
        delete=False,
        encoding="utf-8",
    ) as handle:
        tmp_path = Path(handle.name)
        handle.write(content)
    os.replace(tmp_path, target)


def _to_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, indent=2, default=_json_fallback) + "\n"


def _json_fallback(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    return repr(value)
