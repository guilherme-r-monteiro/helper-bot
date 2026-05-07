from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
import torch

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)
from helperbot.domain.action import Action, ActionKind
from helperbot.domain.encoding._card_id import CardId
from helperbot.domain.encoding.schema import EncodingSchema, FeatureLayout
from helperbot.domain.errors import IllegalActionError
from helperbot.domain.policy import MctsVisits, Policy
from helperbot.domain.state import GameState
from helperbot.infrastructure.policies._network import NetworkConfig, PolicyValueNet
from helperbot.infrastructure.policies.mcts_policy import MctsPolicy

if TYPE_CHECKING:
    from collections.abc import Mapping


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
            payload={
                "player": "alpha",
                "cardId": vocab[0],
                "playable": True,
                "location": "hand",
            },
        ),
        Action(
            kind=ActionKind.CARD_CLICKED,
            payload={
                "player": "alpha",
                "cardId": vocab[1],
                "playable": True,
                "location": "hand",
            },
        ),
        Action(kind=ActionKind.MENU_BUTTON, payload={"player": "alpha", "text": "End Turn"}),
    ]


class StubReplayEngine:
    def __init__(self, *, branching: int = 3, depth_limit: int = 6) -> None:
        self.branching = branching
        self.depth_limit = depth_limit
        self._handles: dict[str, dict[str, Any]] = {}
        self.snapshot_calls = 0
        self.restore_calls = 0
        self.apply_calls = 0
        self.close_calls = 0

    def seed(self, handle: str, schema: EncodingSchema) -> tuple[StateView, bytes]:
        self._handles[handle] = {"path": [], "schema": schema}
        view = self._make_view(handle)
        blob = self.snapshot(handle)
        return view, blob

    def snapshot(self, handle: GameHandle) -> bytes:
        self.snapshot_calls += 1
        path = self._handles[handle]["path"]
        return json.dumps({"path": list(path)}).encode("utf-8")

    def restore(
        self,
        blob: bytes,
        *,
        new_handle: GameHandle | None = None,
    ) -> StateView:
        self.restore_calls += 1
        path = list(json.loads(blob.decode("utf-8"))["path"])
        target = new_handle if new_handle is not None else f"r{self.restore_calls}"
        any_existing = next(iter(self._handles.values()), None)
        schema = any_existing["schema"] if any_existing else None
        if schema is None:
            raise RuntimeError("StubReplayEngine has no schema; call seed() first")
        self._handles[target] = {"path": path, "schema": schema}
        return self._make_view(target)

    def apply_action(
        self,
        handle: GameHandle,
        action: Mapping[str, Any],
    ) -> StateView:
        self.apply_calls += 1
        del action
        record = self._handles[handle]
        record["path"] = [*record["path"], len(record["path"])]
        return self._make_view(handle)

    def close(self, handle: GameHandle) -> None:
        self.close_calls += 1
        self._handles.pop(handle, None)

    def _make_view(self, handle: GameHandle) -> StateView:
        record = self._handles[handle]
        path = record["path"]
        schema: EncodingSchema = record["schema"]
        is_terminal = len(path) >= self.depth_limit
        legal_actions: tuple[Mapping[str, Any], ...]
        terminal: Terminal | None
        if is_terminal:
            legal_actions = ()
            terminal = Terminal(winner="alpha", reason="depth-limit")
        else:
            vocab = schema.card_vocabulary
            legal_actions = tuple(
                {
                    "kind": "click_card",
                    "player": "alpha",
                    "cardId": vocab[i % len(vocab)],
                    "playable": True,
                    "location": "hand",
                }
                for i in range(self.branching)
            )
            terminal = None
        return StateView(
            game_id=handle,
            state=_engine_view_for(schema, path),
            legal_actions=legal_actions,
            terminal=terminal,
        )


def _engine_view_for(schema: EncodingSchema, path: list[int]) -> Mapping[str, Any]:
    state = _build_state(schema).engine_view
    state = dict(state)
    state["round"] = 1 + len(path)
    return state


@pytest.fixture
def schema() -> EncodingSchema:
    return _build_schema()


@pytest.fixture
def network(schema: EncodingSchema) -> PolicyValueNet:
    torch.manual_seed(0)
    return PolicyValueNet(schema, NetworkConfig(card_dim=schema.card_dim))


@pytest.fixture
def stub_engine() -> StubReplayEngine:
    return StubReplayEngine(branching=3, depth_limit=6)


@pytest.fixture
def policy(
    network: PolicyValueNet,
    stub_engine: StubReplayEngine,
) -> MctsPolicy:
    return MctsPolicy(network, engine=stub_engine, simulations=20, c_puct=1.0, device="cpu")


class TestProtocolConformance:
    def test_mcts_policy_satisfies_policy_protocol(self, policy: MctsPolicy) -> None:
        assert isinstance(policy, Policy)


