from __future__ import annotations

import dataclasses
import inspect
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.policy import MctsVisits, Policy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.action import Action
    from helperbot.domain.state import GameState


class _FullPolicy:
    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]:
        return legal_actions[0], None


class _MissingMethod:
    pass


class TestMctsVisits:
    def test_default_construction(self) -> None:
        visits = MctsVisits()
        assert dict(visits.counts) == {}

    def test_is_frozen(self) -> None:
        visits = MctsVisits(counts={0: 4})
        with pytest.raises(dataclasses.FrozenInstanceError):
            visits.counts = {1: 9}  # type: ignore[misc]

    def test_counts_immutable(self) -> None:
        visits = MctsVisits(counts={0: 4})
        with pytest.raises(TypeError):
            visits.counts[1] = 9  # type: ignore[index]

    def test_invalid_counts_mapping_rejected(self) -> None:
        with pytest.raises(TypeError, match="counts must be a mapping"):
            MctsVisits(counts=[(0, 4)])  # type: ignore[arg-type]

    def test_string_key_rejected(self) -> None:
        with pytest.raises(TypeError, match="keys must be int"):
            MctsVisits(counts={"0": 4})  # type: ignore[dict-item]

    def test_string_value_rejected(self) -> None:
        with pytest.raises(TypeError, match="values must be int"):
            MctsVisits(counts={0: "4"})  # type: ignore[dict-item]

    def test_negative_count_rejected(self) -> None:
        with pytest.raises(ValueError, match="cannot be negative"):
            MctsVisits(counts={0: -1})


class TestPolicyProtocol:
    def test_runtime_checkable_accepts_full_impl(self) -> None:
        assert isinstance(_FullPolicy(), Policy)

    def test_runtime_checkable_rejects_missing_method(self) -> None:
        assert not isinstance(_MissingMethod(), Policy)

    def test_protocol_has_exactly_one_method(self) -> None:
        public = [
            name
            for name in dir(Policy)
            if not name.startswith("_") and callable(getattr(Policy, name))
        ]
        assert public == ["select_action"]

    def test_simulations_is_keyword_only(self) -> None:
        sig = inspect.signature(_FullPolicy().select_action)
        param = sig.parameters["simulations"]
        assert param.kind == inspect.Parameter.KEYWORD_ONLY
