from __future__ import annotations

from typing import TYPE_CHECKING, NewType, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

    from helperbot.domain.episode import Episode

ReplayId = NewType("ReplayId", str)


@runtime_checkable
class IReplayStore(Protocol):
    def write(self, episode: Episode) -> ReplayId: ...

    def read(self, replay_id: ReplayId) -> Episode: ...

    def list(self) -> Iterable[ReplayId]: ...

    def path_for(self, replay_id: ReplayId) -> Path: ...
