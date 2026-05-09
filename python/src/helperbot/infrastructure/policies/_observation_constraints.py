from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from ._determinization_bridge import (
    constraints_from_observed_facts,
    extract_observed_facts,
)

if TYPE_CHECKING:
    from ._determinization import PlayerConstraints


def constraints_from_blob_dict(
    blob: dict[str, Any],
    *,
    perspective_player_index: int,
) -> tuple[PlayerConstraints, ...]:
    facts = extract_observed_facts(blob)
    return constraints_from_observed_facts(
        facts,
        perspective_player_index=perspective_player_index,
    )


def constraints_from_blob_bytes(
    blob: bytes,
    *,
    perspective_player_index: int,
) -> tuple[PlayerConstraints, ...]:
    decoded = json.loads(blob.decode("utf-8"))
    if not isinstance(decoded, dict):
        raise TypeError("snapshot blob must decode to a JSON object")
    return constraints_from_blob_dict(
        decoded,
        perspective_player_index=perspective_player_index,
    )


__all__ = [
    "constraints_from_blob_bytes",
    "constraints_from_blob_dict",
]
