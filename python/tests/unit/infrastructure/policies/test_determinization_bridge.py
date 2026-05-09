from __future__ import annotations

from typing import Any

import pytest

from helperbot.infrastructure.policies._determinization import (
    DeterminizationConsistencyError,
    DeterminizedState,
    DeterminizedZones,
    make_seeded_rng,
    sample_determinization,
)
from helperbot.infrastructure.policies._determinization_bridge import (
    constraints_from_observed_facts,
    determinization_to_wire,
)


def _facts_two_players() -> dict[str, Any]:
    return {
        "players": [
            {
                "deckCardIds": ["a", "a", "b", "c", "d", "e", "f", "g", "h", "i"],
                "hand": {"size": 3, "cardIds": ["a", "b", "c"]},
                "deck": {"size": 4, "cardIds": ["d", "e", "f", "g"]},
                "discard": {"size": 1, "cardIds": ["h"]},
                "archives": {"size": 0, "cardIds": []},
                "purged": {"size": 0, "cardIds": []},
                "inPlay": {"size": 2, "cardIds": ["i", "a"]},
                "playerName": "alpha",
            },
            {
                "deckCardIds": ["x", "x", "y", "z", "w", "q"],
                "hand": {"size": 2, "cardIds": ["x", "y"]},
                "deck": {"size": 3, "cardIds": ["z", "w", "q"]},
                "discard": {"size": 0, "cardIds": []},
                "archives": {"size": 0, "cardIds": []},
                "purged": {"size": 0, "cardIds": []},
                "inPlay": {"size": 1, "cardIds": ["x"]},
                "playerName": "beta",
            },
        ],
    }


class TestConstraintsFromObservedFacts:
    def test_self_perspective_marks_own_hand_as_known(self) -> None:
        facts = _facts_two_players()
        cs = constraints_from_observed_facts(facts, perspective_player_index=0)
        assert cs[0].hand.known_cards == ("a", "b", "c")
        assert cs[0].hand.unknown_count == 0

    def test_opponent_hand_is_unknown(self) -> None:
        facts = _facts_two_players()
        cs = constraints_from_observed_facts(facts, perspective_player_index=0)
        assert cs[1].hand.known_cards == ()
        assert cs[1].hand.unknown_count == 2

    def test_visible_zones_are_always_known(self) -> None:
        facts = _facts_two_players()
        cs = constraints_from_observed_facts(facts, perspective_player_index=0)
        assert cs[0].in_play.known_cards == ("i", "a")
        assert cs[1].in_play.known_cards == ("x",)
        assert cs[0].discard.known_cards == ("h",)

    def test_perspective_index_must_be_in_range(self) -> None:
        facts = _facts_two_players()
        with pytest.raises(ValueError, match="out of range"):
            constraints_from_observed_facts(facts, perspective_player_index=5)

    def test_inconsistent_facts_surface_at_sample_time(self) -> None:
        facts = _facts_two_players()
        facts["players"][0]["hand"]["cardIds"].append("not-in-deck")
        facts["players"][0]["hand"]["size"] = 4
        cs = constraints_from_observed_facts(facts, perspective_player_index=0)
        with pytest.raises(DeterminizationConsistencyError):
            sample_determinization(cs, make_seeded_rng(0))


class TestDeterminizationToWire:
    def test_wire_shape_matches_node_contract(self) -> None:
        det = DeterminizedState(
            players=(
                DeterminizedZones(
                    hand=("a", "b"),
                    deck=("c", "d", "e"),
                    discard=("f",),
                    archives=(),
                    in_play=("g",),
                    purged=(),
                ),
                DeterminizedZones(
                    hand=("x",),
                    deck=("y", "z"),
                    discard=(),
                    archives=(),
                    in_play=(),
                    purged=(),
                ),
            ),
        )
        wire = determinization_to_wire(det)
        assert isinstance(wire, dict)
        assert list(wire) == ["players"]
        assert len(wire["players"]) == 2
        assert wire["players"][0] == {
            "hand": ["a", "b"],
            "deck": ["c", "d", "e"],
            "discard": ["f"],
            "archives": [],
            "in_play": ["g"],
            "purged": [],
        }

    def test_round_trip_with_sampler(self) -> None:
        facts = _facts_two_players()
        cs = constraints_from_observed_facts(facts, perspective_player_index=0)
        det = sample_determinization(cs, make_seeded_rng(2024))
        wire = determinization_to_wire(det)

        assert sorted(wire["players"][0]["hand"]) == sorted(facts["players"][0]["hand"]["cardIds"])
        assert len(wire["players"][1]["hand"]) == facts["players"][1]["hand"]["size"]
        assert len(wire["players"][1]["deck"]) == facts["players"][1]["deck"]["size"]
