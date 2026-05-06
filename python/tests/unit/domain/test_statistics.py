from __future__ import annotations

import math

import pytest

from helperbot.domain._statistics import WILSON_Z_95, wilson_score_interval


def _reference_wilson(successes: int, trials: int, z: float = WILSON_Z_95) -> tuple[float, float]:
    if trials == 0:
        return (0.0, 1.0)
    p = successes / trials
    z_sq = z * z
    denom = 1.0 + z_sq / trials
    center = (p + z_sq / (2.0 * trials)) / denom
    margin = z * math.sqrt(p * (1.0 - p) / trials + z_sq / (4.0 * trials * trials)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


class TestWilsonScoreInterval:
    def test_zero_trials_returns_uninformative_interval(self) -> None:
        lower, upper = wilson_score_interval(0, 0)
        assert lower == 0.0
        assert upper == 1.0

    def test_all_successes_upper_bound_is_one(self) -> None:
        lower, upper = wilson_score_interval(10, 10)
        assert lower < 1.0
        assert upper == pytest.approx(1.0, abs=1e-9)

    def test_no_successes_lower_bound_is_zero(self) -> None:
        lower, upper = wilson_score_interval(0, 10)
        assert lower == 0.0
        assert upper > 0.0

    def test_centered_when_half_successes(self) -> None:
        lower, upper = wilson_score_interval(50, 100)
        center = (lower + upper) / 2
        assert center == pytest.approx(0.5, abs=1e-6)

    @pytest.mark.parametrize(
        ("successes", "trials"),
        [
            (190, 200),
            (95, 100),
            (60, 100),
            (1, 1),
            (0, 1),
            (8, 10),
            (50, 100),
            (100, 200),
            (199, 200),
        ],
    )
    def test_matches_reference_within_1e_9(self, successes: int, trials: int) -> None:
        expected_lower, expected_upper = _reference_wilson(successes, trials)
        lower, upper = wilson_score_interval(successes, trials)
        assert lower == pytest.approx(expected_lower, abs=1e-9)
        assert upper == pytest.approx(expected_upper, abs=1e-9)

    def test_known_published_value_50_of_100(self) -> None:
        lower, upper = wilson_score_interval(50, 100)
        assert lower == pytest.approx(0.4038, abs=1e-3)
        assert upper == pytest.approx(0.5962, abs=1e-3)

    def test_known_published_value_95_of_100(self) -> None:
        lower, upper = wilson_score_interval(95, 100)
        assert lower == pytest.approx(0.8883, abs=1e-3)
        assert upper == pytest.approx(0.9785, abs=1e-3)

    def test_z_constant(self) -> None:
        assert pytest.approx(1.959963984540054, abs=1e-12) == WILSON_Z_95

    @pytest.mark.parametrize(
        ("successes", "trials"),
        [(-1, 10), (5, -1), (11, 10)],
    )
    def test_invalid_inputs_raise(self, successes: int, trials: int) -> None:
        with pytest.raises(ValueError, match=r"successes|trials|cannot exceed"):
            wilson_score_interval(successes, trials)
