from __future__ import annotations

import math

WILSON_Z_95: float = 1.959963984540054


def wilson_score_interval(
    successes: int,
    trials: int,
    *,
    z: float = WILSON_Z_95,
) -> tuple[float, float]:
    if successes < 0:
        raise ValueError("successes must be >= 0")
    if trials < 0:
        raise ValueError("trials must be >= 0")
    if successes > trials:
        raise ValueError("successes cannot exceed trials")
    if trials == 0:
        return (0.0, 1.0)
    p = successes / trials
    z_sq = z * z
    denom = 1.0 + z_sq / trials
    center = (p + z_sq / (2.0 * trials)) / denom
    margin = z * math.sqrt(p * (1.0 - p) / trials + z_sq / (4.0 * trials * trials)) / denom
    lower = max(0.0, center - margin)
    upper = min(1.0, center + margin)
    return (lower, upper)
