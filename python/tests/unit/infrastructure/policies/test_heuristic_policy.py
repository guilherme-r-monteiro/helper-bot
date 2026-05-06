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
    SCORE_FIGHT_BONUS_PER_OPPONENT_AMBER,
    SCORE_HAND_CARD_CLICK,
    SCORE_HOUSE_PICK,
    SCORE_KEEP_HAND,
    SCORE_OFF_HOUSE_HAND_CLICK,
    SCORE_PLAY_AREA_CLICK,
    SCORE_PLAY_CREATURE_BONUS,
    SCORE_PLAY_THIS,
    SCORE_REAP_BONUS_PER_AMBER,
    SCORE_START_GAME,
    SCORE_UNPLAYABLE_CLICK,
    score_action,
    score_card_click,
    score_end_turn,
    score_fight_amber_target,
    score_house_pick,
    score_keep_hand,
    score_play_creature_over_artifact,
    score_play_prompt,
    score_reap,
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

    def test_house_pick_bonus_from_hand_counts(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {
            "players": [
                {"name": "alice", "houseCardCounts": {"brobnar": 4, "logos": 1}},
            ]
        }
        score = score_house_pick(action, observation=observation)
        assert score is not None
        assert score > SCORE_HOUSE_PICK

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


class TestPlayableSignal:
    def test_unplayable_click_floored(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "playable": False, "cardId": "x"},
        )
        assert score_card_click(action, active_house="brobnar") == SCORE_UNPLAYABLE_CLICK
        assert score_action(action, active_house="brobnar") == SCORE_UNPLAYABLE_CLICK

    def test_playable_click_uses_normal_scoring(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "playable": True, "cardId": "x"},
        )
        assert score_card_click(action, active_house="brobnar") == SCORE_HAND_CARD_CLICK

    def test_missing_playable_defaults_to_normal_scoring(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "cardId": "x"},
        )
        assert score_card_click(action, active_house="brobnar") == SCORE_HAND_CARD_CLICK

    def test_unplayable_outranked_by_end_turn_in_score_action(self) -> None:
        unplayable = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "hand", "house": "brobnar", "playable": False, "cardId": "x"},
        )
        end_turn = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "End Turn"})
        assert score_action(end_turn) > score_action(unplayable, active_house="brobnar")


class TestPlayCreatureBonus:
    def test_creature_in_hand_gets_bonus(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "hand",
                "cardType": "creature",
                "playable": True,
                "cardId": "x",
            },
        )
        assert score_play_creature_over_artifact(action) == SCORE_PLAY_CREATURE_BONUS

    def test_artifact_in_hand_no_bonus(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "hand",
                "cardType": "artifact",
                "playable": True,
                "cardId": "x",
            },
        )
        assert score_play_creature_over_artifact(action) is None

    def test_unplayable_creature_no_bonus(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "hand",
                "cardType": "creature",
                "playable": False,
                "cardId": "x",
            },
        )
        assert score_play_creature_over_artifact(action) is None

    def test_menu_button_no_bonus(self) -> None:
        assert score_play_creature_over_artifact(_menu("End Turn")) is None


class TestReapBonus:
    def _click(self, *, location: str = "play area", card_id: str = "creat-1") -> Action:
        return Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": location, "playable": True, "cardId": card_id, "player": "alice"},
        )

    def _observation_with_creature(
        self,
        *,
        ready: bool = True,
        amber: int = 0,
        card_type: str = "creature",
    ) -> dict[str, object]:
        return {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [
                        {
                            "uuid": "creat-1",
                            "type": card_type,
                            "ready": ready,
                            "amber": amber,
                        }
                    ],
                    "opponentAmber": 0,
                },
                {"name": "bob", "inPlay": [], "opponentAmber": 0},
            ]
        }

    def test_ready_creature_gets_reap_bonus(self) -> None:
        action = self._click()
        observation = self._observation_with_creature(ready=True)
        assert score_reap(action, observation=observation) == SCORE_REAP_BONUS_PER_AMBER

    def test_creature_with_existing_amber_scales_bonus(self) -> None:
        action = self._click()
        observation = self._observation_with_creature(ready=True, amber=2)
        assert score_reap(action, observation=observation) == SCORE_REAP_BONUS_PER_AMBER * 3

    def test_exhausted_creature_no_reap_bonus(self) -> None:
        action = self._click()
        observation = self._observation_with_creature(ready=False)
        assert score_reap(action, observation=observation) is None

    def test_artifact_no_reap_bonus(self) -> None:
        action = self._click()
        observation = self._observation_with_creature(ready=True, card_type="artifact")
        assert score_reap(action, observation=observation) is None

    def test_no_observation_no_bonus(self) -> None:
        assert score_reap(self._click(), observation=None) is None


