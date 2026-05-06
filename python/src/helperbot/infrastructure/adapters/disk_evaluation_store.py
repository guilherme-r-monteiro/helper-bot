from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from helperbot.domain.evaluation import EvaluationReport, SideBreakdown

_EVAL_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_REPORT_MD = "report.md"
_REPORT_JSON = "report.json"


@dataclass(frozen=True)
class EvaluationArtifacts:
    markdown_path: Path
    json_path: Path


class DiskEvaluationStore:
    def __init__(self, root: Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def directory_for(self, eval_id: str) -> Path:
        if not _EVAL_ID_PATTERN.match(eval_id):
            raise ValueError(f"invalid eval_id: {eval_id!r}")
        return self._root / eval_id

    def write(self, eval_id: str, report: EvaluationReport) -> EvaluationArtifacts:
        directory = self.directory_for(eval_id)
        directory.mkdir(parents=True, exist_ok=True)
        markdown_path = directory / _REPORT_MD
        json_path = directory / _REPORT_JSON
        _atomic_write_text(markdown_path, render_markdown(report))
        _atomic_write_text(json_path, render_json(report))
        return EvaluationArtifacts(markdown_path=markdown_path, json_path=json_path)


def render_json(report: EvaluationReport) -> str:
    payload: dict[str, Any] = {
        "n_games": report.n_games,
        "wins_a": report.wins_a,
        "wins_b": report.wins_b,
        "draws": report.draws,
        "total_steps": report.total_steps,
        "avg_game_length": report.avg_game_length,
        "win_rate_a": report.win_rate_a,
        "ci_95_lower": report.ci_95.lower,
        "ci_95_upper": report.ci_95.upper,
        "a_first": _side_to_dict(report.a_first),
        "a_second": _side_to_dict(report.a_second),
    }
    return json.dumps(payload, sort_keys=True, indent=2) + "\n"


def render_markdown(report: EvaluationReport) -> str:
    win_rate_pct = _percent(report.win_rate_a)
    ci_lower_pct = _percent(report.ci_95.lower)
    ci_upper_pct = _percent(report.ci_95.upper)
    lines = [
        "# Evaluation Report",
        "",
        f"**Win rate (A): {win_rate_pct}** [95% CI: {ci_lower_pct}, {ci_upper_pct}]",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Games | {report.n_games} |",
        f"| Wins (A) | {report.wins_a} |",
        f"| Wins (B) | {report.wins_b} |",
        f"| Draws | {report.draws} |",
        f"| Avg game length | {report.avg_game_length:.1f} |",
        "",
        "## First / Second Player Breakdown for A",
        "",
        "| | Games | Wins | Losses | Draws | Win Rate |",
        "|---|---|---|---|---|---|",
        _side_row("A first", report.a_first),
        _side_row("A second", report.a_second),
        "",
    ]
    return "\n".join(lines)


def _side_to_dict(side: SideBreakdown) -> dict[str, Any]:
    return {
        "n_games": side.n_games,
        "wins": side.wins,
        "losses": side.losses,
        "draws": side.draws,
        "win_rate": side.win_rate,
    }


def _side_row(label: str, side: SideBreakdown) -> str:
    return (
        f"| {label} | {side.n_games} | {side.wins} | {side.losses} | "
        f"{side.draws} | {_percent(side.win_rate)} |"
    )


def _percent(fraction: float) -> str:
    return f"{fraction * 100.0:.2f}%"


def _atomic_write_text(path: Path, content: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
