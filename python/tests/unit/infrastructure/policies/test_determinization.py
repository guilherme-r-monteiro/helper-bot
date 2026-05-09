from __future__ import annotations

import importlib
import sys
from collections import Counter

import pytest

from helperbot.infrastructure.policies._determinization import (
    DeterminizationConsistencyError,
    DeterminizedState,
    DeterminizedZones,
    PlayerConstraints,
    ZoneConstraint,
    constraints_from_zone_sizes,
    make_seeded_rng,
    sample_determinization,
)


def _make_deck(prefix: str, count: int = 36) -> tuple[str, ...]:
    return tuple(f"{prefix}-{i:02d}" for i in range(count))


def _zone(size: int, known: tuple[str, ...] = ()) -> ZoneConstraint:
    return ZoneConstraint(size=size, known_cards=known)


def test_sample_with_no_constraints_returns_empty_zones() -> None:
    deck = _make_deck("a", count=12)
    constraint = PlayerConstraints(deck_card_ids=deck, deck=ZoneConstraint(size=12))
    rng = make_seeded_rng(42)
    state = sample_determinization([constraint], rng)
    assert isinstance(state, DeterminizedState)
    assert len(state.players) == 1
    assert sorted(state.players[0].deck) == sorted(deck)
    assert state.players[0].hand == ()
    assert state.players[0].discard == ()


def test_sample_distributes_cards_over_zones_consistently() -> None:
    deck = _make_deck("a", count=36)
    constraint = constraints_from_zone_sizes(
        deck,
        hand_size=6,
        discard_size=4,
        archives_size=2,
        in_play_card_ids=(deck[0], deck[1], deck[2]),
    )
    rng = make_seeded_rng(7)
    state = sample_determinization([constraint], rng)
    p = state.players[0]

    assert len(p.hand) == 6
    assert len(p.discard) == 4
    assert len(p.archives) == 2
    assert p.in_play == (deck[0], deck[1], deck[2])
    assert len(p.deck) == 36 - 6 - 4 - 2 - 3
    combined = Counter(p.hand + p.deck + p.discard + p.archives + p.in_play + p.purged)
    assert combined == Counter(deck)


def test_sample_does_not_assign_known_in_play_cards_elsewhere() -> None:
    deck = _make_deck("b", count=36)
    in_play = (deck[5], deck[6])
    constraint = constraints_from_zone_sizes(
        deck,
        hand_size=6,
        in_play_card_ids=in_play,
    )
    rng = make_seeded_rng(101)
    state = sample_determinization([constraint], rng)
    p = state.players[0]

    for card in in_play:
        assert card not in p.hand
        assert card not in p.deck
        assert card not in p.discard
        assert card not in p.archives
        assert card not in p.purged
        assert p.in_play.count(card) == 1


def test_sample_respects_known_cards_in_hidden_zones() -> None:
    deck = _make_deck("c", count=36)
    known_hand = (deck[10], deck[11])
    constraint = PlayerConstraints(
        deck_card_ids=deck,
        hand=_zone(size=6, known=known_hand),
        deck=_zone(size=30),
    )
    rng = make_seeded_rng(202)
    state = sample_determinization([constraint], rng)
    p = state.players[0]

    for card in known_hand:
        assert card in p.hand
    for card in known_hand:
        assert card not in p.deck


def test_sample_is_deterministic_for_same_seed() -> None:
    deck = _make_deck("d", count=36)
    constraint = constraints_from_zone_sizes(
        deck,
        hand_size=6,
        discard_size=4,
    )
    rng_a = make_seeded_rng(1234)
    rng_b = make_seeded_rng(1234)
    state_a = sample_determinization([constraint], rng_a)
    state_b = sample_determinization([constraint], rng_b)
    assert state_a == state_b


def test_sample_diverges_for_different_seeds() -> None:
    deck = _make_deck("e", count=36)
    constraint = constraints_from_zone_sizes(deck, hand_size=6, deck_size=30)
    rng_a = make_seeded_rng(1)
    rng_b = make_seeded_rng(2)
    state_a = sample_determinization([constraint], rng_a)
    state_b = sample_determinization([constraint], rng_b)
    assert state_a != state_b


