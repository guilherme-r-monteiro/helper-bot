from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from helperbot.application.ports.replay_store import IReplayStore, ReplayId
from helperbot.domain.action import Action, ActionKind
from helperbot.domain.episode import Episode, EpisodeStep, Reward
from helperbot.domain.outcome import Outcome
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.jsonl_replay_store import JsonlReplayStore

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path


def _episode(turn: int, outcome: Outcome = Outcome.WINNER) -> Episode:
    step = EpisodeStep(
        state=GameState(engine_view={"turn": turn}),
        mcts_visits={"a": turn, "b": turn + 1},
        action=Action(kind=ActionKind.MENU_BUTTON, payload={"button": "end-turn"}),
        reward=Reward(0.0),
    )
    return Episode(steps=(step,), outcome=outcome)


def test_satisfies_ireplaystore_protocol(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    assert isinstance(store, IReplayStore)


def test_write_then_read_round_trip(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    episode = _episode(turn=3)

    replay_id = store.write(episode)
    parsed = store.read(replay_id)

    assert parsed == episode


def test_write_creates_jsonl_file_at_path_for(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    replay_id = store.write(_episode(turn=1))

    path = store.path_for(replay_id)

    assert path.exists()
    assert path.suffix == ".jsonl"
    assert path.parent == tmp_path


def test_list_is_sorted_and_excludes_temp_files(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    ids = [store.write(_episode(turn=i)) for i in range(3)]

    (tmp_path / "halfwritten.jsonl.tmp").write_text("garbage")
    (tmp_path / "ignore-me.txt").write_text("not a replay")

    listed = tuple(store.list())

    assert listed == tuple(sorted(ids))


def test_list_returns_empty_when_directory_was_removed(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    tmp_path.rmdir()

    assert tuple(store.list()) == ()


def test_two_writes_to_distinct_ids_do_not_interfere(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    a = _episode(turn=10, outcome=Outcome.WINNER)
    b = _episode(turn=20, outcome=Outcome.LOSER)

    id_a = store.write(a)
    id_b = store.write(b)

    assert id_a != id_b
    assert store.read(id_a) == a
    assert store.read(id_b) == b


def test_failure_during_write_leaves_no_jsonl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = JsonlReplayStore(root=tmp_path)
    episode = _episode(turn=1)

    def exploding_lines(_self: Episode) -> Iterator[str]:
        yield '{"v": 1, "outcome": "winner"}'
        raise RuntimeError("simulated kill mid-write")

    monkeypatch.setattr(Episode, "to_jsonl_lines", exploding_lines)

    with pytest.raises(RuntimeError, match="simulated kill"):
        store.write(episode)

    assert tuple(p for p in tmp_path.iterdir() if p.suffix == ".jsonl") == ()
    assert tuple(p for p in tmp_path.iterdir() if p.name.endswith(".jsonl.tmp")) == ()


def test_path_for_rejects_path_traversal(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)

    with pytest.raises(ValueError, match="invalid replay_id"):
        store.path_for(ReplayId("../escape"))


def test_path_for_rejects_separator(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)

    with pytest.raises(ValueError, match="invalid replay_id"):
        store.path_for(ReplayId("a/b"))


def test_read_propagates_missing_file(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)

    with pytest.raises(FileNotFoundError):
        store.read(ReplayId("never-written"))
