from __future__ import annotations

import time
from types import MappingProxyType

import pytest
import torch

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.observation import Observation, PerPlayerObservation
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.infrastructure.policies._network import (
    ACTION_FEATURE_DIM,
    NUM_PLAYERS,
    NUM_ZONES_PER_PLAYER,
    SCALAR_DIM,
    TOTAL_ZONES,
    NetworkConfig,
    PolicyValueNet,
    count_parameters,
)


def _build_schema(card_count: int = 32, *, card_dim: int = 32) -> EncodingSchema:
    vocabulary = tuple(CardId(f"card-{i:03d}") for i in range(card_count))
    return EncodingSchema(
        card_vocabulary=vocabulary,
        card_dim=card_dim,
        feature_layout=FeatureLayout(keys=()),
    )


def _build_observation(schema: EncodingSchema) -> Observation:
    vocab = schema.card_vocabulary
    player_a = PerPlayerObservation(
        name="alpha",
        hand_card_indices=(schema.index_of(vocab[0]), schema.index_of(vocab[1])),
        deck_card_indices=tuple(schema.index_of(vocab[i]) for i in range(2, 7)),
        discard_card_indices=(schema.index_of(vocab[7]),),
        archives_card_indices=(),
        in_play_card_indices=(schema.index_of(vocab[8]),),
        scalar_features=MappingProxyType(
            {
                "amber": 3.0,
                "chains": 0.0,
                "keys": 1.0,
                "handSize": 2.0,
                "deckSize": 5.0,
                "discardSize": 1.0,
                "archivesSize": 0.0,
                "inPlayCount": 1.0,
            }
        ),
    )
    player_b = PerPlayerObservation(
        name="beta",
        hand_card_indices=(schema.index_of(vocab[9]),),
        deck_card_indices=tuple(schema.index_of(vocab[i]) for i in range(10, 14)),
        discard_card_indices=(),
        archives_card_indices=(),
        in_play_card_indices=(schema.index_of(vocab[14]), schema.index_of(vocab[15])),
        scalar_features=MappingProxyType(
            {
                "amber": 1.0,
                "chains": 2.0,
                "keys": 0.0,
                "handSize": 1.0,
                "deckSize": 4.0,
                "discardSize": 0.0,
                "archivesSize": 0.0,
                "inPlayCount": 2.0,
            }
        ),
    )
    return Observation(
        active_player="alpha",
        current_phase="main",
        round=2,
        players=(player_a, player_b),
        global_features=MappingProxyType({"round": 2.0, "finished": 0.0}),
    )


def _build_actions(card_id_a: str, card_id_b: str) -> list[Action]:
    return [
        Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": card_id_a, "playable": True, "location": "hand"},
        ),
        Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": card_id_b, "playable": False, "location": "play area"},
        ),
        Action(kind=ActionKind.MENU_BUTTON, payload={"text": "End Turn"}),
    ]


@pytest.fixture
def schema() -> EncodingSchema:
    return _build_schema()


@pytest.fixture
def observation(schema: EncodingSchema) -> Observation:
    return _build_observation(schema)


@pytest.fixture
def actions(schema: EncodingSchema) -> list[Action]:
    vocab = schema.card_vocabulary
    return _build_actions(vocab[0], vocab[8])


