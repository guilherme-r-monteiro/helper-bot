from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType


@dataclass(frozen=True)
class PerPlayerObservation:
    name: str
    hand_card_indices: tuple[int, ...] = ()
    deck_card_indices: tuple[int, ...] = ()
    discard_card_indices: tuple[int, ...] = ()
    archives_card_indices: tuple[int, ...] = ()
    in_play_card_indices: tuple[int, ...] = ()
    scalar_features: Mapping[str, float] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        for attr in (
            "hand_card_indices",
            "deck_card_indices",
            "discard_card_indices",
            "archives_card_indices",
            "in_play_card_indices",
        ):
            value = getattr(self, attr)
            if not isinstance(value, tuple):
                object.__setattr__(self, attr, tuple(value))
        if not isinstance(self.scalar_features, Mapping):
            raise TypeError("scalar_features must be a mapping")
        object.__setattr__(
            self,
            "scalar_features",
            MappingProxyType({str(k): float(v) for k, v in self.scalar_features.items()}),
        )


@dataclass(frozen=True)
class Observation:
    active_player: str | None
    current_phase: str
    round: int
    players: tuple[PerPlayerObservation, ...]
    global_features: Mapping[str, float] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        if not isinstance(self.players, tuple):
            object.__setattr__(self, "players", tuple(self.players))
        for player in self.players:
            if not isinstance(player, PerPlayerObservation):
                raise TypeError("players must contain PerPlayerObservation instances")
        if not isinstance(self.global_features, Mapping):
            raise TypeError("global_features must be a mapping")
        object.__setattr__(
            self,
            "global_features",
            MappingProxyType({str(k): float(v) for k, v in self.global_features.items()}),
        )