class TestFightBonus:
    def _click(self) -> Action:
        return Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )

    def _observation_with_opp_amber(self, opp_amber: int) -> dict[str, object]:
        return {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0}],
                    "opponentAmber": opp_amber,
                },
                {"name": "bob", "inPlay": [], "opponentAmber": 0},
            ]
        }

    def test_fight_bonus_scales_with_opponent_amber(self) -> None:
        action = self._click()
        observation = self._observation_with_opp_amber(3)
        assert (
            score_fight_amber_target(action, observation=observation)
            == SCORE_FIGHT_BONUS_PER_OPPONENT_AMBER * 3
        )

    def test_no_opponent_amber_no_bonus(self) -> None:
        action = self._click()
        observation = self._observation_with_opp_amber(0)
        assert score_fight_amber_target(action, observation=observation) is None

    def test_opponent_amber_as_float_handled(self) -> None:
        action = self._click()
        observation = self._observation_with_opp_amber(0)
        observation["players"][0]["opponentAmber"] = 2.0  # type: ignore[index]
        assert (
            score_fight_amber_target(action, observation=observation)
            == SCORE_FIGHT_BONUS_PER_OPPONENT_AMBER * 2
        )

    def test_no_observation_no_bonus(self) -> None:
        assert score_fight_amber_target(self._click(), observation=None) is None

    def test_menu_button_no_bonus(self) -> None:
        assert score_fight_amber_target(_menu("End Turn")) is None