class TestForwardShapes:
    def test_forward_pass_returns_correctly_shaped_outputs(
        self,
        schema: EncodingSchema,
        observation: Observation,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(0)
        net = PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))
        zones, scalars = net.encode_observation(observation)
        action_features = net.encode_actions(actions)

        assert zones.shape == (1, TOTAL_ZONES, net.config.max_zone_size)
        assert scalars.shape == (1, SCALAR_DIM)
        assert action_features.shape == (1, len(actions), ACTION_FEATURE_DIM)

        logits, value = net(zones, scalars, action_features)
        assert logits.shape == (1, len(actions))
        assert value.shape == (1,)
        assert torch.all(value <= 1.0)
        assert torch.all(value >= -1.0)

    def test_handles_empty_legal_actions(
        self, schema: EncodingSchema, observation: Observation
    ) -> None:
        torch.manual_seed(0)
        net = PolicyValueNet(schema)
        zones, scalars = net.encode_observation(observation)
        action_features = net.encode_actions([])
        logits, value = net(zones, scalars, action_features)
        assert logits.shape == (1, 0)
        assert value.shape == (1,)

    def test_action_mask_zeroes_logits_for_masked_entries(
        self,
        schema: EncodingSchema,
        observation: Observation,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(0)
        net = PolicyValueNet(schema)
        zones, scalars = net.encode_observation(observation)
        action_features = net.encode_actions(actions)
        mask = torch.tensor([[True, False, True]])
        logits, _ = net(zones, scalars, action_features, action_mask=mask)
        assert logits[0, 1].item() == float("-inf")
        assert torch.isfinite(logits[0, 0])

    def test_forward_rejects_malformed_inputs(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        bad_zone = torch.zeros((1, TOTAL_ZONES + 1, 4), dtype=torch.long)
        bad_scalar = torch.zeros((1, SCALAR_DIM))
        bad_action = torch.zeros((1, 1, ACTION_FEATURE_DIM))
        with pytest.raises(ValueError, match="zone_indices"):
            net(bad_zone, bad_scalar, bad_action)

        good_zone = torch.zeros((1, TOTAL_ZONES, 4), dtype=torch.long)
        wrong_scalar = torch.zeros((1, SCALAR_DIM - 1))
        with pytest.raises(ValueError, match="scalars"):
            net(good_zone, wrong_scalar, bad_action)

        good_scalar = torch.zeros((1, SCALAR_DIM))
        wrong_action = torch.zeros((1, 2, ACTION_FEATURE_DIM - 1))
        with pytest.raises(ValueError, match="action_features"):
            net(good_zone, good_scalar, wrong_action)


class TestGradientFlow:
    def test_backward_produces_gradients_on_both_heads(
        self,
        schema: EncodingSchema,
        observation: Observation,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(7)
        net = PolicyValueNet(schema)
        zones, scalars = net.encode_observation(observation)
        action_features = net.encode_actions(actions)

        logits, value = net(zones, scalars, action_features)
        loss = logits.sum() + value.sum()
        loss.backward()

        assert net.policy_query.weight.grad is not None
        assert net.policy_query.weight.grad.abs().sum().item() > 0
        assert net.value_head.weight.grad is not None
        assert net.value_head.weight.grad.abs().sum().item() > 0
        assert net.card_embedding.weight.grad is not None
        assert net.card_embedding.weight.grad.abs().sum().item() > 0

    def test_card_embeddings_are_learnable(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        assert net.card_embedding.weight.requires_grad is True


class TestSeeding:
    def test_same_seed_yields_identical_parameters(self, schema: EncodingSchema) -> None:
        torch.manual_seed(123)
        net_a = PolicyValueNet(schema)
        torch.manual_seed(123)
        net_b = PolicyValueNet(schema)

        for a, b in zip(net_a.parameters(), net_b.parameters(), strict=True):
            assert torch.equal(a, b)

    def test_different_seed_yields_different_parameters(self, schema: EncodingSchema) -> None:
        torch.manual_seed(1)
        net_a = PolicyValueNet(schema)
        torch.manual_seed(2)
        net_b = PolicyValueNet(schema)
        diffs = [
            (a - b).abs().sum().item()
            for a, b in zip(net_a.parameters(), net_b.parameters(), strict=True)
        ]
        assert sum(diffs) > 0

    def test_same_seed_yields_identical_forward_outputs(
        self,
        schema: EncodingSchema,
        observation: Observation,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(42)
        net_a = PolicyValueNet(schema)
        torch.manual_seed(42)
        net_b = PolicyValueNet(schema)

        zones, scalars = net_a.encode_observation(observation)
        action_features = net_a.encode_actions(actions)

        net_a.eval()
        net_b.eval()
        with torch.no_grad():
            logits_a, value_a = net_a(zones, scalars, action_features)
            logits_b, value_b = net_b(zones, scalars, action_features)
        assert torch.equal(logits_a, logits_b)
        assert torch.equal(value_a, value_b)


class TestSize:
    def test_default_config_under_5m_parameters(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        assert count_parameters(net) < 5_000_000

    def test_param_count_dominated_by_embedding_table_for_realistic_vocab(
        self,
    ) -> None:
        schema = _build_schema(card_count=2000, card_dim=64)
        net = PolicyValueNet(schema, NetworkConfig(card_dim=64))
        total = count_parameters(net)
        embedding_params = net.card_embedding.weight.numel()
        assert total < 5_000_000
        assert embedding_params / total > 0.3


class TestLatency:
    def test_cpu_forward_under_50ms(
        self,
        schema: EncodingSchema,
        observation: Observation,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(0)
        net = PolicyValueNet(schema)
        zones, scalars = net.encode_observation(observation)
        action_features = net.encode_actions(actions)
        net.eval()

        with torch.no_grad():
            net(zones, scalars, action_features)

        timings: list[float] = []
        with torch.no_grad():
            for _ in range(5):
                start = time.perf_counter()
                net(zones, scalars, action_features)
                timings.append(time.perf_counter() - start)
        median = sorted(timings)[len(timings) // 2]
        assert median < 0.05, f"forward median latency {median * 1000:.2f}ms exceeds 50ms"


class TestObservationEncoding:
    def test_encode_pads_with_pad_index(
        self, schema: EncodingSchema, observation: Observation
    ) -> None:
        net = PolicyValueNet(schema)
        zones, _ = net.encode_observation(observation)
        first_player_hand = zones[0, 0]
        non_pad_count = int((first_player_hand != net.pad_index).sum().item())
        assert non_pad_count == 2
        assert (first_player_hand[non_pad_count:] == net.pad_index).all()

    def test_encode_truncates_oversized_zones(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim, max_zone_size=4))
        vocab = schema.card_vocabulary
        big_player = PerPlayerObservation(
            name="alpha",
            hand_card_indices=tuple(schema.index_of(vocab[i]) for i in range(8)),
        )
        obs = Observation(
            active_player="alpha",
            current_phase="main",
            round=1,
            players=(big_player,),
        )
        zones, _ = net.encode_observation(obs)
        assert zones.shape[2] == 4

    def test_active_player_encoded_in_scalar_features(
        self, schema: EncodingSchema, observation: Observation
    ) -> None:
        net = PolicyValueNet(schema)
        _, scalars = net.encode_observation(observation)
        assert scalars.shape == (1, SCALAR_DIM)
        assert scalars[0, -1].item() == pytest.approx(0.0)

    def test_unknown_active_player_encoded_as_negative_one(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        obs = Observation(
            active_player=None,
            current_phase="main",
            round=0,
            players=(PerPlayerObservation(name="alpha"),),
        )
        _, scalars = net.encode_observation(obs)
        assert scalars[0, -1].item() == pytest.approx(-1.0)


class TestActionEncoding:
    def test_unknown_card_id_falls_back_to_pad_index(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        action = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": "not-in-vocab", "playable": True},
        )
        features = net.encode_actions([action])
        assert features.shape == (1, 1, ACTION_FEATURE_DIM)
        assert features[0, 0, 1].item() == pytest.approx(1.0)

    def test_menu_button_kind_distinct_from_card_clicked(self, schema: EncodingSchema) -> None:
        net = PolicyValueNet(schema)
        click = Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": schema.card_vocabulary[0], "playable": True},
        )
        menu = Action(kind=ActionKind.MENU_BUTTON, payload={"text": "End Turn"})
        features = net.encode_actions([click, menu])
        assert features[0, 0, 0].item() != features[0, 1, 0].item()


class TestZoneAndScalarConstants:
    def test_zone_count_is_five_per_player_two_players(self) -> None:
        assert NUM_ZONES_PER_PLAYER == 5
        assert NUM_PLAYERS == 2
        assert TOTAL_ZONES == 10

    def test_scalar_dim_matches_per_player_global_and_active_index(self) -> None:
        assert SCALAR_DIM == 8 * 2 + 2 + 1
