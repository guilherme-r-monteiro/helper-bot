from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from helperbot.domain.errors import IllegalActionError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.policy import MctsVisits
    from helperbot.domain.state import GameState


class RandomPolicy:
    def __init__(self, rng: np.random.Generator) -> None:
        if not isinstance(rng, np.random.Generator):
            raise TypeError("rng must be a numpy.random.Generator")
        self._rng = rng

    @classmethod
    def from_seed(cls, seed: int) -> RandomPolicy:
        return cls(np.random.default_rng(seed))

    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        del observation, simulations
        if not legal_actions:
            raise IllegalActionError("RandomPolicy received an empty legal_actions sequence")
        index = int(self._rng.integers(0, len(legal_actions)))
        return legal_actions[index], None
