from __future__ import annotations

import io
import json
import shutil
from typing import TYPE_CHECKING

import pytest

from helperbot.infrastructure.cli.evaluate_cmd import _run_with_streams, run

from .conftest import BRIDGE_SCRIPT, DECK_FIXTURES_DIR

if TYPE_CHECKING:
    from pathlib import Path


def _node_executable_or_skip() -> str:
    node_path = shutil.which("node")
    if node_path is None:
        pytest.skip("node executable not found in PATH")
    return node_path


def _bridge_script_or_skip() -> Path:
    if not BRIDGE_SCRIPT.exists():
        pytest.skip(f"engine-bridge.js not found at {BRIDGE_SCRIPT}")
    return BRIDGE_SCRIPT


def _make_deck_pool_file(tmp_path: Path) -> Path:
    deck_a = json.loads((DECK_FIXTURES_DIR / "deck-a.json").read_text(encoding="utf-8"))
    deck_b = json.loads((DECK_FIXTURES_DIR / "deck-b.json").read_text(encoding="utf-8"))
    pool_path = tmp_path / "deck-pool.json"
    pool_path.write_text(json.dumps([deck_a, deck_b]), encoding="utf-8")
    return pool_path


@pytest.mark.integration
@pytest.mark.slow
def test_evaluate_cli_random_vs_random_writes_report(tmp_path: Path) -> None:
    node_path = _node_executable_or_skip()
    bridge_script = _bridge_script_or_skip()
    deck_pool_path = _make_deck_pool_file(tmp_path)
    output_dir = tmp_path / "evaluations"
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        player_a="random",
        player_b="random",
        n_games=2,
        seed=42,
        deck_pool_path=deck_pool_path,
        output_dir=output_dir,
        eval_id="cli-smoke",
        node_executable=node_path,
        bridge_script=bridge_script,
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 0, stderr.getvalue()
    report_dir = output_dir / "cli-smoke"
    assert (report_dir / "report.md").exists()
    assert (report_dir / "report.json").exists()
    payload = json.loads((report_dir / "report.json").read_text(encoding="utf-8"))
    assert payload["n_games"] == 2
    assert "win_rate_a" in payload


def test_unknown_policy_id_returns_exit_code_two(tmp_path: Path) -> None:
    deck_pool = tmp_path / "deck.json"
    deck_pool.write_text(json.dumps([["card-1"]]), encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        player_a="not-a-real-policy",
        player_b="random",
        n_games=1,
        seed=0,
        deck_pool_path=deck_pool,
        output_dir=tmp_path / "evaluations",
        eval_id="x",
        node_executable="/usr/bin/node",
        bridge_script=tmp_path / "missing.js",
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "unknown policy" in stderr.getvalue()


def test_missing_deck_pool_returns_exit_code_two(tmp_path: Path) -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        player_a="random",
        player_b="random",
        n_games=1,
        seed=0,
        deck_pool_path=tmp_path / "missing-pool.json",
        output_dir=tmp_path / "evaluations",
        eval_id="x",
        node_executable="/usr/bin/node",
        bridge_script=tmp_path / "missing.js",
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "deck-pool" in stderr.getvalue()


def test_malformed_deck_pool_returns_exit_code_two(tmp_path: Path) -> None:
    deck_pool = tmp_path / "deck.json"
    deck_pool.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        player_a="random",
        player_b="random",
        n_games=1,
        seed=0,
        deck_pool_path=deck_pool,
        output_dir=tmp_path / "evaluations",
        eval_id="x",
        node_executable="/usr/bin/node",
        bridge_script=tmp_path / "missing.js",
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "deck-pool" in stderr.getvalue() or "must be" in stderr.getvalue()


def test_missing_bridge_script_returns_exit_code_two(tmp_path: Path) -> None:
    deck_pool = tmp_path / "deck.json"
    deck_pool.write_text(json.dumps([["card-1"]]), encoding="utf-8")
    stdout = io.StringIO()
    stderr = io.StringIO()

    exit_code = _run_with_streams(
        player_a="random",
        player_b="random",
        n_games=1,
        seed=0,
        deck_pool_path=deck_pool,
        output_dir=tmp_path / "evaluations",
        eval_id="x",
        node_executable="/usr/bin/node",
        bridge_script=tmp_path / "does-not-exist.js",
        stdout=stdout,
        stderr=stderr,
    )

    assert exit_code == 2
    assert "bridge script" in stderr.getvalue()


def test_argparse_rejects_missing_required_flags() -> None:
    with pytest.raises(SystemExit):
        run(["--player-a", "random"])
