from __future__ import annotations

from typing import TYPE_CHECKING

from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

if TYPE_CHECKING:
    from collections.abc import Callable

    from helperbot.domain.policy import Policy


def _make_random(seed: int) -> Policy:
    return RandomPolicy.from_seed(seed)


def _make_heuristic(seed: int) -> Policy:
    del seed
    return HeuristicPolicy()


_BUILTIN_FACTORIES: dict[str, Callable[[int], Policy]] = {
    "random": _make_random,
    "heuristic": _make_heuristic,
}


def available_policy_ids() -> tuple[str, ...]:
    return tuple(sorted(_BUILTIN_FACTORIES))


def build_policy(policy_id: str, *, seed: int) -> Policy:
    factory = _BUILTIN_FACTORIES.get(policy_id)
    if factory is None:
        raise ValueError(
            f"unknown policy id: {policy_id!r} (available: {', '.join(available_policy_ids())})"
        )
    return factory(seed)
