from __future__ import annotations

import json
import logging
import random
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.errors import GameAbortedError
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.adapters.jsonl_replay_store import JsonlReplayStore

from ._helpers import pick_random_action
from .conftest import DECK_FIXTURES_DIR

if TYPE_CHECKING:
    from pathlib import Path

    from helperbot.application.ports.replay_store import ReplayId
    from helperbot.domain.episode import Episode


_MAX_ACTIONS_FOR_RECORDING_TEST = 60


def _load_deck(name: str) -> list[str]:
    return [str(card_id) for card_id in json.loads((DECK_FIXTURES_DIR / name).read_text("utf-8"))]


@pytest.mark.integration
def test_adapter_without_replay_store_still_works(
    node_executable: str, bridge_script_path: Path
) -> None:
    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
    )
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    with adapter:
        view = adapter.start_game(deck_a, deck_b, seed=11, game_id="no-store")
        assert view.legal_actions
        adapter.close("no-store")


@pytest.mark.integration
def test_adapter_with_replay_store_writes_one_file_per_closed_game(
    node_executable: str, bridge_script_path: Path, tmp_path: Path
) -> None:
    store = JsonlReplayStore(root=tmp_path)
    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        replay_store=store,
    )
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")
    rng = random.Random(42)

    with adapter:
        view = adapter.start_game(deck_a, deck_b, seed=42, game_id="rec-1")
        legal = list(view.legal_actions)
        actions = 0
        try:
            while view.terminal is None and actions < _MAX_ACTIONS_FOR_RECORDING_TEST and legal:
                action = pick_random_action(legal, rng)
                view = adapter.apply_action("rec-1", action)
                legal = list(view.legal_actions)
                actions += 1
        except GameAbortedError:
            pass
        adapter.close("rec-1")

    listed = tuple(store.list())
    assert len(listed) == 1, f"expected exactly one replay, got {listed}"
    episode = store.read(listed[0])
    assert len(episode.steps) >= 1


@pytest.mark.integration
def test_adapter_swallows_replay_store_failures(
    node_executable: str,
    bridge_script_path: Path,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    class _BrokenStore:
        def write(self, episode: Episode) -> ReplayId:
            raise RuntimeError("disk on fire")

        def read(self, replay_id: ReplayId) -> Episode:
            raise NotImplementedError

        def list(self) -> tuple[ReplayId, ...]:
            return ()

        def path_for(self, replay_id: ReplayId) -> Path:
            return tmp_path / f"{replay_id}.jsonl"

    adapter = HeadlessEngineAdapter(
        node_executable_path=node_executable,
        bridge_script_path=str(bridge_script_path),
        replay_store=_BrokenStore(),
    )
    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    logger_name = "helperbot.infrastructure.adapters.headless_engine"
    with caplog.at_level(logging.WARNING, logger=logger_name), adapter:
        adapter.start_game(deck_a, deck_b, seed=3, game_id="broken")
        adapter.close("broken")

    assert any(
        "failed to persist replay" in record.message and "broken" in str(record.args)
        for record in caplog.records
    )
