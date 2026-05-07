from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from helperbot.application.ports.game_engine import (
    GameHandle,
    StateView,
    Terminal,
)
from helperbot.infrastructure.policies.mcts import (
    Node,
    make_replay_expand_fn,
    materialize_root,
    run_simulations,
    run_simulations_batched,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence


def _uniform_priors(node: Node) -> Sequence[float]:
    n = len(node.legal_actions)
    if n == 0:
        return ()
    return [1.0 / n] * n


def _zero_value(_: Node) -> float:
    return 0.0


def _make_two_arm_root(left_value: float, right_value: float) -> tuple[Node, list[float]]:
    root = Node()
    materialize_root(
        root,
        legal_actions=(
            {"kind": "stub", "arm": "left"},
            {"kind": "stub", "arm": "right"},
        ),
        snapshot_blob=b"root",
    )
    leaf_values = [left_value, right_value]
    return root, leaf_values


def _make_constant_terminal_expand(
    leaf_values: Sequence[float],
) -> Callable[[Node, int, bytes | None], None]:
    def expand(parent: Node, child_index: int, hint_blob: bytes | None) -> None:
        del hint_blob
        child = parent.children[child_index]
        child.is_terminal = True
        child.terminal_value = float(leaf_values[child_index])
        child.legal_actions = ()
        child.snapshot_blob = b"leaf"
        child.materialized = True

    return expand


def _wrap_single_eval(
    prior_fn: Callable[[Node], Sequence[float]],
    value_fn: Callable[[Node], float],
) -> Callable[[Sequence[Node]], Sequence[tuple[Sequence[float], float]]]:
    def batched(nodes: Sequence[Node]) -> Sequence[tuple[Sequence[float], float]]:
        return [(prior_fn(n), value_fn(n)) for n in nodes]

    return batched


def _walk_nodes(root: Node) -> Iterator[Node]:
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(node.children)


def test_batched_k1_byte_equivalent_to_run_simulations() -> None:
    n = 50
    root_a, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    root_b, _ = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand_a = _make_constant_terminal_expand(leaf_values)
    expand_b = _make_constant_terminal_expand(leaf_values)

    visits_single = run_simulations(
        root_a,
        n=n,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand_a,
        c_puct=1.0,
    )

    visits_batched = run_simulations_batched(
        root_b,
        n=n,
        batch_size=1,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand_b,
        c_puct=1.0,
    )

    assert visits_single == visits_batched
    for node_single, node_batched in zip(
        _walk_nodes(root_a),
        _walk_nodes(root_b),
        strict=True,
    ):
        assert node_single.visit_count == node_batched.visit_count
        assert pytest.approx(node_single.total_value) == node_batched.total_value


def test_batched_k1_byte_equivalent_at_depth_with_value_fn() -> None:
    n = 100
    leaf_values = {"left": 0.9, "right": -0.9}

    def make_root() -> Node:
        root = Node()
        materialize_root(
            root,
            legal_actions=(
                {"kind": "stub", "arm": "left"},
                {"kind": "stub", "arm": "right"},
            ),
            snapshot_blob=b"root",
        )
        return root

    def make_expand() -> Callable[[Node, int, bytes | None], None]:
        def expand(parent: Node, child_index: int, hint_blob: bytes | None) -> None:
            del hint_blob
            child = parent.children[child_index]
            action = parent.legal_actions[child_index]
            arm = action["arm"]
            child.legal_actions = (
                {"kind": "stub", "arm": arm, "step": 1},
                {"kind": "stub", "arm": arm, "step": 2},
            )
            child.snapshot_blob = f"leaf-{arm}".encode()
            child.materialized = True

        return expand

    def value_fn(node: Node) -> float:
        action = node.legal_actions[0]
        arm = action["arm"]
        return leaf_values[arm]

    root_a = make_root()
    root_b = make_root()
    visits_single = run_simulations(
        root_a,
        n=n,
        prior_fn=_uniform_priors,
        value_fn=value_fn,
        expand_fn=make_expand(),
        c_puct=1.0,
    )
    visits_batched = run_simulations_batched(
        root_b,
        n=n,
        batch_size=1,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, value_fn),
        expand_fn=make_expand(),
        c_puct=1.0,
    )
    assert visits_single == visits_batched
    for node_single, node_batched in zip(
        _walk_nodes(root_a),
        _walk_nodes(root_b),
        strict=True,
    ):
        assert node_single.visit_count == node_batched.visit_count
        assert pytest.approx(node_single.total_value) == node_batched.total_value


