from __future__ import annotations

from typing import Any

from ._determinization import (
    DeterminizationConsistencyError,
    DeterminizedState,
    PlayerConstraints,
    constraints_from_zone_sizes,
)

_PLAYER_ZONES_TO_FIELD: tuple[tuple[str, str], ...] = (
    ("hand", "hand"),
    ("deck", "deck"),
    ("discard", "discard"),
    ("archives", "archives"),
    ("purged", "purged"),
    ("inPlay", "cardsInPlay"),
)


class BlobShapeError(ValueError):
    pass


def extract_observed_facts(blob: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(blob, dict) or blob.get("mode") != "blob":
        raise BlobShapeError(f"blob mode must be 'blob', got {blob.get('mode')!r}")
    nodes = blob.get("nodes")
    if not isinstance(nodes, dict):
        raise BlobShapeError("blob.nodes must be a dict")

    deck_pair = (blob.get("deckA") or [], blob.get("deckB") or [])
    players = _ordered_players(nodes, blob.get("root"))

    out_players: list[dict[str, Any]] = []
    for index, player_node in enumerate(players):
        zones: dict[str, Any] = {}
        for label, field_name in _PLAYER_ZONES_TO_FIELD:
            arr_items = _array_items_for_field(nodes, player_node, field_name)
            card_ids = [_card_id_of(nodes, item) for item in arr_items]
            card_ids = [cid for cid in card_ids if isinstance(cid, str)]
            zones[label] = {"size": len(arr_items), "cardIds": card_ids}
        deck_card_ids = list(deck_pair[index]) if index < len(deck_pair) else []
        out_players.append(
            {
                "playerName": _string_field(player_node, "name") or f"player{index + 1}",
                "deckCardIds": deck_card_ids,
                **zones,
            }
        )
    return {"players": out_players}


def _ordered_players(nodes: dict[str, Any], root_ref: Any) -> list[dict[str, Any]]:
    players = _find_player_nodes(nodes, root_ref)
    return sorted(players, key=lambda n: _string_field(n, "name") or "")


def _find_player_nodes(nodes: dict[str, Any], root_ref: Any) -> list[dict[str, Any]]:
    game_node = _find_game_node(nodes, root_ref)
    via_field = _array_items_for_field(nodes, game_node, "playersAndSpectators")
    result: list[dict[str, Any]] = []
    for ref in via_field:
        node = _resolve_ref(nodes, ref)
        if node and node.get("__t__") == "Instance" and node.get("className") == "Player":
            result.append(node)
    if result:
        return result
    fallback: list[dict[str, Any]] = []
    for node in nodes.values():
        if (
            isinstance(node, dict)
            and node.get("__t__") == "Instance"
            and node.get("className") == "Player"
        ):
            fallback.append(node)
    if not fallback:
        raise BlobShapeError("no Player Instance nodes found in blob")
    return fallback


def _find_game_node(nodes: dict[str, Any], root_ref: Any) -> dict[str, Any]:
    if isinstance(root_ref, dict) and isinstance(root_ref.get("__r__"), str):
        node = nodes.get(root_ref["__r__"])
        if isinstance(node, dict) and node.get("className") == "Game":
            return node
    for node in nodes.values():
        if (
            isinstance(node, dict)
            and node.get("__t__") == "Instance"
            and node.get("className") == "Game"
        ):
            return node
    raise BlobShapeError("no Game Instance node found in blob")


def _array_items_for_field(
    nodes: dict[str, Any], instance_node: dict[str, Any], field_name: str
) -> list[Any]:
    fields = instance_node.get("fields") if isinstance(instance_node, dict) else None
    if not isinstance(fields, dict):
        return []
    ref = fields.get(field_name)
    if not isinstance(ref, dict) or not isinstance(ref.get("__r__"), str):
        return []
    target = nodes.get(ref["__r__"])
    if not isinstance(target, dict) or target.get("__t__") != "Array":
        return []
    items = target.get("items")
    return list(items) if isinstance(items, list) else []


def _resolve_ref(nodes: dict[str, Any], value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict) or not isinstance(value.get("__r__"), str):
        return None
    return nodes.get(value["__r__"])


def _card_id_of(nodes: dict[str, Any], ref: Any) -> str | None:
    node = _resolve_ref(nodes, ref)
    if not isinstance(node, dict) or node.get("__t__") != "Instance":
        return None
    card_id = node.get("cardId")
    if isinstance(card_id, str):
        return card_id
    fields = node.get("fields") if isinstance(node, dict) else None
    if isinstance(fields, dict):
        field_id = fields.get("id")
        if isinstance(field_id, str):
            return field_id
    return None


def _string_field(instance_node: dict[str, Any], field_name: str) -> str | None:
    fields = instance_node.get("fields") if isinstance(instance_node, dict) else None
    if isinstance(fields, dict):
        value = fields.get(field_name)
        if isinstance(value, str):
            return value
    return None


def determinization_to_wire(determinization: DeterminizedState) -> dict[str, Any]:
    return {
        "players": [
            {
                "hand": list(zone.hand),
                "deck": list(zone.deck),
                "discard": list(zone.discard),
                "archives": list(zone.archives),
                "in_play": list(zone.in_play),
                "purged": list(zone.purged),
            }
            for zone in determinization.players
        ],
    }


def constraints_from_observed_facts(
    facts: dict[str, Any],
    *,
    perspective_player_index: int,
) -> tuple[PlayerConstraints, ...]:
    if not isinstance(facts, dict):
        raise TypeError("facts must be a dict produced by extractObservedFacts")
    players = facts.get("players")
    if not isinstance(players, list):
        raise TypeError("facts['players'] must be a list")
    if not 0 <= perspective_player_index < len(players):
        raise ValueError(
            f"perspective_player_index {perspective_player_index} out of range for "
            f"{len(players)} players",
        )

    out: list[PlayerConstraints] = []
    for index, raw_player in enumerate(players):
        if not isinstance(raw_player, dict):
            raise TypeError(f"facts['players'][{index}] must be a dict")
        is_self = index == perspective_player_index
        out.append(_constraints_for_player(raw_player, is_self=is_self, player_index=index))
    return tuple(out)


def _constraints_for_player(
    player: dict[str, Any],
    *,
    is_self: bool,
    player_index: int,
) -> PlayerConstraints:
    deck_card_ids = player.get("deckCardIds")
    if not isinstance(deck_card_ids, list):
        type_name = type(deck_card_ids).__name__
        raise TypeError(
            f"player[{player_index}] missing 'deckCardIds' list (got {type_name})",
        )

    hand_zone = _zone_dict(player, "hand", player_index)
    discard_zone = _zone_dict(player, "discard", player_index)
    archives_zone = _zone_dict(player, "archives", player_index)
    in_play_zone = _zone_dict(player, "inPlay", player_index)
    purged_zone = _zone_dict(player, "purged", player_index)

    in_play_card_ids = tuple(in_play_zone["cardIds"])
    known_hand = tuple(hand_zone["cardIds"]) if is_self else ()
    known_archives = tuple(archives_zone["cardIds"]) if is_self else ()
    known_discard = tuple(discard_zone["cardIds"])
    known_purged = tuple(purged_zone["cardIds"])

    try:
        return constraints_from_zone_sizes(
            deck_card_ids=tuple(deck_card_ids),
            hand_size=int(hand_zone["size"]),
            discard_size=int(discard_zone["size"]),
            archives_size=int(archives_zone["size"]),
            in_play_card_ids=in_play_card_ids,
            purged_size=int(purged_zone["size"]),
            known_hand_cards=known_hand,
            known_discard_cards=known_discard,
            known_archives_cards=known_archives,
            known_purged_cards=known_purged,
        )
    except DeterminizationConsistencyError as exc:
        raise DeterminizationConsistencyError(
            f"player[{player_index}]: {exc}",
        ) from exc


def _zone_dict(player: dict[str, Any], key: str, player_index: int) -> dict[str, Any]:
    raw = player.get(key)
    if not isinstance(raw, dict):
        raise TypeError(f"player[{player_index}].{key} must be a dict")
    if "size" not in raw or "cardIds" not in raw:
        raise KeyError(f"player[{player_index}].{key} missing 'size' or 'cardIds'")
    if not isinstance(raw["cardIds"], list):
        raise TypeError(f"player[{player_index}].{key}.cardIds must be a list")
    return raw


__all__ = [
    "BlobShapeError",
    "constraints_from_observed_facts",
    "determinization_to_wire",
    "extract_observed_facts",
]
