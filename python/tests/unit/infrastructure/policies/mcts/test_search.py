from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from helperbot.infrastructure.policies.mcts import (
    ExpandFn,
    Node,
    materialize_root,
    run_simulations,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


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


def _make_constant_terminal_expand(leaf_values: Sequence[float]) -> ExpandFn:
    def expand(parent: Node, child_index: int, hint_blob: bytes | None) -> None:
        del hint_blob
        child = parent.children[child_index]
        child.is_terminal = True
        child.terminal_value = float(leaf_values[child_index])
        child.legal_actions = ()
        child.snapshot_blob = b"leaf"
        child.materialized = True

    return expand


def test_run_simulations_converges_to_better_arm() -> None:
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations(
        root,
        n=200,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=1.0,
    )

    assert sum(visits.values()) == 200
    assert visits[0] > visits[1]
    assert visits[0] >= 5 * visits[1]


def test_run_simulations_converges_with_minimum_simulations() -> None:
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations(
        root,
        n=100,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=1.0,
    )

    assert max(visits, key=lambda i: visits[i]) == 0


def test_c_puct_is_configurable() -> None:
    root_low, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    root_high, _ = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits_low = run_simulations(
        root_low,
        n=100,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=0.1,
    )
    visits_high = run_simulations(
        root_high,
        n=100,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=10.0,
    )

    assert visits_low[0] >= visits_high[0]
    assert visits_high[1] > visits_low[1]


def test_run_simulations_rejects_unmaterialized_root() -> None:
    root = Node()
    expand = _make_constant_terminal_expand([0.0])
    with pytest.raises(ValueError, match="materialized"):
        run_simulations(
            root,
            n=1,
            prior_fn=_uniform_priors,
            value_fn=_zero_value,
            expand_fn=expand,
        )


def test_run_simulations_returns_empty_for_zero_simulations() -> None:
    root, leaf_values = _make_two_arm_root(left_value=1.0, right_value=-1.0)
    expand = _make_constant_terminal_expand(leaf_values)

    visits = run_simulations(
        root,
        n=0,
        prior_fn=_uniform_priors,
        value_fn=_zero_value,
        expand_fn=expand,
        c_puct=1.0,
    )

    assert sum(visits.values()) == 0


def test_run_simulations_handles_non_terminal_leaves_via_value_fn() -> None:
    root = Node()
    materialize_root(
        root,
        legal_actions=(
            {"kind": "stub", "arm": "left"},
            {"kind": "stub", "arm": "right"},
        ),
        snapshot_blob=b"root",
    )

    leaf_values = {"left": 0.9, "right": -0.9}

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

    def value_fn(node: Node) -> float:
        action = node.legal_actions[0]
        arm = action["arm"]
        return leaf_values[arm]

    visits = run_simulations(
        root,
        n=100,
        prior_fn=_uniform_priors,
        value_fn=value_fn,
        expand_fn=expand,
        c_puct=1.0,
    )

    assert visits[0] > visits[1]
