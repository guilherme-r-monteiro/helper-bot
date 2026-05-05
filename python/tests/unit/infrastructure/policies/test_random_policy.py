from __future__ import annotations

import numpy as np
import pytest

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.errors import IllegalActionError
from helperbot.domain.policy import Policy
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies.random_policy import RandomPolicy


def _legal_actions() -> list[Action]:
    return [
        Action(kind=ActionKind.MENU_BUTTON, payload={"arg": label})
        for label in ("a", "b", "c", "d", "e")
    ]


class TestRandomPolicyDeterminism:
    def test_same_seed_produces_identical_actions(self) -> None:
        actions = _legal_actions()
        observation = GameState()
        a = RandomPolicy.from_seed(seed=7)
        b = RandomPolicy.from_seed(seed=7)
        for _ in range(20):
            picked_a, visits_a = a.select_action(observation, actions)
            picked_b, visits_b = b.select_action(observation, actions)
            assert picked_a == picked_b
            assert visits_a is None
            assert visits_b is None

    def test_different_seeds_produce_at_least_one_difference(self) -> None:
        actions = _legal_actions()
        observation = GameState()
        a = RandomPolicy.from_seed(seed=1)
        b = RandomPolicy.from_seed(seed=2)
        differed = any(
            a.select_action(observation, actions)[0] != b.select_action(observation, actions)[0]
            for _ in range(50)
        )
        assert differed


class TestRandomPolicyValidation:
    def test_empty_legal_actions_raises(self) -> None:
        policy = RandomPolicy.from_seed(seed=1)
        with pytest.raises(IllegalActionError, match="empty legal_actions"):
            policy.select_action(GameState(), ())

    def test_non_generator_rejected(self) -> None:
        with pytest.raises(TypeError, match=r"numpy\.random\.Generator"):
            RandomPolicy(rng="not-a-generator")  # type: ignore[arg-type]

    def test_satisfies_policy_protocol(self) -> None:
        policy = RandomPolicy.from_seed(seed=1)
        assert isinstance(policy, Policy)


class TestRandomPolicyDistribution:
    def test_returns_actions_only_from_legal_set(self) -> None:
        actions = _legal_actions()
        policy = RandomPolicy(np.random.default_rng(42))
        for _ in range(100):
            chosen, _ = policy.select_action(GameState(), actions)
            assert chosen in actions
