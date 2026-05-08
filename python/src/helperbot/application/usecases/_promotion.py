from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from helperbot.domain.evaluation import EvaluationReport


_DEFAULT_THRESHOLD = 0.55
_DEFAULT_MIN_GAMES = 20


@dataclass(frozen=True)
class PromotionDecision:
    promoted: bool
    win_rate: float
    games: int
    threshold: float
    reason: str


def should_promote(
    report: EvaluationReport,
    *,
    threshold: float = _DEFAULT_THRESHOLD,
    min_games: int = _DEFAULT_MIN_GAMES,
) -> PromotionDecision:
    if not 0.0 < threshold <= 1.0:
        raise ValueError(f"threshold must be in (0, 1], got {threshold!r}")
    if min_games < 1:
        raise ValueError(f"min_games must be >= 1, got {min_games!r}")

    games = report.n_games
    win_rate = report.win_rate_a

    if games < min_games:
        return PromotionDecision(
            promoted=False,
            win_rate=win_rate,
            games=games,
            threshold=threshold,
            reason=f"too few games: {games} < min_games={min_games}",
        )

    decisive = report.wins_a + report.wins_b
    if decisive == 0:
        return PromotionDecision(
            promoted=False,
            win_rate=win_rate,
            games=games,
            threshold=threshold,
            reason=f"no decisive games: {report.draws} draws of {games}",
        )

    if win_rate < threshold:
        return PromotionDecision(
            promoted=False,
            win_rate=win_rate,
            games=games,
            threshold=threshold,
            reason=f"win_rate {win_rate:.4f} < threshold {threshold:.4f}",
        )

    return PromotionDecision(
        promoted=True,
        win_rate=win_rate,
        games=games,
        threshold=threshold,
        reason=f"win_rate {win_rate:.4f} >= threshold {threshold:.4f}",
    )
