from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ._node import Node

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

type PriorFn = Callable[[Node], Sequence[float]]
type ValueFn = Callable[[Node], float]
type ExpandFnLike = Callable[[Node, int, bytes | None], None]


_DEFAULT_C_PUCT = 1.0


def run_simulations(
    root: Node,
    n: int,
    *,
    prior_fn: PriorFn,
    value_fn: ValueFn,
    expand_fn: ExpandFnLike,
    c_puct: float = _DEFAULT_C_PUCT,
) -> dict[int, int]:
    if n < 0:
        raise ValueError("n must be non-negative")
    if not root.materialized:
        raise ValueError("root must be materialized before running simulations")

    if not root.is_terminal and not root.expanded:
        _expand_with_priors(root, prior_fn(root))

    for _ in range(n):
        path = _select_and_materialize(root, expand_fn=expand_fn, c_puct=c_puct)
        leaf = path[-1]
        if leaf.is_terminal:
            value = leaf.terminal_value if leaf.terminal_value is not None else 0.0
        else:
            if not leaf.expanded:
                _expand_with_priors(leaf, prior_fn(leaf))
            value = value_fn(leaf)
        _backup(path, value)

    return {index: child.visit_count for index, child in enumerate(root.children)}


def _select_and_materialize(
    root: Node,
    *,
    expand_fn: ExpandFnLike,
    c_puct: float,
) -> list[Node]:
    path: list[Node] = [root]
    node = root
    while not node.is_terminal and node.expanded and node.children:
        action_index = _puct_select(node, c_puct)
        child = node.children[action_index]
        if not child.materialized:
            expand_fn(node, action_index, child.snapshot_blob)
            if not child.materialized:
                raise RuntimeError("expand_fn did not materialize the child node")
        path.append(child)
        node = child
    return path


def _puct_select(node: Node, c_puct: float) -> int:
    sqrt_total = math.sqrt(max(node.visit_count, 1))
    best_index = 0
    best_score = -math.inf
    for index, child in enumerate(node.children):
        u = c_puct * child.prior * sqrt_total / (1 + child.visit_count)
        score = child.q_value + u
        if score > best_score:
            best_score = score
            best_index = index
    return best_index


def _expand_with_priors(node: Node, priors: Sequence[float]) -> None:
    if len(priors) != len(node.legal_actions):
        raise ValueError(
            f"prior_fn returned {len(priors)} priors but node has "
            f"{len(node.legal_actions)} legal actions",
        )
    node.children = tuple(Node(prior=float(p)) for p in priors)
    node.expanded = True


def _backup(path: list[Node], value: float) -> None:
    for node in path:
        node.visit_count += 1
        node.total_value += value
