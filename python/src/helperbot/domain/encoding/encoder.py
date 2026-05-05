from __future__ import annotations

from typing import TYPE_CHECKING, Any

from helperbot.domain.errors import EncoderUnknownCardError

from .observation import Observation, PerPlayerObservation

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from helperbot.domain.state import GameState

    from .schema import EncodingSchema

_ZONE_FIELDS: tuple[tuple[str, str], ...] = (
    ("hand", "hand_card_indices"),
    ("deck", "deck_card_indices"),
    ("discard", "discard_card_indices"),
    ("archives", "archives_card_indices"),
    ("in_play", "in_play_card_indices"),
)

_PER_PLAYER_SCALAR_FIELDS: tuple[str, ...] = (
    "amber",
    "chains",
    "keys",
    "handSize",
    "deckSize",
    "discardSize",
    "archivesSize",
    "inPlayCount",
)


def encode(state: GameState, schema: EncodingSchema) -> Observation:
    view: Mapping[str, Any] = state.engine_view
    raw_players = view.get("players", ()) or ()
    if not isinstance(raw_players, list | tuple):
        raise TypeError("engine_view.players must be a sequence")

    encoded_players: list[PerPlayerObservation] = []
    for raw_player in raw_players:
        if not isinstance(raw_player, dict):
            raise TypeError("each player entry must be a mapping")
        zone_indices: dict[str, tuple[int, ...]] = {}
        for source_field, target_field in _ZONE_FIELDS:
            zone = raw_player.get(source_field, ())
            zone_indices[target_field] = _resolve_zone(zone, schema)
        scalar = {
            field_name: float(raw_player.get(field_name, 0) or 0)
            for field_name in _PER_PLAYER_SCALAR_FIELDS
        }
        encoded_players.append(
            PerPlayerObservation(
                name=str(raw_player.get("name", "")),
                scalar_features=scalar,
                **zone_indices,
            )
        )

    global_features = {
        "round": float(view.get("round", 0) or 0),
        "finished": 1.0 if view.get("finished") else 0.0,
    }

    return Observation(
        active_player=view.get("activePlayer"),
        current_phase=str(view.get("currentPhase", "")),
        round=int(view.get("round", 0) or 0),
        players=tuple(encoded_players),
        global_features=global_features,
    )


def _resolve_zone(zone: Iterable[Any] | None, schema: EncodingSchema) -> tuple[int, ...]:
    if zone is None:
        return ()
    indices: list[int] = []
    for entry in zone:
        card_id = _extract_card_id(entry)
        if card_id is None:
            continue
        try:
            indices.append(schema.index_of(card_id))
        except KeyError as exc:
            raise EncoderUnknownCardError(f"unknown card id in state: {card_id!r}") from exc
    return tuple(indices)


def _extract_card_id(entry: Any) -> str | None:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        for key in ("id", "cardId", "card_id"):
            value = entry.get(key)
            if isinstance(value, str):
                return value
    return None
