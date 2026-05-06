from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

from helperbot.domain.action import ActionKind

if TYPE_CHECKING:
    from helperbot.domain.action import Action

SCORE_DEFAULT = 1
SCORE_UNPLAYABLE_CLICK = 0
SCORE_OFF_HOUSE_HAND_CLICK = 1
SCORE_END_TURN_NO = 2
SCORE_END_TURN = 10
SCORE_CONFIRM_YES = 20
SCORE_KEEP_HAND = 50
SCORE_START_GAME = 50
SCORE_HOUSE_PICK = 80
SCORE_PLAY_AREA_CLICK = 90
SCORE_PLAY_THIS = 95
SCORE_HAND_CARD_CLICK = 100
SCORE_PLAY_CREATURE_BONUS = 8
SCORE_REAP_BONUS_PER_AMBER = 6
SCORE_FIGHT_BONUS_PER_OPPONENT_AMBER = 7

HOUSE_NAMES = frozenset(
    {
        "brobnar",
        "dis",
        "ekwidon",
        "geistoid",
        "logos",
        "mars",
        "redemption",
        "sanctum",
        "saurian",
        "shadows",
        "skyborn",
        "staralliance",
        "unfathomable",
        "untamed",
    }
)


def score_keep_hand(action: Action) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    text = _text_lower(action)
    if text == "keep hand":
        return SCORE_KEEP_HAND
    if text == "mulligan":
        return SCORE_DEFAULT
    return None


def score_start_game(action: Action) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    if _text_lower(action) == "start the game":
        return SCORE_START_GAME
    return None


def score_house_pick(
    action: Action,
    *,
    observation: Mapping[str, object] | None = None,
) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    text = _text_lower(action)
    if text not in HOUSE_NAMES:
        return None
    hand_count = _hand_card_count_for_house(action, observation, text)
    ready_count = _ready_in_play_count_for_house(action, observation, text)
    return SCORE_HOUSE_PICK + (hand_count + 2 * ready_count) * 4


def score_end_turn(action: Action) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    text = _text_lower(action)
    if text == "end turn":
        return SCORE_END_TURN
    if text == "yes":
        return SCORE_CONFIRM_YES
    if text == "no":
        return SCORE_END_TURN_NO
    return None


def score_card_click(action: Action, *, active_house: str | None = None) -> int | None:
    if action.kind is not ActionKind.CARD_CLICKED:
        return None
    if _is_explicitly_unplayable(action):
        return SCORE_UNPLAYABLE_CLICK
    location = str(action.payload.get("location", "")).lower()
    card_house = action.payload.get("house")
    house_matches = (
        active_house is not None
        and isinstance(card_house, str)
        and card_house.lower() == active_house.lower()
    )
    base_score = _LOCATION_BASE_SCORE.get(location)
    if base_score is None:
        return SCORE_DEFAULT
    if active_house is None or house_matches:
        return base_score
    return SCORE_OFF_HOUSE_HAND_CLICK


_LOCATION_BASE_SCORE: dict[str, int] = {
    "hand": SCORE_HAND_CARD_CLICK,
    "play area": SCORE_PLAY_AREA_CLICK,
}


def score_play_prompt(action: Action) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    text = _text_lower(action)
    if text in {
        "play this creature",
        "play this action",
        "play this artifact",
        "play this upgrade",
        "use this card's action ability",
        "use this card's omni ability",
        "reap with this creature",
        "fight with this creature",
    }:
        return SCORE_PLAY_THIS
    return None


def score_play_creature_over_artifact(action: Action) -> int | None:
    if action.kind is not ActionKind.CARD_CLICKED:
        return None
    if not _is_playable_hand_click(action):
        return None
    if str(action.payload.get("cardType", "")).lower() == "creature":
        return SCORE_PLAY_CREATURE_BONUS
    return None


def score_reap(action: Action, *, observation: Mapping[str, object] | None = None) -> int | None:
    if action.kind is not ActionKind.CARD_CLICKED:
        return None
    if not _is_in_play_active_house_click(action):
        return None
    in_play_card = _find_in_play_card(action, observation)
    if in_play_card is None or not in_play_card.get("ready"):
        return None
    if str(in_play_card.get("type", "")).lower() != "creature":
        return None
    raw_amber = in_play_card.get("amber", 0) or 0
    own_amber = int(raw_amber) if isinstance(raw_amber, int | float) else 0
    return SCORE_REAP_BONUS_PER_AMBER * (own_amber + 1)


