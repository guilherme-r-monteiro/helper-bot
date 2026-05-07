from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ._node import Node

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

type PriorFn = Callable[[Node], Sequence[float]]
type ValueFn = Callable[[Node], float]
type ExpandFnLike = Callable[[Node, int, bytes | None], None]
type BatchedEvalFn = Callable[[Sequence[Node]], Sequence[tuple[Sequence[float], float]]]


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


def run_simulations_batched(
    root: Node,
    n: int,
    *,
    batch_size: int,
    batched_eval_fn: BatchedEvalFn,
    expand_fn: ExpandFnLike,
    c_puct: float = _DEFAULT_C_PUCT,
) -> dict[int, int]:
    if n < 0:
        raise ValueError("n must be non-negative")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if not root.materialized:
        raise ValueError("root must be materialized before running simulations")

    if not root.is_terminal and not root.expanded:
        results = batched_eval_fn([root])
        priors, _ = results[0]
        _expand_with_priors(root, priors)

    remaining = n
    while remaining > 0:
        k = min(batch_size, remaining)
        paths: list[list[Node]] = []
        terminal_values: list[float | None] = []
        leaves_needing_eval: list[Node] = []
        for _ in range(k):
            path = _select_and_materialize_with_virtual_loss(
                root,
                expand_fn=expand_fn,
                c_puct=c_puct,
            )
            paths.append(path)
            leaf = path[-1]
            if leaf.is_terminal:
                terminal_values.append(
                    leaf.terminal_value if leaf.terminal_value is not None else 0.0,
                )
            else:
                terminal_values.append(None)
                leaves_needing_eval.append(leaf)

        eval_results = batched_eval_fn(leaves_needing_eval) if leaves_needing_eval else ()
        eval_iter = iter(eval_results)
        for path, terminal_value in zip(paths, terminal_values, strict=True):
            leaf = path[-1]
            if leaf.is_terminal:
                value = terminal_value if terminal_value is not None else 0.0
            else:
                priors, value = next(eval_iter)
                if not leaf.expanded:
                    _expand_with_priors(leaf, priors)
            _backup_with_virtual_loss(path, value)
        remaining -= k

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


def _select_and_materialize_with_virtual_loss(
    root: Node,
    *,
    expand_fn: ExpandFnLike,
    c_puct: float,
) -> list[Node]:
    path: list[Node] = [root]
    node = root
    while not node.is_terminal and node.expanded and node.children:
        action_index = _puct_select_virtual_loss(node, c_puct)
        child = node.children[action_index]
        if not child.materialized:
            expand_fn(node, action_index, child.snapshot_blob)
            if not child.materialized:
                raise RuntimeError("expand_fn did not materialize the child node")
        child.virtual_loss += 1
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


def _puct_select_virtual_loss(node: Node, c_puct: float) -> int:
    sqrt_total = math.sqrt(max(node.visit_count, 1))
    best_index = 0
    best_score = -math.inf
    for index, child in enumerate(node.children):
        u = c_puct * child.prior * sqrt_total / (1 + child.effective_visits)
        score = child.q_value_with_virtual_loss + u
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


def _backup_with_virtual_loss(path: list[Node], value: float) -> None:
    if not path:
        return
    root = path[0]
    root.visit_count += 1
    root.total_value += value
    for node in path[1:]:
        node.virtual_loss -= 1
        node.visit_count += 1
        node.total_value += value
