from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from tests.integration.infrastructure._helpers import pick_random_action

REPO_ROOT = Path(__file__).resolve().parents[3]
BRIDGE_SCRIPT = REPO_ROOT / "node" / "src" / "bridge" / "engine-bridge.js"
DECK_FIXTURES_DIR = REPO_ROOT / "node" / "test" / "e2e" / "_fixtures"
ARTIFACT_PATH = (
    REPO_ROOT / "python" / "tests" / "integration" / "_artifacts" / "blob-ipc-profile.json"
)

DEFAULT_DEPTHS = (0, 50, 100, 200, 300)
DEFAULT_TRIALS = 20
DEFAULT_SEED = 137


def _load_deck(name: str) -> list[str]:
    raw = json.loads((DECK_FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return [str(card_id) for card_id in raw]


def _percentile(samples: list[float], p: float) -> float:
    if not samples:
        return float("nan")
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, int(len(ordered) * p))
    return ordered[idx]


def _drive_to_depth(
    engine: HeadlessEngineAdapter,
    deck_a: list[str],
    deck_b: list[str],
    *,
    seed: int,
    depth: int,
    handle: str,
) -> bool:
    started = engine.start_game(deck_a, deck_b, seed=seed, game_id=handle)
    rng = random.Random(seed * 31 + 7)
    legal = list(started.legal_actions)
    for _ in range(depth):
        if not legal:
            return False
        action = pick_random_action(legal, rng)
        view = engine.apply_action(handle, action)
        if view.terminal is not None:
            return False
        legal = list(view.legal_actions)
    return bool(legal)


def _profile_depth(
    engine: HeadlessEngineAdapter,
    deck_a: list[str],
    deck_b: list[str],
    *,
    depth: int,
    trials: int,
    seed: int,
) -> dict[str, Any]:
    source_handle = f"profile-source-d{depth}"
    reached = _drive_to_depth(
        engine, deck_a, deck_b, seed=seed + depth, depth=depth, handle=source_handle
    )
    if not reached:
        engine.close(source_handle)
        return {
            "depth": depth,
            "skipped": True,
            "reason": "game terminated or no legal actions before reaching target depth",
        }

    parent_blob = engine.snapshot(source_handle)
    parent_blob_bytes = len(parent_blob)
    parent_blob_decoded = json.loads(parent_blob.decode("utf-8"))
    parent_node_count = (
        len(parent_blob_decoded.get("nodes", {})) if isinstance(parent_blob_decoded, dict) else 0
    )

    parent_view = engine.restore(parent_blob, new_handle=f"profile-parent-d{depth}")
    parent_legal = list(parent_view.legal_actions)
    engine.discard_search_handle(parent_view.game_id)
    if not parent_legal:
        engine.close(source_handle)
        return {
            "depth": depth,
            "skipped": True,
            "reason": "no legal actions at depth after restore",
        }

    rng = random.Random(seed * 17 + depth)
    restore_samples_ms: list[float] = []
    apply_samples_ms: list[float] = []
    snapshot_samples_ms: list[float] = []
    close_samples_ms: list[float] = []
    roundtrip_samples_ms: list[float] = []
    child_blob_bytes_samples: list[int] = []

    for trial in range(trials):
        action = pick_random_action(parent_legal, rng)
        handle = f"profile-expand-d{depth}-t{trial}"

        t_rt_start = time.perf_counter()

        t0 = time.perf_counter()
        engine.restore(parent_blob, new_handle=handle)
        t1 = time.perf_counter()
        restore_samples_ms.append((t1 - t0) * 1000.0)

        t2 = time.perf_counter()
        view = engine.apply_action(handle, action)
        t3 = time.perf_counter()
        apply_samples_ms.append((t3 - t2) * 1000.0)

        terminal = view.terminal is not None

        t4 = time.perf_counter()
        if not terminal:
            child_blob = engine.snapshot(handle)
            child_blob_bytes_samples.append(len(child_blob))
        else:
            child_blob_bytes_samples.append(0)
        t5 = time.perf_counter()
        snapshot_samples_ms.append((t5 - t4) * 1000.0)

        t6 = time.perf_counter()
        engine.discard_search_handle(handle)
        t7 = time.perf_counter()
        close_samples_ms.append((t7 - t6) * 1000.0)

        t_rt_end = time.perf_counter()
        roundtrip_samples_ms.append((t_rt_end - t_rt_start) * 1000.0)

    engine.close(source_handle)

    return {
        "depth": depth,
        "skipped": False,
        "n_samples": len(roundtrip_samples_ms),
        "parent_blob_bytes": parent_blob_bytes,
        "parent_node_count": parent_node_count,
        "child_blob_bytes_p50": _percentile([float(x) for x in child_blob_bytes_samples], 0.5),
        "child_blob_bytes_p99": _percentile([float(x) for x in child_blob_bytes_samples], 0.99),
        "restore_p50_ms": _percentile(restore_samples_ms, 0.5),
        "restore_p99_ms": _percentile(restore_samples_ms, 0.99),
        "apply_p50_ms": _percentile(apply_samples_ms, 0.5),
        "apply_p99_ms": _percentile(apply_samples_ms, 0.99),
        "snapshot_p50_ms": _percentile(snapshot_samples_ms, 0.5),
        "snapshot_p99_ms": _percentile(snapshot_samples_ms, 0.99),
        "close_p50_ms": _percentile(close_samples_ms, 0.5),
        "close_p99_ms": _percentile(close_samples_ms, 0.99),
        "roundtrip_p50_ms": _percentile(roundtrip_samples_ms, 0.5),
        "roundtrip_p99_ms": _percentile(roundtrip_samples_ms, 0.99),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--depths",
        type=int,
        nargs="+",
        default=list(DEFAULT_DEPTHS),
        help=f"Action depths to probe (default: {list(DEFAULT_DEPTHS)})",
    )
    parser.add_argument(
        "--trials",
        type=int,
        default=DEFAULT_TRIALS,
        help=f"Trials per depth (default: {DEFAULT_TRIALS})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help=f"Base RNG seed (default: {DEFAULT_SEED})",
    )
    parser.add_argument(
        "--snapshot-mode",
        choices=("blob", "handle"),
        default="blob",
        help="Adapter snapshot mode under test (default: blob)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ARTIFACT_PATH,
        help=f"Output artifact path (default: {ARTIFACT_PATH})",
    )
    args = parser.parse_args(argv)

    if not BRIDGE_SCRIPT.exists():
        print(f"bridge script not found: {BRIDGE_SCRIPT}", file=sys.stderr)
        return 2

    node_path = shutil.which("node")
    if node_path is None:
        print("node executable not in PATH", file=sys.stderr)
        return 2

    deck_a = _load_deck("deck-a.json")
    deck_b = _load_deck("deck-b.json")

    engine = HeadlessEngineAdapter(
        node_executable_path=node_path,
        bridge_script_path=str(BRIDGE_SCRIPT),
        snapshot_mode=args.snapshot_mode,
    )

    results: list[dict[str, Any]] = []
    started_at = time.time()
    try:
        with engine:
            for depth in args.depths:
                print(f"profiling depth={depth} ...", flush=True)
                row = _profile_depth(
                    engine,
                    deck_a,
                    deck_b,
                    depth=depth,
                    trials=args.trials,
                    seed=args.seed,
                )
                results.append(row)
                if row.get("skipped"):
                    print(f"  depth={depth}: skipped ({row.get('reason')})", flush=True)
                else:
                    print(
                        f"  depth={depth}: roundtrip p50={row['roundtrip_p50_ms']:.1f}ms "
                        f"p99={row['roundtrip_p99_ms']:.1f}ms; "
                        f"parent_blob={row['parent_blob_bytes'] / 1024:.0f}KB",
                        flush=True,
                    )
    finally:
        engine.shutdown()

    artifact: dict[str, Any] = {
        "schema": 1,
        "snapshot_mode": args.snapshot_mode,
        "depths": list(args.depths),
        "trials_per_depth": args.trials,
        "seed": args.seed,
        "started_at_unix": started_at,
        "finished_at_unix": time.time(),
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(artifact, indent=2, sort_keys=True))
    print(f"wrote artifact: {args.out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
