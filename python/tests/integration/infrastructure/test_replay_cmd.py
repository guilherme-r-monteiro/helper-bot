from __future__ import annotations

import io
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

from helperbot.application.usecases.replay_game import ReplaySession, replay_game
from helperbot.domain.action import Action, ActionKind
from helperbot.domain.episode import Episode, EpisodeStep, Reward
from helperbot.domain.outcome import Outcome
from helperbot.domain.state import GameState
from helperbot.infrastructure.adapters.jsonl_replay_store import JsonlReplayStore
from helperbot.infrastructure.cli.replay_cmd import _run_with_streams, run

if TYPE_CHECKING:
    from pathlib import Path

    from helperbot.application.ports.replay_store import ReplayId


def _two_step_episode() -> Episode:
    step_one = EpisodeStep(
        state=GameState(engine_view={"turn": 1}),
        mcts_visits={"a": 4, "b": 2},
        action=Action(kind=ActionKind.MENU_BUTTON, payload={"button": "end-turn"}),
        reward=Reward(0.0),
    )
    step_two = EpisodeStep(
        state=GameState(engine_view={"turn": 2}),
        mcts_visits={},
        action=None,
        reward=Reward(1.0),
    )
    return Episode(steps=(step_one, step_two), outcome=Outcome.WINNER)


def _seed_replay(tmp_path: Path) -> ReplayId:
    store = JsonlReplayStore(root=tmp_path)
    return store.write(_two_step_episode())


def test_replay_game_use_case_returns_iterable_session(tmp_path: Path) -> None:
    replay_id = _seed_replay(tmp_path)
    store = JsonlReplayStore(root=tmp_path)

    session = replay_game(store=store, replay_id=replay_id)

    assert isinstance(session, ReplaySession)
    assert len(session) == 2
    assert tuple(session) == session.episode.steps


def test_replay_session_rejects_non_episode() -> None:
    with pytest.raises(TypeError, match="Episode"):
        ReplaySession(game_id="x", episode="not-an-episode")  # type: ignore[arg-type]


def test_non_interactive_prints_every_step(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    replay_id = _seed_replay(tmp_path)

    exit_code = run([str(replay_id), "--no-interactive", "--replays-dir", str(tmp_path)])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert f"=== replay {replay_id} ===" in captured.out
    assert "outcome: winner" in captured.out
    assert "step 1/2" in captured.out
    assert "step 2/2" in captured.out
    assert "mcts_visits:" in captured.out
    assert "action: <terminal>" in captured.out


def test_missing_replay_returns_exit_code_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = run(["does-not-exist", "--no-interactive", "--replays-dir", str(tmp_path)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "not found" in captured.err


def test_missing_replays_dir_returns_exit_code_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "no-such-dir"

    exit_code = run(["abc", "--no-interactive", "--replays-dir", str(missing)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "replays directory not found" in captured.err


def test_invalid_replay_id_returns_exit_code_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code = run(["bad/id", "--no-interactive", "--replays-dir", str(tmp_path)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert "invalid replay_id" in captured.err


def test_interactive_loop_advances_and_quits(tmp_path: Path) -> None:
    replay_id = _seed_replay(tmp_path)
    stdin = io.StringIO("n\nq\n")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        game_id=str(replay_id),
        replays_dir=tmp_path,
        non_interactive=False,
        stdout=stdout,
        stderr=stderr,
        stdin=stdin,
    )

    output = stdout.getvalue()
    assert exit_code == 0
    assert "step 1/2" in output
    assert "step 2/2" in output
    assert "[n] next" in output


def test_interactive_loop_handles_prev_and_unknown(tmp_path: Path) -> None:
    replay_id = _seed_replay(tmp_path)
    stdin = io.StringIO("p\nbogus\nq\n")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        game_id=str(replay_id),
        replays_dir=tmp_path,
        non_interactive=False,
        stdout=stdout,
        stderr=stderr,
        stdin=stdin,
    )

    output = stdout.getvalue()
    assert exit_code == 0
    assert "unknown command" in output


def test_interactive_loop_eof_exits_cleanly(tmp_path: Path) -> None:
    replay_id = _seed_replay(tmp_path)
    stdin = io.StringIO("")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        game_id=str(replay_id),
        replays_dir=tmp_path,
        non_interactive=False,
        stdout=stdout,
        stderr=stderr,
        stdin=stdin,
    )

    assert exit_code == 0


def test_interactive_loop_empty_episode(tmp_path: Path) -> None:
    store = JsonlReplayStore(root=tmp_path)
    replay_id = store.write(Episode(steps=(), outcome=Outcome.WINNER))
    stdin = io.StringIO("")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        game_id=str(replay_id),
        replays_dir=tmp_path,
        non_interactive=False,
        stdout=stdout,
        stderr=stderr,
        stdin=stdin,
    )

    assert exit_code == 0
    assert "(empty episode)" in stdout.getvalue()


def test_main_dispatches_replay_subcommand(tmp_path: Path) -> None:
    replay_id = _seed_replay(tmp_path)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "helperbot",
            "replay",
            str(replay_id),
            "--no-interactive",
            "--replays-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert f"=== replay {replay_id} ===" in proc.stdout