class TestSelectAction:
    def test_returns_action_and_visits(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        chosen, visits = policy.select_action(state, actions)

        assert chosen in actions
        assert isinstance(visits, MctsVisits)
        assert sum(visits.counts.values()) == 20
        assert set(visits.counts.keys()) == {0, 1, 2}

    def test_simulations_kwarg_overrides_default(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        _, visits = policy.select_action(state, actions, simulations=5)

        assert visits is not None
        assert sum(visits.counts.values()) == 5

    def test_empty_legal_actions_raises(
        self,
        policy: MctsPolicy,
        schema: EncodingSchema,
    ) -> None:
        state = _build_state(schema)
        with pytest.raises(IllegalActionError):
            policy.select_action(state, [])

    def test_missing_active_handle_raises(
        self,
        policy: MctsPolicy,
        schema: EncodingSchema,
    ) -> None:
        state = _build_state(schema)
        actions = _build_actions(schema)
        with pytest.raises(RuntimeError, match="set_active_handle"):
            policy.select_action(state, actions)

    def test_chooses_action_with_highest_visit_count(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        chosen, visits = policy.select_action(state, actions)
        assert visits is not None

        best_index = max(visits.counts, key=lambda i: visits.counts[i])
        assert chosen == actions[best_index]


class TestEngineInteraction:
    def test_takes_one_root_snapshot_per_select_action(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        snapshots_before = stub_engine.snapshot_calls
        policy.select_action(state, actions, simulations=5)
        snapshots_after = stub_engine.snapshot_calls

        new_snapshots = snapshots_after - snapshots_before
        assert new_snapshots == 1 + 5

    def test_uses_one_restore_per_simulation(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        restores_before = stub_engine.restore_calls
        n = 30
        policy.select_action(state, actions, simulations=n)

        new_restores = stub_engine.restore_calls - restores_before
        assert new_restores <= 2 * n

    def test_invalid_engine_type_raises(
        self,
        network: PolicyValueNet,
    ) -> None:
        with pytest.raises(TypeError, match="IExpandEngine"):
            MctsPolicy(network, engine=object(), device="cpu")  # type: ignore[arg-type]

    def test_invalid_simulations_raises(
        self,
        network: PolicyValueNet,
        stub_engine: StubReplayEngine,
    ) -> None:
        with pytest.raises(ValueError, match="simulations must be non-negative"):
            MctsPolicy(network, engine=stub_engine, simulations=-1, device="cpu")


class TestBatchSize:
    def test_invalid_batch_size_raises(
        self,
        network: PolicyValueNet,
        stub_engine: StubReplayEngine,
    ) -> None:
        with pytest.raises(ValueError, match="batch_size"):
            MctsPolicy(network, engine=stub_engine, batch_size=0, device="cpu")

    def test_batch_size_one_default_unchanged(
        self,
        policy: MctsPolicy,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        stub_engine.seed("game-1", schema)
        policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        chosen, visits = policy.select_action(state, actions)

        assert chosen in actions
        assert visits is not None
        assert sum(visits.counts.values()) == 20

    def test_batched_select_action_returns_action_and_visits(
        self,
        network: PolicyValueNet,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        batched_policy = MctsPolicy(
            network,
            engine=stub_engine,
            simulations=24,
            c_puct=1.0,
            device="cpu",
            batch_size=8,
        )
        stub_engine.seed("game-1", schema)
        batched_policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        chosen, visits = batched_policy.select_action(state, actions)

        assert chosen in actions
        assert isinstance(visits, MctsVisits)
        assert sum(visits.counts.values()) == 24
        assert set(visits.counts.keys()) == {0, 1, 2}

    def test_batched_uses_one_root_snapshot_per_call(
        self,
        network: PolicyValueNet,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        batched_policy = MctsPolicy(
            network,
            engine=stub_engine,
            simulations=16,
            c_puct=1.0,
            device="cpu",
            batch_size=8,
        )
        stub_engine.seed("game-1", schema)
        batched_policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        snapshots_before = stub_engine.snapshot_calls
        batched_policy.select_action(state, actions)
        snapshots_after = stub_engine.snapshot_calls

        new_snapshots = snapshots_after - snapshots_before
        assert new_snapshots >= 1
        assert new_snapshots <= 1 + 16

    def test_batched_preserves_two_n_restore_budget(
        self,
        network: PolicyValueNet,
        stub_engine: StubReplayEngine,
        schema: EncodingSchema,
    ) -> None:
        batched_policy = MctsPolicy(
            network,
            engine=stub_engine,
            simulations=32,
            c_puct=1.0,
            device="cpu",
            batch_size=8,
        )
        stub_engine.seed("game-1", schema)
        batched_policy.set_active_handle("game-1")
        state = _build_state(schema)
        actions = _build_actions(schema)

        restores_before = stub_engine.restore_calls
        n = 32
        batched_policy.select_action(state, actions, simulations=n)
        new_restores = stub_engine.restore_calls - restores_before
        assert new_restores <= 2 * n
