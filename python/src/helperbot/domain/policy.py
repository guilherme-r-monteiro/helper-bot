from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Sequence

    from .action import Action
    from .state import GameState


@dataclass(frozen=True)
class MctsVisits:
    counts: Mapping[int, int] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.counts, Mapping):
            raise TypeError("MctsVisits.counts must be a mapping")
        for key, value in self.counts.items():
            if not isinstance(key, int):
                raise TypeError("MctsVisits keys must be int action indices")
            if not isinstance(value, int):
                raise TypeError("MctsVisits values must be int counts")
            if value < 0:
                raise ValueError("MctsVisits counts cannot be negative")
        object.__setattr__(self, "counts", MappingProxyType(dict(self.counts)))

    def __reduce__(self) -> tuple[type, tuple[dict[int, int]]]:
        return (self.__class__, (dict(self.counts),))


@runtime_checkable
class Policy(Protocol):
    def select_action(
        self,
        observation: GameState,
        legal_actions: Sequence[Action],
        *,
        simulations: int | None = None,
    ) -> tuple[Action, MctsVisits | None]: ...
