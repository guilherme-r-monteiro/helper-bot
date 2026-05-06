from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WilsonInterval:
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.lower <= self.upper <= 1.0:
            raise ValueError(
                f"invalid Wilson interval bounds: lower={self.lower}, upper={self.upper}"
            )


@dataclass(frozen=True)
class SideBreakdown:
    n_games: int
    wins: int
    losses: int
    draws: int

    def __post_init__(self) -> None:
        for label, value in (
            ("n_games", self.n_games),
            ("wins", self.wins),
            ("losses", self.losses),
            ("draws", self.draws),
        ):
            if value < 0:
                raise ValueError(f"{label} must be non-negative, got {value}")
        if self.wins + self.losses + self.draws != self.n_games:
            raise ValueError(
                "wins + losses + draws must equal n_games "
                f"({self.wins} + {self.losses} + {self.draws} != {self.n_games})"
            )

    @property
    def win_rate(self) -> float:
        if self.n_games == 0:
            return 0.0
        return self.wins / self.n_games


@dataclass(frozen=True)
class EvaluationReport:
    n_games: int
    wins_a: int
    wins_b: int
    draws: int
    total_steps: int
    ci_95: WilsonInterval
    a_first: SideBreakdown
    a_second: SideBreakdown

    def __post_init__(self) -> None:
        for label, value in (
            ("n_games", self.n_games),
            ("wins_a", self.wins_a),
            ("wins_b", self.wins_b),
            ("draws", self.draws),
            ("total_steps", self.total_steps),
        ):
            if value < 0:
                raise ValueError(f"{label} must be non-negative, got {value}")
        if self.wins_a + self.wins_b + self.draws != self.n_games:
            raise ValueError(
                "wins_a + wins_b + draws must equal n_games "
                f"({self.wins_a} + {self.wins_b} + {self.draws} != {self.n_games})"
            )
        if self.a_first.n_games + self.a_second.n_games != self.n_games:
            raise ValueError(
                "a_first.n_games + a_second.n_games must equal n_games "
                f"({self.a_first.n_games} + {self.a_second.n_games} != {self.n_games})"
            )

    @property
    def win_rate_a(self) -> float:
        if self.n_games == 0:
            return 0.0
        return self.wins_a / self.n_games

    @property
    def avg_game_length(self) -> float:
        if self.n_games == 0:
            return 0.0
        return self.total_steps / self.n_games
