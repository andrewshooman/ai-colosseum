"""Standard Elo with draws = 0.5. Ratings are tracked per arena + overall."""
from __future__ import annotations

DEFAULT_RATING = 1000
K = 32


def expected(rating_a: float, rating_b: float) -> float:
    return 1.0 / (1.0 + 10 ** ((rating_b - rating_a) / 400.0))


def update(rating_a: float, rating_b: float, score_a: float, k: int = K) -> tuple[float, float]:
    """score_a is 1 (a wins), 0 (a loses), or 0.5 (draw). Returns new (a, b)."""
    ea = expected(rating_a, rating_b)
    eb = 1.0 - ea
    new_a = rating_a + k * (score_a - ea)
    new_b = rating_b + k * ((1.0 - score_a) - eb)
    return round(new_a, 1), round(new_b, 1)