class TestHelperEdgeCases:
    def _click(self) -> Action:
        return Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )

    def test_reap_handles_non_creature_in_play(self) -> None:
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "artifact", "ready": True, "amber": 0}],
                }
            ]
        }
        assert score_reap(self._click(), observation=observation) is None

    def test_fight_handles_non_creature_in_play(self) -> None:
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "artifact", "ready": True, "amber": 0}],
                    "opponentAmber": 5,
                }
            ]
        }
        assert score_fight_amber_target(self._click(), observation=observation) is None

    def test_house_pick_no_observation_returns_base(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar"})
        assert score_house_pick(action, observation=None) == SCORE_HOUSE_PICK

    def test_house_pick_handles_missing_player_in_action_payload(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar"})
        observation = {
            "players": [
                {"name": "alice", "houseCardCounts": {"brobnar": 4}, "inPlay": []},
            ]
        }
        assert score_house_pick(action, observation=observation) == SCORE_HOUSE_PICK

    def test_house_pick_handles_non_dict_player_entries(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {
            "players": [
                "garbage",
                {"name": "alice", "houseCardCounts": {"brobnar": 4}, "inPlay": []},
            ]
        }
        score = score_house_pick(action, observation=observation)
        assert score is not None
        assert score > 80

    def test_house_pick_handles_missing_house_counts_field(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {"players": [{"name": "alice", "inPlay": []}]}
        assert score_house_pick(action, observation=observation) == SCORE_HOUSE_PICK

    def test_house_pick_handles_non_int_house_count(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {
            "players": [{"name": "alice", "houseCardCounts": {"brobnar": "many"}, "inPlay": []}]
        }
        assert score_house_pick(action, observation=observation) == SCORE_HOUSE_PICK

    def test_house_pick_handles_missing_in_play_field(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {"players": [{"name": "alice", "houseCardCounts": {"brobnar": 1}}]}
        score = score_house_pick(action, observation=observation)
        assert score is not None

    def test_house_pick_skips_non_dict_in_play_entries(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {
            "players": [
                {
                    "name": "alice",
                    "houseCardCounts": {"brobnar": 0},
                    "inPlay": [
                        "garbage",
                        {"uuid": "x", "type": "creature", "ready": False, "house": "brobnar"},
                        {"uuid": "y", "type": "creature", "ready": True, "house": "brobnar"},
                        {"uuid": "z", "type": "creature", "ready": True, "house": 42},
                    ],
                }
            ]
        }
        score = score_house_pick(action, observation=observation)
        assert score is not None
        assert score > 80

    def test_house_pick_handles_non_list_players(self) -> None:
        action = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "brobnar", "player": "alice"})
        observation = {"players": "not-a-list"}
        assert score_house_pick(action, observation=observation) == SCORE_HOUSE_PICK

    def test_fight_handles_missing_card_id(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "play area", "playable": True, "player": "alice"},
        )
        observation = {"players": [{"name": "alice", "inPlay": [], "opponentAmber": 5}]}
        assert score_fight_amber_target(action, observation=observation) is None

    def test_fight_handles_non_list_in_play(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "x",
                "player": "alice",
            },
        )
        observation = {"players": [{"name": "alice", "inPlay": "garbage"}]}
        assert score_fight_amber_target(action, observation=observation) is None

    def test_fight_handles_non_list_players(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "x",
                "player": "alice",
            },
        )
        observation = {"players": "not-a-list"}
        assert score_fight_amber_target(action, observation=observation) is None

    def test_fight_skips_non_creature_card(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "x",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "x", "type": "artifact", "ready": True, "amber": 0}],
                    "opponentAmber": 3,
                }
            ]
        }
        assert score_fight_amber_target(action, observation=observation) is None

    def test_opponent_amber_falls_back_to_zero_when_missing(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "x",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "x", "type": "creature", "ready": True, "amber": 0}],
                }
            ]
        }
        assert score_fight_amber_target(action, observation=observation) is None

    def test_unplayable_play_area_is_floored(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"location": "play area", "playable": False, "cardId": "x"},
        )
        assert score_card_click(action) == SCORE_UNPLAYABLE_CLICK

    def test_reap_skips_non_dict_player_entries(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                "garbage",
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0}],
                },
            ]
        }
        assert score_reap(action, observation=observation) is not None

    def test_reap_skips_non_dict_in_play_card_entries(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [
                        "garbage",
                        {"uuid": "other", "type": "creature", "ready": True},
                        {"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0},
                    ],
                }
            ]
        }
        assert score_reap(action, observation=observation) is not None

    def test_reap_returns_none_when_card_not_in_player_inplay(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "missing",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "other", "type": "creature", "ready": True, "amber": 0}],
                },
                {"name": "bob", "inPlay": []},
            ]
        }
        assert score_reap(action, observation=observation) is None

    def test_reap_returns_none_when_player_not_found(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "ghost",
            },
        )
        observation = {"players": [{"name": "alice", "inPlay": []}]}
        assert score_reap(action, observation=observation) is None

    def test_house_pick_returns_zero_ready_when_player_not_found(self) -> None:
        action = Action(
            kind=ActionKind.MENU_BUTTON,
            payload={"text": "brobnar", "player": "ghost"},
        )
        observation = {"players": [{"name": "alice", "inPlay": []}]}
        assert score_house_pick(action, observation=observation) == SCORE_HOUSE_PICK

    def test_fight_returns_zero_amber_when_observation_missing(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )
        assert score_fight_amber_target(action, observation=None) is None

    def test_fight_returns_zero_when_player_field_missing_in_payload(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0}],
                    "opponentAmber": 5,
                }
            ]
        }
        assert score_fight_amber_target(action, observation=observation) is None

    def test_fight_skips_non_dict_player_entries(self) -> None:
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                "garbage",
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0}],
                    "opponentAmber": 3,
                },
            ]
        }
        assert score_fight_amber_target(action, observation=observation) is not None


class TestScoreActionAggregates:
    def test_creature_play_outranks_artifact_play(self) -> None:
        creature_play = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "hand",
                "house": "brobnar",
                "cardType": "creature",
                "playable": True,
                "cardId": "c",
            },
        )
        artifact_play = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "hand",
                "house": "brobnar",
                "cardType": "artifact",
                "playable": True,
                "cardId": "a",
            },
        )
        creature_score = score_action(creature_play, active_house="brobnar")
        artifact_score = score_action(artifact_play, active_house="brobnar")
        assert creature_score > artifact_score

    def test_fight_with_opp_amber_outranks_plain_play_area(self) -> None:
        fight = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "location": "play area",
                "playable": True,
                "cardId": "creat-1",
                "player": "alice",
            },
        )
        observation = {
            "players": [
                {
                    "name": "alice",
                    "inPlay": [{"uuid": "creat-1", "type": "creature", "ready": True, "amber": 0}],
                    "opponentAmber": 5,
                },
            ]
        }
        baseline = SCORE_PLAY_AREA_CLICK
        boosted = score_action(fight, observation=observation)
        assert boosted > baseline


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