def test_sample_handles_duplicates_in_deck() -> None:
    deck = ("anger",) * 4 + ("witch-of-the-eye",) * 3 + ("brammo",) * 3
    constraint = constraints_from_zone_sizes(
        deck,
        hand_size=3,
        discard_size=2,
        in_play_card_ids=("brammo",),
    )
    rng = make_seeded_rng(99)
    state = sample_determinization([constraint], rng)
    p = state.players[0]

    combined = Counter(p.hand + p.deck + p.discard + p.archives + p.in_play + p.purged)
    assert combined == Counter(deck)
    assert p.in_play.count("brammo") == 1


def test_sample_supports_two_players_with_independent_pools() -> None:
    deck_a = _make_deck("a", count=36)
    deck_b = _make_deck("b", count=36)
    constraint_a = constraints_from_zone_sizes(deck_a, hand_size=5, discard_size=1)
    constraint_b = constraints_from_zone_sizes(deck_b, hand_size=4, discard_size=2)

    rng = make_seeded_rng(7777)
    state = sample_determinization([constraint_a, constraint_b], rng)
    assert len(state.players) == 2

    pool_a = Counter(
        state.players[0].hand
        + state.players[0].deck
        + state.players[0].discard
        + state.players[0].archives
        + state.players[0].in_play
        + state.players[0].purged,
    )
    assert pool_a == Counter(deck_a)
    pool_b = Counter(
        state.players[1].hand
        + state.players[1].deck
        + state.players[1].discard
        + state.players[1].archives
        + state.players[1].in_play
        + state.players[1].purged,
    )
    assert pool_b == Counter(deck_b)


def test_known_cards_must_be_in_deck() -> None:
    deck = _make_deck("a", count=36)
    constraint = PlayerConstraints(
        deck_card_ids=deck,
        hand=_zone(size=2, known=("not-in-deck",)),
        deck=_zone(size=34),
    )
    with pytest.raises(DeterminizationConsistencyError):
        sample_determinization([constraint], make_seeded_rng(0))


def test_known_cards_cannot_exceed_deck_multiplicity() -> None:
    deck = ("anger",) * 3 + tuple(f"x-{i}" for i in range(33))
    constraint = PlayerConstraints(
        deck_card_ids=deck,
        hand=_zone(size=4, known=("anger", "anger", "anger", "anger")),
        deck=_zone(size=32),
    )
    with pytest.raises(DeterminizationConsistencyError):
        sample_determinization([constraint], make_seeded_rng(0))


def test_zone_constraint_rejects_too_many_known_cards() -> None:
    with pytest.raises(ValueError, match="more known_cards"):
        ZoneConstraint(size=2, known_cards=("a", "b", "c"))


def test_constraints_from_zone_sizes_infers_deck_size() -> None:
    deck = _make_deck("z", count=36)
    constraint = constraints_from_zone_sizes(
        deck,
        hand_size=6,
        discard_size=2,
        archives_size=1,
        in_play_card_ids=(deck[0],),
    )
    assert constraint.deck.size == 36 - 6 - 2 - 1 - 1


def test_constraints_from_zone_sizes_rejects_inconsistent_deck_size() -> None:
    deck = _make_deck("z", count=36)
    with pytest.raises(DeterminizationConsistencyError):
        constraints_from_zone_sizes(deck, hand_size=6, deck_size=20)


def test_constraints_from_zone_sizes_rejects_oversized_zones() -> None:
    deck = _make_deck("z", count=36)
    with pytest.raises(DeterminizationConsistencyError):
        constraints_from_zone_sizes(
            deck,
            hand_size=20,
            discard_size=20,
        )


def test_sampler_does_not_import_torch() -> None:
    if "helperbot.infrastructure.policies._determinization" in sys.modules:
        sys.modules.pop("helperbot.infrastructure.policies._determinization")
    torch_was_loaded = "torch" in sys.modules

    importlib.import_module("helperbot.infrastructure.policies._determinization")
    if not torch_was_loaded:
        assert "torch" not in sys.modules


def test_sampler_distribution_covers_unseen_pool_after_many_samples() -> None:
    deck = _make_deck("dist", count=20)
    constraint = constraints_from_zone_sizes(deck, hand_size=4, deck_size=16)

    seen_in_hand: set[str] = set()
    for seed in range(50):
        rng = make_seeded_rng(seed)
        state = sample_determinization([constraint], rng)
        seen_in_hand.update(state.players[0].hand)
    assert seen_in_hand == set(deck)


def test_determinized_zones_default_factories_are_empty() -> None:
    zones = DeterminizedZones()
    assert zones.hand == ()
    assert zones.deck == ()
    assert zones.discard == ()
    assert zones.archives == ()
    assert zones.in_play == ()
    assert zones.purged == ()
