from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from helperbot.application.ports.replay_store import ReplayId
from helperbot.application.usecases.replay_game import ReplaySession, replay_game
from helperbot.domain.action import action_to_wire
from helperbot.infrastructure.adapters.jsonl_replay_store import JsonlReplayStore

if TYPE_CHECKING:
    from collections.abc import Sequence

    from helperbot.domain.episode import EpisodeStep


_DEFAULT_REPLAYS_DIR = Path("replays")
_INTERACTIVE_HELP = "[n] next  [p] prev  [q] quit"


def run(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="helperbot replay",
        description="Step through a recorded game.",
    )
    parser.add_argument("game_id", help="Replay id (filename stem under the replays directory).")
    parser.add_argument(
        "--replays-dir",
        type=Path,
        default=_DEFAULT_REPLAYS_DIR,
        help="Directory containing <game-id>.jsonl replay files (default: ./replays).",
    )
    parser.add_argument(
        "--no-interactive",
        action="store_true",
        help="Print every step to stdout and exit (no keystroke loop).",
    )

    args = parser.parse_args(argv)
    return _run_with_streams(
        game_id=args.game_id,
        replays_dir=args.replays_dir,
        non_interactive=args.no_interactive,
        stdout=sys.stdout,
        stderr=sys.stderr,
        stdin=sys.stdin,
    )


def _run_with_streams(
    *,
    game_id: str,
    replays_dir: Path,
    non_interactive: bool,
    stdout: TextIO,
    stderr: TextIO,
    stdin: TextIO,
) -> int:
    if not replays_dir.exists() or not replays_dir.is_dir():
        stderr.write(f"error: replays directory not found: {replays_dir}\n")
        return 2

    store = JsonlReplayStore(root=replays_dir)
    try:
        session = replay_game(store=store, replay_id=ReplayId(game_id))
    except FileNotFoundError:
        stderr.write(f"error: replay '{game_id}' not found in {replays_dir}\n")
        return 2
    except ValueError as exc:
        stderr.write(f"error: {exc}\n")
        return 2

    _write_header(session, stdout)

    if non_interactive:
        for index, step in enumerate(session):
            _write_step(step=step, index=index, total=len(session), stream=stdout)
        return 0

    return _interactive_loop(session=session, stdout=stdout, stdin=stdin)


def _interactive_loop(*, session: ReplaySession, stdout: TextIO, stdin: TextIO) -> int:
    total = len(session)
    if total == 0:
        stdout.write("(empty episode)\n")
        return 0

    cursor = 0
    while True:
        _write_step(step=session.episode.steps[cursor], index=cursor, total=total, stream=stdout)
        stdout.write(f"{_INTERACTIVE_HELP}\n> ")
        stdout.flush()

        line = stdin.readline()
        if not line:
            return 0

        command = line.strip().lower()
        if command in ("q", "quit", "exit"):
            return 0
        if command in ("n", "next", ""):
            cursor = min(cursor + 1, total - 1)
            continue
        if command in ("p", "prev", "previous"):
            cursor = max(cursor - 1, 0)
            continue
        stdout.write(f"unknown command: {command!r}\n")


def _write_header(session: ReplaySession, stream: TextIO) -> None:
    stream.write(f"=== replay {session.game_id} ===\n")
    stream.write(f"outcome: {session.episode.outcome.value}\n")
    stream.write(f"steps: {len(session)}\n")


def _write_step(*, step: EpisodeStep, index: int, total: int, stream: TextIO) -> None:
    stream.write(f"\n--- step {index + 1}/{total} ---\n")
    stream.write(f"state_hash: {step.state.content_hash[:16]}...\n")
    if step.mcts_visits:
        rendered = json.dumps(dict(step.mcts_visits), sort_keys=True)
        stream.write(f"mcts_visits: {rendered}\n")
    if step.action is not None:
        wire = action_to_wire(step.action)
        stream.write(f"action: {json.dumps(wire, sort_keys=True)}\n")
    else:
        stream.write("action: <terminal>\n")
    stream.write(f"reward: {float(step.reward)}\n")
