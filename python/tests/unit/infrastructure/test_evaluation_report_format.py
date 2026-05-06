from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from helperbot.domain.evaluation import EvaluationReport, SideBreakdown, WilsonInterval
from helperbot.infrastructure.adapters.disk_evaluation_store import (
    DiskEvaluationStore,
    render_json,
    render_markdown,
)

if TYPE_CHECKING:
    from pathlib import Path


def _sample_report() -> EvaluationReport:
    return EvaluationReport(
        n_games=200,
        wins_a=190,
        wins_b=9,
        draws=1,
        total_steps=50_000,
        ci_95=WilsonInterval(lower=0.9098, upper=0.9732),
        a_first=SideBreakdown(n_games=100, wins=95, losses=4, draws=1),
        a_second=SideBreakdown(n_games=100, wins=95, losses=5, draws=0),
    )


class TestRenderMarkdown:
    def test_headline_win_rate_present(self) -> None:
        text = render_markdown(_sample_report())
        assert "95.00%" in text
        assert "Win rate (A)" in text

    def test_ci_present(self) -> None:
        text = render_markdown(_sample_report())
        assert "95% CI" in text
        assert "90.98%" in text
        assert "97.32%" in text

    def test_first_second_breakdown_table_present(self) -> None:
        text = render_markdown(_sample_report())
        assert "A first" in text
        assert "A second" in text
        assert "| Games | Wins | Losses | Draws | Win Rate |" in text

    def test_summary_includes_counts(self) -> None:
        text = render_markdown(_sample_report())
        assert "| Games | 200 |" in text
        assert "| Wins (A) | 190 |" in text
        assert "| Wins (B) | 9 |" in text
        assert "| Draws | 1 |" in text

    def test_avg_game_length_rendered(self) -> None:
        text = render_markdown(_sample_report())
        assert "250.0" in text


class TestRenderJson:
    def test_round_trip_keys(self) -> None:
        text = render_json(_sample_report())
        payload = json.loads(text)
        assert isinstance(payload, dict)
        for key in (
            "n_games",
            "wins_a",
            "wins_b",
            "draws",
            "total_steps",
            "avg_game_length",
            "win_rate_a",
            "ci_95_lower",
            "ci_95_upper",
            "a_first",
            "a_second",
        ):
            assert key in payload

    def test_values_match_report(self) -> None:
        report = _sample_report()
        payload = json.loads(render_json(report))
        assert payload["n_games"] == 200
        assert payload["wins_a"] == 190
        assert payload["win_rate_a"] == pytest.approx(0.95)
        assert payload["ci_95_lower"] == pytest.approx(0.9098)
        assert payload["ci_95_upper"] == pytest.approx(0.9732)

    def test_side_breakdown_nested_dict(self) -> None:
        payload = json.loads(render_json(_sample_report()))
        for key in ("n_games", "wins", "losses", "draws", "win_rate"):
            assert key in payload["a_first"]
            assert key in payload["a_second"]
        assert payload["a_first"]["wins"] == 95


class TestDiskEvaluationStore:
    def test_writes_both_files(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        artifacts = store.write("eval-001", _sample_report())
        assert artifacts.markdown_path.exists()
        assert artifacts.json_path.exists()
        assert artifacts.markdown_path.name == "report.md"
        assert artifacts.json_path.name == "report.json"

    def test_files_contain_rendered_content(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        artifacts = store.write("eval-001", _sample_report())
        markdown_text = artifacts.markdown_path.read_text(encoding="utf-8")
        assert "Win rate (A)" in markdown_text
        json_payload = json.loads(artifacts.json_path.read_text(encoding="utf-8"))
        assert json_payload["wins_a"] == 190

    def test_directory_isolation_per_eval(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        a = store.write("eval-a", _sample_report())
        b = store.write("eval-b", _sample_report())
        assert a.markdown_path.parent != b.markdown_path.parent
        assert a.markdown_path.parent.name == "eval-a"
        assert b.markdown_path.parent.name == "eval-b"

    def test_invalid_eval_id_rejected(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        with pytest.raises(ValueError, match=r"invalid eval_id"):
            store.write("../escape", _sample_report())

    def test_no_temp_files_left_behind(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        store.write("eval-001", _sample_report())
        for entry in (tmp_path / "eval-001").iterdir():
            assert not entry.name.endswith(".tmp"), f"leftover tmp file: {entry}"

    def test_overwrite_replaces_atomically(self, tmp_path: Path) -> None:
        store = DiskEvaluationStore(root=tmp_path)
        store.write("eval-001", _sample_report())
        modified = EvaluationReport(
            n_games=10,
            wins_a=10,
            wins_b=0,
            draws=0,
            total_steps=100,
            ci_95=WilsonInterval(lower=0.7, upper=1.0),
            a_first=SideBreakdown(n_games=5, wins=5, losses=0, draws=0),
            a_second=SideBreakdown(n_games=5, wins=5, losses=0, draws=0),
        )
        artifacts = store.write("eval-001", modified)
        payload = json.loads(artifacts.json_path.read_text(encoding="utf-8"))
        assert payload["n_games"] == 10
