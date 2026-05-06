from __future__ import annotations

import pytest

from helperbot.domain.evaluation import EvaluationReport, SideBreakdown, WilsonInterval


class TestWilsonInterval:
    def test_valid_bounds(self) -> None:
        interval = WilsonInterval(lower=0.4, upper=0.6)
        assert interval.lower == 0.4
        assert interval.upper == 0.6

    def test_lower_above_upper_raises(self) -> None:
        with pytest.raises(ValueError, match="invalid Wilson interval"):
            WilsonInterval(lower=0.7, upper=0.3)

    def test_negative_lower_raises(self) -> None:
        with pytest.raises(ValueError, match="invalid Wilson interval"):
            WilsonInterval(lower=-0.1, upper=0.5)

    def test_upper_above_one_raises(self) -> None:
        with pytest.raises(ValueError, match="invalid Wilson interval"):
            WilsonInterval(lower=0.5, upper=1.2)


class TestSideBreakdown:
    def test_valid(self) -> None:
        breakdown = SideBreakdown(n_games=10, wins=6, losses=3, draws=1)
        assert breakdown.win_rate == 0.6

    def test_win_rate_zero_for_empty(self) -> None:
        breakdown = SideBreakdown(n_games=0, wins=0, losses=0, draws=0)
        assert breakdown.win_rate == 0.0

    def test_inconsistent_totals_raise(self) -> None:
        with pytest.raises(ValueError, match="must equal n_games"):
            SideBreakdown(n_games=10, wins=5, losses=3, draws=1)

    def test_negative_count_raises(self) -> None:
        with pytest.raises(ValueError, match="must be non-negative"):
            SideBreakdown(n_games=10, wins=-1, losses=10, draws=1)


class TestEvaluationReport:
    def _interval(self) -> WilsonInterval:
        return WilsonInterval(lower=0.0, upper=1.0)

    def _empty_side(self, n: int = 0) -> SideBreakdown:
        return SideBreakdown(n_games=n, wins=0, losses=0, draws=n)

    def test_win_rate_a(self) -> None:
        report = EvaluationReport(
            n_games=10,
            wins_a=7,
            wins_b=2,
            draws=1,
            total_steps=500,
            ci_95=self._interval(),
            a_first=SideBreakdown(n_games=5, wins=4, losses=1, draws=0),
            a_second=SideBreakdown(n_games=5, wins=3, losses=1, draws=1),
        )
        assert report.win_rate_a == 0.7
        assert report.avg_game_length == 50.0

    def test_empty_report(self) -> None:
        report = EvaluationReport(
            n_games=0,
            wins_a=0,
            wins_b=0,
            draws=0,
            total_steps=0,
            ci_95=self._interval(),
            a_first=self._empty_side(),
            a_second=self._empty_side(),
        )
        assert report.win_rate_a == 0.0
        assert report.avg_game_length == 0.0

    def test_inconsistent_wins_raises(self) -> None:
        with pytest.raises(ValueError, match="must equal n_games"):
            EvaluationReport(
                n_games=10,
                wins_a=5,
                wins_b=2,
                draws=1,
                total_steps=0,
                ci_95=self._interval(),
                a_first=self._empty_side(5),
                a_second=self._empty_side(5),
            )

    def test_inconsistent_first_second_raises(self) -> None:
        with pytest.raises(ValueError, match=r"a_first\.n_games"):
            EvaluationReport(
                n_games=10,
                wins_a=5,
                wins_b=4,
                draws=1,
                total_steps=0,
                ci_95=self._interval(),
                a_first=self._empty_side(3),
                a_second=self._empty_side(5),
            )

    def test_negative_count_raises(self) -> None:
        with pytest.raises(ValueError, match="must be non-negative"):
            EvaluationReport(
                n_games=10,
                wins_a=-1,
                wins_b=10,
                draws=1,
                total_steps=0,
                ci_95=self._interval(),
                a_first=self._empty_side(5),
                a_second=self._empty_side(5),
            )
