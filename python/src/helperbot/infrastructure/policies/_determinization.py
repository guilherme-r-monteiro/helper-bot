from __future__ import annotations

import random
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence


@dataclass(frozen=True)
class ZoneConstraint:
    size: int
    known_cards: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.size < 0:
            raise ValueError("ZoneConstraint.size must be non-negative")
        if not isinstance(self.known_cards, tuple):
            object.__setattr__(self, "known_cards", tuple(self.known_cards))
        if len(self.known_cards) > self.size:
            raise ValueError(
                f"ZoneConstraint has more known_cards ({len(self.known_cards)}) "
                f"than size ({self.size})",
            )

    @property
    def unknown_count(self) -> int:
        return self.size - len(self.known_cards)


@dataclass(frozen=True)
class PlayerConstraints:
    deck_card_ids: tuple[str, ...]
    hand: ZoneConstraint = ZoneConstraint(0)
    deck: ZoneConstraint = ZoneConstraint(0)
    discard: ZoneConstraint = ZoneConstraint(0)
    archives: ZoneConstraint = ZoneConstraint(0)
    in_play: ZoneConstraint = ZoneConstraint(0)
    purged: ZoneConstraint = ZoneConstraint(0)

    def __post_init__(self) -> None:
        if not isinstance(self.deck_card_ids, tuple):
            object.__setattr__(self, "deck_card_ids", tuple(self.deck_card_ids))
        for zone in (self.hand, self.deck, self.discard, self.archives, self.in_play, self.purged):
            if not isinstance(zone, ZoneConstraint):
                raise TypeError("zone must be a ZoneConstraint")

    def all_zones(self) -> tuple[ZoneConstraint, ...]:
        return (self.hand, self.deck, self.discard, self.archives, self.in_play, self.purged)


@dataclass(frozen=True)
class DeterminizedZones:
    hand: tuple[str, ...] = ()
    deck: tuple[str, ...] = ()
    discard: tuple[str, ...] = ()
    archives: tuple[str, ...] = ()
    in_play: tuple[str, ...] = ()
    purged: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for attr in ("hand", "deck", "discard", "archives", "in_play", "purged"):
            value = getattr(self, attr)
            if not isinstance(value, tuple):
                object.__setattr__(self, attr, tuple(value))


@dataclass(frozen=True)
class DeterminizedState:
    players: tuple[DeterminizedZones, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if not isinstance(self.players, tuple):
            object.__setattr__(self, "players", tuple(self.players))
        for entry in self.players:
            if not isinstance(entry, DeterminizedZones):
                raise TypeError("DeterminizedState.players must contain DeterminizedZones entries")


class DeterminizationConsistencyError(ValueError):
    pass


def sample_determinization(
    constraints: Sequence[PlayerConstraints],
    rng: random.Random,
) -> DeterminizedState:
    if not isinstance(rng, random.Random):
        raise TypeError("rng must be a random.Random instance")

    players: list[DeterminizedZones] = []
    for player_index, player in enumerate(constraints):
        players.append(_sample_for_player(player_index, player, rng))
    return DeterminizedState(players=tuple(players))


def _sample_for_player(
    player_index: int,
    player: PlayerConstraints,
    rng: random.Random,
) -> DeterminizedZones:
    deck_pool = Counter(player.deck_card_ids)
    known_pool: Counter[str] = Counter()
    for zone in player.all_zones():
        known_pool.update(zone.known_cards)

    if not _counter_is_subset(known_pool, deck_pool):
        extras = known_pool - deck_pool
        raise DeterminizationConsistencyError(
            f"player {player_index}: known cards exceed deck pool: {dict(extras)}",
        )

    unseen_pool = deck_pool - known_pool
    unseen_cards: list[str] = []
    for card_id, count in sorted(unseen_pool.items()):
        unseen_cards.extend([card_id] * count)

    rng.shuffle(unseen_cards)

    total_unknown = sum(zone.unknown_count for zone in player.all_zones())
    if total_unknown != len(unseen_cards):
        raise DeterminizationConsistencyError(
            f"player {player_index}: unknown slots ({total_unknown}) "
            f"do not match unseen pool size ({len(unseen_cards)})",
        )

    cursor = 0
    filled: dict[str, tuple[str, ...]] = {}
    fill_order = ("hand", "archives", "discard", "purged", "in_play", "deck")
    for zone_name in fill_order:
        target_zone: ZoneConstraint = getattr(player, zone_name)
        unknown = target_zone.unknown_count
        slice_ = unseen_cards[cursor : cursor + unknown]
        cursor += unknown
        filled[zone_name] = tuple(target_zone.known_cards) + tuple(slice_)

    return DeterminizedZones(
        hand=filled["hand"],
        deck=filled["deck"],
        discard=filled["discard"],
        archives=filled["archives"],
        in_play=filled["in_play"],
        purged=filled["purged"],
    )


def _counter_is_subset(subset: Counter[str], superset: Counter[str]) -> bool:
    return all(superset[key] >= count for key, count in subset.items())


def make_seeded_rng(seed: int) -> random.Random:
    if not isinstance(seed, int):
        raise TypeError("seed must be an int")
    return random.Random(seed)


def constraints_from_zone_sizes(
    deck_card_ids: Iterable[str],
    *,
    hand_size: int = 0,
    deck_size: int | None = None,
    discard_size: int = 0,
    archives_size: int = 0,
    in_play_card_ids: Iterable[str] = (),
    purged_size: int = 0,
    known_hand_cards: Iterable[str] = (),
    known_discard_cards: Iterable[str] = (),
    known_archives_cards: Iterable[str] = (),
    known_purged_cards: Iterable[str] = (),
) -> PlayerConstraints:
    deck_tuple = tuple(deck_card_ids)
    in_play_tuple = tuple(in_play_card_ids)
    known_hand_tuple = tuple(known_hand_cards)
    known_discard_tuple = tuple(known_discard_cards)
    known_archives_tuple = tuple(known_archives_cards)
    known_purged_tuple = tuple(known_purged_cards)

    deck_total = len(deck_tuple)
    accounted = hand_size + discard_size + archives_size + len(in_play_tuple) + purged_size
    inferred_deck_size = deck_total - accounted
    if deck_size is None:
        if inferred_deck_size < 0:
            raise DeterminizationConsistencyError(
                "implied deck size is negative; zone sizes exceed deck total",
            )
        deck_size = inferred_deck_size
    elif deck_size != inferred_deck_size:
        raise DeterminizationConsistencyError(
            f"deck_size {deck_size} does not match inferred deck size {inferred_deck_size}",
        )

    return PlayerConstraints(
        deck_card_ids=deck_tuple,
        hand=ZoneConstraint(size=hand_size, known_cards=known_hand_tuple),
        deck=ZoneConstraint(size=deck_size),
        discard=ZoneConstraint(size=discard_size, known_cards=known_discard_tuple),
        archives=ZoneConstraint(size=archives_size, known_cards=known_archives_tuple),
        in_play=ZoneConstraint(size=len(in_play_tuple), known_cards=in_play_tuple),
        purged=ZoneConstraint(size=purged_size, known_cards=known_purged_tuple),
    )
