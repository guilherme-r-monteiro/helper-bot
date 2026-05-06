from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.episode import (
    JSONL_VERSION,
    Episode,
    EpisodeStep,
    Reward,
)
from helperbot.domain.outcome import Outcome
from helperbot.domain.state import GameState


def _json_atoms() -> st.SearchStrategy[Any]:
    return st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-(2**31), max_value=2**31 - 1),
        st.text(max_size=12),
    )


def _json_objects() -> st.SearchStrategy[dict[str, Any]]:
    return st.recursive(
        _json_atoms(),
        lambda children: st.one_of(
            st.lists(children, max_size=4),
            st.dictionaries(st.text(max_size=8), children, max_size=4),
        ),
        max_leaves=8,
    ).filter(lambda v: isinstance(v, dict))


_action_kinds = st.sampled_from([ActionKind.CARD_CLICKED, ActionKind.MENU_BUTTON])
_outcomes = st.sampled_from(list(Outcome))
_finite_floats = st.floats(allow_nan=False, allow_infinity=False, width=64)


_RESERVED_PAYLOAD_KEYS = frozenset({"kind"})


@st.composite
def _actions(draw: st.DrawFn) -> Action:
    payload = {k: v for k, v in draw(_json_objects()).items() if k not in _RESERVED_PAYLOAD_KEYS}
    return Action(kind=draw(_action_kinds), payload=payload)


@st.composite
def _steps(draw: st.DrawFn) -> EpisodeStep:
    state = GameState(engine_view=draw(_json_objects()))
    mcts_visits = draw(
        st.dictionaries(st.text(max_size=8), st.integers(min_value=0, max_value=10_000), max_size=4)
    )
    action = draw(st.one_of(st.none(), _actions()))
    reward = Reward(draw(_finite_floats))
    return EpisodeStep(state=state, mcts_visits=mcts_visits, action=action, reward=reward)


@st.composite
def _episodes(draw: st.DrawFn) -> Episode:
    steps = draw(st.lists(_steps(), max_size=6))
    outcome = draw(_outcomes)
    return Episode(steps=tuple(steps), outcome=outcome)


@given(episode=_episodes())
@settings(max_examples=100, deadline=None)
def test_jsonl_round_trip_preserves_episode(episode: Episode) -> None:
    lines = list(episode.to_jsonl_lines())
    parsed = Episode.from_jsonl_lines(iter(lines))
    assert parsed == episode


def test_to_jsonl_lines_is_a_generator() -> None:
    episode = Episode(steps=(), outcome=Outcome.WINNER)
    result = episode.to_jsonl_lines()
    assert isinstance(result, Iterator)


def test_to_jsonl_lines_does_not_eagerly_realize_steps() -> None:
    consumed: list[int] = []

    def step_source() -> Iterator[EpisodeStep]:
        for i in range(3):
            consumed.append(i)
            yield EpisodeStep(state=GameState(engine_view={"i": i}))

    episode = Episode(steps=tuple(step_source()), outcome=Outcome.WINNER)
    consumed.clear()

    gen = episode.to_jsonl_lines()
    first = next(gen)

    assert first.startswith("{")
    assert consumed == []


def test_from_jsonl_lines_rejects_empty_input() -> None:
    with pytest.raises(ValueError, match="empty"):
        Episode.from_jsonl_lines(iter([]))


def test_from_jsonl_lines_rejects_unknown_version() -> None:
    bogus = '{"v": 999, "outcome": "winner"}'
    with pytest.raises(ValueError, match="version"):
        Episode.from_jsonl_lines(iter([bogus]))


def test_from_jsonl_lines_rejects_non_object_header() -> None:
    with pytest.raises(ValueError, match="object"):
        Episode.from_jsonl_lines(iter(["[1,2,3]"]))


def test_from_jsonl_lines_rejects_header_missing_outcome() -> None:
    bogus = '{"v": 1}'
    with pytest.raises(ValueError, match="outcome"):
        Episode.from_jsonl_lines(iter([bogus]))


def test_from_jsonl_lines_rejects_step_frame_not_object() -> None:
    header = f'{{"v": {JSONL_VERSION}, "outcome": "winner"}}'
    with pytest.raises(ValueError, match="object"):
        Episode.from_jsonl_lines(iter([header, "42"]))


def test_from_jsonl_lines_rejects_step_missing_field() -> None:
    header = f'{{"v": {JSONL_VERSION}, "outcome": "winner"}}'
    incomplete_step = '{"state": {}, "mcts_visits": {}, "action": null}'
    with pytest.raises(ValueError, match="reward"):
        Episode.from_jsonl_lines(iter([header, incomplete_step]))


def test_jsonl_round_trip_with_action() -> None:
    step = EpisodeStep(
        state=GameState(engine_view={"turn": 1}),
        mcts_visits={"a": 3, "b": 5},
        action=Action(kind=ActionKind.MENU_BUTTON, payload={"button": "end-turn"}),
        reward=Reward(0.0),
    )
    episode = Episode(steps=(step,), outcome=Outcome.LOSER)
    parsed = Episode.from_jsonl_lines(episode.to_jsonl_lines())
    assert parsed == episode
