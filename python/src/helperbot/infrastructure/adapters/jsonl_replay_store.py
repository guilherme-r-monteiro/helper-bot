from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from helperbot.application.ports.replay_store import ReplayId
from helperbot.domain.episode import Episode

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

_REPLAY_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_FILE_SUFFIX = ".jsonl"
_TEMP_SUFFIX = ".jsonl.tmp"


class JsonlReplayStore:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def write(self, episode: Episode) -> ReplayId:
        replay_id = ReplayId(uuid.uuid4().hex)
        target = self.path_for(replay_id)
        tmp = target.with_name(target.name + ".tmp")
        try:
            with tmp.open("w", encoding="utf-8") as fh:
                for line in episode.to_jsonl_lines():
                    fh.write(line)
                    fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return replay_id

    def read(self, replay_id: ReplayId) -> Episode:
        path = self.path_for(replay_id)
        with path.open("r", encoding="utf-8") as fh:
            return Episode.from_jsonl_lines(_iter_nonempty_lines(fh))

    def list(self) -> Iterable[ReplayId]:
        if not self._root.exists():
            return ()
        ids = sorted(
            ReplayId(entry.name[: -len(_FILE_SUFFIX)])
            for entry in self._root.iterdir()
            if entry.is_file() and entry.name.endswith(_FILE_SUFFIX)
        )
        return tuple(ids)

    def path_for(self, replay_id: ReplayId) -> Path:
        if not _REPLAY_ID_PATTERN.match(replay_id):
            raise ValueError(f"invalid replay_id: {replay_id!r}")
        return self._root / f"{replay_id}{_FILE_SUFFIX}"


def _iter_nonempty_lines(source: Iterable[str]) -> Iterator[str]:
    for line in source:
        stripped = line.rstrip("\n").rstrip("\r")
        if stripped:
            yield stripped