def test_batched_k16_preserves_ranking_at_low_k_over_n_ratio() -> None:
    n = 400

    def make_root() -> Node:
        root = Node()
        materialize_root(
            root,
            legal_actions=tuple({"kind": "stub", "arm": str(i)} for i in range(4)),
            snapshot_blob=b"root",
        )
        return root

    leaf_values = [1.0, 0.5, -0.5, -1.0]
    expand = _make_constant_terminal_expand(leaf_values)
    expand_clone = _make_constant_terminal_expand(leaf_values)

    root_single = make_root()
    visits_single = run_simulations(
        root_single,
        n=n,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=1.0,
    )

    root_batched = make_root()
    visits_batched = run_simulations_batched(
        root_batched,
        n=n,
        batch_size=16,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand_clone,
        c_puct=1.0,
    )

    assert sum(visits_batched.values()) == n
    assert visits_batched[0] >= visits_batched[1] >= visits_batched[2] >= visits_batched[3]
    assert visits_single[0] >= visits_single[1] >= visits_single[2] >= visits_single[3]

    best_share_single = visits_single[0] / n
    best_share_batched = visits_batched[0] / n
    assert best_share_single >= 0.40
    assert best_share_batched >= 0.40
    assert abs(best_share_batched - best_share_single) <= 0.20


def test_batched_no_residual_virtual_loss_after_completion() -> None:
    n = 200
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    run_simulations_batched(
        root,
        n=n,
        batch_size=16,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand,
        c_puct=1.0,
    )

    for node in _walk_nodes(root):
        assert node.virtual_loss == 0, f"node has residual virtual_loss={node.virtual_loss}"


def test_batched_search_handles_zero_simulations() -> None:
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations_batched(
        root,
        n=0,
        batch_size=8,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand,
        c_puct=1.0,
    )

    assert sum(visits.values()) == 0
    for node in _walk_nodes(root):
        assert node.virtual_loss == 0
        assert node.visit_count == 0


def test_batched_search_rejects_invalid_batch_size() -> None:
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    with pytest.raises(ValueError, match="batch_size"):
        run_simulations_batched(
            root,
            n=10,
            batch_size=0,
            batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
            expand_fn=expand,
            c_puct=1.0,
        )


def test_batched_search_rejects_unmaterialized_root() -> None:
    root = Node()
    expand = _make_constant_terminal_expand([0.0])
    with pytest.raises(ValueError, match="materialized"):
        run_simulations_batched(
            root,
            n=1,
            batch_size=4,
            batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
            expand_fn=expand,
        )


class _CountingExpandEngine:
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


@pytest.mark.parametrize("batch_size", [1, 8, 16])
def test_batched_search_preserves_two_n_restore_budget(batch_size: int) -> None:
    engine = _CountingExpandEngine(branching=3, depth_limit=8)
    _, root_blob = engine.seed_initial_handle()

    root = Node()
    materialize_root(
        root,
        legal_actions=tuple({"kind": "stub", "action_index": i} for i in range(3)),
        snapshot_blob=root_blob,
    )

    expand_fn = make_replay_expand_fn(engine)

    n = 100
    run_simulations_batched(
        root,
        n=n,
        batch_size=batch_size,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand_fn,
        c_puct=1.0,
    )

    assert engine.restore_calls <= 2 * n, (
        f"batch_size={batch_size}: restore_calls={engine.restore_calls} > 2N={2 * n}"
    )


def test_batched_search_terminal_value_propagation() -> None:
    n = 80
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations_batched(
        root,
        n=n,
        batch_size=8,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand,
        c_puct=1.0,
    )

    assert sum(visits.values()) == n
    assert visits[0] > visits[1]
    assert root.children[0].terminal_value == 1.0
    assert root.children[1].terminal_value == -1.0
    assert pytest.approx(root.children[0].q_value) == 1.0
    assert pytest.approx(root.children[1].q_value) == -1.0


def test_batched_search_root_visit_count_matches_simulations_completed() -> None:
    n = 40
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    run_simulations_batched(
        root,
        n=n,
        batch_size=4,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand,
        c_puct=1.0,
    )

    assert root.visit_count == n


def test_batched_search_handles_uneven_final_batch() -> None:
    n = 23
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations_batched(
        root,
        n=n,
        batch_size=8,
        batched_eval_fn=_wrap_single_eval(_uniform_priors, _zero_value),
        expand_fn=expand,
        c_puct=1.0,
    )

    assert sum(visits.values()) == n
    for node in _walk_nodes(root):
        assert node.virtual_loss == 0
