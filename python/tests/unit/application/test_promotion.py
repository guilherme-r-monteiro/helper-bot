from __future__ import annotations

import pytest

from helperbot.application.usecases._promotion import (
    PromotionDecision,
    should_promote,
)
from helperbot.domain.evaluation import (
    EvaluationReport,
    SideBreakdown,
    WilsonInterval,
)


def _report(
    *,
    games: int,
    wins_a: int,
    wins_b: int,
    draws: int = 0,
) -> EvaluationReport:
    half = games // 2
    other = games - half
    return EvaluationReport(
        n_games=games,
        wins_a=wins_a,
        wins_b=wins_b,
        draws=draws,
        total_steps=games * 100,
        ci_95=WilsonInterval(lower=0.0, upper=1.0),
        a_first=SideBreakdown(n_games=half, wins=0, losses=0, draws=half),
        a_second=SideBreakdown(n_games=other, wins=0, losses=0, draws=other),
    )


def test_promotes_when_win_rate_above_threshold() -> None:
    report = _report(games=100, wins_a=60, wins_b=40)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is True
    assert decision.win_rate == pytest.approx(0.6)
    assert decision.games == 100


def test_rejects_when_win_rate_below_threshold() -> None:
    report = _report(games=100, wins_a=54, wins_b=46)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is False
    assert "below" not in decision.reason
    assert "<" in decision.reason


def test_promotes_at_exact_threshold() -> None:
    report = _report(games=100, wins_a=55, wins_b=45)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is True


def test_rejects_when_too_few_games() -> None:
    report = _report(games=10, wins_a=10, wins_b=0)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is False
    assert "too few games" in decision.reason


def test_rejects_when_all_games_are_draws() -> None:
    report = _report(games=50, wins_a=0, wins_b=0, draws=50)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is False
    assert "no decisive" in decision.reason


def test_draws_count_against_win_rate() -> None:
    report = _report(games=100, wins_a=54, wins_b=40, draws=6)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert decision.promoted is False
    assert decision.win_rate == pytest.approx(0.54)


def test_threshold_must_be_in_unit_interval() -> None:
    report = _report(games=100, wins_a=60, wins_b=40)
    with pytest.raises(ValueError, match="threshold"):
        should_promote(report, threshold=0.0, min_games=20)
    with pytest.raises(ValueError, match="threshold"):
        should_promote(report, threshold=1.5, min_games=20)


def test_min_games_must_be_positive() -> None:
    report = _report(games=100, wins_a=60, wins_b=40)
    with pytest.raises(ValueError, match="min_games"):
        should_promote(report, threshold=0.55, min_games=0)


def test_decision_is_frozen_and_carries_threshold() -> None:
    report = _report(games=100, wins_a=60, wins_b=40)
    decision = should_promote(report, threshold=0.55, min_games=20)
    assert isinstance(decision, PromotionDecision)
    assert decision.threshold == 0.55
    with pytest.raises(AttributeError):
        decision.promoted = False  # type: ignore[misc]
