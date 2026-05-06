from __future__ import annotations

import json
import shutil

import pytest

from helperbot.application.usecases.evaluate_bot import EvaluateBot
from helperbot.infrastructure.adapters.disk_evaluation_store import DiskEvaluationStore
from helperbot.infrastructure.adapters.headless_engine import HeadlessEngineAdapter
from helperbot.infrastructure.policies.heuristic_policy import HeuristicPolicy
from helperbot.infrastructure.policies.random_policy import RandomPolicy

from .conftest import BRIDGE_SCRIPT, REPO_ROOT

N_GAMES = 200
WIN_RATE_FLOOR = 0.95
CI_LOWER_FLOOR = 0.90
EVAL_ID = "req-005-heuristic-vs-random"
DECK_POOL_PATH = REPO_ROOT / "python" / "src" / "helperbot" / "data" / "eval_deck_pool.json"
EVALUATIONS_ROOT = REPO_ROOT / "evaluations"


@pytest.mark.integration
@pytest.mark.slow
def test_req_005_heuristic_beats_random_over_200_games() -> None:
    node_path = shutil.which("node")
    if node_path is None:
        pytest.skip("node executable not found in PATH")
    if not BRIDGE_SCRIPT.exists():
        pytest.skip(f"engine-bridge.js not found at {BRIDGE_SCRIPT}")

    deck_pool = json.loads(DECK_POOL_PATH.read_text(encoding="utf-8"))

    adapter = HeadlessEngineAdapter(
        node_executable_path=node_path,
        bridge_script_path=str(BRIDGE_SCRIPT),
    )
    use_case = EvaluateBot(engine=adapter)
    try:
        with adapter:
            report = use_case.execute(
                player_a=HeuristicPolicy(),
                player_b=RandomPolicy.from_seed(0),
                n_games=N_GAMES,
                deck_pool=deck_pool,
                seed=20260505,
            )
    finally:
        adapter.shutdown()

    store = DiskEvaluationStore(root=EVALUATIONS_ROOT)
    artifacts = store.write(EVAL_ID, report)
    assert artifacts.markdown_path.exists()
    assert artifacts.json_path.exists()

    assert report.n_games == N_GAMES
    assert report.win_rate_a >= WIN_RATE_FLOOR, (
        f"REQ-005: heuristic win rate {report.win_rate_a:.2%} below "
        f"acceptance floor {WIN_RATE_FLOOR:.0%} "
        f"({report.wins_a}/{report.n_games}); see {artifacts.markdown_path}"
    )
    assert report.ci_95.lower >= CI_LOWER_FLOOR, (
        f"REQ-005: 95% CI lower bound {report.ci_95.lower:.2%} below "
        f"acceptance floor {CI_LOWER_FLOOR:.0%}; see {artifacts.markdown_path}"
    )


def test_eval_deck_pool_is_committed() -> None:
    raw = json.loads(DECK_POOL_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    assert len(raw) >= 2
    for deck in raw:
        assert isinstance(deck, list)
        assert len(deck) > 0
        assert all(isinstance(card_id, str) for card_id in deck)


def test_committed_acceptance_report_present() -> None:
    report_dir = EVALUATIONS_ROOT / EVAL_ID
    if not report_dir.exists():
        pytest.skip(
            f"acceptance report not yet generated at {report_dir} "
            "(run the slow REQ-005 acceptance test to produce it)"
        )
    assert (report_dir / "report.md").exists()
    assert (report_dir / "report.json").exists()
    payload = json.loads((report_dir / "report.json").read_text(encoding="utf-8"))
    assert payload["n_games"] >= N_GAMES
    assert payload["win_rate_a"] >= WIN_RATE_FLOOR
