from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import torch

from helperbot.application.usecases.train_policy import (
    LossComponents,
    _train_one_step,
    alphazero_loss,
)
from helperbot.application.usecases.train_policy import (
    _TrainingSample as TrainingSample,
)
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.policy import MctsVisits
from helperbot.infrastructure.policies._network import (
    ACTION_FEATURE_DIM,
    SCALAR_DIM,
    TOTAL_ZONES,
    NetworkConfig,
    PolicyValueNet,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


_VOCAB_SIZE = 8
_BATCH_SIZE = 4
_N_ACTIONS = 3
_MAX_ZONE_SIZE = 8
_TRAIN_STEPS = 100
_WARMUP_WINDOW = 10
_FINAL_WINDOW = 10


@pytest.fixture
def schema() -> EncodingSchema:
    return EncodingSchema(
        card_vocabulary=tuple(CardId(f"card-{i:03d}") for i in range(_VOCAB_SIZE)),
        card_dim=12,
        feature_layout=FeatureLayout(keys=()),
    )


@pytest.fixture
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(0)
    return PolicyValueNet(
        schema,
        NetworkConfig(
            card_dim=schema.card_dim,
            hidden_dim=24,
            trunk_hidden=24,
            trunk_layers=1,
            max_zone_size=_MAX_ZONE_SIZE,
            action_encoder_hidden=24,
        ),
    )


def _make_batch(*, with_visits: bool) -> list[TrainingSample]:
    torch.manual_seed(7)
    batch: list[TrainingSample] = []
    for sample_index in range(_BATCH_SIZE):
        zones = torch.zeros((TOTAL_ZONES, _MAX_ZONE_SIZE), dtype=torch.long)
        zones[0, 0] = (sample_index % _VOCAB_SIZE) + 1
        scalars = torch.randn((SCALAR_DIM,), dtype=torch.float32) * 0.1
        action_features = torch.randn((_N_ACTIONS, ACTION_FEATURE_DIM), dtype=torch.float32) * 0.1
        target_action = sample_index % _N_ACTIONS
        action_features[target_action] = action_features[target_action] + 1.0
        if with_visits:
            counts = dict.fromkeys(range(_N_ACTIONS), 1)
            counts[target_action] = 30
            visits: MctsVisits | None = MctsVisits(counts=counts)
        else:
            visits = None
        reward = 1.0 if sample_index % 2 == 0 else -1.0
        batch.append(
            TrainingSample(
                zone_indices=zones,
                scalars=scalars,
                action_features=action_features,
                chosen_action_index=target_action,
                reward=reward,
                mcts_visits=visits,
            )
        )
    return batch


def _component_window_means(
    history: Sequence[LossComponents], start: int, length: int
) -> tuple[float, float, float]:
    end = start + length
    window = history[start:end]
    n = len(window)
    return (
        sum(c.policy for c in window) / n,
        sum(c.value for c in window) / n,
        sum(c.l2 for c in window) / n,
    )


def _train_and_record(
    *,
    network: PolicyValueNet,
    batch: list[TrainingSample],
    l2_loss_weight: float,
) -> list[LossComponents]:
    optimizer = torch.optim.AdamW(network.parameters(), lr=5e-3)
    history: list[LossComponents] = []
    for _ in range(_TRAIN_STEPS):
        components = _train_one_step(
            net=network,
            optimizer=optimizer,
            batch=batch,
            policy_loss_weight=1.0,
            value_loss_weight=1.0,
            l2_loss_weight=l2_loss_weight,
            device=torch.device("cpu"),
        )
        history.append(components)
    return history


def test_alphazero_loss_components_decrease_with_mcts_visits(
    network: PolicyValueNet,
) -> None:
    batch = _make_batch(with_visits=True)
    history = _train_and_record(network=network, batch=batch, l2_loss_weight=0.01)
    initial_policy, initial_value, initial_l2 = _component_window_means(history, 0, _WARMUP_WINDOW)
    final_policy, final_value, final_l2 = _component_window_means(
        history, _TRAIN_STEPS - _FINAL_WINDOW, _FINAL_WINDOW
    )
    assert final_policy < initial_policy, (
        f"policy_loss did not decrease: {initial_policy:.4f} -> {final_policy:.4f}"
    )
    assert final_value < initial_value, (
        f"value_loss did not decrease: {initial_value:.4f} -> {final_value:.4f}"
    )
    assert final_l2 < initial_l2, f"l2_loss did not decrease: {initial_l2:.4f} -> {final_l2:.4f}"


def test_alphazero_loss_uses_one_hot_fallback_when_visits_missing(
    network: PolicyValueNet,
) -> None:
    batch = _make_batch(with_visits=False)
    _, components = alphazero_loss(
        net=network,
        batch=batch,
        policy_loss_weight=1.0,
        value_loss_weight=1.0,
        l2_loss_weight=0.0,
        device=torch.device("cpu"),
    )
    assert components.policy > 0
    assert components.value >= 0
    assert components.l2 >= 0


def test_alphazero_loss_handles_variable_action_counts_in_batch(
    network: PolicyValueNet,
) -> None:
    torch.manual_seed(123)
    batch: list[TrainingSample] = []
    for sample_index, n_actions in enumerate([1, 2, 3, 5, 8]):
        zones = torch.zeros((TOTAL_ZONES, _MAX_ZONE_SIZE), dtype=torch.long)
        zones[0, 0] = (sample_index % _VOCAB_SIZE) + 1
        scalars = torch.randn((SCALAR_DIM,), dtype=torch.float32) * 0.1
        action_features = torch.randn((n_actions, ACTION_FEATURE_DIM), dtype=torch.float32) * 0.1
        target_action = sample_index % n_actions
        counts = dict.fromkeys(range(n_actions), 1)
        counts[target_action] = 30
        batch.append(
            TrainingSample(
                zone_indices=zones,
                scalars=scalars,
                action_features=action_features,
                chosen_action_index=target_action,
                reward=1.0 if sample_index % 2 == 0 else -1.0,
                mcts_visits=MctsVisits(counts=counts),
            )
        )

    _, components = alphazero_loss(
        net=network,
        batch=batch,
        policy_loss_weight=1.0,
        value_loss_weight=1.0,
        l2_loss_weight=1e-4,
        device=torch.device("cpu"),
    )

    import math  # noqa: PLC0415

    assert math.isfinite(components.total), (
        f"total loss must be finite with variable-action-count batch, "
        f"got {components.total}; "
        f"policy={components.policy} value={components.value} l2={components.l2}"
    )
    assert math.isfinite(components.policy)
    assert math.isfinite(components.value)
    assert math.isfinite(components.l2)


def test_alphazero_loss_components_match_total(network: PolicyValueNet) -> None:
    batch = _make_batch(with_visits=True)
    policy_w, value_w, l2_w = 0.7, 0.3, 0.05
    _, components = alphazero_loss(
        net=network,
        batch=batch,
        policy_loss_weight=policy_w,
        value_loss_weight=value_w,
        l2_loss_weight=l2_w,
        device=torch.device("cpu"),
    )
    expected_total = (
        policy_w * components.policy + value_w * components.value + l2_w * components.l2
    )
    assert components.total == pytest.approx(expected_total, rel=1e-4)