def score_fight_amber_target(
    action: Action,
    *,
    observation: Mapping[str, object] | None = None,
) -> int | None:
    if (
        action.kind is not ActionKind.CARD_CLICKED
        or not _is_in_play_active_house_click(action)
        or observation is None
    ):
        return None
    in_play_card = _find_in_play_card(action, observation)
    if (
        in_play_card is None
        or not in_play_card.get("ready")
        or str(in_play_card.get("type", "")).lower() != "creature"
    ):
        return None
    opponent_amber = _opponent_amber_on_creatures(action, observation)
    if opponent_amber <= 0:
        return None
    return SCORE_FIGHT_BONUS_PER_OPPONENT_AMBER * opponent_amber


def score_action(
    action: Action,
    *,
    active_house: str | None = None,
    observation: Mapping[str, object] | None = None,
) -> int:
    score = score_card_click(action, active_house=active_house)
    if score is None:
        score = score_house_pick(action, observation=observation)
    if score is None:
        for rule in (
            score_play_prompt,
            score_keep_hand,
            score_start_game,
            score_end_turn,
        ):
            score = rule(action)
            if score is not None:
                break
    if score is None:
        score = SCORE_DEFAULT
    if score == SCORE_UNPLAYABLE_CLICK:
        return score

    creature_bonus = score_play_creature_over_artifact(action) or 0
    reap_bonus = score_reap(action, observation=observation) or 0
    fight_bonus = score_fight_amber_target(action, observation=observation) or 0
    return score + creature_bonus + reap_bonus + fight_bonus


def _text_lower(action: Action) -> str:
    text = action.payload.get("text", "")
    if not isinstance(text, str):
        text = str(text)
    return text.lower()


def _is_explicitly_unplayable(action: Action) -> bool:
    playable = action.payload.get("playable")
    return playable is False


def _is_playable_hand_click(action: Action) -> bool:
    if str(action.payload.get("location", "")).lower() != "hand":
        return False
    return action.payload.get("playable") is not False


def _is_in_play_active_house_click(action: Action) -> bool:
    location = str(action.payload.get("location", "")).lower()
    if location not in {"play area", "spell"}:
        return False
    return action.payload.get("playable") is not False


def _find_in_play_card(
    action: Action,
    observation: Mapping[str, object] | None,
) -> Mapping[str, object] | None:
    if observation is None:
        return None
    card_id = action.payload.get("cardId")
    player_name = action.payload.get("player")
    if not isinstance(card_id, str) or not isinstance(player_name, str):
        return None
    players = observation.get("players")
    if not isinstance(players, list | tuple):
        return None
    for player in players:
        if not isinstance(player, Mapping) or player.get("name") != player_name:
            continue
        in_play = player.get("inPlay")
        if not isinstance(in_play, list | tuple):
            return None
        for card in in_play:
            if isinstance(card, Mapping) and card.get("uuid") == card_id:
                return card
    return None


def _hand_card_count_for_house(
    action: Action,
    observation: Mapping[str, object] | None,
    house_name: str,
) -> int:
    if observation is None:
        return 0
    player_name = action.payload.get("player")
    players = observation.get("players")
    if not isinstance(player_name, str) or not isinstance(players, list | tuple):
        return 0
    for player in players:
        if not isinstance(player, Mapping) or player.get("name") != player_name:
            continue
        counts = player.get("houseCardCounts")
        if not isinstance(counts, Mapping):
            return 0
        value = counts.get(house_name)
        if isinstance(value, int):
            return value
    return 0


def _ready_in_play_count_for_house(
    action: Action,
    observation: Mapping[str, object] | None,
    house_name: str,
) -> int:
    if observation is None:
        return 0
    player_name = action.payload.get("player")
    players = observation.get("players")
    if not isinstance(player_name, str) or not isinstance(players, list | tuple):
        return 0
    target_house = house_name.lower()
    for player in players:
        if not isinstance(player, Mapping) or player.get("name") != player_name:
            continue
        in_play = player.get("inPlay")
        if not isinstance(in_play, list | tuple):
            return 0
        count = 0
        for card in in_play:
            if not isinstance(card, Mapping):
                continue
            if not card.get("ready"):
                continue
            card_house = card.get("house")
            if isinstance(card_house, str) and card_house.lower() == target_house:
                count += 1
        return count
    return 0


def _opponent_amber_on_creatures(
    action: Action,
    observation: Mapping[str, object],
) -> int:
    player_name = action.payload.get("player")
    players_raw = observation.get("players")
    players: tuple[object, ...] = (
        tuple(players_raw) if isinstance(players_raw, list | tuple) else ()
    )
    for player in players:
        if isinstance(player, Mapping) and player.get("name") == player_name:
            opponent_amber = player.get("opponentAmber")
            if isinstance(opponent_amber, int):
                return opponent_amber
            if isinstance(opponent_amber, float):
                return int(opponent_amber)
    return 0
