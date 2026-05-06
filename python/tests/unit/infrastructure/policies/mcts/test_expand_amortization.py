from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)
from helperbot.infrastructure.policies.mcts import (
    STRATEGY,
    Node,
    make_replay_expand_fn,
    materialize_root,
    run_simulations,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence


class CountingStubEngine:
    def __init__(self, branching: int = 3, depth_limit: int = 8) -> None:
        self.branching = branching
        self.depth_limit = depth_limit
        self.restore_calls = 0
        self.snapshot_calls = 0
        self.apply_calls = 0
        self.close_calls = 0
        self._handles: dict[str, tuple[int, ...]] = {}

    def seed_initial_handle(self, handle: str = "root-handle") -> tuple[StateView, bytes]:
        self._handles[handle] = ()
        view = self._make_view(handle, ())
        blob = self.snapshot(handle)
        return view, blob

    def restore(
        self,
        blob: bytes,
        *,
        new_handle: GameHandle | None = None,
    ) -> StateView:
        self.restore_calls += 1
        path = tuple(json.loads(blob.decode("utf-8"))["path"])
        handle = new_handle if new_handle is not None else f"r{self.restore_calls}"
        self._handles[handle] = path
        return self._make_view(handle, path)

    def apply_action(
        self,
        handle: GameHandle,
        action: Mapping[str, Any],
    ) -> StateView:
        self.apply_calls += 1
        index = int(action["action_index"])
        path = self._handles[handle] + (index,)
        self._handles[handle] = path
        return self._make_view(handle, path)

    def snapshot(self, handle: GameHandle) -> bytes:
        self.snapshot_calls += 1
        path = self._handles[handle]
        return json.dumps({"path": list(path)}).encode("utf-8")

    def close(self, handle: GameHandle) -> None:
        self.close_calls += 1
        self._handles.pop(handle, None)

    def _make_view(self, handle: GameHandle, path: tuple[int, ...]) -> StateView:
        is_terminal = len(path) >= self.depth_limit
        legal: tuple[Mapping[str, Any], ...]
        terminal: Terminal | None
        if is_terminal:
            legal = ()
            terminal = Terminal(winner="player1", reason="depth-limit")
        else:
            legal = tuple({"kind": "stub", "action_index": i} for i in range(self.branching))
            terminal = None
        return StateView(
            game_id=handle,
            state={"path": list(path)},
            legal_actions=legal,
            terminal=terminal,
        )


def _uniform_priors(node: Node) -> Sequence[float]:
    n = len(node.legal_actions)
    if n == 0:
        return ()
    return [1.0 / n] * n


def _zero_value(_: Node) -> float:
    return 0.0


def test_strategy_constant_is_tree_reuse_with_cached_snapshots() -> None:
    assert STRATEGY == "tree-reuse-with-cached-snapshots"


def test_replay_expand_fn_stays_within_two_n_restore_budget() -> None:
    engine = CountingStubEngine(branching=3, depth_limit=8)
    _, root_blob = engine.seed_initial_handle()

    root = Node()
    materialize_root(
        root,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(3)),
        snapshot_blob=root_blob,
    )

    expand_fn = make_replay_expand_fn(engine)

    n = 100
    run_simulations(
        root,
        n=n,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand_fn,
        c_puct=1.0,
    )

    assert engine.restore_calls <= 2 * n, (
        f"strategy {STRATEGY!r} exceeded ≤ 2N restore-call budget: "
        f"{engine.restore_calls} restores for N={n}"
    )


def test_replay_expand_fn_uses_one_restore_per_materialization() -> None:
    engine = CountingStubEngine(branching=3, depth_limit=8)
    _, root_blob = engine.seed_initial_handle()

    root = Node()
    materialize_root(
        root,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(3)),
        snapshot_blob=root_blob,
    )

    expand_fn = make_replay_expand_fn(engine)

    n = 50
    run_simulations(
        root,
        n=n,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand_fn,
        c_puct=1.0,
    )

    materialized = _count_materialized_descendants(root)
    assert engine.restore_calls == materialized
    assert engine.close_calls == materialized


def test_replay_expand_fn_caches_child_snapshot_on_node() -> None:
    engine = CountingStubEngine(branching=2, depth_limit=8)
    _, root_blob = engine.seed_initial_handle()

    root = Node()
    materialize_root(
        root,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(2)),
        snapshot_blob=root_blob,
    )

    expand_fn = make_replay_expand_fn(engine)

    run_simulations(
        root,
        n=20,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand_fn,
        c_puct=1.0,
    )

    for child in root.children:
        if child.materialized and not child.is_terminal:
            assert child.snapshot_blob is not None
            assert child.snapshot_blob != root_blob


def test_replay_expand_fn_reuses_hint_blob_without_apply() -> None:
    engine = CountingStubEngine(branching=2, depth_limit=8)
    _, root_blob = engine.seed_initial_handle()

    root = Node()
    materialize_root(
        root,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(2)),
        snapshot_blob=root_blob,
    )
    expand_fn = make_replay_expand_fn(engine)
    expand_fn  # noqa: B018

    pre_blob = json.dumps({"path": [1]}).encode("utf-8")
    parent = Node()
    materialize_root(
        parent,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(2)),
        snapshot_blob=root_blob,
    )
    parent.expanded = True
    child = Node(prior=0.5, snapshot_blob=pre_blob)
    parent.children = (child, Node(prior=0.5))

    apply_calls_before = engine.apply_calls
    snapshot_calls_before = engine.snapshot_calls
    expand_fn(parent, 0, pre_blob)

    assert engine.apply_calls == apply_calls_before
    assert engine.snapshot_calls == snapshot_calls_before
    assert child.materialized is True
    assert child.snapshot_blob == pre_blob


def _count_materialized_descendants(node: Node) -> int:
    total = 0
    for child in node.children:
        if child.materialized:
            total += 1
            total += _count_materialized_descendants(child)
    return total
