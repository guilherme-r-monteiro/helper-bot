from __future__ import annotations

import dataclasses

import pytest

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.episode import (
    REWARD_ABORTED,
    REWARD_DRAW,
    REWARD_LOSS,
    REWARD_WIN,
    Episode,
    EpisodeStep,
    terminal_reward,
)
from helperbot.domain.outcome import Outcome
from helperbot.domain.state import GameState


def _make_step(*, with_action: bool = True, with_visits: bool = True) -> EpisodeStep:
    action = Action(kind=ActionKind.MENU_BUTTON, payload={"arg": "yes"}) if with_action else None
    return EpisodeStep(
        state=GameState(engine_view={"phase": "main"}),
        mcts_visits={"a1": 4, "a2": 1} if with_visits else {},
        action=action,
        reward=REWARD_DRAW,
    )


class TestTerminalReward:
    @pytest.mark.parametrize(
        ("outcome", "expected"),
        [
            (Outcome.WINNER, REWARD_WIN),
            (Outcome.LOSER, REWARD_LOSS),
            (Outcome.DISCONNECTED, REWARD_ABORTED),
            (Outcome.INTERNAL_ERROR, REWARD_ABORTED),
        ],
    )
    def test_known_outcomes_map_to_documented_reward(
        self, outcome: Outcome, expected: float
    ) -> None:
        assert terminal_reward(outcome) == expected

    def test_unknown_outcome_rejected(self) -> None:
        with pytest.raises(ValueError, match="unknown outcome"):
            terminal_reward("not-an-outcome")  # type: ignore[arg-type]


class TestEpisodeStep:
    def test_construct_minimal(self) -> None:
        step = EpisodeStep(state=GameState())
        assert step.action is None
        assert dict(step.mcts_visits) == {}
        assert step.reward == REWARD_DRAW

    def test_visits_view_is_immutable(self) -> None:
        step = _make_step()
        with pytest.raises(TypeError):
            step.mcts_visits["a1"] = 99  # type: ignore[index]

    def test_step_is_frozen(self) -> None:
        step = _make_step()
        with pytest.raises(dataclasses.FrozenInstanceError):
            step.reward = REWARD_WIN  # type: ignore[misc]

    def test_invalid_state_rejected(self) -> None:
        with pytest.raises(TypeError, match="state"):
            EpisodeStep(state="not-a-state")  # type: ignore[arg-type]

    def test_invalid_visits_rejected(self) -> None:
        with pytest.raises(TypeError, match="mcts_visits"):
            EpisodeStep(state=GameState(), mcts_visits=[("a", 1)])  # type: ignore[arg-type]

    def test_invalid_action_rejected(self) -> None:
        with pytest.raises(TypeError, match="action"):
            EpisodeStep(state=GameState(), action="click")  # type: ignore[arg-type]


class TestEpisode:
    def test_terminal_reward_back_fills_from_outcome(self) -> None:
        episode = Episode(steps=[_make_step()], outcome=Outcome.WINNER)
        assert episode.terminal_reward == REWARD_WIN

    def test_episode_steps_normalized_to_tuple(self) -> None:
        steps_list = [_make_step(), _make_step()]
        episode = Episode(steps=steps_list, outcome=Outcome.LOSER)
        assert isinstance(episode.steps, tuple)
        assert len(episode.steps) == 2

    def test_episode_is_frozen(self) -> None:
        episode = Episode(steps=[_make_step()], outcome=Outcome.WINNER)
        with pytest.raises(dataclasses.FrozenInstanceError):
            episode.outcome = Outcome.LOSER  # type: ignore[misc]

    def test_invalid_outcome_rejected(self) -> None:
        with pytest.raises(TypeError, match="outcome"):
            Episode(steps=[_make_step()], outcome="winner")  # type: ignore[arg-type]
