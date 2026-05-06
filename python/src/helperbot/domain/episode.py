from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, NewType

from .action import Action, action_from_wire, action_to_wire
from .outcome import Outcome
from .state import GameState

Reward = NewType("Reward", float)

REWARD_WIN: Reward = Reward(1.0)
REWARD_LOSS: Reward = Reward(-1.0)
REWARD_DRAW: Reward = Reward(0.0)
REWARD_ABORTED: Reward = Reward(0.0)

JSONL_VERSION = 1

_REWARD_BY_OUTCOME: Mapping[Outcome, Reward] = MappingProxyType(
    {
        Outcome.WINNER: REWARD_WIN,
        Outcome.LOSER: REWARD_LOSS,
        Outcome.DISCONNECTED: REWARD_ABORTED,
        Outcome.INTERNAL_ERROR: REWARD_ABORTED,
    }
)


def terminal_reward(outcome: Outcome) -> Reward:
    if outcome not in _REWARD_BY_OUTCOME:
        raise ValueError(f"unknown outcome: {outcome!r}")
    return _REWARD_BY_OUTCOME[outcome]


@dataclass(frozen=True)
class EpisodeStep:
    state: GameState
    mcts_visits: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    action: Action | None = None
    reward: Reward = REWARD_DRAW

    def __post_init__(self) -> None:
        if not isinstance(self.state, GameState):
            raise TypeError("EpisodeStep.state must be a GameState")
        if not isinstance(self.mcts_visits, Mapping):
            raise TypeError("EpisodeStep.mcts_visits must be a mapping")
        object.__setattr__(self, "mcts_visits", MappingProxyType(dict(self.mcts_visits)))
        if self.action is not None and not isinstance(self.action, Action):
            raise TypeError("EpisodeStep.action must be an Action or None")


@dataclass(frozen=True)
class Episode:
    steps: Sequence[EpisodeStep]
    outcome: Outcome

    def __post_init__(self) -> None:
        if not isinstance(self.outcome, Outcome):
            raise TypeError("Episode.outcome must be an Outcome enum value")
        object.__setattr__(self, "steps", tuple(self.steps))

    @property
    def terminal_reward(self) -> Reward:
        return terminal_reward(self.outcome)

    def to_jsonl_lines(self) -> Iterator[str]:
        yield json.dumps(
            {"v": JSONL_VERSION, "outcome": self.outcome.value},
            sort_keys=True,
            separators=(",", ":"),
        )
        for step in self.steps:
            yield json.dumps(_step_to_wire(step), sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_jsonl_lines(cls, lines: Iterable[str]) -> Episode:
        iterator = iter(lines)
        try:
            header_line = next(iterator)
        except StopIteration as exc:
            raise ValueError("episode JSONL is empty (missing header)") from exc
        header = json.loads(header_line)
        if not isinstance(header, Mapping):
            raise ValueError("episode JSONL header must be a JSON object")
        if header.get("v") != JSONL_VERSION:
            raise ValueError(f"unsupported episode JSONL version: {header.get('v')!r}")
        if "outcome" not in header:
            raise ValueError("episode JSONL header missing 'outcome'")
        outcome = Outcome(header["outcome"])
        steps = tuple(_step_from_wire(json.loads(line)) for line in iterator)
        return cls(steps=steps, outcome=outcome)


def _step_to_wire(step: EpisodeStep) -> dict[str, Any]:
    return {
        "state": dict(step.state.engine_view),
        "state_hash": step.state.content_hash,
        "mcts_visits": dict(step.mcts_visits),
        "action": action_to_wire(step.action) if step.action is not None else None,
        "reward": float(step.reward),
    }


def step_to_wire(step: EpisodeStep) -> dict[str, Any]:
    return _step_to_wire(step)


def step_from_wire(frame: Mapping[str, Any]) -> EpisodeStep:
    return _step_from_wire(frame)


def _step_from_wire(frame: Mapping[str, Any]) -> EpisodeStep:
    if not isinstance(frame, Mapping):
        raise ValueError("episode step frame must be a JSON object")
    for required in ("state", "mcts_visits", "action", "reward"):
        if required not in frame:
            raise ValueError(f"episode step frame missing {required!r}")
    state = GameState(
        engine_view=frame["state"],
        content_hash=frame.get("state_hash", ""),
    )
    raw_action = frame["action"]
    action = action_from_wire(raw_action) if raw_action is not None else None
    return EpisodeStep(
        state=state,
        mcts_visits=frame["mcts_visits"],
        action=action,
        reward=Reward(float(frame["reward"])),
    )
