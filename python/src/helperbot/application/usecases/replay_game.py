from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from helperbot.domain.episode import Episode

if TYPE_CHECKING:
    from collections.abc import Iterator

    from helperbot.application.ports.replay_store import IReplayStore, ReplayId
    from helperbot.domain.episode import EpisodeStep


@dataclass(frozen=True)
class ReplaySession:
    game_id: str
    episode: Episode

    def __post_init__(self) -> None:
        if not isinstance(self.episode, Episode):
            raise TypeError("ReplaySession.episode must be an Episode")

    def __iter__(self) -> Iterator[EpisodeStep]:
        return iter(self.episode.steps)

    def __len__(self) -> int:
        return len(self.episode.steps)


def replay_game(store: IReplayStore, replay_id: ReplayId) -> ReplaySession:
    episode = store.read(replay_id)
    return ReplaySession(game_id=str(replay_id), episode=episode)
