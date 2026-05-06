from __future__ import annotations

import dataclasses

import pytest

from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.encoder import encode
from helperbot.domain.encoding.observation import Observation, PerPlayerObservation
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.errors import EncoderUnknownCardError
from helperbot.domain.state import GameState

VOCAB = (CardId("anger"), CardId("foggify"), CardId("ancient-bear"))


def _schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=VOCAB,
        feature_layout=FeatureLayout(keys=("amber", "chains")),
    )


def _state(**overrides: object) -> GameState:
    defaults = {
        "currentPhase": "main",
        "activePlayer": "player1",
        "round": 3,
        "players": [
            {
                "name": "player1",
                "amber": 4,
                "chains": 2,
                "keys": 1,
                "handSize": 2,
                "deckSize": 30,
                "discardSize": 1,
                "archivesSize": 0,
                "inPlayCount": 1,
                "hand": ["anger", "foggify"],
                "deck": ["ancient-bear"],
                "discard": [],
                "archives": [],
                "in_play": [{"id": "anger"}],
            },
            {
                "name": "player2",
                "amber": 0,
                "chains": 0,
                "keys": 0,
                "handSize": 0,
                "deckSize": 0,
                "discardSize": 0,
                "archivesSize": 0,
                "inPlayCount": 0,
                "hand": [],
                "deck": [],
                "discard": [],
                "archives": [],
                "in_play": [],
            },
        ],
        "finished": False,
    }
    defaults.update(overrides)
    return GameState(engine_view=defaults)


class TestEncode:
    def test_basic_state_produces_expected_observation(self) -> None:
        observation = encode(_state(), _schema())
        assert isinstance(observation, Observation)
        assert observation.current_phase == "main"
        assert observation.active_player == "player1"
        assert observation.round == 3
        assert len(observation.players) == 2

        player1 = observation.players[0]
        assert isinstance(player1, PerPlayerObservation)
        assert player1.name == "player1"
        assert player1.hand_card_indices == (0, 1)
        assert player1.deck_card_indices == (2,)
        assert player1.in_play_card_indices == (0,)
        assert player1.scalar_features["amber"] == 4.0
        assert player1.scalar_features["chains"] == 2.0
        assert player1.scalar_features["handSize"] == 2.0

    def test_encode_is_pure_and_repeatable(self) -> None:
        schema = _schema()
        state = _state()
        first = encode(state, schema)
        second = encode(state, schema)
        assert first == second

    def test_encode_handles_dict_card_entries(self) -> None:
        state = _state()
        schema = _schema()
        observation = encode(state, schema)
        assert observation.players[0].in_play_card_indices == (0,)

    def test_encode_skips_non_string_non_dict_zone_entries(self) -> None:
        view = dict(_state().engine_view)
        view["players"] = list(view["players"])
        view["players"][0] = {**view["players"][0], "hand": [None, "anger", 42]}
        observation = encode(GameState(engine_view=view), _schema())
        assert observation.players[0].hand_card_indices == (0,)

    def test_unknown_card_raises_with_card_id_in_message(self) -> None:
        view = dict(_state().engine_view)
        view["players"] = list(view["players"])
        view["players"][0] = {**view["players"][0], "hand": ["mystery-card"]}
        with pytest.raises(EncoderUnknownCardError, match="mystery-card"):
            encode(GameState(engine_view=view), _schema())

    def test_missing_zones_default_to_empty_tuples(self) -> None:
        minimal_view = {
            "currentPhase": "setup",
            "activePlayer": None,
            "round": 1,
            "players": [{"name": "player1"}],
            "finished": False,
        }
        observation = encode(GameState(engine_view=minimal_view), _schema())
        assert observation.players[0].hand_card_indices == ()
        assert observation.players[0].deck_card_indices == ()
        assert observation.players[0].scalar_features["amber"] == 0.0

    def test_invalid_players_type_rejected(self) -> None:
        view = {"players": "not-a-list", "currentPhase": "main", "round": 1}
        with pytest.raises(TypeError, match="players must be a sequence"):
            encode(GameState(engine_view=view), _schema())

    def test_invalid_player_entry_rejected(self) -> None:
        view = {"players": ["not-a-mapping"], "currentPhase": "main", "round": 1}
        with pytest.raises(TypeError, match="must be a mapping"):
            encode(GameState(engine_view=view), _schema())

    def test_finished_flag_lifted_into_global_features(self) -> None:
        observation = encode(_state(finished=True), _schema())
        assert observation.global_features["finished"] == 1.0

    def test_zone_with_none_value_resolves_to_empty(self) -> None:
        view = dict(_state().engine_view)
        view["players"] = list(view["players"])
        view["players"][0] = {**view["players"][0], "hand": None}
        observation = encode(GameState(engine_view=view), _schema())
        assert observation.players[0].hand_card_indices == ()

    def test_dict_card_with_alternate_id_keys(self) -> None:
        view = dict(_state().engine_view)
        view["players"] = list(view["players"])
        view["players"][0] = {
            **view["players"][0],
            "hand": [{"cardId": "anger"}, {"card_id": "foggify"}, {"other": "ignored"}],
        }
        observation = encode(GameState(engine_view=view), _schema())
        assert observation.players[0].hand_card_indices == (0, 1)


class TestObservation:
    def test_observation_is_frozen(self) -> None:
        observation = encode(_state(), _schema())
        with pytest.raises(dataclasses.FrozenInstanceError):
            observation.round = 99  # type: ignore[misc]

    def test_per_player_scalar_features_are_immutable(self) -> None:
        observation = encode(_state(), _schema())
        with pytest.raises(TypeError):
            observation.players[0].scalar_features["amber"] = 0.0  # type: ignore[index]

    def test_per_player_rejects_non_mapping_scalar_features(self) -> None:
        with pytest.raises(TypeError, match="scalar_features"):
            PerPlayerObservation(name="x", scalar_features=[("amber", 1)])  # type: ignore[arg-type]

    def test_observation_rejects_non_mapping_global_features(self) -> None:
        with pytest.raises(TypeError, match="global_features"):
            Observation(
                active_player=None,
                current_phase="setup",
                round=0,
                players=(),
                global_features=[("a", 1)],  # type: ignore[arg-type]
            )

    def test_per_player_normalizes_list_zone_to_tuple(self) -> None:
        player = PerPlayerObservation(name="x", hand_card_indices=[0, 1])  # type: ignore[arg-type]
        assert player.hand_card_indices == (0, 1)
        assert isinstance(player.hand_card_indices, tuple)

    def test_observation_normalizes_list_players_to_tuple(self) -> None:
        observation = Observation(
            active_player=None,
            current_phase="setup",
            round=0,
            players=[PerPlayerObservation(name="x")],  # type: ignore[arg-type]
        )
        assert isinstance(observation.players, tuple)
        assert len(observation.players) == 1

    def test_observation_rejects_wrong_player_type(self) -> None:
        with pytest.raises(TypeError, match="PerPlayerObservation"):
            Observation(
                active_player=None,
                current_phase="setup",
                round=0,
                players=("not-a-player",),  # type: ignore[arg-type]
            )
