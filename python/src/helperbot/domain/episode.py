from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import NewType

from .action import Action
from .outcome import Outcome
from .state import GameState

Reward = NewType("Reward", float)

REWARD_WIN: Reward = Reward(1.0)
REWARD_LOSS: Reward = Reward(-1.0)
REWARD_DRAW: Reward = Reward(0.0)
REWARD_ABORTED: Reward = Reward(0.0)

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
