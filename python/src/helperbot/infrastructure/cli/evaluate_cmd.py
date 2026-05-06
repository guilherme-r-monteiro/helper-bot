from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from helperbot.application.usecases.evaluate_bot import EvaluateBot
from helperbot.infrastructure.adapters.disk_evaluation_store import DiskEvaluationStore
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.cli._policy_registry import available_policy_ids, build_policy

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.application.ports.game_engine import IGameEngine
    from helperbot.domain.evaluation import EvaluationReport


_DEFAULT_OUTPUT_DIR = Path("evaluations")
_DEFAULT_BRIDGE_SCRIPT = Path("../node/src/bridge/engine-bridge.js")


def run(argv: Sequence[str]) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return _run_with_streams(
        player_a=args.player_a,
        player_b=args.player_b,
        n_games=args.games,
        seed=args.seed,
        deck_pool_path=args.deck_pool,
        output_dir=args.output_dir,
        eval_id=args.eval_id,
        node_executable=args.node,
        bridge_script=args.bridge_script,
        stdout=sys.stdout,
        stderr=sys.stderr,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="helperbot evaluate",
        description="Run an N-game matchup between two named policies.",
    )
    parser.add_argument(
        "--player-a",
        required=True,
        help=f"policy id (one of: {', '.join(available_policy_ids())})",
    )
    parser.add_argument(
        "--player-b",
        required=True,
        help=f"policy id (one of: {', '.join(available_policy_ids())})",
    )
    parser.add_argument("--games", type=int, required=True, help="number of games to play")
    parser.add_argument(
        "--seed",
        type=int,
        default=0,
        help="seed used to derive per-game seeds and policy RNGs (default: 0)",
    )
    parser.add_argument(
        "--deck-pool",
        type=Path,
        required=True,
        help="path to a JSON file containing a list of decks (each a list of card ids)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_DEFAULT_OUTPUT_DIR,
        help=f"root directory for evaluation reports (default: {_DEFAULT_OUTPUT_DIR})",
    )
    parser.add_argument(
        "--eval-id",
        default=None,
        help="evaluation directory name; defaults to a timestamped slug",
    )
    parser.add_argument(
        "--node",
        default=None,
        help="path to the node executable (default: PATH lookup)",
    )
    parser.add_argument(
        "--bridge-script",
        type=Path,
        default=_DEFAULT_BRIDGE_SCRIPT,
        help=f"path to engine-bridge.js (default: {_DEFAULT_BRIDGE_SCRIPT})",
    )
    return parser


def _run_with_streams(
    *,
    player_a: str,
    player_b: str,
    n_games: int,
    seed: int,
    deck_pool_path: Path,
    output_dir: Path,
    eval_id: str | None,
    node_executable: str | None,
    bridge_script: Path,
    stdout: TextIO,
    stderr: TextIO,
) -> int:
    try:
        policy_a = build_policy(player_a, seed=seed)
        policy_b = build_policy(player_b, seed=seed + 1)
    except ValueError as exc:
        stderr.write(f"error: {exc}\n")
        return 2

    try:
        deck_pool = _load_deck_pool(deck_pool_path)
    except (FileNotFoundError, ValueError) as exc:
        stderr.write(f"error: {exc}\n")
        return 2

    node_path = node_executable or shutil.which("node")
    if node_path is None:
        stderr.write("error: node executable not found in PATH\n")
        return 2
    if not bridge_script.exists():
        stderr.write(f"error: bridge script not found: {bridge_script}\n")
        return 2

    resolved_eval_id = eval_id or _timestamp_eval_id()
    store = DiskEvaluationStore(root=output_dir)

    adapter = HeadlessEngineAdapter(
        node_executable_path=node_path,
        bridge_script_path=str(bridge_script),
    )
    try:
        with adapter:
            report = _run_evaluation(
                engine=adapter,
                policy_a=policy_a,
                policy_b=policy_b,
                n_games=n_games,
                deck_pool=deck_pool,
                seed=seed,
            )
    finally:
        adapter.shutdown()

    artifacts = store.write(resolved_eval_id, report)
    _print_summary(report, artifacts.markdown_path, artifacts.json_path, stdout)
    return 0


def _run_evaluation(
    *,
    engine: IGameEngine,
    policy_a: object,
    policy_b: object,
    n_games: int,
    deck_pool: list[list[str]],
    seed: int,
) -> EvaluationReport:
    use_case = EvaluateBot(engine=engine)
    return use_case.execute(
        player_a=policy_a,  # type: ignore[arg-type]
        player_b=policy_b,  # type: ignore[arg-type]
        n_games=n_games,
        deck_pool=deck_pool,
        seed=seed,
    )


def _load_deck_pool(path: Path) -> list[list[str]]:
    if not path.exists():
        raise FileNotFoundError(f"deck-pool file not found: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"deck-pool file must be a non-empty JSON array: {path}")
    if all(isinstance(item, str) for item in raw):
        return [[str(card_id) for card_id in raw]]
    pool: list[list[str]] = []
    for index, deck in enumerate(raw):
        if not isinstance(deck, list) or not deck:
            raise ValueError(f"deck #{index} must be a non-empty array of card ids")
        pool.append([str(card_id) for card_id in deck])
    return pool


def _timestamp_eval_id() -> str:
    return f"eval-{int(time.time())}"


def _print_summary(
    report: EvaluationReport,
    markdown_path: Path,
    json_path: Path,
    stream: TextIO,
) -> None:
    stream.write(f"games: {report.n_games}\n")
    stream.write(f"wins_a: {report.wins_a}\n")
    stream.write(f"wins_b: {report.wins_b}\n")
    stream.write(f"draws: {report.draws}\n")
    stream.write(f"win_rate_a: {report.win_rate_a:.4f}\n")
    stream.write(f"ci_95: [{report.ci_95.lower:.4f}, {report.ci_95.upper:.4f}]\n")
    stream.write(f"avg_game_length: {report.avg_game_length:.1f}\n")
    stream.write(f"report.md: {markdown_path}\n")
    stream.write(f"report.json: {json_path}\n")
