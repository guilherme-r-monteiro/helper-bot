from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class GameState:
    engine_view: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.engine_view, Mapping):
            raise TypeError("GameState.engine_view must be a mapping")
        frozen_view = MappingProxyType(dict(self.engine_view))
        object.__setattr__(self, "engine_view", frozen_view)
        if not self.content_hash:
            object.__setattr__(self, "content_hash", _hash_engine_view(frozen_view))


def _hash_engine_view(view: Mapping[str, Any]) -> str:
    encoded = json.dumps(view, sort_keys=True, separators=(",", ":"), default=_json_fallback)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _json_fallback(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return dict(obj)
    return repr(obj)
