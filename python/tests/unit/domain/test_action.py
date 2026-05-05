from __future__ import annotations

import dataclasses

import pytest

from helperbot.domain.action import (
    Action,
    ActionKind,
    action_from_wire,
    action_to_wire,
)


class TestAction:
    def test_construct_with_default_payload(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON)
        assert action.kind is ActionKind.MENU_BUTTON
        assert dict(action.payload) == {}

    def test_payload_is_immutable_view(self) -> None:
        action = Action(kind=ActionKind.CARD_CLICKED, payload={"player": "p1"})
        with pytest.raises(TypeError):
            action.payload["player"] = "p2"  # type: ignore[index]

    def test_action_is_frozen_dataclass(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON)
        with pytest.raises(dataclasses.FrozenInstanceError):
            action.kind = ActionKind.CARD_CLICKED  # type: ignore[misc]

    def test_invalid_kind_rejected(self) -> None:
        with pytest.raises(TypeError, match="kind"):
            Action(kind="click_card")  # type: ignore[arg-type]

    def test_invalid_payload_rejected(self) -> None:
        with pytest.raises(TypeError, match="payload"):
            Action(kind=ActionKind.MENU_BUTTON, payload=[("a", 1)])  # type: ignore[arg-type]


class TestActionWireRoundtrip:
    def test_to_wire_emits_kind_string_and_payload_keys(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"player": "p1", "cardId": "uuid-1"},
        )
        assert action_to_wire(action) == {
            "kind": "click_card",
            "player": "p1",
            "cardId": "uuid-1",
        }

    def test_from_wire_parses_known_kind(self) -> None:
        action = action_from_wire({"kind": "menu_button", "player": "p2", "arg": "yes"})
        assert action.kind is ActionKind.MENU_BUTTON
        assert dict(action.payload) == {"player": "p2", "arg": "yes"}

    def test_from_wire_rejects_unknown_kind(self) -> None:
        with pytest.raises(ValueError, match="unknown action kind"):
            action_from_wire({"kind": "fly"})

    def test_from_wire_rejects_missing_kind(self) -> None:
        with pytest.raises(ValueError, match="missing 'kind'"):
            action_from_wire({"player": "p1"})

    def test_from_wire_rejects_non_mapping(self) -> None:
        with pytest.raises(TypeError, match="frame"):
            action_from_wire(["kind", "menu_button"])  # type: ignore[arg-type]

    def test_round_trip_preserves_action(self) -> None:
        original = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"player": "p1", "cardId": "uuid-1", "cardName": "Anger"},
        )
        wire = action_to_wire(original)
        recovered = action_from_wire(wire)
        assert recovered == original
