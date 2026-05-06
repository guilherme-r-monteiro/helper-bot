from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any


class ActionKind(Enum):
    CARD_CLICKED = "click_card"
    MENU_BUTTON = "menu_button"


@dataclass(frozen=True)
class Action:
    kind: ActionKind
    payload: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ActionKind):
            raise TypeError("Action.kind must be an ActionKind")
        if not isinstance(self.payload, Mapping):
            raise TypeError("Action.payload must be a mapping")
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


def action_to_wire(action: Action) -> dict[str, Any]:
    return {"kind": action.kind.value, **dict(action.payload)}


def action_from_wire(frame: Mapping[str, Any]) -> Action:
    if not isinstance(frame, Mapping):
        raise TypeError("frame must be a mapping")
    if "kind" not in frame:
        raise ValueError("wire action missing 'kind'")
    raw_kind = frame["kind"]
    try:
        kind = ActionKind(raw_kind)
    except ValueError as exc:
        raise ValueError(f"unknown action kind: {raw_kind!r}") from exc
    payload = {k: v for k, v in frame.items() if k != "kind"}
    return Action(kind=kind, payload=payload)
