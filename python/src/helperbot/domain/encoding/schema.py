from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ._card_id import CardId

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

DEFAULT_CARD_DIM = 64
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class FeatureLayout:
    keys: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.keys, tuple):
            object.__setattr__(self, "keys", tuple(self.keys))
        seen: set[str] = set()
        for key in self.keys:
            if not isinstance(key, str):
                raise TypeError("FeatureLayout keys must be strings")
            if key in seen:
                raise ValueError(f"duplicate FeatureLayout key: {key!r}")
            seen.add(key)

    def to_json(self) -> dict[str, Any]:
        return {"keys": list(self.keys)}

    @classmethod
    def from_json(cls, payload: Mapping[str, Any]) -> FeatureLayout:
        if "keys" not in payload:
            raise ValueError("FeatureLayout JSON missing 'keys'")
        return cls(keys=tuple(str(key) for key in payload["keys"]))


@dataclass(frozen=True)
class EncodingSchema:
    card_vocabulary: tuple[CardId, ...]
    card_dim: int = DEFAULT_CARD_DIM
    feature_layout: FeatureLayout = field(default_factory=lambda: FeatureLayout(keys=()))
    version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.card_vocabulary, tuple):
            object.__setattr__(self, "card_vocabulary", tuple(self.card_vocabulary))
        if not all(isinstance(card_id, str) for card_id in self.card_vocabulary):
            raise TypeError("card_vocabulary must contain str CardIds")
        if len(set(self.card_vocabulary)) != len(self.card_vocabulary):
            raise ValueError("card_vocabulary contains duplicate CardIds")
        if self.card_dim < 1:
            raise ValueError("card_dim must be >= 1")
        if not isinstance(self.feature_layout, FeatureLayout):
            raise TypeError("feature_layout must be a FeatureLayout")
        if self.version != SCHEMA_VERSION:
            raise ValueError(
                f"unsupported schema version {self.version!r} (expected {SCHEMA_VERSION})"
            )

    @property
    def vocabulary_size(self) -> int:
        return len(self.card_vocabulary)

    def index_of(self, card_id: str) -> int:
        try:
            return self.card_vocabulary.index(CardId(card_id))
        except ValueError as exc:
            raise KeyError(card_id) from exc

    def to_json(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "card_dim": self.card_dim,
            "feature_layout": self.feature_layout.to_json(),
            "card_vocabulary": list(self.card_vocabulary),
        }

    def to_json_string(self) -> str:
        return json.dumps(self.to_json(), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, payload: Mapping[str, Any]) -> EncodingSchema:
        for required in ("version", "card_dim", "feature_layout", "card_vocabulary"):
            if required not in payload:
                raise ValueError(f"schema JSON missing {required!r}")
        return cls(
            card_vocabulary=tuple(CardId(str(card_id)) for card_id in payload["card_vocabulary"]),
            card_dim=int(payload["card_dim"]),
            feature_layout=FeatureLayout.from_json(payload["feature_layout"]),
            version=int(payload["version"]),
        )

    @classmethod
    def from_json_string(cls, raw: str) -> EncodingSchema:
        return cls.from_json(json.loads(raw))


def deterministic_vocabulary(card_ids: Sequence[str]) -> tuple[CardId, ...]:
    seen: set[str] = set()
    unique: list[CardId] = []
    for card_id in card_ids:
        if card_id in seen:
            continue
        seen.add(card_id)
        unique.append(CardId(card_id))
    unique.sort()
    return tuple(unique)
