from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import random
    from collections.abc import Mapping, Sequence


def pick_random_action(
    legal_actions: Sequence[Mapping[str, Any]],
    rng: random.Random,
) -> Mapping[str, Any]:
    if not legal_actions:
        raise ValueError("legal_actions must be non-empty")
    index = math.floor(rng.random() * len(legal_actions))
    if index >= len(legal_actions):
        index = len(legal_actions) - 1
    return legal_actions[index]
