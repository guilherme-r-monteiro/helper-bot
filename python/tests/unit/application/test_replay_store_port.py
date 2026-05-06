from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from helperbot.application.ports.replay_store import IReplayStore, ReplayId
from helperbot.domain.episode import Episode
from helperbot.domain.outcome import Outcome

if TYPE_CHECKING:
    from collections.abc import Iterable


class _FakeStore:
    def __init__(self) -> None:
        self._items: dict[ReplayId, Episode] = {}

    def write(self, episode: Episode) -> ReplayId:
        replay_id = ReplayId(f"replay-{len(self._items)}")
        self._items[replay_id] = episode
        return replay_id

    def read(self, replay_id: ReplayId) -> Episode:
        return self._items[replay_id]

    def list(self) -> Iterable[ReplayId]:
        return tuple(self._items)

    def path_for(self, replay_id: ReplayId) -> Path:
        return Path(f"/tmp/{replay_id}.jsonl")


class _PartialStore:
    def write(self, episode: Episode) -> ReplayId:
        return ReplayId("x")


class TestIReplayStoreProtocol:
    def test_runtime_checkable_accepts_full_implementation(self) -> None:
        assert isinstance(_FakeStore(), IReplayStore)

    def test_runtime_checkable_rejects_partial_implementation(self) -> None:
        assert not isinstance(_PartialStore(), IReplayStore)

    def test_round_trip_via_protocol_typed_handle(self) -> None:
        store: IReplayStore = _FakeStore()
        episode = Episode(steps=(), outcome=Outcome.WINNER)
        replay_id = store.write(episode)

        assert store.read(replay_id) == episode
        assert replay_id in tuple(store.list())
        assert store.path_for(replay_id).suffix == ".jsonl"
