from __future__ import annotations

import pytest
import torch

from helperbot.domain.action import Action, ActionKind
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.errors import IllegalActionError
from helperbot.domain.policy import Policy
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.neural_policy import NeuralPolicy


def _build_schema(card_count: int = 16, *, card_dim: int = 16) -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=tuple(CardId(f"card-{i:03d}") for i in range(card_count)),
        card_dim=card_dim,
        feature_layout=FeatureLayout(keys=()),
    )


def _build_state(schema: EncodingSchema) -> GameState:
    vocab = schema.card_vocabulary
    engine_view = {
        "activePlayer": "alpha",
        "currentPhase": "main",
        "round": 1,
        "finished": False,
        "players": [
            {
                "name": "alpha",
                "hand": [vocab[0], vocab[1]],
                "deck": [vocab[2], vocab[3]],
                "discard": [],
                "archives": [],
                "in_play": [vocab[4]],
                "amber": 0,
                "chains": 0,
                "keys": 0,
                "handSize": 2,
                "deckSize": 2,
                "discardSize": 0,
                "archivesSize": 0,
                "inPlayCount": 1,
            },
            {
                "name": "beta",
                "hand": [vocab[5]],
                "deck": [vocab[6]],
                "discard": [],
                "archives": [],
                "in_play": [],
                "amber": 0,
                "chains": 0,
                "keys": 0,
                "handSize": 1,
                "deckSize": 1,
                "discardSize": 0,
                "archivesSize": 0,
                "inPlayCount": 0,
            },
        ],
    }
    return GameState(engine_view=engine_view)


def _build_actions(schema: EncodingSchema) -> list[Action]:
    vocab = schema.card_vocabulary
    return [
        Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": vocab[0], "playable": True, "location": "hand"},
        ),
        Action(
            kind=ActionKind.CARD_CLICKED,
            payload={"cardId": vocab[1], "playable": True, "location": "hand"},
        ),
        Action(kind=ActionKind.MENU_BUTTON, payload={"text": "End Turn"}),
    ]


@pytest.fixture
def schema() -> EncodingSchema:
    return _build_schema()


@pytest.fixture
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(0)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


@pytest.fixture
def state(schema: EncodingSchema) -> GameState:
    return _build_state(schema)


@pytest.fixture
def actions(schema: EncodingSchema) -> list[Action]:
    return _build_actions(schema)


class TestProtocolConformance:
    def test_neural_policy_satisfies_policy_protocol(self, network: PolicyValueNet) -> None:
        policy = NeuralPolicy(network, device="cpu")
        assert isinstance(policy, Policy)


class TestSelectAction:
    def test_returns_action_from_legal_set(
        self,
        network: PolicyValueNet,
        state: GameState,
        actions: list[Action],
    ) -> None:
        policy = NeuralPolicy(network, device="cpu")
        chosen, visits = policy.select_action(state, actions)
        assert chosen in actions
        assert visits is None

    def test_deterministic_for_fixed_network_and_input(
        self,
        network: PolicyValueNet,
        state: GameState,
        actions: list[Action],
    ) -> None:
        policy = NeuralPolicy(network, device="cpu")
        first, _ = policy.select_action(state, actions)
        second, _ = policy.select_action(state, actions)
        third, _ = policy.select_action(state, actions)
        assert first is actions[actions.index(first)]
        assert first == second == third

    def test_two_neural_policies_with_same_seed_pick_same_action(
        self,
        schema: EncodingSchema,
        state: GameState,
        actions: list[Action],
    ) -> None:
        torch.manual_seed(42)
        net_a = PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))
        torch.manual_seed(42)
        net_b = PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))

        chosen_a, _ = NeuralPolicy(net_a, device="cpu").select_action(state, actions)
        chosen_b, _ = NeuralPolicy(net_b, device="cpu").select_action(state, actions)
        assert chosen_a == chosen_b

    def test_empty_legal_actions_raises_illegal_action_error(
        self, network: PolicyValueNet, state: GameState
    ) -> None:
        policy = NeuralPolicy(network, device="cpu")
        with pytest.raises(IllegalActionError):
            policy.select_action(state, [])

    def test_simulations_argument_is_ignored(
        self,
        network: PolicyValueNet,
        state: GameState,
        actions: list[Action],
    ) -> None:
        policy = NeuralPolicy(network, device="cpu")
        with_sims, _ = policy.select_action(state, actions, simulations=64)
        without_sims, _ = policy.select_action(state, actions)
        assert with_sims == without_sims


class TestNoGradient:
    def test_no_gradient_recorded_during_inference(
        self,
        network: PolicyValueNet,
        state: GameState,
        actions: list[Action],
    ) -> None:
        for parameter in network.parameters():
            parameter.grad = None

        policy = NeuralPolicy(network, device="cpu")
        policy.select_action(state, actions)

        for parameter in network.parameters():
            assert parameter.grad is None, "select_action must not populate gradients"

    def test_inference_does_not_change_parameter_values(
        self,
        network: PolicyValueNet,
        state: GameState,
        actions: list[Action],
    ) -> None:
        snapshot = [param.detach().clone() for param in network.parameters()]
        policy = NeuralPolicy(network, device="cpu")
        policy.select_action(state, actions)
        for original, current in zip(snapshot, network.parameters(), strict=True):
            assert torch.equal(original, current)

    def test_eval_mode_active_after_construction(self, network: PolicyValueNet) -> None:
        policy = NeuralPolicy(network, device="cpu")
        assert policy.network.training is False


class TestDeviceHandling:
    def test_default_device_resolves_when_no_cuda(
        self, network: PolicyValueNet, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
        policy = NeuralPolicy(network)
        assert policy.device.type == "cpu"

    def test_explicit_cpu_device(self, network: PolicyValueNet) -> None:
        policy = NeuralPolicy(network, device="cpu")
        assert policy.device == torch.device("cpu")
        for parameter in policy.network.parameters():
            assert parameter.device.type == "cpu"

    def test_default_device_prefers_cuda_when_available(
        self, network: PolicyValueNet, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
        original_to = PolicyValueNet.to
        captured: list[torch.device] = []

        def spy_to(self: PolicyValueNet, target: torch.device | str, *args, **kwargs):  # type: ignore[no-untyped-def]
            captured.append(torch.device(target))
            return self

        monkeypatch.setattr(PolicyValueNet, "to", spy_to)
        try:
            policy = NeuralPolicy(network)
        finally:
            monkeypatch.setattr(PolicyValueNet, "to", original_to)
        assert policy.device.type == "cuda"
        assert any(dev.type == "cuda" for dev in captured)


class TestRejectsNonNetwork:
    def test_non_network_input_rejected(self) -> None:
        with pytest.raises(TypeError):
            NeuralPolicy("not-a-network")  # type: ignore[arg-type]
