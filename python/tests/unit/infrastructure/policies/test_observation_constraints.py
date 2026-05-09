from __future__ import annotations

import json
from typing import Any

import pytest

from helperbot.infrastructure.policies._determinization import (
    DeterminizationConsistencyError,
    PlayerConstraints,
    make_seeded_rng,
    sample_determinization,
)
from helperbot.infrastructure.policies._observation_constraints import (
    constraints_from_blob_bytes,
    constraints_from_blob_dict,
)


def _make_blob(
    *,
    deck_a: list[str],
    deck_b: list[str],
    hand_a: list[str],
    hand_b: list[str],
    discard_a: list[str] | None = None,
    in_play_a: list[str] | None = None,
) -> dict[str, Any]:
    discard_a = discard_a or []
    in_play_a = in_play_a or []
    nodes: dict[str, Any] = {}
    next_id = [0]

    def add(node: dict[str, Any]) -> str:
        node_id = f"n{next_id[0]}"
        next_id[0] += 1
        nodes[node_id] = node
        return node_id

    def card(card_id: str) -> str:
        return add({"__t__": "Instance", "className": "Card", "cardId": card_id, "fields": {}})

    def array(items: list[str]) -> str:
        refs = [{"__r__": cid} for cid in items]
        return add({"__t__": "Array", "items": refs})

    def player(name: str, *, hand: list[str], discard: list[str], in_play: list[str]) -> str:
        hand_card_ids = [card(c) for c in hand]
        discard_card_ids = [card(c) for c in discard]
        in_play_card_ids = [card(c) for c in in_play]
        return add(
            {
                "__t__": "Instance",
                "className": "Player",
                "fields": {
                    "name": name,
                    "hand": {"__r__": array(hand_card_ids)},
                    "deck": {"__r__": array([])},
                    "discard": {"__r__": array(discard_card_ids)},
                    "archives": {"__r__": array([])},
                    "purged": {"__r__": array([])},
                    "cardsInPlay": {"__r__": array(in_play_card_ids)},
                },
            },
        )

    player_a_id = player("alpha", hand=hand_a, discard=discard_a, in_play=in_play_a)
    player_b_id = player("beta", hand=hand_b, discard=[], in_play=[])
    players_array = array([player_a_id, player_b_id])
    game_id = add(
        {
            "__t__": "Instance",
            "className": "Game",
            "fields": {"playersAndSpectators": {"__r__": players_array}},
        },
    )

    return {
        "mode": "blob",
        "root": {"__r__": game_id},
        "nodes": nodes,
        "deckA": deck_a,
        "deckB": deck_b,
    }


class TestConstraintsFromBlob:
    def test_counts_match_observed_zone_sizes(self) -> None:
        deck_a = ["a", "a", "b", "c", "d", "e", "f"]
        deck_b = ["x", "x", "y", "z"]
        blob = _make_blob(
            deck_a=deck_a,
            deck_b=deck_b,
            hand_a=["a", "b", "c"],
            hand_b=["x", "y"],
            discard_a=["d"],
            in_play_a=["e"],
        )

        constraints = constraints_from_blob_dict(blob, perspective_player_index=0)

        assert len(constraints) == 2
        assert constraints[0].hand.size == 3
        assert constraints[0].discard.size == 1
        assert constraints[0].in_play.size == 1
        assert constraints[1].hand.size == 2

    def test_self_perspective_marks_own_hand_known(self) -> None:
        blob = _make_blob(
            deck_a=["a", "b", "c", "d"],
            deck_b=["x", "y", "z"],
            hand_a=["a", "b"],
            hand_b=["x", "y"],
        )

        cs = constraints_from_blob_dict(blob, perspective_player_index=0)

        assert cs[0].hand.known_cards == ("a", "b")
        assert cs[0].hand.unknown_count == 0
        assert cs[1].hand.known_cards == ()
        assert cs[1].hand.unknown_count == 2

    def test_visible_zones_known_for_both_players(self) -> None:
        blob = _make_blob(
            deck_a=["a", "b", "c", "d"],
            deck_b=["x", "y", "z"],
            hand_a=["a"],
            hand_b=["x"],
            discard_a=["b"],
            in_play_a=["c"],
        )

        cs = constraints_from_blob_dict(blob, perspective_player_index=0)

        assert cs[0].discard.known_cards == ("b",)
        assert cs[0].in_play.known_cards == ("c",)

    def test_blob_bytes_round_trip(self) -> None:
        blob = _make_blob(
            deck_a=["a", "b", "c"],
            deck_b=["x", "y"],
            hand_a=["a"],
            hand_b=["x"],
        )
        as_bytes = json.dumps(blob).encode("utf-8")

        cs = constraints_from_blob_bytes(as_bytes, perspective_player_index=1)

        assert isinstance(cs[0], PlayerConstraints)
        assert cs[1].hand.known_cards == ("x",)
        assert cs[0].hand.known_cards == ()

    def test_perspective_index_must_be_in_range(self) -> None:
        blob = _make_blob(
            deck_a=["a", "b"],
            deck_b=["x", "y"],
            hand_a=["a"],
            hand_b=["x"],
        )
        with pytest.raises(ValueError, match="out of range"):
            constraints_from_blob_dict(blob, perspective_player_index=2)

    def test_inconsistent_facts_surface_at_sample_time(self) -> None:
        blob = _make_blob(
            deck_a=["a", "b"],
            deck_b=["x", "y"],
            hand_a=["a", "ghost"],
            hand_b=["x"],
        )

        cs = constraints_from_blob_dict(blob, perspective_player_index=0)
        with pytest.raises(DeterminizationConsistencyError):
            sample_determinization(cs, make_seeded_rng(0))
