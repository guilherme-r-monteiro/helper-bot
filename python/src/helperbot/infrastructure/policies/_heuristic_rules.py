from __future__ import annotations

from typing import TYPE_CHECKING

from helperbot.domain.action import ActionKind

if TYPE_CHECKING:
    from helperbot.domain.action import Action

SCORE_DEFAULT = 1
SCORE_END_TURN_NO = 2
SCORE_END_TURN = 10
SCORE_CONFIRM_YES = 20
SCORE_OFF_HOUSE_HAND_CLICK = 35
SCORE_KEEP_HAND = 50
SCORE_START_GAME = 50
SCORE_HOUSE_PICK = 80
SCORE_PLAY_AREA_CLICK = 90
SCORE_PLAY_THIS = 95
SCORE_HAND_CARD_CLICK = 100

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


def score_house_pick(action: Action) -> int | None:
    if action.kind is not ActionKind.MENU_BUTTON:
        return None
    if _text_lower(action) in HOUSE_NAMES:
        return SCORE_HOUSE_PICK
    return None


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
    location = str(action.payload.get("location", "")).lower()
    card_house = action.payload.get("house")
    house_matches = (
        active_house is not None
        and isinstance(card_house, str)
        and card_house.lower() == active_house.lower()
    )
    if location == "hand":
        if active_house is None:
            return SCORE_HAND_CARD_CLICK
        return SCORE_HAND_CARD_CLICK if house_matches else SCORE_OFF_HOUSE_HAND_CLICK
    if location == "play area":
        if active_house is None or house_matches:
            return SCORE_PLAY_AREA_CLICK
        return SCORE_OFF_HOUSE_HAND_CLICK
    return SCORE_DEFAULT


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


def score_action(action: Action, *, active_house: str | None = None) -> int:
    score = score_card_click(action, active_house=active_house)
    if score is not None:
        return score
    for rule in (
        score_play_prompt,
        score_house_pick,
        score_keep_hand,
        score_start_game,
        score_end_turn,
    ):
        score = rule(action)
        if score is not None:
            return score
    return SCORE_DEFAULT


def _text_lower(action: Action) -> str:
    text = action.payload.get("text", "")
    if not isinstance(text, str):
        text = str(text)
    return text.lower()
