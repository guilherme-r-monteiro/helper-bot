from __future__ import annotations

import pytest

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.errors import IllegalActionError
from helperbot.domain.policy import Policy
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._heuristic_rules import (
    SCORE_CONFIRM_YES,
    SCORE_DEFAULT,
    SCORE_END_TURN,
    SCORE_END_TURN_NO,
    SCORE_HAND_CARD_CLICK,
    SCORE_HOUSE_PICK,
    SCORE_KEEP_HAND,
    SCORE_OFF_HOUSE_HAND_CLICK,
    SCORE_PLAY_AREA_CLICK,
    SCORE_PLAY_THIS,
    SCORE_START_GAME,
    score_action,
    score_card_click,
    score_end_turn,
    score_house_pick,
    score_keep_hand,
    score_play_prompt,
    score_start_game,
)
from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy


def _menu(text: str) -> Action:
    return Action(kind=ActionKind.MENU_BUTTON, payload={"text": text})


def _click(location: str) -> Action:
    return Action(
        kind=ActionKind.CARD_CLICKED,
        payload={"location": location, "cardId": "uuid", "cardName": "Anger"},
    )


class TestRules:
    def test_keep_hand_scores_above_mulligan(self) -> None:
        assert score_keep_hand(_menu("Keep Hand")) == SCORE_KEEP_HAND
        assert score_keep_hand(_menu("Mulligan")) == SCORE_DEFAULT
        assert score_keep_hand(_menu("End Turn")) is None

    def test_start_game_recognized(self) -> None:
        assert score_start_game(_menu("Start the Game")) == SCORE_START_GAME
        assert score_start_game(_menu("Yes")) is None

    def test_house_picks_recognized(self) -> None:
        for house in ("brobnar", "logos", "untamed", "mars", "sanctum", "shadows"):
            assert score_house_pick(_menu(house)) == SCORE_HOUSE_PICK
        assert score_house_pick(_menu("Yes")) is None

    def test_end_turn_lower_than_yes(self) -> None:
        assert score_end_turn(_menu("End Turn")) == SCORE_END_TURN
        assert score_end_turn(_menu("Yes")) == SCORE_CONFIRM_YES
        assert score_end_turn(_menu("No")) is not None

    def test_hand_click_outranks_play_area(self) -> None:
        assert score_card_click(_click("hand")) == SCORE_HAND_CARD_CLICK
        assert score_card_click(_click("play area")) == SCORE_PLAY_AREA_CLICK
        assert score_card_click(_click("deck")) == SCORE_DEFAULT

    def test_card_click_kind_only(self) -> None:
        assert score_card_click(_menu("Yes")) is None

    def test_off_house_hand_click_demoted_when_active_house_known(self) -> None:
        on_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "cardId": "x"},
        )
        off_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "logos", "cardId": "y"},
        )
        assert score_card_click(on_house, active_house="brobnar") == SCORE_HAND_CARD_CLICK
        off = score_card_click(off_house, active_house="brobnar")
        assert off is not None
        assert off < SCORE_END_TURN_NO + 10

    def test_score_action_default_for_unknown_button(self) -> None:
        assert score_action(_menu("Snooze")) == SCORE_DEFAULT

    def test_score_action_dispatches(self) -> None:
        assert score_action(_click("hand")) == SCORE_HAND_CARD_CLICK
        assert score_action(_menu("brobnar")) == SCORE_HOUSE_PICK

    def test_menu_only_rules_skip_card_click_actions(self) -> None:
        click = _click("hand")
        assert score_keep_hand(click) is None
        assert score_start_game(click) is None
        assert score_house_pick(click) is None
        assert score_end_turn(click) is None
        assert score_play_prompt(click) is None

    def test_score_play_prompt_recognises_each_known_text(self) -> None:
        for text in (
            "Play this creature",
            "Play this action",
            "Play this artifact",
            "Play this upgrade",
            "Use this card's action ability",
            "Use this card's omni ability",
            "Reap with this creature",
            "Fight with this creature",
        ):
            assert score_play_prompt(_menu(text)) == SCORE_PLAY_THIS
        assert score_play_prompt(_menu("Snooze")) is None

    def test_off_house_play_area_click_demoted(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "play area", "house": "logos", "cardId": "x"},
        )
        assert score_card_click(action, active_house="brobnar") == SCORE_OFF_HOUSE_HAND_CLICK

    def test_text_lower_handles_non_string_payload_text(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": 123})
        assert score_keep_hand(action) is None
        assert score_action(action) == SCORE_DEFAULT


class TestHeuristicPolicy:
    def test_picks_highest_scoring_action(self) -> None:
        actions = [_menu("End Turn"), _menu("Keep Hand"), _click("hand"), _menu("Yes")]
        chosen, visits = HeuristicPolicy().select_action(GameState(), actions)
        assert chosen == actions[2]
        assert visits is None

    def test_deterministic_for_same_input(self) -> None:
        actions = [_menu("End Turn"), _menu("brobnar"), _click("hand")]
        policy = HeuristicPolicy()
        first, _ = policy.select_action(GameState(), actions)
        second, _ = policy.select_action(GameState(), actions)
        assert first == second

    def test_empty_actions_raises(self) -> None:
        with pytest.raises(IllegalActionError, match="empty legal_actions"):
            HeuristicPolicy().select_action(GameState(), ())

    def test_satisfies_policy_protocol(self) -> None:
        assert isinstance(HeuristicPolicy(), Policy)

    def test_falls_back_to_first_when_all_equal(self) -> None:
        actions = [_menu("Snooze"), _menu("Slumber"), _menu("Doze")]
        chosen, _ = HeuristicPolicy().select_action(GameState(), actions)
        assert chosen == actions[0]

    def test_infers_active_house_from_engine_view_active_player(self) -> None:
        state = GameState(
            engine_view={
                "activePlayer": "alice",
                "players": [
                    {"name": "alice", "activeHouse": "brobnar"},
                    {"name": "bob", "activeHouse": "logos"},
                ],
            },
        )
        on_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "cardId": "x"},
        )
        off_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "logos", "cardId": "y"},
        )
        chosen, _ = HeuristicPolicy().select_action(state, [off_house, on_house])
        assert chosen == on_house

    def test_infers_active_house_from_action_payload_when_engine_view_silent(
        self,
    ) -> None:
        state = GameState(engine_view={"activePlayer": "ghost", "players": []})
        action_with_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "logos", "cardId": "z"},
        )
        end_turn = _menu("End Turn")
        chosen, _ = HeuristicPolicy().select_action(state, [end_turn, action_with_house])
        assert chosen == action_with_house

    def test_infer_active_house_handles_non_dict_player_entries(self) -> None:
        state = GameState(
            engine_view={
                "activePlayer": "alice",
                "players": ["not-a-dict", {"name": "alice", "activeHouse": "untamed"}],
            },
        )
        on_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "untamed", "cardId": "x"},
        )
        off_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "logos", "cardId": "y"},
        )
        chosen, _ = HeuristicPolicy().select_action(state, [off_house, on_house])
        assert chosen == on_house

    def test_infer_active_house_falls_through_when_no_signal(self) -> None:
        state = GameState(engine_view={})
        actions = [_menu("End Turn"), _menu("Yes")]
        chosen, _ = HeuristicPolicy().select_action(state, actions)
        assert chosen == actions[1]

    def test_infer_active_house_skips_matched_player_with_missing_active_house(
        self,
    ) -> None:
        state = GameState(
            engine_view={
                "activePlayer": "alice",
                "players": [{"name": "alice", "activeHouse": None}],
            },
        )
        action_with_house = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "logos", "cardId": "z"},
        )
        end_turn = _menu("End Turn")
        chosen, _ = HeuristicPolicy().select_action(state, [end_turn, action_with_house])
        assert chosen == action_with_house
