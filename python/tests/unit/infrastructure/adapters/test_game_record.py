from __future__ import annotations

from helperbot.application.ports.game_engine import Terminal
from helperbot.domain.action import ActionKind
from helperbot.domain.outcome import Outcome
from helperbot.infrastructure.adapters.headless_engine import (
    _GameRecord,
    _outcome_from_terminal,
)


def test_record_yields_terminal_only_step_when_no_actions_applied() -> None:
    record = _GameRecord()
    record.initialize({"turn": 0})

    episode = record.build_episode()

    assert len(episode.steps) == 1
    assert episode.steps[0].action is None
    assert episode.outcome is Outcome.DISCONNECTED


def test_record_appends_step_per_action_then_terminal_step() -> None:
    record = _GameRecord()
    record.initialize({"turn": 0})

    record.record_action(
        action={"kind": "menu_button", "button": "end-turn"},
        next_state={"turn": 1},
        terminal=None,
    )
    record.record_action(
        action={"kind": "click_card", "card_id": "anger"},
        next_state={"turn": 2},
        terminal=Terminal(winner="player1", reason="keys"),
    )

    episode = record.build_episode()

    assert [step.state.engine_view.get("turn") for step in episode.steps] == [0, 1, 2]
    assert episode.steps[0].action is not None
    assert episode.steps[0].action.kind is ActionKind.MENU_BUTTON
    assert episode.steps[1].action is not None
    assert episode.steps[1].action.kind is ActionKind.CARD_CLICKED
    assert episode.steps[2].action is None
    assert episode.outcome is Outcome.WINNER


def test_record_action_is_noop_when_not_initialized() -> None:
    record = _GameRecord()

    record.record_action(
        action={"kind": "menu_button", "button": "end-turn"},
        next_state={"turn": 1},
        terminal=None,
    )

    assert record.steps == []
    episode = record.build_episode()
    assert episode.steps == ()


def test_outcome_from_terminal_mappings() -> None:
    assert _outcome_from_terminal(None) is Outcome.DISCONNECTED
    assert _outcome_from_terminal(Terminal(winner=None, reason="concede")) is Outcome.DISCONNECTED
    assert (
        _outcome_from_terminal(Terminal(winner="player1", reason="internal-error"))
        is Outcome.INTERNAL_ERROR
    )
    assert _outcome_from_terminal(Terminal(winner="player1", reason="keys")) is Outcome.WINNER
    assert _outcome_from_terminal(Terminal(winner="player1", reason=None)) is Outcome.WINNER
